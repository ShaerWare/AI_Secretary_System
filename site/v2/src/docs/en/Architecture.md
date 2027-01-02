<!--
source: adfaf9ee7f2c
name: System architecture
description: Sekretar24 technical architecture: the orchestrator, the modular infrastructure (EventBus, TaskRegistry, HealthRegistry) and the migration plan.
-->
# Architecture

Sekretar24 technical architecture: the current state, the modular infrastructure and the migration plan.

## Overview

```
┌──────────────────────────────────────────────────────────────┐
│                  Orchestrator (port 8002)                     │
│  orchestrator.py + modules/*/router*.py (~50 routers)        │
│  ┌────────────────────────────────────────────────────────┐  │
│  │        Vue 3 Admin Panel (25 views, PWA)                │  │
│  │                admin/dist/                              │  │
│  └────────────────────────────────────────────────────────┘  │
│  ┌────────────────────────────────────────────────────────┐  │
│  │        modules/core/ (Phase 0)                          │  │
│  │  EventBus · TaskRegistry · HealthRegistry               │  │
│  └────────────────────────────────────────────────────────┘  │
└────────────┬──────────────┬──────────────┬───────────────────┘
             │              │              │
     ┌───────┴──┐    ┌──────┴───┐   ┌─────┴─────┐
     │ LLM      │    │ TTS      │   │ STT       │
     │ vLLM /   │    │ XTTS v2 /│   │ Vosk /    │
     │ Cloud    │    │ Piper    │   │ Whisper   │
     └──────────┘    └──────────┘   └───────────┘
```

**Processing pipeline:** User message → FAQ check (instant answer) OR LLM → TTS → Audio response

**Deployment profiles** (`DEPLOYMENT_MODE`): `full` (everything), `cloud` (no GPU/TTS/STT/GSM), `local` (= full).

## Current state

### Current state after Phase 4

| Component | Size | What it contains |
|-----------|--------|-------------|
| `orchestrator.py` | ~440 lines | Pure wiring: imports, middleware, registration of ~50 routers, calls to domain init functions, static files |
| `db/models.py` | ~200 lines (facade) | Re-export of models from `modules/*/models.py` (70 models) |
| `db/integration.py` | ~100 lines (facade) | Import of singletons and classes from `modules/*/service.py` under their old names |

### What is already well structured

| Component | Description |
|-----------|----------|
| `app/routers/` | 29 re-export facades (1–3 lines), the logic is in `modules/*/router*.py`; new routers are wired directly from `modules/` |
| `db/repositories/` | 46 files, clean isolation, `BaseRepository` with generic CRUD |
| `telegram_bot/`, `whatsapp_bot/` | Separate processes, communicate via the HTTP API |
| `app/services/` | Domain services (amoCRM, Wiki RAG, backup and others) |
| `app/dependencies.py` | `ServiceContainer` — DI via FastAPI `Depends` |

---

## Modular infrastructure (`modules/`)

### Phase 0: Core (`modules/core/`)

