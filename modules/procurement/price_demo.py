"""«КП по моему прайсу» on the website: a visitor's price list → a КП in seconds.

No person takes part. The file becomes an ordinary uploaded catalog with its own
private collection (visible to the owner in «CRM → Каталог»), a sample request is
put together from its positions, and the same search that serves real dialogues
prices it. Then the visitor writes requests as a client would.

Nothing is sent to anybody, so the rule «a human approves every send» holds: the
visitor only looks at a draft.

The endpoint is public, hence the small limits: every demo adds rows to
``product_offers``, which the search of the real catalog walks through.
"""

import asyncio
import logging
import os
import re
import secrets
import time
from collections import deque
from datetime import date, datetime, timedelta
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from db.database import AsyncSessionLocal
from db.retry import retry_on_busy
from modules.procurement import catalog_import as ci
from modules.procurement.catalogs import DEMO_AUTHOR, CatalogError, catalog_service, source_of
from modules.procurement.models import PriceDemo, ProductCatalog, ProductOffer
from modules.procurement.service import offer_service


logger = logging.getLogger(__name__)

MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_UNPACKED_BYTES = 30 * 1024 * 1024
MAX_POSITIONS = 300
MAX_READ_ROWS = 1000
MAX_SHEETS = 5
MAX_ACTIVE = 50
MAX_TEXT_CHARS = 20_000
MAX_REQUEST_CHARS = 1000
KEEP_DAYS = 7
LLM_TIMEOUT = 45
MAX_MODEL_CALLS = 2

SAMPLE_QTY = (10, 5, 2)
CURRENCY_SIGNS = {"RUB": "₽", "KZT": "₸", "USD": "$", "EUR": "€", "BYN": "Br"}

_parse_slots = asyncio.Semaphore(1)
# All sessions share one SQLite connection: a neighbour's ROLLBACK may take our
# INSERT with it (known issue #13). So writes go one at a time, are read back and repeated.
_write_lock = asyncio.Lock()
ATTEMPTS = 3


class DemoError(Exception):
    """``code`` is what the widget translates, the text is Russian."""

    def __init__(self, code: str, message: str, status_code: int = 422):
        super().__init__(message)
        self.code = code
        self.status_code = status_code


# ─── Limits ───────────────────────────────────────────────


class Quota:
    """Sliding window in memory: the orchestrator is one process."""

    def __init__(self, per_ip: int, total: int, window: int):
        self.per_ip, self.total, self.window = per_ip, total, window
        self._hits: deque[tuple[float, str]] = deque()

    def take(self, ip: str) -> bool:
        now = time.monotonic()
        while self._hits and self._hits[0][0] <= now - self.window:
            self._hits.popleft()
        if len(self._hits) >= self.total or sum(1 for _, i in self._hits if i == ip) >= self.per_ip:
            return False
        self._hits.append((now, ip))
        return True


DAY = 24 * 3600
uploads = Quota(per_ip=15, total=200, window=DAY)
questions = Quota(per_ip=60, total=1000, window=DAY)


# ─── The file ─────────────────────────────────────────────

# «Название — цена», «Название: цена», «Название, цена». Without a separator
# «Автомат С16 25» has no price: the number may be a part of the name.
_LINE_RE = re.compile(
    r"^(?P<name>.*[^\s—–:|,-])(?:\s*[—–|:]\s*|\s+-\s*|,\s+|\s{2,})"
    r"(?P<price>\d[\d\s.,]*(?:₽|₸|\$|€|руб\w*\.?|р\.?|тг\.?|тенге)?(?:\s*/\s*\w{1,5}\.?)?)$",
    re.IGNORECASE,
)


_NO_PRICE_RE = re.compile(
    r"\s*[—–|:,-]\s*(?:цена\s+)?(?:по запросу|договорн\w*|уточня\w*|on request)\s*$", re.IGNORECASE
)


def _name_only(line: str) -> str:
    return _NO_PRICE_RE.sub("", line.strip())


def table_from_text(text: str) -> list[list[Any]]:
    """Pasted lines → rows: cells copied from Excel, or «Название — цена»."""
    lines = [ln.rstrip() for ln in text.splitlines() if ln.strip()]
    for sep in ("\t", ";"):
        if lines and sum(sep in ln for ln in lines) >= len(lines) * 0.6:
            return ci.read_table("\n".join(lines).encode(), "pasted.csv")["rows"]
    rows = []
    for ln in lines:
        m = _LINE_RE.match(ln.strip())
        # «—»: a position without a price, not a heading between the products.
        rows.append([m["name"].strip(), m["price"].strip()] if m else [_name_only(ln), "—"])
    if not any(ci.parse_price(r[1]) for r in rows):
        raise DemoError("format", "Не вижу цен. Пишите по строке на товар: «Название — цена»")
    return [["Наименование", "Цена"], *rows]


