"""The email channel at work: poll mailboxes, let the assistant answer, send replies.

Runs inside the orchestrator (task ``email-poll``), not as a bot subprocess:
IMAP polling needs no webhook port, and the chat pipeline is called directly.

One conversation per client address: ``chat_sessions.source = "email"``,
``source_id = "<instance>:<address>"`` — the same shape as WhatsApp, so the
approval queue, monitoring and client cards treat both alike.
"""

import asyncio
import json
import logging
from datetime import datetime, timedelta
from typing import Any, Optional

from modules.channels.email import files as email_files
from modules.channels.email import mailbox
from modules.channels.email.parser import (
    ParsedEmail,
    build_message,
    markdown_to_plain,
    matches_address,
    parse_email,
    reply_subject,
)
from modules.channels.email.service import email_instance_service


logger = logging.getLogger(__name__)

SOURCE = "email"
MAX_INCOMING_ATTACHMENTS = 10
MAX_ATTACHMENT_BYTES = 20 * 1024 * 1024
MAX_ATTACHMENT_TEXT = 6000

EMAIL_STYLE = (
    "Ты отвечаешь клиенту письмом по электронной почте. Пиши обычным текстом, как "
    "деловое письмо: приветствие, суть, без markdown-таблиц и заголовков. Тему письма "
    "и подпись не пиши — они добавятся сами. Вложения клиента приходят текстом в "
    "блоках [Вложение: …]."
)

_locks: dict[str, asyncio.Lock] = {}


class DeliveryError(Exception):
    """The letter could not be sent."""


def session_source_id(instance_id: str, address: str) -> str:
    return f"{instance_id}:{address.lower()}"


# ─── Polling ───────────────────────────────────────────────────


def instance_lock(instance_id: str) -> asyncio.Lock:
    """Held while the mailbox is being polled."""
    return _locks.setdefault(instance_id, asyncio.Lock())


async def poll_all() -> None:
    """Task body: every enabled mailbox whose poll interval has passed, in parallel."""
    now = datetime.utcnow()
    due = []
    for inst in await email_instance_service.list_instances(enabled_only=True):
        last = inst.get("last_poll_at")
        interval = int(inst.get("poll_interval") or 60)
        if last:
            last_dt = datetime.fromisoformat(last.rstrip("Z"))
            if now - last_dt < timedelta(seconds=interval - 5):
                continue
        due.append(inst["id"])
    if due:
        await asyncio.gather(*(poll_instance(i) for i in due), return_exceptions=True)


async def poll_instance(instance_id: str) -> dict[str, Any]:
    """Fetch and answer new letters of one mailbox. A second call while busy is a no-op."""
    from modules.channels.universal.service import universal_service

    lock = instance_lock(instance_id)
    if lock.locked():
        return {"status": "busy"}
    async with lock:
        # A universal mailbox is answered by the server; twice would be one too many.
        if await universal_service.runs_on_server("email", instance_id):
            return {"status": "runs_on_server"}
        inst = await email_instance_service.get_instance(instance_id, include_secrets=True)
        if not inst:
            return {"status": "not_found"}
        try:
            result = await asyncio.to_thread(
                mailbox.fetch_new, inst, int(inst.get("last_uid") or 0), inst.get("uid_validity")
            )
        except mailbox.MailboxError as e:
            logger.warning("Email %s: %s", instance_id, e)
            await email_instance_service.save_poll_state(instance_id, error=str(e))
            return {"status": "error", "error": str(e)}
        except Exception as e:
            logger.exception("Email %s: poll failed", instance_id)
            await email_instance_service.save_poll_state(instance_id, error=str(e))
            return {"status": "error", "error": str(e)}

        if result.initialized:
            await email_instance_service.save_poll_state(
                instance_id, last_uid=result.last_uid, uid_validity=result.uid_validity
            )
            logger.info(
                "Email %s: started at UID %s (history skipped)", instance_id, result.last_uid
            )
            return {"status": "initialized", "last_uid": result.last_uid}

        handled = 0
        for uid, raw in result.messages:
            try:
                if raw:
                    await handle_incoming(inst, parse_email(raw), uid)
                    handled += 1
            except Exception as e:
                logger.exception("Email %s: letter uid %s failed", instance_id, uid)
                await email_instance_service.log_message(
                    instance_id=instance_id,
                    direction="in",
                    address="",
                    imap_uid=uid,
                    status="error",
                    note=f"Ошибка обработки: {e}",
                )
            # Saved after each letter: a restart mid-batch never answers twice.
            await email_instance_service.save_poll_state(
                instance_id, last_uid=uid, uid_validity=result.uid_validity
            )
        await email_instance_service.save_poll_state(
            instance_id, last_uid=result.last_uid, uid_validity=result.uid_validity
        )
        return {"status": "ok", "handled": handled}


