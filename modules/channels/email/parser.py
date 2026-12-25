"""Pure helpers of the email channel: read an incoming letter, build a reply.

No network and no database here — everything is unit-tested on raw bytes.
"""

import html
import re
from dataclasses import dataclass, field
from datetime import datetime
from email import policy
from email.headerregistry import Address
from email.message import EmailMessage
from email.parser import BytesParser
from email.utils import formataddr, formatdate, getaddresses, make_msgid, parseaddr
from html.parser import HTMLParser
from typing import Optional


# Logos and tracking pixels in signatures: an inline image smaller than this is
# decoration, not a photo the client sent.
MIN_INLINE_IMAGE_BYTES = 4 * 1024
MAX_BODY_CHARS = 20_000

_AUTO_LOCALPARTS = re.compile(
    r"^(no-?reply|do-?not-?reply|mailer-daemon|postmaster|bounces?|notifications?|daemon)([+.\-_].*)?$",
    re.IGNORECASE,
)


@dataclass
class Attachment:
    filename: str
    content_type: str
    data: bytes
    inline: bool = False


@dataclass
class ParsedEmail:
    from_addr: str = ""
    from_name: str = ""
    to_addrs: list[str] = field(default_factory=list)
    cc_addrs: list[str] = field(default_factory=list)
    reply_to: str = ""
    subject: str = ""
    message_id: str = ""
    in_reply_to: str = ""
    references: list[str] = field(default_factory=list)
    date: Optional[datetime] = None
    text: str = ""  # the new part of the letter, quotes cut off
    full_text: str = ""  # whole body as text
    attachments: list[Attachment] = field(default_factory=list)
    auto_reason: str = ""  # non-empty → auto-reply, bounce or mailing list

    @property
    def reply_address(self) -> str:
        return self.reply_to or self.from_addr


# ─── HTML → text ───────────────────────────────────────────────


