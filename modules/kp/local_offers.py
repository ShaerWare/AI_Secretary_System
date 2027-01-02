"""КП documents for an install without a PIM.

Same methods as :class:`modules.kp.pim_client.PimClient`, so the approval,
delivery and timer code in ``service.py`` does not care where a document lives.
Ids are negative: ``KpQuote.pim_id < 0`` means «this document is ours».

What the PIM does for a document is done here: number, PDF, client link and a
letter with the PDF. Switched on by filling in the company name in the КП
settings; a configured PIM always wins for new offers.
"""

import asyncio
import html
import logging
from datetime import date, datetime
from pathlib import Path
from typing import Any, Optional

from sqlalchemy import select

from db.database import AsyncSessionLocal
from db.retry import retry_on_busy
from modules.kp.models import KpLocalOffer
from modules.kp.pim_client import PimError, PimNotSupported


logger = logging.getLogger(__name__)

FONTS = Path(__file__).parent / "assets"
PUBLIC_PREFIX = "/offer"

CURRENCIES = {"RUB": "₽", "KZT": "₸", "USD": "$", "EUR": "€", "BYN": "Br"}


def money(value: Optional[float]) -> str:
    s = f"{value or 0:,.2f}".replace(",", " ")
    return s[:-3] if s.endswith(".00") else s


def _date(value: Optional[date]) -> str:
    return value.strftime("%d.%m.%Y") if value else ""


def vat_line(offer: KpLocalOffer) -> str:
    """Catalog prices are what the client pays, so VAT is shown as included."""
    issuer = offer.issuer or {}
    if issuer.get("vat_note"):  # the website demo: we don't know the visitor's taxes
        return issuer["vat_note"]
    rate = issuer.get("vat_percent")
    if not rate:
        return "НДС не облагается"
    vat = round(offer.total * rate / (100 + rate), 2)
    return f"В том числе НДС {rate:g}%: {money(vat)} {offer.currency}"


def customer_lines(customer: dict[str, Any]) -> list[str]:
    tax_id = customer.get("inn") or customer.get("bin")
    return [
        v
        for v in (
            customer.get("name"),
            f"ИНН/БИН {tax_id}" if tax_id else "",
            customer.get("contact"),
            customer.get("phone"),
            customer.get("email"),
        )
        if v
    ]


def plain_text(offer: KpLocalOffer) -> str:
    """The offer as a message — for an install with no address on the internet."""
    lines = []
    for i, it in enumerate(offer.items, 1):
        cost = it["price"] * it["count"]
        line = f"{i}. {it['name']} — {it['count']} × {money(it['price'])} = {money(cost)}"
        lines.append(f"{line} {offer.currency}{_delivery(it)}")
    return "\n".join([*lines, f"Итого: {money(offer.total)} {offer.currency}", vat_line(offer)])


def _delivery(item: dict[str, Any]) -> str:
    return f" ({item['delivery']})" if item.get("delivery") else ""


def render_pdf(offer: KpLocalOffer) -> bytes:
    from fpdf import FPDF
    from fpdf.enums import TableBordersLayout

    issuer = offer.issuer or {}
    pdf = FPDF(format="A4")
    pdf.set_title(f"Коммерческое предложение {offer.number}")
    pdf.add_font("DejaVu", "", str(FONTS / "DejaVuSans.ttf"))
    pdf.add_font("DejaVu", "B", str(FONTS / "DejaVuSans-Bold.ttf"))
    pdf.set_margin(15)
    pdf.set_auto_page_break(True, 15)
    pdf.add_page()

    def text(value: str, size: float = 9, bold: bool = False, gap: float = 0) -> None:
        pdf.set_font("DejaVu", "B" if bold else "", size)
        pdf.multi_cell(0, size * 0.55, value, new_x="LMARGIN", new_y="NEXT", align="L")
        pdf.ln(gap)

    text(issuer.get("name") or "", 13, bold=True, gap=1)
    if issuer.get("details"):
        text(issuer["details"], 8.5, gap=4)
    text(f"Коммерческое предложение {offer.number}", 14, bold=True, gap=1)
    text(f"от {_date(offer.created.date())}, действует до {_date(offer.valid_until)}", gap=3)
    if offer.request_number:
        text(f"По заявке {offer.request_number}", gap=2)
    text("Покупатель", bold=True)
    text("\n".join(customer_lines(offer.customer or {})) or "—", gap=4)

    pdf.set_font("DejaVu", "", 8.5)
    with pdf.table(
        col_widths=(7, 72, 27, 14, 30, 30),
        text_align=("CENTER", "LEFT", "LEFT", "RIGHT", "RIGHT", "RIGHT"),
        borders_layout=TableBordersLayout.HORIZONTAL_LINES,
        line_height=5,
        padding=1,
    ) as table:
        table.row(["№", "Наименование", "Срок", "Кол-во", "Цена", "Сумма"])
        for i, it in enumerate(offer.items, 1):
            sku = f"\nарт. {it['sku']}" if it.get("sku") else ""
            table.row(
                [
                    str(i),
                    f"{it['name']}{sku}",
                    it.get("delivery") or "—",
                    str(it["count"]),
                    money(it["price"]),
                    money(it["price"] * it["count"]),
                ]
            )
    pdf.ln(3)
    text(f"Итого: {money(offer.total)} {offer.currency}", 11, bold=True)
    text(vat_line(offer), gap=4)
    if issuer.get("footer"):
        text(issuer["footer"], 8.5)
    return bytes(pdf.output())


