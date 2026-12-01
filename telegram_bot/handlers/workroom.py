"""Workroom: the staff's projects and chats inside this bot (like Claude Projects).

Active only while ``system_config.workroom`` switches it on for this bot
instance; then the bot is internal — only listed staff get anything, everyone
else gets their Telegram id and the admins get an «allow» card.

The orchestrator owns all state (``modules/workroom``); this module renders
menus and runs a chat turn: ``/prepare`` → (upload files) → session stream →
``/links``. A reply to any linked message continues the chat from there.
"""

import asyncio
import html
import logging
import time
from typing import Any, Optional

from aiogram import Bot, F, Router
from aiogram.filters import Command, CommandStart
from aiogram.types import (
    CallbackQuery,
    ErrorEvent,
    ForceReply,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    Message,
    ReplyKeyboardMarkup,
    User,
)

from ..services import workroom_client as wc
from ..services.stream_renderer import render_stream
from ..services.workroom_client import WorkroomApiError


router = Router()
logger = logging.getLogger(__name__)


async def _enabled(_event: Any) -> bool:
    return await wc.is_enabled()


router.message.filter(_enabled)
router.callback_query.filter(F.data.startswith("wr:"), _enabled)

# Telegram Bot API refuses to hand a bot files bigger than this.
TG_DOWNLOAD_LIMIT = 20 * 1024 * 1024
ALBUM_WAIT = 2.5
ACCESS_ASK_EVERY = 3600
PREVIEW_CHARS = 700

BTN_PROJECTS = "📁 Проекты"
BTN_CHATS = "💬 Чаты"
BTN_NEW = "🆕 Новый чат"
MENU = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text=BTN_PROJECTS), KeyboardButton(text=BTN_CHATS)],
        [KeyboardButton(text=BTN_NEW)],
    ],
    resize_keyboard=True,
    is_persistent=True,
)

HELP = (
    "🗂 <b>Рабочее пространство</b>\n\n"
    "• <b>Проекты</b>: общие (видит вся команда) и личные. У проекта есть "
    "инструкции, ассистент учитывает их в каждом ответе.\n"
    "• <b>Чаты</b>: в проекте сколько угодно чатов, к любому можно вернуться через неделю.\n"
    "• <b>↩ Ответ на сообщение</b>: ответьте (reply) на любой ответ ассистента, "
    "чтобы продолжить с того места. Ответ на свой вопрос задаёт его заново. "
    "Прежнее продолжение сохраняется отдельной веткой.\n"
    "• <b>Файлы и фото</b>: присылайте PDF, DOCX, XLSX, TXT, фото (до 20 МБ). "
    "Подпись к файлу станет вопросом.\n\n"
    "Команды: /projects /chats /new /project /instructions /staff /link /cancel"
)

# user id → (kind, arg) awaiting typed input (project name, instructions…)
_pending: dict[int, tuple[str, Any]] = {}
_access_asked: dict[int, float] = {}
_applicants: dict[int, str] = {}
_albums: dict[str, dict[str, Any]] = {}
_locks: dict[int, asyncio.Lock] = {}


def _lock(user_id: int) -> asyncio.Lock:
    return _locks.setdefault(user_id, asyncio.Lock())


def _name(user: User) -> str:
    return user.full_name or user.username or str(user.id)


def _esc(text: Any) -> str:
    return html.escape(str(text or ""))


def _kb(rows: list[list[tuple[str, str]]]) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=t, callback_data=d) for t, d in row] for row in rows
        ]
    )


def _vis_icon(project: dict) -> str:
    return "👥" if project.get("visibility") == "shared" else "🔒"


# ─── access ────────────────────────────────────────────────────


async def _me(bot: Bot, chat_id: int, user: User) -> Optional[dict]:
    """Staff member's state, or None after telling an outsider how to get in."""
    try:
        me = await wc.call("/me", user.id)
    except WorkroomApiError as e:
        await bot.send_message(chat_id, f"Сервис недоступен: {e.detail}")
        return None
    except Exception:
        logger.exception("workroom /me failed")
        await bot.send_message(chat_id, "Сервис временно недоступен, попробуйте позже.")
        return None
    if me.get("staff"):
        return me
    await _deny(bot, chat_id, user, me.get("admins") or [])
    return None


