"""Email channel admin API: mailboxes, connection test, file library, letter log."""

import asyncio
import logging
from typing import List, Optional

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel

from auth_manager import User, require_permission, workspace_context
from modules.channels.email import files as email_files
from modules.channels.email import mailbox
from modules.channels.email.service import EmailChannelError, email_instance_service
from modules.channels.universal.router import http_error
from modules.channels.universal.service import UniversalError, universal_service
from modules.knowledge.access import collection_ids_in, ensure_collections_visible
from modules.monitoring.service import audit_service


logger = logging.getLogger(__name__)

router = APIRouter(prefix="/admin/email", tags=["email"])


class EmailInstanceRequest(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    enabled: Optional[bool] = None
    email_address: Optional[str] = None
    display_name: Optional[str] = None
    imap_host: Optional[str] = None
    imap_port: Optional[int] = None
    imap_ssl: Optional[bool] = None
    imap_username: Optional[str] = None
    imap_password: Optional[str] = None
    imap_folder: Optional[str] = None
    smtp_host: Optional[str] = None
    smtp_port: Optional[int] = None
    smtp_security: Optional[str] = None
    smtp_username: Optional[str] = None
    smtp_password: Optional[str] = None
    save_to_sent: Optional[bool] = None
    poll_interval: Optional[int] = None
    llm_backend: Optional[str] = None
    system_prompt: Optional[str] = None
    llm_params: Optional[dict] = None
    rag_mode: Optional[str] = None
    knowledge_collection_ids: Optional[List[int]] = None
    signature: Optional[str] = None
    allowed_senders: Optional[List[str]] = None
    blocked_senders: Optional[List[str]] = None
    max_replies_per_hour: Optional[int] = None


class TestConnectionRequest(EmailInstanceRequest):
    instance_id: Optional[str] = None


def _http(e: EmailChannelError) -> HTTPException:
    return HTTPException(status_code=e.status_code, detail=str(e))


async def _gate(instance_id: str, user: User, include_secrets: bool = False) -> dict:
    """Workspace-filtered lookup: someone else's mailbox is a 404."""
    owner_id, ws_id = workspace_context(user, "channels")
    inst = await email_instance_service.get_instance(
        instance_id, owner_id=owner_id, workspace_id=ws_id, include_secrets=include_secrets
    )
    if not inst:
        raise HTTPException(status_code=404, detail="Почтовый ящик не найден")
    return inst


# ─── Instances ─────────────────────────────────────────────────


@router.get("/instances")
async def list_email_instances(user: User = Depends(require_permission("channels", "view"))):
    owner_id, ws_id = workspace_context(user, "channels")
    instances = await email_instance_service.list_instances(owner_id=owner_id, workspace_id=ws_id)
    return {"instances": await universal_service.annotate("email", instances)}


@router.post("/instances")
async def create_email_instance(
    request: EmailInstanceRequest, user: User = Depends(require_permission("channels", "edit"))
):
    owner_id, ws_id = workspace_context(user, "channels")
    data = {k: v for k, v in request.model_dump().items() if v is not None}
    await ensure_collections_visible(user, collection_ids_in(data))
    data["owner_id"] = owner_id
    data["workspace_id"] = ws_id
    try:
        inst = await email_instance_service.create_instance(data)
    except EmailChannelError as e:
        raise _http(e)
    await audit_service.log(
        action="create",
        resource="email_instance",
        resource_id=inst["id"],
        user_id=user.username,
        details={"name": inst["name"]},
    )
    return {"instance": inst}


@router.get("/instances/{instance_id}")
async def get_email_instance(
    instance_id: str, user: User = Depends(require_permission("channels", "view"))
):
    return {"instance": await _gate(instance_id, user)}


@router.put("/instances/{instance_id}")
async def update_email_instance(
    instance_id: str,
    request: EmailInstanceRequest,
    user: User = Depends(require_permission("channels", "edit")),
):
    await _gate(instance_id, user)
    data = request.model_dump(exclude_unset=True)
    await ensure_collections_visible(user, collection_ids_in(data))
    try:
        inst = await email_instance_service.update_instance(instance_id, data)
    except EmailChannelError as e:
        raise _http(e)
    await universal_service.changed("email", instance_id)
    await audit_service.log(
        action="update",
        resource="email_instance",
        resource_id=instance_id,
        user_id=user.username,
        details={"fields": sorted(k for k in data if "password" not in k)},
    )
    return {"instance": inst}


@router.delete("/instances/{instance_id}")
async def delete_email_instance(
    instance_id: str, user: User = Depends(require_permission("channels", "edit"))
):
    await _gate(instance_id, user)
    try:
        await universal_service.before_delete("email", instance_id)
    except UniversalError as e:
        raise http_error(e) from e
    await email_instance_service.delete_instance(instance_id)
    await asyncio.to_thread(email_files.delete_all, instance_id)
    await audit_service.log(
        action="delete", resource="email_instance", resource_id=instance_id, user_id=user.username
    )
    return {"status": "ok"}


# ─── Connection test and manual poll ───────────────────────────


@router.post("/test")
async def test_email_connection(
    request: TestConnectionRequest, user: User = Depends(require_permission("channels", "edit"))
):
    """Check IMAP and SMTP with the form's values; empty passwords fall back to the saved ones."""
    cfg: dict = {}
    if request.instance_id:
        cfg = await _gate(request.instance_id, user, include_secrets=True)
    for key, value in request.model_dump(exclude={"instance_id"}).items():
        if value is None or (key.endswith("password") and not value):
            continue
        cfg[key] = value
    return await asyncio.to_thread(mailbox.test_connection, cfg)


@router.post("/instances/{instance_id}/poll")
async def poll_email_now(
    instance_id: str, user: User = Depends(require_permission("channels", "edit"))
):
    """Check the mailbox now instead of waiting for the next poll."""
    inst = await _gate(instance_id, user)
    if not inst.get("enabled"):
        raise HTTPException(status_code=400, detail="Ящик выключен")
    from modules.channels.email.channel import poll_instance

    return await poll_instance(instance_id)


# ─── Letter log ────────────────────────────────────────────────


@router.get("/instances/{instance_id}/messages")
async def list_email_messages(
    instance_id: str,
    limit: int = 100,
    address: Optional[str] = None,
    user: User = Depends(require_permission("channels", "view")),
):
    await _gate(instance_id, user)
    return {"messages": await email_instance_service.list_messages(instance_id, limit, address)}


# ─── File library ──────────────────────────────────────────────


@router.get("/instances/{instance_id}/files")
async def list_email_files(
    instance_id: str, user: User = Depends(require_permission("channels", "view"))
):
    await _gate(instance_id, user)
    return {"files": await asyncio.to_thread(email_files.list_files, instance_id)}


@router.post("/instances/{instance_id}/files")
async def upload_email_file(
    instance_id: str,
    file: UploadFile = File(...),
    user: User = Depends(require_permission("channels", "edit")),
):
    await _gate(instance_id, user)
    data = await file.read()
    try:
        saved = await asyncio.to_thread(
            email_files.save_file, instance_id, file.filename or "file", data
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"file": saved}


@router.delete("/instances/{instance_id}/files/{name}")
async def delete_email_file(
    instance_id: str, name: str, user: User = Depends(require_permission("channels", "edit"))
):
    await _gate(instance_id, user)
    if not await asyncio.to_thread(email_files.delete_file, instance_id, name):
        raise HTTPException(status_code=404, detail="Файл не найден")
    return {"status": "ok"}
