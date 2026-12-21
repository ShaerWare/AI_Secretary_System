"""Site knowledge feeds: a site's JSON feed mirrored into a knowledge collection.

A site (Bizzio, StroyTorgi, …) publishes everything its assistant may know at one URL
behind a bearer token (contract v1, docs/arch/knowledge-rag.md): procedure cards,
company profiles, summary lists, a feature guide. Every sync takes the WHOLE feed —
new and changed documents are written, documents that left the feed are removed —
so the collection always equals the site's current state, including status changes.

Safety: a feed that comes back empty while the collection has documents is treated
as an error and changes nothing (a broken export must not wipe the assistant).
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from sqlalchemy import select

from db.database import AsyncSessionLocal
from db.retry import retry_on_busy


logger = logging.getLogger(__name__)

USER_AGENT = "AISecretary-SiteFeed/1.0 (+https://ai-sekretar24.ru)"
REQUEST_TIMEOUT = 60.0
MAX_FEED_BYTES = 20 * 1024 * 1024
MAX_DOC_CHARS = 200_000
MAX_DOCS = 20_000
SOURCE_TYPE = "site_feed"
DOC_ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,120}$")


class FeedError(Exception):
    """The feed can't be used as-is; nothing is changed."""


@dataclass(frozen=True)
class FeedDocument:
    id: str
    title: str
    markdown: str
    url: Optional[str] = None
    updated_at: Optional[str] = None


@dataclass
class ParsedFeed:
    documents: list[FeedDocument]
    generated_at: Optional[str] = None
    skipped: list[str] = field(default_factory=list)


def parse_feed(payload: Any) -> ParsedFeed:
    """Validate a decoded feed body (contract v1). Bad documents are skipped, not fatal."""
    if not isinstance(payload, dict):
        raise FeedError("тело фида — не JSON-объект")
    if payload.get("version") != 1:
        raise FeedError(f"неподдерживаемая версия фида: {payload.get('version')!r}")
    raw_docs = payload.get("documents")
    if not isinstance(raw_docs, list):
        raise FeedError("в фиде нет массива documents")
    if len(raw_docs) > MAX_DOCS:
        raise FeedError(f"слишком много документов: {len(raw_docs)} > {MAX_DOCS}")

    docs: list[FeedDocument] = []
    skipped: list[str] = []
    seen: set[str] = set()
    for i, raw in enumerate(raw_docs):
        if not isinstance(raw, dict):
            skipped.append(f"#{i}: не объект")
            continue
        doc_id = str(raw.get("id") or "")
        title = str(raw.get("title") or "").strip()
        markdown = raw.get("markdown")
        if not DOC_ID_RE.match(doc_id):
            skipped.append(f"#{i}: недопустимый id {doc_id[:40]!r}")
            continue
        if doc_id in seen:
            skipped.append(f"{doc_id}: повтор id")
            continue
        if not title or not isinstance(markdown, str) or not markdown.strip():
            skipped.append(f"{doc_id}: нет title или markdown")
            continue
        if len(markdown) > MAX_DOC_CHARS:
            skipped.append(f"{doc_id}: markdown длиннее {MAX_DOC_CHARS}")
            continue
        url = raw.get("url")
        updated_at = raw.get("updated_at")
        seen.add(doc_id)
        docs.append(
            FeedDocument(
                id=doc_id,
                title=title[:500],
                markdown=markdown,
                url=str(url) if isinstance(url, str) and url.startswith("http") else None,
                updated_at=str(updated_at) if updated_at else None,
            )
        )
    generated_at = payload.get("generated_at")
    return ParsedFeed(
        documents=docs,
        generated_at=str(generated_at)[:64] if generated_at else None,
        skipped=skipped,
    )


def filename_for(feed_id: int, doc_id: str) -> str:
    return f"feed-{feed_id}-{doc_id}.md"


def render_document(doc: FeedDocument) -> str:
    """Markdown written to disk: the site's text with a title and source line."""
    body = doc.markdown.strip()
    meta = []
    if doc.url:
        meta.append(f"**Ссылка:** {doc.url}")
    if doc.updated_at:
        meta.append(f"**Обновлено:** {doc.updated_at}")
    meta_block = "\n".join(meta)

    if body.startswith("# "):
        first, _, rest = body.partition("\n")
        parts = [first, meta_block, rest.strip()]
    else:
        parts = [f"# {doc.title}", meta_block, body]
    return "\n\n".join(p for p in parts if p) + "\n"


def section_count_of(text: str) -> int:
    return max(1, sum(1 for line in text.splitlines() if line.startswith("#")))


def content_hash(docs: list[FeedDocument]) -> str:
    h = hashlib.sha256()
    for d in sorted(docs, key=lambda d: d.id):
        h.update(render_document(d).encode("utf-8"))
        h.update(b"\x00" + d.id.encode() + b"\x00" + d.title.encode() + b"\x01")
    return h.hexdigest()


