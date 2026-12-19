<!--
source: e0bc44b8ac60
name: Дерекқор
description: Секретарь24 дерекқоры: async SQLAlchemy арқылы SQLite, WAL режимі, SQLITE_BUSY қайталаулары, Unit of Work, миграциялар, диагностика және тесттер.
-->

# Дерекқор

Жүйе негізгі ДҚБЖ ретінде async SQLAlchemy + aiosqlite арқылы SQLite пайдаланады. Үш тәуелсіз дерекқор файлы бар:

| Дерекқор | Жол | Мақсаты |
|-------------|------|------------|
| **Негізгі** | `data/secretary.db` | Пайдаланушылар, сессиялар, чаттар, боттар, виджеттер, CRM, канбан және т.б. |
| **Telegram Sales** | `data/sales.db` (single) / `data/sales_{bot_id}.db` (multi) | Telegram-боттың сату воронкасы (пайдаланушылар, оқиғалар, discovery, төлемдер) |
| **WhatsApp Sales** | `data/wa_sales.db` (single) / `data/wa_sales_{instance_id}.db` (multi) | WhatsApp-боттың сату воронкасы (пайдаланушылар, оқиғалар, discovery) |

> **Legacy жолдарын көшіру:** v1.1-ге дейін Telegram sales DB әдепкі бойынша жоба түбірінде (`sales.db`) жасалатын. Енді барлық дерекқорлар `data/` ішінде сақталады. Бот іске қосылғанда ескі файл WAL/SHM сайдкарларымен бірге `data/sales.db`-ге автоматты түрде көшіріледі.

## PRAGMA инициализациясы

Әр дерекқорға қосылған кезде оңтайлы PRAGMA автоматты түрде орнатылады:

| PRAGMA | Мәні | Мақсаты |
|--------|----------|------------|
| `journal_mode` | `WAL` | Жазу кезінде бәсекелес оқу (толық бұғаттаудың орнына) |
| `foreign_keys` | `ON` | Сыртқы кілттерді тексеруді және `ON DELETE CASCADE` қосу |
| `busy_timeout` | `5000` | Бұғаттау кезінде 5 секунд күту (лезде қатенің орнына) |
| `synchronous` | `NORMAL` | WAL режимі үшін жылдамдық пен сенімділіктің оңтайлы теңгерімі |

### Негізгі дерекқор (SQLAlchemy)

PRAGMA `engine.sync_engine`-дегі event listener арқылы орнатылады:

```python
# db/database.py
@event.listens_for(engine.sync_engine, "connect")
def _set_sqlite_pragmas(dbapi_conn, connection_record):
    cursor = dbapi_conn.cursor()
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.execute("PRAGMA busy_timeout=5000")
    cursor.execute("PRAGMA synchronous=NORMAL")
    cursor.close()
```

`StaticPool` (жалғыз тұрақты қосылым) кезінде listener дәл 1 рет іске қосылады.

### Sales дерекқорлары (aiosqlite)

PRAGMA тікелей `SalesDatabase.init()` ішінде орнатылады:

```python
# telegram_bot/sales/database.py, whatsapp_bot/sales/database.py
await self._db.execute("PRAGMA journal_mode=WAL")
await self._db.execute("PRAGMA foreign_keys=ON")
await self._db.execute("PRAGMA busy_timeout=5000")
await self._db.execute("PRAGMA synchronous=NORMAL")
```

## WAL режимі

**Write-Ahead Logging (WAL)** — оқушылардың жазу кезінде бұғатталмауына мүмкіндік беретін журналдау режимі. Ерекшеліктері:

- WAL кезінде қосымша файлдар пайда болады: `secretary.db-wal` және `secretary.db-shm`
- Дұрыс аяқталғанда үш дерекқор да `PRAGMA wal_checkpoint(TRUNCATE)` орындайды:
  - Негізгі: `db/database.py` ішіндегі `close_db()`
  - Sales (Telegram/WhatsApp): тиісті `sales/database.py` ішіндегі `SalesDatabase.close()`
- **Бэкаптар қауіпсіз**: `BackupService` әр `.db` файлын көшірер алдында WAL checkpoint-ті автоматты түрде шақырады және safety net ретінде `-wal`/`-shm` сайдкарларын қосады ([[Backup]] қараңыз)

