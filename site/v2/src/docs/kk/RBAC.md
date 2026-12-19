<!--
source: 10826578c7c9
name: Рөлдер және қолжетімділік құқықтары
description: Секретарь24-тегі RBAC: 16 модуль × 3 қолжетімділік деңгейі, жүйелік және пайдаланушы рөлдері, workspace-тер, рөлдер API-і, дерекқор құрылымы және эндпоинттер бойынша құқықтар матрицасы.
-->
# RBAC (рөлдер және қолжетімділік құқықтары)

Құқықтар матрицасы бар динамикалық рөлдер жүйесі: 16 модуль × 3 қолжетімділік деңгейі.

**Қолжетімділік:** admin (рөлдерді басқару) / барлығы (өз құқықтарын қарау)

## Архитектура

### Қолжетімділік қабаттары

| Қабат | Қай жерде | Нені бақылайды |
|------|-----------|-----------------|
| **Workspaces** | `workspaces` + `workspace_members` кестелері | Пайдаланушыны workspace-ке байлау + ондағы рөлі |
| **RBAC рөлдері** | `roles` + `role_permissions` кестелері | Модуль деңгейі (16 модуль × 3 деңгей) |
| **JWT** | Токен payload-ындағы `workspace_id` | Ағымдағы сессия үшін workspace-ті анықтайды |

PR #366-дан бастап құқықтарды шешу `workspace_members` арқылы жүреді: JWT құрамында `workspace_id` бар, `MemberRoleCache` `(user_id, workspace_id) → role_name` кэштейді, `PermissionsCache` `role_name → permissions` кэштейді. `get_role_for_legacy()` функциясы **жойылды**.

Legacy рөлдер (`users.role`) кері үйлесімділік үшін сақталады. Алғаш іске қосқанда `seed_default_workspace()` id=1 workspace-ін жасайды және барлық бар пайдаланушыларды маппингтейді:

| Legacy рөл | Workspace-тегі RBAC рөлі |
|-------------|-----------|
| `admin` | admin |
| `user` | operator |
| `web` | operator |
| `guest` | viewer |
| `member` | member |

### Қолжетімділік деңгейлері

| Деңгей | Сандық мәні | Сипаттама |
|---------|-------------------|----------|
| `view` | 1 | Тек қарау |
| `edit` | 2 | Қарау + өңдеу |
| `manage` | 3 | Толық басқару (жоюды, баптауды қоса) |

Деңгейлер иерархиялық: `manage` `edit` пен `view`-ды қамтиды. `auth_manager.py` ішіндегі `level_gte(user_level, required_level)` функциясы деңгейлерді салыстырады.

### 16 модуль

| Модуль | Сипаттама |
|--------|----------|
| `dashboard` | Басты панель |
| `chat` | ЖИ-мен чат |
| `llm` | LLM баптаулары |
| `speech` | TTS/STT (тек full mode) |
| `faq` | FAQ жүйесі |
| `wiki` | Wiki RAG, білім базасы |
| `channels` | Telegram, WhatsApp, виджеттер |
| `sales` | Сату воронкасы |
| `kanban` | Kanban-тақта |
| `gsm` | GSM телефония (тек full mode) |
| `system` | Жүйелік баптаулар, логтар, finetune |
| `audit` | Аудит журналы |
| `usage` | Пайдалану статистикасы |
| `settings` | Пайдаланушы баптаулары |
| `users` | Пайдаланушыларды басқару |
| `claude_code` | Claude Code терминалы |

