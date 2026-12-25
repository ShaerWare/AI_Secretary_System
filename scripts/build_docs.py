#!/usr/bin/env python3
"""Build the project docs on the site (site/v2/docs/) from the GitHub wiki.

    venv/bin/python scripts/build_docs.py                 # clones the wiki from GitHub
    venv/bin/python scripts/build_docs.py --wiki ../wiki  # or uses a local clone

The wiki (ShaerWare/AI_Secretary_System.wiki) stays the source: this turns every page into a
static, pre-rendered page in the landing's look, so the docs live on ai-sekretar24.ru and not on
GitHub. It writes:

    site/v2/docs/index.html            Home.md + all pages by section (/docs/)
    site/v2/docs/<slug>/index.html     one page per wiki page (/docs/installation/, /docs/kp/ …)
    site/v2/{en,kk}/docs/…             the same in English and Kazakh
    site/v2/sitemap-docs.xml           the docs URLs with hreflang, lastmod = last wiki commit

The wiki is Russian. The English and Kazakh pages are translations kept in this repository,
site/v2/src/docs/<lang>/<Page>.md, each opening with a front-matter comment:

    <!--
    source: 1a2b3c4d5e6f      sha1 of the Russian wiki page it was translated from
    name: …                   menu / breadcrumbs / <h1>
    title: …                  optional <title> tuned for search
    description: …            meta description
    -->

The build reports translations whose Russian page changed since (`source` differs) and pages
that have no translation (those link to the Russian page); with `--strict` it fails on them
instead of building. After updating a translation run `build_docs.py --stamp Page …` (or
`--stamp all`) to record the new source hash. How to translate: site/v2/src/docs/TRANSLATING.md.

Header, footer and cookie banner come from the built landing of the same language
(site/v2/index.html, en/index.html, kk/index.html); styles, Metrika, goals and the chat widget
from the template (site/v2/src/index.html): run build_landing.py first when the template
changes, then this.
"""

from __future__ import annotations

import argparse
import hashlib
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
TRANSLATIONS = SITE / "src" / "docs"  # <lang>/<Page>.md
WIKI_GIT = "https://github.com/ShaerWare/AI_Secretary_System.wiki.git"
GITHUB_WIKI = "https://github.com/ShaerWare/AI_Secretary_System/wiki"

# Wiki files that are not pages
SKIP = {"README", "_Sidebar", "_Footer"}
# Hosts that must not be published (old production servers)
SCRUB = {
    "155.212.231.7": "your-server",
    "178.208.81.231": "your-server",
    "91.188.238.39": "your-server",
    "89.169.155.130": "your-server",
}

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
    "Email": (
        "Почта",
        "ИИ-ассистент отвечает на письма: вложения, файлы, IMAP — Секретарь24",
    ),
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
    "Email": "ИИ-ассистент отвечает на письма рабочего ящика: читает фото и вложения, отвечает в той же ветке и сам прикладывает прайс или каталог. Яндекс, Mail.ru, Gmail.",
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

# ---------------------------------------------------------------- languages

