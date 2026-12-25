"""Voice input for the chat: browser recording → text, with Vosk or Whisper.

The browser records webm/opus (or mp4 on Safari); both engines want 16 kHz mono
WAV, so every upload goes through ffmpeg first. Whisper runs on the CPU
(faster-whisper int8): the workstation GPU belongs to the LLM (Strata/llama.cpp)
and must not be touched by speech recognition.

Prod (``DEPLOYMENT_MODE=cloud``) has neither engine nor ffmpeg; it relays the
audio to the workstation through the widget tunnel, with the same shared secret
as local-engine control (``LOCAL_ENGINE_TOKEN``, see modules/llm/local_engines_remote.py).

Nothing heavy is imported at module level — this module is loaded on prod too.
"""

from __future__ import annotations

import importlib.util
import logging
import os
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path
from typing import Any, Optional


logger = logging.getLogger(__name__)

ENGINES = ("vosk", "whisper")
MAX_AUDIO_BYTES = 25 * 1024 * 1024
FFMPEG_TIMEOUT_S = 60

_vosk: Any = None
_vosk_error: Optional[str] = None
_vosk_lock = threading.Lock()
_whisper: Any = None
_whisper_error: Optional[str] = None
_whisper_lock = threading.Lock()


def here() -> bool:
    """Engines run on this machine (not a cloud install)."""
    return os.getenv("DEPLOYMENT_MODE", "full").lower() != "cloud"


def whisper_model_size() -> str:
    return os.getenv("STT_WHISPER_MODEL", "small").strip() or "small"


def _whisper_threads() -> int:
    raw = os.getenv("STT_WHISPER_THREADS", "").strip()
    if raw.isdigit() and int(raw) > 0:
        return int(raw)
    return max(1, min(8, (os.cpu_count() or 2) // 2))


def _has_module(name: str) -> bool:
    return importlib.util.find_spec(name) is not None


def _vosk_model_present() -> bool:
    models = Path("models/vosk")
    return models.is_dir() and any(p.is_dir() and "model" in p.name for p in models.iterdir())


def engines_status() -> dict[str, Any]:
    """What this machine can recognise with. Cheap: does not load any model."""
    ffmpeg = shutil.which("ffmpeg") is not None
    vosk_ok = ffmpeg and _has_module("vosk") and _vosk_model_present() and _vosk_error is None
    whisper_ok = ffmpeg and _has_module("faster_whisper") and _whisper_error is None
    reason = None if ffmpeg else "ffmpeg не установлен"
    return {
        "vosk": {
            "available": vosk_ok,
            "error": reason or _vosk_error or (None if vosk_ok else "модель Vosk не найдена"),
        },
        "whisper": {
            "available": whisper_ok,
            "model": whisper_model_size(),
            "device": "cpu",
            "loaded": _whisper is not None,
            "error": reason
            or _whisper_error
            or (None if whisper_ok else "faster-whisper не установлен"),
        },
    }


def _get_vosk() -> Any:
    global _vosk, _vosk_error
    if _vosk is None:
        from stt_service import VoskSTTService

        try:
            _vosk = VoskSTTService(language="ru", model_size="small")
        except Exception as e:
            _vosk_error = str(e)
            raise
    return _vosk


def _get_whisper() -> Any:
    global _whisper, _whisper_error
    if _whisper is None:
        from stt_service import WhisperSTTService

        try:
            # CPU only: the GPU is taken by the local LLM.
            _whisper = WhisperSTTService(
                model_size=whisper_model_size(),
                device="cpu",
                cpu_threads=_whisper_threads(),
            )
        except Exception as e:
            _whisper_error = str(e)
            raise
    return _whisper


def to_wav16k(src: str, dst: str) -> None:
    """Any browser recording → 16 kHz mono 16-bit WAV."""
    proc = subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-loglevel",
            "error",
            "-y",
            "-i",
            src,
            "-ar",
            "16000",
            "-ac",
            "1",
            "-sample_fmt",
            "s16",
            "-f",
            "wav",
            dst,
        ],
        capture_output=True,
        timeout=FFMPEG_TIMEOUT_S,
        check=False,
    )
    if proc.returncode != 0:
        err = proc.stderr.decode(errors="replace").strip()[-300:]
        raise ValueError(f"не удалось прочитать аудио: {err or 'ffmpeg error'}")


def transcribe(content: bytes, engine: str, language: str = "ru") -> dict[str, Any]:
    """Blocking: call it via ``asyncio.to_thread``."""
    if engine not in ENGINES:
        raise ValueError(f"неизвестный движок: {engine}")
    if not content:
        raise ValueError("пустая запись")
    with tempfile.TemporaryDirectory(prefix="stt-") as tmp:
        src = str(Path(tmp) / "in.bin")
        wav = str(Path(tmp) / "in.wav")
        Path(src).write_bytes(content)
        to_wav16k(src, wav)
        if engine == "vosk":
            # One shared KaldiRecognizer, reset per call — serialise.
            with _vosk_lock:
                result = _get_vosk().transcribe(wav, language)
        else:
            with _whisper_lock:
                result = _get_whisper().transcribe(wav, language)
    return {"text": (result.get("text") or "").strip(), "engine": engine}


def transcribe_file_segments(
    path: str, engine: Optional[str] = None, language: str = "ru"
) -> tuple[list[dict[str, Any]], str]:
    """A recording on disk → timed segments ``[{start, end, text}]`` and the engine used.

    Blocking: call it via ``asyncio.to_thread``. Whisper (CPU) when available —
    it gives timings; Vosk gives one untimed segment. Used for phone-call
    recordings (modules/telephony/call_analysis.py).
    """
    status = engines_status()
    if engine is None:
        engine = "whisper" if status["whisper"]["available"] else "vosk"
    if not status[engine]["available"]:
        raise ValueError(f"распознавание {engine} недоступно: {status[engine]['error']}")
    with tempfile.TemporaryDirectory(prefix="stt-") as tmp:
        wav = str(Path(tmp) / "in.wav")
        to_wav16k(path, wav)
        if engine == "vosk":
            with _vosk_lock:
                result = _get_vosk().transcribe(wav, language)
            text = (result.get("text") or "").strip()
            return ([{"start": 0.0, "end": 0.0, "text": text}] if text else []), engine
        with _whisper_lock:
            result = _get_whisper().transcribe(wav, language)
    segments = [
        {
            "start": float(s.get("start") or 0.0),
            "end": float(s.get("end") or 0.0),
            "text": str(s.get("text") or "").strip(),
        }
        for s in result.get("segments") or []
    ]
    return [s for s in segments if s["text"]], engine
