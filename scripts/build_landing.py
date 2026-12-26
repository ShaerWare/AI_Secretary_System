#!/usr/bin/env python3
"""Build the static landing (site/v2) from its single source template.

The source ``site/v2/src/index.html`` holds the page in Russian plus the en/kk
dictionaries, which its own script applies. Search engines should get every
language as separate, fully rendered HTML, so this script pre-renders the
template in headless Chromium for each language and writes:

    site/v2/index.html, site/v2/en/index.html, site/v2/kk/index.html
    site/v2/og-image.png, og-image-en.png, og-image-kk.png   (1200x630 link previews)
    site/v2/apple-touch-icon.png                               (180x180)
    site/v2/sitemap.xml                                        (lastmod = today)

Each page gets its own <title>, description, canonical, hreflang alternates,
Open Graph / Twitter tags and JSON-LD (Organization, WebSite, SoftwareApplication
with the real prices, FAQPage built from the page's own FAQ).

Usage:
    venv/bin/python scripts/build_landing.py [--base-url https://ai-sekretar24.ru]

Needs Playwright with Chromium (``playwright install chromium``). The outputs are
committed, so the server never needs Playwright.
"""

from __future__ import annotations

import argparse
import html
import json
import re
from datetime import date
from pathlib import Path

from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site" / "v2"
SRC = SITE / "src" / "index.html"

GITHUB = "https://github.com/ShaerWare/AI_Secretary_System"
TELEGRAM = "https://t.me/shaerware"
PHONE = "+7-904-546-03-46"

LANGS: dict[str, dict] = {
    "ru": {
        "path": "/",
        "locale": "ru_RU",
        "title": "Локальный приватный ИИ-ассистент для бизнеса на своём сервере — Секретарь24",
        "desc": (
            "Приватная локальная нейросеть для компании: ИИ-ассистент на вашем сервере, работает "
            "даже без "
            "интернета — данные не уходят в облако. WhatsApp, Telegram, сайт, КП. Открытый код."
        ),
        "og_title": "Секретарь24 — ИИ-секретарь, который не выносит данные из компании",
        "og_alt": "Секретарь24: локальный ИИ-секретарь, данные остаются на вашем сервере",
        "img": "og-image.png",
        "app_desc": (
            "Бесплатный ИИ-ассистент с открытым кодом (MIT) на сервере компании, с локальной "
            "моделью или облачной: WhatsApp, Telegram, виджет на сайт, телефония, база знаний, "
            "КП по живому каталогу с одобрением менеджером."
        ),
        "offers": ["Самостоятельная установка", "Установка под ключ", "Кастомизация"],
        "cases": "Кейсы внедрения Секретарь24",
        "og_head": "Локальный ИИ-секретарь: <em>данные остаются у вас</em>",
        "og_chips": [
            "Без облака · без интернета",
            "WhatsApp · Telegram · сайт",
            "Открытый код · MIT",
        ],
    },
    "en": {
        "path": "/en/",
        "locale": "en_US",
        "title": "Private self-hosted AI assistant for business | Sekretar24",
        "desc": (
            "A private AI assistant for your company: runs on your own server, even offline — "
            "data never goes to someone else's cloud. WhatsApp, Telegram, web, quotes. Open source."
        ),
        "og_title": "Sekretar24 — the AI secretary that keeps your data in-house",
        "og_alt": "Sekretar24: a local AI secretary, your data stays on your server",
        "img": "og-image-en.png",
        "app_desc": (
            "Free open-source (MIT) AI assistant on the company's own server, with a local or "
            "cloud model: WhatsApp, Telegram, website widget, telephony, knowledge base, quotes "
            "from a live catalog approved by a manager."
        ),
        "offers": ["Self-install", "Turnkey setup", "Customisation"],
        "cases": "Sekretar24 use cases",
        "og_head": "A local AI secretary: <em>your data stays with you</em>",
        "og_chips": ["No cloud · works offline", "WhatsApp · Telegram · web", "Open source · MIT"],
    },
    "kk": {
        "path": "/kk/",
        "locale": "kk_KZ",
        "title": "Бизнеске арналған жергілікті приватты ЖИ-ассистент өз серверіңізде — Секретарь24",
        "desc": (
            "Компанияға арналған приватты жергілікті нейрожелі: ЖИ-ассистент сіздің серверіңізде, "
            "интернетсіз де жұмыс істейді — деректер бұлтқа кетпейді. WhatsApp, Telegram, КҰ."
        ),
        "og_title": "Секретарь24 — деректерді компаниядан шығармайтын ЖИ-хатшы",
        "og_alt": "Секретарь24: жергілікті ЖИ-хатшы, деректер сіздің серверіңізде",
        "img": "og-image-kk.png",
        "app_desc": (
            "Компания серверіндегі ашық кодты (MIT) тегін ЖИ-ассистент, жергілікті немесе "
            "бұлттық модельмен: WhatsApp, Telegram, сайт виджеті, телефония, білім базасы, "
            "менеджер мақұлдайтын каталог бойынша КҰ."
        ),
        "offers": ["Өзіңіз орнату", "Кілтпен орнату", "Бейімдеу"],
        "cases": "Секретарь24 енгізу кейстері",
        "og_head": "Жергілікті ЖИ-хатшы: <em>деректер сізде қалады</em>",
        "og_chips": ["Бұлтсыз · интернетсіз", "WhatsApp · Telegram · сайт", "Ашық код · MIT"],
    },
}

