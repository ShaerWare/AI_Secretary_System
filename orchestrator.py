#!/usr/bin/env python3
"""
FastAPI entry point — wiring only, all domain logic in modules/.

Service init in modules/*/startup.py, endpoints in modules/*/router*.py,
background tasks in modules/*/tasks.py, domain services in modules/*/service.py.
"""

import logging
import os
from pathlib import Path

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import RedirectResponse, Response
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.cors_middleware import DynamicCORSMiddleware
from app.rate_limiter import limiter
from app.security_headers import SECURITY_HEADERS_ENABLED, SecurityHeadersMiddleware


# Deployment mode: "full" (default), "cloud" (no GPU/hardware), "local" (explicit full)
DEPLOYMENT_MODE = os.getenv("DEPLOYMENT_MODE", "full").lower()
if DEPLOYMENT_MODE not in ("full", "cloud", "local"):
    DEPLOYMENT_MODE = "full"

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Swagger lives under /api/: /docs/ is the site documentation (landing, LANDING_DIR or nginx)
app = FastAPI(
    title="AI Secretary Orchestrator",
    version="1.0.0",
    docs_url="/api/docs",
    redoc_url="/api/redoc",
)

# Rate limiting
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# CORS
CORS_ORIGINS_RAW = os.getenv("CORS_ORIGINS", "*")
CORS_ORIGINS = (
    ["*"]
    if CORS_ORIGINS_RAW == "*"
    else [o.strip() for o in CORS_ORIGINS_RAW.split(",") if o.strip()]
)
app.add_middleware(DynamicCORSMiddleware, static_origins=CORS_ORIGINS)
app.add_middleware(SecurityHeadersMiddleware, enabled=SECURITY_HEADERS_ENABLED)

# --- Router registration ---
from app.routers import (  # noqa: E402
    amocrm,
    audit,
    auth,
    backup,
    bot_sales,
    chat,
    claude_code,
    faq,
    github_repos,
    github_webhook,
    google,
    gsm,
    kanban,
    legal,
    llm,
    mobile,
    monitor,
    roles,
    services,
    stt,
    telegram,
    tts,
    usage,
    whatsapp,
    widget,
    wiki_rag,
    woocommerce,
    workspace,
    yoomoney_webhook,
)
from modules.channels.email.router import router as email_router  # noqa: E402
from modules.channels.universal.router import router as universal_router  # noqa: E402
from modules.channels.widget.router_public import router as widget_public_router  # noqa: E402
from modules.clients.router import router as clients_router  # noqa: E402
from modules.compat.router import router as compat_router  # noqa: E402
from modules.core.router_health import landing_http_exception_handler  # noqa: E402
from modules.core.router_health import router as health_router  # noqa: E402
from modules.knowledge.router_google_drive import router as google_drive_rag_router  # noqa: E402
from modules.knowledge.router_rss import router as rss_router  # noqa: E402
from modules.knowledge.router_site_feeds import router as site_feeds_router  # noqa: E402
from modules.kp.router import public_router as kp_public_router  # noqa: E402
from modules.kp.router import router as kp_router  # noqa: E402
from modules.kp.router import webhook_router as kp_webhook_router  # noqa: E402
from modules.llm.router_failover import router as failover_router  # noqa: E402
from modules.monitoring.router_logs import router as logs_router  # noqa: E402
from modules.monitoring.router_site_visits import router as site_visits_router  # noqa: E402
from modules.outbound.router import router as outbound_router  # noqa: E402
from modules.procurement.router import router as procurement_router  # noqa: E402
from modules.procurement.router_catalogs import router as catalogs_router  # noqa: E402
from modules.procurement.router_price_demo import router as price_demo_router  # noqa: E402
from modules.speech.router_voice_input import router as voice_input_router  # noqa: E402
from modules.stalker_os.router import router as stalker_os_router  # noqa: E402
from modules.workroom.router import router as workroom_router  # noqa: E402


# Always-available routers (all deployment modes)
_ALWAYS_ROUTERS = [
    auth,
    audit,
    faq,
    llm,
    chat,
    telegram,
    whatsapp,
    usage,
    widget,
    mobile,
    bot_sales,
    github_webhook,
    yoomoney_webhook,
    legal,
    backup,
    wiki_rag,
    woocommerce,
    github_repos,
    claude_code,
    kanban,
    roles,
    workspace,
]
for _r in _ALWAYS_ROUTERS:
    app.include_router(_r.router)
