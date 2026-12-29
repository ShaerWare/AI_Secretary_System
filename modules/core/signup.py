"""Self-registration: login + password, recovery only by a 12-word phrase.

A visitor registers on the login page and gets a plain account (legacy
``users.role = "member"``, workspace role ``member`` = ``chat:edit`` only — never
an admin). At registration the server shows 12 random words from the BIP39
English list once; the account stores only a hash of them. Forgotten login or
password → the phrase finds the account and sets a new password. Lost phrase →
there is no other way back, the person registers again.

Bot protection, no third-party captcha:
  - proof-of-work: the browser finds a nonce so that
    ``sha256(challenge + ":" + nonce)`` starts with ``POW_BITS`` zero bits; the
    challenge is HMAC-signed by this process, single-use and expires;
  - a challenge younger than ``MIN_FILL_SECONDS`` is refused (a person needs
    longer than that to fill the form);
  - a honeypot field that a person never sees must stay empty;
  - slowapi per-IP limits on the endpoints (``router_auth``).

Every message of a self-registered account goes to the local model
(``signup_llm_backend``) whatever the client asks for: ``llm_override`` is a
client field, and the global backend on prod is a paid Claude plan.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import os
import re
import secrets
import threading
import time
from functools import lru_cache
from pathlib import Path
from typing import Optional


logger = logging.getLogger(__name__)

# Legacy users.role AND the workspace role name. Its own value on purpose:
# seed_default_workspace() re-maps users.role → workspace role on every start,
# and "user" maps to "operator" (llm:edit, channels:edit…).
SIGNUP_ROLE = "member"
SIGNUP_PERMISSIONS = {"chat": "edit"}

PHRASE_WORDS = 12
USERNAME_RE = re.compile(r"^[a-zA-Z0-9_.\-]{3,50}$")
PASSWORD_MIN = 8
SIGNUP_MAX_FILE_SIZE = 20 * 1024 * 1024  # chat uploads; staff accounts keep 300 MB

POW_BITS = max(8, min(int(os.getenv("SELF_SIGNUP_POW_BITS", "18")), 26))
MIN_FILL_SECONDS = float(os.getenv("SELF_SIGNUP_MIN_SECONDS", "3"))
CHALLENGE_TTL = 15 * 60

_WORDLIST_PATH = Path(__file__).parent / "bip39_en.txt"
_RECOVERY_DOMAIN = b"ai-secretary-recovery-v1\n"

# Challenges are signed with a per-process key: a restart only invalidates the
# forms that are open at that moment (the page asks for a new challenge).
_CHALLENGE_KEY = secrets.token_bytes(32)
_used_challenges: dict[str, float] = {}
_used_lock = threading.Lock()


def signup_enabled() -> bool:
    return os.getenv("SELF_SIGNUP_ENABLED", "").strip().lower() in ("1", "true", "yes")


def model_label() -> str:
    return os.getenv("SELF_SIGNUP_MODEL_LABEL", "").strip() or "Qwen4 — локальная модель"


def is_self_signup(user) -> bool:
    return getattr(user, "role", None) == SIGNUP_ROLE


# ---------------------------------------------------------------------------
# Recovery phrase
# ---------------------------------------------------------------------------


@lru_cache(maxsize=1)
def wordlist() -> tuple[str, ...]:
    words = tuple(w.strip() for w in _WORDLIST_PATH.read_text().splitlines() if w.strip())
    if len(words) != 2048 or len(set(words)) != 2048:
        raise RuntimeError(f"{_WORDLIST_PATH} must hold 2048 unique words")
    return words


def generate_phrase() -> list[str]:
    """12 words × 11 bits = 132 bits of entropy from ``secrets``."""
    words = wordlist()
    return [secrets.choice(words) for _ in range(PHRASE_WORDS)]


def normalize_phrase(text: str) -> Optional[str]:
    """Canonical form, or None if it is not 12 words of the list."""
    parts = [p for p in re.split(r"[\s,;.]+", (text or "").strip().lower()) if p]
    # "1. word 2. word" pasted from a numbered list
    parts = [p for p in parts if not p.isdigit()]
    if len(parts) != PHRASE_WORDS:
        return None
    known = set(wordlist())
    if any(p not in known for p in parts):
        return None
    return " ".join(parts)


def recovery_hash(normalized: str) -> str:
    """Deterministic lookup key. No salt is needed: 132 bits can't be guessed,
    and a salt would make it impossible to find the account by phrase alone."""
    return hashlib.sha256(_RECOVERY_DOMAIN + normalized.encode()).hexdigest()


# ---------------------------------------------------------------------------
# Proof-of-work challenge
# ---------------------------------------------------------------------------


def _sign(body: str) -> str:
    return hmac.new(_CHALLENGE_KEY, body.encode(), hashlib.sha256).hexdigest()[:32]


def issue_challenge(now: Optional[float] = None) -> dict:
    ts = int(now if now is not None else time.time())
    body = f"{ts}.{secrets.token_hex(12)}"
    return {"challenge": f"{body}.{_sign(body)}", "bits": POW_BITS}


def leading_zero_bits(digest: bytes) -> int:
    bits = 0
    for byte in digest:
        if byte == 0:
            bits += 8
            continue
        return bits + (8 - byte.bit_length())
    return bits


def verify_challenge(challenge: str, nonce: str, now: Optional[float] = None) -> Optional[str]:
    """None when the proof is good; otherwise the reason (for the log, not the client)."""
    now = now if now is not None else time.time()
    try:
        ts_s, rnd, sig = challenge.split(".")
        ts = int(ts_s)
    except (ValueError, AttributeError):
        return "malformed challenge"
    if not hmac.compare_digest(sig, _sign(f"{ts_s}.{rnd}")):
        return "bad signature"
    age = now - ts
    if age > CHALLENGE_TTL:
        return "expired"
    if age < MIN_FILL_SECONDS:
        return "too fast"
    if not nonce or len(nonce) > 32:
        return "bad nonce"
    digest = hashlib.sha256(f"{challenge}:{nonce}".encode()).digest()
    if leading_zero_bits(digest) < POW_BITS:
        return "insufficient work"
    with _used_lock:
        for key, t in list(_used_challenges.items()):
            if now - t > CHALLENGE_TTL:
                del _used_challenges[key]
        if challenge in _used_challenges:
            return "replayed"
        _used_challenges[challenge] = now
    return None


# ---------------------------------------------------------------------------
# LLM pin
# ---------------------------------------------------------------------------


async def signup_llm_backend() -> Optional[str]:
    """``cloud:<provider_id>`` of the local model, or None if there is none.

    ``SELF_SIGNUP_LLM_BACKEND`` wins; otherwise the first enabled provider of
    type llamacpp/strata (the workstation's Qwen4, reached over the tunnel on prod).
    """
    configured = os.getenv("SELF_SIGNUP_LLM_BACKEND", "").strip()
    if configured:
        return configured
    from modules.llm.service import cloud_provider_service

    for p in await cloud_provider_service.list_providers(enabled_only=True):
        if p.get("provider_type") in ("llamacpp", "strata"):
            return f"cloud:{p['id']}"
    return None


async def pinned_llm(user, current):
    """The LLM service a request must use. Unchanged for everyone but self-signups."""
    if not is_self_signup(user):
        return current
    from fastapi import HTTPException

    from cloud_llm_service import CloudLLMService
    from modules.llm.service import cloud_provider_service

    backend = await signup_llm_backend()
    if backend and backend.startswith("cloud:"):
        config = await cloud_provider_service.get_provider_with_key(backend.split(":", 1)[1])
        if config and config.get("enabled", True):
            try:
                # Strangers never spend the paid cloud plan: the local model or a 503
                return CloudLLMService(config, failover=False)
            except Exception:
                logger.exception("signup LLM %s failed to init", backend)
    raise HTTPException(status_code=503, detail="Локальная модель сейчас недоступна")
