<!--
source: e0bc44b8ac60
name: Database
description: How Sekretar24 stores data in SQLite: three database files, WAL mode and PRAGMA settings, SQLITE_BUSY retries, Unit of Work, models and migrations.
-->
# Database

The system uses SQLite as its main DBMS via async SQLAlchemy + aiosqlite. There are three independent DB files:

| Database | Path | Purpose |
|-------------|------|------------|
| **Main** | `data/secretary.db` | Users, sessions, chats, bots, widgets, CRM, kanban, etc. |
| **Telegram Sales** | `data/sales.db` (single) / `data/sales_{bot_id}.db` (multi) | Telegram bot sales funnel (users, events, discovery, payments) |
| **WhatsApp Sales** | `data/wa_sales.db` (single) / `data/wa_sales_{instance_id}.db` (multi) | WhatsApp bot sales funnel (users, events, discovery) |

> **Legacy path migration:** Before v1.1, the Telegram sales DB was created in the project root by default (`sales.db`). Now all DBs are stored in `data/`. When the bot starts, the old file is automatically migrated to `data/sales.db` together with its WAL/SHM sidecars.

## PRAGMA initialization

When connecting to each database, optimal PRAGMAs are set automatically:

| PRAGMA | Value | Purpose |
|--------|----------|------------|
| `journal_mode` | `WAL` | Concurrent reads during writes (instead of a full lock) |
| `foreign_keys` | `ON` | Enables foreign key checks and `ON DELETE CASCADE` |
| `busy_timeout` | `5000` | Wait 5 seconds on a lock (instead of failing immediately) |
| `synchronous` | `NORMAL` | Optimal balance of speed and durability for WAL mode |

### Main DB (SQLAlchemy)

PRAGMAs are set by an event listener on `engine.sync_engine`:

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

With `StaticPool` (a single persistent connection), the listener fires exactly once.

### Sales DBs (aiosqlite)

PRAGMAs are set directly in `SalesDatabase.init()`:

```python
# telegram_bot/sales/database.py, whatsapp_bot/sales/database.py
await self._db.execute("PRAGMA journal_mode=WAL")
await self._db.execute("PRAGMA foreign_keys=ON")
await self._db.execute("PRAGMA busy_timeout=5000")
await self._db.execute("PRAGMA synchronous=NORMAL")
```

## WAL mode

**Write-Ahead Logging (WAL)** is a journaling mode that keeps readers from being blocked during writes. Specifics:

- With WAL, extra files appear: `secretary.db-wal` and `secretary.db-shm`
- On a clean shutdown, all three DBs run `PRAGMA wal_checkpoint(TRUNCATE)`:
  - Main: `close_db()` in `db/database.py`
  - Sales (Telegram/WhatsApp): `SalesDatabase.close()` in the respective `sales/database.py`
- **Backups are safe**: `BackupService` automatically runs a WAL checkpoint before copying each `.db` file and includes the `-wal`/`-shm` sidecars as a safety net (see [[Backup]])

## SQLITE_BUSY retry

SQLite WAL mode with `busy_timeout=5000` handles most concurrent writes automatically. If the 5-second wait runs out (high load), `OperationalError("database is locked")` is handled by the `@retry_on_busy()` decorator:

| Parameter | Value |
|----------|----------|
| Module | `db/retry.py` |
| Max attempts | 3 (+ the first one) |
| Delay | Exponential: 0.1s → 0.2s → 0.4s |
| Logging | WARNING on every retry, ERROR when exhausted |
| Metric | `busy_retry_count` in `/health` |

The decorator is applied to the write methods of domain services (`modules/*/service.py`), including:

- `ChatService` — 11 methods (create/update/delete session, bulk delete, add/edit/delete message, branch, switch, rename branch)
- `TelegramSessionService.set_session`
- `AuditService.log`
- `PaymentService.log_payment`
- `UserSessionService` — 4 methods (create, revoke by jti, revoke by user-agent, cleanup)
- as well as the services for the outbound message queue, quotes, the workroom, client cards and procurement

Each service method is a full transaction (`async with AsyncSessionLocal(): ... commit()`), so a retry automatically gets a fresh session.

## Health Check

The `GET /health` endpoint returns extended DB information. The query is wrapped in `asyncio.wait_for(timeout=5s)` — with a locked DB it returns `{"status": "timeout"}` instead of hanging.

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

| Field | Description |
|------|----------|
| `integrity` | `PRAGMA integrity_check(1)` — a quick check (only the first error) |
| `wal_size_bytes` | WAL file size (0 = data has been moved into the main file) |
| `pragma` | Current PRAGMAs (if they differ from the expected ones — an initialization problem) |
| `busy_retry_count` | Cumulative number of SQLITE_BUSY retries since startup |