app.include_router(amocrm.router)
app.include_router(amocrm.webhook_router)
app.include_router(google.callback_router)  # Must be before static mount
app.include_router(google.router)
app.include_router(google_drive_rag_router)
app.include_router(rss_router)
app.include_router(site_feeds_router)
app.include_router(health_router)
# Dead links from a browser get the landing's 404 page when LANDING_DIR is set (local preview)
app.add_exception_handler(StarletteHTTPException, landing_http_exception_handler)
app.include_router(compat_router)
app.include_router(logs_router)
app.include_router(procurement_router)
app.include_router(catalogs_router)
app.include_router(stalker_os_router)  # read-only feed for STALKER OS, token-gated
app.include_router(outbound_router)
app.include_router(email_router)
app.include_router(universal_router)
app.include_router(failover_router)
app.include_router(kp_router)
app.include_router(clients_router)
app.include_router(workroom_router)
app.include_router(kp_webhook_router)
app.include_router(kp_public_router)
app.include_router(widget_public_router)
app.include_router(price_demo_router)
app.include_router(site_visits_router)
app.include_router(voice_input_router)  # chat mic: local engines or relayed to the workstation

# Hardware/GPU routers — skip in cloud mode
if DEPLOYMENT_MODE != "cloud":
    app.include_router(services.router)
    app.include_router(monitor.router)
    app.include_router(gsm.router)
    if stt is not None:
        app.include_router(stt.router)
    if tts is not None:
        app.include_router(tts.router)
    from modules.llm.router_finetune import router as llm_finetune_router
    from modules.llm.router_models import router as models_router
    from modules.speech.router_finetune import router as tts_finetune_router
    from modules.speech.router_voices import router as voices_router

    app.include_router(llm_finetune_router)
    app.include_router(tts_finetune_router)
    app.include_router(voices_router)
    app.include_router(models_router)
    from modules.network.router import router as network_access_router

    app.include_router(network_access_router)

# Task registry for background tasks
from modules.core.tasks import TaskRegistry  # noqa: E402


task_registry = TaskRegistry()

# Working directories
Path("./temp").mkdir(exist_ok=True)
Path("./calls_log").mkdir(exist_ok=True)