class _TextExtractor(HTMLParser):
    _BLOCK = {"p", "div", "br", "tr", "li", "h1", "h2", "h3", "h4", "h5", "h6", "blockquote"}
    _SKIP = {"style", "script", "head", "title"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip = 0
        self._quote = 0

    def handle_starttag(self, tag, attrs):
        if tag in self._SKIP:
            self._skip += 1
        elif tag == "blockquote":
            # Quoted previous letters (Gmail, Thunderbird) are not part of the new text.
            self._quote += 1
        if tag in self._BLOCK:
            self.parts.append("\n")
        if tag == "li":
            self.parts.append("• ")

    def handle_endtag(self, tag):
        if tag in self._SKIP and self._skip:
            self._skip -= 1
        elif tag == "blockquote" and self._quote:
            self._quote -= 1
        if tag in self._BLOCK or tag in ("td", "th"):
            self.parts.append(" " if tag in ("td", "th") else "\n")

    def handle_data(self, data):
        if not self._skip and not self._quote:
            self.parts.append(data)


def html_to_text(raw: str) -> str:
    parser = _TextExtractor()
    try:
        parser.feed(raw)
        parser.close()
        text = "".join(parser.parts)
    except Exception:
        text = re.sub(r"<[^>]+>", " ", raw)
    text = html.unescape(text).replace("\xa0", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


# ─── Quoted history ────────────────────────────────────────────

_QUOTE_HEADERS = [
    re.compile(
        r"^-{2,}\s*(original message|исходное сообщение|forwarded message|пересылаемое сообщение)",
        re.I,
    ),
    re.compile(r"^-{5,}\s*$"),
    re.compile(r"^on .{4,200} wrote:\s*$", re.I),
    re.compile(r"^.{4,200}(пишет|написал|написала|написал\(а\))\s*:\s*$", re.I),
    # Gmail ru: «пн, 22 дек. 2026 г. в 10:00, Иван <ivan@mail.ru>:»
    re.compile(r"^.{0,160}<[^<>\s]+@[^<>\s]+>\s*:?\s*$"),
    re.compile(r"^(from|от|отправлено|sent)\s*:\s*.+", re.I),
]


def strip_quoted(text: str) -> str:
    """The new part of a reply: cut at the first quote header or a block of «> » lines."""
    lines = text.splitlines()
    out: list[str] = []
    for i, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith(">"):
            # A quoted block at the end — everything after it is history too.
            if all(not ln.strip() or ln.strip().startswith(">") for ln in lines[i:]):
                break
            continue
        if any(p.match(stripped) for p in _QUOTE_HEADERS):
            # A «From:» line is a header only in an Outlook-style block (after a blank line).
            if stripped.lower().startswith(("from", "от", "отправлено", "sent")) and out:
                if out[-1].strip():
                    out.append(line)
                    continue
            break
        out.append(line)
    result = "\n".join(out).strip()
    return result or text.strip()


# ─── Auto-replies, bounces, mailing lists ───────────────────────


def auto_reason(msg: EmailMessage, from_addr: str) -> str:
    """Why this letter must not get an answer; empty string if it should."""
    auto_submitted = (msg.get("Auto-Submitted") or "").strip().lower()
    if auto_submitted and auto_submitted != "no":
        return f"Auto-Submitted: {auto_submitted}"
    precedence = (msg.get("Precedence") or "").strip().lower()
    if precedence in ("bulk", "junk", "list", "auto_reply"):
        return f"Precedence: {precedence}"
    # (X-Auto-Response-Suppress is not a reason: Outlook sets it on ordinary letters too.)
    for header in ("X-Autoreply", "X-Autorespond"):
        if (msg.get(header) or "").strip():
            return header
    if msg.get("List-Id") or msg.get("List-Unsubscribe"):
        return "рассылка (List-Id)"
    if msg.get_content_type() == "multipart/report":
        return "отчёт о доставке"
    local = from_addr.split("@", 1)[0]
    if not from_addr or _AUTO_LOCALPARTS.match(local):
        return f"служебный адрес {from_addr or '(пусто)'}"
    return ""


# ─── Parse ─────────────────────────────────────────────────────


def _header(msg: EmailMessage, name: str) -> str:
    try:
        value = msg.get(name)
    except Exception:  # malformed header — the policy raises on access
        return ""
    return str(value).strip() if value is not None else ""


def _addresses(msg: EmailMessage, name: str) -> list[str]:
    values = msg.get_all(name, []) or []
    return [addr.lower() for _, addr in getaddresses([str(v) for v in values]) if addr]


def _part_text(part) -> str:
    try:
        content = part.get_content()
    except Exception:
        payload = part.get_payload(decode=True) or b""
        content = payload.decode(part.get_content_charset() or "utf-8", errors="replace")
    return content if isinstance(content, str) else ""


def parse_email(raw: bytes) -> ParsedEmail:
    msg = BytesParser(policy=policy.default).parsebytes(raw)
    result = ParsedEmail()

    from_name, from_addr = parseaddr(_header(msg, "From"))
    result.from_addr = from_addr.strip().lower()
    result.from_name = from_name.strip()
    _, reply_to = parseaddr(_header(msg, "Reply-To"))
    result.reply_to = reply_to.strip().lower() if reply_to else ""
    result.to_addrs = _addresses(msg, "To")
    result.cc_addrs = _addresses(msg, "Cc")
    result.subject = re.sub(r"\s+", " ", _header(msg, "Subject"))[:500]
    result.message_id = _header(msg, "Message-ID")
    result.in_reply_to = _header(msg, "In-Reply-To")
    result.references = _header(msg, "References").split()
    try:
        date = msg["Date"].datetime if msg["Date"] else None
        result.date = date
    except Exception:
        result.date = None
    result.auto_reason = auto_reason(msg, result.from_addr)

    body_parts = set()
    body_text = ""
    plain = msg.get_body(preferencelist=("plain",))
    rich = msg.get_body(preferencelist=("html",))
    if plain is not None:
        body_text = _part_text(plain)
        body_parts.add(id(plain))
    if rich is not None:
        body_parts.add(id(rich))
        if not body_text.strip():
            body_text = html_to_text(_part_text(rich))
    body_text = body_text.replace("\r\n", "\n").strip()
    result.full_text = body_text[:MAX_BODY_CHARS]
    result.text = strip_quoted(body_text)[:MAX_BODY_CHARS]

    for part in msg.walk():
        if part.is_multipart() or id(part) in body_parts:
            continue
        ctype = part.get_content_type()
        disposition = (part.get_content_disposition() or "").lower()
        filename = part.get_filename() or ""
        if ctype in ("message/delivery-status", "message/rfc822", "text/rfc822-headers"):
            continue
        if not filename and disposition != "attachment":
            if part.get_content_maintype() in ("text", "multipart"):
                continue  # an alternative body we didn't pick
        data = part.get_payload(decode=True) or b""
        if not data:
            continue
        inline = disposition != "attachment"
        if inline and part.get_content_maintype() == "image" and len(data) < MIN_INLINE_IMAGE_BYTES:
            continue
        if not filename:
            ext = {"image/jpeg": ".jpg", "image/png": ".png", "image/gif": ".gif"}.get(ctype, "")
            filename = f"attachment-{len(result.attachments) + 1}{ext}"
        result.attachments.append(
            Attachment(filename=_safe_name(filename), content_type=ctype, data=data, inline=inline)
        )
    return result


def _safe_name(name: str) -> str:
    name = name.replace("\\", "/").rsplit("/", 1)[-1].strip()
    name = re.sub(r"[\x00-\x1f]", "", name)
    return name[:200] or "file"


# ─── Reply ─────────────────────────────────────────────────────

_MD_BOLD = re.compile(r"(\*\*|__)(.+?)\1")
_MD_HEADING = re.compile(r"^#{1,6}\s+", re.MULTILINE)
_MD_LINK = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+)\)")


