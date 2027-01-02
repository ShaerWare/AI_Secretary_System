"""Uploaded price lists: storage and the scope of a dialogue's product search.

A catalog is a knowledge collection (what a channel is attached to) plus rows in
``product_offers`` under its own source. ``offer_sources`` turns the collections
of a dialogue into the sources its search may read, so two companies or two
price lists on one install never mix.

``_by_collection`` mirrors the table in memory: the chat asks «is this a sales
dialogue?» on every message and from sync code.
"""

import logging
from datetime import datetime
from typing import Any, Iterable, Optional

from sqlalchemy import delete, func, select

from db.database import AsyncSessionLocal
from db.retry import retry_on_busy
from modules.procurement.models import (
    SOURCE_EKF,
    SOURCE_FEED,
    SOURCE_SITE,
    SOURCE_SUPPLIER,
    UPLOAD_PREFIX,
    ProductCatalog,
    ProductOffer,
)


logger = logging.getLogger(__name__)

BUILTIN_SOURCES = [SOURCE_SITE, SOURCE_FEED, SOURCE_EKF, SOURCE_SUPPLIER]

# ``created_by`` of the catalogs visitors make on the website (price_demo.py).
DEMO_AUTHOR = "price-demo"

_by_collection: dict[int, str] = {}
_demo_collections: set[int] = set()


class CatalogError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


def source_of(catalog_id: int) -> str:
    return f"{UPLOAD_PREFIX}{catalog_id}"


def is_catalog_collection(collection_id: int) -> bool:
    return collection_id in _by_collection


def uploaded_sources(collection_ids: Optional[Iterable[int]]) -> list[str]:
    return [_by_collection[c] for c in collection_ids or [] if c in _by_collection]


def offer_sources(collection_ids: Optional[Iterable[int]]) -> Optional[list[str]]:
    """Sources for ``offer_service.search``; None — the built-in catalog only."""
    from modules.chat.facade import _PROCUREMENT_CATALOG_COLLECTIONS

    ids = list(collection_ids or [])
    uploads = uploaded_sources(ids)
    if not uploads:
        return None
    builtin = _PROCUREMENT_CATALOG_COLLECTIONS.intersection(ids)
    return uploads + (BUILTIN_SOURCES if builtin else [])


async def sources_for_dialogue(chat: Optional[dict]) -> Optional[list[str]]:
    """Catalog of the channel a dialogue belongs to.

    No dialogue (a phone call, a КП typed by hand) or a channel without a
    catalog: the built-in catalog, and if this install has none — the uploaded
    one. With several uploaded it is unknown whose prices to quote: none.
    """
    if not _by_collection:
        return None
    if chat:
        from modules.chat.router import _resolve_rag_config

        widget = chat.get("source_id") or "default" if chat.get("source") == "widget" else None
        mode, ids = await _resolve_rag_config(chat, widget_instance_id=widget)
        if mode != "all":
            sources = offer_sources(ids)
            if sources:
                return sources
    # A price list some visitor tried on the website is not what this company sells.
    own = [s for c, s in _by_collection.items() if c not in _demo_collections]
    if len(own) != 1:
        return None
    async with AsyncSessionLocal() as session:
        builtin = await session.scalar(
            select(ProductOffer.id).where(ProductOffer.source.in_(BUILTIN_SOURCES)).limit(1)
        )
    return None if builtin else own


