"""GSM телефония - управление SIM7600E-H модулем."""

import logging
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from app.dependencies import get_gsm_service
from auth_manager import User, require_permission
from modules.core.service import config_service
from modules.telephony.call_analysis import CallAnalysisError, call_analysis_service
from modules.telephony.service import gsm_service


logger = logging.getLogger(__name__)

router = APIRouter(prefix="/admin/gsm", tags=["gsm"])


# ============== Enums ==============


class ModuleState(str, Enum):
    DISCONNECTED = "disconnected"
    INITIALIZING = "initializing"
    READY = "ready"
    INCOMING_CALL = "incoming_call"
    IN_CALL = "in_call"
    ERROR = "error"


class CallDirection(str, Enum):
    INCOMING = "incoming"
    OUTGOING = "outgoing"


class CallState(str, Enum):
    RINGING = "ringing"
    ACTIVE = "active"
    COMPLETED = "completed"
    MISSED = "missed"
    FAILED = "failed"


# ============== Pydantic Models ==============


class GSMStatus(BaseModel):
    """Статус GSM модуля."""

    state: ModuleState = ModuleState.DISCONNECTED
    signal_strength: Optional[int] = None  # 0-31, 99=unknown
    signal_percent: Optional[int] = None
    sim_status: Optional[str] = None  # READY, PIN, PUK, etc
    network_name: Optional[str] = None
    network_registered: bool = False
    phone_number: Optional[str] = None
    at_port: str = "/dev/ttyUSB2"
    audio_port: str = "/dev/ttyUSB4"
    module_info: Optional[str] = None
    last_error: Optional[str] = None
    mock_mode: bool = False
    network_mode: Optional[str] = None  # GSM, HSDPA, LTE, etc


class GSMConfig(BaseModel):
    """Конфигурация GSM модуля."""

    # Порты
    at_port: str = ""  # пусто — автоопределение (by-id if02)
    audio_port: str = ""  # пусто — автоопределение (by-id if04)
    baud_rate: int = 115200
    # AT+CNMP: 2 авто (LTE + GSM), 13 только GSM, 14 только 3G (без 3G у оператора — нет сети)
    network_mode_cnmp: int = 2

    # Автоответ
    auto_answer: bool = True
    auto_answer_rings: int = 2

    # Фильтрация номеров
    allowed_numbers: List[str] = []
    blocked_numbers: List[str] = []

    # Сообщения
    greeting_message: str = "Здравствуйте! Чем могу помочь?"
    goodbye_message: str = "До свидания! Хорошего дня!"
    busy_message: str = "Извините, сейчас занято. Оставьте сообщение после сигнала."

    # Таймауты (секунды)
    silence_timeout: int = 5
    max_call_duration: int = 300

    # SMS уведомления
    sms_enabled: bool = True
    sms_notify_number: str = ""
    sms_missed_call_template: str = "Пропущенный звонок от {number} в {time}"
    sms_voicemail_template: str = "Сообщение от {number}: {summary}"

    # LLM
    llm_backend: str = "vllm"
    llm_persona: str = "anna"

    # TTS
    tts_voice: str = "anna"
    tts_preset: str = "natural"

    # Запись и разбор разговоров
    record_calls: bool = True  # писать все разговоры (входящие и исходящие)
    analyze_calls: bool = True  # после звонка: расшифровка + саммари + проверка на КП
    kp_auto_draft_calls: bool = True  # намёк на КП → черновик в PIM (отправляет человек)


class CallInfo(BaseModel):
    """Информация о звонке."""

    id: str
    direction: CallDirection
    state: CallState
    caller_number: str
    started_at: datetime
    answered_at: Optional[datetime] = None
    ended_at: Optional[datetime] = None
    duration_seconds: Optional[int] = None
    transcript_preview: Optional[str] = None
    sms_sent: bool = False


class ActiveCall(BaseModel):
    """Активный звонок."""

    id: str
    direction: CallDirection
    caller_number: str
    started_at: datetime
    duration_seconds: int = 0
    transcript: List[dict] = []


class SMSMessage(BaseModel):
    """SMS сообщение."""

    id: int
    direction: str  # incoming/outgoing
    number: str
    text: str
    sent_at: datetime
    status: str


class SendSMSRequest(BaseModel):
    """Запрос на отправку SMS."""

    number: str
    text: str


class ATCommandRequest(BaseModel):
    """Запрос AT команды (для отладки)."""

    command: str
    timeout: float = 5.0


