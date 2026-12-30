"""Shared vs private knowledge collections (modules/knowledge/access.py).

owner_id NULL = shared (every wiki user sees it, only managers change it);
owner_id set = private (owner + wiki managers). Covers the access helpers,
the wiki-rag collection endpoints and chat RAG resolution — the "all collections"
default used to search every tenant's private data.
"""

from typing import Optional
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException

from auth_manager import User
from modules.knowledge import access
from modules.knowledge.access import (
    BOT_SCOPE,
    FULL_SCOPE,
    SHARED_ONLY,
    CollectionScope,
    collection_ids_in,
    ensure_collections_visible,
    filter_visible_ids,
    scope_for,
)


ALICE, BOB = 5, 9

COLLECTIONS = [
    {"id": 1, "slug": "default", "owner_id": None, "enabled": True},
    {"id": 6, "slug": "woocommerce", "owner_id": ALICE, "enabled": True},
    {"id": 7, "slug": "bizzio", "owner_id": BOB, "enabled": True},
    {"id": 41, "slug": "ru-uk-rf", "owner_id": None, "enabled": True},
    {"id": 99, "slug": "off", "owner_id": None, "enabled": False},
]


def _user(uid: int, wiki: str = "edit", role: str = "user") -> User:
    return User(id=uid, username=f"u{uid}", role=role, permissions={"wiki": wiki, "chat": "edit"})


@pytest.fixture()
def collections(monkeypatch):
    from modules.knowledge.service import knowledge_collection_service as svc

    async def get_all(enabled_only: bool = False, workspace_id: Optional[int] = None):
        return [c for c in COLLECTIONS if c["enabled"] or not enabled_only]

    async def get_by_id(collection_id: int, workspace_id: Optional[int] = None):
        return next((dict(c) for c in COLLECTIONS if c["id"] == collection_id), None)

    monkeypatch.setattr(svc, "get_all", get_all)
    monkeypatch.setattr(svc, "get_by_id", get_by_id)
    monkeypatch.setattr(svc, "create", AsyncMock(side_effect=lambda **kw: kw))
    monkeypatch.setattr(svc, "update", AsyncMock(return_value={"id": 6}))
    monkeypatch.setattr(svc, "get_by_slug", AsyncMock(return_value=None))
    from modules.monitoring.service import audit_service

    monkeypatch.setattr(audit_service, "log", AsyncMock())
    return svc


# ---- scope semantics ----


def test_scope_sees_shared_and_own_only():
    s = CollectionScope(user_id=ALICE)
    assert s.sees(None) and s.sees(ALICE) and not s.sees(BOB)
    assert s.can_modify(ALICE) and not s.can_modify(None) and not s.can_modify(BOB)
    assert FULL_SCOPE.sees(BOB) and FULL_SCOPE.can_modify(None)
    assert SHARED_ONLY.sees(None) and not SHARED_ONLY.sees(ALICE)


async def test_scope_for_roles():
    assert await scope_for(None) == SHARED_ONLY
    assert await scope_for(_user(1, wiki="manage")) == FULL_SCOPE
    assert await scope_for(_user(ALICE, wiki="edit")) == CollectionScope(user_id=ALICE)
    # internal bot user: admin role, no "wiki" permission entry → everything but our own code
    bot = User(id=0, username="bot", role="admin", permissions={"chat": "manage"})
    assert await scope_for(bot) == BOT_SCOPE


async def test_filter_visible_ids_keeps_order_drops_foreign_and_unknown(collections):
    ids = await filter_visible_ids([7, 41, 6, 1234, 1], CollectionScope(user_id=ALICE))
    assert ids == [41, 6, 1]


def test_collection_ids_in_reads_both_fields():
    assert collection_ids_in(
        {"knowledge_collection_ids": [1, 2], "knowledge_collection_id": 3}
    ) == [
        1,
        2,
        3,
    ]
    assert collection_ids_in({"name": "x"}) == []


async def test_ensure_visible_rejects_foreign_private(collections):
    await ensure_collections_visible(_user(ALICE), [1, 6])  # shared + own
    with pytest.raises(HTTPException) as e:
        await ensure_collections_visible(_user(ALICE), [1, 7])
    assert e.value.status_code == 404
    await ensure_collections_visible(_user(1, wiki="manage"), [7])  # admin: anything


# ---- wiki-rag collection endpoints ----


async def test_list_collections_hides_foreign_private(collections):
    from modules.knowledge.router_wiki_rag import list_collections

    got = await list_collections(user=_user(ALICE))
    assert [c["id"] for c in got["collections"]] == [1, 6, 41, 99]
    got = await list_collections(user=_user(1, wiki="manage"))
    assert len(got["collections"]) == len(COLLECTIONS)


async def test_get_foreign_private_is_404(collections):
    from modules.knowledge.router_wiki_rag import get_collection

    with pytest.raises(HTTPException) as e:
        await get_collection(7, user=_user(ALICE))
    assert e.value.status_code == 404


async def test_non_manager_cannot_change_shared_or_owner(collections):
    from modules.knowledge.router_wiki_rag import CollectionUpdateRequest, update_collection

    with pytest.raises(HTTPException) as e:
        await update_collection(1, CollectionUpdateRequest(name="x"), user=_user(ALICE))
    assert e.value.status_code == 403

    await update_collection(6, CollectionUpdateRequest(name="mine"), user=_user(ALICE))
    collections.update.assert_awaited_once()
    assert "owner_id" not in collections.update.await_args.kwargs

    with pytest.raises(HTTPException) as e:
        await update_collection(6, CollectionUpdateRequest(owner_id=None), user=_user(ALICE))
    assert e.value.status_code == 403


