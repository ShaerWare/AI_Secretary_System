"""Site knowledge feeds: contract validation, rendering, full-mirror sync."""

import pytest

from db.models import Base, KnowledgeCollection, KnowledgeDocument, KnowledgeSiteFeed, Workspace
from modules.knowledge import site_feed_service as sf


def _doc(i, **kw):
    d = {
        "id": f"auction-{i}",
        "title": f"Аукцион №{i}",
        "url": f"https://bizzio.ru/auctions/{i}",
        "updated_at": "2026-12-20T12:00:00+03:00",
        "markdown": f"Статус: активен\n\nОрганизатор: ООО Ромашка {i}",
    }
    d.update(kw)
    return d


def _feed(docs):
    return {"version": 1, "source": "bizzio", "scope": "public", "documents": docs}


# ── contract ────────────────────────────────────────────────────


def test_parse_valid_feed():
    parsed = sf.parse_feed(_feed([_doc(1), _doc(2)]))
    assert [d.id for d in parsed.documents] == ["auction-1", "auction-2"]
    assert parsed.skipped == []


@pytest.mark.parametrize(
    "payload",
    [[], {"version": 2, "documents": []}, {"version": 1}, {"version": 1, "documents": {}}],
)
def test_parse_rejects_bad_envelope(payload):
    with pytest.raises(sf.FeedError):
        sf.parse_feed(payload)


def test_parse_skips_bad_documents_not_whole_feed():
    parsed = sf.parse_feed(
        _feed(
            [
                _doc(1),
                _doc(1),  # duplicate id
                _doc(3, id="../etc/passwd"),  # path traversal in id
                _doc(4, id="Upper"),
                _doc(5, markdown=""),
                _doc(6, title=""),
                _doc(7, markdown="x" * (sf.MAX_DOC_CHARS + 1)),
                "junk",
            ]
        )
    )
    assert [d.id for d in parsed.documents] == ["auction-1"]
    assert len(parsed.skipped) == 7


def test_parse_drops_non_http_url():
    parsed = sf.parse_feed(_feed([_doc(1, url="javascript:alert(1)")]))
    assert parsed.documents[0].url is None


def test_render_adds_title_and_source():
    doc = sf.parse_feed(_feed([_doc(1)])).documents[0]
    text = sf.render_document(doc)
    assert text.startswith("# Аукцион №1\n\n**Ссылка:** https://bizzio.ru/auctions/1")
    assert "Организатор: ООО Ромашка 1" in text


def test_render_keeps_own_heading():
    doc = sf.parse_feed(_feed([_doc(1, markdown="# Свой заголовок\n\nтекст")])).documents[0]
    text = sf.render_document(doc)
    assert text.count("# ") == 1
    assert text.startswith("# Свой заголовок\n\n**Ссылка:**")


def test_content_hash_is_order_independent():
    a = sf.parse_feed(_feed([_doc(1), _doc(2)])).documents
    b = sf.parse_feed(_feed([_doc(2), _doc(1)])).documents
    assert sf.content_hash(a) == sf.content_hash(b)
    c = sf.parse_feed(_feed([_doc(1), _doc(2, markdown="Статус: завершён")])).documents
    assert sf.content_hash(a) != sf.content_hash(c)


# ── sync against a real DB ──────────────────────────────────────


@pytest.fixture
async def env(test_engine, test_session_factory, monkeypatch, tmp_path):
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    base_dir = tmp_path / "wiki"
    async with test_session_factory() as s:
        s.add(Workspace(id=1, name="test", slug="test"))
        s.add(
            KnowledgeCollection(id=1, name="Bizzio", slug="bizzio-public", base_dir=str(base_dir))
        )
        s.add(KnowledgeSiteFeed(id=1, name="Bizzio", url="https://bizzio.ru/f", collection_id=1))
        await s.commit()

    monkeypatch.setattr(sf, "AsyncSessionLocal", test_session_factory)

    class _Collections:
        async def get_by_id(self, cid, workspace_id=None):
            return {"id": 1, "slug": "bizzio-public", "base_dir": str(base_dir)}

    from modules.knowledge import service as ks

    monkeypatch.setattr(ks, "knowledge_collection_service", _Collections())
    reindexed = []

    async def _reindex(cid, bd, slug):
        reindexed.append(cid)

    monkeypatch.setattr(sf, "_reindex", _reindex)
    state = {"payload": None}

    async def _fetch(url, token):
        if isinstance(state["payload"], Exception):
            raise state["payload"]
        return state["payload"]

    monkeypatch.setattr(sf, "fetch_feed", _fetch)
    return {
        "factory": test_session_factory,
        "dir": base_dir,
        "state": state,
        "reindexed": reindexed,
    }


