<!--
source: c92b3e8ddd2a
name: API анықтамалығы
title: ЖИ-хатшының REST API: мысалдары бар анықтамалық — Секретарь24
description: Секретарь24 REST API бойынша толық құжаттама: аутентификация, OpenAI-үйлесімді эндпоинттер, TTS, STT, чат, RBAC, сұрау және жауап мысалдары.
-->
# API анықтамалығы

Секретарь24 REST API бойынша сұрау және жауап мысалдары бар толық құжаттама.

## Аутентификация

### Токен алу

```bash
POST /admin/auth/login
Content-Type: application/json

{
  "username": "admin",
  "password": "admin"
}
```

**Жауап:**
```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "token_type": "bearer",
  "expires_in": 86400
}
```

Жүйеге кірген кезде IP-мекенжай мен User-Agent жазылатын серверлік сессия жасалады. Токен әр сұрау кезінде тексерілетін `jti` (сессияның бірегей ID) қамтиды.

Құпиясөздер **bcrypt** арқылы хэштеледі. Ескі SHA-256 хэштері сәтті кіру кезінде автоматты түрде қайта хэштеледі (lazy-rehash).

### Токенді пайдалану

Барлық қорғалған эндпоинттер үшін JWT токенді `Authorization` тақырыбына қосыңыз:

```bash
GET /admin/auth/me
Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
```

## Аутентификация эндпоинттері

| Әдіс | Эндпоинт | Сипаттамасы |
|-------|----------|----------|
| POST | `/admin/auth/login` | Кіру (JWT алу + сессия жасау) |
| GET | `/admin/auth/me` | Ағымдағы пайдаланушы |
| GET | `/admin/auth/status` | Аутентификация күйі |
| GET | `/admin/auth/profile` | Пайдаланушы профилі |
| PUT | `/admin/auth/profile` | Профильді жаңарту |
| POST | `/admin/auth/change-password` | Құпиясөзді ауыстыру (барлық сессияларды кері қайтару + жаңа токен, rate-limit) |
| GET | `/admin/auth/sessions` | Ағымдағы пайдаланушының белсенді сессиялар тізімі |
| DELETE | `/admin/auth/sessions/{jti}` | Нақты сессияны кері қайтару |
| GET | `/admin/auth/permissions` | Ағымдағы пайдаланушының тиімді құқықтары |
| GET | `/admin/auth/signup/config` | Жария: өздігінен тіркелу ашық па (`SELF_SIGNUP_ENABLED`) |
| POST | `/admin/auth/signup/challenge` | Жария: тіркелу және қалпына келтіру формаларына арналған proof-of-work тапсырмасы |
| POST | `/admin/auth/register` | Жария: тіркелу (логин + құпиясөз), JWT мен қалпына келтіруге арналған 12 сөзді қайтарады |
| POST | `/admin/auth/recover` | Жария: қалпына келтірудің 12 сөзі бойынша жаңа құпиясөз, JWT мен логинді қайтарады |

### Сессияларды басқару

Әр кіру серверлік сессия жасайды. Сессияларды қарауға және кері қайтаруға (revoke) болады. Сессия кері қайтарылғанда токен лезде жарамсыз болады.

#### Белсенді сессиялар тізімі

```bash
GET /admin/auth/sessions
Authorization: Bearer <token>
```

**Жауап:**
```json
[
  {
    "token_jti": "550e8400-e29b-41d4-a716-446655440000",
    "ip_address": "192.168.1.100",
    "user_agent": "Mozilla/5.0 ...",
    "created_at": "2026-02-22T03:00:00",
    "expires_at": "2026-02-23T03:00:00",
    "revoked_at": null
  }
]
```

#### Сессияны кері қайтару

```bash
DELETE /admin/auth/sessions/{jti}
Authorization: Bearer <token>
```

- Қарапайым пайдаланушылар тек өз сессияларын кері қайтара алады
- `users:manage` құқығы бар пайдаланушылар кез келген сессияны кері қайтара алады
- Кері қайтарылғаннан кейін токен 401 қайтарады

**Жауап:** `{"message": "Session revoked"}`

#### Құпиясөзді ауыстыру (жаңартылған әрекет)

