"""Universal instances: one bot/widget/mailbox, two databases, one that works.

The two machines are two SQLite files; ``_call`` of the workstation lands in the
same service object switched over to the server's database.
"""

import json
import shutil
from contextlib import contextmanager
from urllib.parse import unquote

import pytest
import pytest_asyncio
from sqlalchemy import create_engine, event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

import db.models  # noqa: F401  — registers every table so FKs resolve
from db.database import Base
from modules.channels.email.models import EmailInstance
from modules.channels.telegram.models import BotInstance
from modules.channels.universal import service as universal_module
from modules.channels.universal.service import (
    ServerUnreachable,
    UniversalError,
    UniversalService,
)
from modules.channels.widget.models import WidgetInstance
from modules.core.models import Workspace
from modules.knowledge.models import KnowledgeCollection


SERVER, PC = "server", "workstation"


class World:
    def __init__(self, factories):
        self.factories = factories
        self.here = PC
        self.online = True
        self.lost_reply = False
        self.services = {PC: UniversalService(), SERVER: UniversalService()}
        self.bots = {PC: set(), SERVER: set()}
        self.both_polled = False

    def session(self, *args, **kwargs):
        return self.factories[self.here]()

    @contextmanager
    def at(self, machine):
        before, self.here = self.here, machine
        try:
            yield self.services[machine]
        finally:
            self.here = before

    @property
    def pc(self):
        return self.services[PC]

    async def call(self, method, path="", body=None):
        path = unquote(path)
        if not self.online:
            raise ServerUnreachable("Сервер недоступен", sent=False)
        with self.at(SERVER) as srv:
            if method == "GET":
                result = {"instances": await srv.server_list()}
            elif method == "PUT":
                _, kind, iid = path.split("/")
                result = await srv.server_accept(kind, iid, body)
            else:
                _, kind, iid, _ = path.split("/")
                result = await srv.server_release(kind, iid, body["delete"])
        if self.lost_reply:
            raise ServerUnreachable("ReadTimeout", sent=True)
        return json.loads(json.dumps(result))  # as over the wire

    async def get(self, machine, model, iid):
        async with self.factories[machine]() as s:
            return await s.get(model, iid)

    async def set(self, machine, model, iid, **fields):
        async with self.factories[machine]() as s:
            row = await s.get(model, iid)
            for k, v in fields.items():
                setattr(row, k, v)
            await s.commit()

    async def add(self, machine, *rows):
        async with self.factories[machine]() as s:
            s.add_all(rows)
            await s.commit()


class FakeBots:
    """MultiBotManager with the real guard and no subprocesses."""

    def __init__(self, world):
        self.w = world

    async def start_bot(self, iid):
        if await self.w.services[self.w.here].runs_on_server("telegram", iid):
            return {"status": "runs_on_server"}
        self.w.bots[self.w.here].add(iid)
        self.w.both_polled |= bool(self.w.bots[PC] & self.w.bots[SERVER])
        return {"status": "started"}

    async def stop_bot(self, iid):
        self.w.bots[self.w.here].discard(iid)

    async def get_bot_status(self, iid):
        return {"running": iid in self.w.bots[self.w.here]}


@pytest.fixture(scope="module")
def empty_db(tmp_path_factory):
    """The full schema, created once: doing it per test took most of the run."""
    path = tmp_path_factory.mktemp("schema") / "empty.db"
    engine = create_engine(f"sqlite:///{path}")
    with engine.begin() as conn:
        Base.metadata.create_all(conn)
    engine.dispose()
    return path


@pytest_asyncio.fixture
async def world(tmp_path, monkeypatch, empty_db):
    engines, factories = [], {}
    for name in (PC, SERVER):
        shutil.copy(empty_db, tmp_path / f"{name}.db")
        eng = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / name}.db")

        @event.listens_for(eng.sync_engine, "connect")
        def _fk(conn, _):
            conn.execute("PRAGMA foreign_keys=ON")

        engines.append(eng)
        factories[name] = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)
    w = World(factories)
    for name in (PC, SERVER):
        await w.add(name, Workspace(id=1, name="w", slug="w"))
    # The same collection has different ids on the two machines
    await w.add(PC, KnowledgeCollection(id=1, name="Общая", slug="common"))
    await w.add(PC, KnowledgeCollection(id=2, name="Домашняя", slug="home-only"))
    await w.add(SERVER, KnowledgeCollection(id=7, name="Общая", slug="common"))

    for target in (
        "modules.channels.universal.service",
        "modules.channels.telegram.service",
        "modules.channels.widget.service",
        "modules.channels.email.service",
        "modules.knowledge.service",
        "modules.llm.service",
        "modules.core.service",
    ):
        monkeypatch.setattr(f"{target}.AsyncSessionLocal", w.session)
    monkeypatch.setattr("multi_bot_manager.multi_bot_manager", FakeBots(w))
    monkeypatch.setattr(universal_module.failover, "role", lambda: w.here)
    monkeypatch.setattr(w.pc, "_call", w.call)
    yield w
    for eng in engines:
        await eng.dispose()


