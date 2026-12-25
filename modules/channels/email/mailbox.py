"""IMAP and SMTP for one mailbox. Blocking — callers run it via ``asyncio.to_thread``.

Works with any provider that offers IMAP/SMTP with a password: Yandex, Mail.ru,
Gmail and Outlook (with an app password), corporate Exchange/Postfix servers.
"""

import base64
import imaplib
import logging
import re
import smtplib
import socket
import ssl
import time
from dataclasses import dataclass
from email.message import EmailMessage
from typing import Optional


logger = logging.getLogger(__name__)

TIMEOUT = 30
# Taken per poll; the rest waits for the next one, so a flood can't stall the task.
FETCH_LIMIT = 20
MAX_MESSAGE_BYTES = 30 * 1024 * 1024

# Sent folder names when the server doesn't flag it with \Sent (RFC 6154).
# "&BB4EQgQ,BEAEMAQyBDsENQQ9BD0ESwQ1-" is «Отправленные» in IMAP modified UTF-7.
_SENT_FALLBACKS = (
    "Sent",
    "Sent Items",
    "Sent Messages",
    "INBOX.Sent",
    "&BB4EQgQ,BEAEMAQyBDsENQQ9BD0ESwQ1-",
)


class MailboxError(Exception):
    """A user-facing connection or protocol failure."""


@dataclass
class FetchResult:
    messages: list[tuple[int, bytes]]  # (uid, raw letter), ascending
    last_uid: int  # highest UID seen — the next poll starts after it
    uid_validity: Optional[int]
    initialized: bool = False  # first poll: history skipped, nothing returned


def _imap_login(cfg: dict) -> imaplib.IMAP4:
    host = (cfg.get("imap_host") or "").strip()
    if not host:
        raise MailboxError("Не указан IMAP-сервер")
    port = int(cfg.get("imap_port") or (993 if cfg.get("imap_ssl", True) else 143))
    try:
        if cfg.get("imap_ssl", True):
            conn: imaplib.IMAP4 = imaplib.IMAP4_SSL(
                host, port, ssl_context=ssl.create_default_context(), timeout=TIMEOUT
            )
        else:
            conn = imaplib.IMAP4(host, port, timeout=TIMEOUT)
            if "STARTTLS" in conn.capabilities:
                conn.starttls(ssl_context=ssl.create_default_context())
    except (OSError, imaplib.IMAP4.error, ssl.SSLError) as e:
        raise MailboxError(f"IMAP {host}:{port} недоступен: {e}") from e
    user = cfg.get("imap_username") or cfg.get("email_address") or ""
    try:
        conn.login(user, cfg.get("imap_password") or "")
    except imaplib.IMAP4.error as e:
        _close(conn)
        raise MailboxError(f"IMAP: вход не удался ({_decode(e)})") from e
    return conn


def _decode(e: Exception) -> str:
    arg = e.args[0] if e.args else e
    return arg.decode(errors="replace") if isinstance(arg, bytes) else str(arg)


def _close(conn: imaplib.IMAP4) -> None:
    try:
        conn.logout()
    except Exception:
        pass


def encode_folder(name: str) -> str:
    """IMAP modified UTF-7 (RFC 3501 §5.1.3): «Заявки» → «&BBcEMARPBDIEOgQ4-»."""
    out: list[str] = []
    pending: list[str] = []

    def flush() -> None:
        if pending:
            raw = "".join(pending).encode("utf-16-be")
            out.append("&" + base64.b64encode(raw).decode().rstrip("=").replace("/", ",") + "-")
            pending.clear()

    for ch in name:
        if 0x20 <= ord(ch) <= 0x7E:
            flush()
            out.append("&-" if ch == "&" else ch)
        else:
            pending.append(ch)
    flush()
    return "".join(out)


def _quote_folder(name: str) -> str:
    if name.startswith('"'):
        return name
    if not name.isascii():
        name = encode_folder(name)
    return '"' + name.replace('"', '\\"') + '"'


def _select(conn: imaplib.IMAP4, folder: str) -> Optional[int]:
    typ, _ = conn.select(_quote_folder(folder or "INBOX"))
    if typ != "OK":
        raise MailboxError(f"Папка {folder!r} не найдена")
    _, data = conn.response("UIDVALIDITY")
    try:
        return int(data[0]) if data and data[0] else None
    except (TypeError, ValueError):
        return None


def _uids(conn: imaplib.IMAP4, criteria: str) -> list[int]:
    typ, data = conn.uid("SEARCH", None, criteria)
    if typ != "OK" or not data or not data[0]:
        return []
    return sorted(int(x) for x in data[0].split())


