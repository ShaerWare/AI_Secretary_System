"""LLMRouter recovers when its cached orchestrator session is gone.

The bot caches the orchestrator session id per conversation. If that session
no longer exists (deleted, or a write lost in the DB), the stream endpoint
answers 404 — and before this fix every later message hit the same dead id.
"""

import httpx

from telegram_bot.services.llm_router import LLMBackend, LLMRouter


def _router_with(handler) -> LLMRouter:
    router = LLMRouter(orchestrator_url="http://orch", instance_id="bot1")
    router._http_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return router


async def _collect(router: LLMRouter, **kwargs) -> str:
    out = []
    async for chunk in router.generate_stream(
        [{"role": "user", "content": "hi"}], backend=LLMBackend.QWEN, **kwargs
    ):
        out.append(chunk)
    return "".join(out)


SSE_OK = 'data: {"type": "chunk", "content": "hello"}\n\ndata: [DONE]\n\n'


async def test_dead_cached_session_is_recreated_and_retried():
    created: list[str] = []
    streamed: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if request.method == "POST" and path == "/admin/chat/sessions":
            new_id = f"chat_new{len(created)}"
            created.append(new_id)
            return httpx.Response(200, json={"session": {"id": new_id}})
        if request.method == "GET" and path.startswith("/admin/chat/sessions/"):
            return httpx.Response(404)
        if path.endswith("/stream"):
            sid = path.split("/")[-2]
            streamed.append(sid)
            if sid == "chat_dead":
                return httpx.Response(404, json={"detail": "Session not found"})
            return httpx.Response(200, text=SSE_OK)
        return httpx.Response(500)

    router = _router_with(handler)
    router._session_map["tg-1-abc"] = "chat_dead"

    text = await _collect(router, session_id="tg-1-abc", user_id=1)

    assert text == "hello"
    assert streamed == ["chat_dead", "chat_new0"]
    assert router._session_map["tg-1-abc"] == "chat_new0"


async def test_second_404_is_reported_not_looped():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST" and request.url.path == "/admin/chat/sessions":
            return httpx.Response(200, json={"session": {"id": "chat_x"}})
        if request.method == "GET":
            return httpx.Response(404)
        return httpx.Response(404)

    router = _router_with(handler)
    text = await _collect(router, session_id="tg-1-abc", user_id=1)

    assert text.startswith("Error:") and "404" in text


async def test_healthy_session_streams_once():
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(f"{request.method} {request.url.path}")
        if request.method == "POST" and request.url.path == "/admin/chat/sessions":
            return httpx.Response(200, json={"session": {"id": "chat_ok"}})
        if request.method == "GET":
            return httpx.Response(404)
        return httpx.Response(200, text=SSE_OK)

    router = _router_with(handler)
    assert await _collect(router, session_id="tg-1-abc", user_id=1) == "hello"
    assert calls.count("POST /admin/chat/sessions/chat_ok/stream") == 1