async def _deny(bot: Bot, chat_id: int, user: User, admins: list[int]) -> None:
    text = f"🔒 Это внутренний рабочий бот компании.\nВаш Telegram ID: <code>{user.id}</code>\n"
    now = time.monotonic()
    if not admins:
        text += "Администратор ещё не назначен: попросите добавить ваш ID в настройках бота."
    elif now - _access_asked.get(user.id, 0) > ACCESS_ASK_EVERY:
        _access_asked[user.id] = now
        _applicants[user.id] = _name(user)
        card = (
            f"👤 <b>{_esc(_name(user))}</b>"
            + (f" (@{_esc(user.username)})" if user.username else "")
            + f"\nID <code>{user.id}</code> просит доступ к рабочему боту."
        )
        kb = _kb(
            [
                [("✅ Пустить", f"wr:allow:{user.id}:0"), ("⭐ Админом", f"wr:allow:{user.id}:1")],
                [("✖️ Отказать", f"wr:deny:{user.id}")],
            ]
        )
        for admin in admins:
            try:
                await bot.send_message(admin, card, reply_markup=kb, parse_mode="HTML")
            except Exception as e:
                logger.warning("workroom: cannot notify admin %s: %s", admin, e)
        text += "Запрос отправлен администратору, вам придёт сообщение."
    else:
        text += "Запрос уже у администратора."
    await bot.send_message(chat_id, text, parse_mode="HTML")


# ─── rendering ─────────────────────────────────────────────────


async def _send_project_card(bot: Bot, chat_id: int, project: dict, chat_count: int = -1) -> None:
    lines = [f"{_vis_icon(project)} <b>{_esc(project['name'])}</b>"]
    meta = "общий" if project["visibility"] == "shared" else "личный"
    if project.get("owner_name"):
        meta += f" · автор {_esc(project['owner_name'])}"
    if chat_count >= 0:
        meta += f" · чатов: {chat_count}"
    lines.append(meta)
    instr = project.get("instructions") or ""
    if instr:
        short = instr if len(instr) <= 600 else instr[:600] + "…"
        lines.append(f"\n📝 <b>Инструкции:</b>\n{_esc(short)}")
    else:
        lines.append("\n📝 Инструкции не заданы. Расскажите ассистенту, о чём проект.")
    pid = project["id"]
    other = "private" if project["visibility"] == "shared" else "shared"
    rows = [
        [("💬 Чаты", f"wr:cl:{pid}:0"), ("🆕 Новый чат", "wr:cn")],
        [("📝 Инструкции", f"wr:pi:{pid}"), ("✏️ Название", f"wr:pr:{pid}")],
        [
            (
                "🔒 Сделать личным" if other == "private" else "👥 Сделать общим",
                f"wr:pv:{pid}:{other}",
            ),
            ("🗄 В архив", f"wr:pa:{pid}:1"),
        ],
        [("📁 Все проекты", "wr:pl:0")],
    ]
    await bot.send_message(chat_id, "\n".join(lines), reply_markup=_kb(rows), parse_mode="HTML")


async def _send_resume(bot: Bot, chat_id: int, user: User, result: dict) -> None:
    """Where we are now + the last answer, linked so a reply continues from it."""
    project = result.get("project") or {}
    chat = result.get("chat")
    if not chat:
        await bot.send_message(
            chat_id,
            f"{_vis_icon(project)} Проект «{_esc(project.get('name'))}». "
            "Пишите, и начнётся новый чат.",
            parse_mode="HTML",
            reply_markup=MENU,
        )
        return
    last = result.get("last_message")
    text = f"💬 <b>{_esc(chat['title'])}</b>\nпроект «{_esc(project.get('name'))}»"
    if last and last.get("content"):
        body = last["content"]
        body = body if len(body) <= PREVIEW_CHARS else "…" + body[-PREVIEW_CHARS:]
        text += f"\n\nПоследний ответ:\n<i>{_esc(body)}</i>"
    text += "\n\n↩ Ответьте на это сообщение, чтобы продолжить отсюда, или просто пишите."
    sent = await bot.send_message(chat_id, text, parse_mode="HTML", reply_markup=MENU)
    if last:
        await _link(user, chat_id, [(sent.message_id, last["id"], chat["session_id"])])