LANG_ORDER = ("ru", "en", "kk")
# Interface of the docs pages per language. "prefix" is the URL prefix of the language,
# "landing" the built landing page the header/footer are taken from.
LANGS: dict[str, dict[str, str]] = {
    "ru": {
        "prefix": "",
        "label": "RU",
        "locale": "ru_RU",
        "og": "og-image.png",
        "brand": "\u0421\u0435\u043a\u0440\u0435\u0442\u0430\u0440\u044c24",
        "og_alt": "\u0421\u0435\u043a\u0440\u0435\u0442\u0430\u0440\u044c24 \u2014 \u0418\u0418-\u0441\u0435\u043a\u0440\u0435\u0442\u0430\u0440\u044c \u0441 \u043e\u0442\u043a\u0440\u044b\u0442\u044b\u043c \u043a\u043e\u0434\u043e\u043c",
        "docs": "\u0414\u043e\u043a\u0443\u043c\u0435\u043d\u0442\u0430\u0446\u0438\u044f",
        "home": "\u041e\u0431\u0437\u043e\u0440",
        "home_h1": "\u0414\u043e\u043a\u0443\u043c\u0435\u043d\u0442\u0430\u0446\u0438\u044f \u0421\u0435\u043a\u0440\u0435\u0442\u0430\u0440\u044c24",
        "home_title": "\u0414\u043e\u043a\u0443\u043c\u0435\u043d\u0442\u0430\u0446\u0438\u044f \u0421\u0435\u043a\u0440\u0435\u0442\u0430\u0440\u044c24 \u2014 \u0443\u0441\u0442\u0430\u043d\u043e\u0432\u043a\u0430, \u043d\u0430\u0441\u0442\u0440\u043e\u0439\u043a\u0430, \u043a\u0430\u043d\u0430\u043b\u044b \u0438 \u0438\u043d\u0442\u0435\u0433\u0440\u0430\u0446\u0438\u0438",
        "home_desc": "\u0414\u043e\u043a\u0443\u043c\u0435\u043d\u0442\u0430\u0446\u0438\u044f \u0418\u0418-\u0441\u0435\u043a\u0440\u0435\u0442\u0430\u0440\u044f \u0421\u0435\u043a\u0440\u0435\u0442\u0430\u0440\u044c24 \u0441 \u043e\u0442\u043a\u0440\u044b\u0442\u044b\u043c \u043a\u043e\u0434\u043e\u043c: \u0443\u0441\u0442\u0430\u043d\u043e\u0432\u043a\u0430, \u044f\u0437\u044b\u043a\u043e\u0432\u044b\u0435 "
        "\u043c\u043e\u0434\u0435\u043b\u0438, WhatsApp \u0438 Telegram, \u0432\u0438\u0434\u0436\u0435\u0442, \u041a\u041f \u043f\u043e \u043a\u0430\u0442\u0430\u043b\u043e\u0433\u0443, \u0431\u0430\u0437\u0430 \u0437\u043d\u0430\u043d\u0438\u0439, \u0442\u0435\u043b\u0435\u0444\u043e\u043d\u0438\u044f \u0438 API.",
        "title_short": "{t} \u2014 \u0434\u043e\u043a\u0443\u043c\u0435\u043d\u0442\u0430\u0446\u0438\u044f \u0421\u0435\u043a\u0440\u0435\u0442\u0430\u0440\u044c24",
        "title_long": "{t} \u2014 \u0421\u0435\u043a\u0440\u0435\u0442\u0430\u0440\u044c24",
        "desc_tail": "\u0414\u043e\u043a\u0443\u043c\u0435\u043d\u0442\u0430\u0446\u0438\u044f \u0421\u0435\u043a\u0440\u0435\u0442\u0430\u0440\u044c24 \u2014 \u0418\u0418-\u0441\u0435\u043a\u0440\u0435\u0442\u0430\u0440\u044f \u0441 \u043e\u0442\u043a\u0440\u044b\u0442\u044b\u043c \u043a\u043e\u0434\u043e\u043c.",
        "desc_fallback": "{t} \u2014 \u0434\u043e\u043a\u0443\u043c\u0435\u043d\u0442\u0430\u0446\u0438\u044f \u0421\u0435\u043a\u0440\u0435\u0442\u0430\u0440\u044c24, \u0418\u0418-\u0441\u0435\u043a\u0440\u0435\u0442\u0430\u0440\u044f \u0441 \u043e\u0442\u043a\u0440\u044b\u0442\u044b\u043c \u043a\u043e\u0434\u043e\u043c.",
        "updated": "\u041e\u0431\u043d\u043e\u0432\u043b\u0435\u043d\u043e",
        "sections": "\u0420\u0430\u0437\u0434\u0435\u043b\u044b \u0434\u043e\u043a\u0443\u043c\u0435\u043d\u0442\u0430\u0446\u0438\u0438",
        "on_page": "\u041d\u0430 \u0441\u0442\u0440\u0430\u043d\u0438\u0446\u0435",
        "all": "\u0412\u0441\u0435 \u0440\u0430\u0437\u0434\u0435\u043b\u044b",
        "all_id": "razdely",
        "prev": "\u2190 \u041d\u0430\u0437\u0430\u0434",
        "next": "\u0414\u0430\u043b\u044c\u0448\u0435 \u2192",
        "near": "\u0421\u043e\u0441\u0435\u0434\u043d\u0438\u0435 \u0441\u0442\u0440\u0430\u043d\u0438\u0446\u044b",
        "cta_h": "\u041f\u043e\u043f\u0440\u043e\u0431\u0443\u0439\u0442\u0435 \u0421\u0435\u043a\u0440\u0435\u0442\u0430\u0440\u044c24",
        "cta_p": "\u041e\u0442\u043a\u0440\u043e\u0439\u0442\u0435 \u0440\u0430\u0431\u043e\u0447\u0443\u044e \u0430\u0434\u043c\u0438\u043d\u043a\u0443 \u043d\u0430 \u0442\u0435\u0441\u0442\u043e\u0432\u044b\u0445 \u0434\u0430\u043d\u043d\u044b\u0445 \u0431\u0435\u0437 \u0440\u0435\u0433\u0438\u0441\u0442\u0440\u0430\u0446\u0438\u0438 \u0438\u043b\u0438 \u0437\u0430\u043a\u0430\u0436\u0438\u0442\u0435 "
        "\u0443\u0441\u0442\u0430\u043d\u043e\u0432\u043a\u0443 \u043d\u0430 \u0432\u0430\u0448 \u0441\u0435\u0440\u0432\u0435\u0440 \u0437\u0430 \u043e\u0434\u0438\u043d \u0440\u0430\u0431\u043e\u0447\u0438\u0439 \u0434\u0435\u043d\u044c.",
        "cta_demo": "\u0414\u0435\u043c\u043e \u0430\u0434\u043c\u0438\u043d\u043a\u0438",
        "cta_lead": "\u0423\u0441\u0442\u0430\u043d\u043e\u0432\u0438\u043c \u0437\u0430 5 000 \u20bd",
        "ru_only": "\u043d\u0430 \u0440\u0443\u0441\u0441\u043a\u043e\u043c",
    },
    "en": {
        "prefix": "/en",
        "label": "EN",
        "locale": "en_US",
        "og": "og-image-en.png",
        "brand": "Sekretar24",
        "og_alt": "Sekretar24 \u2014 open-source AI secretary",
        "docs": "Docs",
        "home": "Overview",
        "home_h1": "Sekretar24 documentation",
        "home_title": "Sekretar24 docs \u2014 installation, setup, channels and integrations",
        "home_desc": "Docs for Sekretar24, the open-source AI secretary: installation, language "
        "models, WhatsApp and Telegram, website widget, quotes from your catalog, knowledge base, "
        "telephony and API.",
        "title_short": "{t} \u2014 Sekretar24 docs",
        "title_long": "{t} \u2014 Sekretar24",
        "desc_tail": "Sekretar24 docs \u2014 the open-source AI secretary.",
        "desc_fallback": "{t} \u2014 docs for Sekretar24, the open-source AI secretary.",
        "updated": "Updated",
        "sections": "Docs sections",
        "on_page": "On this page",
        "all": "All sections",
        "all_id": "all-sections",
        "prev": "\u2190 Previous",
        "next": "Next \u2192",
        "near": "Adjacent pages",
        "cta_h": "Try Sekretar24",
        "cta_p": "Open a working admin panel with sample data, no sign-up needed, or order "
        "installation on your server within one working day.",
        "cta_demo": "Admin demo",
        "cta_lead": "Setup for 5,000 \u20bd",
        "ru_only": "in Russian",
    },
    "kk": {
        "prefix": "/kk",
        "label": "KZ",
        "locale": "kk_KZ",
        "og": "og-image-kk.png",
        "brand": "\u0421\u0435\u043a\u0440\u0435\u0442\u0430\u0440\u044c24",
        "og_alt": "\u0421\u0435\u043a\u0440\u0435\u0442\u0430\u0440\u044c24 \u2014 \u0430\u0448\u044b\u049b \u043a\u043e\u0434\u0442\u044b \u0416\u0418-\u0445\u0430\u0442\u0448\u044b",
        "docs": "\u049a\u04b1\u0436\u0430\u0442\u0442\u0430\u043c\u0430",
        "home": "\u0428\u043e\u043b\u0443",
        "home_h1": "\u0421\u0435\u043a\u0440\u0435\u0442\u0430\u0440\u044c24 \u049b\u04b1\u0436\u0430\u0442\u0442\u0430\u043c\u0430\u0441\u044b",
        "home_title": "\u0421\u0435\u043a\u0440\u0435\u0442\u0430\u0440\u044c24 \u049b\u04b1\u0436\u0430\u0442\u0442\u0430\u043c\u0430\u0441\u044b \u2014 \u043e\u0440\u043d\u0430\u0442\u0443, \u0431\u0430\u043f\u0442\u0430\u0443, \u0430\u0440\u043d\u0430\u043b\u0430\u0440 \u0436\u04d9\u043d\u0435 \u0438\u043d\u0442\u0435\u0433\u0440\u0430\u0446\u0438\u044f\u043b\u0430\u0440",
        "home_desc": "\u0410\u0448\u044b\u049b \u043a\u043e\u0434\u0442\u044b \u0421\u0435\u043a\u0440\u0435\u0442\u0430\u0440\u044c24 \u0416\u0418-\u0445\u0430\u0442\u0448\u044b\u0441\u044b\u043d\u044b\u04a3 \u049b\u04b1\u0436\u0430\u0442\u0442\u0430\u043c\u0430\u0441\u044b: \u043e\u0440\u043d\u0430\u0442\u0443, \u0442\u0456\u043b\u0434\u0456\u043a \u043c\u043e\u0434\u0435\u043b\u044c\u0434\u0435\u0440, "
        "WhatsApp \u0436\u04d9\u043d\u0435 Telegram, \u0432\u0438\u0434\u0436\u0435\u0442, \u043a\u0430\u0442\u0430\u043b\u043e\u0433 \u0431\u043e\u0439\u044b\u043d\u0448\u0430 \u041a\u04b0, \u0431\u0456\u043b\u0456\u043c \u0431\u0430\u0437\u0430\u0441\u044b, \u0442\u0435\u043b\u0435\u0444\u043e\u043d\u0438\u044f \u0436\u04d9\u043d\u0435 API.",
        "title_short": "{t} \u2014 \u0421\u0435\u043a\u0440\u0435\u0442\u0430\u0440\u044c24 \u049b\u04b1\u0436\u0430\u0442\u0442\u0430\u043c\u0430\u0441\u044b",
        "title_long": "{t} \u2014 \u0421\u0435\u043a\u0440\u0435\u0442\u0430\u0440\u044c24",
        "desc_tail": "\u0421\u0435\u043a\u0440\u0435\u0442\u0430\u0440\u044c24 \u049b\u04b1\u0436\u0430\u0442\u0442\u0430\u043c\u0430\u0441\u044b \u2014 \u0430\u0448\u044b\u049b \u043a\u043e\u0434\u0442\u044b \u0416\u0418-\u0445\u0430\u0442\u0448\u044b.",
        "desc_fallback": "{t} \u2014 \u0430\u0448\u044b\u049b \u043a\u043e\u0434\u0442\u044b \u0416\u0418-\u0445\u0430\u0442\u0448\u044b \u0421\u0435\u043a\u0440\u0435\u0442\u0430\u0440\u044c24 \u049b\u04b1\u0436\u0430\u0442\u0442\u0430\u043c\u0430\u0441\u044b.",
        "updated": "\u0416\u0430\u04a3\u0430\u0440\u0442\u044b\u043b\u0434\u044b",
        "sections": "\u049a\u04b1\u0436\u0430\u0442\u0442\u0430\u043c\u0430 \u0431\u04e9\u043b\u0456\u043c\u0434\u0435\u0440\u0456",
        "on_page": "\u0411\u04b1\u043b \u0431\u0435\u0442\u0442\u0435",
        "all": "\u0411\u0430\u0440\u043b\u044b\u049b \u0431\u04e9\u043b\u0456\u043c\u0434\u0435\u0440",
        "all_id": "barlyq-bolimder",
        "prev": "\u2190 \u0410\u0440\u0442\u049b\u0430",
        "next": "\u04d8\u0440\u0456 \u049b\u0430\u0440\u0430\u0439 \u2192",
        "near": "\u041a\u04e9\u0440\u0448\u0456 \u0431\u0435\u0442\u0442\u0435\u0440",
        "cta_h": "\u0421\u0435\u043a\u0440\u0435\u0442\u0430\u0440\u044c24-\u0442\u0456 \u049b\u043e\u043b\u0434\u0430\u043d\u044b\u043f \u043a\u04e9\u0440\u0456\u04a3\u0456\u0437",
        "cta_p": "\u0422\u0456\u0440\u043a\u0435\u0443\u0441\u0456\u0437, \u0442\u0435\u0441\u0442\u0456\u043b\u0456\u043a \u0434\u0435\u0440\u0435\u043a\u0442\u0435\u0440\u0456 \u0431\u0430\u0440 \u0436\u04b1\u043c\u044b\u0441 \u0456\u0441\u0442\u0435\u0439\u0442\u0456\u043d \u04d9\u043a\u0456\u043c\u0448\u0456 \u043f\u0430\u043d\u0435\u043b\u0456\u043d \u0430\u0448\u044b\u04a3\u044b\u0437 \u043d\u0435\u043c\u0435\u0441\u0435 "
        "\u0431\u0456\u0440 \u0436\u04b1\u043c\u044b\u0441 \u043a\u04af\u043d\u0456\u043d\u0434\u0435 \u0441\u0435\u0440\u0432\u0435\u0440\u0456\u04a3\u0456\u0437\u0433\u0435 \u043e\u0440\u043d\u0430\u0442\u0443\u0493\u0430 \u0442\u0430\u043f\u0441\u044b\u0440\u044b\u0441 \u0431\u0435\u0440\u0456\u04a3\u0456\u0437.",
        "cta_demo": "\u04d8\u043a\u0456\u043c\u0448\u0456 \u0434\u0435\u043c\u043e\u0441\u044b",
        "cta_lead": "5 000 \u20bd-\u0433\u0435 \u043e\u0440\u043d\u0430\u0442\u0430\u043c\u044b\u0437",
        "ru_only": "\u043e\u0440\u044b\u0441 \u0442\u0456\u043b\u0456\u043d\u0434\u0435",
    },
}
# Section titles of _Sidebar.md (Russian) in the other languages
SECTIONS: dict[str, dict[str, str]] = {
    "\u0413\u043b\u0430\u0432\u043d\u0430\u044f": {
        "en": "Getting started",
        "kk": "\u0411\u0430\u0441\u0442\u044b",
    },
    "\u041c\u043e\u043d\u0438\u0442\u043e\u0440\u0438\u043d\u0433": {
        "en": "Monitoring",
        "kk": "\u041c\u043e\u043d\u0438\u0442\u043e\u0440\u0438\u043d\u0433",
    },
    "\u0418\u0418 \u0438 \u043c\u043e\u0434\u0435\u043b\u0438": {
        "en": "AI and models",
        "kk": "\u0416\u0418 \u0436\u04d9\u043d\u0435 \u043c\u043e\u0434\u0435\u043b\u044c\u0434\u0435\u0440",
    },
    "\u041a\u0430\u043d\u0430\u043b\u044b": {
        "en": "Channels",
        "kk": "\u0410\u0440\u043d\u0430\u043b\u0430\u0440",
    },
    "\u0411\u0438\u0437\u043d\u0435\u0441": {
        "en": "Business",
        "kk": "\u0411\u0438\u0437\u043d\u0435\u0441",
    },
    "\u0421\u0438\u0441\u0442\u0435\u043c\u0430": {
        "en": "System",
        "kk": "\u0416\u04af\u0439\u0435",
    },
    "\u0418\u043d\u0442\u0435\u0433\u0440\u0430\u0446\u0438\u0438": {
        "en": "Integrations",
        "kk": "\u0418\u043d\u0442\u0435\u0433\u0440\u0430\u0446\u0438\u044f\u043b\u0430\u0440",
    },
    "\u0411\u0435\u0437\u043e\u043f\u0430\u0441\u043d\u043e\u0441\u0442\u044c": {
        "en": "Security",
        "kk": "\u049a\u0430\u0443\u0456\u043f\u0441\u0456\u0437\u0434\u0456\u043a",
    },
    "\u0421\u043f\u0440\u0430\u0432\u043a\u0430": {
        "en": "Reference",
        "kk": "\u0410\u043d\u044b\u049b\u0442\u0430\u043c\u0430",
    },
    "\u0415\u0449\u0451": {"en": "More", "kk": "\u0422\u0430\u0493\u044b"},
}
# Screenshot captions (SHOTS) in the other languages: Russian caption -> (en, kk)
SHOT_CAPTIONS: dict[str, tuple[str, str]] = {
    "\u041f\u0430\u043d\u0435\u043b\u044c \u0443\u043f\u0440\u0430\u0432\u043b\u0435\u043d\u0438\u044f: \u0441\u0435\u0440\u0432\u0438\u0441\u044b, GPU, \u0437\u0430\u043f\u0440\u043e\u0441\u044b": (
        "Dashboard: services, GPU, requests",
        "\u0411\u0430\u0441\u049b\u0430\u0440\u0443 \u043f\u0430\u043d\u0435\u043b\u0456: \u0441\u0435\u0440\u0432\u0438\u0441\u0442\u0435\u0440, GPU, \u0441\u04b1\u0440\u0430\u0443\u043b\u0430\u0440",
    ),
    "\u041c\u043e\u043d\u0438\u0442\u043e\u0440\u0438\u043d\u0433: CPU, RAM, GPU, \u0437\u0434\u043e\u0440\u043e\u0432\u044c\u0435 \u0441\u0435\u0440\u0432\u0438\u0441\u043e\u0432": (
        "Monitoring: CPU, RAM, GPU, service health",
        "\u041c\u043e\u043d\u0438\u0442\u043e\u0440\u0438\u043d\u0433: CPU, RAM, GPU, \u0441\u0435\u0440\u0432\u0438\u0441\u0442\u0435\u0440\u0434\u0456\u04a3 \u0436\u0430\u0493\u0434\u0430\u0439\u044b",
    ),
    "\u0423\u043f\u0440\u0430\u0432\u043b\u0435\u043d\u0438\u0435 \u0441\u0435\u0440\u0432\u0438\u0441\u0430\u043c\u0438: \u0437\u0430\u043f\u0443\u0441\u043a, \u043e\u0441\u0442\u0430\u043d\u043e\u0432\u043a\u0430, \u043b\u043e\u0433\u0438": (
        "Service management: start, stop, logs",
        "\u0421\u0435\u0440\u0432\u0438\u0441\u0442\u0435\u0440\u0434\u0456 \u0431\u0430\u0441\u049b\u0430\u0440\u0443: \u0456\u0441\u043a\u0435 \u049b\u043e\u0441\u0443, \u0442\u043e\u049b\u0442\u0430\u0442\u0443, \u043b\u043e\u0433\u0442\u0430\u0440",
    ),
    "\u0416\u0443\u0440\u043d\u0430\u043b \u0430\u0443\u0434\u0438\u0442\u0430 \u0441 \u0444\u0438\u043b\u044c\u0442\u0440\u0430\u043c\u0438 \u0438 \u044d\u043a\u0441\u043f\u043e\u0440\u0442\u043e\u043c": (
        "Audit log with filters and export",
        "\u0421\u04af\u0437\u0433\u0456\u043b\u0435\u0440\u0456 \u0436\u04d9\u043d\u0435 \u044d\u043a\u0441\u043f\u043e\u0440\u0442\u044b \u0431\u0430\u0440 \u0430\u0443\u0434\u0438\u0442 \u0436\u0443\u0440\u043d\u0430\u043b\u044b",
    ),
    "\u0418\u0441\u043f\u043e\u043b\u044c\u0437\u043e\u0432\u0430\u043d\u0438\u0435 \u0438 \u043b\u0438\u043c\u0438\u0442\u044b \u043f\u043e TTS, STT \u0438 LLM": (
        "Usage and limits for TTS, STT and LLM",
        "TTS, STT \u0436\u04d9\u043d\u0435 LLM \u0431\u043e\u0439\u044b\u043d\u0448\u0430 \u043f\u0430\u0439\u0434\u0430\u043b\u0430\u043d\u0443 \u043c\u0435\u043d \u043b\u0438\u043c\u0438\u0442\u0442\u0435\u0440",
    ),
    "\u0420\u0430\u0437\u0434\u0435\u043b LLM: \u043b\u043e\u043a\u0430\u043b\u044c\u043d\u0430\u044f \u043c\u043e\u0434\u0435\u043b\u044c \u0438 \u043e\u0431\u043b\u0430\u0447\u043d\u044b\u0435 \u043f\u0440\u043e\u0432\u0430\u0439\u0434\u0435\u0440\u044b": (
        "LLM section: local model and cloud providers",
        "LLM \u0431\u04e9\u043b\u0456\u043c\u0456: \u0436\u0435\u0440\u0433\u0456\u043b\u0456\u043a\u0442\u0456 \u043c\u043e\u0434\u0435\u043b\u044c \u0436\u04d9\u043d\u0435 \u0431\u04b1\u043b\u0442\u0442\u044b\u049b \u043f\u0440\u043e\u0432\u0430\u0439\u0434\u0435\u0440\u043b\u0435\u0440",
    ),
    "\u041f\u0435\u0440\u0441\u043e\u043d\u044b \u0441\u0435\u043a\u0440\u0435\u0442\u0430\u0440\u0435\u0439 \u0432 \u0440\u0430\u0437\u0434\u0435\u043b\u0435 LLM": (
        "Secretary personas in the LLM section",
        "LLM \u0431\u04e9\u043b\u0456\u043c\u0456\u043d\u0434\u0435\u0433\u0456 \u0445\u0430\u0442\u0448\u044b \u043f\u0435\u0440\u0441\u043e\u043d\u0430\u043b\u0430\u0440\u044b",
    ),
    "\u041f\u0435\u0440\u0441\u043e\u043d\u044b \u2014 \u0441\u0438\u0441\u0442\u0435\u043c\u043d\u044b\u0435 \u043f\u0440\u043e\u043c\u043f\u0442\u044b \u0438 \u043f\u0430\u0440\u0430\u043c\u0435\u0442\u0440\u044b \u0433\u0435\u043d\u0435\u0440\u0430\u0446\u0438\u0438": (
        "Personas: system prompts and generation parameters",
        "\u041f\u0435\u0440\u0441\u043e\u043d\u0430\u043b\u0430\u0440 \u2014 \u0436\u04af\u0439\u0435\u043b\u0456\u043a \u043f\u0440\u043e\u043c\u043f\u0442\u0442\u0430\u0440 \u0436\u04d9\u043d\u0435 \u0433\u0435\u043d\u0435\u0440\u0430\u0446\u0438\u044f \u043f\u0430\u0440\u0430\u043c\u0435\u0442\u0440\u043b\u0435\u0440\u0456",
    ),
    "\u041e\u0431\u043b\u0430\u0447\u043d\u044b\u0435 \u043f\u0440\u043e\u0432\u0430\u0439\u0434\u0435\u0440\u044b \u0432 \u0440\u0430\u0437\u0434\u0435\u043b\u0435 LLM": (
        "Cloud providers in the LLM section",
        "LLM \u0431\u04e9\u043b\u0456\u043c\u0456\u043d\u0434\u0435\u0433\u0456 \u0431\u04b1\u043b\u0442\u0442\u044b\u049b \u043f\u0440\u043e\u0432\u0430\u0439\u0434\u0435\u0440\u043b\u0435\u0440",
    ),
    "\u0412\u044b\u0431\u043e\u0440 \u0433\u043e\u043b\u043e\u0441\u0430 \u0438 \u043f\u0430\u0440\u0430\u043c\u0435\u0442\u0440\u044b XTTS": (
        "Voice selection and XTTS parameters",
        "\u0414\u0430\u0443\u044b\u0441\u0442\u044b \u0442\u0430\u04a3\u0434\u0430\u0443 \u0436\u04d9\u043d\u0435 XTTS \u043f\u0430\u0440\u0430\u043c\u0435\u0442\u0440\u043b\u0435\u0440\u0456",
    ),
    "\u041b\u043e\u043a\u0430\u043b\u044c\u043d\u044b\u0435 \u043c\u043e\u0434\u0435\u043b\u0438 \u0438 \u0437\u0430\u0433\u0440\u0443\u0437\u043a\u0430 \u0441 HuggingFace": (
        "Local models and downloads from HuggingFace",
        "\u0416\u0435\u0440\u0433\u0456\u043b\u0456\u043a\u0442\u0456 \u043c\u043e\u0434\u0435\u043b\u044c\u0434\u0435\u0440 \u0436\u04d9\u043d\u0435 HuggingFace-\u0442\u0435\u043d \u0436\u04af\u043a\u0442\u0435\u0443",
    ),
    "\u0414\u043e\u043e\u0431\u0443\u0447\u0435\u043d\u0438\u0435: \u0434\u0430\u0442\u0430\u0441\u0435\u0442 \u0438\u0437 \u043f\u0440\u043e\u0435\u043a\u0442\u0430 \u0438 LoRA": (
        "Fine-tuning: a dataset from the project and LoRA",
        "\u049a\u043e\u0441\u044b\u043c\u0448\u0430 \u043e\u049b\u044b\u0442\u0443: \u0436\u043e\u0431\u0430\u0434\u0430\u043d \u0430\u043b\u044b\u043d\u0493\u0430\u043d \u0434\u0430\u0442\u0430\u0441\u0435\u0442 \u0436\u04d9\u043d\u0435 LoRA",
    ),
    "Cloud AI: \u0431\u0430\u0437\u0430 \u0437\u043d\u0430\u043d\u0438\u0439, \u043a\u043e\u043b\u043b\u0435\u043a\u0446\u0438\u0438, RSS": (
        "Cloud AI: knowledge base, collections, RSS",
        "Cloud AI: \u0431\u0456\u043b\u0456\u043c \u0431\u0430\u0437\u0430\u0441\u044b, \u043a\u043e\u043b\u043b\u0435\u043a\u0446\u0438\u044f\u043b\u0430\u0440, RSS",
    ),
    "\u0411\u0430\u0437\u0430 \u0437\u043d\u0430\u043d\u0438\u0439: \u0438\u043d\u0434\u0435\u043a\u0441 \u0438 \u043a\u043e\u043b\u043b\u0435\u043a\u0446\u0438\u0438": (
        "Knowledge base: index and collections",
        "\u0411\u0456\u043b\u0456\u043c \u0431\u0430\u0437\u0430\u0441\u044b: \u0438\u043d\u0434\u0435\u043a\u0441 \u0436\u04d9\u043d\u0435 \u043a\u043e\u043b\u043b\u0435\u043a\u0446\u0438\u044f\u043b\u0430\u0440",
    ),
    "\u0414\u043e\u043a\u0443\u043c\u0435\u043d\u0442\u044b \u0431\u0430\u0437\u044b \u0437\u043d\u0430\u043d\u0438\u0439": (
        "Knowledge base documents",
        "\u0411\u0456\u043b\u0456\u043c \u0431\u0430\u0437\u0430\u0441\u044b\u043d\u044b\u04a3 \u049b\u04b1\u0436\u0430\u0442\u0442\u0430\u0440\u044b",
    ),
    "\u0427\u0430\u0442 \u0441 \u0430\u0441\u0441\u0438\u0441\u0442\u0435\u043d\u0442\u043e\u043c \u0432 \u0430\u0434\u043c\u0438\u043d-\u043f\u0430\u043d\u0435\u043b\u0438": (
        "Chat with an assistant in the admin panel",
        "\u04d8\u043a\u0456\u043c\u0448\u0456 \u043f\u0430\u043d\u0435\u043b\u0456\u043d\u0434\u0435\u0433\u0456 \u0430\u0441\u0441\u0438\u0441\u0442\u0435\u043d\u0442\u043f\u0435\u043d \u0447\u0430\u0442",
    ),
    "Telegram-\u0431\u043e\u0442\u044b: \u0441\u0442\u0430\u0442\u0443\u0441, \u0434\u043e\u0441\u0442\u0443\u043f, \u043d\u0430\u0441\u0442\u0440\u043e\u0439\u043a\u0438": (
        "Telegram bots: status, access, settings",
        "Telegram-\u0431\u043e\u0442\u0442\u0430\u0440: \u043a\u04af\u0439\u0456, \u049b\u043e\u043b\u0436\u0435\u0442\u0456\u043c\u0434\u0456\u043b\u0456\u043a, \u0431\u0430\u043f\u0442\u0430\u0443\u043b\u0430\u0440",
    ),
    "WhatsApp-\u0431\u043e\u0442\u044b: \u043f\u043e\u0434\u043a\u043b\u044e\u0447\u0435\u043d\u0438\u0435 \u0438 \u043d\u0430\u0441\u0442\u0440\u043e\u0439\u043a\u0438": (
        "WhatsApp bots: connection and settings",
        "WhatsApp-\u0431\u043e\u0442\u0442\u0430\u0440: \u049b\u043e\u0441\u0443 \u0436\u04d9\u043d\u0435 \u0431\u0430\u043f\u0442\u0430\u0443\u043b\u0430\u0440",
    ),
    "\u0412\u0438\u0434\u0436\u0435\u0442 \u0434\u043b\u044f \u0441\u0430\u0439\u0442\u0430: \u043d\u0430\u0441\u0442\u0440\u043e\u0439\u043a\u0438": (
        "Website widget: settings",
        "\u0421\u0430\u0439\u0442\u049b\u0430 \u0430\u0440\u043d\u0430\u043b\u0493\u0430\u043d \u0432\u0438\u0434\u0436\u0435\u0442: \u0431\u0430\u043f\u0442\u0430\u0443\u043b\u0430\u0440",
    ),
    "\u0412\u0438\u0434\u0436\u0435\u0442: \u0432\u043d\u0435\u0448\u043d\u0438\u0439 \u0432\u0438\u0434": (
        "Widget: appearance",
        "\u0412\u0438\u0434\u0436\u0435\u0442: \u0441\u044b\u0440\u0442\u049b\u044b \u0442\u04af\u0440\u0456",
    ),
    "\u0410\u0441\u0441\u0438\u0441\u0442\u0435\u043d\u0442\u044b \u043c\u043e\u0431\u0438\u043b\u044c\u043d\u043e\u0433\u043e \u043f\u0440\u0438\u043b\u043e\u0436\u0435\u043d\u0438\u044f": (
        "Mobile app assistants",
        "\u041c\u043e\u0431\u0438\u043b\u044c\u0434\u0456 \u049b\u043e\u0441\u044b\u043c\u0448\u0430\u043d\u044b\u04a3 \u0430\u0441\u0441\u0438\u0441\u0442\u0435\u043d\u0442\u0442\u0435\u0440\u0456",
    ),
    "GSM-\u0442\u0435\u043b\u0435\u0444\u043e\u043d\u0438\u044f: \u0441\u0442\u0430\u0442\u0443\u0441 \u043c\u043e\u0434\u0443\u043b\u044f, \u0437\u0432\u043e\u043d\u043a\u0438, SMS": (
        "GSM telephony: module status, calls, SMS",
        "GSM-\u0442\u0435\u043b\u0435\u0444\u043e\u043d\u0438\u044f: \u043c\u043e\u0434\u0443\u043b\u044c \u043a\u04af\u0439\u0456, \u049b\u043e\u04a3\u044b\u0440\u0430\u0443\u043b\u0430\u0440, SMS",
    ),
    "\u041a\u043e\u043c\u043c\u0435\u0440\u0447\u0435\u0441\u043a\u0438\u0435 \u043f\u0440\u0435\u0434\u043b\u043e\u0436\u0435\u043d\u0438\u044f: \u0441\u0440\u043e\u043a\u0438, \u043f\u043e\u0437\u0438\u0446\u0438\u0438, \u043e\u0442\u043f\u0440\u0430\u0432\u043a\u0430 \u043a\u043b\u0438\u0435\u043d\u0442\u0443": (
        "Quotes: deadlines, items, sending to the client",
        "\u041a\u043e\u043c\u043c\u0435\u0440\u0446\u0438\u044f\u043b\u044b\u049b \u04b1\u0441\u044b\u043d\u044b\u0441\u0442\u0430\u0440: \u043c\u0435\u0440\u0437\u0456\u043c\u0434\u0435\u0440, \u043f\u043e\u0437\u0438\u0446\u0438\u044f\u043b\u0430\u0440, \u043a\u043b\u0438\u0435\u043d\u0442\u043a\u0435 \u0436\u0456\u0431\u0435\u0440\u0443",
    ),
    "\u041e\u0447\u0435\u0440\u0435\u0434\u044c \u043f\u043e\u0434\u0442\u0432\u0435\u0440\u0436\u0434\u0435\u043d\u0438\u044f \u043e\u0442\u0432\u0435\u0442\u043e\u0432 \u043a\u043b\u0438\u0435\u043d\u0442\u0430\u043c": (
        "Approval queue for replies to clients",
        "\u041a\u043b\u0438\u0435\u043d\u0442\u0442\u0435\u0440\u0433\u0435 \u0436\u0430\u0443\u0430\u043f\u0442\u0430\u0440\u0434\u044b \u0440\u0430\u0441\u0442\u0430\u0443 \u043a\u0435\u0437\u0435\u0433\u0456",
    ),
    "CRM: \u0440\u0435\u0436\u0438\u043c \u043e\u0442\u0432\u0435\u0442\u043e\u0432 \u043f\u043e \u043a\u0430\u043d\u0430\u043b\u0430\u043c \u0438 \u043e\u0447\u0435\u0440\u0435\u0434\u044c \u043f\u043e\u0434\u0442\u0432\u0435\u0440\u0436\u0434\u0435\u043d\u0438\u044f": (
        "CRM: reply mode per channel and the approval queue",
        "CRM: \u0430\u0440\u043d\u0430\u043b\u0430\u0440 \u0431\u043e\u0439\u044b\u043d\u0448\u0430 \u0436\u0430\u0443\u0430\u043f \u0440\u0435\u0436\u0438\u043c\u0456 \u0436\u04d9\u043d\u0435 \u0440\u0430\u0441\u0442\u0430\u0443 \u043a\u0435\u0437\u0435\u0433\u0456",
    ),
    "\u041f\u0430\u043c\u044f\u0442\u044c \u043e \u043a\u043b\u0438\u0435\u043d\u0442\u0430\u0445 \u2014 \u043a\u0430\u0440\u0442\u043e\u0447\u043a\u0438 \u043a\u043b\u0438\u0435\u043d\u0442\u043e\u0432": (
        "Client memory: client cards",
        "\u041a\u043b\u0438\u0435\u043d\u0442\u0442\u0435\u0440 \u0442\u0443\u0440\u0430\u043b\u044b \u0436\u0430\u0434 \u2014 \u043a\u043b\u0438\u0435\u043d\u0442 \u043a\u0430\u0440\u0442\u043e\u0447\u043a\u0430\u043b\u0430\u0440\u044b",
    ),
    "\u041f\u0440\u043e\u0434\u0430\u0436\u0438: \u0432\u043e\u0440\u043e\u043d\u043a\u0430, \u0441\u0435\u0433\u043c\u0435\u043d\u0442\u044b, \u043a\u0432\u0438\u0437, \u043e\u0442\u0437\u044b\u0432\u044b": (
        "Sales: funnel, segments, quiz, reviews",
        "\u0421\u0430\u0442\u0443: \u0432\u043e\u0440\u043e\u043d\u043a\u0430, \u0441\u0435\u0433\u043c\u0435\u043d\u0442\u0442\u0435\u0440, \u043a\u0432\u0438\u0437, \u043f\u0456\u043a\u0456\u0440\u043b\u0435\u0440",
    ),
    "\u041f\u043e\u0434\u043a\u043b\u044e\u0447\u0435\u043d\u0438\u0435 WooCommerce \u0438 \u0441\u0438\u043d\u0445\u0440\u043e\u043d\u0438\u0437\u0430\u0446\u0438\u044f \u0431\u0430\u0437\u044b \u0437\u043d\u0430\u043d\u0438\u0439": (
        "Connecting WooCommerce and syncing the knowledge base",
        "WooCommerce \u049b\u043e\u0441\u0443 \u0436\u04d9\u043d\u0435 \u0431\u0456\u043b\u0456\u043c \u0431\u0430\u0437\u0430\u0441\u044b\u043d \u0441\u0438\u043d\u0445\u0440\u043e\u043d\u0434\u0430\u0443",
    ),
    "\u041a\u0430\u043d\u0431\u0430\u043d-\u0434\u043e\u0441\u043a\u0430 \u0437\u0430\u0434\u0430\u0447": (
        "Kanban task board",
        "\u0422\u0430\u043f\u0441\u044b\u0440\u043c\u0430\u043b\u0430\u0440\u0434\u044b\u04a3 \u043a\u0430\u043d\u0431\u0430\u043d-\u0442\u0430\u049b\u0442\u0430\u0441\u044b",
    ),
    "\u0423\u0447\u0430\u0441\u0442\u043d\u0438\u043a\u0438 \u0440\u0430\u0431\u043e\u0447\u0435\u0433\u043e \u043f\u0440\u043e\u0441\u0442\u0440\u0430\u043d\u0441\u0442\u0432\u0430 \u0438 \u043f\u0440\u0438\u0433\u043b\u0430\u0448\u0435\u043d\u0438\u044f": (
        "Workspace members and invitations",
        "\u0416\u04b1\u043c\u044b\u0441 \u043a\u0435\u04a3\u0456\u0441\u0442\u0456\u0433\u0456\u043d\u0456\u04a3 \u049b\u0430\u0442\u044b\u0441\u0443\u0448\u044b\u043b\u0430\u0440\u044b \u0436\u04d9\u043d\u0435 \u0448\u0430\u049b\u044b\u0440\u0443\u043b\u0430\u0440",
    ),
    "\u0420\u043e\u043b\u0438 \u0443\u0447\u0430\u0441\u0442\u043d\u0438\u043a\u043e\u0432 \u0432 \u0440\u0430\u0437\u0434\u0435\u043b\u0435 \u00ab\u0423\u0447\u0430\u0441\u0442\u043d\u0438\u043a\u0438\u00bb": (
        "Member roles in the Members section",
        "\u00ab\u049a\u0430\u0442\u044b\u0441\u0443\u0448\u044b\u043b\u0430\u0440\u00bb \u0431\u04e9\u043b\u0456\u043c\u0456\u043d\u0434\u0435\u0433\u0456 \u049b\u0430\u0442\u044b\u0441\u0443\u0448\u044b\u043b\u0430\u0440\u0434\u044b\u04a3 \u0440\u04e9\u043b\u0434\u0435\u0440\u0456",
    ),
    "\u041d\u0430\u0441\u0442\u0440\u043e\u0439\u043a\u0438: \u043f\u0440\u043e\u0444\u0438\u043b\u044c, \u043e\u0431\u0449\u0438\u0435, \u0434\u043e\u0441\u0442\u0443\u043f \u0438\u0437 \u0438\u043d\u0442\u0435\u0440\u043d\u0435\u0442\u0430, \u044d\u043a\u0441\u043f\u043e\u0440\u0442": (
        "Settings: profile, general, internet access, export",
        "\u0411\u0430\u043f\u0442\u0430\u0443\u043b\u0430\u0440: \u043f\u0440\u043e\u0444\u0438\u043b\u044c, \u0436\u0430\u043b\u043f\u044b, \u0438\u043d\u0442\u0435\u0440\u043d\u0435\u0442\u0442\u0435\u043d \u049b\u043e\u043b \u0436\u0435\u0442\u043a\u0456\u0437\u0443, \u044d\u043a\u0441\u043f\u043e\u0440\u0442",
    ),
    "\u042d\u043a\u0441\u043f\u043e\u0440\u0442 \u0438 \u0438\u043c\u043f\u043e\u0440\u0442 \u043a\u043e\u043d\u0444\u0438\u0433\u0443\u0440\u0430\u0446\u0438\u0438": (
        "Configuration export and import",
        "\u041a\u043e\u043d\u0444\u0438\u0433\u0443\u0440\u0430\u0446\u0438\u044f\u043d\u044b \u044d\u043a\u0441\u043f\u043e\u0440\u0442\u0442\u0430\u0443 \u0436\u04d9\u043d\u0435 \u0438\u043c\u043f\u043e\u0440\u0442\u0442\u0430\u0443",
    ),
    "\u0420\u0435\u0436\u0438\u043c\u044b \u0434\u043e\u0441\u0442\u0443\u043f\u0430 \u0438\u0437 \u0438\u043d\u0442\u0435\u0440\u043d\u0435\u0442\u0430 \u0432 \u043d\u0430\u0441\u0442\u0440\u043e\u0439\u043a\u0430\u0445": (
        "Internet access modes in the settings",
        "\u0411\u0430\u043f\u0442\u0430\u0443\u043b\u0430\u0440\u0434\u0430\u0493\u044b \u0438\u043d\u0442\u0435\u0440\u043d\u0435\u0442\u0442\u0435\u043d \u049b\u043e\u043b \u0436\u0435\u0442\u043a\u0456\u0437\u0443 \u0440\u0435\u0436\u0438\u043c\u0434\u0435\u0440\u0456",
    ),
    "\u0420\u0435\u0433\u0438\u0441\u0442\u0440\u0430\u0446\u0438\u044f \u043d\u0430 \u0441\u0442\u0440\u0430\u043d\u0438\u0446\u0435 \u0432\u0445\u043e\u0434\u0430": (
        "Sign-up on the login page",
        "\u041a\u0456\u0440\u0443 \u0431\u0435\u0442\u0456\u043d\u0434\u0435\u0433\u0456 \u0442\u0456\u0440\u043a\u0435\u043b\u0443",
    ),
}


