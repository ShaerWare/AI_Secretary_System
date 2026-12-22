"""Core health and status endpoints.

Provides root endpoint, health check, and deployment mode query.
"""

import logging
import os
import re
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.exception_handlers import http_exception_handler
from fastapi.responses import FileResponse, JSONResponse, Response
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.dependencies import get_container
from cloud_llm_service import CloudLLMService
from db.integration import get_database_status


logger = logging.getLogger(__name__)

router = APIRouter(tags=["core"])

DEPLOYMENT_MODE = os.getenv("DEPLOYMENT_MODE", "full").lower()
if DEPLOYMENT_MODE not in ("full", "cloud", "local"):
    DEPLOYMENT_MODE = "full"

# The landing is a static, self-contained page: its own inline scripts, self-hosted fonts
# Yandex.Metrika (counter 115152122, webvisor on — needs blob: frames) and Google Tag Manager
# GTM-M7N7XJ5X with GA4 inside. Production nginx sends no CSP; this one is for the :8002 preview.
_METRIKA = "https://mc.yandex.ru https://mc.yandex.com https://mc.yandex.kz https://mc.yandex.by"
_GOOGLE = (
    "https://www.googletagmanager.com https://*.googletagmanager.com"
    " https://*.google-analytics.com https://*.analytics.google.com"
)
LANDING_CSP = "; ".join(
    [
        "default-src 'self'",
        f"script-src 'self' 'unsafe-inline' {_METRIKA} https://yastatic.net {_GOOGLE}",
        "style-src 'self' 'unsafe-inline'",
        "font-src 'self'",
        f"img-src 'self' data: {_METRIKA} {_GOOGLE}",
        f"connect-src 'self' {_METRIKA} {_GOOGLE}",
        f"frame-src blob: {_METRIKA}",
        f"child-src blob: {_METRIKA}",
        "frame-ancestors 'none'",
        "object-src 'none'",
        "base-uri 'self'",
    ]
)


# Files of the built landing (scripts/build_landing.py) served from the site root.
_LANDING_FILES = {
    "favicon.svg": "image/svg+xml",
    "favicon.ico": "image/x-icon",
    "apple-touch-icon.png": "image/png",
    "og-image.png": "image/png",
    "og-image-en.png": "image/png",
    "og-image-kk.png": "image/png",
    "robots.txt": "text/plain; charset=utf-8",
    "sitemap.xml": "application/xml",
    "sitemap-docs.xml": "application/xml",
    "sitemap-pages.xml": "application/xml",
    "llms.txt": "text/plain; charset=utf-8",
    "llms-full.txt": "text/plain; charset=utf-8",
}


def _landing_dir() -> Path | None:
    """LANDING_DIR — folder of the built landing (e.g. site/v2); unset — no landing.

    Production serves the landing from nginx; this is for previewing it on :8002.
    """
    raw = os.getenv("LANDING_DIR", "").strip()
    if not raw:
        return None
    path = Path(raw)
    if not path.is_absolute():
        path = Path(__file__).resolve().parents[2] / path
    return path if path.is_dir() else None


def _landing_page(rel: str) -> FileResponse | None:
    base = _landing_dir()
    page = base / rel / "index.html" if base else None
    if page and page.is_file():
        return FileResponse(
            page, media_type="text/html", headers={"Content-Security-Policy": LANDING_CSP}
        )
    return None


def _not_found() -> JSONResponse:
    return JSONResponse({"detail": "Not Found"}, status_code=404)


@router.get("/en/", include_in_schema=False)
async def landing_en():
    return _landing_page("en") or _not_found()


@router.get("/kk/", include_in_schema=False)
async def landing_kk():
    return _landing_page("kk") or _not_found()


_DOCS_SLUG = re.compile(r"^[a-z0-9][a-z0-9-]*$")


@router.get("/docs/", include_in_schema=False)
async def landing_docs():
    """Project docs built from the wiki (scripts/build_docs.py → site/v2/docs/)."""
    return _landing_page("docs") or _not_found()


@router.get("/docs/{slug}/", include_in_schema=False)
async def landing_docs_page(slug: str):
    page = _landing_page(f"docs/{slug}") if _DOCS_SLUG.match(slug) else None
    return page or _not_found()


