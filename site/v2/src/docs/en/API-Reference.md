<!--
source: c92b3e8ddd2a
name: API reference
title: AI Secretary REST API: Reference with Examples — Sekretar24
description: Full REST API reference for Sekretar24 with request and response examples: authentication, OpenAI-compatible endpoints, TTS, STT, chat and more.
-->
# API Reference

Full REST API documentation for Sekretar24 with request and response examples.

## Authentication

### Getting a token

```bash
POST /admin/auth/login
Content-Type: application/json

{
  "username": "admin",
  "password": "admin"
}
```

**Response:**
```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "token_type": "bearer",
  "expires_in": 86400
}
```

On login, a server-side session is created that records the IP address and User-Agent. The token contains a `jti` (unique session ID), which is checked on every request.

Passwords are hashed with **bcrypt**. Old SHA-256 hashes are automatically rehashed on successful login (lazy rehash).

### Using the token

Add the JWT token to the `Authorization` header for all protected endpoints:

```bash
GET /admin/auth/me
Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
```

## Authentication endpoints

| Method | Endpoint | Description |
|-------|----------|----------|
| POST | `/admin/auth/login` | Log in (get a JWT + create a session) |
| GET | `/admin/auth/me` | Current user |
| GET | `/admin/auth/status` | Authentication status |
| GET | `/admin/auth/profile` | User profile |
| PUT | `/admin/auth/profile` | Update profile |
| POST | `/admin/auth/change-password` | Change password (revokes all sessions + new token, rate-limited) |
| GET | `/admin/auth/sessions` | List the current user's active sessions |
| DELETE | `/admin/auth/sessions/{jti}` | Revoke a specific session |
| GET | `/admin/auth/permissions` | Effective permissions of the current user |
| GET | `/admin/auth/signup/config` | Public: whether self-registration is open (`SELF_SIGNUP_ENABLED`) |
| POST | `/admin/auth/signup/challenge` | Public: proof-of-work challenge for the registration and recovery forms |
| POST | `/admin/auth/register` | Public: registration (login + password), returns a JWT and 12 recovery words |
| POST | `/admin/auth/recover` | Public: a new password using the 12 recovery words, returns a JWT and the login |

### Session management

Each login creates a server-side session. Sessions can be viewed and revoked. When a session is revoked, its token becomes invalid immediately.

#### List active sessions

```bash
GET /admin/auth/sessions
Authorization: Bearer <token>
```

**Response:**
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

#### Revoke a session

```bash
DELETE /admin/auth/sessions/{jti}
Authorization: Bearer <token>
```

- Regular users can revoke only their own sessions
- Users with `users:manage` can revoke any session
- After revocation, the token returns 401

**Response:** `{"message": "Session revoked"}`

#### Changing the password (updated behavior)

Available to any signed-in user except the guest account. Rate limit: `RATE_LIMIT_AUTH` (default `10/minute`).

```bash
POST /admin/auth/change-password
Authorization: Bearer <token>
Content-Type: application/json

{
  "old_password": "current",
  "new_password": "new_secure_password"
}
```

**Response:** All existing sessions are revoked and a new token is returned:
```json
{
  "message": "Password updated successfully",
  "access_token": "eyJ...",
  "token_type": "bearer",
  "expires_in": 86400
}
```

#### Automatic session revocation

All of a user's active sessions are revoked automatically on:
- Password change (`POST /admin/auth/change-password`)
- Role change (via `manage_users.py set-role`)
- Account deactivation (via `manage_users.py disable`)

## OpenAI-compatible endpoints

For integration with OpenWebUI and other clients that support the OpenAI API.

### List models

```bash
GET /v1/models
Authorization: Bearer <token>
```

**Response:**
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

ID format: `{persona}-secretary-{backend}` (for example, `anna-secretary-vllm`, `marina-secretary-cloud_1`)

### List voices

```bash
GET /v1/voices
Authorization: Bearer <token>
```

**Response:**
```json
{
  "voices": [
    {"id": "anna_ru", "name": "Анна (Russian)"},
    {"id": "marina_ru", "name": "Марина (Russian)"}
  ]
}
```