## Maintenance

### Periodic VACUUM

SQLite does not return disk space after deletions. `VACUUM` rebuilds the DB file, freeing unused space.

- **Schedule**: `TaskRegistry` task `periodic-vacuum` (`modules/core/maintenance.py`) — first run after 24 hours, then every 7 days
- **Implementation**: `db/database.py:run_vacuum()` via `AUTOCOMMIT` isolation (VACUUM cannot run inside a transaction)
- **Log**: `"Database VACUUM completed in X.Xms"`

### Graceful Shutdown

`close_db()` runs `PRAGMA wal_checkpoint(TRUNCATE)` before `engine.dispose()` — all data from the WAL is moved into the main file, and the WAL is reset.

## Unit of Work (transactions)

The main DB uses the **Unit of Work** pattern: repositories **only** call `flush()` (send SQL to the DB without committing), and the **commit** is done by the calling code — a domain service (`modules/*/service.py`) or a router.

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

### Why?

- **Atomicity**: several operations are committed as one transaction — all or nothing
- **Consistency**: data does not end up partially in the DB if an error occurs between operations
- **Control**: the calling code decides when to persist changes

### Rules

| Layer | `flush()` | `commit()` | `rollback()` |
|------|-----------|------------|---------------|
| **Repositories** (`db/repositories/`) | Yes | No | No |
| **BaseRepository** (`create`, `update`, `delete`) | Yes (automatically) | No | No |
| **Domain services** (`modules/*/service.py`) | No | Yes (after all operations) | No (handled by the session context) |
| **Routers** (`modules/*/router*.py`) | No | Yes (write blocks with `AsyncSessionLocal`) | No |
| **`get_async_session()`** (FastAPI DI) | No | Yes (automatically on success) | Yes (on exception) |
| **`get_session_context()`** | No | Yes (automatically on success) | Yes (on exception) |

### Example

```python
# db/repositories/user.py — flush only
async def create(self, entity):
    self.session.add(entity)
    await self.session.flush()  # SQL INSERT, but not committed
    return entity

# modules/core/service.py — commit in the domain service
async def create_user(self, ...):
    async with AsyncSessionLocal() as session:
        repo = UserRepository(session)
        user = await repo.create(User(...))
        await session.commit()  # ← commit the transaction
        return user.to_dict()
```

### Anti-patterns

```python
# ❌ DON'T: commit in a repository
async def create(self, entity):
    self.session.add(entity)
    await self.session.commit()  # breaks Unit of Work

# ❌ DON'T: forget to commit in a router
async with AsyncSessionLocal() as session:
    repo = SomeRepo(session)
    await repo.create(entity)
    # no commit → the data is lost!
```

## Models

70 SQLAlchemy models are split across 23 domain files `modules/{domain}/models.py`. `Base` is defined in `db/database.py`. `db/models.py` is a re-export facade for backward compatibility.

| Domain | File | Models |
|-------|------|--------|
| core | `modules/core/models.py` | User, UserIdentity, UserSession, Role, RolePermission, Workspace, WorkspaceMember, WorkspaceInvite, SystemConfig |
| chat | `modules/chat/models.py` | ChatSession, ChatSessionPrompt, ChatMessage, ChatSessionShare, ResourceShare |
| telegram | `modules/channels/telegram/models.py` | BotInstance, TelegramSession + 13 Bot* models |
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

### Adding a new model

1. Create/edit `modules/{domain}/models.py` — `from db.database import Base`
2. Add a re-export to `db/models.py` (import + `__all__`)
3. Create an Alembic migration: `alembic revision --autogenerate -m "description"`