Қонақ аккаунтынан басқа кез келген кірген пайдаланушыға қолжетімді. Rate-limit: `RATE_LIMIT_AUTH` (әдепкі `10/minute`).

```bash
POST /admin/auth/change-password
Authorization: Bearer <token>
Content-Type: application/json

{
  "old_password": "current",
  "new_password": "new_secure_password"
}
```

**Жауап:** Барлық бар сессиялар кері қайтарылып, жаңа токен қайтарылады:
```json
{
  "message": "Password updated successfully",
  "access_token": "eyJ...",
  "token_type": "bearer",
  "expires_in": 86400
}
```

#### Сессияларды автоматты кері қайтару

Пайдаланушының барлық белсенді сессиялары мына жағдайларда автоматты түрде кері қайтарылады:
- Құпиясөзді ауыстырғанда (`POST /admin/auth/change-password`)
- Рөлді ауыстырғанда (`manage_users.py set-role` арқылы)
- Аккаунтты өшіргенде (`manage_users.py disable` арқылы)

## OpenAI-үйлесімді эндпоинттер

OpenWebUI және OpenAI API-ді қолдайтын басқа клиенттермен интеграцияға арналған.

### Модельдер тізімі

```bash
GET /v1/models
Authorization: Bearer <token>
```

**Жауап:**
```json
{
  "data": [
    {
      "id": "anna-secretary-vllm",
      "object": "model",
      "created": 1234567890,
      "owned_by": "ai-secretary"
    },
    {
      "id": "marina-secretary-gemini",
      "object": "model",
      "created": 1234567890,
      "owned_by": "ai-secretary"
    }
  ]
}
```

ID пішімі: `{persona}-secretary-{backend}` (мысалы, `anna-secretary-vllm`, `marina-secretary-cloud_1`)

### Дауыстар тізімі

```bash
GET /v1/voices
Authorization: Bearer <token>
```

**Жауап:**
```json
{
  "voices": [
    {"id": "anna_ru", "name": "Анна (Russian)"},
    {"id": "marina_ru", "name": "Марина (Russian)"}
  ]
}
```

### Сөйлеу синтезі (TTS)

```bash
POST /v1/audio/speech
Authorization: Bearer <token>
Content-Type: application/json

{
  "model": "tts-1",
  "input": "Привет, это Анна",
  "voice": "anna_ru"
}
```

**Жауап:** WAV аудиофайлы (audio/wav)

**Ерекшеліктері:**
- Streaming cache optimization қолдауы
- Аудионы автоматты кэштеу

### Чат (streaming)

```bash
POST /v1/chat/completions
Authorization: Bearer <token>
Content-Type: application/json

{
  "model": "anna-secretary-vllm",
  "messages": [
    {"role": "user", "content": "Привет"}
  ],
  "stream": true
}
```

**Жауап (SSE):**
```
data: {"choices":[{"delta":{"content":"Привет"}}]}

data: {"choices":[{"delta":{"content":"!"}}]}

data: [DONE]
```

**Ерекшеліктері:**
- Background TTS synthesis (аудио параллель генерацияланады)
- Non-streaming режимі (stream: false) толық JSON қайтарады

## Негізгі эндпоинттер

### TTS (сөйлеу синтезі)

```bash
POST /tts
Content-Type: application/json

{
  "text": "Привет, это Анна",
  "voice_id": "anna_ru"
}
```

**Жауап:** WAV аудиофайлы

### STT (сөйлеуді тану)

```bash
POST /stt
Content-Type: multipart/form-data

file: <audio.wav>
```

**Жауап:**
```json
{
  "text": "Привет, это Анна"
}
```

### Чат

```bash
POST /chat
Content-Type: application/json

{
  "message": "Привет",
  "persona": "anna"
}
```

**Жауап:**
```json
{
  "response": "Сәлеметсіз бе! Қалай көмектесе аламын?"
}
```

### Қоңырауды өңдеу

```bash
POST /process_call
Content-Type: multipart/form-data

audio: <call.wav>
```

**Жауап:**
```json
{
  "transcription": "Қоңырау мәтіні",
  "response": "Хатшының жауабы",
  "audio_url": "/path/to/response.wav"
}
```

