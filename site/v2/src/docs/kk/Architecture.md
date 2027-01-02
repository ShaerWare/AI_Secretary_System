<!--
source: adfaf9ee7f2c
name: Жүйе архитектурасы
description: Секретарь24 техникалық архитектурасы: ағымдағы күйі, modules/ модульдік инфрақұрылымы (EventBus, TaskRegistry, HealthRegistry) және көшу жоспары.
-->
# Архитектура

Секретарь24 техникалық архитектурасы: ағымдағы күйі, модульдік инфрақұрылым және көшу жоспары.

## Шолу

```
┌──────────────────────────────────────────────────────────────┐
│                  Orchestrator (port 8002)                     │
│  orchestrator.py + modules/*/router*.py (~50 роутер)         │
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

**Өңдеу пайплайны:** Пайдаланушы хабарламасы → FAQ тексеруі (лезде жауап) НЕМЕСЕ LLM → TTS → Аудио-жауап

**Өрістету профильдері** (`DEPLOYMENT_MODE`): `full` (бәрі), `cloud` (GPU/TTS/STT/GSM-сіз), `local` (= full).

## Ағымдағы күйі

### Phase 4-тен кейінгі ағымдағы күйі

| Компонент | Көлемі | Не қамтиды |
|-----------|--------|-------------|
| `orchestrator.py` | ~440 жол | Таза wiring: imports, middleware, ~50 роутерді тіркеу, домендік init-функцияларды шақыру, static files |
| `db/models.py` | ~200 жол (фасад) | `modules/*/models.py` модельдерінің реэкспорты (70 модель) |
| `db/integration.py` | ~100 жол (фасад) | `modules/*/service.py` синглтондары мен кластарын ескі аттарымен импорттау |

### Не қазірдің өзінде жақсы құрылымдалған

| Компонент | Сипаттамасы |
|-----------|----------|
| `app/routers/` | 29 реэкспорт-фасад (1–3 жол), логика `modules/*/router*.py` ішінде; жаңа роутерлер `modules/` ішінен тікелей қосылады |
| `db/repositories/` | 46 файл, таза оқшаулау, generic CRUD бар `BaseRepository` |
| `telegram_bot/`, `whatsapp_bot/` | Бөлек процестер, HTTP API арқылы байланысады |
| `app/services/` | Домендік сервистер (amoCRM, Wiki RAG, backup және т.б.) |
| `app/dependencies.py` | `ServiceContainer` — FastAPI `Depends` арқылы DI |

---

## Модульдік инфрақұрылым (`modules/`)

### Phase 0: Core (`modules/core/`)

> **Күйі:** іске асырылды (PR [#497](https://github.com/ShaerWare/AI_Secretary_System/pull/497), issue [#490](https://github.com/ShaerWare/AI_Secretary_System/issues/490))

Модульдік декомпозицияның іргетасы. Барлық домендік модульдер пайдаланатын үш компонент.

```
modules/core/
├── __init__.py          ← EventBus, TaskRegistry, HealthRegistry, ConfigChanged, т.б. реэкспорты
├── events.py            ← EventBus + BaseEvent + domain events
├── tasks.py             ← TaskRegistry + TaskInfo
├── health.py            ← HealthRegistry + HealthStatus
├── startup.py           ← seed, setup_event_subscriptions(), init_internet_monitor, graceful_shutdown
├── internet_monitor.py  ← InternetMonitor
├── protocols.py         ← AuthService Protocol (target contract)
└── schemas.py           ← UserInfo, LoginResult, TokenInfo, RoleInfo, WorkspaceInfo, etc.
```

Әр доменде осыған ұқсас `protocols.py` және `schemas.py` бар:

```
modules/knowledge/protocols.py  ← KnowledgeService Protocol
modules/knowledge/schemas.py    ← SearchResult, CollectionInfo, DocumentInfo, SyncResult, FAQEntryInfo
modules/llm/protocols.py        ← LLMService Protocol
modules/llm/schemas.py          ← LLMConfig, ProviderInfo, StreamChunk, ToolCall, TokenUsage
modules/chat/protocols.py       ← ChatService Protocol
modules/chat/schemas.py         ← SessionInfo, MessageInfo, ShareInfo, StreamChunk
```

### Импорт

```python
from modules.core import EventBus, BaseEvent, TaskRegistry, TaskInfo, HealthRegistry, HealthStatus
```

---

### EventBus

Модульаралық өзара әрекеттесуді ажыратуға арналған in-process асинхронды оқиғалар шинасы.

**Қағидаттар:**
- Өңдегіштер — async callable, `asyncio.gather` арқылы бәсекелес орындалады
- Өңдегіш қателері **логқа жазылады**, бірақ жариялаушыға **жіберілмейді**
- `publish()` барлық өңдегіштердің аяқталуын күтеді (fire-and-forget емес)
- Типтелген маршруттау — өңдегіш тек өз типіндегі оқиғаларды алады

**API:**

| Әдіс | Сипаттамасы |
|-------|----------|
| `subscribe(event_type, handler)` | async өңдегішті оқиға типіне жазылдыру |
| `publish(event)` | Оқиғаны барлық жазылушыларға жариялау |
| `clear()` | Барлық өңдегіштерді жою (тесттер үшін) |

**Мысал:**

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

**Инфрақұрылым (Phase 5.1):**

- **Singleton:** `ServiceContainer.event_bus` (`app/dependencies.py`) — `get_container().event_bus` арқылы қолжетімді
- **Жазылымдар:** `setup_event_subscriptions()` ішінде тіркеледі (`modules/core/startup.py`), іске қосу кезінде сервистер инициализацияланғанға дейін шақырылады
- **Оқиғалардың канондық орны:** `modules/core/events.py` (core events) және `modules/{domain}/events.py` (domain events)

**Қолданыстағы оқиғалар:**

| Оқиға | Файл | Жариялаушы | Жазылушы |
|---------|------|----------|-----------|
| `InternetStatusChanged` | `modules/core/events.py` | `InternetMonitor` | — (GSM, болашақта) |
| `UserRoleChanged` | `modules/core/events.py` | `WorkspaceService.update_member_role()` | `on_user_role_changed` → cache invalidation + session revocation |
| `SessionRevoked` | `modules/core/events.py` | `UserService` (password/role/deactivation), `WorkspaceService.remove_member()` | `on_session_revoked` → cache invalidation + session revocation |
| `DatasetSynced` | `modules/core/events.py` | CRM/ecommerce/kanban роутерлері | `setup_knowledge_event_subscriptions()` → коллекция + құжаттар жасау + reload RAG |
| `KnowledgeUpdated` | `modules/knowledge/events.py` | `router_faq.py` ішіндегі FAQ CRUD | `setup_llm_event_subscriptions()` → reload FAQ cache |
| `WidgetSessionCreated` | `modules/channels/widget/events.py` | `widget/router_public.py` (бірінші хабарлама) | `setup_crm_event_subscriptions()` → amoCRM лидін жасау |
| `WidgetMessageSent` | `modules/channels/widget/events.py` | `widget/router_public.py` (әр жауап) | `setup_crm_event_subscriptions()` → amoCRM лидіндегі жазба |
| `WidgetContactSubmitted` | `modules/channels/widget/events.py` | `widget/router_public.py` (байланыс формасы) | `setup_crm_event_subscriptions()` → контакт + amoCRM лидіне байлау |
| `WhatsAppSessionCreated` | `modules/channels/whatsapp/events.py` | `modules/chat/router.py` (WhatsApp-сессиясының бірінші хабарламасы) | `setup_crm_event_subscriptions()` → amoCRM контактісі + лиді |
| `WhatsAppMessageSent` | `modules/channels/whatsapp/events.py` | `modules/chat/router.py` (әр жауап), `modules/outbound/service.py` (мақұлданған жауап) | `setup_crm_event_subscriptions()` → amoCRM лидіндегі жазба |
| `BotProcessDied` | `modules/channels/events.py` | `watch_bot_processes()` (periodic task, 30с) | `setup_channel_event_subscriptions()` → аудит + backoff-пен auto-restart |
| `ConfigChanged` | `modules/core/events.py` | `ConfigService.set()`, `set_telegram()`, `set_widget()` | `on_config_changed` → конфиг өзгерісінің аудит-логы |

---

### TaskRegistry

Өмірлік циклді басқаратын атаулы фондық тапсырмалар тізілімі.

**Тапсырмалардың екі түрі:**
- **Мерзімді** (`interval=N`) — циклде орындалады: run → N секунд sleep → repeat
- **Бір реттік** (`interval=None`) — бір рет орындалып, аяқталады

**Күйлер:** `pending` → `running` → `completed` | `failed` | `cancelled`

**API:**

| Әдіс | Сипаттамасы |
|-------|----------|
| `register(name, coro_fn, *, interval=None, initial_delay=0)` | Тапсырманы тіркеу |
| `start_all()` | Әр тіркелген тапсырма үшін `asyncio.Task` жасау |
| `cancel_all(timeout=10.0)` | Аяқталуын күтіп, барлық тапсырмаларды болдырмау |
| `list_tasks()` → `list[TaskInfo]` | Барлық тапсырмалар туралы ақпарат |

**Қателер кезіндегі әрекет:**
- Мерзімді тапсырма: қате логқа жазылады, тапсырма жұмысын жалғастырады
- Бір реттік тапсырма: қате логқа жазылады, күйі `failed`
- `CancelledError`: күйі `cancelled`, ерекшелік әрі қарай жіберіледі (дұрыс аяқталу)

**Мысал:**

```python
from modules.core import TaskRegistry

registry = TaskRegistry()

async def cleanup_sessions():
    # мерзімі өткен сессияларды жою
    ...

async def send_welcome_email():
    # бір реттік тапсырма
    ...

registry.register("session-cleanup", cleanup_sessions, interval=3600)
registry.register("welcome-email", send_welcome_email, initial_delay=5)

await registry.start_all()   # барлық тапсырмаларды іске қосу
# ...
await registry.cancel_all()  # graceful shutdown
```

---

### HealthRegistry

Күйлерді біріктіретін модульдік health check-тер тізілімі.

**Біріктіру логикасы:**
- Бәрі `ok` → жалпы күй `ok`
- Кемінде біреуі `degraded` → жалпы күй `degraded`
- Кемінде біреуі `error` → жалпы күй `error`

**Қорғау:** әр check жеке timeout-пен орындалады (`asyncio.wait_for`). Таймаут немесе ерекшелік → `error`.

**API:**

| Әдіс | Сипаттамасы |
|-------|----------|
| `register(name, check)` | async health check тіркеу |
| `check_all(timeout=5.0)` → `dict` | Барлық тексерулерді параллель іске қосу |

**`check_all()` нәтижесінің форматы:**

```json
{
  "status": "ok | degraded | error",
  "checks": {
    "database": {"status": "ok", "details": {"tables": 54}},
    "redis": {"status": "degraded", "details": {"reason": "high latency"}}
  }
}
```

**Мысал:**

```python
from modules.core import HealthRegistry, HealthStatus

registry = HealthRegistry()

async def check_database():
    # БД-ға қосылуды тексеру
    return HealthStatus(status="ok", details={"tables": 54})

async def check_redis():
    # Redis тексеруі
    return HealthStatus(status="ok", details={"connected": True})

registry.register("database", check_database)
registry.register("redis", check_redis)

result = await registry.check_all(timeout=5.0)
print(result["status"])  # "ok"
```

---

### Phase 1: Домендік модельдер (`modules/*/models.py`)

> **Күйі:** іске асырылды (PR [#499](https://github.com/ShaerWare/AI_Secretary_System/pull/499), issue [#491](https://github.com/ShaerWare/AI_Secretary_System/issues/491))

54 SQLAlchemy моделі монолитті `db/models.py` файлынан домендік файлдарға бөлінді. `db/models.py` реэкспорт-фасадқа айналды (~200 жол).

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

### Phase 2.1: Домендік сервистер (`modules/*/service.py`)

> **Күйі:** іске асырылды (PR [#504](https://github.com/ShaerWare/AI_Secretary_System/pull/504), issue [#501](https://github.com/ShaerWare/AI_Secretary_System/issues/501))

31 менеджер-класс `db/integration.py` файлынан 15 домендік файлға шығарылды. Атау беру: `AsyncXManager` → `XService`. Тек қосу (additive-only) — `db/integration.py` әзірге өзгертілмеген.

| Модуль | Файл | Сервистер |
|--------|------|---------|
| `modules/core/` | `service.py` | `DatabaseService`, `UserService`, `UserSessionService`, `RoleService`, `WorkspaceService`, `ConfigService`, `UserIdentityService` |
| `modules/chat/` | `facade.py` | `ChatServiceImpl` (Phase 7.4 facade — CRUD + LLM generation + sharing орауышы) |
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

**Импорт:** `from modules.chat.service import chat_service` (тікелей, қалаулы) немесе `from db.integration import async_chat_manager` (backward-compatible алиас). Синглтондар домендік `service.py` файлдарында жасалады және фасад арқылы импортталады.

**Known issue — circular import:** домендік `__init__.py` файлдарын сервистерді реэкспорттау үшін **пайдалануға болмайды**. Тізбек: `db/models.py` → `modules/X/__init__.py` → `service.py` → `db/repositories` → `db/models.py` (цикл). Сервистер тікелей импортталады: `from modules.chat.service import ChatService`. Phase 3+ кезеңінде шешіледі (`db/models.py` ішіндегі eager imports жою).

---

### Phase 2.2: `db/integration.py` фасады

> **Күйі:** іске асырылды (PR [#506](https://github.com/ShaerWare/AI_Secretary_System/pull/506), issue [#502](https://github.com/ShaerWare/AI_Secretary_System/issues/502))

Монолитті `db/integration.py` (2688 жол) ~100 жолдық фасадпен ауыстырылды. Файл домендік модульдерден кластар мен синглтондарды импорттайды және оларды ескі аттарымен реэкспорттайды:

```python
from modules.chat.service import ChatService as AsyncChatManager
from modules.chat.service import chat_service as async_chat_manager
# ... 29 класс, 30 синглтон, 3 lifecycle-функция
```

Пайдаланушы 28 файлда нөл өзгеріс.

---

### Phase 3.1: Домендік сервистердегі синглтондар

> **Күйі:** іске асырылды (PR [#516](https://github.com/ShaerWare/AI_Secretary_System/pull/516), issue [#508](https://github.com/ShaerWare/AI_Secretary_System/issues/508))

30 синглтон `db/integration.py` фасадынан домендік `modules/*/service.py` файлдарына көшірілді. Әр сервис файлы таза атауы бар данасын жасайды:

```python
# modules/kanban/service.py
kanban_service = KanbanService()
kanban_project_service = KanbanProjectService()
```

Фасад енді синглтондарды жасамайды, дайындарын **импорттайды**:
```python
from modules.kanban.service import kanban_service as async_kanban_manager
```

Импорттың екі жолы да бір объектіге апарады (`async_kanban_manager is kanban_service`).

---

### Phase 3.2: Роутерлер — ecommerce, crm, telephony, speech

> **Күйі:** іске асырылды (PR [#518](https://github.com/ShaerWare/AI_Secretary_System/pull/518), issue [#509](https://github.com/ShaerWare/AI_Secretary_System/issues/509))

6 «жапырақ» роутер (роутераралық тәуелділіктерсіз) `app/routers/` қалтасынан домендік модульдерге көшірілді. `db.integration` ішінен барлық импорттар домендік сервистерден тікелей импорттармен ауыстырылды. Бастапқы файлдар жұқа фасадтарға айналды (1-3 жол).

| Ескі файл | Жаңа файл | Негізгі өзгерістер |
|---|---|---|
| `app/routers/woocommerce.py` | `modules/ecommerce/router.py` | 4 db.integration → domain imports |
| `app/routers/amocrm.py` | `modules/crm/router.py` | 4 db.integration → domain imports, dual router (`router` + `webhook_router`) |
| `app/routers/gsm.py` | `modules/telephony/router.py` | 9 inline db.integration → 2 top-level domain imports |
| `app/routers/tts.py` | `modules/speech/router_tts.py` | 1 db.integration → domain import |
| `app/routers/stt.py` | `modules/speech/router_stt.py` | Өзгеріссіз (0 db.integration imports) |
| `app/routers/services.py` | `modules/speech/router_services.py` | Өзгеріссіз (0 db.integration imports) |

Импорт ауыстырулары:
- `async_audit_logger` → `audit_service` (`modules.monitoring.service` ішінен)
- `async_knowledge_collection_manager` → `knowledge_collection_service` (`modules.knowledge.service` ішінен)
- `async_knowledge_doc_manager` → `knowledge_doc_service` (`modules.knowledge.service` ішінен)
- `async_woocommerce_manager` → `woocommerce_service` (`modules.ecommerce.service` ішінен)
- `async_amocrm_manager` → `amocrm_service` (`modules.crm.service` ішінен)
- `async_preset_manager` → `preset_service` (`modules.speech.service` ішінен)
- `async_config_manager` (inline) → `config_service` (`modules.core.service` ішінен)
- `async_gsm_manager` (inline) → `gsm_service` (`modules.telephony.service` ішінен)

---

### Phase 3.3: Роутерлер — kanban, claude_code, knowledge

> **Күйі:** іске асырылды (PR [#520](https://github.com/ShaerWare/AI_Secretary_System/pull/520), issue [#510](https://github.com/ShaerWare/AI_Secretary_System/issues/510))

Күрделі тәуелділіктері бар 5 роутер домендік модульдерге көшірілді. `db.integration` ішінен барлық импорттар домендік сервистерден тікелей импорттармен ауыстырылды. Бастапқы файлдар 1 жолдық фасадтарға айналды.

| Ескі файл | Жаңа файл | Негізгі өзгерістер |
|---|---|---|
| `app/routers/faq.py` | `modules/knowledge/router_faq.py` | 2 db.integration → domain imports |
| `app/routers/wiki_rag.py` | `modules/knowledge/router_wiki_rag.py` | 3 db.integration → domain imports |
| `app/routers/github_repos.py` | `modules/knowledge/router_github_repos.py` | 4 db.integration → domain imports |
| `app/routers/kanban.py` | `modules/kanban/router.py` | 5 top-level + 1 inline → 4 top-level domain imports |
| `app/routers/claude_code.py` | `modules/claude_code/router.py` | 8 inline → 2 top-level (claude_code_service, claude_code_project_service) |

Импорт ауыстырулары:
- `async_audit_logger` → `audit_service` (`modules.monitoring.service` ішінен)
- `async_faq_manager` → `faq_service` (`modules.knowledge.service` ішінен)
- `async_knowledge_collection_manager` → `knowledge_collection_service` (`modules.knowledge.service` ішінен)
- `async_knowledge_doc_manager` → `knowledge_doc_service` (`modules.knowledge.service` ішінен)
- `async_github_repo_project_manager` → `github_repo_project_service` (`modules.knowledge.service` ішінен)
- `async_kanban_manager` → `kanban_service` (`modules.kanban.service` ішінен)
- `async_kanban_project_manager` → `kanban_project_service` (`modules.kanban.service` ішінен)
- `async_claude_code_manager` → `claude_code_service` (`modules.claude_code.service` ішінен)
- `async_claude_code_project_manager` → `claude_code_project_service` (`modules.claude_code.service` ішінен)

Ерекшеліктер:
- **claude_code.py** — функциялар ішіндегі барлық 8 inline `from db.integration import` домендік сервистен 2 top-level import-қа ауыстырылды
- **kanban.py** — кросс-домендік тәуелділіктер: kanban → claude_code (cc-sessions), kanban → knowledge (dataset-sync/status/clear)
- `app.services.*` және `app.dependencies` ішінен **Lazy imports** lazy күйінде қалдырылды (Phase 3 құрамына кірмейді)

---

### Phase 3.4: Роутерлер — channels + sales

> **Күйі:** іске асырылды (PR [#530](https://github.com/ShaerWare/AI_Secretary_System/pull/530), issue [#511](https://github.com/ShaerWare/AI_Secretary_System/issues/511))

Арналар мен сатылымның 5 роутері домендік модульдерге көшірілді. `db.integration` ішінен барлық импорттар домендік сервистерден тікелей импорттармен ауыстырылды. Бастапқы файлдар 1 жолдық фасадтарға айналды.

| Ескі файл | Жаңа файл | Негізгі өзгерістер |
|---|---|---|
| `app/routers/telegram.py` (1031 жол) | `modules/channels/telegram/router.py` | 6 db.integration → domain imports |
| `app/routers/whatsapp.py` (488 жол) | `modules/channels/whatsapp/router.py` | 3 db.integration → domain imports |
| `app/routers/widget.py` (434 жол) | `modules/channels/widget/router.py` | 4 db.integration → domain imports |
| `app/routers/bot_sales.py` (1003 жол) | `modules/sales/router_bot_sales.py` | 2 db.integration → domain imports |
| `app/routers/yoomoney_webhook.py` (119 жол) | `modules/sales/router_yoomoney.py` | 1 db.integration → domain import |

Импорт ауыстырулары:
- `async_audit_logger` → `audit_service` (`modules.monitoring.service` ішінен)
- `async_bot_instance_manager` → `bot_instance_service` (`modules.channels.telegram.service` ішінен)
- `async_config_manager` → `config_service` (`modules.core.service` ішінен)
- `async_payment_manager` → `payment_service` (`modules.monitoring.service` ішінен)
- `async_resource_share_manager` → `resource_share_service` (`modules.admin.service` ішінен)
- `async_telegram_manager` → `telegram_session_service` (`modules.channels.telegram.service` ішінен)
- `async_whatsapp_instance_manager` → `whatsapp_instance_service` (`modules.channels.whatsapp.service` ішінен)
- `async_widget_instance_manager` → `widget_instance_service` (`modules.channels.widget.service` ішінен)

Ерекшеліктер:
- **bot_sales.py** — `db.repositories.*` ішінен 13 тікелей импорт сол күйінде қалдырылды (`db.integration` емес, Phase 3 аясынан тыс)
- **yoomoney_webhook.py** — `BotInstanceRepository` 1 тікелей импорты сол күйінде қалдырылды
- **Lazy imports** (`app.services.yoomoney_service`, `fastapi.responses.HTMLResponse`) lazy күйінде қалдырылды
- **Non-db imports** (`multi_bot_manager`, `whatsapp_manager`, `app.cors_middleware`) өзгеріссіз қалдырылды

---

### Phase 3.5: Роутерлер — core + admin

> **Күйі:** іске асырылды (PR [#532](https://github.com/ShaerWare/AI_Secretary_System/pull/532), issue [#512](https://github.com/ShaerWare/AI_Secretary_System/issues/512))

core/admin-нің 6 роутері домендік модульдерге көшірілді. `db.integration` ішінен барлық импорттар домендік сервистерден тікелей импорттармен ауыстырылды. Бастапқы файлдар 1 жолдық фасадтарға айналды.

| Ескі файл | Жаңа файл | Негізгі өзгерістер |
|---|---|---|
| `app/routers/auth.py` (182 жол) | `modules/core/router_auth.py` | 3 db.integration → domain imports |
| `app/routers/roles.py` (139 жол) | `modules/core/router_roles.py` | 2 db.integration → domain imports |
| `app/routers/workspace.py` (273 жол) | `modules/core/router_workspace.py` | 4 db.integration → domain imports |
| `app/routers/backup.py` (189 жол) | `modules/admin/router_backup.py` | Таза көшіру (0 db.integration imports) |
| `app/routers/legal.py` (637 жол) | `modules/admin/router_legal.py` | 1 inline db.integration → domain import |
| `app/routers/github_webhook.py` (317 жол) | `modules/admin/router_github_webhook.py` | 1 inline db.integration → domain import |

Импорт ауыстырулары:
- `async_audit_logger` → `audit_service` (`modules.monitoring.service` ішінен)
- `async_session_manager` → `user_session_service` (`modules.core.service` ішінен)
- `async_user_manager` → `user_service` (`modules.core.service` ішінен)
- `async_role_manager` → `role_service` (`modules.core.service` ішінен)
- `async_workspace_manager` → `workspace_service` (`modules.core.service` ішінен)
- `async_kanban_project_manager` → `kanban_project_service` (`modules.kanban.service` ішінен)

Ерекшеліктер:
- **backup.py** — `db.integration` ішінен 0 импорт, `app.services.backup_service` пайдаланады — өзгеріссіз таза көшіру
- **legal.py** — `admin_gdpr_delete_data` ішіндегі 1 inline `from db.integration import async_audit_logger` `from modules.monitoring.service import audit_service` деп ауыстырылды
- **github_webhook.py** — `_handle_issue_event` ішіндегі 1 inline `from db.integration import async_kanban_project_manager` `from modules.kanban.service import kanban_project_service` деп ауыстырылды

---

### Phase 3.6: Роутерлер — monitoring, chat, llm

> **Күйі:** іске асырылды (PR [#534](https://github.com/ShaerWare/AI_Secretary_System/pull/534), issue [#513](https://github.com/ShaerWare/AI_Secretary_System/issues/513))

Соңғы 5 роутер домендік модульдерге көшірілді. `db.integration` ішінен барлық импорттар домендік сервистерден тікелей импорттармен ауыстырылды. **Барлық 28 роутер көшірілді — Phase 3 аяқталды.**

| Ескі файл | Жаңа файл | Негізгі өзгерістер |
|---|---|---|
| `app/routers/audit.py` (126 жол) | `modules/monitoring/router_audit.py` | Таза көшіру (0 db.integration imports) |
| `app/routers/usage.py` (301 жол) | `modules/monitoring/router_usage.py` | Таза көшіру (0 db.integration imports) |
| `app/routers/monitor.py` (246 жол) | `modules/monitoring/router_monitor.py` | Таза көшіру (0 db.integration imports) |
| `app/routers/chat.py` (1176 жол) | `modules/chat/router.py` | 7 db.integration → domain imports |
| `app/routers/llm.py` (1633 жол) | `modules/llm/router.py` | 2 db.integration → domain imports |

Импорт ауыстырулары (9):
- `async_chat_manager` → `chat_service` (`modules.chat.service` ішінен)
- `async_chat_share_manager` → `chat_share_service` (`modules.chat.service` ішінен)
- `async_bot_instance_manager` → `bot_instance_service` (`modules.channels.telegram.service` ішінен)
- `async_whatsapp_instance_manager` → `whatsapp_instance_service` (`modules.channels.whatsapp.service` ішінен)
- `async_widget_instance_manager` → `widget_instance_service` (`modules.channels.widget.service` ішінен)
- `async_cloud_provider_manager` → `cloud_provider_service` (`modules.llm.service` ішінен)
- `async_knowledge_collection_manager` → `knowledge_collection_service` (`modules.knowledge.service` ішінен)
- `async_audit_logger` → `audit_service` (`modules.monitoring.service` ішінен)

Ерекшеліктер:
- **audit.py, usage.py, monitor.py** — `db.integration` ішінен 0 импорт, таза көшіру
- **chat.py** — SSE streaming + RAG логикасы, 7 кросс-домендік импорт (telegram, whatsapp, widget, knowledge, llm)
- **llm.py** — ең үлкен роутер (1633 жол, 37 routes), inline `db.repositories` / `db.database` импорттары сол күйінде қалдырылды
- **monitor.py** — cloud mode кезінде шартты тіркеу, шарт `orchestrator.py` ішінде қалады

---

## Phase 4: orchestrator.py декомпозициясы

### Phase 4.1: StreamingTTSManager → modules/speech/streaming.py

> **Күйі:** іске асырылды (PR [#564](https://github.com/ShaerWare/AI_Secretary_System/pull/564), issue [#546](https://github.com/ShaerWare/AI_Secretary_System/issues/546))

`StreamingTTSManager` класы (220 жол) `orchestrator.py` файлынан `modules/speech/streaming.py` ішіне шығарылды. Менеджер streaming LLM кезінде TTS-ті параллель синтездеуді қамтамасыз етеді: мәтінді жинайды, сөйлемдерге бөледі, `ThreadPoolExecutor` ішінде синтездейді, біріктірілген аудионы кэштейді.

**Негізгі шешімдер:**
- `numpy` — `_cache_full_audio()` ішіндегі lazy import (GPU жоқ cloud mode кезінде импорт қателерін болдырмайды)
- `streaming_tts_manager` глобалды айнымалысы `ServiceContainer` ішіне көшірілді (Phase 4.7b)
- `synthesize_with_current_voice()` Phase 4.3 кезеңінде `modules/compat/router.py` ішіне көшірілді (`get_container()` негізінде қайта жазылды)
- orchestrator-дан 5 пайдаланылмайтын импорт жойылды (`hashlib`, `re`, `OrderedDict`, `ThreadPoolExecutor`, `numpy`)

**Нәтиже:** orchestrator.py: 4287 → 4062 жол (−225)

---

### Phase 4.2: Widget public endpoints → modules/channels/widget/router_public.py

> **Күйі:** іске асырылды (PR [#566](https://github.com/ShaerWare/AI_Secretary_System/pull/566), issue [#547](https://github.com/ShaerWare/AI_Secretary_System/issues/547))

6 жария (auth-сыз) widget endpoints + 4 helper-функция `orchestrator.py` файлынан `modules/channels/widget/router_public.py` ішіне шығарылды.

**Endpoints:**
- `GET /widget.js` — JS-скриптті динамикалық генерациялау
- `GET /widget/status` — enabled тексеруі
- `POST /widget/chat/session` — сессия жасау
- `GET /widget/chat/session/{id}` — тарихымен бірге алу
- `POST /widget/chat/session/{id}/stream` — жауапты SSE стриминг
- `POST /widget/chat/session/{id}/contacts` — контактілер → amoCRM

**Негізгі шешімдер:**
- Импорттар жаңартылды: `async_*_manager` → domain singletons (`widget_instance_service`, `chat_service`, `config_service`, `cloud_provider_service`, `user_identity_service`)
- amoCRM helpers graceful degradation үшін lazy (try/except) күйінде қалдырылды
- Widget path: `Path(__file__).parents[3]` (модуль тереңдігін ескереді)
- orchestrator-дан 4 пайдаланылмайтын импорт жойылды

**Нәтиже:** orchestrator.py: 4062 → 3544 жол (−518)

---

### Phase 4.3: Legacy/compat + core health → modules/compat/ + modules/core/

> **Күйі:** іске асырылды (PR [#568](https://github.com/ShaerWare/AI_Secretary_System/pull/568), issue [#548](https://github.com/ShaerWare/AI_Secretary_System/issues/548))

`orchestrator.py` файлынан legacy telephony, OpenAI-compatible және core health endpoints шығарылды.

**modules/compat/router.py** (~510 жол):
- 5 Pydantic-модель (`ConversationRequest`, `TTSRequest`, `OpenAISpeechRequest`, `ChatMessage`, `ChatCompletionRequest`)
- `synthesize_with_current_voice()` — TTS қозғалтқышын таңдау хелпері (`get_container()` негізінде қайта жазылды)
- 5 legacy telephony endpoints: `POST /tts`, `POST /stt`, `POST /chat`, `POST /process_call`, `POST /reset_conversation`
- 4 OpenAI-compatible endpoints: `GET /v1/models`, `GET /v1/voices`, `POST /v1/audio/speech`, `POST /v1/chat/completions`

**modules/core/router_health.py** (~110 жол):
- `GET /` — root status
- `GET /health` — толық диагностика (services, database, internet monitor, streaming TTS stats)
- `GET /admin/deployment-mode` — ағымдағы профиль

**Негізгі шешімдер:**
- Глобалды айнымалыларға (`voice_service`, `llm_service`, `stt_service` және т.б.) барлық жүгінулер `get_container()` → `container.*` деп ауыстырылды
- Ертерек тіркелген роутерлермен жабылып қалған 4 өлі дубликат (3 auth endpoints + `/admin/status`) жойылды
- `DEPLOYMENT_MODE` әр модульде `os.getenv()` арқылы оқылады (orchestrator ішіндегі глобалға тәуелділіксіз)

**Нәтиже:** orchestrator.py: 3544 → 2875 жол (−669)

---

### Phase 4.4: Finetune endpoints → modules/llm/ + modules/speech/

> **Күйі:** іске асырылды (PR [#570](https://github.com/ShaerWare/AI_Secretary_System/pull/570), issue [#549](https://github.com/ShaerWare/AI_Secretary_System/issues/549))

`orchestrator.py` файлынан барлық LLM және TTS finetune endpoints шығарылды.

**modules/llm/router_finetune.py** (~260 жол):
- 4 Pydantic-модель (`DatasetProcessRequest`, `GenerateProjectDatasetRequest`, `FinetuneConfigRequest`, `AdapterRequest`)
- 17 эндпоинт: dataset (upload, process, config, stats, list, augment, generate-project), training (config, start, stop, status, log), adapters (list, activate, delete)
- Prefix: `/admin/finetune`

**modules/speech/router_finetune.py** (~150 жол):
- 13 эндпоинт: config, samples (list, upload, delete, transcript), transcribe, prepare, processing-status, train (start, stop, status, log), models
- Prefix: `/admin/tts-finetune`
- `tts_finetune_manager` — optional import (try/except)

**Негізгі шешімдер:**
- Екі роутер да тек `DEPLOYMENT_MODE != "cloud"` болғанда (GPU-only), бар `if`-блоктың ішінде тіркеледі
- Эндпоинттер глобалды сервистерге (`voice_service`, `llm_service`) тәуелді емес — өз менеджерлері арқылы жұмыс істейді
- orchestrator-дан жойылды: `get_finetune_manager`, `get_tts_finetune_manager`, `TTS_FINETUNE_AVAILABLE`, `File`, `UploadFile`

**Нәтиже:** orchestrator.py: 2875 → 2471 жол (−404)

### Phase 4.5: Remaining admin endpoints → modules/speech/ + modules/llm/ + modules/monitoring/

> **Күйі:** іске асырылды (PR [#572](https://github.com/ShaerWare/AI_Secretary_System/pull/572), issue [#550](https://github.com/ShaerWare/AI_Secretary_System/issues/550))

`orchestrator.py` файлынан қалған БАРЛЫҚ inline-эндпоинттер шығарылды. Осы кезеңнен кейін файлда **нөл** `@app.get/post/put/delete` — тек `@app.on_event("startup")` және `@app.on_event("shutdown")` қалды.

**modules/speech/router_voices.py** (~205 жол):
- `VoiceRequest` Pydantic-моделі
- 4 эндпоинт: `GET /admin/voices`, `GET /admin/voice`, `POST /admin/voice`, `POST /admin/voice/test`
- Барлығы глобалды айнымалылардың орнына `get_container()` пайдаланады

**modules/llm/router_models.py** (~113 жол):
- 10 эндпоинт: list, scan (start/cancel/status), download (start/cancel/status), delete, search, details
- Prefix: `/admin/models`
- `get_model_manager()` пайдаланады

**modules/monitoring/router_logs.py** (~53 жол):
- 3 эндпоинт: list, read, stream (SSE)
- Prefix: `/admin/logs`
- SSE streaming `require_permission("system", "view")` пайдаланады

**orchestrator.py ішінен не жойылды:**
- 52 inline-эндпоинт (35 өлі дубликат + 17 бірегей)
- 18 Pydantic-модель (барлығы модульдік роутерлерде қайталанған)
- `get_current_tts_service()` helper
- 16 пайдаланылмайтын импорт

**Негізгі шешімдер:**
- `router_voices.py` және `router_models.py` `if DEPLOYMENT_MODE != "cloud"` ішінде тіркеледі (GPU-only)
- `router_logs.py` шартсыз тіркеледі (барлық режимдерде қолжетімді)
- 52 эндпоинттің 35-і өлі дубликаттар болды (ертерек тіркелген модульдік роутерлермен shadowed)

**Нәтиже:** orchestrator.py: 2471 → 1121 жол (−1350). Құрамы: импорттар, middleware, роутерлерді тіркеу, startup/shutdown lifecycle, статикалық файлдарды беру.

### Phase 4.6: Background tasks → TaskRegistry

> **Күйі:** іске асырылды (PR [#578](https://github.com/ShaerWare/AI_Secretary_System/pull/578), issue [#551](https://github.com/ShaerWare/AI_Secretary_System/issues/551))

6 фондық тапсырма `asyncio.create_task()` орнына `TaskRegistry` (Phase 0 инфрақұрылымы) ішіне көшірілді.

**Жаңа файлдар:**

| Файл | Тапсырмалар | Түрі |
|------|--------|-----|
| `modules/core/maintenance.py` | `cleanup_expired_sessions` (1сағ), `periodic_vacuum` (7к, initial_delay=24сағ) | periodic |
| `modules/knowledge/tasks.py` | `build_wiki_embeddings`, `load_collection_indexes` | 10 минут сайын / one-shot |
| `modules/kanban/tasks.py` | `sync_kanban_issues` (15мин, initial_delay=60с) | periodic |
| `modules/ecommerce/tasks.py` | `woocommerce_daily_sync` (күн сайын 23:00 UTC) | ішкі cron-ы бар one-shot |

**Негізгі шешімдер:**
- WooCommerce sync one-shot ретінде тіркелген (кестесін іштей өзі басқарады), себебі TaskRegistry cron-ды қолдамайды
- Wiki RAG тапсырмалары сервисті беру үшін `functools.partial(fn, wiki_rag)` пайдаланады
- Core maintenance TaskRegistry инфрақұрылымымен шатастырмау үшін бөлек `maintenance.py` (`tasks.py` емес) файлында
- graceful shutdown үшін `shutdown_event()` ішіне `task_registry.cancel_all()` қосылды

**Нәтиже:** orchestrator.py: 1121 → 1030 жол (−91). Импорттардан `asyncio`, `datetime`, `timedelta` жойылды.

### Phase 4.7a: Startup helpers → modules/*/startup.py + graceful shutdown

> **Күйі:** іске асырылды (PR [#583](https://github.com/ShaerWare/AI_Secretary_System/pull/583), issue [#580](https://github.com/ShaerWare/AI_Secretary_System/issues/580))

8 helper-функция `orchestrator.py` файлынан домендік `startup.py` модульдеріне шығарылды + graceful shutdown қосылды.

**Жаңа файлдар:**

| Файл | Функциялар |
|------|---------|
| `modules/core/startup.py` | `seed_system_roles()`, `seed_default_workspace()` |
| `modules/llm/startup.py` | `get_or_create_default_gemini_provider()`, `auto_start_bridge()` |
| `modules/channels/telegram/startup.py` | `auto_start_bots()` |
| `modules/channels/whatsapp/startup.py` | `auto_start_bots()` |
| `modules/knowledge/startup.py` | `reload_llm_faq(container)` |
| `modules/speech/startup.py` | `reload_voice_presets(container)` |

**Негізгі шешімдер:**
- `reload_llm_faq` және `reload_voice_presets` `container`-ді аргумент ретінде қабылдайды (глобалды айнымалылардың орнына), контейнер толтырылғаннан кейін шақырылады
- `shutdown_event()` ішіндегі graceful shutdown: `multi_bot_manager.stop_all()`, `whatsapp_manager.stop_all()`, `bridge_manager.stop()` — әрқайсысы try/except ішінде
- `db.integration` ішінен 5 пайдаланылмайтын импорт жойылды

**Нәтиже:** orchestrator.py: 1030 → 805 жол (−225, −22%).

### Phase 4.7b: Сервистерді модульдік инициализациялау + глобалдарды жою

> **Күйі:** іске асырылды (PR [#585](https://github.com/ShaerWare/AI_Secretary_System/pull/585), issue [#581](https://github.com/ShaerWare/AI_Secretary_System/issues/581))

Сервистердің бүкіл inline-инициализациясы `startup_event()` ішінен домендік startup-модульдерге шығарылды. 8 глобалды айнымалы жойылды — `ServiceContainer` ақиқаттың жалғыз көзіне айналды.

**Жаңа/кеңейтілген файлдар:**

| Файл | Функциялар |
|------|---------|
| `modules/speech/startup.py` | `init_tts_services(deployment_mode)`, `init_stt_service()`, `init_streaming_tts_manager()` |
| `modules/llm/startup.py` | `init_llm_service(llm_backend)` → (service, backend), `create_llm_switch_callback(container)` |
| `modules/knowledge/startup.py` | `init_wiki_rag(container, deployment_mode, task_registry)` |
| `modules/core/startup.py` | `init_internet_monitor(container, deployment_mode)`, `check_legacy_files()`, `graceful_shutdown()` |
| `modules/telephony/startup.py` | `init_gsm_services(container, deployment_mode)` |

**Негізгі шешімдер:**
- `_switch_llm` callback `create_llm_switch_callback(container)` тұйықтамалар фабрикасына қайта жасалды — тек `container.llm_service` және `os.environ["LLM_BACKEND"]` ішіне жазады, глобалды айнымалылар пайдаланылмайды
- Optional imports (`VLLM_AVAILABLE`, `PIPER_AVAILABLE`, `XTTS_AVAILABLE`, `OPENVOICE_AVAILABLE`) тиісті domain startup модульдеріне көшірілді
- `init_tts_services()` кілттері `ServiceContainer` атрибуттарымен сәйкес келетін dict қайтарады
- `init_llm_service()` `os.environ` жаңарту үшін `(service, updated_backend)` кортежін қайтарады

**Жойылған глобалды айнымалылар:** `voice_service`, `anna_voice_service`, `piper_service`, `openvoice_service`, `stt_service`, `llm_service`, `streaming_tts_manager`, `current_voice_config`.

**Нәтиже:** orchestrator.py: 805 → 321 жол (−60%). Таза wiring: импорттар, middleware, роутерлерді тіркеу, домендік init-функцияларды шақыру, static files.

---

## Phase 5: EventBus оқиғалары

### Phase 5.1: EventBus инфрақұрылымы + UserRoleChanged / SessionRevoked

> **Күйі:** іске асырылды (PR [#623](https://github.com/ShaerWare/AI_Secretary_System/pull/623), issue [#617](https://github.com/ShaerWare/AI_Secretary_System/issues/617))

EventBus паттернінің продакшендегі алғашқы іске асырылуы: инфрақұрылым (контейнердегі singleton, setup_event_subscriptions) + екі нақты оқиға.

**Инфрақұрылым:**
- `event_bus: EventBus` `ServiceContainer` ішіне қосылды (`app/dependencies.py`)
- `modules/core/startup.py` ішіндегі `setup_event_subscriptions(event_bus)` — `orchestrator.py` startup кезінде шақырылады, өңдегіштерді тіркейді
- `InternetMonitor` енді `container.event_bus` алады (бұрын `None`)
- `ConnectivityStatus` және `InternetStatusChanged` `internet_monitor.py` ішінен `modules/core/events.py` ішіне көшірілді

**Оқиғалар:**

| Оқиға | Жариялаушы | Өңдегіш |
|---------|----------|------------|
| `UserRoleChanged` | `WorkspaceService.update_member_role()` | `_member_role_cache.invalidate_user()` + `revoke_all_user_sessions()` |
| `SessionRevoked` | `UserService.update_password()`, `set_role()`, `set_active()`, `WorkspaceService.remove_member()` | `_member_role_cache.invalidate_user()` + `revoke_all_user_sessions()` |

**Не алынып тасталды:**
- `router_workspace.py` ішінен `_member_role_cache.invalidate_user()` және `revoke_all_user_sessions()` тікелей шақырулары
- `UserService._revoke_user_sessions()` ішінен `auth_manager.revoke_all_user_sessions()` тікелей шақыруы
- `UserService._revoke_user_sessions()` әдісі `_publish_session_revoked()` әдісімен ауыстырылды

**Келесі Phase 5.x үшін конвенция:**
- Оқиғалар `modules/{domain}/events.py` ішінде анықталады (немесе core үшін `modules/core/events.py`)
- Жазылымдар домен `startup.py` файлындағы `setup_events()` функциясында тіркеледі
- Жариялаушы bus-ты `get_container().event_bus` арқылы алады (lazy import)

### Phase 5.2: KnowledgeUpdated event — FAQ cache reload

> **Күйі:** іске асырылды (PR [#625](https://github.com/ShaerWare/AI_Secretary_System/pull/625), issue [#618](https://github.com/ShaerWare/AI_Secretary_System/issues/618))

`knowledge` және `llm` домендерін ажырату: FAQ роутері `KnowledgeUpdated` оқиғасын жариялайды, LLM домені оған жазылып, FAQ кэшін қайта жүктейді.

**Жаңа файл:** `modules/knowledge/events.py`

```python
@dataclass
class KnowledgeUpdated(BaseEvent):
    kind: str = ""      # "faq", "wiki", "collection"
    action: str = ""    # "created", "updated", "deleted", "reloaded"
    item_id: int | None = None