# ─── One incoming letter ───────────────────────────────────────


def skip_reason(inst: dict, letter: ParsedEmail, own_address: str) -> str:
    """Why the assistant stays silent on this letter; empty — it answers."""
    address = letter.reply_address
    if not address or "@" not in address:
        return "нет адреса отправителя"
    if own_address and letter.from_addr == own_address:
        return "письмо от самого ящика"
    if letter.auto_reason:
        return letter.auto_reason
    if matches_address(address, inst.get("blocked_senders") or []):
        return "отправитель в чёрном списке"
    allowed = inst.get("allowed_senders") or []
    if allowed and not matches_address(address, allowed):
        return "отправителя нет в списке разрешённых"
    return ""


async def handle_incoming(inst: dict, letter: ParsedEmail, uid: Optional[int] = None) -> None:
    instance_id = inst["id"]
    own_address = (inst.get("email_address") or "").lower()
    address = letter.reply_address
    attachment_names = [a.filename for a in letter.attachments]
    base_log = {
        "instance_id": instance_id,
        "direction": "in",
        "address": address or letter.from_addr or "",
        "subject": letter.subject,
        "message_id": letter.message_id or None,
        "in_reply_to": letter.in_reply_to or None,
        "references": " ".join(letter.references) or None,
        "imap_uid": uid,
        "preview": letter.text[:1000],
        "attachments": attachment_names,
    }

    if letter.message_id and await email_instance_service.seen_message_id(
        instance_id, letter.message_id
    ):
        return

    reason = skip_reason(inst, letter, own_address)
    if not reason:
        limit = int(inst.get("max_replies_per_hour") or 0)
        if limit and await email_instance_service.replies_last_hour(instance_id, address) >= limit:
            reason = f"лимит {limit} ответов в час на адрес — защита от петли"
    if reason:
        logger.info("Email %s: letter from %s skipped — %s", instance_id, address, reason)
        await email_instance_service.log_message(**base_log, status="skipped", note=reason)
        return

    session = await _get_or_create_session(inst, address, letter)
    content, extra_data, unread = await _user_content(session["id"], letter)

    from modules.chat.service import chat_service

    await chat_service.add_message(session["id"], "user", content, extra_data=extra_data)
    await email_instance_service.log_message(
        **base_log,
        session_id=session["id"],
        status="processed",
        note=("Не прочитаны вложения: " + ", ".join(unread)) if unread else None,
    )

    reply = await _generate_reply(inst, session, content, extra_data)
    await _draft_kp_if_asked(inst, session, f"{letter.subject}\n{letter.text}")
    if not reply.strip():
        logger.warning("Email %s: empty reply for %s", instance_id, address)
        return

    from modules.outbound.service import outbound_service

    decision = await outbound_service.submit(
        SOURCE,
        instance_id,
        address,
        reply,
        session_id=session["id"],
        client_text=letter.text[:2000],
    )
    if decision.get("action") == "queued":
        await email_instance_service.log_message(
            instance_id=instance_id,
            direction="out",
            address=address,
            subject=reply_subject(letter.subject),
            session_id=session["id"],
            preview=reply[:1000],
            status="queued",
            note=f"Ждёт подтверждения (очередь #{decision.get('id')})",
        )
        if decision.get("ack_text"):
            try:
                await send_reply(instance_id, address, decision["ack_text"], allow_files=False)
            except DeliveryError as e:
                logger.warning(
                    "Email %s: acknowledgement to %s failed: %s", instance_id, address, e
                )
        return
    await send_reply(instance_id, address, reply, session_id=session["id"])


