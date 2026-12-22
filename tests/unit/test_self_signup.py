"""Self-registration (modules/core/signup.py): phrase, proof-of-work, LLM pin, DB flow."""

import hashlib
import time
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException

from auth_manager import User
from modules.core import signup


# ---------------------------------------------------------------- phrase


def test_wordlist_is_bip39():
    words = signup.wordlist()
    assert len(words) == 2048
    assert words[0] == "abandon" and words[-1] == "zoo"


def test_generate_phrase_is_12_known_words_and_random():
    a, b = signup.generate_phrase(), signup.generate_phrase()
    assert len(a) == 12 and set(a) <= set(signup.wordlist())
    assert a != b


def test_normalize_phrase_tolerates_case_spacing_and_numbering():
    words = signup.generate_phrase()
    canonical = " ".join(words)
    messy = "\n".join(f"{i}. {w.upper()}," for i, w in enumerate(words, 1))
    assert signup.normalize_phrase(messy) == canonical
    assert signup.recovery_hash(signup.normalize_phrase(messy)) == signup.recovery_hash(canonical)


@pytest.mark.parametrize(
    "text",
    ["", "abandon " * 11, "abandon " * 13, ("abandon " * 11) + "notaword"],
)
def test_normalize_phrase_rejects(text):
    assert signup.normalize_phrase(text) is None


# ---------------------------------------------------------------- proof-of-work


def _solve(challenge: str, bits: int) -> str:
    n = 0
    while True:
        d = hashlib.sha256(f"{challenge}:{n}".encode()).digest()
        if signup.leading_zero_bits(d) >= bits:
            return str(n)
        n += 1


@pytest.fixture()
def easy_pow(monkeypatch):
    monkeypatch.setattr(signup, "POW_BITS", 8)
    signup._used_challenges.clear()


def test_leading_zero_bits():
    assert signup.leading_zero_bits(b"\x00\x00\xff") == 16
    assert signup.leading_zero_bits(b"\x00\x10") == 11
    assert signup.leading_zero_bits(b"\x80") == 0


def test_valid_proof_passes_once(easy_pow):
    now = time.time()
    ch = signup.issue_challenge(now - 10)["challenge"]
    nonce = _solve(ch, 8)
    assert signup.verify_challenge(ch, nonce, now) is None
    assert signup.verify_challenge(ch, nonce, now) == "replayed"


def test_too_fast_expired_forged_and_lazy(easy_pow):
    now = time.time()
    fresh = signup.issue_challenge(now)["challenge"]
    assert signup.verify_challenge(fresh, _solve(fresh, 8), now) == "too fast"

    old = signup.issue_challenge(now - signup.CHALLENGE_TTL - 1)["challenge"]
    assert signup.verify_challenge(old, _solve(old, 8), now) == "expired"

    ch = signup.issue_challenge(now - 10)["challenge"]
    ts, rnd, _ = ch.split(".")
    forged = f"{ts}.{rnd}.{'0' * 32}"
    assert signup.verify_challenge(forged, _solve(forged, 8), now) == "bad signature"
    assert signup.verify_challenge("garbage", "1", now) == "malformed challenge"

    # A nonce that does not meet the difficulty
    n = 0
    while signup.leading_zero_bits(hashlib.sha256(f"{ch}:{n}".encode()).digest()) >= 8:
        n += 1
    assert signup.verify_challenge(ch, str(n), now) == "insufficient work"


# ---------------------------------------------------------------- LLM pin


def _user(role: str) -> User:
    return User(id=7, username="u7", role=role, permissions={"chat": "edit"})


async def test_pin_leaves_staff_alone():
    sentinel = object()
    assert await signup.pinned_llm(_user("user"), sentinel) is sentinel
    assert await signup.pinned_llm(_user("admin"), sentinel) is sentinel


