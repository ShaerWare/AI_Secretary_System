"""Local model unavailable → a cloud model answers, within the same request.

Applies to every ``CloudLLMService`` built on a local engine (``llamacpp`` /
``strata``): web chat, widgets, bots, email, client cards. Three parts:

- **Health** — task ``local-llm-probe`` asks each local engine for ``/models``
  every few seconds, so a request made after the engine went away goes to the
  cloud at once, without trying the dead engine first.
- **Guard** (:func:`run`, :func:`stream`) — a request already in flight is
  abandoned when the engine is declared down (a powered-off workstation leaves
  the tunnel's socket open and silent) and re-asked in the cloud. An answer
  that broke off half-way is continued, not restarted.
- **Candidates** — who answers instead. On the server: its own cloud provider.
  On the workstation: the *server's* cloud provider over HTTPS
  (``FAILOVER_SERVER_URL`` + ``FAILOVER_TOKEN``), then the workstation's own.

Off unless ``FAILOVER_TOKEN`` is set or the switch in the admin is on: a local
model is often chosen precisely so that dialogues do not leave the machine.
See docs/arch/failover.md.
"""

from __future__ import annotations

import asyncio
import hmac
import logging
import os
import queue
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Iterable, Iterator, Optional

import httpx


logger = logging.getLogger(__name__)

CONFIG_KEY = "llm_failover"
AUTO = "auto"
SERVER = "server"
MIN_TOKEN_LEN = 32
RELAY_PATH = "/admin/llm/failover/relay/v1"
RELAY_ID = "server-relay"

PROBE_INTERVAL = 3
PROBE_TIMEOUT = 2.0
# A refused connection is certain; silence may be a busy engine or a slow tunnel.
SILENT_PROBES_TO_DOWN = 3
PROBES_TO_UP = 2
# Verdict «down» is trusted only while the probe task keeps confirming it.
VERDICT_TTL = 60.0
CANDIDATES_TTL = 15.0

APOLOGY = "Извините, произошла техническая ошибка."
CONTINUE_PROMPT = (
    "Продолжи ровно с того места, где оборвался твой предыдущий ответ. "
    "Не повторяй уже написанное, без вступлений и пояснений — только продолжение текста."
)


class ProviderFailed(Exception):
    """A provider could not answer. ``unavailable`` — it is down, not just unhappy."""

    def __init__(self, message: str, unavailable: bool = False):
        super().__init__(message)
        self.unavailable = unavailable


# ---------------------------------------------------------------- pairing of the two machines


def token() -> Optional[str]:
    value = os.getenv("FAILOVER_TOKEN", "").strip()
    return value if len(value) >= MIN_TOKEN_LEN else None


def token_ok(presented: Optional[str]) -> bool:
    expected = token()
    return bool(
        expected and presented and hmac.compare_digest(presented.encode(), expected.encode())
    )


def server_url() -> Optional[str]:
    """The always-on server, as the workstation sees it. Set on the workstation only."""
    url = os.getenv("FAILOVER_SERVER_URL", "").strip().rstrip("/")
    return url if url and token() else None


def role() -> Optional[str]:
    """``workstation`` | ``server`` | None (a single, unpaired install)."""
    if server_url():
        return "workstation"
    return "server" if token() else None


# ---------------------------------------------------------------- engine health


@dataclass
class EngineHealth:
    up: Optional[bool] = None  # None — not probed yet
    silent: int = 0
    good: int = 0
    checked_at: float = 0.0
    changed_at: float = 0.0
    error: Optional[str] = None


_health: dict[str, EngineHealth] = {}
_health_lock = threading.Lock()


def _key(base_url: str) -> str:
    return (base_url or "").rstrip("/")


def health(base_url: str) -> EngineHealth:
    with _health_lock:
        return _health.setdefault(_key(base_url), EngineHealth())


