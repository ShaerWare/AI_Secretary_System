"""Own visit counter of the public site: who counts as a person, what is stored."""

from datetime import datetime

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from db.database import Base
from modules.monitoring import site_visits as sv
from modules.monitoring.models import SiteVisit


CHROME = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/159.0.0.0 Safari/537.36"
)


@pytest.fixture
async def service(test_engine, monkeypatch):
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    monkeypatch.setenv("SITE_VISITS_SECRET", "s" * 32)
    monkeypatch.setattr(sv, "AsyncSessionLocal", async_sessionmaker(test_engine))
    return sv.SiteVisitsService()


def beacon(view="abcdefgh1", **kw):
    return {"v": view, "p": "/", "r": "", "u": "", "a": 0, "s": 0, "o": 0, "w": 0, **kw}


async def today(service):
    return (await service.stats(1))["days"][0]


async def test_person_is_who_acted(service):
    await service.record(beacon(), "1.1.1.1", CHROME)
    assert (await today(service))["silent"] == 1
    await service.record(beacon(a=1, s=12), "1.1.1.1", CHROME)
    await service.record(beacon("abcdefgh2", p="/docs/"), "1.1.1.1", CHROME)
    day = await today(service)
    assert (day["people"], day["views"], day["silent"]) == (1, 2, 0)
    stats = await service.stats(7)
    assert stats["recent"][0]["seconds"] == 12
    assert stats["recent"][0]["pages"] == ["/", "/docs/"]


async def test_late_beacon_does_not_undo(service):
    await service.record(beacon(a=1, s=30), "1.1.1.1", CHROME)
    await service.record(beacon(a=0, s=5), "1.1.1.1", CHROME)
    assert (await service.stats(1))["recent"][0]["seconds"] == 30


async def test_robots_and_own_are_left_out(service):
    await service.record(beacon("robot0001", a=1), "2.2.2.2", CHROME + " Googlebot/2.1")
    await service.record(beacon("robot0002", a=1, w=1), "2.2.2.3", CHROME)
    await service.record(beacon("ownvisit1", a=1), "3.3.3.3", CHROME)
    await service.mark_own("3.3.3.3")  # marked after the visit — still ours
    await service.record(beacon("ownvisit2", a=1, o=1), "4.4.4.4", CHROME)
    day = await today(service)
    assert (day["people"], day["bots"], day["own"]) == (0, 2, 2)


async def test_no_address_or_browser_is_stored(service):
    await service.record(beacon(r="https://www.kwork.ru/x?y=1"), "5.5.5.5", CHROME)
    async with sv.AsyncSessionLocal() as s:
        row = (await s.scalars(select(SiteVisit))).one()
    stored = " ".join(str(getattr(row, c.name)) for c in SiteVisit.__table__.columns)
    assert "5.5.5.5" not in stored and "Chrome" not in stored
    assert row.source == "kwork.ru"


@pytest.mark.parametrize("bad", [{"v": "x"}, {"v": None}, {"p": "javascript:1"}, {"p": "/<b>"}])
async def test_malformed_beacon_is_refused(service, bad):
    assert await service.record(beacon(**bad), "1.1.1.1", CHROME) is False


def test_helpers():
    assert sv.source_of("VC", "https://vc.ru/") == "vc"
    assert sv.source_of("", "https://ai-sekretar24.ru/docs/") == ""
    assert sv.is_bot("curl/8.5.0") and not sv.is_bot(CHROME)
    assert not sv.is_bot("Mozilla/5.0 (Linux; Android 14; CUBOT P80) Chrome/159.0.0.0 Mobile")
    assert sv.day_of(datetime(2027, 1, 1, 21, 30)) == "2027-01-02"  # Moscow date
