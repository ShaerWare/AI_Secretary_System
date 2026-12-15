# modules/core/router_auth.py
"""Authentication router - login, user info, auth status, profile management, session management."""

import logging
import os

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from app.rate_limiter import RATE_LIMIT_AUTH, limiter
from auth_manager import (
    ChangePasswordRequest,
    LoginRequest,
    LoginResponse,
    UpdateProfileRequest,
    User,
    authenticate_user,
    create_session,
    get_auth_status,
    get_current_user,
    get_user_permissions,
    revoke_session,
)
from modules.core import signup
from modules.core.service import user_service, user_session_service, workspace_service
from modules.monitoring.service import audit_service


router = APIRouter(prefix="/admin/auth", tags=["auth"])
logger = logging.getLogger(__name__)


async def require_own_account_edit(user: User = Depends(get_current_user)) -> User:
    """Any signed-in user may edit their own account, except the shared guest/demo one.

    Gating this on ``settings:edit`` (the system-settings module, admin/owner only) left
    ordinary users with a 403 on their own password and display name.
    """
    if user.role == "guest":
        raise HTTPException(status_code=403, detail="Guest account cannot be changed")
    return user


@router.post("/login", response_model=LoginResponse)
@limiter.limit(RATE_LIMIT_AUTH)
async def admin_login(request: Request, login_request: LoginRequest):
    """Authenticate user and return JWT token with session tracking."""
    user = await authenticate_user(login_request.username, login_request.password)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid username or password")

    ip = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent")

    response = await create_session(
        username=user.username,
        role=user.role,
        user_id=user.id,
        ip=ip,
        user_agent=user_agent,
        workspace_id=1,
    )

    # Audit log
    await audit_service.log(
        action="login", resource="auth", user_id=user.username, details={"role": user.role}
    )

    return response


@router.get("/me")
async def admin_get_current_user(user: User = Depends(get_current_user)):
    """Get current authenticated user info."""
    deployment_mode = os.getenv("DEPLOYMENT_MODE", "full").lower()
    return {
        "id": user.id,
        "username": user.username,
        "role": user.role,
        "workspace_id": user.workspace_id,
        "deployment_mode": deployment_mode,
    }


@router.get("/profile")
async def admin_get_profile(user: User = Depends(get_current_user)):
    """Get full user profile."""
    user_data = await user_service.get_by_id(user.id)
    if not user_data:
        return {"id": user.id, "username": user.username, "role": user.role}
    return {
        "id": user_data["id"],
        "username": user_data["username"],
        "role": user_data["role"],
        "display_name": user_data.get("display_name"),
        "created": user_data.get("created"),
        "last_login": user_data.get("last_login"),
    }


@router.put("/profile")
async def admin_update_profile(
    request: UpdateProfileRequest,
    user: User = Depends(require_own_account_edit),
):
    """Update user profile (display name)."""
    result = await user_service.update_profile(user.id, display_name=request.display_name)
    if not result:
        raise HTTPException(status_code=404, detail="User not found")

    await audit_service.log(action="update", resource="profile", user_id=user.username)
    return result


@router.post("/change-password")
@limiter.limit(RATE_LIMIT_AUTH)
async def admin_change_password(
    request: Request,
    body: ChangePasswordRequest,
    user: User = Depends(require_own_account_edit),
):
    """Change current user's password. Revokes all sessions and issues a new token."""
    # Verify old password
    auth_result = await authenticate_user(user.username, body.old_password)
    if not auth_result:
        raise HTTPException(status_code=400, detail="Current password is incorrect")

    # Update password (this also revokes all sessions via hook)
    success = await user_service.update_password(user.id, body.new_password)
    if not success:
        raise HTTPException(status_code=500, detail="Failed to update password")

    # Create a fresh session for the current user (re-login)
    ip = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent")
    new_login = await create_session(
        username=user.username,
        role=user.role,
        user_id=user.id,
        ip=ip,
        user_agent=user_agent,
        workspace_id=user.workspace_id,
    )

    await audit_service.log(action="update", resource="password", user_id=user.username)
    return {
        "message": "Password updated successfully",
        "access_token": new_login.access_token,
        "token_type": new_login.token_type,
        "expires_in": new_login.expires_in,
    }


@router.get("/sessions")
async def list_sessions(user: User = Depends(get_current_user)):
    """List active sessions for the current user."""
    sessions = await user_session_service.get_active_for_user(user.id)
    return sessions


@router.delete("/sessions/{jti}")
async def delete_session(
    jti: str,
    user: User = Depends(get_current_user),
):
    """Revoke a specific session. Users can revoke their own sessions; admins can revoke any."""
    # Load permissions for inline check
    user.permissions = await get_user_permissions(user)
    # Check ownership: non-manage users can only revoke their own sessions
    from auth_manager import level_gte

    if not level_gte(user.permissions.get("users", ""), "manage"):
        db_session = await user_session_service.get_by_jti(jti)
        if db_session is None or db_session.user_id != user.id:
            raise HTTPException(status_code=404, detail="Session not found")

    revoked = await revoke_session(jti)
    if not revoked:
        raise HTTPException(status_code=404, detail="Session not found or already revoked")

    await audit_service.log(
        action="revoke", resource="session", user_id=user.username, details={"jti": jti}
    )
    return {"message": "Session revoked"}