### Speech synthesis (TTS)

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

**Response:** WAV audio file (audio/wav)

**Features:**
- Streaming cache optimization support
- Automatic audio caching

### Chat (streaming)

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

**Response (SSE):**
```
data: {"choices":[{"delta":{"content":"Привет"}}]}

data: {"choices":[{"delta":{"content":"!"}}]}

data: [DONE]
```

**Features:**
- Background TTS synthesis (audio is generated in parallel)
- Non-streaming mode (stream: false) returns the full JSON

## Basic endpoints

### TTS (speech synthesis)

```bash
POST /tts
Content-Type: application/json

{
  "text": "Привет, это Анна",
  "voice_id": "anna_ru"
}
```

**Response:** WAV audio file

### STT (speech recognition)

```bash
POST /stt
Content-Type: multipart/form-data

file: <audio.wav>
```

**Response:**
```json
{
  "text": "Привет, это Анна"
}
```

### Chat

```bash
POST /chat
Content-Type: application/json

{
  "message": "Привет",
  "persona": "anna"
}
```

**Response:**
```json
{
  "response": "Здравствуйте! Чем могу помочь?"
}
```

### Call processing

```bash
POST /process_call
Content-Type: multipart/form-data

audio: <call.wav>
```

**Response:**
```json
{
  "transcription": "Call text",
  "response": "Secretary's reply",
  "audio_url": "/path/to/response.wav"
}
```

### Context reset

```bash
POST /reset_conversation
```

**Response:**
```json
{
  "status": "ok",
  "message": "Контекст сброшен"
}
```

## Health check

```bash
GET /health
```

**Response:**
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

## Kanban (Tasks)

### Project endpoints (GitHub link)

| Method | Endpoint | Description | Access |
|-------|----------|----------|--------|
| GET | `/admin/kanban/projects` | List all projects | kanban:view |
| POST | `/admin/kanban/projects` | Create a project (GitHub link) | kanban:manage |
| PATCH | `/admin/kanban/projects/{id}` | Update a project | kanban:manage |
| DELETE | `/admin/kanban/projects/{id}` | Delete a project | kanban:manage |
| POST | `/admin/kanban/projects/{id}/sync` | Full sync of GitHub issues | kanban:edit |

### Task endpoints

| Method | Endpoint | Description | Access |
|-------|----------|----------|--------|
| GET | `/admin/kanban/tasks?project_id=N` | List a project's tasks (null = local) | kanban:view |
| POST | `/admin/kanban/tasks` | Create a task (always draft + private) | kanban:edit |
| PATCH | `/admin/kanban/tasks/{id}` | Update a task (+ push to GitHub) | kanban:edit |
| DELETE | `/admin/kanban/tasks/{id}` | Delete a task | kanban:manage |
| POST | `/admin/kanban/reorder` | Change status and position (+ push to GitHub) | kanban:edit |

### Dependency endpoints

| Method | Endpoint | Description | Access |
|-------|----------|----------|--------|
| POST | `/admin/kanban/dependencies` | Add a dependency (409 on a cycle) | kanban:edit |
| DELETE | `/admin/kanban/dependencies?blocker_id=X&dependent_id=Y` | Remove a dependency | kanban:edit |

### Checklist endpoints

| Method | Endpoint | Description | Access |
|-------|----------|----------|--------|
| POST | `/admin/kanban/tasks/{id}/checklist` | Add a checklist item | kanban:edit |
| PATCH | `/admin/kanban/checklist/{item_id}/toggle` | Toggle completion | kanban:edit |
| DELETE | `/admin/kanban/checklist/{item_id}` | Delete an item | kanban:edit |

### Create a project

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

**Response:** `{"project": {...}}` (the token is not returned, only `has_token: true/false`)

### Sync GitHub issues

```bash
POST /admin/kanban/projects/1/sync
Authorization: Bearer <token>
```

**Response:** `{"created": 15, "updated": 3, "total": 18}`

### Create a task

