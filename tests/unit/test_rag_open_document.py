"""knowledge_open_document: the agent reads a whole document, not search snippets.

Regression for 2026-12-23: asked for the layers of an algorithm, the model got
five short sections from search (none with the layer table) and answered with
another author's variant — 5 layers instead of 8.
"""

from app.services.wiki_rag_service import WikiRAGService
from modules.chat import facade


LOTUS = "# 🌸 АЛГОРИТМ НЕЙРОЛОТОС — Структурированное описание\n\n" + "\n\n".join(
    f"## СЛОЙ {i} — {name}\n\nОписание слоя {name.lower()} достаточно длинное для индекса."
    for i, name in enumerate(
        ["СЕМЯ", "ЛЕПЕСТКИ", "ПЛОД", "РОСТОК", "ЦВЕТОК", "РЕЗУЛЬТАТ", "ЭФФЕКТЫ", "СОТВОРЕНИЕ МИРА"],
        start=1,
    )
)
LOTUS_V2 = "# 📋 АЛГОРИТМ «НЕЙРОЛОТОС»\n\n## Слои\n\nДругая редакция того же алгоритма, текст."
TALK = "# Итоги диалога: Нейролотос Божественной красоты (Алсу)\n\n## Темы\n\nВыступление, пять уровней."


def _rag(tmp_path, docs: dict[str, str]) -> WikiRAGService:
    for name, text in docs.items():
        (tmp_path / name).write_text(text, encoding="utf-8")
    rag = WikiRAGService.__new__(WikiRAGService)
    WikiRAGService.__init__(rag, None)
    rag.load_collection(7, sorted(docs), tmp_path, "test")
    return rag


def test_opens_whole_document_by_close_title(tmp_path):
    rag = _rag(tmp_path, {"lotus.md": LOTUS, "talk.md": TALK})
    text, found = rag.open_document("Нейролотос структурированное описание", [7])
    assert found
    assert "СЛОЙ 8 — СОТВОРЕНИЕ МИРА" in text  # the whole document, every layer


def test_prefers_tightest_title_and_lists_other_editions(tmp_path):
    rag = _rag(tmp_path, {"lotus.md": LOTUS, "lotus2.md": LOTUS_V2, "talk.md": TALK})
    text, found = rag.open_document("алгоритм нейролотос", [7])
    assert found
    assert text.startswith("# 📋 АЛГОРИТМ «НЕЙРОЛОТОС»")  # fewest extra words wins
    assert "Другие документы с похожим названием" in text
    assert "Структурированное описание" in text  # the other edition is named


def test_unknown_title_lists_closest(tmp_path):
    rag = _rag(tmp_path, {"lotus.md": LOTUS, "talk.md": TALK})
    text, found = rag.open_document("Нейрокосмос", [7])
    assert not found
    assert "не найден" in text and "Нейролотос" in text


def test_only_given_collections(tmp_path):
    rag = _rag(tmp_path, {"lotus.md": LOTUS})
    _, found = rag.open_document("Нейролотос", [999])
    assert not found


def test_long_document_is_cut(tmp_path):
    rag = _rag(tmp_path, {"lotus.md": LOTUS})
    text, found = rag.open_document("Нейролотос", [7], max_chars=100)
    assert found and "документ обрезан" in text


def test_tool_is_offered_and_routed(tmp_path):
    names = [t["function"]["name"] for t in facade._build_tools(True, False)]
    assert names == ["knowledge_search", "knowledge_open_document"]
    rag = _rag(tmp_path, {"lotus.md": LOTUS})
    text, found = facade._execute_tool_call(
        "knowledge_open_document", {"title": "Нейролотос"}, rag, [7]
    )
    assert found and "СЛОЙ 1 — СЕМЯ" in text
    assert facade._tool_query("knowledge_open_document", {"title": "X"}) == "X"