class ATCommandResponse(BaseModel):
    """Ответ AT команды."""

    command: str
    response: List[str]
    success: bool
    error: Optional[str] = None


class DialRequest(BaseModel):
    """Запрос на исходящий звонок."""

    number: str


class DTMFRequest(BaseModel):
    """Запрос на отправку DTMF тонов."""

    digits: str


# ============== Helpers ==============


def _require_gsm(gsm_svc):
    """Raise 503 if GSM service is not available."""
    if gsm_svc is None:
        raise HTTPException(
            status_code=503,
            detail="GSM сервис не инициализирован. Проверьте подключение модуля.",
        )
    return gsm_svc


# ============== Status Endpoints ==============


@router.get("/status")
async def gsm_status(
    gsm_svc=Depends(get_gsm_service), user: User = Depends(require_permission("gsm", "view"))
) -> GSMStatus:
    """Получить статус GSM модуля."""
    if gsm_svc is None:
        return GSMStatus(
            state=ModuleState.DISCONNECTED,
            last_error="GSM сервис не инициализирован. Модуль не подключен.",
        )

    status = await gsm_svc.get_status()
    return GSMStatus(
        state=ModuleState(status.state),
        signal_strength=status.signal_strength,
        signal_percent=status.signal_percent,
        sim_status=status.sim_status,
        network_name=status.network_name,
        network_registered=status.network_registered,
        phone_number=status.phone_number,
        at_port=gsm_svc.port,
        module_info=status.module_info,
        last_error=status.last_error,
        mock_mode=status.mock_mode,
        network_mode=status.network_mode,
    )


@router.get("/internet-status")
async def internet_status(user: User = Depends(require_permission("gsm", "view"))):
    """Получить статус интернет-подключения и текущий LLM-бэкенд."""
    from app.dependencies import get_container

    container = get_container()
    monitor = getattr(container, "internet_monitor", None)
    if monitor is None:
        return {"status": "unavailable", "message": "InternetMonitor не запущен"}

    st = monitor.state
    return {
        "status": st.status.value,
        "ping_ms": round(st.ping_ms, 1) if st.ping_ms else None,
        "current_llm_backend": st.current_llm_backend,
        "switch_count": st.switch_count,
        "check_count": st.check_count,
        "last_check": st.last_check,
        "last_online": st.last_online,
        "last_offline": st.last_offline,
    }


@router.post("/initialize")
async def initialize_module(
    gsm_svc=Depends(get_gsm_service),
    user: User = Depends(require_permission("gsm", "edit")),
):
    """Инициализировать GSM модуль."""
    gsm = _require_gsm(gsm_svc)

    if gsm.state == "ready":
        return {"status": "ok", "message": "GSM модуль уже инициализирован"}

    ok = await gsm.initialize()
    if ok:
        mode = "mock" if gsm.mock_mode else "hardware"
        return {"status": "ok", "message": f"GSM модуль инициализирован ({mode} mode)"}
    else:
        raise HTTPException(
            status_code=500,
            detail=f"Не удалось инициализировать GSM модуль: {gsm.last_error}",
        )


# ============== Config Endpoints ==============


@router.get("/config")
async def get_gsm_config(user: User = Depends(require_permission("gsm", "view"))) -> GSMConfig:
    """Получить конфигурацию GSM."""
    conf = await config_service.get("gsm_config", None)
    if conf:
        return GSMConfig(**conf)
    return GSMConfig()


@router.put("/config")
async def update_gsm_config(
    config: GSMConfig,
    user: User = Depends(require_permission("gsm", "edit")),
) -> GSMConfig:
    """Обновить конфигурацию GSM."""
    await config_service.set("gsm_config", config.model_dump())
    from app.dependencies import get_container
    from modules.telephony.startup import apply_recording_config

    apply_recording_config(config.model_dump(), getattr(get_container(), "gsm_voice_call", None))
    logger.info(f"GSM config updated by {user.username}")
    return config


# ============== Call Endpoints ==============