async def _link(user: User, chat_id: int, items: list[tuple[int, str, str]]) -> None:
    if not items:
        return
    try:
        await wc.call(
            "/links",
            user.id,
            tg_chat_id=chat_id,
            links=[
                {"tg_message_id": tg, "message_id": mid, "session_id": sid}
                for tg, mid, sid in items
            ],
        )
    except Exception as e:
        logger.warning("workroom: links not saved: %s", e)


async def _projects_list(bot: Bot, chat_id: int, user: User, archived: bool = False) -> None:
    data = await wc.call("/projects/list", user.id, archived=archived)
    projects = data["projects"]
    rows = [
        [(f"{_vis_icon(p)} {p['name'][:40]} ({p['chat_count']})", f"wr:p:{p['id']}")]
        for p in projects[:30]
    ]
    if archived:
        rows.append([("← Активные", "wr:pl:0")])
        title = "🗄 <b>Архив проектов</b>" if projects else "🗄 Архив пуст."
    else:
        rows.append([("➕ Новый проект", "wr:pn"), ("🗄 Архив", "wr:pl:1")])
        title = (
            "📁 <b>Проекты</b>  (👥 общие · 🔒 личные)"
            if projects
            else ("Проектов пока нет. Создайте первый.")
        )
    await bot.send_message(chat_id, title, reply_markup=_kb(rows), parse_mode="HTML")


async def _chats_list(bot: Bot, chat_id: int, user: User, project_id: int, offset: int) -> None:
    data = await wc.call(f"/projects/{project_id}/chats", user.id, offset=offset)
    project, chats, total = data["project"], data["chats"], data["total"]
    rows = []
    for c in chats:
        date = c["updated"][5:10].replace("-", ".")
        who = (c.get("author_name") or "").split(" ")[0]
        label = f"{date} · {c['title'][:34]}" + (f" · {who}" if who else "")
        rows.append([(label, f"wr:c:{c['session_id']}")])
    nav = []
    if offset > 0:
        nav.append(("◀️", f"wr:cl:{project_id}:{max(0, offset - 8)}"))
    if offset + len(chats) < total:
        nav.append(("▶️", f"wr:cl:{project_id}:{offset + 8}"))
    if nav:
        rows.append(nav)
    rows.append([("🆕 Новый чат", "wr:cn"), ("📁 Проект", f"wr:p:{project_id}")])
    head = f"💬 <b>Чаты проекта «{_esc(project['name'])}»</b>"
    head += f" ({total})" if total else "\nЧатов пока нет."
    await bot.send_message(chat_id, head, reply_markup=_kb(rows), parse_mode="HTML")


@router.errors()
async def on_error(event: ErrorEvent) -> bool:
    """A failed API call in any handler: tell the person instead of going silent."""
    update = event.update
    message = update.message or (update.callback_query.message if update.callback_query else None)
    if isinstance(event.exception, WorkroomApiError):
        text = f"⚠️ {event.exception.detail}"
    else:
        logger.exception("workroom handler failed", exc_info=event.exception)
        text = "⚠️ Не получилось, попробуйте ещё раз."
    if message:
        try:
            await message.answer(text)
        except Exception:
            pass
    return True


# ─── commands ──────────────────────────────────────────────────


@router.message(CommandStart())
@router.message(Command("help"))
async def cmd_start(message: Message) -> None:
    user = message.from_user
    if not user:
        return
    me = await _me(message.bot, message.chat.id, user)
    if not me:
        return
    _pending.pop(user.id, None)
    await message.answer(HELP, parse_mode="HTML", reply_markup=MENU)
    if me.get("project"):
        await _send_resume(
            message.bot,
            message.chat.id,
            user,
            {"project": me["project"], "chat": me.get("chat"), "last_message": None},
        )


@router.message(Command("projects"))
async def cmd_projects(message: Message) -> None:
    user = message.from_user
    if user and await _me(message.bot, message.chat.id, user):
        await _projects_list(message.bot, message.chat.id, user)