def _bot(**kw):
    defaults = {
        "id": "первый",
        "name": "Первый",
        "bot_token": "1:AA",
        "enabled": True,
        "auto_start": True,
        "rag_mode": "selected",
        "knowledge_collection_ids": "[1, 2]",
        "llm_backend": "vllm",
    }
    return BotInstance(**{**defaults, **kw})


async def _universal_bot(world, **kw):
    await world.add(PC, _bot(**kw))
    world.bots[PC].add("первый")
    await world.pc.enable("telegram", "первый")


async def test_bot_moves_to_the_server_and_is_never_polled_twice(world):
    await _universal_bot(world)
    assert world.bots == {PC: set(), SERVER: {"первый"}}
    assert not world.both_polled
    copy = await world.get(SERVER, BotInstance, "первый")
    assert copy.bot_token == "1:AA"
    assert json.loads(copy.knowledge_collection_ids) == [7]  # by slug, not by id
    # and nothing on the workstation can start it again
    await FakeBots(world).start_bot("первый")
    assert world.bots[PC] == set()

    [shown] = await world.pc.annotate("telegram", [{"id": "первый", "running": False}])
    assert shown["running"] is True
    assert shown["universal"]["runs_on"] == "server"
    assert "home-only" in shown["universal"]["warnings"][0]


async def test_unreachable_server_leaves_the_bot_working_here(world):
    world.online = False
    with pytest.raises(UniversalError):
        await _universal_bot(world)
    assert world.bots[PC] == {"первый"}
    assert await world.pc.record("telegram", "первый") is None


async def test_lost_reply_waits_instead_of_polling_twice(world):
    world.lost_reply = True
    await _universal_bot(world)
    assert world.bots == {PC: set(), SERVER: {"первый"}}
    assert (await world.pc.record("telegram", "первый")).state == "moving"
    world.lost_reply = False
    await world.pc.sync_tick()
    record = await world.pc.record("telegram", "первый")
    assert (record.state, record.last_error) == ("active", None)
    assert not world.both_polled


async def test_edits_travel_both_ways_and_missing_collections_survive(world):
    await _universal_bot(world)
    await world.set(PC, BotInstance, "первый", welcome_message="с локалки")
    await world.pc.changed("telegram", "первый")
    assert (await world.get(SERVER, BotInstance, "первый")).welcome_message == "с локалки"

    await world.set(SERVER, BotInstance, "первый", welcome_message="с сервера")
    await world.pc.sync_tick()
    mine = await world.get(PC, BotInstance, "первый")
    assert mine.welcome_message == "с сервера"
    assert json.loads(mine.knowledge_collection_ids) == [1, 2]


async def test_edit_made_offline_is_delivered_later(world):
    await _universal_bot(world)
    world.online = False
    await world.set(PC, BotInstance, "первый", welcome_message="позже")
    await world.pc.changed("telegram", "первый")
    assert (await world.pc.record("telegram", "первый")).last_error
    world.online = True
    await world.pc.sync_tick()
    assert (await world.get(SERVER, BotInstance, "первый")).welcome_message == "позже"
    assert (await world.pc.record("telegram", "первый")).last_error is None


async def test_quiet_sync_does_not_touch_the_bot(world):
    await _universal_bot(world)
    synced = (await world.pc.record("telegram", "первый")).synced_at
    await world.pc.sync_tick()
    await world.pc.sync_tick()
    assert (await world.pc.record("telegram", "первый")).synced_at == synced


async def test_instance_made_universal_on_the_server_appears_here(world):
    await world.add(SERVER, WidgetInstance(id="site", name="Сайт", greeting="Привет"))
    with world.at(SERVER) as srv:
        await srv.enable("widget", "site")
    await world.pc.sync_tick()
    copy = await world.get(PC, WidgetInstance, "site")
    assert copy.greeting == "Привет"
    assert await world.pc.runs_on_server("widget", "site")


async def test_foreign_instance_with_the_same_id_or_token_is_not_overwritten(world):
    await world.add(SERVER, _bot(name="Чужой", bot_token="2:BB", knowledge_collection_ids=None))
    with pytest.raises(UniversalError):
        await _universal_bot(world)
    assert (await world.get(SERVER, BotInstance, "первый")).name == "Чужой"
    assert world.bots[PC] == {"первый"}

    await world.add(PC, _bot(id="b2", name="Второй", bot_token="2:BB"))
    with pytest.raises(UniversalError, match="токеном"):
        await world.pc.enable("telegram", "b2")


