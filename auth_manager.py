"""
Authentication Manager for Admin Panel

Multi-user JWT-based authentication with DB-backed users and role-based access.
Roles: guest, user, admin.
Session-based token management with in-memory cache and revocation support.
"""

import hashlib
import logging
import os
import secrets
from datetime import datetime, timedelta
from typing import Dict, Optional
from uuid import uuid4

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel

from utils.password import verify_password as _verify_legacy_password


logger = logging.getLogger(__name__)

# Configuration
JWT_SECRET = os.getenv("ADMIN_JWT_SECRET", secrets.token_hex(32))
JWT_ALGORITHM = "HS256"
JWT_EXPIRATION_HOURS = int(os.getenv("ADMIN_JWT_EXPIRATION_HOURS", "24"))

# Bot subprocesses receive their internal token once, in env, at spawn time and
# have no way to refresh it — so a 24h admin TTL silently kills the channel a day
# after start (the bot stays connected but every LLM call 401s). Internal sessions
# are still registered in user_sessions, so they remain revocable and auditable;
# a bot restart rotates them.
BOT_INTERNAL_TOKEN_HOURS = int(os.getenv("BOT_INTERNAL_TOKEN_HOURS", str(365 * 24)))

# Legacy env-var credentials (fallback when users table is empty)
_LEGACY_USERNAME = os.getenv("ADMIN_USERNAME", "admin")
_LEGACY_PASSWORD_HASH: str = os.getenv("ADMIN_PASSWORD_HASH", "") or ""
if not _LEGACY_PASSWORD_HASH:
    _LEGACY_PASSWORD_HASH = hashlib.sha256(b"admin").hexdigest()

# Deployment mode — hardware modules excluded in cloud mode
_DEPLOYMENT_MODE = os.getenv("DEPLOYMENT_MODE", "full").lower()
_CLOUD_EXCLUDED_MODULES = ("speech", "gsm")


# ============== Pydantic Models ==============


class LoginRequest(BaseModel):
    username: str
    password: str


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int


class ChangePasswordRequest(BaseModel):
    old_password: str
    new_password: str


class UpdateProfileRequest(BaseModel):
    display_name: Optional[str] = None


class TokenPayload(BaseModel):
    sub: str  # username
    user_id: int  # database user id
    role: str
    exp: int  # expiration timestamp
    iat: int  # issued at timestamp
    jti: str = ""  # JWT ID for session tracking
    workspace_id: int = 1  # backward compat: old tokens default to 1


class User(BaseModel):
    id: int
    username: str
    role: str
    workspace_id: int = 1
    permissions: Dict[str, str] = {}


# ============== Security ==============

security = HTTPBearer(auto_error=False)


# ============== Session Cache ==============


class SessionCache:
    """In-memory cache mapping JTI → user_id for fast session validation."""

    def __init__(self) -> None:
        self._cache: Dict[str, int] = {}  # jti → user_id

    def get(self, jti: str) -> Optional[int]:
        return self._cache.get(jti)

    def put(self, jti: str, user_id: int) -> None:
        self._cache[jti] = user_id

    def remove(self, jti: str) -> None:
        self._cache.pop(jti, None)

    def remove_all_for_user(self, user_id: int) -> None:
        to_remove = [jti for jti, uid in self._cache.items() if uid == user_id]
        for jti in to_remove:
            del self._cache[jti]

    def size(self) -> int:
        return len(self._cache)


_session_cache = SessionCache()


# ============== Permissions Cache ==============


class PermissionsCache:
    """In-memory cache mapping role_name → permissions dict."""

    def __init__(self) -> None:
        self._cache: Dict[str, Dict[str, str]] = {}

    async def get(self, role_name: str) -> Dict[str, str]:
        """Get permissions for role, loading from DB on cache miss.

        Returns a **copy** so callers can mutate (e.g. pop modules) without
        corrupting the cached entry.
        """
        if role_name not in self._cache:
            from db.integration import async_role_manager

            role = await async_role_manager.get_by_name(role_name)
            self._cache[role_name] = role.get("permissions", {}) if role else {}
        return dict(self._cache[role_name])

    def invalidate(self, role_name: Optional[str] = None) -> None:
        """Clear cache. If role_name given, clear only that entry."""
        if role_name:
            self._cache.pop(role_name, None)
        else:
            self._cache.clear()


