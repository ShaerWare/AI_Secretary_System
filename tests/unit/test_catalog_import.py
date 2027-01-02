"""Price list of any company → offers: columns, prices, stock, the report."""

import io

import openpyxl
import pytest

from modules.procurement import catalog_import as ci


def xlsx(rows) -> bytes:
    wb = openpyxl.Workbook()
    for row in rows:
        wb.active.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def parse(rows, currency="RUB", vat=0):
    return ci.build_offers(rows, ci.detect_mapping(rows), currency, vat)


def test_header_under_a_company_banner():
    rows = ci.read_table(
        xlsx(
            [
                ["ООО «Ромашка», прайс от 01.01.2027"],
                [],
                ["Артикул", "Наименование", "Ед. изм.", "Цена, руб.", "Остаток"],
                ["A-1", "Стол письменный", "шт", "12 500,00", 4],
            ]
        ),
        "price.xlsx",
    )["rows"]
    guess = ci.detect_mapping(rows)
    assert guess["header_row"] == 2
    assert guess["columns"] == {"article": 0, "name": 1, "unit": 2, "price": 3, "stock": 4}
    offers, report = ci.build_offers(rows, guess, "RUB")
    assert [(o["name"], o["price"], o["stock_qty"]) for o in offers] == [
        ("Стол письменный", 12500.0, 4)
    ]
    assert report["imported"] == 1


def test_purchase_price_is_never_picked_by_itself():
    guess = ci.detect_mapping([["Наименование", "Цена закупочная"], ["Стол", 100]])
    assert "price" not in guess["columns"]
    assert "закупоч" in " ".join(guess["warnings"])
    both = ci.detect_mapping([["Наименование", "Цена дилерская", "Цена розничная"]])
    assert both["columns"]["price"] == 2


@pytest.mark.parametrize(
    ("raw", "price"),
    [
        (1500, 1500),
        ("1 500,50 ₽", 1500.5),
        ("1\u00a0234 567", 1234567),
        ("1.234,50", 1234.5),
        ("1,234.50", 1234.5),
        ("12500 тг", 12500),
        ("1,234", None),  # a thousand or one rouble — do not guess
        ("договорная", None),
        ("от 500", None),
        ("500-700", None),
        (0, None),
        (-5, None),
        ("", None),
        (None, None),
        (True, None),
        ("#N/A", None),
    ],
)
def test_price(raw, price):
    assert ci.parse_price(raw) == price


@pytest.mark.parametrize(
    ("raw", "stock"),
    [
        (5, (True, 5)),
        ("12 шт", (True, 12)),
        (0, (False, 0)),
        ("нет", (False, None)),
        ("в наличии", (True, None)),
        ("нет в наличии", (False, None)),
        (">100", (True, None)),
        ("", (None, None)),
        ("уточняйте", (None, None)),
    ],
)
def test_unclear_stock_is_unknown(raw, stock):
    assert ci.parse_stock(raw) == stock


def test_report_says_what_was_left_out():
    offers, report = parse(
        [
            ["Артикул", "Наименование", "Цена", "Остаток"],
            ["Мебель", None, None, None],
            ["A1", "Стол", 100, 1],
            ["A2", "Стул", "по запросу", None],
            ["A3", None, 50, 1],
            ["A1", "Стол", 120, 2],
        ]
    )
    assert {o["name"]: (o["price"], o["in_stock"], o["category"]) for o in offers} == {
        "Стол": (120, True, "Мебель"),
        "Стул": (None, None, "Мебель"),
    }
    got = {k: report[k] for k in ("imported", "without_price", "headings", "no_name", "duplicates")}
    assert got == {
        "imported": 2,
        "without_price": 1,
        "headings": 1,
        "no_name": 1,
        "duplicates": 1,
    }
    assert report["examples"]["without_price"] == [{"row": 4, "text": "Стул: «по запросу»"}]


def test_vat_is_added_once():
    offers, _ = parse([["Наименование", "Цена без НДС"], ["Стол", 100]], vat=20)
    assert offers[0]["price"] == 120


@pytest.mark.parametrize("encoding", ["utf-8-sig", "cp1251"])
def test_csv(encoding):
    data = "Наименование;Цена\r\nСтол, дубовый;1 200,50\r\n".encode(encoding)
    offers, _ = parse(ci.read_table(data, "p.csv")["rows"])
    assert (offers[0]["name"], offers[0]["price"]) == ("Стол, дубовый", 1200.5)


@pytest.mark.parametrize(
    ("data", "name"), [(b"", "a.xlsx"), (b"PK\x03\x04junk", "a.xlsx"), (b"%PDF-1", "a.pdf")]
)
def test_bad_file_is_explained(data, name):
    with pytest.raises(ci.CatalogFileError):
        ci.read_table(data, name)


def test_mapping_from_the_panel_is_checked():
    for columns in ({"price": 1}, {"name": 0, "price": 0}, {"name": -1}, {"name": 1000}):
        with pytest.raises(ci.CatalogFileError):
            ci.clean_mapping({"header_row": 0, "columns": columns})
