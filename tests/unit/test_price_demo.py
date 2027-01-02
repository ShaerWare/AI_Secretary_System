"""«КП по моему прайсу»: a visitor's price list → a catalog → a КП, and no traces left."""

import asyncio
import io
import json
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, MagicMock

import openpyxl
import pytest
import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select, update

import db.models  # noqa: F401
from db.database import Base
from modules.core.models import User, Workspace
from modules.knowledge.models import KnowledgeCollection
from modules.kp.service import kp_service
from modules.procurement import catalogs, price_demo
from modules.procurement.catalogs import catalog_service
from modules.procurement.models import PriceDemo, ProductCatalog, ProductOffer
from modules.procurement.price_demo import (
    DemoError,
    Quota,
    parse_request,
    read_price,
    table_from_text,
)
from modules.procurement.price_match import match_request
from modules.procurement.router_price_demo import router


PASTED = "\n".join(
    [
        "Стол письменный 120 см — 8 500 руб",
        "Кресло офисное Престиж — 12 900 руб",
        "Тумба выкатная белая — 4 300 руб",
        "Шкаф для документов — 15 000 руб",
        "Диван угловой серый — по запросу",
    ]
)


def xlsx(rows, cover=False):
    wb = openpyxl.Workbook()
    ws = wb.active
    if cover:
        ws.append(["Прайс-лист нашей компании"])
        ws = wb.create_sheet("Товары")
    for row in rows:
        ws.append(row)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


@pytest_asyncio.fixture()
async def site(test_engine, test_session_factory, monkeypatch):
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with test_session_factory() as session:
        session.add(Workspace(id=1, name="test", slug="test"))
        session.add(User(id=1, username="boss", password_hash="x", salt="x", role="admin"))
        await session.commit()
    for module in (
        "procurement.service",
        "procurement.catalogs",
        "procurement.price_demo",
        "knowledge.service",
    ):
        monkeypatch.setattr(f"modules.{module}.AsyncSessionLocal", test_session_factory)
    # As in production: the install's own КП are in tenge, in the PIM.
    monkeypatch.setattr(kp_service, "provider", AsyncMock(return_value="pim"))
    monkeypatch.setenv("PRICE_DEMO_LLM_BACKEND", "off")
    monkeypatch.setattr(price_demo, "uploads", Quota(100, 100, 60))
    monkeypatch.setattr("modules.procurement.router_price_demo.uploads", Quota(5, 100, 60))
    catalogs._by_collection.clear()
    catalogs._demo_collections.clear()
    yield test_session_factory
    catalogs._by_collection.clear()
    catalogs._demo_collections.clear()


@pytest_asyncio.fixture()
async def client(site):
    app = FastAPI()
    app.include_router(router)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
        yield c


# ─── Reading ──────────────────────────────────────────────


def test_pasted_lines():
    rows = table_from_text("Стол 120 - 5000\nКресло: 1 200,50 ₽\nАвтомат С16 25")
    assert rows[1:] == [["Стол 120", "5000"], ["Кресло", "1 200,50 ₽"], ["Автомат С16 25", "—"]]
    with pytest.raises(DemoError):
        table_from_text("Автомат С16 25\nКабель 3х2.5")


def test_cells_copied_from_excel_without_titles():
    r = read_price(None, "", "Стол письменный\t5000\nКресло офисное\t7000", "KZT")
    assert [o["price"] for o in r["offers"]] == [5000, 7000]
    assert r["fields"]["currency"] == "KZT"


def test_two_columns_of_numbers_are_asked_about_not_guessed():
    data = xlsx([["Стол письменный", 5000, 12], ["Кресло офисное", 7000, 30]])
    r = read_price(data, "p.xlsx", "", "RUB")
    assert (r["status"], r["reason"]) == ("columns", "unknown")
    assert [c["samples"][0] for c in r["columns"]] == ["Стол письменный", "5000", "12"]
    r = read_price(data, "p.xlsx", "", "RUB", {"header_row": -1, "name": 0, "price": 1})
    assert [o["price"] for o in r["offers"]] == [5000, 7000]


