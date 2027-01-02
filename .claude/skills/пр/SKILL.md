---
name: пр
description: PR + merge + deploy + wiki + close issues — всё одной командой
---

# Скилл «пр» — полный цикл: PR → Merge → Deploy → Wiki

Выполни полный цикл выпуска изменений. Работай автономно, спрашивай только если что-то критически неясно.

## Контекст

Репо: `ShaerWare/AI_Secretary_System`
Ветка main защищена (branch protection, 3 CI checks).
Прод (с 2026-12-24): ВМ Яндекс Облака `yc-user@89.169.155.130` (`ssh prod`), root через `sudo`, код в `/opt/ai-secretary`.
Деплой: `sudo bash /opt/ai-secretary/deploy.sh` на ВМ. Скилл запускается с локалки — всё серверное идёт через ssh.
SSH только через физический аплинк (через VPN happ-xray ssh виснет на banner exchange):
```
IF=$(ip route show default | grep -v -e 'dev happ-xray' -e 'dev tailscale' | awk '{print $5; exit}')
PROD="ssh -B $IF yc-user@89.169.155.130"
```
Проверяй код возврата самого ssh, а не пайпа с `| tail` — таймаут ssh выглядит как тихий успех.
Wiki: `ShaerWare/AI_Secretary_System.wiki` (git-based, push напрямую).

## Шаги

### 1. Разведка

```
git status --short
git branch --show-current
git log --oneline -5
git diff --stat
gh issue list --state open --limit 30
```

Определи:
- Какие файлы изменены
- На какой ветке мы (main или feature)
- Какие open issues связаны с изменениями
- **Затронуто ли мобильное приложение** (`mobile/**`, `mobile/android/**`, `mobile/src/**`). Если да — включается полный мобильный цикл (см. шаг 7.5: bump версии, build APK, GitHub Release, обновление ссылок в `LoginView.vue` + `README.md` + wiki, FCM-пуши). Чисто backend-изменения, не влияющие на mobile API контракт, не требуют пересборки APK.
- **Затронут ли сайт** (`site/v2/**`) и **есть ли новые страницы** — `git diff --name-only --diff-filter=A main...HEAD -- site/v2 | grep index.html` (плюс незакоммиченные новые `site/v2/src/pages/**`). Новые страницы → SEO-чек-лист в шаге 2; любой изменённый сайт → отправка в Яндекс в шаге 7.6.

### 2. Обнови документацию проекта (ОБЯЗАТЕЛЬНО)

Прочитай текущие изменения (`git diff`, `git diff --cached`, `git log`) и обнови документацию **до коммита**, чтобы docs шли в том же PR.

**`CLAUDE.md`** (в корне репо) — карта проекта; детали — в `docs/arch/*.md`, по файлу на тему. Обнови если:
- Добавлены новые роуты, страницы, views
- Добавлены новые API-эндпоинты, сервисы, модули
- Изменена структура БД (новые таблицы, колонки)
- Добавлены новые компоненты с нетривиальной логикой
- Изменены паттерны, конвенции, архитектурные решения
- Добавлены новые stores, composables, плагины
- Изменена конфигурация сборки, деплоя, CI

**`docs/arch/deployment.md`** — устройство прода. Обнови если:
- Изменились пути деплоя, скрипты, systemd-сервисы, nginx
- Добавлены новые серверные утилиты или конфиги, новый внешний API (если он заблокирован из РФ — домен надо добавить в egress-прокси на ВМ, см. deployment.md «Geo-blocking»)

**Что обновлять:**
- Добавь новые сущности в соответствующие секции (роуты, stores, API и т.д.)
- Убери устаревшие упоминания если что-то удалено/переименовано
- НЕ раздувай документацию — только факты, которые помогают ориентироваться в коде

**Если ничего из перечисленного не изменилось** (чистый багфикс, стилевые правки, мелкий рефакторинг) — пропусти, но осознанно: проверь и убедись что docs актуальны.