class CatalogService:
    async def load(self) -> int:
        """Fill the in-memory map. Called at startup and after every change."""
        async with AsyncSessionLocal() as session:
            rows = (
                await session.execute(
                    select(
                        ProductCatalog.collection_id, ProductCatalog.id, ProductCatalog.created_by
                    )
                )
            ).all()
        fresh = {c: source_of(i) for c, i, _author in rows}
        _demo_collections.clear()
        _demo_collections.update(c for c, _i, author in rows if author == DEMO_AUTHOR)
        _by_collection.clear()
        _by_collection.update(fresh)
        return len(fresh)

    async def get_all(self) -> list[dict[str, Any]]:
        async with AsyncSessionLocal() as session:
            rows = (
                await session.scalars(select(ProductCatalog).order_by(ProductCatalog.id.desc()))
            ).all()
        return [r.to_dict() for r in rows]

    async def get(self, catalog_id: int) -> Optional[dict[str, Any]]:
        async with AsyncSessionLocal() as session:
            row = await session.get(ProductCatalog, catalog_id)
            return row.to_dict() if row else None

    async def create(
        self,
        name: str,
        offers: list[dict],
        fields: dict[str, Any],
        owner_id: Optional[int],
        workspace_id: int,
        created_by: str,
    ) -> dict[str, Any]:
        from modules.knowledge.service import knowledge_collection_service

        title = f"Каталог: {name}"
        collections = await knowledge_collection_service.get_all()
        if any(c["name"].casefold() == title.casefold() for c in collections):
            raise CatalogError(f"Каталог «{name}» уже есть: обновите его или смените название", 409)
        collection = await knowledge_collection_service.create(
            name=title,
            slug=f"catalog-{datetime.utcnow():%Y%m%d%H%M%S%f}",
            description="Товары и цены из загруженного прайса. Подключите к каналу продаж.",
            workspace_id=workspace_id,
            owner_id=owner_id,
        )
        try:
            catalog_id = await self._insert(
                name=name,
                collection_id=collection["id"],
                workspace_id=workspace_id,
                created_by=created_by,
                **fields,
            )
            await self._write_offers(catalog_id, offers, workspace_id)
        except Exception:
            await self._drop(collection["id"])
            raise
        await self.load()
        return await self._require(catalog_id)

    async def replace(
        self, catalog_id: int, offers: list[dict], fields: dict[str, Any]
    ) -> dict[str, Any]:
        """New file for an existing catalog: positions missing from it disappear."""
        workspace_id = await self._workspace(catalog_id)
        await self._write_offers(catalog_id, offers, workspace_id)
        await self._update(catalog_id, fields)
        return await self._require(catalog_id)

    async def delete(self, catalog_id: int) -> None:
        catalog = await self._require(catalog_id)
        await self._drop(catalog["collection_id"])
        await self.load()

    # ─── Storage ──────────────────────────────────────────

    async def _require(self, catalog_id: int) -> dict[str, Any]:
        catalog = await self.get(catalog_id)
        if not catalog:
            raise CatalogError("Каталог не найден", 404)
        return catalog

    async def _workspace(self, catalog_id: int) -> int:
        async with AsyncSessionLocal() as session:
            row = await session.get(ProductCatalog, catalog_id)
            if not row:
                raise CatalogError("Каталог не найден", 404)
            return row.workspace_id

    async def _write_offers(self, catalog_id: int, offers: list[dict], workspace_id: int) -> None:
        from modules.procurement.service import offer_service

        if not offers:
            raise CatalogError("В файле не нашлось ни одной позиции: проверьте колонки", 422)
        source = source_of(catalog_id)
        await offer_service.replace_source_offers(source, offers, workspace_id=workspace_id)
        # The shared SQLite connection can lose a commit silently (known issue #13).
        async with AsyncSessionLocal() as session:
            stored = await session.scalar(
                select(func.count()).select_from(ProductOffer).where(ProductOffer.source == source)
            )
        if stored != len(offers):
            raise CatalogError("База занята, каталог сохранился не полностью. Повторите", 503)

    @retry_on_busy()
    async def _insert(self, **fields: Any) -> int:
        async with AsyncSessionLocal() as session:
            row = ProductCatalog(**fields)
            session.add(row)
            await session.commit()
            return row.id

    @retry_on_busy()
    async def _update(self, catalog_id: int, fields: dict[str, Any]) -> None:
        async with AsyncSessionLocal() as session:
            row = await session.get(ProductCatalog, catalog_id)
            if not row:
                raise CatalogError("Каталог не найден", 404)
            for key, value in fields.items():
                setattr(row, key, value)
            row.updated = datetime.utcnow()
            await session.commit()

    @retry_on_busy()
    async def _drop(self, collection_id: int) -> None:
        """Catalog, its offers and its collection in one transaction."""
        from modules.knowledge.models import KnowledgeCollection

        async with AsyncSessionLocal() as session:
            ids = (
                await session.scalars(
                    select(ProductCatalog.id).where(ProductCatalog.collection_id == collection_id)
                )
            ).all()
            if ids:
                await session.execute(
                    delete(ProductOffer).where(ProductOffer.source.in_([source_of(i) for i in ids]))
                )
                await session.execute(delete(ProductCatalog).where(ProductCatalog.id.in_(ids)))
            await session.execute(
                delete(KnowledgeCollection).where(KnowledgeCollection.id == collection_id)
            )
            await session.commit()


catalog_service = CatalogService()
