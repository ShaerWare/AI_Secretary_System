"""Доставка утверждённого сообщения в Telegram и в чат на сайте."""

import json
import types

import httpx
import pytest
import pytest_asyncio

import db.models  # noqa: F401  — registers every table so FKs resolve
from db.database import Base
from modules.channels.telegram import notify
from modules.channels.telegram import service as telegram_module
from modules.channels.widget import router_public
from modules.chat import service as chat_module
from modules.chat.models import ChatSession
from modules.core.models import Workspace
from modules.outbound import sender


TOKEN = "123:secret"


@pytest.fixture()
def telegram(monkeypatch):
    calls = []
    answers = []

    async def get_instance_with_token(bot_id):
        return {"bot_token": TOKEN} if bot_id == "shop" else None

    async def send_message(client, token, payload):
        calls.append((token, payload))
        answer = answers.pop(0) if answers else 200
        if isinstance(answer, Exception):
            raise answer
        return httpx.Response(answer, text="{}")

    monkeypatch.setattr(
        telegram_module,
        "bot_instance_service",
        types.SimpleNamespace(get_instance_with_token=get_instance_with_token),
    )
    monkeypatch.setattr(notify, "send_message", send_message)
    return types.SimpleNamespace(calls=calls, answers=answers)


async def test_telegram_delivery(telegram):
    await sender.deliver("telegram", "shop", "5001", "КП: https://x/cp")
    assert telegram.calls == [(TOKEN, {"chat_id": "5001", "text": "КП: https://x/cp"})]


async def test_telegram_failures_are_readable_and_hide_the_token(telegram):
    telegram.answers += [403, httpx.ReadTimeout(f"https://api.telegram.org/bot{TOKEN}/x")]
    with pytest.raises(sender.DeliveryError, match="остановил бота"):
        await sender.deliver("telegram", "shop", "5001", "т")
    with pytest.raises(sender.DeliveryError) as e:
        await sender.deliver("telegram", "shop", "5001", "т")
    assert TOKEN not in str(e.value)
    with pytest.raises(sender.DeliveryError, match="не найден"):
        await sender.deliver("telegram", "other", "5001", "т")


@pytest_asyncio.fixture()
async def widget(test_engine, test_session_factory, monkeypatch):
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with test_session_factory() as session:
        session.add(Workspace(id=1, name="test", slug="test"))
        await session.flush()
        for sid, source in (("w1", "widget"), ("a1", "admin")):
            session.add(
                ChatSession(id=sid, title="t", source=source, source_id="site", workspace_id=1)
            )
        await session.commit()
    monkeypatch.setattr(chat_module, "AsyncSessionLocal", test_session_factory)
    monkeypatch.setattr(router_public, "AsyncSessionLocal", test_session_factory)
    return test_session_factory


async def test_widget_message_is_offered_to_the_open_chat(widget):
    await chat_module.chat_service.add_message("w1", "user", "Пришлите КП")
    await chat_module.chat_service.add_message("w1", "assistant", "Готовим")
    await sender.deliver("widget", "site", "w1", "КП: https://x/cp")

    pushed = (await router_public.widget_pushed_messages("w1"))["messages"]
    assert [m["content"] for m in pushed] == ["КП: https://x/cp"]
    # то же сообщение с тем же id есть и в истории — виджет не покажет его дважды
    history = (await router_public.widget_get_session("w1"))["session"]["messages"]
    assert history[-1]["id"] == pushed[0]["id"]


async def test_pushed_endpoint_does_not_open_other_chats(widget):
    await chat_module.chat_service.add_message(
        "a1", "assistant", "внутреннее", extra_data=json.dumps({"pushed": True})
    )
    assert (await router_public.widget_pushed_messages("a1"))["messages"] == []
    with pytest.raises(sender.DeliveryError):
        await sender.deliver("widget", "site", "a1", "т")


async def test_contact_form_is_kept_with_the_dialogue(widget):
    await router_public._remember_contact("w1", {"name": "Азамат", "phone": "", "email": "a@b.kz"})
    async with widget() as session:
        chat = await session.get(ChatSession, "w1")
        assert json.loads(chat.visitor_metadata)["contact"] == {"name": "Азамат", "email": "a@b.kz"}
