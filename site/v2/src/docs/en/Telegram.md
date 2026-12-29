<!--
source: 0f30a3125142
name: Telegram Bots
title: AI Telegram Bot for Business: Setup, Sales, Quotes — Sekretar24
description: AI Telegram bots: several bots on one server with their own settings, a sales funnel, payments and quotes that a manager sends to the client with a button.
-->
# Telegram Bots

> ⭐ **Telegram as the quote control panel.** Drafts of commercial quotes reach the manager as a card with the buttons «✅ Send», «✏️ Edit text», «❌ Cancel». Details: [[KP]].

Manage multi-instance Telegram bots with independent AI and TTS settings, a sales funnel and payments.

## Screenshot

<!-- Insert a screenshot of the Telegram page -->
![Telegram](images/telegram.png)

## Concept

The system supports **several Telegram bots at once**. Each bot:
- Runs as a **separate Python subprocess**
- Has its own LLM backend, persona and system prompt
- Can have its own sales funnel (quiz, segments, agent prompts)
- Supports **action buttons** that override the AI settings
- Accepts payments (Telegram Stars, YooKassa, YooMoney)
- Is controlled (start/stop/restart) from the admin panel
- Can become the staff's internal workspace (projects and chats) — see [[Workroom]]

## Bot list

The left panel shows all instances:

| Element | Description |
|---------|----------|
| **Indicator** | Green = running, gray = stopped |
| **Name** | Bot name |
| **Enabled** | Whether the bot is enabled |
| **Actions** | Start / Stop / Restart / Delete |

## Creating a bot

### Step 1: Create it in BotFather

