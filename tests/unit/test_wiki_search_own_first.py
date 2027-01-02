"""POST /admin/wiki-rag/search without collection_id: own collections before shared ones.

Dozens of shared collections (codes, news) used to fill the whole list, so a user's own
materials never reached the assistant.
"""

from types import SimpleNamespace

import pytest

from app.services.wiki_rag_service import WikiRAGService
from auth_manager import User
from modules.knowledge import router_wiki_rag as router


ALICE, BOB = 5, 9


@pytest.fixture()
def search(monkeypatch, tmp_path):
    from modules.knowledge.service import knowledge_collection_service as svc

    rag = WikiRAGService(tmp_path / "empty")
    collections = []

    def add(cid: int, slug: str, owner_id, text: str, docs: int = 4):
        base = tmp_path / slug
        base.mkdir()
        names = []
        for n in range(docs):
            name = f"{slug}-{n}.md"
            (base / name).write_text(
                f"# {slug} {n}\n\n## Раздел {n}\n\n{text} Вариант {slug} номер {n}.\n", "utf-8"
            )
            names.append(name)
        # Unrelated pages: a word found in every document weighs nothing in BM25.
        for n in range(20):
            name = f"{slug}-other-{n}.md"
            text_other = "Завтра ожидается дождь, сильный ветер и похолодание до нуля градусов."
            (base / name).write_text(f"# Прочее {n}\n\n## Погода {n}\n\n{text_other}\n", "utf-8")
            names.append(name)
        rag.load_collection(cid, names, base, slug=slug)
        collections.append({"id": cid, "slug": slug, "name": slug.upper(), "owner_id": owner_id})

    # Sorted by name, as the repository returns them: the shared ones come first.
    for i in range(6):
        add(40 + i, f"code{i}", None, "Договор поставки и налог на щит управления насосом.")
    add(60, "stalker", ALICE, "Паспорт: щит управления насосом, прямой пуск.")
    add(61, "foreign", BOB, "Чужой щит управления насосом.")

    async def get_all(enabled_only=False, workspace_id=None):
        return collections

    monkeypatch.setattr(svc, "get_all", get_all)
    monkeypatch.setattr(router, "_get_wiki_rag", lambda: rag)

    async def run(query: str, top_k: int = 5, uid: int = ALICE):
        user = User(id=uid, username="u", role="user", permissions={"wiki": "edit"})
        request = router.WikiSearchRequest(query=query, top_k=top_k)
        return (await router.wiki_rag_search(request, user))["results"]

    return SimpleNamespace(run=run, rag=rag, add=add)


async def test_own_first_and_shared_keep_a_share(search):
    hits = await search.run("щит управления насосом")
    assert [h["collection_id"] == 60 for h in hits] == [True, True, True, False, False]
    assert hits[0]["collection_name"] == "STALKER"
    assert not any("_score_norm" in h or "group" in h for h in hits)


async def test_own_collections_take_turns(search):
    search.add(62, "stock", ALICE, "Наличие: щит управления насосом, щит управления насосом.")
    hits = await search.run("щит управления насосом")
    assert {h["collection_id"] for h in hits[:3]} == {60, 62}


async def test_foreign_private_never_returned(search):
    assert all(h["collection_id"] != 61 for h in await search.run("чужой щит насосом", 20))


async def test_empty_side_gives_its_slots_away(search):
    only_shared = await search.run("договор налог")
    assert len(only_shared) == 5 and all(h["collection_id"] < 60 for h in only_shared)
    only_own = await search.run("паспорт пуск", 4)
    assert len(only_own) == 4 and all(h["collection_id"] == 60 for h in only_own)


async def test_user_without_own_collections_gets_shared(search):
    hits = await search.run("щит управления насосом", uid=77)
    assert len(hits) == 5 and all(h["collection_id"] < 60 for h in hits)


async def test_single_result_is_own(search):
    assert [h["collection_id"] for h in await search.run("щит насосом", 1)] == [60]


async def test_vector_hits_are_attributed_by_slug(search):
    class Client:
        async def search(self, text, group, limit, min_similarity):
            if group != "stalker":
                return []
            return [{"text": "Схема пуска", "doc_id": "d1", "similarity": 0.9}]

    search.rag.set_vector_search_client(Client())
    hits = await search.run("электродвигатель")
    assert [(h["engine"], h["collection_id"]) for h in hits] == [("vector_search", 60)]
