# modules/admin/router_legal.py
"""Legal compliance router - privacy policy, terms, consents."""

import html
import logging
import os
import re
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from auth_manager import User, require_permission
from db.database import AsyncSessionLocal
from db.models import CONSENT_TYPES
from db.repositories.consent import ConsentRepository


logger = logging.getLogger(__name__)


router = APIRouter(tags=["legal"])

# Version of the /consent text below. Bump it with every change of CONSENT_RU / CONSENT_EN:
# each stored landing consent (user_consents) records the version it was given to.
LEAD_CONSENT_VERSION = "2026-12-17"


# =============================================================================
# Request/Response Models
# =============================================================================


class ConsentRequest(BaseModel):
    """Request to grant or revoke consent."""

    user_id: str = Field(..., description="User identifier (telegram_id, session_id)")
    user_type: str = Field(..., description="User type: telegram, widget, admin")
    consent_type: str = Field(..., description="Type of consent")
    consent_version: str = Field("1.0", description="Version of the consent document")


class ConsentBulkRequest(BaseModel):
    """Request to grant multiple consents at once."""

    user_id: str
    user_type: str
    consent_types: List[str]
    consent_version: str = "1.0"


class DataDeletionRequest(BaseModel):
    """Request for GDPR data deletion.

    Two modes:
    - Admin user: set user_id (int) to delete by users.id
    - External contact: set provider + provider_uid to delete by channel identity
    """

    user_id: Optional[int] = Field(None, description="Internal user ID (admin users)")
    provider: Optional[str] = Field(None, description="Channel: telegram, whatsapp, widget")
    provider_uid: Optional[str] = Field(None, description="External user ID in channel")
    confirm: bool = Field(..., description="Must be true to confirm deletion")


# =============================================================================
# Public Endpoints - Privacy Policy & Terms
# =============================================================================


def _lang(lang: str) -> str:
    """ru / en / kk; anything else is Russian (the original text)."""
    return lang if lang in ("en", "kk") else "ru"


def _with_lang_switch(page: str, path: str, lang: str) -> str:
    """Put a RU · EN · KZ switch to the same document in the other languages on top of the page."""
    links = " · ".join(
        f"<b>{label}</b>"
        if code == lang
        else f'<a href="{path}{"" if code == "ru" else "?lang=" + code}" hreflang="{code}">{label}</a>'
        for code, label in (("ru", "RU"), ("en", "EN"), ("kk", "KZ"))
    )
    return page.replace(
        "<body>", f'<body>\n    <nav style="text-align:right;font-size:.9em">{links}</nav>', 1
    )


@router.get("/privacy-policy", response_class=HTMLResponse)
async def get_privacy_policy(lang: str = "ru"):
    """Get privacy policy page."""
    lang = _lang(lang)
    tpl = {"en": PRIVACY_POLICY_EN, "kk": PRIVACY_POLICY_KK}.get(lang, PRIVACY_POLICY_RU)
    return HTMLResponse(content=_with_lang_switch(tpl, "/privacy-policy", lang))


@router.get("/terms", response_class=HTMLResponse)
async def get_terms_of_service(lang: str = "ru"):
    """Get terms of service page."""
    lang = _lang(lang)
    tpl = {"en": TERMS_OF_SERVICE_EN, "kk": TERMS_OF_SERVICE_KK}.get(lang, TERMS_OF_SERVICE_RU)
    return HTMLResponse(content=_with_lang_switch(tpl, "/terms", lang))


def _operator() -> dict[str, str]:
    """Personal data operator as the consent names it (152-ФЗ, ст. 9 ч. 4).

    Set in .env: LEGAL_OPERATOR_NAME (full legal name), _ID (registration numbers as they
    should read, e.g. "ИНН 6600000000, КПП 660001001, ОГРН 1000000000000"), _ADDRESS (legal
    address), _EMAIL, _PHONE, _SITE. Name and address are required by law; without the name
    the text falls back to the project and its Telegram contact.
    """
    return {
        k: html.escape(os.getenv(f"LEGAL_OPERATOR_{k.upper()}", "").strip())
        for k in ("name", "id", "address", "email", "phone", "site")
    }


@router.get("/consent", response_class=HTMLResponse)
async def get_data_processing_consent(lang: str = "ru"):
    """Consent to personal data processing for the landing lead form.

    A separate document on purpose: since 01.09.2025 consent must not be part of the
    privacy policy or any other text (152-ФЗ, ст. 9 ч. 1).
    """
    op = _operator()
    lang = _lang(lang)
    name = op["name"] or {
        "en": "Sekretar24 project (developer ShaerWare)",
        "kk": "«Секретарь24» жобасы (әзірлеуші ShaerWare)",
    }.get(lang, "проект «Секретарь24» (разработчик ShaerWare)")
    details = ", ".join(
        x
        for x in (
            op["id"],
            op["address"]
            and ({"en": "address", "kk": "мекенжайы"}.get(lang, "адрес") + f": {op['address']}"),
        )
        if x
    )
    contacts = " · ".join(
        x
        for x in (
            op["email"] and f'<a href="mailto:{op["email"]}">{op["email"]}</a>',
            op["phone"]
            and f'<a href="tel:{re.sub(r"[^0-9+]", "", op["phone"])}">{op["phone"]}</a>',
            '<a href="https://t.me/shaerware">Telegram @shaerware</a>',
            op["site"] and f'<a href="{op["site"]}">{op["site"]}</a>',
        )
        if x
    )
    tpl = {"en": CONSENT_EN, "kk": CONSENT_KK}.get(lang, CONSENT_RU)
    page = (
        tpl.replace("{OPERATOR}", name + (f" ({details})" if details else ""))
        .replace("{CONTACTS}", contacts)
        .replace("{VERSION}", LEAD_CONSENT_VERSION)
    )
    return HTMLResponse(_with_lang_switch(page, "/consent", lang))