def test_purchase_price_is_never_taken_by_itself():
    data = xlsx([["Наименование", "Закупочная цена"], ["Стол", 100], ["Стул", 50]])
    assert read_price(data, "p.xlsx", "", "RUB")["reason"] == "purchase"


def test_cover_sheet_currency_and_cap():
    rows = [["Наименование", "Цена, тг"], *[[f"Товар номер {i}", i + 1] for i in range(1500)]]
    r = read_price(xlsx(rows, cover=True), "p.xlsx", "", "RUB")
    assert r["fields"]["currency"] == "KZT"
    assert len(r["offers"]) == price_demo.MAX_POSITIONS
    assert r["fields"]["report"]["truncated"]


def test_request_by_rules():
    text = "Здравствуйте! Нужны: стол письменный 120 см — 3 шт, 2 шт кресло офисное\nтумба x 4 шт. Пришлите КП"
    assert parse_request(text) == [
        {"query": "стол письменный 120 см", "qty": 3},
        {"query": "кресло офисное", "qty": 2},
        {"query": "тумба", "qty": 4},
    ]


# ─── End to end ───────────────────────────────────────────


async def test_upload_ask_pdf_delete(client, site):
    r = await client.post("/widget/price-demo", data={"text": PASTED})
    assert r.status_code == 200, r.text
    demo = r.json()
    assert (demo["status"], demo["positions"], demo["without_price"]) == ("ready", 5, 1)
    assert len(demo["kp"]["items"]) == 3 and demo["kp"]["sample"]
    assert demo["kp"]["total"] == sum(i["price"] * i["count"] for i in demo["kp"]["items"])
    assert demo["kp"]["currency"] == "₽"

    # A real collection, and a private one.
    async with site() as session:
        collection = await session.scalar(select(KnowledgeCollection))
        assert collection.owner_id == 1

    url = f"/widget/price-demo/{demo['token']}"
    kp = (
        await client.post(
            f"{url}/ask",
            json={"text": "Кресло офисное Престиж — 2 шт, диван угловой серый 1 шт, вертолёт 1 шт"},
        )
    ).json()
    assert [(i["name"], i["count"]) for i in kp["items"]] == [("Кресло офисное Престиж", 2)]
    assert kp["total"] == 25800
    assert [f["query"] for f in kp["flags"]] == ["диван угловой серый", "вертолёт"]
    assert (await client.get(url)).json()["kp"] == kp  # survives a page change

    pdf = await client.get(f"{url}/pdf")
    assert pdf.content.startswith(b"%PDF")

    assert (await client.delete(url)).status_code == 200
    assert (await client.get(url)).status_code == 404
    async with site() as session:
        for model in (PriceDemo, ProductCatalog, ProductOffer, KnowledgeCollection):
            assert await session.scalar(select(func.count()).select_from(model)) == 0


async def test_expired_and_excess_demos_are_deleted(client, site, monkeypatch):
    tokens = [
        (await client.post("/widget/price-demo", data={"text": PASTED})).json()["token"]
        for _ in range(3)
    ]
    async with site() as session:
        await session.execute(
            update(PriceDemo)
            .where(PriceDemo.token == tokens[2])
            .values(expires=datetime.utcnow() - timedelta(minutes=1))
        )
        await session.commit()
    assert (await client.get(f"/widget/price-demo/{tokens[2]}")).status_code == 404
    monkeypatch.setattr(price_demo, "MAX_ACTIVE", 1)
    await price_demo.price_demo_cleanup()
    async with site() as session:
        assert await session.scalar(select(func.count()).select_from(ProductCatalog)) == 0


async def test_demo_is_not_the_company_catalog(client, site):
    """A call on an install with one own catalog still sells from that catalog."""
    await client.post("/widget/price-demo", data={"text": PASTED})
    assert await catalogs.sources_for_dialogue(None) is None
    r = read_price(None, "", PASTED, "RUB")
    own = await catalog_service.create(
        "Свой", r["offers"], r["fields"], owner_id=1, workspace_id=1, created_by="boss"
    )
    assert await catalogs.sources_for_dialogue(None) == [catalogs.source_of(own["id"])]


