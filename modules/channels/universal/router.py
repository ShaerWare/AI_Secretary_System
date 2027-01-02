"""Universal instances API: the switch in the admin and the server's sync endpoints."""

import logging
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from auth_manager import User, require_permission, workspace_context
from modules.channels.universal.service import (
    TOKEN_HEADER,
    UniversalError,
    universal_service,
)
from modules.llm import failover
from modules.monitoring.service import audit_service
from modules.monitoring.site_visits import client_ip, site_visits_service


logger = logging.getLogger(__name__)

router = APIRouter(prefix="/admin/universal", tags=["universal"])

Kind = Literal["telegram", "widget", "email"]


class UniversalSwitch(BaseModel):
    enabled: bool


class RemoteInstance(BaseModel):
    payload: dict[str, Any]
    state: dict[str, Any] = {}
    files: int = 0
    restart: bool = False


class RemoteRelease(BaseModel):
    delete: bool = False


def http_error(e: UniversalError) -> HTTPException:
    return HTTPException(status_code=e.status_code, detail=str(e))


async def _get_instance(kind: str, instance_id: str, user: User) -> dict:
    from modules.channels.email.service import email_instance_service
    from modules.channels.telegram.service import bot_instance_service
    from modules.channels.widget.service import widget_instance_service

    service = {
        "telegram": bot_instance_service,
        "widget": widget_instance_service,
        "email": email_instance_service,
    }[kind]
    owner_id, ws_id = workspace_context(user, "channels")
    inst = await service.get_instance(instance_id, owner_id=owner_id, workspace_id=ws_id)
    if not inst:
        raise HTTPException(status_code=404, detail="Экземпляр не найден")
    return inst


@router.get("")
async def universal_status(user: User = Depends(require_permission("channels", "view"))):
    """Is there a pair of machines at all, i.e. should the switch be shown."""
    return {"role": failover.role()}


@router.put("/{kind}/{instance_id}")
async def switch_universal(
    kind: Kind,
    instance_id: str,
    request: UniversalSwitch,
    user: User = Depends(require_permission("channels", "manage")),
):
    await _get_instance(kind, instance_id, user)
    try:
        if request.enabled:
            await universal_service.enable(kind, instance_id)
        else:
            await universal_service.disable(kind, instance_id)
    except UniversalError as e:
        raise http_error(e) from e
    await audit_service.log(
        action="update",
        resource=f"{kind}_instance",
        resource_id=instance_id,
        user_id=user.username,
        details={"universal": request.enabled},
    )
    inst = await _get_instance(kind, instance_id, user)
    await universal_service.annotate(kind, [inst])
    return {"universal": inst["universal"]}


# ─── Server side: only for the paired workstation ──────────────


def _require_token(request: Request) -> None:
    if failover.role() != "server":
        raise HTTPException(status_code=404, detail="Not Found")
    if not failover.token_ok(request.headers.get(TOKEN_HEADER)):
        raise HTTPException(status_code=403, detail="Forbidden")


@router.get("/remote", dependencies=[Depends(_require_token)])
async def remote_list(request: Request):
    # The workstation polls this every 20 s: its address is ours, not a site visitor's
    try:
        await site_visits_service.mark_own(client_ip(request))
    except Exception:
        logger.warning("Own address not marked", exc_info=True)
    return {"instances": await universal_service.server_list()}


@router.put("/remote/{kind}/{instance_id}", dependencies=[Depends(_require_token)])
async def remote_accept(kind: Kind, instance_id: str, request: RemoteInstance):
    try:
        return await universal_service.server_accept(kind, instance_id, request.model_dump())
    except UniversalError as e:
        raise http_error(e) from e


@router.post("/remote/{kind}/{instance_id}/release", dependencies=[Depends(_require_token)])
async def remote_release(kind: Kind, instance_id: str, request: RemoteRelease):
    return await universal_service.server_release(kind, instance_id, request.delete)
