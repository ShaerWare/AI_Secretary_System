"""The monitor keeps reopening the modem port until the modem is back.

Seen 2026-12-30: after a modem reset the first reconnect ran before the USB
device reappeared, and the monitor then idled on the closed port, missing calls
until the next SMS sync sent an AT command.
"""

import asyncio

import pytest

from app.services import gsm_service as gsm_module
from app.services.gsm_service import GSMService


class FakeSerial:
    def __init__(self, is_open: bool = True):
        self.is_open = is_open
        self.in_waiting = 0

    def close(self) -> None:
        self.is_open = False


@pytest.fixture
def gsm(tmp_path, monkeypatch):
    """Service whose port is closed and whose device is missing; no cooldown, no waits."""
    monkeypatch.setattr(gsm_module, "PYSERIAL_AVAILABLE", True)
    service = GSMService(port=str(tmp_path / "ttyFAKE"))
    service._serial = FakeSerial(is_open=False)

    real_sleep = asyncio.sleep
    monkeypatch.setattr(gsm_module.asyncio, "sleep", lambda _delay: real_sleep(0))

    class Clock:
        """Each look at the clock is 20 s later, so the 15 s cooldown always passed."""

        now = 1000.0

        @classmethod
        def time(cls) -> float:
            cls.now += 20.0
            return cls.now

    monkeypatch.setattr(gsm_module, "_time", Clock)
    return service


async def _run_monitor_until(gsm, condition) -> None:
    task = asyncio.create_task(gsm._monitor_loop())
    try:
        async with asyncio.timeout(5):
            while not condition():
                await asyncio.sleep(0)
    finally:
        gsm._stop_event.set()
        await task


async def test_monitor_retries_until_device_returns(gsm, tmp_path, monkeypatch):
    attempts = 0
    reconnect = gsm._reconnect_locked

    async def counting_reconnect() -> bool:
        nonlocal attempts
        attempts += 1
        if attempts == 3:
            (tmp_path / "ttyFAKE").touch()
        return await reconnect()

    async def modem_answers(command: str, timeout: float):
        return True, ["OK"]

    monkeypatch.setattr(gsm, "_reconnect_locked", counting_reconnect)
    monkeypatch.setattr(gsm, "_execute_at_locked", modem_answers)
    monkeypatch.setattr(gsm_module.serial, "Serial", lambda **_kw: FakeSerial())

    await _run_monitor_until(gsm, lambda: gsm._serial.is_open and gsm.last_error is None)

    assert attempts == 3


async def test_silent_modem_leaves_port_closed_for_retry(gsm, tmp_path, monkeypatch):
    (tmp_path / "ttyFAKE").touch()

    async def modem_is_booting(command: str, timeout: float):
        return False, []

    monkeypatch.setattr(gsm, "_execute_at_locked", modem_is_booting)
    monkeypatch.setattr(gsm_module.serial, "Serial", lambda **_kw: FakeSerial())

    assert await gsm._try_reconnect() is False
    assert gsm._serial.is_open is False


async def test_cooldown_blocks_immediate_retry(gsm, monkeypatch):
    attempts = 0

    async def failing_reconnect() -> bool:
        nonlocal attempts
        attempts += 1
        return False

    monkeypatch.setattr(gsm, "_reconnect_locked", failing_reconnect)
    monkeypatch.setattr(gsm_module._time, "time", lambda: 1000.0)

    await gsm._try_reconnect()
    await gsm._try_reconnect()

    assert attempts == 1
