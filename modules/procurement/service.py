"""Procurement service: upsert offers per source + unified deterministic search.

This is the code-pipeline core of the "single search" feature. Adapters
(site / EKF / supplier) upsert real rows here; `search()` ranks them. The LLM
never invents data — it only reformulates rows this search returns.
"""

import json
import logging
import math
import re
from datetime import datetime
from typing import List, Optional

from sqlalchemy import delete as sa_delete
from sqlalchemy import select as sa_select
from sqlalchemy import update as sa_update
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from db.database import AsyncSessionLocal
from db.retry import retry_on_busy
from modules.procurement.models import (
    SOURCE_SITE,
    SOURCE_SUPPLIER,
    UPLOAD_PREFIX,
    ProductOffer,
    is_upload_source,
)


logger = logging.getLogger(__name__)

# Ranking preference between sources when the same position appears in several.
# Own catalog first, then the availability feed (own assortment, just not on the
# site yet), then EKF (direct API), then generic supplier price lists.
SOURCE_PRIORITY = {"site": 0, "feed": 1, "ekf": 2, "supplier": 3}

# Метка в `extra` у строк каталога, наличие которых пришло из фида. По ней
# прогон снимает пометку прошлого раза: без этого проданная позиция, выпавшая
# из свежего фида, продолжала бы обещать склад.
FEED_MARK = "feed_stock"

_TOKEN_RE = re.compile(r"[^\w]+", re.UNICODE)

# Conversational filler dropped from queries so it doesn't match everything
# (e.g. "и" is a substring of most Russian words). Real product tokens stay.
_STOPWORDS = {
    "и",
    "в",
    "на",
    "с",
    "по",
    "для",
    "или",
    "что",
    "это",
    "есть",
    "нет",
    "нужен",
    "нужна",
    "нужно",
    "нужны",
    "надо",
    "хочу",
    "дай",
    "дайте",
    "какой",
    "какая",
    "какие",
    "почём",
    "почем",
    "цена",
    "цены",
    "сколько",
    "стоит",
    "стоят",
    "а",
    "у",
    "от",
    "до",
    "к",
    "же",
    "ли",
    "бы",
    "мне",
    "подбери",
    "подберите",
    "покажи",
    "найди",
    "ищу",
    "the",
    "and",
    "for",
    # request meta-words (email subjects), not product terms
    "запрос",
    "запроса",
    "стоимость",
    "стоимости",
    "цену",
    "прайс",
    "коммерческое",
    "кп",
    "счёт",
    "счет",
    "купить",
    "заказать",
    "заявка",
    "поставка",
    "поставку",
    "сообщение",
    "форма",
    "формы",
    # "из наличия", "помоги найти", "подобрать" — способ спросить, не товар
    "из",
    "наличия",
    "наличие",
    "помоги",
    "помогите",
    "найти",
    "подобрать",
    "подскажи",
    "подскажите",
    # единицы мощности: числовой номинал мы всё равно не сопоставляем, а как
    # токен «квт» цепляется к «2,2кВт» у колодок и удлинителей
    "квт",
    "вт",
    "ква",
    # «ампер» словом: на «нужен АВР 630 ампер» выдача состояла из АМПЕРМЕТРОВ —
    # «ампер» это единственный значимый (≥4 символов) токен такого запроса, он
    # стеммится в «ампер» и попадает в «амперметр», а «авр» и «630» короткие и
    # значимыми не считаются, поэтому сами АВР отбрасывались как шум.
    "ампер",
    "ампера",
    "амперах",
    "амперы",
}


# Кириллица и латиница в каталоге перемешаны: «630А 3Р» у одной позиции и
# «630A 3P» у другой выглядят одинаково, но это разные символы. В каталоге
# сайта 11 501 позиция с кириллической А/Р/В после цифры и 10 167 — с
# латинской, то есть он расколот почти пополам, и запрос «АВР 630А» видел
# только свою половину: «ввод резерва АВР NXZM-630S/3B 3P 630A» (латинская A)
# выпадал из выдачи целиком, хотя лежал на складе в 36 штуках, — токен «630а»
# не находился в названии, значимых совпадений оставалось ноль, и строку
# отбрасывал фильтр случайных чисел.
#
# Сворачиваем визуально неотличимые кириллические буквы в латиницу ТОЛЬКО для
# сравнения — в выдачу название идёт как есть. Обе стороны сворачиваются
# одинаково, поэтому русские слова по-прежнему совпадают сами с собой.
# Только визуально неотличимые пары, и в нижнем регистре: сравнение идёт по
# `.lower()`, а «630В» → «630в» против латинского «630b». Буквы вроде б/г/з
# здесь НЕ нужны: «б» это не «6», и такая подмена давала бы ложные совпадения
# с цифрами. Набор покрывает то, чем пишут электротехнические номиналы:
# A (ампер), B (вольт), P (полюс), H (НО/NO), C (кривая C), K (кА), M, T, E, O, Y, X.
_HOMOGLYPHS = str.maketrans(
    "аеокмнорстухв",
    "aeokmhopctyxb",
)