@dataclass
class SyncPlan:
    write: dict[str, str]  # filename → rendered text (new or changed)
    create: dict[str, FeedDocument]  # filename → doc without a DB row yet
    update: dict[str, tuple[int, FeedDocument]]  # filename → (row id, doc)
    delete: dict[str, int]  # filename → row id (left the feed)


def plan_sync(
    feed_id: int,
    docs: list[FeedDocument],
    existing: dict[str, dict],
    base_dir: Path,
) -> SyncPlan:
    """Compare the feed with the collection's rows of this feed and the files on disk."""
    plan = SyncPlan(write={}, create={}, update={}, delete={})
    wanted: set[str] = set()
    for doc in docs:
        name = filename_for(feed_id, doc.id)
        wanted.add(name)
        text = render_document(doc)
        path = base_dir / name
        try:
            on_disk = path.read_text(encoding="utf-8")
        except OSError:
            on_disk = None
        if on_disk != text:
            plan.write[name] = text
        row = existing.get(name)
        if row is None:
            plan.create[name] = doc
        elif name in plan.write or row.get("title") != doc.title:
            plan.update[name] = (row["id"], doc)
    for name, row in existing.items():
        if name not in wanted:
            plan.delete[name] = row["id"]
    return plan


def _write_atomic(path: Path, text: str) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


async def fetch_feed(url: str, token: Optional[str]) -> Any:
    """GET the feed (size-capped) and decode JSON off the event loop."""
    import httpx

    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    # trust_env=False: GeminiProvider sets a process-global HTTP_PROXY; the sites are
    # reachable directly and must not be routed through the LLM proxy.
    async with (
        httpx.AsyncClient(
            timeout=REQUEST_TIMEOUT, follow_redirects=True, trust_env=False
        ) as client,
        client.stream("GET", url, headers=headers) as resp,
    ):
        if resp.status_code in (401, 403):
            raise FeedError(f"HTTP {resp.status_code}: неверный или отсутствующий токен")
        if resp.status_code == 404:
            raise FeedError("HTTP 404: фид выключен на сайте (не задан токен) или неверный URL")
        if resp.status_code >= 400:
            raise FeedError(f"HTTP {resp.status_code}")
        chunks: list[bytes] = []
        size = 0
        async for chunk in resp.aiter_bytes():
            size += len(chunk)
            if size > MAX_FEED_BYTES:
                raise FeedError(f"фид больше {MAX_FEED_BYTES // (1024 * 1024)} МБ")
            chunks.append(chunk)
    body = b"".join(chunks)
    try:
        return await asyncio.to_thread(json.loads, body)
    except ValueError as e:
        raise FeedError(f"фид — не JSON: {e}") from e


async def _get_feed_row(feed_id: int):
    from modules.knowledge.models import KnowledgeSiteFeed

    async with AsyncSessionLocal() as session:
        return await session.get(KnowledgeSiteFeed, feed_id)


@retry_on_busy()
async def _set_status(feed_id: int, **fields: Any) -> None:
    from modules.knowledge.models import KnowledgeSiteFeed

    async with AsyncSessionLocal() as session:
        feed = await session.get(KnowledgeSiteFeed, feed_id)
        if feed is None:
            return
        for k, v in fields.items():
            setattr(feed, k, v)
        await session.commit()


async def _existing_rows(feed_id: int, collection_id: int) -> dict[str, dict]:
    from modules.knowledge.models import KnowledgeDocument

    prefix = f"feed-{feed_id}-"
    async with AsyncSessionLocal() as session:
        rows = (
            await session.execute(
                select(KnowledgeDocument).where(
                    KnowledgeDocument.collection_id == collection_id,
                    KnowledgeDocument.filename.like(f"{prefix}%"),
                )
            )
        ).scalars()
        return {r.filename: {"id": r.id, "title": r.title} for r in rows}


@retry_on_busy()
async def _apply_rows(plan: SyncPlan, collection_id: int, workspace_id: int) -> None:
    from modules.knowledge.models import KnowledgeDocument

    async with AsyncSessionLocal() as session:
        for name, doc in plan.create.items():
            text = plan.write.get(name) or render_document(doc)
            session.add(
                KnowledgeDocument(
                    filename=name,
                    title=doc.title,
                    source_type=SOURCE_TYPE,
                    file_size_bytes=len(text.encode("utf-8")),
                    section_count=section_count_of(text),
                    collection_id=collection_id,
                    workspace_id=workspace_id,
                )
            )
        for name, (row_id, doc) in plan.update.items():
            row = await session.get(KnowledgeDocument, row_id)
            if row is None:
                continue
            text = plan.write.get(name) or render_document(doc)
            row.title = doc.title
            row.file_size_bytes = len(text.encode("utf-8"))
            row.section_count = section_count_of(text)
        for row_id in plan.delete.values():
            row = await session.get(KnowledgeDocument, row_id)
            if row is not None:
                await session.delete(row)
        await session.commit()


