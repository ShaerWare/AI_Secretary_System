#!/usr/bin/env python3
"""Ask Yandex (and Bing) to (re)index pages of ai-sekretar24.ru.

Two channels:

* IndexNow (default, always) — one HTTP POST to yandex.com/indexnow and api.indexnow.org
  (Bing and others). No login: the key is the public file site/v2/<key>.txt, which the
  search engine downloads to check ownership, so the page and the key must already be
  deployed.
* Yandex Webmaster «Переобход страниц» (when the logged-in Playwright profile
  .wordstat/profile exists, local workstation only) — fills the form on
  /indexing/reindex/. Limit 150 URLs a day (reset at midnight MSK); what does not fit
  goes to .wordstat/reindex_tomorrow.txt and is sent first on the next run.

URLs already sent within the last 7 days are skipped (ledger .wordstat/reindex_sent.tsv),
so a repeated run does not burn the daily quota. --force sends them anyway.

    venv/bin/python docs/seo/tools/reindex.py https://ai-sekretar24.ru/private-ai-guide/
    venv/bin/python docs/seo/tools/reindex.py --git-range <old>..<new>   # pages a merge added
    venv/bin/python docs/seo/tools/reindex.py --git-range <old>..<new> --changed  # + changed
    venv/bin/python docs/seo/tools/reindex.py --file urls.txt --no-webmaster

Exit code: 0 — every channel that ran accepted the URLs (or there was nothing to send),
1 — a channel failed (details printed).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import subprocess
import sys
import urllib.error
import urllib.request
from datetime import date, timedelta
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
SITE = ROOT / "site" / "v2"
HOST = "ai-sekretar24.ru"
BASE = f"https://{HOST}"
STATE = ROOT / ".wordstat"  # gitignored: Yandex login profile and the ledgers
PROFILE = STATE / "profile"
LEDGER = STATE / "reindex_sent.tsv"
TOMORROW = STATE / "reindex_tomorrow.txt"
WEBMASTER = f"https://webmaster.yandex.ru/site/https:{HOST}:443/indexing/reindex/"
WEBMASTER_DAILY = 150
RESEND_AFTER_DAYS = 7
INDEXNOW_ENDPOINTS = ("https://yandex.com/indexnow", "https://api.indexnow.org/indexnow")


def indexnow_key() -> str:
    """The key is the name of the single 32-hex .txt file in the site root."""
    for path in SITE.glob("*.txt"):
        name = path.stem
        if len(name) == 32 and all(c in "0123456789abcdef" for c in name):
            if path.read_text(encoding="utf-8").strip() == name:
                return name
    raise SystemExit("no IndexNow key file site/v2/<32 hex>.txt")


def site_url(path: str) -> str | None:
    """site/v2/<x>/index.html -> https://ai-sekretar24.ru/<x>/ (None for non-pages)."""
    rel = Path(path)
    try:
        rel = rel.relative_to("site/v2")
    except ValueError:
        return None
    if rel.parts[:1] == ("src",) or rel.name != "index.html":
        return None
    folder = "/".join(rel.parts[:-1])
    return f"{BASE}/{folder}/" if folder else f"{BASE}/"


def source_urls(path: str) -> list[str]:
    """A page whose *text* changed: its source under site/v2/src -> the built page URLs."""
    parts = Path(path).parts
    prefix = {"ru": "", "en": "/en", "kk": "/kk"}
    if parts[:3] == ("site", "v2", "src") and len(parts) == 4 and parts[3] == "index.html":
        return [f"{BASE}{p}/" for p in prefix.values()]  # the landing template, all languages
    if parts[:4] == ("site", "v2", "src", "pages") and len(parts) == 6 and path.endswith(".md"):
        return [f"{BASE}{prefix[parts[4]]}/{Path(parts[5]).stem}/"] if parts[4] in prefix else []
    if parts[:4] == ("site", "v2", "src", "docs") and len(parts) == 6 and path.endswith(".md"):
        lang = parts[4]
        if lang in prefix and lang != "ru":
            return [f"{BASE}{prefix[lang]}/docs/{Path(parts[5]).stem.lower()}/"]
    return []


