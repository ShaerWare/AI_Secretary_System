#!/usr/bin/env python3
"""Build the project docs on the site (site/v2/docs/) from the GitHub wiki.

    venv/bin/python scripts/build_docs.py                 # clones the wiki from GitHub
    venv/bin/python scripts/build_docs.py --wiki ../wiki  # or uses a local clone

The wiki (ShaerWare/AI_Secretary_System.wiki) stays the source: this turns every page into a
static, pre-rendered page in the landing's look, so the docs live on ai-sekretar24.ru and not on
GitHub. It writes:

    site/v2/docs/index.html            Home.md + all pages by section (/docs/)
    site/v2/docs/<slug>/index.html     one page per wiki page (/docs/installation/, /docs/kp/ …)
    site/v2/sitemap-docs.xml           the docs URLs, lastmod = last wiki commit of the page

Styles, header, footer, cookie banner, Metrika, goals and the chat widget come from the landing
template (site/v2/src/index.html), so both stay in step: run build_landing.py first when the
template changes, then this. Pages are Russian only (the wiki is Russian).
"""

from __future__ import annotations

import argparse
import html
import json
import re
import shutil
import subprocess
import tempfile
from datetime import date
from pathlib import Path

import markdown
from markdown.extensions.toc import TocExtension


ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site" / "v2"
TEMPLATE = SITE / "src" / "index.html"
OUT = SITE / "docs"
WIKI_GIT = "https://github.com/ShaerWare/AI_Secretary_System.wiki.git"
GITHUB_WIKI = "https://github.com/ShaerWare/AI_Secretary_System/wiki"

# Wiki files that are not pages
SKIP = {"README", "_Sidebar", "_Footer"}
# Hosts that must not be published (old production servers)
SCRUB = {"155.212.231.7": "your-server", "178.208.81.231": "your-server"}

# Admin panel screenshots for the pages (site/v2/img/docs/<file>.webp, served at /img/docs/…).
# Taken from the offline demo (#/demo, mock data only — never production) in the light theme,
# 1440×900: scripts/docs_screenshots.py. They go in right after the page's lead paragraph.
SHOTS_DIR = SITE / "img" / "docs"
SHOTS: dict[str, list[tuple[str, str]]] = {
    "Dashboard": [("dashboard", "Панель управления: сервисы, GPU, запросы")],
    "Monitoring": [("monitoring", "Мониторинг: CPU, RAM, GPU, здоровье сервисов")],
    "Services": [("services", "Управление сервисами: запуск, остановка, логи")],
    "Audit": [("audit", "Журнал аудита с фильтрами и экспортом")],
    "Usage": [("usage", "Использование и лимиты по TTS, STT и LLM")],
    "LLM": [("llm", "Раздел LLM: локальная модель и облачные провайдеры")],
    "Personas": [("personas", "Персоны секретарей в разделе LLM")],
    "Prompts": [("personas", "Персоны — системные промпты и параметры генерации")],
    "Cloud-LLM-Providers": [("llm", "Облачные провайдеры в разделе LLM")],
    "TTS": [("tts", "Выбор голоса и параметры XTTS")],
    "Models": [("models", "Локальные модели и загрузка с HuggingFace")],
    "Finetune": [("finetune", "Дообучение: датасет из проекта и LoRA")],
    "Cloud-AI-Training": [("cloud-ai-training", "Cloud AI: база знаний, коллекции, RSS")],
    "Wiki-RAG": [
        ("cloud-ai-training", "База знаний: индекс и коллекции"),
        ("wiki-rag", "Документы базы знаний"),
    ],
    "Chat": [("chat", "Чат с ассистентом в админ-панели")],
    "Telegram": [("telegram", "Telegram-боты: статус, доступ, настройки")],
    "WhatsApp": [("whatsapp", "WhatsApp-боты: подключение и настройки")],
    "Widget": [
        ("widget", "Виджет для сайта: настройки"),
        ("widget-appearance", "Виджет: внешний вид"),
    ],
    "Mobile-App": [("mobile-app", "Ассистенты мобильного приложения")],
    "GSM": [("gsm", "GSM-телефония: статус модуля, звонки, SMS")],
    "KP": [
        ("kp", "Коммерческие предложения: сроки, позиции, отправка клиенту"),
        ("crm", "Очередь подтверждения ответов клиентам"),
    ],
    "CRM": [
        ("crm", "CRM: режим ответов по каналам и очередь подтверждения"),
        ("crm-clients", "Память о клиентах — карточки клиентов"),
    ],
    "Sales": [("sales", "Продажи: воронка, сегменты, квиз, отзывы")],
    "WooCommerce": [("woocommerce", "Подключение WooCommerce и синхронизация базы знаний")],
    "Kanban": [("kanban", "Канбан-доска задач")],
    "Users": [("users", "Участники рабочего пространства и приглашения")],
    "RBAC": [("users", "Роли участников в разделе «Участники»")],
    "Settings": [("settings", "Настройки: профиль, общие, доступ из интернета, экспорт")],
    "Backup": [("backup", "Экспорт и импорт конфигурации")],
    "Internet-Access": [("internet-access", "Режимы доступа из интернета в настройках")],
    "Registration": [("registration", "Регистрация на странице входа")],
}