# Product screenshots shown on the page: site/v2/img/<name>.webp (scripts/landing_screenshots.py)
SCREENSHOTS = ("chat", "kp", "assistants")

GEAR = (
    "M431.8 217.4 484.1 226.3V285.7L431.8 294.6 407.6 353 438.3 396.3 396.3 438.3 353 407.6 "
    "294.6 431.8 285.7 484.1H226.3L217.4 431.8 159 407.6 115.7 438.3 73.7 396.3 104.4 353 80.2 "
    "294.6 27.9 285.7V226.3L80.2 217.4 104.4 159 73.7 115.7 115.7 73.7 159 104.4 217.4 80.2 "
    "226.3 27.9H285.7L294.6 80.2 353 104.4 396.3 73.7 438.3 115.7 407.6 159ZM341 256A85 85 0 1 0 "
    "171 256 85 85 0 1 0 341 256Z"
)


def esc(s: str) -> str:
    return html.escape(s, quote=True)


def json_ld(data: dict) -> str:
    # "</" must not appear inside a <script> block
    return json.dumps(data, ensure_ascii=False, indent=1).replace("</", "<\\/")


def seo_block(lang: str, base: str, faq: list[list[str]], cases: list[list[str]]) -> str:
    c = LANGS[lang]
    url = base + c["path"]
    img = f"{base}/{c['img']}"
    lines = [
        f"<title>{esc(c['title'])}</title>",
        f'<meta name="description" content="{esc(c["desc"])}">',
        '<meta name="robots" content="index, follow, max-snippet:-1, '
        'max-image-preview:large, max-video-preview:-1">',
        f'<link rel="canonical" href="{url}">',
    ]
    for code, cfg in LANGS.items():
        lines.append(f'<link rel="alternate" hreflang="{code}" href="{base}{cfg["path"]}">')
    lines += [
        f'<link rel="alternate" hreflang="x-default" href="{base}/">',
        '<meta name="theme-color" media="(prefers-color-scheme: dark)" content="#020817">',
        '<meta name="theme-color" media="(prefers-color-scheme: light)" content="#ffffff">',
        '<meta property="og:type" content="website">',
        '<meta property="og:site_name" content="Секретарь24">',
        f'<meta property="og:title" content="{esc(c["og_title"])}">',
        f'<meta property="og:description" content="{esc(c["desc"])}">',
        f'<meta property="og:url" content="{url}">',
        f'<meta property="og:image" content="{img}">',
        '<meta property="og:image:type" content="image/png">',
        '<meta property="og:image:width" content="1200">',
        '<meta property="og:image:height" content="630">',
        f'<meta property="og:image:alt" content="{esc(c["og_alt"])}">',
        f'<meta property="og:locale" content="{c["locale"]}">',
    ]
    for code, cfg in LANGS.items():
        if code != lang:
            lines.append(f'<meta property="og:locale:alternate" content="{cfg["locale"]}">')
    lines += [
        '<meta name="twitter:card" content="summary_large_image">',
        f'<meta name="twitter:title" content="{esc(c["og_title"])}">',
        f'<meta name="twitter:description" content="{esc(c["desc"])}">',
        f'<meta name="twitter:image" content="{img}">',
        f'<meta name="twitter:image:alt" content="{esc(c["og_alt"])}">',
    ]

    org = {
        "@type": "Organization",
        "@id": f"{base}/#org",
        "name": "Секретарь24",
        "alternateName": ["Sekretar24", "AI Secretary System"],
        "url": f"{base}/",
        "logo": f"{base}/apple-touch-icon.png",
        "founder": {"@type": "Person", "name": "ShaerWare", "url": TELEGRAM},
        "sameAs": [GITHUB, TELEGRAM, "https://shaerware.ru", "https://kwork.ru/user/deployed"],
        "telephone": PHONE,
        "taxID": "6685218052",
        "identifier": {"@type": "PropertyValue", "propertyID": "ОГРН", "value": "1246600014770"},
        "contactPoint": {
            "@type": "ContactPoint",
            "contactType": "sales",
            "telephone": PHONE,
            "url": TELEGRAM,
            "availableLanguage": ["ru", "en", "kk"],
        },
    }
    site = {
        "@type": "WebSite",
        "@id": f"{base}/#website",
        "url": f"{base}/",
        "name": "Секретарь24",
        "inLanguage": ["ru", "en", "kk"],
        "publisher": {"@id": f"{base}/#org"},
    }
    names = c["offers"]
    app = {
        "@type": "SoftwareApplication",
        "@id": f"{base}/#app",
        "name": "Секретарь24",
        "alternateName": "AI Secretary System",
        "description": c["app_desc"],
        "applicationCategory": "BusinessApplication",
        "applicationSubCategory": "AI assistant",
        "operatingSystem": "Linux (Docker), Android, Web",
        "url": url,
        "image": img,
        "inLanguage": lang,
        "license": "https://opensource.org/licenses/MIT",
        "isAccessibleForFree": True,
        "downloadUrl": GITHUB,
        "installUrl": f"{base}{'' if lang == 'ru' else '/' + lang}/docs/installation/",
        "softwareHelp": f"{base}{'' if lang == 'ru' else '/' + lang}/docs/",
        "publisher": {"@id": f"{base}/#org"},
        "offers": [
            {
                "@type": "Offer",
                "name": names[0],
                "price": "0",
                "priceCurrency": "RUB",
                "url": GITHUB,
            },
            {
                "@type": "Offer",
                "name": names[1],
                "price": "5000",
                "priceCurrency": "RUB",
                "url": TELEGRAM,
            },
            {
                "@type": "Offer",
                "name": names[2],
                "priceCurrency": "RUB",
                "url": TELEGRAM,
                "priceSpecification": {
                    "@type": "PriceSpecification",
                    "minPrice": "50000",
                    "priceCurrency": "RUB",
                },
            },
        ],
    }
    page = {
        "@type": "WebPage",
        "@id": f"{url}#page",
        "url": url,
        "name": c["title"],
        "description": c["desc"],
        "inLanguage": lang,
        "isPartOf": {"@id": f"{base}/#website"},
        "about": {"@id": f"{base}/#app"},
        "primaryImageOfPage": img,
        "image": [f"{base}/img/{n}.webp" for n in SCREENSHOTS],
        "hasPart": {"@id": f"{url}#cases"},
        "dateModified": date.today().isoformat(),
    }
    cases_ld = {
        "@type": "ItemList",
        "@id": f"{url}#cases",
        "name": c["cases"],
        "inLanguage": lang,
        "itemListElement": [
            {"@type": "ListItem", "position": i, "name": t, "description": d}
            for i, (t, d) in enumerate(cases, 1)
        ],
    }
    faq_ld = {
        "@type": "FAQPage",
        "@id": f"{url}#faq",
        "inLanguage": lang,
        "mainEntity": [
            {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}}
            for q, a in faq
        ],
    }
    graph = {"@context": "https://schema.org", "@graph": [org, site, page, app, cases_ld, faq_ld]}
    lines.append(f'<script type="application/ld+json">\n{json_ld(graph)}\n</script>')
    return "\n".join(lines)


