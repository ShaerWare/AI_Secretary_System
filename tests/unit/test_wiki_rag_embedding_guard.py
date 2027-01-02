"""Which semantic search init_wiki_rag wires up.

The in-process model never depends on the active LLM: claude_bridge and the local Qwen have no
/v1/embeddings, and taking the address from them gave a 404 at every start (prod, 2026-12).
With VECTOR_SEARCH_URL the microservice owns embeddings and nothing runs in the process (#681).
"""

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from app.services.embedding_provider import E5EmbeddingProvider
from modules.core.tasks import TaskRegistry
from modules.knowledge import startup as knowledge_startup


def _make_container():
    container = SimpleNamespace()
    container.knowledge_service = None
    container.wiki_rag_service = None
    # Mimic the real server setup: claude_bridge-style provider config with
    # no /v1/embeddings endpoint. Included to prove the guard short-circuits
    # BEFORE the code tries to build a cloud provider against it.
    container.llm_service = SimpleNamespace(
        config={
            "provider_type": "claude_bridge",
            "api_key": "fake-key",
            "base_url": "http://localhost:9000/v1",
        }
    )
    return container


@pytest.fixture()
def fake_wiki_rag():
    """Patch WikiRAGService so we don't touch the filesystem."""
    rag = MagicMock(name="WikiRAGService")
    with patch("app.services.wiki_rag_service.WikiRAGService", return_value=rag) as cls:
        yield rag, cls


async def _init(monkeypatch, env: dict[str, str], installed: bool = True) -> set[str]:
    for name in ("VECTOR_SEARCH_URL", "KB_EMBEDDINGS"):
        monkeypatch.delenv(name, raising=False)
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setattr(E5EmbeddingProvider, "installed", staticmethod(lambda: installed))
    registry = TaskRegistry()
    await knowledge_startup.init_wiki_rag(_make_container(), "cloud", registry)
    return {t.name for t in registry.list_tasks()}


async def test_local_model_whatever_the_llm_is(monkeypatch, fake_wiki_rag):
    rag, _ = fake_wiki_rag
    assert {"wiki-embeddings", "wiki-collection-indexes"} <= await _init(monkeypatch, {})
    assert isinstance(rag.set_embedder.call_args.args[0], E5EmbeddingProvider)


@pytest.mark.parametrize(
    ("env", "installed"),
    [
        ({"VECTOR_SEARCH_URL": "http://localhost:8003"}, True),
        ({"KB_EMBEDDINGS": "0"}, True),
        ({}, False),
    ],
)
async def test_no_inline_embeddings(monkeypatch, fake_wiki_rag, env, installed):
    rag, _ = fake_wiki_rag
    tasks = await _init(monkeypatch, env, installed)
    rag.set_embedder.assert_not_called()
    assert "wiki-embeddings" not in tasks
    assert "wiki-collection-indexes" in tasks