async def _reindex(collection_id: int, base_dir: Path, slug: str) -> None:
    from app.dependencies import get_container
    from modules.knowledge.service import knowledge_doc_service

    container = get_container()
    wiki_rag = getattr(container, "wiki_rag_service", None)
    if not wiki_rag:
        return
    docs = await knowledge_doc_service.get_by_collection(collection_id)
    filenames = [d["filename"] for d in docs]
    await asyncio.to_thread(wiki_rag.reload_collection, collection_id, filenames, base_dir, slug)

    vs_client = getattr(container, "vector_search_client", None)
    if vs_client:
        from modules.knowledge.tasks import sync_collection_to_vector_search

        # Upserts never remove sections: rebuild the group so a closed procedure
        # doesn't keep answering "active" from a stale chunk.
        await vs_client.delete_group(slug or str(collection_id))
        await sync_collection_to_vector_search(wiki_rag, vs_client, collection_id, slug)


async def sync_site_feed(feed_id: int) -> dict:
    """Sync one feed into its collection; returns stats."""
    from modules.knowledge.service import knowledge_collection_service

    stats: dict[str, Any] = {"feed_id": feed_id, "created": 0, "updated": 0, "deleted": 0}
    feed = await _get_feed_row(feed_id)
    if feed is None:
        stats["error"] = "feed_not_found"
        return stats
    if not feed.collection_id:
        stats["error"] = "no_collection"
        return stats
    collection = await knowledge_collection_service.get_by_id(feed.collection_id)
    if not collection:
        await _set_status(feed_id, sync_status="error", last_error="коллекция не найдена")
        stats["error"] = "collection_missing"
        return stats

    await _set_status(feed_id, sync_status="syncing", last_error=None)
    try:
        parsed = parse_feed(await fetch_feed(feed.url, feed.token))
        base_dir = Path(collection.get("base_dir") or "wiki-pages")
        existing = await _existing_rows(feed_id, feed.collection_id)
        if not parsed.documents and existing:
            raise FeedError("фид пуст, а в коллекции есть документы — ничего не удаляю")

        new_hash = content_hash(parsed.documents)
        plan = await asyncio.to_thread(plan_sync, feed_id, parsed.documents, existing, base_dir)
        changed = bool(plan.write or plan.create or plan.update or plan.delete)
        if changed:
            await asyncio.to_thread(base_dir.mkdir, parents=True, exist_ok=True)
            for name, text in plan.write.items():
                await asyncio.to_thread(_write_atomic, base_dir / name, text)
            await _apply_rows(plan, feed.collection_id, feed.workspace_id or 1)
            for name in plan.delete:
                try:
                    await asyncio.to_thread((base_dir / name).unlink, missing_ok=True)
                except OSError as e:
                    logger.warning("site feed %s: can't remove %s: %s", feed_id, name, e)
            await _reindex(feed.collection_id, base_dir, collection.get("slug") or "")

        stats.update(
            created=len(plan.create),
            updated=len(plan.update),
            deleted=len(plan.delete),
            documents=len(parsed.documents),
            skipped=parsed.skipped[:20],
        )
        warn = f"пропущено документов: {len(parsed.skipped)}" if parsed.skipped else None
        await _set_status(
            feed_id,
            sync_status="idle",
            last_error=warn,
            last_synced=datetime.utcnow(),
            document_count=len(parsed.documents),
            content_hash=new_hash,
            generated_at=parsed.generated_at,
        )
    except FeedError as e:
        await _set_status(feed_id, sync_status="error", last_error=str(e)[:500])
        stats["error"] = str(e)
        logger.warning("site feed %s (%s): %s", feed_id, feed.name, e)
        return stats
    except Exception as e:
        await _set_status(feed_id, sync_status="error", last_error=f"{type(e).__name__}: {e}"[:500])
        stats["error"] = str(e)
        logger.exception("site feed %s (%s) failed", feed_id, feed.name)
        return stats

    logger.info(
        "site feed %s (%s): docs=%s +%d ~%d -%d",
        feed_id,
        feed.name,
        stats.get("documents"),
        stats["created"],
        stats["updated"],
        stats["deleted"],
    )
    return stats


async def sync_all_site_feeds() -> dict:
    """Periodic task body (`site-feed-sync`)."""
    from modules.knowledge.models import KnowledgeSiteFeed

    async with AsyncSessionLocal() as session:
        ids = (
            await session.execute(
                select(KnowledgeSiteFeed.id).where(KnowledgeSiteFeed.enabled.is_(True))
            )
        ).scalars()
        feed_ids = list(ids)
    errors = 0
    for fid in feed_ids:
        stats = await sync_site_feed(fid)
        errors += 1 if stats.get("error") else 0
    return {"feeds": len(feed_ids), "errors": errors}