async def test_bad_input_and_limits(client):
    bad = await client.post(
        "/widget/price-demo", files={"file": ("a.pdf", b"%PDF-1.4 xxx", "application/pdf")}
    )
    assert (bad.status_code, bad.json()["detail"]["code"]) == (422, "file")
    same = await client.post(
        "/widget/price-demo",
        data={"text": PASTED, "columns": json.dumps({"header_row": 0, "name": 1, "price": 1})},
    )
    assert same.status_code == 422
    big = await client.post("/widget/price-demo", content=b"x" * (6 * 1024 * 1024))
    assert big.status_code == 413
    for _ in range(3):
        await client.post("/widget/price-demo", data={"text": " "})
    # A forged X-Forwarded-For does not reset the limit.
    r = await client.post(
        "/widget/price-demo", data={"text": PASTED}, headers={"X-Forwarded-For": "9.9.9.9"}
    )
    assert r.status_code == 429


async def test_simultaneous_visitors(client, site):
    """One SQLite connection for everybody: nobody's price list may get lost."""
    made = await asyncio.gather(
        *(client.post("/widget/price-demo", data={"text": PASTED}) for _ in range(5))
    )
    assert [r.status_code for r in made] == [200] * 5
    urls = [f"/widget/price-demo/{r.json()['token']}" for r in made]
    asked = await asyncio.gather(
        *(
            client.post(f"{u}/ask", json={"text": f"Шкаф для документов {i} шт"})
            for i, u in enumerate(urls, 1)
        )
    )
    for i, (url, answer) in enumerate(zip(urls, asked, strict=True), 1):
        assert answer.json()["items"][0]["count"] == i
        assert (await client.get(url)).json()["kp"] == answer.json()


async def test_catalog_without_a_demo_row_is_swept(client, site):
    r = read_price(None, "", PASTED, "RUB")
    await catalog_service.create(
        "x", r["offers"], r["fields"], owner_id=1, workspace_id=1, created_by=catalogs.DEMO_AUTHOR
    )
    await price_demo.price_demo_cleanup()
    assert await catalog_service.get_all() == []


# ─── The model ────────────────────────────────────────────


QWEN = {
    "id": "qwen4",
    "provider_type": "llamacpp",
    "base_url": "http://127.0.0.1:18090/v1",
    "model_name": "qwen4",
}
CLAUDE = {
    "id": "claude",
    "provider_type": "claude_bridge",
    "base_url": "http://127.0.0.1:8787/v1",
    "model_name": "sonnet",
}


@pytest.fixture()
def paired(monkeypatch):
    """The server of a paired install: Qwen4 through the tunnel, Claude stands in."""
    from modules.llm import failover
    from modules.llm.service import cloud_provider_service

    monkeypatch.delenv("PRICE_DEMO_LLM_BACKEND", raising=False)
    monkeypatch.setattr(
        cloud_provider_service, "list_providers", AsyncMock(return_value=[CLAUDE, QWEN])
    )
    by_id = {p["id"]: p for p in (CLAUDE, QWEN)}
    monkeypatch.setattr(
        cloud_provider_service, "get_provider_with_key", AsyncMock(side_effect=by_id.get)
    )
    monkeypatch.setattr(failover.runtime, "enabled", True)
    monkeypatch.setattr(failover.runtime, "candidates", [CLAUDE])
    return failover


async def test_qwen_answers_while_it_is_up_and_claude_while_it_is_down(paired, monkeypatch):
    monkeypatch.setattr(paired, "is_down", lambda url: False)
    assert (await price_demo._llm()).model_name == "qwen4"
    monkeypatch.setattr(paired, "is_down", lambda url: True)
    assert (await price_demo._llm()).model_name == "sonnet"


async def test_without_a_local_model_no_paid_one_is_used(paired, monkeypatch):
    from modules.llm.service import cloud_provider_service

    monkeypatch.setattr(cloud_provider_service, "list_providers", AsyncMock(return_value=[CLAUDE]))
    assert await price_demo._llm() is None