@app.on_event("startup")
async def startup_event():
    """Initialize all services via domain startup modules."""
    logger.info(f"🚀 Запуск AI Secretary Orchestrator (mode={DEPLOYMENT_MODE})")

    from app.dependencies import get_container
    from db.integration import init_database

    await init_database()

    from modules.core.startup import check_legacy_files, seed_default_workspace, seed_system_roles

    await seed_system_roles()
    await seed_default_workspace()

    # Load tiktoken encodings off the request path — the first use downloads
    # a BPE file and would otherwise block the event loop inside a handler.
    from app.utils.tokens import prewarm_token_encodings

    prewarm_token_encodings()

    try:
        # TTS/STT services
        from modules.speech.startup import (
            init_streaming_tts_manager,
            init_stt_service,
            init_tts_services,
        )

        tts_result = init_tts_services(DEPLOYMENT_MODE)
        stt_service = init_stt_service()
        streaming_tts_manager = init_streaming_tts_manager()

        # LLM service
        from modules.llm.startup import init_llm_service

        llm_backend = os.getenv("LLM_BACKEND", "vllm").lower()
        llm_service, llm_backend = await init_llm_service(llm_backend)
        os.environ["LLM_BACKEND"] = llm_backend

        # Populate service container
        container = get_container()

        # Wire up event subscriptions before any service starts publishing
        from modules.core.startup import setup_event_subscriptions

        await setup_event_subscriptions(container.event_bus)

        container.voice_service = tts_result["voice_service"]
        container.anna_voice_service = tts_result["anna_voice_service"]
        container.piper_service = tts_result["piper_service"]
        container.openvoice_service = tts_result["openvoice_service"]
        container.current_voice_config = tts_result["current_voice_config"]
        container.xtts_voice_before_unload = tts_result.get("xtts_voice_before_unload")
        container.stt_service = stt_service
        container.llm_service = llm_service
        container.streaming_tts_manager = streaming_tts_manager

        # LLM service facade (Phase 7.3)
        from modules.llm import facade as _llm_facade_module
        from modules.llm.facade import LLMServiceImpl

        llm_facade = LLMServiceImpl(container)
        container.llm_service_facade = llm_facade
        _llm_facade_module.llm_service_facade = llm_facade

        # Chat service facade (Phase 7.4)
        from modules.chat import facade as _chat_facade_module
        from modules.chat.facade import ChatServiceImpl

        chat_facade = ChatServiceImpl(container)
        container.chat_service_facade = chat_facade
        _chat_facade_module.chat_service_facade = chat_facade

        # Reload FAQ and voice presets from DB
        from modules.knowledge.startup import reload_llm_faq
        from modules.speech.startup import reload_voice_presets

        await reload_llm_faq(container)
        await reload_voice_presets(container)

        # GSM telephony (GPU/full mode only)
        from modules.telephony.startup import init_gsm_services

        await init_gsm_services(container, DEPLOYMENT_MODE, task_registry)

        # Internet Monitor + LLM auto-switching
        from modules.core.startup import init_internet_monitor

        await init_internet_monitor(container, DEPLOYMENT_MODE)

        # Wiki RAG service
        from modules.knowledge.startup import init_wiki_rag

        await init_wiki_rag(container, DEPLOYMENT_MODE, task_registry)

        check_legacy_files()

        logger.info("✅ Service container populated for modular routers")

        # Auto-start bots and bridge
        from modules.channels.telegram.startup import auto_start_bots as auto_start_telegram
        from modules.channels.whatsapp.startup import auto_start_bots as auto_start_whatsapp
        from modules.llm.startup import auto_start_bridge, bridge_health_check

        await auto_start_telegram()
        await auto_start_whatsapp()
        await auto_start_bridge()

        # Internet access to a self-hosted install (Caddy + frpc), off by default
        from modules.network.startup import init_network_access, network_access_watchdog

        await init_network_access(DEPLOYMENT_MODE)

        # Register background tasks via TaskRegistry
        from modules.channels.startup import watch_bot_processes
        from modules.core.maintenance import cleanup_expired_sessions, periodic_vacuum
        from modules.ecommerce.tasks import woocommerce_daily_sync
        from modules.kanban.tasks import sync_kanban_issues
        from modules.knowledge.rss_service import sync_all_feeds as rss_sync_all

        task_registry.register("session-cleanup", cleanup_expired_sessions, interval=3600)
        task_registry.register(
            "bridge-health-check", bridge_health_check, interval=60, initial_delay=30
        )
        task_registry.register(
            "periodic-vacuum", periodic_vacuum, interval=7 * 24 * 3600, initial_delay=24 * 3600
        )
        task_registry.register(
            "kanban-sync", sync_kanban_issues, interval=15 * 60, initial_delay=60
        )
        task_registry.register("woocommerce-sync", woocommerce_daily_sync)
        from modules.procurement.price_demo import price_demo_cleanup
        from modules.procurement.startup import init_catalogs
        from modules.procurement.tasks import (
            procurement_feed_sync,
            procurement_site_sync,
            procurement_supplier_sync,
        )

        await init_catalogs()
        task_registry.register("procurement-site-sync", procurement_site_sync)
        task_registry.register("procurement-supplier-sync", procurement_supplier_sync)
        task_registry.register("procurement-feed-sync", procurement_feed_sync)
        task_registry.register(
            "price-demo-cleanup", price_demo_cleanup, interval=3600, initial_delay=300
        )
        task_registry.register("rss-sync", rss_sync_all, interval=60 * 60, initial_delay=120)
        from modules.knowledge.site_feed_service import sync_all_site_feeds

        task_registry.register(
            "site-feed-sync", sync_all_site_feeds, interval=60 * 60, initial_delay=180
        )
        from modules.knowledge import project_kb_service as project_kb

        # Our own wiki, docs and code → knowledge collections
        task_registry.register(
            "project-kb-sync",
            project_kb.sync_project_kb,
            interval=project_kb.SYNC_INTERVAL,
            initial_delay=150,
        )
        from modules.knowledge.drive_sources import drive_rag_daily_sync

        task_registry.register("google-drive-sync", drive_rag_daily_sync)
        task_registry.register(
            "bot-process-watcher", watch_bot_processes, interval=30, initial_delay=15
        )
        from modules.channels.email.startup import register_email_tasks

        register_email_tasks(task_registry)  # email-poll: IMAP mailboxes → assistant → SMTP
        from modules.channels.universal.service import SYNC_INTERVAL, universal_service
        from modules.llm import failover

        # Local model down → cloud; bots/widgets/mailboxes shared with the server
        task_registry.register(
            "local-llm-probe", failover.probe_tick, interval=failover.PROBE_INTERVAL
        )
        task_registry.register(
            "universal-sync", universal_service.sync_tick, interval=SYNC_INTERVAL, initial_delay=10
        )
        task_registry.register(
            "network-access-watchdog", network_access_watchdog, interval=30, initial_delay=30
        )
        if DEPLOYMENT_MODE != "cloud":
            from modules.llm.startup import ensure_local_engine

            # One-shot: bring the saved local LLM profile (llama.cpp / Strata) back up.
            task_registry.register("local-engine-ensure", ensure_local_engine, initial_delay=5)
        from modules.kp.service import kp_service
        from modules.kp.tasks import INTERVAL as KP_TIMERS_INTERVAL
        from modules.kp.tasks import kp_timers_tick

        await kp_service.ensure_default_rules()
        task_registry.register(
            "kp-timers", kp_timers_tick, interval=KP_TIMERS_INTERVAL, initial_delay=90
        )
        from modules.kp.tasks import kp_telegram_tick

        # Long poll inside each run; the 1 s interval only spaces the polls.
        task_registry.register("kp-telegram", kp_telegram_tick, interval=1, initial_delay=30)
        from modules.clients.tasks import INTERVAL as CLIENT_CARDS_INTERVAL
        from modules.clients.tasks import client_cards_tick

        task_registry.register(
            "client-cards", client_cards_tick, interval=CLIENT_CARDS_INTERVAL, initial_delay=150
        )

        await task_registry.start_all()
        logger.info("✅ Основные сервисы загружены успешно")

    except Exception as e:
        logger.error(f"❌ Ошибка инициализации: {e}")
        raise