```bash
POST /admin/kanban/tasks
Authorization: Bearer <token>
Content-Type: application/json

{
  "title": "Set up the integration",
  "description": "Connect the API",
  "assignee": "admin",
  "due_date": "2026-03-01",
  "tags": ["integration", "api"]
}
```

**Response:**
```json
{
  "task": {
    "id": 1,
    "title": "Set up the integration",
    "description": "Connect the API",
    "status": "draft",
    "is_private": true,
    "assignee": "admin",
    "created_by": "admin",
    "owner_id": 1,
    "start_date": null,
    "due_date": "2026-03-01",
    "position": 0,
    "tags": ["integration", "api"],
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

### Update a task

```bash
PATCH /admin/kanban/tasks/1
Authorization: Bearer <token>
Content-Type: application/json

{
  "status": "in_progress",
  "assignee": "admin"
}
```

When the status changes from `draft` to any other, the task automatically becomes public (`is_private: false`). For tasks linked to GitHub, the status is also updated on GitHub (labels + open/close).

### Task ownership (owner_id)

Since PR #424, tasks use `owner_id` (INT FK → `users.id`) for access control:

- **Local tasks:** `owner_id` = creator's ID, `created_by` = username (audit)
- **GitHub tasks:** `owner_id = null`, `created_by` = GitHub username
- **Visibility:** a non-admin sees tasks with `owner_id == user.id` + public non-draft tasks
- **Editing:** a non-admin can edit only tasks with `owner_id == user.id`
- **Dependencies:** you cannot depend on another user's private task (checked by `owner_id`)

### Add a dependency

```bash
POST /admin/kanban/dependencies
Authorization: Bearer <token>
Content-Type: application/json

{
  "blocker_id": 1,
  "dependent_id": 2
}
```

Returns **409** if the dependency creates a cycle or the target task is private.

## Legal / Consent

### Public endpoints (no authorization)

Called by widgets, Telegram bots, and external clients. Paths without `/admin/` (PR #420).

| Method | Endpoint | Description |
|-------|----------|----------|
| GET | `/privacy-policy?lang=ru` | Privacy policy page (HTML) |
| GET | `/terms?lang=ru` | Terms of use page (HTML) |
| GET | `/consent?lang=ru` | Consent to personal data processing for the landing page request form (HTML) |
| GET | `/consent-types` | List of consent types |
| POST | `/legal/consents/grant` | Grant consent (user_id, user_type, consent_type) |
| POST | `/legal/consents/grant-bulk` | Grant several consents (consent_types[]) |
| POST | `/legal/consents/grant-required` | Grant all required consents |

### Protected endpoints (JWT required)

| Method | Endpoint | Access | Description |
|-------|----------|--------|----------|
| GET | `/admin/legal/consents/{user_id}` | `settings:manage` | All of a user's consents |
| GET | `/admin/legal/consents/check/{user_id}` | `settings:view` | Check required consents |
| POST | `/admin/legal/consents/revoke` | `settings:manage` | Revoke consent |
| GET | `/admin/legal/stats` | `settings:manage` | Consent statistics |
| POST | `/admin/legal/gdpr/delete` | `settings:manage` | Delete user data (GDPR) |

#### GDPR data deletion — `POST /admin/legal/gdpr/delete`

A full cascade of deletion/anonymization of a user's data. Two modes:

**Mode 1 — Admin user** (by `user_id`):
```json
POST /admin/legal/gdpr/delete
Authorization: Bearer <token>

{
  "user_id": 42,
  "confirm": true
}
```

**Mode 2 — External contact** (by `provider` + `provider_uid`):
```json
POST /admin/legal/gdpr/delete
Authorization: Bearer <token>