**Коллекция «Секретарь24»** (база знаний ассистентов о проекте, `modules/knowledge/project_kb_service.py`) собирается сама из файлов под git: вики, docs, код, русские страницы сайта. Руками её не правь — обновляй источники. Если в PR есть **новые** файлы, проверь, что нужные в неё попадут:
```
{ git diff --name-only --diff-filter=A origin/main; git ls-files -o --exclude-standard; } | venv/bin/python -c "
import sys; from modules.knowledge.project_kb_service import classify
for p in sys.stdin.read().split(chr(10)):
    if p: print(classify(p) or 'НЕ ПОПАДЁТ', p)"
```
«НЕ ПОПАДЁТ» — норма для тестов, переводов, картинок, собранного HTML, `docs/seo/`. Если же это новый раздел проекта, о котором ассистент должен знать (новая папка с документацией, новый вид страниц), расширь `classify()` / `EXCLUDE_PREFIXES` и тест `tests/unit/test_project_kb.py` в этом же PR. Секреты и данные клиентов в коллекцию не добавляй.

**Если есть новые страницы сайта** (флаг из шага 1) — каждая проходит SEO-чек-лист **до коммита** (подробности — [docs/arch/landing.md](docs/arch/landing.md), раздел Solution pages):
- ключевые фразы — из Вордстата (`docs/seo/wordstat-*.tsv`, при необходимости досбор `docs/seo/tools/wordstat.py`); у страницы своя интенция и свои ключи, она не перебивает соседние страницы (коммерческая ↔ информационная);
- `title` ≤ 70 символов с главным ключом в начале, `description` ≤ 160, `<h1>` (`name`) с ключом; новые ключи **добавляются** к существующим, а не вытесняют их («локальный», «корпоративный», «на своём сервере», self-hosted, on-premise);
- первый абзац прямо отвечает на запрос (определение / суть) — так страницу цитируют Google AI Overviews и Яндекс Нейро;
- последний раздел — «Частые вопросы» (`### вопрос` + ответ) → FAQPage JSON-LD, 4–6 вопросов из реальных запросов;
- все три языка (ru/en/kk); slug в `PAGES` (`scripts/build_pages.py`) и `SOLUTION_PAGES` (`modules/core/router_health.py`); ссылка в подвале шаблона (ключ `sl*` во всех трёх словарях); строка в `site/v2/llms.txt` и `llms-full.txt`; ссылки на новую страницу хотя бы с одной соседней страницы и с неё на 2–4 соседние;
- утверждения сверены с кодом (страница обещает только то, что продукт делает), никаких выдуманных цифр;
- после `build_landing.py` → `build_pages.py` → `build_docs.py` проверь собранный HTML: title/description/canonical/hreflang, число вопросов в FAQPage, адрес есть в `sitemap-pages.xml`, на ширине 390 px страница не уезжает вбок.

**Если затронуто мобильное приложение** (флаг из шага 1) — обнови ВСЕ ссылки на APK в одном коммите:
- `mobile/android/app/build.gradle`: подними `versionCode` (на 1) и `versionName` (на патч/минор)
- `admin/src/views/LoginView.vue`: `mobileApkUrl` → `https://github.com/ShaerWare/AI_Secretary_System/releases/latest/download/ai-secretary-<NEW_VERSION>.apk`
- `README.md`: бейдж и блок «📱 ai-secretary-X.Y.apk» — поменяй на новую версию (и тег `mobile-vX.Y` в URL, и имя файла, и команду `adb install`)
- Если изменились screens/UX/permissions — обнови соответствующую страницу wiki (см. шаг 9: «Mobile App.md» / `Home.md`)

### 3. Коммит

Если есть незакоммиченные изменения:
- `git add` только нужные файлы (не .env, не credentials)
- Если на main — создай feature branch: `git checkout -b feat/описание` или `fix/описание`
- Коммит с описательным сообщением + `## NEWS` секция в теле:

```
git commit -m "$(cat <<'EOF'
feat/fix: краткое описание

Детальное описание изменений.

## NEWS

🎉 **Заголовок новости для пользователей**

Описание фичи простым языком, 2-4 предложения.
Что нового, какая польза для пользователя.
Используй эмодзи для привлечения внимания.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
EOF
)"
```

**Правила для NEWS:**
- Пиши НА РУССКОМ, живым человеческим языком
- Объясни пользу для конечного пользователя, не технические детали
- 2-4 предложения, как пост в Telegram-канале
- Начинай с эмодзи + жирного заголовка
- **Если затронуто мобильное приложение** — в конце NEWS-блока добавь markdown-кнопку со ссылкой на скачивание новой APK в формате:
  `[📲 Скачать обновление](https://github.com/ShaerWare/AI_Secretary_System/releases/latest/download/ai-secretary-<NEW_VERSION>.apk)`
  и одну строку про то, что нужно установить новую версию. FCM-пуш отрендерит body как plain text, но в Telegram-канале и в админке кнопка будет кликабельна. (Сами FCM-пуши с этим текстом разлетятся автоматически после merge — см. шаг 7.5.)