### Контекстті тазалау

```bash
POST /reset_conversation
```

**Жауап:**
```json
{
  "status": "ok",
  "message": "Контекст тазартылды"
}
```

## Health check

```bash
GET /health
```

**Жауап:**
```json
{
  "status": "healthy",
  "services": {
    "tts": "running",
    "stt": "running",
    "llm": "running"
  },
  "database": "connected",
  "llm_backend": "vllm"
}
```

## Kanban (Тапсырмалар)

### Жобалар эндпоинттері (GitHub-байланыс)

| Әдіс | Эндпоинт | Сипаттамасы | Қолжетімділік |
|-------|----------|----------|--------|
| GET | `/admin/kanban/projects` | Барлық жобалар тізімі | kanban:view |
| POST | `/admin/kanban/projects` | Жоба жасау (GitHub-байланыс) | kanban:manage |
| PATCH | `/admin/kanban/projects/{id}` | Жобаны жаңарту | kanban:manage |
| DELETE | `/admin/kanban/projects/{id}` | Жобаны жою | kanban:manage |
| POST | `/admin/kanban/projects/{id}/sync` | GitHub issues толық синхрондау | kanban:edit |

### Тапсырмалар эндпоинттері

| Әдіс | Эндпоинт | Сипаттамасы | Қолжетімділік |
|-------|----------|----------|--------|
| GET | `/admin/kanban/tasks?project_id=N` | Жоба тапсырмаларының тізімі (null = жергілікті) | kanban:view |
| POST | `/admin/kanban/tasks` | Тапсырма жасау (әрқашан draft + private) | kanban:edit |
| PATCH | `/admin/kanban/tasks/{id}` | Тапсырманы жаңарту (+ GitHub-қа push) | kanban:edit |
| DELETE | `/admin/kanban/tasks/{id}` | Тапсырманы жою | kanban:manage |
| POST | `/admin/kanban/reorder` | Мәртебе мен позицияны өзгерту (+ GitHub-қа push) | kanban:edit |

### Тәуелділіктер эндпоинттері

| Әдіс | Эндпоинт | Сипаттамасы | Қолжетімділік |
|-------|----------|----------|--------|
| POST | `/admin/kanban/dependencies` | Тәуелділік қосу (цикл болса 409) | kanban:edit |
| DELETE | `/admin/kanban/dependencies?blocker_id=X&dependent_id=Y` | Тәуелділікті жою | kanban:edit |

### Чеклист эндпоинттері

| Әдіс | Эндпоинт | Сипаттамасы | Қолжетімділік |
|-------|----------|----------|--------|
| POST | `/admin/kanban/tasks/{id}/checklist` | Чеклист тармағын қосу | kanban:edit |
| PATCH | `/admin/kanban/checklist/{item_id}/toggle` | Орындалуын ауыстыру | kanban:edit |
| DELETE | `/admin/kanban/checklist/{item_id}` | Тармақты жою | kanban:edit |

### Жоба жасау

```bash
POST /admin/kanban/projects
Authorization: Bearer <token>
Content-Type: application/json

{
  "name": "AI Secretary",
  "github_owner": "ShaerWare",
  "github_repo": "AI_Secretary_System",
  "github_token": "ghp_xxx...",
  "webhook_secret": "my-secret",
  "label_mapping": {"todo": "status:todo", "in_progress": "status:in_progress", "review": "status:review"},
  "sync_enabled": true
}
```

**Жауап:** `{"project": {...}}` (токен қайтарылмайды, тек `has_token: true/false`)

### GitHub issues синхрондау

```bash
POST /admin/kanban/projects/1/sync
Authorization: Bearer <token>
```

**Жауап:** `{"created": 15, "updated": 3, "total": 18}`

### Тапсырма жасау

```bash
POST /admin/kanban/tasks
Authorization: Bearer <token>
Content-Type: application/json

{
  "title": "Интеграцияны баптау",
  "description": "API қосу",
  "assignee": "admin",
  "due_date": "2026-03-01",
  "tags": ["интеграция", "api"]
}
```