def git_paths(rng: str, flt: str) -> list[str]:
    return subprocess.run(
        ["git", "diff", "--name-only", f"--diff-filter={flt}", rng, "--", "site/v2"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()


def urls_from_git(rng: str, changed: bool) -> list[str]:
    """New pages + pages whose source text changed; --changed: every rebuilt page too
    (a footer edit rebuilds all of them, so that is rarely worth the quota)."""
    urls = [site_url(p) for p in git_paths(rng, "AM" if changed else "A")]
    for p in git_paths(rng, "AM"):
        urls += source_urls(p)
    return list(dict.fromkeys(u for u in urls if u))


def read_ledger() -> dict[str, date]:
    sent: dict[str, date] = {}
    if LEDGER.exists():
        for line in LEDGER.read_text(encoding="utf-8").splitlines():
            day, _, url = line.partition("\t")
            try:
                sent[url] = max(sent.get(url, date.min), date.fromisoformat(day))
            except ValueError:
                continue
    return sent


def write_ledger(urls: list[str]) -> None:
    STATE.mkdir(exist_ok=True)
    with LEDGER.open("a", encoding="utf-8") as f:
        for u in urls:
            f.write(f"{date.today().isoformat()}\t{u}\n")


def submit_indexnow(urls: list[str]) -> bool:
    key = indexnow_key()
    payload = json.dumps(
        {"host": HOST, "key": key, "keyLocation": f"{BASE}/{key}.txt", "urlList": urls}
    ).encode()
    ok = True
    for endpoint in INDEXNOW_ENDPOINTS:
        req = urllib.request.Request(
            endpoint,
            data=payload,
            headers={"Content-Type": "application/json; charset=utf-8"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                print(f"IndexNow {endpoint}: HTTP {resp.status}")
        except urllib.error.HTTPError as e:
            # 200/202 — accepted; 403 — key not found on the site (deploy first);
            # 422 — URLs not on this host; 429 — too many requests
            print(f"IndexNow {endpoint}: HTTP {e.code} {e.read()[:300]!r}")
            ok = False
        except OSError as e:
            print(f"IndexNow {endpoint}: {e}")
            ok = False
    return ok


async def submit_webmaster(urls: list[str]) -> bool:
    from playwright.async_api import async_playwright

    responses: list[str] = []
    async with async_playwright() as p:
        ctx = await p.chromium.launch_persistent_context(
            str(PROFILE), headless=True, locale="ru-RU", viewport={"width": 1440, "height": 1000}
        )
        page = ctx.pages[0] if ctx.pages else await ctx.new_page()

        async def on_resp(r):  # type: ignore[no-untyped-def]
            if "/gate/add-url/add" in r.url:
                try:
                    responses.append(await r.text())
                except Exception:
                    pass

        page.on("response", on_resp)
        await page.goto(WEBMASTER, wait_until="domcontentloaded")
        await page.wait_for_timeout(6000)
        if "passport" in page.url:
            print("Webmaster: the profile is logged out — log in again (see docs/seo/README.md)")
            await ctx.close()
            return False
        await page.locator("textarea").first.fill("\n".join(urls))
        await page.wait_for_timeout(1000)
        await page.get_by_role("button", name="Отправить").first.click()
        await page.wait_for_timeout(15000)
        await ctx.close()
    if not responses:
        print("Webmaster: no answer from the reindex form")
        return False
    for body in responses:
        print("Webmaster:", body[:400])
    return True


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("urls", nargs="*", help="full URLs")
    ap.add_argument("--file", help="file with one URL per line")
    ap.add_argument("--git-range", help="old..new: pages added under site/v2 in this range")
    ap.add_argument("--changed", action="store_true", help="with --git-range: changed too")
    ap.add_argument("--force", action="store_true", help="ignore the 7-day ledger")
    ap.add_argument("--no-webmaster", action="store_true", help="IndexNow only")
    args = ap.parse_args()

    urls = list(args.urls)
    if args.file:
        urls += [x.strip() for x in Path(args.file).read_text(encoding="utf-8").splitlines()]
    if args.git_range:
        urls += urls_from_git(args.git_range, args.changed)
    pending = (
        [x.strip() for x in TOMORROW.read_text(encoding="utf-8").splitlines()]
        if TOMORROW.exists()
        else []
    )
    urls = list(dict.fromkeys(u for u in pending + urls if u.startswith(BASE)))

    if not args.force:
        sent = read_ledger()
        fresh = date.today() - timedelta(days=RESEND_AFTER_DAYS)
        # the Webmaster tail is in the ledger already (IndexNow got it) — never skip it
        skipped = [u for u in urls if u not in pending and sent.get(u, date.min) > fresh]
        urls = [u for u in urls if u not in skipped]
        if skipped:
            print(f"skipped, sent within {RESEND_AFTER_DAYS} days: {len(skipped)}")
    if not urls:
        print("nothing to send")
        return 0
    print(f"sending {len(urls)} URL(s):", *urls, sep="\n  ")

    ok = submit_indexnow(urls)

    if not args.no_webmaster and PROFILE.exists():
        today, rest = urls[:WEBMASTER_DAILY], urls[WEBMASTER_DAILY:]
        ok = asyncio.run(submit_webmaster(today)) and ok
        if rest:
            TOMORROW.write_text("\n".join(rest) + "\n", encoding="utf-8")
            print(f"Webmaster: {len(rest)} URL(s) over the daily limit -> {TOMORROW}")
        elif TOMORROW.exists():
            TOMORROW.unlink()
    elif not args.no_webmaster:
        print("Webmaster: no profile .wordstat/profile on this machine — IndexNow only")

    if ok:
        write_ledger(urls)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