## SQLITE_BUSY retry

`busy_timeout=5000` бар SQLite WAL режимі бәсекелес жазулардың көбін автоматты түрде өңдейді. 5 секундтық күту таусылса (жоғары жүктеме), `OperationalError("database is locked")` `@retry_on_busy()` декораторымен өңделеді:

| Параметр | Мәні |
|----------|----------|
| Модуль | `db/retry.py` |
| Ең көп әрекет | 3 (+ біріншісі) |
| Кідіріс | Экспоненциалды: 0.1s → 0.2s → 0.4s |
| Журналдау | Әр retry-да WARNING, таусылғанда ERROR |
| Метрика | `/health` ішіндегі `busy_retry_count` |

Декоратор домендік сервистердің (`modules/*/service.py`) write-әдістеріне қолданылған, соның ішінде:

- `ChatService` — 11 әдіс (create/update/delete session, bulk delete, add/edit/delete message, branch, switch, rename branch)
- `TelegramSessionService.set_session`
- `AuditService.log`
- `PaymentService.log_payment`
- `UserSessionService` — 4 әдіс (create, revoke by jti, revoke by user-agent, cleanup)
- сондай-ақ шығыс хабарламалар кезегінің, КҰ-ның, жұмыс бөлмесінің, клиент карточкаларының және сатып алулардың сервистері

Әр сервис әдісі = толық транзакция (`async with AsyncSessionLocal(): ... commit()`), сондықтан retry автоматты түрде жаңа сессия алады.

## Health Check

`GET /health` эндпоинті дерекқор туралы кеңейтілген ақпарат қайтарады. Сұраныс `asyncio.wait_for(timeout=5s)` ішіне оралған — дерекқор бұғатталса, қатып қалудың орнына `{"status": "timeout"}` қайтарады.

```json
{
  "database": {
    "sqlite": {
      "status": "ok",
      "path": "/app/data/secretary.db",
      "size_bytes": 3489792,
      "size_mb": 3.33,
      "wal_size_bytes": 0,
      "integrity": true,
      "pragma": {
        "journal_mode": "wal",
        "foreign_keys": true,
        "busy_timeout": 5000
      },
      "busy_retry_count": 0
    }
  }
}
```

| Өріс | Сипаттама |
|------|----------|
| `integrity` | `PRAGMA integrity_check(1)` — жылдам тексеру (тек бірінші қате) |
| `wal_size_bytes` | WAL файлының өлшемі (0 = деректер негізгі файлға көшірілген) |
| `pragma` | Ағымдағы PRAGMA (күтілгенмен сәйкес келмесе — инициализация мәселесі) |
| `busy_retry_count` | Іске қосылған сәттен бергі SQLITE_BUSY retry-лардың жинақталған саны |

## Қызмет көрсету

### Мерзімді VACUUM

SQLite жойғаннан кейін дискіге орынды қайтармайды. `VACUUM` пайдаланылмайтын кеңістікті босатып, дерекқор файлын қайта жинайды.

- **Кесте**: `TaskRegistry` тапсырмасы `periodic-vacuum` (`modules/core/maintenance.py`) — бірінші іске қосу 24 сағаттан кейін, содан кейін әр 7 күн сайын
- **Іске асыру**: `AUTOCOMMIT` isolation арқылы `db/database.py:run_vacuum()` (VACUUM-ды транзакция ішінде орындауға болмайды)
- **Лог**: `"Database VACUUM completed in X.Xms"`

### Graceful Shutdown

`close_db()` `engine.dispose()` алдында `PRAGMA wal_checkpoint(TRUNCATE)` орындайды — WAL-дағы барлық деректер негізгі файлға көшіріледі, WAL нөлденеді.

## Unit of Work (транзакциялар)

Негізгі дерекқор **Unit of Work** паттернін пайдаланады: репозиторийлер **тек** `flush()` жасайды (SQL-ды коммитсіз дерекқорға жібереді), ал **коммитті** шақырушы код — домендік сервис (`modules/*/service.py`) немесе роутер орындайды.