def esc(s: str) -> str:
    return html.escape(s, quote=True)


def slug_of(name: str) -> str:
    return "" if name == "Home" else name.lower()


def url_of(name: str, lang: str = "ru") -> str:
    s = slug_of(name)
    return LANGS[lang]["prefix"] + (f"/docs/{s}/" if s else "/docs/")


def src_hash(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:12]


FRONT = re.compile(r"\A\s*<!--\s*\n(.*?)\n\s*-->[ \t]*\n?", re.S)


def read_front(text: str) -> tuple[dict[str, str], str]:
    """Front-matter comment of a translation -> (meta, markdown without it)."""
    m = FRONT.match(text)
    if not m:
        return {}, text
    meta = {}
    for line in m.group(1).splitlines():
        k, sep, v = line.partition(":")
        if sep and re.fullmatch(r"\s*[a-z_]+\s*", k):
            meta[k.strip()] = v.strip()
    return meta, text[m.end() :]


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


def description(body: str, title: str, lang: str = "ru") -> str:
    body = EMOJI.sub("", body).replace("Киллерфича.", "")
    for block in re.split(r"\n\s*\n", body):
        b = block.strip()
        if not b or b.startswith(("#", "|", "```", "!", "<", "---", "* ", "- ", "1.")):
            continue
        text = plain(b)
        if len(text) > 40:
            if len(text) < 100:  # too short for a snippet: say whose docs these are
                text = f"{text.rstrip('.')}. {LANGS[lang]['desc_tail']}"
            return clip(text)
    return clip(LANGS[lang]["desc_fallback"].format(t=title))


