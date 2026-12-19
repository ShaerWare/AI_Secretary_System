<!--
source: 10826578c7c9
name: Roles and Access Rights
description: Role-based access control in Sekretar24: workspaces, system and custom roles, a matrix of 16 modules × 3 access levels, API and database structure.
-->
# RBAC (Roles and Access Rights)

A dynamic role system with a permission matrix: 16 modules × 3 access levels.

**Access:** admin (managing roles) / everyone (viewing their own permissions)

## Architecture

### Access Layers

| Layer | Where it lives | What it controls |
|------|-----------|-----------------|
| **Workspaces** | `workspaces` + `workspace_members` tables | Binding a user to a workspace + their role in it |
| **RBAC roles** | `roles` + `role_permissions` tables | Module level (16 modules × 3 levels) |
| **JWT** | `workspace_id` in the token payload | Determines the workspace for the current session |

Since PR #366, permissions are resolved via `workspace_members`: the JWT contains `workspace_id`, `MemberRoleCache` caches `(user_id, workspace_id) → role_name`, and `PermissionsCache` caches `role_name → permissions`. The `get_role_for_legacy()` function has been **removed**.

Legacy roles (`users.role`) are kept for backward compatibility. On first startup, `seed_default_workspace()` creates workspace id=1 and maps all existing users:

| Legacy role | RBAC role in the workspace |
|-------------|-----------|
| `admin` | admin |
| `user` | operator |
| `web` | operator |
| `guest` | viewer |
| `member` | member |

### Access Levels

| Level | Numeric value | Description |
|---------|-------------------|----------|
| `view` | 1 | View only |
| `edit` | 2 | View + edit |
| `manage` | 3 | Full management (including deletion and configuration) |

Levels are hierarchical: `manage` includes `edit` and `view`. The `level_gte(user_level, required_level)` function in `auth_manager.py` compares levels.

### 16 Modules

| Module | Description |
|--------|----------|
| `dashboard` | Dashboard |
| `chat` | AI chat |
| `llm` | LLM settings |
| `speech` | TTS/STT (full mode only) |
| `faq` | FAQ system |
| `wiki` | Wiki RAG, knowledge base |
| `channels` | Telegram, WhatsApp, widgets |
| `sales` | Sales funnel |
| `kanban` | Kanban board |
| `gsm` | GSM telephony (full mode only) |
| `system` | System settings, logs, finetune |
| `audit` | Audit log |
| `usage` | Usage statistics |
| `settings` | User settings |
| `users` | User management |
| `claude_code` | Claude Code terminal |

