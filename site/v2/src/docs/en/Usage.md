<!--
source: 96946a213dd7
name: Usage and limits
description: Track LLM, TTS and STT usage with daily and monthly limits, per-user Claude token accounting, request logs and automatic log cleanup.
-->
# Usage

Tracking of LLM, TTS, and STT service usage with configurable limits and automatic log cleanup.

## Screenshot

<!-- Insert a screenshot of the Usage page -->
![Usage](images/usage.png)

## Concept

The **Usage** system tracks consumption of AI services in real time:

- **Request logging**: responses of the `claude` and `claude_bridge` LLM providers in chats are recorded automatically; other events (including TTS and STT) can be recorded via `POST /admin/usage/log`
- **Usage limits**: daily and monthly limits per service
- **Hard/Soft limits**: the blocking flag is stored and checked via `GET /admin/usage/check/{service_type}`; the system itself does not block requests by limits
- **Cleanup**: deletion of old logs via the API
- **Analytics**: aggregated statistics by period and source
- **Per-user Claude token accounting**: every `usage_log` record from a Claude provider stores the `user_id` of the chat owner → you can see who spent how much in a period

## Per-user Claude token accounting

For a shared Anthropic plan ($100/month for everyone) there is separate per-user accounting:

- **Period**: from the 30th of each month to the 30th of the next (for short months, the last day). Helper in `modules/monitoring/period.py:current_period_bounds`.
- **What is counted**: only the `claude` and `claude_bridge` providers. Gemini/OpenAI/vLLM are not counted.
- **Recording**: `modules/chat/facade.py:_log_llm_usage` writes to `usage_log` after every Claude response — `user_id=session.owner_id`, `units_consumed=input+output`, `details={input_tokens, output_tokens, model, estimated}`.
- **Accuracy**: for non-stream requests, real numbers from the Anthropic response. For streaming, an estimate via `tiktoken` (the bridge does not yet emit `usage` in the stream).
- **No limits**: purely informational, no blocking (at the user's request).

### Endpoints

| Method | Path | Access | Returns |
|-------|------|--------|----------------|
| `GET` | `/admin/usage/me` | Any authenticated user | `{user_id, username, tokens, period_start, period_end}` — your own counter |
| `GET` | `/admin/usage/by-user` | Admin (`usage:view`) | `{period_start, period_end, users: [{user_id, username, tokens, requests}, ...]}` — sorted by tokens, descending |

### Where it shows in the UI

- **Mobile app** ([Mobile-App](Mobile-App)): a thin orange-red bar under the context indicator in the chat.
- **Admin panel** ([Users](Users)): a "Tokens" column in the workspace members table.

## The Usage page

The `#/usage` page (`UsageView.vue`; there is no link to it in the sidebar) is a single page without tabs: TTS/STT/LLM cards with daily and monthly usage against the limits, totals, the log and the «Configure Limits» dialog.

### Statistics

Aggregated data on service consumption.

#### Filters

| Filter | Description |
|--------|----------|
| **service_type** | Service type: `tts`, `llm`, `stt` (API only) |
| **period_days** | Statistics period, 1–365 days (always 30 days on the page) |

#### Metrics

| Metric | Description |
|---------|----------|
| **Total Requests** | Total number of requests in the period |
| **Total Cost** | Sum of `cost_usd` for the period |
| **Active Limits** | How many limits are enabled |
| **By Service** | Requests and units (`units`) for each service |

#### Usage chart

There is no chart on the page. The API (`GET /admin/usage/stats`) returns a breakdown by day for the last 7 days (`daily`: requests, units, cost) and by source (`by_source`).

### Usage Logs

A detailed table of all requests to AI services.

#### Table columns

| Column | Description |
|---------|----------|
| **Timestamp** | Date and time of the request |
| **Service** | Service type (`tts`, `llm`, `stt`) |
| **Action** | Action (`chat` for an LLM chat) |
| **Source** | Request source (`admin`, `telegram`, `widget`, etc.) |
| **Units** | Tokens (LLM) or other usage units |
| **Cost** | `cost_usd`, if provided |

#### Log filters

| Filter | Description |
|--------|----------|
| **Service Type** | Filter by service type |
| **Action** | Filter by action (API only) |
| **Source** | Filter by source |
| **From Date** | Start date (API only) |
| **To Date** | End date (API only) |
| **Limit** | Number of records (in the API 100 by default, 500 max; 50 on the page) |
| **Offset** | Offset for pagination |

#### Log example

```json
{
  "id": 12345,
  "timestamp": "2026-02-11T14:30:00Z",
  "service_type": "llm",
  "action": "chat",
  "source": "telegram",
  "source_id": "<session id>",
  "user_id": 3,
  "units_consumed": 450,
  "details": {
    "input_tokens": 400,
    "output_tokens": 50,
    "model": "claude-sonnet-4-6",
    "estimated": false
  }
}
```

### Limits («Configure Limits» dialog)

Configuration of usage limits, with the ability to create, edit, and delete rules.

#### Limit fields

| Field | Description |
|------|----------|
| **Service Type** | Service type: `tts`, `llm`, `stt` |
| **Limit Type** | Limit type: `daily` or `monthly` |
| **Limit Value** | Limit value (tokens for LLM, seconds for TTS/STT) |
| **Hard Limit** | Hard limit (block when exceeded) or soft limit (warning only) |
| **Warning Threshold** | Warning threshold (percentage of the limit, e.g. 80%) |

#### Configuration example

```json
{
  "service_type": "llm",
  "limit_type": "daily",
  "limit_value": 100000,
  "hard_limit": true,
  "warning_threshold": 80
}
```

**Behavior:**
- On reaching **80%** (80,000 tokens) `GET /admin/usage/check/llm` returns a warning
- On exceeding **100%** (100,000 tokens) the check returns a denial (hard_limit = true); chats themselves are not blocked by limits

#### Soft Limit

```json
{
  "service_type": "tts",
  "limit_type": "monthly",
  "limit_value": 36000,
  "hard_limit": false,
  "warning_threshold": 90
}
```

**Behavior:**
- On reaching **90%** (32,400 seconds) — a warning
- On exceeding **100%** the check does not deny the request

### Summary

A summary for each service (`tts`, `stt`, `llm`) — the cards at the top of the page, `GET /admin/usage/summary`:

| Metric | Description |
|---------|----------|
| **daily.used / daily.limit** | Usage today and the daily limit |
| **monthly.used / monthly.limit** | Usage this month and the monthly limit |
| **percent** | Percentage of the limit |

## Cleanup (removing old logs)

Cleanup of outdated logs to save database space — API only, there is no button on the page.

### Parameters

| Parameter | Description |
|----------|----------|
| **days** | Number of days to keep logs (90 by default, from 7 to 365) |

### Cleanup request

All logs older than the specified number of days are deleted.

**Example:**
- `days=30` → all logs older than 30 days from the current date are deleted

### Automatic cleanup

You can set up a cron job for periodic cleanup:

```bash
# Every day at 3:00 delete logs older than 90 days
0 3 * * * curl -X POST "http://localhost:8002/admin/usage/cleanup?days=90" \
  -H "Authorization: Bearer <admin_token>"
```

## API endpoints

| Method | Endpoint | Description |
|-------|----------|----------|
| GET | `/admin/usage/logs` | List logs with filters |
| GET | `/admin/usage/stats` | Aggregated statistics |
| GET | `/admin/usage/summary` | Summary for all services |
| GET | `/admin/usage/limits` | List limits |
| POST | `/admin/usage/limits` | Create or update a limit |
| DELETE | `/admin/usage/limits/{service_type}/{limit_type}` | Delete a limit |
| GET | `/admin/usage/check/{service_type}` | Check usage against the limit |
| POST | `/admin/usage/log` | Record a usage event |
| POST | `/admin/usage/cleanup?days=` | Clear old logs |

### Example: get statistics

```http
GET /admin/usage/stats?service_type=llm&period_days=30
Authorization: Bearer <jwt_token>
```

### Response example: statistics

```json
{
  "stats": {
    "period_days": 30,
    "from_date": "2026-01-12T10:00:00",
    "by_service": {
      "llm": {"units": 856340, "requests": 1523, "cost_usd": 0.0}
    },
    "by_source": {
      "telegram": {"units": 256000, "requests": 450}
    },
    "daily": [
      {"date": "2026-02-01", "units": 28400, "requests": 52, "cost_usd": 0.0}
    ]
  }
}
```

### Example: set a limit

```http
POST /admin/usage/limits
Authorization: Bearer <jwt_token>
Content-Type: application/json

{
  "service_type": "llm",
  "limit_type": "daily",
  "limit_value": 100000,
  "hard_limit": true,
  "warning_threshold": 80
}
```

### Example: clear logs

```http
POST /admin/usage/cleanup?days=90
Authorization: Bearer <jwt_token>
```

**Response:**

```json
{
  "status": "ok",
  "deleted": 3542,
  "retention_days": 90
}
```

## Limit monitoring

Limit checks are available via `GET /admin/usage/check/{service_type}?limit_type=daily|monthly`; the orchestrator itself does not call it before requests to AI services:

### Check flow

```
1. Request to LLM/TTS/STT
   ↓
2. GET /admin/usage/check/{service_type} → check_limit()
   ↓
3. Get current usage for the period (day/month)
   ↓
4. Compare with the limit
   ↓
5a. If < warning_threshold → within_limits: true
5b. If ≥ warning_threshold < limit → within_limits: true + warnings
5c. If ≥ limit and hard_limit=true → blocked: true
5d. If ≥ limit and hard_limit=false → within_limits: true + warnings
```

### Check response

```json
{
  "service_type": "llm",
  "limit_type": "daily",
  "current_usage": 105000,
  "within_limits": false,
  "blocked": true,
  "warnings": ["llm daily лимит превышен (105000/100000)"],
  "limits": [...]
}
```

## Integration with sources

The source is written to the `source` field, and the identifier (for chats, the session ID) to `source_id`:

| Source | `source` format | Example |
|----------|-----------------|--------|
| **Telegram Bot** | `telegram` | `telegram` |
| **Widget** | `widget` | `widget` |
| **Admin Panel** | `admin` | `admin` |

## Analytics by source

Statistics are broken down by source:

```json
{
  "by_source": {
    "telegram": {
      "requests": 450,
      "units": 256000
    },
    "widget": {
      "requests": 120,
      "units": 68000
    },
    "admin": {
      "requests": 30,
      "units": 15000
    }
  }
}
```

## RBAC

- **Admin** — full access to all statistics, limits and cleanup (`usage:manage`)
- **User** (workspace role `operator`) — read-only statistics (`usage:view`), cannot change limits
- **Guest** (role `viewer`) — no access to Usage

---

← [[CRM]] | [[Settings]] →