```
┌──────────────────────────────────────────┐
│ Caller (manager / router / service)      │
│  async with AsyncSessionLocal() as s:    │
│      repo = SomeRepo(s)                  │
│      await repo.create(entity)  # flush  │
│      await repo.update(other)   # flush  │
│      await session.commit()     # ← ✅   │
└──────────────────────────────────────────┘
```

### Не үшін?

- **Атомарлық**: бірнеше операция бір транзакция ретінде коммиттеледі — не бәрі, не ешқайсысы
- **Консистенттілік**: операциялар арасында қате болса, деректер дерекқорға жартылай түспейді
- **Бақылау**: өзгерістерді қашан бекітуді шақырушы код шешеді

### Ережелер

| Қабат | `flush()` | `commit()` | `rollback()` |
|------|-----------|------------|---------------|
| **Репозиторийлер** (`db/repositories/`) | Иә | Жоқ | Жоқ |
| **BaseRepository** (`create`, `update`, `delete`) | Иә (автоматты түрде) | Жоқ | Жоқ |
| **Домендік сервистер** (`modules/*/service.py`) | Жоқ | Иә (барлық операциялардан кейін) | Жоқ (session context өңдейді) |
| **Роутерлер** (`modules/*/router*.py`) | Жоқ | Иә (`AsyncSessionLocal` бар write-блоктар) | Жоқ |
| **`get_async_session()`** (FastAPI DI) | Жоқ | Иә (сәтті болғанда автоматты түрде) | Иә (ерекше жағдайда) |
| **`get_session_context()`** | Жоқ | Иә (сәтті болғанда автоматты түрде) | Иә (ерекше жағдайда) |

### Мысал

```python
# db/repositories/user.py — тек flush
async def create(self, entity):
    self.session.add(entity)
    await self.session.flush()  # SQL INSERT, бірақ бекітілмеген
    return entity

# modules/core/service.py — домендік сервистегі коммит
async def create_user(self, ...):
    async with AsyncSessionLocal() as session:
        repo = UserRepository(session)
        user = await repo.create(User(...))
        await session.commit()  # ← транзакцияны бекіту
        return user.to_dict()
```

### Антипаттерндер

```python
# ❌ БОЛМАЙДЫ: репозиторийдегі коммит
async def create(self, entity):
    self.session.add(entity)
    await self.session.commit()  # Unit of Work-ті бұзады

# ❌ БОЛМАЙДЫ: роутерде коммитті ұмыту
async with AsyncSessionLocal() as session:
    repo = SomeRepo(session)
    await repo.create(entity)
    # commit жоқ → деректер жоғалады!
```

## Модельдер

70 SQLAlchemy моделі 23 домендік `modules/{domain}/models.py` файлына бөлінген. `Base` `db/database.py` ішінде анықталған. `db/models.py` — backward compatibility үшін реэкспорт-фасад.

| Домен | Файл | Модельдер |
|-------|------|--------|
| core | `modules/core/models.py` | User, UserIdentity, UserSession, Role, RolePermission, Workspace, WorkspaceMember, WorkspaceInvite, SystemConfig |
| chat | `modules/chat/models.py` | ChatSession, ChatSessionPrompt, ChatMessage, ChatSessionShare, ResourceShare |
| telegram | `modules/channels/telegram/models.py` | BotInstance, TelegramSession + 13 Bot* моделі |
| whatsapp | `modules/channels/whatsapp/models.py` | WhatsAppInstance |
| widget | `modules/channels/widget/models.py` | WidgetInstance |
| mobile | `modules/channels/mobile/models.py` | MobileAppInstance, MobilePushToken |
| llm | `modules/llm/models.py` | CloudLLMProvider, LLMPreset |
| knowledge | `modules/knowledge/models.py` | KnowledgeCollection, KnowledgeDocument, FAQEntry, GitHubRepoProject, RSSFeed, RSSFeedItem, GoogleDriveProject |
| speech | `modules/speech/models.py` | TTSPreset |
| monitoring | `modules/monitoring/models.py` | AuditLog, UsageLog, UsageLimits |
| crm | `modules/crm/models.py` | AmoCRMConfig, AmoCRMSyncLog |
| ecommerce | `modules/ecommerce/models.py` | WooCommerceConfig |
| kanban | `modules/kanban/models.py` | KanbanProject, KanbanTask, KanbanTaskDependency, KanbanChecklistItem |
| claude_code | `modules/claude_code/models.py` | ClaudeCodeSession, ClaudeCodeProject |
| sales | `modules/sales/models.py` | PaymentLog |
| admin | `modules/admin/models.py` | UserConsent |
| telephony | `modules/telephony/models.py` | GSMCallLog, GSMSMSLog |
| google | `modules/google/models.py` | GoogleOAuthToken |
| outbound | `modules/outbound/models.py` | OutboundMessage |
| kp | `modules/kp/models.py` | KpQuote, KpTimerRule, KpEvent |
| clients | `modules/clients/models.py` | ClientProfile |
| procurement | `modules/procurement/models.py` | ProductOffer |
| workroom | `modules/workroom/models.py` | WorkProject, WorkProjectChat, WorkUserState, WorkMessageLink |