def _set(h: EngineHealth, up: bool, base_url: str, error: Optional[str] = None) -> None:
    if h.up is not up:
        h.changed_at = time.time()
        if up:
            logger.info("✅ Локальная модель снова отвечает: %s", base_url)
        else:
            logger.warning("⚠️ Локальная модель недоступна (%s): %s", base_url, error)
    h.up, h.error = up, error


def mark_down(base_url: str, error: str) -> None:
    h = health(base_url)
    with _health_lock:
        h.good, h.checked_at = 0, time.monotonic()
        _set(h, False, base_url, error)


def record_probe(base_url: str, ok: bool, *, refused: bool = False, error: str = "") -> None:
    h = health(base_url)
    with _health_lock:
        h.checked_at = time.monotonic()
        if ok:
            h.silent = 0
            h.good += 1
            if h.up is None or h.good >= PROBES_TO_UP:
                _set(h, True, base_url)
            return
        h.good = 0
        h.silent += 1
        if refused or h.silent >= SILENT_PROBES_TO_DOWN:
            _set(h, False, base_url, error)


def is_down(base_url: str) -> bool:
    h = health(base_url)
    return h.up is False and time.monotonic() - h.checked_at < VERDICT_TTL


async def probe(client: httpx.AsyncClient, base_url: str) -> None:
    for _ in range(SILENT_PROBES_TO_DOWN):
        try:
            resp = await client.get(f"{_key(base_url)}/models")
        except (httpx.ConnectError, httpx.RemoteProtocolError, httpx.ReadError) as e:
            # Nobody listens, or the tunnel's far end closed the connection.
            record_probe(base_url, False, refused=True, error=str(e) or type(e).__name__)
            return
        except httpx.HTTPError as e:
            record_probe(base_url, False, error=f"нет ответа ({type(e).__name__})")
            if health(base_url).up is False:
                return
            continue  # re-ask at once instead of waiting for the next tick
        ok = resp.status_code in (200, 401, 403)
        record_probe(base_url, ok, refused=not ok, error=f"HTTP {resp.status_code}")
        return


# ---------------------------------------------------------------- candidates


@dataclass
class _Runtime:
    enabled: bool = False
    backend: str = AUTO
    candidates: list[dict[str, Any]] = field(default_factory=list)
    local_urls: list[str] = field(default_factory=list)
    refreshed_at: float = 0.0


runtime = _Runtime()


def relay_config() -> Optional[dict[str, Any]]:
    url = server_url()
    if not url:
        return None
    return {
        "id": RELAY_ID,
        "name": "Облачный ИИ сервера",
        "provider_type": "custom",
        "api_key": token(),
        "base_url": url + RELAY_PATH,
        "model_name": "server-cloud",
        # The server's Claude bridge may think for minutes and buffers tool turns.
        "config": {"timeout": 600, "max_tokens": 4096},
    }


async def _own_cloud(backend: str = AUTO) -> Optional[dict[str, Any]]:
    """This machine's cloud provider: the one asked for, else the one it is set up to use."""
    from modules.llm import backend_pin
    from modules.llm.models import OFFLINE_PROVIDER_TYPES
    from modules.llm.service import cloud_provider_service

    providers = [
        p
        for p in await cloud_provider_service.list_providers(enabled_only=True)
        if p.get("provider_type") not in OFFLINE_PROVIDER_TYPES
    ]
    by_id = {p["id"]: p for p in providers}
    if backend != AUTO:
        wanted = [backend]
    else:
        wanted = [await backend_pin.get_pin() or "", os.getenv("LLM_BACKEND", "")]
        wanted += [f"cloud:{p['id']}" for p in providers if p["provider_type"] == "claude_bridge"]
        wanted += [f"cloud:{p['id']}" for p in providers if p.get("is_default")]
    for item in wanted:
        provider_id = item.split(":", 1)[1] if item.startswith("cloud:") else None
        if provider_id in by_id:
            return await cloud_provider_service.get_provider_with_key(provider_id)
    return None