def fetch_new(cfg: dict, last_uid: int, uid_validity: Optional[int]) -> FetchResult:
    """Letters that arrived after ``last_uid``.

    On the first poll (or after the folder's UIDVALIDITY changed) the mailbox's
    history is skipped: the assistant answers mail from the moment it was
    switched on, never a backlog of years.
    """
    conn = _imap_login(cfg)
    try:
        validity = _select(conn, cfg.get("imap_folder") or "INBOX")
        if not last_uid or (uid_validity and validity and validity != uid_validity):
            all_uids = _uids(conn, "ALL")
            return FetchResult([], all_uids[-1] if all_uids else 0, validity, initialized=True)

        uids = [u for u in _uids(conn, f"UID {last_uid + 1}:*") if u > last_uid]
        messages: list[tuple[int, bytes]] = []
        highest = last_uid
        for uid in uids[:FETCH_LIMIT]:
            highest = uid
            _, sizes = conn.uid("FETCH", str(uid), "(RFC822.SIZE)")
            size_match = re.search(rb"RFC822\.SIZE (\d+)", sizes[0] if sizes and sizes[0] else b"")
            if size_match and int(size_match.group(1)) > MAX_MESSAGE_BYTES:
                logger.warning("Email uid %s skipped: %s bytes", uid, size_match.group(1))
                messages.append((uid, b""))
                continue
            # RFC822 (not BODY.PEEK) marks the letter read: people sharing the
            # mailbox see the assistant has taken it.
            _, data = conn.uid("FETCH", str(uid), "(RFC822)")
            raw = next(
                (part[1] for part in data or [] if isinstance(part, tuple) and len(part) > 1),
                b"",
            )
            messages.append((uid, raw))
        return FetchResult(messages, highest, validity)
    except imaplib.IMAP4.error as e:
        raise MailboxError(f"IMAP: {_decode(e)}") from e
    except (OSError, socket.timeout) as e:
        raise MailboxError(f"IMAP: соединение прервано ({e})") from e
    finally:
        _close(conn)


def _smtp_creds(cfg: dict) -> tuple[str, str]:
    user = cfg.get("smtp_username") or cfg.get("imap_username") or cfg.get("email_address") or ""
    password = cfg.get("smtp_password") or cfg.get("imap_password") or ""
    return user, password


def _smtp_connect(cfg: dict) -> smtplib.SMTP:
    host = (cfg.get("smtp_host") or "").strip()
    if not host:
        raise MailboxError("Не указан SMTP-сервер")
    security = cfg.get("smtp_security") or "ssl"
    port = int(cfg.get("smtp_port") or (465 if security == "ssl" else 587))
    context = ssl.create_default_context()
    try:
        if security == "ssl":
            conn: smtplib.SMTP = smtplib.SMTP_SSL(host, port, timeout=TIMEOUT, context=context)
        else:
            conn = smtplib.SMTP(host, port, timeout=TIMEOUT)
            conn.ehlo()
            if security == "starttls":
                conn.starttls(context=context)
                conn.ehlo()
        user, password = _smtp_creds(cfg)
        if user and password:
            conn.login(user, password)
        return conn
    except smtplib.SMTPAuthenticationError as e:
        raise MailboxError(f"SMTP: вход не удался ({e.smtp_code} {_decode(e)})") from e
    except (OSError, smtplib.SMTPException, ssl.SSLError) as e:
        raise MailboxError(f"SMTP {host}:{port}: {e}") from e


def send(cfg: dict, msg: EmailMessage) -> None:
    conn = _smtp_connect(cfg)
    try:
        refused = conn.send_message(msg)
        if refused:
            raise MailboxError(f"Сервер отклонил адресатов: {', '.join(refused)}")
    except smtplib.SMTPException as e:
        raise MailboxError(f"SMTP: {e}") from e
    finally:
        try:
            conn.quit()
        except Exception:
            pass


def _sent_folder(conn: imaplib.IMAP4) -> Optional[str]:
    typ, data = conn.list()
    if typ != "OK":
        return None
    names: list[str] = []
    for line in data or []:
        if not isinstance(line, bytes):
            continue
        text = line.decode(errors="replace")
        m = re.match(r'\((?P<flags>[^)]*)\)\s+(?:"[^"]*"|NIL)\s+(?P<name>.+)$', text)
        if not m:
            continue
        name = m.group("name").strip()
        if "\\Sent" in m.group("flags"):
            return name
        names.append(name.strip('"'))
    for candidate in _SENT_FALLBACKS:
        if candidate in names:
            return candidate
    return None


def append_to_sent(cfg: dict, msg: EmailMessage) -> None:
    """Best effort: a copy in Sent so people see the assistant's replies in the mailbox."""
    try:
        conn = _imap_login(cfg)
    except MailboxError as e:
        logger.warning("Email: no copy in Sent: %s", e)
        return
    try:
        folder = _sent_folder(conn)
        if not folder:
            logger.info("Email: Sent folder not found, copy skipped")
            return
        conn.append(
            _quote_folder(folder.strip('"')),
            "(\\Seen)",
            imaplib.Time2Internaldate(time.time()),
            msg.as_bytes(),
        )
    except Exception as e:
        logger.warning("Email: no copy in Sent: %s", e)
    finally:
        _close(conn)


def test_connection(cfg: dict) -> dict:
    """Check both directions; never raises."""
    result: dict = {"imap": {"ok": False}, "smtp": {"ok": False}}
    try:
        conn = _imap_login(cfg)
        try:
            _select(conn, cfg.get("imap_folder") or "INBOX")
            result["imap"] = {
                "ok": True,
                "messages": len(_uids(conn, "ALL")),
                "sent_folder": _sent_folder(conn),
            }
        finally:
            _close(conn)
    except MailboxError as e:
        result["imap"] = {"ok": False, "error": str(e)}
    except Exception as e:
        result["imap"] = {"ok": False, "error": f"IMAP: {e}"}
    try:
        conn = _smtp_connect(cfg)
        try:
            conn.noop()
        finally:
            conn.quit()
        result["smtp"] = {"ok": True}
    except MailboxError as e:
        result["smtp"] = {"ok": False, "error": str(e)}
    except Exception as e:
        result["smtp"] = {"ok": False, "error": f"SMTP: {e}"}
    return result