{
  "provider": "telegram",
  "provider_uid": "123456789",
  "confirm": true
}
```

**Response:**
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

**Validation:**
- `confirm: true` is required
- You cannot delete the current user's data (403)
- Specify `user_id` **or** `provider`+`provider_uid`, not both (400)
- Allowed `provider` values: `telegram`, `whatsapp`, `widget`

**Actions by mode:**
- Admin: DELETE sessions/chats, SET NULL ownership of resources, ANONYMIZE logs
- Contact: DELETE profiles/subscriptions/events/sessions, ANONYMIZE payments/logs

## URL patterns

### Resource CRUD

| Pattern | Description | Example |
|---------|----------|--------|
| `GET /admin/{resource}` | List all | `/admin/chat/sessions` |
| `POST /admin/{resource}` | Create new | `/admin/telegram/bots` |
| `GET /admin/{resource}/{id}` | Get one | `/admin/telegram/bots/123` |
| `PUT /admin/{resource}/{id}` | Update | `/admin/telegram/bots/123` |
| `DELETE /admin/{resource}/{id}` | Delete | `/admin/telegram/bots/123` |

### Resource actions

| Pattern | Description | Example |
|---------|----------|--------|
| `POST /admin/{resource}/{id}/action` | Perform an action | `/admin/telegram/bots/123/start` |

**Action examples:**
- `/admin/telegram/bots/{id}/start` — start the bot
- `/admin/telegram/bots/{id}/stop` — stop the bot
- `/admin/telegram/bots/{id}/test` — test message

### SSE streaming

| Pattern | Description | Example |
|---------|----------|--------|
| `GET /admin/{resource}/stream` | Server-Sent Events | `/admin/monitor/gpu/stream` |

**SSE format:**
```
data: {"message": "chunk"}\n\n
data: [DONE]\n\n
```

All SSE endpoints require JWT authorization (PR #420). The frontend uses `fetch + ReadableStream` instead of `EventSource` in order to send the `Authorization: Bearer` header. Endpoints:

| Endpoint | Access | Description |
|----------|--------|----------|
| `GET /admin/monitor/gpu/stream` | `system:view` | GPU metrics (SSE) |
| `GET /admin/logs/stream/{logfile}` | `system:view` | Log streaming |
| `GET /admin/finetune/train/log` | `system:view` | Training log streaming |
| `POST /admin/chat/sessions/{id}/stream` | `chat:edit` | Chat streaming (separate flow) |

### Webhooks

| Pattern | Description | Example |
|---------|----------|--------|
| `POST /webhooks/{service}` | External webhooks | `/webhooks/amocrm` |

**Available webhooks:**
- `/webhooks/amocrm` — amoCRM webhook
- `/webhooks/yoomoney` — YooMoney payments
- `/webhooks/github` — GitHub PR events + Issues (kanban sync)
- `/webhooks/github/release` — GitHub release events (notifying the mobile app about a new version)
- `/webhooks/pim` — quote events from the PIM (secret `ARGS_PIM_WEBHOOK_SECRET`)

## Security Headers

The `SecurityHeadersMiddleware` middleware (`app/security_headers.py`) adds protective headers to all HTTP responses.

| Header | Value | Purpose |
|-----------|----------|------------|
| `Content-Security-Policy` | `default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: https:; font-src 'self'; connect-src 'self'; media-src 'self' blob:; frame-ancestors 'none'; object-src 'none'; base-uri 'self'` | Blocks XSS script injection (PR #422) |
| `X-Content-Type-Options` | `nosniff` | Blocks MIME sniffing |
| `X-Frame-Options` | `DENY` | Prevents clickjacking |
| `X-XSS-Protection` | `1; mode=block` | Legacy XSS protection |
| `Referrer-Policy` | `strict-origin-when-cross-origin` | Referer control |
| `Permissions-Policy` | `geolocation=()` | Restricts browser APIs |

**Configuration (env vars):**
- `SECURITY_HEADERS_ENABLED` — enable all headers (default: `true`)
- `CSP_ENABLED` — enable CSP separately (default: `true`)
- `X_FRAME_OPTIONS` — X-Frame-Options value (default: `DENY`)

**Monitoring endpoint:** `GET /admin/monitor/security` (system:view) — returns the current headers and status.

## RBAC (access control)

All routers have been migrated to RBAC. The legacy guard functions (`require_admin`, `require_not_guest`, `verify_ownership`) were removed in PR #358.

### RBAC permissions

| Dependency | Description | Usage |
|------------|----------|------------|
| `require_permission(module, level)` | Checks the permission level for a module | Endpoint level (all routers) |
| `user_has_level(user, module, level)` | Inline check inside an endpoint | Additional logic (owner/manage) |
| `get_current_user` | Authentication without an RBAC check | Self-service (auth.py) |

Migrated routers (20): **chat.py** (21), **llm.py** (42), **telegram.py** (23), **whatsapp.py** (10), **widget.py** (7), **bot_sales.py** (43), **amocrm.py** (26), **faq.py** (8), **wiki_rag.py** (15), **stt.py** (4), **services.py** (6), **monitor.py** (9), **backup.py** (8), **gsm.py** (14), **tts.py** (14), **kanban.py** (15), **audit.py** (4), **usage.py** (8), **claude_code.py** (4), **legal.py** (4), **roles.py** (5). Infrastructure: **auth.py** (self-service + inline RBAC checks).

### Legacy user roles

| Role | RBAC mapping | Permissions | Restrictions |
|------|-------------|-------|-------------|
| **admin** | admin (manage all) | Full access | Sees all resources of all users |
| **user** | operator (edit) | Read + Write own resources | Full access to the admin panel |
| **web** | operator (edit) | Like user, but with a simplified UI | Hidden: Dashboard, Services, vLLM, Models |
| **guest** | viewer (view) | Read-only (demo) | View only, no changes |
| **member** | member (`chat:edit`) | Chat only | Self-registered accounts |

### Dynamic RBAC roles

Permission matrix: 16 modules × 3 levels (view/edit/manage). Legacy roles are automatically mapped to RBAC at startup (`seed_default_workspace()` in `modules/core/startup.py`).

More: [[RBAC]]

### RBAC endpoints

#### Current user's permissions

```bash
GET /admin/auth/permissions
Authorization: Bearer <token>
```

**Response:** `{"dashboard": "manage", "chat": "manage", ...}`

In cloud mode (`DEPLOYMENT_MODE=cloud`) the `speech` and `gsm` modules are excluded. The `system` module remains available (logs, finetune). Filtering happens in `get_user_permissions()` and propagates to `require_permission()` (PR #428).

#### Role management (admin only)

| Method | Endpoint | Description |
|-------|----------|----------|
| GET | `/admin/roles` | List all roles with permissions |
| POST | `/admin/roles` | Create a custom role |
| GET | `/admin/roles/{id}` | Get a role by ID |
| PUT | `/admin/roles/{id}` | Update a role |
| DELETE | `/admin/roles/{id}` | Delete a role (custom roles only) |

### Data isolation

Two-level filtering: **owner_id** (who created it) + **workspace_id** (which workspace it belongs to):

```python
from auth_manager import workspace_context

