"""Startup, watchdog and shutdown of internet access (Caddy + frpc)."""

from __future__ import annotations

import logging

from modules.network.manager import access_manager


logger = logging.getLogger(__name__)


async def init_network_access(deployment_mode: str) -> None:
    """Start the helpers if access was switched on before the restart.

    Skipped in cloud mode: a VPS deployment already sits behind nginx.
    """
    if deployment_mode == "cloud":
        return
    settings = await access_manager.load()
    if settings.mode == "off":
        return
    status = await access_manager.apply()
    if access_manager.last_error:
        logger.error("🌐 Доступ из интернета не поднялся: %s", access_manager.last_error)
    else:
        logger.info("🌐 Доступ из интернета (%s): %s", settings.mode, ", ".join(settings.domains))
    logger.debug("network status: %s", status)


async def network_access_watchdog() -> None:
    await access_manager.watchdog()


async def stop_network_access() -> None:
    await access_manager.stop_all()