# English and Kazakh docs: site/v2/en/docs/, site/v2/kk/docs/ (translations, build_docs.py)
@router.get("/en/docs/", include_in_schema=False)
async def landing_docs_en():
    return _landing_page("en/docs") or _not_found()


@router.get("/en/docs/{slug}/", include_in_schema=False)
async def landing_docs_page_en(slug: str):
    page = _landing_page(f"en/docs/{slug}") if _DOCS_SLUG.match(slug) else None
    return page or _not_found()


@router.get("/kk/docs/", include_in_schema=False)
async def landing_docs_kk():
    return _landing_page("kk/docs") or _not_found()


@router.get("/kk/docs/{slug}/", include_in_schema=False)
async def landing_docs_page_kk(slug: str):
    page = _landing_page(f"kk/docs/{slug}") if _DOCS_SLUG.match(slug) else None
    return page or _not_found()


# Solution pages (scripts/build_pages.py → site/v2/<slug>/, en/<slug>/, kk/<slug>/).
# One explicit route per page: a "/{slug}/" pattern would shadow /admin/ and the API.
# Keep in step with PAGES in scripts/build_pages.py.
SOLUTION_PAGES = (
    "private-ai",
    "local-llm",
    "personal-data",
    "cloud-vs-local",
    "ai-kp",
    "ai-implementation",
)


def _make_solution_route(rel: str):
    async def serve():
        return _landing_page(rel) or _not_found()

    return serve


for _slug in SOLUTION_PAGES:
    for _prefix in ("", "en/", "kk/"):
        router.add_api_route(
            f"/{_prefix}{_slug}/",
            _make_solution_route(f"{_prefix}{_slug}"),
            methods=["GET"],
            include_in_schema=False,
        )


def _make_landing_file_route(name: str, media_type: str):
    async def serve():
        base = _landing_dir()
        path = base / name if base else None
        if path and path.is_file():
            return FileResponse(path, media_type=media_type)
        return _not_found()

    return serve


_LANDING_IMG = re.compile(r"^[a-z0-9][a-z0-9-]*\.(webp|png|jpg)$")
_IMG_TYPES = {"webp": "image/webp", "png": "image/png", "jpg": "image/jpeg"}


@router.get("/img/{name}", include_in_schema=False)
async def landing_image(name: str):
    """Product screenshots of the landing (site/v2/img/)."""
    base = _landing_dir()
    path = base / "img" / name if base and _LANDING_IMG.match(name) else None
    if path and path.is_file():
        return FileResponse(path, media_type=_IMG_TYPES[name.rsplit(".", 1)[1]])
    return _not_found()


@router.get("/img/docs/{name}", include_in_schema=False)
async def landing_docs_image(name: str):
    """Admin panel screenshots of the docs pages (site/v2/img/docs/, scripts/build_docs.py)."""
    base = _landing_dir()
    path = base / "img" / "docs" / name if base and _LANDING_IMG.match(name) else None
    if path and path.is_file():
        return FileResponse(path, media_type=_IMG_TYPES[name.rsplit(".", 1)[1]])
    return _not_found()


_LANDING_FONT = re.compile(r"^[a-z0-9][a-z0-9-]*\.woff2$")


@router.get("/fonts/{name}", include_in_schema=False)
async def landing_font(name: str):
    """Self-hosted landing fonts (site/v2/fonts/, subset WOFF2)."""
    base = _landing_dir()
    path = base / "fonts" / name if base and _LANDING_FONT.match(name) else None
    if path and path.is_file():
        return FileResponse(path, media_type="font/woff2")
    return _not_found()


async def landing_http_exception_handler(request: Request, exc: StarletteHTTPException) -> Response:
    """A browser that hits a dead link gets the landing's 404 page; API clients keep JSON.

    Registered in orchestrator.py. Only with LANDING_DIR (local preview); in production
    nginx serves site/v2/404.html itself (error_page 404).
    """
    base = _landing_dir()
    page = base / "404.html" if base else None
    if (
        exc.status_code == 404
        and page
        and page.is_file()
        and "text/html" in request.headers.get("accept", "")
        and not request.url.path.startswith(("/admin", "/v1", "/widget", "/webhooks"))
    ):
        return FileResponse(
            page,
            status_code=404,
            media_type="text/html",
            headers={"Content-Security-Policy": LANDING_CSP},
        )
    return await http_exception_handler(request, exc)


