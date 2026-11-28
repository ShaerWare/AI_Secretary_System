"""Workroom API (`/admin/workroom/*`).

``/bot/{bot_id}/…`` is called only by Telegram bot processes (internal
sessions): the Telegram user id in the body is the bot's word, so a panel user
must not be able to act as a staff member by typing someone's id. The settings
endpoints are for people with the ``channels`` permission.
"""

from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from auth_manager import User, require_permission
from modules.monitoring.service import audit_service
from modules.workroom.service import WorkroomError, workroom_service


INTERNAL_BOT_USERS = ("__internal_bot__",)

router = APIRouter(prefix="/admin/workroom", tags=["workroom"])


class BotCall(BaseModel):
    tg_user_id: int
    user_name: str = ""
    # projects
    name: Optional[str] = None
    instructions: Optional[str] = None
    visibility: Optional[str] = None
    archived: Optional[bool] = None
    # chats
    offset: int = 0
    # prepare: the Telegram message being replied to
    reply_to_chat_id: Optional[int] = None
    reply_to_message_id: Optional[int] = None
    # links
    tg_chat_id: Optional[int] = None
    links: list[dict[str, Any]] = []
    # staff
    target_id: Optional[int] = None
    admin: bool = False
    remove: bool = False


class StaffMember(BaseModel):
    id: int
    name: str = ""
    admin: bool = False


class BotSettings(BaseModel):
    enabled: Optional[bool] = None
    staff: Optional[list[StaffMember]] = None
    prompt: Optional[str] = None


def _bot_only(user: User) -> None:
    if user.username not in INTERNAL_BOT_USERS:
        raise HTTPException(status_code=403, detail="Только для процессов ботов")


async def _run(coro):
    try:
        return await coro
    except WorkroomError as e:
        raise HTTPException(status_code=e.status_code, detail=str(e)) from e


_bot_user = require_permission("chat", "edit")


@router.post("/bot/{bot_id}/me")
async def bot_me(bot_id: str, body: BotCall, user: User = Depends(_bot_user)):
    _bot_only(user)
    return await _run(workroom_service.me(bot_id, body.tg_user_id))


@router.post("/bot/{bot_id}/projects/list")
async def bot_list_projects(bot_id: str, body: BotCall, user: User = Depends(_bot_user)):
    _bot_only(user)
    return {
        "projects": await _run(
            workroom_service.list_projects(bot_id, body.tg_user_id, bool(body.archived))
        )
    }


@router.post("/bot/{bot_id}/projects")
async def bot_create_project(bot_id: str, body: BotCall, user: User = Depends(_bot_user)):
    _bot_only(user)
    return {
        "project": await _run(
            workroom_service.create_project(
                bot_id,
                body.tg_user_id,
                body.name or "",
                body.visibility or "shared",
                body.user_name,
                body.instructions or "",
            )
        )
    }


@router.post("/bot/{bot_id}/projects/{project_id}/update")
async def bot_update_project(
    bot_id: str, project_id: int, body: BotCall, user: User = Depends(_bot_user)
):
    _bot_only(user)
    return {
        "project": await _run(
            workroom_service.update_project(
                bot_id,
                body.tg_user_id,
                project_id,
                name=body.name,
                instructions=body.instructions,
                visibility=body.visibility,
                archived=body.archived,
            )
        )
    }


@router.post("/bot/{bot_id}/projects/{project_id}/activate")
async def bot_activate_project(
    bot_id: str, project_id: int, body: BotCall, user: User = Depends(_bot_user)
):
    _bot_only(user)
    return await _run(workroom_service.activate_project(bot_id, body.tg_user_id, project_id))


@router.post("/bot/{bot_id}/projects/{project_id}/chats")
async def bot_list_chats(
    bot_id: str, project_id: int, body: BotCall, user: User = Depends(_bot_user)
):
    _bot_only(user)
    return await _run(
        workroom_service.list_chats(bot_id, body.tg_user_id, project_id, offset=body.offset)
    )


@router.post("/bot/{bot_id}/chats/new")
async def bot_new_chat(bot_id: str, body: BotCall, user: User = Depends(_bot_user)):
    _bot_only(user)
    return await _run(workroom_service.new_chat(bot_id, body.tg_user_id))


@router.post("/bot/{bot_id}/chats/{session_id}/activate")
async def bot_activate_chat(
    bot_id: str, session_id: str, body: BotCall, user: User = Depends(_bot_user)
):
    _bot_only(user)
    return await _run(workroom_service.activate_chat(bot_id, body.tg_user_id, session_id))


@router.post("/bot/{bot_id}/prepare")
async def bot_prepare(bot_id: str, body: BotCall, user: User = Depends(_bot_user)):
    _bot_only(user)
    reply_to = None
    if body.reply_to_chat_id is not None and body.reply_to_message_id is not None:
        reply_to = {"chat_id": body.reply_to_chat_id, "message_id": body.reply_to_message_id}
    return await _run(workroom_service.prepare(bot_id, body.tg_user_id, body.user_name, reply_to))


@router.post("/bot/{bot_id}/links")
async def bot_add_links(bot_id: str, body: BotCall, user: User = Depends(_bot_user)):
    _bot_only(user)
    if body.tg_chat_id is None:
        raise HTTPException(status_code=422, detail="tg_chat_id обязателен")
    saved = await _run(
        workroom_service.add_links(bot_id, body.tg_user_id, body.tg_chat_id, body.links)
    )
    return {"saved": saved}


@router.post("/bot/{bot_id}/staff")
async def bot_staff(bot_id: str, body: BotCall, user: User = Depends(_bot_user)):
    _bot_only(user)
    if body.target_id is None:
        raise HTTPException(status_code=422, detail="target_id обязателен")
    if body.remove:
        cfg = await _run(workroom_service.remove_staff(bot_id, body.tg_user_id, body.target_id))
    else:
        cfg = await _run(
            workroom_service.add_staff(
                bot_id, body.tg_user_id, body.target_id, body.name or "", body.admin
            )
        )
    return {"settings": cfg}


# ─── settings (people) ─────────────────────────────────────────


@router.get("/settings")
async def get_settings(user: User = Depends(require_permission("channels", "view"))):
    return await workroom_service.get_settings()


@router.put("/settings/{bot_id}")
async def put_bot_settings(
    bot_id: str,
    body: BotSettings,
    user: User = Depends(require_permission("channels", "edit")),
):
    cfg = await _run(
        workroom_service.update_bot_settings(
            bot_id,
            enabled=body.enabled,
            staff=[s.model_dump() for s in body.staff] if body.staff is not None else None,
            prompt=body.prompt,
        )
    )
    await audit_service.log(
        action="update",
        resource="workroom_settings",
        resource_id=bot_id,
        user_id=user.username,
        details={"enabled": cfg["enabled"], "staff": len(cfg["staff"])},
    )
    return cfg
