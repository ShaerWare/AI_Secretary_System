"""From a client dialogue to КП positions.

The assistant drafts a КП when the client asks for one («пришлите КП», «выставьте
счёт»). One LLM call reads the dialogue and lists what the client wants and how
many; every position is then matched against the real catalog by the same
deterministic search the chat uses. A position that does not match confidently
or has no price is NOT put into the document — it goes to ``flags`` for the
manager. The PIM asks the same of an AI agent: never invent goods or prices.
"""

import asyncio
import json
import logging
import math
import re
from typing import Any, Optional


logger = logging.getLogger(__name__)

KP_REQUEST_RE = re.compile(
    r"\bкп\b|коммерческ\w*\s+предлож|\bсч[её]т\w*\s+на\s+оплат|выстав\w*\s+сч[её]т"
    r"|\bсч[её]т\s+(?:на|по)\b|просчит|расч[её]т\w*\s+(?:стоимост|цен)|\bсмет",
    re.IGNORECASE,
)

MAX_TURNS = 12
MAX_CHARS_PER_TURN = 1500
# The request itself: by mail it comes with the attached specification as text.
MAX_CHARS_LAST_REQUEST = 8000
MAX_ITEMS = 50
MAX_SUMMARY_CHARS = 600

_SYSTEM = """Ты извлекаешь из переписки с клиентом позиции для коммерческого предложения
(электротехника, Казахстан).

Верни СТРОГО JSON без markdown и пояснений:
{"customer": {"name": "", "contact": "", "bin": "", "email": ""},
 "items": [{"query": "<товар как его назвал клиент: тип, номинал, серия, артикул>", "qty": 1}],
 "request_number": "",
 "summary": ""}

Правила:
- items — только то, что КЛИЕНТ хочет получить в КП. Позиции, которые клиент
  отверг или заменил, не включай. Варианты, которые лишь предлагал ассистент,
  включай, только если клиент их выбрал.
- query пиши словами каталога, с артикулом, если клиент его назвал.
- qty — число из слов клиента (штуки, метры). Не указано — 1.
- customer.name — организация клиента (ТОО/ИП), если он её назвал; иначе пусто.
  bin — БИН/ИИН, если назван. Ничего не выдумывай.
- request_number — номер заявки клиента, если назван.
- summary — 1–2 предложения для менеджера: что клиенту нужно и для чего
  (объект, задача, сроки, если он их назвал). Без цен и без того, что
  предлагал ассистент. Ничего не выдумывай.
- Только JSON."""

_STALKER_SCOPE = "\n(электротехника, Казахстан)"
_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.MULTILINE)


def is_kp_request(text: str) -> bool:
    return bool(KP_REQUEST_RE.search(text or ""))


def _parse_json(raw: str) -> Optional[dict]:
    text = _FENCE_RE.sub("", (raw or "").strip()).strip()
    if not text.startswith("{"):
        start, end = text.find("{"), text.rfind("}")
        if start < 0 or end <= start:
            return None
        text = text[start : end + 1]
    try:
        data = json.loads(text)
    except (ValueError, TypeError):
        return None
    return data if isinstance(data, dict) else None


def _dialogue(messages: list[dict], max_turns: int = MAX_TURNS) -> str:
    turns = [
        m
        for m in messages or []
        if m.get("role") in ("user", "assistant") and (m.get("content") or "").strip()
    ][-max_turns:]
    last_request = max((i for i, m in enumerate(turns) if m["role"] == "user"), default=-1)
    lines = []
    for i, m in enumerate(turns):
        limit = MAX_CHARS_LAST_REQUEST if i == last_request else MAX_CHARS_PER_TURN
        who = "Клиент" if m["role"] == "user" else "Ассистент"
        lines.append(f"{who}: {m['content'][:limit]}")
    return "\n".join(lines)


def _qty(value: Any) -> int:
    """PIM counts are integers; a fractional quantity (metres) is rounded up."""
    try:
        q = float(str(value).replace(",", "."))
    except (TypeError, ValueError):
        return 1
    return max(1, math.ceil(q)) if q > 0 else 1