# one explicit route per file — a "/{name}" catch-all would shadow /health and friends
for _name, _media in _LANDING_FILES.items():
    router.add_api_route(
        f"/{_name}", _make_landing_file_route(_name, _media), include_in_schema=False
    )


@router.get("/")
async def root(request: Request):
    """Проверка работоспособности.

    Если задан LANDING_DIR и запрос пришёл из браузера, отдаём лендинг;
    API-клиенты по-прежнему получают JSON.
    """
    if "text/html" in request.headers.get("accept", ""):
        page = _landing_page("")
        if page:
            return page
    return {
        "status": "ok",
        "service": "AI Secretary Orchestrator",
        "endpoints": {
            "health": "/health",
            "process_call": "/process_call (POST)",
            "tts": "/tts (POST)",
            "stt": "/stt (POST)",
            "chat": "/chat (POST)",
        },
    }


@router.get("/health")
async def health_check():
    """Проверка здоровья всех сервисов"""
    container = get_container()
    current_llm_service = container.llm_service

    # Определяем тип LLM сервиса
    llm_backend_type = "unknown"
    if current_llm_service:
        if isinstance(current_llm_service, CloudLLMService):
            ptype = getattr(current_llm_service, "provider_type", "cloud")
            llm_backend_type = f"cloud ({ptype}: {current_llm_service.model_name})"
        elif hasattr(current_llm_service, "api_url"):  # vLLM
            llm_backend_type = f"vllm ({current_llm_service.model_name})"
        elif hasattr(current_llm_service, "model_name"):
            llm_backend_type = f"cloud ({current_llm_service.model_name})"

    services_status = {
        "voice_clone_xtts_anna": container.anna_voice_service is not None,
        "voice_clone_xtts_marina": container.voice_service is not None,
        "voice_clone_openvoice": container.openvoice_service is not None,
        "piper_tts": container.piper_service is not None,
        "stt": container.stt_service is not None,
        "llm": current_llm_service is not None,
        "llm_backend": llm_backend_type,
        "streaming_tts": container.streaming_tts_manager is not None,
        "current_voice": container.current_voice_config,
    }

    # Для health check достаточно любой TTS + llm
    any_tts = (
        services_status["voice_clone_xtts_anna"]
        or services_status["voice_clone_xtts_marina"]
        or services_status["voice_clone_openvoice"]
        or services_status["piper_tts"]
    )
    # In cloud mode, TTS is not required for healthy status
    if DEPLOYMENT_MODE == "cloud":
        core_ok = services_status["llm"]
    else:
        core_ok = any_tts and services_status["llm"]

    # Get database status
    db_status = await get_database_status()

    result = {
        "status": "healthy" if core_ok else "degraded",
        "deployment_mode": DEPLOYMENT_MODE,
        "services": services_status,
        "database": db_status.get("database", {}),
        "timestamp": datetime.now().isoformat(),
    }

    # Добавляем статистику streaming TTS если доступен
    if container.streaming_tts_manager is not None:
        result["streaming_tts_stats"] = container.streaming_tts_manager.get_stats()

    # Vector Search status
    vs_client = container.vector_search_client
    if vs_client is not None:
        try:
            vs_health = await vs_client.health()
            result["vector_search"] = {
                "status": "ok" if vs_health else "unavailable",
                "url": vs_client.base_url,
                **(vs_health if vs_health else {}),
            }
        except Exception:
            result["vector_search"] = {"status": "unavailable", "url": vs_client.base_url}

    # Internet monitor status
    im = getattr(container, "internet_monitor", None)
    if im is not None:
        st = im.state
        result["internet"] = {
            "status": st.status.value,
            "ping_ms": round(st.ping_ms, 1) if st.ping_ms else None,
            "current_llm_backend": st.current_llm_backend,
            "switch_count": st.switch_count,
            "last_check": st.last_check,
        }

    return result


@router.get("/admin/deployment-mode")
async def get_deployment_mode():
    """Return current deployment mode for frontend."""
    return {"mode": DEPLOYMENT_MODE}