Бұлттық режимде (`DEPLOYMENT_MODE=cloud`) `speech` және `gsm` модульдері permissions-тен автоматты түрде алынып тасталады (`get_user_permissions()` ішінде сүзу, PR #428). `system` модулі қолжетімді **болып қалады** — ол cloud mode-та жұмыс істейтін логтар мен finetune-ды қамтиды.

## Жүйелік рөлдер

Алғаш іске қосқанда жүйе 4 жүйелік рөл (идемпотентті) және өздігінен тіркелуге арналған `member` рөлін жасайды:

### Owner (Иесі)

Барлық 16 модуль → `manage`. Жүйені толық бақылау.

### Admin (Әкімші)

Барлық 16 модуль → `manage`. Құқықтары бойынша owner-ге бірдей, мақсаты бойынша ерекшеленеді (owner — меншік иесі, admin — техникалық маман).

### Operator (Оператор)

| Модульдер | Деңгей |
|--------|---------|
| chat, llm, speech, faq, wiki, channels, sales, kanban | `edit` |
| audit, usage, dashboard | `view` |

Контентпен және арналармен күнделікті жұмысқа арналған. Жүйелік баптауларға, пайдаланушыларды басқаруға, Claude Code-қа қолжетімділігі жоқ.

### Viewer (Бақылаушы)

| Модульдер | Деңгей |
|--------|---------|
| dashboard, chat, llm, faq, wiki, kanban, audit | `view` |

Негізгі модульдерді тек оқу. Демо-қолжетімділік пен мониторингке арналған.

### Member (Өздігінен тіркелу)

| Модульдер | Деңгей |
|--------|---------|
| chat | `edit` |

Кіру бетінен тіркелген аккаунттардың рөлі ([[Registration]] қараңыз): тек өз чаттары. Жоқ болса, іске қосу кезінде жасалады; құқықтары әр іске қосқанда `{"chat": "edit"}` мәніне қайтарылады, сондықтан оларды рөлдер API-і арқылы кеңейту мүмкін емес.

## Пайдаланушы рөлдері

Әкімшілер API арқылы еркін құқықтар жиынтығымен өз рөлдерін жасай алады. Пайдаланушы рөлдерін (жүйелік рөлдерден айырмашылығы) жоюға болады.

## API

### Ағымдағы пайдаланушының құқықтары

```bash
GET /admin/auth/permissions
Authorization: Bearer <token>
```

**Жауап:**
```json
{
  "dashboard": "manage",
  "chat": "manage",
  "llm": "manage",
  "faq": "manage",
  "wiki": "manage",
  "channels": "manage",
  "sales": "manage",
  "kanban": "manage",
  "audit": "manage",
  "usage": "manage",
  "settings": "manage",
  "users": "manage",
  "claude_code": "manage"
}
```

Бұлттық режимде `speech` және `gsm` модульдері жауапқа енгізілмейді.

### Рөлдерді басқару (тек admin)

| Әдіс | Эндпоинт | Сипаттама |
|-------|----------|----------|
| GET | `/admin/roles` | Құқықтарымен бірге барлық рөлдер тізімі |
| POST | `/admin/roles` | Пайдаланушы рөлін жасау |
| GET | `/admin/roles/{id}` | ID бойынша рөлді алу |
| PUT | `/admin/roles/{id}` | Рөлді жаңарту (жүйелік: құқықтарын өзгертуге болады, жоюға болмайды) |
| DELETE | `/admin/roles/{id}` | Рөлді жою (тек пайдаланушы рөлдері, жүйелік үшін 400) |

### Рөл жасау

```bash
POST /admin/roles
Authorization: Bearer <token>
Content-Type: application/json

{
  "name": "support",
  "display_name": "Қолдау",
  "description": "Техникалық қолдау қызметкерлеріне арналған рөл",
  "permissions": {
    "chat": "edit",
    "faq": "edit",
    "wiki": "view",
    "channels": "view",
    "audit": "view"
  }
}
```

**Жауап (201):**
```json
{
  "id": 5,
  "name": "support",
  "display_name": "Қолдау",
  "description": "Техникалық қолдау қызметкерлеріне арналған рөл",
  "is_system": false,
  "created_at": "2026-02-22T07:00:00",
  "permissions": {
    "chat": "edit",
    "faq": "edit",
    "wiki": "view",
    "channels": "view",
    "audit": "view"
  }
}
```

### Рөл құқықтарын жаңарту

```bash
PUT /admin/roles/3
Authorization: Bearer <token>
Content-Type: application/json

{
  "permissions": {
    "chat": "manage",
    "faq": "edit",
    "wiki": "edit",
    "channels": "edit",
    "sales": "edit",
    "kanban": "edit",
    "audit": "view",
    "usage": "view",
    "dashboard": "view"
  }
}
```

`permissions` жаңартылғанда ескі жазбалар жаңаларымен толығымен ауыстырылады.

## Дерекқор құрылымы

### `workspaces` кестесі

| Баған | Түрі | Сипаттама |
|---------|-----|----------|
| `id` | INTEGER PK | Автоинкремент (default workspace = 1) |
| `name` | VARCHAR(200) | Workspace атауы |
| `slug` | VARCHAR(100) UNIQUE | URL-slug |
| `owner_id` | INTEGER FK → users.id | Иесі (nullable) |
| `created_at` | DATETIME | Жасалған уақыты |

### `workspace_members` кестесі

| Баған | Түрі | Сипаттама |
|---------|-----|----------|
| `id` | INTEGER PK | Автоинкремент |
| `workspace_id` | INTEGER FK → workspaces.id | Workspace-ке сілтеме (CASCADE DELETE) |
| `user_id` | INTEGER FK → users.id | Пайдаланушыға сілтеме (CASCADE DELETE) |
| `role_name` | VARCHAR(50) FK → roles.name | Workspace-тегі RBAC рөлі |
| `joined_at` | DATETIME | Қосылған уақыты |

Бірегейлік constraint-і: `(workspace_id, user_id)`. Индекс: `(user_id, workspace_id)`.

### `workspace_invites` кестесі

| Баған | Түрі | Сипаттама |
|---------|-----|----------|
| `id` | INTEGER PK | Автоинкремент |
| `workspace_id` | INTEGER FK → workspaces.id | Workspace-ке сілтеме (CASCADE DELETE) |
| `email` | VARCHAR(255) | Шақырылатын адамның email-і (nullable) |
| `invite_code` | VARCHAR(64) UNIQUE | Шақыру коды |
| `role_name` | VARCHAR(50) FK → roles.name | Қосылғандағы рөл (default: viewer) |
| `created_by` | INTEGER FK → users.id | Шақыруды кім жасады |
| `expires_at` | DATETIME | Жарамдылық мерзімі (nullable) |
| `used_at` | DATETIME | Қашан пайдаланылды |
| `used_by` | INTEGER FK → users.id | Кім пайдаланды |

### `roles` кестесі

| Баған | Түрі | Сипаттама |
|---------|-----|----------|
| `id` | INTEGER PK | Автоинкремент |
| `name` | VARCHAR(50) UNIQUE | Рөлдің бірегей атауы |
| `display_name` | VARCHAR(200) | Көрсетілетін атауы |
| `description` | TEXT | Сипаттама |
| `is_system` | BOOLEAN | Жүйелік рөл (жоюға болмайды) |
| `created_at` | DATETIME | Жасалған уақыты |

### `role_permissions` кестесі

| Баған | Түрі | Сипаттама |
|---------|-----|----------|
| `id` | INTEGER PK | Автоинкремент |
| `role_id` | INTEGER FK → roles.id | Рөлге сілтеме (CASCADE DELETE) |
| `module` | VARCHAR(50) | Модуль атауы |
| `level` | VARCHAR(10) | Деңгей: view / edit / manage |

Бірегей индекс: `(role_id, module)` — бір рөлге бір модуль.

### Ресурстық кестелердегі workspace_id

13 ресурстық кестеде `workspaces.id`-ге FK бар `workspace_id INTEGER NOT NULL DEFAULT 1` бағаны бар (`0010` миграциясы, PR #368):

| Кесте | Композиттік индекс |
|---------|-------------------|
| `chat_sessions` | `(workspace_id, owner_id)` |
| `bot_instances` | `(workspace_id, owner_id)` |
| `widget_instances` | `(workspace_id, owner_id)` |
| `whatsapp_instances` | `(workspace_id, owner_id)` |
| `cloud_llm_providers` | `(workspace_id, owner_id)` |
| `tts_presets` | `(workspace_id, owner_id)` |
| `knowledge_documents` | `(workspace_id, owner_id)` |
| `knowledge_collections` | `(workspace_id, id)` |
| `claude_code_sessions` | `(workspace_id, owner_id)` |
| `faq_entries` | `(workspace_id, id)` |
| `kanban_tasks` | `(workspace_id, id)` |
| `kanban_projects` | `(workspace_id, id)` |
| `amocrm_config` | `(workspace_id, id)` |

Барлық бар жазбалар `workspace_id = 1` (default workspace) мәнімен толтырылған. WHERE-сұраныстарында `workspace_id` бойынша сүзу — 6c кезеңі (#365).

**6c прогресі:**
- [x] **6c-0**: Инфрақұрылым — `BaseRepository._apply_workspace_filter()`, `workspace_context()` (#376, PR #383)
- [x] **6c-1**: **Chat** — workspace бойынша сүзуі бар алғашқы модуль, қалғандары үшін эталон (#377, PR #385)
- [x] **6c-2**: **Channels** — Telegram, WhatsApp, Widget (#378, PR #387)
- [x] **6c-3**: **AI/LLM** — Cloud LLM Providers + TTS Presets (#379, PR #389)
- [x] **6c-4**: **Knowledge/FAQ** — Knowledge Documents, Collections, FAQ Entries (#380, PR #391)
- [x] **6c-5**: **System/Kanban/amoCRM** — Kanban Tasks & Projects, Claude Code Sessions, amoCRM Config (#381, PR #393). Audit excluded (no workspace_id)
- [x] **6c-6**: Қорытындылау — аудит, мутацияларда gate-check, құжаттама (#382, PR #395)

Bot-scoped кестелерде (`telegram_sessions`, `bot_agent_prompts`, `bot_quiz_questions` және т.б.) `workspace_id` **жоқ** — олар `bot_instances.workspace_id` арқылы сүзіледі.

### 8-кезең: Шақыру жүйесі + workspace UI (#330)

**8-1: Workspace қатысушыларын басқару** (PR #406, Issue #398) — ✅ Done

Backend — жаңа `app/routers/workspace.py` роутері (prefix `/admin/workspace`):

| Әдіс | Жол | Қолжетімділік | Сипаттама |
|-------|------|--------|----------|
| GET | `/admin/workspace` | users:view | Ағымдағы workspace туралы ақпарат |
| GET | `/admin/workspace/members` | users:view | Пайдаланушы деректері бар қатысушылар тізімі |
| PUT | `/admin/workspace/members/{user_id}/role` | users:manage | Қатысушының рөлін ауыстыру |
| DELETE | `/admin/workspace/members/{user_id}` | users:manage | Қатысушыны жою |

Бизнес-ережелер:
- Өзіңіздің және owner рөлін өзгертуге болмайды
- Өзіңізді және owner-ді жоюға болмайды
- `role_name` валидациясы `async_role_manager.get_by_name()` арқылы
- Рөл ауыстырылғаннан кейін `MemberRoleCache` инвалидациясы
- Қатысушы жойылғаннан кейін `revoke_all_user_sessions()`
- Барлық мутацияларға audit log

Frontend — `UsersView.vue` (`/admin/#/users`):
- Workspace карточкасы (атауы, қатысушылар саны, жасалған күні)
- Қатысушылар кестесі: аты, логині, рөлі (manage үшін dropdown), кірген күні, күйі (active/inactive)
- Иесінде Crown-бейдж, self және owner үшін dropdown мен remove өшірулі
- Demo-мок: `admin/src/api/demo/workspace.ts`
- i18n: ru/en/kk (`users` секциясы)

**8-2: Шақыру жүйесі** (PR #408, Issue #399) — ✅ Done

Миграция: `0012` — `workspace_invites` кестесінде `max_uses` (nullable) және `used_count`.

`WorkspaceInvite` моделі:
- `to_dict()` — `is_valid` бар сериализация
- `@property is_valid` — expiry + max_uses тексерісі

Backend — `app/routers/workspace.py` ішіндегі 5 жаңа эндпоинт:

| Әдіс | Жол | Қолжетімділік | Сипаттама |
|-------|------|--------|----------|
| POST | `/admin/workspace/invites` | users:manage | Шақыру жасау (role_name, email?, max_uses?, expires_hours?) |
| GET | `/admin/workspace/invites` | users:manage | Workspace шақыруларының тізімі |
| DELETE | `/admin/workspace/invites/{id}` | users:manage | Шақыруды жою |
| GET | `/admin/workspace/invites/{code}/info` | **Public** | Қабылдау беті үшін ақпарат |
| POST | `/admin/workspace/invites/accept` | **Public + rate limit** | Шақыру бойынша тіркелу (auto-login) |

Бизнес-ережелер:
- "owner" рөліне шақыру жасауға болмайды
- Accept: username валидациясы (regex `^[a-zA-Z0-9_.\-]+$`), құпиясөз кемінде 6 таңба
- Accept-ке rate limit (RATE_LIMIT_AUTH)
- Accept JWT қайтарады — auto-login, `/chat`-қа redirect
- Invite code: `secrets.token_urlsafe(32)` (256 бит)

Frontend:
- `InviteDialog.vue` — шақыру жасау модалы (рөл, email, max_uses, expires), URL-ді көшіру
- `InviteView.vue` — `/invite/:code` жария беті (тіркелу)
- `UsersView.vue` ішіндегі "Invites" секциясы — шақырулар кестесі, жасау, жою, сілтемені көшіру
- Demo-мок: invite CRUD, info, accept
- i18n: ru/en/kk (`invites` + `invite` секциялары)

**8-кезең аяқталды. Бүкіл RBAC жүйесі (#322) толығымен іске асырылды.**

### Аудиттің security-түзетулері (PR #418, Issue #411)

Аудит #315 нәтижелері бойынша жылдам түзетулер:

| # | Мәселе | Түзету |
|---|----------|------|
| C2 | `api.upload()` JWT-токенді жібермеді | `client.ts:upload()` ішіне `headers: getAuthHeaders()` қосылды |
| C2+ | `stt.ts:transcribe()` — дәл сол мәселе | fetch-ке `getAuthHeaders()` қосылды |
| C3 | Workspace тексерісінсіз TTS preset UPDATE | `tts.py` ішіне `workspace_context()`, `preset.py:update_preset()` ішіне `workspace_id` қосылды |
| L3 | Rate-limit-сіз `POST /change-password` | `@limiter.limit(RATE_LIMIT_AUTH)` қосылды |

### Аудиттің security-түзетулері — орташа (PR #420, Issue #412)

| # | Мәселе | Түзету |
|---|----------|------|
| C1 | Consent grant-эндпоинттері `/admin/` астында auth-сыз, бірақ оларды виджеттер/боттар шақырады | Жария жолға көшірілді: `/admin/legal/consents/grant*` → `/legal/consents/grant*`. `GET /admin/legal/consents/check/{user_id}` — `require_permission("settings", "view")` қосылды |
| H3 | ДҚ қатесі кезіндегі legacy fallback `admin/admin` | `authenticate_user()` ішіндегі `except Exception` енді `None` қайтарады, фоллбэкке түспейді. Legacy кіру тек `user_count == 0` болғанда (бос ДҚ, алғашқы іске қосу) |
| H5 | JWT-сіз SSE-эндпоинттер (backend) | `orchestrator.py` ішіндегі `GET /admin/monitor/gpu/stream` дубликаты жойылды (auth нұсқасы `monitor.py` ішінде). `GET /admin/logs/stream/{logfile}` және `GET /admin/finetune/train/log` эндпоинттеріне `require_permission("system", "view")` қосылды |
| H5 | JWT-сіз SSE-эндпоинттер (frontend) | `createSSE()`, `useSSE`, `useRealtimeMetrics` `EventSource`-тан `fetch + ReadableStream`-ке қайта жазылды — `Authorization: Bearer` тақырыбын жібереді. Polling fallback та JWT-мен. Auto-reconnect 3 сек кейін |

### Kanban owner_id — RBAC ownership (PR #424, Issue #414)

Kanban-тапсырмалар бұрын иелікті тексеру үшін `created_by` (username жолы) пайдаланды. Бұл сенімсіз: пайдаланушының атын өзгерту қолжетімділікті бұзады, ал жолдарды салыстыру FK-байланыстарды пайдаланбайды.

**Түзету:** бар `created_by` бағанының қасына `owner_id` (INT FK → `users.id`) бағаны қосылды:

| Баған | Түрі | Мақсаты |
|---------|-----|-----------|
| `owner_id` | INTEGER FK → users.id | RBAC: қолжетімділікті бақылау, көрінуді сүзу |
| `created_by` | VARCHAR | Аудит: кім жасады (көрсету, лог) |

**Логикадағы өзгерістер:**
- Көріну сүзгісі: `KanbanTask.owner_id == user.id` (`created_by == username` орнына)
- Өңдеу кезінде иелікті тексеру: `existing["owner_id"] != user.id` (жолдарды салыстыру орнына)
- Тәуелділіктер жасау кезінде жекелікті тексеру: `target["owner_id"] != user.id`
- Тапсырма жасау: `owner_id=user.id` `created_by=user.username` мәнімен бірге беріледі

**GitHub-пен синхрондалған тапсырмалар:** `owner_id=NULL` (жергілікті пайдаланушы жоқ), `created_by` — GitHub username. Бұл тапсырмалар барлығына көрінеді (себебі `is_private=False`).

**0013 миграциясы:** Баған + FK + индекс қосады, `owner_id`-ді `created_by → users.username` бойынша бэкфилл жасайды.

### GDPR cascade delete (PR #426, Issue #415)

`POST /admin/legal/gdpr/delete` эндпоинті бұрын тек `user_consents` жоятын. Енді пайдаланушы деректерін жою/анонимдеудің толық каскадын орындайды.

**Жоюдың екі режимі:**

| Режим | Параметрлер | Кім жойылады |
|-------|-----------|--------------|
| Admin user | `user_id: int` | Әкімшілер, операторлар (users.id) |
| External contact | `provider + provider_uid` | Telegram/WhatsApp/Widget контактілері |

**Admin user — әрекеттер:**

| Әрекет | Кестелер |
|----------|---------|
| DELETE | `user_sessions`, `chat_sessions` (messages cascade FK), `claude_code_sessions`, `user_consents` |
| SET NULL owner_id | `bot_instances`, `widget_instances`, `whatsapp_instances`, `cloud_llm_providers`, `tts_presets`, `knowledge_documents`, `kanban_tasks`, `workspace_invites` |
| ANONYMIZE | `audit_log` (user_id→"gdpr-deleted", user_ip→"0.0.0.0"), `usage_log` (source_id→"gdpr-deleted") |

**External contact — әрекеттер:**

| Әрекет | Кестелер |
|----------|---------|
| DELETE | `bot_user_profiles`, `bot_subscribers`, `bot_discovery_responses`, `bot_followup_queue`, `bot_events`, `telegram_sessions`, `user_consents`, `chat_sessions`, `user_sessions`, `user_identities`, `users` (role=contact) |
| ANONYMIZE | `payment_log` (username→"gdpr-deleted"), `audit_log` (user_id→"gdpr-deleted", user_ip→"0.0.0.0") |

**Негізгі шешімдер:**
- `audit_log` және `payment_log` **анонимделеді**, жойылмайды — бухгалтерлік және аудиторлық есептің талабы
- Ресурстар (боттар, виджеттер, провайдерлер) `owner_id=NULL` мәнімен **сақталады** — жұмыс конфигурациясы жоғалмайды
- Контактілер үшін: `user_consents.user_id` әртүрлі форматта болуы мүмкін (`"123"`, `"telegram:123"`), жою барлық нұсқаларды тексереді
- Өзін-өзі жоюдан қорғау: ағымдағы пайдаланушыны жоюға болмайды
- Оқиға деректер жойылғанға **дейін** `audit_log`-қа жазылады

**Сервис:** `app/services/gdpr_service.py` — `delete_admin_user_data()` және `delete_contact_data()` екі функциясы, `{table: count}` есебін қайтарады.

### Deployment mode — қолжетімділік моделінде формализациялау (PR #428, Issue #416)

`DEPLOYMENT_MODE` (full/cloud/local) hardware-модульдерге қолжетімділікті RBAC-рөлдерге ортогональ түрде шектейді. Қорғаудың үш деңгейі:

| Қабат | Механизм | Қай жерде |
|------|----------|-----|
| 1. Роутерлер | Cloud mode-та hardware-роутерлер тіркелмейді → FastAPI 404 | `orchestrator.py` |
| 2. Permissions | `speech`/`gsm` `get_user_permissions()`-тен алынып тасталады → `require_permission()` 403 қайтарады | `auth_manager.py` |
| 3. Frontend | `meta.localOnly` + `isCloudMode` guard UI-ды жасырады | `router.ts`, `auth.ts` |

**PR #428-ге дейін:** сүзу тек `GET /admin/auth/permissions` HTTP-жауабында болды (post-hoc `pop()`). `require_permission()` ДҚ-дағы толық permissions-ті пайдаланды — егер hardware-роутер кездейсоқ тіркеліп қалса, auth оны өткізіп жіберер еді.

**PR #428-ден кейін:** сүзу `get_user_permissions()` ішіне көшірілді — барлық тұтынушылар үшін бірыңғай дереккөз (HTTP endpoint, `require_permission()`, `workspace_context()`).

**`system` модулі cloud mode-та қалдырылды** — hardware-сіз жұмыс істейтін `/admin/logs/stream/{logfile}` және `/admin/finetune/train/log` эндпоинттерін қамтиды.

**Баг-фикс:** `PermissionsCache.get()` кэштелген dict-ке сілтеме қайтарды. `pop()` кэшті мутациялады — cloud mode-тағы алғашқы сұраныстан кейін модульдер кейінгі барлық сұраныстар үшін кэштен біржола жоғалып кетті. Енді көшірмесі қайтарылады.

### `owner_id = NULL` — семантикасы (Issue #417, design decision)

`owner_id` бағаны (FK → users.id, nullable) 8 модельде бар. `NULL` мәні шамадан тыс жүктелген — бір мезгілде «әкімші жасаған», «жүйелік ресурс» және «legacy-деректер» дегенді білдіреді. Бұл баг емес, саналы жобалық шешім.

**`workspace_context()` қалай жұмыс істейді:**

| Құқық деңгейі | `owner_id` | Көрінуі |
|-------------|-----------|-----------|
| manage (admin) | Жасағанда `None` | Workspace-тің барлық ресурстарын көреді |
| edit (user) | Жасағанда `user.id` | Өзінікін + shared (NULL) көреді |

**Репозиторийлердегі сүзу:**
```python
query.where((Model.owner_id == owner_id) | (Model.owner_id.is_(None)))
```

Non-admin көретіні: өз ресурстары + `owner_id=NULL` (shared) барлық ресурстар.

**Контекст бойынша NULL семантикасы:**

| Жағдай | owner_id | Себебі |
|----------|----------|---------|
| Әкімші ресурс жасады | NULL | manage-level үшін `workspace_context()` → None |
| Legacy-деректер (multi-user-ге дейін) | NULL | Баған болмаған |
| Builtin TTS preset | NULL | Жүйелік пресет |
| GitHub-пен синхрондалған тапсырма | NULL | Жергілікті пайдаланушы жоқ |

**Паттерннен ерекшеліктер:**
- `ClaudeCodeSession` — `owner_id` NOT NULL, әрқашан толтырылған
- `KanbanTask` — әрқашан `owner_id=user.id` (әкімшілерді қоса), көріну `get_visible_tasks()` ішіндегі `is_admin` параметрі арқылы

**Белгілі шектеу:** әкімші жеке ресурс (тек өзіне көрінетін) жасай алмайды — manage-level пайдаланушы жасаған барлық нәрсе workspace-те автоматты түрде shared болады. Ағымдағы деплойда (бір workspace, 1-2 әкімші) бұл мәселе емес.

**Неліктен as-is қалдырылды:**
- Қауіпсіздікті `workspace_id` қамтамасыз етеді (тенанттар арасындағы оқшаулау)
- Пайдаланушылар арасында ағып кету жоқ
- Баламалар (`is_shared` немесе `visibility` enum қосу) 7 кестені көшіруді және ~15 файлды өзгертуді талап етеді — пайдасына сәйкес емес
- Жеке ресурстары бар multi-admin сценарийі пайда болса — қайта қарау

### Аудиттің security-түзетулері — CSP (PR #422, Issue #413)

JWT `localStorage`-та сақталады — беттегі кез келген JS-ке қолжетімді. CSP-тақырыбы DOMPurify айналып өтілсе де, XSS арқылы скрипттер инъекциясын бұғаттайды.

**Content-Security-Policy** `SecurityHeadersMiddleware` ішіне (`app/security_headers.py`) қосылды:

```
default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline';
img-src 'self' data: https:; font-src 'self'; connect-src 'self';
frame-ancestors 'none'; object-src 'none'; base-uri 'self'
```

| Директива | Не үшін |
|-----------|-------|
| `script-src 'self'` | Скрипттер инъекциясын бұғаттайды — JWT-тің негізгі қорғанысы |
| `style-src 'unsafe-inline'` | Vue `:style` bindings, виджет, chart.js inline styles талап етеді |
| `frame-ancestors 'none'` | X-Frame-Options-тың күшейтілген нұсқасы (CSP Level 2) |
| `object-src 'none'` | Flash/Java plugins бұғаттайды |
| `connect-src 'self'` | WebSocket, SSE, fetch — тек same-origin |

Service Worker inline-скрипті `script-src 'self'`-пен үйлесімділік үшін `admin/index.html`-ден `admin/public/sw-cleanup.js`-ке шығарылды.

Конфигурация: қалған security headers-тен бөлек өшіру үшін `CSP_ENABLED=false` env var.

Бар XSS-қорғаныс (өзгеріссіз): `v-html` бар барлық 9 орын `DOMPurify.sanitize(marked.parse(...))` арқылы өтеді. DOMPurify 3.3.1, marked 17.0.2.

### Сыртқы контактілер — user_identities

Telegram, WhatsApp және виджеттерден келген контактілер байланыстырылған `user_identities` бар пайдаланушыларға автоматты түрде айналады (`0011` миграциясы, PR #370).

**Қалай жұмыс істейді:**
- Арнадан алғашқы хабарлама келгенде `find_or_create(provider, provider_uid)` шақырылады → `username=NULL, password_hash=NULL, role=contact` пайдаланушысы және `user_identities` ішінде жазба жасалады
- Қайталама хабарламаларда — `last_seen` және `display_name`/`metadata` жаңартылады
- Контакт-пайдаланушылар жүйеге **кіре алмайды** (`get_by_username` NULL username үшін `None` қайтарады)

**Интеграция нүктелері:**

| Арна | Қай жерде шақырылады | provider | provider_uid |
|-------|---------------|----------|-------------|
| Telegram | `modules/channels/telegram/service.py` ішіндегі `TelegramSessionService.set_session()` | `telegram` | chat_id |
| WhatsApp | `whatsapp_bot/handlers/messages.py` ішіндегі `handle_text_message()` | `whatsapp` | phone (E.164) |
| Widget | `modules/channels/widget/router_public.py` ішіндегі `widget_create_session()` | `widget` | session_id |

**`user_identities` кестесі:**

| Баған | Түрі | Сипаттама |
|---------|-----|----------|
| `id` | INTEGER PK | Автоинкремент |
| `user_id` | INTEGER FK → users.id | Пайдаланушыға сілтеме (CASCADE DELETE) |
| `provider` | VARCHAR(20) | `telegram` / `whatsapp` / `widget` |
| `provider_uid` | VARCHAR(255) | Арнадағы пайдаланушы ID-і |
| `display_name` | VARCHAR(200) | Көрсетілетін аты (nullable) |
| `metadata_json` | TEXT | Қосымша деректері бар JSON (nullable) |
| `created` | DATETIME | Жасалған уақыты |
| `last_seen` | DATETIME | Соңғы белсенділік |

Бірегейлік constraint-і: `(provider, provider_uid)`. Индекстер: `(user_id)`, `(provider, provider_uid)`.

**`users` кестесіндегі өзгерістер** (`0011` миграциясы):
- `username` — nullable болды (логинсіз contact-only users)
- `password_hash` — nullable болды
- `email` — жаңа баған (VARCHAR(255), nullable, unique)

**Код:**
- Модель: `db/models.py` ішіндегі `UserIdentity`, `User.identities` байланысы (one-to-many)
- Репозиторий: `db/repositories/user_identity.py` ішіндегі `UserIdentityRepository`
- Сервис: `modules/core/service.py` ішіндегі `UserIdentityService` (`db/integration.py` ішіндегі `async_user_identity_manager` синглтоны)
- `user.py` ішіндегі `VALID_ROLES`: `("guest", "web", "user", "admin", "contact")`

## Эндпоинттерді көшіру күйі

Роутерлерді legacy `get_current_user` / `require_admin`-нан `require_permission()` + `user_has_level()`-ге көшіру.

| Роутер | Күйі | PR |
|--------|--------|-----|
| `chat.py` (21 эндпоинт) | Көшірілді | #351 |
| `kanban.py` (15 эндпоинт) | Көшірілді | #357 |
| `wiki_rag.py` (15 эндпоинт) | Көшірілді | #355 |
| `telegram.py` (23 эндпоинт) | Көшірілді | #353 |
| `whatsapp.py` (10 эндпоинт) | Көшірілді | #353 |
| `widget.py` (7 эндпоинт) | Көшірілді | #353 |
| `llm.py` (42 эндпоинт) | Көшірілді | #352 |
| `tts.py` (14 эндпоинт) | Көшірілді | #356 |
| `faq.py` (8 эндпоинт) | Көшірілді | #355 |
| `usage.py` (8 эндпоинт) | Көшірілді | #357 |
| `services.py` (6 эндпоинт) | Көшірілді | #356 |
| `bot_sales.py` (43 эндпоинт) | Көшірілді | #354 |
| `amocrm.py` (26 эндпоинт) | Көшірілді | #354 |
| `audit.py` (4 эндпоинт) | Көшірілді | #357 |
| `backup.py` (8 эндпоинт) | Көшірілді | #356 |
| `monitor.py` (9 эндпоинт) | Көшірілді | #356 |
| `stt.py` (4 эндпоинт) | Көшірілді | #356 |
| `gsm.py` (14 эндпоинт) | Көшірілді | #356 |
| `claude_code.py` (4 эндпоинт) | Көшірілді | #357 |
| `legal.py` (4 эндпоинт) | Көшірілді | #357 |
| `auth.py` (9 эндпоинт) | Утилиталық (self-service + inline fixes) | #357, #358 |
| `roles.py` (5 эндпоинт) | Көшірілді | #358 |

### chat.py құқықтар матрицасы

| Эндпоинт | Деңгей | Ескерту |
|----------|---------|------------|
| `GET /sessions` | `view` | + барлық сессияларды көру үшін `user_has_level(manage)` |
| `POST /sessions` | `edit` | + owner_id үшін `user_has_level(manage)` |
| `POST /sessions/bulk-delete` | `manage` | |
| `GET /sessions/{id}` | `view` | + бөтен сессиялар үшін `user_has_level(manage)` |
| `PUT /sessions/{id}` | `edit` | `_check_write_access` арқылы |
| `DELETE /sessions/{id}` | `edit` | `_check_session_owner_or_admin` арқылы |
| `POST /messages` | `edit` | `_check_write_access` арқылы |
| `POST /stream` | `edit` | `_check_write_access` арқылы |
| `PUT /messages/{id}` | `edit` | `_check_write_access` арқылы |
| `DELETE /messages/{id}` | `edit` | `_check_write_access` арқылы |
| `POST /regenerate` | `edit` | `_check_write_access` арқылы |
| `POST /summarize` | `edit` | + `user_has_level(manage)` |
| `GET /branches` | `view` | `_get_branch_visible_ids` арқылы |
| `POST /branches/switch` | `view` | `_get_branch_visible_ids` арқылы |
| `POST /branches/new` | `edit` | `_check_write_access` арқылы |
| `GET /shares` | `edit` | `_check_session_owner_or_admin` арқылы |
| `POST /shares` | `edit` | `_check_session_owner_or_admin` арқылы |
| `PUT /shares/{id}` | `edit` | `_check_session_owner_or_admin` арқылы |
| `DELETE /shares/{id}` | `edit` | `_check_session_owner_or_admin` арқылы |
| `POST /fork` | `edit` | + `user_has_level(manage)` |
| `GET /shareable-users` | `view` | |

### llm.py құқықтар матрицасы

| Деңгей | Саны | Эндпоинттер |
|---------|--------|-----------|
| `view` | 14 | GET prompt, model, history, backend, models, providers list/detail, personas, persona, params, prompt/{persona}, bridge/status, proxy/status, presets list/detail/current |
| `edit` | 20 | POST prompt, model, history DELETE, backend POST, providers CRUD + test + set-default, persona POST, params POST, prompt/{persona} POST + reset, presets CRUD + activate, bridge start/stop |
| `manage` | 8 | vLLM model GET/POST, proxy test/validate/test-multiple/reset/switch-next |

Cloud providers owner_id bypass үшін `user_has_level(user, "llm", "manage")` пайдаланады — manage барлық провайдерлерді көреді, қалғандары тек өзінікін.

### channels құқықтар матрицасы (telegram.py + whatsapp.py + widget.py)

| Деңгей | Саны | Эндпоинттер |
|---------|--------|-----------|
| `view` | 16 | GET config, status, sessions, instances list/detail/status/sessions/logs, yoomoney auth-url/status |
| `edit` | 24 | POST/PUT/DELETE config, instances CRUD, start/stop/restart, clear sessions, yoomoney disconnect |

telegram.py ішіндегі авторизациясыз 5 ішкі эндпоинт (bot session registration, payment logging, payment queries, YooMoney OAuth callback) — көшірілмеген, жария болып қалады.

Үш роутер да owner_id + workspace_id бойынша сүзу үшін `workspace_context(user, "channels")` пайдаланады — manage workspace-тің барлық инстанстарын көреді, қалғандары тек өзінікін. Action-эндпоинттер (start/stop/restart/logs/sessions) workspace-ті `get_instance(id, workspace_id=user.workspace_id)` gate-check арқылы тексереді.

### sales құқықтар матрицасы (bot_sales.py + amocrm.py)

| Деңгей | Саны | Эндпоинттер |
|---------|--------|-----------|
| `view` | 32 | GET prompts, quiz, segments, followups, testimonials, hardware, abtests, subscribers, users, events, funnel, discovery, github-config (bot_sales); GET status, config, contacts, leads, events, chats, pipelines, sync-log, dataset-status (amocrm) |
| `edit` | 32 | Барлық нысандар үшін POST/PUT/DELETE CRUD + broadcast + github-config (bot_sales); POST test, contacts, leads, notes, chat messages, sync, dataset-sync (amocrm) |
| `manage` | 5 | POST config, auth-url, disconnect, refresh-token; DELETE dataset (amocrm — OAuth/инфрақұрылым) |

amocrm.py ішіндегі авторизациясыз 2 ішкі эндпоинт (OAuth redirect callback, amoCRM webhook) — көшірілмеген.

### faq құқықтар матрицасы (faq.py)

| Деңгей | Саны | Эндпоинттер |
|---------|--------|-----------|
| `view` | 2 | GET list, POST test |
| `edit` | 5 | POST create, PUT update, DELETE, POST reload, POST save |

### wiki құқықтар матрицасы (wiki_rag.py)

| Деңгей | Саны | Эндпоинттер |
|---------|--------|-----------|
| `view` | 6 | GET collections, collection/{id}, stats, documents, document/{id}; POST search |
| `edit` | 6 | POST/PUT/DELETE collections CRUD, POST upload, PUT/DELETE documents |
| `manage` | 3 | POST reload, POST reindex-embeddings, POST collections/{id}/reload |

1 inline-тексеріс: құжатты жүктеу кезінде owner_id үшін `user_has_level(user, "wiki", "manage")`.

### speech құқықтар матрицасы (tts.py + stt.py)

| Деңгей | Саны | Эндпоинттер |
|---------|--------|-----------|
| `view` | 10 | GET presets, cache, xtts/params, piper/params, presets/custom; POST test, POST stream (tts); GET status, models (stt) |
| `edit` | 8 | POST preset, DELETE cache, POST xtts/params, POST piper/params, POST/PUT/DELETE presets/custom (tts); POST transcribe, POST test (stt) |

1 inline-тексеріс: пайдаланушы пресетін жасау кезінде owner_id үшін `user_has_level(user, "speech", "manage")`. Авторизациясыз WebSocket `/ws/stream` — көшірілмеген.

### system құқықтар матрицасы (services.py + monitor.py + backup.py)

| Деңгей | Саны | Эндпоинттер |
|---------|--------|-----------|
| `view` | 12 | GET status (services); GET gpu, gpu/stream, health, metrics, errors, system, rate-limits, security (monitor); GET system-info, list, {filename}, {filename}/download (backup) |
| `edit` | 2 | POST metrics/reset (monitor); POST {filename}/validate (backup) |
| `manage` | 9 | POST {service}/start, {service}/stop, {service}/restart, start-all, stop-all (services); POST create, POST restore, DELETE {filename} (backup) |

### gsm құқықтар матрицасы (gsm.py)

| Деңгей | Саны | Эндпоинттер |
|---------|--------|-----------|
| `view` | 7 | GET status, config, calls, calls/active, calls/{id}, sms, ports |
| `edit` | 2 | POST initialize, PUT config |
| `manage` | 5 | POST calls/answer, calls/hangup, calls/dial, sms, at |

### kanban құқықтар матрицасы (kanban.py)

| Деңгей | Саны | Эндпоинттер |
|---------|--------|-----------|
| `view` | 2 | GET projects, GET tasks |
| `edit` | 9 | POST tasks, PATCH tasks/{id}, POST reorder, POST/DELETE dependencies, POST tasks/{id}/checklist, PATCH/DELETE checklist/{id} |
| `manage` | 4 | POST/PATCH/DELETE projects, DELETE tasks/{id} |

3 inline-тексеріс: барлық тапсырмаларды (жекелерін қоса) көру, бөтен тапсырмаларды өңдеу, тәуелділіктер жасау кезінде жеке тапсырмаларға қол жеткізу үшін `user_has_level(user, "kanban", "manage")`.

### audit құқықтар матрицасы (audit.py)

| Деңгей | Саны | Эндпоинттер |
|---------|--------|-----------|
| `view` | 3 | GET logs, GET stats, GET export |
| `manage` | 1 | POST cleanup |

Қауіпсіздік мәселесі түзетілді: `POST /cleanup` бұрын кез келген аутентификацияланған пайдаланушыға (`get_current_user`) қолжетімді болды, енді `audit:manage` талап етеді.

### usage құқықтар матрицасы (usage.py)

| Деңгей | Саны | Эндпоинттер |
|---------|--------|-----------|
| `view` | 3 | GET logs, GET stats, GET summary |
| `manage` | 5 | POST/PUT/DELETE limits, POST limits/bulk, POST cleanup |

Авторизациясыз 2 ішкі эндпоинт: `POST /log` (бэкендтен логтау) және `GET /check/{service_type}` (лимиттерді тексеру).

### claude_code құқықтар матрицасы (claude_code.py)

| Деңгей | Саны | Эндпоинттер |
|---------|--------|-----------|
| `manage` | 4 | GET status, POST start, POST stop, POST execute |

WebSocket `/ws/claude-code` whitelist-і бар өзінің `_ws_auth`-ын пайдаланады — өзгеріссіз.

### settings/legal құқықтар матрицасы (legal.py)

| Деңгей | Саны | Эндпоинттер |
|---------|--------|-----------|
| `view` | 1 | GET consents/check/{user_id} (PR #420) |
| `manage` | 4 | GET consents/{user_id}, POST revoke, GET stats, POST gdpr/delete |

Авторизациясыз 7 жария эндпоинт: GET/POST consent grant/grant-bulk/grant-required (виджеттер/боттар), GET privacy-policy, GET terms, GET consent-types.

### auth.py — инфрақұрылымдық роутер

13 эндпоинт (өздігінен тіркелуді қоса). PR #366-дан бастап:
- `POST /login` — `create_session()`-ға `workspace_id=1` береді
- `GET /me` — жауапта `workspace_id` қайтарады
- `PUT /profile` — `require_own_account_edit` Depends пайдаланады: өз аккаунтын `guest`-тен басқа кез келген пайдаланушы өзгерте алады
- `POST /change-password` — `require_own_account_edit` Depends пайдаланады, жаңа токенге `workspace_id` береді, rate-limit `RATE_LIMIT_AUTH` (PR #418)
- `DELETE /sessions/{jti}` — inline `level_gte(user.permissions.get("users", ""), "manage")`
- Қалғандары (`GET /sessions`, `GET /permissions`, `GET /status`, `GET /profile`) — RBAC-gate-сіз `get_current_user`
- `GET /signup/config`, `POST /signup/challenge`, `POST /register`, `POST /recover` — жария, rate-limit-пен (өздігінен тіркелу және 12 сөз бойынша қалпына келтіру)

### roles құқықтар матрицасы (roles.py)

| Деңгей | Саны | Эндпоинттер |
|---------|--------|-----------|
| `manage` | 5 | GET list, POST create, GET detail, PUT update, DELETE |

Барлық 5 эндпоинт `users:manage` пайдаланады. Рөлдерді басқару — owner мен admin-ге қолжетімді әкімшілік функция.

## Frontend

Фронтенд барлық қолжетімділік тексерістері үшін `GET /admin/auth/permissions` деректерін пайдаланады. Хардкодталған рөлдік тексерістер (`isAdmin`/`isGuest`/`isWeb`) permission-функциялармен ауыстырылды (#361).

### Auth Store (`stores/auth.ts`)

Жүйеге кіргенде және инициализация кезінде (localStorage-тан қалпына келтіру) фронтенд `fetchPermissions()` → `GET /admin/auth/permissions` шақырады. Нәтиже `permissions: Record<string, string>` ішінде сақталады.

**Permission-функциялар:**

| Функция | Логика | Мысал |
|---------|--------|--------|
| `hasModule(mod)` | `mod in permissions` | `hasModule('speech')` — TTS-ке қолжетімділік бар ма |
| `canView(mod)` | деңгей ≥ 1 (view) | `canView('audit')` |
| `canEdit(mod)` | деңгей ≥ 2 (edit) | `canEdit('kanban')` — тапсырмаларды өңдей алады |
| `canManage(mod)` | деңгей ≥ 3 (manage) | `canManage('system')` — сервистерді басқара алады |

`isAdmin` `computed(() => canManage('users'))` ретінде сақталған — App.vue ішіндегі рөл badge-і үшін.

### Роутер (`router.ts`)

Route meta `minRole`/`excludeRoles` орнына `module` және `minLevel` пайдаланады:

```typescript
{ path: '/services', meta: { module: 'system', minLevel: 'manage', localOnly: true } }
{ path: '/llm', meta: { module: 'llm' } }  // minLevel әдепкі бойынша = 'view'
{ path: '/settings', meta: {} }              // module-gate-сіз (self-service)
```

Navigation guard мыналарды тексереді:
1. «Тек чат» режимі (`isChatOnlyUser`: `users: manage` құқығы жоқ, яғни әкімші емес) → кез келген беттен `/chat`-қа redirect
2. `localOnly` + `isCloudMode` → `/chat`-қа redirect
3. `lite` құрастыру нұсқасы — тек ақ тізімдегі жолдарға рұқсат етіледі
4. `module` → `permissions[module]` ≥ `minLevel` (әдепкі бойынша `view`)

### Навигация (`AccordionNav.vue`)

Nav items `module`/`minLevel`/`localOnly` пайдаланады — `isVisible()` арқылы сүзіледі:

```typescript
function isVisible(item: { module?: string; minLevel?: string; localOnly?: boolean }): boolean {
  if (item.localOnly && authStore.isCloudMode) return false
  if (!item.module) return true
  return (LVL[authStore.permissions[item.module]] ?? 0) >= (LVL[item.minLevel || 'view'] ?? 1)
}
```

### Views — inline-тексерістер

| Контекст | Permission-функция | Файлдар |
|----------|-------------------|-------|
| Сервистерді басқару | `canManage('system')` | ServicesView |
| LLM backend, vLLM модельдерін ауыстыру | `canManage('llm')` | LlmView |
| Бөтен сессияларды жою | `canManage('chat')` | ChatView |
| CRM датасетін тазалау | `canManage('sales')` | CrmView |
| Жобаларды басқару | `canManage('kanban')` | KanbanView, KanbanCardDetail |
| Тапсырмалар жасау, sync | `canEdit('kanban')` | KanbanView |
| Drag-n-drop, Gantt | `!canEdit('kanban')` (disabled) | KanbanView |
| XTTS дауыстары, параметрлер | `canEdit('speech')` | TtsView |
| Fine-tune ішіндегі TTS қойындысы | `hasModule('speech')` | FinetuneView |
| Профиль, құпиясөзді ауыстыру | `canEdit('settings')` | SettingsView |

### Demo Mode

`demo/auth.ts` mock `GET /admin/auth/permissions` ұсынады:

| Demo рөлі | Маппинг |
|-----------|---------|
| `admin` | Барлық 16 модуль → `manage` |
| `user`/`web` | 8 модуль `edit` + 3 `view` (users, roles, billing, gsm, claude_code жоқ) |
| `guest` | 7 модуль `view` (dashboard, chat, faq, audit, usage, kanban, sales) |

## Техникалық мәліметтер

### Backend

- **Модельдер**: `db/models.py` ішіндегі `Role`, `RolePermission`, `Workspace`, `WorkspaceMember`, `WorkspaceInvite`
- **Репозиторийлер**: `db/repositories/role.py` ішіндегі `RoleRepository`, `db/repositories/workspace.py` ішіндегі `WorkspaceRepository`
- **Сервистер**: `modules/core/service.py` ішіндегі `RoleService`, `WorkspaceService` (`db/integration.py` ішіндегі backward-compatible алиастар `AsyncRoleManager`, `AsyncWorkspaceManager`)
- **Auth-хелперлер**: `auth_manager.py` ішіндегі `level_gte()`, `get_user_permissions()`, `require_permission()`, `user_has_level()`, `invalidate_permissions_cache()`
- **Кэштер**: `auth_manager.py` ішіндегі `PermissionsCache` (role_name → permissions), `MemberRoleCache` ((user_id, workspace_id) → role_name)
- **JWT**: `TokenPayload.workspace_id` (default 1), `User.workspace_id` — `create_access_token()` және `create_session()`-ға беріледі
- **Роутер**: `app/routers/roles.py` (5 CRUD-эндпоинт, барлығы `require_permission("users", "manage")`)
- **Сидинг**: `modules/core/startup.py` ішіндегі `seed_system_roles()` + `seed_default_workspace()` (идемпотентті, іске қосу кезінде)
- **Миграциялар**: `20260222_0003_create_roles_permissions.py` (roles), `20260223_0005_add_workspaces.py` (workspaces, workspace_members, workspace_invites, user_sessions.workspace_id), `20260223_0006_add_workspace_id_to_resources.py` (13 ресурстық кестедегі workspace_id), `20260223_0007_add_user_identities.py` (user_identities, users.username/password_hash nullable, users.email)

### Құқықтарды тексеру

**1-нұсқа — dependency (ұсынылады).** `require_permission(module, min_level)` — FastAPI-тәуелділігінің фабрикасы. Деңгейді тексереді, `user.permissions` толтырады, құқықтар жеткіліксіз болса 403 қайтарады:

```python
from auth_manager import require_permission, user_has_level, User

@router.get("/items")
async def list_items(user: User = Depends(require_permission("chat", "view"))):
    # user.permissions толтырылып қойған
    ...

@router.delete("/items/{id}")
async def delete_item(id: int, user: User = Depends(require_permission("chat", "manage"))):
    ...
```

**2-нұсқа — inline-тексеріс.** `user_has_level(user, module, min_level)` — эндпоинт ішіндегі қосымша тексерістерге арналған синхронды хелпер. `user.permissions` алдын ала толтырылған болуын талап етеді (`require_permission` арқылы):

```python
@router.put("/items/{id}")
async def update_item(id: int, user: User = Depends(require_permission("chat", "edit"))):
    if user_has_level(user, "chat", "manage"):
        # manage-деңгейі бөтен жазбаларды жаңарта алады
        ...
```

**3-нұсқа — қолмен сұрау.** `get_user_permissions(user)` — async-функция, `MemberRoleCache` + `PermissionsCache` пайдаланады. Dependency — `get_current_user` болатын, бірақ inline RBAC-тексеріс қажет self-service роутерлерде (auth.py) қолданылады:

```python
from auth_manager import get_current_user, get_user_permissions, level_gte

@router.delete("/sessions/{jti}")
async def delete_session(jti: str, user: User = Depends(get_current_user)):
    user.permissions = await get_user_permissions(user)
    if not level_gte(user.permissions.get("users", ""), "manage"):
        # non-manage users can only revoke their own sessions
        ...
```

### Құқықтарды шешу (flow)

```
JWT (workspace_id) → MemberRoleCache.get(user_id, workspace_id)
  → cache miss → async_workspace_manager.get_member_role_name(user_id, workspace_id)
    → SELECT role_name FROM workspace_members WHERE user_id=? AND workspace_id=?
  → role_name → PermissionsCache.get(role_name)
    → cache miss → async_role_manager.get_by_name(role_name) → permissions dict
```

### Кэштер

| Кэш | Кілт → Мән | Инвалидация |
|-----|-----------------|-------------|
| `MemberRoleCache` | `(user_id, workspace_id) → role_name` | `invalidate_user(user_id)`, `invalidate_workspace(workspace_id)` |
| `PermissionsCache` | `role_name → Dict[module, level]` | `roles.py`-дан `invalidate_permissions_cache(role_name)` |
| `SessionCache` | `jti → user_id` | `remove(jti)`, `remove_all_for_user(user_id)` |

---

← [[Settings]] | [[Home]] | [[API-Reference]] →
