"""An uploaded catalog end to end: storage, whose dialogue sees it, КП prices."""

from unittest.mock import AsyncMock

import pytest
import pytest_asyncio
from sqlalchemy import select

import db.models  # noqa: F401
from db.database import Base
from modules.chat import facade
from modules.core.models import Workspace
from modules.kp.extract import resolve_items
from modules.kp.service import kp_service
from modules.procurement import catalogs
from modules.procurement.catalog_import import build_offers, detect_mapping
from modules.procurement.catalogs import CatalogError, catalog_service
from modules.procurement.models import ProductOffer
from modules.procurement.service import offer_service


# 20 positions of a furniture shop: nothing electrical about them.
ROWS = [["Артикул", "Наименование", "Цена", "Остаток"]] + [
    *[[f"ST-{i}", f"Стол письменный {80 + i * 10} см", 5000 + i * 100, i] for i in range(1, 11)],
    *[[f"KR-{i}", f"Кресло офисное модель {i}", 9000 + i, None] for i in range(1, 8)],
    ["DV-1", "Диван угловой серый", "по запросу", 2],
    ["DV-2", "Диван прямой синий", 40000, 0],
    ["ZR-1", "Зеркало", 3000, 1],
]
FIELDS = {
    "filename": "price.xlsx",
    "currency": "RUB",
    "vat_add_percent": 0,
    "mapping": {},
    "report": {},
}


def offers_of(rows, currency="RUB"):
    return build_offers(rows, detect_mapping(rows), currency)[0]


@pytest_asyncio.fixture()
async def shop(test_engine, test_session_factory, monkeypatch):
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with test_session_factory() as session:
        session.add(Workspace(id=1, name="test", slug="test"))
        await session.commit()
    for module in ("procurement.service", "procurement.catalogs", "knowledge.service"):
        monkeypatch.setattr(f"modules.{module}.AsyncSessionLocal", test_session_factory)
    monkeypatch.setattr(kp_service, "provider", AsyncMock(return_value="local"))
    monkeypatch.setattr(kp_service, "own_currency", AsyncMock(return_value="RUB"))
    monkeypatch.setattr(
        "modules.procurement.rate_service.get_usd_kzt",
        AsyncMock(side_effect=AssertionError("no exchange rate for an own catalog")),
    )
    catalogs._by_collection.clear()
    yield test_session_factory
    catalogs._by_collection.clear()


async def create(name="Мебель", rows=ROWS, currency="RUB"):
    return await catalog_service.create(
        name,
        offers_of(rows, currency),
        {**FIELDS, "currency": currency},
        owner_id=None,
        workspace_id=1,
        created_by="t",
    )


async def test_kp_prices_come_from_the_file(shop):
    c = await create()
    sources = catalogs.offer_sources([c["collection_id"]])
    items, flags = await resolve_items(
        [
            {"query": "стол письменный 120 см", "qty": 2},
            {"query": "KR-3", "qty": 1},
            {"query": "зеркало", "qty": 1},
        ],
        sources=sources,
    )
    assert flags == []
    assert [(i["sku"], i["price"], i["count"]) for i in items] == [
        ("ST-4", 5400, 2),
        ("KR-3", 9003, 1),
        ("ZR-1", 3000, 1),
    ]


@pytest.mark.parametrize(
    "query",
    [
        "диван угловой серый",  # no price in the file
        "стол письменный 300 см",  # no such size
        "диван прямой красный",  # no such colour
        "холодильник",  # nothing like it
    ],
)
async def test_what_the_file_does_not_say_is_not_quoted(shop, query):
    c = await create()
    items, flags = await resolve_items(
        [{"query": query, "qty": 1}], sources=catalogs.offer_sources([c["collection_id"]])
    )
    assert items == [] and len(flags) == 1


async def test_another_currency_is_flagged_not_converted(shop):
    c = await create(currency="USD")
    items, flags = await resolve_items(
        [{"query": "KR-3", "qty": 1}], sources=catalogs.offer_sources([c["collection_id"]])
    )
    assert items == [] and "USD" in flags[0]