```

| Оқиға | Жариялаушы | Өңдегіш |
|---------|----------|------------|
| `KnowledgeUpdated(kind="faq")` | `router_faq.py` ішіндегі FAQ CRUD (add, update, delete, reload) | `setup_llm_event_subscriptions()` → LLM service ішіндегі reload FAQ cache |

**Негізгі шешімдер:**
- Startup FAQ reload (`modules/knowledge/startup.py:reload_llm_faq`) тікелей шақыру болып қалады — инициализация кезіндегі сенімділік үшін
- Өңдегіш `modules/llm/startup.py` ішінде (LLM логикасының жанында) орналасқан, `setup_event_subscriptions()` ішінен шақырылады
- `/reload` және `/test` endpoints бұрынғыдай `container.llm_service`-ті тікелей оқиды (view-layer, coupling емес)
- Event generic — болашақта wiki/collection updates `KnowledgeUpdated`-ті қайта пайдалана алады

### Phase 5.3: DatasetSynced — CRM/ecommerce/kanban-ды knowledge-тен ажырату

> **Күйі:** іске асырылды (PR [#627](https://github.com/ShaerWare/AI_Secretary_System/pull/627), issue [#619](https://github.com/ShaerWare/AI_Secretary_System/issues/619))

`modules/core/events.py` ішіндегі жаңа `DatasetSynced` оқиғасы CRM, ecommerce және kanban-ды knowledge доменінен ажыратады.

```python
@dataclass
class DatasetSynced(BaseEvent):
    dataset_name: str = ""
    file_path: str = ""
    record_count: int = 0
    source_module: str = ""