async def test_pin_forces_local_model_for_member(monkeypatch):
    from modules.llm.service import cloud_provider_service

    monkeypatch.delenv("SELF_SIGNUP_LLM_BACKEND", raising=False)
    monkeypatch.setattr(
        cloud_provider_service,
        "list_providers",
        AsyncMock(
            return_value=[
                {"id": "claude-bridge", "provider_type": "claude_bridge"},
                {"id": "llamacpp-qwen4", "provider_type": "llamacpp"},
            ]
        ),
    )
    got = AsyncMock(
        return_value={
            "id": "llamacpp-qwen4",
            "provider_type": "llamacpp",
            "model_name": "qwen4",
            "base_url": "http://127.0.0.1:18090/v1",
            "enabled": True,
            "config": {},
        }
    )
    monkeypatch.setattr(cloud_provider_service, "get_provider_with_key", got)
    llm = await signup.pinned_llm(_user("member"), object())
    got.assert_awaited_once_with("llamacpp-qwen4")
    assert llm.provider_type == "llamacpp"


async def test_pin_refuses_when_no_local_model(monkeypatch):
    from modules.llm.service import cloud_provider_service

    monkeypatch.delenv("SELF_SIGNUP_LLM_BACKEND", raising=False)
    monkeypatch.setattr(
        cloud_provider_service,
        "list_providers",
        AsyncMock(return_value=[{"id": "gemini", "provider_type": "gemini"}]),
    )
    with pytest.raises(HTTPException) as e:
        await signup.pinned_llm(_user("member"), object())
    assert e.value.status_code == 503


# ---------------------------------------------------------------- DB flow


@pytest.fixture()
async def db(test_engine, test_session_factory, monkeypatch):
    from db.database import Base
    from db.models import Role, Workspace
    from modules.core import service

    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with test_session_factory() as s:
        s.add(Workspace(id=1, name="Default", slug="default"))
        s.add(Role(name="member"))
        await s.commit()
    monkeypatch.setattr(service, "AsyncSessionLocal", test_session_factory)
    monkeypatch.setattr(service.user_service, "_publish_session_revoked", AsyncMock())
    return test_session_factory


async def test_register_and_recover(db):
    from sqlalchemy import select

    from db.models import MobileAppInstance, ResourceShare, WorkspaceMember
    from db.models import User as UserRow
    from modules.core.service import workspace_service
    from utils.password import verify_password

    words = signup.generate_phrase()
    h = signup.recovery_hash(" ".join(words))
    user = await workspace_service.register_self("Visitor", "secret123", h, "cloud:llamacpp-qwen4")
    assert user and user["role"] == "member"

    # Case-insensitive uniqueness
    assert await workspace_service.register_self("visitor", "x" * 8, "f" * 64, None) is None

    async with db() as s:
        member = (
            await s.execute(select(WorkspaceMember).where(WorkspaceMember.user_id == user["id"]))
        ).scalar_one()
        assert member.role_name == "member"
        blank = await s.get(MobileAppInstance, "my-assistant")
        assert blank.system_prompt == "" and blank.llm_backend == "cloud:llamacpp-qwen4"
        shares = (
            (
                await s.execute(
                    select(ResourceShare)
                    .where(ResourceShare.user_id == user["id"])
                    .order_by(ResourceShare.shared_at)
                )
            )
            .scalars()
            .all()
        )
        assert shares[0].resource_id == "my-assistant"

    assert await workspace_service.reset_password_by_recovery("0" * 64, "newpass99") is None
    back = await workspace_service.reset_password_by_recovery(h, "newpass99")
    assert back["username"] == "Visitor"
    async with db() as s:
        row = await s.get(UserRow, user["id"])
        assert verify_password("newpass99", row.password_hash, row.salt)


# ---------------------------------------------------------------- blank assistants


class _Llm:
    def get_system_prompt(self):
        return "SERVICE DEFAULT"


@pytest.mark.parametrize(
    "session",
    [
        {"source": "assistant", "system_prompt": None},
        {"source": "mobile", "source_id": "my-assistant", "system_prompt": ""},
    ],
)
def test_blank_assistants_get_no_fallback_prompt(session):
    from modules.chat.facade import _build_prompt

    assert _build_prompt(None, session, None, _Llm()) is None
    # Once the person writes a prompt, it is used as is.
    assert _build_prompt(None, {**session, "system_prompt": "Ты юрист"}, None, _Llm()) == "Ты юрист"


def test_only_client_channels_keep_a_fallback_prompt():
    from modules.chat.facade import _build_prompt

    # Our own chats without a prompt are the bare model; the default assistants
    # (lawyer, accountant, …) carry their prompt in the session itself.
    assert _build_prompt(None, {"source": "admin"}, None, _Llm()) is None
    assert _build_prompt(None, {"source": "widget"}, None, _Llm())