async def test_catalogs_do_not_mix(shop):
    a = await create()
    b = await create("Вторая", [["Наименование", "Цена"], ["Стол чужой", 1]])
    async with shop() as session:
        session.add(
            ProductOffer(source="site", source_key="s", name="Стол сайта", price=7, workspace_id=1)
        )
        await session.commit()

    async def names(sources):
        return {o["name"] for o in await offer_service.search("стол", limit=50, sources=sources)}

    assert await names(catalogs.offer_sources([b["collection_id"]])) == {"Стол чужой"}
    assert "Стол чужой" not in await names(catalogs.offer_sources([a["collection_id"]]))
    assert await names(None) == {"Стол сайта"}  # the built-in catalog is as before


async def test_second_upload_replaces_the_first(shop):
    c = await create()
    await catalog_service.replace(
        c["id"], offers_of([["Наименование", "Цена"], ["Зеркало", 3500]]), FIELDS
    )
    async with shop() as session:
        rows = (await session.scalars(select(ProductOffer))).all()
    assert [(r.name, r.price) for r in rows] == [("Зеркало", 3500)]
    with pytest.raises(CatalogError):  # an empty file must not wipe the catalog
        await catalog_service.replace(c["id"], [], FIELDS)
    async with shop() as session:
        assert len((await session.scalars(select(ProductOffer))).all()) == 1


async def test_delete_and_failed_create_leave_nothing(shop, monkeypatch):
    from modules.knowledge.service import knowledge_collection_service

    c = await create()
    await catalog_service.delete(c["id"])
    with pytest.raises(CatalogError):
        await create(rows=[["Наименование", "Цена"]])
    assert await catalog_service.get_all() == []
    assert await knowledge_collection_service.get_all() == []
    assert catalogs._by_collection == {}
    async with shop() as session:
        assert (await session.scalars(select(ProductOffer))).all() == []


async def test_without_a_dialogue_only_an_unambiguous_catalog_is_used(shop):
    assert await catalogs.sources_for_dialogue(None) is None
    a = await create()
    assert await catalogs.sources_for_dialogue(None) == [f"upload:{a['id']}"]
    await create("Вторая", [["Наименование", "Цена"], ["Лампа", 1]])
    assert await catalogs.sources_for_dialogue(None) is None


async def test_client_prompt_has_file_data_and_no_stalker_rules(shop):
    c = await create()
    ids = [c["collection_id"]]
    assert facade._is_procurement_session(ids, "selected")
    assert not facade._is_procurement_session(ids, "all")
    for source in ("telegram_bot", "admin"):
        prompt = await facade._inject_offer_context(
            "", "кресло офисное модель 3", {"source": source}, ids
        )
        line = next(ln for ln in prompt.splitlines() if "KR-3" in ln)
        assert "9003 RUB" in line and "наличие уточняется" in line
        assert "Stalker" not in prompt and "НДС 16%" not in prompt and "закуп" not in prompt
    nothing = await facade._inject_offer_context("", "холодильник", {"source": "admin"}, ids)
    assert "ничего не найдено" in nothing and "МАРШРУТ" not in nothing


async def test_channel_of_the_dialogue_decides(shop, monkeypatch):
    a = await create()
    await create("Вторая", [["Наименование", "Цена"], ["Лампа", 1]])
    config = {"rag_mode": "selected", "knowledge_collection_ids": [a["collection_id"]]}
    for service in ("bot_instance_service", "whatsapp_instance_service", "widget_instance_service"):
        monkeypatch.setattr(
            f"modules.chat.router.{service}.get_instance", AsyncMock(return_value=config)
        )
    for source in ("telegram_bot", "whatsapp", "widget"):
        chat = {"id": "c", "source": source, "source_id": "shop:123"}
        assert await catalogs.sources_for_dialogue(chat) == [f"upload:{a['id']}"], source