async def test_slow_model_gives_way_to_rules_and_keeps_its_place(monkeypatch):
    release = asyncio.Event()
    calls = []

    async def slow(*_a, **_k):
        calls.append(1)
        await release.wait()

    monkeypatch.setattr(price_demo, "_llm", AsyncMock(return_value=object()))
    monkeypatch.setattr("modules.procurement.price_match.match_request", slow)
    monkeypatch.setattr(price_demo, "LLM_TIMEOUT", 0.05)
    for _ in range(4):
        items = await price_demo.read_request("стол письменный — 3 шт", [])
        assert items == [{"query": "стол письменный", "qty": 3}]
    assert len(calls) == price_demo.MAX_MODEL_CALLS
    release.set()
    await asyncio.gather(*price_demo._model_calls)
    await asyncio.sleep(0)
    assert not price_demo._model_calls


# ─── The model points at lines ────────────────────────────


class Model:
    def __init__(self, *items):
        self.items, self.prompt = list(items), ""

    def generate_response_from_messages(self, messages, stream=False):
        self.prompt = messages[-1]["content"]
        return json.dumps({"items": self.items}, ensure_ascii=False)


LINES = [
    {"name": "Цемент М500 25 кг", "price": 520},
    {"name": "Цемент М500 50 кг", "price": 940},
    {"name": "Замена розетки", "price": 450},
]


async def test_model_answers_with_line_numbers_only():
    model = Model(
        {"query": "поменять розетку", "qty": 6, "lines": ["L3 Замена розетки"]},
        {
            "query": "цемент М500",
            "qty": 7,
            "lines": ["L1 Цемент М500 25 кг", "L2 Цемент М500 50 кг"],
        },
        {"query": "цемент М400", "qty": 2, "lines": ["L1 Цемент М500 25 кг"]},
        {"query": "вертолёт", "qty": 1, "lines": ["L99 Вертолёт", "2", 1, True, "L0", "L1"]},
    )
    socket, cement, other, none = await match_request(model, "…", LINES)
    assert socket["offer"]["price"] == 450 and socket["qty"] == 6
    assert [o["price"] for o in cement["options"]] == [520, 940]
    assert "offer" not in other  # «М400» is not in the line, whatever the model says
    assert set(none) == {"query", "qty"}
    assert "520" not in model.prompt and "450" not in model.prompt


async def test_ask_uses_the_lines_and_names_the_variants(client, monkeypatch):
    text = "Цемент М500 25 кг\t520\nЦемент М500 50 кг\t940\nЗамена розетки\t450"
    demo = (await client.post("/widget/price-demo", data={"text": text})).json()
    model = Model(
        {"query": "поменять розетку", "qty": 6, "lines": ["L3 Замена розетки"]},
        {"query": "цемент", "qty": 1, "lines": ["L1 Цемент М500 25 кг", "L2 Цемент М500 50 кг"]},
    )
    monkeypatch.setattr(price_demo, "_llm", AsyncMock(return_value=model))
    kp = (await client.post(f"/widget/price-demo/{demo['token']}/ask", json={"text": "…"})).json()
    assert [(i["name"], i["price"], i["count"]) for i in kp["items"]] == [
        ("Замена розетки", 450, 6)
    ]
    assert "Цемент М500 50 кг — уточнить у клиента" in kp["flags"][0]["text"]
    model.items = []  # «вы работаете в субботу?»
    r = await client.post(f"/widget/price-demo/{demo['token']}/ask", json={"text": "…"})
    assert r.json()["detail"]["code"] == "no_items"


async def test_one_word_is_enough_when_only_one_position_fits(client):
    text = "Творог 9% 200 г\t98\nМолоко 2,5% 1 л\t84\nМолоко 3,2% 1 л\t89"
    demo = (await client.post("/widget/price-demo", data={"text": text})).json()
    kp = (
        await client.post(
            f"/widget/price-demo/{demo['token']}/ask", json={"text": "творог 20 шт, молоко 2 шт"}
        )
    ).json()
    assert [(i["name"], i["count"]) for i in kp["items"]] == [("Творог 9% 200 г", 20)]