**Жауап:**
```json
{
  "task": {
    "id": 1,
    "title": "Интеграцияны баптау",
    "description": "API қосу",
    "status": "draft",
    "is_private": true,
    "assignee": "admin",
    "created_by": "admin",
    "owner_id": 1,
    "start_date": null,
    "due_date": "2026-03-01",
    "position": 0,
    "tags": ["интеграция", "api"],
    "project_id": null,
    "github_issue_number": null,
    "checklist": [],
    "blockers": [],
    "dependents": [],
    "created": "2026-02-21T00:00:00",
    "updated": "2026-02-21T00:00:00"
  }
}
```

### Тапсырманы жаңарту

```bash
PATCH /admin/kanban/tasks/1
Authorization: Bearer <token>
Content-Type: application/json

{
  "status": "in_progress",
  "assignee": "admin"
}
```

Мәртебе `draft`-тан кез келген басқасына ауысқанда тапсырма автоматты түрде жария болады (`is_private: false`). GitHub-қа байланған тапсырмалар үшін мәртебе GitHub-та да жаңартылады (лейблдер + open/close).

### Тапсырмаларға иелік (owner_id)

PR #424-тен бастап тапсырмалар қолжетімділікті бақылау үшін `owner_id` (INT FK → `users.id`) пайдаланады:

- **Жергілікті тапсырмалар:** `owner_id` = жасаушының ID, `created_by` = username (аудит)
- **GitHub-тапсырмалар:** `owner_id = null`, `created_by` = GitHub username
- **Көрінуі:** non-admin `owner_id == user.id` тапсырмаларын + жария, draft емес тапсырмаларды көреді
- **Өңдеу:** non-admin тек `owner_id == user.id` тапсырмаларын өңдей алады
- **Тәуелділіктер:** басқа пайдаланушының жеке тапсырмасына тәуелді болуға болмайды (`owner_id` бойынша тексеріледі)

### Тәуелділік қосу

```bash
POST /admin/kanban/dependencies
Authorization: Bearer <token>
Content-Type: application/json

{
  "blocker_id": 1,
  "dependent_id": 2
}
```

Тәуелділік цикл жасаса немесе мақсатты тапсырма жеке болса, **409** қайтарады.

## Legal / Consent (Келісімдер)

### Жария эндпоинттер (авторизациясыз)