@app.on_event("shutdown")
async def shutdown_event():
    """Cleanup on shutdown."""
    logger.info("🛑 Shutting down AI Secretary Orchestrator")
    await task_registry.cancel_all()

    from modules.core.startup import graceful_shutdown

    await graceful_shutdown()

    from db.integration import shutdown_database

    await shutdown_database()
    logger.info("✅ Shutdown complete")


# --- Static Files for Vue Admin ---

DEV_MODE = os.getenv("DEV_MODE", "").lower() in ("1", "true", "yes")
VITE_DEV_URL = os.getenv("VITE_DEV_URL", "http://localhost:5173")

if DEV_MODE:
    import httpx

    @app.api_route("/admin/{path:path}", methods=["GET", "HEAD"])
    async def proxy_to_vite(path: str, request: Request):
        """Proxy static files to Vite dev server"""
        async with httpx.AsyncClient() as client:
            url = f"{VITE_DEV_URL}/admin/{path}"
            try:
                resp = await client.get(url, headers=dict(request.headers))
                return Response(
                    content=resp.content, status_code=resp.status_code, headers=dict(resp.headers)
                )
            except (httpx.ConnectError, httpx.ReadTimeout):
                return Response(
                    content=b"Vite dev server not running. Start with: cd admin && npm run dev",
                    status_code=503,
                )

    @app.get("/admin")
    async def proxy_admin_root():
        """Redirect /admin to /admin/"""
        return RedirectResponse(url="/admin/")

    logger.info(f"🔧 DEV MODE: Proxying /admin/* to Vite at {VITE_DEV_URL}")
else:
    # Production: serve built Vue app
    admin_dist_path = Path(__file__).parent / "admin" / "dist"
    if admin_dist_path.exists():
        from app.static_files import AdminStaticFiles

        app.mount(
            "/admin", AdminStaticFiles(directory=str(admin_dist_path), html=True), name="admin"
        )
        logger.info(f"📂 Vue admin mounted at /admin from {admin_dist_path}")


if __name__ == "__main__":
    from dotenv import load_dotenv

    load_dotenv()
    port = int(os.getenv("ORCHESTRATOR_PORT", 8002))
    # 0.0.0.0 нужен в Docker; на проде за nginx — 127.0.0.1, иначе порт торчит наружу
    # в обход nginx (а forwarded_allow_ips="*" позволяет подделать X-Forwarded-For).
    host = os.getenv("ORCHESTRATOR_HOST", "0.0.0.0")
    logger.info(f"🎯 Запуск Orchestrator на {host}:{port}")
    uvicorn.run(
        "orchestrator:app",
        host=host,
        port=port,
        reload=False,
        log_level="info",
        proxy_headers=True,
        forwarded_allow_ips="*",
    )