@router.get("/calls")
async def list_calls(
    limit: int = 50,
    offset: int = 0,
    state: Optional[CallState] = None,
    user: User = Depends(require_permission("gsm", "view")),
) -> dict:
    """Список звонков из БД."""
    state_val = state.value if state else None
    calls = await gsm_service.get_recent_calls(limit=limit, offset=offset, state=state_val)
    total = await gsm_service.count_calls(state=state_val)
    briefs = await call_analysis_service.briefs([c["id"] for c in calls])
    for call in calls:
        call["analysis"] = briefs.get(call["id"])

    return {
        "calls": calls,
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@router.get("/calls/active")
async def get_active_call(
    gsm_svc=Depends(get_gsm_service), user: User = Depends(require_permission("gsm", "view"))
):
    """Получить активный звонок."""
    if gsm_svc is None:
        return None
    return gsm_svc.get_active_call()


def _analysis_http(e: CallAnalysisError) -> HTTPException:
    return HTTPException(status_code=e.status_code, detail=str(e))


@router.get("/calls/{call_id}")
async def get_call(call_id: str, user: User = Depends(require_permission("gsm", "view"))) -> dict:
    """Карточка звонка: звонок, расшифровка, саммари, КП."""
    try:
        return await call_analysis_service.details(call_id)
    except CallAnalysisError as e:
        raise _analysis_http(e) from e


@router.get("/calls/{call_id}/recording")
async def get_call_recording(
    call_id: str, user: User = Depends(require_permission("gsm", "view"))
) -> FileResponse:
    """Запись разговора (WAV стерео: слева клиент, справа мы)."""
    try:
        path = await call_analysis_service.recording_path(call_id)
    except CallAnalysisError as e:
        raise _analysis_http(e) from e
    return FileResponse(path, media_type="audio/wav", filename=f"{call_id}.wav")


@router.post("/calls/{call_id}/transcribe")
async def transcribe_call(
    call_id: str, user: User = Depends(require_permission("gsm", "edit"))
) -> dict:
    """Заново расшифровать запись (и пересобрать саммари) — в очереди."""
    try:
        await call_analysis_service.recording_path(call_id)
    except CallAnalysisError as e:
        raise _analysis_http(e) from e
    from modules.telephony.models import ANALYSIS_PENDING

    await call_analysis_service._save(call_id, status=ANALYSIS_PENDING, error=None)
    queued = call_analysis_service.enqueue(call_id)
    return {"queued": queued, "queue": call_analysis_service.queue_state()}


@router.post("/calls/{call_id}/summary")
async def summarize_call(
    call_id: str, user: User = Depends(require_permission("gsm", "edit"))
) -> dict:
    """Сгенерировать саммари заново по готовой расшифровке."""
    try:
        analysis = await call_analysis_service.summarize(call_id, auto_kp=False)
    except CallAnalysisError as e:
        raise _analysis_http(e) from e
    return {"analysis": analysis}


@router.post("/calls/{call_id}/kp/prepare")
async def prepare_call_kp(
    call_id: str, user: User = Depends(require_permission("sales", "edit"))
) -> dict:
    """Подобрать позиции для КП из разговора по каталогу (без создания в PIM)."""
    try:
        proposal = await call_analysis_service.prepare_kp(call_id)
    except CallAnalysisError as e:
        raise _analysis_http(e) from e
    return {"proposal": proposal}


class CallKpRequest(BaseModel):
    """Правки менеджера перед созданием черновика КП."""

    items: Optional[List[dict[str, Any]]] = None
    customer: Optional[dict[str, Any]] = None
    delivery: Optional[str] = None
    channel_instance_id: Optional[str] = None
    target: Optional[str] = None
    email: Optional[str] = None


@router.post("/calls/{call_id}/kp")
async def create_call_kp(
    call_id: str,
    request: CallKpRequest,
    user: User = Depends(require_permission("sales", "edit")),
) -> dict:
    """Черновик КП в PIM по итогам звонка. Отправка — отдельным подтверждением."""
    try:
        quote = await call_analysis_service.create_kp(
            call_id,
            created_by=user.username,
            origin="manual",
            overrides=request.model_dump(exclude_none=True),
        )
    except CallAnalysisError as e:
        raise _analysis_http(e) from e
    return {"quote": quote}


@router.post("/calls/answer")
async def answer_call(
    gsm_svc=Depends(get_gsm_service),
    user: User = Depends(require_permission("gsm", "manage")),
):
    """Ответить на входящий звонок."""
    gsm = _require_gsm(gsm_svc)

    ok = await gsm.answer()
    if ok:
        if gsm.active_call:
            await gsm_service.update_call_state(
                call_id=gsm.active_call.id,
                state="active",
                answered_at=gsm.active_call.answered_at,
            )
        return {"status": "ok", "message": "Звонок принят"}
    else:
        raise HTTPException(status_code=400, detail="Нет входящего звонка для ответа")


@router.post("/calls/hangup")
async def hangup_call(
    gsm_svc=Depends(get_gsm_service),
    user: User = Depends(require_permission("gsm", "manage")),
):
    """Завершить текущий звонок."""
    gsm = _require_gsm(gsm_svc)

    # Capture call info before hangup clears it
    call = gsm.active_call
    ok = await gsm.hangup()
    if ok:
        if call:
            await gsm_service.update_call_state(
                call_id=call.id,
                state="completed",
                ended_at=datetime.utcnow(),
            )
        return {"status": "ok", "message": "Звонок завершён"}
    else:
        raise HTTPException(status_code=400, detail="Нет активного звонка")


@router.post("/calls/dial")
async def dial_number(
    request: DialRequest,
    gsm_svc=Depends(get_gsm_service),
    user: User = Depends(require_permission("gsm", "manage")),
):
    """Позвонить на номер."""
    gsm = _require_gsm(gsm_svc)

    ok, result = await gsm.dial(request.number)
    if ok:
        await gsm_service.create_call(
            direction="outgoing",
            state="ringing",
            caller_number=request.number,
            call_id=result,
        )
        return {"status": "ok", "call_id": result, "message": f"Звонок на {request.number}"}
    else:
        raise HTTPException(status_code=400, detail=result)


# ============== SMS Endpoints ==============


@router.get("/sms")
async def list_sms(
    limit: int = 50, offset: int = 0, user: User = Depends(require_permission("gsm", "view"))
) -> dict:
    """Список SMS из БД."""
    messages = await gsm_service.get_recent_sms(limit=limit, offset=offset)
    total = await gsm_service.count_sms()

    return {
        "messages": messages,
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@router.post("/sms")
async def send_sms(
    request: SendSMSRequest,
    gsm_svc=Depends(get_gsm_service),
    user: User = Depends(require_permission("gsm", "manage")),
):
    """Отправить SMS."""
    gsm = _require_gsm(gsm_svc)

    ok, error = await gsm.send_sms(request.number, request.text)
    if ok:
        await gsm_service.create_sms(
            direction="outgoing",
            number=request.number,
            text=request.text,
            status="sent",
        )
        return {"status": "ok", "message": f"SMS отправлено на {request.number}"}
    else:
        raise HTTPException(status_code=500, detail=error or "Не удалось отправить SMS")


# ============== DTMF Endpoint ==============


@router.post("/dtmf")
async def send_dtmf(
    request: DTMFRequest,
    gsm_svc=Depends(get_gsm_service),
    user: User = Depends(require_permission("gsm", "manage")),
):
    """Отправить DTMF тоны во время звонка."""
    gsm = _require_gsm(gsm_svc)

    ok = await gsm.send_dtmf(request.digits)
    if ok:
        return {"status": "ok", "message": f"DTMF отправлено: {request.digits}"}
    else:
        raise HTTPException(status_code=400, detail="Нет активного звонка или ошибка DTMF")


# ============== Modem SMS Endpoints ==============


@router.post("/sms/read-modem")
async def read_modem_sms(
    gsm_svc=Depends(get_gsm_service),
    user: User = Depends(require_permission("gsm", "manage")),
):
    """Прочитать SMS из памяти модема (SIM-карта)."""
    gsm = _require_gsm(gsm_svc)

    messages = await gsm.read_all_sms()
    # Save to DB (with dedup) and clean SIM storage (only ~30 slots)
    saved = 0
    for msg in messages:
        status = (msg.get("status") or "").upper()
        direction = "outgoing" if status.startswith("STO") else "incoming"
        sms_status = "sent" if direction == "outgoing" else "received"
        created = await gsm_service.create_sms_dedup(
            direction=direction,
            number=msg.get("number", "unknown"),
            text=msg.get("text", ""),
            status=sms_status,
        )
        if created:
            saved += 1

    # Clean SIM storage to prevent overflow
    if messages:
        await gsm.delete_all_sms()

    return {
        "status": "ok",
        "count": saved,
    }


@router.post("/sms/clear-modem")
async def clear_modem_sms(
    gsm_svc=Depends(get_gsm_service),
    user: User = Depends(require_permission("gsm", "manage")),
):
    """Очистить все SMS из памяти модема."""
    gsm = _require_gsm(gsm_svc)

    ok = await gsm.delete_all_sms()
    if ok:
        return {"status": "ok", "message": "SMS на SIM-карте удалены"}
    else:
        raise HTTPException(status_code=500, detail="Не удалось очистить SMS")


# ============== Conversation Endpoints ==============


@router.get("/conversations")
async def list_conversations(
    limit: int = 50,
    offset: int = 0,
    user: User = Depends(require_permission("gsm", "view")),
) -> dict:
    """Список переписок, сгруппированных по номерам."""
    conversations = await gsm_service.get_conversations(limit=limit, offset=offset)
    total = await gsm_service.count_conversations()
    return {
        "conversations": conversations,
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@router.get("/conversations/{number:path}")
async def get_conversation(
    number: str,
    user: User = Depends(require_permission("gsm", "view")),
) -> dict:
    """Полная переписка + звонки для конкретного номера."""
    messages = await gsm_service.get_messages_by_number(number)
    calls = await gsm_service.get_calls_by_number(number)
    return {
        "number": number,
        "messages": messages,
        "calls": calls,
    }


# ============== Debug Endpoints ==============


@router.post("/at")
async def execute_at_command(
    request: ATCommandRequest,
    gsm_svc=Depends(get_gsm_service),
    user: User = Depends(require_permission("gsm", "manage")),
) -> ATCommandResponse:
    """Выполнить AT команду (для отладки)."""
    gsm = _require_gsm(gsm_svc)

    success, lines = await gsm.execute_at(request.command, timeout=request.timeout)
    return ATCommandResponse(
        command=request.command,
        response=lines,
        success=success,
    )


@router.get("/ports")
async def list_serial_ports(user: User = Depends(require_permission("gsm", "view"))) -> dict:
    """Список доступных serial портов."""
    dev_path = Path("/dev")

    usb_ports = [str(p) for p in dev_path.glob("ttyUSB*")]
    acm_ports = [str(p) for p in dev_path.glob("ttyACM*")]

    return {
        "usb_ports": sorted(usb_ports),
        "acm_ports": sorted(acm_ports),
        "total": len(usb_ports) + len(acm_ports),
    }


# ============== Voice Call AI Endpoints ==============


@router.get("/voice-call/status")
async def voice_call_status(user: User = Depends(require_permission("gsm", "view"))) -> dict:
    """Get voice call AI service status."""
    from app.dependencies import get_container

    container = get_container()
    vc = getattr(container, "gsm_voice_call", None)
    if not vc:
        return {"available": False, "reason": "Voice call service not initialized"}
    return {"available": True, **vc.get_status()}


class VoiceCallConfigRequest(BaseModel):
    auto_answer: Optional[bool] = None
    auto_answer_rings: Optional[int] = None
    greeting: Optional[str] = None
    system_prompt: Optional[str] = None
    tts_voice: Optional[str] = None  # "xtts" or "piper"
    piper_voice: Optional[str] = None  # "irina", "dmitri"
    rag_mode: Optional[str] = None  # "none", "all", "selected"
    knowledge_collection_ids: Optional[List[int]] = None
    llm_backend: Optional[str] = None  # None = system default, "vllm", "cloud:{id}"
    sms_auto_reply: Optional[bool] = None


@router.get("/voice-call/config")
async def get_voice_call_config(
    user: User = Depends(require_permission("gsm", "view")),
) -> dict:
    """Get voice call AI configuration."""
    from app.dependencies import get_container

    container = get_container()
    vc = getattr(container, "gsm_voice_call", None)
    if not vc:
        return {"available": False}
    return {"available": True, **vc.get_config()}


@router.put("/voice-call/config")
async def voice_call_config(
    request: VoiceCallConfigRequest,
    user: User = Depends(require_permission("gsm", "manage")),
) -> dict:
    """Update voice call AI configuration."""
    from app.dependencies import get_container

    container = get_container()
    vc = getattr(container, "gsm_voice_call", None)
    if not vc:
        raise HTTPException(status_code=404, detail="Voice call service not available")

    if request.auto_answer is not None:
        vc.auto_answer = request.auto_answer
    if request.auto_answer_rings is not None:
        vc.auto_answer_rings = request.auto_answer_rings
    if request.greeting is not None:
        vc.greeting = request.greeting
    if request.system_prompt is not None:
        vc.system_prompt = request.system_prompt
    if request.tts_voice is not None:
        vc.tts_voice = request.tts_voice
    if request.piper_voice is not None:
        vc.piper_voice = request.piper_voice
    if request.rag_mode is not None:
        vc.rag_mode = request.rag_mode
    if request.knowledge_collection_ids is not None:
        vc.knowledge_collection_ids = request.knowledge_collection_ids
    if request.llm_backend is not None:
        vc.llm_backend = request.llm_backend or None  # empty string → None (system default)
    if request.sms_auto_reply is not None:
        vc.sms_auto_reply = request.sms_auto_reply

    return {"status": "updated", **vc.get_config()}
