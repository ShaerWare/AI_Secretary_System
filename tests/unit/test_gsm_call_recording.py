"""Phone-call recording → transcript → summary → КП.

Hardware-free: the recorder and the analysis pipeline are exercised with fake
clocks, fake serial ports, a fake LLM and a stubbed speech recogniser.
"""

import asyncio
import json
import wave
from datetime import datetime, timedelta
from types import SimpleNamespace

import numpy as np
import pytest
import pytest_asyncio

import db.models  # noqa: F401  — registers every table
from app.services import gsm_call_recorder as rec
from app.services.gsm_call_recorder import CallRecorder, split_channels
from db.database import Base
from modules.telephony import call_analysis as ca
from modules.telephony.call_analysis import (
    CallAnalysisError,
    CallAnalysisService,
    client_phone,
    merge_segments,
    parse_summary,
)
from modules.telephony.models import GSMCallAnalysis, GSMCallLog


FRAME = 320  # 20 ms of 8 kHz int16


def tone(amplitude: int = 3000, n: int = FRAME // 2) -> bytes:
    return (np.ones(n, dtype=np.int16) * amplitude).tobytes()


class FakeClock:
    def __init__(self) -> None:
        self.t = 100.0

    def __call__(self) -> float:
        return self.t


# ─── Recorder ─────────────────────────────────────────────────


def test_tracks_are_time_aligned_and_separate():
    clock = FakeClock()
    r = CallRecorder("c1", clock=clock)
    r.add_client(tone(1000))  # t=0
    clock.t += 2.0  # two seconds later we speak
    r.add_us(tone(2000))
    data = r.stereo()
    # client frame at the start, left channel only
    assert data[0, 0] == 1000 and data[0, 1] == 0
    # our frame lands ~2 s in (pulled to the wall clock minus the resync lag)
    us_idx = np.nonzero(data[:, 1])[0]
    assert us_idx[0] == int((2.0 - rec.RESYNC_LAG_S) * rec.SAMPLE_RATE)
    assert np.all(data[us_idx, 0] == 0)


def test_burst_frames_are_laid_back_to_back():
    clock = FakeClock()
    r = CallRecorder("c2", clock=clock)
    for _ in range(5):  # a burst read at the same instant
        r.add_client(tone(500))
    assert len(r._client.buf) == 5 * FRAME
    assert r.duration_s == pytest.approx(5 * 0.02)


def test_save_skips_silence_and_split_drops_silent_track(tmp_path):
    clock = FakeClock()
    silent = CallRecorder("quiet", clock=clock)
    silent.add_client(b"\x00" * FRAME)
    assert silent.save(tmp_path) is None

    r = CallRecorder("talk", clock=clock)
    for _ in range(10):
        r.add_client(tone(4000))
    path = r.save(tmp_path)
    assert path and path.exists()
    with wave.open(str(path)) as wf:
        assert wf.getnchannels() == 2 and wf.getframerate() == 8000
    tracks = split_channels(path, tmp_path)
    assert set(tracks) == {"client"}  # nobody spoke on our side


# ─── Pure helpers ─────────────────────────────────────────────


def test_merge_segments_orders_glues_and_filters():
    merged = merge_segments(
        {
            "client": [
                {"start": 0.0, "end": 2.0, "text": "Здравствуйте, нужен кабель"},
                {"start": 2.5, "end": 4.0, "text": "ВВГ 3х2.5, сто метров"},
                {"start": 20.0, "end": 21.0, "text": "Субтитры сделал DimaTorzok"},
            ],
            "us": [{"start": 5.0, "end": 7.0, "text": "Посчитаем и пришлём КП"}],
        }
    )
    assert [m["speaker"] for m in merged] == ["client", "us"]
    assert merged[0]["text"] == "Здравствуйте, нужен кабель ВВГ 3х2.5, сто метров"
    assert "Субтитры" not in json.dumps(merged, ensure_ascii=False)


def test_parse_summary_variants():
    assert parse_summary('```json\n{"summary": "• звонил", "kp_needed": "да"}\n```') == {
        "summary": "• звонил",
        "kp_needed": True,
        "kp_reason": "",
    }
    assert (
        parse_summary({"content": 'ok {"summary": "x", "kp_needed": false} end'})["kp_needed"]
        is False
    )
    assert parse_summary("нет json") is None
    assert parse_summary('{"summary": ""}') is None


def test_client_phone():
    assert client_phone("87012345678") == "77012345678"
    assert client_phone("+7 (701) 234-56-78") == "77012345678"
    assert client_phone("MOTIV") == ""


# ─── Pipeline (DB) ────────────────────────────────────────────


class FakeLLM:
    def __init__(self, answer: dict) -> None:
        self.answer = answer
        self.prompts: list = []

    def generate_response_from_messages(self, messages, stream=False):
        self.prompts.append(messages)
        return json.dumps(self.answer, ensure_ascii=False)


TRANSCRIPT = [
    {
        "speaker": "client",
        "start": 0.0,
        "end": 3.0,
        "text": "Сколько будет стоить автомат C16, 20 штук?",
    },
    {"speaker": "us", "start": 3.5, "end": 5.0, "text": "Посчитаем и пришлём"},
]


@pytest_asyncio.fixture()
async def svc(test_engine, test_session_factory, monkeypatch, tmp_path):
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    wav = tmp_path / "call_1.wav"
    clock = FakeClock()
    r = CallRecorder("call_1", clock=clock)
    r.add_client(tone(3000))
    r.save(tmp_path)
    async with test_session_factory() as s:
        s.add(
            GSMCallLog(
                id="call_1",
                direction="incoming",
                state="completed",
                caller_number="87012345678",
                started_at=datetime.utcnow() - timedelta(minutes=3),
            )
        )
        await s.commit()
    monkeypatch.setattr(ca, "AsyncSessionLocal", test_session_factory)
    monkeypatch.setattr(ca, "transcribe_recording", lambda path: (list(TRANSCRIPT), "whisper"))
    service = CallAnalysisService()
    return SimpleNamespace(service=service, wav=wav, factory=test_session_factory)


def _use_llm(monkeypatch, service, llm):
    monkeypatch.setattr(service, "_llm", lambda: llm)


async def test_hangup_to_summary_with_kp_proposal(svc, monkeypatch):
    llm = FakeLLM(
        {"summary": "• Клиент просит цену на C16", "kp_needed": True, "kp_reason": "цена"}
    )
    _use_llm(monkeypatch, svc.service, llm)

    async def fake_extract(llm_, messages, max_turns=12):
        assert messages[0] == {"role": "user", "content": TRANSCRIPT[0]["text"]}
        return {
            "items": [{"query": "автомат C16", "qty": 20}],
            "customer": {"name": "", "contact": "", "bin": "", "email": ""},
            "request_number": "",
            "summary": "Автоматы C16",
        }

    async def fake_resolve(requests):
        return [{"sku": "A16", "name": "Автомат C16", "price": 1500.0, "count": 20}], []

    import modules.kp.extract as extract

    monkeypatch.setattr(extract, "extract_request", fake_extract)
    monkeypatch.setattr(extract, "resolve_items", fake_resolve)

    async def no_provider():
        return None

    monkeypatch.setattr("modules.kp.service.kp_service.provider", no_provider)

    await svc.service.on_recording("call_1", svc.wav, 3.0)
    assert svc.service.queue_state()["queued"] == 1
    call_id = await svc.service._queue.get()
    svc.service._queued.discard(call_id)
    await svc.service.analyze(call_id)

    a = await svc.service.get("call_1")
    assert a["status"] == "done"
    assert a["transcript"] == TRANSCRIPT
    assert a["kp_needed"] is True
    assert a["kp_request"]["items"][0]["sku"] == "A16"
    assert a["kp_quote_id"] is None  # nobody to make the document → proposal only
    async with svc.factory() as s:
        call = await s.get(GSMCallLog, "call_1")
        assert call.audio_file_path == str(svc.wav)
        assert call.transcript_preview.startswith("Клиент: Сколько")
    # the model saw speaker labels
    assert "Мы: Посчитаем" in llm.prompts[0][1]["content"]


async def test_no_kp_and_regex_fallback(svc, monkeypatch):
    _use_llm(monkeypatch, svc.service, FakeLLM({"summary": "• Справка", "kp_needed": False}))
    await svc.service.on_recording("call_1", svc.wav)
    svc.service._queued.clear()
    monkeypatch.setattr(svc.service, "_auto_kp", _noop)
    await svc.service.analyze("call_1")
    assert (await svc.service.get("call_1"))["kp_needed"] is False

    # the client literally said «выставьте счёт» — the model missing it does not matter
    monkeypatch.setattr(
        ca,
        "transcribe_recording",
        lambda p: ([{"speaker": "client", "start": 0, "end": 1, "text": "выставьте счёт"}], "vosk"),
    )
    await svc.service.analyze("call_1")
    assert (await svc.service.get("call_1"))["kp_needed"] is True


async def _noop(*a, **k):
    return None


async def test_missing_file_and_bad_llm_fail_cleanly(svc, monkeypatch):
    await svc.service.analyze("call_1")  # no audio_file_path yet
    a = await svc.service.get("call_1")
    assert a["status"] == "failed" and "Файл записи" in a["error"]

    _use_llm(monkeypatch, svc.service, FakeLLM({"oops": 1}))
    await svc.service._save("call_1", transcript=TRANSCRIPT)
    with pytest.raises(CallAnalysisError):
        await svc.service.summarize("call_1")
    assert (await svc.service.get("call_1"))["status"] == "failed"


async def test_create_kp_from_call_uses_phone_and_followup_channel(svc, monkeypatch):
    await svc.service._save(
        "call_1",
        transcript=TRANSCRIPT,
        kp_needed=True,
        kp_request={
            "customer": {"name": "", "email": ""},
            "items": [{"sku": "A16", "name": "Автомат C16", "price": 1500.0, "count": 20}],
            "flags": ["«щит» × 1: подобрать вручную"],
            "request_number": "",
            "summary": "Автоматы",
        },
    )
    created: list = []

    from modules.kp.service import kp_service

    async def fake_create(data, created_by, origin="manual"):
        created.append((data, created_by, origin))
        return {"id": 7, "number": "КП-7", "status": "pending"}

    async def fake_settings():
        return {"followup_instance_id": "wa1", "auto_draft": True}

    monkeypatch.setattr(kp_service, "create_quote", fake_create)
    monkeypatch.setattr(kp_service, "get_settings", fake_settings)
    quote = await svc.service.create_kp("call_1", created_by="manager")
    data, by, origin = created[0]
    assert quote["id"] == 7 and by == "manager" and origin == "manual"
    assert data["delivery"] == "whatsapp" and data["target"] == "77012345678"
    assert data["channel_instance_id"] == "wa1"
    assert data["customer"]["name"] == "Клиент +77012345678"
    assert data["flags"] == ["«щит» × 1: подобрать вручную"]
    assert (await svc.service.get("call_1"))["kp_quote_id"] == 7

    async def fake_get_quote(qid):
        return {"id": qid, "number": "КП-7", "status": "pending"}

    monkeypatch.setattr(kp_service, "get_quote", fake_get_quote)
    with pytest.raises(CallAnalysisError, match="уже есть КП"):
        await svc.service.create_kp("call_1", created_by="manager")


async def test_requeue_unfinished(svc):
    await svc.service._save("call_1", status="transcribing")
    assert await svc.service.requeue_unfinished() == 1
    assert svc.service.enqueue("call_1") is False  # no duplicates


# ─── Voice call service: one reader feeds recorder and listener ──


class FakeSerial:
    def __init__(self, frames: list[bytes]) -> None:
        self.frames = list(frames)
        self.is_open = True
        self.written: list[bytes] = []

    def read(self, n):
        if not self.frames:
            self.is_open = False
            return b""
        return self.frames.pop(0)

    def write(self, data):
        self.written.append(data)

    def close(self):
        self.is_open = False


class FakeGSM:
    def __init__(self) -> None:
        self.on_incoming_call = None
        self.on_call_ended = None
        self.on_sms_received = None
        self.on_call_updated = None
        self.at: list[str] = []

    async def execute_at(self, cmd, timeout=5.0):
        self.at.append(cmd)
        return True, ["OK"]


async def test_record_only_call_is_saved_and_handed_over(tmp_path, monkeypatch):
    from app.services import gsm_voice_call as gvc

    gsm = FakeGSM()
    vc = gvc.GSMVoiceCallService(gsm_service=gsm)

    async def no_token():
        return None

    monkeypatch.setattr(vc, "_get_auth_token", no_token)
    await vc.start()
    serial_port = FakeSerial([tone(3000, FRAME // 2)] * 25)

    async def fake_enable():
        await gsm.execute_at("AT+CPCMREG=1")
        vc._audio_serial = serial_port
        return True

    monkeypatch.setattr(vc, "_enable_pcm_audio", fake_enable)
    monkeypatch.setattr(rec, "RECORDINGS_DIR", tmp_path)
    ready: list = []

    async def on_ready(call_id, path, duration):
        ready.append((call_id, path, duration))

    vc.on_recording_ready = on_ready
    call = SimpleNamespace(id="out_1", direction="outgoing", state="active", caller_number="+7701")
    await gsm.on_call_updated("out_1", call)  # remote side picked up
    assert vc._record_only and vc._recorder is not None
    for _ in range(50):
        if not serial_port.is_open:
            break
        await asyncio.sleep(0.01)
    assert len(vc._recorder._client.buf) == 25 * FRAME
    assert vc._listen_q.empty()  # assistant is not in this call — nobody listens

    call.state = "completed"
    await gsm.on_call_ended(call)
    for _ in range(50):
        if ready:
            break
        await asyncio.sleep(0.01)
    assert ready and ready[0][0] == "out_1" and ready[0][1].exists()
    assert "AT+CPCMREG=0" in gsm.at


async def test_assistant_call_is_not_double_recorded(monkeypatch):
    from app.services import gsm_voice_call as gvc

    gsm = FakeGSM()
    vc = gvc.GSMVoiceCallService(gsm_service=gsm)

    async def forever():
        await asyncio.sleep(10)

    vc._call_task = asyncio.ensure_future(forever())  # the assistant owns this call
    enabled: list = []

    async def fake_enable():
        enabled.append(1)
        return True

    monkeypatch.setattr(vc, "_enable_pcm_audio", fake_enable)
    await vc._on_call_answered(SimpleNamespace(id="in_1", direction="incoming", state="active"))
    assert not enabled and vc._recorder is None
    vc._call_task.cancel()


def test_analysis_row_brief():
    row = GSMCallAnalysis(call_id="x", status="done", kp_needed=True, kp_quote_id=3, summary="s")
    assert row.brief() == {
        "status": "done",
        "kp_needed": True,
        "kp_quote_id": 3,
        "has_summary": True,
    }


def test_speech_regions_bridge_uart_gaps_and_skip_clicks():
    from app.services.gsm_call_recorder import speech_regions

    rate, f = 8000, 160
    sil = np.zeros(f * 50, dtype=np.int16)  # 1 s
    # SIM7600 burst pattern: 2 voiced frames, 8 empty — still one region
    burst = np.concatenate([np.full(f * 2, 3000, np.int16), np.zeros(f * 8, np.int16)] * 10)
    click = np.full(f, 5000, dtype=np.int16)  # 20 ms — too short to be speech
    samples = np.concatenate([sil, burst, sil, sil, click, sil])
    regions = speech_regions(samples, rate)
    assert len(regions) == 1
    start, end = regions[0]
    assert start == pytest.approx(1.0 - 0.2, abs=0.03)
    assert end == pytest.approx(1.0 + 1.86 + 0.2, abs=0.05)
