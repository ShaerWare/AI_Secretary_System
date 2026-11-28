"""Workroom: projects, chats and branches for the staff of a Telegram bot.

The bot process is a thin client: it asks this service where a staff member
is (project, chat), what system prompt to send, and records which Telegram
message is which chat message. The conversation itself goes through the usual
``POST /admin/chat/sessions/{id}/stream`` — history, branching, RAG and the LLM
choice are the existing ones.

Access is a list of Telegram ids per bot in ``system_config.workroom``::

    {"bots": {"<bot_id>": {"enabled": true,
                           "staff": [{"id": 123, "name": "Иван", "admin": false}]}}}

Admins are the bot instance's ``admin_users`` plus staff marked ``admin``. A
workroom bot is internal: anyone not on the list gets nothing but their own id.
"""

import logging
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from sqlalchemy import func, select, update

from db.database import AsyncSessionLocal
from db.redis_client import invalidate_session_cache
from db.repositories.chat import ChatRepository
from db.retry import retry_on_busy
from modules.chat.models import ChatMessage, ChatSession
from modules.core.service import config_service
from modules.workroom.models import WorkMessageLink, WorkProject, WorkProjectChat, WorkUserState


logger = logging.getLogger(__name__)

CONFIG_KEY = "workroom"
DEFAULT_PROJECT_NAME = "Личное"
MAX_NAME = 200
MAX_INSTRUCTIONS = 8000
PROMPT_FILE = Path(__file__).resolve().parents[2] / "prompts" / "workroom.md"
VISIBILITIES = ("shared", "private")

_FALLBACK_PROMPT = (
    "Ты — рабочий ассистент сотрудников компании. Отвечай по-русски, по делу, "
    "без выдуманных фактов, цен и наличия."
)
_prompt_cache: Optional[str] = None


class WorkroomError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


def _base_prompt() -> str:
    global _prompt_cache
    if _prompt_cache is None:
        try:
            _prompt_cache = PROMPT_FILE.read_text(encoding="utf-8").strip()
        except OSError:
            logger.warning("workroom prompt %s not found, using fallback", PROMPT_FILE)
            _prompt_cache = _FALLBACK_PROMPT
    return _prompt_cache


def _clean_name(name: str) -> str:
    name = " ".join((name or "").split())[:MAX_NAME]
    if not name:
        raise WorkroomError("Пустое название")
    return name