def rewrite_links(
    md_text: str, titles: dict[str, str], lang: str = "ru", have: set[str] | None = None
) -> str:
    """Wiki links -> /docs/ URLs of the language; a page without a translation -> the Russian one."""
    names = {n.lower(): n for n in titles}

    def target(page: str, anchor: str = "") -> str | None:
        n = names.get(page.strip().replace(" ", "-").lower())
        if n is None:
            return None
        lg = lang if have is None or n in have else "ru"
        return url_of(n, lg) + (f"#{gh_anchor(anchor)}" if anchor else "")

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
            url = (
                target(gh.group(1) or "Home", gh.group(2) or "")
                if gh.group(1)
                else url_of("Home", lang)
            )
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


def clean_md(md_text: str, lang: str = "ru") -> str:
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
            for old in BRAND:
                line = line.replace(old, LANGS[lang]["brand"])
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


def caption_of(ru: str, lang: str) -> str:
    if lang == "ru":
        return ru
    return SHOT_CAPTIONS.get(ru, (ru, ru))[LANG_ORDER.index(lang) - 1]


def add_shots(md_text: str, name: str, lang: str = "ru") -> str:
    """Put the page's screenshots after its lead paragraph (or at the top, if it opens
    with a heading)."""
    shots = [
        (f, caption_of(c, lang))
        for f, c in SHOTS.get(name, [])
        if (SHOTS_DIR / f"{f}.webp").is_file()
    ]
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


