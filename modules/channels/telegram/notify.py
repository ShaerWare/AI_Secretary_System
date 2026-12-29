"""One-off messages from the orchestrator through a bot's token (leads, news)."""

import asyncio
import logging

import httpx


logger = logging.getLogger(__name__)

ATTEMPTS = 3
RETRY_DELAY = 1.0


async def send_message(client: httpx.AsyncClient, token: str, payload: dict) -> httpx.Response:
    """sendMessage that survives a network blip: Telegram is flaky from the VM.

    Only connection failures are retried — the request never reached Telegram, so
    the person can't get the message twice. Answers of any status are returned as is.
    """
    for attempt in range(1, ATTEMPTS + 1):
        try:
            return await client.post(
                f"https://api.telegram.org/bot{token}/sendMessage", json=payload
            )
        except (httpx.ConnectError, httpx.ConnectTimeout) as e:
            if attempt == ATTEMPTS:
                raise
            logger.warning("Telegram unreachable (attempt %s): %s", attempt, type(e).__name__)
            await asyncio.sleep(RETRY_DELAY * attempt)
    raise AssertionError("unreachable")