def _fold(s: str) -> str:
    """Свернуть кириллические омоглифы в латиницу для сравнения."""
    return s.translate(_HOMOGLYPHS)


def _norm(s: Optional[str]) -> str:
    """Lowercase + strip punctuation/space, Unicode-aware (handles Cyrillic).

    Омоглифы сворачиваются: артикул «630А-3Р» должен находиться запросом
    «630A-3P» и наоборот.
    """
    if not s:
        return ""
    return _fold(_TOKEN_RE.sub("", s.lower()))


def _tokens(s: str) -> List[str]:
    return [t for t in _TOKEN_RE.split(s.lower()) if t]


# Colloquial / abbreviation → catalog wording (catalog names are formal, e.g.
# "преобразователь частоты", not "ЧРП"/"частотник"). Stemming handles inflected
# forms; this map covers abbreviations that share no stem with the full term.
_SYNONYMS = {
    "чрп": ["преобразователь", "частоты"],
    "пч": ["преобразователь", "частоты"],
    "частотник": ["преобразователь", "частоты"],
    "частотники": ["преобразователь", "частоты"],
    "частотный": ["преобразователь", "частоты"],
    "упп": ["устройство", "плавного", "пуска"],
    "узо": ["устройство", "защитного", "отключения"],
    "дифавтомат": ["дифференциальный", "автоматический"],
    "автоматы": ["автоматический", "выключатель"],
    # каталог не знает слова «промышленный»: модульные лежат в категории
    # «Модульное оборудование», силовые — в «Силовое оборудование»
    "промышленный": ["силовое"],
    "промышленные": ["силовое"],
    "промышленных": ["силовое"],
    "силовой": ["силовое"],
    "силовые": ["силовое"],
}

_STEM_LEN = 6


def _stem(t: str) -> str:
    """Crude Russian stemming: keep a prefix long enough to survive inflection
    but short enough to still match other forms (частоты → частот,
    контактор → контакт, электродвигатель → электродвигат).

    A flat 6-char prefix was too aggressive on long words: «электродвигатель»
    became «электр» and matched every «Электроустановочное изделие» in the
    catalog, so a query for a motor contactor came back full of socket blocks.
    Russian endings are 1–3 chars, so keeping ~70% of a long word is safe.
    """
    if len(t) <= _STEM_LEN:
        return t
    return t[: max(_STEM_LEN, math.ceil(len(t) * 0.7))]


# Номинальный ток: «18А», «120A» (кириллица и латиница), но не «NC1-1810»
# и не «220В». Первое вхождение — это и есть номинал позиции.
_AMP_RE = re.compile(r"(\d+)\s*[аa](?![\wа-яё])", re.UNICODE)


def _amperage(text: str) -> Optional[int]:
    """Номинальный ток из строки, если он там назван."""
    m = _AMP_RE.search((text or "").lower())
    return int(m.group(1)) if m else None


def _amp_bucket(q_amp: Optional[int], row_amp: Optional[int]) -> int:
    """Насколько номинал позиции далёк от запрошенного (0 — подходит).

    Без этого ранжирование не отличало 20 А от 120 А: на запрос «контактор
    20А 2НО» позиции на 120–225 А обгоняли 25-амперные только потому, что у
    них совпал второстепенный признак «2НО». Для электротехники номинал —
    определяющая характеристика, поэтому он стоит в ключе выше числа
    совпавших слов. Когда ток не назван (в запросе или в позиции) —
    измерение нейтрально и ничего не меняет.
    """
    if not q_amp:
        return 0
    if not row_amp:
        # Ток спросили, но в названии его нет («Контактор вакуумный NC9-630»).
        # Не выдаём это за совпадение: ниже подходящих, но выше явно чужих.
        return 2
    ratio = max(q_amp, row_amp) / min(q_amp, row_amp)
    if ratio <= 1.35:  # 18–25 А по запросу «20 А» — то, что нужно
        return 0
    return 1 if ratio <= 2.5 else 3


