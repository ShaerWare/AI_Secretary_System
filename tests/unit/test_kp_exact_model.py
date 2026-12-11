"""КП never quotes a look-alike as the requested product.

Real failure (11.12.2026): the КП preview for «S201 C16 — 10 шт» put EKF clamp
meters MS2016S (21 577 ₸) into both lines — «s201» matched inside «ms2016s» as a
substring — and a descriptive «ABB S201 1P C25» came back as an EKF 16 A breaker.
No flag was raised either time.
"""

from unittest.mock import AsyncMock

import pytest

from modules.procurement import kp as kp_mod
from modules.procurement.service import _token_in, missing_model_codes


CLAMP = {
    "name": "Клещи токовые MS2016S EKF",
    "article": "In-180702-pc2016S",
    "source": "site",
    "price": 21577.4,
    "in_stock": True,
}
EKF_C16 = {
    "name": "Автоматический выключатель 1P 16А (C) 4,5кА ВА 47-29 EKF Basic",
    "article": "mcb4729-1-16C",
    "source": "site",
    "price": 521.3,
    "in_stock": True,
}
ABB_C16 = {
    "name": "Автоматический выключатель ABB S201 C16 1P 6кА",
    "article": "2CDS251001R0164",
    "source": "site",
    "price": 4100.0,
    "in_stock": True,
}


def test_code_token_is_not_a_substring_of_another_article():
    assert not _token_in("s201", "клещи токовые ms2016s ekf")
    assert _token_in("s201", "автоматический выключатель abb s201 c16")
    assert _token_in("s201", "выключатель s-201 c16")  # separator inside the code
    assert not _token_in("c16", "ac160")
    # plain words keep the stemmed substring match
    assert _token_in("контактор", "контакторы nxc-18")


@pytest.mark.parametrize(
    "query,offer,missing",
    [
        ("S201 C16", CLAMP, ["s201", "c16"]),
        ("Автоматический выключатель ABB S201 1P C25", EKF_C16, ["s201", "c25"]),
        ("Автоматический выключатель ABB S201 1P C25", ABB_C16, ["c25"]),
        ("S201 C16", ABB_C16, []),
        # ratings with a unit are not model codes — written too many ways
        ("автомат 16А 1P", EKF_C16, []),
        ("2CDS251001R0164", ABB_C16, []),
    ],
)
def test_missing_model_codes(query, offer, missing):
    assert missing_model_codes(query, offer) == missing


@pytest.fixture()
def catalog(monkeypatch):
    from modules.procurement.service import offer_service

    results: dict[str, list[dict]] = {}

    async def search(query, limit=10, **kw):
        return [dict(o) for o in results.get(query, [])][:limit]

    monkeypatch.setattr(offer_service, "search", search)
    monkeypatch.setattr(kp_mod, "get_usd_kzt", AsyncMock(return_value={}))
    return results


async def test_kp_preview_keeps_lookalikes_out_of_totals(catalog):
    catalog["S201 C16"] = [CLAMP, EKF_C16]
    catalog["S201 C25"] = [EKF_C16]
    kp = await kp_mod.build_kp_for_queries(
        [{"query": "S201 C16", "qty": 10}, {"query": "S201 C25", "qty": 5}]
    )
    assert kp["rows"] == [] and kp["total_with_vat"] == 0 and not kp["ok"]
    assert [a["query"] for a in kp["analogs"]] == ["S201 C16", "S201 C25"]
    assert all("аналог" in f for f in kp["flags"])
    assert "MS2016S" not in kp["markdown"]


async def test_kp_preview_skips_lookalike_ranked_above_the_real_one(catalog):
    catalog["S201 C16"] = [CLAMP, ABB_C16]
    kp = await kp_mod.build_kp_for_queries([{"query": "S201 C16", "qty": 10}])
    assert [r["article"] for r in kp["rows"]] == ["2CDS251001R0164"]
    assert kp["analogs"] == [] and kp["flags"] == []


async def test_kp_from_dialogue_flags_lookalike(catalog, monkeypatch):
    from modules.kp import extract

    monkeypatch.setattr("modules.procurement.rate_service.get_usd_kzt", AsyncMock(return_value={}))
    catalog["ABB S201 C25"] = [{**EKF_C16, "confident": True}]
    items, flags = await extract.resolve_items([{"query": "ABB S201 C25", "qty": 5}])
    assert items == []
    assert "похожее" in flags[0] and "S201" in flags[0]