### 4. Push + PR

```
git push -u origin <ветка>
```

Создай PR через `gh pr create`:
- `--title` — короткий (до 70 символов)
- `--body` содержит:
  - `## Summary` — буллеты с изменениями
  - `Closes #N` для каждого решённого issue (закроет при мердже)
  - `Relates to #N` если issue не полностью решается
  - `## NEWS` — та же секция из коммита (Telegram бот парсит PR body)
  - `## Test plan` — чеклист проверки
  - `🤖 Generated with [Claude Code](https://claude.com/claude-code)`

### 5. CI + Merge

```
gh pr checks <PR_NUMBER> --watch
gh pr merge <PR_NUMBER> --merge --admin
```

Дождись всех 3 чекоов (lint-backend, lint-frontend, security). Потом мерджи.

### 6. Вернись на main

```
git checkout main
OLD=$(git rev-parse HEAD)          # запомни: нужен в шаге 7.6
git pull origin main
NEW=$(git rev-parse HEAD)
```

Удали feature branch:
```
git branch -D <ветка>
git push origin --delete <ветка>
```

### 7. Deploy production

```
$PROD "sudo bash /opt/ai-secretary/deploy.sh"; echo "ssh exit: $?"
```

`deploy.sh` (flock, лог `/var/log/ai-secretary-deploy.log`): `git reset --hard origin/main` → pip → сборка админки с пустым `VITE_DEMO_MODE` и проверкой base path → копия лендинга `site/v2/` в `/var/www/landing-ai-sekretar24/` → `systemctl restart ai-secretary` → ждёт `/health`. Падение до рестарта оставляет работающую версию. Только бэкенд: `sudo DEPLOY_SKIP_ADMIN=1 bash /opt/ai-secretary/deploy.sh`. Админку nginx не раздаёт — её отдаёт сам оркестратор из `admin/dist/`.

Если изменения включают миграции Alembic:
```
$PROD "cd /opt/ai-secretary && sudo venv/bin/alembic upgrade head && sudo systemctl restart ai-secretary"
```

Проверка, что собран прод, а не демо:
```
$PROD "grep -o 'src=\"[^\"]*index-[^\"]*\.js\"' /opt/ai-secretary/admin/dist/index.html"
```
Должно быть `/admin/assets/...`. Если `/full/` или `/cloud/` — СТОП, это демо-билд.

**Не проверяй демо-режим через `grep setupDemoInterceptor`**: демо-модуль
подключается ленивым `import("./demo/index")`, поэтому его имя попадает в бандл
ЛЮБОГО прод-билда и такой grep всегда даёт ложное срабатывание. Отличает демо
именно base path: прод собирается с `/admin/`, демо — с `/full/` или `/cloud/`.
Гейт в коде — `import.meta.env.VITE_DEMO_MODE === "true"`
([admin/src/api/client.ts](admin/src/api/client.ts)); в прод-бандле рядом с
динамическим импортом стоит `demoReady = null`.

**После рестарта не опрашивай `/health`** — ВМ медленная (старт ~2 мин), а `/health` гоняет `PRAGMA integrity_check` с таймаутом 5 с; его отмена ломает общее соединение с БД, и фоновые задачи падают с «Cannot operate on a closed database». Проверь журнал, когда старт закончится:
```
$PROD "sudo journalctl -u ai-secretary --since '-5 min' | grep -iE 'closed database|Traceback|startup complete' | tail -20"
```
Если есть «closed database» — `sudo systemctl restart ai-secretary` ещё раз и больше не трогать `/health`, пока не стартует. Внешняя проверка: `curl -s -o /dev/null -w '%{http_code}' https://admin.ai-sekretar24.ru/admin/` → 200.

### 7.5. Мобильное приложение: сборка APK + GitHub Release + пуши (только если затронут `mobile/**`)

Этот шаг выполняется ТОЛЬКО когда из шага 1 поднят флаг «затронуто мобильное приложение». Иначе — пропусти.

**a) Собрать APK локально (на машине с GPU/dev — на сервере Android SDK нет):**

```bash
cd /home/shaerware/Documents/AI_Secretary_System/mobile
npm ci
npm run build
npx cap sync android
cd android
./gradlew assembleRelease   # либо assembleDebug если релизный keystore не настроен
```