owner_id, workspace_id = workspace_context(user, "chat")
# owner_id = None for manage level (sees all workspace resources)
# workspace_id = always from the JWT (user.workspace_id)
sessions = await manager.list_sessions(owner_id=owner_id, workspace_id=workspace_id)
```

Resources with `owner_id` + `workspace_id`: ChatSession, BotInstance, WidgetInstance, WhatsAppInstance, CloudLLMProvider, TTSPreset, KnowledgeDocument, ClaudeCodeSession, etc. (13 tables).

### Workspaces

A workspace is a container for all resources. The default workspace (id=1) is created automatically. The JWT contains `workspace_id`. Repositories filter via `BaseRepository._apply_workspace_filter()`.

> **Status:** workspace_id columns have been added to 13 tables, and filtering is fully implemented. Modules with workspace filtering: **Chat** (PR #385), **Channels** — Telegram, WhatsApp, Widget (PR #387), **AI/LLM** — Cloud LLM Providers, TTS Presets (PR #389), **Knowledge/FAQ** — Knowledge Documents, Collections, FAQ Entries (PR #391), **System/Kanban/amoCRM** — Kanban Tasks & Projects, Claude Code Sessions, amoCRM Config (PR #393), **Finalization** — gate-check on mutations in all modules (PR #395). Audit excluded (no workspace_id).

#### Member management (PR #406)

| Method | Path | Access | Description |
|-------|------|--------|----------|
| `GET` | `/admin/workspace` | `users:view` | Workspace information (name, slug, owner_id, member_count, created_at) |
| `GET` | `/admin/workspace/members` | `users:view` | List of members with user details (username, display_name, email, is_active, last_login) |
| `PUT` | `/admin/workspace/members/{user_id}/role` | `users:manage` | Change role. Body: `{"role_name": "operator"}`. You cannot change your own or the owner's role |
| `DELETE` | `/admin/workspace/members/{user_id}` | `users:manage` | Remove a member. You cannot remove yourself or the owner. The removed member's sessions are revoked |

#### Invite system (PR #408)

| Method | Path | Access | Description |
|-------|------|--------|----------|
| `POST` | `/admin/workspace/invites` | `users:manage` | Create an invite. Body: `{role_name, email?, max_uses?, expires_hours?}`. You cannot invite to the "owner" role |
| `GET` | `/admin/workspace/invites` | `users:manage` | List the current workspace's invites |
| `DELETE` | `/admin/workspace/invites/{id}` | `users:manage` | Delete an invite |
| `GET` | `/admin/workspace/invites/{code}/info` | Public | Information for the acceptance page (workspace_name, role_name, expires_at) |
| `POST` | `/admin/workspace/invites/accept` | Public + rate limit | Sign up via an invite. Body: `{invite_code, username, password, display_name?}`. Returns a JWT (auto-login) |

### Chat sharing

Chat sessions (admin source) can be shared with other users with `read` or `write` access levels.

With `read` access, a user can view the chat but cannot send/edit/delete messages. With `write`, they have full access similar to the owner (except deleting the session and managing shares).

#### Sharing endpoints

| Method | Endpoint | Description | Access |
|-------|----------|----------|--------|
| GET | `/admin/chat/sessions/{id}/shares` | List a session's shares | `chat:edit` + owner/manage |
| POST | `/admin/chat/sessions/{id}/shares` | Share a session | `chat:edit` + owner/manage |
| PUT | `/admin/chat/sessions/{id}/shares/{user_id}` | Change permission | `chat:edit` + owner/manage |
| DELETE | `/admin/chat/sessions/{id}/shares/{user_id}` | Delete a share | `chat:edit` + owner/manage |
| POST | `/admin/chat/sessions/{id}/fork` | Fork a session (deep copy) | `chat:edit` |
| GET | `/admin/chat/shareable-users` | List of users a chat can be shared with | `chat:view` |

#### Share a chat

```bash
POST /admin/chat/sessions/{id}/shares
Content-Type: application/json
Authorization: Bearer <token>

