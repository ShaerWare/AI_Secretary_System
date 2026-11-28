"""Workroom: staff projects in a Telegram bot, like Claude Projects.

A project groups chats (ordinary ``chat_sessions``, so branching, history and
LLM routing are the existing ones) under a name and standing instructions.
Projects are ``shared`` (every staff member of the bot sees them) or
``private`` (only the owner). People are Telegram user ids — the staff of a
bot are listed in ``system_config.workroom``, not in ``users``.

All four tables are new and created by ``create_all`` — no migration.
"""

from datetime import datetime
from typing import Any, Optional

from sqlalchemy import BigInteger, Boolean, DateTime, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from db.database import Base


def _iso(value: Optional[datetime]) -> Optional[str]:
    return value.isoformat() + "Z" if value else None


class WorkProject(Base):
    __tablename__ = "work_projects"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    workspace_id: Mapped[int] = mapped_column(Integer, default=1, index=True)
    bot_id: Mapped[str] = mapped_column(String(50), index=True)
    name: Mapped[str] = mapped_column(String(200))
    # Standing instructions, read live into every message of every chat.
    instructions: Mapped[str] = mapped_column(Text, default="")
    visibility: Mapped[str] = mapped_column(String(10), default="shared")  # shared|private
    owner_tg_id: Mapped[int] = mapped_column(BigInteger, index=True)
    owner_name: Mapped[str] = mapped_column(String(200), default="")
    archived: Mapped[bool] = mapped_column(Boolean, default=False)
    created: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "bot_id": self.bot_id,
            "name": self.name,
            "instructions": self.instructions or "",
            "visibility": self.visibility,
            "owner_tg_id": self.owner_tg_id,
            "owner_name": self.owner_name,
            "archived": bool(self.archived),
            "created": _iso(self.created),
            "updated": _iso(self.updated),
        }


class WorkProjectChat(Base):
    """A chat session belonging to a project."""

    __tablename__ = "work_project_chats"

    session_id: Mapped[str] = mapped_column(String(50), primary_key=True)
    project_id: Mapped[int] = mapped_column(Integer, index=True)
    author_tg_id: Mapped[int] = mapped_column(BigInteger)
    author_name: Mapped[str] = mapped_column(String(200), default="")
    created: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class WorkUserState(Base):
    """Where a staff member is right now: active project and chat."""

    __tablename__ = "work_user_state"
    __table_args__ = (UniqueConstraint("bot_id", "tg_user_id", name="uq_work_user_state"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    bot_id: Mapped[str] = mapped_column(String(50))
    tg_user_id: Mapped[int] = mapped_column(BigInteger)
    project_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    session_id: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    updated: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )


class WorkMessageLink(Base):
    """Telegram message → chat message, so a reply to it continues from there."""

    __tablename__ = "work_message_links"
    __table_args__ = (
        UniqueConstraint("bot_id", "tg_chat_id", "tg_message_id", name="uq_work_message_link"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    bot_id: Mapped[str] = mapped_column(String(50))
    tg_chat_id: Mapped[int] = mapped_column(BigInteger)
    tg_message_id: Mapped[int] = mapped_column(BigInteger)
    session_id: Mapped[str] = mapped_column(String(50), index=True)
    message_id: Mapped[str] = mapped_column(String(50))
    created: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