async def get_settings() -> dict[str, Any]:
    from modules.core.service import config_service

    raw = await config_service.get(CONFIG_KEY, None) or {}
    enabled = raw.get("enabled")
    return {
        "enabled": bool(token()) if enabled is None else bool(enabled),
        "backend": raw.get("backend") or AUTO,
    }


async def save_settings(enabled: bool, backend: str) -> None:
    from modules.core.service import config_service

    await config_service.set(CONFIG_KEY, {"enabled": enabled, "backend": backend or AUTO})
    await refresh()


async def refresh() -> None:
    """Re-read settings and candidates; requests use this snapshot without touching the DB."""
    from modules.llm.service import cloud_provider_service

    settings = await get_settings()
    backend = settings["backend"]
    candidates: list[dict[str, Any]] = []
    if settings["enabled"]:
        relay = relay_config()
        if relay and backend in (AUTO, SERVER):
            candidates.append(relay)
        if backend != SERVER:
            own = await _own_cloud(backend)
            if own:
                candidates.append(own)
    local = [
        _key(p.get("base_url") or "")
        for p in await cloud_provider_service.list_providers(enabled_only=True)
        if p.get("provider_type") in ("llamacpp", "strata")
    ]
    runtime.enabled = settings["enabled"]
    runtime.backend = backend
    runtime.candidates = candidates
    runtime.local_urls = sorted({u for u in local if u})
    runtime.refreshed_at = time.monotonic()


async def probe_tick() -> None:
    """Task body: keep the candidate snapshot and the engines' health fresh."""
    if not runtime.refreshed_at or time.monotonic() - runtime.refreshed_at > CANDIDATES_TTL:
        await refresh()
    if not runtime.enabled or not runtime.local_urls:
        return
    async with httpx.AsyncClient(trust_env=False, timeout=PROBE_TIMEOUT) as client:
        await asyncio.gather(*(probe(client, url) for url in runtime.local_urls))


async def status() -> dict[str, Any]:
    await refresh()
    return {
        "enabled": runtime.enabled,
        "backend": runtime.backend,
        "role": role(),
        "server_url": server_url(),
        "engines": [
            {
                "base_url": url,
                "up": health(url).up,
                "since": health(url).changed_at or None,
                "error": health(url).error,
            }
            for url in runtime.local_urls
        ],
        "candidates": [
            {"id": c["id"], "name": c.get("name"), "model": c.get("model_name")}
            for c in runtime.candidates
        ],
    }


# ---------------------------------------------------------------- guarded generation


def _supports_tools(provider: Any) -> bool:
    return bool(
        getattr(provider, "supports_tools", False)
        or getattr(provider, "supports_tools_emulated", False)
    )


def without_tool_turns(messages: list[dict]) -> list[dict]:
    """The same dialogue for a provider with no function calling: results become text."""
    out: list[dict] = []
    for m in messages:
        if m.get("role") == "tool":
            out.append({"role": "user", "content": f"[Результат поиска]\n{m.get('content') or ''}"})
        elif m.get("tool_calls"):
            if m.get("content"):
                out.append({"role": "assistant", "content": m["content"]})
        else:
            out.append(m)
    return out


def _ask(provider: Any, messages: list[dict], streaming: bool, tools, params) -> Any:
    if tools and _supports_tools(provider):
        return provider.generate_with_tools(messages, tools, streaming, params=params)
    if tools:
        messages = without_tool_turns(messages)
    return provider.generate_response_from_messages(messages, streaming, params=params)


def _watched_call(fn: Callable[[], Any], down: Callable[[], bool], poll: float = 0.5) -> Any:
    """Run a blocking call, giving up on it as soon as the engine is declared down."""
    box: queue.Queue = queue.Queue()

    def work() -> None:
        try:
            box.put((True, fn()))
        except BaseException as e:
            box.put((False, e))

    threading.Thread(target=work, name="llm-guard", daemon=True).start()
    while True:
        try:
            ok, value = box.get(timeout=poll)
        except queue.Empty:
            if down():
                raise ProviderFailed("локальная модель перестала отвечать", True) from None
            continue
        if ok:
            return value
        raise value


