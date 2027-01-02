"""Who may see and change which knowledge collection.

A collection with ``owner_id IS NULL`` is **shared** (legal/accounting codes,
product docs): every wiki user sees it, only wiki managers change it.
A collection with ``owner_id`` set is **private**: only its owner and wiki
managers see it; the owner and managers may change it.

Wiki managers (``wiki:manage`` — admins) and the internal bot user see everything,
so channel configs written by admins keep working unchanged.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Iterable, Optional

from fastapi import HTTPException


if TYPE_CHECKING:
    from auth_manager import User


@dataclass(frozen=True)
class CollectionScope:
    """Visibility of collections for one requester."""

    all: bool = False
    user_id: Optional[int] = None
    # Internal bot process: it answers clients, so «all» must not reach our source code.
    bot: bool = False

    def sees(self, owner_id: Optional[int]) -> bool:
        return self.all or owner_id is None or owner_id == self.user_id

    def can_modify(self, owner_id: Optional[int]) -> bool:
        return self.all or (owner_id is not None and owner_id == self.user_id)


FULL_SCOPE = CollectionScope(all=True)
BOT_SCOPE = CollectionScope(all=True, bot=True)
SHARED_ONLY = CollectionScope()

# The project's own code and server docs (project_kb_service.SLUG).
PROJECT_KB_SLUG = "dev-architecture"


async def scope_for(user: Optional["User"]) -> CollectionScope:
    """Scope of a request's user. ``None`` (anonymous) sees shared collections only."""
    if user is None:
        return SHARED_ONLY
    # Internal bot processes authenticate as user_id=0/admin; their permission set
    # has no "wiki" entry, but they act on configs an admin wrote.
    if user.id == 0 and user.role == "admin":
        return BOT_SCOPE
    from auth_manager import get_user_permissions, level_gte

    perms = user.permissions or await get_user_permissions(user)
    if level_gte(perms.get("wiki", ""), "manage"):
        return FULL_SCOPE
    return CollectionScope(user_id=user.id)


def owner_scope(owner_id: Optional[int]) -> CollectionScope:
    """Scope of a channel/session owner when there is no logged-in requester.

    Shared collections plus the owner's own private ones. No manager expansion:
    a public widget never searches every tenant's data, even if an admin owns it.
    """
    return CollectionScope(user_id=owner_id)


async def visible_collections(scope: CollectionScope, enabled_only: bool = True) -> list[dict]:
    from modules.knowledge.service import knowledge_collection_service

    collections = await knowledge_collection_service.get_all(enabled_only=enabled_only)
    return [
        c
        for c in collections
        if scope.sees(c.get("owner_id")) and not (scope.bot and c.get("slug") == PROJECT_KB_SLUG)
    ]


async def visible_collection_ids(scope: CollectionScope, enabled_only: bool = True) -> list[int]:
    return [c["id"] for c in await visible_collections(scope, enabled_only=enabled_only)]


async def filter_visible_ids(ids: Iterable[int], scope: CollectionScope) -> list[int]:
    """Keep only ids of existing collections visible in ``scope`` (order preserved)."""
    ids = list(ids)
    if not ids:
        return []
    from modules.knowledge.service import knowledge_collection_service

    owners = {
        c["id"]: c.get("owner_id")
        for c in await knowledge_collection_service.get_all(enabled_only=False)
    }
    return [i for i in ids if i in owners and scope.sees(owners[i])]


async def ensure_collections_visible(user: Optional["User"], ids: Optional[Iterable[int]]) -> None:
    """Reject a config that points at a collection the saving user can't see.

    404 rather than 403, so a private collection's existence isn't revealed.
    """
    if not ids:
        return
    ids = [int(i) for i in ids if i is not None]
    scope = await scope_for(user)
    if scope.all:
        return
    allowed = set(await filter_visible_ids(ids, scope))
    missing = [i for i in ids if i not in allowed]
    if missing:
        raise HTTPException(status_code=404, detail=f"Коллекция не найдена: {missing[0]}")


def collection_ids_in(cfg: dict) -> list[int]:
    """Collection ids a channel config/request refers to (multi or legacy single field)."""
    ids = list(cfg.get("knowledge_collection_ids") or [])
    single = cfg.get("knowledge_collection_id")
    if single is not None:
        ids.append(single)
    return [int(i) for i in ids if i is not None]