async def _get_or_create_session(inst: dict, address: str, letter: ParsedEmail) -> dict:
    from modules.chat.service import chat_service

    source_id = session_source_id(inst["id"], address)
    existing_id = await chat_service.find_channel_session(SOURCE, source_id)
    if existing_id:
        existing = await chat_service.get_session(existing_id)
        if existing:
            return existing
    who = letter.from_name or address
    session = await chat_service.create_session(
        title=f"✉ {who}"[:100],
        source=SOURCE,
        source_id=source_id,
        owner_id=None,  # a channel conversation, shared within the workspace
        rag_mode=inst.get("rag_mode") or "all",
        workspace_id=inst.get("workspace_id") or 1,
    )
    ids = inst.get("knowledge_collection_ids") or []
    if ids:
        session = (
            await chat_service.update_session(session["id"], knowledge_collection_ids=ids)
            or session
        )
    return session


async def _user_content(
    session_id: str, letter: ParsedEmail
) -> tuple[str, Optional[str], list[str]]:
    """The letter as one chat message: subject, new text, attachments as text + images."""
    from modules.chat.image_service import upload_file

    parts = []
    if letter.subject:
        parts.append(f"Тема: {letter.subject}")
    parts.append(letter.text or "(письмо без текста)")

    files_meta: list[dict] = []
    unread: list[str] = []
    for att in letter.attachments[:MAX_INCOMING_ATTACHMENTS]:
        if len(att.data) > MAX_ATTACHMENT_BYTES:
            unread.append(f"{att.filename} (больше 20 МБ)")
            continue
        try:
            meta = await upload_file(session_id, att.data, att.content_type, att.filename)
        except Exception as e:  # unsupported type, broken file
            logger.info("Email attachment %s not read: %s", att.filename, e)
            unread.append(att.filename)
            continue
        files_meta.append(
            {
                "id": meta["id"],
                "filename": meta["filename"],
                "url": f"/admin/chat/images/{session_id}/{meta['filename']}",
                "thumb_url": f"/admin/chat/images/{session_id}/{meta['id']}_thumb.jpg"
                if meta.get("is_image")
                else None,
                "original_name": meta.get("original_name") or att.filename,
                "mime_type": meta.get("mime_type"),
                "is_image": bool(meta.get("is_image")),
            }
        )
        text = (meta.get("ocr_text") or "").strip()
        kind = "изображение" if meta.get("is_image") else "файл"
        if text:
            parts.append(f"[Вложение: {att.filename} ({kind})]\n{text[:MAX_ATTACHMENT_TEXT]}")
        else:
            parts.append(f"[Вложение: {att.filename} ({kind}, текста нет)]")
    for name in unread:
        parts.append(f"[Вложение: {name} — прочитать не удалось]")
    for att in letter.attachments[MAX_INCOMING_ATTACHMENTS:]:
        unread.append(att.filename)

    extra = json.dumps({"images": files_meta}, ensure_ascii=False) if files_meta else None
    return "\n\n".join(parts), extra, unread


async def _resolve_llm(backend: Optional[str]):
    from app.dependencies import get_container

    llm = get_container().llm_service
    if backend and backend.startswith("cloud:"):
        from cloud_llm_service import CloudLLMService
        from modules.llm.service import cloud_provider_service

        try:
            config = await cloud_provider_service.get_provider_with_key(backend.split(":", 1)[1])
            if config:
                llm = CloudLLMService(config)
        except Exception as e:
            logger.warning("Email: cloud provider %s failed, default LLM used: %s", backend, e)
    return llm


def _system_prompt(inst: dict, llm) -> str:
    base = (inst.get("system_prompt") or "").strip()
    if not base and hasattr(llm, "get_system_prompt"):
        # A client channel with no prompt of its own answers with the service prompt.
        base = (llm.get_system_prompt() or "").strip()
    blocks = [b for b in (base, EMAIL_STYLE, email_files.prompt_block(inst["id"])) if b]
    return "\n\n".join(blocks)


