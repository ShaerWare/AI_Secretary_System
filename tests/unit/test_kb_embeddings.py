"""Semantic search in knowledge collections, with a stand-in for the model."""

import numpy as np
import pytest

from app.services import wiki_rag_service as wrs
from app.services.vector_store import VectorStore
from app.services.wiki_rag_service import WikiRAGService
from modules.knowledge.tasks import build_wiki_embeddings


PAD = " Этот раздел достаточно длинный, чтобы попасть в индекс базы знаний."


class FakeEmbedder:
    """Two meanings: money (тариф/стоит) and everything else."""

    model_name, dimension = "fake", 3
    ready = False

    def __init__(self):
        self.embedded: list[str] = []
        self.broken = False

    def prepare(self):
        self.ready = True

    def _vector(self, text: str):
        if "тариф" in text.lower() or "стоит" in text:
            return [1.0, 0.0, 0.0]
        return [0.0, 1.0, 0.0] if "query" not in text else [0.0, 0.0, 1.0]

    def embed_texts(self, texts):
        self.embedded += texts
        return np.array([self._vector(t) for t in texts], np.float32)

    def embed_query(self, text):
        if self.broken:
            raise RuntimeError("boom")
        return np.array(self._vector(f"query {text}"), np.float32)


@pytest.fixture()
def rag(tmp_path):
    (tmp_path / "price.md").write_text(f"# Прайс\n\n## Тарифы\n\nПакет «Старт», месяц.{PAD}")
    (tmp_path / "about.md").write_text(f"# О нас\n\n## История\n\nОснованы давно.{PAD}")
    service = WikiRAGService(None)
    service.load_collection(1, ["price.md", "about.md"], tmp_path, slug="docs")
    service.set_embedder(FakeEmbedder(), tmp_path / "vectors.npz")
    return service


async def test_finds_by_meaning_once_vectors_are_built(rag):
    query = "сколько стоит"
    assert rag.search(query, collection_id=1) == []
    assert rag.retrieve_multi(query, [1]) == ""

    await build_wiki_embeddings(rag)
    hits = rag.search(query, collection_id=1)
    assert [(h["title"], h["engine"]) for h in hits] == [("Тарифы", "hybrid")]
    assert "Старт" in rag.retrieve(query, collection_id=1)
    assert "Старт" in rag.retrieve_multi(query, [1])
    assert (await rag.search_multi_async(query, [1]))[0]["collection_id"] == 1
    assert rag.stats["embedding_sections"] == 2


async def test_word_matches_survive_and_unrelated_question_finds_nothing(rag):
    await build_wiki_embeddings(rag)
    assert rag.search("история", collection_id=1)[0]["title"] == "История"
    assert rag.search("футбол", collection_id=1) == []


async def test_model_failure_leaves_word_search(rag):
    await build_wiki_embeddings(rag)
    rag._embedder.broken = True
    assert rag.search("история", collection_id=1)[0]["title"] == "История"


async def test_only_new_text_is_embedded(rag, tmp_path):
    await build_wiki_embeddings(rag)
    rag._embedder.embedded.clear()
    await build_wiki_embeddings(rag)
    assert rag._embedder.embedded == []

    (tmp_path / "new.md").write_text(f"# Новое\n\n## Доставка\n\nПо городу.{PAD}")
    rag.reload_collection(1, ["price.md", "about.md", "new.md"], tmp_path)
    # the same page in a second collection needs no vector of its own
    rag.load_collection(2, ["price.md"], tmp_path)
    await build_wiki_embeddings(rag)
    assert len(rag._embedder.embedded) == 1
    assert rag.search("сколько стоит", collection_id=2)


async def test_vectors_come_back_after_restart(rag, tmp_path):
    await build_wiki_embeddings(rag)
    again = WikiRAGService(None)
    again.load_collection(1, ["price.md", "about.md"], tmp_path)
    again.set_embedder(FakeEmbedder(), tmp_path / "vectors.npz")
    await build_wiki_embeddings(again)
    assert again._embedder.embedded == []
    assert again.search("сколько стоит", collection_id=1)


async def test_collection_over_the_limit_stays_on_words(rag, monkeypatch):
    monkeypatch.setattr(wrs, "EMBEDDINGS_MAX_SECTIONS", 1)
    await build_wiki_embeddings(rag)
    assert rag._embedder.embedded == []
    assert rag.search("история", collection_id=1)[0]["engine"] == "bm25"


async def test_unused_vectors_dropped_only_when_everything_is_loaded(rag):
    await build_wiki_embeddings(rag)
    rag.unload_collection(1)
    rag.save_embeddings()
    assert len(rag._vectors) == 2
    rag.collections_loaded = True
    rag.save_embeddings()
    assert len(rag._vectors) == 0


def test_store_ignores_other_model_and_broken_file(tmp_path):
    path = tmp_path / "v.npz"
    store = VectorStore(path, "a", 3)
    store.add(["k" * 32], np.ones((1, 3), np.float32))
    store.save()
    for model, expected in (("a", 1), ("b", 0)):
        other = VectorStore(path, model, 3)
        other.load()
        assert len(other) == expected
    path.write_bytes(b"junk")
    broken = VectorStore(path, "a", 3)
    broken.load()
    assert len(broken) == 0