{
  "user_id": 2,
  "permission": "read"
}
```

**Response:**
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

#### Response enrichment

When a session is fetched, sharing fields are added:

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

#### Fork a session

```bash
POST /admin/chat/sessions/{id}/fork
Content-Type: application/json
Authorization: Bearer <token>

{
  "title": "My fork"
}
```

Creates a deep copy of all active messages with a new `owner_id`.

## Error format

All errors are returned in a uniform JSON format:

```json
{
  "detail": "Error description"
}
```

### HTTP status codes

| Code | Description |
|-----|----------|
| 200 | Success |
| 201 | Created |
| 400 | Bad request |
| 401 | Authentication required |
| 403 | Access denied |
| 404 | Not found |
| 422 | Validation error |
| 500 | Internal server error |

## Integration examples

### cURL

```bash
# Get a token
TOKEN=$(curl -s -X POST http://localhost:8002/admin/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username":"admin","password":"admin"}' | jq -r .access_token)

# API request
curl -X GET http://localhost:8002/v1/models \
  -H "Authorization: Bearer $TOKEN"
```

### Python

```python
import requests

# Authentication
response = requests.post(
    "http://localhost:8002/admin/auth/login",
    json={"username": "admin", "password": "admin"}
)
token = response.json()["access_token"]

# Request with the token
headers = {"Authorization": f"Bearer {token}"}
response = requests.get("http://localhost:8002/v1/models", headers=headers)
print(response.json())
```

---

← [[Personas]] | [[Troubleshooting]] →
