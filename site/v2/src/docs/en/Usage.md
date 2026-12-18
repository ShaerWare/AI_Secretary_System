<!--
source: ee42933783b4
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

- **Logging of all requests**: LLM (text generation), TTS (speech synthesis), STT (speech recognition)
- **Usage limits**: daily and monthly limits per service
- **Hard/Soft limits**: block when exceeded, or only warn
- **Automatic cleanup**: deletion of old logs on a schedule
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

Managed via `UsageView.vue` with three main tabs:

### Stats tab

Aggregated data on service consumption.

#### Filters

| Filter | Description |
|--------|----------|
| **Service Type** | Service type: `tts`, `llm`, `stt` (or "All") |
| **Period** | Statistics period: 7 days, 30 days, 90 days, a year (30 days by default) |
| **From Date** | Start date (optional) |
| **To Date** | End date (optional) |

#### Metrics

| Metric | Description |
|---------|----------|
| **Total Requests** | Total number of requests in the period |
| **Unique Users** | Number of unique users |
| **Total Tokens** | Total number of tokens (for LLM) |
| **Total Duration** | Total duration (for TTS/STT, seconds) |
| **Avg Response Time** | Average response time (ms) |

#### Usage chart

Visualization of service usage by day/hour:

- **LLM**: number of tokens
- **TTS**: seconds of synthesis
- **STT**: seconds of recognition

### Logs tab (request logs)

A detailed table of all requests to AI services.

#### Table columns

| Column | Description |
|---------|----------|
| **Timestamp** | Date and time of the request |
| **Service Type** | Service type (`tts`, `llm`, `stt`) |
| **Action** | Action (for example, `generate`, `synthesize`, `transcribe`) |
| **Source** | Request source (`telegram_bot:{id}`, `widget:{id}`, `api`, `admin`) |
| **User ID** | User identifier (if applicable) |
| **Tokens/Duration** | Number of tokens (LLM) or duration (TTS/STT) |
| **Status** | Request status (`success`, `error`, `rate_limited`) |
| **Details** | Additional information (model, parameters, errors) |

#### Log filters

| Filter | Description |
|--------|----------|
| **Service Type** | Filter by service type |
| **Action** | Filter by action |
| **Source** | Filter by source |
| **From Date** | Start date |
| **To Date** | End date |
| **Limit** | Number of records (100 by default) |
| **Offset** | Offset for pagination |

#### Log example

```json
{
  "id": 12345,
  "timestamp": "2026-02-11T14:30:00Z",
  "service_type": "llm",
  "action": "generate",
  "source": "telegram_bot:sales-bot",
  "user_id": "123456789",
  "tokens": 450,
  "status": "success",
  "details": {
    "model": "qwen2.5-7b",
    "temperature": 0.7,
    "max_tokens": 500
  }
}
```

### Limits tab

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
- On reaching **80%** (80,000 tokens) the system sends a warning (if notifications are configured)
- On exceeding **100%** (100,000 tokens) requests are **blocked** (hard_limit = true)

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
- On exceeding **100%** requests are **NOT blocked**; the overrun is only logged

### Summary

An overall summary for all services for the selected period:

| Metric | Description |
|---------|----------|
| **Total LLM Tokens** | Total LLM tokens used |
| **Total TTS Seconds** | Total seconds of TTS synthesis |
| **Total STT Seconds** | Total seconds of STT recognition |
| **Total Cost** | Approximate cost (if rates are configured) |

## Cleanup (removing old logs)

Automatic cleanup of outdated logs to save database space.

### Parameters

| Parameter | Description |
|----------|----------|
| **Days to Keep** | Number of days to keep logs (30 by default) |

### The "Clear logs" button

Clicking it deletes all logs older than the specified number of days.

**Example:**
- `Days to Keep = 30` → all logs older than 30 days from the current date are deleted

### Automatic cleanup

You can set up a cron job for periodic cleanup:

```bash
# Every day at 3:00 delete logs older than 90 days
0 3 * * * curl -X POST http://localhost:8002/admin/usage/cleanup \
  -H "Authorization: Bearer <admin_token>" \
  -d '{"days": 90}'
```

## API endpoints

| Method | Endpoint | Description |
|-------|----------|----------|
| GET | `/admin/usage/logs` | List logs with filters |
| GET | `/admin/usage/stats` | Aggregated statistics |
| GET | `/admin/usage/summary` | Summary for all services |
| GET | `/admin/usage/limits` | List limits |
| POST | `/admin/usage/limits` | Create or update a limit |
| DELETE | `/admin/usage/limits` | Delete a limit |
| POST | `/admin/usage/cleanup` | Clear old logs |

### Example: get statistics

```http
GET /admin/usage/stats?service_type=llm&period=30
Authorization: Bearer <jwt_token>
```

### Response example: statistics

```json
{
  "total_requests": 1523,
  "unique_users": 47,
  "total_tokens": 856340,
  "avg_response_time": 1250,
  "by_day": [
    {
      "date": "2026-02-01",
      "requests": 52,
      "tokens": 28400
    },
    {
      "date": "2026-02-02",
      "requests": 61,
      "tokens": 31200
    }
  ]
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
POST /admin/usage/cleanup
Authorization: Bearer <jwt_token>
Content-Type: application/json

{
  "days": 90
}
```

**Response:**

```json
{
  "status": "success",
  "deleted_count": 3542,
  "message": "Deleted 3542 records older than 90 days"
}
```

## Limit monitoring

The system automatically checks limits on every request to AI services:

### Check flow

```
1. Request to LLM/TTS/STT
   ↓
2. UsageService.check_limit(service_type, limit_type)
   ↓
3. Get current usage for the period (day/month)
   ↓
4. Compare with the limit
   ↓
5a. If < warning_threshold → allow the request
5b. If ≥ warning_threshold < limit → allow + warning
5c. If ≥ limit and hard_limit=true → block
5d. If ≥ limit and hard_limit=false → allow + log the overrun
```

### Response when blocked

```json
{
  "error": "Rate limit exceeded",
  "service_type": "llm",
  "limit_type": "daily",
  "current_usage": 105000,
  "limit_value": 100000,
  "reset_at": "2026-02-12T00:00:00Z"
}
```

## Integration with sources

Each request source is logged with a unique identifier:

| Source | `source` format | Example |
|----------|-----------------|--------|
| **Telegram Bot** | `telegram_bot:{instance_id}` | `telegram_bot:sales-bot` |
| **Widget** | `widget:{instance_id}` | `widget:support-widget` |
| **API** | `api` | `api` |
| **Admin Panel** | `admin:{user_id}` | `admin:1` |
| **GSM** | `gsm:{modem_id}` | `gsm:sim7600` |

## Analytics by source

Statistics are broken down by source:

```json
{
  "by_source": {
    "telegram_bot:sales-bot": {
      "requests": 450,
      "tokens": 256000
    },
    "widget:support-widget": {
      "requests": 120,
      "tokens": 68000
    },
    "api": {
      "requests": 30,
      "tokens": 15000
    }
  }
}
```

## RBAC

- **Admin** — full access to all statistics and limits
- **User** — read statistics + manage their own limits
- **Guest** — read statistics only (no editing of limits)

---

← [[CRM]] | [[Settings]] →