async def test_manager_can_make_collection_shared(collections):
    from modules.knowledge.router_wiki_rag import CollectionUpdateRequest, update_collection

    await update_collection(6, CollectionUpdateRequest(owner_id=None), user=_user(1, "manage"))
    assert collections.update.await_args.kwargs["owner_id"] is None


async def test_create_owner_forced_for_non_manager(collections):
    from modules.knowledge.router_wiki_rag import CollectionCreateRequest, create_collection

    await create_collection(CollectionCreateRequest(name="Mine", owner_id=None), user=_user(ALICE))
    assert collections.create.await_args.kwargs["owner_id"] == ALICE

    await create_collection(CollectionCreateRequest(name="Codes"), user=_user(1, "manage"))
    assert collections.create.await_args.kwargs["owner_id"] is None


# ---- chat RAG resolution ----


@pytest.fixture()
def no_instances(monkeypatch):
    from modules.chat import router as chat_router

    for svc in (
        chat_router.widget_instance_service,
        chat_router.mobile_app_instance_service,
        chat_router.bot_instance_service,
        chat_router.whatsapp_instance_service,
    ):
        monkeypatch.setattr(svc, "get_instance", AsyncMock(return_value=None))
    return chat_router


async def test_default_all_is_limited_to_users_collections(collections, no_instances):
    mode, ids = await no_instances._resolve_rag_config({}, user=_user(ALICE))
    assert mode == "all" and sorted(ids) == [1, 6, 41]  # not Bob's bizzio, not disabled


async def test_explicit_selection_filtered_for_user(collections, no_instances):
    session = {"rag_mode": "selected", "knowledge_collection_ids": [7, 6, 41]}
    assert await no_instances._resolve_rag_config(session, user=_user(ALICE)) == (
        "selected",
        [6, 41],
    )
    # admin / internal bot user: untouched
    bot = User(id=0, username="bot", role="admin", permissions={})
    assert await no_instances._resolve_rag_config(session, user=bot) == ("selected", [7, 6, 41])


async def test_public_widget_keeps_admin_selection_but_all_is_shared_plus_owner(
    collections, no_instances
):
    widget = {"rag_mode": "selected", "knowledge_collection_ids": [7], "owner_id": None}
    no_instances.widget_instance_service.get_instance = AsyncMock(return_value=widget)
    assert await no_instances._resolve_rag_config({}, widget_instance_id="bizzio") == (
        "selected",
        [7],
    )

    widget = {"rag_mode": "all", "owner_id": ALICE}
    no_instances.widget_instance_service.get_instance = AsyncMock(return_value=widget)
    mode, ids = await no_instances._resolve_rag_config({}, widget_instance_id="stalker")
    assert mode == "all" and sorted(ids) == [1, 6, 41]


def test_access_module_has_no_import_time_db_dependency():
    # access.py is imported by channel routers; keep it light (lazy service imports).
    assert "knowledge_collection_service" not in vars(access)


# ---- agents: an owner hands private collections to other accounts by assigning an agent ----


@pytest.fixture()
def alice_agent(no_instances, monkeypatch):
    """Mobile assistant 'engineer' configured (by an admin) with Alice's private collection 6."""
    from modules.admin.service import resource_share_service

    agent = {"id": "engineer", "rag_mode": "selected", "knowledge_collection_ids": [6]}
    no_instances.mobile_app_instance_service.get_instance = AsyncMock(return_value=agent)
    assigned: set[int] = set()

    async def get_user_permission(resource_type, resource_id, user_id):
        ok = resource_type == "mobile_app_instance" and resource_id == "engineer"
        return "view" if ok and user_id in assigned else None

    monkeypatch.setattr(resource_share_service, "get_user_permission", get_user_permission)
    return assigned


async def test_assigned_agent_gives_owners_collections(collections, no_instances, alice_agent):
    alice_agent.add(BOB)  # Bob is another account of the same company
    # the private session a mobile assistant creates carries a copy of the agent's ids
    session = {
        "source": "mobile",
        "source_id": "engineer",
        "owner_id": BOB,
        "rag_mode": "selected",
        "knowledge_collection_ids": [6],
    }
    assert await no_instances._resolve_rag_config(session, user=_user(BOB)) == ("selected", [6])
    assert await no_instances._resolve_rag_config(
        {}, mobile_instance_id="engineer", user=_user(BOB)
    ) == ("selected", [6])


async def test_unassigned_agent_gives_nothing_private(collections, no_instances, alice_agent):
    session = {
        "source": "mobile",
        "source_id": "engineer",
        "rag_mode": "selected",
        "knowledge_collection_ids": [6, 41],
    }
    assert await no_instances._resolve_rag_config(session, user=_user(BOB)) == ("selected", [41])
    assert await no_instances._resolve_rag_config(
        {}, mobile_instance_id="engineer", user=_user(BOB)
    ) == ("selected", [])


async def test_agent_trust_does_not_extend_to_hand_picked_ids(
    collections, no_instances, alice_agent
):
    carol = 77
    alice_agent.add(carol)
    # Carol may use Alice's agent (collection 6), but Bob's private 7 isn't part of it
    session = {
        "source": "mobile",
        "source_id": "engineer",
        "rag_mode": "selected",
        "knowledge_collection_ids": [6, 7, 41],
    }
    assert await no_instances._resolve_rag_config(session, user=_user(carol)) == (
        "selected",
        [6, 41],
    )
