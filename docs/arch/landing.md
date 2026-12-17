# Landing site

> Part of the project map in [CLAUDE.md](../../CLAUDE.md). Split out of CLAUDE.md verbatim on 2026-10-31; update it in the same PR as the code it describes.

## Landing Site (`site/`)

**Legacy v1 (kept in the repo, no longer deployed — production serves `site/v2/`, see below).** Static marketing site — no build step, no framework. Plain HTML/CSS/JS with i18n: `site/index.html` (ru, canonical), `site/en/index.html`, `site/kk/index.html`. Auto-detects browser language and redirects from root on first visit only (skipped if user already chose a language or arrived from an in-site language page). `site/main.js` handles the language switcher and shared interactions; `site/styles.css` is hand-written, no Tailwind. Deployed independently of admin/mobile — nginx serves `site/` from `/var/www/` directly. Auth CTAs link to `/login` (not `/admin/`).

**Landing lead form** (`site/` → Telegram): the static landing's lead form (`#leadForm`, handled in `site/main.js`) POSTs JSON to `POST /widget/lead` (in `modules/channels/widget/router_public.py`). Mounted under the already nginx-proxied `/widget/` prefix so no new nginx location is needed. The endpoint reads `LEAD_TELEGRAM_BOT_TOKEN` + `LEAD_TELEGRAM_CHAT_ID` from env (no secrets in the static site) and sends an HTML message to the owner's Telegram via `api.telegram.org/bot<token>/sendMessage`. Anti-spam: a hidden `company` honeypot field (CSS `.lead-form__hp`). If the backend is unreachable, the frontend falls back to opening `t.me/ai_sekretar24bot` with a pre-filled message. Locale + page URL are included in the notification.

## Landing v2 (`site/v2/`) — free/open-source positioning

Single source, pre-rendered per language. Edit **only** `site/v2/src/index.html` (Russian text in the HTML, en/kk dictionaries `S`/`D` in its script), then run:

```bash
venv/bin/python scripts/build_landing.py   # needs Playwright + Chromium (local only)
```