# «Катушка управления ДЛЯ КОНТАКТОРА NXC-18» — товар для товара, а не он сам.
_FOR_RE = re.compile(r"для\s+([\w-]+)", re.UNICODE)


def _is_accessory_for_query(name_low: str, first_stem: str, q_stems: set) -> bool:
    """True when the row is an accessory FOR something asked for, not the thing.

    Guard: if the row's own leading word is in the query, the client is asking
    for the accessory itself («катушка для контактора» → coils are the target),
    so it is not demoted.
    """
    if not q_stems or first_stem in q_stems:
        return False
    return any(any(m.group(1).startswith(s) for s in q_stems) for m in _FOR_RE.finditer(name_low))


def _expand_query_tokens(query: str) -> List[str]:
    """Tokenize + drop stopwords/short + expand abbreviations (dedup, ordered)."""
    out: List[str] = []
    for t in _tokens(query):
        if len(t) < 2 or t in _STOPWORDS:
            continue
        out.append(t)
        out.extend(_SYNONYMS.get(t, []))
    return list(dict.fromkeys(out))


# Код модели — токен из букв И цифр: «s201», «c16», «nxc18», «2cds251001r0164».
# Номинал с единицей («630а», «220в», «4ка») кодом не считается: в названии он
# бывает записан по-разному, и проверка давала бы ложные «аналоги».
_UNIT_RE = re.compile(r"^\d+[a-zа-яё]{1,3}$")


def _is_code(t: str) -> bool:
    return (
        len(t) >= 3
        and any(c.isdigit() for c in t)
        and any(c.isalpha() for c in t)
        and not _UNIT_RE.match(t)
    )


def _code_re(code: str) -> "re.Pattern[str]":
    """Код целиком, отдельным словом; между буквами и цифрами допускается
    разделитель («S201» = «S-201» = «S 201»).

    Подстрокой сравнивать нельзя: «s201» сидит внутри «MS2016S» (токовые клещи
    EKF), и запрос «S201 C16» приводил в КП клещи вместо автомата ABB.
    """
    parts = re.findall(r"\d+|\D+", code)
    body = r"[\s\-/.]?".join(re.escape(p) for p in parts)
    return re.compile(rf"(?<![0-9a-zа-яё]){body}(?![0-9])")


def _token_in(t: str, text: str) -> bool:
    """Совпадение токена запроса с (свёрнутым, lower) названием позиции."""
    if _is_code(t):
        return bool(_code_re(t).search(text))
    return _stem(t) in text


def missing_model_codes(query: str, offer: dict) -> List[str]:
    """Коды моделей из запроса, которых нет в названии/артикуле позиции.

    Непустой список значит: поиск нашёл не то, что просили, а похожее
    (другой бренд, другой номинал «C25»→«C16»). В КП такая позиция без
    подтверждения человеком идти не может — это аналог, а не запрошенный товар.
    """
    text = _fold(f"{offer.get('name') or ''} {offer.get('article') or ''}".lower())
    codes = [t for t in (_fold(x) for x in _tokens(query)) if _is_code(t)]
    return [c for c in dict.fromkeys(codes) if not _code_re(c).search(text)]


_NUMBER_RE = re.compile(r"\d+(?:[.,]\d+)?")


def missing_details(query: str, offer: dict) -> List[str]:
    """Words and numbers of the request the position does not have.

    For uploaded catalogs: what they sell is unknown, so there are no amperes or
    series to compare. «Труба полипропиленовая 32» must not be quoted as the
    20 mm one, nor a grey sofa as a blue one. An extra word in the request sends
    the position to the manager, which is the safe side.
    """
    text = _fold(
        " ".join(str(offer.get(k) or "") for k in ("article", "name", "brand", "category")).lower()
    )
    have = {n.replace(",", ".") for n in _NUMBER_RE.findall(text)}
    lost = [n for n in _NUMBER_RE.findall(_fold(query.lower())) if n.replace(",", ".") not in have]
    lost += [
        t
        for t in _tokens(query)
        if len(t) >= 4
        and t not in _STOPWORDS
        and not any(c.isdigit() for c in t)
        and not _token_in(_fold(t), text)
    ]
    return list(dict.fromkeys(lost))


