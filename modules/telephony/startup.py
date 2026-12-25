"""Telephony domain startup: GSM service, voice calls, SMS/call persistence."""

import logging
from datetime import datetime
from pathlib import Path


logger = logging.getLogger(__name__)


async def _load_gsm_config() -> dict:
    """Read gsm_config from system_config ({} when absent or broken)."""
    try:
        from modules.core.service import config_service

        raw = await config_service.get("gsm_config", None)
        return raw if isinstance(raw, dict) else {}
    except Exception as e:
        logger.warning(f"⚠️ gsm_config read failed: {e}")
        return {}


def _resolve_ports(cfg: dict) -> tuple:
    """Resolve (at_port, audio_port, baud_rate): config → auto-detect → defaults."""
    from app.services.gsm_service import detect_at_port, detect_audio_port

    at_port = str(cfg.get("at_port") or "")
    audio_port = str(cfg.get("audio_port") or "")
    try:
        baud_rate = int(cfg.get("baud_rate") or 115200)
    except (TypeError, ValueError):
        baud_rate = 115200

    if at_port and not Path(at_port).exists():
        logger.warning(f"⚠️ AT-порт из конфига не найден: {at_port} — определяю автоматически")
        at_port = ""
    if not at_port:
        at_port = detect_at_port() or "/dev/ttyUSB2"
    if not audio_port:
        audio_port = detect_audio_port() or "/dev/ttyUSB4"
    return at_port, audio_port, baud_rate


def _wire_persistence(gsm) -> None:
    """Attach DB-persistence callbacks (must run BEFORE voice_call.start())."""
    from modules.telephony.service import gsm_service as db_service

    async def _persist_call_start(call_info) -> None:
        await db_service.create_call_once(
            direction=call_info.direction,
            state=call_info.state,
            caller_number=call_info.caller_number,
            call_id=call_info.id,
        )

    async def _persist_caller_id(call_id: str, number: str) -> None:
        await db_service.update_call_number(call_id, number)

    async def _persist_call_answered(call_id: str, call_info) -> None:
        await db_service.update_call_state(
            call_id,
            "active",
            answered_at=call_info.answered_at or datetime.utcnow(),
        )

    async def _persist_call_end(call_info) -> None:
        # Normalize: the DB must never see a bare "ringing"
        state = call_info.state
        if state == "ringing":
            state = "missed" if call_info.direction == "incoming" else "failed"
        elif state == "active":
            state = "completed"
        await db_service.update_call_state(
            call_info.id,
            state,
            answered_at=call_info.answered_at,
            ended_at=datetime.utcnow(),
        )

    async def _persist_sms(sms) -> None:
        if not isinstance(sms, dict) or "raw" in sms:
            return  # read failed — message stays on SIM, periodic sync picks it up
        number = sms.get("number") or "unknown"
        text = sms.get("text") or ""
        if not text.strip():
            return
        await db_service.create_sms_dedup(
            direction="incoming", number=number, text=text, status="received"
        )

    gsm.on_incoming_call = _persist_call_start
    gsm.on_caller_id = _persist_caller_id
    gsm.on_call_updated = _persist_call_answered
    gsm.on_call_ended = _persist_call_end
    gsm.on_sms_received = _persist_sms


async def _sweep_sim_sms(gsm) -> int:
    """Import SMS stored on the SIM into the DB (no auto-replies for old ones).

    Deletes each message only after a successful DB save, in reverse index
    order so deletions don't shift the indices of pending messages.
    """
    from modules.telephony.service import gsm_service as db_service

    try:
        messages = await gsm.read_all_sms()
    except Exception as e:
        logger.warning(f"GSM: sweep read_all_sms failed: {e}")
        return 0
    if not messages:
        return 0

    logger.info(f"📱 SIM sweep: {len(messages)} сообщение(й) на SIM-карте")
    imported = 0
    for msg in reversed(messages):
        index = msg.get("index", -1)
        try:
            number = msg.get("number") or "unknown"
            text = msg.get("text") or ""
            status = (msg.get("status") or "").upper()
            if not text.strip():
                await gsm.delete_sms(index)
                continue
            direction = "outgoing" if status.startswith("STO") else "incoming"
            sms_status = "sent" if direction == "outgoing" else "received"
            saved = await db_service.create_sms_dedup(
                direction=direction, number=number, text=text, status=sms_status
            )
            if saved:
                imported += 1
            await gsm.delete_sms(index)
        except Exception as e:
            logger.warning(f"GSM: sweep failed for SMS #{index}: {e}")
    if imported:
        logger.info(f"📱 SIM sweep: импортировано {imported} SMS в БД")
    return imported