def _mostly(values: list[Any], test: Any) -> bool:
    filled = [v for v in values if ci._text(v)]
    return bool(filled) and sum(1 for v in filled if test(v)) >= len(filled) * 0.7


def guess_columns(rows: list[list[Any]]) -> dict[str, int]:
    """A table without titles: the longest texts are names, the only numbers are
    prices. With two columns of numbers nobody knows which is the price — ask."""
    sample = rows[:50]
    width = max((len(r) for r in sample), default=0)
    columns = {c: [r[c] if c < len(r) else None for r in sample] for c in range(width)}
    texts = {
        c: sum(len(ci._text(v)) for v in values) / len(values)
        for c, values in columns.items()
        if _mostly(values, lambda v: re.search(r"[^\W\d_]{2}", ci._text(v)))
    }
    if not texts:
        return {}
    name = max(texts, key=lambda c: texts[c])
    numbers = [c for c, v in columns.items() if c != name and _mostly(v, ci.parse_price)]
    return {"name": name, "price": numbers[0]} if len(numbers) == 1 else {"name": name}


def detect_currency(rows: list[list[Any]], mapping: dict[str, Any], default: str) -> str:
    col = mapping["columns"].get("price")
    start = max(mapping["header_row"], 0)
    cells = [ci._text(r[col]) for r in rows[start : start + 20] if col is not None and col < len(r)]
    text = " ".join(cells).casefold()
    for currency, pattern in (
        ("KZT", r"₸|тенге|\bтг\b|kzt"),
        ("RUB", r"₽|руб|\bр\.|rub"),
        ("USD", r"\$|usd"),
        ("EUR", r"€|eur"),
    ):
        if re.search(pattern, text):
            return currency
    return default


def _column_choice(rows: list[list[Any]], mapping: dict[str, Any], reason: str) -> dict[str, Any]:
    head = mapping["header_row"]
    body = [r for r in rows[head + 1 : head + 40] if sum(bool(ci._text(v)) for v in r) > 1]
    width = max((len(r) for r in body), default=0)
    out = []
    for c in range(width):
        values = [t for t in (ci._text(r[c]) if c < len(r) else "" for r in body) if t]
        title = ci._text(rows[head][c]) if head >= 0 and c < len(rows[head]) else ""
        if values or title:
            out.append({"index": c, "title": title[:60], "samples": [v[:60] for v in values[:3]]})
    return {
        "status": "columns",
        "reason": reason,
        "columns": out,
        "header_row": head,
        "guess": {k: mapping["columns"].get(k) for k in ("name", "price")},
    }


