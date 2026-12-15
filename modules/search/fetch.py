"""Open a web page by URL and return its readable text (the ``fetch_url`` tool).

Two stages:
1. Plain HTTP GET + HTML → text via lxml.
2. If that yields almost nothing (SPA sites like kwork.ru render the profile in
   JS), render the page in headless Chromium via Playwright — optional import,
   the stage is skipped when Playwright or its browser is missing.

Only public addresses are allowed: every hop (redirects, and every request the
headless browser makes) is checked against private/loopback/link-local ranges,
so the chat cannot be used to read the server's internal services.

Sync API — callers run it in a thread (``asyncio.to_thread``).
"""

from __future__ import annotations

import ipaddress
import logging
import re
import socket
from functools import lru_cache
from urllib.parse import urljoin, urlparse

import httpx


logger = logging.getLogger(__name__)

PLAYWRIGHT_AVAILABLE = False
try:
    from playwright.sync_api import sync_playwright

    PLAYWRIGHT_AVAILABLE = True
except ImportError:
    pass

DEFAULT_MAX_CHARS = 12000
MAX_BYTES = 3 * 1024 * 1024
MAX_REDIRECTS = 5
HTTP_TIMEOUT = 15.0
RENDER_TIMEOUT_MS = 30000
# Below this many characters of extracted text the page is treated as a JS shell
# and rendered in the browser.
RENDER_THRESHOLD = 1500

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
)
HEADERS = {
    "User-Agent": USER_AGENT,
    "Accept": "text/html,application/xhtml+xml,text/plain,application/json;q=0.9,*/*;q=0.5",
    "Accept-Language": "ru-RU,ru;q=0.9,en;q=0.8",
}

_URL_RE = re.compile(r"https?://[^\s<>\"'«»()\[\]{}]+", re.IGNORECASE)
_TRAILING_PUNCT = ".,;:!?…"


class FetchError(Exception):
    """A page could not be opened; the message is safe to show the model."""


def extract_urls(text: str, limit: int = 3) -> list[str]:
    """http(s) links found in a message, in order, without duplicates."""
    urls: list[str] = []
    for match in _URL_RE.finditer(text or ""):
        url = match.group(0).rstrip(_TRAILING_PUNCT)
        if url not in urls:
            urls.append(url)
        if len(urls) >= limit:
            break
    return urls


@lru_cache(maxsize=256)
def _host_is_public(host: str) -> bool:
    """True if every address the host resolves to is a public one."""
    host = host.strip("[]").lower()
    if not host or host == "localhost" or host.endswith(".localhost"):
        return False
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror:
        return False
    for info in infos:
        ip = ipaddress.ip_address(info[4][0].split("%")[0])
        if (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_reserved
            or ip.is_multicast
            or ip.is_unspecified
        ):
            return False
    return True


def _check_url(url: str) -> str:
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise FetchError(f"Неподдерживаемый адрес: {url}")
    if not _host_is_public(parsed.hostname):
        raise FetchError(f"Адрес недоступен (внутренняя сеть или не резолвится): {url}")
    return url


def _http_get(url: str) -> tuple[str, str, str]:
    """GET with manual redirects (each hop checked). Returns (final_url, ctype, text)."""
    current = _check_url(url)
    with httpx.Client(timeout=HTTP_TIMEOUT, headers=HEADERS, follow_redirects=False) as client:
        for _ in range(MAX_REDIRECTS + 1):
            with client.stream("GET", current) as resp:
                if resp.is_redirect:
                    location = resp.headers.get("location", "")
                    current = _check_url(urljoin(current, location))
                    continue
                if resp.status_code >= 400:
                    raise FetchError(f"Сайт ответил HTTP {resp.status_code}: {current}")
                ctype = resp.headers.get("content-type", "").lower()
                chunks: list[bytes] = []
                size = 0
                for chunk in resp.iter_bytes():
                    chunks.append(chunk)
                    size += len(chunk)
                    if size >= MAX_BYTES:
                        break
                raw = b"".join(chunks)
                encoding = resp.charset_encoding or "utf-8"
                try:
                    text = raw.decode(encoding, errors="replace")
                except LookupError:
                    text = raw.decode("utf-8", errors="replace")
                return current, ctype, text
    raise FetchError(f"Слишком много перенаправлений: {url}")