def test_namesakes_at_different_prices_keep_what_tells_them_apart():
    rows = [
        ["Наименование", "Цвет", "Закупка", "Цена"],
        ["Стол 120", "белый", 30, 45],
        ["Стол 120", "дуб", 31, 47],
        ["Шкаф", "белый", 50, 88],
    ]
    offers = read_price(xlsx(rows), "p.xlsx", "", "KZT")["offers"]
    assert [(o["name"], o["price"]) for o in offers] == [
        ("Стол 120, белый", 45),
        ("Стол 120, дуб", 47),
        ("Шкаф", 88),
    ]


def test_english_titles():
    rows = [["SKU", "Product", "Unit price (USD)"], ["A1", "Oat milk", 2.4]]
    r = read_price(xlsx(rows), "p.xlsx", "", "RUB")
    assert r["offers"][0]["price"] == 2.4 and r["fields"]["currency"] == "USD"


def test_name_column_with_a_title_of_its_own():
    rows = [["Ткань", "Цена за м, руб", "Остаток, м"], ["Хлопок белый", 380, 120]]
    offers = read_price(xlsx(rows), "p.xlsx", "", "KZT")["offers"]
    assert [(o["name"], o["price"]) for o in offers] == [("Хлопок белый", 380)]


def test_other_columns_reach_the_model_but_purchase_prices_do_not():
    rows = [
        ["Услуга", "Тираж", "Себестоимость", "Дилерская цена", "Стоимость, руб"],
        ["Визитки двусторонние", "100 шт", 222, 333, 690],
        ["Листовки А6", "1000 шт", 444, 555, 2600],
    ]
    r = read_price(xlsx(rows), "p.xlsx", "", "KZT")
    assert [(o["name"], o["price"]) for o in r["offers"]] == [
        ("Визитки двусторонние", 690),
        ("Листовки А6", 2600),
    ]
    assert r["offers"][0]["extra"] == {"details": "Тираж: 100 шт"}


async def test_number_from_another_column_counts_as_named():
    offers = [{"name": "Michelin Primacy 4", "price": 9, "details": "Размер: 205/55 R16"}]
    model = Model({"query": "мишлен 205 55 16", "qty": 2, "lines": ["L1 Michelin Primacy 4"]})
    assert (await match_request(model, "…", offers))[0]["offer"]["price"] == 9
    assert "Размер: 205/55 R16" in model.prompt


async def test_file_with_an_edition_column_end_to_end(client, monkeypatch):
    rows = [["Услуга", "Тираж", "Стоимость, руб"], ["Визитки", "100 шт", 690]]
    r = await client.post("/widget/price-demo", files={"file": ("p.xlsx", xlsx(rows))})
    assert r.status_code == 200 and r.json()["positions"] == 1
    model = Model({"query": "визитки", "qty": 300, "pack": 100, "lines": ["L1 Визитки"]})
    monkeypatch.setattr(price_demo, "_llm", AsyncMock(return_value=model))
    url = f"/widget/price-demo/{r.json()['token']}/ask"
    kp = (await client.post(url, json={"text": "300 визиток"})).json()
    assert "Тираж: 100 шт" in model.prompt and kp["total"] == 2070


@pytest.mark.parametrize(
    ("line", "said", "unit", "pack", "units", "noted"),
    [
        ("Визитки, 100 шт", 300, "визиток", 100, 3, False),
        ("Визитки, 100 шт", 500, "визиток", 1, 5, True),  # the model forgot the pack
        ("Визитки, 100 шт", 250, "шт", 100, 3, False),
        ("Визитки, 100 шт", 200, "упаковок", 100, 200, False),
        ("Визитки, 100 шт", 2, "комплекта", 1, 2, False),
        ("Скоба, 1000 шт", 5, "штук", 1000, 5, True),  # nobody buys five staples
        ("Саморез, 200 шт", 50, "шт", 200, 1, True),
        ("Ролл 8 шт", 20, "роллов", 1, 20, False),
        ("Яйцо 10 шт", 30, "яиц", 10, 3, False),
        ("Молоток", 5, "шт", 777, 5, False),  # the line says nothing of 777
    ],
)
async def test_pieces_are_counted_in_packs_by_the_code(line, said, unit, pack, units, noted):
    model = Model({"query": "x", "qty": said, "unit": unit, "pack": pack, "lines": [f"L1 {line}"]})
    (got,) = await match_request(model, "…", [{"name": line}])
    assert (got["qty"], "note" in got) == (units, noted)