Виджеттер, Telegram-боттар, сыртқы клиенттер шақырады. Жолдары `/admin/`-сіз (PR #420).

| Әдіс | Эндпоинт | Сипаттамасы |
|-------|----------|----------|
| GET | `/privacy-policy?lang=ru` | Құпиялылық саясаты беті (HTML) |
| GET | `/terms?lang=ru` | Пайдалану шарттары беті (HTML) |
| GET | `/consent?lang=ru` | Лендингтегі өтінім формасы үшін дербес деректерді өңдеуге келісім (HTML) |
| GET | `/consent-types` | Келісім түрлерінің тізімі |
| POST | `/legal/consents/grant` | Келісім беру (user_id, user_type, consent_type) |
| POST | `/legal/consents/grant-bulk` | Бірнеше келісім беру (consent_types[]) |
| POST | `/legal/consents/grant-required` | Барлық міндетті келісімдерді беру |

### Қорғалған эндпоинттер (JWT қажет)

| Әдіс | Эндпоинт | Қолжетімділік | Сипаттамасы |
|-------|----------|--------|----------|
| GET | `/admin/legal/consents/{user_id}` | `settings:manage` | Пайдаланушының барлық келісімдері |
| GET | `/admin/legal/consents/check/{user_id}` | `settings:view` | Міндетті келісімдерді тексеру |
| POST | `/admin/legal/consents/revoke` | `settings:manage` | Келісімді кері қайтарып алу |
| GET | `/admin/legal/stats` | `settings:manage` | Келісімдер статистикасы |
| POST | `/admin/legal/gdpr/delete` | `settings:manage` | Пайдаланушы деректерін жою (GDPR) |

#### GDPR бойынша деректерді жою — `POST /admin/legal/gdpr/delete`

Пайдаланушы деректерін каскадты толық жою/анонимдеу. Екі режим:

**1-режим — Admin user** (`user_id` бойынша):
```json
POST /admin/legal/gdpr/delete
Authorization: Bearer <token>

{
  "user_id": 42,
  "confirm": true
}
```

**2-режим — External contact** (`provider` + `provider_uid` бойынша):
```json
POST /admin/legal/gdpr/delete
Authorization: Bearer <token>

{
  "provider": "telegram",
  "provider_uid": "123456789",
  "confirm": true
}
```

**Жауап:**
```json
{
  "status": "deleted",
  "report": {
    "user_sessions": 3,
    "chat_sessions": 12,
    "claude_code_sessions": 1,
    "user_consents": 2,
    "bot_instances_nullified": 1,
    "widget_instances_nullified": 2,
    "audit_log_anonymized": 45,
    "usage_log_anonymized": 128
  }
}
```

**Валидация:**
- `confirm: true` міндетті
- Ағымдағы пайдаланушының деректерін жоюға болмайды (403)
- `user_id` **немесе** `provider`+`provider_uid` көрсетіңіз, екеуін бірге емес (400)
- `provider` рұқсат етілген мәндері: `telegram`, `whatsapp`, `widget`

**Режимдер бойынша әрекеттер:**
- Admin: сессияларды/чаттарды DELETE, ресурстарға иелікті SET NULL, логтарды ANONYMIZE
- Contact: профильдерді/жазылымдарды/оқиғаларды/сессияларды DELETE, төлемдер/логтарды ANONYMIZE

## URL үлгілері

### Ресурстар CRUD

| Үлгі | Сипаттамасы | Мысал |
|---------|----------|--------|
| `GET /admin/{resource}` | Барлығының тізімі | `/admin/chat/sessions` |
| `POST /admin/{resource}` | Жаңасын жасау | `/admin/telegram/bots` |
| `GET /admin/{resource}/{id}` | Біреуін алу | `/admin/telegram/bots/123` |
| `PUT /admin/{resource}/{id}` | Жаңарту | `/admin/telegram/bots/123` |
| `DELETE /admin/{resource}/{id}` | Жою | `/admin/telegram/bots/123` |

### Ресурстармен әрекеттер

| Үлгі | Сипаттамасы | Мысал |
|---------|----------|--------|
| `POST /admin/{resource}/{id}/action` | Әрекетті орындау | `/admin/telegram/bots/123/start` |

**Әрекеттер мысалдары:**
- `/admin/telegram/bots/{id}/start` — ботты іске қосу
- `/admin/telegram/bots/{id}/stop` — ботты тоқтату
- `/admin/telegram/bots/{id}/test` — сынақ хабары

### SSE streaming

| Үлгі | Сипаттамасы | Мысал |
|---------|----------|--------|
| `GET /admin/{resource}/stream` | Server-Sent Events | `/admin/monitor/gpu/stream` |

**SSE пішімі:**
```
data: {"message": "chunk"}\n\n
data: [DONE]\n\n
```

Барлық SSE эндпоинттері JWT авторизациясын талап етеді (PR #420). Frontend `Authorization: Bearer` тақырыбын жіберу үшін `EventSource` орнына `fetch + ReadableStream` пайдаланады. Эндпоинттер:

| Эндпоинт | Қолжетімділік | Сипаттамасы |
|----------|--------|----------|
| `GET /admin/monitor/gpu/stream` | `system:view` | GPU метрикалары (SSE) |
| `GET /admin/logs/stream/{logfile}` | `system:view` | Логтар стримингі |
| `GET /admin/finetune/train/log` | `system:view` | Оқыту логының стримингі |
| `POST /admin/chat/sessions/{id}/stream` | `chat:edit` | Чат стримингі (жеке flow) |

### Webhooks

| Үлгі | Сипаттамасы | Мысал |
|---------|----------|--------|
| `POST /webhooks/{service}` | Сыртқы вебхуктар | `/webhooks/amocrm` |

**Қолжетімді вебхуктар:**
- `/webhooks/amocrm` — amoCRM webhook
- `/webhooks/yoomoney` — YooMoney төлемдері
- `/webhooks/github` — GitHub PR events + Issues (kanban sync)
- `/webhooks/github/release` — GitHub release events (мобильді қосымшаға жаңа нұсқа туралы хабарлау)
- `/webhooks/pim` — PIM-нен КҰ оқиғалары (`ARGS_PIM_WEBHOOK_SECRET` құпиясы)

## Security Headers

`SecurityHeadersMiddleware` middleware (`app/security_headers.py`) барлық HTTP жауаптарына қорғаныс тақырыптарын қосады.

| Тақырып | Мәні | Мақсаты |
|-----------|----------|------------|
| `Content-Security-Policy` | `default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: https:; font-src 'self'; connect-src 'self'; media-src 'self' blob:; frame-ancestors 'none'; object-src 'none'; base-uri 'self'` | Скрипттердің XSS-инъекцияларын бұғаттайды (PR #422) |
| `X-Content-Type-Options` | `nosniff` | MIME-sniffing бұғаттайды |
| `X-Frame-Options` | `DENY` | Clickjacking-тің алдын алады |
| `X-XSS-Protection` | `1; mode=block` | Legacy XSS қорғанысы |
| `Referrer-Policy` | `strict-origin-when-cross-origin` | Referer бақылауы |
| `Permissions-Policy` | `geolocation=()` | Browser API шектеуі |

**Конфигурация (env vars):**
- `SECURITY_HEADERS_ENABLED` — барлық тақырыптарды қосу (default: `true`)
- `CSP_ENABLED` — CSP-ді жеке қосу (default: `true`)
- `X_FRAME_OPTIONS` — X-Frame-Options мәні (default: `DENY`)

**Мониторинг эндпоинті:** `GET /admin/monitor/security` (system:view) — ағымдағы тақырыптар мен күйді қайтарады.

## RBAC (қолжетімділікті бақылау)

Барлық роутерлер RBAC-қа көшірілген. Legacy guard-функциялары (`require_admin`, `require_not_guest`, `verify_ownership`) PR #358-де жойылды.

### RBAC permissions

| Dependency | Сипаттамасы | Қолданылуы |
|------------|----------|------------|
| `require_permission(module, level)` | Модуль бойынша құқық деңгейін тексереді | Эндпоинт деңгейі (барлық роутерлер) |
| `user_has_level(user, module, level)` | Эндпоинт ішіндегі inline тексеру | Қосымша логика (owner/manage) |
| `get_current_user` | RBAC тексерусіз аутентификация | Self-service (auth.py) |

Көшірілген роутерлер (20): **chat.py** (21), **llm.py** (42), **telegram.py** (23), **whatsapp.py** (10), **widget.py** (7), **bot_sales.py** (43), **amocrm.py** (26), **faq.py** (8), **wiki_rag.py** (15), **stt.py** (4), **services.py** (6), **monitor.py** (9), **backup.py** (8), **gsm.py** (14), **tts.py** (14), **kanban.py** (15), **audit.py** (4), **usage.py** (8), **claude_code.py** (4), **legal.py** (4), **roles.py** (5). Инфрақұрылымдық: **auth.py** (self-service + inline RBAC тексерулері).

### Пайдаланушылардың legacy рөлдері

| Рөл | RBAC сәйкестігі | Құқықтар | Шектеулер |
|------|-------------|-------|-------------|
| **admin** | admin (manage all) | Толық қолжетімділік | Барлық пайдаланушылардың барлық ресурстарын көреді |
| **user** | operator (edit) | Өз ресурстарын Read + Write | Әкімші панеліне толық қолжетімділік |
| **web** | operator (edit) | user сияқты, бірақ жеңілдетілген UI | Жасырылған: Dashboard, Services, vLLM, Models |
| **guest** | viewer (view) | Read-only (demo) | Тек қарау, өзгертусіз |
| **member** | member (`chat:edit`) | Тек чат | Өздігінен тіркелген аккаунттар |

### Динамикалық RBAC рөлдері

Құқықтар матрицасы: 16 модуль × 3 деңгей (view/edit/manage). Legacy рөлдер іске қосу кезінде RBAC-қа автоматты түрде сәйкестендіріледі (`modules/core/startup.py` ішіндегі `seed_default_workspace()`).

Толығырақ: [[RBAC]]

### RBAC эндпоинттері

#### Ағымдағы пайдаланушының құқықтары

```bash
GET /admin/auth/permissions
Authorization: Bearer <token>
```

**Жауап:** `{"dashboard": "manage", "chat": "manage", ...}`

Бұлттық режимде (`DEPLOYMENT_MODE=cloud`) `speech` және `gsm` модульдері алынып тасталады. `system` модулі қолжетімді болып қалады (логтар, finetune). Сүзгілеу `get_user_permissions()` ішінде орындалып, `require_permission()`-ге таралады (PR #428).

#### Рөлдерді басқару (тек admin)

| Әдіс | Эндпоинт | Сипаттамасы |
|-------|----------|----------|
| GET | `/admin/roles` | Құқықтары бар барлық рөлдер тізімі |
| POST | `/admin/roles` | Пайдаланушылық рөл жасау |
| GET | `/admin/roles/{id}` | Рөлді ID бойынша алу |
| PUT | `/admin/roles/{id}` | Рөлді жаңарту |
| DELETE | `/admin/roles/{id}` | Рөлді жою (тек пайдаланушылық) |

### Деректерді оқшаулау

Екі деңгейлі сүзгілеу: **owner_id** (кім жасады) + **workspace_id** (қай workspace-ке тиесілі):

```python
from auth_manager import workspace_context

owner_id, workspace_id = workspace_context(user, "chat")
# manage деңгейі үшін owner_id = None (workspace-тің барлық ресурстарын көреді)
# workspace_id = әрқашан JWT-ден (user.workspace_id)
sessions = await manager.list_sessions(owner_id=owner_id, workspace_id=workspace_id)
```

`owner_id` + `workspace_id` бар ресурстар: ChatSession, BotInstance, WidgetInstance, WhatsAppInstance, CloudLLMProvider, TTSPreset, KnowledgeDocument, ClaudeCodeSession және т.б. (13 кесте).

### Workspaces

Workspace — барлық ресурстардың контейнері. Default workspace (id=1) автоматты түрде жасалады. JWT `workspace_id` қамтиды. Репозиторийлер `BaseRepository._apply_workspace_filter()` арқылы сүзгілейді.

> **Күйі:** workspace_id бағандары 13 кестеге қосылған, сүзгілеу толық іске асырылған. Workspace сүзгілеуі бар модульдер: **Chat** (PR #385), **Channels** — Telegram, WhatsApp, Widget (PR #387), **AI/LLM** — Cloud LLM Providers, TTS Presets (PR #389), **Knowledge/FAQ** — Knowledge Documents, Collections, FAQ Entries (PR #391), **System/Kanban/amoCRM** — Kanban Tasks & Projects, Claude Code Sessions, amoCRM Config (PR #393), **Аяқтау** — барлық модульдердің мутацияларындағы gate-check (PR #395). Audit алынып тасталған (workspace_id жоқ).

#### Қатысушыларды басқару (PR #406)

| Әдіс | Жол | Қолжетімділік | Сипаттамасы |
|-------|------|--------|----------|
| `GET` | `/admin/workspace` | `users:view` | Workspace туралы ақпарат (name, slug, owner_id, member_count, created_at) |
| `GET` | `/admin/workspace/members` | `users:view` | Пайдаланушы мәліметтері бар қатысушылар тізімі (username, display_name, email, is_active, last_login) |
| `PUT` | `/admin/workspace/members/{user_id}/role` | `users:manage` | Рөлді ауыстыру. Body: `{"role_name": "operator"}`. Өзіңізге және owner-ге өзгертуге болмайды |
| `DELETE` | `/admin/workspace/members/{user_id}` | `users:manage` | Қатысушыны жою. Өзіңізді және owner-ді жоюға болмайды. Жойылған қатысушының сессиялары кері қайтарылады |

#### Шақыру жүйесі (PR #408)

| Әдіс | Жол | Қолжетімділік | Сипаттамасы |
|-------|------|--------|----------|
| `POST` | `/admin/workspace/invites` | `users:manage` | Шақыру жасау. Body: `{role_name, email?, max_uses?, expires_hours?}`. "owner" рөліне шақыруға болмайды |
| `GET` | `/admin/workspace/invites` | `users:manage` | Ағымдағы workspace шақыруларының тізімі |
| `DELETE` | `/admin/workspace/invites/{id}` | `users:manage` | Шақыруды жою |
| `GET` | `/admin/workspace/invites/{code}/info` | Public | Қабылдау бетіне арналған ақпарат (workspace_name, role_name, expires_at) |
| `POST` | `/admin/workspace/invites/accept` | Public + rate limit | Шақыру бойынша тіркелу. Body: `{invite_code, username, password, display_name?}`. JWT қайтарады (auto-login) |

### Чаттарға ортақ қолжетімділік

Чат сессияларымен (admin source) басқа пайдаланушылармен `read` немесе `write` қолжетімділік деңгейлерімен бөлісуге болады.

`read` қолжетімділігі кезінде пайдаланушы чатты қарай алады, бірақ хабарларды жібере/өңдей/жоя алмайды. `write` кезінде — иесіндей толық қолжетімділік (сессияны жою және бөлісулерді басқарудан басқа).

#### Бөлісу эндпоинттері

| Әдіс | Эндпоинт | Сипаттамасы | Қолжетімділік |
|-------|----------|----------|--------|
| GET | `/admin/chat/sessions/{id}/shares` | Сессия бөлісулерінің тізімі | `chat:edit` + owner/manage |
| POST | `/admin/chat/sessions/{id}/shares` | Сессиямен бөлісу | `chat:edit` + owner/manage |
| PUT | `/admin/chat/sessions/{id}/shares/{user_id}` | Permission өзгерту | `chat:edit` + owner/manage |
| DELETE | `/admin/chat/sessions/{id}/shares/{user_id}` | Бөлісуді жою | `chat:edit` + owner/manage |
| POST | `/admin/chat/sessions/{id}/fork` | Сессия форкы (толық көшіру) | `chat:edit` |
| GET | `/admin/chat/shareable-users` | Бөлісуге болатын пайдаланушылар тізімі | `chat:view` |

#### Чатпен бөлісу

```bash
POST /admin/chat/sessions/{id}/shares
Content-Type: application/json
Authorization: Bearer <token>

{
  "user_id": 2,
  "permission": "read"
}
```

**Жауап:**
```json
{
  "share": {
    "id": 1,
    "session_id": "chat_123",
    "user_id": 2,
    "permission": "read",
    "shared_by": 1,
    "shared_at": "2026-02-19T12:00:00"
  }
}
```

#### Жауаптарды байыту

Сессияны алған кезде бөлісу өрістері қосылады:

```json
{
  "session": {
    "id": "chat_123",
    "owner_id": 1,
    "is_shared_with_me": true,
    "share_permission": "read",
    "share_count": 2
  }
}
```

#### Сессия форкы

```bash
POST /admin/chat/sessions/{id}/fork
Content-Type: application/json
Authorization: Bearer <token>

{
  "title": "Менің форкым"
}
```

Барлық белсенді хабарлардың жаңа `owner_id` бар толық көшірмесін жасайды.

## Қателер пішімі

Барлық қателер бірыңғай JSON пішімінде қайтарылады:

```json
{
  "detail": "Қатенің сипаттамасы"
}
```

### HTTP мәртебе кодтары

| Код | Сипаттамасы |
|-----|----------|
| 200 | Сәтті |
| 201 | Жасалды |
| 400 | Қате сұрау |
| 401 | Аутентификация қажет |
| 403 | Қолжетімділікке тыйым салынған |
| 404 | Табылмады |
| 422 | Валидация қатесі |
| 500 | Сервердің ішкі қатесі |

## Интеграция мысалдары

### cURL

```bash
# Токен алу
TOKEN=$(curl -s -X POST http://localhost:8002/admin/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username":"admin","password":"admin"}' | jq -r .access_token)

# API-ге сұрау
curl -X GET http://localhost:8002/v1/models \
  -H "Authorization: Bearer $TOKEN"
```

### Python

```python
import requests

# Аутентификация
response = requests.post(
    "http://localhost:8002/admin/auth/login",
    json={"username": "admin", "password": "admin"}
)
token = response.json()["access_token"]

# Токенмен сұрау
headers = {"Authorization": f"Bearer {token}"}
response = requests.get("http://localhost:8002/v1/models", headers=headers)
print(response.json())
```

---

← [[Personas]] | [[Troubleshooting]] →
