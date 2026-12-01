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
    # /link CODE from the bot
    code: Optional[str] = None
    # staff
    target_id: Optional[int] = None
    admin: bool = False
    remove: bool = False


class StaffMember(BaseModel):
    id: int
    name: str = ""
    admin: bool = False
    user_id: Optional[int] = None  # linked panel/app account


class LinkCodeRequest(BaseModel):
    bot_id: str


class ProjectCreate(BaseModel):
    name: str
    visibility: str = "shared"
    instructions: str = ""


class ProjectPatch(BaseModel):
    name: Optional[str] = None
    instructions: Optional[str] = None
    visibility: Optional[str] = None
    archived: Optional[bool] = None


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


@router.post("/bot/{bot_id}/link")
async def bot_link_account(bot_id: str, body: BotCall, user: User = Depends(_bot_user)):
    _bot_only(user)
    return await _run(
        workroom_service.link_account(bot_id, body.tg_user_id, body.code or "", body.user_name)
    )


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


# ─── panel / mobile app (the account must be linked to a staff member) ──


@router.get("/my")
async def my_workrooms(user: User = Depends(require_permission("chat", "view"))):
    return await workroom_service.my_workrooms(user.id, user.workspace_id)


@router.post("/my/link-code")
async def my_link_code(
    body: LinkCodeRequest, user: User = Depends(require_permission("chat", "view"))
):
    return await _run(workroom_service.create_link_code(user.id, user.workspace_id, body.bot_id))


@router.delete("/my/{bot_id}/link")
async def my_unlink(bot_id: str, user: User = Depends(require_permission("chat", "view"))):
    await workroom_service.unlink_account(bot_id, user.id)
    return {"status": "ok"}


@router.get("/my/{bot_id}/projects")
async def my_projects(
    bot_id: str,
    archived: bool = False,
    user: User = Depends(require_permission("chat", "view")),
):
    return {"projects": await _run(workroom_service.web_list_projects(bot_id, user.id, archived))}


@router.post("/my/{bot_id}/projects")
async def my_create_project(
    bot_id: str, body: ProjectCreate, user: User = Depends(require_permission("chat", "edit"))
):
    return {
        "project": await _run(
            workroom_service.web_create_project(
                bot_id, user.id, body.name, body.visibility, body.instructions
            )
        )
    }


@router.patch("/my/{bot_id}/projects/{project_id}")
async def my_update_project(
    bot_id: str,
    project_id: int,
    body: ProjectPatch,
    user: User = Depends(require_permission("chat", "edit")),
):
    return {
        "project": await _run(
            workroom_service.web_update_project(
                bot_id, user.id, project_id, **body.model_dump(exclude_none=True)
            )
        )
    }


@router.get("/my/{bot_id}/projects/{project_id}/chats")
async def my_project_chats(
    bot_id: str,
    project_id: int,
    offset: int = 0,
    limit: int = 30,
    user: User = Depends(require_permission("chat", "view")),
):
    return await _run(workroom_service.web_list_chats(bot_id, user.id, project_id, offset, limit))


@router.post("/my/{bot_id}/projects/{project_id}/chats")
async def my_new_chat(
    bot_id: str, project_id: int, user: User = Depends(require_permission("chat", "edit"))
):
    return await _run(workroom_service.web_new_chat(bot_id, user.id, project_id))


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
    staff = None
    if body.staff is not None:
        # A list sent without user_id keeps the accounts already linked.
        current = (await workroom_service.get_settings())["bots"].get(bot_id) or {}
        linked = {
            int(s["id"]): s["user_id"]
            for s in current.get("staff") or []
            if isinstance(s, dict) and s.get("id") and s.get("user_id")
        }
        staff = [{**s.model_dump(), "user_id": s.user_id or linked.get(s.id)} for s in body.staff]
    cfg = await _run(
        workroom_service.update_bot_settings(
            bot_id,
            enabled=body.enabled,
            staff=staff,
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