@router.message(Command("project"))
async def cmd_project(message: Message) -> None:
    user = message.from_user
    if not user:
        return
    me = await _me(message.bot, message.chat.id, user)
    if not me:
        return
    if not me.get("project"):
        await _projects_list(message.bot, message.chat.id, user)
        return
    await _send_project_card(message.bot, message.chat.id, me["project"])


@router.message(Command("chats"))
async def cmd_chats(message: Message) -> None:
    user = message.from_user
    if not user:
        return
    me = await _me(message.bot, message.chat.id, user)
    if not me:
        return
    if not me.get("project"):
        await _projects_list(message.bot, message.chat.id, user)
        return
    await _chats_list(message.bot, message.chat.id, user, me["project"]["id"], 0)


@router.message(Command("new"))
async def cmd_new(message: Message) -> None:
    user = message.from_user
    if user and await _me(message.bot, message.chat.id, user):
        await _new_chat(message.bot, message.chat.id, user)


async def _new_chat(bot: Bot, chat_id: int, user: User) -> None:
    data = await wc.call("/chats/new", user.id)
    name = (data.get("project") or {}).get("name") or "Личное"
    await bot.send_message(
        chat_id,
        f"🆕 Новый чат в проекте «{_esc(name)}». Пишите.",
        parse_mode="HTML",
        reply_markup=MENU,
    )


@router.message(Command("instructions"))
async def cmd_instructions(message: Message) -> None:
    user = message.from_user
    if not user:
        return
    me = await _me(message.bot, message.chat.id, user)
    if not me:
        return
    if not me.get("project"):
        await message.answer("Сначала выберите проект: /projects")
        return
    await _ask_instructions(message.bot, message.chat.id, user, me["project"])


async def _ask_instructions(bot: Bot, chat_id: int, user: User, project: dict) -> None:
    _pending[user.id] = ("instructions", project["id"])
    current = project.get("instructions") or ""
    text = f"📝 Инструкции проекта «{_esc(project['name'])}»"
    if current:
        text += f"\n\nСейчас:\n<code>{_esc(current[:3000])}</code>"
    text += (
        "\n\nПришлите новый текст целиком: о чём проект, что важно, в каком виде отвечать. "
        "«-» очистит инструкции, /cancel оставит как есть."
    )
    await bot.send_message(
        chat_id,
        text,
        parse_mode="HTML",
        reply_markup=ForceReply(input_field_placeholder="Инструкции проекта"),
    )


@router.message(Command("cancel"))
async def cmd_cancel(message: Message) -> None:
    if message.from_user and _pending.pop(message.from_user.id, None):
        await message.answer("Отменено.", reply_markup=MENU)
    else:
        await message.answer("Нечего отменять.", reply_markup=MENU)


@router.message(Command("staff"))
async def cmd_staff(message: Message) -> None:
    user = message.from_user
    if not user:
        return
    me = await _me(message.bot, message.chat.id, user)
    if not me:
        return
    if not me.get("admin"):
        await message.answer("Список сотрудников ведёт администратор.")
        return
    parts = (message.text or "").split(maxsplit=3)
    if len(parts) >= 3 and parts[1] in ("add", "добавить") and parts[2].isdigit():
        await wc.call(
            "/staff", user.id, target_id=int(parts[2]), name=parts[3] if len(parts) > 3 else ""
        )
        await message.answer(f"✅ Добавлен {parts[2]}.")
        return
    staff = me.get("staff_list") or []
    rows = [
        [(f"✖️ {s.get('name') or s['id']}" + (" ⭐" if s.get("admin") else ""), f"wr:sr:{s['id']}")]
        for s in staff
    ]
    text = "👥 <b>Сотрудники</b> (нажмите, чтобы убрать доступ)" if staff else "Сотрудников нет."
    text += (
        "\n\nДобавить: <code>/staff add ID Имя</code>. Проще так: человек пишет боту, "
        "а вам приходит кнопка «Пустить»."
    )
    await message.answer(text, parse_mode="HTML", reply_markup=_kb(rows) if rows else None)


