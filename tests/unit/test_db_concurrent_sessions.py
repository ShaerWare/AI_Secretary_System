"""Concurrent sessions on the production engine config (db.database.make_engine).

Regression: the engine used StaticPool — one connection shared by every session,
hence one shared transaction. A read-only request closing its session rolled back
that connection and silently wiped another request's flushed-but-uncommitted
INSERT; the later commit() committed nothing. The Telegram bot got a session id
back from POST /admin/chat/sessions, and the next call answered 404.
"""

import asyncio

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from db.database import make_engine


async def _setup(tmp_path):
    eng = make_engine(f"sqlite+aiosqlite:///{tmp_path / 'race.db'}")
    async with eng.begin() as conn:
        await conn.execute(text("CREATE TABLE t (id INTEGER PRIMARY KEY, v TEXT)"))
    return eng, async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)


async def _count(factory) -> int:
    async with factory() as s:
        return (await s.execute(text("SELECT count(*) FROM t"))).scalar_one()


async def test_closing_another_session_does_not_wipe_a_pending_write(tmp_path):
    eng, factory = await _setup(tmp_path)

    async def writer():
        async with factory() as s:
            await s.execute(text("INSERT INTO t (id, v) VALUES (1, 'kept')"))
            await s.flush()
            await asyncio.sleep(0.2)  # the reader opens and closes meanwhile
            await s.commit()

    async def reader():
        await asyncio.sleep(0.05)
        async with factory() as s:
            await s.execute(text("SELECT 1"))

    await asyncio.gather(writer(), reader())
    assert await _count(factory) == 1
    await eng.dispose()


async def test_a_rollback_elsewhere_does_not_touch_a_pending_write(tmp_path):
    eng, factory = await _setup(tmp_path)

    async def writer():
        async with factory() as s:
            await s.execute(text("INSERT INTO t (id, v) VALUES (1, 'kept')"))
            await asyncio.sleep(0.2)
            await s.commit()

    async def failing():
        await asyncio.sleep(0.05)
        async with factory() as s:
            await s.execute(text("SELECT 1"))
            await s.rollback()

    await asyncio.gather(writer(), failing())
    assert await _count(factory) == 1
    await eng.dispose()


async def test_concurrent_writers_all_persist(tmp_path):
    eng, factory = await _setup(tmp_path)

    async def write(i: int):
        async with factory() as s:
            await s.execute(text("INSERT INTO t (id, v) VALUES (:i, 'x')"), {"i": i})
            await asyncio.sleep(0.01)
            await s.commit()

    await asyncio.gather(*(write(i) for i in range(1, 31)))
    assert await _count(factory) == 30
    await eng.dispose()


async def test_pragmas_hold_on_every_pooled_connection(tmp_path):
    eng, factory = await _setup(tmp_path)
    seen: list[tuple] = []

    async def probe():
        async with factory() as s:
            fk = (await s.execute(text("PRAGMA foreign_keys"))).scalar()
            bt = (await s.execute(text("PRAGMA busy_timeout"))).scalar()
            jm = (await s.execute(text("PRAGMA journal_mode"))).scalar()
            await asyncio.sleep(0.05)  # keep the connection checked out
            seen.append((fk, bt, jm))

    await asyncio.gather(*(probe() for _ in range(4)))
    assert seen == [(1, 5000, "wal")] * 4
    await eng.dispose()


async def test_wal_checkpoint_truncate_with_pool(tmp_path):
    eng, factory = await _setup(tmp_path)
    async with factory() as s:
        await s.execute(text("INSERT INTO t (id, v) VALUES (1, 'x')"))
        await s.commit()
    await _count(factory)  # leave an idle pooled connection behind

    async with eng.begin() as conn:  # same as close_db()
        await conn.execute(text("PRAGMA wal_checkpoint(TRUNCATE)"))
    await eng.dispose()

    wal = tmp_path / "race.db-wal"
    assert not wal.exists() or wal.stat().st_size == 0