def chrome(lang: str = "ru") -> dict[str, str]:
    """Pieces of the landing the docs reuse: header, footer and cookie banner from the built
    landing of the language (its text is already in that language), the rest from the template."""
    src = TEMPLATE.read_text(encoding="utf-8")
    prefix = LANGS[lang]["prefix"]
    built_path = SITE / prefix.strip("/") / "index.html" if prefix else SITE / "index.html"
    built = built_path.read_text(encoding="utf-8")

    def grab(pattern: str, text: str = src, where: Path = TEMPLATE) -> str:
        m = re.search(pattern, text, re.S)
        if not m:
            raise SystemExit(f"{where}: no match for {pattern[:40]}")
        return m.group(0)

    style = grab(r"<style>.*?</style>")
    metrika = grab(r"<!-- Analytics:.*?<!-- /Analytics -->")
    theme_boot = grab(r"<script>try\{var s=localStorage\.getItem\('admin_theme'\).*?</script>")
    nav = grab(r"<nav aria-label=.*?</nav>", built, built_path)
    footer = grab(r"<footer>.*?</footer>", built, built_path)
    cookie = grab(r'<div class="cookie" id="cookie".*?</div>', built, built_path)
    skin_js = grab(r"const SK=\[.*?setSkin\(document\.documentElement\.dataset\.skin\|\|'dark'\);")
    burger_js = grab(r"/\* burger \*/.*?closeNav\(\)\}\);")
    cookie_js = grab(r"/\* cookies: Metrika.*?ckSet\('0'\)\);")
    widget_js = grab(r"if\(location\.protocol!=='file:'\)\{\n const w=.*?\n\}")
    goals_js = grab(r"/\* Цели Метрики.*?(?=const f=document\.getElementById\('leadForm'\))")

    # in-page anchors of the landing become links to the landing of the same language
    def absolutize(block: str) -> str:
        block = re.sub(r'href="#', f'href="{prefix}/#', block)
        return re.sub(r'\sdata-[il]="[^"]*"|\sdata-d="[^"]*"', "", block)

    nav = absolutize(nav).replace(f'href="{prefix}/#top"', f'href="{prefix}/"')
    # the language switch is filled in per page (the same page in the other languages)
    nav = re.sub(
        r'(<div class="seg" aria-label="[^"]*" id="langs">).*?(</div>)',
        r"\1{LANGS}\2",
        nav,
        count=1,
        flags=re.S,
    )
    docs = url_of("Home", lang)
    nav = nav.replace(f'<a href="{docs}">', f'<a href="{docs}" aria-current="page">')
    return {
        "style": style,
        "metrika": metrika,
        "theme_boot": theme_boot,
        "nav": nav,
        "footer": absolutize(footer),
        "cookie": re.sub(r'\sdata-i="[^"]*"', "", cookie),
        "js": "\n".join([skin_js, burger_js, cookie_js, widget_js, goals_js]),
    }