def markdown_to_plain(text: str) -> str:
    """The model writes markdown out of habit; a letter is plain text."""
    text = _MD_LINK.sub(r"\1 (\2)", text)
    text = _MD_BOLD.sub(r"\2", text)
    text = _MD_HEADING.sub("", text)
    text = re.sub(r"^\s*[-*]\s+", "• ", text, flags=re.MULTILINE)
    text = text.replace("`", "")
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def reply_subject(subject: str) -> str:
    subject = (subject or "").strip()
    if not subject:
        return "Re: ваше обращение"
    if re.match(r"^(re|ответ|aw)\s*(\[\d+\])?\s*:", subject, re.I):
        return subject
    return f"Re: {subject}"


def build_message(
    *,
    from_addr: str,
    from_name: str | None,
    to_addr: str,
    subject: str,
    body: str,
    in_reply_to: str | None = None,
    references: list[str] | None = None,
    attachments: list[tuple[str, str, bytes]] | None = None,
) -> EmailMessage:
    """A ready-to-send letter. ``attachments`` = (filename, content_type, data)."""
    msg = EmailMessage(policy=policy.SMTP)
    domain = from_addr.rsplit("@", 1)[-1] if "@" in from_addr else None
    msg["From"] = formataddr((from_name or "", from_addr)) if from_name else from_addr
    msg["To"] = str(Address(addr_spec=to_addr)) if "@" in to_addr else to_addr
    msg["Subject"] = subject
    msg["Date"] = formatdate(localtime=False, usegmt=True)
    msg["Message-ID"] = make_msgid(domain=domain)
    if in_reply_to:
        msg["In-Reply-To"] = in_reply_to
        refs = [r for r in (references or []) if r and r != in_reply_to]
        msg["References"] = " ".join([*refs[-10:], in_reply_to])
    msg.set_content(body)
    for filename, content_type, data in attachments or []:
        maintype, _, subtype = (content_type or "application/octet-stream").partition("/")
        msg.add_attachment(
            data, maintype=maintype, subtype=subtype or "octet-stream", filename=filename
        )
    return msg


def matches_address(address: str, entries: list[str]) -> bool:
    """``entries`` hold full addresses or «@domain» / «domain» items."""
    address = address.lower()
    domain = address.rsplit("@", 1)[-1]
    for entry in entries:
        entry = (entry or "").strip().lower()
        if not entry:
            continue
        if "@" in entry and not entry.startswith("@"):
            if entry == address:
                return True
        elif entry.lstrip("@") == domain:
            return True
    return False