async def _docs(factory):
    from sqlalchemy import select

    async with factory() as s:
        rows = (await s.execute(select(KnowledgeDocument))).scalars()
        return {r.filename: r for r in rows}


async def _feed_row(factory):
    async with factory() as s:
        return await s.get(KnowledgeSiteFeed, 1)


async def test_sync_creates_updates_and_removes(env):
    env["state"]["payload"] = _feed([_doc(1), _doc(2)])
    stats = await sf.sync_site_feed(1)
    assert (stats["created"], stats["updated"], stats["deleted"]) == (2, 0, 0)
    docs = await _docs(env["factory"])
    assert set(docs) == {"feed-1-auction-1.md", "feed-1-auction-2.md"}
    assert docs["feed-1-auction-1.md"].source_type == "site_feed"
    assert (env["dir"] / "feed-1-auction-1.md").exists()

    # auction 1 closed, auction 2 gone, auction 3 new
    env["state"]["payload"] = _feed([_doc(1, markdown="Статус: завершён"), _doc(3)])
    stats = await sf.sync_site_feed(1)
    assert (stats["created"], stats["updated"], stats["deleted"]) == (1, 1, 1)
    docs = await _docs(env["factory"])
    assert set(docs) == {"feed-1-auction-1.md", "feed-1-auction-3.md"}
    assert "завершён" in (env["dir"] / "feed-1-auction-1.md").read_text(encoding="utf-8")
    assert not (env["dir"] / "feed-1-auction-2.md").exists()
    row = await _feed_row(env["factory"])
    assert row.sync_status == "idle" and row.document_count == 2
    assert env["reindexed"] == [1, 1]


async def test_unchanged_feed_does_not_reindex(env):
    env["state"]["payload"] = _feed([_doc(1)])
    await sf.sync_site_feed(1)
    stats = await sf.sync_site_feed(1)
    assert (stats["created"], stats["updated"], stats["deleted"]) == (0, 0, 0)
    assert env["reindexed"] == [1]


async def test_lost_files_are_rewritten(env):
    """A server move lost wiki files while DB rows stayed — next sync restores them."""
    env["state"]["payload"] = _feed([_doc(1)])
    await sf.sync_site_feed(1)
    (env["dir"] / "feed-1-auction-1.md").unlink()
    stats = await sf.sync_site_feed(1)
    assert stats["updated"] == 1
    assert (env["dir"] / "feed-1-auction-1.md").exists()


async def test_empty_feed_never_wipes_collection(env):
    env["state"]["payload"] = _feed([_doc(1)])
    await sf.sync_site_feed(1)
    env["state"]["payload"] = _feed([])
    stats = await sf.sync_site_feed(1)
    assert "error" in stats
    assert set(await _docs(env["factory"])) == {"feed-1-auction-1.md"}
    row = await _feed_row(env["factory"])
    assert row.sync_status == "error" and "пуст" in row.last_error


async def test_fetch_error_keeps_documents(env):
    env["state"]["payload"] = _feed([_doc(1)])
    await sf.sync_site_feed(1)
    env["state"]["payload"] = sf.FeedError("HTTP 401: неверный или отсутствующий токен")
    stats = await sf.sync_site_feed(1)
    assert "401" in stats["error"]
    assert set(await _docs(env["factory"])) == {"feed-1-auction-1.md"}


async def test_token_never_serialized():
    feed = KnowledgeSiteFeed(id=1, name="x", url="https://x", token="secret-token")
    d = feed.to_dict()
    assert d["has_token"] is True
    assert "secret-token" not in str(d)
