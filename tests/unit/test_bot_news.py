"""Project news: every configured bot tells its own subscribers, once."""

import json

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

import db.models  # noqa: F401  — registers every table so FKs resolve
import modules.admin.router_github_webhook as webhook
import modules.channels.telegram.service as telegram_service
from db.database import Base
from db.repositories.bot_subscriber import BotSubscriberRepository
from modules.channels.telegram.models import BotGithubConfig, BotInstance


REPO = "ShaerWare/AI_Secretary_System"


@pytest_asyncio.fixture
async def factory(tmp_path, monkeypatch):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'news.db'}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    made = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    monkeypatch.setattr(webhook, "AsyncSessionLocal", made)
    monkeypatch.setattr(telegram_service, "AsyncSessionLocal", made)
    async with made() as session:
        for bot_id, token in (("one", "1:a"), ("two", "2:b")):
            session.add(BotInstance(id=bot_id, name=bot_id, bot_token=token))
            session.add(
                BotGithubConfig(
                    bot_id=bot_id,
                    repo_owner="ShaerWare",
                    repo_name="AI_Secretary_System",
                    comment_enabled=False,
                    broadcast_enabled=True,
                    events=json.dumps(["merged"]),
                )
            )
        await session.commit()
    yield made
    await engine.dispose()


@pytest.fixture
def telegram(monkeypatch):
    """Collects what goes to Telegram; users in ``blocked`` answer 403."""

    class Fake:
        sent: list = []
        blocked: set = set()

        def __init__(self, **_):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return False

        async def post(self, url, json):
            code = 403 if json["chat_id"] in self.blocked else 200
            if code == 200:
                Fake.sent.append((url.split("/bot")[1].split("/")[0], json))
            return type("R", (), {"status_code": code, "text": "x"})()

    Fake.sent, Fake.blocked = [], set()
    monkeypatch.setattr(webhook.httpx, "AsyncClient", Fake)
    return Fake


async def _subscribers(factory, bot_id):
    async with factory() as session:
        return await BotSubscriberRepository(session).get_active_subscribers(bot_id)


async def _merge(body):
    payload = {
        "action": "closed",
        "repository": {"full_name": REPO},
        "pull_request": {"number": 1, "merged": True, "title": "t", "body": body},
    }

    class Request:
        async def body(self):
            return json.dumps(payload).encode()

    return await webhook.handle_github_webhook(
        Request(), x_hub_signature_256=None, x_github_event="pull_request"
    )


async def test_meeting_the_bot_subscribes_but_never_against_the_persons_will(factory):
    service = telegram_service.telegram_session_service
    await service.register_user(7, "one", username="u")
    assert await _subscribers(factory, "one") == [7]
    assert await _subscribers(factory, "two") == []

    await service.set_news_subscription("one", 7, False)
    await service.register_user(7, "one", username="u")  # the bot process restarted
    assert await _subscribers(factory, "one") == []

    await service.set_news_subscription("one", 7, True)
    assert await _subscribers(factory, "one") == [7]


async def test_news_reaches_the_subscribers_of_both_bots(factory, telegram):
    service = telegram_service.telegram_session_service
    await service.register_user(7, "one")
    await service.register_user(7, "two")
    await service.register_user(8, "two")
    telegram.blocked = {8}

    await _merge(
        "text\n\n## NEWS\n\n🎉 **Заголовок <1>**\n\n[сайт](https://e.kz/?a=1&b=2)\n\n## Test plan\nx"
    )

    assert [(token, m["chat_id"]) for token, m in telegram.sent] == [("1:a", 7), ("2:b", 7)]
    message = telegram.sent[0][1]
    assert "<b>Заголовок &lt;1&gt;</b>" in message["text"]
    assert '<a href="https://e.kz/?a=1&amp;b=2">сайт</a>' in message["text"]
    assert "Test plan" not in message["text"]
    assert "news:unsubscribe" in json.dumps(message["reply_markup"])
    assert await _subscribers(factory, "two") == [7]  # the one who blocked the bot is gone


async def test_no_news_section_no_messages(factory, telegram):
    await telegram_service.telegram_session_service.register_user(7, "one")
    await _merge("just a fix")
    assert telegram.sent == []


def test_register_user_is_declared_once():
    """Two routers used to declare it; the one that won did not subscribe anybody."""
    from modules.channels.telegram.router import router as telegram_router
    from modules.sales.router_bot_sales import router as sales_router

    paths = [r.path for r in [*telegram_router.routes, *sales_router.routes]]
    assert sum(p.endswith("/register-user") for p in paths) == 1