def lang_switch(name: str, lang: str, have: dict[str, set[str]]) -> str:
    out = []
    for lg in LANG_ORDER:
        lg_url = url_of(name if name in have[lg] else "Home", lg)
        cur = ' aria-current="page"' if lg == lang else ""
        out.append(f'<a href="{lg_url}" hreflang="{lg}" lang="{lg}"{cur}>{LANGS[lg]["label"]}</a>')
    return "".join(out)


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
    lang: str,
    alternates: dict[str, str],
    base: str,
    published: str,
    modified: str,
    section: str,
    noindex: bool = False,
) -> str:
    L = LANGS[lang]
    graph = json.dumps(
        {"@context": "https://schema.org", "@graph": ld}, ensure_ascii=False, indent=1
    )
    graph = graph.replace("</", "<\\/")
    alt = "".join(
        f'<link rel="alternate" hreflang="{lg}" href="{u}">\n' for lg, u in alternates.items()
    )
    if "ru" in alternates and len(alternates) > 1:
        alt += f'<link rel="alternate" hreflang="x-default" href="{alternates["ru"]}">\n'
    og_alt = "".join(
        f'<meta property="og:locale:alternate" content="{LANGS[lg]["locale"]}">\n'
        for lg in alternates
        if lg != lang
    )
    og_img = f"{base}/{L['og']}"
    return f"""<!DOCTYPE html>
<html lang="{lang}" data-skin="dark"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<meta name="robots" content="{"noindex, follow" if noindex else "index, follow, max-snippet:-1, max-image-preview:large"}">
<link rel="canonical" href="{url}">
{alt}<meta name="theme-color" media="(prefers-color-scheme: dark)" content="#020817">
<meta name="theme-color" media="(prefers-color-scheme: light)" content="#ffffff">
<meta property="og:type" content="article">
<meta property="og:site_name" content="{esc(L["brand"])}">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{og_img}">
<meta property="og:image:type" content="image/png">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="{esc(L["og_alt"])}">
<meta property="og:locale" content="{L["locale"]}">
{og_alt}<meta property="article:published_time" content="{published}">
<meta property="article:modified_time" content="{modified}">
<meta property="article:section" content="{esc(section)}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{esc(title)}">
<meta name="twitter:description" content="{esc(desc)}">
<meta name="twitter:image" content="{og_img}">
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


def section_name(sec: str, lang: str) -> str:
    return sec if lang == "ru" else SECTIONS.get(sec, {}).get(lang, sec)


def sidebar(
    sections: list[tuple[str, list[str]]],
    titles: dict[str, str],
    current: str,
    lang: str,
    have: set[str],
) -> str:
    L = LANGS[lang]
    out = [
        f'<nav class="side" aria-label="{esc(L["sections"])}"><details>'
        f"<summary>{esc(L['sections'])}</summary><div>"
    ]
    for sec, names in sections:
        out.append(f"<b>{esc(section_name(sec, lang))}</b>")
        for n in names:
            cur = ' aria-current="page"' if n == current else ""
            if n in have:
                out.append(f'<a href="{url_of(n, lang)}"{cur}>{esc(titles[n])}</a>')
            else:  # no translation yet: the Russian page
                out.append(
                    f'<a href="{url_of(n)}" hreflang="ru">{esc(titles[n])} '
                    f"<small>({esc(L['ru_only'])})</small></a>"
                )
    out.append(
        "</div></details>"
        # open on wide screens before the first paint; on phones it stays a collapsed menu
        "<script>if(innerWidth>860)document.currentScript.previousElementSibling.open=true</script></nav>"
    )
    return "".join(out)


def cta(lang: str) -> str:
    L = LANGS[lang]
    return f"""<aside class="dcta">
  <h2>{esc(L["cta_h"])}</h2>
  <p>{esc(L["cta_p"])}</p>
  <div class="cta"><a class="btn p" href="/admin/#/demo">{esc(L["cta_demo"])}</a><a class="btn" href="{L["prefix"]}/#lead">{esc(L["cta_lead"])}</a></div>
