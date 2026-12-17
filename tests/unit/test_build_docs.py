"""scripts/build_docs.py: wiki links become /docs/ links, anchors match GitHub's."""

import importlib.util
from pathlib import Path


_spec = importlib.util.spec_from_file_location(
    "build_docs", Path(__file__).resolve().parents[2] / "scripts" / "build_docs.py"
)
build_docs = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(build_docs)

TITLES = {"Home": "Обзор", "KP": "КП из переписки", "Product-Search": "Поиск товаров"}


def test_gh_anchor_keeps_cyrillic():
    assert build_docs.gh_anchor("Как обновить прайс поставщика") == "как-обновить-прайс-поставщика"
    assert build_docs.gh_anchor("API (v1): токены!") == "api-v1-токены"


def test_wiki_links_are_rewritten():
    md = (
        "См. [[KP]], [[подробнее|Product-Search]], [прайс](Product-Search#как-обновить), "
        "[вики](https://github.com/ShaerWare/AI_Secretary_System/wiki/KP), "
        "[[Missing]] и [внешняя](https://example.com).\n\n![shot](images/kp.png)\n"
    )
    out = build_docs.rewrite_links(md, TITLES)
    assert "[КП из переписки](/docs/kp/)" in out
    assert "[подробнее](/docs/product-search/)" in out
    assert "[прайс](/docs/product-search/#как-обновить)" in out
    assert "[вики](/docs/kp/)" in out
    assert "[[" not in out and "Missing" in out
    assert "(https://example.com)" in out
    assert "images/" not in out


def test_old_server_ip_is_scrubbed():
    assert "155.212.231.7" not in build_docs.rewrite_links("curl http://155.212.231.7:8003", {})


def test_render_wraps_tables_and_demotes_h1():
    body, toc = build_docs.render("# Лишний\n\n## Раздел\n\n|a|b|\n|-|-|\n|1|2|\n")
    assert '<div class="tw"><table>' in body
    assert "<h1" not in body
    assert ("раздел", "Раздел") in toc
