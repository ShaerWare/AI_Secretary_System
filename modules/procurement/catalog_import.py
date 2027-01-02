"""A customer's own price list (XLSX / XLS / CSV) → rows for ``product_offers``.

Pure functions, no DB. The file is read, the header row and the columns are
guessed, the person corrects the guess in the admin panel, and ``build_offers``
turns the table into offers plus a report of what was left out and why.

Two rules shape the guesses. A purchase price must never reach a client, so a
column that says «закупка»/«дилер» is not picked as the price by itself. And a
number that can be read two ways («1,234») is not read at all: a price wrong by
a factor of a thousand is worse than a missing one.
"""

import csv
import hashlib
import io
import math
import re
import zipfile
from typing import Any, Optional


MAX_FILE_BYTES = 20 * 1024 * 1024
MAX_UNPACKED_BYTES = 400 * 1024 * 1024
MAX_ROWS = 100_000
MAX_COLUMNS = 100
PREVIEW_ROWS = 15
HEADER_SCAN_ROWS = 40
MAX_EXAMPLES = 5

FIELDS = ("article", "name", "price", "stock", "unit", "brand", "category", "lead_time")

# Ordered: the first pattern that hits wins over the later ones.
_LABELS: dict[str, tuple[str, ...]] = {
    "article": (
        r"^артикул",
        r"артикул",
        r"^арт\.?$",
        r"^sku$",
        r"vendor ?code",
        r"^article",
        r"^код",
    ),
    "name": (
        r"^(полное )?наименование",
        r"^название",
        r"наименование|название",
        r"^номенклатура",
        r"^товар",
        r"^(product |item )?name$",
        r"^(product|item|description)s?$",
        r"^позиция$",
        r"^тауар|^атауы",
    ),
    "price": (
        r"розничн|розница|\bррц\b|\bмрц\b|retail",
        r"^цена( продажи)?\b",
        r"цена|прайс|price|стоимость|^баға",
    ),
    "stock": (
        r"остаток|остатки",
        r"наличи",
        r"^(stock|qty|quantity)",
        r"^склад",
        r"^кол-?во|^количество",
    ),
    "unit": (r"^ед\b|^единица|^unit|^ед\.",),
    "brand": (r"^бренд|^производитель|^марка$|^brand|^изготовитель",),
    "category": (r"^категория|^группа|^раздел|^category",),
    "lead_time": (r"срок.*(постав|достав)|^lead ?time",),
}
_PURCHASE_RE = re.compile(r"закуп|дилер|партн[её]р|себестоим|\bвход|\bопт|dealer|purchase|cost\b")
_NOT_STOCK_RE = re.compile(r"упак|короб|кратн|мин|заказ")

_SPACES_RE = re.compile(r"[\s\u00a0\u2009\u202f]+")
_CURRENCY = r"(?:₽|₸|\$|€|руб(?:\.|лей|ля|ль)?|р\.?|тг\.?|тенге|rub|kzt|usd|eur|byn|br)"
_PRICE_RE = re.compile(
    rf"^{_CURRENCY}?(\d[\d.,']*){_CURRENCY}?(?:/[a-zа-яё]{{1,5}}\.?)?$", re.IGNORECASE
)
_STOCK_YES_RE = re.compile(r"^(есть|да|\+|в наличии|имеется|много|yes|in stock)\b|^\+$", re.I)
_STOCK_NO_RE = re.compile(r"^(нет|отсутств|no\b|out of stock|-$|—$)", re.I)
_STOCK_MORE_RE = re.compile(r"^(?:>|более|больше|от|свыше)\s*(\d+)", re.I)


class CatalogFileError(ValueError):
    """The file can't be used; the text is shown to the person as is."""


# ─── Reading ──────────────────────────────────────────────


