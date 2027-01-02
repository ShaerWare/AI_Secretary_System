"""Who really visits the public site: a counter of our own, without cookies.

Yandex.Metrika starts only after «Принять» in the cookie banner, so it sees about
one visitor a day. Server logs see everybody, but most of that traffic is robots,
many of them real Chrome in a data centre. So every page of the site sends a small
beacon (``site/v2/src/index.html``, the Analytics block) and a visitor counts as a
person only after acting on the page: mouse, touch, wheel or key.

Off while ``SITE_VISITS_SECRET`` is empty. Neither IP nor User-Agent is stored —
see ``SiteVisit``. Our own machines are left out by address (the paired workstation
polls the server every 20 s, and whoever opens the widget is the owner) and by a
mark the widget leaves in the owner's browser. docs/arch/landing.md, «Visits».
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import os
import re
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from typing import TYPE_CHECKING, Any, Optional
from urllib.parse import urlsplit

from sqlalchemy import func, select
from sqlalchemy.dialects.sqlite import insert

from db.database import AsyncSessionLocal
from db.retry import retry_on_busy
from modules.monitoring.models import SiteOwnAddress, SiteVisit


if TYPE_CHECKING:
    from fastapi import Request


logger = logging.getLogger(__name__)

MSK = timezone(timedelta(hours=3))  # as in Metrika and the server's logs
MAX_ROWS_PER_DAY = 20_000  # a flood must not fill the disk
MAX_VIEWS_PER_ADDRESS = 300
SITE_HOST = "ai-sekretar24.ru"

BOT_RE = re.compile(
    r"(?<!cu)bot|crawl|spider|slurp|headless|lighthouse|pagespeed|preview|scan|monitor|python|curl|wget"
    r"|httpx|go-http|java/|okhttp|axios|node|phantom|selenium|playwright|puppeteer|dataprovider"
    r"|lightpanda|yandex(?:metrika|webmaster|images|direct|accessibility|render)|facebookexternal",
    re.I,
)
MOBILE_RE = re.compile(r"mobile|android|iphone|ipad", re.I)
VIEW_ID_RE = re.compile(r"^[a-z0-9]{8,40}$")
PATH_RE = re.compile(r"^/[\w\-./%]*$")


def enabled() -> bool:
    return bool(_secret())


def _secret() -> str:
    return os.getenv("SITE_VISITS_SECRET", "").strip()


def is_bot(user_agent: str) -> bool:
    return not user_agent.startswith("Mozilla/") or bool(BOT_RE.search(user_agent))


def day_of(ts: datetime) -> str:
    """Moscow date of a naive UTC time."""
    return ts.replace(tzinfo=timezone.utc).astimezone(MSK).strftime("%Y-%m-%d")


def _key(*parts: str) -> str:
    return hmac.new(_secret().encode(), "|".join(parts).encode(), hashlib.sha256).hexdigest()[:24]


def address_key(day: str, ip: str) -> str:
    return _key(day, ip)


def visitor_key(day: str, ip: str, user_agent: str) -> str:
    return _key(day, ip, user_agent)


def client_ip(request: Request) -> str:
    """nginx sets X-Real-IP itself; X-Forwarded-For starts with whatever the client sent."""
    return (
        request.headers.get("x-real-ip")
        or request.headers.get("x-forwarded-for", "").split(",")[-1].strip()
        or (request.client.host if request.client else "")
    )


def source_of(utm_source: str, referrer: str) -> str:
    """Where the visitor came from: the ad label, else the referring site's host."""
    if utm_source:
        return utm_source.strip().lower()[:100]
    try:
        host = (urlsplit(referrer).hostname or "").lower()
    except ValueError:
        return ""
    host = host.removeprefix("www.")
    if host == SITE_HOST or host.endswith("." + SITE_HOST):
        return ""
    return host[:100]