_PAGE = """<!doctype html>
<html lang="ru"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow">
<title>{title}</title>
<style>
body{{font:16px/1.5 system-ui,sans-serif;margin:0;background:#f3f4f6;color:#111827}}
main{{max-width:820px;margin:0 auto;padding:24px 16px}}
.card{{background:#fff;border-radius:12px;padding:24px;box-shadow:0 1px 3px #0002}}
h1{{font-size:22px;margin:16px 0 4px}}
.muted{{color:#6b7280;font-size:14px;white-space:pre-line}}
.warn{{background:#fef3c7;border-radius:8px;padding:12px;margin-bottom:16px}}
.scroll{{overflow-x:auto}}
table{{width:100%;border-collapse:collapse;margin:16px 0;font-size:15px}}
th,td{{padding:8px;border-bottom:1px solid #e5e7eb;text-align:left;vertical-align:top}}
.n{{text-align:right;white-space:nowrap}}
.total{{font-size:20px;font-weight:700}}
@media(max-width:600px){{.card{{padding:16px}}table{{font-size:13px}}th,td{{padding:6px 4px}}}}
a.btn{{display:inline-block;margin-top:16px;padding:10px 18px;border-radius:8px;
background:#111827;color:#fff;text-decoration:none}}
</style></head><body><main><div class="card">{body}</div></main></body></html>"""


def render_notice(text: str) -> str:
    return _PAGE.format(title="Коммерческое предложение", body=f"<p>{html.escape(text)}</p>")


def render_page(offer: KpLocalOffer, warning: str = "") -> str:
    e = html.escape
    issuer = offer.issuer or {}
    rows = "".join(
        f"<tr><td>{i}</td><td>{e(it['name'])}"
        + (f'<div class="muted">арт. {e(it["sku"])}</div>' if it.get("sku") else "")
        + (f'<div class="muted">{e(it["delivery"])}</div>' if it.get("delivery") else "")
        + "</td>"
        f'<td class="n">{it["count"]}</td><td class="n">{money(it["price"])}</td>'
        f'<td class="n">{money(it["price"] * it["count"])}</td></tr>'
        for i, it in enumerate(offer.items, 1)
    )
    customer = "\n".join(customer_lines(offer.customer or {}))
    body = (
        (f'<div class="warn">{e(warning)}</div>' if warning else "")
        + f"<strong>{e(issuer.get('name') or '')}</strong>"
        + f'<div class="muted">{e(issuer.get("details") or "")}</div>'
        + f"<h1>Коммерческое предложение {e(offer.number)}</h1>"
        + f'<div class="muted">от {_date(offer.created.date())}, '
        + f"действует до {_date(offer.valid_until)}</div>"
        + f'<p><strong>Покупатель</strong></p><div class="muted">{e(customer)}</div>'
        + '<div class="scroll"><table><thead><tr><th>№</th><th>Наименование</th>'
        + '<th class="n">Кол-во</th><th class="n">Цена</th><th class="n">Сумма</th></tr></thead>'
        + f"<tbody>{rows}</tbody></table></div>"
        + f'<div class="total">Итого: {money(offer.total)} {e(offer.currency)}</div>'
        + f'<div class="muted">{e(vat_line(offer))}</div>'
        + (f'<p class="muted">{e(issuer["footer"])}</p>' if issuer.get("footer") else "")
        + f'<a class="btn" href="{PUBLIC_PREFIX}/{offer.token}/pdf">Скачать PDF</a>'
    )
    return _PAGE.format(title=e(f"Коммерческое предложение {offer.number}"), body=body)


