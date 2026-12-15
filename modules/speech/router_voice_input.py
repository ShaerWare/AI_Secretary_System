"""Voice input in the chat: which engines are available and audio → text.

Registered in every deployment mode. On the workstation it recognises locally
(modules/speech/voice_input.py); on prod it relays to the workstation through
the tunnel (``LOCAL_ENGINE_REMOTE_URL`` + ``LOCAL_ENGINE_TOKEN``). The
``*-remote`` endpoints are the workstation side of that relay: 404 without a
configured token, 403 with a wrong one.
"""

import asyncio
import logging
from typing import Any

import httpx
from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile

from auth_manager import User, require_permission
from modules.llm import local_engines_remote as remote
from modules.speech import voice_input


logger = logging.getLogger(__name__)

router = APIRouter(prefix="/admin/stt", tags=["stt"])

REMOTE_TIMEOUT_S = 180.0

NOT_CONFIGURED = "распознавание речи не настроено"


def _none_available(error: str) -> dict[str, Any]:
    return {
        "vosk": {"available": False, "error": error},
        "whisper": {"available": False, "error": error},
    }


async def _remote_request(method: str, path: str, **kwargs: Any) -> httpx.Response:
    url = remote.remote_url()
    if not url:
        raise HTTPException(status_code=503, detail=NOT_CONFIGURED)
    try:
        async with httpx.AsyncClient(trust_env=False, timeout=REMOTE_TIMEOUT_S) as client:
            resp = await client.request(
                method,
                f"{url}/admin/stt{path}",
                headers={remote.TOKEN_HEADER: remote.token() or ""},
                **kwargs,
            )
    except httpx.HTTPError as e:
        raise HTTPException(
            status_code=503, detail="Локалка недоступна через туннель — распознавание выключено"
        ) from e
    if resp.status_code >= 400:
        is_json = resp.headers.get("content-type", "").startswith("application/json")
        detail = resp.json().get("detail") if is_json else resp.text[:200]
        raise HTTPException(status_code=resp.status_code, detail=detail or "ошибка локалки")
    return resp


async def _transcribe_here(content: bytes, engine: str, language: str) -> dict[str, Any]:
    status = voice_input.engines_status()
    if engine not in voice_input.ENGINES:
        raise HTTPException(status_code=400, detail=f"Неизвестный движок: {engine}")
    if not status[engine]["available"]:
        raise HTTPException(status_code=503, detail=f"{engine}: {status[engine]['error']}")
    try:
        return await asyncio.to_thread(voice_input.transcribe, content, engine, language)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        logger.exception("STT %s failed", engine)
        raise HTTPException(status_code=500, detail=f"{engine}: {e}") from e


async def _read_upload(file: UploadFile) -> bytes:
    content = await file.read()
    if len(content) > voice_input.MAX_AUDIO_BYTES:
        raise HTTPException(status_code=413, detail="Запись слишком длинная")
    return content


# ---------------------------------------------------------------- chat side


@router.get("/engines")
async def stt_engines(user: User = Depends(require_permission("chat", "view"))):
    """Engines the mic button can offer: {vosk: {available, error}, whisper: {...}, remote}."""
    if voice_input.here():
        return {**voice_input.engines_status(), "remote": False}
    if not remote.remote_url():
        return {**_none_available(NOT_CONFIGURED), "remote": False}
    try:
        resp = await _remote_request("GET", "/engines-remote")
    except HTTPException as e:
        return {**_none_available(str(e.detail)), "remote": True}
    return {**resp.json(), "remote": True}


@router.post("/transcribe")
async def stt_transcribe(
    file: UploadFile = File(...),
    engine: str = Form("vosk"),
    language: str = Form("ru"),
    user: User = Depends(require_permission("chat", "view")),
):
    """Recognise a browser recording (webm/ogg/mp4/wav) → {text, engine}."""
    content = await _read_upload(file)
    if voice_input.here():
        return await _transcribe_here(content, engine, language)
    resp = await _remote_request(
        "POST",
        "/transcribe-remote",
        files={"file": (file.filename or "audio", content, file.content_type or "audio/webm")},
        data={"engine": engine, "language": language},
    )
    return resp.json()


# ---------------------------------------------------------- workstation side


def _require_token(request: Request) -> None:
    if not voice_input.here() or not remote.token():
        raise HTTPException(status_code=404, detail="Not Found")
    if not remote.token_ok(request.headers.get(remote.TOKEN_HEADER)):
        raise HTTPException(status_code=403, detail="Forbidden")


@router.get("/engines-remote")
async def stt_engines_remote(request: Request):
    _require_token(request)
    return voice_input.engines_status()


@router.post("/transcribe-remote")
async def stt_transcribe_remote(
    request: Request,
    file: UploadFile = File(...),
    engine: str = Form("vosk"),
    language: str = Form("ru"),
):
    _require_token(request)
    content = await _read_upload(file)
    return await _transcribe_here(content, engine, language)
