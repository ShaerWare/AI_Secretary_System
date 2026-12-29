"""Universal channel instances: one bot/widget/mailbox kept on both machines."""

from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from db.database import Base


class UniversalInstance(Base):
    """A row exists ⇔ the instance is (or was) universal.

    ``state``: ``active``; ``moving`` — the workstation has stopped it and is
    handing it to the server, delivery not confirmed yet; ``released`` — server
    side only: given back to the workstation, the copy is switched off.
    """

    __tablename__ = "universal_instances"

    kind: Mapped[str] = mapped_column(String(20), primary_key=True)  # telegram | widget | email
    instance_id: Mapped[str] = mapped_column(String(50), primary_key=True)
    state: Mapped[str] = mapped_column(String(20), default="active")
    # Hash of the settings both machines had at the last sync (workstation side).
    base_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    # JSON list: knowledge collections the other machine has and this one doesn't.
    missing_collections: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    warnings: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON list
    last_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    synced_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