def read_price(
    data: Optional[bytes],
    filename: str,
    text: str,
    currency: str,
    chosen: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """``{"status": "columns", …}`` — ask the visitor which column is what — or
    ``{"status": "ok", "offers", "fields"}``. Blocking, no DB."""
    sheet = ""
    if data is None:
        rows = table_from_text(text)
        mapping = ci.detect_mapping(rows)
    else:
        sheets: list[Optional[str]] = [None]
        best: Optional[tuple[int, str, list, dict]] = None
        for n in range(MAX_SHEETS):
            if n >= len(sheets):
                break
            try:
                table = ci.read_table(
                    data, filename, sheets[n], MAX_UNPACKED_BYTES, stop_after=MAX_READ_ROWS
                )
            except ci.CatalogFileError:
                if best or n + 1 < len(sheets):
                    continue  # an empty cover sheet
                raise
            if n == 0:
                sheets += [s for s in table["sheets"] if s != table["sheet"]]
            guess = ci.detect_mapping(table["rows"])
            score = 2 * ("price" in guess["columns"]) + ("name" in guess["columns"])
            if best is None or score > best[0]:
                best = (score, table["sheet"], table["rows"], guess)
            if score == 3:
                break
        if best is None:
            raise DemoError("empty", "В файле не нашлось таблицы с данными")
        _score, sheet, rows, mapping = best

    warnings = mapping.pop("warnings", [])
    if chosen:
        mapping = {
            "header_row": chosen["header_row"],
            "columns": {**mapping["columns"], "name": chosen["name"], "price": chosen["price"]},
        }
        picked = (chosen["name"], chosen["price"])
        mapping["columns"] = {
            k: c for k, c in mapping["columns"].items() if k in ("name", "price") or c not in picked
        }
    elif mapping["header_row"] < 0:
        # «Модель | Размер | Цена за шт»: one known title is enough when it is the price.
        for i, row in enumerate(rows[: ci.HEADER_SCAN_ROWS]):
            price = ci._match_header(row)[0].get("price")
            below = [r[price] for r in rows[i + 1 : i + 6] if price is not None and price < len(r)]
            if any(ci.parse_price(v) for v in below):
                mapping["header_row"], mapping["columns"] = i, {"price": price}
                break
        else:
            mapping["columns"] = guess_columns(rows)
    if not chosen and "price" in mapping["columns"] and "name" not in mapping["columns"]:
        # «Ткань», «Услуга», «Модель»: the title is the trade's own word.
        guess = guess_columns(rows[mapping["header_row"] + 1 :]).get("name")
        if guess is not None and guess not in mapping["columns"].values():
            mapping["columns"]["name"] = guess
    if "name" not in mapping["columns"] or "price" not in mapping["columns"]:
        purchase = any("закупочн" in w for w in warnings)
        return _column_choice(rows, mapping, "purchase" if purchase else "unknown")

    mapping = ci.clean_mapping(mapping)
    currency = detect_currency(rows, mapping, currency)
    offers, report = ci.build_offers(rows, mapping, currency)
    if not any(o["price"] for o in offers):
        return _column_choice(rows, mapping, "no_price")
    report["truncated"] = len(offers) > MAX_POSITIONS or len(rows) >= MAX_READ_ROWS
    offers = offers[:MAX_POSITIONS]
    report["imported"] = len(offers)
    report["without_price"] = sum(1 for o in offers if not o["price"])
    return {
        "status": "ok",
        "offers": offers,
        "fields": {
            "filename": filename[:300],
            "currency": currency,
            "vat_add_percent": 0,
            "mapping": {**mapping, "sheet": sheet},
            "report": report,
        },
    }


# ─── The request ──────────────────────────────────────────

_UNIT = r"(?:шт\w*|штук\w*|м|метр\w*|кг|уп\w*|компл\w*|рул\w*|pcs|дана|dana)"
_QTY_END_RE = re.compile(rf"[\s,]*[—–\-x×х*]?\s*(\d{{1,6}})\s*{_UNIT}\.?$", re.IGNORECASE)
_QTY_DASH_RE = re.compile(r"\s*(?:[—–×*]|\s-)\s*(\d{1,6})$")
_QTY_START_RE = re.compile(rf"^(\d{{1,6}})\s*{_UNIT}\.?\s+", re.IGNORECASE)
_CODE_RE = re.compile(
    r"^(?:код(?:\s+товара)?|артикул|арт\.?|sku|code)\s*[:№#]?\s*(\S*\d\S*)$", re.IGNORECASE
)
_LEAD_RE = re.compile(
    r"^(?:(?:здравствуйте|добрый \w+|привет|hello|hi|сәлеметсіз бе)[\s,.!]*"
    r"|(?:мне |нам )?(?:нуж\w+|надо|need|керек|просчитайте|пришлите кп на)[\s:]+)+",
    re.IGNORECASE,
)


def parse_request(text: str) -> list[dict[str, Any]]:
    """«Стол — 3 шт, кресло 2 шт» without a model: the answer must not depend on one."""
    from modules.kp.extract import is_kp_request

    items = []
    for raw in re.split(r"\n|;|,(?=\s)|(?<=[а-яёa-z])[.!?](?:\s|$)", text, flags=re.IGNORECASE):
        part = _LEAD_RE.sub("", raw.strip()).strip(" .!?:")
        qty = 1
        for rx in (_QTY_END_RE, _QTY_DASH_RE, _QTY_START_RE):
            m = rx.search(part)
            if m and int(m.group(1)) > 0:
                qty, part = int(m.group(1)), (part[: m.start()] + part[m.end() :]).strip(" .,:—–-")
                break
        code = _CODE_RE.match(part)
        part = code[1] if code else part
        if (code or len(part) >= 2) and not is_kp_request(part):
            items.append({"query": part[:200], "qty": qty})
    return items[:20]


async def _llm() -> Any:
    """The model for free-form requests, chosen as for widgets and bots: the local
    Qwen4 while the workstation is on, its cloud stand-in (``modules/llm/failover.py``)
    while it is off.

    PRICE_DEMO_LLM_BACKEND=cloud:<id> names another provider, ``off`` — rules only.
    With no local provider there is no model either: this endpoint is public and
    must not start spending a paid plan on its own.
    """
    from cloud_llm_service import CloudLLMService
    from modules.llm.service import cloud_provider_service

    backend = os.getenv("PRICE_DEMO_LLM_BACKEND", "").strip()
    try:
        if not backend:
            for p in await cloud_provider_service.list_providers(enabled_only=True):
                if p.get("provider_type") in ("llamacpp", "strata"):
                    backend = f"cloud:{p['id']}"
                    break
        if not backend.startswith("cloud:"):
            return None
        config = await cloud_provider_service.get_provider_with_key(backend.split(":", 1)[1])
        return CloudLLMService(config) if config else None
    except Exception:
        logger.warning("price demo: model %s is unavailable", backend, exc_info=True)
        return None


_model_calls: set[asyncio.Task] = set()


async def _ask_model(text: str, offers: list[dict[str, Any]]) -> Optional[list[dict[str, Any]]]:
    """None when the model is silent, slow or busy with other visitors all this time.

    A call cannot be interrupted: after the timeout its thread still waits for the
    model. So calls are counted until they really end, or a handful of visitors
    would take the threads that answer clients in the other channels.
    """
    deadline = time.monotonic() + LLM_TIMEOUT
    while len(_model_calls) >= MAX_MODEL_CALLS:
        if time.monotonic() >= deadline:
            logger.warning("price demo: the model is busy, the request is read by rules")
            return None
        await asyncio.sleep(min(0.2, LLM_TIMEOUT))
    from modules.procurement.price_match import match_request

    async def call() -> Optional[list[dict[str, Any]]]:
        llm = await _llm()
        return await match_request(llm, text, offers) if llm else None

    task = asyncio.create_task(call())
    _model_calls.add(task)
    task.add_done_callback(_model_calls.discard)
    done, _ = await asyncio.wait({task}, timeout=max(deadline - time.monotonic(), 0))
    if not done:
        logger.warning("price demo: the model is slow, the request is read by rules")
        return None
    if task.exception():
        logger.warning("price demo: the model failed: %s", task.exception())
        return None
    return task.result()


async def read_request(text: str, offers: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """What the client wants: ``{"query", "qty"}`` with the position itself
    (``offer``) or the variants to choose from (``options``) where the model saw them."""
    parsed = await _ask_model(text, offers)
    return parse_request(text) if parsed is None else parsed


# ─── Service ──────────────────────────────────────────────


class PriceDemoService:
    async def create(
        self,
        data: Optional[bytes],
        filename: str,
        text: str,
        currency: str,
        chosen: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        async with _parse_slots:
            try:
                parsed = await asyncio.to_thread(read_price, data, filename, text, currency, chosen)
            except ci.CatalogFileError as e:
                raise DemoError("file", str(e)) from e
        if parsed["status"] != "ok":
            return parsed

        owner = await self._owner()
        async with _write_lock:
            await self._cleanup(room_for=1)
            for _ in range(ATTEMPTS):
                token = secrets.token_urlsafe(24)
                try:
                    await self._store(token, owner, filename, parsed)
                    return await self.state(token)
                except (SQLAlchemyError, CatalogError, DemoError) as e:
                    logger.warning("price demo: not stored, once more: %s", type(e).__name__)
                    await self._cleanup()  # the catalog that has lost its demo row
        raise DemoError("busy", "Сервис занят. Повторите через минуту", 503)

    async def _store(self, token: str, owner: int, filename: str, parsed: dict[str, Any]) -> None:
        label = (filename or "текст").rsplit("/", 1)[-1][:60]
        catalog = await catalog_service.create(
            f"Демо с сайта: {label} · {datetime.utcnow():%d.%m %H:%M} · {token[:4]}",
            parsed["offers"],
            parsed["fields"],
            owner_id=owner,
            workspace_id=1,
            created_by=DEMO_AUTHOR,
        )
        last = await self._sample(catalog, await self._offers(catalog))
        await self._insert(token, catalog["id"], last)

    async def state(self, token: str) -> dict[str, Any]:
        demo, catalog = await self._get(token)
        report = catalog["report"]
        return {
            "status": "ready",
            "token": token,
            "filename": catalog["filename"],
            "positions": report.get("imported", 0),
            "without_price": report.get("without_price", 0),
            "truncated": bool(report.get("truncated")),
            "expires": demo.expires.isoformat() + "Z",
            "kp": self._public(demo.last, catalog["currency"]),
        }

    async def ask(self, token: str, text: str) -> dict[str, Any]:
        _demo, catalog = await self._get(token)
        requests = await read_request(text, await self._offers(catalog))
        if not requests:
            raise DemoError("no_items", "Напишите, что нужно и сколько: «Стол письменный — 3 шт»")
        last = await self._price(catalog, requests, text)
        async with _write_lock:
            for _ in range(ATTEMPTS):  # the PDF is made from what is stored
                await self._save_last(token, last)
                if (await self._get(token))[0].last == last:
                    break
        return self._public(last, catalog["currency"])

    async def pdf(self, token: str) -> bytes:
        from modules.kp.local_offers import local_offers
        from modules.kp.models import KpLocalOffer

        demo, catalog = await self._get(token)
        if not demo.last.get("items"):
            raise DemoError("no_items", "В последнем КП нет позиций", 404)
        row = KpLocalOffer(
            id=demo.id,
            customer={"name": "Ваш клиент"},
            items=demo.last["items"],
            issuer={
                "name": "Ваша компания",
                "details": "Пример: собран автоматически по загруженному прайсу на ai-sekretar24.ru",
                "footer": "Демонстрационный документ, не является офертой.",
                "vat_note": "НДС — по настройкам вашей компании",
            },
            total=demo.last["total"],
            currency=CURRENCY_SIGNS.get(catalog["currency"], catalog["currency"]),
            valid_until=date.today() + timedelta(days=7),
            created=datetime.utcnow(),
        )
        return await local_offers.render(row)

    async def describe(self, token: str) -> str:
        """One line for the lead notification; empty when the demo is gone."""
        try:
            demo, catalog = await self._get(token)
        except DemoError:
            return ""
        return (
            f"{catalog['filename'] or 'вставлен текстом'}, позиций: "
            f"{catalog['report'].get('imported', 0)} — «{catalog['name']}» "
            f"в «CRM → Каталог» до {demo.expires:%d.%m}"
        )

    async def delete(self, token: str) -> None:
        demo, _catalog = await self._get(token)
        async with _write_lock:
            if not await self._drop(demo.catalog_id):
                raise DemoError("busy", "Не удалось удалить. Повторите через минуту", 503)

    async def cleanup(self) -> int:
        async with _write_lock:
            return await self._cleanup()

    async def _cleanup(self, room_for: int = 0) -> int:
        """Expired demos, the oldest above the cap, catalogs left without a demo row."""
        async with AsyncSessionLocal() as session:
            rows = (
                await session.execute(
                    select(ProductCatalog.id, PriceDemo.expires)
                    .outerjoin(PriceDemo, PriceDemo.catalog_id == ProductCatalog.id)
                    .where(ProductCatalog.created_by == DEMO_AUTHOR)
                    .order_by(ProductCatalog.id.desc())
                )
            ).all()
        now = datetime.utcnow()
        gone = [
            catalog_id
            for n, (catalog_id, expires) in enumerate(rows)
            if expires is None or expires <= now or n >= MAX_ACTIVE - room_for
        ]
        return sum([await self._drop(catalog_id) for catalog_id in gone])

    # ─── КП ───────────────────────────────────────────────

    async def _price(
        self, catalog: dict[str, Any], requests: list[dict], text: str
    ) -> dict[str, Any]:
        from modules.kp.extract import resolve_items

        items: list[dict] = []
        flags: list[dict] = []
        for req in requests:
            if "options" in req:  # the model has looked through the whole list
                note = f"«{req['query']}» × {req['qty']}: "
                names = "; ".join(o["name"] for o in req["options"])
                note += f"в прайсе есть {names} — уточнить у клиента" if names else "в прайсе нет"
                flags.append({"query": req["query"], "text": note, "quoted": False})
                continue
            found, notes = await resolve_items(
                [req],
                sources=[source_of(catalog["id"])],
                document_currency=catalog["currency"],
            )
            items += found
            if found and req.get("note"):
                notes = [*notes, req["note"]]
            # A note beside a priced position («в остатке 3») is not a refusal.
            flags += [{"query": req["query"], "text": n, "quoted": bool(found)} for n in notes]
        return {
            "text": text,
            "items": items,
            "flags": flags,
            "total": round(sum(i["price"] * i["count"] for i in items), 2),
        }

    @staticmethod
    async def _offers(catalog: dict[str, Any]) -> list[dict[str, Any]]:
        async with AsyncSessionLocal() as session:
            rows = await session.execute(
                select(ProductOffer)
                .where(ProductOffer.source == source_of(catalog["id"]))
                .order_by(ProductOffer.id)
            )
            return [{**offer_service._load_extra(o.extra), **o.to_dict()} for o in rows.scalars()]

    async def _sample(self, catalog: dict[str, Any], offers: list[dict]) -> dict[str, Any]:
        """A client's request made of the visitor's own goods, priced by the real search."""
        priced = [o for o in offers if o["price"] and o["in_stock"] is not False]
        priced = priced or [o for o in offers if o["price"]]
        step = max(len(priced) // 8, 1)
        picked: list[dict] = []
        for offer in priced[::step][:12]:
            if len(picked) == len(SAMPLE_QTY):
                break
            qty = SAMPLE_QTY[len(picked)]
            if offer["stock_qty"]:
                qty = max(1, min(qty, int(offer["stock_qty"])))
            request = {"query": offer["name"], "qty": qty, "offer": offer}
            result = await self._price(catalog, [request], "")
            if result["items"] and not result["flags"]:
                picked.append(request)
        return {**await self._price(catalog, picked, ""), "sample": True}

    @staticmethod
    def _public(last: dict[str, Any], currency: str) -> dict[str, Any]:
        return {
            "text": last.get("text", ""),
            "sample": bool(last.get("sample")),
            "items": last.get("items", []),
            "flags": last.get("flags", []),
            "total": last.get("total", 0),
            "currency": CURRENCY_SIGNS.get(currency, currency),
        }

    # ─── Storage ──────────────────────────────────────────

    async def _get(self, token: str) -> tuple[PriceDemo, dict[str, Any]]:
        async with AsyncSessionLocal() as session:
            row = (
                await session.execute(
                    select(PriceDemo, ProductCatalog)
                    .join(ProductCatalog, ProductCatalog.id == PriceDemo.catalog_id)
                    .where(PriceDemo.token == token, PriceDemo.expires > datetime.utcnow())
                )
            ).first()
        if not row:
            raise DemoError("gone", "Прайс уже удалён: загрузите его ещё раз", 404)
        return row[0], row[1].to_dict()

    @staticmethod
    async def _owner() -> int:
        """Visitors' prices are private: a collection without an owner is shared."""
        from modules.core.models import User

        async with AsyncSessionLocal() as session:
            owner = await session.scalar(
                select(User.id)
                .where(User.role == "admin", User.is_active.is_(True))
                .order_by(User.id)
                .limit(1)
            )
        if owner is None:
            raise DemoError("busy", "Сервис временно недоступен", 503)
        return owner

    @retry_on_busy()
    async def _insert(self, token: str, catalog_id: int, last: dict[str, Any]) -> None:
        async with AsyncSessionLocal() as session:
            session.add(
                PriceDemo(
                    token=token,
                    catalog_id=catalog_id,
                    last=last,
                    expires=datetime.utcnow() + timedelta(days=KEEP_DAYS),
                )
            )
            await session.commit()

    @retry_on_busy()
    async def _save_last(self, token: str, last: dict[str, Any]) -> None:
        async with AsyncSessionLocal() as session:
            row = await session.scalar(select(PriceDemo).where(PriceDemo.token == token))
            if row:
                row.last = last
                await session.commit()

    async def _drop(self, catalog_id: int) -> bool:
        """The demo row goes with its catalog (ON DELETE CASCADE)."""
        for _ in range(ATTEMPTS):
            try:
                await catalog_service.delete(catalog_id)
            except (SQLAlchemyError, CatalogError) as e:
                logger.warning("price demo: catalog %d not deleted: %s", catalog_id, e)
            if await catalog_service.get(catalog_id) is None:
                return True
        return False


price_demo_service = PriceDemoService()


async def price_demo_cleanup() -> None:
    """Background task: visitors were promised that their prices are deleted."""
    removed = await price_demo_service.cleanup()
    if removed:
        logger.info("price demo: %d expired price lists deleted", removed)
