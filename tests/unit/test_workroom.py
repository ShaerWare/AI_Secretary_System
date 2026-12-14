"""Workroom: staff projects and chats in a Telegram bot.

1. выключено по умолчанию, посторонний получает 403, админ бота — сотрудник;
2. первое сообщение создаёт личный проект и чат, следующие идут в тот же чат,
   состояние живёт в БД (переживает рестарт бота);
3. личный проект виден только автору, видимость и архив меняет автор/админ;
4. ответ на сообщение ассистента продолжает с него, ответ на свой вопрос
   задаёт его заново, старое продолжение остаётся веткой;
5. инструкции проекта попадают в системный промпт.
"""

from datetime import datetime, timedelta

import pytest
import pytest_asyncio
from sqlalchemy import select

import db.models  # noqa: F401  — registers every table so FKs resolve
from db.database import Base
from db.repositories import chat as chat_repo_module
from modules.chat.models import ChatMessage
from modules.core.models import Workspace
from modules.workroom import service as wr_module
from modules.workroom.models import WorkProject
from modules.workroom.service import WorkroomError, workroom_service


BOT = "stalker-bot"
ADMIN, STAFF, OUTSIDER = 100, 200, 300


class _Config:
    def __init__(self):
        self.store: dict = {}

    async def get(self, key, default=None):
        return self.store.get(key, default)

    async def set(self, key, value):
        self.store[key] = value
        return True


async def _noop(*_a, **_kw):
    return None


@pytest_asyncio.fixture()
async def env(test_engine, test_session_factory, monkeypatch):
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with test_session_factory() as s:
        s.add(Workspace(id=1, name="test", slug="test"))
        await s.commit()
    config = _Config()
    monkeypatch.setattr(wr_module, "AsyncSessionLocal", test_session_factory)
    monkeypatch.setattr(wr_module, "config_service", config)
    monkeypatch.setattr(wr_module, "invalidate_session_cache", _noop)
    monkeypatch.setattr(chat_repo_module, "invalidate_session_cache", _noop)

    async def fake_instance(self, bot_id):
        return {"id": bot_id, "admin_users": [ADMIN], "workspace_id": 1, "system_prompt": "SALES"}

    monkeypatch.setattr(wr_module.WorkroomService, "_bot_instance", fake_instance)
    return {"factory": test_session_factory, "config": config}


async def _enable(staff=(STAFF,)):
    await workroom_service.update_bot_settings(
        BOT, enabled=True, staff=[{"id": i, "name": f"user{i}"} for i in staff]
    )


async def _messages(factory, sid, rows):
    """rows: (id, role, parent, active), created in order."""
    base = datetime.utcnow() - timedelta(hours=1)
    async with factory() as s:
        for i, (mid, role, parent, active) in enumerate(rows):
            s.add(
                ChatMessage(
                    id=mid,
                    session_id=sid,
                    role=role,
                    content=mid,
                    parent_id=parent,
                    is_active=active,
                    created=base + timedelta(minutes=i),
                )
            )
        await s.commit()


async def _active(factory, sid) -> list[str]:
    async with factory() as s:
        rows = await s.execute(
            select(ChatMessage.id)
            .where(ChatMessage.session_id == sid, ChatMessage.is_active.is_(True))
            .order_by(ChatMessage.created)
        )
        return [r[0] for r in rows]


# ─── access ────────────────────────────────────────────────────


async def test_off_by_default(env):
    me = await workroom_service.me(BOT, STAFF)
    assert me["enabled"] is False and me["staff"] is False
    with pytest.raises(WorkroomError) as e:
        await workroom_service.prepare(BOT, STAFF)
    assert e.value.status_code == 404


async def test_outsider_denied_admin_is_staff(env):
    await _enable()
    with pytest.raises(WorkroomError) as e:
        await workroom_service.prepare(BOT, OUTSIDER)
    assert e.value.status_code == 403
    me = await workroom_service.me(BOT, ADMIN)
    assert me["staff"] and me["admin"]
    assert (await workroom_service.me(BOT, STAFF))["admin"] is False
    # only admins add people
    with pytest.raises(WorkroomError):
        await workroom_service.add_staff(BOT, STAFF, OUTSIDER)
    await workroom_service.add_staff(BOT, ADMIN, OUTSIDER, "Новичок")
    assert (await workroom_service.me(BOT, OUTSIDER))["staff"]


# ─── chats & state ─────────────────────────────────────────────


