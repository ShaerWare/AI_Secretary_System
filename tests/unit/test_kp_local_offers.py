"""КП без PIM: документ, ссылка и PDF живут у секретаря.

Одобрение и таймеры — те же, что с PIM (test_kp_workflow.py); здесь проверяется,
что без ключа PIM вся цепочка работает, а черновик не виден снаружи.
"""

import io
from datetime import timedelta

import httpx
import pytest
import pytest_asyncio
from fastapi import FastAPI

from modules.kp import local_offers as local_module
from modules.kp import router as kp_router_module
from modules.kp import service as kp_module
from modules.kp.models import (
    STATUS_FAILED,
    STATUS_PENDING,
    STATUS_SENT,
    STATUS_SUPERSEDED,
    STATUS_VIEWED,
)
from modules.kp.service import KpError, kp_service
from tests.unit.test_kp_workflow import _draft, _shift_now, env  # noqa: F401


SITE = "https://firma.example"
BROWSER = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0) Firefox/133.0"}


@pytest_asyncio.fixture()
async def local(env, monkeypatch):  # noqa: F811
    monkeypatch.setattr(kp_module, "is_configured", lambda: False)
    monkeypatch.setattr(local_module, "AsyncSessionLocal", env["factory"])
    monkeypatch.setattr("modules.core.service.config_service", kp_module.config_service)
    await kp_service.save_settings(
        {
            "issuer_name": "ООО «Ромашка»",
            "issuer_details": "ИНН 6600000000",
            "doc_currency": "RUB",
            "doc_vat_percent": 20,
            "public_url": SITE + "/",
        }
    )
    app = FastAPI()
    app.include_router(kp_router_module.public_router)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url=SITE, headers=BROWSER
    ) as client:
        yield {**env, "client": client}


def _token(link: str) -> str:
    return link.rsplit("/", 1)[1]


async def test_no_pim_and_no_company_means_no_offers(env, monkeypatch):  # noqa: F811
    monkeypatch.setattr(kp_module, "is_configured", lambda: False)
    assert (await kp_service.status())["provider"] is None
    with pytest.raises(KpError) as e:
        await _draft()
    assert e.value.status_code == 503


async def test_pim_wins_when_both_are_set_up(env):  # noqa: F811
    await kp_service.save_settings({"issuer_name": "ООО «Ромашка»"})
    quote = await _draft()
    assert quote["pim_id"] > 0 and len(env["pim"].created) == 1


async def test_draft_is_ours_and_invisible_until_approved(local):
    quote = await _draft()
    assert quote["status"] == STATUS_PENDING
    assert quote["pim_id"] < 0 and quote["number"] and quote["link"] is None
    assert quote["total"] == 314070 and quote["currency"] == "₽"
    assert local["pim"].created == [] and local["sent"] == []

    async with local["factory"]() as s:
        row = await s.get(local_module.KpLocalOffer, -quote["pim_id"])
    assert (await local["client"].get(f"/offer/{row.token}")).status_code == 404
    assert (await local["client"].get(f"/offer/{row.token}/pdf")).status_code == 404


async def test_approve_sends_link_and_client_sees_the_page(local):
    quote = await _draft()
    sent = await kp_service.approve(quote["id"], "director")
    assert sent["status"] == STATUS_SENT and sent["link"].startswith(f"{SITE}/offer/")
    assert sent["link"] in local["sent"][0][3] and "{link}" not in local["sent"][0][3]

    url = f"/offer/{_token(sent['link'])}"
    # Превью мессенджера — не просмотр клиентом.
    await local["client"].get(url, headers={"User-Agent": "WhatsApp/2.23.20.0 A"})
    assert (await kp_service.get_quote(quote["id"]))["status"] == STATUS_SENT

    page = await local["client"].get(url)
    assert page.status_code == 200 and page.headers["cache-control"] == "no-store"
    for part in ("ООО «Ромашка»", "Кабель КГ-хл 1х70", "314 070 ₽", "НДС 20%: 52 345 ₽"):
        assert part in page.text
    viewed = await kp_service.get_quote(quote["id"])
    assert viewed["status"] == STATUS_VIEWED and viewed["viewed_at"]

    pdf = await local["client"].get(url + "/pdf")
    assert pdf.headers["content-type"] == "application/pdf"
    assert pdf.content.startswith(b"%PDF-")