@router.get("/consent-types")
async def get_consent_types():
    """Get available consent types."""
    return {"consent_types": CONSENT_TYPES}


# =============================================================================
# Consent Management Endpoints
# =============================================================================


@router.get("/admin/legal/consents/{user_id}")
async def admin_get_user_consents(
    user_id: str,
    user: User = Depends(require_permission("settings", "manage")),
):
    """Get all consents for a user."""
    async with AsyncSessionLocal() as session:
        repo = ConsentRepository(session)
        consents = await repo.get_user_consents(user_id)
        return {"consents": consents, "user_id": user_id}


@router.post("/legal/consents/grant")
async def grant_consent(
    request: ConsentRequest,
    req: Request,
):
    """Grant a consent (public endpoint for widgets/bots)."""
    if request.consent_type not in CONSENT_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid consent_type. Must be one of: {list(CONSENT_TYPES.keys())}",
        )

    # Get IP and User-Agent from request
    ip_address = req.client.host if req.client else None
    forwarded = req.headers.get("X-Forwarded-For")
    if forwarded:
        ip_address = forwarded.split(",")[0].strip()
    user_agent = req.headers.get("User-Agent", "")[:500]

    async with AsyncSessionLocal() as session:
        repo = ConsentRepository(session)
        consent = await repo.grant_consent(
            user_id=request.user_id,
            user_type=request.user_type,
            consent_type=request.consent_type,
            consent_version=request.consent_version,
            ip_address=ip_address,
            user_agent=user_agent,
        )
        await session.commit()
        return {"consent": consent}


@router.post("/legal/consents/grant-bulk")
async def grant_bulk_consents(
    request: ConsentBulkRequest,
    req: Request,
):
    """Grant multiple consents at once."""
    invalid_types = [ct for ct in request.consent_types if ct not in CONSENT_TYPES]
    if invalid_types:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid consent types: {invalid_types}",
        )

    ip_address = req.client.host if req.client else None
    forwarded = req.headers.get("X-Forwarded-For")
    if forwarded:
        ip_address = forwarded.split(",")[0].strip()
    user_agent = req.headers.get("User-Agent", "")[:500]

    async with AsyncSessionLocal() as session:
        repo = ConsentRepository(session)
        granted = []
        for consent_type in request.consent_types:
            consent = await repo.grant_consent(
                user_id=request.user_id,
                user_type=request.user_type,
                consent_type=consent_type,
                consent_version=request.consent_version,
                ip_address=ip_address,
                user_agent=user_agent,
            )
            granted.append(consent)
        await session.commit()
        return {"consents": granted}


@router.post("/legal/consents/grant-required")
async def grant_required_consents(
    request: ConsentRequest,
    req: Request,
):
    """Grant all required consents at once."""
    ip_address = req.client.host if req.client else None
    forwarded = req.headers.get("X-Forwarded-For")
    if forwarded:
        ip_address = forwarded.split(",")[0].strip()
    user_agent = req.headers.get("User-Agent", "")[:500]

    async with AsyncSessionLocal() as session:
        repo = ConsentRepository(session)
        granted = await repo.grant_all_required(
            user_id=request.user_id,
            user_type=request.user_type,
            consent_version=request.consent_version,
            ip_address=ip_address,
            user_agent=user_agent,
        )
        await session.commit()
        return {"consents": granted}


@router.post("/admin/legal/consents/revoke")
async def admin_revoke_consent(
    user_id: str,
    consent_type: str,
    user: User = Depends(require_permission("settings", "manage")),
):
    """Revoke a consent (admin only)."""
    if consent_type not in CONSENT_TYPES:
        raise HTTPException(status_code=400, detail="Invalid consent_type")

    async with AsyncSessionLocal() as session:
        repo = ConsentRepository(session)
        consent = await repo.revoke_consent(user_id, consent_type)
        await session.commit()
        if not consent:
            raise HTTPException(status_code=404, detail="Consent not found")
        return {"consent": consent}


@router.get("/admin/legal/consents/check/{user_id}")
async def admin_check_consents(
    user_id: str,
    user: User = Depends(require_permission("settings", "view")),
):
    """Check if user has granted all required consents (admin only)."""
    async with AsyncSessionLocal() as session:
        repo = ConsentRepository(session)
        result = await repo.check_required_consents(user_id)
        return result


@router.get("/admin/legal/stats")
async def admin_get_consent_stats(user: User = Depends(require_permission("settings", "manage"))):
    """Get consent statistics."""
    async with AsyncSessionLocal() as session:
        repo = ConsentRepository(session)
        stats = await repo.get_consent_stats()
        return {"stats": stats}


# =============================================================================
# GDPR Data Deletion
# =============================================================================