It writes `site/v2/index.html`, `en/index.html`, `kk/index.html` (fully rendered DOM, so crawlers without JS see everything; the cases and screenshots sections included), `og-image{,-en,-kk}.png` (1200×630 link previews — SVG is not shown by Telegram/VK/Facebook/X), `apple-touch-icon.png` and `sitemap.xml` (lastmod = build date). The `<!--seo-->…<!--/seo-->` block in the template is replaced per language with title, description, canonical, hreflang (ru/en/kk + x-default), Open Graph/Twitter and one JSON-LD `@graph` (Organization, WebSite, WebPage with the screenshots, SoftwareApplication with the real offers 0 / 5 000 / from 50 000 ₽, ItemList of the cases, FAQPage built from the page's FAQ). Commit the outputs. `robots.txt`, `llms.txt`, `llms-full.txt` and `404.html` are hand-written.

**Cases** (`#cases`, dictionaries `D.<lang>.cases`): real deployments, **never with company names** — electrical distributor, web studio (AI roles), accounting RU/KZ/Ireland, blogger, neurographics, support for several exchanges, tenders, high-voltage design engineer, online store. No invented numbers. They also go to JSON-LD and both `llms*.txt`.

**Screenshots** (`site/v2/img/*.webp`, served at `/img/<name>.webp`): `chat` (Юрист РК answer), `kp` (КП timers), `assistants` (the «Новый ассистент» dialog, cropped to the dialog). Taken from the production admin in the dark theme with names replaced in the DOM before the shot (companies → «Клиент А…», greetings → neutral names, bot names/descriptions, untranslated i18n keys). Production holds real client data: never publish a raw prod screenshot, look at every one before committing. Retake them when the UI changes; sizes are in `SHOT` in the template.

**404**: `site/v2/404.html` (noindex, ru/en/kk by path prefix, absolute links).

**Consent (152-ФЗ, since 01.09.2025)**: the lead form has an unticked, required checkbox linking to a **separate** document `/consent` (`modules/admin/router_legal.py`, ru/en, `LEAD_CONSENT_VERSION`); the privacy policy is linked separately. `POST /widget/lead` refuses a lead without `consent: true`, stores the consent in `user_consents` (`user_type=landing`, `consent_type=data_processing`, version, IP, User-Agent) and puts a consent line into the Telegram notification. The operator's details come from `LEGAL_OPERATOR_NAME` / `_ID` (printed as is: «ИНН …, КПП …, ОГРН …») / `_ADDRESS` / `_EMAIL` / `_PHONE` / `_SITE` — **fill them in production**; without them the text names only the project and its Telegram. Bump `LEAD_CONSENT_VERSION` with every change of the text. Deploy the backend together with the v2 landing: the v1 form sends no `consent` and would fall back to its Telegram link.

SEO rules kept on purpose:
- **No automatic language redirect** (the v1 root redirected by `navigator.language`; Googlebot renders with `en-US` and got sent to `/en/`). Languages are plain `<a hreflang>` links.
- **No `aggregateRating`/reviews in JSON-LD** until there are real, visible reviews — invented ratings get a manual action.
- **Яндекс.Метрика** counter `115152122` (webvisor, clickmap, trackLinks) runs **only on `*.ai-sekretar24.ru`** and **only after «Принять»** in the cookie banner (`localStorage.cookie_ok`: `1` accepted, `0` declined) — local previews send nothing, and there is no `<noscript>` pixel. Goals (JavaScript events, create them in the Metrika UI under these ids): `demo`, `signup`, `login`, `download` (GitHub repo), `apk`, `telegram` (t.me/shaerware), `lead` (form sent successfully). Lead-form inputs carry `ym-disable-keys`, so webvisor does not record names/phones; the privacy policy (`modules/admin/router_legal.py`) mentions Metrika, cookies and lead data. GA4 and Search Console / Вебмастер verification: placeholders in the template `<head>`.

Navigation: below 1100px the links fold into a burger menu (`#burger` → `#mnav`, closes on a link, Esc or widening the window), which also carries «Войти» and «Демо».

Theme: one button cycles light → dark → night-eyes and shares `localStorage.admin_theme` with the admin panel. Links: «Войти» `/admin/#/login`, «Регистрация» `/admin/#/login?signup=1` (needs `SELF_SIGNUP_ENABLED=1`), «Демо» `/admin/#/demo` (router guard logs in as admin/admin → offline demo, no login page). Lead form → `POST /widget/lead`, fallback link `t.me/shaerware`.

**Chat widget**: the v2 template injects the secretary widget (instance `ai-sekretar24`) at runtime — not during the `file:` prerender, so the built HTML holds no widget markup. On `*.ai-sekretar24.ru` it loads `/local/widget.js?instance=ai-sekretar24` (nginx proxies `/local/` to the workstation through the reverse tunnel and falls back to the prod `/widget.js`, see [deployment](deployment.md)); anywhere else it loads `/widget.js?instance=ai-sekretar24&api=self`. `api=self` makes `GET /widget.js` ignore the instance's `tunnel_url` (it points at the public `/local` route) and send the chat to the host that served the script. For a local preview add `localhost` to the instance's `allowed_domains`. The root element gets `.has-w`, which lifts the cookie banner above the widget button on narrow screens.

**Local preview**: `LANDING_DIR=site/v2` in `.env` makes the orchestrator serve `/` (browsers only — `Accept: text/html`; API clients still get JSON), `/en/`, `/kk/`, `/img/*` and the files above (explicit routes in `modules/core/router_health.py`, with a landing-specific CSP; `SecurityHeadersMiddleware` keeps a CSP a route already set). A browser that hits an unknown path gets `404.html` (`landing_http_exception_handler`, registered in `orchestrator.py`; `/admin`, `/v1`, `/widget`, `/webhooks` and non-HTML clients keep the JSON 404). Unset in production — nginx serves the landing there.

**Production** (since 2026-12-17): `deploy.sh` copies `site/v2/` (without `src/`) to the nginx root `/var/www/landing-ai-sekretar24/` with `--delete`. nginx (`/etc/nginx/sites-enabled/ai-sekretar24`) serves it with `try_files` (so `/en/`, `/kk/`, `/img/` need no extra locations), has `error_page 404 /404.html`, and proxies `/privacy-policy`, `/terms` and `/consent` to `127.0.0.1:8002`. The operator's details (`LEGAL_OPERATOR_*`) live in prod `/opt/ai-secretary/.env`. The v1 files in `site/` are no longer deployed.
