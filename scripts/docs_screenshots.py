#!/usr/bin/env python3
"""Take the admin panel screenshots for the site docs (site/v2/img/docs/*.webp).

    venv/bin/python scripts/docs_screenshots.py                    # all, from localhost:8002
    venv/bin/python scripts/docs_screenshots.py kp crm             # only these
    venv/bin/python scripts/docs_screenshots.py --base http://localhost:5173/

Shots come from the offline demo (#/demo = admin/admin, mock data, no backend data), so they
hold no client data — never point this at production with a real login. The demo banner is
removed before each shot. Light theme, 1440×900, WebP. Which page shows which shot is
SHOTS in scripts/build_docs.py; rebuild the docs after retaking.
"""

from __future__ import annotations

import argparse
import asyncio
import io
from pathlib import Path

from PIL import Image
from playwright.async_api import async_playwright


OUT = Path(__file__).resolve().parents[1] / "site" / "v2" / "img" / "docs"

# file, admin route, steps: ("click", text) opens a tab, ("scroll", text) brings a block up
SHOTS: list[tuple[str, str, list[tuple[str, str]]]] = [
    ("dashboard", "dashboard", []),
    ("monitoring", "monitoring", []),
    ("services", "services", []),
    ("audit", "audit", []),
    ("usage", "usage", []),
    ("llm", "llm", []),
    ("personas", "llm", [("scroll", "Персоны секретарей")]),
    ("tts", "tts", []),
    ("models", "models", []),
    ("finetune", "finetune", []),
    ("cloud-ai-training", "finetune", [("click", "Cloud AI")]),
    ("wiki-rag", "wiki", [("click", "Архитектура системы")]),
    ("chat", "chat", []),
    ("telegram", "telegram", []),
    ("whatsapp", "whatsapp", []),
    ("widget", "widget", []),
    ("widget-appearance", "widget", [("click", "Внешний вид")]),
    ("mobile-app", "mobile-app", []),
    ("gsm", "gsm", []),
    ("crm", "crm?tab=outbound", []),
    ("kp", "crm?tab=kp", []),
    ("crm-clients", "crm?tab=clients", []),
    ("sales", "sales", []),
    ("woocommerce", "woocommerce", []),
    ("kanban", "kanban", []),
    ("users", "users", []),
    ("settings", "settings", []),
    ("internet-access", "settings", [("click", "Доступ из Интернета")]),
    ("backup", "settings", [("click", "Export")]),
]

VIEWPORT = {"width": 1440, "height": 900}
HIDE_BANNER = """for (const e of document.querySelectorAll('div')) {
  if ((e.textContent || '').startsWith('Это демо на тестовых данных')
      && e.className.includes('bg-primary')) e.remove()
}"""


def save(png: bytes, name: str) -> None:
    out = OUT / f"{name}.webp"
    Image.open(io.BytesIO(png)).convert("RGB").save(out, "WEBP", quality=82, method=6)
    print(f"  {out.name}  {out.stat().st_size // 1024} KB")


async def run(base: str, only: set[str]) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        ctx = await browser.new_context(viewport=VIEWPORT, locale="ru-RU", color_scheme="light")
        page = await ctx.new_page()
        await page.goto(base + "#/demo", wait_until="networkidle")
        await page.wait_for_timeout(2500)
        for name, route, steps in SHOTS:
            if only and name not in only:
                continue
            # via another page, so a ?tab= query is read on mount
            await page.evaluate("location.hash = '#/about'")
            await page.wait_for_timeout(400)
            await page.evaluate(f"location.hash = '#/{route}'")
            await page.wait_for_timeout(2500)
            for kind, text in steps:
                loc = page.get_by_text(text).first
                try:
                    if kind == "click":
                        await loc.click(timeout=3000)
                    else:
                        await loc.scroll_into_view_if_needed(timeout=3000)
                        await page.evaluate("window.scrollBy(0, -80)")
                except Exception as e:  # keep going, the shot shows what went wrong
                    print(f"  ! {name}: {kind} «{text}»: {e.__class__.__name__}")
                await page.wait_for_timeout(1500)
            await page.evaluate(HIDE_BANNER)
            await page.wait_for_timeout(300)
            save(await page.screenshot(), name)

        if not only or "registration" in only:  # the login page, signed out
            ctx2 = await browser.new_context(viewport=VIEWPORT, locale="ru-RU")
            page2 = await ctx2.new_page()
            await page2.goto(base + "#/login?signup=1", wait_until="networkidle")
            await page2.wait_for_timeout(2000)
            save(await page2.screenshot(), "registration")
        await browser.close()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("names", nargs="*", help="only these shots")
    ap.add_argument("--base", default="http://localhost:8002/admin/", help="admin panel URL")
    args = ap.parse_args()
    asyncio.run(run(args.base, set(args.names)))


if __name__ == "__main__":
    main()