async def test_first_message_creates_personal_project_and_keeps_chat(env):
    await _enable()
    first = await workroom_service.prepare(BOT, STAFF, "Иван")
    assert first["new_chat"] and first["project"]["name"] == "Личное"
    assert first["project"]["visibility"] == "private"
    again = await workroom_service.prepare(BOT, STAFF, "Иван")
    assert again["session_id"] == first["session_id"] and not again["new_chat"]
    # /new → next message opens a fresh chat in the same project
    await workroom_service.new_chat(BOT, STAFF)
    third = await workroom_service.prepare(BOT, STAFF, "Иван")
    assert third["session_id"] != first["session_id"]
    assert third["project"]["id"] == first["project"]["id"]
    chats = await workroom_service.list_chats(BOT, STAFF, first["project"]["id"])
    assert chats["total"] == 2


async def test_activate_project_returns_to_own_last_chat(env):
    await _enable()
    p = await workroom_service.create_project(BOT, STAFF, "Щитовая", "shared", "Иван")
    mine = (await workroom_service.prepare(BOT, STAFF))["session_id"]
    await workroom_service.activate_project(BOT, ADMIN, p["id"])
    theirs = (await workroom_service.prepare(BOT, ADMIN))["session_id"]
    assert theirs != mine
    await workroom_service.new_chat(BOT, STAFF)
    back = await workroom_service.activate_project(BOT, STAFF, p["id"])
    assert back["chat"]["session_id"] == mine


# ─── visibility ────────────────────────────────────────────────


async def test_private_project_hidden_and_owner_controls(env):
    await _enable(staff=(STAFF, 201))
    private = await workroom_service.create_project(BOT, STAFF, "Моё", "private")
    shared = await workroom_service.create_project(BOT, STAFF, "Общее", "shared")
    names = {p["name"] for p in await workroom_service.list_projects(BOT, 201)}
    assert "Общее" in names and "Моё" not in names
    with pytest.raises(WorkroomError):
        await workroom_service.activate_project(BOT, 201, private["id"])
    # content of a shared project is the team's
    await workroom_service.update_project(BOT, 201, shared["id"], instructions="Только IEK")
    # who sees it is the owner's or an admin's
    with pytest.raises(WorkroomError) as e:
        await workroom_service.update_project(BOT, 201, shared["id"], visibility="private")
    assert e.value.status_code == 403
    await workroom_service.update_project(BOT, ADMIN, shared["id"], archived=True)
    assert "Общее" not in {p["name"] for p in await workroom_service.list_projects(BOT, STAFF)}


# ─── branching by reply ────────────────────────────────────────


async def _chat_with_history(env):
    prep = await workroom_service.prepare(BOT, STAFF)
    sid = prep["session_id"]
    await _messages(
        env["factory"],
        sid,
        [
            ("u1", "user", None, True),
            ("a1", "assistant", "u1", True),
            ("u2", "user", "a1", True),
            ("a2", "assistant", "u2", True),
        ],
    )
    await workroom_service.add_links(
        BOT,
        STAFF,
        555,
        [
            {"tg_message_id": 11, "message_id": "u1", "session_id": sid},
            {"tg_message_id": 12, "message_id": "a1", "session_id": sid},
            {"tg_message_id": 13, "message_id": "u2", "session_id": sid},
        ],
    )
    return sid


async def test_reply_to_answer_continues_from_it(env):
    await _enable()
    sid = await _chat_with_history(env)
    await workroom_service.new_chat(BOT, STAFF)  # even from another chat
    prep = await workroom_service.prepare(BOT, STAFF, reply_to={"chat_id": 555, "message_id": 12})
    assert prep["session_id"] == sid and prep["branched"]
    assert await _active(env["factory"], sid) == ["u1", "a1"]
    # the old continuation is still there
    async with env["factory"]() as s:
        assert await s.get(ChatMessage, "a2") is not None


async def test_reply_to_own_question_reasks_it(env):
    await _enable()
    sid = await _chat_with_history(env)
    await workroom_service.prepare(BOT, STAFF, reply_to={"chat_id": 555, "message_id": 13})
    assert await _active(env["factory"], sid) == ["u1", "a1"]
    await workroom_service.prepare(BOT, STAFF, reply_to={"chat_id": 555, "message_id": 11})
    assert await _active(env["factory"], sid) == []


