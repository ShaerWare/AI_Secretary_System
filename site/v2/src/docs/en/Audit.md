<!--
source: edb0f2d280a1
name: Audit Log
description: The audit log records who did what in Sekretar24, when and with what result: event types, filters, export to JSON/CSV, cleanup and access levels.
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
- With what result

This matters for security and for troubleshooting.

## Event log

### Table

| Column | Description |
|---------|----------|
| **Time** | Date and time of the event |
| **User** | Who performed the action |
| **Action** | Action type |
| **Object** | What it was performed on |
| **Result** | Success / Error |
| **Details** | Details |

### Filters

| Filter | Description |
|--------|----------|
| **Period** | Time range |
| **User** | A specific user |
| **Action** | Action type |
| **Result** | Success / Error / All |

## Event types

### Authentication

| Event | Description |
|---------|----------|
| `login` | Successful login |
| `login_failed` | Failed login attempt |
| `logout` | Logout |
| `token_refresh` | Token refresh |

### Service management

| Event | Description |
|---------|----------|
| `service_start` | Service started |
| `service_stop` | Service stopped |
| `service_restart` | Service restarted |

### LLM settings

| Event | Description |
|---------|----------|
| `llm_backend_change` | Backend changed |
| `persona_change` | Persona changed |
| `provider_create` | Provider created |
| `provider_update` | Provider updated |
| `provider_delete` | Provider deleted |

### TTS settings

| Event | Description |
|---------|----------|
| `voice_change` | Voice changed |
| `preset_create` | Preset created |
| `preset_delete` | Preset deleted |

### Chat

| Event | Description |
|---------|----------|
| `session_create` | Session created |
| `session_delete` | Session deleted |
| `bulk_delete` | Bulk delete |

### Bots and widgets

| Event | Description |
|---------|----------|
| `bot_create` | Bot created |
| `bot_start` | Bot started |
| `bot_stop` | Bot stopped |
| `process_died` | Bot process exited (crash or graceful stop) |
| `widget_create` | Widget created |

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

1. Set up the filters
2. Click "Export"
3. Choose a format
4. Download the file

## Data cleanup

### Automatic

Audit logs are stored in SQLite. Rotation is configured via the API:

```
DELETE /admin/audit/cleanup?days=90
```

Deletes records older than the given number of days (90 by default).

### Manual

The "Clear" button in the UI deletes old records after confirmation.

## Statistics

| Metric | Description |
|---------|----------|
| **Total records** | Total number of audit logs |
| **For the period** | Count after filtering |
| **By type** | Grouped by action |

For advanced usage analytics: [[Usage]]

## Access levels

| Role | Access |
|------|--------|
| **admin** | All logs, cleanup, export |
| **user** | Only their own actions, export |
| **web** | Only their own actions |
| **guest** | No access |

## API

| Method | Path | Description |
|-------|------|----------|
| `GET` | `/admin/audit/logs` | Get logs (filters: user, action, date_from, date_to) |
| `GET` | `/admin/audit/stats` | Audit statistics |
| `DELETE` | `/admin/audit/cleanup` | Delete old records |

Full reference: [[API-Reference]]

---

← [[Telegram]] | [[Settings]] →