async def test_shortened_name_is_accepted_only_for_the_closest_line():
    offers = [{"name": "Яйцо куриное С1 10 шт"}, {"name": "Яйцо куриное С0 10 шт"}]
    model = Model(
        {"query": "яйца С1", "qty": 1, "lines": ["L1 Яйцо куриное С1"]},
        {"query": "яйца С0", "qty": 1, "lines": ["L1 Яйцо куриное С0"]},
    )
    first, slipped = await match_request(model, "…", offers)
    assert first["offer"] is offers[0]
    assert "offer" not in slipped


async def test_answer_that_is_not_json_is_asked_for_once_more(monkeypatch):
    good = '{"items": [{"query": "яйца", "qty": 1, "lines": ["L1 Яйцо"]}]}'
    llm = MagicMock()
    llm.generate_response_from_messages.side_effect = ["Вот ваш подбор:", good]
    (got,) = await match_request(llm, "яйца", [{"name": "Яйцо"}])
    assert got["offer"]["name"] == "Яйцо"

    llm.generate_response_from_messages.side_effect = ["нет", "нет", good]
    assert await match_request(llm, "яйца", [{"name": "Яйцо"}]) is None

    monkeypatch.setattr("modules.procurement.price_match.RETRY_WITHIN", -1)
    llm.generate_response_from_messages.side_effect = [good]
    assert await match_request(llm, "яйца", [{"name": "Яйцо"}]) is None


async def test_line_the_model_overlooked_becomes_a_question():
    offers = [{"name": "Шёлк искусственный красный"}, {"name": "Кофемашина красная"}]
    model = Model(
        {"query": "красного шелка", "qty": 3, "lines": []},
        {"query": "синего шелка", "qty": 3, "lines": []},
        {"query": "красный кофе", "qty": 1, "lines": []},
    )
    silk, blue, coffee = await match_request(model, "…", offers)
    assert silk["options"] == [offers[0]]
    assert blue["options"] == coffee["options"] == []


@pytest.mark.parametrize(
    "qty, line, noted",
    [(1, "Шина R16", True), (4, "Шина R16", False), (1, "Комплект шин R16", False)],
)
async def test_a_set_counted_as_one_is_noted(qty, line, noted):
    model = Model({"query": "шина", "unit": "комплект", "qty": qty, "lines": [f"L1 {line}"]})
    (got,) = await match_request(model, "комплект шин", [{"name": line}])
    assert ("note" in got, got["qty"]) == (noted, qty)


@pytest.mark.parametrize("text, noted", [("все четыре колеса", True), ("4 комплекта", False)])
async def test_pieces_of_a_line_sold_by_set_are_noted(text, noted):
    line = "Шиномонтаж R18, комплект"
    model = Model({"query": "переобуть", "qty": 4, "lines": [f"L1 {line}"]})
    (got,) = await match_request(model, text, [{"name": line}])
    assert ("note" in got) is noted


async def test_model_corrects_itself_below_the_first_answer():
    first = '{"items": [{"query": "дюбели", "qty": 250, "lines": []}]}'
    second = '{"items": [{"query": "дюбели", "qty": 250, "lines": ["L1 Дюбель 6х40"]}]}'
    llm = MagicMock()
    for raw in (
        f"{first}\n\nWait — it fits {{any}}.\n\n{second}",
        f"```json\n{second}\n```\nГотово",
    ):
        llm.generate_response_from_messages.side_effect = [raw]
        (got,) = await match_request(llm, "дюбели 250 штук", [{"name": "Дюбель 6х40"}])
        assert got["offer"]["name"] == "Дюбель 6х40"


