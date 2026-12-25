"""Email channel: mailbox settings and the letter log."""

import json
import logging
import re
from datetime import datetime, timedelta
from typing import Any, Optional

from sqlalchemy import delete, func, select

from db.database import AsyncSessionLocal
from db.retry import retry_on_busy
from modules.channels.email.models import EmailInstance, EmailMessage


logger = logging.getLogger(__name__)

SMTP_SECURITY = ("ssl", "starttls", "none")
RAG_MODES = ("all", "selected", "none")
MIN_POLL_INTERVAL = 30

_JSON_LIST_FIELDS = ("knowledge_collection_ids", "allowed_senders", "blocked_senders")
_SECRET_FIELDS = ("imap_password", "smtp_password")
_EDITABLE = {
    "name",
    "description",
    "enabled",
    "email_address",
    "display_name",
    "imap_host",
    "imap_port",
    "imap_ssl",
    "imap_username",
    "imap_password",
    "imap_folder",
    "smtp_host",
    "smtp_port",
    "smtp_security",
    "smtp_username",
    "smtp_password",
    "save_to_sent",
    "poll_interval",
    "llm_backend",
    "system_prompt",
    "llm_params",
    "rag_mode",
    "knowledge_collection_ids",
    "signature",
    "allowed_senders",
    "blocked_senders",
    "max_replies_per_hour",
}


class EmailChannelError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


