"""Site knowledge feeds — CRUD + manual sync (`/admin/site-feeds`).

A feed mirrors a site's JSON knowledge export into a collection
(modules/knowledge/site_feed_service.py). The bearer token is write-only:
responses carry `has_token`, never the value.
"""

import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select

from auth_manager import User, require_permission, workspace_context
from db.database import AsyncSessionLocal
from db.retry import retry_on_busy
from modules.knowledge.access import scope_for
from modules.knowledge.models import KnowledgeSiteFeed
from modules.knowledge.service import knowledge_collection_service
from modules.monitoring.service import audit_service


logger = logging.getLogger(__name__)

router = APIRouter(prefix="/admin/site-feeds", tags=["site-feeds"])


class SiteFeedCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    url: str = Field(min_length=8, max_length=500)
    token: Optional[str] = Field(default=None, max_length=500)
    collection_id: int
    enabled: bool = True


class SiteFeedUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=200)
    url: Optional[str] = Field(default=None, min_length=8, max_length=500)
    token: Optional[str] = Field(default=None, max_length=500)  # "" clears it
    collection_id: Optional[int] = None
    enabled: Optional[bool] = None


def _check_url(url: str) -> None:
    if not url.lower().startswith("https://") and not url.lower().startswith("http://127."):
        raise HTTPException(status_code=400, detail="URL фида должен быть https://")


async def _check_collection(user: User, collection_id: int, ws_id: Optional[int]) -> None:
    """The feed writes into the collection, so the user must be able to change it."""
    collection = await knowledge_collection_service.get_by_id(collection_id, workspace_id=ws_id)
    scope = await scope_for(user)
    if not collection or not scope.sees(collection.get("owner_id")):
        raise HTTPException(status_code=404, detail="Коллекция не найдена")
    if not scope.can_modify(collection.get("owner_id")):
        raise HTTPException(status_code=403, detail="Нет прав менять эту коллекцию")


async def _get(feed_id: int, ws_id: Optional[int]) -> Optional[KnowledgeSiteFeed]:
    async with AsyncSessionLocal() as session:
        feed = await session.get(KnowledgeSiteFeed, feed_id)
    if feed is None or (ws_id is not None and feed.workspace_id != ws_id):
        return None
    return feed


async def _visible(user: User, feed: KnowledgeSiteFeed) -> bool:
    if not feed.collection_id:
        return True
    collection = await knowledge_collection_service.get_by_id(feed.collection_id)
    scope = await scope_for(user)
    return bool(collection) and scope.sees(collection.get("owner_id"))


@router.get("")
async def list_site_feeds(user: User = Depends(require_permission("wiki", "view"))):
    _, ws_id = workspace_context(user, "wiki")
    async with AsyncSessionLocal() as session:
        query = select(KnowledgeSiteFeed).order_by(KnowledgeSiteFeed.id)
        if ws_id is not None:
            query = query.where(KnowledgeSiteFeed.workspace_id == ws_id)
        feeds = list((await session.execute(query)).scalars())
    return {"feeds": [f.to_dict() for f in feeds if await _visible(user, f)]}


@router.post("")
async def create_site_feed(
    data: SiteFeedCreate, user: User = Depends(require_permission("wiki", "edit"))
):
    _, ws_id = workspace_context(user, "wiki")
    _check_url(data.url)
    await _check_collection(user, data.collection_id, ws_id)

    @retry_on_busy()
    async def _create() -> dict:
        async with AsyncSessionLocal() as session:
            exists = await session.execute(
                select(KnowledgeSiteFeed.id).where(KnowledgeSiteFeed.url == data.url)
            )
            if exists.first():
                raise HTTPException(status_code=409, detail="Фид с таким URL уже есть")
            feed = KnowledgeSiteFeed(
                name=data.name,
                url=data.url,
                token=data.token or None,
                collection_id=data.collection_id,
                enabled=data.enabled,
                workspace_id=ws_id or 1,
            )
            session.add(feed)
            await session.commit()
            await session.refresh(feed)
            return feed.to_dict()

    result = await _create()
    await audit_service.log(
        action="create",
        resource="site_feed",
        user_id=user.username,
        details={"feed_id": result["id"], "url": data.url},
    )
    return result


@router.patch("/{feed_id}")
async def update_site_feed(
    feed_id: int, data: SiteFeedUpdate, user: User = Depends(require_permission("wiki", "edit"))
):
    _, ws_id = workspace_context(user, "wiki")
    feed = await _get(feed_id, ws_id)
    if feed is None or not await _visible(user, feed):
        raise HTTPException(status_code=404, detail="Фид не найден")
    if feed.collection_id:
        await _check_collection(user, feed.collection_id, ws_id)
    payload = data.model_dump(exclude_unset=True)
    if "url" in payload and payload["url"] is not None:
        _check_url(payload["url"])
    if payload.get("collection_id") is not None:
        await _check_collection(user, payload["collection_id"], ws_id)

    @retry_on_busy()
    async def _update() -> dict:
        async with AsyncSessionLocal() as session:
            row = await session.get(KnowledgeSiteFeed, feed_id)
            for key, value in payload.items():
                if key == "token":
                    row.token = value or None
                elif value is not None:
                    setattr(row, key, value)
            # a different source or target means the next sync must not trust the hash
            if {"url", "token", "collection_id"} & payload.keys():
                row.content_hash = None
            await session.commit()
            await session.refresh(row)
            return row.to_dict()

    return await _update()


@router.delete("/{feed_id}")
async def delete_site_feed(feed_id: int, user: User = Depends(require_permission("wiki", "edit"))):
    """Remove the feed. Documents it wrote stay in the collection until deleted there."""
    _, ws_id = workspace_context(user, "wiki")
    feed = await _get(feed_id, ws_id)
    if feed is None or not await _visible(user, feed):
        raise HTTPException(status_code=404, detail="Фид не найден")
    if feed.collection_id:
        await _check_collection(user, feed.collection_id, ws_id)

    @retry_on_busy()
    async def _delete() -> None:
        async with AsyncSessionLocal() as session:
            row = await session.get(KnowledgeSiteFeed, feed_id)
            if row is not None:
                await session.delete(row)
                await session.commit()

    await _delete()
    await audit_service.log(
        action="delete", resource="site_feed", user_id=user.username, details={"feed_id": feed_id}
    )
    return {"status": "ok"}


@router.post("/{feed_id}/sync")
async def sync_site_feed_now(
    feed_id: int, user: User = Depends(require_permission("wiki", "edit"))
):
    """Sync now and return the result (a feed is one HTTP request, seconds)."""
    from modules.knowledge.site_feed_service import sync_site_feed

    _, ws_id = workspace_context(user, "wiki")
    feed = await _get(feed_id, ws_id)
    if feed is None or not await _visible(user, feed):
        raise HTTPException(status_code=404, detail="Фид не найден")
    return await sync_site_feed(feed_id)