# Russian names for the menu, breadcrumbs and <h1> (the wiki titles are mostly "English (Русский)")
# and the <title> tuned to what people search for. Pages missing here keep the wiki title.
PAGES: dict[str, tuple[str, str | None]] = {
    "Agentic-RAG": (
        "Агентный поиск по базе знаний",
        "Agentic RAG: ассистент сам ищет в базе знаний — Секретарь24",
    ),
    "API-Reference": (
        "Справочник API",
        "REST API ИИ-секретаря: справочник с примерами — Секретарь24",
    ),
    "Architecture": ("Архитектура системы", None),
    "Audit": ("Журнал аудита", None),
    "Backup": ("Резервное копирование и перенос настроек", None),
    "Chat": (
        "Чаты с ассистентами",
        "Чат с ИИ-ассистентом: голос, файлы, ветки диалога — Секретарь24",
    ),
    "Chat-Sharing": ("Совместный доступ к чатам", None),
    "Claude-Code": ("Claude Code в админке", None),
    "Cloud-AI-Training": ("Облачный ИИ: датасет и обучение", None),
    "Cloud-LLM-Providers": (
        "Облачные языковые модели",
        "Облачные LLM: OpenRouter, Claude, Gemini, GPT, DeepSeek — Секретарь24",
    ),
    "CRM": ("CRM и amoCRM", "Интеграция ИИ-секретаря с amoCRM — Секретарь24"),
    "Dashboard": ("Главная панель", None),
    "Database": ("База данных", None),
    "Data-Privacy": (
        "Конфиденциальность данных",
        "Конфиденциальность данных при работе с облачными LLM — Секретарь24",
    ),
    "Deployment-Profiles": ("Профили развёртывания", None),
    "FAQ": ("Быстрые ответы (FAQ)", None),
    "Finetune": ("Дообучение моделей (LoRA)", None),
    "GSM": (
        "GSM-телефония",
        "ИИ-секретарь на телефоне: звонки и SMS через GSM-модем — Секретарь24",
    ),
    "Installation": (
        "Установка Секретарь24",
        "Установка ИИ-секретаря на свой сервер: Docker и вручную — Секретарь24",
    ),
    "Kanban": ("Канбан-доска задач", None),
    "KP": (
        "КП — коммерческие предложения из переписки",
        "КП из переписки в WhatsApp по вашему каталогу — Секретарь24",
    ),
    "Landing-Site": ("Лендинг: устройство и сборка", None),
    "LLM": (
        "Языковые модели",
        "Языковые модели для ИИ-секретаря: локальные и облачные — Секретарь24",
    ),
    "Mobile-App": (
        "Мобильное приложение",
        "Мобильное приложение ИИ-секретаря для Android — Секретарь24",
    ),
    "Models": ("Локальные модели", None),
    "Monitoring": ("Мониторинг сервера", None),
    "Payments": (
        "Приём платежей в ботах",
        "Оплата в Telegram-боте: Stars, ЮKassa, ЮMoney — Секретарь24",
    ),
    "Personas": ("Персоны ассистента", None),
    "Prompts": ("Системные промпты", None),
    "RBAC": ("Роли и права доступа", None),
    "Response-Pipeline": ("Как ассистент формирует ответ", None),
    "Sales": (
        "Воронка продаж в Telegram",
        "Воронка продаж в Telegram-боте: квизы и сегменты — Секретарь24",
    ),
    "Services": ("Сервисы системы", None),
    "Settings": ("Настройки", None),
    "Tasks": ("Задачи: канбан и диаграмма Ганта", None),
    "Telegram": (
        "Telegram-боты",
        "Telegram-бот с ИИ для бизнеса: настройка, продажи, КП — Секретарь24",
    ),
    "Troubleshooting": ("Решение проблем", None),
    "TTS": (
        "Синтез речи и голоса",
        "Синтез речи и клонирование голоса (XTTS, Piper) — Секретарь24",
    ),
    "Usage": ("Статистика и лимиты", None),
    "Users": ("Пользователи и приглашения", None),
    "Vector-Search": ("Векторный поиск", None),
    "VLESS-Proxy": ("Прокси VLESS для Gemini", None),
    "WhatsApp": ("WhatsApp-боты", "WhatsApp-бот с ИИ: Cloud API или телефон по QR — Секретарь24"),
    "Widget": ("Чат-виджет для сайта", "Чат-бот с ИИ для сайта: виджет одним тегом — Секретарь24"),
    "Wiki-RAG": (
        "База знаний (RAG)",
        "База знаний для ИИ-ассистента по вашим документам — Секретарь24",
    ),
    "WooCommerce": ("Интеграция с WooCommerce", None),
}
# Hand-written snippets for the pages people land on from search (the rest: the lead paragraph)
DESCS: dict[str, str] = {
    "Installation": "Как установить ИИ-секретаря Секретарь24 на свой сервер: Docker или вручную, требования для облачных и локальных моделей, запуск. Бесплатно, открытый код.",
    "WhatsApp": "WhatsApp-бот с ИИ для бизнеса: подключение через Meta Cloud API или обычный телефон по QR-коду, свои настройки ответов, КП по каталогу с одобрением менеджера.",
    "Telegram": "Telegram-боты с ИИ: несколько ботов на одном сервере со своими настройками, воронка продаж, оплата и КП, которые менеджер отправляет клиенту кнопкой.",
    "Widget": "Чат-виджет с ИИ-ассистентом на любой сайт одним тегом script: свои настройки ответов, голоса и внешнего вида для каждого виджета.",
    "KP": "Клиент просит КП в WhatsApp — ассистент собирает черновик по живому каталогу, менеджер утверждает или правит его в Telegram. Таймеры не дают сделке потеряться.",
    "GSM": "Телефония для ИИ-секретаря через GSM-модуль SIM7600E-H: приём звонков, автоответчик с ИИ и SMS. Подключение модуля и настройка.",
    "LLM": "Языковые модели для ИИ-секретаря: локальные и облачные, персоны и параметры генерации. Как выбрать модель и подключить её в админке.",
    "Cloud-LLM-Providers": "Облачные модели для ИИ-секретаря: OpenRouter с бесплатными моделями, Claude, Gemini, OpenAI, DeepSeek, Kimi. Подключение, модели и автоматический fallback.",
}
# Internal pages that are not for search
NOINDEX = {"Landing-Site"}
# The project's old name in titles and text (the repository keeps AI_Secretary_System)
BRAND = {"AI Secretary System": "Секретарь24", "AI-Secretary System": "Секретарь24"}
EMOJI = re.compile("[\u2600-\u27bf\U0001f300-\U0001faff\ufe0f]")


