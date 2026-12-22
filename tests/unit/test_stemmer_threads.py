"""Stemming is safe across threads (collections are indexed in asyncio.to_thread workers).

A shared snowballstemmer object corrupted words when RSS/site-feed reloads ran next to
the startup index loader (prod 2026-12-22: AssertionError in slice_from, collections
after the failing one stayed unindexed).
"""

from concurrent.futures import ThreadPoolExecutor

from app.services import wiki_rag_service as w


WORDS = [
    "закупками",
    "аукционов",
    "организаторов",
    "участниками",
    "предложения",
    "подрядчиков",
    "строительных",
    "заявками",
    "протоколов",
    "кодексами",
    "налогообложения",
    "running",
    "computers",
] * 400


def _stem_all() -> list[str]:
    return [w._stem(x) for x in WORDS]


def test_parallel_stemming_matches_sequential():
    expected = _stem_all()
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda _: _stem_all(), range(16)))
    assert all(r == expected for r in results)
