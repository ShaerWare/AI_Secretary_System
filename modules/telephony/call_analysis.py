"""After a phone call: recording → transcript → summary → КП when the client hinted at one.

Flow (starts the moment the call is hung up):

1. ``GSMVoiceCallService`` saves the stereo WAV (left = client, right = us) and
   calls :meth:`CallAnalysisService.on_recording`.
2. The call goes into an in-process queue; the ``gsm-call-analysis`` worker
   (TaskRegistry) takes calls one by one — Whisper on the CPU is heavy, two at
   once would only slow both down.
3. Each track is transcribed separately, so «Клиент» / «Мы» come from the
   channel, not from guessing. Segments are merged by time into a dialogue.
4. One LLM call writes the summary and says whether the client needs a
   commercial offer (hints count: «скиньте цены», «посчитайте», «сколько будет
   стоить 20 штук»). The regex the chat uses (``KP_REQUEST_RE``) also counts.
5. КП needed → the same extraction and catalog matching as the WhatsApp flow
   (``modules/kp/extract.py``). With the PIM connected and auto-draft on, a
   DRAFT is created — a manager approves every send (invariant). Without the
   PIM the matched positions stay on the call as a proposal.

Rows that were mid-way when the process stopped are re-queued on startup.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from sqlalchemy import select

from db.database import AsyncSessionLocal
from db.retry import retry_on_busy
from modules.telephony.models import (
    ANALYSIS_DONE,
    ANALYSIS_FAILED,
    ANALYSIS_PENDING,
    ANALYSIS_SUMMARIZING,
    ANALYSIS_TRANSCRIBING,
    GSMCallAnalysis,
    GSMCallLog,
)


logger = logging.getLogger(__name__)

SPEAKER_LABELS = {"client": "Клиент", "us": "Мы"}
# Adjacent segments of one speaker closer than this become one replica.
MERGE_GAP_S = 1.5
# The summary prompt sees at most this much of the dialogue.
MAX_PROMPT_CHARS = 12000
MAX_SUMMARY_CHARS = 2000
# Whisper's known hallucinations on silence/noise (Russian subtitles corpora).
_HALLUCINATION_RE = re.compile(
    r"субтитр|продолжение следует|спасибо за просмотр|подписывайтесь|редактор\s+\w+\s+\w+$",
    re.IGNORECASE,
)

_SUMMARY_SYSTEM = """Ты анализируешь расшифровку телефонного разговора компании с клиентом
(компания продаёт электротехнику). Расшифровка автоматическая — в ней бывают ошибки
распознавания; «Клиент» — собеседник, «Мы» — сотрудник или ассистент компании.

Верни СТРОГО JSON без markdown и пояснений:
{"summary": "", "kp_needed": false, "kp_reason": ""}

Правила:
- summary — краткое резюме для менеджера, 3–7 пунктов, каждый с новой строки,
  начинается с «• »: кто звонил и зачем, что именно нужно (товары, количества,
  объект, сроки), о чём договорились, следующие шаги и кто их делает.
- Цены, наличие и сроки поставки пиши только если их прямо назвали в разговоре.
  Ничего не выдумывай.
- kp_needed — true, если клиенту нужно подготовить коммерческое предложение:
  он прямо просит КП/счёт/расчёт ИЛИ намекает — спрашивает цену на конкретные
  позиции и количества, просит «посчитать», «скинуть цены», «прислать
  предложение», договорились «отправить на почту/вотсап», сравнивает с
  предложением конкурента. Просто справка, жалоба, сервис, ошибочный звонок —
  false.
- kp_reason — одно предложение: почему КП нужно (цитата или пересказ намёка).
  Пусто, если kp_needed = false.