class TestApi:
    """The panel's path: inspect → import → search, and who may do it."""

    @pytest.fixture()
    def client(self, shop, monkeypatch):
        from fastapi import FastAPI
        from httpx import ASGITransport, AsyncClient

        from auth_manager import User, get_current_user
        from modules.procurement.router_catalogs import router

        monkeypatch.setattr(
            "modules.procurement.router_catalogs.audit_service.log", AsyncMock(return_value=None)
        )
        app = FastAPI()
        app.include_router(router)
        self.perms = {"sales": "edit", "wiki": "edit"}
        self.user = User(id=1, username="a", role="user")

        async def permissions(_user):
            return self.perms

        monkeypatch.setattr("auth_manager.get_user_permissions", permissions)
        app.dependency_overrides[get_current_user] = lambda: self.user
        return AsyncClient(transport=ASGITransport(app=app), base_url="http://t")

    async def test_full_path_and_isolation(self, client, shop):
        import json

        from auth_manager import User
        from modules.core.models import User as UserRow

        async with shop() as session:
            for i in (1, 2):
                session.add(
                    UserRow(id=i, username=f"u{i}", password_hash="x", salt="x", role="user")
                )
            await session.commit()
        text = "\n".join(";".join("" if v is None else str(v) for v in r) for r in ROWS)
        file = {"file": ("price.csv", text.encode(), "text/csv")}
        base = "/admin/procurement/catalogs"

        seen = (await client.post(f"{base}/inspect", files=file)).json()
        assert seen["mapping"]["columns"] == {"article": 0, "name": 1, "price": 2, "stock": 3}
        assert seen["report"]["imported"] == 20 and seen["report"]["without_price"] == 1
        assert (await client.get(base)).json()["catalogs"] == []  # inspecting saves nothing

        options = {"name": "Мебель", "currency": "RUB", **seen["mapping"]}
        created = await client.post(base, files=file, data={"options": json.dumps(options)})
        assert created.status_code == 200, created.text
        cid = created.json()["id"]
        again = await client.post(base, files=file, data={"options": json.dumps(options)})
        assert again.status_code == 409
        found = (await client.get(f"{base}/{cid}/search", params={"q": "зеркало"})).json()
        assert found["results"][0]["price"] == 3000

        # Next month: the same titles in another order, and the choice is kept.
        moved = "Цена;Наименование;Остаток;Артикул\n3500;Зеркало;;ZR-1".encode()
        seen = await client.post(
            f"{base}/inspect",
            files={"file": ("new.csv", moved, "text/csv")},
            data={"options": json.dumps({"headers": created.json()["mapping"]["headers"]})},
        )
        assert seen.json()["mapping"]["columns"] == {
            "article": 3,
            "name": 1,
            "price": 0,
            "stock": 2,
        }
        assert seen.json()["warnings"] == []

        self.user = User(id=2, username="b", role="user")
        assert (await client.get(base)).json()["catalogs"] == []
        assert (await client.get(f"{base}/{cid}/search", params={"q": "x"})).status_code == 404
        assert (await client.delete(f"{base}/{cid}")).status_code == 404

        self.user, self.perms = User(id=1, username="a", role="user"), {"sales": "view"}
        assert (await client.delete(f"{base}/{cid}")).status_code == 403


async def test_more_than_the_stock_is_not_promised(shop):
    c = await create()
    items, flags = await resolve_items(
        [{"query": "ST-4", "qty": 4}, {"query": "ST-4", "qty": 5}],
        sources=catalogs.offer_sources([c["collection_id"]]),
    )
    assert [i["delivery"] for i in items] == ["В наличии", "Срок уточняется"]
    assert len(flags) == 1


async def test_new_channel_keeps_its_collections(shop):
    from db.repositories.whatsapp_instance import WhatsAppInstanceRepository
    from db.repositories.widget_instance import WidgetInstanceRepository

    async with shop() as session:
        for repo in (WidgetInstanceRepository, WhatsAppInstanceRepository):
            made = await repo(session).create_instance(
                "w", rag_mode="selected", knowledge_collection_ids=[1, 2]
            )
            assert (made["rag_mode"], made["knowledge_collection_ids"]) == ("selected", [1, 2])