def esc(s: str) -> str:
    return html.escape(s, quote=True)


def slug_of(name: str) -> str:
    return "" if name == "Home" else name.lower()


def url_of(name: str) -> str:
    s = slug_of(name)
    return f"/docs/{s}/" if s else "/docs/"


def gh_anchor(value: str, separator: str = "-") -> str:
    """Heading id the way GitHub makes it, so wiki links like Page#как-обновить keep working."""
    s = value.strip().lower()
    s = re.sub(r"[^\w\- ]", "", s)
    return s.replace(" ", separator)


def plain(md_text: str) -> str:
    """Markdown → one line of plain text (for descriptions)."""
    t = re.sub(r"`([^`]*)`", r"\1", md_text)
    t = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", t)
    t = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]+)\]\]", r"\1", t)
    t = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", t)
    t = re.sub(r"[*_>#]+", "", t)
    return re.sub(r"\s+", " ", t).strip()


def clip(text: str, limit: int = 160) -> str:
    if len(text) <= limit:
        return text
    cut = text[: limit - 1].rsplit(" ", 1)[0].rstrip(",;:—-– ")
    return cut + "…"


# ---------------------------------------------------------------- wiki → pages


def load_wiki(wiki: Path) -> tuple[dict[str, str], list[tuple[str, list[str]]]]:
    pages = {p.stem: p.read_text(encoding="utf-8") for p in sorted(wiki.glob("*.md"))}
    for k in SKIP:
        pages.pop(k, None)
    # sections from _Sidebar.md: "### Title" then "* [[Page]]"
    sections: list[tuple[str, list[str]]] = []
    for line in (wiki / "_Sidebar.md").read_text(encoding="utf-8").splitlines():
        if line.startswith("### "):
            sections.append((line[4:].strip(), []))
        elif sections:
            m = re.search(r"\[\[([^\]|]+)\]\]", line)
            if m and m.group(1) in pages:
                sections[-1][1].append(m.group(1))
    listed = {n for _, ns in sections for n in ns}
    rest = [n for n in pages if n not in listed]
    if rest:
        sections.append(("Ещё", rest))
    return pages, sections