async def test_pdf_has_readable_text(local):
    import pdfplumber

    quote = await _draft()
    with pdfplumber.open(io.BytesIO(await kp_service.pdf(quote["id"]))) as doc:
        text = doc.pages[0].extract_text()
    for part in (quote["number"], "ООО «Ромашка»", "ТОО Тест", "КГтп 1х25", "314 070 ₽"):
        assert part in text


async def test_page_escapes_what_the_client_wrote(local):
    quote = await _draft(customer={"name": "<script>alert(1)</script>"})
    sent = await kp_service.approve(quote["id"], "director")
    page = await local["client"].get(f"/offer/{_token(sent['link'])}")
    assert "<script>" not in page.text and "&lt;script&gt;" in page.text


async def test_without_public_address_the_client_gets_text(local):
    await kp_service.save_settings({"public_url": ""})
    quote = await _draft()
    result = await kp_service.approve(quote["id"], "director")
    assert result["status"] == STATUS_SENT
    text = local["sent"][0][3]
    assert "1. Кабель КГ-хл 1х70 — 30 × 9 483 = 284 490 ₽" in text
    assert "Итого: 314 070 ₽" in text
    assert "{link}" not in text and "Открыть КП" not in text


async def test_link_delivery_without_address_fails_with_a_hint(local):
    await kp_service.save_settings({"public_url": ""})
    quote = await _draft(delivery="link", channel_instance_id="", target="")
    result = await kp_service.approve(quote["id"], "director")
    assert result["status"] == STATUS_FAILED and "скачайте PDF" in result["error"]


async def test_reissue_is_a_new_draft_and_old_link_warns(local):
    quote = await _draft()
    sent = await kp_service.approve(quote["id"], "director")
    new = await kp_service.reissue(quote["id"], "director", valid_days=2)
    assert new["status"] == STATUS_PENDING and new["number"] != quote["number"]
    assert (await kp_service.get_quote(quote["id"]))["status"] == STATUS_SUPERSEDED
    page = await local["client"].get(f"/offer/{_token(sent['link'])}")
    assert "заменено новым" in page.text


async def test_deleted_draft_number_is_never_reused(local):
    first = await _draft()
    assert await kp_service.delete(first["id"])
    assert (await _draft())["number"] != first["number"]


async def test_expired_page_warns(local):
    quote = await _draft()
    sent = await kp_service.approve(quote["id"], "director")
    _shift_now(local["monkeypatch"], timedelta(days=10))
    page = await local["client"].get(f"/offer/{_token(sent['link'])}")
    assert "Срок предложения истёк" in page.text


async def test_changing_settings_does_not_rewrite_a_sent_offer(local):
    quote = await _draft()
    sent = await kp_service.approve(quote["id"], "director")
    await kp_service.save_settings({"issuer_name": "Другая фирма", "doc_vat_percent": 0})
    page = await local["client"].get(f"/offer/{_token(sent['link'])}")
    assert "ООО «Ромашка»" in page.text and "НДС 20%" in page.text


async def test_email_carries_the_pdf(local, monkeypatch):
    from modules.channels.email import mailbox
    from modules.channels.email.service import email_instance_service

    async def get_instance(instance_id, include_secrets=False):
        return {"email_address": "sales@firma.example", "display_name": "Ромашка"}

    letters = []
    monkeypatch.setattr(email_instance_service, "get_instance", get_instance)
    monkeypatch.setattr(mailbox, "send", lambda inst, msg: letters.append(msg))
    await kp_service.save_settings({"doc_email_instance_id": "box"})
    quote = await _draft(
        delivery="email", email="client@example.com", channel_instance_id="", target=""
    )
    result = await kp_service.approve(quote["id"], "director")
    assert result["status"] == STATUS_SENT
    (letter,) = letters
    (pdf,) = letter.iter_attachments()
    assert letter["To"] == "client@example.com"
    assert pdf.get_content_type() == "application/pdf"
    body = letter.get_body().get_content()
    assert result["link"] in body and "{link}" not in body


@pytest.mark.parametrize(
    "bad",
    [
        {"doc_currency": "XXX"},
        {"doc_vat_percent": 120},
        {"public_url": "javascript:alert(1)"},
        {"public_url": "https://a.example/path"},
    ],
)
async def test_bad_settings_are_refused(local, bad):
    with pytest.raises(KpError):
        await kp_service.save_settings(bad)