```

| Оқиға | Жариялаушы | Өңдегіш |
|---------|----------|------------|
| `DatasetSynced` | `modules/crm/router.py`, `modules/ecommerce/router.py`, `modules/ecommerce/sync.py`, `modules/kanban/router.py` | `setup_knowledge_event_subscriptions()` → коллекция, құжаттар жасау, reload RAG |
| `DatasetCleared` (= `record_count=0` бар DatasetSynced) | сол роутерлер (clear endpoints) | `setup_knowledge_event_subscriptions()` → құжаттарды/коллекцияны жою, reload RAG |

**Негізгі шешімдер:**
- Жариялаушылар файлды дискіге сақтап, оқиғаны жариялайды — knowledge өңдегіші файлды алады
- `DatasetCleared` — `record_count=0` және бос `file_path` бар сол `DatasetSynced`
- `modules/knowledge/startup.py` ішіндегі knowledge handler — коллекция жасайды, файлды талдайды, құжаттар жасайды

### Phase 5.4: Widget → CRM events (WidgetSessionCreated, WidgetMessageSent, WidgetContactSubmitted)

> **Күйі:** іске асырылды (PR [#629](https://github.com/ShaerWare/AI_Secretary_System/pull/629), issue [#620](https://github.com/ShaerWare/AI_Secretary_System/issues/620))

Бүкіл amoCRM логикасы (~150 жол) `widget/router_public.py` ішінен CRM доменіне көшірілді. Виджет енді 3 оқиға жариялайды; CRM оларға жазылып, әрекет етеді.

**Жаңа файл:** `modules/channels/widget/events.py`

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

**Өңдегіш:** `modules/crm/startup.py` ішіндегі `setup_crm_event_subscriptions()`

| Оқиға | Жариялаушы | Өңдегіш |
|---------|----------|------------|
| `WidgetSessionCreated` | `widget/router_public.py` (бірінші хабарлама, `asyncio.create_task` арқылы fire-and-forget) | amoCRM лидін жасау + metadata бар жазба (IP, UTM, referrer) |
| `WidgetMessageSent` | `widget/router_public.py` (ЖИ-дің әр жауабынан кейін, fire-and-forget) | Лидке жазба қосу (user + AI мәтіні) |
| `WidgetContactSubmitted` | `widget/router_public.py` (байланыс формасы, `await`) | amoCRM контактісін жасау + лидке байлау (немесе жаңа лид жасау) |

**Негізгі шешімдер:**
- `WidgetSessionCreated` және `WidgetMessageSent` `asyncio.create_task()` арқылы жарияланады (fire-and-forget) — SSE ағынын бұғаттамайды
- `WidgetContactSubmitted` `await` арқылы жарияланады — синхронды, бірақ endpoint CRM күйінсіз `{"ok": True}` қайтарады
- CRM өңдегіштері `from app.services import amocrm_service` lazy import пайдаланады және бәрін try/except ішіне орайды
- router_public.py ішінен жойылды: `_save_amocrm_lead_id()`, `_widget_create_amocrm_lead()`, `_widget_add_note_to_lead()`

### Phase 5.5: BotProcessDied — process watcher + auto-restart

> **Күйі:** іске асырылды (PR [#633](https://github.com/ShaerWare/AI_Secretary_System/pull/633), issue [#621](https://github.com/ShaerWare/AI_Secretary_System/issues/621))

Жаңа функционал — мерзімді watcher-task аяқталған бот-процестерді анықтап, EventBus арқылы әрекет етеді.

**Жаңа файл:** `modules/channels/events.py`

```python
@dataclass
class BotProcessDied(BaseEvent):
    channel: str = ""          # "telegram" | "whatsapp"
    instance_id: str = ""
    exit_code: int | None = None
    uptime_seconds: float = 0.0
