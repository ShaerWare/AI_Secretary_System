"""Restore visits of the public site from nginx logs, for the days before the beacon.

    sudo venv/bin/python scripts/import_site_visits.py [--own-net 213.151.0.0/16] [--dry-run]

An estimate: a log does not show whether a person did anything on the page. A
visitor is taken for a person when the browser ran the page's script (asked for
the chat widget), loaded the fonts, is reasonably recent, does not come from a
hosting provider (reverse DNS) and did not work in the admin panel that day.
Needs SITE_VISITS_SECRET in .env. Safe to re-run: known page views are skipped,
and lines after the first beacon are left to the beacon.
"""

import argparse
import gzip
import hashlib
import ipaddress
import re
import socket
import sqlite3
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv  # noqa: E402


load_dotenv(ROOT / ".env")

from modules.monitoring import site_visits as sv  # noqa: E402


LINE = re.compile(r'(\S+) \S+ \S+ \[([^\]]+)\] "(\S+) (\S+) [^"]*" (\d+) \S+ "([^"]*)" "([^"]*)"')
HOSTING = re.compile(
    r"googleusercontent|amazonaws|compute|cloud|azure|hetzner|your-server|ovh|contabo|linode"
    r"|digitalocean|vultr|leaseweb|hosting|server|vps|colo|crawl|scan|datacenter",
    re.I,
)
NOT_SITE = ("/admin", "/v1/", "/widget", "/local/", "/webhooks/", "/health", "/img/", "/fonts/")
ADMIN_REQUESTS = 100  # so many a day = somebody working in the panel, not a site visitor


def old_browser(ua: str) -> bool:
    m = re.search(r"Chrome/(\d+)", ua)
    return bool(m) and int(m.group(1)) < 130 and "YaBrowser" not in ua


def hosted(ip: str) -> bool:
    try:
        return bool(HOSTING.search(socket.gethostbyaddr(ip)[0]))
    except OSError:
        return False


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--logs", default="/var/log/nginx")
    ap.add_argument("--own-net", action="append", default=[])
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    if not sv.enabled():
        sys.exit("SITE_VISITS_SECRET is empty")
    own_nets = [ipaddress.ip_network(n) for n in args.own_net]
    socket.setdefaulttimeout(3)

    conn = sqlite3.connect(ROOT / "data" / "secretary.db", timeout=30)
    first_beacon = conn.execute("SELECT min(ts) FROM site_visits WHERE from_log = 0").fetchone()[0]

    views = defaultdict(list)
    scripts, fonts, admin = set(), defaultdict(set), Counter()
    for file in Path(args.logs).glob("access.log*"):
        opener = gzip.open if file.suffix == ".gz" else open
        with opener(file, "rt", errors="replace") as fh:
            for line in fh:
                m = LINE.match(line)
                if not m:
                    continue
                ip, when, method, url, status, ref, ua = m.groups()
                ts = (
                    datetime.strptime(when, "%d/%b/%Y:%H:%M:%S %z")
                    .astimezone(timezone.utc)
                    .replace(tzinfo=None)
                )
                day = sv.day_of(ts)
                who = (day, ip, ua)
                path, _, query = url.partition("?")
                if path.startswith("/admin/") and status == "200":
                    admin[day, ip] += 1
                if method != "GET" or status not in ("200", "304"):
                    continue
                if path.endswith("/widget.js"):
                    scripts.add(who)
                elif path.startswith("/fonts/"):
                    fonts[who].add(path)
                elif (
                    path.endswith("/")
                    and not path.startswith(NOT_SITE)
                    and sv.PATH_RE.match(path)
                    and "/admin/" not in ref  # the panel's service worker fetches "/"
                    and not (first_beacon and str(ts) >= first_beacon)
                ):
                    utm = re.search(r"(?:^|&)utm_source=([\w.\-]+)", query)
                    views[who].append((ts, path, sv.source_of(utm.group(1) if utm else "", ref)))

    rows, totals = [], defaultdict(Counter)
    for who, seen in views.items():
        day, ip, ua = who
        if who not in scripts or sv.is_bot(ua):
            continue
        if admin[day, ip] >= ADMIN_REQUESTS or any(ipaddress.ip_address(ip) in n for n in own_nets):
            continue
        person = len(fonts[who]) >= 2 and not old_browser(ua) and not hosted(ip)
        totals[day]["people" if person else "silent"] += 1
        for ts, path, source in seen:
            view_id = hashlib.sha256(f"{sv.visitor_key(*who)}{ts}{path}".encode()).hexdigest()[:40]
            rows.append(
                (
                    view_id,
                    day,
                    ts.strftime("%Y-%m-%d %H:%M:%S.%f"),
                    sv.visitor_key(day, ip, ua),
                    sv.address_key(day, ip),
                    path[:200],
                    source,
                    "mobile" if sv.MOBILE_RE.search(ua) else "desktop",
                    0,
                    person,
                    False,
                    True,
                )
            )
    for day in sorted(totals):
        print(day, dict(totals[day]))
    if args.dry_run:
        return
    with conn:
        before = conn.total_changes
        conn.executemany(
            "INSERT OR IGNORE INTO site_visits (view_id, day, ts, visitor, ip_key, path, source,"
            " device, seconds, acted, bot, from_log) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            rows,
        )
        print("added page views:", conn.total_changes - before)


if __name__ == "__main__":
    main()
