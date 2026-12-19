<!--
source: 96bbb8b9e257
name: Settings
title: Admin Panel Settings: Profile, Theme, Language, Backup — Sekretar24
description: User profile, password, interface language and theme, internet access, backup, deployment modes and user management in the Sekretar24 admin panel.
-->

# Settings

User profile, security, theme, language and data management. Tabs: **Profile**, **general** (language and theme), **Internet access** (only the administrator of a local install), **export** (export/import), **audit** (a local action log in the browser).

**Access:** administrators (the `users: manage` permission) | **Path:** `/settings`

Other users work in "chat only" mode: the profile, password change and Google connection open with the **"Profile"** button in the chat header.

## Profile

### Information

| Field | Description | Editable |
|------|----------|-------------|
| **Username** | Login | No |
| **Display name** | Display name | Yes |
| **Role** | admin / user / web / guest (RBAC) | No (the administrator — via the CLI or the [[Users]] page) |
| **Created** | When the account was created | No |
| **Last login** | Time of the last login | No |

### Updating the profile

**API:** `PUT /admin/auth/profile` with the body `{"display_name": "New name"}`

Guests (`guest`) cannot change their profile. On the Settings page the edit fields are shown with the `settings: edit` permission.

### Changing the password

1. Enter the current password
2. Enter the new password
3. Confirm the new password
4. Click "Change Password"

**API:** `POST /admin/auth/change-password` with `{"old_password": "...", "new_password": "..."}`

Guests (`guest`) cannot change their password. After a password change all sessions are ended, and the current one gets a new token.

### Google

The **"Connect Google"** button connects a Google account (Drive, Docs, Sheets, Gmail) via OAuth; once connected, the account address and the granted scopes are shown, and the "Disconnect" button revokes the connection.

## Interface

### Language

| Language | Code | Coverage |
|------|-----|----------|
| Russian | `ru` | 100% |
| English | `en` | 100% |
| Kazakh | `kk` | 100% |

Switching is instant via vue-i18n, with no page reload. The choice is saved in localStorage.

### Theme

| Theme | Description |
|------|----------|
| **Light** | Light theme — white background, dark text |
| **Dark** | Dark theme — dark background, light text |
| **Night Eyes** | Warm dark theme — reduced brightness, warm tones for long sessions |
| **System** | Follows the OS setting (default) |

The theme is saved in a Pinia store + localStorage (persistedstate). CSS variables are defined in `admin/src/assets/main.css`.

## Internet access

A tab for a local installation (administrator only): the "Off / Direct / Via relay" modes, domains, installing Caddy and frpc, status and access check. Details: [[Internet-Access]].

## Runtime config application (EventBus)

When global settings are saved through `ConfigService`, a `ConfigChanged` event is published via the EventBus. This lets modules apply the new settings without restarting the service:

- **Audit** — every config change is logged automatically (see [[Audit#config_changed]])
- **Filtering** — subscribers receive a `namespace` field (derived from the key) and handle only their own settings
- **Scope** — only global settings from the `config` table (widget, telegram, tts, llm). Instance-specific settings (telegram_instances, widget_instances) are managed through the domain APIs

## Backup

Detailed documentation: [[Backup]]

### Quick export

Buttons for downloading the configuration:

| Type | What is included |
|-----|-------------|
| **FAQ** | FAQ entries only |
| **TTS presets** | TTS presets only |
| **Full** | FAQ, TTS presets, LLM parameters |

### Quick import

1. Click "Import"
2. Choose a JSON file (from a previous export)
3. Confirm

Import adds the FAQ entries and TTS presets from the file (it does not overwrite everything). A full backup with personas, bots and providers is on the [[Backup]] page.

## Deployment modes

The system supports three modes, set by the `DEPLOYMENT_MODE` environment variable:

| Mode | Description |
|-------|----------|
| **full** (default) | All services: local LLM (vLLM), TTS (XTTS/Piper), STT, GSM. Requires a GPU |
| **cloud** | Cloud LLMs only. GPU/TTS/STT/GSM services are not loaded, hardware routers are not registered |
| **local** | Identical to `full`, for stating it explicitly in the configuration |

### Backend

In `cloud` mode:
- The `services`, `monitor`, `gsm`, `stt`, `tts`, fine-tuning, models, voices and internet access routers **are not registered**
- TTS/STT/GPU initialization **is skipped**
- The `/health` endpoint includes `deployment_mode` in its response and does not require TTS for a healthy status
- `GET /admin/deployment-mode` returns the current mode
- `/auth/me` includes `deployment_mode` in its response

### Frontend

- The `auth.ts` store requests `GET /admin/deployment-mode` and exposes an `isCloudMode` computed
- Routes and navigation items with `meta.localOnly: true` **are hidden** in cloud mode:
  - Dashboard, Services, TTS, Monitoring, Models, GSM
- Cloud users are redirected to `/chat`

### Environment variable

```bash
DEPLOYMENT_MODE=full    # full | cloud | local
```

## About

Available from the navigation:

| Parameter | Description |
|----------|----------|
| **Version** | Application version |
| **Health** | Result of `/health` (status, LLM backend, SQLite size, Redis state) |
| **Stack** | Technologies in use (LLM, TTS, database, integrations) |
| **Links** | GitHub repository, Wiki |

## User management (CLI)

An administrator can manage users via the CLI:

```bash
python scripts/manage_users.py list                          # List
python scripts/manage_users.py create <user> <pass> --role user  # Create
python scripts/manage_users.py set-password <user> <pass>    # Change password
python scripts/manage_users.py set-role <user> <role>        # Change role
python scripts/manage_users.py disable <user>                # Deactivate
python scripts/manage_users.py enable <user>                 # Activate
python scripts/manage_users.py delete <user>                 # Delete
```

### Roles and RBAC

When a user is created, legacy roles are automatically mapped to RBAC roles through `workspace_members`:

| Legacy role | RBAC role | Access |
|-------------|-----------|--------|
| `admin` | **admin** | All 16 modules — `manage` |
| `user` | **operator** | 8 modules `edit` + 3 `view` |
| `web` | **operator** | Same as `user` |
| `guest` | **viewer** | 7 modules `view` (read-only) |
| `member` | **member** | Only `chat` — `edit` (self-registration, see [[Registration]]) |

Access levels: `view` (read) → `edit` (modify) → `manage` (full access).

More about RBAC: [[API-Reference]].

## API

| Endpoint | Description |
|----------|----------|
| `POST /admin/auth/login` | Authentication, get a JWT |
| `GET /admin/auth/me` | Current user + deployment_mode |
| `GET /admin/auth/profile` | Full profile |
| `PUT /admin/auth/profile` | Update display_name |
| `POST /admin/auth/change-password` | Change password |
| `GET /admin/auth/status` | Authentication configuration |

---

← [[Audit]] | [[Home]] | [[Backup]] →