_permissions_cache = PermissionsCache()


# ============== Member Role Cache ==============


class MemberRoleCache:
    """In-memory cache: (user_id, workspace_id) → role_name."""

    def __init__(self) -> None:
        self._cache: Dict[tuple, str] = {}

    def get(self, user_id: int, workspace_id: int) -> Optional[str]:
        return self._cache.get((user_id, workspace_id))

    def put(self, user_id: int, workspace_id: int, role_name: str) -> None:
        self._cache[(user_id, workspace_id)] = role_name

    def invalidate_user(self, user_id: int) -> None:
        to_remove = [k for k in self._cache if k[0] == user_id]
        for k in to_remove:
            del self._cache[k]

    def invalidate_workspace(self, workspace_id: int) -> None:
        to_remove = [k for k in self._cache if k[1] == workspace_id]
        for k in to_remove:
            del self._cache[k]


_member_role_cache = MemberRoleCache()


# ============== Password Helpers ==============
# Centralized in utils/password.py. Legacy env-var fallback uses _verify_legacy_password.


# ============== Token Management ==============


def create_access_token(
    username: str,
    role: str = "admin",
    user_id: int = 0,
    workspace_id: int = 1,
    expires_hours: Optional[int] = None,
) -> tuple[str, int, str]:
    """Create a JWT access token with a unique JTI.

    Args:
        expires_hours: Override the default TTL. Used for long-lived internal
            bot sessions, which cannot refresh their token.

    Returns:
        tuple: (token, expires_in_seconds, jti)
    """
    now = datetime.utcnow()
    expires = now + timedelta(hours=expires_hours or JWT_EXPIRATION_HOURS)
    expires_in = int((expires - now).total_seconds())
    jti = str(uuid4())

    payload = {
        "sub": username,
        "user_id": user_id,
        "role": role,
        "workspace_id": workspace_id,
        "exp": int(expires.timestamp()),
        "iat": int(now.timestamp()),
        "jti": jti,
    }

    token = jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)
    return token, expires_in, jti


def decode_token(token: str) -> Optional[TokenPayload]:
    """Decode and validate a JWT token."""
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        # Backward compat: old tokens may not have user_id
        if "user_id" not in payload:
            payload["user_id"] = 0
        # Backward compat: old tokens may not have jti
        if "jti" not in payload:
            payload["jti"] = ""
        # Backward compat: old tokens may not have workspace_id
        if "workspace_id" not in payload:
            payload["workspace_id"] = 1
        return TokenPayload(**payload)
    except jwt.ExpiredSignatureError:
        logger.debug("Token expired")
        return None
    except jwt.InvalidTokenError as e:
        logger.debug(f"Invalid token: {e}")
        return None


# ============== Session Management ==============


async def create_session(
    username: str,
    role: str,
    user_id: int,
    ip: Optional[str],
    user_agent: Optional[str],
    workspace_id: int = 1,
    expires_hours: Optional[int] = None,
) -> LoginResponse:
    """Create a new session: generate token, persist to DB, populate cache.

    Args:
        expires_hours: Override the default TTL — pass BOT_INTERNAL_TOKEN_HOURS
            for bot subprocesses, which hold their token in env for the whole
            lifetime of the process and cannot refresh it.
    """
    from db.integration import async_session_manager

    token, expires_in, jti = create_access_token(
        username, role, user_id, workspace_id, expires_hours=expires_hours
    )
    expires_at = datetime.utcnow() + timedelta(seconds=expires_in)

    await async_session_manager.create_session(
        user_id=user_id,
        jti=jti,
        ip_address=ip,
        user_agent=user_agent,
        expires_at=expires_at,
        workspace_id=workspace_id,
    )
    _session_cache.put(jti, user_id)

    return LoginResponse(access_token=token, token_type="bearer", expires_in=expires_in)