def _read_xlsx(
    data: bytes, sheet: Optional[str], max_unpacked: int, stop_after: Optional[int]
) -> tuple[list[str], str, list[list[Any]]]:
    import openpyxl

    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if not any(n.startswith("xl/") for n in z.namelist()):
                raise CatalogFileError("Это не Excel. Сохраните таблицу как XLSX, XLS или CSV")
            if sum(i.file_size for i in z.infolist()) > max_unpacked:
                raise CatalogFileError("Файл слишком большой в распакованном виде")
        wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except CatalogFileError:
        raise
    except Exception as e:
        raise CatalogFileError("Не удалось открыть файл Excel: он повреждён или защищён") from e
    try:
        names = [ws.title for ws in wb.worksheets]
        if not names:
            raise CatalogFileError("В файле нет листов с таблицами")
        current = sheet if sheet in names else names[0]
        ws = wb[current]
        # Exports from accounting systems often state a wrong used range (A1:A1).
        ws.reset_dimensions()
        rows = []
        for row in ws.iter_rows(values_only=True):
            rows.append(list(row[:MAX_COLUMNS]))
            if stop_after and len(rows) >= stop_after:
                break
            if len(rows) > MAX_ROWS:
                raise CatalogFileError(f"Больше {MAX_ROWS} строк: разделите файл на части")
        return names, current, rows
    finally:
        wb.close()


def _read_xls(data: bytes, sheet: Optional[str]) -> tuple[list[str], str, list[list[Any]]]:
    import xlrd

    try:
        wb = xlrd.open_workbook(file_contents=data)
    except Exception as e:
        raise CatalogFileError("Не удалось открыть файл Excel: он повреждён или защищён") from e
    names = wb.sheet_names()
    current = sheet if sheet in names else names[0]
    ws = wb.sheet_by_name(current)
    # An error cell (#N/A) holds its numeric code, which must not become a price.
    rows = [
        [None if c.ctype == xlrd.XL_CELL_ERROR else c.value for c in ws.row(i)[:MAX_COLUMNS]]
        for i in range(ws.nrows)
    ]
    return names, current, rows


def _read_csv(data: bytes) -> list[list[Any]]:
    for encoding in ("utf-8-sig", "cp1251"):
        try:
            text = data.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise CatalogFileError("Не удалось определить кодировку: сохраните файл в UTF-8")
    if "\x00" in text:
        raise CatalogFileError("Это не текстовый CSV: сохраните файл как CSV UTF-8 или XLSX")
    head = [ln for ln in text.splitlines()[:HEADER_SCAN_ROWS] if ln.strip()]
    # The delimiter most lines agree on; a comma also lives inside Russian numbers.
    delimiter = max(";\t|,", key=lambda d: (sum(1 for ln in head if d in ln), d != ","))
    rows = []
    try:
        for row in csv.reader(io.StringIO(text), delimiter=delimiter):
            rows.append(list(row[:MAX_COLUMNS]))
            if len(rows) > MAX_ROWS:
                raise CatalogFileError(f"Больше {MAX_ROWS} строк: разделите файл на части")
    except csv.Error as e:
        raise CatalogFileError("Не удалось разобрать CSV") from e
    return rows


