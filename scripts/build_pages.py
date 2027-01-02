#!/usr/bin/env python3
"""Build the landing's solution pages (SEO landing pages) in ru / en / kk.

Source: site/v2/src/pages/<lang>/<slug>.md — a front-matter comment (name, nav, title,
description) and Markdown. Output: site/v2/<slug>/index.html, site/v2/en/<slug>/index.html,
site/v2/kk/<slug>/index.html and site/v2/sitemap-pages.xml.

Header, footer, styles, analytics and the cookie banner come from the built landing of each
language (same as the docs), so run scripts/build_landing.py first when the template changed:

    venv/bin/python scripts/build_landing.py
    venv/bin/python scripts/build_pages.py

The «## Частые вопросы» / «## Frequently asked questions» / «## Жиі қойылатын сұрақтар»
section (### question + answer paragraphs) becomes FAQPage JSON-LD.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from datetime import date
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parent))

import build_docs as bd


SITE = bd.SITE
SRC = SITE / "src" / "pages"
BASE = "https://ai-sekretar24.ru"

# page order: the related-pages block and the sitemap follow it
PAGES = (
    "private-ai",
    "private-ai-guide",
    "openclaw-alternative",
    "offline-ai",
    "personal-data",
    "ai-lawyers",
    "ai-accounting",
    "ai-medicine",
    "local-llm",
    "cloud-vs-local",
    "ai-kp",
    "ai-sales-manager",
    "whatsapp-bot",
    "ai-kazakh",
    "ai-implementation",
)

UI = {
    "ru": {"faq": "Частые вопросы", "more": "Ещё по теме", "section": "Решения"},
    "en": {"faq": "Frequently asked questions", "more": "Related pages", "section": "Solutions"},
    "kk": {"faq": "Жиі қойылатын сұрақтар", "more": "Тақырып бойынша", "section": "Шешімдер"},
}

PAGES_CSS = """<style>
.pg{grid-template-columns:minmax(0,1fr) 220px;max-width:1100px}
.pg .lead{font-size:18px;color:var(--soft);margin-top:18px;line-height:1.65}
@media(max-width:1200px){.pg{grid-template-columns:minmax(0,1fr)}}
</style>"""


def page_url(slug: str, lang: str) -> str:
    return f"{bd.LANGS[lang]['prefix']}/{slug}/"


def git_date(path: Path, first: bool) -> str:
    args = ["git", "log", "--format=%cs", "--", str(path)]
    if not first:
        args.insert(2, "-1")
    try:
        out = subprocess.run(
            args, cwd=bd.ROOT, capture_output=True, text=True, check=True
        ).stdout.split()
    except (OSError, subprocess.CalledProcessError):
        out = []
    if not out:
        return date.today().isoformat()
    return out[-1] if first else out[0]


def load(lang: str) -> dict[str, tuple[dict[str, str], str, Path]]:
    out = {}
    for slug in PAGES:
        path = SRC / lang / f"{slug}.md"
        if not path.exists():
            continue
        meta, body = bd.read_front(path.read_text(encoding="utf-8"))
        for key in ("name", "title", "description"):
            if not meta.get(key):
                raise SystemExit(f"{path}: front matter has no {key}")
        out[slug] = (meta, body, path)
    return out


def localize_links(body: str, lang: str, have: set[str]) -> str:
    """Links in the sources are Russian paths; point them at the page's language."""
    prefix = bd.LANGS[lang]["prefix"]
    if not prefix:
        return body

    def fix(m: re.Match) -> str:
        path = m.group(1)
        first = path.strip("/").split("/")[0]
        if first in have or (
            first == "docs" and (SITE / prefix.strip("/") / path.strip("/") / "index.html").exists()
        ):
            return f'href="{prefix}{path}"'
        return m.group(0)

    return re.sub(r'href="(/[^"#]*)', fix, body)


def faq_items(md_text: str, heading: str) -> list[tuple[str, str]]:
    m = re.search(rf"^## {re.escape(heading)}\s*$(.*?)(?=^## |\Z)", md_text, re.M | re.S)
    if not m:
        return []
    items = []
    for q, a in re.findall(r"^### (.+?)\s*$(.*?)(?=^### |\Z)", m.group(1), re.M | re.S):
        answer = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", a)  # links -> text
        answer = re.sub(r"[*_`]", "", answer)
        answer = " ".join(answer.split())
        if answer:
            items.append((q.strip(), answer))
    return items


def lang_switch(slug: str, lang: str, have: dict[str, set[str]]) -> str:
    out = []
    for lg in bd.LANG_ORDER:
        url = page_url(slug, lg) if slug in have[lg] else f"{bd.LANGS[lg]['prefix']}/"
        cur = ' aria-current="page"' if lg == lang else ""
        out.append(f'<a href="{url}" hreflang="{lg}" lang="{lg}"{cur}>{bd.LANGS[lg]["label"]}</a>')
    return "".join(out)