def _slug(name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return (base or "mail")[:40]


def _apply(row: EmailInstance, data: dict[str, Any]) -> None:
    for key, value in data.items():
        if key not in _EDITABLE:
            continue
        if key in _SECRET_FIELDS:
            # Empty = keep the stored password (the form never receives it back).
            if value:
                setattr(row, key, value)
            continue
        if key in _JSON_LIST_FIELDS:
            items = [
                str(v).strip() if key != "knowledge_collection_ids" else int(v) for v in value or []
            ]
            items = [v for v in items if v != ""]
            setattr(row, key, json.dumps(items, ensure_ascii=False) if items else None)
            continue
        if key == "llm_params":
            setattr(row, key, json.dumps(value, ensure_ascii=False) if value else None)
            continue
        if key == "smtp_security" and value not in SMTP_SECURITY:
            raise EmailChannelError(f"smtp_security: одно из {', '.join(SMTP_SECURITY)}")
        if key == "rag_mode" and value not in RAG_MODES:
            value = "all" if value not in ("collection",) else "selected"
        if key == "poll_interval":
            value = max(MIN_POLL_INTERVAL, int(value or 60))
        if key in ("email_address", "imap_username", "smtp_username") and value:
            value = value.strip()
            if key == "email_address":
                value = value.lower()
        setattr(row, key, value)


class EmailInstanceService:
    # ─── Instances ─────────────────────────────────────────────

    async def list_instances(
        self,
        enabled_only: bool = False,
        owner_id: Optional[int] = None,
        workspace_id: Optional[int] = None,
    ) -> list[dict]:
        async with AsyncSessionLocal() as session:
            query = select(EmailInstance).order_by(EmailInstance.name)
            if enabled_only:
                query = query.where(EmailInstance.enabled.is_(True))
            if workspace_id is not None:
                query = query.where(EmailInstance.workspace_id == workspace_id)
            if owner_id is not None:
                query = query.where(EmailInstance.owner_id == owner_id)
            rows = (await session.execute(query)).scalars().all()
            return [r.to_dict() for r in rows]

    async def get_instance(
        self,
        instance_id: str,
        owner_id: Optional[int] = None,
        workspace_id: Optional[int] = None,
        include_secrets: bool = False,
    ) -> Optional[dict]:
        async with AsyncSessionLocal() as session:
            row = await session.get(EmailInstance, instance_id)
            if not row:
                return None
            if workspace_id is not None and row.workspace_id != workspace_id:
                return None
            if owner_id is not None and row.owner_id != owner_id:
                return None
            return row.to_dict(include_secrets=include_secrets)

    @retry_on_busy()
    async def create_instance(self, data: dict[str, Any]) -> dict:
        name = (data.get("name") or "").strip()
        if not name:
            raise EmailChannelError("Укажите название")
        async with AsyncSessionLocal() as session:
            if await session.scalar(select(EmailInstance.id).where(EmailInstance.name == name)):
                raise EmailChannelError("Ящик с таким названием уже есть", 409)
            base = _slug(data.get("id") or name)
            instance_id, n = base, 1
            while await session.get(EmailInstance, instance_id):
                n += 1
                instance_id = f"{base}-{n}"
            row = EmailInstance(
                id=instance_id,
                name=name,
                owner_id=data.get("owner_id"),
                workspace_id=data.get("workspace_id") or 1,
            )
            _apply(row, {k: v for k, v in data.items() if k != "name"})
            if not row.imap_username:
                row.imap_username = row.email_address
            session.add(row)
            await session.commit()
            await session.refresh(row)
            return row.to_dict()

    @retry_on_busy()
    async def update_instance(self, instance_id: str, data: dict[str, Any]) -> Optional[dict]:
        async with AsyncSessionLocal() as session:
            row = await session.get(EmailInstance, instance_id)
            if not row:
                return None
            new_name = (data.get("name") or "").strip()
            if new_name and new_name != row.name:
                clash = await session.scalar(
                    select(EmailInstance.id).where(
                        EmailInstance.name == new_name, EmailInstance.id != instance_id
                    )
                )
                if clash:
                    raise EmailChannelError("Ящик с таким названием уже есть", 409)
            folder_before = (row.imap_folder, row.imap_host, row.imap_username)
            _apply(row, data)
            if (row.imap_folder, row.imap_host, row.imap_username) != folder_before:
                # Another mailbox or folder: its UIDs mean nothing to the old counter.
                row.last_uid = 0
                row.uid_validity = None
            row.updated = datetime.utcnow()
            await session.commit()
            await session.refresh(row)
            return row.to_dict()

    @retry_on_busy()
    async def delete_instance(self, instance_id: str) -> bool:
        async with AsyncSessionLocal() as session:
            row = await session.get(EmailInstance, instance_id)
            if not row:
                return False
            await session.delete(row)
            await session.execute(
                delete(EmailMessage).where(EmailMessage.instance_id == instance_id)
            )
            await session.commit()
            return True

    @retry_on_busy()
    async def save_poll_state(
        self,
        instance_id: str,
        *,
        last_uid: Optional[int] = None,
        uid_validity: Optional[int] = None,
        error: Optional[str] = None,
    ) -> None:
        async with AsyncSessionLocal() as session:
            row = await session.get(EmailInstance, instance_id)
            if not row:
                return
            if last_uid is not None:
                row.last_uid = last_uid
            if uid_validity is not None:
                row.uid_validity = uid_validity
            row.last_poll_at = datetime.utcnow()
            row.last_error = error
            await session.commit()

    # ─── Letter log ────────────────────────────────────────────

    @retry_on_busy()
    async def log_message(self, **fields: Any) -> int:
        attachments = fields.pop("attachments", None)
        async with AsyncSessionLocal() as session:
            row = EmailMessage(
                **fields,
                attachments=json.dumps(attachments, ensure_ascii=False) if attachments else None,
            )
            if row.preview:
                row.preview = row.preview[:1000]
            if row.subject:
                row.subject = row.subject[:500]
            session.add(row)
            await session.commit()
            return row.id

    async def seen_message_id(self, instance_id: str, message_id: str) -> bool:
        if not message_id:
            return False
        async with AsyncSessionLocal() as session:
            found = await session.scalar(
                select(EmailMessage.id)
                .where(
                    EmailMessage.instance_id == instance_id,
                    EmailMessage.direction == "in",
                    EmailMessage.message_id == message_id,
                )
                .limit(1)
            )
            return found is not None

    async def replies_last_hour(self, instance_id: str, address: str) -> int:
        since = datetime.utcnow() - timedelta(hours=1)
        async with AsyncSessionLocal() as session:
            return (
                await session.scalar(
                    select(func.count(EmailMessage.id)).where(
                        EmailMessage.instance_id == instance_id,
                        EmailMessage.address == address,
                        EmailMessage.direction == "out",
                        EmailMessage.status == "sent",
                        EmailMessage.created >= since,
                    )
                )
                or 0
            )

    async def thread_context(self, instance_id: str, address: str) -> dict[str, Any]:
        """Subject and threading headers for the next letter to ``address``.

        The reply goes into the thread of the client's latest letter.
        """
        async with AsyncSessionLocal() as session:
            row = await session.scalar(
                select(EmailMessage)
                .where(
                    EmailMessage.instance_id == instance_id,
                    EmailMessage.address == address,
                    EmailMessage.direction == "in",
                    EmailMessage.status == "processed",
                )
                .order_by(EmailMessage.created.desc())
                .limit(1)
            )
            if not row:
                return {"subject": "", "message_id": None, "references": []}
            return {
                "subject": row.subject or "",
                "message_id": row.message_id,
                "references": (row.references or "").split(),
            }

    async def list_messages(
        self, instance_id: str, limit: int = 100, address: Optional[str] = None
    ) -> list[dict]:
        async with AsyncSessionLocal() as session:
            query = select(EmailMessage).where(EmailMessage.instance_id == instance_id)
            if address:
                query = query.where(EmailMessage.address == address.lower())
            query = query.order_by(EmailMessage.created.desc()).limit(min(max(limit, 1), 500))
            return [r.to_dict() for r in (await session.execute(query)).scalars().all()]


email_instance_service = EmailInstanceService()