@router.message(Command("link"))
async def cmd_link(message: Message) -> None:
    """``/link CODE`` — tie a panel/app account to this staff member."""
    user = message.from_user
    if not user or not await _me(message.bot, message.chat.id, user):
        return
    parts = (message.text or "").split()
    if len(parts) < 2:
        await message.answer(
            "Код берётся в приложении или веб-панели: «Проекты» → «Привязать Telegram». "
            "Пришлите его так: <code>/link 123456</code>",
            parse_mode="HTML",
        )
        return
    data = await wc.call("/link", user.id, code=parts[1], user_name=_name(user))
    await message.answer(
        f"✅ Аккаунт <b>{_esc(data.get('username'))}</b> привязан. "
        "Проекты и чаты теперь открываются и в приложении, и в веб-панели.",
        parse_mode="HTML",
        reply_markup=MENU,
    )


@router.message(F.text.startswith("/"))
async def cmd_unknown(message: Message) -> None:
    if message.from_user and await _me(message.bot, message.chat.id, message.from_user):
        await message.answer(HELP, parse_mode="HTML", reply_markup=MENU)


# ─── callbacks ─────────────────────────────────────────────────


@router.callback_query()
async def on_callback(cb: CallbackQuery) -> None:
    user, msg = cb.from_user, cb.message
    if not msg or not cb.data:
        return
    bot, chat_id = cb.bot, msg.chat.id
    parts = cb.data.split(":")
    action = parts[1] if len(parts) > 1 else ""
    try:
        if action in ("allow", "deny"):
            await _on_access(cb, parts)
            return
        if not await _me(bot, chat_id, user):
            await _ack(cb)
            return
        await _ack(cb)
        if action == "pl":
            await _projects_list(bot, chat_id, user, archived=parts[2] == "1")
        elif action == "p":
            result = await wc.call(f"/projects/{int(parts[2])}/activate", user.id)
            await _send_project_card(bot, chat_id, result["project"])
            await _send_resume(bot, chat_id, user, result)
        elif action == "pn" and len(parts) == 2:
            await bot.send_message(
                chat_id,
                "Какой проект создаём?",
                reply_markup=_kb([[("👥 Общий", "wr:pn:shared"), ("🔒 Личный", "wr:pn:private")]]),
            )
        elif action == "pn":
            visibility = parts[2]
            _pending[user.id] = ("new_project", visibility)
            label = "общего" if visibility == "shared" else "личного"
            await bot.send_message(
                chat_id,
                f"Название {label} проекта:",
                reply_markup=ForceReply(input_field_placeholder="Например: Щитовая ЖК Нурлы"),
            )
        elif action == "pi":
            data = await wc.call(f"/projects/{int(parts[2])}/chats", user.id)
            await _ask_instructions(bot, chat_id, user, data["project"])
        elif action == "pr":
            _pending[user.id] = ("rename", int(parts[2]))
            await bot.send_message(
                chat_id,
                "Новое название проекта:",
                reply_markup=ForceReply(input_field_placeholder="Название"),
            )
        elif action == "pv":
            project = (
                await wc.call(f"/projects/{int(parts[2])}/update", user.id, visibility=parts[3])
            )["project"]
            await _send_project_card(bot, chat_id, project)
        elif action == "pa":
            archived = parts[3] == "1"
            project = (
                await wc.call(f"/projects/{int(parts[2])}/update", user.id, archived=archived)
            )["project"]
            if archived:
                await bot.send_message(
                    chat_id,
                    f"🗄 «{_esc(project['name'])}» в архиве. Вернуть можно из 📁 → 🗄.",
                    parse_mode="HTML",
                )
                await _projects_list(bot, chat_id, user)
            else:
                await _send_project_card(bot, chat_id, project)
        elif action == "cl":
            await _chats_list(bot, chat_id, user, int(parts[2]), int(parts[3]))
        elif action == "c":
            result = await wc.call(f"/chats/{parts[2]}/activate", user.id)
            await _send_resume(bot, chat_id, user, result)
        elif action == "cn":
            await _new_chat(bot, chat_id, user)
        elif action == "sr":
            await wc.call("/staff", user.id, target_id=int(parts[2]), remove=True)
            await bot.send_message(chat_id, f"Доступ для {parts[2]} убран.")
    except WorkroomApiError as e:
        await bot.send_message(chat_id, f"⚠️ {e.detail}")
    except Exception:
        logger.exception("workroom callback %s failed", cb.data)
        await bot.send_message(chat_id, "⚠️ Не получилось, попробуйте ещё раз.")


