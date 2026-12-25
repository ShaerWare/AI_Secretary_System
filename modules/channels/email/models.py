"""Email channel models: a mailbox the assistant answers, and its message log."""

import json
from datetime import datetime
from typing import Any, Optional

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from db.database import Base


def _iso(value: Optional[datetime]) -> Optional[str]:
    """Naive UTC → ISO with an explicit zone, so the browser doesn't read it as local."""
    return value.isoformat() + "Z" if value else None


def _json_list(raw: Optional[str]) -> list:
    if not raw:
        return []
    try:
        value = json.loads(raw)
    except (TypeError, ValueError):
        return []
    return value if isinstance(value, list) else []


def _mask(secret: Optional[str]) -> str:
    return "***" + secret[-2:] if secret and len(secret) > 4 else ("***" if secret else "")


class EmailInstance(Base):
    """One mailbox: IMAP for incoming mail, SMTP for replies, the assistant's settings."""

    __tablename__ = "email_instances"

    id: Mapped[str] = mapped_column(String(50), primary_key=True)  # slug, e.g. "sales-mail"
    name: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    # Off = the mailbox is not polled at all.
    enabled: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    owner_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id"), nullable=True, index=True
    )
    workspace_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("workspaces.id"), nullable=False, server_default="1"
    )

    # Mailbox identity
    email_address: Mapped[str] = mapped_column(String(255), default="")
    display_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    # IMAP (incoming)
    imap_host: Mapped[str] = mapped_column(String(255), default="")
    imap_port: Mapped[int] = mapped_column(Integer, default=993)
    imap_ssl: Mapped[bool] = mapped_column(Boolean, default=True)
    imap_username: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    imap_password: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    imap_folder: Mapped[str] = mapped_column(String(255), default="INBOX")

    # SMTP (outgoing): security "ssl" (465) | "starttls" (587) | "none"
    smtp_host: Mapped[str] = mapped_column(String(255), default="")
    smtp_port: Mapped[int] = mapped_column(Integer, default=465)
    smtp_security: Mapped[str] = mapped_column(String(20), default="ssl")
    # Empty → the IMAP login and password are reused (true for almost every provider).
    smtp_username: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    smtp_password: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    # Put a copy of each reply into the mailbox's Sent folder (Yandex, Mail.ru and
    # most corporate servers don't do it for SMTP; Gmail does — then switch off).
    save_to_sent: Mapped[bool] = mapped_column(Boolean, default=True)

    poll_interval: Mapped[int] = mapped_column(Integer, default=60)  # seconds

    # AI
    llm_backend: Mapped[str] = mapped_column(String(50), default="vllm")
    system_prompt: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    llm_params: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON
    rag_mode: Mapped[str] = mapped_column(String(20), default="all", server_default="all")
    knowledge_collection_ids: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    # Appended to every reply under "-- ".
    signature: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Access control: JSON lists of addresses or "@domain" entries.
    allowed_senders: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    blocked_senders: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    # Loop guard: at most this many replies to one address per hour.
    max_replies_per_hour: Mapped[int] = mapped_column(Integer, default=5)

    # Polling state. Messages are tracked by IMAP UID; a changed UIDVALIDITY
    # means the folder was rebuilt and the counter starts over.
    last_uid: Mapped[int] = mapped_column(Integer, default=0)
    uid_validity: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    last_poll_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    last_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    created: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    def to_dict(self, include_secrets: bool = False) -> dict[str, Any]:
        result: dict[str, Any] = {
            "id": self.id,
            "owner_id": self.owner_id,
            "workspace_id": self.workspace_id,
            "name": self.name,
            "description": self.description,
            "enabled": bool(self.enabled),
            "email_address": self.email_address,
            "display_name": self.display_name,
            "imap_host": self.imap_host,
            "imap_port": self.imap_port,
            "imap_ssl": bool(self.imap_ssl),
            "imap_username": self.imap_username,
            "imap_password_masked": _mask(self.imap_password),
            "imap_folder": self.imap_folder or "INBOX",
            "smtp_host": self.smtp_host,
            "smtp_port": self.smtp_port,
            "smtp_security": self.smtp_security or "ssl",
            "smtp_username": self.smtp_username,
            "smtp_password_masked": _mask(self.smtp_password),
            "save_to_sent": bool(self.save_to_sent),
            "poll_interval": self.poll_interval or 60,
            "llm_backend": self.llm_backend,
            "system_prompt": self.system_prompt,
            "llm_params": json.loads(self.llm_params) if self.llm_params else None,
            "rag_mode": self.rag_mode or "all",
            "knowledge_collection_ids": _json_list(self.knowledge_collection_ids),
            "signature": self.signature,
            "allowed_senders": _json_list(self.allowed_senders),
            "blocked_senders": _json_list(self.blocked_senders),
            "max_replies_per_hour": self.max_replies_per_hour,
            "last_uid": self.last_uid,
            "last_poll_at": _iso(self.last_poll_at),
            "last_error": self.last_error,
            "created": _iso(self.created),
            "updated": _iso(self.updated),
        }
        if include_secrets:
            result["imap_password"] = self.imap_password
            result["smtp_password"] = self.smtp_password
            result["uid_validity"] = self.uid_validity
        return result


class EmailMessage(Base):
    """Every letter the channel received or sent — threading and the log in the panel.

    ``message_id`` is the RFC 5322 Message-ID: a reply carries it in
    In-Reply-To/References, so the client's mail program files our answer into
    the same thread.
    """

    __tablename__ = "email_messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    instance_id: Mapped[str] = mapped_column(String(50), index=True)
    direction: Mapped[str] = mapped_column(String(3))  # "in" | "out"
    # The client's address (sender of "in", recipient of "out").
    address: Mapped[str] = mapped_column(String(255), index=True)
    subject: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    message_id: Mapped[Optional[str]] = mapped_column(String(500), nullable=True, index=True)
    in_reply_to: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    references: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    imap_uid: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    session_id: Mapped[Optional[str]] = mapped_column(String(50), nullable=True, index=True)
    preview: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    attachments: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON names
    # in: processed | skipped | error; out: sent | failed | queued
    status: Mapped[str] = mapped_column(String(20), default="processed")
    note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)

    __table_args__ = (Index("ix_email_messages_thread", "instance_id", "address", "direction"),)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "instance_id": self.instance_id,
            "direction": self.direction,
            "address": self.address,
            "subject": self.subject,
            "message_id": self.message_id,
            "session_id": self.session_id,
            "preview": self.preview,
            "attachments": _json_list(self.attachments),
            "status": self.status,
            "note": self.note,
            "created": _iso(self.created),
        }