async def _generate_reply(
    inst: dict, session: dict, content: str, extra_data: Optional[str]
) -> str:
    from app.dependencies import get_container
    from modules.chat.facade import ChatServiceImpl, chat_service_facade
    from modules.chat.router import _resolve_rag_config

    llm = await _resolve_llm(inst.get("llm_backend"))
    if not llm:
        raise RuntimeError("LLM недоступен")
    rag_mode, collection_ids = await _resolve_rag_config(session)
    facade = chat_service_facade or ChatServiceImpl(get_container())
    message = await facade.send_message(
        session["id"],
        content,
        llm_service=llm,
        session_data=session,
        system_prompt=_system_prompt(inst, llm),
        gen_params=inst.get("llm_params"),
        rag_mode=rag_mode,
        collection_ids=collection_ids,
        extra_data=extra_data,
    )
    return (message or {}).get("content") or ""


async def _draft_kp_if_asked(inst: dict, session: dict, client_text: str) -> None:
    """The client asked for a КП by mail → a draft for the manager.

    ``client_text`` is what the person wrote, without attachments: an attached
    invoice is not a request. The answer to the letter must not depend on this.
    """
    from modules.kp.extract import is_kp_request

    if not is_kp_request(client_text):
        return
    try:
        from modules.chat.router import _resolve_rag_config
        from modules.kp.service import kp_service

        rag_mode, collection_ids = await _resolve_rag_config(session)
        llm = await _resolve_llm(inst.get("llm_backend"))
        kp_service.schedule_auto_draft(session, client_text, llm, rag_mode, collection_ids)
    except Exception:
        logger.exception("Email %s: КП draft was not started", inst["id"])


# ─── Sending ───────────────────────────────────────────────────


def _with_signature(body: str, signature: Optional[str]) -> str:
    signature = (signature or "").strip()
    return f"{body}\n\n-- \n{signature}" if signature else body


async def send_reply(
    instance_id: str,
    address: str,
    text: str,
    *,
    session_id: Optional[str] = None,
    allow_files: bool = True,
) -> dict[str, Any]:
    """Send ``text`` to ``address`` as a reply in the client's latest thread.

    ``[[файл: …]]`` markers become attachments from the mailbox's library.
    Used for direct replies and by the approval queue (``outbound.sender``).
    """
    inst = await email_instance_service.get_instance(instance_id, include_secrets=True)
    if not inst:
        raise DeliveryError(f"Почтовый ящик {instance_id} не найден")
    if not inst.get("email_address"):
        raise DeliveryError("У ящика не указан адрес отправителя")

    if allow_files:
        body, attachments, missing = email_files.extract_attachments(instance_id, text)
    else:
        body, attachments, missing = text, [], []
    if missing:
        logger.warning("Email %s: files not in the library: %s", instance_id, missing)
    thread = await email_instance_service.thread_context(instance_id, address)
    msg = build_message(
        from_addr=inst["email_address"],
        from_name=inst.get("display_name"),
        to_addr=address,
        subject=reply_subject(thread["subject"]),
        body=_with_signature(markdown_to_plain(body), inst.get("signature")),
        in_reply_to=thread["message_id"],
        references=thread["references"],
        attachments=attachments,
    )
    names = [a[0] for a in attachments]
    try:
        await asyncio.to_thread(mailbox.send, inst, msg)
    except mailbox.MailboxError as e:
        await email_instance_service.log_message(
            instance_id=instance_id,
            direction="out",
            address=address,
            subject=str(msg["Subject"]),
            message_id=str(msg["Message-ID"]),
            session_id=session_id,
            preview=body[:1000],
            attachments=names,
            status="failed",
            note=str(e),
        )
        raise DeliveryError(str(e)) from e

    if inst.get("save_to_sent"):
        await asyncio.to_thread(mailbox.append_to_sent, inst, msg)
    note = ("Нет в библиотеке: " + ", ".join(missing)) if missing else None
    await email_instance_service.log_message(
        instance_id=instance_id,
        direction="out",
        address=address,
        subject=str(msg["Subject"]),
        message_id=str(msg["Message-ID"]),
        in_reply_to=thread["message_id"],
        session_id=session_id,
        preview=body[:1000],
        attachments=names,
        status="sent",
        note=note,
    )
    logger.info("Email %s → %s sent (%d attachment(s))", instance_id, address, len(names))
    return {"message_id": str(msg["Message-ID"]), "attachments": names, "missing": missing}