async def _ack(cb: CallbackQuery, text: Optional[str] = None, alert: bool = False) -> None:
    """Answer a button press, best effort.

    Telegram accepts the answer only for a few seconds. On prod the first request
    after an idle spell can hang on the network for ~20 s (tg_session.py), so the
    answer arrives too late and raises "query is too old". The press itself has
    already done its work by then — losing the toast must not abort the handler.
    """
    try:
        await cb.answer(text, show_alert=alert)
    except Exception as e:
        logger.warning("workroom: callback answer failed: %s", e)


async def _on_access(cb: CallbackQuery, parts: list[str]) -> None:
    target = int(parts[2])
    name = _applicants.get(target, "")
    if parts[1] == "deny":
        await _ack(cb, "Отказано")
        await cb.message.edit_reply_markup(reply_markup=None)
        return
    admin = len(parts) > 3 and parts[3] == "1"
    try:
        await wc.call("/staff", cb.from_user.id, target_id=target, name=name, admin=admin)
    except WorkroomApiError as e:
        await _ack(cb, e.detail, alert=True)
        return
    await _ack(cb, "Доступ выдан")
    await cb.message.edit_text(
        f"✅ {_esc(name or target)} добавлен" + (" администратором" if admin else ""),
        parse_mode="HTML",
    )
    try:
        await cb.bot.send_message(target, "✅ Доступ открыт. Нажмите /start.", reply_markup=MENU)
    except Exception as e:
        logger.warning("workroom: cannot notify new staff %s: %s", target, e)


# ─── typed input, menu buttons, chat turns ─────────────────────


@router.message(F.text)
async def on_text(message: Message) -> None:
    user = message.from_user
    if not user or not message.text:
        return
    me = await _me(message.bot, message.chat.id, user)
    if not me:
        return
    text = message.text.strip()
    bot, chat_id = message.bot, message.chat.id

    if text == BTN_PROJECTS:
        await _projects_list(bot, chat_id, user)
        return
    if text == BTN_NEW:
        await _new_chat(bot, chat_id, user)
        return
    if text == BTN_CHATS:
        if me.get("project"):
            await _chats_list(bot, chat_id, user, me["project"]["id"], 0)
        else:
            await _projects_list(bot, chat_id, user)
        return

    pending = _pending.pop(user.id, None)
    if pending:
        await _on_pending(message, user, pending, text)
        return

    await _turn(message, user, text)


async def _on_pending(message: Message, user: User, pending: tuple[str, Any], text: str) -> None:
    kind, arg = pending
    bot, chat_id = message.bot, message.chat.id
    try:
        if kind == "new_project":
            project = (
                await wc.call(
                    "/projects", user.id, name=text, visibility=arg, user_name=_name(user)
                )
            )["project"]
            await _send_project_card(bot, chat_id, project, 0)
            await bot.send_message(
                chat_id,
                "Проект создан и выбран. Задайте 📝 инструкции или просто начните писать.",
                reply_markup=MENU,
            )
        elif kind == "instructions":
            value = "" if text == "-" else text
            project = (await wc.call(f"/projects/{arg}/update", user.id, instructions=value))[
                "project"
            ]
            await message.answer("📝 Инструкции сохранены." if value else "Инструкции очищены.")
            await _send_project_card(bot, chat_id, project)
        elif kind == "rename":
            project = (await wc.call(f"/projects/{arg}/update", user.id, name=text))["project"]
            await _send_project_card(bot, chat_id, project)
    except WorkroomApiError as e:
        await message.answer(f"⚠️ {e.detail}")