def _register_sync_task(gsm, task_registry) -> None:
    """Register the periodic SIM sync task (TaskRegistry, every 5 minutes)."""
    if task_registry is None or gsm.mock_mode:
        return

    async def gsm_sms_sync() -> None:
        await _sweep_sim_sms(gsm)

    try:
        task_registry.register("gsm-sms-sync", gsm_sms_sync, interval=300, initial_delay=60)
        logger.info("📱 Задача gsm-sms-sync зарегистрирована (каждые 300с)")
    except ValueError as e:
        logger.warning(f"GSM: gsm-sms-sync not registered: {e}")


def apply_recording_config(cfg: dict, voice_call=None) -> None:
    """gsm_config flags → recorder and analysis (startup and every config save)."""
    from modules.telephony.call_analysis import call_analysis_service

    call_analysis_service.enabled = bool(cfg.get("analyze_calls", True))
    call_analysis_service.kp_auto_draft = bool(cfg.get("kp_auto_draft_calls", True))
    if voice_call is not None:
        voice_call.record_calls = bool(cfg.get("record_calls", True))


def _register_analysis_task(task_registry) -> None:
    """One long-running worker: recordings → transcript → summary → КП."""
    if task_registry is None:
        return
    from modules.telephony.call_analysis import call_analysis_service

    try:
        task_registry.register("gsm-call-analysis", call_analysis_service.worker)
        logger.info("📼 Задача gsm-call-analysis зарегистрирована (очередь расшифровки звонков)")
    except ValueError as e:
        logger.warning(f"GSM: gsm-call-analysis not registered: {e}")


async def init_gsm_services(container, deployment_mode: str, task_registry=None) -> None:
    """Initialize GSM telephony: service, DB persistence, voice calls, SIM sync."""
    if deployment_mode == "cloud":
        return

    # Old recordings can be re-analysed from the panel even when the modem is absent.
    _register_analysis_task(task_registry)

    try:
        from app.services.gsm_service import GSMService

        cfg = await _load_gsm_config()
        at_port, audio_port, baud_rate = _resolve_ports(cfg)

        try:
            network_mode = int(cfg.get("network_mode_cnmp") or 2)
        except (TypeError, ValueError):
            network_mode = 2
        gsm_service = GSMService(port=at_port, baud_rate=baud_rate, network_mode=network_mode)
        await gsm_service.initialize()
        container.gsm_service = gsm_service
        mode = "mock" if gsm_service.mock_mode else "hardware"
        logger.info(f"✅ GSM service initialized ({mode} mode, AT={at_port}, audio={audio_port})")

        # DB persistence first — voice_call.start() chains onto these callbacks
        _wire_persistence(gsm_service)

        # Start voice call service (auto-answer with AI assistant)
        try:
            from app.services.gsm_voice_call import GSMVoiceCallService

            voice_call = GSMVoiceCallService(
                gsm_service=gsm_service,
                stt_service=getattr(container, "stt_service", None),
                tts_service=container.anna_voice_service or container.voice_service,
                piper_service=container.piper_service,
                audio_port=audio_port,
                tts_voice="xtts",  # or "piper" for CPU
                piper_voice="irina",  # irina / dmitri
                rag_mode="all",  # use all knowledge collections
            )
            from modules.telephony.call_analysis import call_analysis_service

            apply_recording_config(cfg, voice_call)
            voice_call.on_recording_ready = call_analysis_service.on_recording
            await voice_call.start()
            container.gsm_voice_call = voice_call
            logger.info("✅ GSM Voice Call service started (auto-answer)")
        except Exception as vc_err:
            logger.warning(f"⚠️ GSM Voice Call not available: {vc_err}")

        # Import SMS already stored on the SIM, then keep the SIM in sync
        if not gsm_service.mock_mode:
            try:
                await _sweep_sim_sms(gsm_service)
            except Exception as e:
                logger.warning(f"⚠️ GSM SIM sweep failed: {e}")
            _register_sync_task(gsm_service, task_registry)
    except Exception as gsm_err:
        logger.warning(f"⚠️ GSM service not available: {gsm_err}")