async def revoke_session(jti: str) -> bool:
    """Revoke a single session by JTI."""
    from db.integration import async_session_manager

    _session_cache.remove(jti)
    return await async_session_manager.revoke_by_jti(jti)


async def revoke_all_user_sessions(user_id: int) -> int:
    """Revoke all sessions for a user."""
    from db.integration import async_session_manager

    _session_cache.remove_all_for_user(user_id)
    return await async_session_manager.revoke_all_for_user(user_id)


async def revoke_internal_sessions(user_id: int, user_agent: str) -> int:
    """Retire the previous long-lived internal token issued under `user_agent`.

    Internal bot tokens are issued against the first admin user, so revoking by
    user_id would log that admin out of their browser too; `user_agent` carries
    the bot instance id, which scopes the revocation to one bot. Cached JTIs are
    dropped first — a cache hit short-circuits DB validation, so a token revoked
    only in the DB would keep working until the process restarts.
    """
    from db.integration import async_session_manager

    sessions = await async_session_manager.get_active_for_user(user_id)
    for sess in sessions:
        if sess.get("user_agent") == user_agent and sess.get("token_jti"):
            _session_cache.remove(sess["token_jti"])

    return await async_session_manager.revoke_by_user_agent(user_id, user_agent)


# ============== Authentication ==============


async def authenticate_user(username: str, password: str) -> Optional[User]:
    """Authenticate user against DB. Falls back to env-var admin if no DB users."""
    try:
        from db.integration import async_user_manager

        user_data = await async_user_manager.authenticate(username, password)
        if user_data:
            return User(
                id=user_data["id"],
                username=user_data["username"],
                role=user_data["role"],
            )

        # If DB auth failed, check if DB has any users at all
        user_count = await async_user_manager.get_user_count()
        if user_count > 0:
            # DB has users, this is a real auth failure
            return None

    except Exception as e:
        # DB error — do NOT fall through to legacy fallback (security: H3)
        logger.error(f"DB auth error (not falling back to legacy): {e}")
        return None

    # Fallback: legacy env-var admin ONLY when no users in DB (first run)
    if username == _LEGACY_USERNAME and _verify_legacy_password(password, _LEGACY_PASSWORD_HASH):
        return User(id=0, username=username, role="admin")

    return None


# ============== Session Validation Helpers ==============


async def _validate_session(token_payload: TokenPayload) -> Optional[User]:
    """Validate a decoded token against the session cache/DB.

    Returns User if session is valid, None otherwise.
    """
    jti = token_payload.jti

    # Tokens without jti are pre-session-management tokens — reject
    if not jti:
        return None

    user_id = token_payload.user_id

    workspace_id = token_payload.workspace_id

    # Check in-memory cache first
    cached_uid = _session_cache.get(jti)
    if cached_uid is not None:
        if cached_uid != user_id:
            return None
        return User(
            id=user_id,
            username=token_payload.sub,
            role=token_payload.role,
            workspace_id=workspace_id,
        )

    # Cache miss — check DB
    from db.integration import async_session_manager

    db_session = await async_session_manager.get_by_jti(jti)
    if db_session is None:
        # A signed, unexpired token whose session row is gone: the login's write
        # was lost (2026-12-22 a member's login at 14:40 left no user_sessions or
        # audit_log row, lived only in this cache and died with the restart).
        logger.warning("Session row missing for a valid token: user_id=%s jti=%s", user_id, jti[:8])
        return None
    if db_session.revoked_at is not None:
        return None
    # Internal bot tokens use user_id=0 which has no real User row — skip user check
    if user_id != 0 and (db_session.user is None or not db_session.user.is_active):
        return None

    # Valid session — populate cache
    _session_cache.put(jti, user_id)
    return User(
        id=user_id,
        username=token_payload.sub,
        role=token_payload.role,
        workspace_id=workspace_id,
    )


# ============== FastAPI Dependencies ==============


async def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
) -> User:
    """Dependency to get the current authenticated user."""
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token_payload = decode_token(credentials.credentials)
    if token_payload is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = await _validate_session(token_payload)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session revoked or user deactivated",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return user