OG_TEMPLATE = """<!DOCTYPE html><html><head><meta charset="utf-8">
<link href="https://fonts.googleapis.com/css2?family=Manrope:wght@700;800&family=Inter:wght@500;600&display=swap" rel="stylesheet">
<style>
*{{box-sizing:border-box;margin:0}}
body{{width:1200px;height:630px;background:#020817;color:#f8fafc;font-family:Inter,sans-serif;
 background:radial-gradient(700px 420px at 92% 0%,rgba(59,130,246,.35),transparent 60%),#020817;
 padding:64px 72px;display:flex;flex-direction:column;justify-content:space-between}}
.top{{display:flex;align-items:center;gap:16px;font:800 34px Manrope,sans-serif}}
.top svg{{width:56px;height:56px;fill:#e8a03a}}
h1{{font:800 66px/1.06 Manrope,sans-serif;max-width:1000px;letter-spacing:-.01em}}
h1 em{{font-style:normal;color:#60a5fa}}
.chips{{display:flex;gap:14px}}
.chips span{{font:600 24px Inter,sans-serif;padding:12px 22px;border-radius:99px;
 background:rgba(59,130,246,.16);color:#bfdbfe;border:1px solid rgba(96,165,250,.35)}}
.chips span:first-child{{background:rgba(34,197,94,.16);color:#86efac;border-color:rgba(74,222,128,.35)}}
</style></head><body>
<div class="top"><svg viewBox="0 0 512 512"><path fill-rule="evenodd" d="{gear}"/></svg>Секретарь24</div>
<h1>{head}</h1>
<div class="chips">{chips}</div>
</body></html>"""