async def extract_request(
    llm, messages: list[dict], max_turns: int = MAX_TURNS, any_trade: bool = False
) -> Optional[dict]:
    """LLM pass over the dialogue. None when the model gave nothing usable.

    ``max_turns`` — how many last turns the model sees (a phone call is longer
    than a chat exchange). ``any_trade`` — the goods are not this install's own.
    """
    text = _dialogue(messages, max_turns)
    if not text or not llm:
        return None
    from modules.kp.pim_client import is_configured

    # The PIM is StalkerElectric's; any other company sells something else.
    system = _SYSTEM if is_configured() and not any_trade else _SYSTEM.replace(_STALKER_SCOPE, "")
    prompt = [
        {"role": "system", "content": system},
        {"role": "user", "content": text},
    ]
    try:
        raw = await asyncio.to_thread(llm.generate_response_from_messages, prompt, stream=False)
    except Exception as e:
        logger.warning("kp extract: LLM call failed: %s", e)
        return None
    if not isinstance(raw, str):
        raw = (raw or {}).get("content", "") if isinstance(raw, dict) else ""
    data = _parse_json(raw)
    if not data:
        logger.warning("kp extract: unusable LLM answer")
        return None
    items = []
    for it in (data.get("items") or [])[:MAX_ITEMS]:
        if not isinstance(it, dict):
            continue
        query = str(it.get("query") or "").strip()
        if query:
            items.append({"query": query, "qty": _qty(it.get("qty"))})
    customer = data.get("customer") if isinstance(data.get("customer"), dict) else {}
    return {
        "items": items,
        "customer": {
            k: str(customer.get(k) or "").strip() for k in ("name", "contact", "bin", "email")
        },
        "request_number": str(data.get("request_number") or "").strip(),
        "summary": str(data.get("summary") or "").strip()[:MAX_SUMMARY_CHARS],
    }


def delivery_label(offer: dict) -> str:
    """Column «Срок поставки» of the PIM document. Says only what is known."""
    if offer.get("in_stock"):
        return "В наличии"
    days = offer.get("lead_time_days")
    if days:
        return f"{int(days)} дн."
    return "Срок уточняется"


async def _quotes_in_tenge() -> bool:
    from modules.kp.service import kp_service

    return await kp_service.own_currency() in (None, "KZT")


async def resolve_items(
    requests: list[dict],
    sources: Optional[list[str]] = None,
    document_currency: Optional[str] = None,
) -> tuple[list[dict], list[str]]:
    """[{query, qty, offer?}] → priced PIM items + flags for what could not be quoted.

    ``sources`` — the dialogue's catalog, see ``modules/procurement/catalogs.py``.
    ``document_currency`` — when the document is not one of this install's own КП.
    """
    from modules.kp.service import kp_service
    from modules.procurement.models import is_upload_source
    from modules.procurement.pricing import price_offer
    from modules.procurement.rate_service import get_usd_kzt
    from modules.procurement.service import pick_exact

    # The rate belongs to supplier prices; an uploaded catalog has none.
    rate_info = None if sources else await get_usd_kzt()
    items: list[dict] = []
    flags: list[str] = []
    scope = {"sources": sources} if sources else {}
    for req in requests:
        query, qty = req["query"], req["qty"]
        if req.get("offer"):  # the caller has already found the position
            offer, missing = {**req["offer"], "confident": True}, []
        else:
            offer, missing = await pick_exact(query, with_supply=False, **scope)
        if offer is None or not offer.get("confident"):
            flags.append(
                f"«{query}» × {qty}: точного совпадения в каталоге нет — подобрать вручную"
            )
            continue
        if missing:
            flags.append(
                f"«{query}» × {qty}: в каталоге только похожее — «{offer.get('name')}» "
                f"(нет {', '.join(m.upper() for m in missing)}), подобрать вручную"
            )
            continue
        if offer["source"] == "supplier":
            if not await _quotes_in_tenge():
                # The pricing engine counts in tenge only (rate, markup, VAT of KZ).
                flags.append(
                    f"«{offer['name']}»: цена из прайса поставщика посчитана в тенге — "
                    "внести вручную"
                )
                continue
            rate_info = rate_info or await get_usd_kzt()
            pricing = await price_offer(offer, rate_info=rate_info)
            if not pricing.get("ok"):
                flags.append(f"«{offer['name']}»: нет расчёта цены — уточнить у поставщика")
                continue
            if pricing.get("zero_margin_flag"):
                flags.append(f"«{offer['name']}»: закупка ≥ цены продажи — согласовать наценку")
                continue
            price = pricing["client_price"]
        else:
            price = offer.get("price") or 0
        if is_upload_source(offer["source"]):
            doc_currency = document_currency or (
                "KZT" if await kp_service.provider() == "pim" else await kp_service.own_currency()
            )
            # None: КП is not set up yet, so there is no document to disagree with.
            if doc_currency and offer.get("currency") != doc_currency:
                flags.append(
                    f"«{offer['name']}»: цена в каталоге в {offer.get('currency')}, "
                    f"а КП в {doc_currency} — внести вручную"
                )
                continue
        if not price or price <= 0:
            flags.append(f"«{offer['name']}»: в каталоге нет цены — уточнить")
            continue
        delivery = delivery_label(offer)
        left = offer.get("stock_qty")
        if is_upload_source(offer["source"]) and offer.get("in_stock") and left and qty > left:
            delivery = "Срок уточняется"
            flags.append(f"«{offer['name']}»: нужно {qty}, в остатке {left:g} — уточнить срок")
        items.append(
            {
                "sku": offer.get("article") or "",
                "name": offer.get("name") or query,
                "price": round(float(price), 2),
                "count": qty,
                "delivery": delivery,
                "query": query,
            }
        )
    return items, flags