@router.post("/admin/legal/gdpr/delete")
async def admin_gdpr_delete_data(
    request: DataDeletionRequest,
    user: User = Depends(require_permission("settings", "manage")),
):
    """Delete all user data (GDPR right to erasure).

    Two modes:
    - Admin user: {"user_id": 5, "confirm": true}
    - External contact: {"provider": "telegram", "provider_uid": "123456", "confirm": true}

    Cascade-deletes PII data, anonymizes audit/payment logs.
    """
    if not request.confirm:
        raise HTTPException(
            status_code=400,
            detail="Must confirm deletion by setting confirm=true",
        )

    from app.services.gdpr_service import delete_admin_user_data, delete_contact_data
    from modules.monitoring.service import audit_service

    if request.user_id is not None:
        # Admin user deletion
        if request.user_id == user.id:
            raise HTTPException(status_code=400, detail="Cannot delete own account")

        await audit_service.log(
            action="gdpr_delete",
            resource="user",
            resource_id=str(request.user_id),
            user_id=user.username,
            details=f"GDPR cascade delete for admin user {request.user_id}",
        )

        async with AsyncSessionLocal() as session:
            report = await delete_admin_user_data(session, request.user_id)

        logger.info(
            "GDPR delete admin user %d by %s: %s",
            request.user_id,
            user.username,
            report,
        )
        return {
            "status": "deleted",
            "mode": "admin_user",
            "user_id": request.user_id,
            "report": report,
        }

    elif request.provider and request.provider_uid:
        # External contact deletion
        valid_providers = ("telegram", "whatsapp", "widget")
        if request.provider not in valid_providers:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid provider. Must be one of: {valid_providers}",
            )

        await audit_service.log(
            action="gdpr_delete",
            resource="contact",
            resource_id=f"{request.provider}:{request.provider_uid}",
            user_id=user.username,
            details=f"GDPR cascade delete for {request.provider} contact {request.provider_uid}",
        )

        async with AsyncSessionLocal() as session:
            report = await delete_contact_data(session, request.provider, request.provider_uid)

        logger.info(
            "GDPR delete contact %s:%s by %s: %s",
            request.provider,
            request.provider_uid,
            user.username,
            report,
        )
        return {
            "status": "deleted",
            "mode": "contact",
            "provider": request.provider,
            "provider_uid": request.provider_uid,
            "report": report,
        }

    else:
        raise HTTPException(
            status_code=400,
            detail="Provide either user_id (admin user) or provider+provider_uid (external contact)",
        )


# =============================================================================
# Privacy Policy & Terms Content
# =============================================================================

PRIVACY_POLICY_RU = """
<!DOCTYPE html>
<html lang="ru">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Политика конфиденциальности - AI Secretary</title>
    <style>
        body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
               max-width: 800px; margin: 0 auto; padding: 20px; line-height: 1.6; }
        h1 { color: #1a1a1a; }
        h2 { color: #333; margin-top: 30px; }
        p { color: #444; }
        ul { color: #444; }
        .date { color: #666; font-size: 0.9em; }
    </style>
</head>
<body>
    <h1>Политика конфиденциальности</h1>
    <p class="date">Последнее обновление: январь 2027</p>

    <h2>1. Общие положения</h2>
    <p>Настоящая Политика конфиденциальности описывает, как AI Secretary System
    собирает, использует и защищает информацию пользователей.</p>

    <h2>2. Какие данные мы собираем</h2>
    <ul>
        <li><strong>Текстовые сообщения:</strong> содержание переписки с ассистентом</li>
        <li><strong>Голосовые данные:</strong> записи голоса для синтеза речи (TTS) и распознавания (STT)</li>
        <li><strong>Идентификаторы:</strong> Telegram ID, IP-адрес, User-Agent</li>
        <li><strong>Технические данные:</strong> логи использования сервисов</li>
        <li><strong>Заявки с сайта:</strong> имя и контакт (телефон или Telegram), которые вы указали в форме, — чтобы связаться с вами</li>
        <li><strong>Прайс, загруженный для примера КП:</strong> товары и цены из вашего файла и последний запрос к нему — чтобы показать КП на ваших товарах. Храним не дольше 7 дней, удалить прайс можно сразу в той же панели. Языковой модели передаются текст запроса и описание товаров из прайса (название, артикул, размер и другие характеристики), но не цены. По умолчанию их обрабатывает модель Qwen4 на нашем компьютере, а когда он недоступен — облачная модель Claude (Anthropic, США), поэтому не указывайте в запросе персональные данные</li>
        <li><strong>Аналитика сайта:</strong> на ai-sekretar24.ru работает сервис Яндекс.Метрика (ООО «Яндекс»): он использует cookie и собирает обезличенные данные о посещениях, кликах и действиях на странице, включая запись сессий (Вебвизор). Значения, введённые в форму заявки, Вебвизор не записывает. Рекламы на сайте нет: Google Analytics и рекламные сети не используются. Метрика включается только после того, как вы нажмёте «Принять» в уведомлении о cookie. Отключить Метрику можно, нажав «Отказаться» или запретив cookie в браузере</li>
        <li><strong>Собственный счётчик посещений:</strong> сайт считает посещения сам, без cookie и без передачи данных третьим лицам: какая страница открыта, с какого сайта пришёл посетитель, компьютер это или телефон, сколько секунд страница была на экране и было ли на ней действие. IP-адрес и User-Agent в счётчике не сохраняются: из них вычисляется обезличенный код, который меняется каждые сутки</li>
    </ul>

    <h2>3. Как мы используем данные</h2>
    <ul>
        <li>Предоставление услуг AI-ассистента</li>
        <li>Улучшение качества распознавания и синтеза речи</li>
        <li>Обучение моделей машинного обучения (с вашего согласия)</li>
        <li>Техническая поддержка и диагностика</li>
    </ul>

    <h2>4. Хранение данных</h2>
    <p>Данные хранятся на серверах владельца системы. Срок хранения:</p>
    <ul>
        <li>История чатов: до удаления пользователем или 1 год неактивности</li>
        <li>Голосовые записи: до 90 дней или до отзыва согласия</li>
        <li>Логи: до 90 дней</li>
    </ul>

    <h2>5. Защита данных</h2>
    <p>Мы применяем технические меры защиты:</p>
    <ul>
        <li>Шифрование данных при передаче (HTTPS/TLS)</li>
        <li>Ограничение доступа к данным</li>
        <li>Регулярное резервное копирование</li>
    </ul>

    <h2>6. Ваши права</h2>
    <p>В соответствии с законодательством РФ и GDPR вы имеете право:</p>
    <ul>
        <li>Получить копию своих данных</li>
        <li>Исправить неточные данные</li>
        <li>Удалить свои данные ("право быть забытым")</li>
        <li>Отозвать согласие на обработку</li>
        <li>Ограничить обработку данных</li>
    </ul>

    <h2>7. Согласия</h2>
    <p>Перед использованием сервиса вы даёте согласие на:</p>
    <ul>
        <li>Обработку персональных данных</li>
        <li>Запись и обработку голоса (опционально)</li>
        <li>Запись телефонных разговоров (для телефонии)</li>
    </ul>
    <p>Вы можете отозвать согласие в любой момент через настройки или обратившись к администратору.</p>
    <p>Заявку с сайта ai-sekretar24.ru мы обрабатываем только после отдельного согласия, которое вы
    отмечаете в форме: <a href="/consent">Согласие на обработку персональных данных</a>.</p>

    <h2>8. Контакты</h2>
    <p>По вопросам обработки данных обращайтесь к администратору системы.</p>
</body>
</html>
"""

