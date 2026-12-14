"""Manual LLM backend pin.

When an admin picks a backend on the LLM page («vLLM» or a provider's «Use»),
the choice is stored here (``system_config`` key ``llm_backend_pin``) and wins
over automatic switching:

- startup uses the pinned backend instead of ``LLM_BACKEND``;
- InternetMonitor going online restores the pinned backend instead of picking
  claude_bridge / the default provider;
- going offline keeps a pinned local backend (vLLM, llama.cpp); a pinned cloud
  backend still falls back to local vLLM and comes back when the internet does.

No pin («Авто» in the admin) means the old behaviour, unchanged.
"""

import logging
from datetime import datetime, timezone
from typing import Any, Optional

from db.retry import retry_on_busy


logger = logging.getLogger(__name__)

PIN_KEY = "llm_backend_pin"


def is_valid_backend(backend: str) -> bool:
    return backend == "vllm" or (backend.startswith("cloud:") and len(backend) > len("cloud:"))


def backend_of(service: Any) -> Optional[str]:
    """Backend id of a live LLM service: 'vllm', 'cloud:{provider_id}' or None."""
    if service is None:
        return None
    provider_id = getattr(service, "provider_id", None)
    if provider_id:
        return f"cloud:{provider_id}"
    if hasattr(service, "api_url"):
        return "vllm"
    return None


async def get_pin() -> Optional[str]:
    """Pinned backend id, or None when switching is automatic. Never raises."""
    from modules.core.service import config_service

    try:
        value = await config_service.get(PIN_KEY)
    except Exception as e:  # DB not ready / broken row — behave as «auto»
        logger.warning(f"LLM backend pin unreadable: {e}")
        return None
    backend = value.get("backend") if isinstance(value, dict) else None
    return backend if isinstance(backend, str) and is_valid_backend(backend) else None


@retry_on_busy()
async def set_pin(backend: str, username: Optional[str] = None) -> None:
    from modules.core.service import config_service

    if not is_valid_backend(backend):
        raise ValueError(f"Invalid backend: {backend}")
    await config_service.set(
        PIN_KEY,
        {
            "backend": backend,
            "by": username,
            "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        },
    )
    logger.info(f"📌 LLM backend pinned: {backend} (by {username})")


@retry_on_busy()
async def clear_pin() -> None:
    from modules.core.service import config_service

    # ConfigService has no delete; an empty backend reads back as «no pin».
    await config_service.set(PIN_KEY, {"backend": None})
    logger.info("📌 LLM backend pin cleared — automatic switching")
