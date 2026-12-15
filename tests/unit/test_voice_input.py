"""Chat voice input: engine choice, ffmpeg conversion, relay from prod to the workstation."""

import shutil

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from auth_manager import User, get_current_user
from modules.llm import local_engines_remote as remote
from modules.speech import router_voice_input, voice_input


TOKEN = "t" * 32
BOTH = {
    "vosk": {"available": True, "error": None},
    "whisper": {"available": True, "model": "small", "device": "cpu", "error": None},
}


@pytest.fixture
def client(monkeypatch):
    """The voice-input router as an admin sees it; recognition is recorded, not run."""
    monkeypatch.setenv("DEPLOYMENT_MODE", "full")
    monkeypatch.delenv("LOCAL_ENGINE_REMOTE_URL", raising=False)
    monkeypatch.setattr(voice_input, "engines_status", lambda: BOTH)
    calls = []

    def fake_transcribe(content, engine, language="ru"):
        calls.append((content, engine, language))
        return {"text": "привет", "engine": engine}

    monkeypatch.setattr(voice_input, "transcribe", fake_transcribe)
    app = FastAPI()
    app.include_router(router_voice_input.router)
    app.dependency_overrides[get_current_user] = lambda: User(id=0, username="admin", role="admin")
    return TestClient(app), calls


def _post(c, engine="whisper", headers=None, path="/admin/stt/transcribe"):
    return c.post(
        path,
        files={"file": ("recording.webm", b"OggS-fake", "audio/webm")},
        data={"engine": engine},
        headers=headers or {},
    )


def test_engine_from_form_is_honoured(client):
    c, calls = client
    r = _post(c, "whisper")
    assert r.status_code == 200 and r.json() == {"text": "привет", "engine": "whisper"}
    assert calls == [(b"OggS-fake", "whisper", "ru")]


def test_unknown_or_unavailable_engine_is_rejected(client, monkeypatch):
    c, calls = client
    assert _post(c, "google").status_code == 400
    monkeypatch.setattr(
        voice_input,
        "engines_status",
        lambda: {**BOTH, "whisper": {"available": False, "error": "faster-whisper не установлен"}},
    )
    r = _post(c, "whisper")
    assert r.status_code == 503 and "faster-whisper" in r.json()["detail"]
    assert calls == []


def test_cloud_without_tunnel_reports_nothing_available(client, monkeypatch):
    c, calls = client
    monkeypatch.setenv("DEPLOYMENT_MODE", "cloud")
    body = c.get("/admin/stt/engines").json()
    assert not body["vosk"]["available"] and not body["whisper"]["available"]
    assert _post(c).status_code == 503 and calls == []


def test_workstation_endpoints_need_the_token(client, monkeypatch):
    c, calls = client
    monkeypatch.delenv("LOCAL_ENGINE_TOKEN", raising=False)
    good = {remote.TOKEN_HEADER: TOKEN}
    assert c.get("/admin/stt/engines-remote", headers=good).status_code == 404
    monkeypatch.setenv("LOCAL_ENGINE_TOKEN", TOKEN)
    bad = {remote.TOKEN_HEADER: "x" * 32}
    assert _post(c, headers=bad, path="/admin/stt/transcribe-remote").status_code == 403
    assert calls == []
    r = _post(c, "vosk", headers=good, path="/admin/stt/transcribe-remote")
    assert r.status_code == 200 and calls[-1][1] == "vosk"
    monkeypatch.setenv("DEPLOYMENT_MODE", "cloud")
    assert c.get("/admin/stt/engines-remote", headers=good).status_code == 404


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")
def test_webm_is_converted_to_16k_mono_wav(tmp_path):
    """The original bug: a webm saved as .wav made Vosk's wave.open() fail."""
    import subprocess
    import wave

    src = tmp_path / "in.webm"
    subprocess.run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "sine=f=440:d=1",
            "-c:a",
            "libopus",
            str(src),
        ],
        check=True,
    )
    dst = tmp_path / "out.wav"
    voice_input.to_wav16k(str(src), str(dst))
    with wave.open(str(dst)) as wf:
        assert (wf.getnchannels(), wf.getsampwidth(), wf.getframerate()) == (1, 2, 16000)
    with pytest.raises(ValueError):
        bad = tmp_path / "bad.webm"
        bad.write_bytes(b"not audio")
        voice_input.to_wav16k(str(bad), str(tmp_path / "bad.wav"))


def test_prod_relays_audio_to_the_workstation(client, monkeypatch):
    """Cloud mode + LOCAL_ENGINE_REMOTE_URL: audio goes through the tunnel with the token."""
    import httpx

    c, calls = client
    monkeypatch.setenv("DEPLOYMENT_MODE", "cloud")
    monkeypatch.setenv("LOCAL_ENGINE_TOKEN", TOKEN)
    monkeypatch.setenv("LOCAL_ENGINE_REMOTE_URL", "http://127.0.0.1:18002")
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.url.path.endswith("/engines-remote"):
            return httpx.Response(200, json=BOTH)
        return httpx.Response(200, json={"text": "с локалки", "engine": "whisper"})

    real = httpx.AsyncClient
    monkeypatch.setattr(
        router_voice_input.httpx,
        "AsyncClient",
        lambda **kw: real(transport=httpx.MockTransport(handler), **kw),
    )
    assert c.get("/admin/stt/engines").json()["remote"] is True
    r = _post(c, "whisper")
    assert r.json() == {"text": "с локалки", "engine": "whisper"}
    assert calls == []  # nothing recognised on prod itself
    assert [str(q.url) for q in seen] == [
        "http://127.0.0.1:18002/admin/stt/engines-remote",
        "http://127.0.0.1:18002/admin/stt/transcribe-remote",
    ]
    assert all(q.headers[remote.TOKEN_HEADER] == TOKEN for q in seen)
    assert b'name="engine"' in seen[1].content and b"whisper" in seen[1].content