PRIVACY_POLICY_EN = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Privacy Policy - AI Secretary</title>
    <style>
        body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
               max-width: 800px; margin: 0 auto; padding: 20px; line-height: 1.6; }
        h1 { color: #1a1a1a; }
        h2 { color: #333; margin-top: 30px; }
        p { color: #444; }
        ul { color: #444; }
        .date { color: #666; font-size: 0.9em; }
    </style>
</head>
<body>
    <h1>Privacy Policy</h1>
    <p class="date">Last updated: January 2027</p>

    <h2>1. Introduction</h2>
    <p>This Privacy Policy describes how AI Secretary System collects, uses,
    and protects user information.</p>

    <h2>2. Data We Collect</h2>
    <ul>
        <li><strong>Text messages:</strong> conversation content with the assistant</li>
        <li><strong>Voice data:</strong> voice recordings for TTS and STT</li>
        <li><strong>Identifiers:</strong> Telegram ID, IP address, User-Agent</li>
        <li><strong>Technical data:</strong> service usage logs</li>
        <li><strong>Website requests:</strong> the name and contact (phone or Telegram) you enter in the request form, used to get back to you</li>
        <li><strong>A price list uploaded for a sample quote:</strong> the goods and prices from your file and the last request made to it, used to show a quote with your goods. Kept for 7 days at most; you can delete the list right away in the same panel. The language model receives the text of a request and the description of the products from the price list (name, article code, size and other details), but not the prices. By default they are processed by the Qwen4 model on our own computer and, when it is unavailable, by the cloud model Claude (Anthropic, USA), so please do not put personal data in a request</li>
        <li><strong>Website analytics:</strong> ai-sekretar24.ru uses Yandex.Metrica (Yandex LLC), which sets cookies and collects anonymised data on visits, clicks and on-page actions, including session replay (Webvisor). Values typed into the request form are not recorded. There are no ads on the site: Google Analytics and ad networks are not used. Metrica starts only after you click “Accept” in the cookie notice. You can opt out of Metrica by clicking “Decline” or by blocking cookies in your browser</li>
        <li><strong>Our own visit counter:</strong> the site counts visits itself, without cookies and without sharing data with third parties: which page was opened, which site the visitor came from, computer or phone, how many seconds the page was on screen and whether there was any action on it. The counter does not store the IP address or User-Agent: they are turned into an anonymous code that changes every day</li>
    </ul>

    <h2>3. How We Use Data</h2>
    <ul>
        <li>Providing AI assistant services</li>
        <li>Improving speech recognition and synthesis quality</li>
        <li>Training machine learning models (with your consent)</li>
        <li>Technical support and diagnostics</li>
    </ul>

    <h2>4. Data Retention</h2>
    <p>Data is stored on the system owner's servers. Retention periods:</p>
    <ul>
        <li>Chat history: until deleted by user or 1 year of inactivity</li>
        <li>Voice recordings: up to 90 days or until consent revoked</li>
        <li>Logs: up to 90 days</li>
    </ul>

    <h2>5. Data Protection</h2>
    <p>We apply technical protection measures:</p>
    <ul>
        <li>Data encryption in transit (HTTPS/TLS)</li>
        <li>Access restrictions</li>
        <li>Regular backups</li>
    </ul>

    <h2>6. Your Rights</h2>
    <p>Under GDPR and applicable laws, you have the right to:</p>
    <ul>
        <li>Access your data</li>
        <li>Rectify inaccurate data</li>
        <li>Erase your data ("right to be forgotten")</li>
        <li>Withdraw consent</li>
        <li>Restrict processing</li>
    </ul>

    <h2>7. Consents</h2>
    <p>Before using the service, you consent to:</p>
    <ul>
        <li>Personal data processing</li>
        <li>Voice recording and processing (optional)</li>
        <li>Phone call recording (for telephony)</li>
    </ul>
    <p>You can withdraw consent at any time through settings or by contacting the administrator.</p>
    <p>Requests from the ai-sekretar24.ru form are processed only after a separate consent ticked in
    the form: <a href="/consent?lang=en">Consent to personal data processing</a>.</p>

    <h2>8. Contact</h2>
    <p>For data processing inquiries, contact the system administrator.</p>
</body>
</html>
"""
PRIVACY_POLICY_KK = """
<!DOCTYPE html>
<html lang="kk">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Құпиялылық саясаты — Секретарь24</title>
    <style>
        body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
               max-width: 800px; margin: 0 auto; padding: 20px; line-height: 1.6; }
        h1 { color: #1a1a1a; }
        h2 { color: #333; margin-top: 30px; }
        p { color: #444; }
        ul { color: #444; }
        .date { color: #666; font-size: 0.9em; }
    </style>
</head>
<body>
    <h1>Құпиялылық саясаты</h1>
    <p class="date">Соңғы жаңарту: 2027 жылғы қаңтар</p>

    <h2>1. Жалпы ережелер</h2>
    <p>Осы Құпиялылық саясаты Секретарь24 жүйесі пайдаланушылардың ақпаратын қалай жинайтынын,
    пайдаланатынын және қорғайтынын сипаттайды.</p>

    <h2>2. Қандай деректерді жинаймыз</h2>
    <ul>
        <li><strong>Мәтіндік хабарламалар:</strong> ассистентпен хат алмасудың мазмұны</li>
        <li><strong>Дауыс деректері:</strong> сөйлеу синтезі (TTS) мен сөйлеуді тану (STT) үшін дауыс жазбалары</li>
        <li><strong>Сәйкестендіргіштер:</strong> Telegram ID, IP мекенжайы, User-Agent</li>
        <li><strong>Техникалық деректер:</strong> сервистерді пайдалану логтары</li>
        <li><strong>Сайттағы өтінімдер:</strong> сізбен байланысу үшін формада көрсеткен атыңыз бен байланыс деректеріңіз (телефон немесе Telegram)</li>
        <li><strong>КҰ үлгісі үшін жүктелген прайс:</strong> файлыңыздағы тауарлар мен бағалар және оған қойылған соңғы сұрау — өз тауарларыңызбен КҰ көрсету үшін. 7 күннен артық сақтамаймыз, прайсты сол панельде бірден жоюға болады. Тілдік модельге сұрау мәтіні мен прайстағы тауарлардың сипаттамасы (атауы, артикулы, өлшемі және басқа белгілері) беріледі, бағалар берілмейді. Оларды әдепкіде өз компьютеріміздегі Qwen4 моделі, ал ол қолжетімсіз болса — бұлттық Claude моделі (Anthropic, АҚШ) өңдейді, сондықтан сұрауда дербес деректерді жазбаңыз</li>
        <li><strong>Сайт аналитикасы:</strong> ai-sekretar24.ru сайтында Яндекс.Метрика сервисі («Яндекс» ЖШҚ) жұмыс істейді: ол cookie файлдарын пайдаланады және кірулер, басулар мен беттегі әрекеттер туралы иесіздендірілген деректерді, соның ішінде сессия жазбасын (Вебвизор) жинайды. Өтінім формасына енгізілген мәндерді Вебвизор жазбайды. Сайтта жарнама жоқ: Google Analytics пен жарнама желілері қолданылмайды. Метрика cookie туралы хабарламада «Қабылдау» батырмасын басқаннан кейін ғана қосылады. Метриканы «Бас тарту» батырмасын басу немесе браузерде cookie файлдарына тыйым салу арқылы өшіруге болады</li>
        <li><strong>Өз кіру санауышымыз:</strong> сайт кірулерді өзі санайды, cookie қолданбайды және деректерді үшінші тұлғаларға бермейді: қай бет ашылды, келуші қай сайттан келді, компьютер ме әлде телефон ба, бет экранда неше секунд тұрды және онда әрекет болды ма. Санауыш IP-мекенжай мен User-Agent сақтамайды: олардан күн сайын өзгеретін иесіздендірілген код есептеледі</li>
    </ul>

    <h2>3. Деректерді қалай пайдаланамыз</h2>
    <ul>
        <li>ЖИ-ассистент қызметтерін ұсыну</li>
        <li>Сөйлеуді тану мен синтездеу сапасын жақсарту</li>
        <li>Машиналық оқыту модельдерін үйрету (сіздің келісіміңізбен)</li>
        <li>Техникалық қолдау және диагностика</li>
    </ul>

    <h2>4. Деректерді сақтау</h2>
    <p>Деректер жүйе иесінің серверлерінде сақталады. Сақтау мерзімі:</p>
    <ul>
        <li>Чаттар тарихы: пайдаланушы жойғанға дейін немесе 1 жыл белсенділік болмаған жағдайда</li>
        <li>Дауыс жазбалары: 90 күнге дейін немесе келісім кері қайтарылғанға дейін</li>
        <li>Логтар: 90 күнге дейін</li>
    </ul>

    <h2>5. Деректерді қорғау</h2>
    <p>Біз техникалық қорғау шараларын қолданамыз:</p>
    <ul>
        <li>Деректерді беру кезінде шифрлау (HTTPS/TLS)</li>
        <li>Деректерге қол жеткізуді шектеу</li>
        <li>Тұрақты сақтық көшірме жасау</li>
    </ul>

    <h2>6. Сіздің құқықтарыңыз</h2>
    <p>РФ заңнамасына, Қазақстан Республикасының заңнамасына және GDPR-ге сәйкес сіз мына
    құқықтарға иесіз:</p>
    <ul>
        <li>Өз деректеріңіздің көшірмесін алу</li>
        <li>Дәл емес деректерді түзету</li>
        <li>Өз деректеріңізді жою («ұмытылу құқығы»)</li>
        <li>Өңдеуге берілген келісімді кері қайтарып алу</li>
        <li>Деректерді өңдеуді шектеу</li>
    </ul>

    <h2>7. Келісімдер</h2>
    <p>Сервисті пайдаланбас бұрын сіз мыналарға келісім бересіз:</p>
    <ul>
        <li>Дербес деректерді өңдеу</li>
        <li>Дауысты жазу және өңдеу (қосымша)</li>
        <li>Телефон сөйлесулерін жазу (телефония үшін)</li>
    </ul>
    <p>Келісімді кез келген уақытта баптаулар арқылы немесе әкімшіге хабарласу арқылы кері
    қайтарып алуға болады.</p>
    <p>ai-sekretar24.ru сайтындағы өтінімді біз тек формада белгілейтін жеке келісімнен кейін ғана
    өңдейміз: <a href="/consent?lang=kk">Дербес деректерді өңдеуге келісім</a>.</p>

    <h2>8. Байланыс</h2>
    <p>Деректерді өңдеу мәселелері бойынша жүйе әкімшісіне хабарласыңыз.</p>
</body>
</html>
"""


TERMS_OF_SERVICE_RU = """
<!DOCTYPE html>
<html lang="ru">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Условия использования - AI Secretary</title>
    <style>
        body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
               max-width: 800px; margin: 0 auto; padding: 20px; line-height: 1.6; }
        h1 { color: #1a1a1a; }
        h2 { color: #333; margin-top: 30px; }
        p { color: #444; }
        ul { color: #444; }
        .date { color: #666; font-size: 0.9em; }
    </style>
</head>
<body>
    <h1>Условия использования</h1>
    <p class="date">Последнее обновление: февраль 2026</p>

    <h2>1. Принятие условий</h2>
    <p>Используя AI Secretary System, вы соглашаетесь с настоящими условиями.
    Если вы не согласны, прекратите использование сервиса.</p>

    <h2>2. Описание сервиса</h2>
    <p>AI Secretary — система виртуального секретаря с поддержкой:</p>
    <ul>
        <li>Текстового и голосового общения</li>
        <li>Синтеза речи (TTS)</li>
        <li>Распознавания речи (STT)</li>
        <li>Интеграции с Telegram и веб-сайтами</li>
    </ul>

    <h2>3. Правила использования</h2>
    <p>Запрещается:</p>
    <ul>
        <li>Использовать сервис для незаконной деятельности</li>
        <li>Передавать вредоносный код</li>
        <li>Пытаться получить несанкционированный доступ</li>
        <li>Использовать голосовое клонирование для обмана</li>
        <li>Нарушать права третьих лиц</li>
    </ul>

    <h2>4. Интеллектуальная собственность</h2>
    <p>Программное обеспечение предоставляется по лицензии MIT.
    Пользовательский контент остаётся собственностью пользователей.</p>

    <h2>5. Ограничение ответственности</h2>
    <p>Сервис предоставляется "как есть". Мы не гарантируем:</p>
    <ul>
        <li>Бесперебойную работу</li>
        <li>Точность ответов AI</li>
        <li>Сохранность данных при сбоях</li>
    </ul>

    <h2>6. Изменения условий</h2>
    <p>Мы можем изменять условия. При существенных изменениях
    пользователи будут уведомлены.</p>

    <h2>7. Применимое право</h2>
    <p>Настоящие условия регулируются законодательством Российской Федерации.</p>
</body>
</html>
"""

TERMS_OF_SERVICE_EN = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Terms of Service - AI Secretary</title>
    <style>
        body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
               max-width: 800px; margin: 0 auto; padding: 20px; line-height: 1.6; }
        h1 { color: #1a1a1a; }
        h2 { color: #333; margin-top: 30px; }
        p { color: #444; }
        ul { color: #444; }
        .date { color: #666; font-size: 0.9em; }
    </style>
</head>
<body>
    <h1>Terms of Service</h1>
    <p class="date">Last updated: February 2026</p>

    <h2>1. Acceptance of Terms</h2>
    <p>By using AI Secretary System, you agree to these terms.
    If you disagree, please stop using the service.</p>

    <h2>2. Service Description</h2>
    <p>AI Secretary is a virtual secretary system supporting:</p>
    <ul>
        <li>Text and voice communication</li>
        <li>Text-to-speech (TTS)</li>
        <li>Speech-to-text (STT)</li>
        <li>Telegram and website integrations</li>
    </ul>

    <h2>3. Usage Rules</h2>
    <p>Prohibited:</p>
    <ul>
        <li>Using the service for illegal activities</li>
        <li>Transmitting malicious code</li>
        <li>Attempting unauthorized access</li>
        <li>Using voice cloning for deception</li>
        <li>Violating third-party rights</li>
    </ul>

    <h2>4. Intellectual Property</h2>
    <p>The software is provided under the MIT license.
    User content remains the property of users.</p>

    <h2>5. Limitation of Liability</h2>
    <p>The service is provided "as is". We do not guarantee:</p>
    <ul>
        <li>Uninterrupted operation</li>
        <li>AI response accuracy</li>
        <li>Data preservation during failures</li>
    </ul>

    <h2>6. Changes to Terms</h2>
    <p>We may change these terms. Users will be notified of significant changes.</p>

    <h2>7. Governing Law</h2>
    <p>These terms are governed by the laws of the Russian Federation.</p>
</body>
</html>
"""

TERMS_OF_SERVICE_KK = """
<!DOCTYPE html>
<html lang="kk">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Пайдалану шарттары — Секретарь24</title>
    <style>
        body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
               max-width: 800px; margin: 0 auto; padding: 20px; line-height: 1.6; }
        h1 { color: #1a1a1a; }
        h2 { color: #333; margin-top: 30px; }
        p { color: #444; }
        ul { color: #444; }
        .date { color: #666; font-size: 0.9em; }
    </style>
</head>
<body>
    <h1>Пайдалану шарттары</h1>
    <p class="date">Соңғы жаңарту: 2026 жылғы ақпан</p>

    <h2>1. Шарттарды қабылдау</h2>
    <p>Секретарь24 жүйесін пайдалана отырып, сіз осы шарттармен келісесіз.
    Егер келіспесеңіз, сервисті пайдалануды тоқтатыңыз.</p>

    <h2>2. Сервис сипаттамасы</h2>
    <p>Секретарь24 — мыналарды қолдайтын виртуалды хатшы жүйесі:</p>
    <ul>
        <li>Мәтіндік және дауыстық қарым-қатынас</li>
        <li>Сөйлеу синтезі (TTS)</li>
        <li>Сөйлеуді тану (STT)</li>
        <li>Telegram мен веб-сайттарға интеграция</li>
    </ul>

    <h2>3. Пайдалану ережелері</h2>
    <p>Тыйым салынады:</p>
    <ul>
        <li>Сервисті заңсыз әрекеттер үшін пайдалануға</li>
        <li>Зиянды код таратуға</li>
        <li>Рұқсатсыз қол жеткізуге әрекет жасауға</li>
        <li>Дауысты клондауды алдау үшін пайдалануға</li>
        <li>Үшінші тұлғалардың құқықтарын бұзуға</li>
    </ul>

    <h2>4. Зияткерлік меншік</h2>
    <p>Бағдарламалық қамтамасыз ету MIT лицензиясы бойынша ұсынылады.
    Пайдаланушылардың контенті пайдаланушылардың меншігі болып қалады.</p>

    <h2>5. Жауапкершілікті шектеу</h2>
    <p>Сервис «сол күйінде» ұсынылады. Біз мыналарға кепілдік бермейміз:</p>
    <ul>
        <li>Үздіксіз жұмыс</li>
        <li>ЖИ жауаптарының дәлдігі</li>
        <li>Іркілістер кезінде деректердің сақталуы</li>
    </ul>

    <h2>6. Шарттардың өзгеруі</h2>
    <p>Біз шарттарды өзгерте аламыз. Елеулі өзгерістер туралы пайдаланушыларға хабарланады.</p>

    <h2>7. Қолданылатын құқық</h2>
    <p>Осы шарттар Ресей Федерациясының заңнамасымен реттеледі.</p>
</body>
</html>
"""


_LEGAL_STYLE = """
    <style>
        body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
               max-width: 800px; margin: 0 auto; padding: 20px; line-height: 1.6; color: #1a1a1a; }
        h1 { font-size: 1.6em; } h2 { font-size: 1.15em; margin-top: 26px; }
        p, li { color: #333; } .date { color: #666; font-size: 0.9em; }
    </style>"""

CONSENT_RU = (
    """<!DOCTYPE html>
<html lang="ru">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <meta name="robots" content="noindex">
    <title>Согласие на обработку персональных данных — Секретарь24</title>"""
    + _LEGAL_STYLE
    + """
</head>
<body>
    <h1>Согласие на обработку персональных данных</h1>
    <p class="date">Редакция от {VERSION}</p>

    <p>Отмечая галочку «Я даю согласие на обработку персональных данных» и отправляя форму заявки
    на сайте ai-sekretar24.ru, я свободно, своей волей и в своём интересе даю согласие оператору —
    {OPERATOR} — на обработку моих персональных данных на условиях ниже
    (Федеральный закон от 27.07.2006 № 152-ФЗ «О персональных данных»).</p>

    <h2>1. Какие данные</h2>
    <ul>
        <li>имя, которое я указал(а);</li>
        <li>контакт для связи: номер телефона и/или имя пользователя Telegram;</li>
        <li>выбранная услуга, язык и адрес страницы, с которой отправлена заявка;</li>
        <li>IP-адрес, данные браузера (User-Agent), дата и время отправки.</li>
    </ul>

    <h2>2. Зачем</h2>
    <p>Чтобы связаться со мной по заявке, ответить на вопросы, подготовить и согласовать
    предложение по установке, настройке или доработке программы «Секретарь24».
    Рекламные рассылки по этим данным не ведутся.</p>

    <h2>3. Что с данными делают</h2>
    <p>Сбор, запись, систематизация, накопление, хранение, уточнение, использование, передача
    (предоставление, доступ) в пределах цели выше, блокирование, удаление и уничтожение —
    с использованием средств автоматизации и без них.</p>
    <p>Заявка доставляется оператору через мессенджер Telegram (Telegram Messenger Inc.),
    серверы которого могут находиться за пределами Российской Федерации; я согласен(на) на такую
    трансграничную передачу. Другим лицам данные не передаются, кроме случаев, предусмотренных законом.</p>

    <h2>4. Сколько хранятся</h2>
    <p>До достижения цели обработки, но не дольше 1 года с даты заявки, либо до отзыва согласия,
    если он наступит раньше. После этого данные удаляются.</p>

    <h2>5. Как отозвать</h2>
    <p>Согласие действует с момента отправки формы. Отозвать его можно в любой момент, написав
    оператору: {CONTACTS}. Обработка прекращается, а данные уничтожаются в течение 10 рабочих дней
    с получения отзыва (ч. 5 ст. 21 152-ФЗ).</p>

    <p>Как ещё оператор обращается с данными — в
    <a href="/privacy-policy">Политике конфиденциальности</a>.</p>
</body>
</html>
"""
)

CONSENT_EN = (
    """<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <meta name="robots" content="noindex">
    <title>Consent to personal data processing — Sekretar24</title>"""
    + _LEGAL_STYLE
    + """
</head>
<body>
    <h1>Consent to personal data processing</h1>
    <p class="date">Version of {VERSION}</p>

    <p>By ticking “I consent to the processing of my personal data” and sending the request form on
    ai-sekretar24.ru, I freely and in my own interest consent to the operator — {OPERATOR} —
    processing my personal data on the terms below (Russian Federal Law No. 152-FZ
    “On Personal Data”; for residents of Kazakhstan also Law No. 94-V).</p>

    <h2>1. Which data</h2>
    <ul>
        <li>the name I entered;</li>
        <li>a contact: phone number and/or Telegram username;</li>
        <li>the selected service, language and the page the request was sent from;</li>
        <li>IP address, browser data (User-Agent), date and time of sending.</li>
    </ul>

    <h2>2. Why</h2>
    <p>To contact me about the request, answer questions, and prepare and agree an offer for
    installing, setting up or customising Sekretar24. No marketing mailings are sent.</p>

    <h2>3. What is done with it</h2>
    <p>Collection, recording, organisation, storage, clarification, use, transfer within the purpose
    above, blocking, deletion and destruction — with and without automation.</p>
    <p>The request reaches the operator through Telegram (Telegram Messenger Inc.), whose servers may be
    located outside Russia; I consent to this cross-border transfer. The data is not passed to anyone
    else except where the law requires it.</p>

    <h2>4. How long</h2>
    <p>Until the purpose is achieved, but no longer than 1 year from the request, or until I withdraw
    consent, whichever comes first.</p>

    <h2>5. How to withdraw</h2>
    <p>The consent applies from the moment the form is sent and can be withdrawn at any time by writing
    to the operator: {CONTACTS}. Processing stops and the data is destroyed within 10 working days.</p>

    <p>More on how data is handled: <a href="/privacy-policy?lang=en">Privacy Policy</a>.</p>
</body>
</html>
"""
)

CONSENT_KK = (
    """<!DOCTYPE html>
<html lang="kk">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <meta name="robots" content="noindex">
    <title>Дербес деректерді өңдеуге келісім — Секретарь24</title>"""
    + _LEGAL_STYLE
    + """
</head>
<body>
    <h1>Дербес деректерді өңдеуге келісім</h1>
    <p class="date">{VERSION} редакциясы</p>

    <p>«Дербес деректерді өңдеуге келісім беремін» белгісін қойып, ai-sekretar24.ru сайтындағы
    өтінім формасын жібере отырып, мен еркін, өз еркіммен және өз мүддемде операторға —
    {OPERATOR} — менің дербес деректерімді төмендегі шарттармен өңдеуге келісім беремін
    (2006 жылғы 27 шілдедегі № 152-ФЗ «Дербес деректер туралы» Ресей Федерациясының Федералдық
    заңы; Қазақстан резиденттері үшін — 2013 жылғы 21 мамырдағы № 94-V «Дербес деректер және
    оларды қорғау туралы» Қазақстан Республикасының Заңы да).</p>

    <h2>1. Қандай деректер</h2>
    <ul>
        <li>мен көрсеткен аты-жөнім;</li>
        <li>байланыс деректері: телефон нөмірі және/немесе Telegram пайдаланушы аты;</li>
        <li>таңдалған қызмет, тіл және өтінім жіберілген беттің мекенжайы;</li>
        <li>IP мекенжайы, браузер деректері (User-Agent), жіберу күні мен уақыты.</li>
    </ul>

    <h2>2. Не үшін</h2>
    <p>Өтінім бойынша менімен байланысу, сұрақтарға жауап беру, «Секретарь24» бағдарламасын
    орнату, баптау немесе жетілдіру бойынша ұсынысты дайындау және келісу үшін.
    Бұл деректер бойынша жарнамалық хабарламалар жіберілмейді.</p>

    <h2>3. Деректермен не істеледі</h2>
    <p>Жоғарыда көрсетілген мақсат шегінде жинау, жазу, жүйелеу, жинақтау, сақтау, нақтылау,
    пайдалану, беру (ұсыну, қол жеткізу), бұғаттау, жою және құрту — автоматтандыру
    құралдарын пайдаланып та, оларсыз да.</p>
    <p>Өтінім операторға Telegram мессенджері (Telegram Messenger Inc.) арқылы жеткізіледі, оның
    серверлері Ресей Федерациясынан тыс жерде орналасуы мүмкін; мен осындай трансшекаралық
    беруге келісемін. Заңда көзделген жағдайлардан басқа, деректер өзге тұлғаларға берілмейді.</p>

    <h2>4. Қанша уақыт сақталады</h2>
    <p>Өңдеу мақсатына жеткенге дейін, бірақ өтінім күнінен бастап 1 жылдан аспайды, не болмаса
    келісім ертерек кері қайтарылса, соған дейін. Одан кейін деректер жойылады.</p>

    <h2>5. Келісімді қалай кері қайтарып алуға болады</h2>
    <p>Келісім форма жіберілген сәттен бастап әрекет етеді. Оны кез келген уақытта операторға
    жазу арқылы кері қайтарып алуға болады: {CONTACTS}. Өңдеу тоқтатылады, ал деректер кері қайтару
    туралы өтініш алынғаннан кейін 10 жұмыс күні ішінде құртылады (152-ФЗ 21-бабының 5-бөлігі).</p>

    <p>Оператор деректермен тағы қалай жұмыс істейтіні туралы —
    <a href="/privacy-policy?lang=kk">Құпиялылық саясатында</a>.</p>
</body>
</html>
"""
)
