"""Telephony services."""

import logging
from datetime import datetime, timedelta
from typing import List, Optional

from db.database import AsyncSessionLocal
from db.repositories import GSMCallLogRepository, GSMSMSLogRepository
from db.retry import retry_on_busy


logger = logging.getLogger(__name__)


class GSMService:
    """Async wrapper for GSM call and SMS log repositories."""

    async def create_call(
        self,
        direction: str,
        state: str,
        caller_number: str,
        call_id: Optional[str] = None,
    ) -> dict:
        """Create a new call log entry."""
        async with AsyncSessionLocal() as session:
            repo = GSMCallLogRepository(session)
            call = await repo.create_call(direction, state, caller_number, call_id)
            await session.commit()
            return call.to_dict()

    async def update_call_state(
        self,
        call_id: str,
        state: str,
        answered_at: Optional[datetime] = None,
        ended_at: Optional[datetime] = None,
    ) -> Optional[dict]:
        """Update call state."""
        async with AsyncSessionLocal() as session:
            repo = GSMCallLogRepository(session)
            call = await repo.update_call_state(call_id, state, answered_at, ended_at)
            await session.commit()
            return call.to_dict() if call else None

    @retry_on_busy()
    async def create_call_once(
        self,
        direction: str,
        state: str,
        caller_number: str,
        call_id: str,
    ) -> bool:
        """Create a call log row only if `call_id` is not present yet (idempotent import)."""
        async with AsyncSessionLocal() as session:
            repo = GSMCallLogRepository(session)
            if await repo.get_by_id(call_id):
                return False
            await repo.create_call(direction, state, caller_number, call_id)
            await session.commit()
            return True

    @retry_on_busy()
    async def update_call_number(self, call_id: str, caller_number: str) -> bool:
        """Update caller number once CLIP delivers it."""
        async with AsyncSessionLocal() as session:
            repo = GSMCallLogRepository(session)
            call = await repo.update_call_number(call_id, caller_number)
            await session.commit()
            return call is not None

    async def get_recent_calls(
        self,
        limit: int = 50,
        offset: int = 0,
        state: Optional[str] = None,
    ) -> List[dict]:
        """Get recent calls."""
        async with AsyncSessionLocal() as session:
            repo = GSMCallLogRepository(session)
            calls = await repo.get_recent_calls(limit, offset, state)
            return [c.to_dict() for c in calls]

    async def count_calls(self, state: Optional[str] = None) -> int:
        """Count calls."""
        async with AsyncSessionLocal() as session:
            repo = GSMCallLogRepository(session)
            return await repo.count_calls(state)

    async def create_sms(
        self,
        direction: str,
        number: str,
        text: str,
        status: str,
    ) -> dict:
        """Create SMS log entry."""
        async with AsyncSessionLocal() as session:
            repo = GSMSMSLogRepository(session)
            sms = await repo.create_sms(direction, number, text, status)
            await session.commit()
            return sms.to_dict()

    @retry_on_busy()
    async def create_sms_dedup(
        self,
        direction: str,
        number: str,
        text: str,
        status: str,
        dedup_days: int = 7,
    ) -> bool:
        """Save SMS unless an identical number+text was stored within `dedup_days`.

        Returns True if the message was saved, False if it was a duplicate.
        """
        async with AsyncSessionLocal() as session:
            repo = GSMSMSLogRepository(session)
            since = datetime.utcnow() - timedelta(days=dedup_days)
            if await repo.find_duplicate(number, text, since):
                logger.debug(f"SMS duplicate skipped: {number}")
                return False
            await repo.create_sms(direction, number, text, status)
            await session.commit()
            return True

    async def get_recent_sms(self, limit: int = 50, offset: int = 0) -> List[dict]:
        """Get recent SMS messages."""
        async with AsyncSessionLocal() as session:
            repo = GSMSMSLogRepository(session)
            messages = await repo.get_recent_sms(limit, offset)
            return [m.to_dict() for m in messages]

    async def count_sms(self) -> int:
        """Count SMS messages."""
        async with AsyncSessionLocal() as session:
            repo = GSMSMSLogRepository(session)
            return await repo.count_sms()

    async def get_conversations(self, limit: int = 50, offset: int = 0) -> List[dict]:
        """Get SMS conversations grouped by phone number."""
        async with AsyncSessionLocal() as session:
            repo = GSMSMSLogRepository(session)
            return await repo.get_conversations(limit, offset)

    async def count_conversations(self) -> int:
        """Count unique conversation threads."""
        async with AsyncSessionLocal() as session:
            repo = GSMSMSLogRepository(session)
            return await repo.count_conversations()

    async def get_messages_by_number(
        self, number: str, limit: int = 100, offset: int = 0
    ) -> List[dict]:
        """Get SMS messages for a specific phone number."""
        async with AsyncSessionLocal() as session:
            repo = GSMSMSLogRepository(session)
            messages = await repo.get_messages_by_number(number, limit, offset)
            return [m.to_dict() for m in messages]

    async def get_calls_by_number(
        self, number: str, limit: int = 50, offset: int = 0
    ) -> List[dict]:
        """Get calls for a specific phone number."""
        async with AsyncSessionLocal() as session:
            repo = GSMCallLogRepository(session)
            calls = await repo.get_calls_by_number(number, limit, offset)
            return [c.to_dict() for c in calls]


# Singleton
gsm_service = GSMService()