- Только JSON."""

_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.MULTILINE)


class CallAnalysisError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


# ─── Pure helpers (unit-tested) ───────────────────────────────


def merge_segments(per_speaker: dict[str, list[dict]]) -> list[dict[str, Any]]:
    """``{"client": [seg], "us": [seg]}`` → one dialogue ordered by time.

    Consecutive segments of the same speaker with a short pause are glued into
    one replica; Whisper's subtitle hallucinations are dropped.
    """
    flat: list[dict[str, Any]] = []
    for speaker, segments in per_speaker.items():
        for seg in segments:
            text = str(seg.get("text") or "").strip()
            if not text or _HALLUCINATION_RE.search(text):
                continue
            flat.append(
                {
                    "speaker": speaker,
                    "start": round(float(seg.get("start") or 0.0), 2),
                    "end": round(float(seg.get("end") or 0.0), 2),
                    "text": text,
                }
            )
    flat.sort(key=lambda s: (s["start"], s["speaker"]))
    merged: list[dict[str, Any]] = []
    for seg in flat:
        last = merged[-1] if merged else None
        if last and last["speaker"] == seg["speaker"] and seg["start"] - last["end"] <= MERGE_GAP_S:
            last["text"] = f"{last['text']} {seg['text']}"
            last["end"] = max(last["end"], seg["end"])
        else:
            merged.append(dict(seg))
    return merged


def dialogue_text(transcript: list[dict], max_chars: int = MAX_PROMPT_CHARS) -> str:
    """Transcript → «Клиент: …» lines (the tail is kept when too long)."""
    lines = [
        f"{SPEAKER_LABELS.get(s.get('speaker', ''), 'Клиент')}: {s.get('text', '')}"
        for s in transcript
        if (s.get("text") or "").strip()
    ]
    text = "\n".join(lines)
    return text[-max_chars:] if len(text) > max_chars else text


def transcript_as_messages(transcript: list[dict]) -> list[dict]:
    """For ``modules/kp/extract.py``: client → user, us → assistant."""
    return [
        {"role": "user" if s.get("speaker") != "us" else "assistant", "content": s["text"]}
        for s in transcript
        if (s.get("text") or "").strip()
    ]


def parse_summary(raw: Any) -> Optional[dict[str, Any]]:
    """LLM answer → {summary, kp_needed, kp_reason}; None when unusable."""
    if isinstance(raw, dict):
        raw = raw.get("content", "")
    text = _FENCE_RE.sub("", str(raw or "").strip()).strip()
    if not text.startswith("{"):
        start, end = text.find("{"), text.rfind("}")
        if start < 0 or end <= start:
            return None
        text = text[start : end + 1]
    try:
        data = json.loads(text)
    except (ValueError, TypeError):
        return None
    if not isinstance(data, dict):
        return None
    summary = str(data.get("summary") or "").strip()[:MAX_SUMMARY_CHARS]
    if not summary:
        return None
    needed = data.get("kp_needed")
    if isinstance(needed, str):
        needed = needed.strip().lower() in ("true", "yes", "да", "1")
    return {
        "summary": summary,
        "kp_needed": bool(needed),
        "kp_reason": str(data.get("kp_reason") or "").strip()[:500],
    }


def client_phone(number: Optional[str]) -> str:
    """Caller ID → digits for the КП (KZ/RU «8XXXXXXXXXX» → «7XXXXXXXXXX»)."""
    digits = re.sub(r"\D", "", number or "")
    if len(digits) == 11 and digits.startswith("8"):
        digits = "7" + digits[1:]
    return digits if len(digits) >= 10 else ""


def transcribe_recording(path: str) -> tuple[list[dict[str, Any]], str]:
    """Stereo call WAV → merged dialogue + engine. Blocking (Whisper on CPU).

    Each track is cut into speech regions and every region is recognised on
    its own: the replica's time comes from the recording (Whisper's own
    timestamps drift to the start of a mostly silent track).
    """
    from app.services.gsm_call_recorder import read_mono, speech_regions, split_channels, write_mono
    from modules.speech.voice_input import transcribe_file_segments

    per_speaker: dict[str, list[dict]] = {}
    engine = ""
    with tempfile.TemporaryDirectory(prefix="gsm-call-") as tmp:
        tracks = split_channels(Path(path), Path(tmp))
        for speaker, track in tracks.items():
            samples, rate = read_mono(track)
            segments = []
            for i, (start, end) in enumerate(speech_regions(samples, rate)):
                piece = Path(tmp) / f"{speaker}-{i}.wav"
                write_mono(piece, samples[int(start * rate) : int(end * rate)], rate)
                parts, engine = transcribe_file_segments(str(piece))
                text = " ".join(p["text"] for p in parts).strip()
                if text:
                    segments.append({"start": start, "end": end, "text": text})
            per_speaker[speaker] = segments
    return merge_segments(per_speaker), engine


# ─── Service ──────────────────────────────────────────────────


class CallAnalysisService:
    def __init__(self) -> None:
        self._queue: asyncio.Queue[str] = asyncio.Queue()
        self._queued: set[str] = set()
        self._running: Optional[str] = None
        self.enabled = True  # gsm_config.analyze_calls
        self.kp_auto_draft = True  # gsm_config.kp_auto_draft_calls

    # ── DB ──

    async def get(self, call_id: str) -> Optional[dict[str, Any]]:
        async with AsyncSessionLocal() as session:
            row = await session.get(GSMCallAnalysis, call_id)
            return row.to_dict() if row else None

    async def briefs(self, call_ids: list[str]) -> dict[str, dict[str, Any]]:
        if not call_ids:
            return {}
        async with AsyncSessionLocal() as session:
            rows = await session.scalars(
                select(GSMCallAnalysis).where(GSMCallAnalysis.call_id.in_(call_ids))
            )
            return {r.call_id: r.brief() for r in rows}

    @retry_on_busy()
    async def _save(self, call_id: str, **fields: Any) -> None:
        async with AsyncSessionLocal() as session:
            row = await session.get(GSMCallAnalysis, call_id)
            if row is None:
                row = GSMCallAnalysis(call_id=call_id, created_at=datetime.utcnow())
                session.add(row)
            for key, value in fields.items():
                setattr(row, key, value)
            row.updated_at = datetime.utcnow()
            await session.commit()

    @retry_on_busy()
    async def _set_recording(self, call_id: str, path: Path) -> None:
        async with AsyncSessionLocal() as session:
            call = await session.get(GSMCallLog, call_id)
            if call is not None:
                call.audio_file_path = str(path)
                await session.commit()

    async def _call(self, call_id: str) -> dict[str, Any]:
        async with AsyncSessionLocal() as session:
            call = await session.get(GSMCallLog, call_id)
            if call is None:
                raise CallAnalysisError("Звонок не найден", 404)
            data = call.to_dict()
            data["audio_file_path"] = call.audio_file_path
            return data

    # ── Queue ──

    async def on_recording(self, call_id: str, path: Path, duration_s: float = 0.0) -> None:
        """Hang-up hook from the voice call service: remember the file, queue the call."""
        await self._set_recording(call_id, path)
        if not self.enabled:
            logger.info("📼 Call %s recorded; analysis is off in GSM settings", call_id)
            return
        await self._save(call_id, status=ANALYSIS_PENDING, error=None)
        self.enqueue(call_id)

    def enqueue(self, call_id: str) -> bool:
        if call_id in self._queued or call_id == self._running:
            return False
        self._queued.add(call_id)
        self._queue.put_nowait(call_id)
        return True

    def queue_state(self) -> dict[str, Any]:
        return {"running": self._running, "queued": len(self._queued)}

    async def requeue_unfinished(self) -> int:
        """Startup: calls cut off mid-analysis by a restart go back into the queue."""
        async with AsyncSessionLocal() as session:
            ids = list(
                await session.scalars(
                    select(GSMCallAnalysis.call_id).where(
                        GSMCallAnalysis.status.in_(
                            (ANALYSIS_PENDING, ANALYSIS_TRANSCRIBING, ANALYSIS_SUMMARIZING)
                        )
                    )
                )
            )
        return sum(1 for cid in ids if self.enqueue(cid))

    async def worker(self) -> None:
        """TaskRegistry task ``gsm-call-analysis``: process the queue forever."""
        try:
            n = await self.requeue_unfinished()
            if n:
                logger.info("📼 Call analysis: %s unfinished call(s) re-queued", n)
        except Exception as e:
            logger.warning("Call analysis: requeue failed: %s", e)
        while True:
            call_id = await self._queue.get()
            self._queued.discard(call_id)
            self._running = call_id
            try:
                await self.analyze(call_id)
            except Exception:
                logger.exception("Call analysis failed for %s", call_id)
            finally:
                self._running = None

    # ── Steps ──

    async def analyze(self, call_id: str) -> None:
        """Transcribe the recording, then summarise (and maybe draft a КП)."""
        try:
            call = await self._call(call_id)
            path = call.get("audio_file_path")
            if not path or not Path(path).is_file():
                raise CallAnalysisError("Файл записи не найден")
            await self._save(call_id, status=ANALYSIS_TRANSCRIBING, error=None)
            logger.info("📝 Transcribing call %s (%s)", call_id, path)
            transcript, engine = await asyncio.to_thread(transcribe_recording, path)
            preview = dialogue_text(transcript, max_chars=10**6)[:500] or None
            await self._save(call_id, transcript=transcript, stt_engine=engine)
            await self._set_preview(call_id, preview)
            if not transcript:
                await self._save(
                    call_id,
                    status=ANALYSIS_DONE,
                    summary="Речь в записи не распознана.",
                    kp_needed=False,
                )
                return
            await self.summarize(call_id, auto_kp=True)
        except CallAnalysisError as e:
            await self._save(call_id, status=ANALYSIS_FAILED, error=str(e))
        except Exception as e:
            logger.exception("Call %s: analysis error", call_id)
            await self._save(call_id, status=ANALYSIS_FAILED, error=str(e)[:500])

    @retry_on_busy()
    async def _set_preview(self, call_id: str, preview: Optional[str]) -> None:
        async with AsyncSessionLocal() as session:
            call = await session.get(GSMCallLog, call_id)
            if call is not None:
                call.transcript_preview = preview
                await session.commit()

    def _llm(self):
        from app.dependencies import get_container

        llm = getattr(get_container(), "llm_service", None)
        if llm is None:
            raise CallAnalysisError("LLM не подключена — саммари сделать нечем", 503)
        return llm

    async def summarize(self, call_id: str, auto_kp: bool = False) -> dict[str, Any]:
        """Summary + КП intent from the saved transcript. Returns the analysis."""
        analysis = await self.get(call_id)
        transcript = (analysis or {}).get("transcript") or []
        if not transcript:
            raise CallAnalysisError("Сначала нужна расшифровка разговора", 409)
        await self._save(call_id, status=ANALYSIS_SUMMARIZING, error=None)
        try:
            llm = self._llm()
            dialogue = dialogue_text(transcript)
            prompt = [
                {"role": "system", "content": _SUMMARY_SYSTEM},
                {"role": "user", "content": dialogue},
            ]
            raw = await asyncio.to_thread(llm.generate_response_from_messages, prompt, stream=False)
            result = parse_summary(raw)
            if result is None:
                raise CallAnalysisError("Модель не вернула саммари — попробуйте ещё раз", 502)
            from modules.kp.extract import is_kp_request

            client_said = " ".join(s["text"] for s in transcript if s.get("speaker") != "us")
            kp_needed = result["kp_needed"] or is_kp_request(client_said)
            reason = result["kp_reason"]
            if kp_needed and not reason:
                reason = "Клиент упомянул КП/счёт/расчёт"
            await self._save(
                call_id,
                status=ANALYSIS_DONE,
                summary=result["summary"],
                kp_needed=kp_needed,
                kp_reason=reason or None,
            )
        except CallAnalysisError as e:
            await self._save(call_id, status=ANALYSIS_FAILED, error=str(e))
            raise
        except Exception as e:
            await self._save(call_id, status=ANALYSIS_FAILED, error=str(e)[:500])
            raise CallAnalysisError(f"Саммари не получилось: {e}", 502) from e

        if kp_needed and auto_kp:
            await self._auto_kp(call_id, llm)
        return await self.get(call_id) or {}

    async def prepare_kp(self, call_id: str, llm=None) -> dict[str, Any]:
        """What the client asked for, matched to the catalog (no PIM involved)."""
        from modules.kp.extract import extract_request, resolve_items
        from modules.procurement.catalogs import sources_for_dialogue

        analysis = await self.get(call_id)
        transcript = (analysis or {}).get("transcript") or []
        if not transcript:
            raise CallAnalysisError("Сначала нужна расшифровка разговора", 409)
        llm = llm or self._llm()
        request = await extract_request(llm, transcript_as_messages(transcript), max_turns=80)
        if not request or not request["items"]:
            raise CallAnalysisError("В разговоре не нашлось позиций для КП", 422)
        sources = await sources_for_dialogue(None)
        priced, flags = await resolve_items(
            request["items"], **({"sources": sources} if sources else {})
        )
        proposal = {
            "customer": request["customer"],
            "requested": request["items"],
            "items": priced,
            "flags": flags,
            "request_number": request["request_number"],
            "summary": request.get("summary") or "",
        }
        await self._save(call_id, kp_request=proposal, kp_needed=True)
        return proposal

    async def _auto_kp(self, call_id: str, llm) -> None:
        """КП hinted at → match positions; draft it when the PIM and settings allow."""
        try:
            proposal = await self.prepare_kp(call_id, llm)
        except CallAnalysisError as e:
            logger.info("Call %s: КП not prepared: %s", call_id, e)
            return
        except Exception:
            logger.exception("Call %s: КП preparation failed", call_id)
            return
        from modules.kp.service import kp_service

        if not (self.kp_auto_draft and proposal["items"] and await kp_service.provider()):
            return
        if not (await kp_service.get_settings())["auto_draft"]:
            return
        try:
            await self.create_kp(call_id, created_by="assistant", origin="assistant")
        except Exception as e:
            logger.info("Call %s: КП auto-draft skipped: %s", call_id, e)

    async def create_kp(
        self,
        call_id: str,
        created_by: str,
        origin: str = "manual",
        overrides: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        """Draft a КП in the PIM from the call (a human approves the send)."""
        from modules.kp.service import KpError, kp_service

        overrides = overrides or {}
        analysis = await self.get(call_id) or {}
        if analysis.get("kp_quote_id"):
            try:
                existing = await kp_service.get_quote(int(analysis["kp_quote_id"]))
                if existing["status"] not in ("rejected", "superseded"):
                    raise CallAnalysisError(f"По звонку уже есть КП {existing['number']}", 409)
            except KpError:
                pass
        proposal = analysis.get("kp_request") or await self.prepare_kp(call_id)
        items = overrides.get("items") or proposal.get("items") or []
        if not items:
            raise CallAnalysisError(
                "Ни одна позиция не нашлась в каталоге с ценой: "
                + "; ".join(proposal.get("flags") or []),
                422,
            )
        call = await self._call(call_id)
        phone = client_phone(call.get("caller_number"))
        customer = dict(proposal.get("customer") or {})
        customer.update({k: v for k, v in (overrides.get("customer") or {}).items() if v})
        customer = {k: v for k, v in customer.items() if v}
        if phone and not customer.get("phone"):
            customer["phone"] = phone
        if not customer.get("name"):
            customer["name"] = f"Клиент +{phone}" if phone else "Клиент (звонок)"

        settings = await kp_service.get_settings()
        instance_id = settings.get("followup_instance_id") or ""
        delivery = overrides.get("delivery") or ("whatsapp" if (instance_id and phone) else "link")
        started = (call.get("started_at") or "")[:16].replace("T", " ")
        data = {
            "customer": customer,
            "items": items,
            "flags": proposal.get("flags") or [],
            "delivery": delivery,
            "channel_instance_id": overrides.get("channel_instance_id") or instance_id,
            "target": overrides.get("target") or phone,
            "email": overrides.get("email") or customer.get("email") or "",
            "request_number": proposal.get("request_number") or "",
            "summary": proposal.get("summary") or analysis.get("summary") or "",
            "note": f"По телефонному звонку {call.get('caller_number')} от {started} UTC",
        }
        try:
            quote = await kp_service.create_quote(data, created_by=created_by, origin=origin)
        except KpError as e:
            raise CallAnalysisError(str(e), e.status_code) from e
        await self._save(call_id, kp_quote_id=quote["id"], kp_needed=True)
        logger.info("Call %s: КП %s drafted (%s)", call_id, quote.get("number"), created_by)
        return quote

    async def details(self, call_id: str) -> dict[str, Any]:
        """Everything the call card in the admin panel shows."""
        call = await self._call(call_id)
        path = call.pop("audio_file_path", None)
        call["has_recording"] = bool(path and Path(path).is_file())
        analysis = await self.get(call_id)
        quote = None
        if analysis and analysis.get("kp_quote_id"):
            from modules.kp.service import KpError, kp_service

            try:
                quote = await kp_service.get_quote(int(analysis["kp_quote_id"]))
            except KpError:
                quote = None
        from modules.kp.service import kp_service as kp

        return {
            "call": call,
            "analysis": analysis,
            "quote": quote,
            "kp_ready": bool(await kp.provider()),
            "queue": self.queue_state(),
        }

    async def recording_path(self, call_id: str) -> Path:
        call = await self._call(call_id)
        path = call.get("audio_file_path")
        if not path or not Path(path).is_file():
            raise CallAnalysisError("Записи этого звонка нет", 404)
        return Path(path)


call_analysis_service = CallAnalysisService()