async def test_disable_returns_the_bot(world):
    await _universal_bot(world)
    await world.pc.disable("telegram", "первый")
    assert world.bots == {PC: {"первый"}, SERVER: set()}
    assert not (await world.get(SERVER, BotInstance, "первый")).enabled
    await world.pc.sync_tick()
    assert (await world.get(PC, BotInstance, "первый")).enabled
    await world.pc.enable("telegram", "первый")  # and it can be given away again
    assert world.bots == {PC: set(), SERVER: {"первый"}}
    assert not world.both_polled


async def test_disable_needs_the_server(world):
    await _universal_bot(world)
    world.online = False
    with pytest.raises(UniversalError):
        await world.pc.disable("telegram", "первый")
    assert await world.pc.runs_on_server("telegram", "первый")


async def test_made_ordinary_on_the_server_never_starts_here(world):
    await _universal_bot(world)
    with world.at(SERVER) as srv:
        await srv.disable("telegram", "первый")
    await world.pc.sync_tick()
    assert await world.pc.record("telegram", "первый") is None
    assert not (await world.get(PC, BotInstance, "первый")).auto_start
    assert world.bots == {PC: set(), SERVER: {"первый"}}


async def test_delete_removes_the_server_copy_first(world):
    await _universal_bot(world)
    await world.pc.before_delete("telegram", "первый")
    assert await world.get(SERVER, BotInstance, "первый") is None
    assert world.bots[SERVER] == set()


async def test_mailbox_keeps_its_place_and_its_approval_mode(world):
    from modules.outbound.service import outbound_service

    await world.add(
        PC,
        EmailInstance(
            id="sales", name="Почта", email_address="a@b.kz", enabled=True, last_uid=41,
            uid_validity=5, imap_password="secret",
        ),
    )  # fmt: skip
    await outbound_service.save_settings({"instances": {"email:sales": {"mode": "approval"}}})
    await world.pc.enable("email", "sales")

    copy = await world.get(SERVER, EmailInstance, "sales")
    assert (copy.last_uid, copy.uid_validity, copy.imap_password) == (41, 5, "secret")
    with world.at(SERVER):
        assert await outbound_service.is_approval("email", "sales")

    from modules.channels.email import channel

    channel._locks.clear()
    import modules.channels.universal.service as mod

    mod.universal_service, original = world.pc, mod.universal_service
    try:
        assert (await channel.poll_instance("sales"))["status"] == "runs_on_server"
    finally:
        mod.universal_service = original

    # The server read further; an edit here must not send it back
    await world.set(SERVER, EmailInstance, "sales", last_uid=50)
    await world.set(PC, EmailInstance, "sales", signature="С уважением")
    await world.pc.changed("email", "sales")
    assert (await world.get(SERVER, EmailInstance, "sales")).last_uid == 50
    await world.pc.disable("email", "sales")
    assert (await world.get(PC, EmailInstance, "sales")).last_uid == 50


async def test_remote_api_is_closed_without_the_token(monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from modules.channels.universal.router import router

    app = FastAPI()
    app.include_router(router)
    client = TestClient(app)
    monkeypatch.delenv("FAILOVER_TOKEN", raising=False)
    monkeypatch.delenv("FAILOVER_SERVER_URL", raising=False)
    assert client.get("/admin/universal/remote").status_code == 404
    monkeypatch.setenv("FAILOVER_TOKEN", "t" * 40)
    assert client.get("/admin/universal/remote").status_code == 403
    assert client.put("/admin/universal/remote/telegram/x", json={"payload": {}}).status_code == 403


async def test_write_lost_by_the_shared_connection_is_repeated(world, monkeypatch):
    """A commit that kept nothing must not end with the bot running nowhere."""
    await _lose_commits(world, monkeypatch, times=2)
    await _universal_bot(world)
    assert world.bots == {PC: set(), SERVER: {"первый"}}
    await world.pc.sync_tick()
    assert world.bots == {PC: set(), SERVER: {"первый"}}
    assert (await world.get(PC, BotInstance, "первый")).enabled


async def test_server_that_cannot_save_leaves_the_bot_working_here(world, monkeypatch):
    await _lose_commits(world, monkeypatch, times=10**6)
    with pytest.raises(UniversalError):
        await _universal_bot(world)
    assert world.bots == {PC: {"первый"}, SERVER: set()}


async def _lose_commits(world, monkeypatch, times):
    """The server's next commits succeed and store nothing, as in the StaticPool race."""
    left = {"n": times}
    commit = AsyncSession.commit

    async def lossy(self):
        if world.here == SERVER and left["n"] > 0:
            left["n"] -= 1
            await self.rollback()
            return
        await commit(self)

    monkeypatch.setattr(AsyncSession, "commit", lossy)
