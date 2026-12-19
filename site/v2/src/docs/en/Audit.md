<!--
source: 74b6ca8d02bb
name: Audit Log
description: The audit log records who did what in Sekretar24, when and from which IP: event types, filters, export to JSON/CSV, cleanup and access levels.
-->
# Audit

View the log of user actions in the system.

## Screenshot

<!-- Insert a screenshot of the Audit page -->
![Audit](images/audit.png)

## Concept

The audit logs every significant action in the system:
- Who did it
- What was done
- When it was done
- From which IP

This matters for security and for troubleshooting.

## Event log

### Table

| Column | Description |
|---------|----------|
| **Time** | Date and time of the event |
| **Action** | Action type |
| **Resource** | What it was performed on (and the object ID) |
| **User** | Who performed the action |
| **IP Address** | The address the request came from |
| **Details** | Details (clicking a row opens «Log Details») |

### Filters

| Filter | Description |
|--------|----------|
| **From Date / To Date** | Time range |
| **Action** | Action type |
| **Resource** | Object type |

## Event types

Each record is a pair of an **action** (`action`) + a **resource** (`resource`).

### Actions

| Action | Description |
|---------|----------|
| `create` / `update` / `delete` | Object created, changed, deleted |
| `login` | Successful login |
| `revoke` | Session revoked |
| `share` / `unshare` | Access to a bot, widget or assistant opened / closed |
| `sync` | Synchronization (amoCRM, knowledge base, catalog, etc.) |
| `approve` / `reject` | Outbound message or quote approved / rejected |
| `gdpr_delete` | User data deleted (see [[Data-Privacy]]) |

### Resources

Examples: `auth`, `profile`, `password`, `session`, `user`, `role`, `workspace_member`, `workspace_invite`, `user_self_signup`, `config`, `cloud_provider`, `llm_preset`, `faq`, `knowledge_collection`, `bot_instance`, `whatsapp_instance`, `widget_instance`, `mobile_app_instance`, `kanban_project`, `outbound`, `kp`.

### Bots and widgets

| Event | Description |
|---------|----------|
| `process_died` | Bot process exited (crash or graceful stop) |

#### process_died

Recorded automatically via the EventBus when a terminated bot process is detected. `details` fields:

| Field | Description |
|------|----------|
| `channel` | `telegram` or `whatsapp` |
| `exit_code` | Exit code (0 = graceful, ≠0 = crash, null = killed) |
| `uptime_seconds` | How long the process ran before it exited |

The event is published by a periodic watcher task (`bot-process-watcher`, 30s interval). After writing to the audit log, the system automatically tries to restart the process (if exit_code ≠ 0) with exponential backoff (10/20/30s, max 3 attempts).

### Configuration

| Event | Description |
|---------|----------|
| `config_changed` | Global config changed via ConfigService |

#### config_changed

Recorded automatically via the EventBus when `ConfigService.set()`, `set_telegram()` or `set_widget()` is called. `details` fields:

| Field | Description |
|------|----------|
| `namespace` | Config namespace (`widget`, `telegram`, `tts`, `llm`) |
| `previous_value` | Value before the change |
| `new_value` | New value |

The event is published after `session.commit()`. Subscribers filter by `namespace` and handle only the relevant keys. The config is applied at runtime without restarting the service.

## Export

### Formats

- **JSON** — full data
- **CSV** — for Excel/Google Sheets

### Exporting

1. Set the period in the filters («From Date» / «To Date»)
2. Click the **JSON** or **CSV** export button
3. The file downloads automatically

## Data cleanup

### Automatic

Audit logs are stored in SQLite. Rotation is configured via the API:

```
POST /admin/audit/cleanup?days=90
```

Deletes records older than the given number of days (90 by default, minimum 7).

### Manual

The «Cleanup» button in the UI deletes records older than 90 days.

## Statistics

| Metric | Description |
|---------|----------|
| **Total Records** | Total number of audit logs |
| **Last 24h** | Records in the last 24 hours |
| **Resources** | How many distinct resource types are in the log |
| **Actions** | How many distinct action types are in the log |

For advanced usage analytics: [[Usage]]

## Access levels

In the admin panel the Audit page opens only for administrators (other users work in chat-only mode). API permissions:

| Role | Access |
|------|--------|
| **admin** | All logs, cleanup, export (`audit: manage`) |
| **user** | All logs, export (`audit: view`) |
| **web** | All logs, export (`audit: view`) |
| **guest** | All logs, export (`audit: view`) |
| **member** | No access |

## API

| Method | Path | Description |
|-------|------|----------|
| `GET` | `/admin/audit/logs` | Get logs (filters: action, resource, user_id, from_date, to_date, limit, offset) |
| `GET` | `/admin/audit/stats` | Audit statistics |
| `GET` | `/admin/audit/export` | Export (format: json / csv, from_date, to_date) |
| `POST` | `/admin/audit/cleanup` | Delete old records (`days`, minimum 7) |

Full reference: [[API-Reference]]

---

← [[Telegram]] | [[Settings]] →