async def get_optional_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
) -> Optional[User]:
    """Dependency to get the current user if authenticated, None otherwise."""
    if credentials is None:
        return None

    token_payload = decode_token(credentials.credentials)
    if token_payload is None:
        return None

    return await _validate_session(token_payload)


async def resolve_user_from_token(token: str) -> Optional[User]:
    """Resolve a User from a raw JWT string, with permissions loaded.

    For endpoints that must authenticate requests which can't carry an
    Authorization header — e.g. ``<img src>`` / ``<a download>`` served files,
    where the JWT arrives as a ``?token=`` query param. Validation (signature,
    session revocation) is identical to the header path.
    """
    if not token:
        return None
    token_payload = decode_token(token)
    if token_payload is None:
        return None
    user = await _validate_session(token_payload)
    if user is None:
        return None
    user.permissions = await get_user_permissions(user)
    return user


def require_permission(module: str, min_level: str):
    """FastAPI Depends factory: checks user has >= min_level for module."""

    async def _dependency(user: User = Depends(get_current_user)) -> User:
        perms = await get_user_permissions(user)
        user.permissions = perms
        user_level = perms.get(module, "")
        if not level_gte(user_level, min_level):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Permission denied: requires {module}:{min_level}",
            )
        return user

    return _dependency


# ============== RBAC Helpers ==============

_LEVEL_ORDER = {"view": 1, "edit": 2, "manage": 3}


def level_gte(user_level: str, required_level: str) -> bool:
    """Check if user_level is >= required_level in the permission hierarchy."""
    return _LEVEL_ORDER.get(user_level, 0) >= _LEVEL_ORDER.get(required_level, 0)


def user_has_level(user: User, module: str, min_level: str) -> bool:
    """Check if user has >= min_level for module. Requires permissions pre-loaded."""
    return level_gte(user.permissions.get(module, ""), min_level)


def workspace_context(user: User, module: str) -> tuple[Optional[int], int]:
    """Extract (owner_id, workspace_id) from user for repository calls.

    Returns:
        (owner_id, workspace_id) — owner_id is None for managers (manage-level),
        workspace_id is always set from user's JWT.

    Usage in routers::

        owner_id, workspace_id = workspace_context(user, "chat")
        result = await manager.list(..., owner_id=owner_id, workspace_id=workspace_id)
    """
    owner_id = None if user_has_level(user, module, "manage") else user.id
    return owner_id, user.workspace_id


async def get_user_permissions(user: User) -> Dict[str, str]:
    """Get permissions dict for user via workspace_members lookup. Uses cache.

    In cloud deployment mode, hardware-only modules (speech, gsm) are removed
    from the result. The ``system`` module is kept — it covers logs and
    finetune endpoints that are available in cloud mode.
    """
    # Internal bot users (user_id=0) with admin role get full manage access
    if user.id == 0 and user.role == "admin":
        return dict.fromkeys(("chat", "bots", "widgets", "llm", "tts", "system"), "manage")

    role_name = _member_role_cache.get(user.id, user.workspace_id)
    if role_name is None:
        from db.integration import async_workspace_manager

        role_name = await async_workspace_manager.get_member_role_name(user.id, user.workspace_id)
        if role_name is None:
            role_name = "viewer"  # safe fallback
        _member_role_cache.put(user.id, user.workspace_id, role_name)
    perms = await _permissions_cache.get(role_name)

    # Filter out hardware-only modules in cloud deployment mode
    if _DEPLOYMENT_MODE == "cloud":
        for module in _CLOUD_EXCLUDED_MODULES:
            perms.pop(module, None)

    return perms


def invalidate_permissions_cache(role_name: Optional[str] = None) -> None:
    """Clear permissions cache. Called when roles are modified."""
    _permissions_cache.invalidate(role_name)


# ============== Status ==============

AUTH_ENABLED = os.getenv("ADMIN_AUTH_ENABLED", "true").lower() in ("true", "1", "yes")


def get_auth_status() -> Dict:
    """Get current auth configuration status."""
    return {
        "enabled": AUTH_ENABLED,
        "jwt_expiration_hours": JWT_EXPIRATION_HOURS,
        "active_sessions": _session_cache.size(),
    }
