"""Internet access to a self-hosted secretary: settings, helpers install, status, checks."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from auth_manager import User, require_permission
from modules.network.binaries import TOOLS, BinaryError
from modules.network.manager import access_manager
from modules.network.settings import SettingsError


router = APIRouter(prefix="/admin/network/access", tags=["network"])


class RelayIn(BaseModel):
    server_addr: str = ""
    server_port: int = 7000
    token: str = ""  # "" or the mask keeps the stored token
    client_id: str = ""


class AccessIn(BaseModel):
    mode: Literal["off", "direct", "relay"] = "off"
    domains: list[str] = Field(default_factory=list, max_length=20)
    acme_email: str = ""
    https_port: int = 18443
    http_port: int = 18080
    relay: RelayIn = Field(default_factory=RelayIn)


class InstallIn(BaseModel):
    tools: list[str] = Field(default_factory=lambda: list(TOOLS))


@router.get("")
async def get_access(_: User = Depends(require_permission("system", "view"))) -> dict[str, Any]:
    """Settings (token masked) and the state of the helper processes."""
    return await access_manager.status()


@router.put("")
async def save_access(
    body: AccessIn, _: User = Depends(require_permission("system", "edit"))
) -> dict[str, Any]:
    """Validate, save and apply at once: the processes follow the saved settings."""
    try:
        settings = access_manager.settings.merged_with(body.model_dump()).validated()
    except (SettingsError, TypeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    await access_manager.save(settings)
    await access_manager.apply(settings)
    return await access_manager.status()


@router.post("/restart")
async def restart_access(
    _: User = Depends(require_permission("system", "edit")),
) -> dict[str, Any]:
    await access_manager.apply()
    return await access_manager.status()


@router.post("/install")
async def install_helpers(
    body: InstallIn, _: User = Depends(require_permission("system", "edit"))
) -> dict[str, Any]:
    """Download Caddy / frpc for this OS from their GitHub releases (checksum-verified)."""
    unknown = [t for t in body.tools if t not in TOOLS]
    if unknown:
        raise HTTPException(status_code=400, detail=f"Неизвестные компоненты: {unknown}")
    try:
        installed = await access_manager.install(body.tools)
    except BinaryError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return {"installed": installed, "status": await access_manager.status()}


@router.post("/check")
async def check_access(_: User = Depends(require_permission("system", "view"))) -> dict[str, Any]:
    """DNS of each domain vs the relay / our public IP, and an HTTPS request to it."""
    return await access_manager.check()
