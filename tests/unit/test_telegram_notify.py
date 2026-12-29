"""Уведомления переживают короткий обрыв связи с Telegram и не дублируются."""

import httpx
import pytest

from modules.channels.telegram import notify


class FakeClient:
    def __init__(self, *outcomes):
        self.outcomes = list(outcomes)
        self.calls = 0

    async def post(self, url, json):
        self.calls += 1
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


@pytest.fixture(autouse=True)
def _no_delay(monkeypatch):
    monkeypatch.setattr(notify, "RETRY_DELAY", 0)


async def test_retries_when_telegram_is_unreachable():
    client = FakeClient(httpx.ConnectError("x"), httpx.ConnectTimeout("x"), httpx.Response(200))
    assert (await notify.send_message(client, "t", {})).status_code == 200
    assert client.calls == 3


async def test_does_not_retry_after_the_request_was_sent():
    client = FakeClient(httpx.ReadTimeout("x"), httpx.Response(200))
    with pytest.raises(httpx.ReadTimeout):
        await notify.send_message(client, "t", {})
    assert client.calls == 1


async def test_gives_up_after_all_attempts():
    client = FakeClient(*[httpx.ConnectError("x")] * 3)
    with pytest.raises(httpx.ConnectError):
        await notify.send_message(client, "t", {})
    assert client.calls == notify.ATTEMPTS