class SiteVisitsService:
    def __init__(self) -> None:
        self._own_seen: set[tuple[str, str]] = set()

    @retry_on_busy()
    async def record(self, body: dict[str, Any], ip: str, user_agent: str) -> bool:
        """Store or update one page view. False — refused (malformed or over the limits)."""
        view_id, path = body.get("v"), body.get("p")
        if not isinstance(view_id, str) or not VIEW_ID_RE.match(view_id):
            return False
        if not isinstance(path, str) or not PATH_RE.match(path):
            return False
        seconds = body.get("s")
        seconds = min(max(seconds, 0), 7200) if isinstance(seconds, int) else 0
        acted = bool(body.get("a"))
        now = datetime.utcnow()
        day = day_of(now)
        ip_key, visitor = address_key(day, ip), visitor_key(day, ip, user_agent)

        if body.get("o"):
            await self.mark_own(ip)

        async with AsyncSessionLocal() as session:
            row = await session.get(SiteVisit, view_id)
            if row is not None:
                # A later beacon of the same page; someone else's id is not theirs to change
                if row.ip_key != ip_key and row.day == day:
                    return False
                row.seconds = max(row.seconds, seconds)
                row.acted = row.acted or acted
                await session.commit()
                return True

            count = select(func.count()).select_from(SiteVisit).where(SiteVisit.day == day)
            if (await session.scalar(count) or 0) >= MAX_ROWS_PER_DAY:
                return False
            if (
                await session.scalar(count.where(SiteVisit.ip_key == ip_key)) or 0
            ) >= MAX_VIEWS_PER_ADDRESS:
                return False
            # Two beacons of one page may arrive together: the second one is an update
            stmt = insert(SiteVisit).values(
                view_id=view_id,
                day=day,
                ts=now,
                visitor=visitor,
                ip_key=ip_key,
                path=path[:200],
                source=source_of(str(body.get("u") or ""), str(body.get("r") or "")),
                device="mobile" if MOBILE_RE.search(user_agent) else "desktop",
                seconds=seconds,
                acted=acted,
                bot=bool(body.get("w")) or is_bot(user_agent),
                from_log=False,
            )
            await session.execute(
                stmt.on_conflict_do_update(
                    index_elements=["view_id"],
                    set_={
                        "seconds": func.max(SiteVisit.seconds, stmt.excluded.seconds),
                        "acted": func.max(SiteVisit.acted, stmt.excluded.acted),
                    },
                )
            )
            await session.commit()
            return True

    @retry_on_busy()
    async def mark_own(self, ip: str) -> None:
        """Visits from this address today are ours, including the earlier ones."""
        if not enabled() or not ip:
            return
        day = day_of(datetime.utcnow())
        key = (day, address_key(day, ip))
        if key in self._own_seen:
            return
        async with AsyncSessionLocal() as session:
            await session.execute(
                insert(SiteOwnAddress).values(day=key[0], ip_key=key[1]).on_conflict_do_nothing()
            )
            await session.commit()
        self._own_seen = {k for k in self._own_seen if k[0] == day} | {key}

    async def stats(self, days: int, now: Optional[datetime] = None) -> dict[str, Any]:
        now = now or datetime.utcnow()
        labels = [day_of(now - timedelta(days=i)) for i in range(days - 1, -1, -1)]
        async with AsyncSessionLocal() as session:
            rows = (
                await session.scalars(
                    select(SiteVisit).where(SiteVisit.day >= labels[0]).order_by(SiteVisit.ts)
                )
            ).all()
            own = {
                (o.day, o.ip_key)
                for o in await session.scalars(
                    select(SiteOwnAddress).where(SiteOwnAddress.day >= labels[0])
                )
            }
            first_day = await session.scalar(select(func.min(SiteVisit.day)))

        visits: dict[str, list[SiteVisit]] = defaultdict(list)
        for row in rows:
            visits[row.visitor].append(row)

        daily: dict[str, Counter[str]] = {d: Counter() for d in labels}
        estimated = {r.day for r in rows if r.from_log}
        people: list[list[SiteVisit]] = []
        for views in visits.values():
            day = views[0].day
            if day not in daily:
                continue
            if (day, views[0].ip_key) in own:
                daily[day]["own"] += 1
            elif any(v.bot for v in views):
                daily[day]["bots"] += 1
            elif any(v.acted for v in views):
                daily[day]["people"] += 1
                daily[day]["views"] += len(views)
                people.append(views)
            else:
                daily[day]["silent"] += 1

        sources = Counter(next((v.source for v in p if v.source), "") for p in people)
        pages = Counter(path for p in people for path in {v.path for v in p})
        people.sort(key=lambda p: p[0].ts, reverse=True)
        return {
            "enabled": True,
            "days": [
                {
                    "date": d,
                    "has_data": first_day is not None and d >= first_day,
                    "estimated": d in estimated,
                    **{k: daily[d][k] for k in ("people", "views", "silent", "bots", "own")},
                }
                for d in labels
            ],
            "sources": [{"name": n, "people": c} for n, c in sources.most_common(8)],
            "pages": [{"path": n, "people": c} for n, c in pages.most_common(8)],
            "recent": [
                {
                    "time": p[0].ts.replace(tzinfo=timezone.utc).isoformat(),
                    "source": next((v.source for v in p if v.source), ""),
                    "device": p[0].device,
                    "pages": list(dict.fromkeys(v.path for v in p))[:10],
                    "seconds": None if p[0].from_log else sum(v.seconds for v in p),
                }
                for p in people[:20]
            ],
        }


site_visits_service = SiteVisitsService()
