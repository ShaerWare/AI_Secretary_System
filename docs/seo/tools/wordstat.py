#!/usr/bin/env python3
"""Collect Yandex Wordstat «top queries» for a list of seed phrases (Playwright + Chromium).

Wordstat needs a Yandex login. `login` opens a visible browser with a profile kept in
./.wordstat/profile (gitignored) — sign in there once (QR code is easiest). `scrape` then runs
headless with that profile and saves the raw JSON of every seed to ./.wordstat/<out>/.

    venv/bin/python docs/seo/tools/wordstat.py login
    venv/bin/python docs/seo/tools/wordstat.py scrape docs/seo/seeds-ru.txt
    venv/bin/python docs/seo/tools/wordstat.py scrape docs/seo/seeds-kz.txt --region 159
    venv/bin/python docs/seo/tools/wordstat.py tsv .wordstat/raw-all > out.tsv

URL parameters are ignored by Wordstat: the script types each phrase into the search field
and, for a region, rewrites `params[filters][region]` in the POST to
/gate/wordstat/top-queries/build/ (225 Russia, 159 Kazakhstan, `all` — every region).
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import sys
import urllib.parse
from pathlib import Path

from playwright.async_api import Page, Request, Response, Route, async_playwright


WORK = Path(".wordstat")
PROFILE = WORK / "profile"
URL = "https://wordstat.yandex.ru/?pageType=top-queries"


async def login() -> None:
    async with async_playwright() as p:
        ctx = await p.chromium.launch_persistent_context(
            str(PROFILE), headless=False, locale="ru-RU"
        )
        page = ctx.pages[0] if ctx.pages else await ctx.new_page()
        await page.goto("https://wordstat.yandex.ru/", wait_until="domcontentloaded")
        for i in range(900):  # up to 30 minutes
            await page.wait_for_timeout(2000)
            if i > 2 and page.url.startswith("https://wordstat.yandex.ru"):
                print("logged in", flush=True)
                break
        else:
            print("timeout: not logged in", flush=True)
        await ctx.close()


async def search(page: Page, got: list[dict], phrase: str) -> bool:
    got.clear()
    field = page.locator("input[type=text], input:not([type])").first
    await field.fill(phrase)
    await field.press("Enter")
    for _ in range(20):
        await page.wait_for_timeout(700)
        if got:
            return True
    return False


async def scrape(seeds_file: Path, region: str, tabs: int = 1) -> None:
    seeds = [s.strip() for s in seeds_file.read_text(encoding="utf-8").splitlines() if s.strip()]
    out = WORK / f"raw-{region}"
    out.mkdir(parents=True, exist_ok=True)
    queue = [s for s in dict.fromkeys(seeds) if not (out / f"{s.replace(' ', '_')}.json").exists()]
    blocked = asyncio.Event()

    async def rewrite(route: Route, request: Request) -> None:
        body = urllib.parse.parse_qsl(request.post_data or "", keep_blank_values=True)
        body = [(k, region if k == "params[filters][region]" else v) for k, v in body]
        await route.continue_(post_data=urllib.parse.urlencode(body))

    async def worker(page: Page) -> None:
        got: list[dict] = []

        async def on_response(response: Response) -> None:
            if "top-queries/build" in response.url:
                try:
                    got.append(await response.json())
                except Exception as e:
                    print("bad response:", e, flush=True)

        if region != "all":
            await page.route("**/top-queries/build/**", rewrite)
        page.on("response", on_response)
        await page.goto(URL, wait_until="domcontentloaded")
        await page.wait_for_timeout(4000)
        while queue and not blocked.is_set():
            phrase = queue.pop(0)
            if not await search(page, got, phrase):
                print("no data:", phrase, page.url, flush=True)
                if "captcha" in page.url or "passport" in page.url:
                    print("blocked or logged out — run `login` again", flush=True)
                    blocked.set()
                continue
            target = out / f"{phrase.replace(' ', '_')}.json"
            target.write_text(json.dumps(got, ensure_ascii=False), encoding="utf-8")
            total = got[0].get("response", {}).get("totalValue")
            print("ok:", phrase, total, flush=True)
            await page.wait_for_timeout(3000)  # be gentle

    async with async_playwright() as p:
        ctx = await p.chromium.launch_persistent_context(
            str(PROFILE), headless=True, locale="ru-RU"
        )
        pages = [await ctx.new_page() for _ in range(max(1, tabs))]
        await asyncio.gather(*(worker(page) for page in pages))
        await ctx.close()


def to_tsv(raw_dir: Path) -> None:
    w = csv.writer(sys.stdout, delimiter="\t")
    w.writerow(["seed", "phrase", "freq"])
    for f in sorted(raw_dir.glob("*.json")):
        seed = f.stem.replace("_", " ")
        rows: dict[str, int] = {}
        for chunk in json.loads(f.read_text(encoding="utf-8")):
            for r in chunk["response"]["table"]["tableData"]["popular"]:
                rows[r["text"]] = int(r["value"])
        for phrase, freq in rows.items():
            w.writerow([seed, phrase, freq])


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("login", help="open a browser to sign in to Yandex")
    sc = sub.add_parser("scrape", help="collect top queries for seed phrases")
    sc.add_argument("seeds", type=Path)
    sc.add_argument("--region", default="all", help="Wordstat region id (159 = Kazakhstan)")
    sc.add_argument("--tabs", type=int, default=1, help="parallel tabs (keep it small: captcha)")
    tv = sub.add_parser("tsv", help="print collected raw JSON as TSV")
    tv.add_argument("raw_dir", type=Path)
    args = ap.parse_args()
    if args.cmd == "login":
        asyncio.run(login())
    elif args.cmd == "scrape":
        asyncio.run(scrape(args.seeds, args.region, args.tabs))
    else:
        to_tsv(args.raw_dir)


if __name__ == "__main__":
    main()