APK появится в `mobile/android/app/build/outputs/apk/release/app-release.apk` (или `debug/app-debug.apk`). Переименуй в `ai-secretary-<NEW_VERSION>.apk` (версия должна совпадать со значением `versionName` из `mobile/android/app/build.gradle`, поднятым в шаге 2).

Если build упал — починить и пересобрать; не выкатывай старую APK как новую версию.

**b) Создать GitHub Release с тегом `mobile-v<NEW_VERSION>`:**

```bash
cd /home/shaerware/Documents/AI_Secretary_System
gh release create mobile-v<NEW_VERSION> \
  /path/to/ai-secretary-<NEW_VERSION>.apk \
  --title "Mobile v<NEW_VERSION>" \
  --notes "$(cat <<'EOF'
## Что нового
<скопируй сюда блок NEWS из коммита/PR — без эмодзи-заголовка лишний раз>

## Установка
Скачай APK по ссылке ниже, открой на Android-устройстве, разреши установку из неизвестных источников, обнови приложение.

📲 [Скачать ai-secretary-<NEW_VERSION>.apk](https://github.com/ShaerWare/AI_Secretary_System/releases/download/mobile-v<NEW_VERSION>/ai-secretary-<NEW_VERSION>.apk)
EOF
)"
```

**Важно:** ссылка `releases/latest/download/ai-secretary-<NEW_VERSION>.apk` (которую мы прописали в `LoginView.vue` на шаге 2) работает ТОЛЬКО если этот релиз помечен как latest — `gh release create` без `--prerelease` делает это по умолчанию. Если релиз был случайно помечен как pre-release — `gh release edit mobile-v<NEW_VERSION> --latest`.

**c) Обновить env с актуальной версией для эндпоинта `GET /admin/mobile/version`** (мобилка опрашивает его на старте и показывает баннер обновления):

```bash
# на проде:
$PROD "
  sudo sed -i 's/^MOBILE_LATEST_VERSION_NAME=.*/MOBILE_LATEST_VERSION_NAME=<NEW_VERSION>/;
          s/^MOBILE_LATEST_VERSION_CODE=.*/MOBILE_LATEST_VERSION_CODE=<NEW_VERSION_CODE>/;
          s|^MOBILE_LATEST_APK_URL=.*|MOBILE_LATEST_APK_URL=https://github.com/ShaerWare/AI_Secretary_System/releases/download/mobile-v<NEW_VERSION>/ai-secretary-<NEW_VERSION>.apk|' \
    /opt/ai-secretary/.env
  sudo systemctl restart ai-secretary
"
```

Если переменных в `.env` ещё нет — допиши их в конец файла (см. `modules/channels/mobile/router.py:get_latest_version` для дефолтов).

**d) FCM-пуши пользователям.**

При merge PR с секцией `## NEWS` GitHub-webhook автоматически разсылает пуш всем подписанным мобильным устройствам (см. `modules/admin/router_github_webhook.py` + `project_mobile_push.md`). Текст NEWS должен ВКЛЮЧАТЬ ссылку-кнопку на скачивание (правило из шага 3) — тогда пуш сам по себе является «нажми → скачай → установи → обнови».

Проверь, что пуши ушли:

```bash
$PROD "sudo journalctl -u ai-secretary -n 200 | grep -i 'fcm\\|push' | tail -30"
# или вручную (порт 8002 наружу закрыт — через публичный домен):
curl -s https://admin.ai-sekretar24.ru/admin/mobile/push/status -H "Authorization: Bearer $TOKEN"
# fcm_enabled должно быть true, total_tokens — число подписанных устройств
```

**На ВМ FCM пока не работает**: `firebase-service-account.json` не перенесён (с переезда 2026-08 его нет). Пока файл не положат, этот шаг — только ручная проверка.

Если `fcm_enabled=false` или пушей не было — проверь `/opt/ai-secretary/firebase-service-account.json` и row в `bot_github_configs` (см. `project_mobile_push.md`, шаги 1–3).

**e) Дополнительно (если автоматика подвела) — ручной broadcast:**

```bash
curl -X POST https://admin.ai-sekretar24.ru/admin/mobile/push/test \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"to_all":true,"title":"Доступно обновление AI-Секретаря","body":"Новая версия <NEW_VERSION>. Скачай и установи: https://github.com/ShaerWare/AI_Secretary_System/releases/latest/download/ai-secretary-<NEW_VERSION>.apk"}'
```