> **Status:** implemented (PR [#497](https://github.com/ShaerWare/AI_Secretary_System/pull/497), issue [#490](https://github.com/ShaerWare/AI_Secretary_System/issues/490))

The foundation for the modular decomposition. Three components used by all domain modules.

```
modules/core/
├── __init__.py          ← re-export of EventBus, TaskRegistry, HealthRegistry, ConfigChanged, etc.
├── events.py            ← EventBus + BaseEvent + domain events
├── tasks.py             ← TaskRegistry + TaskInfo
├── health.py            ← HealthRegistry + HealthStatus
├── startup.py           ← seed, setup_event_subscriptions(), init_internet_monitor, graceful_shutdown
├── internet_monitor.py  ← InternetMonitor
├── protocols.py         ← AuthService Protocol (target contract)
└── schemas.py           ← UserInfo, LoginResult, TokenInfo, RoleInfo, WorkspaceInfo, etc.
```

Similar `protocols.py` and `schemas.py` exist in every domain:

```
modules/knowledge/protocols.py  ← KnowledgeService Protocol
modules/knowledge/schemas.py    ← SearchResult, CollectionInfo, DocumentInfo, SyncResult, FAQEntryInfo
modules/llm/protocols.py        ← LLMService Protocol
modules/llm/schemas.py          ← LLMConfig, ProviderInfo, StreamChunk, ToolCall, TokenUsage
modules/chat/protocols.py       ← ChatService Protocol
modules/chat/schemas.py         ← SessionInfo, MessageInfo, ShareInfo, StreamChunk
```

### Import

```python
from modules.core import EventBus, BaseEvent, TaskRegistry, TaskInfo, HealthRegistry, HealthStatus
```

---

### EventBus

An in-process asynchronous event bus that decouples inter-module interaction.

**Principles:**
- Handlers are async callables, run concurrently via `asyncio.gather`
- Handler errors are **logged** but **not propagated** to the publisher
- `publish()` waits for all handlers to finish (not fire-and-forget)
- Typed routing — a handler receives only events of its own type

**API:**

| Method | Description |
|-------|----------|
| `subscribe(event_type, handler)` | Subscribe an async handler to an event type |
| `publish(event)` | Publish an event to all subscribers |
| `clear()` | Remove all handlers (for tests) |

**Example:**

```python
from dataclasses import dataclass
from modules.core import EventBus, BaseEvent

@dataclass
class UserCreated(BaseEvent):
    user_id: int
    username: str

bus = EventBus()

async def on_user_created(event: UserCreated):
    print(f"New user: {event.username} (id={event.user_id})")

bus.subscribe(UserCreated, on_user_created)
await bus.publish(UserCreated(user_id=42, username="alice"))
```

**Infrastructure (Phase 5.1):**

- **Singleton:** `ServiceContainer.event_bus` (`app/dependencies.py`) — available via `get_container().event_bus`
- **Subscriptions:** registered in `setup_event_subscriptions()` (`modules/core/startup.py`), called at startup before services are initialized
- **Canonical place for events:** `modules/core/events.py` (core events) and `modules/{domain}/events.py` (domain events)

**Active events:**

| Event | File | Publisher | Subscriber |
|---------|------|----------|-----------|
| `InternetStatusChanged` | `modules/core/events.py` | `InternetMonitor` | — (GSM, future) |
| `UserRoleChanged` | `modules/core/events.py` | `WorkspaceService.update_member_role()` | `on_user_role_changed` → cache invalidation + session revocation |
| `SessionRevoked` | `modules/core/events.py` | `UserService` (password/role/deactivation), `WorkspaceService.remove_member()` | `on_session_revoked` → cache invalidation + session revocation |
| `DatasetSynced` | `modules/core/events.py` | CRM/ecommerce/kanban routers | `setup_knowledge_event_subscriptions()` → create collection + documents + reload RAG |
| `KnowledgeUpdated` | `modules/knowledge/events.py` | FAQ CRUD in `router_faq.py` | `setup_llm_event_subscriptions()` → reload FAQ cache |
| `WidgetSessionCreated` | `modules/channels/widget/events.py` | `widget/router_public.py` (first message) | `setup_crm_event_subscriptions()` → create an amoCRM lead |
| `WidgetMessageSent` | `modules/channels/widget/events.py` | `widget/router_public.py` (every reply) | `setup_crm_event_subscriptions()` → note in the amoCRM lead |
| `WidgetContactSubmitted` | `modules/channels/widget/events.py` | `widget/router_public.py` (contact form) | `setup_crm_event_subscriptions()` → contact + link to the amoCRM lead |
| `WhatsAppSessionCreated` | `modules/channels/whatsapp/events.py` | `modules/chat/router.py` (first message of a WhatsApp session) | `setup_crm_event_subscriptions()` → amoCRM contact + lead |
| `WhatsAppMessageSent` | `modules/channels/whatsapp/events.py` | `modules/chat/router.py` (every reply), `modules/outbound/service.py` (approved reply) | `setup_crm_event_subscriptions()` → note in the amoCRM lead |
| `BotProcessDied` | `modules/channels/events.py` | `watch_bot_processes()` (periodic task, 30s) | `setup_channel_event_subscriptions()` → audit + auto-restart with backoff |
| `ConfigChanged` | `modules/core/events.py` | `ConfigService.set()`, `set_telegram()`, `set_widget()` | `on_config_changed` → audit log of the config change |

---

### TaskRegistry

A registry of named background tasks with lifecycle management.

**Two task types:**
- **Periodic** (`interval=N`) — run in a loop: run → sleep N seconds → repeat
- **One-off** (`interval=None`) — run once and finish

**Statuses:** `pending` → `running` → `completed` | `failed` | `cancelled`

**API:**

| Method | Description |
|-------|----------|
| `register(name, coro_fn, *, interval=None, initial_delay=0)` | Register a task |
| `start_all()` | Create an `asyncio.Task` for every registered task |
| `cancel_all(timeout=10.0)` | Cancel all tasks and wait for them to finish |
| `list_tasks()` → `list[TaskInfo]` | Information about all tasks |

**Error behavior:**
- Periodic task: the error is logged, the task keeps running
- One-off task: the error is logged, status `failed`
- `CancelledError`: status `cancelled`, the exception is re-raised (clean shutdown)

**Example:**

```python
from modules.core import TaskRegistry

registry = TaskRegistry()

async def cleanup_sessions():
    # remove expired sessions
    ...

async def send_welcome_email():
    # one-off task
    ...

registry.register("session-cleanup", cleanup_sessions, interval=3600)
registry.register("welcome-email", send_welcome_email, initial_delay=5)

await registry.start_all()   # start all tasks
# ...
await registry.cancel_all()  # graceful shutdown
```

---

### HealthRegistry

A registry of module health checks with status aggregation.

**Aggregation logic:**
- All `ok` → overall status `ok`
- At least one `degraded` → overall status `degraded`
- At least one `error` → overall status `error`

**Protection:** each check runs with its own timeout (`asyncio.wait_for`). A timeout or exception → `error`.

**API:**

| Method | Description |
|-------|----------|
| `register(name, check)` | Register an async health check |
| `check_all(timeout=5.0)` → `dict` | Run all checks in parallel |

**`check_all()` result format:**

```json
{
  "status": "ok | degraded | error",
  "checks": {
    "database": {"status": "ok", "details": {"tables": 54}},
    "redis": {"status": "degraded", "details": {"reason": "high latency"}}
  }
}
```

**Example:**

```python
from modules.core import HealthRegistry, HealthStatus

registry = HealthRegistry()

async def check_database():
    # check the DB connection
    return HealthStatus(status="ok", details={"tables": 54})

async def check_redis():
    # check Redis
    return HealthStatus(status="ok", details={"connected": True})

registry.register("database", check_database)
registry.register("redis", check_redis)

result = await registry.check_all(timeout=5.0)
print(result["status"])  # "ok"
```

---

### Phase 1: Domain models (`modules/*/models.py`)

> **Status:** implemented (PR [#499](https://github.com/ShaerWare/AI_Secretary_System/pull/499), issue [#491](https://github.com/ShaerWare/AI_Secretary_System/issues/491))

54 SQLAlchemy models were split out of the monolithic `db/models.py` into domain files. `db/models.py` became a re-export facade (~200 lines).

```
modules/
├── core/models.py           ← User, UserSession, Role, Workspace, SystemConfig, ...
├── chat/models.py           ← ChatSession, ChatMessage, ChatShare
├── knowledge/models.py      ← FAQEntry, KnowledgeDocument, KnowledgeCollection
├── channels/telegram/models.py  ← BotInstance, TelegramSession
├── channels/whatsapp/models.py  ← WhatsAppInstance
├── channels/widget/models.py    ← WidgetInstance
├── kanban/models.py         ← KanbanTask, KanbanTaskDependency, KanbanChecklistItem, ...
├── monitoring/models.py     ← AuditLog, PaymentLog
├── llm/models.py            ← CloudLLMProvider, LLMPreset
├── speech/models.py         ← TTSPreset
├── crm/models.py            ← AmoCRMConfig, AmoCRMSyncLog
├── ecommerce/models.py      ← WooCommerceConfig
├── telephony/models.py      ← GSMCallLog, GSMSMSLog
├── admin/models.py          ← ResourceShare
├── claude_code/models.py    ← ClaudeCodeConversation, ClaudeCodeProject
└── sales/models.py          ← BotAgentPrompt, BotSegment, BotUserProfile, ...
```

---

### Phase 2.1: Domain services (`modules/*/service.py`)

> **Status:** implemented (PR [#504](https://github.com/ShaerWare/AI_Secretary_System/pull/504), issue [#501](https://github.com/ShaerWare/AI_Secretary_System/issues/501))

31 manager classes were extracted from `db/integration.py` into 15 domain files. Naming: `AsyncXManager` → `XService`. Additive-only — `db/integration.py` is unchanged for now.

| Module | File | Services |
|--------|------|---------|
| `modules/core/` | `service.py` | `DatabaseService`, `UserService`, `UserSessionService`, `RoleService`, `WorkspaceService`, `ConfigService`, `UserIdentityService` |
| `modules/chat/` | `facade.py` | `ChatServiceImpl` (Phase 7.4 facade — wraps CRUD + LLM generation + sharing) |
| `modules/chat/` | `service.py` | `ChatService`, `ChatShareService` |
| `modules/knowledge/` | `service.py` | `FAQService`, `KnowledgeDocService`, `KnowledgeCollectionService`, `GitHubRepoProjectService` |
| `modules/channels/telegram/` | `service.py` | `BotInstanceService`, `TelegramSessionService` |
| `modules/channels/whatsapp/` | `service.py` | `WhatsAppInstanceService` |
| `modules/channels/widget/` | `service.py` | `WidgetInstanceService` |
| `modules/kanban/` | `service.py` | `KanbanService`, `KanbanProjectService` |
| `modules/claude_code/` | `service.py` | `ClaudeCodeService`, `ClaudeCodeProjectService` |
| `modules/llm/` | `service.py` | `CloudProviderService` |
| `modules/monitoring/` | `service.py` | `AuditService`, `PaymentService` |
| `modules/admin/` | `service.py` | `ResourceShareService` |
| `modules/speech/` | `service.py`, `streaming.py` | `PresetService`, `StreamingTTSManager` |
| `modules/crm/` | `service.py` | `AmoCRMService` |
| `modules/ecommerce/` | `service.py` | `WooCommerceService` |
| `modules/telephony/` | `service.py` | `GSMService` |

**Import:** `from modules.chat.service import chat_service` (direct, preferred) or `from db.integration import async_chat_manager` (backward-compatible alias). Singletons are created in the domain `service.py` files and imported by the facade.

**Known issue — circular import:** domain `__init__.py` files **must not** be used to re-export services. The chain: `db/models.py` → `modules/X/__init__.py` → `service.py` → `db/repositories` → `db/models.py` (a cycle). Services are imported directly: `from modules.chat.service import ChatService`. To be solved in Phase 3+ (removing eager imports in `db/models.py`).

---

### Phase 2.2: The `db/integration.py` facade

> **Status:** implemented (PR [#506](https://github.com/ShaerWare/AI_Secretary_System/pull/506), issue [#502](https://github.com/ShaerWare/AI_Secretary_System/issues/502))

The monolithic `db/integration.py` (2688 lines) was replaced with a ~100-line facade. The file imports classes and singletons from domain modules and re-exports them under their old names:

```python
from modules.chat.service import ChatService as AsyncChatManager
from modules.chat.service import chat_service as async_chat_manager
# ... 29 classes, 30 singletons, 3 lifecycle functions
```

Zero changes in the 28 consumer files.

---

### Phase 3.1: Singletons in domain services

> **Status:** implemented (PR [#516](https://github.com/ShaerWare/AI_Secretary_System/pull/516), issue [#508](https://github.com/ShaerWare/AI_Secretary_System/issues/508))

30 singletons were moved from the `db/integration.py` facade into the domain `modules/*/service.py` files. Each service file creates an instance with a clean name:

```python
# modules/kanban/service.py
kanban_service = KanbanService()
kanban_project_service = KanbanProjectService()
```

The facade now **imports** the ready-made singletons instead of creating them:
```python
from modules.kanban.service import kanban_service as async_kanban_manager
```

Both import paths lead to the same object (`async_kanban_manager is kanban_service`).

---

### Phase 3.2: Routers — ecommerce, crm, telephony, speech

> **Status:** implemented (PR [#518](https://github.com/ShaerWare/AI_Secretary_System/pull/518), issue [#509](https://github.com/ShaerWare/AI_Secretary_System/issues/509))

6 "leaf" routers (with no inter-router dependencies) were moved from `app/routers/` into domain modules. All imports from `db.integration` were replaced with direct imports from domain services. The original files became thin facades (1-3 lines).

| Old file | New file | Key changes |
|---|---|---|
| `app/routers/woocommerce.py` | `modules/ecommerce/router.py` | 4 db.integration → domain imports |
| `app/routers/amocrm.py` | `modules/crm/router.py` | 4 db.integration → domain imports, dual router (`router` + `webhook_router`) |
| `app/routers/gsm.py` | `modules/telephony/router.py` | 9 inline db.integration → 2 top-level domain imports |
| `app/routers/tts.py` | `modules/speech/router_tts.py` | 1 db.integration → domain import |
| `app/routers/stt.py` | `modules/speech/router_stt.py` | No changes (0 db.integration imports) |
| `app/routers/services.py` | `modules/speech/router_services.py` | No changes (0 db.integration imports) |

Import replacements:
- `async_audit_logger` → `audit_service` from `modules.monitoring.service`
- `async_knowledge_collection_manager` → `knowledge_collection_service` from `modules.knowledge.service`
- `async_knowledge_doc_manager` → `knowledge_doc_service` from `modules.knowledge.service`
- `async_woocommerce_manager` → `woocommerce_service` from `modules.ecommerce.service`
- `async_amocrm_manager` → `amocrm_service` from `modules.crm.service`
- `async_preset_manager` → `preset_service` from `modules.speech.service`
- `async_config_manager` (inline) → `config_service` from `modules.core.service`
- `async_gsm_manager` (inline) → `gsm_service` from `modules.telephony.service`

---

### Phase 3.3: Routers — kanban, claude_code, knowledge

> **Status:** implemented (PR [#520](https://github.com/ShaerWare/AI_Secretary_System/pull/520), issue [#510](https://github.com/ShaerWare/AI_Secretary_System/issues/510))

5 routers with complex dependencies were moved into domain modules. All imports from `db.integration` were replaced with direct imports from domain services. The original files became 1-line facades.

| Old file | New file | Key changes |
|---|---|---|
| `app/routers/faq.py` | `modules/knowledge/router_faq.py` | 2 db.integration → domain imports |
| `app/routers/wiki_rag.py` | `modules/knowledge/router_wiki_rag.py` | 3 db.integration → domain imports |
| `app/routers/github_repos.py` | `modules/knowledge/router_github_repos.py` | 4 db.integration → domain imports |
| `app/routers/kanban.py` | `modules/kanban/router.py` | 5 top-level + 1 inline → 4 top-level domain imports |
| `app/routers/claude_code.py` | `modules/claude_code/router.py` | 8 inline → 2 top-level (claude_code_service, claude_code_project_service) |

Import replacements:
- `async_audit_logger` → `audit_service` from `modules.monitoring.service`
- `async_faq_manager` → `faq_service` from `modules.knowledge.service`
- `async_knowledge_collection_manager` → `knowledge_collection_service` from `modules.knowledge.service`
- `async_knowledge_doc_manager` → `knowledge_doc_service` from `modules.knowledge.service`
- `async_github_repo_project_manager` → `github_repo_project_service` from `modules.knowledge.service`
- `async_kanban_manager` → `kanban_service` from `modules.kanban.service`
- `async_kanban_project_manager` → `kanban_project_service` from `modules.kanban.service`
- `async_claude_code_manager` → `claude_code_service` from `modules.claude_code.service`
- `async_claude_code_project_manager` → `claude_code_project_service` from `modules.claude_code.service`

Details:
- **claude_code.py** — all 8 inline `from db.integration import` statements inside functions were replaced with 2 top-level imports from the domain service
- **kanban.py** — cross-domain dependencies: kanban → claude_code (cc-sessions), kanban → knowledge (dataset-sync/status/clear)
- **Lazy imports** from `app.services.*` and `app.dependencies` were left lazy (not part of Phase 3)

---

### Phase 3.4: Routers — channels + sales

> **Status:** implemented (PR [#530](https://github.com/ShaerWare/AI_Secretary_System/pull/530), issue [#511](https://github.com/ShaerWare/AI_Secretary_System/issues/511))

5 channel and sales routers were moved into domain modules. All imports from `db.integration` were replaced with direct imports from domain services. The original files became 1-line facades.

| Old file | New file | Key changes |
|---|---|---|
| `app/routers/telegram.py` (1031 lines) | `modules/channels/telegram/router.py` | 6 db.integration → domain imports |
| `app/routers/whatsapp.py` (488 lines) | `modules/channels/whatsapp/router.py` | 3 db.integration → domain imports |
| `app/routers/widget.py` (434 lines) | `modules/channels/widget/router.py` | 4 db.integration → domain imports |
| `app/routers/bot_sales.py` (1003 lines) | `modules/sales/router_bot_sales.py` | 2 db.integration → domain imports |
| `app/routers/yoomoney_webhook.py` (119 lines) | `modules/sales/router_yoomoney.py` | 1 db.integration → domain import |

Import replacements:
- `async_audit_logger` → `audit_service` from `modules.monitoring.service`
- `async_bot_instance_manager` → `bot_instance_service` from `modules.channels.telegram.service`
- `async_config_manager` → `config_service` from `modules.core.service`
- `async_payment_manager` → `payment_service` from `modules.monitoring.service`
- `async_resource_share_manager` → `resource_share_service` from `modules.admin.service`
- `async_telegram_manager` → `telegram_session_service` from `modules.channels.telegram.service`
- `async_whatsapp_instance_manager` → `whatsapp_instance_service` from `modules.channels.whatsapp.service`
- `async_widget_instance_manager` → `widget_instance_service` from `modules.channels.widget.service`

Details:
- **bot_sales.py** — 13 direct imports from `db.repositories.*` were left as is (not `db.integration`, outside the Phase 3 scope)
- **yoomoney_webhook.py** — 1 direct import of `BotInstanceRepository` was left as is
- **Lazy imports** (`app.services.yoomoney_service`, `fastapi.responses.HTMLResponse`) were left lazy
- **Non-db imports** (`multi_bot_manager`, `whatsapp_manager`, `app.cors_middleware`) were left unchanged

---

### Phase 3.5: Routers — core + admin

> **Status:** implemented (PR [#532](https://github.com/ShaerWare/AI_Secretary_System/pull/532), issue [#512](https://github.com/ShaerWare/AI_Secretary_System/issues/512))

6 core/admin routers were moved into domain modules. All imports from `db.integration` were replaced with direct imports from domain services. The original files became 1-line facades.

| Old file | New file | Key changes |
|---|---|---|
| `app/routers/auth.py` (182 lines) | `modules/core/router_auth.py` | 3 db.integration → domain imports |
| `app/routers/roles.py` (139 lines) | `modules/core/router_roles.py` | 2 db.integration → domain imports |
| `app/routers/workspace.py` (273 lines) | `modules/core/router_workspace.py` | 4 db.integration → domain imports |
| `app/routers/backup.py` (189 lines) | `modules/admin/router_backup.py` | Clean move (0 db.integration imports) |
| `app/routers/legal.py` (637 lines) | `modules/admin/router_legal.py` | 1 inline db.integration → domain import |
| `app/routers/github_webhook.py` (317 lines) | `modules/admin/router_github_webhook.py` | 1 inline db.integration → domain import |

Import replacements:
- `async_audit_logger` → `audit_service` from `modules.monitoring.service`
- `async_session_manager` → `user_session_service` from `modules.core.service`
- `async_user_manager` → `user_service` from `modules.core.service`
- `async_role_manager` → `role_service` from `modules.core.service`
- `async_workspace_manager` → `workspace_service` from `modules.core.service`
- `async_kanban_project_manager` → `kanban_project_service` from `modules.kanban.service`

Details:
- **backup.py** — 0 imports from `db.integration`, uses `app.services.backup_service` — a clean move with no changes
- **legal.py** — 1 inline `from db.integration import async_audit_logger` inside `admin_gdpr_delete_data`, replaced with `from modules.monitoring.service import audit_service`
- **github_webhook.py** — 1 inline `from db.integration import async_kanban_project_manager` inside `_handle_issue_event`, replaced with `from modules.kanban.service import kanban_project_service`

---

### Phase 3.6: Routers — monitoring, chat, llm

> **Status:** implemented (PR [#534](https://github.com/ShaerWare/AI_Secretary_System/pull/534), issue [#513](https://github.com/ShaerWare/AI_Secretary_System/issues/513))

The last 5 routers were moved into domain modules. All imports from `db.integration` were replaced with direct imports from domain services. **All 28 routers are migrated — Phase 3 is complete.**

| Old file | New file | Key changes |
|---|---|---|
| `app/routers/audit.py` (126 lines) | `modules/monitoring/router_audit.py` | Clean move (0 db.integration imports) |
| `app/routers/usage.py` (301 lines) | `modules/monitoring/router_usage.py` | Clean move (0 db.integration imports) |
| `app/routers/monitor.py` (246 lines) | `modules/monitoring/router_monitor.py` | Clean move (0 db.integration imports) |
| `app/routers/chat.py` (1176 lines) | `modules/chat/router.py` | 7 db.integration → domain imports |
| `app/routers/llm.py` (1633 lines) | `modules/llm/router.py` | 2 db.integration → domain imports |

Import replacements (9):
- `async_chat_manager` → `chat_service` from `modules.chat.service`
- `async_chat_share_manager` → `chat_share_service` from `modules.chat.service`
- `async_bot_instance_manager` → `bot_instance_service` from `modules.channels.telegram.service`
- `async_whatsapp_instance_manager` → `whatsapp_instance_service` from `modules.channels.whatsapp.service`
- `async_widget_instance_manager` → `widget_instance_service` from `modules.channels.widget.service`
- `async_cloud_provider_manager` → `cloud_provider_service` from `modules.llm.service`
- `async_knowledge_collection_manager` → `knowledge_collection_service` from `modules.knowledge.service`
- `async_audit_logger` → `audit_service` from `modules.monitoring.service`

Details:
- **audit.py, usage.py, monitor.py** — 0 imports from `db.integration`, a clean move
- **chat.py** — SSE streaming + RAG logic, 7 cross-domain imports (telegram, whatsapp, widget, knowledge, llm)
- **llm.py** — the largest router (1633 lines, 37 routes), inline `db.repositories` / `db.database` imports were left as is
- **monitor.py** — conditional registration in cloud mode, the condition stays in `orchestrator.py`

---

## Phase 4: Decomposing orchestrator.py

### Phase 4.1: StreamingTTSManager → modules/speech/streaming.py

> **Status:** implemented (PR [#564](https://github.com/ShaerWare/AI_Secretary_System/pull/564), issue [#546](https://github.com/ShaerWare/AI_Secretary_System/issues/546))

The `StreamingTTSManager` class (220 lines) was extracted from `orchestrator.py` into `modules/speech/streaming.py`. The manager provides parallel TTS synthesis during LLM streaming: it accumulates text, splits it into sentences, synthesizes them in a `ThreadPoolExecutor` and caches the merged audio.

**Key decisions:**
- `numpy` — lazy import inside `_cache_full_audio()` (avoids import errors in cloud mode without a GPU)
- The global variable `streaming_tts_manager` was moved into `ServiceContainer` (Phase 4.7b)
- `synthesize_with_current_voice()` was moved to `modules/compat/router.py` in Phase 4.3 (rewritten to use `get_container()`)
- 5 unused imports were removed from the orchestrator (`hashlib`, `re`, `OrderedDict`, `ThreadPoolExecutor`, `numpy`)

**Result:** orchestrator.py: 4287 → 4062 lines (−225)

---

### Phase 4.2: Widget public endpoints → modules/channels/widget/router_public.py

> **Status:** implemented (PR [#566](https://github.com/ShaerWare/AI_Secretary_System/pull/566), issue [#547](https://github.com/ShaerWare/AI_Secretary_System/issues/547))

6 public (no auth) widget endpoints + 4 helper functions were extracted from `orchestrator.py` into `modules/channels/widget/router_public.py`.

**Endpoints:**
- `GET /widget.js` — dynamic generation of the JS script
- `GET /widget/status` — enabled check
- `POST /widget/chat/session` — create a session
- `GET /widget/chat/session/{id}` — get it with history
- `POST /widget/chat/session/{id}/stream` — SSE streaming of the reply
- `POST /widget/chat/session/{id}/contacts` — contacts → amoCRM

**Key decisions:**
- Imports modernized: `async_*_manager` → domain singletons (`widget_instance_service`, `chat_service`, `config_service`, `cloud_provider_service`, `user_identity_service`)
- amoCRM helpers were left lazy (try/except) for graceful degradation
- Widget path: `Path(__file__).parents[3]` (accounts for the module depth)
- 4 unused imports were removed from the orchestrator

**Result:** orchestrator.py: 4062 → 3544 lines (−518)

---

### Phase 4.3: Legacy/compat + core health → modules/compat/ + modules/core/

> **Status:** implemented (PR [#568](https://github.com/ShaerWare/AI_Secretary_System/pull/568), issue [#548](https://github.com/ShaerWare/AI_Secretary_System/issues/548))

Legacy telephony, OpenAI-compatible and core health endpoints were extracted from `orchestrator.py`.

**modules/compat/router.py** (~510 lines):
- 5 Pydantic models (`ConversationRequest`, `TTSRequest`, `OpenAISpeechRequest`, `ChatMessage`, `ChatCompletionRequest`)
- `synthesize_with_current_voice()` — a helper that picks the TTS engine (rewritten to use `get_container()`)
- 5 legacy telephony endpoints: `POST /tts`, `POST /stt`, `POST /chat`, `POST /process_call`, `POST /reset_conversation`
- 4 OpenAI-compatible endpoints: `GET /v1/models`, `GET /v1/voices`, `POST /v1/audio/speech`, `POST /v1/chat/completions`

**modules/core/router_health.py** (~110 lines):
- `GET /` — root status
- `GET /health` — full diagnostics (services, database, internet monitor, streaming TTS stats)
- `GET /admin/deployment-mode` — the current profile

**Key decisions:**
- All accesses to global variables (`voice_service`, `llm_service`, `stt_service`, etc.) were replaced with `get_container()` → `container.*`
- 4 dead duplicates were removed (3 auth endpoints + `/admin/status`) that were shadowed by routers registered earlier
- `DEPLOYMENT_MODE` is read with `os.getenv()` in each module (no dependency on a global in the orchestrator)

**Result:** orchestrator.py: 3544 → 2875 lines (−669)

---

### Phase 4.4: Finetune endpoints → modules/llm/ + modules/speech/

> **Status:** implemented (PR [#570](https://github.com/ShaerWare/AI_Secretary_System/pull/570), issue [#549](https://github.com/ShaerWare/AI_Secretary_System/issues/549))

All LLM and TTS finetune endpoints were extracted from `orchestrator.py`.

**modules/llm/router_finetune.py** (~260 lines):
- 4 Pydantic models (`DatasetProcessRequest`, `GenerateProjectDatasetRequest`, `FinetuneConfigRequest`, `AdapterRequest`)
- 17 endpoints: dataset (upload, process, config, stats, list, augment, generate-project), training (config, start, stop, status, log), adapters (list, activate, delete)
- Prefix: `/admin/finetune`

**modules/speech/router_finetune.py** (~150 lines):
- 13 endpoints: config, samples (list, upload, delete, transcript), transcribe, prepare, processing-status, train (start, stop, status, log), models
- Prefix: `/admin/tts-finetune`
- `tts_finetune_manager` — optional import (try/except)

**Key decisions:**
- Both routers are registered only when `DEPLOYMENT_MODE != "cloud"` (GPU-only), inside the existing `if` block
- The endpoints do not depend on global services (`voice_service`, `llm_service`) — they work through their own managers
- Removed from the orchestrator: `get_finetune_manager`, `get_tts_finetune_manager`, `TTS_FINETUNE_AVAILABLE`, `File`, `UploadFile`

**Result:** orchestrator.py: 2875 → 2471 lines (−404)

### Phase 4.5: Remaining admin endpoints → modules/speech/ + modules/llm/ + modules/monitoring/

> **Status:** implemented (PR [#572](https://github.com/ShaerWare/AI_Secretary_System/pull/572), issue [#550](https://github.com/ShaerWare/AI_Secretary_System/issues/550))

ALL remaining inline endpoints were extracted from `orchestrator.py`. After this phase the file has **zero** `@app.get/post/put/delete` — only `@app.on_event("startup")` and `@app.on_event("shutdown")` remain.

**modules/speech/router_voices.py** (~205 lines):
- `VoiceRequest` Pydantic model
- 4 endpoints: `GET /admin/voices`, `GET /admin/voice`, `POST /admin/voice`, `POST /admin/voice/test`
- All use `get_container()` instead of global variables

**modules/llm/router_models.py** (~113 lines):
- 10 endpoints: list, scan (start/cancel/status), download (start/cancel/status), delete, search, details
- Prefix: `/admin/models`
- Uses `get_model_manager()`

**modules/monitoring/router_logs.py** (~53 lines):
- 3 endpoints: list, read, stream (SSE)
- Prefix: `/admin/logs`
- SSE streaming uses `require_permission("system", "view")`

**What was removed from orchestrator.py:**
- 52 inline endpoints (35 dead duplicates + 17 unique)
- 18 Pydantic models (all duplicated in the module routers)
- the `get_current_tts_service()` helper
- 16 unused imports

**Key decisions:**
- `router_voices.py` and `router_models.py` are registered inside `if DEPLOYMENT_MODE != "cloud"` (GPU-only)
- `router_logs.py` is registered unconditionally (available in all modes)
- 35 of the 52 endpoints were dead duplicates (shadowed by module routers registered earlier)

**Result:** orchestrator.py: 2471 → 1121 lines (−1350). It contains: imports, middleware, router registration, the startup/shutdown lifecycle, static file serving.

### Phase 4.6: Background tasks → TaskRegistry

> **Status:** implemented (PR [#578](https://github.com/ShaerWare/AI_Secretary_System/pull/578), issue [#551](https://github.com/ShaerWare/AI_Secretary_System/issues/551))

6 background tasks were moved from `asyncio.create_task()` to `TaskRegistry` (Phase 0 infrastructure).

**New files:**

| File | Tasks | Type |
|------|--------|-----|
| `modules/core/maintenance.py` | `cleanup_expired_sessions` (1h), `periodic_vacuum` (7d, initial_delay=24h) | periodic |
| `modules/knowledge/tasks.py` | `build_wiki_embeddings`, `load_collection_indexes` | every 10 min / one-shot |
| `modules/kanban/tasks.py` | `sync_kanban_issues` (15min, initial_delay=60s) | periodic |
| `modules/ecommerce/tasks.py` | `woocommerce_daily_sync` (daily at 23:00 UTC) | one-shot with an internal cron |

**Key decisions:**
- WooCommerce sync is registered as one-shot (it manages its own schedule internally), since TaskRegistry does not support cron
- Wiki RAG tasks use `functools.partial(fn, wiki_rag)` to pass the service
- Core maintenance lives in a separate `maintenance.py` (not `tasks.py`), so it is not confused with the TaskRegistry infrastructure
- `task_registry.cancel_all()` was added to `shutdown_event()` for graceful shutdown

**Result:** orchestrator.py: 1121 → 1030 lines (−91). `asyncio`, `datetime`, `timedelta` were removed from the imports.

### Phase 4.7a: Startup helpers → modules/*/startup.py + graceful shutdown

> **Status:** implemented (PR [#583](https://github.com/ShaerWare/AI_Secretary_System/pull/583), issue [#580](https://github.com/ShaerWare/AI_Secretary_System/issues/580))

8 helper functions were extracted from `orchestrator.py` into domain `startup.py` modules, and graceful shutdown was added.

**New files:**

| File | Functions |
|------|---------|
| `modules/core/startup.py` | `seed_system_roles()`, `seed_default_workspace()` |
| `modules/llm/startup.py` | `get_or_create_default_gemini_provider()`, `auto_start_bridge()` |
| `modules/channels/telegram/startup.py` | `auto_start_bots()` |
| `modules/channels/whatsapp/startup.py` | `auto_start_bots()` |
| `modules/knowledge/startup.py` | `reload_llm_faq(container)` |
| `modules/speech/startup.py` | `reload_voice_presets(container)` |

**Key decisions:**
- `reload_llm_faq` and `reload_voice_presets` take `container` as an argument (instead of global variables) and are called after the container is populated
- Graceful shutdown in `shutdown_event()`: `multi_bot_manager.stop_all()`, `whatsapp_manager.stop_all()`, `bridge_manager.stop()` — each in try/except
- 5 unused imports from `db.integration` were removed

**Result:** orchestrator.py: 1030 → 805 lines (−225, −22%).

### Phase 4.7b: Modular service initialization + removal of globals

> **Status:** implemented (PR [#585](https://github.com/ShaerWare/AI_Secretary_System/pull/585), issue [#581](https://github.com/ShaerWare/AI_Secretary_System/issues/581))

All inline service initialization was moved out of `startup_event()` into domain startup modules. 8 global variables were removed — `ServiceContainer` became the single source of truth.

**New/extended files:**

| File | Functions |
|------|---------|
| `modules/speech/startup.py` | `init_tts_services(deployment_mode)`, `init_stt_service()`, `init_streaming_tts_manager()` |
| `modules/llm/startup.py` | `init_llm_service(llm_backend)` → (service, backend), `create_llm_switch_callback(container)` |
| `modules/knowledge/startup.py` | `init_wiki_rag(container, deployment_mode, task_registry)` |
| `modules/core/startup.py` | `init_internet_monitor(container, deployment_mode)`, `check_legacy_files()`, `graceful_shutdown()` |
| `modules/telephony/startup.py` | `init_gsm_services(container, deployment_mode)` |

**Key decisions:**
- The `_switch_llm` callback was turned into a closure factory `create_llm_switch_callback(container)` — it writes only to `container.llm_service` and `os.environ["LLM_BACKEND"]`, no global variables are used
- Optional imports (`VLLM_AVAILABLE`, `PIPER_AVAILABLE`, `XTTS_AVAILABLE`, `OPENVOICE_AVAILABLE`) were moved into the corresponding domain startup modules
- `init_tts_services()` returns a dict whose keys match the `ServiceContainer` attributes
- `init_llm_service()` returns a tuple `(service, updated_backend)` to update `os.environ`

**Removed global variables:** `voice_service`, `anna_voice_service`, `piper_service`, `openvoice_service`, `stt_service`, `llm_service`, `streaming_tts_manager`, `current_voice_config`.

**Result:** orchestrator.py: 805 → 321 lines (−60%). Pure wiring: imports, middleware, router registration, calls to domain init functions, static files.

---

## Phase 5: EventBus events

### Phase 5.1: EventBus infrastructure + UserRoleChanged / SessionRevoked

> **Status:** implemented (PR [#623](https://github.com/ShaerWare/AI_Secretary_System/pull/623), issue [#617](https://github.com/ShaerWare/AI_Secretary_System/issues/617))

The first production use of the EventBus pattern: the infrastructure (a singleton in the container, setup_event_subscriptions) + two real events.

**Infrastructure:**
- `event_bus: EventBus` was added to `ServiceContainer` (`app/dependencies.py`)
- `setup_event_subscriptions(event_bus)` in `modules/core/startup.py` — called at `orchestrator.py` startup, registers the handlers
- `InternetMonitor` now receives `container.event_bus` (previously `None`)
- `ConnectivityStatus` and `InternetStatusChanged` were moved from `internet_monitor.py` to `modules/core/events.py`

**Events:**

| Event | Publisher | Handler |
|---------|----------|------------|
| `UserRoleChanged` | `WorkspaceService.update_member_role()` | `_member_role_cache.invalidate_user()` + `revoke_all_user_sessions()` |
| `SessionRevoked` | `UserService.update_password()`, `set_role()`, `set_active()`, `WorkspaceService.remove_member()` | `_member_role_cache.invalidate_user()` + `revoke_all_user_sessions()` |

**What was removed:**
- Direct calls to `_member_role_cache.invalidate_user()` and `revoke_all_user_sessions()` from `router_workspace.py`
- The direct call to `auth_manager.revoke_all_user_sessions()` from `UserService._revoke_user_sessions()`
- The `UserService._revoke_user_sessions()` method was replaced with `_publish_session_revoked()`

**Convention for the next Phase 5.x:**
- Events are defined in `modules/{domain}/events.py` (or `modules/core/events.py` for core)
- Subscriptions are registered in a `setup_events()` function in the domain's `startup.py`
- The publisher gets the bus via `get_container().event_bus` (lazy import)

### Phase 5.2: KnowledgeUpdated event — FAQ cache reload

> **Status:** implemented (PR [#625](https://github.com/ShaerWare/AI_Secretary_System/pull/625), issue [#618](https://github.com/ShaerWare/AI_Secretary_System/issues/618))

Decoupling the `knowledge` and `llm` domains: the FAQ router publishes a `KnowledgeUpdated` event, the LLM domain subscribes and reloads the FAQ cache.

**New file:** `modules/knowledge/events.py`

```python
@dataclass
class KnowledgeUpdated(BaseEvent):
    kind: str = ""      # "faq", "wiki", "collection"
    action: str = ""    # "created", "updated", "deleted", "reloaded"
    item_id: int | None = None
```

| Event | Publisher | Handler |
|---------|----------|------------|
| `KnowledgeUpdated(kind="faq")` | FAQ CRUD in `router_faq.py` (add, update, delete, reload) | `setup_llm_event_subscriptions()` → reload the FAQ cache in the LLM service |

**Key decisions:**
- The startup FAQ reload (`modules/knowledge/startup.py:reload_llm_faq`) stays a direct call — reliability during initialization
- The handler lives in `modules/llm/startup.py` (next to the LLM logic) and is called from `setup_event_subscriptions()`
- The `/reload` and `/test` endpoints still read `container.llm_service` directly (view layer, not coupling)
- The event is generic — wiki/collection updates can reuse `KnowledgeUpdated` in the future

### Phase 5.3: DatasetSynced — decoupling CRM/ecommerce/kanban from knowledge

> **Status:** implemented (PR [#627](https://github.com/ShaerWare/AI_Secretary_System/pull/627), issue [#619](https://github.com/ShaerWare/AI_Secretary_System/issues/619))

A new `DatasetSynced` event in `modules/core/events.py` decouples CRM, ecommerce and kanban from the knowledge domain.

```python
@dataclass
class DatasetSynced(BaseEvent):
    dataset_name: str = ""
    file_path: str = ""
    record_count: int = 0
    source_module: str = ""
```

| Event | Publisher | Handler |
|---------|----------|------------|
| `DatasetSynced` | `modules/crm/router.py`, `modules/ecommerce/router.py`, `modules/ecommerce/sync.py`, `modules/kanban/router.py` | `setup_knowledge_event_subscriptions()` → create collection, documents, reload RAG |
| `DatasetCleared` (= DatasetSynced with `record_count=0`) | the same routers (clear endpoints) | `setup_knowledge_event_subscriptions()` → delete documents/collection, reload RAG |

**Key decisions:**
- Publishers save the file to disk and publish the event — the knowledge handler picks up the file
- `DatasetCleared` is the same `DatasetSynced` with `record_count=0` and an empty `file_path`
- The knowledge handler in `modules/knowledge/startup.py` creates the collection, parses the file, creates the documents

### Phase 5.4: Widget → CRM events (WidgetSessionCreated, WidgetMessageSent, WidgetContactSubmitted)

> **Status:** implemented (PR [#629](https://github.com/ShaerWare/AI_Secretary_System/pull/629), issue [#620](https://github.com/ShaerWare/AI_Secretary_System/issues/620))

All amoCRM logic (~150 lines) was moved from `widget/router_public.py` to the CRM domain. The widget now publishes 3 events; CRM subscribes and reacts.

**New file:** `modules/channels/widget/events.py`

```python
@dataclass
class WidgetSessionCreated(BaseEvent):
    session_id: str = ""
    first_message: str = ""
    visitor_metadata: dict = field(default_factory=dict)

@dataclass
class WidgetMessageSent(BaseEvent):
    session_id: str = ""
    lead_id: int = 0
    user_message: str = ""
    assistant_response: str = ""

@dataclass
class WidgetContactSubmitted(BaseEvent):
    session_id: str = ""
    contact_name: str = ""
    phone: str = ""
    email: str = ""
    visitor_metadata: dict = field(default_factory=dict)
```

**Handler:** `setup_crm_event_subscriptions()` in `modules/crm/startup.py`

| Event | Publisher | Handler |
|---------|----------|------------|
| `WidgetSessionCreated` | `widget/router_public.py` (first message, fire-and-forget via `asyncio.create_task`) | Create an amoCRM lead + a note with metadata (IP, UTM, referrer) |
| `WidgetMessageSent` | `widget/router_public.py` (after every AI reply, fire-and-forget) | Add a note to the lead (user + AI text) |
| `WidgetContactSubmitted` | `widget/router_public.py` (contact form, `await`) | Create an amoCRM contact + link it to the lead (or create a new lead) |

**Key decisions:**
- `WidgetSessionCreated` and `WidgetMessageSent` are published via `asyncio.create_task()` (fire-and-forget) — they do not block the SSE stream
- `WidgetContactSubmitted` is published via `await` — synchronously, but the endpoint returns `{"ok": True}` without the CRM status
- CRM handlers use a lazy import `from app.services import amocrm_service` and wrap everything in try/except
- Removed from router_public.py: `_save_amocrm_lead_id()`, `_widget_create_amocrm_lead()`, `_widget_add_note_to_lead()`

### Phase 5.5: BotProcessDied — process watcher + auto-restart

> **Status:** implemented (PR [#633](https://github.com/ShaerWare/AI_Secretary_System/pull/633), issue [#621](https://github.com/ShaerWare/AI_Secretary_System/issues/621))

New functionality — a periodic watcher task detects bot processes that have exited and reacts via the EventBus.

**New file:** `modules/channels/events.py`

```python
@dataclass
class BotProcessDied(BaseEvent):
    channel: str = ""          # "telegram" | "whatsapp"
    instance_id: str = ""
    exit_code: int | None = None
    uptime_seconds: float = 0.0
```

| Component | Description |
|-----------|----------|
| **Watcher** | `watch_bot_processes()` in `modules/channels/startup.py`, TaskRegistry interval=30s |
| **Audit** | `_audit_bot_death()` → `AuditService.log(action="process_died")` |
| **Auto-restart** | `_auto_restart_bot()` — backoff 10/20/30s, max 3 attempts, reset when uptime > 60s |
| **Graceful stop** | exit_code=0 → logging only, no restart |

### Phase 5.6: ConfigChanged — runtime config propagation

> **Status:** implemented (PR [#634](https://github.com/ShaerWare/AI_Secretary_System/pull/634), issue [#622](https://github.com/ShaerWare/AI_Secretary_System/issues/622))

When the global config is changed through `ConfigService`, `ConfigChanged` is published, and subscribers apply the settings without a restart.

```python
@dataclass
class ConfigChanged(BaseEvent):
    key: str = ""
    value: Any = None
    previous_value: Any = None
    namespace: str = ""  # first segment of the key: "widget", "telegram", "tts"
```

| Component | Description |
|-----------|----------|
| **Publisher** | `ConfigService.set()`, `set_telegram()`, `set_widget()` — after `session.commit()` |
| **Namespace** | Derived from the key (`widget.colors.primary` → `widget`) for filtering |
| **Audit** | `on_config_changed` → `AuditService.log(action="config_changed")` with the previous/new value |
| **Scope** | Only the global `config` table. Instance settings (telegram_instances, widget_instances) go through the domain APIs |

---

## Phase 6: Protocol interfaces

> **Status:** implemented (PR [#640](https://github.com/ShaerWare/AI_Secretary_System/pull/640), issue [#496](https://github.com/ShaerWare/AI_Secretary_System/issues/496))

Protocol classes describe the **ideal** (target) service contracts — the architectural north star. The current implementations do not match the Protocols yet; bringing them in line is the job of Phase 7 (#641).

TypedDict schemas describe the **ideal** data shapes (not the current `to_dict()`). They are backward compatible with `dict` — existing code like `session["id"]` keeps working.

### Protocols

| Protocol | File | Key methods |
|----------|------|-----------------|
| **KnowledgeService** | `modules/knowledge/protocols.py` | `search()`, `retrieve_context()`, `get_collections()`, `sync_documents()`, `find_faq_answer()` |
| **LLMService** | `modules/llm/protocols.py` | `generate()`, `stream()`, `resolve_backend()`, `list_providers()` |
| **ChatService** | `modules/chat/protocols.py` | `create_session()`, `send_message()`, `stream_message()`, `get_history()`, `share_session()` |
| **AuthService** | `modules/core/protocols.py` | `authenticate()`, `validate_token()`, `get_permissions()`, `has_permission()`, `get_roles()` |

### TypedDict schemas

| Domain | File | Types |
|-------|------|------|
| Knowledge | `modules/knowledge/schemas.py` | `SearchResult`, `CollectionInfo`, `DocumentInfo`, `SyncResult`, `FAQEntryInfo` |
| LLM | `modules/llm/schemas.py` | `LLMConfig`, `ProviderInfo`, `LLMParams`, `StreamChunk`, `ToolCall`, `TokenUsage` |
| Chat | `modules/chat/schemas.py` | `SessionInfo`, `SessionSummary`, `MessageInfo`, `StreamChunk`, `ShareInfo` |
| Core | `modules/core/schemas.py` | `UserInfo`, `TokenInfo`, `LoginResult`, `PermissionMap`, `RoleInfo`, `WorkspaceInfo`, `WorkspaceMemberInfo` |

### Conventions

- All Protocols are marked `@runtime_checkable` to support `isinstance()`
- Schema types are imported in Protocol files through a `TYPE_CHECKING` block (a ruff TCH requirement)
- All Protocol methods are `async`
- `total=False` on LLMConfig and StreamChunk (all fields are optional)

### Phase 7: Service facade migration

> **Status:** ✅ Complete (7.1–7.4) — parent issue [#641](https://github.com/ShaerWare/AI_Secretary_System/issues/641)

Creating unified facades that implement the Protocols from Phase 6. The **Strangler Fig** pattern: a thin wrapper delegates to existing functions/services and converts `dict` → `TypedDict`.

#### Phase 7.1: AuthService facade

> Implemented: PR [#655](https://github.com/ShaerWare/AI_Secretary_System/pull/655), issue [#642](https://github.com/ShaerWare/AI_Secretary_System/issues/642)

**File:** `modules/core/auth_service.py`

Combines `auth_manager.py` (authenticate, sessions, permissions) and the domain services (`UserService`, `RoleService`, `WorkspaceService`).

- Delegates to existing functions via lazy imports
- Converters `_user_dict_to_info()`, `_role_dict_to_info()` → TypedDicts from `schemas.py`
- Singleton: `auth_service = AuthService()`
- The caches stay in `auth_manager` — the facade does not duplicate them

#### Phase 7.2: KnowledgeService facade

> Implemented: PR [#656](https://github.com/ShaerWare/AI_Secretary_System/pull/656), issue [#643](https://github.com/ShaerWare/AI_Secretary_System/issues/643)

**File:** `modules/knowledge/facade.py`

Combines `wiki_rag_service` (BM25 + embeddings search) and 4 domain services (`FAQService`, `KnowledgeCollectionService`, `KnowledgeDocService`, `GitHubRepoProjectService`).

- Lazy access to `wiki_rag_service` via `ServiceContainer` (initialized later, when the indexes load)
- Multi-collection search: if `collection_ids` contains several IDs → a parallel `search_async` for each, merge + dedup by `(source_file, title)`, sort by score
- `retrieve_context()` routes: one collection → `retrieve_async`, several → `retrieve_multi_async`
- Converters `_to_search_result()`, `_to_collection_info()`, `_to_document_info()`, `_to_faq_entry_info()` → TypedDicts from `schemas.py`
- `sync_documents()` delegates to `get_document_filenames()` + `wiki_rag.reload_collection()` + Vector Search sync
- Registered in `ServiceContainer.knowledge_service` from `init_wiki_rag()` in `modules/knowledge/startup.py`

Consumers can migrate from `container.wiki_rag_service.retrieve()` to `container.knowledge_service.retrieve_context()`. The old singletons (`faq_service`, `knowledge_collection_service`, etc.) and `container.wiki_rag_service` remain for backward compat.

#### Phase 7.3: LLMService facade

> Implemented: PR [#657](https://github.com/ShaerWare/AI_Secretary_System/pull/657), issue [#644](https://github.com/ShaerWare/AI_Secretary_System/issues/644)

**File:** `modules/llm/facade.py`

Combines `CloudLLMService` / `VLLMLLMService` (generation) and `CloudProviderService` (provider CRUD).

- Lazy access to `container.llm_service` — correctly handles backend switching by the InternetMonitor
- `generate(messages, config)` — a sync provider call via `asyncio.to_thread` → `str`
- `stream(messages, config)` — a sync generator in a thread, normalized to the `StreamChunk` TypedDict (handles both plain `str` and `dict` with tool_calls)
- `resolve_backend(backend_id)` / `list_providers()` delegate to `CloudProviderService` → `ProviderInfo`
- Converters `_to_provider_info()`, `_to_stream_chunk()` → TypedDicts from `schemas.py`
- `_resolve_llm(config)` applies runtime params (temperature, max_tokens, etc.) from LLMConfig
- Registered in `ServiceContainer.llm_service_facade` from `orchestrator.py`

**Scope**: the facade encapsulates the provider call. Prompt assembly, RAG injection, the agentic tool loop and token accounting stay in the callers (chat router, widget router) — that is presentation/orchestration logic.

#### Phase 7.4: ChatService facade

> Implemented: PR [#658](https://github.com/ShaerWare/AI_Secretary_System/pull/658), issue [#645](https://github.com/ShaerWare/AI_Secretary_System/issues/645)

**File:** `modules/chat/facade.py`

The largest facade: it combines `ChatService` (session/message CRUD), `ChatShareService` (sharing) and LLM generation into a single contract.

- `send_message(session_id, content, *, llm_service, session_data, system_prompt, rag_mode, collection_ids, parent_id)` — non-streaming: prompt assembly → RAG injection → agentic tool loop (up to 10 iterations) → save response → `dict`
- `stream_message(...)` — the streaming variant, returns `AsyncIterator[StreamChunk]` with events: `user_message`, `chunk`, `tool_start`, `tool_end`, `assistant_message`, `done`, `error`
- `share_session()` / `unshare_session()` delegate to `ChatShareService`
- CRUD methods (`create_session`, `get_session`, `list_sessions`, `delete_session`, `get_history`, `add_message`) delegate to `ChatService`
- Lazy access to `ServiceContainer` for `llm_service`, `wiki_rag_service`, `web_search_service`
- Registered in `ServiceContainer.chat_service_facade` from `orchestrator.py`

**Separation of concerns** with the router: the router keeps its HTTP duties (auth, rate limiting, LLM backend resolution by override/widget/mobile, image uploads/OCR, RAG config resolution). The facade owns the core flow: prompt assembly → RAG → context trimming → agentic loop → save.

The refactoring removed ~500 lines of inline code from 4 router endpoints (send, stream, edit, regenerate).

---

## Tests

Unit tests for the core infrastructure and EventBus events:

```bash
pytest tests/unit/test_event_bus.py tests/unit/test_event_subscriptions.py tests/unit/test_knowledge_events.py tests/unit/test_dataset_synced.py tests/unit/test_widget_crm_events.py tests/unit/test_bot_process_watcher.py tests/unit/test_config_changed.py tests/unit/test_task_registry.py tests/unit/test_health_registry.py -v
```

| File | Tests | What it covers |
|------|--------|---------------|
| `test_event_bus.py` | 11 | publish/subscribe, error isolation, type filtering, clear, UserRoleChanged, SessionRevoked |
| `test_event_subscriptions.py` | 3 | setup_event_subscriptions wiring — cache invalidation + session revocation via events |
| `test_knowledge_events.py` | 3 | KnowledgeUpdated → FAQ reload, non-faq ignored, event fields |
| `test_dataset_synced.py` | 6 | DatasetSynced → collection + docs, reuse collection, DatasetCleared, event fields |
| `test_widget_crm_events.py` | 7 | WidgetSessionCreated → lead, skip disabled, skip no config, note, contact+link, contact+new lead, event fields |
| `test_bot_process_watcher.py` | 13 | BotProcessDied detection, audit, auto-restart, backoff, max retries, graceful skip |
| `test_config_changed.py` | 9 | ConfigChanged fields, namespace, publish from set(), audit subscriber, idempotency, error isolation |
| `test_task_registry.py` | 8 | periodic/one-shot, cancel, errors, initial_delay, list |
| `test_health_registry.py` | 8 | aggregation (ok/degraded/error), timeout, exceptions |
| `test_protocols.py` | 28 | TypedDict schema construction, Protocol importability, method signature verification |
| `test_auth_service.py` | 13 | AuthService Protocol compliance, signatures, TypedDict converters, singleton |
| `test_knowledge_service.py` | 18 | KnowledgeService Protocol compliance, signatures, TypedDict converters, singleton |
| `test_llm_service.py` | 13 | LLMService Protocol compliance, signatures, ProviderInfo/StreamChunk converters, singleton |

---

## Modular decomposition plan

> Full plan: issue [#489](https://github.com/ShaerWare/AI_Secretary_System/issues/489)
> Strategy: **Strangler Fig** — new code next to the old, gradual migration of imports, old files → re-export facades.

| Phase | Description | Issue | Status |
|------|----------|-------|--------|
| **0** | Core infrastructure (EventBus, TaskRegistry, HealthRegistry) | [#490](https://github.com/ShaerWare/AI_Secretary_System/issues/490) | ✅ Complete |
| **1** | Splitting `db/models.py` → domain modules | [#491](https://github.com/ShaerWare/AI_Secretary_System/issues/491) | ✅ Complete |
| **2** | Splitting `db/integration.py` → domain services + facade | [#492](https://github.com/ShaerWare/AI_Secretary_System/issues/492) | ✅ Complete (#501, #502, #503) |
| **3** | Moving routers into domain modules | [#493](https://github.com/ShaerWare/AI_Secretary_System/issues/493) | ✅ Complete (#508 ✅, #509 ✅, #510 ✅, #511 ✅, #512 ✅, #513 ✅, #514) |
| **4** | Decomposing `orchestrator.py` | [#494](https://github.com/ShaerWare/AI_Secretary_System/issues/494) | ✅ Complete (4.1–4.7b) |
| **5** | Introducing EventBus events | [#495](https://github.com/ShaerWare/AI_Secretary_System/issues/495) | ✅ Complete (5.1–5.6) |
| **6** | Protocol interfaces (Protocol + TypedDict) | [#496](https://github.com/ShaerWare/AI_Secretary_System/issues/496) | ✅ Complete |
| **7** | Service facade migration — conforming to the Protocols | [#641](https://github.com/ShaerWare/AI_Secretary_System/issues/641) | ✅ Complete (7.1–7.4) |

### Key constraints

1. **Alembic migrations** — `db/models.py` stays as a re-export facade so that `from db.models import ...` in existing migrations does not break
2. **SQLAlchemy Base** — a single `Base` from `db/database.py` for all domain models (create_all, relationships, autogenerate)
3. **Cross-domain FK** — `workspace_id`, `owner_id → User.id` — a normal "everything depends on core" dependency, the FKs are kept
4. **Parallel development** — each phase is done by one machine, small PRs with clear boundaries

---

← [[Database]] | [[Deployment-Profiles]] →