async def test_reply_to_unknown_message_is_plain_turn(env):
    await _enable()
    sid = await _chat_with_history(env)
    prep = await workroom_service.prepare(BOT, STAFF, reply_to={"chat_id": 555, "message_id": 99})
    assert prep["session_id"] == sid and not prep["branched"]
    assert await _active(env["factory"], sid) == ["u1", "a1", "u2", "a2"]


async def test_reply_into_someone_elses_private_project_refused(env):
    await _enable(staff=(STAFF, 201))
    await _chat_with_history(env)  # STAFF's personal (private) project
    with pytest.raises(WorkroomError):
        await workroom_service.prepare(BOT, 201, reply_to={"chat_id": 555, "message_id": 12})


# ─── prompt ────────────────────────────────────────────────────


async def test_prompt_has_project_instructions_not_bot_sales_prompt(env):
    await _enable()
    p = await workroom_service.create_project(BOT, STAFF, "Щитовая", "shared")
    await workroom_service.update_project(BOT, STAFF, p["id"], instructions="Считай по ГОСТ")
    prompt = (await workroom_service.prepare(BOT, STAFF, "Иван"))["system_prompt"]
    assert "Считай по ГОСТ" in prompt and "«Щитовая»" in prompt
    # the name an admin gave in the staff list wins over the Telegram one
    assert "user200" in prompt and "Иван" not in prompt
    assert "SALES" not in prompt
    async with env["factory"]() as s:
        assert (await s.get(WorkProject, p["id"])).instructions == "Считай по ГОСТ"


# ─── bot side: one chat turn ───────────────────────────────────


class _FakeBot:
    async def send_chat_action(self, *_a, **_kw):
        return None


class _FakeMessage:
    def __init__(self, reply_id=None):
        self.bot = _FakeBot()
        self.chat = type("C", (), {"id": 555})()
        self.message_id = 42
        self.reply_to_message = type("R", (), {"message_id": reply_id})() if reply_id else None
        self.answers: list[str] = []

    async def answer(self, text, **_kw):
        self.answers.append(text)


async def test_bot_turn_passes_reply_and_links_every_answer_part(monkeypatch):
    from telegram_bot.handlers import workroom as h

    calls: list[tuple[str, dict]] = []

    async def fake_call(path, tg_user_id, **fields):
        calls.append((path, fields))
        if path == "/prepare":
            return {
                "session_id": "chat_1",
                "project": {"name": "Щитовая", "visibility": "shared"},
                "new_chat": False,
                "branched": True,
                "system_prompt": "PROMPT",
            }
        return {}

    async def fake_stream(session_id, content, system_prompt, ids, image_ids=None):
        assert (session_id, system_prompt) == ("chat_1", "PROMPT")
        ids["user"], ids["assistant"] = "msg_u", "msg_a"
        yield "ответ"

    async def fake_render(bot, chat_id, stream, *, sent_ids=None, **_kw):
        async for _ in stream:
            pass
        sent_ids.extend([700, 701])  # a long answer split in two
        return "ответ"

    monkeypatch.setattr(h.wc, "call", fake_call)
    monkeypatch.setattr(h.wc, "stream", fake_stream)
    monkeypatch.setattr(h, "render_stream", fake_render)

    user = type("U", (), {"id": STAFF, "full_name": "Иван", "username": None})()
    message = _FakeMessage(reply_id=12)
    await h._turn(message, user, "а если медь?")

    prepare = dict(calls)["/prepare"]
    assert prepare["reply_to_chat_id"] == 555 and prepare["reply_to_message_id"] == 12
    assert any("Продолжаю с выбранного места" in a for a in message.answers)
    links = dict(calls)["/links"]["links"]
    assert {(x["tg_message_id"], x["message_id"]) for x in links} == {
        (42, "msg_u"),
        (700, "msg_a"),
        (701, "msg_a"),
    }


# ─── panel / mobile accounts ───────────────────────────────────

WEB_STAFF, WEB_OTHER = 7, 8  # users.id


@pytest.fixture()
def web(env, monkeypatch):
    from modules.channels.telegram import service as tg_service
    from modules.core import service as core_service

    async def get_instance(bot_id, *a, **kw):
        return {"id": bot_id, "name": "Сталкер", "admin_users": [ADMIN], "llm_backend": "cloud:x"}

    async def get_by_id(user_id):
        return {"id": user_id, "username": f"web{user_id}"}

    async def username(self, bot_id):
        return "stalker_bot"

    monkeypatch.setattr(tg_service.bot_instance_service, "get_instance", get_instance)
    monkeypatch.setattr(core_service.user_service, "get_by_id", get_by_id)

    async def instance(self, bot_id):
        return {**(await get_instance(bot_id)), "workspace_id": 1, "system_prompt": "SALES"}

    monkeypatch.setattr(wr_module.WorkroomService, "_bot_username", username)
    monkeypatch.setattr(wr_module.WorkroomService, "_bot_instance", instance)
    return env


