<!--
source: f83910fcf058
name: WhatsApp Bots
title: AI WhatsApp Bot: Cloud API or a Phone via QR — Sekretar24
description: An AI WhatsApp bot for business: connect via Meta Cloud API or a regular phone by QR code, custom answer settings, quotes from the catalog approved by a manager.
-->
# WhatsApp Bots

> ⭐ **Quotes from a WhatsApp dialogue.** A client asks for a commercial quote — the assistant drafts it from the catalog on its own, and a manager approves it with the command «ок 18» from the service WhatsApp number or with a button in Telegram. Details: [[KP]].

Managing multi-instance WhatsApp bots with independent AI, TTS and sales funnel settings. **Two connection methods** are supported:

| Method | `provider` | What you need | For whom |
|--------|-----------|-----------|------|
| **Meta Cloud API** | `cloud` | A number enrolled in the WhatsApp Business API, a Meta app, a public HTTPS webhook | The official path, templates, broadcasts |
| **Self-hosted provider (QR)** | `bridge` | A regular phone with WhatsApp — linked by QR, like WhatsApp Web | A quick start without Meta and without paid intermediaries |

The second option is [our own bridge](#self-hosted-provider--linking-a-phone-by-qr) on our host; it replaces third-party services such as Wazzup / Green API / Radist. Conversations are not passed to a third party.

## Screenshot

<!-- Insert a screenshot of the WhatsApp page -->
![WhatsApp](images/whatsapp.png)

## Concept

The system supports **several WhatsApp bots at the same time**. Each bot:
- Runs as a **separate Python subprocess** (like Telegram bots)
- Uses the **WhatsApp Cloud API** (Meta Business Platform) or a self-hosted provider (phone via QR)
- Has its own LLM backend, knowledge base and system prompt
- Can turn on the Sekretar24 sales funnel (quiz, segments, FAQ) — off by default
- Supports interactive messages (quick reply, list messages)
- Is managed (start/stop/restart) from the admin panel

## Self-hosted provider — linking a phone by QR

An option without Meta and without intermediaries. The `services/whatsapp-bridge/` service (Node + [Baileys](https://github.com/WhiskeySockets/Baileys)) keeps the connection to the phone over the multi-device protocol — exactly like WhatsApp Web — and gives the bot plain REST + webhooks.

```
phone ──QR──► whatsapp-bridge (:8005) ──webhook──► whatsapp_bot (:8003)
                     ▲                                    │
                     └────────── REST: sending ───────────┘
```

### Starting the bridge

```bash
# Docker (credentials in a volume — otherwise a new QR is needed after every restart)
docker compose --profile whatsapp-bridge up -d

# or locally
cd services/whatsapp-bridge
npm install
WHATSAPP_BRIDGE_TOKEN=$(openssl rand -hex 24) npm start
```

Put the same token into the project's `.env`:

```bash
WHATSAPP_BRIDGE_TOKEN=<the same token>     # shared secret; webhooks are signed with it too
WHATSAPP_BRIDGE_URL=http://127.0.0.1:8005  # where the bridge lives
WHATSAPP_BRIDGE_CALLBACK_HOST=127.0.0.1    # where the bridge calls back with incoming messages
```

**Server in Russia.** WhatsApp servers can't be reached from Russian clouds (Yandex Cloud, for example): media doesn't download, and the connection gets through only some of the time. Give the bridge an HTTP proxy with an exit abroad in its environment (for systemd that is `/etc/ai-secretary-whatsapp-bridge.env`):

```bash
WHATSAPP_PROXY_URL=http://127.0.0.1:10809
```

The WhatsApp connection and media go through the proxy. Incoming messages still reach the bot directly. Keep the exit country fixed: if the session keeps switching countries, WhatsApp may unlink the phone.

### Linking the phone

1. Create an instance and in the **"Connection method"** field select **"Self-hosted (phone via QR)"**
2. Click **"Link phone"** in the instance header
3. On the phone: **Settings → Linked devices → Link a device**
4. Point the camera at the QR code in the dialog

Instead of the QR you can choose **"By phone number"**: enter the number with the country code, click **"Get code"**, and on the phone in "Link a device" choose "Link with phone number instead" and enter the 8-character code shown.

The link status is shown in the same place: `Not started` → `Connecting…` → `Waiting for scan` (or `Waiting for the code`) → `Connected`. Credentials are saved on disk, so after a restart the bridge reconnects silently, without a new QR. The **"Unlink phone"** button erases the credentials — the next connection will require scanning again.

### How it differs from the Cloud API

| What | Cloud API | Self-hosted provider |
|-----|-----------|----------------|
| Buttons and lists | Native interactive elements | **Emulated** with numbered text; a reply of "2" or the item's name is recognized automatically |
| Templates, 24-hour window | Yes | No — the linked phone simply sends messages |
| Group chats | — | Ignored, so the assistant does not jump into every group on the phone |
| Voice messages and photos | Not processed yet | Downloaded by the bridge but not yet wired into STT — the bot asks the user to type (a photo caption is handled as text) |
| Protocol status | Official | Unofficial (as with all QR providers) |

The sales funnel, FAQ navigation and the LLM router work **the same way** on both providers: `BridgeClient` implements the same interface as the Cloud client.

### Important to know

- **A separate SIM card for production.** The protocol is unofficial: a number that behaves like a mass sender can be banned. Keep the assistant reactive (it answers incoming messages), don't turn it into a broadcaster.
- **One phone — one session.** If you open WhatsApp Web from the same account, our connection may be pushed out; the bridge detects this and stays off instead of taking the slot back.
- **A volume for credentials is mandatory** in Docker, otherwise every restart = a new QR.
- **Old messages get no reply.** After reconnecting, WhatsApp delivers the messages that piled up; the bot skips those older than 10 minutes (the threshold is `WHATSAPP_MAX_MESSAGE_AGE` in seconds, `0` turns it off).

### Bridge API

All routes except `/health` require the `X-Bridge-Token` header.

| Method | Path | Purpose |
|-------|------|-----------|
| GET | `/health` | Liveness + state of all sessions |
| POST | `/sessions/:id/start` | Open the socket, body `{webhook_url, pairing_phone?}` (`pairing_phone` — link by code instead of QR) |
| GET | `/sessions/:id` | State + QR (data URL, while linking is in progress) |
| POST | `/sessions/:id/stop` | Close the socket, keep the credentials |
| POST | `/sessions/:id/logout` | Unlink the phone and erase the credentials |
| POST | `/sessions/:id/messages` | Send text and media |
| POST | `/sessions/:id/read` | Blue checkmarks |
| POST | `/sessions/:id/presence` | "Typing" indicator |
| GET | `/sessions/:id/media/:messageId` | Download an attachment from an incoming message |

Incoming messages go to the bot at `POST /bridge/webhook` with the signature `X-Bridge-Signature: sha256=<hex>` (HMAC-SHA256 over the raw body), 3 retries with backoff. A dead consumer does not bring down the WhatsApp socket.

Details: `services/whatsapp-bridge/README.md`.

## Initial setup (Cloud API)

### Step 1: Create an app in Meta

1. Sign up at [Meta for Developers](https://developers.facebook.com/)
2. Create a Business App → add the **WhatsApp** product
3. Get the **Phone Number ID** and the **WhatsApp Business Account ID (WABA ID)**
4. Generate a **Permanent Access Token** (System User → Generate Token)
5. Set a **Verify Token** (an arbitrary string for webhook verification)
6. Copy the **App Secret** from the app settings

### Step 2: Configure the webhook

WhatsApp requires a public HTTPS URL for the webhook:

1. Use ngrok or Cloudflare Tunnel:
   ```bash
   ngrok http 8003  # the bot's webhook port
   ```
2. In the Meta Developer Portal → WhatsApp → Configuration:
   - Callback URL: `https://your-tunnel.ngrok.io/webhook`
   - Verify Token: the same as in the bot settings
   - Subscribe to: `messages`

## Reply approval

For any WhatsApp number you can enable a mode in which the assistant does not reply to the client on its own: replies pile up in a queue on the CRM page → **Approval** tab, and the client immediately gets only an auto-reply confirming receipt. In the **Monitoring** tab on the same page you can see whether the bot is running, whether the phone is online and whether there are unanswered dialogues. The **Clients** tab shows client cards — what the assistant remembers about each number between conversations. More: [[CRM]].

## Bot list

The left panel shows all instances:

| Element | Description |
|---------|----------|
| **Indicator** | Green = running, gray = stopped |
| **Name** | Bot name |
| **Enabled** | Whether the bot is enabled |
| **Actions** | Start / Stop / Restart / Delete |

## Creating a bot

1. Click **"Add bot"** in the admin panel
2. Enter a name
3. Fill in the WhatsApp Cloud API details (see above)
4. Configure the AI parameters
5. Click **"Save"**

A slug ID is generated from the name automatically (for example, `"Support Bot"` → `support-bot`).

## Bot settings

The configuration is organized into tabs:

### General (Settings)

| Parameter | Description |
|----------|----------|
| **Name** | Display name of the instance |
| **Connection method** | `cloud` (Meta Cloud API) or `bridge` (self-hosted provider, phone via QR) |
| **Bridge URL** | Only for `bridge`. Empty — taken from `WHATSAPP_BRIDGE_URL` |
| **Phone Number ID** | Phone number ID from Meta Business |
| **WABA ID** | WhatsApp Business Account ID |
| **Access Token** | Permanent access token (masked) |
| **Verify Token** | Webhook verification token |
| **App Secret** | App secret for verifying the webhook signature |
| **Webhook Port** | Port for receiving webhooks (default: 8003) |
| **Enabled** | Enable/disable the bot |

### AI settings

| Parameter | Description |
|----------|----------|
| **LLM Backend** | `vllm` or `cloud:{provider_id}` |
| **Knowledge Base** | `All documents`, `Selected` (the checked collections) or `Disabled` |
| **System Prompt** | Custom system prompt |
| **AI Secretary sales funnel** | Only for your own marketing numbers: a greeting with a product presentation, a quiz and an FAQ about the platform. Must be off for a client's bot (off by default) |

### TTS settings

| Parameter | Description |
|----------|----------|
| **TTS Enabled** | Enable voice replies |
| **Engine** | `xtts`, `piper` or `openvoice` |
| **Voice** | Voice ID (`anna`, `marina`) |
| **Preset** | Optional TTS preset |

With TTS enabled, the bot sends audio messages along with text replies.

### Access control

| Parameter | Description |
|----------|----------|
| **Allowed Phones** | List of allowed phone numbers (empty = everyone is allowed) |
| **Blocked Phones** | List of blocked numbers |

### Rate Limiting

| Parameter | Description | Default |
|----------|----------|--------------|
| **Rate Limit Count** | Maximum messages per period | empty — no limit |
| **Rate Limit Hours** | Period in hours | empty — no limit |

## Sales funnel

The WhatsApp bot supports a full sales funnel, similar to Telegram. It is turned on with the **"AI Secretary sales funnel"** checkbox in the bot settings; when the checkbox is off, greetings and all other messages go to the LLM:

### Interactive messages

WhatsApp uses two types of interactive elements:

| Type | Limits | Use |
|-----|-------------|---------------|
| **Quick Reply** | ≤3 buttons, title ≤20 characters | Simple yes/no answers, navigation |
| **List Message** | ≤10 sections, ≤10 rows | Quiz questions, catalogs, FAQ sections |

**The self-hosted provider has no interactive elements** — the linked phone cannot render them. The menu is sent as numbered text, and the user's reply ("2", "2)", or the item's name itself) is mapped back to the same `reply_id`, so the funnel and FAQ work unchanged. A number outside the menu range (for example "need 5 pieces") is deliberately treated as a regular message, not a button press. The 3-button limit does not apply here either — the whole list is printed.

### Quiz and segmentation

- Quiz questions are shown as **list messages**
- Segmentation (DIY/Basic/Custom) is imported from the Telegram module (`telegram_bot.sales.segments`)
- The `determine_segment()`, `GPU_AUDIT`, `calculate_quote()` logic is shared, with no duplication

### Segment paths

| Segment | Description |
|---------|----------|
| **DIY** | GPU audit, link to GitHub |
| **Basic** | Value presentation, demo, checkout |
| **Custom** | 5-step discovery, cost estimate, alternatives |

### Payments

WhatsApp does not support built-in payments (like Telegram Stars), so:
- YooMoney: a payment link in the message text
- Contact details for reaching a manager

### FAQ

The FAQ sections are identical to Telegram:
- **Product** (5 questions): `what_is`, `offline`, `security`, `vs_cloud`, `cloud_models`
- **Installation** (3 questions): `hardware`, `install`, `integrations`
- **Pricing and support** (3 questions): `price`, `support`, `free_trial`

Navigation: `faq:cat_*` → section, `faq:{key}` → answer, `faq:back_*` → back to the section.

### WhatsApp specifics

| Limitation | Solution |
|-------------|---------|
| No URL buttons | Links in the message text |
| No message editing | A new message for every interaction |
| List = single-select | Sequential selection with "More"/"Done" buttons |
| `*bold*` instead of `**bold**` | Adapted text templates |

## Managing the bot

### Start / Stop

| Button | Action | Effect on auto_start |
|--------|----------|---------------------|
| **Start** | Start the subprocess | `auto_start = true` |
| **Stop** | Stop (SIGTERM → 5s → SIGKILL) | `auto_start = false` |
| **Restart** | Stop + Start | No change |

### Auto-Start

Bots with `auto_start = true` **start automatically** when the orchestrator starts. The flag is set on the first start and cleared on stop.

### Process Watcher and Auto-Restart

The periodic `bot-process-watcher` task (every 30s) detects finished bot processes and, via the EventBus:
1. **Logs** — a `process_died` event in the [[Audit|audit log]] (channel, exit_code, uptime)
2. **Restarts** — automatically on a crash (exit_code ≠ 0) with exponential backoff:
   - 3 attempts: 10s → 20s → 30s
   - The restart counter resets after stable operation for >60s
   - Once the attempts are exhausted — audit only, status "failed"
3. **Skips** — a graceful stop (exit_code = 0) is not restarted

More about events: [[Audit#process_died]]

### Logs

- View the last 100 lines of the bot log
- Log file: `logs/whatsapp_bot_{instance_id}.log`

## Subprocess architecture

```
POST /admin/whatsapp/instances/{id}/start
  → WhatsAppManager.start_bot(id)
    → Spawns: python -m whatsapp_bot
    → ENV: WA_INSTANCE_ID={id}, WA_INTERNAL_TOKEN={jwt}
    → Logs: logs/whatsapp_bot_{id}.log
```

Inside the subprocess:
1. The bot loads its config through the orchestrator API (using `WA_INTERNAL_TOKEN`)
2. Starts a webhook server on the specified port
3. Receives incoming messages from the WhatsApp Cloud API
4. Routes them: greetings → funnel, FAQ → answers, everything else → LLM

### Message handling

```
Incoming webhook → Signature verification (X-Hub-Signature-256)
  → Text message:
    0. Manager command (for example, approving a quote) → reply without the assistant
    1. Greeting check (9 trigger words) → Welcome buttons (only with the funnel on)
    2. funnel_state check (free input: custom_step_1, diy_gpu_custom)
    3. Fallback → LLM via the orchestrator API
  → Interactive reply:
    → Routing by prefix:action format:
      sales:* → handlers/sales/router.py
      faq:*   → FAQ navigation
      tz:*    → TZ generator
      nav:*   → General navigation
```

### Funnel database

Each WhatsApp bot stores its funnel data in a separate SQLite DB:
- File: `data/wa_sales_{instance_id}.db`
- Tables: `users`, `events`, `custom_discovery`
- User key: phone number (TEXT)
- A `funnel_state` column for tracking the free-input state

## API endpoints

### Instance management

| Method | Endpoint | Description |
|-------|----------|----------|
| GET | `/admin/whatsapp/instances` | List all instances |
| POST | `/admin/whatsapp/instances` | Create an instance |
| GET | `/admin/whatsapp/instances/{id}` | Instance config |
| PUT | `/admin/whatsapp/instances/{id}` | Update an instance |
| DELETE | `/admin/whatsapp/instances/{id}` | Delete an instance |
| POST | `/admin/whatsapp/instances/{id}/start` | Start the bot |
| POST | `/admin/whatsapp/instances/{id}/stop` | Stop the bot |
| POST | `/admin/whatsapp/instances/{id}/restart` | Restart the bot |
| GET | `/admin/whatsapp/instances/{id}/status` | Bot status |
| GET | `/admin/whatsapp/instances/{id}/logs` | Last N log lines |
| GET/POST | `/admin/whatsapp/instances/{id}/shares` | Shared access to the bot (view / edit) |
| PUT/DELETE | `/admin/whatsapp/instances/{id}/shares/{user_id}` | Change / remove a user's access |

### Self-hosted provider: linking a phone

| Method | Endpoint | Description |
|-------|----------|----------|
| POST | `/admin/whatsapp/instances/{id}/bridge/start` | Open a session, return the QR (or a code if `pairing_phone` is passed in the body) |
| GET | `/admin/whatsapp/instances/{id}/bridge/status` | Link state + QR |
| POST | `/admin/whatsapp/instances/{id}/bridge/stop` | Close the socket, keep the credentials |
| POST | `/admin/whatsapp/instances/{id}/bridge/logout` | Unlink the phone, erase the credentials |

These require `channels:edit` (except `status` — `channels:view`). If the bridge is not running, the endpoints respond with 503 and the address where they looked for it.

### Webhook (public)

| Method | Endpoint | Description |
|-------|----------|----------|
| GET | `/webhook` (on webhook_port) | Webhook verification (challenge) |
| POST | `/webhook` (on webhook_port) | Receiving incoming messages |

## RBAC

- **Admin** — sees and manages all bots in the workspace
- **User/Web** — only their own bots (`owner_id`) and bots shared with them ("Share")
- **Guest** — read only

All CRUD endpoints and action endpoints (start/stop/restart/status/logs) are filtered by `workspace_id` from the JWT. System methods (`get_auto_start_instances`, `get_instance_with_token`) are not filtered — they work without a JWT context.

## Migration

```bash
python scripts/migrate_whatsapp.py           # creates the whatsapp_instances table
python scripts/migrate_whatsapp_provider.py  # adds provider / bridge_url / bridge_token
python scripts/migrate_whatsapp_sales_funnel.py  # adds sales_funnel_enabled (funnel off)
```

The second migration is idempotent and pins all existing instances to `provider='cloud'` — the transport under a running bot does not change.

---

← [[Telegram]] | [[GSM]] →
