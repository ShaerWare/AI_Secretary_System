# Translating the site docs (wiki → en / kk)

The product docs are the Russian GitHub wiki (`ShaerWare/AI_Secretary_System.wiki`).
`scripts/build_docs.py` renders them as static pages: Russian at `/docs/`, English at `/en/docs/`,
Kazakh at `/kk/docs/`. The English and Kazakh texts are translations kept here:

    site/v2/src/docs/en/<Page>.md
    site/v2/src/docs/kk/<Page>.md

`<Page>` is the wiki file name (`KP.md`, `Installation.md` …). This folder is not deployed
(`deploy.sh` skips `site/v2/src/`).

## When to translate

Whenever a wiki page changes, its translations go stale. The build tells you which:

```bash
git clone https://github.com/ShaerWare/AI_Secretary_System.wiki.git /tmp/wiki
venv/bin/python scripts/build_docs.py --wiki /tmp/wiki --strict
```

`--strict` fails (exit 1, nothing written) and lists the pages that are stale (the Russian page
changed), missing (a new wiki page with no translation) or unstamped. Update each listed page in
**both** languages, then record the Russian page they now match and build:

```bash
venv/bin/python scripts/build_docs.py --wiki /tmp/wiki --stamp KP Installation   # or: --stamp all
venv/bin/python scripts/build_docs.py --wiki /tmp/wiki --strict
```

To see what changed in the Russian page since the translation, diff the wiki page against the
version whose hash is in the translation's `source:` line (`git log -p -- KP.md` in the wiki
clone). Update only the changed parts; keep the rest of the translation as it is.

A new wiki page also needs its Russian menu name in `PAGES` (and a description in `DESCS`) in
`build_docs.py`, and a place in the wiki's `_Sidebar.md`.

## File format

Every translation starts with this front-matter comment, then the translated page:

```
<!--
source: 1a2b3c4d5e6f
name: <short page name for the menu, breadcrumbs and <h1>>
title: <search-tuned <title>, ≤ 70 chars; omit the line if the Russian page has none in PAGES>
description: <≤ 160 chars, one or two sentences for search snippets>
-->
```

`source` is written by `--stamp`; don't edit it by hand. `name`/`title`/`description` translate
the Russian ones in `PAGES` / `DESCS` of `build_docs.py`. For `Home.md` use `name: Overview` (en) /
`name: Шолу` (kk), no title/description.

The rest of the file is the full translation of the wiki markdown, including its first `# `
heading (wiki headings are often «English (Русский)» — make it a natural heading in the target
language, no bilingual parentheses).

## Rules

1. **Translate everything, completely.** No summarising, no skipping sections, tables, lists,
   notes or FAQ items. Same structure: the same headings in the same order and levels, the same
   tables (columns and rows), lists, blockquotes, horizontal rules. Don't add content.
2. **Code**: never change commands, code, file paths, env var names, JSON keys, URLs, API paths,
   identifiers, config values. Translate only Russian comments inside code blocks (`# …`, `// …`)
   and Russian prose placeholders. Russian strings that are illustrative examples (a sample bot
   reply) may be translated.
3. **Links**:
   - Wiki links `[[Page]]`, `[[Label|Page]]`, `[text](Page)`, `[text](Page#anchor)` and
     `https://github.com/ShaerWare/AI_Secretary_System/wiki/Page` keep the target page name
     exactly; translate only the visible label. `[[Page]]` without a label stays as is.
   - Anchors to headings of the same page (`(#some-heading)`) follow your translated heading,
     GitHub style: lowercase, punctuation removed (keep letters, digits, `-`, `_`), spaces → `-`.
     Anchors into other pages stay as they are (the build drops the ones that don't resolve).
   - Image lines and external links: unchanged. Screenshot captions are translated by the build
     (`SHOT_CAPTIONS` in `build_docs.py`) — add the en/kk caption there for a new screenshot.
4. **UI labels**: name buttons, tabs and fields exactly as the admin panel does in that language.
   `admin/src/plugins/i18n.ts` has the ru/en/kk strings — grep the Russian label and take the
   same key from the `en` / `kk` object. If a label can't be found quickly, translate it.
5. **Terminology**
   - Product name: en **Sekretar24**, kk **Секретарь24**. The old name «AI Secretary System» →
     Sekretar24 / Секретарь24 in prose (not in code, repo names or paths).
   - КП (коммерческое предложение): en **quote** (first mention on a page may be "commercial
     quote"); kk **КҰ** (коммерциялық ұсыныс on first mention).
   - ИИ → en AI, kk ЖИ. Админка / админ-панель → en admin panel, kk әкімші панелі.
     ИИ-секретарь → en AI secretary, kk ЖИ-хатшы. Ассистент → en assistant, kk ассистент.
     База знаний → en knowledge base, kk білім базасы. Персона → en persona, kk персона.
   - Brand names stay as is: Telegram, WhatsApp, amoCRM, Claude Code, OpenRouter, vLLM, Qwen,
     XTTS, Piper, WooCommerce, Docker, GitHub, ЮKassa (en: YooKassa) …
   - Russian legal names (152-ФЗ, НК РФ, ИНН …): en — transliterate and explain once
     ("Federal Law 152-FZ"); kk — keep the Russian abbreviations.
6. **Kazakh**: modern literary Kazakh in Cyrillic, natural technical register; keep established
   loanwords (сервер, модель, промпт, токен, API, бот).
7. **English**: plain, clear technical English (US spelling), as in good open-source docs.
8. Markdown stays valid: blank lines around lists, tables and code fences as in the source.

## Checks before committing

The translation must have the same number of `#`-headings and code fences as the Russian page
(the front matter adds none):

```bash
for l in en kk; do for p in KP Installation; do
  echo "$l/$p: $(grep -c '^#' /tmp/wiki/$p.md)=$(grep -c '^#' site/v2/src/docs/$l/$p.md)" \
       "$(grep -c '^```' /tmp/wiki/$p.md)=$(grep -c '^```' site/v2/src/docs/$l/$p.md)"
done; done
```

Then `build_docs.py --strict` must pass, and the built pages (`site/v2/en/docs/…`,
`site/v2/kk/docs/…`) go into the same PR as the translations.

Translating with Claude Code: give an agent this file plus the page names and the language — one
agent per language and a handful of pages works well. Long pages (up to 70 KB) should be read and
written in parts so nothing is cut off.