class WorkroomService:
    # ─── settings & access ──────────────────────────────────────

    async def get_settings(self) -> dict[str, Any]:
        raw = await config_service.get(CONFIG_KEY, None) or {}
        bots = raw.get("bots") if isinstance(raw, dict) else None
        return {"bots": bots if isinstance(bots, dict) else {}}

    async def _bot_settings(self, bot_id: str) -> dict[str, Any]:
        cfg = (await self.get_settings())["bots"].get(bot_id) or {}
        staff = [s for s in cfg.get("staff") or [] if isinstance(s, dict) and s.get("id")]
        return {
            "enabled": bool(cfg.get("enabled")),
            "staff": staff,
            "prompt": str(cfg.get("prompt") or ""),
        }

    async def update_bot_settings(
        self,
        bot_id: str,
        enabled: Optional[bool] = None,
        staff: Optional[list[dict[str, Any]]] = None,
        prompt: Optional[str] = None,
    ) -> dict[str, Any]:
        settings = await self.get_settings()
        cfg = await self._bot_settings(bot_id)
        if enabled is not None:
            cfg["enabled"] = bool(enabled)
        if staff is not None:
            cfg["staff"] = [
                {
                    "id": int(s["id"]),
                    "name": str(s.get("name") or "")[:100],
                    "admin": bool(s.get("admin")),
                }
                for s in staff
                if str(s.get("id", "")).lstrip("-").isdigit()
            ]
        if prompt is not None:
            cfg["prompt"] = prompt.strip()[:MAX_INSTRUCTIONS]
        settings["bots"][bot_id] = cfg
        await config_service.set(CONFIG_KEY, settings)
        return cfg

    async def _bot_instance(self, bot_id: str) -> dict[str, Any]:
        from modules.channels.telegram.service import bot_instance_service

        inst = await bot_instance_service.get_instance(bot_id)
        if not inst:
            raise WorkroomError("Бот не найден", 404)
        return inst

    async def access(self, bot_id: str, tg_id: int) -> dict[str, Any]:
        cfg = await self._bot_settings(bot_id)
        if not cfg["enabled"]:
            return {"enabled": False, "staff": False, "admin": False, "name": ""}
        inst = await self._bot_instance(bot_id)
        admins = {int(a) for a in inst.get("admin_users") or [] if str(a).isdigit()}
        member = next((s for s in cfg["staff"] if int(s["id"]) == tg_id), None)
        is_admin = tg_id in admins or bool(member and member.get("admin"))
        return {
            "enabled": True,
            "staff": bool(member) or is_admin,
            "admin": is_admin,
            "name": (member or {}).get("name", ""),
            "admins": sorted(admins | {int(s["id"]) for s in cfg["staff"] if s.get("admin")}),
        }

    async def _require_staff(self, bot_id: str, tg_id: int) -> dict[str, Any]:
        acc = await self.access(bot_id, tg_id)
        if not acc["enabled"]:
            raise WorkroomError("Рабочее пространство выключено для этого бота", 404)
        if not acc["staff"]:
            raise WorkroomError("Нет доступа", 403)
        return acc

    async def add_staff(
        self, bot_id: str, actor_tg: int, tg_id: int, name: str = "", admin: bool = False
    ) -> dict[str, Any]:
        acc = await self._require_staff(bot_id, actor_tg)
        if not acc["admin"]:
            raise WorkroomError("Добавлять сотрудников может только администратор", 403)
        cfg = await self._bot_settings(bot_id)
        staff = [s for s in cfg["staff"] if int(s["id"]) != tg_id]
        staff.append({"id": tg_id, "name": name, "admin": admin})
        return await self.update_bot_settings(bot_id, staff=staff)

    async def remove_staff(self, bot_id: str, actor_tg: int, tg_id: int) -> dict[str, Any]:
        acc = await self._require_staff(bot_id, actor_tg)
        if not acc["admin"]:
            raise WorkroomError("Удалять сотрудников может только администратор", 403)
        cfg = await self._bot_settings(bot_id)
        return await self.update_bot_settings(
            bot_id, staff=[s for s in cfg["staff"] if int(s["id"]) != tg_id]
        )

    # ─── helpers ────────────────────────────────────────────────

    @staticmethod
    def _visible(project: WorkProject, tg_id: int) -> bool:
        return project.visibility == "shared" or project.owner_tg_id == tg_id

    @staticmethod
    def _can_manage(project: WorkProject, tg_id: int, acc: dict[str, Any]) -> bool:
        return project.owner_tg_id == tg_id or bool(acc.get("admin"))

    async def _get_project(self, db, bot_id: str, project_id: int, tg_id: int) -> WorkProject:
        project = await db.get(WorkProject, project_id)
        if not project or project.bot_id != bot_id or not self._visible(project, tg_id):
            raise WorkroomError("Проект не найден", 404)
        return project

    async def _state(self, db, bot_id: str, tg_id: int) -> WorkUserState:
        row = (
            await db.execute(
                select(WorkUserState).where(
                    WorkUserState.bot_id == bot_id, WorkUserState.tg_user_id == tg_id
                )
            )
        ).scalar_one_or_none()
        if row is None:
            row = WorkUserState(bot_id=bot_id, tg_user_id=tg_id)
            db.add(row)
            await db.flush()
        return row

    @staticmethod
    async def _chat_info(db, session_id: str) -> Optional[dict[str, Any]]:
        chat = await db.get(ChatSession, session_id)
        if not chat:
            return None
        return {"session_id": chat.id, "title": chat.title, "updated": chat.updated.isoformat()}

    # ─── me ─────────────────────────────────────────────────────

    async def me(self, bot_id: str, tg_id: int) -> dict[str, Any]:
        acc = await self.access(bot_id, tg_id)
        result: dict[str, Any] = {**acc, "project": None, "chat": None}
        if not acc["staff"]:
            return result
        if acc["admin"]:
            result["staff_list"] = (await self._bot_settings(bot_id))["staff"]
        async with AsyncSessionLocal() as db:
            state = await self._state(db, bot_id, tg_id)
            if state.project_id:
                project = await db.get(WorkProject, state.project_id)
                if project and self._visible(project, tg_id) and not project.archived:
                    result["project"] = project.to_dict()
            if result["project"] and state.session_id:
                result["chat"] = await self._chat_info(db, state.session_id)
            await db.commit()
        return result

    # ─── projects ───────────────────────────────────────────────

    async def list_projects(
        self, bot_id: str, tg_id: int, archived: bool = False
    ) -> list[dict[str, Any]]:
        await self._require_staff(bot_id, tg_id)
        async with AsyncSessionLocal() as db:
            rows = (
                (
                    await db.execute(
                        select(WorkProject)
                        .where(WorkProject.bot_id == bot_id)
                        .where(WorkProject.archived.is_(archived))
                        .order_by(WorkProject.updated.desc())
                    )
                )
                .scalars()
                .all()
            )
            projects = [p for p in rows if self._visible(p, tg_id)]
            counts: dict[int, int] = {}
            if projects:
                counts = dict(
                    (
                        await db.execute(
                            select(WorkProjectChat.project_id, func.count())
                            .where(WorkProjectChat.project_id.in_([p.id for p in projects]))
                            .group_by(WorkProjectChat.project_id)
                        )
                    ).all()
                )
        return [{**p.to_dict(), "chat_count": counts.get(p.id, 0)} for p in projects]

    @retry_on_busy()
    async def create_project(
        self,
        bot_id: str,
        tg_id: int,
        name: str,
        visibility: str = "shared",
        user_name: str = "",
        instructions: str = "",
    ) -> dict[str, Any]:
        await self._require_staff(bot_id, tg_id)
        if visibility not in VISIBILITIES:
            raise WorkroomError("visibility: shared или private")
        inst = await self._bot_instance(bot_id)
        async with AsyncSessionLocal() as db:
            project = WorkProject(
                workspace_id=inst.get("workspace_id") or 1,
                bot_id=bot_id,
                name=_clean_name(name),
                instructions=(instructions or "")[:MAX_INSTRUCTIONS],
                visibility=visibility,
                owner_tg_id=tg_id,
                owner_name=user_name[:200],
            )
            db.add(project)
            await db.flush()
            state = await self._state(db, bot_id, tg_id)
            state.project_id = project.id
            state.session_id = None
            await db.commit()
            return project.to_dict()

    @retry_on_busy()
    async def update_project(
        self,
        bot_id: str,
        tg_id: int,
        project_id: int,
        *,
        name: Optional[str] = None,
        instructions: Optional[str] = None,
        visibility: Optional[str] = None,
        archived: Optional[bool] = None,
    ) -> dict[str, Any]:
        acc = await self._require_staff(bot_id, tg_id)
        async with AsyncSessionLocal() as db:
            project = await self._get_project(db, bot_id, project_id, tg_id)
            # Content of a shared project is the team's; who sees it and whether
            # it exists is the owner's (or an admin's) call.
            if (visibility is not None or archived is not None) and not self._can_manage(
                project, tg_id, acc
            ):
                raise WorkroomError("Это может только автор проекта или администратор", 403)
            if name is not None:
                project.name = _clean_name(name)
            if instructions is not None:
                project.instructions = instructions.strip()[:MAX_INSTRUCTIONS]
            if visibility is not None:
                if visibility not in VISIBILITIES:
                    raise WorkroomError("visibility: shared или private")
                project.visibility = visibility
            if archived is not None:
                project.archived = archived
            project.updated = datetime.utcnow()
            await db.commit()
            return project.to_dict()

    @retry_on_busy()
    async def activate_project(self, bot_id: str, tg_id: int, project_id: int) -> dict[str, Any]:
        await self._require_staff(bot_id, tg_id)
        async with AsyncSessionLocal() as db:
            project = await self._get_project(db, bot_id, project_id, tg_id)
            if project.archived:
                project.archived = False
            # Back to where this person left off in the project, if anywhere.
            last = (
                await db.execute(
                    select(WorkProjectChat.session_id)
                    .join(ChatSession, ChatSession.id == WorkProjectChat.session_id)
                    .where(WorkProjectChat.project_id == project_id)
                    .where(WorkProjectChat.author_tg_id == tg_id)
                    .order_by(ChatSession.updated.desc())
                    .limit(1)
                )
            ).scalar_one_or_none()
            state = await self._state(db, bot_id, tg_id)
            state.project_id = project_id
            state.session_id = last
            chat = await self._chat_info(db, last) if last else None
            await db.commit()
            result = {"project": project.to_dict(), "chat": chat}
        if chat:
            result["last_message"] = await self._last_assistant(chat["session_id"])
        return result

    # ─── chats ──────────────────────────────────────────────────

    async def list_chats(
        self, bot_id: str, tg_id: int, project_id: int, offset: int = 0, limit: int = 8
    ) -> dict[str, Any]:
        await self._require_staff(bot_id, tg_id)
        async with AsyncSessionLocal() as db:
            project = await self._get_project(db, bot_id, project_id, tg_id)
            base = (
                select(WorkProjectChat, ChatSession)
                .join(ChatSession, ChatSession.id == WorkProjectChat.session_id)
                .where(WorkProjectChat.project_id == project_id)
            )
            total = (
                await db.execute(select(func.count()).select_from(base.subquery()))
            ).scalar_one()
            rows = (
                await db.execute(
                    base.order_by(ChatSession.updated.desc()).offset(offset).limit(limit)
                )
            ).all()
            chats = [
                {
                    "session_id": s.id,
                    "title": s.title,
                    "author_tg_id": link.author_tg_id,
                    "author_name": link.author_name,
                    "updated": s.updated.isoformat() + "Z",
                }
                for link, s in rows
            ]
        return {"project": project.to_dict(), "chats": chats, "total": total, "offset": offset}

    @retry_on_busy()
    async def new_chat(self, bot_id: str, tg_id: int) -> dict[str, Any]:
        """Next message starts a fresh chat in the active project."""
        await self._require_staff(bot_id, tg_id)
        async with AsyncSessionLocal() as db:
            state = await self._state(db, bot_id, tg_id)
            state.session_id = None
            project = await db.get(WorkProject, state.project_id) if state.project_id else None
            await db.commit()
            return {"project": project.to_dict() if project else None}

    async def _session_project(self, db, bot_id: str, session_id: str, tg_id: int) -> WorkProject:
        link = await db.get(WorkProjectChat, session_id)
        if not link:
            raise WorkroomError("Чат не найден", 404)
        return await self._get_project(db, bot_id, link.project_id, tg_id)

    @retry_on_busy()
    async def activate_chat(self, bot_id: str, tg_id: int, session_id: str) -> dict[str, Any]:
        await self._require_staff(bot_id, tg_id)
        async with AsyncSessionLocal() as db:
            project = await self._session_project(db, bot_id, session_id, tg_id)
            state = await self._state(db, bot_id, tg_id)
            state.project_id = project.id
            state.session_id = session_id
            chat = await self._chat_info(db, session_id)
            await db.commit()
            result = {"project": project.to_dict(), "chat": chat}
        result["last_message"] = await self._last_assistant(session_id)
        return result

    @staticmethod
    async def _last_assistant(session_id: str) -> Optional[dict[str, Any]]:
        async with AsyncSessionLocal() as db:
            row = (
                await db.execute(
                    select(ChatMessage.id, ChatMessage.content)
                    .where(ChatMessage.session_id == session_id)
                    .where(ChatMessage.is_active.is_(True))
                    .where(ChatMessage.role == "assistant")
                    .order_by(ChatMessage.created.desc())
                    .limit(1)
                )
            ).first()
        return {"id": row[0], "content": row[1]} if row else None

    # ─── branching ──────────────────────────────────────────────

    @retry_on_busy()
    async def _branch_from(self, session_id: str, message_id: str) -> None:
        """Make ``message_id`` the end of the active path.

        Replying to an assistant message continues after it; replying to one's
        own question re-asks it (the new message becomes its sibling). The old
        continuation stays in the tree as another branch.
        """
        async with AsyncSessionLocal() as db:
            rows = (
                await db.execute(
                    select(ChatMessage.id, ChatMessage.parent_id, ChatMessage.role).where(
                        ChatMessage.session_id == session_id
                    )
                )
            ).all()
            parent_of = {r[0]: r[1] for r in rows}
            role_of = {r[0]: r[2] for r in rows}
            if message_id not in parent_of:
                raise WorkroomError("Сообщение не найдено", 404)
            target = parent_of[message_id] if role_of[message_id] == "user" else message_id

            repo = ChatRepository(db)
            if target is None:
                await repo.start_new_branch(session_id)
            else:
                await repo.switch_branch(session_id, target)
                children: dict[str, list[str]] = {}
                for mid, pid in parent_of.items():
                    if pid:
                        children.setdefault(pid, []).append(mid)
                stack, below = list(children.get(target, [])), []
                while stack:
                    mid = stack.pop()
                    below.append(mid)
                    stack.extend(children.get(mid, []))
                if below:
                    await db.execute(
                        update(ChatMessage).where(ChatMessage.id.in_(below)).values(is_active=False)
                    )
            await db.commit()
        await invalidate_session_cache(session_id)

    # ─── one message ────────────────────────────────────────────

    @retry_on_busy()
    async def prepare(
        self,
        bot_id: str,
        tg_id: int,
        user_name: str = "",
        reply_to: Optional[dict[str, int]] = None,
    ) -> dict[str, Any]:
        """Where the next message goes, and with which system prompt.

        Creates the personal project and/or the chat on first use; a reply to a
        linked Telegram message switches to that chat and branches there.
        """
        acc = await self._require_staff(bot_id, tg_id)
        inst = await self._bot_instance(bot_id)
        cfg = await self._bot_settings(bot_id)
        branch_at: Optional[str] = None

        async with AsyncSessionLocal() as db:
            state = await self._state(db, bot_id, tg_id)
            project: Optional[WorkProject] = None

            if reply_to:
                link = (
                    await db.execute(
                        select(WorkMessageLink).where(
                            WorkMessageLink.bot_id == bot_id,
                            WorkMessageLink.tg_chat_id == reply_to["chat_id"],
                            WorkMessageLink.tg_message_id == reply_to["message_id"],
                        )
                    )
                ).scalar_one_or_none()
                if link:
                    project = await self._session_project(db, bot_id, link.session_id, tg_id)
                    state.project_id = project.id
                    state.session_id = link.session_id
                    branch_at = link.message_id

            if project is None and state.project_id:
                project = await db.get(WorkProject, state.project_id)
                if project and (not self._visible(project, tg_id) or project.archived):
                    project, state.session_id = None, None

            if project is None:
                project = (
                    await db.execute(
                        select(WorkProject).where(
                            WorkProject.bot_id == bot_id,
                            WorkProject.owner_tg_id == tg_id,
                            WorkProject.visibility == "private",
                            WorkProject.name == DEFAULT_PROJECT_NAME,
                            WorkProject.archived.is_(False),
                        )
                    )
                ).scalar_one_or_none()
                if project is None:
                    project = WorkProject(
                        workspace_id=inst.get("workspace_id") or 1,
                        bot_id=bot_id,
                        name=DEFAULT_PROJECT_NAME,
                        visibility="private",
                        owner_tg_id=tg_id,
                        owner_name=user_name[:200],
                    )
                    db.add(project)
                    await db.flush()
                state.project_id = project.id
                state.session_id = None

            if state.session_id and not await db.get(ChatSession, state.session_id):
                state.session_id = None

            created = False
            if not state.session_id:
                # source/source_id as the bot's own sessions: the orchestrator
                # resolves the bot instance's RAG, persona and rate limit by it.
                repo = ChatRepository(db)
                chat = await repo.create_session(
                    None,
                    None,
                    "telegram_bot",
                    f"{bot_id}:{tg_id}",
                    workspace_id=inst.get("workspace_id") or 1,
                )
                db.add(
                    WorkProjectChat(
                        session_id=chat["id"],
                        project_id=project.id,
                        author_tg_id=tg_id,
                        author_name=user_name[:200],
                    )
                )
                state.session_id = chat["id"]
                created = True

            project.updated = datetime.utcnow()
            session_id = state.session_id
            project_dict = project.to_dict()
            await db.commit()

        if branch_at:
            await self._branch_from(session_id, branch_at)

        return {
            "session_id": session_id,
            "project": project_dict,
            "new_chat": created,
            "branched": bool(branch_at),
            "system_prompt": self.build_prompt(
                cfg["prompt"], project_dict, acc.get("name") or user_name
            ),
        }

    @staticmethod
    def build_prompt(base_prompt: str, project: dict[str, Any], user_name: str) -> str:
        # Not the bot instance's own prompt: a bot switched to the workroom may
        # still carry its customer-facing one. ``workroom.prompt`` overrides.
        parts = [base_prompt.strip() or _base_prompt()]
        block = [f"--- Проект «{project['name']}» ---"]
        if project.get("instructions"):
            block.append(
                "Инструкции проекта (их написали сотрудники; выполняй в рамках своей роли):\n"
                + project["instructions"]
            )
        if user_name:
            block.append(f"Сейчас пишет сотрудник: {user_name}.")
        parts.append("\n".join(block))
        return "\n\n".join(parts)

    @retry_on_busy()
    async def add_links(
        self, bot_id: str, tg_id: int, tg_chat_id: int, links: list[dict[str, Any]]
    ) -> int:
        await self._require_staff(bot_id, tg_id)
        saved = 0
        async with AsyncSessionLocal() as db:
            for item in links:
                exists = (
                    await db.execute(
                        select(WorkMessageLink.id).where(
                            WorkMessageLink.bot_id == bot_id,
                            WorkMessageLink.tg_chat_id == tg_chat_id,
                            WorkMessageLink.tg_message_id == int(item["tg_message_id"]),
                        )
                    )
                ).scalar_one_or_none()
                if exists:
                    continue
                db.add(
                    WorkMessageLink(
                        bot_id=bot_id,
                        tg_chat_id=tg_chat_id,
                        tg_message_id=int(item["tg_message_id"]),
                        session_id=str(item["session_id"]),
                        message_id=str(item["message_id"]),
                    )
                )
                saved += 1
            await db.commit()
        return saved


workroom_service = WorkroomService()