def _watched_stream(
    source: Iterable[Any], down: Callable[[], bool], poll: float = 0.5
) -> Iterator[Any]:
    box: queue.Queue = queue.Queue()
    stop = threading.Event()

    def pump() -> None:
        try:
            for chunk in source:
                if stop.is_set():
                    break
                box.put(("chunk", chunk))
            box.put(("end", None))
        except BaseException as e:
            box.put(("error", e))
        finally:
            close = getattr(source, "close", None)
            if close:
                close()  # frees the engine's slot when the reader went away

    threading.Thread(target=pump, name="llm-guard", daemon=True).start()
    try:
        while True:
            try:
                kind, value = box.get(timeout=poll)
            except queue.Empty:
                if down():
                    raise ProviderFailed("локальная модель перестала отвечать", True) from None
                continue
            if kind == "end":
                return
            if kind == "error":
                raise value
            yield value
    finally:
        stop.set()


def _note_failure(provider: Any, e: ProviderFailed, primary: Any) -> None:
    if provider is primary and e.unavailable:
        mark_down(primary.base_url, str(e))
    logger.warning("LLM %s не ответил (%s), пробую следующий", provider.provider_id, e)


def run(
    chain: list[Any],
    messages: list[dict],
    *,
    primary: Any = None,
    tools: Optional[list] = None,
    params: Optional[dict] = None,
    on_used: Optional[Callable[[Any], None]] = None,
) -> Any:
    """Non-stream answer from the first provider of ``chain`` that gives one."""
    error: Optional[ProviderFailed] = None
    for provider in chain:

        def ask(p: Any = provider) -> Any:
            return _ask(p, messages, False, tools, params)

        try:
            if provider is primary:
                result = _watched_call(ask, lambda: is_down(primary.base_url))
            else:
                result = ask()
            if on_used:
                on_used(provider)
            return result
        except ProviderFailed as e:
            error = e
            _note_failure(provider, e, primary)
    raise error or ProviderFailed("нет доступной модели", True)


def stream(
    chain: list[Any],
    messages: list[dict],
    *,
    primary: Any = None,
    tools: Optional[list] = None,
    params: Optional[dict] = None,
    on_used: Optional[Callable[[Any], None]] = None,
    report: Any = None,
) -> Iterator[Any]:
    """Stream an answer; when a provider breaks off, the next one carries on.

    With ``tools`` the chunks are typed dicts (as ``generate_with_tools`` yields),
    without — plain strings, whichever provider produced them.
    """
    said: list[str] = []
    error: Optional[ProviderFailed] = None
    for provider in chain:
        ask, use_tools = messages, tools
        if said:
            ask = [
                *messages,
                {"role": "assistant", "content": "".join(said)},
                {"role": "user", "content": CONTINUE_PROMPT},
            ]
            use_tools = None  # the answer is already being written
        try:
            source = _ask(provider, ask, True, use_tools, params)
            chunks = source
            if provider is primary:
                chunks = _watched_stream(source, lambda: is_down(primary.base_url))
            for chunk in chunks:
                text = chunk.get("content") if isinstance(chunk, dict) else chunk
                if text and (not isinstance(chunk, dict) or chunk.get("type") == "content"):
                    said.append(text)
                if tools and not isinstance(chunk, dict):
                    chunk = {"type": "content", "content": chunk}
                yield chunk
            if report is not None:
                report.finish_reason = getattr(source, "finish_reason", None)
            if on_used:
                on_used(provider)
            return
        except ProviderFailed as e:
            error = e
            _note_failure(provider, e, primary)
    raise error or ProviderFailed("нет доступной модели", True)