async def pick_exact(
    query: str, *, with_supply: bool = True, sources: Optional[List[str]] = None
) -> tuple[Optional[dict], List[str]]:
    """Позиция для КП: первая из выдачи, где есть все коды модели из запроса.

    Возвращает ``(offer, [])`` или, если такой нет, ``(лучший кандидат,
    недостающие коды)`` — кандидат тогда аналог, и решает человек.
    ``(None, [])`` — ничего не найдено.
    """

    def missing(offer: dict) -> List[str]:
        codes = missing_model_codes(query, offer)
        if is_upload_source(offer.get("source")) and offer.get("match") != "article_exact":
            codes += [d for d in missing_details(query, offer) if d not in codes]
        return codes

    scope = {"sources": sources} if sources else {}
    matches = await offer_service.search(
        query, limit=20 if sources else 5, with_supply=with_supply, **scope
    )
    fitting = [m for m in matches if not missing(m)]
    if fitting:
        if len(fitting) == 1 and is_upload_source(fitting[0].get("source")):
            # «Творог»: one word, and the only such position in the customer's list.
            fitting[0]["confident"] = True
        return fitting[0], []
    if not matches:
        return None, []
    return matches[0], missing(matches[0])


class OfferService:
    """CRUD + search over `product_offers`."""

    # Сколько строк уходит в БД одним INSERT. SQLite ограничивает число
    # параметров в запросе (по умолчанию 32766), а у оффера 16 колонок —
    # 500 строк это 8000 параметров, с запасом.
    _UPSERT_CHUNK = 500

    @retry_on_busy()
    async def replace_source_offers(
        self,
        source: str,
        offers: List[dict],
        workspace_id: int = 1,
        scope_key: Optional[str] = None,
    ) -> int:
        """Full re-sync of one source: upsert the fresh set, drop what's left.

        `offers` is a list of dicts with keys matching ProductOffer fields
        (must include source_key + name). When `scope_key` is given, only rows
        whose ``source_key`` starts with ``{scope_key}#`` are touched — so
        several suppliers can share source='supplier' without wiping each other,
        and renaming a supplier doesn't orphan its rows. Returns rows written.

        **Апсертом, а не «удалить всё и вставить заново».** Прежний порядок
        падал на `UNIQUE(source, source_key)`, если удаление почему-то не
        закрывало вставку: прод, ночь 29.09.2026 — синк SunWell/EKF свалился на
        первой же строке `sunwell#0`, которая осталась с предыдущего дня, и
        20 728 позиций крупнейшего поставщика сутки стояли непересчитанными
        (остальные пять прошли). Второго писателя в логах не нашлось, а
        воспроизвести гонку отдельным процессом не удалось — поэтому убран сам
        класс отказа, а не конкретный сценарий: апсерт не конфликтует ни с
        оставшейся строкой, ни с параллельной вставкой такого же ключа.
        Попутно исчезает окно, когда источник в поиске пуст.

        Устаревшие строки удаляются по метке времени прогона, а не списком
        ключей: `NOT IN (20 тыс. значений)` упёрся бы в лимит параметров SQLite.
        """
        run_ts = datetime.utcnow()

        # Один и тот же source_key может прийти в выборке дважды: пагинация
        # WooCommerce (302 запроса по 100 товаров ≈ 10 минут) сдвигается, если
        # каталог меняется на ходу, и товар попадает на две страницы. Побеждает
        # последняя версия строки — она свежее.
        seen: dict[str, dict] = {}
        usable = 0
        for o in offers:
            if not o.get("source_key") or not o.get("name"):
                continue
            usable += 1
            seen[str(o["source_key"])] = o
        if len(seen) != usable:
            logger.warning(
                "procurement: source=%s принёс дубли source_key, оставлено %d уникальных",
                source,
                len(seen),
            )

        values = [
            {
                "source": source,
                "source_key": str(o["source_key"]),
                "supplier_name": o.get("supplier_name"),
                "article": o.get("article"),
                "name": o["name"][:500],
                "brand": o.get("brand"),
                "category": o.get("category"),
                "price": o.get("price"),
                "currency": o.get("currency", "KZT"),
                "in_stock": o.get("in_stock"),
                "stock_qty": o.get("stock_qty"),
                "lead_time_days": o.get("lead_time_days"),
                "url": o.get("url"),
                "extra": json.dumps(o["extra"], ensure_ascii=False) if o.get("extra") else None,
                "workspace_id": workspace_id,
                "updated": run_ts,
            }
            for o in seen.values()
        ]

        async with AsyncSessionLocal() as session:
            for start in range(0, len(values), self._UPSERT_CHUNK):
                chunk = values[start : start + self._UPSERT_CHUNK]
                stmt = sqlite_insert(ProductOffer).values(chunk)
                # Ключ мог остаться с прошлого прогона — переписываем строку
                # целиком, иначе у неё сохранились бы старые цена и остаток.
                await session.execute(
                    stmt.on_conflict_do_update(
                        index_elements=["source", "source_key"],
                        set_={
                            c: stmt.excluded[c]
                            for c in chunk[0]
                            if c not in ("source", "source_key")
                        },
                    )
                )

            # Чего в свежей выборке не было — то у источника пропало. Метка
            # прогона надёжнее списка ключей: у всех записанных строк `updated`
            # ровно `run_ts`, у остальных — раньше.
            del_stmt = sa_delete(ProductOffer).where(
                ProductOffer.source == source,
                ProductOffer.workspace_id == workspace_id,
                ProductOffer.updated < run_ts,
            )
            if scope_key is not None:
                del_stmt = del_stmt.where(ProductOffer.source_key.like(f"{scope_key}#%"))
            dropped = (await session.execute(del_stmt)).rowcount

            await session.commit()

        logger.info(
            "procurement: replaced %d offers for source=%s (убрано устаревших: %d)",
            len(values),
            source,
            dropped or 0,
        )
        return len(values)

    @retry_on_busy()
    async def apply_feed_stock(
        self,
        items: List[dict],
        *,
        target_source: str = SOURCE_SITE,
        workspace_id: int = 1,
        as_of: Optional[str] = None,
    ) -> dict:
        """Наложить наличие из фида на строки каталога, сопоставив по артикулу.

        Фид и каталог делят пространство артикулов (``vendorCode`` == ``sku``:
        на замере 11.10.2026 совпало 2 293 из 2 299, цена — у всех до тенге),
        поэтому наличие обновляется ПОВЕРХ существующей строки, а не приходит
        отдельным оффером: иначе в окно выдачи попадали бы две почти
        одинаковые строки на один товар.

        Сопоставление точное, по индексированной колонке ``article``: шесть
        непопавших артикулов — это позиции, которых в каталоге нет вообще, и
        вызывающий пишет их отдельным источником. Нормализацию регистра здесь
        не делаем намеренно — ``upper(trim(article))`` превратил бы запрос в
        полное сканирование офферов.

        Возвращает ``{updated, cleared, matched_articles}``.
        """
        by_article: dict[str, dict] = {}
        for item in items:
            article = (item.get("article") or "").strip()
            if article:
                by_article[article] = item
        if not by_article:
            return {"updated": 0, "cleared": 0, "matched_articles": set()}

        updated = 0
        cleared = 0
        matched: set[str] = set()

        async with AsyncSessionLocal() as session:
            # 1. Снять пометки прошлого прогона. Позиция, которую раскупили и
            # которая выпала из свежего фида, иначе навсегда осталась бы «в
            # наличии»: §5.5 запрещает обещать склад, которого нет. Сброс в
            # NULL — честное «не знаем»; ближайший синк каталога вернёт то, что
            # знают пер-поставщиковые меты товара.
            stale = await session.execute(
                sa_select(ProductOffer.id, ProductOffer.extra).where(
                    ProductOffer.source == target_source,
                    ProductOffer.workspace_id == workspace_id,
                    ProductOffer.extra.like(f'%"{FEED_MARK}"%'),
                )
            )
            for row_id, extra_raw in stale.all():
                extra = self._load_extra(extra_raw)
                extra.pop(FEED_MARK, None)
                await session.execute(
                    sa_update(ProductOffer)
                    .where(ProductOffer.id == row_id)
                    .values(
                        in_stock=None,
                        stock_qty=None,
                        lead_time_days=None,
                        extra=json.dumps(extra, ensure_ascii=False) if extra else None,
                    )
                )
                cleared += 1

            # 2. Наложить свежие данные. Чанк — ниже лимита параметров SQLite.
            articles = list(by_article)
            for start in range(0, len(articles), self._UPSERT_CHUNK):
                chunk = articles[start : start + self._UPSERT_CHUNK]
                rows = await session.execute(
                    sa_select(ProductOffer.id, ProductOffer.article, ProductOffer.extra).where(
                        ProductOffer.source == target_source,
                        ProductOffer.workspace_id == workspace_id,
                        ProductOffer.article.in_(chunk),
                    )
                )
                for row_id, article, extra_raw in rows.all():
                    item = by_article.get((article or "").strip())
                    if not item:
                        continue
                    extra = self._load_extra(extra_raw)
                    extra[FEED_MARK] = {
                        "qty": item.get("stock_qty"),
                        "lead_time_days": item.get("lead_time_days"),
                        "as_of": as_of,
                    }
                    await session.execute(
                        sa_update(ProductOffer)
                        .where(ProductOffer.id == row_id)
                        .values(
                            in_stock=True,
                            stock_qty=item.get("stock_qty"),
                            lead_time_days=item.get("lead_time_days"),
                            extra=json.dumps(extra, ensure_ascii=False),
                        )
                    )
                    matched.add(article)
                    updated += 1

            await session.commit()

        logger.info(
            "procurement feed overlay: обновлено %d строк source=%s, снято пометок %d",
            updated,
            target_source,
            cleared,
        )
        return {"updated": updated, "cleared": cleared, "matched_articles": matched}

    @staticmethod
    def _load_extra(raw: Optional[str]) -> dict:
        """`extra` хранится текстом; чужой JSON не должен ломать прогон."""
        if not raw:
            return {}
        try:
            value = json.loads(raw)
        except (TypeError, ValueError):
            return {}
        return value if isinstance(value, dict) else {}

    async def count(self, source: Optional[str] = None, workspace_id: int = 1) -> int:
        async with AsyncSessionLocal() as session:
            stmt = sa_select(ProductOffer).where(ProductOffer.workspace_id == workspace_id)
            if source:
                stmt = stmt.where(ProductOffer.source == source)
            res = await session.execute(stmt)
            return len(res.scalars().all())

    async def search(
        self,
        query: str,
        limit: int = 10,
        in_stock_only: bool = False,
        workspace_id: int = 1,
        exclude: Optional[List[str]] = None,
        with_supply: bool = True,
        sources: Optional[List[str]] = None,
    ) -> List[dict]:
        """Rank real offers against a free-text position query.

        Ranking (lower is better): exact article > article contains query >
        name match (more matched query tokens = better). Stopwords/1-char tokens
        are dropped so filler like "и"/"что" doesn't match everything. An
        accessory FOR a requested product ranks below the product itself.
        Ties broken by in-stock, **then by having a price at all** (a third of
        the site catalog syncs with price 0 — those rows used to win the
        price-ascending tie-break and crowd real, priced positions out of the
        result), then source priority, then price. Returns [] if nothing
        matches (caller must then say "не найдено" — never invent a position).

        ``exclude`` drops rows carrying terminology the client has ruled out
        («модульный не подходит») — see ``query_builder.build_search_query``.

        ``sources`` — которые источники читать (``catalogs.offer_sources``). Без
        него загруженные через админку каталоги в выдачу не попадают: это
        чужой ассортимент для того, кто торгует из встроенного каталога.

        ``with_supply=False`` отключает догрузку остатков из прайсов поставщиков
        (`_attach_supply`) — нужно там, где прайс не к месту (КП считается по
        своим правилам, триаж писем смотрит на совпадение темы). В чате она
        включена и для клиента: директор подтвердил (03.10.2026), что файлы
        актуальны, а «есть у поставщика, срок уточняется» — ровно то, что он
        просил показывать. Разводить склад и прайс надо СЛОВАМИ, а не
        отключением источника: 02.10.2026 пометку «есть у поставщика» модель
        сжала в «✅ В наличии», и клиент ответил «их же нет в наличии».
        """
        q_norm = _norm(query)
        # Токены сворачиваем ПОСЛЕ стоп-слов и синонимов: в `_STOPWORDS` лежат
        # русские слова («в», «для»), и свёрнутый токен в них бы не нашёлся.
        q_tokens = [_fold(t) for t in _expand_query_tokens(query)]
        if not q_norm and not q_tokens:
            return []
        q_stems = {_stem(t) for t in q_tokens if len(t) >= 4}
        # Терминология, от которой клиент отказался («модульный не подходит»).
        # Без этого уточняющая реплика возвращала ровно то, что отвергли.
        excl_stems = [_stem(_fold(t)) for x in (exclude or []) for t in _tokens(x) if len(t) >= 4]
        # The first significant word of a request is what is being asked for;
        # everything after it is usually a spec («контактор … катушка 220В» —
        # the coil voltage of a contactor, not a coil). Rows whose name starts
        # with that exact word rank above rows that merely mention it. Matched
        # in full, not stemmed, so «Контакт вспомогательный» can't claim a
        # «контактор» query.
        lead_tok = next((t for t in q_tokens if len(t) >= 4), "")
        q_amp = _amperage(query)
        has_sig_tokens = any(len(t) >= 4 for t in q_tokens)

        # Ранжируем по лёгким кортежам, а не по ORM-объектам: полная выборка
        # 57 тыс. офферов через ORM стоила ~1,5 с на КАЖДОЕ сообщение чата,
        # те же колонки через Core — втрое дешевле. Полные строки достаём
        # только для победителей, их единицы.
        async with AsyncSessionLocal() as session:
            stmt = sa_select(
                ProductOffer.id,
                ProductOffer.source,
                ProductOffer.article,
                ProductOffer.name,
                ProductOffer.category,
                ProductOffer.price,
                ProductOffer.in_stock,
            )
            if sources:
                stmt = stmt.where(ProductOffer.source.in_(sources))
            else:
                stmt = stmt.where(
                    ProductOffer.workspace_id == workspace_id,
                    ProductOffer.source.not_like(f"{UPLOAD_PREFIX}%"),
                )
            if in_stock_only:
                stmt = stmt.where(ProductOffer.in_stock.is_(True))
            rows = (await session.execute(stmt)).all()

        scored = []
        for r in rows:
            art_norm = _norm(r.article)
            # include category so items with terse names (1C exports) stay findable
            # Сворачиваем омоглифы: «630A» латиницей и «630А» кириллицей — одно
            # и то же для сопоставления. В выдачу название идёт как есть.
            name_low = _fold((r.name or "").lower())
            if r.category:
                name_low = f"{name_low} {_fold(r.category.lower())}"
            if q_norm and art_norm and art_norm == q_norm:
                primary, misses = 0, 0
            elif len(q_norm) >= 4 and art_norm and q_norm in art_norm:
                primary, misses = 1, 0
            elif q_tokens:
                matched = sum(1 for t in q_tokens if _token_in(t, name_low))
                if not matched:
                    continue
                primary, misses = 2, len(q_tokens) - matched
            else:
                continue
            # significant matches: tokens len≥4 (short/stray ones like «из», com,
            # at don't count) — stem-matched, computed here where name_low is set.
            sig_matched = sum(1 for t in q_tokens if len(t) >= 4 and _token_in(t, name_low))
            # A row that hit nothing but a stray number («100» from «ТТИ-А 100/5»
            # matching «упаковка 100 шт.») is noise, not a candidate — but only
            # judge that when the query actually has a word to match; a pure
            # article query like "NXC 18" has no long tokens at all.
            if primary == 2 and has_sig_tokens and not sig_matched:
                continue
            # head match: name STARTS with a query term → it's that product, not
            # an accessory «…для преобразователей частоты». Ranks products first.
            head = 0 if any(len(t) >= 4 and name_low.startswith(_stem(t)) for t in q_tokens) else 1
            # «Катушка управления ДЛЯ КОНТАКТОРА» on a query for a contactor:
            # demote below the contactors regardless of how many query words it
            # happens to hit (it matches «катушка», «контактор» and the voltage).
            if excl_stems and any(e in name_low for e in excl_stems):
                continue
            name_words = [_fold(w) for w in _tokens(r.name or "")]
            accessory = (
                1
                if _is_accessory_for_query(
                    name_low, _stem(name_words[0]) if name_words else "", q_stems
                )
                else 0
            )
            lead = 0 if lead_tok and name_low.startswith(lead_tok) else 1
            amp = _amp_bucket(q_amp, _amperage(r.name))
            # whole-word hits: a stem match is enough to be a candidate, but
            # «Контактный зажим» must not outrank «Контактор» on a contactor
            # query just because it is cheaper. Negated in the sort key.
            strong = sum(
                1 for t in q_tokens if len(t) >= 4 and any(w.startswith(t) for w in name_words)
            )
            scored.append((primary, accessory, lead, amp, -strong, misses, head, sig_matched, r))

        scored.sort(
            key=lambda x: (
                x[0],
                x[1],
                x[2],
                x[3],
                x[4],
                x[5],
                x[6],
                0 if x[8].in_stock else 1,
                0 if x[8].price else 1,
                SOURCE_PRIORITY.get(x[8].source, 9),
                x[8].price if x[8].price else float("inf"),
            )
        )
        labels = {0: "article_exact", 1: "article_partial", 2: "name"}
        top = scored[:limit]
        # ~11k site rows sync with price=0 (issue #841). They rank below equally
        # matching priced rows, but a tighter text match still wins — so a whole
        # page of results could carry no price at all and leave the assistant
        # unable to quote anything. Keep at least one priced position in view.
        if limit >= 2 and len(scored) > limit and not any(row[-1].price for row in top):
            priced = [row for row in scored[limit:] if row[-1].price][:1]
            if priced:
                top = top[: limit - 1] + priced

        if not top:
            return []

        # Вторая фаза: полные строки только для попавших в выдачу.
        async with AsyncSessionLocal() as session:
            full = (
                await session.execute(
                    sa_select(ProductOffer).where(ProductOffer.id.in_([row[-1].id for row in top]))
                )
            ).scalars()
            by_id = {o.id: o for o in full}

        out = []
        for primary, _acc, _lead, _amp, _strong, misses, head, sig_matched, r in top:
            full_row = by_id.get(r.id)
            if full_row is None:  # строку удалил параллельный ре-синк
                continue
            d = full_row.to_dict()
            d["match"] = labels[primary]
            d["matched_tokens"] = (len(q_tokens) - misses) if primary == 2 else len(q_tokens)
            # confident = exact/partial article OR ≥2 significant name tokens —
            # spam subjects with a couple of incidental short hits aren't "ready".
            # A product called by its full one-word name is a match too.
            d["confident"] = (
                primary in (0, 1) or sig_matched >= 2 or _fold(_norm(r.name)) == _fold(q_norm)
            )
            out.append(d)
        if with_supply:
            await self._attach_supply(out, workspace_id=workspace_id)
        return out

    async def _attach_supply(self, offers: List[dict], workspace_id: int = 1) -> None:
        """Дополнить позиции сайта тем, что известно о них у поставщиков.

        Сам сайт остатки не ведёт (``manage_stock`` выключен у всех 30 тыс.
        товаров), поэтому единственный источник наличия — прайсы и файлы
        остатков поставщиков. 18 тыс. из 30 тыс. артикулов каталога есть в этих
        прайсах, и для них ассистенту нужно уточнять только срок, а не сам факт
        доступности позиции. Кладём в ``offer["supply"]``; поле служебное —
        имя поставщика показывать клиенту нельзя (гейт в чат-фасаде).
        """
        wanted: dict[str, list[dict]] = {}
        for o in offers:
            art = (o.get("article") or "").strip()
            if o.get("source") != SOURCE_SITE or not art:
                continue
            wanted.setdefault(art.upper(), []).append(o)
        if not wanted:
            return
        # Ищем по индексированной колонке (варианты регистра), а не по
        # upper(trim(...)) — иначе каждый запрос сканирует прайсы целиком.
        variants = {v for a in wanted for v in (a, a.lower(), a.title())}
        async with AsyncSessionLocal() as session:
            rows = (
                await session.execute(
                    sa_select(
                        ProductOffer.article,
                        ProductOffer.supplier_name,
                        ProductOffer.in_stock,
                        ProductOffer.stock_qty,
                        ProductOffer.price,
                        ProductOffer.updated,
                    ).where(
                        ProductOffer.source == SOURCE_SUPPLIER,
                        ProductOffer.workspace_id == workspace_id,
                        ProductOffer.article.in_(variants),
                    )
                )
            ).all()

        for r in rows:
            targets = wanted.get((r.article or "").strip().upper())
            if not targets:
                continue
            for o in targets:
                sup = o.setdefault(
                    "supply",
                    {
                        "available": None,
                        "supplier_name": None,
                        "qty": None,
                        "priced": False,
                        "as_of": None,
                    },
                )
                # True перебивает всё: хотя бы у одного поставщика есть остаток.
                if r.in_stock and sup["available"] is not True:
                    sup["available"] = True
                    sup["supplier_name"] = r.supplier_name
                    sup["qty"] = r.stock_qty
                elif sup["available"] is None and r.in_stock is False:
                    sup["available"] = False
                if sup["supplier_name"] is None:
                    sup["supplier_name"] = r.supplier_name
                if r.price:
                    sup["priced"] = True
                if r.updated and (
                    sup["as_of"] is None or r.updated.date().isoformat() > sup["as_of"]
                ):
                    sup["as_of"] = r.updated.date().isoformat()


offer_service = OfferService()