async def _link(user_id=WEB_STAFF, tg_id=STAFF):
    code = (await workroom_service.create_link_code(user_id, 1, BOT))["code"]
    return await workroom_service.link_account(BOT, tg_id, code)


async def test_link_code_is_sent_from_the_bot_and_used_once(web):
    await _enable()
    mine = await workroom_service.my_workrooms(WEB_STAFF, 1)
    assert mine == {
        "workrooms": [],
        "available": [{"bot_id": BOT, "bot_name": "Сталкер", "bot_username": "stalker_bot"}],
    }
    # other workspace sees nothing
    assert await workroom_service.my_workrooms(WEB_STAFF, 2) == {"workrooms": [], "available": []}

    code = (await workroom_service.create_link_code(WEB_STAFF, 1, BOT))["code"]
    with pytest.raises(WorkroomError):  # an outsider of the bot can't use it
        await workroom_service.link_account(BOT, OUTSIDER, code)
    assert (await workroom_service.link_account(BOT, STAFF, code))["username"] == "web7"
    with pytest.raises(WorkroomError):  # one use only
        await workroom_service.link_account(BOT, STAFF, code)

    mine = await workroom_service.my_workrooms(WEB_STAFF, 1)
    assert mine["available"] == [] and mine["workrooms"][0]["bot_id"] == BOT
    # staff list edits keep the link
    await workroom_service.add_staff(BOT, ADMIN, STAFF, "Иван")
    assert (await workroom_service.my_workrooms(WEB_STAFF, 1))["workrooms"][0]["name"] == "Иван"


async def test_admin_of_bot_links_without_being_in_staff_list(web):
    await _enable()
    await _link(WEB_OTHER, ADMIN)
    assert (await workroom_service.my_workrooms(WEB_OTHER, 1))["workrooms"][0]["admin"] is True


async def test_web_sees_the_same_projects_and_chats(web):
    await _enable(staff=(STAFF, OUTSIDER))
    await _link()
    with pytest.raises(WorkroomError):  # not linked
        await workroom_service.web_list_projects(BOT, WEB_OTHER)

    # a chat started in the bot shows up on the web, and vice versa
    bot_chat = await workroom_service.prepare(BOT, STAFF, "Иван")
    projects = await workroom_service.web_list_projects(BOT, WEB_STAFF)
    assert [p["name"] for p in projects] == ["Личное"] and projects[0]["is_owner"]
    shared = await workroom_service.web_create_project(BOT, WEB_STAFF, "Тендер", "shared", "КП")
    new = await workroom_service.web_new_chat(BOT, WEB_STAFF, shared["id"])
    chats = await workroom_service.web_list_chats(BOT, WEB_STAFF, shared["id"])
    assert [c["session_id"] for c in chats["chats"]] == [new["session_id"]]
    assert chats["chats"][0]["is_mine"]
    # creating a project on the web doesn't move the bot's active chat
    again = await workroom_service.prepare(BOT, STAFF, "Иван")
    assert again["session_id"] == bot_chat["session_id"]

    # access per chat: own private project chat yes, someone else's private no
    assert (await workroom_service.web_session(bot_chat["session_id"], WEB_STAFF))["project_name"]
    other = await workroom_service.prepare(BOT, OUTSIDER, "Пётр")
    with pytest.raises(WorkroomError):
        await workroom_service.web_session(other["session_id"], WEB_STAFF)
    with pytest.raises(WorkroomError):
        await workroom_service.web_session(new["session_id"], WEB_OTHER)
    assert await workroom_service.web_session("not-a-project-chat", WEB_STAFF) is None

    # writing from the web: bot's LLM and the project's prompt with instructions
    turn = await workroom_service.turn_settings(new["session_id"], "Иван")
    assert turn["llm_backend"] == "cloud:x"
    assert "Тендер" in turn["system_prompt"] and "КП" in turn["system_prompt"]
    assert "SALES" not in turn["system_prompt"]
