"""Service management router - start, stop, restart services."""

import os

from fastapi import APIRouter, Depends, HTTPException

from app.dependencies import get_container
from auth_manager import User, require_permission
from service_manager import get_service_manager


router = APIRouter(prefix="/admin/services", tags=["services"])


def _xtts_available() -> bool:
    from modules.speech.startup import XTTS_AVAILABLE

    return XTTS_AVAILABLE and os.getenv("DEPLOYMENT_MODE", "full").lower() != "cloud"


async def _set_xtts(on: bool) -> dict:
    """XTTS lives inside the orchestrator: both voices are loaded / unloaded together."""
    from modules.llm.local_engines import local_engine_manager

    if not _xtts_available():
        raise HTTPException(status_code=404, detail="XTTS не установлен")
    try:
        await local_engine_manager.set_xtts(on)
    except RuntimeError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    return {"status": "ok", "message": "XTTS загружена" if on else "XTTS выгружена"}


@router.get("/status")
async def admin_services_status(user: User = Depends(require_permission("system", "view"))):
    """Получить статус всех сервисов"""
    manager = get_service_manager()
    status = manager.get_all_status()

    # Добавляем статус внутренних сервисов из контейнера
    container = get_container()
    status["services"]["xtts_anna"]["is_running"] = container.anna_voice_service is not None
    status["services"]["xtts_marina"]["is_running"] = container.voice_service is not None
    status["services"]["piper"]["is_running"] = container.piper_service is not None
    status["services"]["openvoice"]["is_running"] = container.openvoice_service is not None
    status["services"]["orchestrator"]["is_running"] = True
    status["xtts_control"] = _xtts_available()

    return status


@router.post("/{service}/start")
async def admin_start_service(
    service: str, user: User = Depends(require_permission("system", "manage"))
):
    """Запустить сервис (``xtts`` — оба голоса XTTS)"""
    if service == "xtts":
        return await _set_xtts(True)
    manager = get_service_manager()
    return await manager.start_service(service)


@router.post("/{service}/stop")
async def admin_stop_service(
    service: str, user: User = Depends(require_permission("system", "manage"))
):
    """Остановить сервис (``xtts`` — оба голоса XTTS)"""
    if service == "xtts":
        return await _set_xtts(False)
    manager = get_service_manager()
    return await manager.stop_service(service)


@router.post("/{service}/restart")
async def admin_restart_service(
    service: str, user: User = Depends(require_permission("system", "manage"))
):
    """Перезапустить сервис"""
    manager = get_service_manager()
    return await manager.restart_service(service)


@router.post("/start-all")
async def admin_start_all_services(user: User = Depends(require_permission("system", "manage"))):
    """Запустить все внешние сервисы"""
    manager = get_service_manager()
    results = {}
    for service in ["vllm"]:  # Только внешние сервисы
        results[service] = await manager.start_service(service)
    return {"status": "ok", "results": results}


@router.post("/stop-all")
async def admin_stop_all_services(user: User = Depends(require_permission("system", "manage"))):
    """Остановить все внешние сервисы"""
    manager = get_service_manager()
    results = {}
    for service in ["vllm"]:
        results[service] = await manager.stop_service(service)
    return {"status": "ok", "results": results}