```

| Компонент | Сипаттамасы |
|-----------|----------|
| **Watcher** | `modules/channels/startup.py` ішіндегі `watch_bot_processes()`, TaskRegistry interval=30s |
| **Аудит** | `_audit_bot_death()` → `AuditService.log(action="process_died")` |
| **Auto-restart** | `_auto_restart_bot()` — backoff 10/20/30с, ең көбі 3 әрекет, uptime > 60с болғанда қалпына келтіріледі |
| **Graceful stop** | exit_code=0 → тек логқа жазу, қайта іске қосу басталмайды |

### Phase 5.6: ConfigChanged — runtime config propagation

> **Күйі:** іске асырылды (PR [#634](https://github.com/ShaerWare/AI_Secretary_System/pull/634), issue [#622](https://github.com/ShaerWare/AI_Secretary_System/issues/622))

Глобалды конфиг `ConfigService` арқылы өзгергенде `ConfigChanged` жарияланады, жазылушылар баптауларды рестартсыз қолданады.

```python
@dataclass
class ConfigChanged(BaseEvent):
    key: str = ""
    value: Any = None
    previous_value: Any = None
    namespace: str = ""  # кілттің бірінші сегменті: "widget", "telegram", "tts"
```

| Компонент | Сипаттамасы |
|-----------|----------|
| **Publisher** | `ConfigService.set()`, `set_telegram()`, `set_widget()` — `session.commit()` кейін |
| **Namespace** | Сүзгілеу үшін кілттен алынады (`widget.colors.primary` → `widget`) |
| **Аудит** | `on_config_changed` → previous/new value бар `AuditService.log(action="config_changed")` |
| **Аясы** | Тек глобалды `config` кестесі. Инстанс баптаулары (telegram_instances, widget_instances) — домендік API арқылы |

---

## Phase 6: Protocol interfaces

> **Күйі:** іске асырылды (PR [#640](https://github.com/ShaerWare/AI_Secretary_System/pull/640), issue [#496](https://github.com/ShaerWare/AI_Secretary_System/issues/496))

Protocol-кластар сервистердің **идеалды** (мақсатты) келісімшарттарын сипаттайды — архитектуралық north star. Ағымдағы іске асырулар әзірге Protocol-дарға сәйкес келмейді; оларға келтіру — Phase 7 (#641) міндеті.

TypedDict-схемалар деректердің **идеалды** пішіндерін сипаттайды (ағымдағы `to_dict()` емес). `dict`-пен кері үйлесімді — бар `session["id"]` коды жұмысын жалғастырады.

### Protocol-дар

| Protocol | Файл | Негізгі әдістер |
|----------|------|-----------------|
| **KnowledgeService** | `modules/knowledge/protocols.py` | `search()`, `retrieve_context()`, `get_collections()`, `sync_documents()`, `find_faq_answer()` |
| **LLMService** | `modules/llm/protocols.py` | `generate()`, `stream()`, `resolve_backend()`, `list_providers()` |
| **ChatService** | `modules/chat/protocols.py` | `create_session()`, `send_message()`, `stream_message()`, `get_history()`, `share_session()` |
| **AuthService** | `modules/core/protocols.py` | `authenticate()`, `validate_token()`, `get_permissions()`, `has_permission()`, `get_roles()` |

### TypedDict-схемалар

| Домен | Файл | Типтер |
|-------|------|------|
| Knowledge | `modules/knowledge/schemas.py` | `SearchResult`, `CollectionInfo`, `DocumentInfo`, `SyncResult`, `FAQEntryInfo` |
| LLM | `modules/llm/schemas.py` | `LLMConfig`, `ProviderInfo`, `LLMParams`, `StreamChunk`, `ToolCall`, `TokenUsage` |
| Chat | `modules/chat/schemas.py` | `SessionInfo`, `SessionSummary`, `MessageInfo`, `StreamChunk`, `ShareInfo` |
| Core | `modules/core/schemas.py` | `UserInfo`, `TokenInfo`, `LoginResult`, `PermissionMap`, `RoleInfo`, `WorkspaceInfo`, `WorkspaceMemberInfo` |

### Конвенциялар

- Барлық Protocol-дар `isinstance()` қолдау үшін `@runtime_checkable` белгісімен белгіленген
- Protocol-файлдардағы schema-типтердің импорттары — `TYPE_CHECKING` блогы арқылы (ruff TCH талабы)
- Protocol-дардың барлық әдістері — `async`
- LLMConfig және StreamChunk үшін `total=False` (барлық өрістер міндетті емес)

### Phase 7: Service facade migration

> **Күйі:** ✅ Аяқталды (7.1–7.4) — parent issue [#641](https://github.com/ShaerWare/AI_Secretary_System/issues/641)

Phase 6 Protocols-ын іске асыратын бірыңғай фасадтар жасау. **Strangler Fig** паттерні: жұқа орауыш бар функцияларға/сервистерге делегаттайды, `dict` → `TypedDict` түрлендіреді.

#### Phase 7.1: AuthService facade

> Іске асырылды: PR [#655](https://github.com/ShaerWare/AI_Secretary_System/pull/655), issue [#642](https://github.com/ShaerWare/AI_Secretary_System/issues/642)

**Файл:** `modules/core/auth_service.py`

`auth_manager.py` (authenticate, sessions, permissions) мен domain services (`UserService`, `RoleService`, `WorkspaceService`) біріктіреді.

- lazy imports арқылы бар функцияларға делегаттайды
- `_user_dict_to_info()`, `_role_dict_to_info()` түрлендіргіштері → `schemas.py` ішінен TypedDicts
- Singleton: `auth_service = AuthService()`
- Кэштер `auth_manager` ішінде қалады — фасад оларды қайталамайды

#### Phase 7.2: KnowledgeService facade

> Іске асырылды: PR [#656](https://github.com/ShaerWare/AI_Secretary_System/pull/656), issue [#643](https://github.com/ShaerWare/AI_Secretary_System/issues/643)

**Файл:** `modules/knowledge/facade.py`

`wiki_rag_service` (BM25 + embeddings search) мен 4 domain services (`FAQService`, `KnowledgeCollectionService`, `KnowledgeDocService`, `GitHubRepoProjectService`) біріктіреді.

- `wiki_rag_service`-ке `ServiceContainer` арқылы lazy қатынау (индекстер жүктелген кезде кейінірек инициализацияланады)
- Multi-collection search: `collection_ids` бірнеше ID қамтыса → әрқайсысы бойынша параллель `search_async`, merge + `(source_file, title)` бойынша dedup, score бойынша sort
- `retrieve_context()` маршруттайды: бір collection → `retrieve_async`, бірнешеу → `retrieve_multi_async`
- `_to_search_result()`, `_to_collection_info()`, `_to_document_info()`, `_to_faq_entry_info()` түрлендіргіштері → `schemas.py` ішінен TypedDicts
- `sync_documents()` `get_document_filenames()` + `wiki_rag.reload_collection()` + Vector Search sync-ке делегаттайды
- `modules/knowledge/startup.py` ішіндегі `init_wiki_rag()` арқылы `ServiceContainer.knowledge_service` ішінде тіркелген

Тұтынушылар `container.wiki_rag_service.retrieve()` орнына `container.knowledge_service.retrieve_context()` пайдалануға көше алады. Ескі синглтондар (`faq_service`, `knowledge_collection_service`, etc.) және `container.wiki_rag_service` backward compat үшін қалады.

#### Phase 7.3: LLMService facade

> Іске асырылды: PR [#657](https://github.com/ShaerWare/AI_Secretary_System/pull/657), issue [#644](https://github.com/ShaerWare/AI_Secretary_System/issues/644)

**Файл:** `modules/llm/facade.py`

`CloudLLMService` / `VLLMLLMService` (генерация) мен `CloudProviderService` (провайдерлер CRUD) біріктіреді.

- `container.llm_service`-ке lazy қатынау — InternetMonitor арқылы backend ауыстыруды дұрыс өңдейді
- `generate(messages, config)` — `asyncio.to_thread` арқылы sync provider call → `str`
- `stream(messages, config)` — thread ішіндегі sync generator, `StreamChunk` TypedDict-ке қалыпқа келтіреді (кәдімгі `str`-ді де, tool_calls бар `dict`-ті де өңдейді)
- `resolve_backend(backend_id)` / `list_providers()` `CloudProviderService` → `ProviderInfo`-ға делегаттайды
- `_to_provider_info()`, `_to_stream_chunk()` түрлендіргіштері → `schemas.py` ішінен TypedDicts
- `_resolve_llm(config)` LLMConfig ішінен runtime params (temperature, max_tokens, etc.) қолданады
- `orchestrator.py` арқылы `ServiceContainer.llm_service_facade` ішінде тіркелген

**Scope**: фасад провайдерді шақыруды инкапсуляциялайды. Prompt assembly, RAG-инъекция, agentic tool loop және token accounting шақырушыларда (chat router, widget router) қалады — бұл presentation/orchestration logic.

#### Phase 7.4: ChatService facade

> Іске асырылды: PR [#658](https://github.com/ShaerWare/AI_Secretary_System/pull/658), issue [#645](https://github.com/ShaerWare/AI_Secretary_System/issues/645)

**Файл:** `modules/chat/facade.py`

Ең ауқымды фасад: `ChatService` (сессиялар/хабарламалар CRUD), `ChatShareService` (бөлісу) және LLM генерациясын бірыңғай келісімшартқа біріктіреді.

- `send_message(session_id, content, *, llm_service, session_data, system_prompt, rag_mode, collection_ids, parent_id)` — non-streaming: prompt assembly → RAG injection → agentic tool loop (10 итерацияға дейін) → save response → `dict`
- `stream_message(...)` — streaming нұсқасы, мына оқиғалары бар `AsyncIterator[StreamChunk]` қайтарады: `user_message`, `chunk`, `tool_start`, `tool_end`, `assistant_message`, `done`, `error`
- `share_session()` / `unshare_session()` `ChatShareService`-ке делегаттайды
- CRUD әдістері (`create_session`, `get_session`, `list_sessions`, `delete_session`, `get_history`, `add_message`) `ChatService`-ке делегаттайды
- `llm_service`, `wiki_rag_service`, `web_search_service` үшін `ServiceContainer`-ге lazy қатынау
- `orchestrator.py` арқылы `ServiceContainer.chat_service_facade` ішінде тіркелген

Роутермен **жауапкершілікті бөлу**: роутер HTTP міндеттерін сақтайды (auth, rate limiting, override/widget/mobile бойынша LLM backend resolution, image uploads/OCR, RAG config resolution). Фасад негізгі ағынды иеленеді: prompt assembly → RAG → context trimming → agentic loop → save.

Рефакторинг роутердің 4 endpoint-інен (send, stream, edit, regenerate) ~500 жол inline-кодты жойды.

---

## Тесттер

Core инфрақұрылымы мен EventBus оқиғаларына арналған unit-тесттер:

```bash
pytest tests/unit/test_event_bus.py tests/unit/test_event_subscriptions.py tests/unit/test_knowledge_events.py tests/unit/test_dataset_synced.py tests/unit/test_widget_crm_events.py tests/unit/test_bot_process_watcher.py tests/unit/test_config_changed.py tests/unit/test_task_registry.py tests/unit/test_health_registry.py -v
```

| Файл | Тесттер саны | Нені қамтиды |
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

## Модульдік декомпозиция жоспары

> Толық жоспар: issue [#489](https://github.com/ShaerWare/AI_Secretary_System/issues/489)
> Стратегия: **Strangler Fig** — жаңа код ескі кодтың жанында, импорттарды біртіндеп көшіру, ескі файлдар → реэкспорт-фасадтар.

| Кезең | Сипаттамасы | Issue | Күйі |
|------|----------|-------|--------|
| **0** | Core инфрақұрылымы (EventBus, TaskRegistry, HealthRegistry) | [#490](https://github.com/ShaerWare/AI_Secretary_System/issues/490) | ✅ Аяқталды |
| **1** | `db/models.py` → домендік модульдерге бөлу | [#491](https://github.com/ShaerWare/AI_Secretary_System/issues/491) | ✅ Аяқталды |
| **2** | `db/integration.py` → домендік сервистер + фасадқа бөлу | [#492](https://github.com/ShaerWare/AI_Secretary_System/issues/492) | ✅ Аяқталды (#501, #502, #503) |
| **3** | Роутерлерді домендік модульдерге көшіру | [#493](https://github.com/ShaerWare/AI_Secretary_System/issues/493) | ✅ Аяқталды (#508 ✅, #509 ✅, #510 ✅, #511 ✅, #512 ✅, #513 ✅, #514) |
| **4** | `orchestrator.py` декомпозициясы | [#494](https://github.com/ShaerWare/AI_Secretary_System/issues/494) | ✅ Аяқталды (4.1–4.7b) |
| **5** | EventBus оқиғаларын енгізу | [#495](https://github.com/ShaerWare/AI_Secretary_System/issues/495) | ✅ Аяқталды (5.1–5.6) |
| **6** | Протоколдық интерфейстер (Protocol + TypedDict) | [#496](https://github.com/ShaerWare/AI_Secretary_System/issues/496) | ✅ Аяқталды |
| **7** | Service facade migration — Protocol-дарға келтіру | [#641](https://github.com/ShaerWare/AI_Secretary_System/issues/641) | ✅ Аяқталды (7.1–7.4) |

### Негізгі шектеулер

1. **Alembic-миграциялар** — бар миграциялардағы `from db.models import ...` бұзылмас үшін `db/models.py` реэкспорт-фасад ретінде қалады
2. **SQLAlchemy Base** — барлық домендік модельдер үшін `db/database.py` ішіндегі бірыңғай `Base` (create_all, relationships, autogenerate)
3. **Cross-domain FK** — `workspace_id`, `owner_id → User.id` — «бәрі core-ға тәуелді» деген қалыпты тәуелділік, FK сақталады
4. **Параллель әзірлеу** — әр кезеңді бір машина орындайды, нақты шекаралары бар шағын PR-лар

---

← [[Database]] | [[Deployment-Profiles]] →