In cloud mode (`DEPLOYMENT_MODE=cloud`) the `speech` and `gsm` modules are automatically excluded from permissions (filtered in `get_user_permissions()`, PR #428). The `system` module **remains** available — it covers logs and finetune, which work in cloud mode.

## System Roles

On first startup the system creates 4 system roles (idempotently) and the `member` role for self-registration:

### Owner

All 16 modules → `manage`. Full control over the system.

### Admin (Administrator)

All 16 modules → `manage`. Identical to owner in permissions, differs in purpose (owner — the proprietor, admin — the technical specialist).

### Operator

| Modules | Level |
|--------|---------|
| chat, llm, speech, faq, wiki, channels, sales, kanban | `edit` |
| audit, usage, dashboard | `view` |

For day-to-day work with content and channels. Has no access to system settings, user management or Claude Code.

### Viewer

| Modules | Level |
|--------|---------|
| dashboard, chat, llm, faq, wiki, kanban, audit | `view` |

Read-only access to key modules. For demo access and monitoring.

### Member (Self-registration)

| Modules | Level |
|--------|---------|
| chat | `edit` |

The role of accounts registered from the login page (see [[Registration]]): only their own chats. It is created at startup if missing; its permissions are reset to `{"chat": "edit"}` on every startup, so they cannot be extended through the roles API.

## Custom Roles

Administrators can create their own roles with any set of permissions via the API. Custom roles (unlike system roles) can be deleted.

## API

### Current User's Permissions

```bash
GET /admin/auth/permissions
Authorization: Bearer <token>
```

**Response:**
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

In cloud mode the `speech` and `gsm` modules are not included in the response.

### Managing Roles (admin only)

| Method | Endpoint | Description |
|-------|----------|----------|
| GET | `/admin/roles` | List all roles with permissions |
| POST | `/admin/roles` | Create a custom role |
| GET | `/admin/roles/{id}` | Get a role by ID |
| PUT | `/admin/roles/{id}` | Update a role (system roles: permissions can be changed, but they cannot be deleted) |
| DELETE | `/admin/roles/{id}` | Delete a role (custom roles only, 400 for system roles) |

### Creating a Role

```bash
POST /admin/roles
Authorization: Bearer <token>
Content-Type: application/json

{
  "name": "support",
  "display_name": "Support",
  "description": "Role for technical support staff",
  "permissions": {
    "chat": "edit",
    "faq": "edit",
    "wiki": "view",
    "channels": "view",
    "audit": "view"
  }
}
```

**Response (201):**
```json
{
  "id": 5,
  "name": "support",
  "display_name": "Support",
  "description": "Role for technical support staff",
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

### Updating Role Permissions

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

When `permissions` are updated, the old records are fully replaced by the new ones.

## Database Structure

### The `workspaces` Table

| Column | Type | Description |
|---------|-----|----------|
| `id` | INTEGER PK | Autoincrement (default workspace = 1) |
| `name` | VARCHAR(200) | Workspace name |
| `slug` | VARCHAR(100) UNIQUE | URL slug |
| `owner_id` | INTEGER FK → users.id | Owner (nullable) |
| `created_at` | DATETIME | Creation time |

### The `workspace_members` Table

| Column | Type | Description |
|---------|-----|----------|
| `id` | INTEGER PK | Autoincrement |
| `workspace_id` | INTEGER FK → workspaces.id | Reference to the workspace (CASCADE DELETE) |
| `user_id` | INTEGER FK → users.id | Reference to the user (CASCADE DELETE) |
| `role_name` | VARCHAR(50) FK → roles.name | RBAC role in the workspace |
| `joined_at` | DATETIME | Time added |

Unique constraint: `(workspace_id, user_id)`. Index: `(user_id, workspace_id)`.

### The `workspace_invites` Table

| Column | Type | Description |
|---------|-----|----------|
| `id` | INTEGER PK | Autoincrement |
| `workspace_id` | INTEGER FK → workspaces.id | Reference to the workspace (CASCADE DELETE) |
| `email` | VARCHAR(255) | Invitee's email (nullable) |
| `invite_code` | VARCHAR(64) UNIQUE | Invite code |
| `role_name` | VARCHAR(50) FK → roles.name | Role on joining (default: viewer) |
| `created_by` | INTEGER FK → users.id | Who created the invite |
| `expires_at` | DATETIME | Expiry (nullable) |
| `used_at` | DATETIME | When it was used |
| `used_by` | INTEGER FK → users.id | Who used it |

### The `roles` Table

| Column | Type | Description |
|---------|-----|----------|
| `id` | INTEGER PK | Autoincrement |
| `name` | VARCHAR(50) UNIQUE | Unique role name |
| `display_name` | VARCHAR(200) | Display name |
| `description` | TEXT | Description |
| `is_system` | BOOLEAN | System role (cannot be deleted) |
| `created_at` | DATETIME | Creation time |

### The `role_permissions` Table

| Column | Type | Description |
|---------|-----|----------|
| `id` | INTEGER PK | Autoincrement |
| `role_id` | INTEGER FK → roles.id | Reference to the role (CASCADE DELETE) |
| `module` | VARCHAR(50) | Module name |
| `level` | VARCHAR(10) | Level: view / edit / manage |

Unique index: `(role_id, module)` — one entry per module per role.

### workspace_id on Resource Tables

13 resource tables have a `workspace_id INTEGER NOT NULL DEFAULT 1` column with an FK to `workspaces.id` (migration `0010`, PR #368):

| Table | Composite index |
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

All existing records were filled with `workspace_id = 1` (the default workspace). Filtering by `workspace_id` in WHERE clauses is stage 6c (#365).

**6c progress:**
- [x] **6c-0**: Infrastructure — `BaseRepository._apply_workspace_filter()`, `workspace_context()` (#376, PR #383)
- [x] **6c-1**: **Chat** — the first module with workspace filtering, the reference for the rest (#377, PR #385)
- [x] **6c-2**: **Channels** — Telegram, WhatsApp, Widget (#378, PR #387)
- [x] **6c-3**: **AI/LLM** — Cloud LLM Providers + TTS Presets (#379, PR #389)
- [x] **6c-4**: **Knowledge/FAQ** — Knowledge Documents, Collections, FAQ Entries (#380, PR #391)
- [x] **6c-5**: **System/Kanban/amoCRM** — Kanban Tasks & Projects, Claude Code Sessions, amoCRM Config (#381, PR #393). Audit excluded (no workspace_id)
- [x] **6c-6**: Finalization — audit, gate-check on mutations, documentation (#382, PR #395)

Bot-scoped tables (`telegram_sessions`, `bot_agent_prompts`, `bot_quiz_questions` and others) do **not** have `workspace_id` — they are filtered through `bot_instances.workspace_id`.

### Stage 8: Invite System + Workspace UI (#330)

**8-1: Managing workspace members** (PR #406, Issue #398) — ✅ Done

Backend — a new router `app/routers/workspace.py` (prefix `/admin/workspace`):

| Method | Path | Access | Description |
|-------|------|--------|----------|
| GET | `/admin/workspace` | users:view | Information about the current workspace |
| GET | `/admin/workspace/members` | users:view | List of members with user data |
| PUT | `/admin/workspace/members/{user_id}/role` | users:manage | Change a member's role |
| DELETE | `/admin/workspace/members/{user_id}` | users:manage | Remove a member |

Business rules:
- You cannot change your own role or the owner's role
- You cannot remove yourself or the owner
- `role_name` is validated via `async_role_manager.get_by_name()`
- `MemberRoleCache` is invalidated after a role change
- `revoke_all_user_sessions()` after a member is removed
- Audit log on all mutations

Frontend — `UsersView.vue` (`/admin/#/users`):
- Workspace card (name, number of members, creation date)
- Members table: name, login, role (dropdown for manage), last login, status (active/inactive)
- Crown badge on the owner; dropdown and remove disabled for self and owner
- Demo mock: `admin/src/api/demo/workspace.ts`
- i18n: ru/en/kk (`users` section)

**8-2: Invite system** (PR #408, Issue #399) — ✅ Done

Migration: `0012` — `max_uses` (nullable) and `used_count` on `workspace_invites`.

The `WorkspaceInvite` model:
- `to_dict()` — serialization with `is_valid`
- `@property is_valid` — checks expiry + max_uses

Backend — 5 new endpoints in `app/routers/workspace.py`:

| Method | Path | Access | Description |
|-------|------|--------|----------|
| POST | `/admin/workspace/invites` | users:manage | Create an invite (role_name, email?, max_uses?, expires_hours?) |
| GET | `/admin/workspace/invites` | users:manage | List workspace invites |
| DELETE | `/admin/workspace/invites/{id}` | users:manage | Delete an invite |
| GET | `/admin/workspace/invites/{code}/info` | **Public** | Information for the accept page |
| POST | `/admin/workspace/invites/accept` | **Public + rate limit** | Sign up via invite (auto-login) |

Business rules:
- You cannot create an invite for the "owner" role
- Accept: username validation (regex `^[a-zA-Z0-9_.\-]+$`), password at least 6 characters
- Rate limit on accept (RATE_LIMIT_AUTH)
- Accept returns a JWT — auto-login, redirect to `/chat`
- Invite code: `secrets.token_urlsafe(32)` (256 bits)

Frontend:
- `InviteDialog.vue` — modal for creating an invite (role, email, max_uses, expires), URL copying
- `InviteView.vue` — public page `/invite/:code` (sign-up)
- "Invites" section in `UsersView.vue` — invites table, creating, deleting, copying the link
- Demo mock: invite CRUD, info, accept
- i18n: ru/en/kk (`invites` + `invite` sections)

**Stage 8 is complete. The entire RBAC system (#322) is fully implemented.**

### Audit Security Fixes (PR #418, Issue #411)

Quick fixes based on the results of audit #315:

| # | Problem | Fix |
|---|----------|------|
| C2 | `api.upload()` did not send the JWT token | Added `headers: getAuthHeaders()` in `client.ts:upload()` |
| C2+ | `stt.ts:transcribe()` — the same problem | Added `getAuthHeaders()` to the fetch |
| C3 | TTS preset UPDATE without a workspace check | Added `workspace_context()` in `tts.py`, `workspace_id` in `preset.py:update_preset()` |
| L3 | `POST /change-password` without a rate limit | Added `@limiter.limit(RATE_LIMIT_AUTH)` |

### Audit Security Fixes — Medium (PR #420, Issue #412)

| # | Problem | Fix |
|---|----------|------|
| C1 | Consent grant endpoints under `/admin/` without auth, but called by widgets/bots | Moved to a public path: `/admin/legal/consents/grant*` → `/legal/consents/grant*`. `GET /admin/legal/consents/check/{user_id}` — added `require_permission("settings", "view")` |
| H3 | Legacy `admin/admin` fallback on DB error | `except Exception` in `authenticate_user()` now returns `None` and does not fall through to the fallback. Legacy login only when `user_count == 0` (empty DB, first startup) |
| H5 | SSE endpoints without JWT (backend) | The duplicate `GET /admin/monitor/gpu/stream` in `orchestrator.py` was removed (the auth version is in `monitor.py`). Added `require_permission("system", "view")` on `GET /admin/logs/stream/{logfile}` and `GET /admin/finetune/train/log` |
| H5 | SSE endpoints without JWT (frontend) | `createSSE()`, `useSSE`, `useRealtimeMetrics` rewritten from `EventSource` to `fetch + ReadableStream` — they send the `Authorization: Bearer` header. The polling fallback also uses JWT. Auto-reconnect after 3 s |

### Kanban owner_id — RBAC Ownership (PR #424, Issue #414)

Kanban tasks previously used `created_by` (a username string) to check ownership. This is unreliable: renaming a user breaks access, and string comparison does not use FK relations.

**Fix:** an `owner_id` column (INT FK → `users.id`) was added next to the existing `created_by`:

| Column | Type | Purpose |
|---------|-----|-----------|
| `owner_id` | INTEGER FK → users.id | RBAC: access control, visibility filtering |
| `created_by` | VARCHAR | Audit: who created it (display, log) |

**Logic changes:**
- Visibility filter: `KanbanTask.owner_id == user.id` (instead of `created_by == username`)
- Ownership check on edit: `existing["owner_id"] != user.id` (instead of string comparison)
- Privacy check when creating dependencies: `target["owner_id"] != user.id`
- Task creation: `owner_id=user.id` is passed together with `created_by=user.username`

**GitHub-synced tasks:** `owner_id=NULL` (no local user), `created_by` — the GitHub username. These tasks are visible to everyone (since `is_private=False`).

**Migration 0013:** Adds the column + FK + index, backfills `owner_id` from `created_by → users.username`.

### GDPR Cascade Delete (PR #426, Issue #415)

The `POST /admin/legal/gdpr/delete` endpoint previously deleted only `user_consents`. Now it performs a full cascade of deletion/anonymization of the user's data.

**Two deletion modes:**

| Mode | Parameters | Who is deleted |
|-------|-----------|--------------|
| Admin user | `user_id: int` | Administrators, operators (users.id) |
| External contact | `provider + provider_uid` | Telegram/WhatsApp/Widget contacts |

**Admin user — actions:**

| Action | Tables |
|----------|---------|
| DELETE | `user_sessions`, `chat_sessions` (messages cascade FK), `claude_code_sessions`, `user_consents` |
| SET NULL owner_id | `bot_instances`, `widget_instances`, `whatsapp_instances`, `cloud_llm_providers`, `tts_presets`, `knowledge_documents`, `kanban_tasks`, `workspace_invites` |
| ANONYMIZE | `audit_log` (user_id→"gdpr-deleted", user_ip→"0.0.0.0"), `usage_log` (source_id→"gdpr-deleted") |

**External contact — actions:**

| Action | Tables |
|----------|---------|
| DELETE | `bot_user_profiles`, `bot_subscribers`, `bot_discovery_responses`, `bot_followup_queue`, `bot_events`, `telegram_sessions`, `user_consents`, `chat_sessions`, `user_sessions`, `user_identities`, `users` (role=contact) |
| ANONYMIZE | `payment_log` (username→"gdpr-deleted"), `audit_log` (user_id→"gdpr-deleted", user_ip→"0.0.0.0") |

**Key decisions:**
- `audit_log` and `payment_log` are **anonymized**, not deleted — a requirement of accounting and audit records
- Resources (bots, widgets, providers) are **kept** with `owner_id=NULL` — the working configuration is not lost
- For contacts: `user_consents.user_id` can be in different formats (`"123"`, `"telegram:123"`); deletion tries all variants
- Self-deletion protection: you cannot delete the current user
- The event is logged to `audit_log` **before** the data is deleted

**Service:** `app/services/gdpr_service.py` — two functions, `delete_admin_user_data()` and `delete_contact_data()`, which return a `{table: count}` report.

### Deployment Mode — Formalized in the Access Model (PR #428, Issue #416)

`DEPLOYMENT_MODE` (full/cloud/local) restricts access to hardware modules orthogonally to RBAC roles. Three layers of protection:

| Layer | Mechanism | Where |
|------|----------|-----|
| 1. Routers | Hardware routers are not registered in cloud mode → FastAPI 404 | `orchestrator.py` |
| 2. Permissions | `speech`/`gsm` are excluded from `get_user_permissions()` → `require_permission()` returns 403 | `auth_manager.py` |
| 3. Frontend | `meta.localOnly` + `isCloudMode` guard hide the UI | `router.ts`, `auth.ts` |

**Before PR #428:** filtering happened only in the HTTP response of `GET /admin/auth/permissions` (a post-hoc `pop()`). `require_permission()` used the full permissions from the DB — if a hardware router had been registered by accident, auth would have let it through.

**After PR #428:** filtering moved into `get_user_permissions()` — a single source for all consumers (HTTP endpoint, `require_permission()`, `workspace_context()`).

**The `system` module is kept in cloud mode** — it covers `/admin/logs/stream/{logfile}` and `/admin/finetune/train/log`, which work without hardware.

**Bug fix:** `PermissionsCache.get()` returned a reference to the cached dict. `pop()` mutated the cache — after the first request in cloud mode, the modules disappeared from the cache permanently for all subsequent requests. Now a copy is returned.

### `owner_id = NULL` — Semantics (Issue #417, design decision)

The `owner_id` column (FK → users.id, nullable) is present in 8 models. The `NULL` value is overloaded — it simultaneously means "created by an admin", "system resource" and "legacy data". This is a deliberate design decision, not a bug.

**How `workspace_context()` works:**

| Permission level | `owner_id` | Visibility |
|-------------|-----------|-----------|
| manage (admin) | `None` on creation | Sees all workspace resources |
| edit (user) | `user.id` on creation | Sees own + shared (NULL) |

**Filtering in repositories:**
```python
query.where((Model.owner_id == owner_id) | (Model.owner_id.is_(None)))
```

A non-admin sees: their own resources + all resources with `owner_id=NULL` (shared).

**NULL semantics by context:**

| Situation | owner_id | Reason |
|----------|----------|---------|
| An admin created the resource | NULL | `workspace_context()` → None for manage level |
| Legacy data (before multi-user) | NULL | The column did not exist |
| Builtin TTS preset | NULL | System preset |
| GitHub-synced task | NULL | No local user |

**Exceptions to the pattern:**
- `ClaudeCodeSession` — `owner_id` NOT NULL, always set
- `KanbanTask` — always `owner_id=user.id` (including admins), visibility via the `is_admin` parameter in `get_visible_tasks()`

**Known limitation:** an admin cannot create a private resource (visible only to them) — everything a manage-level user creates is automatically shared in the workspace. With the current deployment (one workspace, 1-2 admins) this is not a problem.

**Why it was left as is:**
- Security is ensured by `workspace_id` (isolation between tenants)
- There are no leaks between users
- The alternatives (adding `is_shared` or a `visibility` enum) require migrating 7 tables and changing ~15 files — disproportionate to the benefit
- Revisit if a multi-admin scenario with private resources appears

### Audit Security Fixes — CSP (PR #422, Issue #413)

The JWT is stored in `localStorage` — accessible to any JS on the page. The CSP header blocks script injection via XSS, even if DOMPurify is bypassed.

**Content-Security-Policy** was added to `SecurityHeadersMiddleware` (`app/security_headers.py`):

```
default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline';
img-src 'self' data: https:; font-src 'self'; connect-src 'self';
frame-ancestors 'none'; object-src 'none'; base-uri 'self'
```

| Directive | Why |
|-----------|-------|
| `script-src 'self'` | Blocks script injection — the main JWT protection |
| `style-src 'unsafe-inline'` | Vue `:style` bindings, the widget and chart.js require inline styles |
| `frame-ancestors 'none'` | A stronger version of X-Frame-Options (CSP Level 2) |
| `object-src 'none'` | Blocks Flash/Java plugins |
| `connect-src 'self'` | WebSocket, SSE, fetch — same-origin only |

The inline Service Worker script was moved out of `admin/index.html` into `admin/public/sw-cleanup.js` for compatibility with `script-src 'self'`.

Configuration: the `CSP_ENABLED=false` env var disables it separately from the other security headers.

Existing XSS protection (unchanged): all 9 places with `v-html` go through `DOMPurify.sanitize(marked.parse(...))`. DOMPurify 3.3.1, marked 17.0.2.

### External Contacts — user_identities

Contacts from Telegram, WhatsApp and widgets automatically become users with linked `user_identities` (migration `0011`, PR #370).

**How it works:**
- On the first message from a channel, `find_or_create(provider, provider_uid)` is called → a user is created with `username=NULL, password_hash=NULL, role=contact` and a record in `user_identities`
- On subsequent messages, `last_seen` and `display_name`/`metadata` are updated
- Contact users **cannot** log in (`get_by_username` returns `None` for a NULL username)

**Integration points:**

| Channel | Where it is called | provider | provider_uid |
|-------|---------------|----------|-------------|
| Telegram | `TelegramSessionService.set_session()` in `modules/channels/telegram/service.py` | `telegram` | chat_id |
| WhatsApp | `handle_text_message()` in `whatsapp_bot/handlers/messages.py` | `whatsapp` | phone (E.164) |
| Widget | `widget_create_session()` in `modules/channels/widget/router_public.py` | `widget` | session_id |

**The `user_identities` table:**

| Column | Type | Description |
|---------|-----|----------|
| `id` | INTEGER PK | Autoincrement |
| `user_id` | INTEGER FK → users.id | Reference to the user (CASCADE DELETE) |
| `provider` | VARCHAR(20) | `telegram` / `whatsapp` / `widget` |
| `provider_uid` | VARCHAR(255) | User ID in the channel |
| `display_name` | VARCHAR(200) | Display name (nullable) |
| `metadata_json` | TEXT | JSON with extra data (nullable) |
| `created` | DATETIME | Creation time |
| `last_seen` | DATETIME | Last activity |

Unique constraint: `(provider, provider_uid)`. Indexes: `(user_id)`, `(provider, provider_uid)`.

**Changes to the `users` table** (migration `0011`):
- `username` — now nullable (contact-only users without a login)
- `password_hash` — now nullable
- `email` — new column (VARCHAR(255), nullable, unique)

**Code:**
- Model: `UserIdentity` in `db/models.py`, relation `User.identities` (one-to-many)
- Repository: `UserIdentityRepository` in `db/repositories/user_identity.py`
- Service: `UserIdentityService` in `modules/core/service.py` (singleton `async_user_identity_manager` in `db/integration.py`)
- `VALID_ROLES` in `user.py`: `("guest", "web", "user", "admin", "contact")`

## Endpoint Migration Status

Migrating routers from the legacy `get_current_user` / `require_admin` to `require_permission()` + `user_has_level()`.

| Router | Status | PR |
|--------|--------|-----|
| `chat.py` (21 endpoints) | Migrated | #351 |
| `kanban.py` (15 endpoints) | Migrated | #357 |
| `wiki_rag.py` (15 endpoints) | Migrated | #355 |
| `telegram.py` (23 endpoints) | Migrated | #353 |
| `whatsapp.py` (10 endpoints) | Migrated | #353 |
| `widget.py` (7 endpoints) | Migrated | #353 |
| `llm.py` (42 endpoints) | Migrated | #352 |
| `tts.py` (14 endpoints) | Migrated | #356 |
| `faq.py` (8 endpoints) | Migrated | #355 |
| `usage.py` (8 endpoints) | Migrated | #357 |
| `services.py` (6 endpoints) | Migrated | #356 |
| `bot_sales.py` (43 endpoints) | Migrated | #354 |
| `amocrm.py` (26 endpoints) | Migrated | #354 |
| `audit.py` (4 endpoints) | Migrated | #357 |
| `backup.py` (8 endpoints) | Migrated | #356 |
| `monitor.py` (9 endpoints) | Migrated | #356 |
| `stt.py` (4 endpoints) | Migrated | #356 |
| `gsm.py` (14 endpoints) | Migrated | #356 |
| `claude_code.py` (4 endpoints) | Migrated | #357 |
| `legal.py` (4 endpoints) | Migrated | #357 |
| `auth.py` (9 endpoints) | Utility (self-service + inline fixes) | #357, #358 |
| `roles.py` (5 endpoints) | Migrated | #358 |

### chat.py Permission Matrix

| Endpoint | Level | Note |
|----------|---------|------------|
| `GET /sessions` | `view` | + `user_has_level(manage)` to see all sessions |
| `POST /sessions` | `edit` | + `user_has_level(manage)` for owner_id |
| `POST /sessions/bulk-delete` | `manage` | |
| `GET /sessions/{id}` | `view` | + `user_has_level(manage)` for other users' sessions |
| `PUT /sessions/{id}` | `edit` | via `_check_write_access` |
| `DELETE /sessions/{id}` | `edit` | via `_check_session_owner_or_admin` |
| `POST /messages` | `edit` | via `_check_write_access` |
| `POST /stream` | `edit` | via `_check_write_access` |
| `PUT /messages/{id}` | `edit` | via `_check_write_access` |
| `DELETE /messages/{id}` | `edit` | via `_check_write_access` |
| `POST /regenerate` | `edit` | via `_check_write_access` |
| `POST /summarize` | `edit` | + `user_has_level(manage)` |
| `GET /branches` | `view` | via `_get_branch_visible_ids` |
| `POST /branches/switch` | `view` | via `_get_branch_visible_ids` |
| `POST /branches/new` | `edit` | via `_check_write_access` |
| `GET /shares` | `edit` | via `_check_session_owner_or_admin` |
| `POST /shares` | `edit` | via `_check_session_owner_or_admin` |
| `PUT /shares/{id}` | `edit` | via `_check_session_owner_or_admin` |
| `DELETE /shares/{id}` | `edit` | via `_check_session_owner_or_admin` |
| `POST /fork` | `edit` | + `user_has_level(manage)` |
| `GET /shareable-users` | `view` | |

### llm.py Permission Matrix

| Level | Count | Endpoints |
|---------|--------|-----------|
| `view` | 14 | GET prompt, model, history, backend, models, providers list/detail, personas, persona, params, prompt/{persona}, bridge/status, proxy/status, presets list/detail/current |
| `edit` | 20 | POST prompt, model, history DELETE, backend POST, providers CRUD + test + set-default, persona POST, params POST, prompt/{persona} POST + reset, presets CRUD + activate, bridge start/stop |
| `manage` | 8 | vLLM model GET/POST, proxy test/validate/test-multiple/reset/switch-next |

Cloud providers use `user_has_level(user, "llm", "manage")` for the owner_id bypass — manage sees all providers, others only their own.

### channels Permission Matrix (telegram.py + whatsapp.py + widget.py)

| Level | Count | Endpoints |
|---------|--------|-----------|
| `view` | 16 | GET config, status, sessions, instances list/detail/status/sessions/logs, yoomoney auth-url/status |
| `edit` | 24 | POST/PUT/DELETE config, instances CRUD, start/stop/restart, clear sessions, yoomoney disconnect |

5 internal endpoints in telegram.py without authorization (bot session registration, payment logging, payment queries, YooMoney OAuth callback) — not migrated, they remain public.

All three routers use `workspace_context(user, "channels")` for owner_id + workspace_id filtering — manage sees all workspace instances, others only their own. Action endpoints (start/stop/restart/logs/sessions) check the workspace via the gate-check `get_instance(id, workspace_id=user.workspace_id)`.

### sales Permission Matrix (bot_sales.py + amocrm.py)

| Level | Count | Endpoints |
|---------|--------|-----------|
| `view` | 32 | GET prompts, quiz, segments, followups, testimonials, hardware, abtests, subscribers, users, events, funnel, discovery, github-config (bot_sales); GET status, config, contacts, leads, events, chats, pipelines, sync-log, dataset-status (amocrm) |
| `edit` | 32 | POST/PUT/DELETE CRUD for all entities + broadcast + github-config (bot_sales); POST test, contacts, leads, notes, chat messages, sync, dataset-sync (amocrm) |
| `manage` | 5 | POST config, auth-url, disconnect, refresh-token; DELETE dataset (amocrm — OAuth/infrastructure) |

2 internal endpoints in amocrm.py without authorization (OAuth redirect callback, amoCRM webhook) — not migrated.

### faq Permission Matrix (faq.py)

| Level | Count | Endpoints |
|---------|--------|-----------|
| `view` | 2 | GET list, POST test |
| `edit` | 5 | POST create, PUT update, DELETE, POST reload, POST save |

### wiki Permission Matrix (wiki_rag.py)

| Level | Count | Endpoints |
|---------|--------|-----------|
| `view` | 6 | GET collections, collection/{id}, stats, documents, document/{id}; POST search |
| `edit` | 6 | POST/PUT/DELETE collections CRUD, POST upload, PUT/DELETE documents |
| `manage` | 3 | POST reload, POST reindex-embeddings, POST collections/{id}/reload |

1 inline check: `user_has_level(user, "wiki", "manage")` for owner_id when uploading a document.

### speech Permission Matrix (tts.py + stt.py)

| Level | Count | Endpoints |
|---------|--------|-----------|
| `view` | 10 | GET presets, cache, xtts/params, piper/params, presets/custom; POST test, POST stream (tts); GET status, models (stt) |
| `edit` | 8 | POST preset, DELETE cache, POST xtts/params, POST piper/params, POST/PUT/DELETE presets/custom (tts); POST transcribe, POST test (stt) |

1 inline check: `user_has_level(user, "speech", "manage")` for owner_id when creating a custom preset. The WebSocket `/ws/stream` has no authorization — not migrated.

### system Permission Matrix (services.py + monitor.py + backup.py)

| Level | Count | Endpoints |
|---------|--------|-----------|
| `view` | 12 | GET status (services); GET gpu, gpu/stream, health, metrics, errors, system, rate-limits, security (monitor); GET system-info, list, {filename}, {filename}/download (backup) |
| `edit` | 2 | POST metrics/reset (monitor); POST {filename}/validate (backup) |
| `manage` | 9 | POST {service}/start, {service}/stop, {service}/restart, start-all, stop-all (services); POST create, POST restore, DELETE {filename} (backup) |

### gsm Permission Matrix (gsm.py)

| Level | Count | Endpoints |
|---------|--------|-----------|
| `view` | 7 | GET status, config, calls, calls/active, calls/{id}, sms, ports |
| `edit` | 2 | POST initialize, PUT config |
| `manage` | 5 | POST calls/answer, calls/hangup, calls/dial, sms, at |

### kanban Permission Matrix (kanban.py)

| Level | Count | Endpoints |
|---------|--------|-----------|
| `view` | 2 | GET projects, GET tasks |
| `edit` | 9 | POST tasks, PATCH tasks/{id}, POST reorder, POST/DELETE dependencies, POST tasks/{id}/checklist, PATCH/DELETE checklist/{id} |
| `manage` | 4 | POST/PATCH/DELETE projects, DELETE tasks/{id} |

3 inline checks: `user_has_level(user, "kanban", "manage")` for seeing all tasks (including private ones), editing other users' tasks, and accessing private tasks when creating dependencies.

### audit Permission Matrix (audit.py)

| Level | Count | Endpoints |
|---------|--------|-----------|
| `view` | 3 | GET logs, GET stats, GET export |
| `manage` | 1 | POST cleanup |

A security issue was fixed: `POST /cleanup` was previously available to any authenticated user (`get_current_user`); it now requires `audit:manage`.

### usage Permission Matrix (usage.py)

| Level | Count | Endpoints |
|---------|--------|-----------|
| `view` | 3 | GET logs, GET stats, GET summary |
| `manage` | 5 | POST/PUT/DELETE limits, POST limits/bulk, POST cleanup |

2 internal endpoints without authorization: `POST /log` (logging from the backend) and `GET /check/{service_type}` (limit checks).

### claude_code Permission Matrix (claude_code.py)

| Level | Count | Endpoints |
|---------|--------|-----------|
| `manage` | 4 | GET status, POST start, POST stop, POST execute |

The WebSocket `/ws/claude-code` uses its own `_ws_auth` with a whitelist — unchanged.

### settings/legal Permission Matrix (legal.py)

| Level | Count | Endpoints |
|---------|--------|-----------|
| `view` | 1 | GET consents/check/{user_id} (PR #420) |
| `manage` | 4 | GET consents/{user_id}, POST revoke, GET stats, POST gdpr/delete |

7 public endpoints without authorization: GET/POST consent grant/grant-bulk/grant-required (widgets/bots), GET privacy-policy, GET terms, GET consent-types.

### auth.py — Infrastructure Router

13 endpoints (including self-registration). Since PR #366:
- `POST /login` — passes `workspace_id=1` to `create_session()`
- `GET /me` — returns `workspace_id` in the response
- `PUT /profile` — uses the `require_own_account_edit` Depends: any user except `guest` can change their own account
- `POST /change-password` — uses the `require_own_account_edit` Depends, passes `workspace_id` into the new token, rate limit `RATE_LIMIT_AUTH` (PR #418)
- `DELETE /sessions/{jti}` — inline `level_gte(user.permissions.get("users", ""), "manage")`
- The rest (`GET /sessions`, `GET /permissions`, `GET /status`, `GET /profile`) — `get_current_user` without an RBAC gate
- `GET /signup/config`, `POST /signup/challenge`, `POST /register`, `POST /recover` — public, rate-limited (self-registration and recovery with 12 words)

### roles Permission Matrix (roles.py)

| Level | Count | Endpoints |
|---------|--------|-----------|
| `manage` | 5 | GET list, POST create, GET detail, PUT update, DELETE |

All 5 endpoints use `users:manage`. Managing roles is an administrative function available to owner and admin.

## Frontend

The frontend uses the data from `GET /admin/auth/permissions` for all access checks. Hardcoded role checks (`isAdmin`/`isGuest`/`isWeb`) have been replaced with permission functions (#361).

### Auth Store (`stores/auth.ts`)

On login and initialization (restoring from localStorage), the frontend calls `fetchPermissions()` → `GET /admin/auth/permissions`. The result is stored in `permissions: Record<string, string>`.

**Permission functions:**

| Function | Logic | Example |
|---------|--------|--------|
| `hasModule(mod)` | `mod in permissions` | `hasModule('speech')` — whether there is access to TTS |
| `canView(mod)` | level ≥ 1 (view) | `canView('audit')` |
| `canEdit(mod)` | level ≥ 2 (edit) | `canEdit('kanban')` — can edit tasks |
| `canManage(mod)` | level ≥ 3 (manage) | `canManage('system')` — can manage services |

`isAdmin` is kept as `computed(() => canManage('users'))` — for the role badge in App.vue.

### Router (`router.ts`)

Route meta uses `module` and `minLevel` instead of `minRole`/`excludeRoles`:

```typescript
{ path: '/services', meta: { module: 'system', minLevel: 'manage', localOnly: true } }
{ path: '/llm', meta: { module: 'llm' } }  // minLevel defaults to 'view'
{ path: '/settings', meta: {} }              // no module gate (self-service)
```

The navigation guard checks:
1. Chat-only mode (`isChatOnlyUser`: no `users: manage` permission, i.e. not an administrator) → redirect to `/chat` from any page
2. `localOnly` + `isCloudMode` → redirect to `/chat`
3. `lite` build variant — only allowlisted paths are permitted
4. `module` → `permissions[module]` ≥ `minLevel` (default `view`)

### Navigation (`AccordionNav.vue`)

Nav items use `module`/`minLevel`/`localOnly` — they are filtered via `isVisible()`:

```typescript
function isVisible(item: { module?: string; minLevel?: string; localOnly?: boolean }): boolean {
  if (item.localOnly && authStore.isCloudMode) return false
  if (!item.module) return true
  return (LVL[authStore.permissions[item.module]] ?? 0) >= (LVL[item.minLevel || 'view'] ?? 1)
}
```

### Views — Inline Checks

| Context | Permission function | Files |
|----------|-------------------|-------|
| Managing services | `canManage('system')` | ServicesView |
| Switching the LLM backend, vLLM models | `canManage('llm')` | LlmView |
| Deleting other users' sessions | `canManage('chat')` | ChatView |
| Clearing the CRM dataset | `canManage('sales')` | CrmView |
| Managing projects | `canManage('kanban')` | KanbanView, KanbanCardDetail |
| Creating tasks, sync | `canEdit('kanban')` | KanbanView |
| Drag-n-drop, Gantt | `!canEdit('kanban')` (disabled) | KanbanView |
| XTTS voices, parameters | `canEdit('speech')` | TtsView |
| TTS tab in Fine-tune | `hasModule('speech')` | FinetuneView |
| Profile, password change | `canEdit('settings')` | SettingsView |

### Demo Mode

`demo/auth.ts` provides a mock `GET /admin/auth/permissions`:

| Demo role | Mapping |
|-----------|---------|
| `admin` | All 16 modules → `manage` |
| `user`/`web` | 8 modules `edit` + 3 `view` (without users, roles, billing, gsm, claude_code) |
| `guest` | 7 modules `view` (dashboard, chat, faq, audit, usage, kanban, sales) |

## Technical Details

### Backend

- **Models**: `Role`, `RolePermission`, `Workspace`, `WorkspaceMember`, `WorkspaceInvite` in `db/models.py`
- **Repositories**: `RoleRepository` in `db/repositories/role.py`, `WorkspaceRepository` in `db/repositories/workspace.py`
- **Services**: `RoleService`, `WorkspaceService` in `modules/core/service.py` (backward-compatible aliases `AsyncRoleManager`, `AsyncWorkspaceManager` in `db/integration.py`)
- **Auth helpers**: `level_gte()`, `get_user_permissions()`, `require_permission()`, `user_has_level()`, `invalidate_permissions_cache()` in `auth_manager.py`
- **Caches**: `PermissionsCache` (role_name → permissions), `MemberRoleCache` ((user_id, workspace_id) → role_name) in `auth_manager.py`
- **JWT**: `TokenPayload.workspace_id` (default 1), `User.workspace_id` — passed to `create_access_token()` and `create_session()`
- **Router**: `app/routers/roles.py` (5 CRUD endpoints, all `require_permission("users", "manage")`)
- **Seeding**: `seed_system_roles()` + `seed_default_workspace()` in `modules/core/startup.py` (idempotent, on startup)
- **Migrations**: `20260222_0003_create_roles_permissions.py` (roles), `20260223_0005_add_workspaces.py` (workspaces, workspace_members, workspace_invites, user_sessions.workspace_id), `20260223_0006_add_workspace_id_to_resources.py` (workspace_id on 13 resource tables), `20260223_0007_add_user_identities.py` (user_identities, users.username/password_hash nullable, users.email)

### Permission Checks

**Option 1 — dependency (recommended).** `require_permission(module, min_level)` — a FastAPI dependency factory. It checks the level, fills in `user.permissions`, and returns 403 if permissions are insufficient:

```python
from auth_manager import require_permission, user_has_level, User

@router.get("/items")
async def list_items(user: User = Depends(require_permission("chat", "view"))):
    # user.permissions is already filled in
    ...

@router.delete("/items/{id}")
async def delete_item(id: int, user: User = Depends(require_permission("chat", "manage"))):
    ...
```

**Option 2 — inline check.** `user_has_level(user, module, min_level)` — a synchronous helper for additional checks inside an endpoint. It requires `user.permissions` to be filled in already (via `require_permission`):

```python
@router.put("/items/{id}")
async def update_item(id: int, user: User = Depends(require_permission("chat", "edit"))):
    if user_has_level(user, "chat", "manage"):
        # the manage level can update other users' records
        ...
```

**Option 3 — manual query.** `get_user_permissions(user)` — an async function that uses `MemberRoleCache` + `PermissionsCache`. It is used in self-service routers (auth.py), where the dependency is `get_current_user` but an inline RBAC check is needed:

```python
from auth_manager import get_current_user, get_user_permissions, level_gte

@router.delete("/sessions/{jti}")
async def delete_session(jti: str, user: User = Depends(get_current_user)):
    user.permissions = await get_user_permissions(user)
    if not level_gte(user.permissions.get("users", ""), "manage"):
        # non-manage users can only revoke their own sessions
        ...
```

### Permission Resolution (flow)

```
JWT (workspace_id) → MemberRoleCache.get(user_id, workspace_id)
  → cache miss → async_workspace_manager.get_member_role_name(user_id, workspace_id)
    → SELECT role_name FROM workspace_members WHERE user_id=? AND workspace_id=?
  → role_name → PermissionsCache.get(role_name)
    → cache miss → async_role_manager.get_by_name(role_name) → permissions dict
```

### Caches

| Cache | Key → Value | Invalidation |
|-----|-----------------|-------------|
| `MemberRoleCache` | `(user_id, workspace_id) → role_name` | `invalidate_user(user_id)`, `invalidate_workspace(workspace_id)` |
| `PermissionsCache` | `role_name → Dict[module, level]` | `invalidate_permissions_cache(role_name)` from `roles.py` |
| `SessionCache` | `jti → user_id` | `remove(jti)`, `remove_all_for_user(user_id)` |

---

← [[Settings]] | [[Home]] | [[API-Reference]] →