</aside>"""


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--wiki", help="local clone of the wiki (default: clone from GitHub)")
    ap.add_argument("--base-url", default="https://ai-sekretar24.ru")
    ap.add_argument(
        "--stamp",
        nargs="+",
        metavar="PAGE",
        help="record the current Russian page hash in these translations ('all' = every one) "
        "and exit; run it after bringing a translation up to date",
    )
    ap.add_argument("--lang", choices=["en", "kk"], help="with --stamp: only this language")
    ap.add_argument(
        "--strict",
        action="store_true",
        help="fail (exit 1, nothing written) if a translation is missing, stale or unstamped",
    )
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
        if args.stamp:
            stamp(wiki, args.stamp, args.lang)
            return
        problems = translation_problems(load_wiki(wiki)[0])
        for line in problems:
            print(f"  {line}")
        if problems and args.strict:
            raise SystemExit(
                "--strict: translations are out of date, nothing built. Update the pages above "
                "in site/v2/src/docs/<lang>/ (see TRANSLATING.md there), then --stamp them."
            )
        build(wiki, base)
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)


def stamp(wiki: Path, names: list[str], only: str | None) -> None:
    for lang in ("en", "kk"):
        if only and lang != only:
            continue
        for f in sorted((TRANSLATIONS / lang).glob("*.md")):
            if names != ["all"] and f.stem not in names:
                continue
            ru = wiki / f"{f.stem}.md"
            if not ru.is_file():
                print(f"  {lang}/{f.name}: no such wiki page, skipped")
                continue
            h = src_hash(ru.read_text(encoding="utf-8"))
            text = f.read_text(encoding="utf-8")
            m = FRONT.match(text)
            if not m:
                text = f"<!--\nsource: {h}\n-->\n{text}"
            elif re.search(r"^\s*source:.*$", m.group(1), re.M):
                block = re.sub(r"^(\s*)source:.*$", rf"\g<1>source: {h}", m.group(1), flags=re.M)
                text = text[: m.start(1)] + block + text[m.end(1) :]
            else:
                text = text[: m.start(1)] + f"source: {h}\n" + text[m.start(1) :]
            f.write_text(text, encoding="utf-8")
            print(f"  {lang}/{f.name}: source {h}")


def load_translations(
    lang: str, pages: dict[str, str]
) -> tuple[dict[str, dict[str, str]], dict[str, str]]:
    """<lang>/<Page>.md -> (meta per page, markdown per page)."""
    metas: dict[str, dict[str, str]] = {}
    texts: dict[str, str] = {}
    for f in sorted((TRANSLATIONS / lang).glob("*.md")):
        if f.stem in pages:
            metas[f.stem], texts[f.stem] = read_front(f.read_text(encoding="utf-8"))
    return metas, texts


def translation_problems(pages: dict[str, str]) -> list[str]:
    """What is wrong with the en/kk translations against the Russian wiki pages, one line each."""
    out: list[str] = []
    for lang in ("en", "kk"):
        have, stale, unstamped = set(), [], []
        for f in sorted((TRANSLATIONS / lang).glob("*.md")):
            if f.stem not in pages:
                out.append(f"{lang}/{f.name}: no such wiki page, ignored")
                continue
            have.add(f.stem)
            meta, _ = read_front(f.read_text(encoding="utf-8"))
            if not meta.get("source"):
                unstamped.append(f.stem)
            elif meta["source"] != src_hash(pages[f.stem]):
                stale.append(f.stem)
        missing = sorted(set(pages) - have)
        if missing:
            out.append(
                f"{lang}: no translation (links go to the Russian page): {', '.join(missing)}"
            )
        if stale:
            out.append(f"{lang}: the Russian page changed since translation: {', '.join(stale)}")
        if unstamped:
            out.append(f"{lang}: no source hash (run --stamp): {', '.join(unstamped)}")
    return out


ANCHOR_LINK = re.compile(r'href="((?:/en|/kk)?/docs/(?:[a-z0-9-]+/)?)#([^"]+)"')


def build(wiki: Path, base: str) -> None:
    pages, sections = load_wiki(wiki)
    order = [n for _, ns in sections for n in ns]
    section_of = {x: sec for sec, ns in sections for x in ns}
    org = {"@id": f"{base}/#org"}

    # per language: page -> (meta, markdown)
    content: dict[str, dict[str, tuple[dict[str, str], str]]] = {
        "ru": {
            n: (
                {
                    "name": PAGES[n][0] if n in PAGES else "",
                    "title": (PAGES.get(n, ("", None))[1] or ""),
                    "description": DESCS.get(n, ""),
                },
                t,
            )
            for n, t in pages.items()
        }
    }
    for lang in ("en", "kk"):
        metas, texts = load_translations(lang, pages)
        content[lang] = {n: (metas[n], texts[n]) for n in texts}
    have = {lang: set(content[lang]) for lang in LANG_ORDER}

    # titles: Russian ones are the fallback for untranslated pages in the sidebar
    titles: dict[str, dict[str, str]] = {}
    parsed: dict[str, dict[str, tuple[str, str]]] = {}
    for lang in LANG_ORDER:
        parsed[lang] = {n: split_title(clean_md(t, lang), n) for n, (_, t) in content[lang].items()}
        titles[lang] = {
            n: content[lang][n][0].get("name") or parsed[lang][n][0] for n in parsed[lang]
        }
        titles[lang]["Home"] = LANGS[lang]["home"]
    for lang in ("en", "kk"):
        titles[lang] = {**titles["ru"], **titles[lang]}

    for lang in LANG_ORDER:
        out = SITE / LANGS[lang]["prefix"].strip("/") / "docs"
        if out.exists():
            shutil.rmtree(out)

    urls: list[tuple[str, str, dict[str, str]]] = []
    for lang in LANG_ORDER:
        L = LANGS[lang]
        c = chrome(lang)
        descs = {
            n: content[lang][n][0].get("description")
            or description(parsed[lang][n][1], titles[lang][n], lang)
            for n in content[lang]
        }
        # render every page first: links into other pages are checked against their headings
        rendered: dict[str, tuple[str, list[tuple[str, str]]]] = {}
        for n in content[lang]:
            md_text = rewrite_links(parsed[lang][n][1], titles[lang], lang, have[lang])
            rendered[n] = render(add_shots(md_text, n, lang))
        ids = {
            url_of(n, lang): set(re.findall(r'\sid="([^"]+)"', body))
            for n, (body, _) in rendered.items()
        }
        ids[url_of("Home", lang)] = ids.get(url_of("Home", lang), set()) | {L["all_id"]}

        def fix_anchor(m: re.Match, ids: dict[str, set[str]] = ids) -> str:
            known = ids.get(m.group(1))
            if known is None or m.group(2) in known:
                return m.group(0)
            return f'href="{m.group(1)}"'  # the heading is not there (other language): page top

        for n in content[lang]:
            body, toc = rendered[n]
            body = ANCHOR_LINK.sub(fix_anchor, body)
            title = titles[lang][n]
            meta = content[lang][n][0]
            is_home = n == "Home"
            url = base + url_of(n, lang)
            mod = last_modified(wiki, n)
            pub = first_published(wiki, n)
            h1 = L["home_h1"] if is_home else title
            page_title = (
                L["home_title"]
                if is_home
                else meta.get("title")
                or (L["title_short"] if len(title) <= 40 else L["title_long"]).format(t=title)
            )
            desc = L["home_desc"] if is_home else descs[n]
            crumbs = [
                (L["brand"], base + L["prefix"] + "/"),
                (L["docs"], base + url_of("Home", lang)),
            ]
            if not is_home:
                crumbs.append((title, url))
            ld = [
                {
                    "@type": "CollectionPage" if is_home else "TechArticle",
                    "@id": f"{url}#article",
                    "headline": h1,
                    "name": page_title,
                    "description": desc,
                    "inLanguage": lang,
                    "url": url,
                    "mainEntityOfPage": url,
                    "datePublished": pub,
                    "dateModified": mod,
                    "image": f"{base}/img/docs/{SHOTS[n][0][0]}.webp"
                    if n in SHOTS
                    else f"{base}/{L['og']}",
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
                        f'<a href="{url_of(x, lang)}">{esc(titles[lang][x])}'
                        f"<span>{esc(clip(descs[x], 110))}</span></a>"
                        for x in names
                        if x != "Home" and x in have[lang]
                    )
                    if links:
                        cards.append(
                            f"<section><h3>{esc(section_name(sec, lang))}</h3>{links}</section>"
                        )
                extra = (
                    f'<h2 id="{L["all_id"]}" style="margin-top:44px">{esc(L["all"])}</h2>'
                    f'<div class="dgrid">{"".join(cards)}</div>'
                )
                toc = [(L["all_id"], L["all"])] + toc

            pn = ""
            seq = [x for x in order if x in have[lang]]
            if n in seq:
                i = seq.index(n)
                prev_n = seq[i - 1] if i > 0 else None
                next_n = seq[i + 1] if i + 1 < len(seq) else None
                if prev_n:
                    pn += (
                        f'<a href="{url_of(prev_n, lang)}"><small>{esc(L["prev"])}</small>'
                        f"{esc(titles[lang][prev_n])}</a>"
                    )
                if next_n:
                    pn += (
                        f'<a class="nx" href="{url_of(next_n, lang)}"><small>{esc(L["next"])}'
                        f"</small>{esc(titles[lang][next_n])}</a>"
                    )
                pn = f'<nav class="pn" aria-label="{esc(L["near"])}">{pn}</nav>'

            toc_html = ""
            if len(toc) > 1:
                toc_html = (
                    f'<aside class="toc"><b>{esc(L["on_page"])}</b>'
                    + "".join(f'<a href="#{esc(i)}">{esc(t)}</a>' for i, t in toc)
                    + "</aside>"
                )

            alternates = {lg: base + url_of(n, lg) for lg in LANG_ORDER if n in have[lg]}
            doc = (
                head(
                    page_title,
                    desc,
                    url,
                    ld,
                    c,
                    lang=lang,
                    alternates=alternates,
                    base=base,
                    published=pub,
                    modified=mod,
                    section=section_name(section_of.get(n, "Документация"), lang),
                    noindex=n in NOINDEX,
                )
                + c["nav"].replace("{LANGS}", lang_switch(n, lang, have))
                + f'\n<main class="docs" lang="{lang}">'
                + sidebar(sections, titles[lang], n, lang, have[lang])
                + f'<article class="doc"><div class="crumbs">{crumb_html}</div><h1>{esc(h1)}</h1>'
                + f'<p class="upd">{esc(L["updated"])} {mod[8:10]}.{mod[5:7]}.{mod[:4]}</p>'
                + f'<div class="prose">{body}</div>{extra}{pn}{cta(lang)}</article>'
                + toc_html
                + "</main>\n"
                + tail(c)
            )
            rel = url_of(n, lang).strip("/")
            path = SITE / rel / "index.html"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(doc, encoding="utf-8")
            if n not in NOINDEX:
                urls.append((url, mod, alternates))
        print(f"docs [{lang}]: {len(content[lang])} pages -> {url_of('Home', lang)}")

    urls.sort(key=lambda u: (u[0].removeprefix(base).split("/docs/")[1] != "", u[0]))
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
    (SITE / "sitemap-docs.xml").write_text("\n".join(sm) + "\n", encoding="utf-8")
    print(f"sitemap-docs.xml: {len(urls)} URLs")


if __name__ == "__main__":
    main()