async def _turn(
    message: Message,
    user: User,
    text: str,
    files: Optional[list[tuple[bytes, str, str]]] = None,
) -> None:
    """One message to the assistant in the active (or replied-to) chat."""
    bot, chat_id = message.bot, message.chat.id
    reply = message.reply_to_message
    async with _lock(user.id):
        try:
            prep = await wc.call(
                "/prepare",
                user.id,
                user_name=_name(user),
                reply_to_chat_id=chat_id if reply else None,
                reply_to_message_id=reply.message_id if reply else None,
            )
        except WorkroomApiError as e:
            await message.answer(f"⚠️ {e.detail}")
            return
        session_id = prep["session_id"]
        project = prep["project"]
        if prep.get("branched"):
            await message.answer("↩ Продолжаю с выбранного места. Прежнее продолжение сохранено.")
        elif prep.get("new_chat"):
            await message.answer(
                f"🆕 Новый чат · {_vis_icon(project)} {_esc(project['name'])}", parse_mode="HTML"
            )

        image_ids: list[str] = []
        for data, filename, mime in files or []:
            try:
                meta = await wc.upload(session_id, data, filename, mime)
                image_ids.append(meta["id"])
            except WorkroomApiError as e:
                await message.answer(f"⚠️ «{filename}» не принят: {e.detail}")
        if files and not image_ids:
            return

        try:
            await bot.send_chat_action(chat_id, "typing")
        except Exception:
            pass
        ids: dict[str, Optional[str]] = {}
        sent: list[int] = []
        await render_stream(
            bot,
            chat_id,
            wc.stream(session_id, text, prep["system_prompt"], ids, image_ids or None),
            sent_ids=sent,
        )
        links: list[tuple[int, str, str]] = []
        if ids.get("user"):
            links.append((message.message_id, ids["user"], session_id))
        if ids.get("assistant"):
            links += [(m, ids["assistant"], session_id) for m in sent]
        await _link(user, chat_id, links)


# ─── files ─────────────────────────────────────────────────────


async def _download(bot: Bot, file_id: str) -> bytes:
    file_obj = await bot.get_file(file_id)
    bio = await bot.download_file(file_obj.file_path)
    return bio.read()


async def _collect(message: Message, user: User, item: tuple[bytes, str, str]) -> None:
    """Photos of one album arrive as separate updates — answer them once."""
    caption = (message.caption or "").strip()
    group = message.media_group_id
    if not group:
        await _turn(message, user, caption or _default_prompt([item]), [item])
        return
    entry = _albums.setdefault(group, {"message": message, "files": [], "caption": ""})
    entry["files"].append(item)
    if caption:
        entry["caption"] = caption
    if "task" not in entry:

        async def flush() -> None:
            await asyncio.sleep(ALBUM_WAIT)
            done = _albums.pop(group, None)
            if done:
                await _turn(
                    done["message"],
                    user,
                    done["caption"] or _default_prompt(done["files"]),
                    done["files"],
                )

        entry["task"] = asyncio.create_task(flush())


def _default_prompt(files: list[tuple[bytes, str, str]]) -> str:
    names = ", ".join(f"«{name}»" for _, name, _ in files)
    return f"📎 {names}. Изучи материал и коротко скажи, что в нём важного для проекта."


@router.message(F.document)
async def on_document(message: Message) -> None:
    user, doc = message.from_user, message.document
    if not user or not doc or not await _me(message.bot, message.chat.id, user):
        return
    if doc.file_size and doc.file_size > TG_DOWNLOAD_LIMIT:
        await message.answer(
            f"Файл {doc.file_size // (1024 * 1024)} МБ: Telegram отдаёт ботам файлы "
            "только до 20 МБ. Сожмите его или разбейте на части."
        )
        return
    try:
        data = await _download(message.bot, doc.file_id)
    except Exception:
        logger.exception("workroom: document download failed")
        await message.answer("Не удалось скачать файл, попробуйте ещё раз.")
        return
    await _collect(message, user, (data, doc.file_name or "file", doc.mime_type or ""))


@router.message(F.photo)
async def on_photo(message: Message) -> None:
    user = message.from_user
    if not user or not message.photo or not await _me(message.bot, message.chat.id, user):
        return
    photo = message.photo[-1]
    try:
        data = await _download(message.bot, photo.file_id)
    except Exception:
        logger.exception("workroom: photo download failed")
        await message.answer("Не удалось скачать фото, попробуйте ещё раз.")
        return
    await _collect(message, user, (data, f"photo_{photo.file_unique_id}.jpg", "image/jpeg"))


@router.message()
async def on_other(message: Message) -> None:
    """Voice, stickers, etc. — don't let them fall through to the public handlers."""
    if message.from_user and await _me(message.bot, message.chat.id, message.from_user):
        await message.answer("Пока понимаю текст, файлы и фото.")