> More details: [PR #499](https://github.com/ShaerWare/AI_Secretary_System/pull/499), issue [#491](https://github.com/ShaerWare/AI_Secretary_System/issues/491)

## Migrations

Three migration systems:

| System | When to use |
|---------|-------------------|
| **Alembic** (preferred) | Schema changes: `ALTER TABLE`, new tables, indexes |
| **`scripts/migrate_*.py`** | Data migrations: backfills, data moves, value renames |
| **`Base.metadata.create_all`** | Automatically on startup — creates missing tables (does not alter existing ones) |

> **Important:** New data migration scripts **must** use the `scripts/_migration_template.py` template — it provides `BEGIN IMMEDIATE` / `ROLLBACK` on error (no partial migrations). Run migrations only while the application is stopped.

```bash
# Alembic (schema changes)
alembic upgrade head
alembic revision --autogenerate -m "description"
alembic history

# Data migrations (from the template)
cp scripts/_migration_template.py scripts/migrate_<name>.py
# Edit migrate(), then:
python scripts/migrate_<name>.py   # transaction, rollback on error
```

## Diagnostics

### Checking PRAGMAs

```bash
# Inside Docker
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

Expected output:
```
journal_mode = wal
foreign_keys = 1
busy_timeout = 5000
synchronous = 1
```

### Integrity check

```bash
sqlite3 data/secretary.db "PRAGMA integrity_check;"
# Response: ok
```

### FK check

```bash
sqlite3 data/secretary.db "PRAGMA foreign_key_check;"
# Empty output = no FK violations
```

## Tests

About 580 tests in `tests/unit/`:

```bash
pytest tests/unit/ -v -o asyncio_mode=auto
```

### SQLITE_BUSY retry tests (`test_retry_on_busy.py`)

| Test | What it checks |
|------|---------------|
| `test_succeeds_on_first_try` | No retry when there is no error |
| `test_retries_on_locked` | Fail 2× → success, counter +2 |
| `test_exhausted_reraises` | All retries exhausted → the original exception |
| `test_non_busy_error_not_retried` | Other OperationalErrors are not retried |
| `test_get_busy_retry_count` | The counter getter works |
| `test_void_return` | The decorator works with None-returning functions |
| `test_passes_args_and_kwargs` | Arguments are passed through correctly |

### Unit of Work tests (`test_unit_of_work.py`)

| Test | What it checks |
|------|---------------|
| `test_repo_does_not_commit` | Repo flush without commit → rollback loses the data |
| `test_repo_flush_visible_in_session` | Flush makes data visible within the session |
| `test_commit_persists_data` | Commit keeps the data after the session closes |
| `test_multi_op_atomicity` | Several operations are committed/rolled back atomically |
| `test_repo_delete_does_not_commit` | Rollback undoes a delete via the repo |
| `test_get_async_session_commits_on_success` | `get_async_session()` auto-commits on success |
| `test_get_async_session_rollbacks_on_exception` | `get_async_session()` auto-rolls back on error |
| `test_get_session_context_commits` | `get_session_context()` auto-commits on success |
| `test_get_session_context_rollbacks` | `get_session_context()` auto-rolls back on error |
| `test_base_repo_update_flush_with_autoflush_false` | `update()` flushes with `autoflush=False` |

### PRAGMA tests (`test_sqlite_pragmas.py`)

| Test | What it checks |
|------|---------------|
| `test_main_engine_pragmas` | All 4 PRAGMA values after init |
| `test_pragmas_persist_across_sessions` | PRAGMAs persist across sessions (StaticPool) |
| `test_foreign_keys_enforced` | INSERT with an invalid FK raises IntegrityError |
| `test_wal_checkpoint_on_close` | WAL checkpoint clears the WAL file |
| `test_event_listener_fires_once_with_static_pool` | The listener is called exactly once |
| `test_telegram_sales_db_pragmas` | PRAGMAs in the Telegram sales DB |
| `test_whatsapp_sales_db_pragmas` | PRAGMAs in the WhatsApp sales DB |
| `test_sales_db_fk_enforced` | FK enforcement in the sales DB |

### Backup tests (`test_backup_safety.py`)

| Test | What it checks |
|------|---------------|
| `test_checkpoint_wal_clears_wal_file` | WAL checkpoint resets the WAL file |
| `test_checkpoint_wal_nonexistent_db` | Checkpoint on a nonexistent DB does not fail |
| `test_backup_includes_sales_dbs` | The ZIP contains the main DB + all sales DBs |
| `test_backup_includes_wal_sidecars` | The ZIP contains non-empty WAL/SHM sidecars |
| `test_backup_skips_empty_sidecars` | Empty sidecars are not included |
| `test_manifest_version_1_1` | Manifest version = 1.1 |
| `test_restore_cleans_stale_wal` | Restore removes stale WAL/SHM |
| `test_restore_handles_sales_dbs` | Restore unpacks the sales DBs |
| `test_restore_creates_bak_files` | Restore creates .bak copies |
| `test_get_system_info_includes_sales_dbs` | system_info includes the sales DBs |

### Sales DB tests (`test_sales_db_close.py`)

| Test | What it checks |
|------|---------------|
| `test_telegram_sales_close_checkpoints` | close() runs a WAL checkpoint |
| `test_whatsapp_sales_close_checkpoints` | close() runs a WAL checkpoint |
| `test_telegram_sales_default_path` | Default = `data/sales.db` |
| `test_whatsapp_sales_default_path` | Default = `data/wa_sales.db` |
| `test_telegram_legacy_migration` | `sales.db` migrates to `data/sales.db` |
| `test_telegram_close_idempotent` | A double close() does not fail |

---

← [[Backup]] | [[Wiki-RAG]] →