### Жаңа модель қосу

1. `modules/{domain}/models.py` жасаңыз/өңдеңіз — `from db.database import Base`
2. `db/models.py` ішіне реэкспорт қосыңыз (import + `__all__`)
3. Alembic миграциясын жасаңыз: `alembic revision --autogenerate -m "description"`

> Толығырақ: [PR #499](https://github.com/ShaerWare/AI_Secretary_System/pull/499), issue [#491](https://github.com/ShaerWare/AI_Secretary_System/issues/491)

## Миграциялар

Миграциялардың үш жүйесі:

| Жүйе | Қашан қолдану керек |
|---------|-------------------|
| **Alembic** (ұсынылады) | Schema changes: `ALTER TABLE`, жаңа кестелер, индекстер |
| **`scripts/migrate_*.py`** | Data migrations: бэкфиллдер, деректерді көшіру, мәндердің атын өзгерту |
| **`Base.metadata.create_all`** | Іске қосылғанда автоматты түрде — жоқ кестелерді жасайды (барларын өзгертпейді) |

> **Маңызды:** Жаңа data migration скриптері `scripts/_migration_template.py` шаблонын **міндетті түрде** пайдалануы керек — ол қате кезінде `BEGIN IMMEDIATE` / `ROLLBACK` қамтамасыз етеді (жартылай миграциялар болмайды). Миграцияларды тек қолданба тоқтатылған кезде іске қосыңыз.

```bash
# Alembic (schema changes)
alembic upgrade head
alembic revision --autogenerate -m "description"
alembic history

# Data migrations (шаблоннан)
cp scripts/_migration_template.py scripts/migrate_<name>.py
# migrate() өңдеңіз, содан кейін:
python scripts/migrate_<name>.py   # транзакция, қате кезінде кері қайтару
```

## Диагностика

### PRAGMA тексеру

```bash
# Docker ішінде
docker exec ai-secretary python -c "
import asyncio
from db.database import AsyncSessionLocal, init_db
from sqlalchemy import text

async def check():
    await init_db()
    async with AsyncSessionLocal() as s:
        for p in ['journal_mode', 'foreign_keys', 'busy_timeout', 'synchronous']:
            r = (await s.execute(text(f'PRAGMA {p}'))).scalar()
            print(f'{p} = {r}')

asyncio.run(check())
"
```

Күтілетін нәтиже:
```
journal_mode = wal
foreign_keys = 1
busy_timeout = 5000
synchronous = 1
```

### Тұтастықты тексеру

```bash
sqlite3 data/secretary.db "PRAGMA integrity_check;"
# Жауап: ok
```

### FK тексеру

```bash
sqlite3 data/secretary.db "PRAGMA foreign_key_check;"
# Бос нәтиже = FK бұзушылықтары жоқ
```

## Тесттер

`tests/unit/` ішінде 580-ге жуық тест:

```bash
pytest tests/unit/ -v -o asyncio_mode=auto
```

### SQLITE_BUSY retry тесттері (`test_retry_on_busy.py`)

| Тест | Нені тексереді |
|------|---------------|
| `test_succeeds_on_first_try` | Қате болмаса retry жоқ |
| `test_retries_on_locked` | 2× сәтсіз → сәтті, есептегіш +2 |
| `test_exhausted_reraises` | Барлық retry таусылды → бастапқы ерекше жағдай |
| `test_non_busy_error_not_retried` | Басқа OperationalError қайталанбайды |
| `test_get_busy_retry_count` | Есептегіш getter-і жұмыс істейді |
| `test_void_return` | Декоратор None қайтаратын функциялармен жұмыс істейді |
| `test_passes_args_and_kwargs` | Аргументтер дұрыс беріледі |

### Unit of Work тесттері (`test_unit_of_work.py`)

| Тест | Нені тексереді |
|------|---------------|
| `test_repo_does_not_commit` | Repo commit-сіз flush → rollback деректерді жоғалтады |
| `test_repo_flush_visible_in_session` | Flush деректерді сессия шегінде көрінетін етеді |
| `test_commit_persists_data` | Commit сессия жабылғаннан кейін деректерді сақтайды |
| `test_multi_op_atomicity` | Бірнеше операция атомарлы түрде коммиттеледі/кері қайтарылады |
| `test_repo_delete_does_not_commit` | Rollback repo арқылы жоюды болдырмайды |
| `test_get_async_session_commits_on_success` | `get_async_session()` сәтті болғанда авто-коммиттейді |
| `test_get_async_session_rollbacks_on_exception` | `get_async_session()` қате кезінде авто-кері қайтарады |
| `test_get_session_context_commits` | `get_session_context()` сәтті болғанда авто-коммиттейді |
| `test_get_session_context_rollbacks` | `get_session_context()` қате кезінде авто-кері қайтарады |
| `test_base_repo_update_flush_with_autoflush_false` | `update()` `autoflush=False` кезінде flush жасайды |

### PRAGMA тесттері (`test_sqlite_pragmas.py`)

| Тест | Нені тексереді |
|------|---------------|
| `test_main_engine_pragmas` | Init-тен кейінгі барлық 4 PRAGMA мәні |
| `test_pragmas_persist_across_sessions` | PRAGMA сессиялар арасында сақталады (StaticPool) |
| `test_foreign_keys_enforced` | Жарамсыз FK бар INSERT IntegrityError шақырады |
| `test_wal_checkpoint_on_close` | WAL checkpoint WAL файлын тазалайды |
| `test_event_listener_fires_once_with_static_pool` | Listener дәл 1 рет шақырылады |
| `test_telegram_sales_db_pragmas` | Telegram sales DB-дегі PRAGMA |
| `test_whatsapp_sales_db_pragmas` | WhatsApp sales DB-дегі PRAGMA |
| `test_sales_db_fk_enforced` | Sales DB-дегі FK enforcement |

### Бэкап тесттері (`test_backup_safety.py`)

| Тест | Нені тексереді |
|------|---------------|
| `test_checkpoint_wal_clears_wal_file` | WAL checkpoint WAL файлын нөлдейді |
| `test_checkpoint_wal_nonexistent_db` | Жоқ дерекқордағы checkpoint құламайды |
| `test_backup_includes_sales_dbs` | ZIP main DB + барлық sales DBs қамтиды |
| `test_backup_includes_wal_sidecars` | ZIP бос емес WAL/SHM сайдкарларын қамтиды |
| `test_backup_skips_empty_sidecars` | Бос сайдкарлар қосылмайды |
| `test_manifest_version_1_1` | Manifest version = 1.1 |
| `test_restore_cleans_stale_wal` | Restore ескірген WAL/SHM жояды |
| `test_restore_handles_sales_dbs` | Restore sales DBs-ті ашады |
| `test_restore_creates_bak_files` | Restore .bak көшірмелерін жасайды |
| `test_get_system_info_includes_sales_dbs` | system_info sales DBs-ті қамтиды |

### Sales DB тесттері (`test_sales_db_close.py`)

| Тест | Нені тексереді |
|------|---------------|
| `test_telegram_sales_close_checkpoints` | close() WAL checkpoint жасайды |
| `test_whatsapp_sales_close_checkpoints` | close() WAL checkpoint жасайды |
| `test_telegram_sales_default_path` | Default = `data/sales.db` |
| `test_whatsapp_sales_default_path` | Default = `data/wa_sales.db` |
| `test_telegram_legacy_migration` | `sales.db` `data/sales.db`-ге көшіріледі |
| `test_telegram_close_idempotent` | Қос close() құламайды |

---

← [[Backup]] | [[Wiki-RAG]] →