1. Open [@BotFather](https://t.me/BotFather) in Telegram
2. Send `/newbot`
3. Enter a name and a username
4. Copy the token (format: `123456:ABC-DEF...`)

### Step 2: Add it to the system

1. Click **"Add bot"** in the admin panel
2. Enter a name and paste the token
3. Configure the parameters (see below)
4. Click **"Save"**

A slug ID is generated from the name automatically (for example, `"Sales Bot"` → `sales-bot`).

### Universal bot (workstation + server)

If the workstation and the server are paired (see [[LLM]]), the bot form has a **“Universal (workstation + server)”** checkbox. The bot is created on both machines at once, and a **“Universal”** badge appears next to its name.

- Such a bot **always works on the server**, so it answers even when the workstation is off: Telegram does not allow one bot to run in two places.
- While the workstation is on, its model answers; when it is off, the server's cloud AI does.
- Settings can be changed on either machine and are synced. The start and stop buttons on the workstation control the bot on the server.
- Conversation history, the sales funnel and the contents of knowledge bases are not copied. If the server lacks a knowledge base the bot needs, the badge warns about it.

## Bot settings

The configuration is organized into tabs:

### General (Settings)

| Parameter | Description |
|----------|----------|
| **Name** | Display name of the instance |
| **Token** | Bot API token (masked: `***1234`) |
| **API URL** | Optional tunnel/proxy URL for the Telegram API |
| **Description** | Bot description |
| **Enabled** | Enable/disable the bot |

### Users

| Parameter | Description |
|----------|----------|
| **Allowed Users** | JSON array of Telegram User IDs (empty = everyone is allowed) |
| **Admin Users** | JSON array of User IDs with bot administrator rights |

### Messages

| Parameter | Description |
|----------|----------|
| **Welcome** | Welcome message on `/start` |
| **Unauthorized** | Message when access is denied |
| **Error** | Message on error |
| **Typing** | Show the "typing..." indicator |

### AI settings

| Parameter | Description |
|----------|----------|
| **LLM Backend** | `vllm` or `cloud:{provider_id}` (enabled cloud providers) |
| **Persona** | One of the personas ([[Personas]]) or «— no persona —»; while the bot has no prompt of its own, the prompt and generation parameters come from the persona |
| **System Prompt** | Custom system prompt |
| **Knowledge base** | `All documents`, `Selected` (checked collections) or `Disabled` |

#### The bot's knowledge base

On the bot's **AI** tab you can choose which knowledge base collections it takes answers from — the same way as in the web chat: the mode "All documents / Selected / Disabled", a list of collections with search and document counts, and "Save" / "Cancel" buttons. For example, the project's support bot answers only from the «AI Secretary System» collection and does not get confused by legal or tax collections. The change applies immediately; there is no need to restart the bot.

The bot waits up to 600 seconds for the model's answer — enough even for a local model (llama.cpp) with a long system prompt.

### TTS settings

| Parameter | Description |
|----------|----------|
| **Engine** | `xtts`, `piper` or `openvoice` |
| **Voice** | The persona's voice (chosen from the list of personas) |
| **Preset** | Optional TTS preset |

### Rate Limiting

| Parameter | Description | Default |
|----------|----------|--------------|
| **Rate Limit Count** | Maximum messages per period | empty — no limit |
| **Rate Limit Hours** | Period in hours | empty — no limit |

### Sessions

- List of active user sessions
- User ID, username, number of messages
- **"Clear all sessions"** button

### Action buttons (Buttons)

Action buttons let you switch the **conversation mode** inside the bot:

| Field | Description |
|------|----------|
| **Label** | Button text |
| **Icon** | Emoji icon |
| **LLM Backend** | Backend override (optional) |
| **System Prompt** | Prompt override (optional) |
| **LLM Params** | Parameter override (optional) |
| **Order** | Display order (drag & drop) |

When a user presses a button, the bot switches "mode" — all subsequent answers use the button's settings instead of the defaults.

### Sales funnel (Sales)

A multi-section tab for setting up sales:

#### Quiz

Questions with answer options, shown as inline buttons:

```json
{
  "question_key": "budget_q1",
  "text": "Какой ваш бюджет?",
  "order": 1,
  "options": [
    {"label": "До 100k", "value": "low", "icon": "📉"},
    {"label": "100k-500k", "value": "medium", "icon": "📊"},
    {"label": "500k+", "value": "high", "icon": "📈"}
  ]
}
```

#### Segments

Matching rules on quiz answers → assignment of an agent prompt:

| Field | Description |
|------|----------|
| **Segment Key** | Unique key |
| **Path** | `diy`, `basic`, `custom`, `qualified`, `unqualified`, `needs_analysis` |
| **Match Rules** | JSON rules: `{"budget_q1": "high", "timeline_q2": "immediate"}` |
| **Agent Prompt** | Reference to an agent prompt |

#### Agent prompts (Prompts)

System prompts for each segment, with parameters:
- `system_prompt` — the prompt for the LLM
- `temperature`, `max_tokens` — generation parameters

#### Additional

- **Follow-up rules** — automatic messages after N hours
- **Testimonials** — social proof (text, author, rating)
- **A/B tests** — testing prompt variants
- **Statistics** — subscribers, funnel events

### Payments

| Parameter | Description |
|----------|----------|
| **Payment Enabled** | Enable payments |
| **Telegram Stars** | Built-in Stars payments |
| **YooKassa Token** | Provider Token for YooKassa |
| **Products** | Array of products: `title`, `price_rub`, `price_stars` |
| **Success Message** | Message after payment |

#### YooMoney OAuth2

1. Enter `client_id` and `client_secret`
2. Click **"Authorize YooMoney"** → OAuth authorization in a popup
3. After connecting, the wallet number is shown
4. The **"Disconnect"** button revokes the token

## Managing a bot

### Start / Stop

| Button | Action | Effect on auto_start |
|--------|----------|---------------------|
| **Start** | Start the subprocess | `auto_start = true` |
| **Stop** | Stop (SIGTERM → 5s → SIGKILL) | `auto_start = false` |
| **Restart** | Stop + Start | No change |

### Auto-Start

Bots with `auto_start = true` **start automatically** when the orchestrator starts. The flag is set on the first start and cleared on stop.

### Process Watcher and Auto-Restart

The periodic task `bot-process-watcher` (every 30s) detects finished bot processes and, via the EventBus:
1. **Logs** — a `process_died` event in the [[audit log|Audit]] (channel, exit_code, uptime)
2. **Restarts** — automatically on a crash (exit_code ≠ 0) with exponential backoff:
   - 3 attempts: 10s → 20s → 30s
   - The restart counter resets after stable operation for >60s
   - After the attempts run out — audit only, status "failed"
3. **Skips** — a graceful stop (exit_code = 0) is not restarted

More about the events: [[Audit#process_died]]

### Logs

- View the last 100 lines of the bot log
- Log file: `logs/telegram_bot_{instance_id}.log`

## Subprocess architecture

```
POST /admin/telegram/instances/{id}/start
  → MultiBotManager.start_bot(id)
    → Spawns: python -m telegram_bot
    → ENV: BOT_INSTANCE_ID={id}, BOT_INTERNAL_TOKEN={jwt}
    → Logs: logs/telegram_bot_{id}.log
```

Inside the subprocess:
1. `TelegramBotService` loads its config through the orchestrator API
2. Registers handlers and middleware (including `UserTrackerMiddleware`)
3. Starts polling

### UserTracker (automatic subscriber registration)

The `telegram_bot/middleware/user_tracker.py` middleware registers users automatically when they first contact the bot:

- On every incoming message it checks whether the `user_id` is registered as a subscriber
- If not, it sends `POST /admin/telegram/instances/{instance_id}/register-user` to the orchestrator
- Anyone who unsubscribed with the **«Unsubscribe from news»** button is not subscribed again
- Saves `telegram_user_id`, `username`, `first_name` to the `bot_subscribers` table
- Caches known users in memory to avoid extra requests
- Works transparently — does not block message handling on errors

### LLM config priority

When answering a message, the LLM config is chosen by priority:

1. **Action Button** — if the user pressed an action button
2. **Funnel segment** — if the user went through the quiz and landed in a segment
3. **Bot default** — the instance's `system_prompt` + `llm_backend` (with no prompt of its own — the selected persona's prompt)

## Bot commands

| Command | Description |
|---------|----------|
| `/start` | Greeting + quiz (if configured) |
| `/help` | List of commands (in sales funnel mode) |
| `/new` | Reset the context (new session) |
| `/model` | Choose a model |
| `/menu` | Return to the sales funnel menu |
| `/chat` | Leave the funnel for the AI chat |
| `/tz` | Quiz for drafting a requirements spec |
| `/news` | Project news |
| `/broadcast` | Manual news broadcast (bot admins only) |

## Payment flows

| Method | Currency | Description |
|-------|--------|----------|
| **Telegram Stars** | XTR | Built-in Telegram payments |
| **YooKassa** | RUB | Invoice via the Telegram Payments API |
| **YooMoney** | RUB | Inline button → Quickpay URL → webhook |

## API endpoints

### Multi-instance

| Method | Endpoint | Description |
|-------|----------|----------|
| GET | `/admin/telegram/instances` | List all instances |
| POST | `/admin/telegram/instances` | Create an instance |
| GET | `/admin/telegram/instances/{id}` | Instance config |
| PUT | `/admin/telegram/instances/{id}` | Update an instance |
| DELETE | `/admin/telegram/instances/{id}` | Delete an instance |
| POST | `/admin/telegram/instances/{id}/start` | Start the bot |
| POST | `/admin/telegram/instances/{id}/stop` | Stop the bot |
| POST | `/admin/telegram/instances/{id}/restart` | Restart the bot |
| GET | `/admin/telegram/instances/{id}/status` | Status + session count |
| GET | `/admin/telegram/instances/{id}/sessions` | List of sessions |
| DELETE | `/admin/telegram/instances/{id}/sessions` | Clear sessions |
| GET | `/admin/telegram/instances/{id}/logs` | Last N log lines |
| GET | `/admin/telegram/instances/{id}/payments` | Payment history |
| GET | `/admin/telegram/instances/{id}/payments/stats` | Revenue statistics |
| GET/POST | `/admin/telegram/instances/{id}/shares` | Shared access to the bot (view / edit) |
| PUT/DELETE | `/admin/telegram/instances/{id}/shares/{user_id}` | Change / remove a user's access |

### Sales funnel

| Method | Endpoint | Description |
|-------|----------|----------|
| GET/POST/PUT/DELETE | `.../prompts` | Agent prompts |
| GET/POST/PUT/DELETE | `.../quiz` | Quiz questions |
| GET/POST/PUT/DELETE | `.../segments` | Segments |
| GET/POST/PUT/DELETE | `.../followups` | Follow-up rules |
| GET/POST/PUT/DELETE | `.../testimonials` | Testimonials |

### YooMoney

| Method | Endpoint | Description |
|-------|----------|----------|
| GET | `.../yoomoney/auth-url` | OAuth URL |
| GET | `.../yoomoney/callback` | OAuth callback |
| GET | `.../yoomoney/status` | Wallet status |
| POST | `.../yoomoney/disconnect` | Disconnect the wallet |

## RBAC

- **Admin** — sees and manages all bots in the workspace
- **User/Web** — only their own bots (`owner_id`) and bots shared with them («Share»)
- **Guest** — read-only

All CRUD endpoints and action endpoints (start/stop/restart/logs/sessions) are filtered by `workspace_id` from the JWT. System methods (`get_auto_start_instances`, `get_instance_with_token`) and public endpoints (payments, bot session registration, YooMoney callback) are not filtered — they work without a JWT context.

---

← [[Widget]] | [[WhatsApp]] →