def read_table(
    data: bytes,
    filename: str,
    sheet: Optional[str] = None,
    max_unpacked: int = MAX_UNPACKED_BYTES,
    stop_after: Optional[int] = None,
) -> dict[str, Any]:
    """File → ``{"sheets", "sheet", "rows"}``. Blocking: call it in a thread.

    ``stop_after`` — read only the first rows (the public demo on the website).
    """
    if not data:
        raise CatalogFileError("Файл пустой")
    if len(data) > MAX_FILE_BYTES:
        raise CatalogFileError(f"Файл больше {MAX_FILE_BYTES // 1024 // 1024} МБ")
    ext = (filename or "").rsplit(".", 1)[-1].lower()
    # By content first: accounting systems happily save XLSX under the name .xls.
    if data[:4] == b"PK\x03\x04":
        sheets, current, rows = _read_xlsx(data, sheet, max_unpacked, stop_after)
    elif data[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
        sheets, current, rows = _read_xls(data, sheet)
    elif ext in ("csv", "txt"):
        sheets, current, rows = [], "", _read_csv(data)
    else:
        raise CatalogFileError("Подходят файлы XLSX, XLS и CSV")
    if not any(_text(v) for row in rows for v in row):
        raise CatalogFileError("На листе нет данных")
    return {"sheets": sheets, "sheet": current, "rows": rows[:stop_after]}


# ─── Cells ────────────────────────────────────────────────


def _text(value: Any) -> str:
    if value is None or isinstance(value, bool):
        return ""
    if isinstance(value, float):
        if not math.isfinite(value):
            return ""
        if value.is_integer():
            return str(int(value))  # article 12345 comes from .xls as 12345.0
    text = _SPACES_RE.sub(" ", str(value)).strip()
    return "" if text.startswith("#") and text.rstrip("!?").isupper() else text  # #N/A, #REF!


def parse_price(value: Any) -> Optional[float]:
    """Positive price or None. «1,234» is ambiguous and is not guessed."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        number = float(value)
        return number if math.isfinite(number) and number > 0 else None
    m = _PRICE_RE.match(_SPACES_RE.sub("", str(value)))
    if not m:
        return None  # «договорная», «от 500», «500–700»
    s = m.group(1).replace("'", "").rstrip(".,")
    seps = [c for c in s if c in ".,"]
    if len(set(seps)) == 2:  # 1.234,50 or 1,234.50 — the last one is decimal
        dec = seps[-1]
        if seps.count(dec) > 1:
            return None
        s = s.replace("," if dec == "." else ".", "").replace(dec, ".")
    elif len(seps) > 1:  # 1.234.567 — thousands only
        if not re.fullmatch(r"\d{1,3}([.,]\d{3})+", s):
            return None
        s = re.sub(r"[.,]", "", s)
    elif seps:
        whole, frac = re.split(r"[.,]", s)
        if len(frac) == 3 and len(whole) <= 3 and whole != "0":
            return None
        s = f"{whole}.{frac}"
    number = float(s)
    return number if number > 0 else None


def parse_stock(value: Any) -> tuple[Optional[bool], Optional[float]]:
    """(in_stock, qty). An empty or unclear cell is «unknown», never «no»."""
    if value is None or isinstance(value, bool):
        return None, None
    if isinstance(value, (int, float)):
        number = float(value)
        if not math.isfinite(number):
            return None, None
        return (True, number) if number > 0 else (False, 0.0)
    text = _text(value)
    if not text:
        return None, None
    compact = re.sub(r"(шт|м|кг|уп|компл)\.?$", "", text.replace(" ", ""), flags=re.I)
    if re.fullmatch(r"-?\d+([.,]\d+)?", compact):
        return parse_stock(float(compact.replace(",", ".")))
    more = _STOCK_MORE_RE.match(text)
    if more:
        return True, None
    if _STOCK_NO_RE.match(text):
        return False, None
    if _STOCK_YES_RE.match(text):
        return True, None
    return None, None


def _lead_days(value: Any) -> Optional[int]:
    numbers = re.findall(r"\d+", _text(value))
    if not numbers or re.search(r"нед|мес|week|month", _text(value), re.I):
        return None
    days = int(numbers[-1])  # «3-5 дней»: promise the longer one
    return days if 0 < days <= 365 else None


# ─── Columns ──────────────────────────────────────────────


def _match_header(row: list[Any]) -> tuple[dict[str, int], list[str]]:
    """Columns recognised in one row + titles of purchase-price columns skipped."""
    labels = [_text(v).casefold().replace("\n", " ") for v in row]
    found: dict[str, int] = {}
    purchase: list[str] = []
    for field in FIELDS:
        for pattern in _LABELS[field]:
            hit = None
            for col, label in enumerate(labels):
                if not label or len(label) > 60 or col in found.values():
                    continue
                if not re.search(pattern, label):
                    continue
                if field == "price" and _PURCHASE_RE.search(label):
                    title = _text(row[col])
                    if title not in purchase:
                        purchase.append(title)
                    continue
                if field == "stock" and _NOT_STOCK_RE.search(label):
                    continue
                hit = col
                break
            if hit is not None:
                found[field] = hit
                break
    return found, purchase


def detect_mapping(rows: list[list[Any]]) -> dict[str, Any]:
    """Best guess: ``{"header_row", "columns", "warnings"}``; header_row −1 — none."""
    best: tuple[int, int, dict[str, int], list[str]] = (0, -1, {}, [])
    for i, row in enumerate(rows[:HEADER_SCAN_ROWS]):
        found, purchase = _match_header(row)
        score = len(found) + (2 if "name" in found else 0) + (1 if "price" in found else 0)
        if len(found) + bool(purchase) >= 2 and score > best[0]:
            best = (score, i, found, purchase)
    _score, header_row, columns, purchase = best
    warnings = []
    if header_row < 0:
        warnings.append("Строка заголовков не найдена: укажите колонки вручную")
    elif "name" not in columns:
        warnings.append("Колонка с наименованием не найдена: укажите её вручную")
    if header_row >= 0 and "price" not in columns:
        if purchase:
            warnings.append(
                f"Колонка «{purchase[0]}» похожа на закупочную цену, поэтому не выбрана. "
                "Цену из каталога увидят клиенты"
            )
        else:
            warnings.append("Колонка с ценой не найдена: без цены позиции не попадут в КП")
    return {"header_row": header_row, "columns": columns, "warnings": warnings}


def clean_mapping(mapping: dict[str, Any]) -> dict[str, Any]:
    """Validate what the panel sent back."""
    columns = {}
    for field, col in (mapping.get("columns") or {}).items():
        if field not in FIELDS or col is None:
            continue
        if isinstance(col, bool) or not isinstance(col, int) or not 0 <= col < MAX_COLUMNS:
            raise CatalogFileError("Неверный номер колонки")
        columns[field] = col
    if "name" not in columns:
        raise CatalogFileError("Укажите колонку с наименованием")
    if len(set(columns.values())) != len(columns):
        raise CatalogFileError("Одна колонка выбрана для двух полей")
    header_row = mapping.get("header_row", -1)
    if isinstance(header_row, bool) or not isinstance(header_row, int) or header_row < -1:
        raise CatalogFileError("Неверный номер строки заголовков")
    return {"header_row": header_row, "columns": columns}


# ─── Rows → offers ────────────────────────────────────────


def _variants(rows: list[list[Any]], columns: dict[str, int], header_row: int) -> dict[int, str]:
    """Row index → what tells it from its namesakes at another price: «Стол 120»
    white and oak. The colour stands in a column of its own that no field takes, and
    without it the second row would replace the first."""
    groups: dict[tuple[str, str], list[int]] = {}
    for i in range(header_row + 1, len(rows)):
        row = rows[i]
        name, article = (
            _text(row[c]).casefold() if c is not None and c < len(row) else ""
            for c in (columns.get("name"), columns.get("article"))
        )
        if name:
            groups.setdefault((article, name), []).append(i)
    spare = [
        c
        for c in range(max((len(r) for r in rows), default=0))
        if c not in columns.values()
        and not (
            header_row >= 0 and c < len(rows[header_row]) and _is_price_title(rows[header_row][c])
        )
    ]
    out: dict[int, str] = {}
    for group in groups.values():
        prices = {
            parse_price(rows[i][columns["price"]])
            if "price" in columns and columns["price"] < len(rows[i])
            else None
            for i in group
        }
        if len(group) < 2 or len(prices) < 2:
            continue
        for c in spare:
            values = [_text(rows[i][c]) if c < len(rows[i]) else "" for i in group]
            if len(set(values)) == len(group) and all(re.search(r"[^\W\d_]", v) for v in values):
                out.update(zip(group, values, strict=True))
                break
    return out


def _details(row: list[Any], header: Optional[list[str]], columns: dict[str, int]) -> str:
    """What the other columns say of the product: «Тираж: 100 шт; Размер: 205/55 R16».
    Without it a price for a hundred cards reads as a price for one. Columns with
    prices, a purchase one above all, are left out."""
    parts = []
    for c, title in enumerate(header or []):
        value = _text(row[c]) if c < len(row) else ""
        if title and value and c not in columns.values() and not _is_price_title(title):
            parts.append(f"{title[:40]}: {value[:60]}")
    return "; ".join(parts)[:200]


def _is_price_title(value: Any) -> bool:
    title = _text(value).casefold()
    return bool(_PURCHASE_RE.search(title) or any(re.search(p, title) for p in _LABELS["price"]))


def build_offers(
    rows: list[list[Any]],
    mapping: dict[str, Any],
    currency: str,
    vat_add_percent: float = 0,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Table → offers for ``replace_source_offers`` + report.

    A position without a readable price is kept: the assistant may say that the
    company has it, but it never names a price or puts it into a КП.
    """
    columns, header_row = mapping["columns"], mapping["header_row"]
    offers: dict[str, dict[str, Any]] = {}
    report: dict[str, Any] = {
        "imported": 0,
        "without_price": 0,
        "without_stock": 0,
        "headings": 0,
        "no_name": 0,
        "duplicates": 0,
        "examples": {"without_price": [], "no_name": [], "duplicates": []},
    }

    def note(kind: str, line: int, text: str) -> None:
        report[kind] += 1
        if len(report["examples"][kind]) < MAX_EXAMPLES:
            report["examples"][kind].append({"row": line, "text": text[:120]})

    category: Optional[str] = None
    header = [_text(v) for v in rows[header_row]] if 0 <= header_row < len(rows) else None
    variants = _variants(rows, columns, header_row)
    for i, row in enumerate(rows[header_row + 1 :], header_row + 2):

        def cell(field: str, row: list[Any] = row) -> Any:
            col = columns.get(field)
            return row[col] if col is not None and col < len(row) else None

        filled = [t for t in (_text(v) for v in row) if t]
        if not filled or (header and [_text(v) for v in row] == header):
            continue  # blank line or the header repeated on a printed page
        name, article = _text(cell("name")), _text(cell("article"))
        if len(filled) == 1 and len(columns) > 1:
            category = filled[0][:300]  # «Кабель и провод» between the products
            report["headings"] += 1
            continue
        if not name:
            note("no_name", i, " | ".join(filled[:4]))
            continue

        if i - 1 in variants:
            name = f"{name}, {variants[i - 1]}"
        price = parse_price(cell("price"))
        if price is None:
            raw = _text(cell("price"))
            note("without_price", i, f"{name}: «{raw}»" if raw else name)
        else:
            price = round(price * (1 + vat_add_percent / 100), 2) or None
        in_stock, qty = parse_stock(cell("stock"))
        key = hashlib.sha1(
            f"{article.casefold()}|{name.casefold()}".encode(), usedforsecurity=False
        ).hexdigest()
        if key in offers:
            note("duplicates", i, name)
        unit, details = _text(cell("unit")), _details(row, header, columns)
        offers[key] = {
            "source_key": key,
            "article": article[:200] or None,
            "name": name[:500],
            "brand": _text(cell("brand"))[:200] or None,
            "category": _text(cell("category"))[:300] or category,
            "price": price,
            "currency": currency,
            "in_stock": in_stock,
            "stock_qty": qty if in_stock else None,
            "lead_time_days": _lead_days(cell("lead_time")),
            "extra": {k: v for k, v in (("unit", unit), ("details", details)) if v} or None,
        }
    report["imported"] = len(offers)
    report["without_price"] = sum(1 for o in offers.values() if not o["price"])
    report["without_stock"] = sum(1 for o in offers.values() if o["in_stock"] is None)
    return list(offers.values()), report
