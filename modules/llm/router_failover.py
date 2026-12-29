"""Failover settings for the admin, and the server's relay used by the workstation.

``/relay/v1`` is an OpenAI-compatible endpoint on the always-on server: a paired
workstation whose local model is down gets its answers from the server's cloud
provider. It exists only with ``FAILOVER_TOKEN`` set on a machine that is not
itself a workstation; otherwise it is a 404.
"""

import asyncio
import json
import logging
import time
from typing import Any, Iterator, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from auth_manager import User, require_permission
from modules.llm import failover
from modules.monitoring.service import audit_service


logger = logging.getLogger(__name__)

router = APIRouter(prefix="/admin/llm/failover", tags=["llm"])

RELAYED_PARAMS = ("temperature", "max_tokens", "top_p")


class FailoverSettings(BaseModel):
    enabled: bool
    backend: str = failover.AUTO  # "auto" | "server" | "cloud:<provider id>"


@router.get("")
async def get_failover(user: User = Depends(require_permission("llm", "view"))):
    return await failover.status()


@router.put("")
async def put_failover(
    request: FailoverSettings, user: User = Depends(require_permission("llm", "manage"))
):
    backend = request.backend or failover.AUTO
    if backend not in (failover.AUTO, failover.SERVER) and not backend.startswith("cloud:"):
        raise HTTPException(status_code=400, detail="backend: auto, server или cloud:<id>")
    if backend == failover.SERVER and not failover.server_url():
        raise HTTPException(status_code=400, detail="Сервер не подключён (FAILOVER_SERVER_URL)")
    await failover.save_settings(request.enabled, backend)
    await audit_service.log(
        action="update",
        resource="llm_failover",
        resource_id=backend,
        user_id=user.username,
        details={"enabled": request.enabled},
    )
    return await failover.status()


# ─── Relay (server side) ───────────────────────────────────────


def _require_token(request: Request) -> None:
    if failover.role() != "server":
        raise HTTPException(status_code=404, detail="Not Found")
    scheme, _, value = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() != "bearer" or not failover.token_ok(value.strip()):
        raise HTTPException(status_code=403, detail="Forbidden")


def _cloud_chain() -> list[Any]:
    from cloud_llm_service import CloudLLMService

    chain = []
    for cfg in failover.runtime.candidates:
        provider = CloudLLMService(cfg).provider
        provider.raise_failures = True
        chain.append(provider)
    return chain


def _chunk(delta: dict, model: str, finish: Optional[str] = None) -> str:
    payload = {
        "id": "failover",
        "object": "chat.completion.chunk",
        "created": int(time.time()),
        "model": model,
        "choices": [{"index": 0, "delta": delta, "finish_reason": finish}],
    }
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


class _Report:
    finish_reason: Optional[str] = None


def _sse(first: Any, rest: Iterator[Any], report: _Report, model: str) -> Iterator[str]:
    """Typed or plain chunks → OpenAI SSE. A failure half-way raises, which drops
    the connection: the workstation then knows the answer is unfinished."""

    def render(chunk: Any) -> str:
        if not isinstance(chunk, dict):
            return _chunk({"content": chunk}, model)
        if chunk.get("type") == "tool_calls":
            calls = [{**tc, "index": i} for i, tc in enumerate(chunk["tool_calls"])]
            return _chunk({"tool_calls": calls}, model)
        return _chunk({"content": chunk.get("content") or ""}, model)

    if first is not None:
        yield render(first)
    for chunk in rest:
        yield render(chunk)
    yield _chunk({}, model, report.finish_reason or "stop")
    yield "data: [DONE]\n\n"


@router.get("/relay/v1/models")
async def relay_models(request: Request):
    _require_token(request)
    return {
        "object": "list",
        "data": [{"id": "server-cloud", "object": "model", "owned_by": "ai-secretary"}],
    }


@router.post("/relay/v1/chat/completions")
async def relay_chat(request: Request):
    _require_token(request)
    body = await request.json()
    messages = body.get("messages")
    if not isinstance(messages, list) or not messages:
        raise HTTPException(status_code=400, detail="messages required")
    chain = await asyncio.to_thread(_cloud_chain)
    if not chain:
        raise HTTPException(status_code=503, detail="На сервере нет облачного провайдера")
    kwargs = {
        "tools": body.get("tools") or None,
        "params": {k: body[k] for k in RELAYED_PARAMS if body.get(k) is not None},
    }
    model = chain[0].model_name
    logger.info("Failover relay: отвечает %s", chain[0].provider_id)

    if body.get("stream"):
        report = _Report()
        chunks = failover.stream(chain, messages, report=report, **kwargs)
        try:
            # The status line must tell success from failure, so wait for the first chunk.
            first = await asyncio.to_thread(next, chunks, None)
        except failover.ProviderFailed as e:
            raise HTTPException(status_code=502, detail=str(e)) from e
        return StreamingResponse(
            _sse(first, chunks, report, model),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    try:
        result = await asyncio.to_thread(failover.run, chain, messages, **kwargs)
    except failover.ProviderFailed as e:
        raise HTTPException(status_code=502, detail=str(e)) from e
    message = result if isinstance(result, dict) else {"role": "assistant", "content": result}
    return {
        "id": "failover",
        "object": "chat.completion",
        "created": int(time.time()),
        "model": model,
        "choices": [
            {
                "index": 0,
                "message": message,
                "finish_reason": "tool_calls" if message.get("tool_calls") else "stop",
            }
        ],
    }