@router.get("/permissions")
async def get_permissions(user: User = Depends(get_current_user)):
    """Get effective permissions for the current user."""
    return await get_user_permissions(user)


@router.get("/status")
async def admin_auth_status():
    """Get authentication configuration status."""
    return get_auth_status()


# ============== Self-registration (modules/core/signup.py) ==============


class _ProofOfWork(BaseModel):
    challenge: str = Field(..., max_length=200)
    nonce: str = Field(..., max_length=32)
    # Honeypot: the form renders it off-screen; a person leaves it empty.
    website: str = Field("", max_length=200)


class SignupRequest(_ProofOfWork):
    username: str = Field(..., max_length=50)
    password: str = Field(..., max_length=128)


class RecoverRequest(_ProofOfWork):
    phrase: str = Field(..., max_length=400)
    new_password: str = Field(..., max_length=128)


def _require_signup() -> None:
    if not signup.signup_enabled():
        raise HTTPException(status_code=404, detail="Registration is disabled")


def _check_bot(body: _ProofOfWork, request: Request, action: str) -> None:
    reason = "honeypot" if body.website else signup.verify_challenge(body.challenge, body.nonce)
    if reason:
        ip = request.client.host if request.client else "?"
        logger.warning("%s refused (%s) from %s", action, reason, ip)
        raise HTTPException(
            status_code=400, detail="Проверка не пройдена — обновите страницу и попробуйте снова"
        )


def _check_password(password: str) -> None:
    if len(password) < signup.PASSWORD_MIN:
        raise HTTPException(
            status_code=400, detail=f"Пароль — не короче {signup.PASSWORD_MIN} символов"
        )


async def _login(request: Request, user_data: dict) -> dict:
    resp = await create_session(
        username=user_data["username"],
        role=user_data["role"],
        user_id=user_data["id"],
        ip=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
        workspace_id=1,
    )
    return {
        "access_token": resp.access_token,
        "token_type": resp.token_type,
        "expires_in": resp.expires_in,
    }


@router.get("/signup/config")
async def signup_config():
    """Public: is registration open, and which model the new account talks to."""
    return {
        "enabled": signup.signup_enabled(),
        "model_label": signup.model_label(),
        "phrase_words": signup.PHRASE_WORDS,
        "password_min": signup.PASSWORD_MIN,
        "min_seconds": signup.MIN_FILL_SECONDS,
    }


@router.post("/signup/challenge")
@limiter.limit("30/hour")
async def signup_challenge(request: Request):
    """Public: a proof-of-work challenge for the register / recover forms."""
    _require_signup()
    return signup.issue_challenge()


@router.post("/register")
@limiter.limit("10/hour")
async def signup_register(request: Request, body: SignupRequest):
    """Public: create an ordinary account. The phrase is returned once and never again."""
    _require_signup()
    _check_bot(body, request, "register")
    username = body.username.strip()
    if not signup.USERNAME_RE.match(username):
        raise HTTPException(
            status_code=400,
            detail="Логин: 3–50 символов, латинские буквы, цифры, точка, дефис, подчёркивание",
        )
    _check_password(body.password)

    words = signup.generate_phrase()
    phrase = " ".join(words)
    user_data = await workspace_service.register_self(
        username,
        body.password,
        signup.recovery_hash(phrase),
        await signup.signup_llm_backend(),
    )
    if not user_data:
        raise HTTPException(status_code=409, detail="Этот логин уже занят")

    await audit_service.log(action="create", resource="user_self_signup", user_id=username)
    return {
        **(await _login(request, user_data)),
        "recovery_phrase": words,
        "model_label": signup.model_label(),
    }


@router.post("/recover")
@limiter.limit("10/hour")
async def signup_recover(request: Request, body: RecoverRequest):
    """Public: the 12 words find the account, set a new password and sign in.

    Works for both a forgotten password and a forgotten login (the login comes back).
    """
    _require_signup()
    _check_bot(body, request, "recover")
    _check_password(body.new_password)
    normalized = signup.normalize_phrase(body.phrase)
    user_data = None
    if normalized:
        user_data = await workspace_service.reset_password_by_recovery(
            signup.recovery_hash(normalized), body.new_password
        )
    if not user_data:
        raise HTTPException(
            status_code=404,
            detail="Фраза не подошла. Другого способа восстановить доступ нет — "
            "зарегистрируйте новый аккаунт.",
        )

    await audit_service.log(
        action="update", resource="password_recovery", user_id=user_data["username"]
    )
    return {**(await _login(request, user_data)), "username": user_data["username"]}