### 7.6. Отдать страницы сайта в Яндекс на индексацию (если менялся `site/v2/**`)

Сразу после успешного деплоя, автоматически, без вопросов:

```
venv/bin/python docs/seo/tools/reindex.py --git-range $OLD..$NEW
```

Скрипт сам выбирает адреса: **новые страницы** (новые `site/v2/**/index.html`) и страницы, у которых **менялся исходный текст** (`site/v2/src/index.html` → главные ru/en/kk, `src/pages/<lang>/<slug>.md`, переводы `src/docs/<lang>/*.md`). Страницы, пересобранные только из-за подвала, не отправляются, чтобы не тратить квоту. Отправка двумя каналами:
- **IndexNow** (Яндекс + Bing) — всегда; ключ — публичный файл `site/v2/<32 hex>.txt`, поэтому запускать только **после** деплоя;
- **Вебмастер «Переобход страниц»** — если на машине есть залогиненный профиль `.wordstat/profile` (локалка); лимит 150 в день, остаток уходит в `.wordstat/reindex_tomorrow.txt` и отправляется первым при следующем запуске.

Отправленное за последние 7 дней пропускается (журнал `.wordstat/reindex_sent.tsv`). Код возврата 1 — какой-то канал отказал: 403 от IndexNow = ключ ещё не доступен на сайте (проверь `curl https://ai-sekretar24.ru/<key>.txt`), «profile is logged out» = войти в Яндекс заново (`docs/seo/README.md`). Деплой из-за этого не откатывать — отметить в отчёте.

Если в шаге 9 был отдельный PR с документацией — после его деплоя запусти скрипт ещё раз с его диапазоном коммитов. Google так не умеет: новые страницы он находит по `sitemap-pages.xml` / `sitemap-docs.xml`; важные — попроси пользователя отправить вручную в Search Console («Проверка URL»).

### 7.7. Проверь, что коллекция «Секретарь24» обновилась (ОБЯЗАТЕЛЬНО)

Задача `project-kb-sync` пересобирает её сама: первый раз через ~150 с после старта, дальше каждые 15 минут. Убедись, что она собрана из нового коммита (между шагами 7 и 9 времени обычно хватает; не раньше чем через 5 минут после рестарта):
```
$PROD "sudo grep -m1 '^Коммит' /opt/ai-secretary/data/project-kb/project-state.md"; git rev-parse --short $NEW
grep -m1 '^Коммит' data/project-kb/project-state.md      # локалка: берёт тот же checkout после git pull, до 15 минут
```
- Хеши совпали — готово. Нет — подожди ещё 15 минут и проверь журнал: `$PROD "sudo journalctl -u ai-secretary --since '-30 min' | grep project-kb"`. Ускорить: кнопка «Обновить вики и код» (Обучение → Cloud AI → Коллекции).
- Менялся сам `project_kb_service.py` — на локалке новая логика заработает только после перезапуска оркестратора: скажи об этом пользователю, сам не перезапускай.
- Файла на сервере нет — коллекция там не создана (`scripts/migrate_project_kb.py`): отметь в отчёте, деплой не откатывай.
- Был отдельный PR с документацией (шаг 9) — повтори проверку после его деплоя.

### 8. Deploy demo

Офлайн-демо `demo.ai-sekretar24.ru` (`/var/www/demo-ai-sekretar24/{full,cloud}` на ВМ) скрипта деплоя не имеет — пересобирай только если менялись демо-моки (`admin/src/api/demo/**`) или заметно поменялся UI. Порядок (на ВМ, в `/opt/ai-secretary/admin`): `VITE_BASE_PATH=/full/ npm run build -- --mode demo` → `sudo rsync -a --delete dist/ /var/www/demo-ai-sekretar24/full/`, то же с `/cloud/` и `--mode demo-web`, затем **обязательно** пересобрать прод-админку (`VITE_DEMO_MODE= npm run build`) — демо-сборка перезаписывает `admin/dist`. Иначе пропусти и отметь в отчёте.

### 9. Обнови Wiki (если нужно)

Если изменения затрагивают UI, новые фичи, новые страницы — обнови wiki:

```
cd /tmp && rm -rf wiki-update
git clone https://github.com/ShaerWare/AI_Secretary_System.wiki.git wiki-update
```

