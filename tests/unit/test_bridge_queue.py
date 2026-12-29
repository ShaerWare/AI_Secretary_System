"""Очередь моста: каждый ждущий запрос получает ответ на свой вопрос, а не на чужой."""

import asyncio
import importlib.util
from pathlib import Path

import pytest


_PATH = Path(__file__).parents[2] / "services/bridge/src/utils/queue.py"
_spec = importlib.util.spec_from_file_location("bridge_queue", _PATH)
bridge_queue = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bridge_queue)


async def test_waiting_requests_get_their_own_answers():
    queue = bridge_queue.RequestQueue(max_concurrent={"claude": 2})

    async def ask(question):
        await asyncio.sleep(0.01)
        return f"ответ: {question}"

    answers = await asyncio.gather(*(queue.execute("claude", ask, i) for i in range(8)))
    assert answers == [f"ответ: {i}" for i in range(8)]


async def test_timed_out_request_is_not_run_later():
    queue = bridge_queue.RequestQueue(max_concurrent={"claude": 1}, request_timeout=0.05)
    ran = []

    async def ask(question):
        ran.append(question)
        await asyncio.sleep(0.1)
        return question

    results = await asyncio.gather(
        *(queue.execute("claude", ask, i) for i in range(2)), return_exceptions=True
    )
    assert all(isinstance(r, asyncio.TimeoutError) for r in results)
    await asyncio.sleep(0.1)
    assert ran == [0]
    assert queue.get_stats("claude")["pending"] == 0
    assert queue.get_stats("claude")["processing"] == 0


async def test_error_goes_to_its_own_caller():
    queue = bridge_queue.RequestQueue(max_concurrent={"claude": 1})

    async def ask(question):
        await asyncio.sleep(0)
        if question == 1:
            raise ValueError("сбой")
        return question

    results = await asyncio.gather(
        *(queue.execute("claude", ask, i) for i in range(3)), return_exceptions=True
    )
    assert results[0] == 0
    assert isinstance(results[1], ValueError)
    assert results[2] == 2
    with pytest.raises(ValueError, match="сбой"):
        await queue.execute("claude", ask, 1)