def _clean(text: str) -> str:
    text = text.replace("\r", "")
    text = re.sub(r"[ \t ]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n", text)
    return text.strip()


def _html_to_text(html: str) -> tuple[str, str, str]:
    """(title, meta description, body text) from HTML."""
    import lxml.html

    try:
        doc = lxml.html.fromstring(html)
    except Exception:
        return "", "", _clean(re.sub(r"<[^>]+>", " ", html))
    title = _clean(" ".join(doc.xpath("//title//text()")))[:300]
    desc = ""
    for xp in (
        '//meta[@name="description"]/@content',
        '//meta[@property="og:description"]/@content',
    ):
        found = doc.xpath(xp)
        if found:
            desc = _clean(str(found[0]))
            break
    for el in doc.xpath("//script|//style|//noscript|//svg|//template|//iframe"):
        el.drop_tree()
    for el in doc.xpath("//br|//p|//div|//li|//tr|//h1|//h2|//h3|//h4|//section|//article"):
        el.tail = "\n" + (el.tail or "")
    body = doc.xpath("//body")
    text = (body[0] if body else doc).text_content()
    return title, desc, _clean(text)


def _render(url: str) -> tuple[str, str]:
    """Render in headless Chromium. Returns (title, body text)."""

    def guard(route) -> None:
        req_host = urlparse(route.request.url).hostname or ""
        if route.request.url.startswith(("data:", "blob:")) or _host_is_public(req_host):
            route.continue_()
        else:
            route.abort()

    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            page = browser.new_page(user_agent=USER_AGENT, locale="ru-RU")
            page.route("**/*", guard)
            try:
                page.goto(url, wait_until="networkidle", timeout=RENDER_TIMEOUT_MS)
            except Exception as e:
                # networkidle never comes on pages with long polling — take what loaded
                if "Timeout" not in type(e).__name__ and "Timeout" not in str(e):
                    raise
            return page.title(), _clean(page.inner_text("body"))
        finally:
            browser.close()


def fetch_url(url: str, max_chars: int = DEFAULT_MAX_CHARS) -> str:
    """Readable text of the page at ``url``, or raise ``FetchError``."""
    url = url.strip()
    if not urlparse(url).scheme:
        url = "https://" + url
    try:
        final_url, ctype, raw = _http_get(url)
    except FetchError:
        raise
    except httpx.HTTPError as e:
        raise FetchError(f"Не удалось открыть {url}: {type(e).__name__}") from e

    title, desc = "", ""
    if "html" in ctype or (not ctype and raw.lstrip()[:1] == "<"):
        title, desc, text = _html_to_text(raw)
        if len(text) < RENDER_THRESHOLD and PLAYWRIGHT_AVAILABLE:
            try:
                r_title, r_text = _render(final_url)
                if len(r_text) > len(text):
                    title, text = r_title or title, r_text
                    logger.info(
                        "fetch_url: rendered in browser %s (%d chars)", final_url, len(text)
                    )
            except Exception as e:
                logger.warning("fetch_url: browser render failed for %s: %s", final_url, e)
    elif ctype.startswith("text/") or "json" in ctype or "xml" in ctype:
        text = _clean(raw)
    else:
        raise FetchError(f"Формат {ctype or 'неизвестный'} не поддерживается: {final_url}")

    if not text and not desc:
        raise FetchError(f"На странице нет текста: {final_url}")

    parts = [f"URL: {final_url}"]
    if title:
        parts.append(f"Заголовок: {title}")
    if desc and desc not in text:
        parts.append(f"Описание: {desc}")
    if len(text) > max_chars:
        text = text[:max_chars] + "\n…[текст обрезан]"
    parts.append(text)
    return "\n".join(parts)


def fetch_url_safe(url: str, max_chars: int = DEFAULT_MAX_CHARS) -> tuple[str, bool]:
    """Tool-friendly wrapper: (text, ok). Never raises."""
    try:
        return fetch_url(url, max_chars=max_chars), True
    except FetchError as e:
        logger.info("fetch_url failed: %s", e)
        return str(e), False
    except Exception as e:
        logger.exception("fetch_url crashed for %s", url)
        return f"Не удалось открыть {url}: {type(e).__name__}", False
