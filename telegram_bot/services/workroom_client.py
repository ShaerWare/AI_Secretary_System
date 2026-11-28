"""HTTP client for the workroom API (`/admin/workroom/bot/{bot_id}/…`).

The orchestrator owns projects, chats, access and branching; the bot only
renders. Chat turns go through the ordinary session stream endpoint.
"""

import json
import logging
import time
from typing import Any, AsyncIterator, Optional

from ..config import get_bot_instance_id
from .llm_router import get_llm_router


logger = logging.getLogger(__name__)

ENABLED_TTL = 30.0
_enabled_cache: dict[str, Any] = {"at": 0.0, "value": False}


class WorkroomApiError(Exception):
    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status = status
        self.detail = detail


def bot_id() -> Optional[str]:
    return get_bot_instance_id()


async def _client():
    router = get_llm_router()
    return router, await router._get_client()


async def call(path: str, tg_user_id: int, **fields: Any) -> dict:
    """POST to the workroom API; raises WorkroomApiError on a non-2xx answer."""
    bid = bot_id()
    if not bid:
        raise WorkroomApiError(404, "BOT_INSTANCE_ID не задан")
    router, client = await _client()
    resp = await client.post(
        f"{router.orchestrator_url}/admin/workroom/bot/{bid}{path}",
        json={"tg_user_id": tg_user_id, **fields},
        timeout=30,
    )
    if resp.status_code >= 400:
        try:
            detail = resp.json().get("detail") or resp.text
        except ValueError:
            detail = resp.text
        raise WorkroomApiError(resp.status_code, str(detail))
    return resp.json()


async def is_enabled() -> bool:
    """Is the workroom switched on for this bot (cached for a few seconds)."""
    now = time.monotonic()
    if now - _enabled_cache["at"] < ENABLED_TTL:
        return bool(_enabled_cache["value"])
    value = False
    if bot_id():
        try:
            value = bool((await call("/me", 0)).get("enabled"))
        except Exception as e:
            # Orchestrator down → keep the last known mode instead of flipping
            # an internal bot into the public chat for a minute.
            logger.warning("workroom: enabled check failed: %s", e)
            value = bool(_enabled_cache["value"])
    _enabled_cache.update(at=now, value=value)
    return value


async def upload(session_id: str, data: bytes, filename: str, mime: str) -> dict:
    router, client = await _client()
    resp = await client.post(
        f"{router.orchestrator_url}/admin/chat/sessions/{session_id}/upload-image",
        files={"file": (filename, data, mime or "application/octet-stream")},
        timeout=180,
    )
    if resp.status_code >= 400:
        try:
            detail = resp.json().get("detail") or resp.text
        except ValueError:
            detail = resp.text
        raise WorkroomApiError(resp.status_code, str(detail))
    return resp.json()["image"]


async def stream(
    session_id: str,
    content: str,
    system_prompt: str,
    ids: dict[str, Optional[str]],
    image_ids: Optional[list[str]] = None,
) -> AsyncIterator[str]:
    """Stream one turn; fills ``ids`` with the saved user/assistant message ids."""
    router, client = await _client()
    payload: dict[str, Any] = {
        "content": content,
        "llm_override": {"llm_backend": router.default_backend, "system_prompt": system_prompt},
    }
    if image_ids:
        payload["image_ids"] = image_ids
    url = f"{router.orchestrator_url}/admin/chat/sessions/{session_id}/stream"
    async with client.stream("POST", url, json=payload, timeout=600) as resp:
        if resp.status_code >= 400:
            await resp.aread()
            yield f"Ошибка: {resp.status_code} {resp.text[:200]}"
            return
        async for line in resp.aiter_lines():
            if not line.startswith("data: "):
                continue
            data_str = line[6:]
            if data_str == "[DONE]":
                break
            try:
                data = json.loads(data_str)
            except json.JSONDecodeError:
                continue
            kind = data.get("type")
            if kind == "chunk" and data.get("content"):
                yield data["content"]
            elif kind == "user_message":
                ids["user"] = (data.get("message") or {}).get("id")
            elif kind == "assistant_message":
                ids["assistant"] = (data.get("message") or {}).get("id")
            elif kind == "error":
                yield f"\n\nОшибка: {data.get('content', 'неизвестная ошибка')}"
                break