ICON_TEMPLATE = """<!DOCTYPE html><html><head><style>*{{margin:0}}
body{{width:180px;height:180px;background:#17120e;display:grid;place-items:center}}
svg{{width:132px;height:132px}}</style></head><body>
<svg viewBox="0 0 512 512"><defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">
<stop offset="0" stop-color="#F0A830"/><stop offset="1" stop-color="#C27010"/></linearGradient></defs>
<path fill="url(#g)" fill-rule="evenodd" d="{gear}"/></svg></body></html>"""


def sitemap(base: str) -> str:
    today = date.today().isoformat()
    alts = (
        "".join(
            f'\n    <xhtml:link rel="alternate" hreflang="{code}" href="{base}{cfg["path"]}"/>'
            for code, cfg in LANGS.items()
        )
        + f'\n    <xhtml:link rel="alternate" hreflang="x-default" href="{base}/"/>'
    )
    urls = "".join(
        f"\n  <url>\n    <loc>{base}{cfg['path']}</loc>\n    <lastmod>{today}</lastmod>{alts}\n  </url>"
        for cfg in LANGS.values()
    )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"\n'
        '        xmlns:xhtml="http://www.w3.org/1999/xhtml">'
        f"{urls}\n</urlset>\n"
    )


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--base-url", default="https://ai-sekretar24.ru")
    base = ap.parse_args().base_url.rstrip("/")

    src_url = SRC.as_uri()
    marker = re.compile(r"<!--seo-->.*?<!--/seo-->", re.S)

    with sync_playwright() as p:
        browser = p.chromium.launch()

        page = browser.new_page()
        # the DOM is all we need from the page: skip fonts and anything remote
        page.route(re.compile(r"^https?://"), lambda r: r.abort())
        for lang, cfg in LANGS.items():
            page.goto(src_url, wait_until="load")
            page.evaluate("l => window.__s24.setLang(l)", lang)
            faq = page.evaluate("l => window.__s24.faq(l)", lang)
            cases = page.evaluate("l => window.__s24.cases(l)", lang)
            # pages are served from the site root: start in the default dark theme
            page.evaluate("document.documentElement.dataset.skin = 'dark'")
            doc = "<!DOCTYPE html>\n" + page.evaluate("document.documentElement.outerHTML")
            doc, n = marker.subn(seo_block(lang, base, faq, cases), doc)
            if n != 1:
                raise SystemExit(f"{SRC}: expected one <!--seo--> block, found {n}")
            out = SITE / cfg["path"].strip("/") / "index.html"
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(doc.rstrip("\n") + "\n", encoding="utf-8")
            print(f"{lang}: {out.relative_to(ROOT)}")

        shot = browser.new_page(viewport={"width": 1200, "height": 630})
        for cfg in LANGS.values():
            chips = "".join(f"<span>{esc(c)}</span>" for c in cfg["og_chips"])
            shot.set_content(
                OG_TEMPLATE.format(gear=GEAR, head=cfg["og_head"], chips=chips),
                wait_until="networkidle",
            )
            shot.screenshot(path=str(SITE / cfg["img"]))
            print(f"og: site/v2/{cfg['img']}")

        icon = browser.new_page(viewport={"width": 180, "height": 180})
        icon.set_content(ICON_TEMPLATE.format(gear=GEAR))
        icon.screenshot(path=str(SITE / "apple-touch-icon.png"))
        browser.close()

    (SITE / "sitemap.xml").write_text(sitemap(base), encoding="utf-8")
    print("sitemap: site/v2/sitemap.xml")


if __name__ == "__main__":
    main()