class LocalOffers:
    """The PIM client's interface over ``kp_local_offers``."""

    @staticmethod
    async def _settings() -> dict[str, Any]:
        from modules.kp.service import kp_service

        return await kp_service.get_settings()

    async def _load(self, offer_id: int) -> KpLocalOffer:
        async with AsyncSessionLocal() as session:
            row = await session.get(KpLocalOffer, -offer_id)
        if not row:
            raise PimError("Документ КП не найден", "NOT_FOUND", 404)
        return row

    @staticmethod
    async def public_url(settings: dict[str, Any]) -> str:
        """Where clients reach this install; empty when it has no public address."""
        url = (settings.get("public_url") or "").strip().rstrip("/")
        if url:
            return url
        from modules.core.service import config_service
        from modules.network.settings import CONFIG_KEY, AccessSettings

        access = AccessSettings.from_dict(await config_service.get(CONFIG_KEY, None))
        return f"https://{access.domains[0]}" if access.mode != "off" and access.domains else ""

    async def _offer(self, row: KpLocalOffer) -> dict[str, Any]:
        link = ""
        if row.published_at:
            base = await self.public_url(await self._settings())
            link = f"{base}{PUBLIC_PREFIX}/{row.token}" if base else ""
        return {
            "id": -row.id,
            "number": row.number,
            "status": "sent" if row.published_at else "draft",
            "created_at": row.created.isoformat() + "Z",
            "valid_until": row.valid_until.isoformat() if row.valid_until else None,
            "currency": row.currency,
            "total": row.total,
            "customer": row.customer,
            "items": row.items,
            "link": link or None,
            "link_active": bool(link),
        }

    @retry_on_busy()
    async def create_offer(self, payload: dict) -> dict:
        settings = await self._settings()
        items = [
            {
                "sku": it.get("sku") or "",
                "name": it["name"],
                "price": float(it["price"]),
                "count": int(it["count"]),
                "delivery": it.get("delivery") or "",
            }
            for it in payload["items"]
        ]
        async with AsyncSessionLocal() as session:
            row = KpLocalOffer(
                customer=payload.get("customer") or {},
                items=items,
                issuer={
                    "name": settings["issuer_name"],
                    "details": settings["issuer_details"],
                    "footer": settings["doc_footer"],
                    "vat_percent": settings["doc_vat_percent"],
                },
                total=round(sum(it["price"] * it["count"] for it in items), 2),
                currency=CURRENCIES[settings["doc_currency"]],
                valid_until=date.fromisoformat(payload["date_end"]),
                request_number=payload.get("request_number"),
                created=datetime.utcnow(),
            )
            session.add(row)
            await session.commit()
            await session.refresh(row)
        return await self._offer(row)

    @retry_on_busy()
    async def publish(self, offer_id: int) -> dict:
        async with AsyncSessionLocal() as session:
            row = await session.get(KpLocalOffer, -offer_id)
            if not row:
                raise PimError("Документ КП не найден", "NOT_FOUND", 404)
            row.published_at = row.published_at or datetime.utcnow()
            await session.commit()
            await session.refresh(row)
        return await self._offer(row)

    async def pdf(self, offer_id: int) -> bytes:
        return await self.render(await self._load(offer_id))

    @staticmethod
    async def render(row: KpLocalOffer) -> bytes:
        try:
            return await asyncio.to_thread(render_pdf, row)
        except ImportError as e:
            raise PimError("Не установлена библиотека fpdf2: pip install fpdf2") from e

    async def text(self, offer_id: int) -> str:
        return plain_text(await self._load(offer_id))

    async def send_email(self, offer_id: int, payload: dict) -> dict:
        """A letter with the PDF from one of the secretary's own mailboxes."""
        from modules.channels.email import mailbox
        from modules.channels.email.parser import build_message
        from modules.channels.email.service import email_instance_service

        row = await self._load(offer_id)
        settings = await self._settings()
        instance_id = settings["doc_email_instance_id"]
        inst = (
            await email_instance_service.get_instance(instance_id, include_secrets=True)
            if instance_id
            else None
        )
        if not inst or not inst.get("email_address"):
            raise PimError("Выберите в настройках КП почтовый ящик, с которого отправлять")
        pdf = await self.render(row)
        offer = await self.publish(offer_id)
        link = offer["link"]
        body = (payload.get("body") or "").strip() or "Направляем коммерческое предложение."
        # Without a public address the sentence with the link makes no sense.
        body = body.replace("{link}", link) if link else drop_link(body)
        msg = build_message(
            from_addr=inst["email_address"],
            from_name=inst.get("display_name") or row.issuer.get("name"),
            to_addr=payload["to"],
            subject=f"Коммерческое предложение {row.number}",
            body=f"{body}\n\n{row.issuer.get('name') or ''}".rstrip(),
            attachments=[(f"KP-{row.number}.pdf", "application/pdf", pdf)],
        )
        try:
            await asyncio.to_thread(mailbox.send, inst, msg)
        except mailbox.MailboxError as e:
            raise PimError(str(e)) from e
        return offer

    async def update_offer(self, offer_id: int, payload: dict) -> dict:
        """Never in place: a prolonged offer is a new draft a human approves again."""
        raise PimNotSupported("Документ перевыпускается новым номером", "ROUTE_NOT_FOUND")

    async def set_status(self, offer_id: int, status: str, reason: str = "") -> dict:
        return {}  # the outcome is kept in KpQuote, the page reads it from there

    @retry_on_busy()
    async def delete_offer(self, offer_id: int) -> dict:
        async with AsyncSessionLocal() as session:
            row = await session.get(KpLocalOffer, -offer_id)
            if row:
                await session.delete(row)
                await session.commit()
        return {}

    async def by_token(self, token: str) -> Optional[KpLocalOffer]:
        """A published offer for the client page; drafts do not exist for outsiders."""
        async with AsyncSessionLocal() as session:
            return await session.scalar(
                select(KpLocalOffer).where(
                    KpLocalOffer.token == token, KpLocalOffer.published_at.is_not(None)
                )
            )


def drop_link(text: str, replacement: str = "") -> str:
    """Replace the line that carries ``{link}`` («Открыть КП: {link}»)."""
    lines = [replacement if "{link}" in line else line for line in text.splitlines()]
    return "\n".join(lines).strip()


local_offers = LocalOffers()