async def test_missing_position_is_looked_for_again():
    def answer(*items):
        return json.dumps({"items": list(items)}, ensure_ascii=False)

    offers = [{"name": "Almond milk"}, {"name": "Caramel syrup"}]
    milk = {"query": "миндальное молоко", "qty": 6, "lines": ["L1 Almond milk"]}
    syrup = {"query": "карамельный сироп", "qty": 2, "lines": []}
    found = {**syrup, "lines": ["L2 Caramel syrup"]}
    llm = MagicMock()
    llm.generate_response_from_messages.side_effect = [answer(milk, syrup), answer(found)]
    got = await match_request(llm, "…", offers)
    assert [(r["offer"]["name"], r["qty"]) for r in got] == [
        ("Almond milk", 6),
        ("Caramel syrup", 2),
    ]
    asked = llm.generate_response_from_messages.call_args[0][0][-1]["content"]
    assert "карамельный сироп — 2" in asked and "миндальное" not in asked

    # the second look failed: the first answer stands
    llm.generate_response_from_messages.side_effect = [answer(milk, syrup), RuntimeError()]
    first, second = await match_request(llm, "…", offers)
    assert first["offer"] is offers[0] and second["options"] == []


async def test_code_is_found_whatever_the_model_says():
    offers = [{"name": "Молоток", "article": "9"}, {"name": "Саморез", "article": "1"}]
    model = Model({"query": "код 9", "qty": 5, "lines": []})
    (got,) = await match_request(model, "код 9 - 5 штук", offers)
    assert (got["offer"], got["qty"]) == (offers[0], 5)


async def test_request_waits_for_a_busy_model(monkeypatch):
    async def answer(*_a, **_k):
        await asyncio.sleep(0.05)
        return [{"query": "стол", "qty": 1, "options": []}]

    monkeypatch.setattr(price_demo, "_llm", AsyncMock(return_value=object()))
    monkeypatch.setattr("modules.procurement.price_match.match_request", answer)
    got = await asyncio.gather(*(price_demo.read_request("стол", []) for _ in range(5)))
    assert all("options" in items[0] for items in got)


async def test_code_is_found_without_a_model(client):
    rows = [["Код", "Товар", "Цена"], [3, "Скоба 8 мм, 1000 шт", 75], [1, "Молоток", 540]]
    demo = (await client.post("/widget/price-demo", files={"file": ("p.xlsx", xlsx(rows))})).json()
    url = f"/widget/price-demo/{demo['token']}/ask"
    kp = (await client.post(url, json={"text": "код 3 — 5 штук"})).json()
    assert [(i["name"], i["count"]) for i in kp["items"]] == [("Скоба 8 мм, 1000 шт", 5)]


async def test_slip_to_the_neighbour_line_is_caught():
    offers = [{"name": f"Автомат {b} 1P {c}"} for b in ("IEK", "EKF") for c in ("C10", "C16")]
    model = Model(
        {"query": "иэк С10", "qty": 4, "lines": ["L3 Автомат IEK 1P C10 [раздел Автоматы]"]},
        {"query": "иэк С16", "qty": 1, "lines": ["L3 Автомат IEK С16"]},
    )
    right, unknown = await match_request(model, "…", offers)
    assert right["offer"]["name"] == "Автомат IEK 1P C10"
    assert set(unknown) == {"query", "qty"}  # left to the search by words


async def test_look_alike_letters_are_the_same_name():
    offers = [{"name": "Яйцо куриное С1 10 шт"}, {"name": "Костюм «Тёплый»"}]
    model = Model(
        {"query": "яйца", "qty": 30, "pack": 10, "lines": ["L1 Яйцо куриное C1 10 шт"]},
        {"query": "костюм", "qty": 1, "lines": ['L2 Костюм "Теплый"']},
    )
    eggs, suit = await match_request(model, "…", offers)
    assert eggs["offer"] is offers[0] and eggs["qty"] == 3
    assert suit["offer"] is offers[1]