def last_modified(wiki: Path, name: str) -> str:
    try:
        out = subprocess.run(
            ["git", "-C", str(wiki), "log", "-1", "--format=%cs", "--", f"{name}.md"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        return out or date.today().isoformat()
    except Exception:
        return date.today().isoformat()


def first_published(wiki: Path, name: str) -> str:
    try:
        out = subprocess.run(
            ["git", "-C", str(wiki), "log", "--format=%cs", "--", f"{name}.md"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.split()
        return out[-1] if out else date.today().isoformat()
    except Exception:
        return date.today().isoformat()


def split_title(md_text: str, name: str) -> tuple[str, str]:
    """First "# " heading is the page title; it is taken out of the body."""
    m = re.search(r"^# +(.+?)\s*#*\s*$", md_text, re.M)
    if not m:
        return name.replace("-", " "), md_text
    return plain(m.group(1)), md_text[: m.start()] + md_text[m.end() :]


def description(body: str, title: str) -> str:
    body = EMOJI.sub("", body).replace("Киллерфича.", "")
    for block in re.split(r"\n\s*\n", body):
        b = block.strip()
        if not b or b.startswith(("#", "|", "```", "!", "<", "---", "* ", "- ", "1.")):
            continue
        text = plain(b)
        if len(text) > 40:
            if len(text) < 100:  # too short for a snippet: say whose docs these are
                text = (
                    f"{text.rstrip('.')}. Документация Секретарь24 — ИИ-секретаря с открытым кодом."
                )
            return clip(text)
    return clip(f"{title} — документация Секретарь24, ИИ-секретаря с открытым кодом.")


def rewrite_links(md_text: str, titles: dict[str, str]) -> str:
    names = {n.lower(): n for n in titles}

    def target(page: str, anchor: str = "") -> str | None:
        n = names.get(page.strip().replace(" ", "-").lower())
        if n is None:
            return None
        return url_of(n) + (f"#{gh_anchor(anchor)}" if anchor else "")

    def wikilink(m: re.Match) -> str:
        inner = m.group(1)
        text, _, page = inner.rpartition("|") if "|" in inner else (inner, "", inner)
        page, _, anchor = page.partition("#")
        url = target(page, anchor)
        label = text if "|" in inner else titles.get(names.get(page.lower(), ""), page)
        return f"[{label}]({url})" if url else label

    t = re.sub(r"\[\[([^\]]+)\]\]", wikilink, md_text)

    # [text](Page) / [text](Page#anchor) / [text](https://github.com/…/wiki/Page#anchor)
    def mdlink(m: re.Match) -> str:
        href = m.group(2)
        gh = re.match(re.escape(GITHUB_WIKI) + r"/?([^#)]*)(?:#(.*))?$", href)
        if gh:
            url = target(gh.group(1) or "Home", gh.group(2) or "") if gh.group(1) else "/docs/"
            return f"[{m.group(1)}]({url or href})"
        if re.match(r"^[A-Za-z][\w-]*(#.*)?$", href):
            page, _, anchor = href.partition("#")
            url = target(page, anchor)
            if url:
                return f"[{m.group(1)}]({url})"
        return m.group(0)

    t = re.sub(r"(?<!!)\[([^\]]*)\]\(([^)\s]+)\)", mdlink, t)
    for host, repl in SCRUB.items():
        t = t.replace(host, repl)
    return t


def clean_md(md_text: str) -> str:
    """Fix what the wiki gets away with on GitHub but breaks here: HTML comments
    (screenshot placeholders), lists glued to the line above (no blank line, so Markdown
    reads them as text), sections left empty, and the project's old name."""
    out: list[str] = []
    fence = False
    prev = ""
    md_text = re.sub(r"<!--.*?-->", "", md_text, flags=re.S)
    # screenshots are not in the wiki repo (broken on GitHub too): drop them before empty
    # sections are looked for, so a "## Скриншот" left with nothing goes too
    md_text = re.sub(r"^\s*!\[[^\]]*\]\((?:images/|\./images/)[^)]*\)\s*$", "", md_text, flags=re.M)
    for line in md_text.splitlines():
        if line.lstrip().startswith("```"):
            fence = not fence
        elif not fence:
            for old, new in BRAND.items():
                line = line.replace(old, new)
            is_item = re.match(r"^\s{0,3}(?:[-*+]|\d+\.)\s+\S", line)
            prev_item = re.match(r"^\s*(?:[-*+]|\d+\.)\s+\S", prev)
            if (
                is_item
                and prev.strip()
                and not prev_item
                and not prev.lstrip().startswith(("|", ">", "#"))
            ):
                out.append("")
        out.append(line)
        prev = line
    return drop_empty_sections("\n".join(out))


def drop_empty_sections(text: str) -> str:
    """Remove a heading whose section is empty: only blank lines before the next heading of
    the same or a higher level (or the end of the page)."""
    lines = text.split("\n")
    level = [len(m.group(1)) if (m := re.match(r"^(#{1,6}) \S", ln)) else 0 for ln in lines]
    # headings inside code fences are not headings
    fence = False
    for i, ln in enumerate(lines):
        if ln.lstrip().startswith("```"):
            fence = not fence
            level[i] = 0
        elif fence:
            level[i] = 0
    keep = [True] * len(lines)
    for i, lv in enumerate(level):
        if lv < 2:
            continue
        j = i + 1
        while j < len(lines) and not lines[j].strip():
            j += 1
        if j == len(lines) or 0 < level[j] <= lv:
            keep[i] = False
    return "\n".join(ln for ln, k in zip(lines, keep, strict=True) if k)


def shot_html(file: str, caption: str) -> str:
    src = f"/img/docs/{file}.webp"
    return (
        f'<figure class="shot"><a href="{src}" target="_blank" rel="noopener">'
        f'<img src="{src}" alt="{esc(caption)}" width="1440" height="900" loading="lazy" '
        f'decoding="async"></a><figcaption>{esc(caption)}</figcaption></figure>'
    )


def add_shots(md_text: str, name: str) -> str:
    """Put the page's screenshots after its lead paragraph (or at the top, if it opens
    with a heading)."""
    shots = [(f, c) for f, c in SHOTS.get(name, []) if (SHOTS_DIR / f"{f}.webp").is_file()]
    if not shots:
        return md_text
    figs = "\n\n".join(shot_html(f, c) for f, c in shots)
    blocks = re.split(r"(\n\s*\n)", md_text.lstrip("\n"))
    for i in range(0, len(blocks), 2):
        b = blocks[i].strip()
        if not b:
            continue
        at = i if b.startswith("#") else i + 1
        return "".join(blocks[:at]) + f"\n\n{figs}\n\n" + "".join(blocks[at:])
    return f"{figs}\n\n{md_text}"


def render(md_text: str) -> tuple[str, list[tuple[str, str]]]:
    md = markdown.Markdown(
        extensions=[
            "tables",
            "fenced_code",
            "sane_lists",
            TocExtension(slugify=gh_anchor, toc_depth="2-3"),
        ]
    )
    body = md.convert(md_text)
    toc = [(t["id"], t["name"]) for t in md.toc_tokens if t["level"] == 2]  # type: ignore[attr-defined]
    for t in md.toc_tokens:  # type: ignore[attr-defined]
        if t["level"] == 1:  # a "# " below the title: its children are the page sections
            toc += [(c["id"], c["name"]) for c in t["children"] if c["level"] == 2]
    body = re.sub(r"<table>", '<div class="tw"><table>', body)
    body = body.replace("</table>", "</table></div>")
    # external links open in a new tab
    body = re.sub(
        r'<a href="(https?://(?!ai-sekretar24\.ru)[^"]+)"',
        r'<a href="\1" target="_blank" rel="noopener"',
        body,
    )
    # a stray "# " inside the body would be a second <h1>
    body = re.sub(r"<h1([^>]*)>(.*?)</h1>", r"<h2\1>\2</h2>", body)
    return body, [(i, html.unescape(re.sub("<.*?>", "", n))) for i, n in toc]


# ---------------------------------------------------------------- landing chrome


def chrome() -> dict[str, str]:
    """Pieces of the landing template the docs reuse."""
    src = TEMPLATE.read_text(encoding="utf-8")

    def grab(pattern: str) -> str:
        m = re.search(pattern, src, re.S)
        if not m:
            raise SystemExit(f"{TEMPLATE}: no match for {pattern[:40]}")
        return m.group(0)

    style = grab(r"<style>.*?</style>")
    metrika = grab(r"<!-- Yandex\.Metrika counter.*?<!-- /Yandex\.Metrika counter -->")
    theme_boot = grab(r"<script>try\{var s=localStorage\.getItem\('admin_theme'\).*?</script>")
    nav = grab(r"<nav aria-label=.*?</nav>")
    footer = grab(r"<footer>.*?</footer>")
    cookie = grab(r'<div class="cookie" id="cookie".*?</div>')
    skin_js = grab(r"const SK=\[.*?setSkin\(document\.documentElement\.dataset\.skin\|\|'dark'\);")
    burger_js = grab(r"/\* burger \*/.*?closeNav\(\)\}\);")
    cookie_js = grab(r"/\* cookies: Metrika.*?ckSet\('0'\)\);")
    widget_js = grab(r"if\(location\.protocol!=='file:'\)\{\n const w=.*?\n\}")
    goals_js = grab(r"/\* Цели Метрики.*?(?=const f=document\.getElementById\('leadForm'\))")

    # in-page anchors of the landing become links to it; the language switch stays on the landing
    def absolutize(block: str) -> str:
        block = re.sub(r'href="#', 'href="/#', block)
        return re.sub(r'\sdata-i="[^"]*"', "", block)

    nav = absolutize(nav).replace('href="/#top"', 'href="/"')
    nav = re.sub(r'\s*<div class="seg" aria-label="Язык" id="langs">.*?</div>', "", nav, flags=re.S)
    nav = nav.replace(
        '<a href="/docs/">Документация</a>', '<a href="/docs/" aria-current="page">Документация</a>'
    )
    return {
        "style": style,
        "metrika": metrika,
        "theme_boot": theme_boot,
        "nav": nav,
        "footer": absolutize(footer),
        "cookie": re.sub(r'\sdata-i="[^"]*"', "", cookie),
        "js": "\n".join([skin_js, burger_js, cookie_js, widget_js, goals_js]),
    }


DOCS_CSS = """<style>
.docs{display:grid;grid-template-columns:250px minmax(0,1fr) 220px;gap:40px;padding:36px 20px 72px;max-width:1240px;margin:0 auto}
.side{position:sticky;top:84px;align-self:start;max-height:calc(100vh - 100px);overflow-y:auto;font-size:14px;padding-right:6px}
.side summary{display:none}
.side b{display:block;margin:18px 0 6px;color:var(--ink);font:700 13px Manrope,Manrope-fb,Inter,Inter-fb,sans-serif;text-transform:uppercase;letter-spacing:.04em}
.side b:first-of-type{margin-top:0}
.side a{display:block;padding:5px 10px;border-radius:7px;color:var(--mut);text-decoration:none;line-height:1.35}
.side a:hover{color:var(--ink);background:var(--bg2)}
.side a[aria-current=page]{color:var(--pri2);background:var(--hi);font-weight:600}
.toc{position:sticky;top:84px;align-self:start;font-size:13px;max-height:calc(100vh - 100px);overflow-y:auto}
.toc b{display:block;color:var(--ink);margin-bottom:8px}
.toc a{display:block;padding:4px 0;color:var(--mut);text-decoration:none;line-height:1.35}
.toc a:hover{color:var(--ink)}
.crumbs{font-size:14px;color:var(--mut);margin-bottom:14px}
.crumbs a{color:var(--mut);text-decoration:none}.crumbs a:hover{color:var(--ink)}
.doc h1{font-size:clamp(30px,4vw,42px)}
.doc .upd{color:var(--mut);font-size:14px;margin:10px 0 0}
.prose{margin-top:26px;line-height:1.7;color:var(--soft)}
.prose>*+*{margin-top:16px}
.prose h2{font-size:26px;margin-top:44px;color:var(--ink);scroll-margin-top:80px}
.prose h3{font-size:19px;margin-top:30px;color:var(--ink);scroll-margin-top:80px}
.prose h4{font:700 16px Manrope,Manrope-fb,Inter,Inter-fb,sans-serif;margin-top:22px;color:var(--ink)}
.prose strong{color:var(--ink)}
.prose ul,.prose ol{padding-left:22px}.prose li+li{margin-top:6px}
.prose code{font-size:.88em;background:var(--bg2);border:1px solid var(--line);border-radius:6px;padding:1px 6px;overflow-wrap:anywhere}
.prose pre{background:var(--term);border:1px solid var(--line);border-radius:12px;padding:14px 16px;overflow-x:auto;line-height:1.55}
.prose pre code{background:none;border:0;padding:0;font-size:13.5px;color:#cbd5e1;overflow-wrap:normal}
.prose blockquote{margin:16px 0 0;padding:10px 16px;border-left:3px solid var(--pri);background:var(--bg2);border-radius:0 10px 10px 0}
.prose hr{border:0;border-top:1px solid var(--line);margin:32px 0}
.tw{overflow-x:auto;border:1px solid var(--line);border-radius:12px}
.prose table{border-collapse:collapse;width:100%;font-size:14.5px}
.prose th,.prose td{text-align:left;padding:9px 12px;border-bottom:1px solid var(--line);vertical-align:top}
.prose th{color:var(--ink);background:var(--bg2)}
.prose tr:last-child td{border-bottom:0}
.shot{margin:28px 0 0}.shot+.shot{margin-top:20px}
.shot img{display:block;width:100%;height:auto;border:1px solid var(--line2);border-radius:12px;box-shadow:0 16px 48px rgba(0,0,0,.28)}
.shot figcaption{margin-top:8px;font-size:13.5px;color:var(--mut);text-align:center}
.pn{display:grid;grid-template-columns:1fr 1fr;gap:14px;margin-top:48px}
.pn a{display:block;border:1px solid var(--line);border-radius:12px;padding:14px 16px;text-decoration:none;color:var(--ink)}
.pn a:hover{border-color:var(--pri)}.pn small{display:block;color:var(--mut)}.pn .nx{text-align:right;grid-column:2}
.dcta{margin-top:40px;border:1px solid var(--line);border-radius:16px;padding:24px;background:var(--bg2)}
.dcta h2{font-size:22px}.dcta p{margin-top:8px;color:var(--mut)}.dcta .cta{display:flex;gap:12px;flex-wrap:wrap;margin-top:16px}
.dgrid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px;margin-top:20px}
.dgrid section{border:1px solid var(--line);border-radius:14px;padding:18px;background:var(--card)}
.dgrid h3{font-size:17px}.dgrid a{display:block;margin-top:10px;text-decoration:none}
.dgrid a span{display:block;color:var(--mut);font-size:13.5px;line-height:1.45}
@media(max-width:1200px){.docs{grid-template-columns:230px minmax(0,1fr)}.toc{display:none}}
@media(max-width:860px){.docs{grid-template-columns:minmax(0,1fr);gap:18px;padding-top:20px}
 .side{position:static;max-height:none;border:1px solid var(--line);border-radius:12px;padding:0}
 .side summary{display:flex;justify-content:space-between;align-items:center;padding:12px 16px;cursor:pointer;font-weight:600;color:var(--ink);list-style:none}
 .side summary::-webkit-details-marker{display:none}
 .side summary::after{content:"▾";color:var(--mut);transition:transform .2s}
 .side details[open] summary::after{transform:rotate(180deg)}
 .side details>div{padding:0 10px 14px}.side b{padding-left:10px}.dgrid{grid-template-columns:minmax(0,1fr)}}
</style>"""


def head(
    title: str,
    desc: str,
    url: str,
    ld: list[dict],
    c: dict[str, str],
    *,
    published: str,
    modified: str,
    section: str,
    noindex: bool = False,
) -> str:
    graph = json.dumps(
        {"@context": "https://schema.org", "@graph": ld}, ensure_ascii=False, indent=1
    )
    graph = graph.replace("</", "<\\/")
    return f"""<!DOCTYPE html>
<html lang="ru" data-skin="dark"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<meta name="robots" content="{"noindex, follow" if noindex else "index, follow, max-snippet:-1, max-image-preview:large"}">
<link rel="canonical" href="{url}">
<meta name="theme-color" media="(prefers-color-scheme: dark)" content="#020817">
<meta name="theme-color" media="(prefers-color-scheme: light)" content="#ffffff">
<meta property="og:type" content="article">
<meta property="og:site_name" content="Секретарь24">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="https://ai-sekretar24.ru/og-image.png">
<meta property="og:image:type" content="image/png">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="Секретарь24 — ИИ-секретарь с открытым кодом">
<meta property="og:locale" content="ru_RU">
<meta property="article:published_time" content="{published}">
<meta property="article:modified_time" content="{modified}">
<meta property="article:section" content="{esc(section)}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{esc(title)}">
<meta name="twitter:description" content="{esc(desc)}">
<meta name="twitter:image" content="https://ai-sekretar24.ru/og-image.png">
<script type="application/ld+json">
{graph}
</script>
<link rel="icon" type="image/svg+xml" href="/favicon.svg">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<link rel="preload" href="/fonts/inter.woff2" as="font" type="font/woff2" crossorigin>
<link rel="preload" href="/fonts/manrope.woff2" as="font" type="font/woff2" crossorigin>
{c["theme_boot"]}
{c["metrika"]}
{c["style"]}
{DOCS_CSS}
</head>
<body>
"""


def tail(c: dict[str, str]) -> str:
    return f"""{c["footer"]}

{c["cookie"]}

<script>
{{
{c["js"]}
}}
</script>
</body>
</html>
"""


def sidebar(sections: list[tuple[str, list[str]]], titles: dict[str, str], current: str) -> str:
    out = [
        '<nav class="side" aria-label="Разделы документации"><details><summary>Разделы документации</summary><div>'
    ]
    for sec, names in sections:
        out.append(f"<b>{esc(sec)}</b>")
        for n in names:
            cur = ' aria-current="page"' if n == current else ""
            out.append(f'<a href="{url_of(n)}"{cur}>{esc(titles[n])}</a>')
    out.append(
        "</div></details>"
        # open on wide screens before the first paint; on phones it stays a collapsed menu
        "<script>if(innerWidth>860)document.currentScript.previousElementSibling.open=true</script></nav>"
    )
    return "".join(out)


CTA = """<aside class="dcta">
  <h2>Попробуйте Секретарь24</h2>
  <p>Откройте рабочую админку на тестовых данных без регистрации или закажите установку на ваш сервер за один рабочий день.</p>
  <div class="cta"><a class="btn p" href="/admin/#/demo">Демо админки</a><a class="btn" href="/#lead">Установим за 5 000 ₽</a></div>
</aside>"""


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--wiki", help="local clone of the wiki (default: clone from GitHub)")
    ap.add_argument("--base-url", default="https://ai-sekretar24.ru")
    args = ap.parse_args()
    base = args.base_url.rstrip("/")

    tmp = None
    if args.wiki:
        wiki = Path(args.wiki).resolve()
    else:
        tmp = Path(tempfile.mkdtemp(prefix="wiki-"))
        subprocess.run(["git", "clone", "-q", WIKI_GIT, str(tmp)], check=True)
        wiki = tmp
    try:
        build(wiki, base)
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)


def build(wiki: Path, base: str) -> None:
    pages, sections = load_wiki(wiki)
    c = chrome()
    parsed: dict[str, tuple[str, str]] = {n: split_title(clean_md(t), n) for n, t in pages.items()}
    titles = {n: PAGES[n][0] if n in PAGES else tp[0] for n, tp in parsed.items()}
    section_of = {x: sec for sec, ns in sections for x in ns}
    titles["Home"] = "Обзор"
    order = [n for _, ns in sections for n in ns]
    org = {"@id": f"{base}/#org"}

    if OUT.exists():
        shutil.rmtree(OUT)
    urls: list[tuple[str, str]] = []
    descs: dict[str, str] = {}
    for n in pages:
        descs[n] = DESCS.get(n) or description(parsed[n][1], titles[n])

    for n in pages:
        _, body_md = parsed[n]
        title = titles[n]
        is_home = n == "Home"
        url = base + url_of(n)
        mod = last_modified(wiki, n)
        pub = first_published(wiki, n)
        body, toc = render(add_shots(rewrite_links(body_md, titles), n))
        h1 = "Документация Секретарь24" if is_home else title
        page_title = (
            "Документация Секретарь24 — установка, настройка, каналы и интеграции"
            if is_home
            else (PAGES.get(n, ("", None))[1] or "")
            or (
                f"{title} — документация Секретарь24"
                if len(title) <= 40
                else f"{title} — Секретарь24"
            )
        )
        desc = (
            "Документация ИИ-секретаря Секретарь24 с открытым кодом: установка, языковые модели, "
            "WhatsApp и Telegram, виджет, КП по каталогу, база знаний, телефония и API."
            if is_home
            else descs[n]
        )
        crumbs = [("Секретарь24", base + "/"), ("Документация", base + "/docs/")]
        if not is_home:
            crumbs.append((title, url))
        ld = [
            {
                "@type": "CollectionPage" if is_home else "TechArticle",
                "@id": f"{url}#article",
                "headline": h1,
                "name": page_title,
                "description": desc,
                "inLanguage": "ru",
                "url": url,
                "mainEntityOfPage": url,
                "datePublished": pub,
                "dateModified": mod,
                "image": f"{base}/img/docs/{SHOTS[n][0][0]}.webp"
                if n in SHOTS
                else f"{base}/og-image.png",
                "author": org,
                "publisher": org,
                "isPartOf": {"@id": f"{base}/#website"},
                "about": {"@id": f"{base}/#app"},
            },
            {
                "@type": "BreadcrumbList",
                "itemListElement": [
                    {"@type": "ListItem", "position": i + 1, "name": nm, "item": u}
                    for i, (nm, u) in enumerate(crumbs)
                ],
            },
        ]
        crumb_html = " › ".join(
            f'<a href="{u.removeprefix(base)}">{esc(nm)}</a>' for nm, u in crumbs[:-1]
        ) + (f" › <span>{esc(title)}</span>" if not is_home else "")

        extra = ""
        if is_home:
            cards = []
            for sec, names in sections:
                links = "".join(
                    f'<a href="{url_of(x)}">{esc(titles[x])}<span>{esc(clip(descs[x], 110))}</span></a>'
                    for x in names
                    if x != "Home"
                )
                if links:
                    cards.append(f"<section><h3>{esc(sec)}</h3>{links}</section>")
            extra = f'<h2 id="razdely" style="margin-top:44px">Все разделы</h2><div class="dgrid">{"".join(cards)}</div>'
            toc = [("razdely", "Все разделы")] + toc

        pn = ""
        if n in order:
            i = order.index(n)
            prev_n = order[i - 1] if i > 0 else None
            next_n = order[i + 1] if i + 1 < len(order) else None
            if prev_n:
                pn += f'<a href="{url_of(prev_n)}"><small>← Назад</small>{esc(titles[prev_n])}</a>'
            if next_n:
                pn += f'<a class="nx" href="{url_of(next_n)}"><small>Дальше →</small>{esc(titles[next_n])}</a>'
            pn = f'<nav class="pn" aria-label="Соседние страницы">{pn}</nav>'

        toc_html = ""
        if len(toc) > 1:
            toc_html = (
                '<aside class="toc"><b>На странице</b>'
                + "".join(f'<a href="#{esc(i)}">{esc(t)}</a>' for i, t in toc)
                + "</aside>"
            )

        doc = (
            head(
                page_title,
                desc,
                url,
                ld,
                c,
                published=pub,
                modified=mod,
                section=section_of.get(n, "Документация"),
                noindex=n in NOINDEX,
            )
            + c["nav"]
            + '\n<main class="docs">'
            + sidebar(sections, titles, n)
            + f'<article class="doc"><div class="crumbs">{crumb_html}</div><h1>{esc(h1)}</h1>'
            + f'<p class="upd">Обновлено {mod[8:10]}.{mod[5:7]}.{mod[:4]}</p>'
            + f'<div class="prose">{body}</div>{extra}{pn}{CTA}</article>'
            + toc_html
            + "</main>\n"
            + tail(c)
        )
        out = OUT / slug_of(n) / "index.html" if slug_of(n) else OUT / "index.html"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(doc, encoding="utf-8")
        if n not in NOINDEX:
            urls.append((url, mod))

    urls.sort(key=lambda u: (u[0] != base + "/docs/", u[0]))
    sm = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    ]
    sm += [f"  <url><loc>{u}</loc><lastmod>{m}</lastmod></url>" for u, m in urls]
    sm.append("</urlset>")
    (SITE / "sitemap-docs.xml").write_text("\n".join(sm) + "\n", encoding="utf-8")
    print(f"docs: {len(urls)} pages -> {OUT.relative_to(ROOT)}/, sitemap-docs.xml")


if __name__ == "__main__":
    main()