Обнови нужные .md файлы в `/tmp/wiki-update/`:
- Новая фича → обнови соответствующую страницу (Chat.md, Widget.md, etc.)
- Новая страница → создай файл + добавь в `_Sidebar.md`
- Home.md → обнови список фич если добавилась крупная
- **Если затронуто мобильное приложение** (флаг из шага 1) — ОБЯЗАТЕЛЬНО:
  - Найди страницу про мобилку (`Mobile-App.md`, `Mobile.md` или аналог; если её нет — создай и добавь в `_Sidebar.md`)
  - Обнови блок «Текущая версия»: номер `versionName`/`versionCode`, дату релиза
  - Обнови прямую ссылку на APK на `https://github.com/ShaerWare/AI_Secretary_System/releases/download/mobile-v<NEW_VERSION>/ai-secretary-<NEW_VERSION>.apk` И добавь markdown-кнопку «📲 Скачать ai-secretary-<NEW_VERSION>.apk»
  - Опиши, что нового в этой версии (можно скопировать из NEWS), укажи что старая версия устарела и обновление обязательно
  - Если изменились permissions/системные требования/процесс установки — обнови соответствующие секции

```
cd /tmp/wiki-update
git add -A
git commit -m "docs: описание изменений в wiki"
git push
rm -rf /tmp/wiki-update
```

**Документация на сайте — сразу на всех трёх языках (ОБЯЗАТЕЛЬНО, если менялась вики).**
Сайт `ai-sekretar24.ru/docs/` (ru), `/en/docs/`, `/kk/docs/` собирается из вики; en/kk — переводы
в `site/v2/src/docs/<lang>/<Page>.md`. Изменённая страница вики делает их устаревшими, а без
`--strict` сборка только предупреждает и выкладывает старый перевод. Поэтому:

1. Пересобери со `--strict` по свежему клону вики:
   ```
   venv/bin/python scripts/build_docs.py --wiki /tmp/wiki-update --strict
   ```
2. Если упало — каждую страницу из списка (stale / нет перевода) обнови **и на en, и на kk** по
   правилам `site/v2/src/docs/TRANSLATING.md` (там же термины, формат, проверки; удобно —
   по агенту на язык, передать ему этот файл и список страниц). Новая страница вики → ещё
   `PAGES`/`DESCS` в `build_docs.py`.
3. `venv/bin/python scripts/build_docs.py --wiki /tmp/wiki-update --stamp <Page …>`, затем снова
   `--strict` — до чистого прохода.
4. Переводы + собранные `site/v2/docs/`, `site/v2/{en,kk}/docs/`, `site/v2/sitemap-docs.xml` — в
   этот же PR, если он ещё не смерджен; иначе отдельным PR + деплой **в этом же запуске `/пр`**.
   Не оставляй en/kk отстающими «на потом».

Чтобы обойтись одним PR, правь вики до коммита (шаг 2), а пуш в вики делай после мерджа.

**Пропусти этот шаг если изменения мелкие (багфикс, рефакторинг, стилевые правки)** — НО для мобильного релиза wiki обновляется всегда (страница с APK-ссылкой должна указывать на актуальную версию).

### 10. Закрой issues

Проверь что issues закрылись автоматически (через `Closes #N` в PR):
```
gh issue view <N> --json state -q '.state'
```

Если issue не закрылось — закрой вручную:
```
gh issue close <N> --comment "Done in PR #<PR_NUMBER>"
```

### 11. Финальный отчёт

Выведи пользователю:
- Номер PR и ссылку
- Какие issues закрыты
- Статус деплоя (production + demo)
- Обновлена ли wiki
- Обновилась ли коллекция «Секретарь24» (коммит на проде и на локалке, шаг 7.7)
- Ссылку на NEWS (если была) для проверки в Telegram
- **Если менялся сайт**: какие адреса ушли в Яндекс (IndexNow / Вебмастер), что отложено на завтра, и какие новые страницы стоит вручную отправить в Google Search Console
- **Если был мобильный релиз** (выполнялся шаг 7.5):
  - Новая версия (`versionName` + `versionCode`)
  - Ссылку на GitHub Release `mobile-v<NEW_VERSION>` и прямую ссылку на APK
  - Сколько устройств получили FCM-пуш (`delivered: N` из `/admin/mobile/push/status` или ручного `/admin/mobile/push/test`)
  - Подтверждение, что `LoginView.vue`, `README.md` и wiki-страница про мобилку указывают на новую версию
