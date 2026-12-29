"""Switching the workstation's local engines from prod, through the reverse SSH tunnel.

Prod (``DEPLOYMENT_MODE=cloud``) has no GPU; it reaches the workstation's LLM on
``127.0.0.1:18090`` and its orchestrator on ``127.0.0.1:18002`` (the widget tunnel,
see docs/arch/deployment.md). With ``LOCAL_ENGINE_REMOTE_URL`` set there, the
admin's local-engine status and «Запустить» are relayed to the workstation's
``/admin/llm/local-engines-remote/*`` endpoints, which accept only the shared
secret ``LOCAL_ENGINE_TOKEN`` (set in both ``.env`` files). Without the token the
workstation endpoints answer 404 — nothing is exposed by default.
"""

from __future__ import annotations

import hmac
import os
from typing import Any, Optional

import httpx


TOKEN_HEADER = "X-Local-Engine-Token"
MIN_TOKEN_LEN = 24


def token() -> Optional[str]:
    value = os.getenv("LOCAL_ENGINE_TOKEN", "").strip()
    return value if len(value) >= MIN_TOKEN_LEN else None


def token_ok(presented: Optional[str]) -> bool:
    expected = token()
    return bool(expected and presented and hmac.compare_digest(presented, expected))


def remote_llm_url() -> str:
    """The workstation's LLM port as prod sees it (the tunnel's -R 18090:…:8090)."""
    return os.getenv("LOCAL_ENGINE_REMOTE_LLM_URL", "http://127.0.0.1:18090/v1").rstrip("/")


def _as_seen_from_prod(profiles: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{**p, "base_url": remote_llm_url()} for p in profiles]


def remote_url() -> Optional[str]:
    """Workstation orchestrator as prod sees it, when remote control is configured."""
    url = os.getenv("LOCAL_ENGINE_REMOTE_URL", "").strip().rstrip("/")
    return url if url and token() else None


async def _call(method: str, path: str, timeout: float = 15.0) -> dict[str, Any]:
    url = remote_url()
    if not url:
        raise RuntimeError("удалённое управление локалкой не настроено")
    try:
        async with httpx.AsyncClient(trust_env=False, timeout=timeout) as client:
            resp = await client.request(
                method,
                f"{url}/admin/llm/local-engines-remote{path}",
                headers={TOKEN_HEADER: token() or ""},
            )
    except httpx.HTTPError as e:
        raise ConnectionError(f"локалка недоступна через туннель: {e}") from e
    if resp.status_code >= 400:
        is_json = resp.headers.get("content-type", "").startswith("application/json")
        detail = resp.json().get("detail") if is_json else resp.text[:200]
        raise RuntimeError(f"локалка ответила {resp.status_code}: {detail}")
    return resp.json()


async def remote_status() -> dict[str, Any]:
    try:
        status = await _call("GET", "")
    except (ConnectionError, RuntimeError) as e:
        # Workstation off or tunnel down: the cards show «Остановлен» with the reason.
        from dataclasses import asdict

        from modules.llm.local_engines import PROFILES

        return {
            "available": True,
            "remote": True,
            "active": None,
            "engine": None,
            "running": {},
            "profiles": _as_seen_from_prod(
                [asdict(p) | {"model": p.model} for p in PROFILES.values()]
            ),
            "last_error": str(e),
        }
    return {**status, "profiles": _as_seen_from_prod(status.get("profiles") or []), "remote": True}


async def remote_start(profile_id: str) -> dict[str, Any]:
    return await _call("POST", f"/{profile_id}/start")


async def remote_stop(free_gpu: bool = False) -> dict[str, Any]:
    return await _call("POST", "/stop?free_gpu=true" if free_gpu else "/stop", timeout=180.0)