def related(slug: str, lang: str, content: dict) -> str:
    links = "".join(
        f'<a href="{page_url(s, lang)}">{bd.esc(content[s][0]["name"])}'
        f"<span>{bd.esc(bd.clip(content[s][0]['description'], 110))}</span></a>"
        for s in PAGES
        if s != slug and s in content
    )
    if not links:
        return ""
    return (
        f'<h2 style="margin-top:44px">{bd.esc(UI[lang]["more"])}</h2>'
        f'<div class="dgrid"><section>{links}</section></div>'
    )


def build(base: str) -> None:
    content = {lang: load(lang) for lang in bd.LANG_ORDER}
    have = {lang: set(content[lang]) for lang in bd.LANG_ORDER}
    urls: list[tuple[str, str, dict[str, str]]] = []
    org = {"@id": f"{base}/#org"}

    for lang in bd.LANG_ORDER:
        L = bd.LANGS[lang]
        c = bd.chrome(lang)
        # chrome() marks the docs link as the current page; here it is not
        c["nav"] = c["nav"].replace(' aria-current="page"', "")
        for slug, (meta, md_text, path) in content[lang].items():
            body, toc = bd.render(md_text)
            body = localize_links(body, lang, have[lang])
            url = base + page_url(slug, lang)
            pub, mod = git_date(path, first=True), git_date(path, first=False)
            name, title, desc = meta["name"], meta["title"], meta["description"]
            crumbs = [(L["brand"], base + L["prefix"] + "/"), (name, url)]
            ld: list[dict] = [
                {
                    "@type": "WebPage",
                    "@id": f"{url}#page",
                    "url": url,
                    "name": title,
                    "headline": name,
                    "description": desc,
                    "inLanguage": lang,
                    "datePublished": pub,
                    "dateModified": mod,
                    "image": f"{base}/{L['og']}",
                    "isPartOf": {"@id": f"{base}/#website"},
                    "about": {"@id": f"{base}/#app"},
                    "publisher": org,
                },
                {
                    "@type": "BreadcrumbList",
                    "itemListElement": [
                        {"@type": "ListItem", "position": i + 1, "name": nm, "item": u}
                        for i, (nm, u) in enumerate(crumbs)
                    ],
                },
            ]
            faq = faq_items(md_text, UI[lang]["faq"])
            if faq:
                ld.append(
                    {
                        "@type": "FAQPage",
                        "@id": f"{url}#faq",
                        "mainEntity": [
                            {
                                "@type": "Question",
                                "name": q,
                                "acceptedAnswer": {"@type": "Answer", "text": a},
                            }
                            for q, a in faq
                        ],
                    }
                )
            alternates = {lg: base + page_url(slug, lg) for lg in bd.LANG_ORDER if slug in have[lg]}
            toc_html = ""
            if len(toc) > 1:
                toc_html = (
                    f'<aside class="toc"><b>{bd.esc(L["on_page"])}</b>'
                    + "".join(f'<a href="#{bd.esc(i)}">{bd.esc(t)}</a>' for i, t in toc)
                    + "</aside>"
                )
            # the first paragraph is the lead
            body = re.sub(r"\A\s*<p>", '<p class="lead">', body, count=1)
            crumb_html = (
                f'<a href="{L["prefix"]}/">{bd.esc(L["brand"])}</a> › '
                f"<span>{bd.esc(UI[lang]['section'])}</span>"
            )
            doc = (
                bd.head(
                    title,
                    desc,
                    url,
                    ld,
                    c,
                    lang=lang,
                    alternates=alternates,
                    base=base,
                    published=pub,
                    modified=mod,
                    section=UI[lang]["section"],
                ).replace("</head>", PAGES_CSS + "\n</head>", 1)
                + c["nav"].replace("{LANGS}", lang_switch(slug, lang, have))
                + f'\n<main class="docs pg" lang="{lang}">'
                + f'<article class="doc"><div class="crumbs">{crumb_html}</div>'
                + f"<h1>{bd.esc(name)}</h1>"
                + f'<div class="prose">{body}</div>{related(slug, lang, content[lang])}'
                + f"{bd.cta(lang)}</article>"
                + toc_html
                + "</main>\n"
                + bd.tail(c)
            )
            out = SITE / page_url(slug, lang).strip("/") / "index.html"
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(doc, encoding="utf-8")
            urls.append((url, mod, alternates))
        print(f"pages [{lang}]: {len(content[lang])}")

    sm = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
        'xmlns:xhtml="http://www.w3.org/1999/xhtml">',
    ]
    for u, m, alts in urls:
        sm.append(f"  <url><loc>{u}</loc><lastmod>{m}</lastmod>")
        if len(alts) > 1:
            for lg, au in alts.items():
                sm.append(f'    <xhtml:link rel="alternate" hreflang="{lg}" href="{au}"/>')
            if "ru" in alts:
                sm.append(
                    f'    <xhtml:link rel="alternate" hreflang="x-default" href="{alts["ru"]}"/>'
                )
        sm.append("  </url>")
    sm.append("</urlset>")
    (SITE / "sitemap-pages.xml").write_text("\n".join(sm) + "\n", encoding="utf-8")
    print(f"sitemap-pages.xml: {len(urls)} URLs")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--base", default=BASE, help="site origin for canonical URLs")
    args = ap.parse_args()
    build(args.base.rstrip("/"))


if __name__ == "__main__":
    main()
