"""Telephony models: GSM call and SMS logs."""

from datetime import datetime
from typing import Any, Optional

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from db.database import Base


class GSMCallLog(Base):
    """GSM call history log."""

    __tablename__ = "gsm_call_logs"

    id: Mapped[str] = mapped_column(String(50), primary_key=True)
    direction: Mapped[str] = mapped_column(String(10), index=True)  # incoming/outgoing
    state: Mapped[str] = mapped_column(String(20), index=True)
    caller_number: Mapped[str] = mapped_column(String(20), index=True)
    started_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    answered_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    ended_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    duration_seconds: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    transcript_preview: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    audio_file_path: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    sms_sent: Mapped[bool] = mapped_column(Boolean, default=False)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "direction": self.direction,
            "state": self.state,
            "caller_number": self.caller_number,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "answered_at": self.answered_at.isoformat() if self.answered_at else None,
            "ended_at": self.ended_at.isoformat() if self.ended_at else None,
            "duration_seconds": self.duration_seconds,
            "transcript_preview": self.transcript_preview,
            "sms_sent": self.sms_sent,
            "has_recording": bool(self.audio_file_path),
        }


class GSMSMSLog(Base):
    """GSM SMS message log."""

    __tablename__ = "gsm_sms_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    direction: Mapped[str] = mapped_column(String(10), index=True)  # incoming/outgoing
    number: Mapped[str] = mapped_column(String(20), index=True)
    text: Mapped[str] = mapped_column(Text)
    sent_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    status: Mapped[str] = mapped_column(String(20))  # sent/delivered/failed/received

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "direction": self.direction,
            "number": self.number,
            "text": self.text,
            "sent_at": self.sent_at.isoformat() if self.sent_at else None,
            "status": self.status,
        }


# Call analysis pipeline statuses
ANALYSIS_PENDING = "pending"  # recording saved, waiting in the queue
ANALYSIS_TRANSCRIBING = "transcribing"
ANALYSIS_SUMMARIZING = "summarizing"
ANALYSIS_DONE = "done"
ANALYSIS_FAILED = "failed"


class GSMCallAnalysis(Base):
    """What was said on a recorded call: transcript, summary, КП intent.

    One row per call (``call_id`` = ``gsm_call_logs.id``). Created by
    ``create_all`` — a separate table so the call log needs no migration.
    """

    __tablename__ = "gsm_call_analyses"

    call_id: Mapped[str] = mapped_column(String(50), primary_key=True)
    status: Mapped[str] = mapped_column(String(20), default=ANALYSIS_PENDING, index=True)
    # [{"speaker": "client"|"us", "start": float, "end": float, "text": str}]
    transcript: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    stt_engine: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    kp_needed: Mapped[bool] = mapped_column(Boolean, default=False)
    kp_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    # extract_request() output + catalog matches: {customer, items, priced, flags, ...}
    kp_request: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
    kp_quote_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    def to_dict(self) -> dict:
        return {
            "call_id": self.call_id,
            "status": self.status,
            "transcript": self.transcript or [],
            "stt_engine": self.stt_engine,
            "summary": self.summary,
            "kp_needed": bool(self.kp_needed),
            "kp_reason": self.kp_reason,
            "kp_request": self.kp_request,
            "kp_quote_id": self.kp_quote_id,
            "error": self.error,
            "updated_at": self.updated_at.isoformat() + "Z" if self.updated_at else None,
        }

    def brief(self) -> dict:
        """What the call list shows next to each call."""
        return {
            "status": self.status,
            "kp_needed": bool(self.kp_needed),
            "kp_quote_id": self.kp_quote_id,
            "has_summary": bool(self.summary),
        }
