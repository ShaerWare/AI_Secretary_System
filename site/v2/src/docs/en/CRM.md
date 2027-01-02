<!--
source: 0c0cdca9f850
name: CRM and amoCRM
title: AI secretary integration with amoCRM — Sekretar24
description: amoCRM v4 integration via OAuth2: syncing contacts, leads and tasks, automatic deal creation, an approval queue for replies and quotes from chats.
-->
# CRM (amoCRM)

> ⭐ **Quotes straight from the messenger.** The CRM tabs «Offers» and «Approval» hold the commercial quotes the assistant builds from conversations on its own; you can approve them here, with a button in Telegram or with a command in WhatsApp. Details: [[KP]].

Integration with the amoCRM v4 API: OAuth2 authentication, syncing of contacts, leads and tasks, automatic deal creation.

## Screenshot

<!-- Insert a screenshot of the CRM page -->
![CRM](images/crm.png)

## Concept

Integration with the **amoCRM v4 API** via OAuth2 with automatic token refresh. The system provides:

- **Two-way sync**: importing contacts and leads from amoCRM → exporting data from the bot to the CRM
- **Automatic deal creation**: when someone writes via the widget or WhatsApp
- **Webhook integration**: receiving events from amoCRM (contact, deal and task updates)
- **Pipeline management**: choosing the pipeline and status for new leads
- **Docker/VPN proxy**: proxy support for running from a container

## The CRM page

The integration is managed through `CrmView.vue` with 8 tabs: **Approval** (the assistant's reply queue, opens first), **Offers** (commercial quotes), **Clients** (what the assistant remembers about clients), **Monitoring** (channel health), **Settings**, **Kanban** (the deal board), **Deals** (the deal table), **Inbox** (messages). «Approval», «Offers», «Clients», «Monitoring» and «Settings» are available even without a connected amoCRM; «Kanban», «Deals» and «Inbox» appear once it is connected.

---

### Tab: Approval (reply queue)

The assistant does not reply to a client on its own until a human approves the reply.

**Mode per channel.** A mode is chosen for each WhatsApp number:
- **Send immediately** (`auto`, the default): as before, the reply goes out right away.
- **Approval** (`approval`): the assistant's reply goes into the queue, and the client immediately gets only an **acknowledgement** («Hello! We have received your message, a manager will reply shortly.»). You can set your own acknowledgement text, without prices, goods, terms or promises. It is sent once per burst of messages (at most once every 30 minutes per number).

The mode switches immediately, without restarting the bot.

**Queue.** A card shows what the client wrote and the assistant's reply. Actions:
- **Send**: the reply goes to the client in WhatsApp.
- **Edit → Send with edits**: the corrected text goes out; the original draft stays visible under a spoiler.
- **Reject**: the client gets nothing.
- **Delete**: remove the entry from the queue (`sales:manage` only).

Filters: pending / failed / sent / rejected / all.

Details:
- After an edit or a rejection, the dialogue history is rewritten to match what the client actually received, so the assistant does not "remember" a draft the client never saw.
- The note in the amoCRM deal is written with the sent text, not the draft.
- If delivery failed (the phone is off), the entry goes to «Failed» with the reason, and it can be sent again. A double click will not send the reply twice.
- If the bot could not reach the orchestrator, it follows the last known mode: in approval mode it sends nothing.

For now only WhatsApp goes through the queue; Telegram and the widget are monitoring only.

### Tab: Offers (commercial quotes)

The secretary can make quotes itself: enter the company name in «Offer settings» and it creates the number, the PDF and the client link ([details](KP)). If the company has a PIM ([ar-gs.ru](https://ar-gs.ru)), quotes live there: the number, the PDF and the link for the client are there. The secretary handles what PIM does not: who approved the quote, how it reached the client and what to do while the client is silent or the validity period runs out. The connection is set by the `ARGS_PIM_API_KEY` key in `.env` (the key is issued in PIM: Settings → API).

**Draft.** When a client asks for a quote in WhatsApp, Telegram, the website chat or by email ("send me a quote", "issue an invoice"), the assistant reads the conversation, finds the items in the catalog with prices and creates a **draft**. Items without an exact match or without a price do not go into the quote: the manager sees them in a separate «Not included in the quote» list. A quote can also be created by hand: the **New offer** button; items are entered manually or built from a dialogue by session ID.

**Approval.** Nothing goes to the client without a human. A quote from a dialogue appears both here and on the «Approval» tab, marked «Offer 00XX». Approving it in either place is the same action. The quote link is inserted at the moment of sending, and an expired quote cannot be sent. Ways to send: back where the client asked for it (WhatsApp, Telegram, website chat, a reply to the letter; via the queue), an email (PDF attached) or a link the manager sends on their own.

**Actions:** edit the text and the sending method, change the validity period, reject, mark as «accepted by client» or «lost», **reissue** with a new validity period and prices recalculated from the catalog, open the PDF or the quote in PIM, view the history. Filters: awaiting approval / with the client / expired / failed / accepted / closed.

**Validity period.** Options of 1, 2 and 3 days, 3 by default (changed in the tab settings). "N days" means: until today's date + N inclusive, Kazakhstan time. An expired quote is never silently extended: it has to be reissued, because prices and stock may have changed.

**Timers** (checked every 10 minutes; rules can be added, changed and turned off):

| Default timer | When | What it does |
|---|---|---|
| Draft awaiting approval | 2 h after creation | notifies the manager |
| Client has not opened the quote | 12 h after sending | notifies the manager |
| Opened, no reply | 12 h after viewing | prepares a message to the client |
| Validity is ending | 6 h before the end of validity | prepares a reminder to the client |
| Quote expired | right after validity ends | "recalculate and reissue" |
| Close as lost | 72 h after validity ends | sets the «lost» status |

Timer messages to the client also wait for approval in the queue. Notifications to the manager are collected in the «Needs attention» block and duplicated to Telegram.

**Sync with PIM.** The «sent / viewed / accepted» statuses are pulled from PIM. Quotes created manually right in PIM also appear on the tab (for the last 30 days), and the timers watch them. If a manager sent a quote from PIM themselves, the copy in the queue is withdrawn: a quote will never go out twice.

**Quotes in the messenger.** A notification about a new draft arrives in Telegram and on the service WhatsApp numbers (tab settings: «WhatsApp numbers for notifications» and the sender number) and contains the quote itself: what the client asks for, what the assistant picked (with how the client named each item), what was not included in the quote and the text that will go to the client. You can act right from there:

- **Telegram**: the «✅ Send», «✏️ Edit text», «❌ Cancel» buttons. To edit, the bot asks you to reply to its message with the new text and sends back an updated card.
- **WhatsApp**: with a digit from the menu under the card: «1» sends, «2» edits the text (the next message becomes the new text, «0» keeps the old one), «3» does not send. Commands also work: «ок 18» (send), «текст 18: …» (replace the text without sending), «отмена 18», «18» or «кп 18» (show the card), «кп» (what is awaiting approval). "18" is the quote number without leading zeros; if there is only one draft, you can leave the number out.

These are the same actions as on the tab, and a human still approves every send to the client. Messages from the service numbers are not passed to the assistant, so the director won't get a consultation as if they were a client.

The methods missing from the PIM API (extending without changing the number, the «lost» status, deleting a draft, notifications) are described for the PIM developer in [`docs/pim-api-for-kp.md`](https://github.com/ShaerWare/AI_Secretary_System/blob/main/docs/pim-api-for-kp.md). The secretary will start using these methods by itself as soon as they appear.


### Tab: Catalog (products and prices from Excel)

Upload a price list, and the assistant will answer about your products and draft quotes from them.

1. Click **Upload price list** and choose an XLSX, XLS or CSV file (up to 20 MB). Use your retail price list: clients will see its prices.
2. Check the columns: article, name, price, stock, unit. The secretary detects them itself; a mistake can be corrected in the list above the column. If the header row was detected incorrectly, click the number of the right row.
3. Choose the currency. If the prices in the file do not include VAT, enter the percentage to add.
4. Click **Import**. The report shows what has no price or stock and which rows were skipped.
5. Click **Try it**: see what the assistant will find and build a trial quote. No document is created.
6. Connect the catalog to a channel: in the settings of a bot, widget, WhatsApp or mailbox choose the «Selected» mode and the collection «Каталог: …».
7. To prepare quotes, fill in the company name and currency in «Offers → Offer settings».

Good to know:

- An item without a price does not go into a quote; the assistant will offer to check it with a manager.
- If the stock is not given, the assistant says "availability to be confirmed", not "in stock".
- The currency of the catalog and of the quote must match; there is no conversion by exchange rate.
- **Update file** replaces the whole catalog: items missing from the new file disappear. Channels stay connected.

### Tab: Clients (the assistant's memory)

The assistant in WhatsApp no longer starts every conversation from scratch. When a dialogue goes quiet (for 30 minutes by default), it adds what it has learned to the **client card**: who this is, the company and city, what they asked about, what they were offered, what was agreed and what remains open. In the next conversation the card goes into the assistant's context together with the **manager's notes** and the current list of this client's quotes (number, status, validity). The card is tied to the client's number, not to a specific dialogue, so it survives a bot restart too.

**Prices and stock never go into the card**: lines with amounts and "in stock" are removed automatically, even if you type them in by hand. The assistant takes prices only from a fresh catalog search.

**Turning it on.** Separately for each WhatsApp channel, with a checkbox in the top block of the tab; the pause after which a dialogue counts as finished is set there too. Off by default. No bot restart is needed.

**Card actions:** edit the name, the card text and the manager's notes (the assistant sees the notes but never rewrites them), **Update from dialogue** to add new messages right away without waiting for the pause, and **delete**, after which the assistant forgets the client completely while the dialogues themselves stay. Search works by name, number and card text.

### Tab: Monitoring

A summary of channel health, updated every 30 seconds:
- **Overall status** and a list of problems (bot not running, phone offline, unanswered dialogues, overdue queue, undelivered replies, amoCRM not connected).
- **Queue**: how many are awaiting approval, the age of the oldest, how many were not delivered and how many were sent today.
- **For each WhatsApp number**: whether the bot is running, the phone connection (QR bridge), the last incoming message and the last reply, the number of dialogues in 72 hours and **unanswered dialogues**, where the client wrote and there has been no reply for longer than the threshold. This catches the case where the phone is "online" but the bot is silent.
- **Telegram and the widget**: last incoming message/reply, unanswered dialogues.
- **amoCRM**: whether it is connected and whether leads are created automatically.
- **Alert thresholds**: after how many minutes an unanswered dialogue counts as a problem (10 by default) and a reply in the queue counts as overdue (30).

API: `GET /admin/outbound/monitor`, `GET /admin/outbound/messages?status=`, `PUT /admin/outbound/messages/{id}`, `POST /admin/outbound/messages/{id}/approve` (`{"text": "..."}` is an optional edit), `POST /admin/outbound/messages/{id}/reject`, `DELETE /admin/outbound/messages/{id}`, `GET/PUT /admin/outbound/settings`. Permissions: viewing requires `sales:view`, actions `sales:edit`, settings and deletion `sales:manage`.

---

### Tab: Kanban (deal board)

A visual deal board in the Trello/Kanban style (`CrmKanban.vue`):

| Feature | Description |
|---------|----------|
| **Pipeline selection** | A drop-down list of all pipelines from amoCRM |
| **Columns by status** | Horizontal columns, each one matching a pipeline status |
| **Drag & Drop** | Dragging deals between statuses via `vuedraggable@next` (SortableJS) |
| **Resizable columns** | Drag the divider between columns; the width is saved in localStorage |
| **Collapsing columns** | The ChevronLeft button in the header collapses a column into a narrow vertical strip (48px) with a colored dot, a counter and a vertical title. Clicking the collapsed strip expands it again. The state is saved in localStorage (`crm-kanban-collapsed`). Resize dividers are hidden between collapsed columns |
| **Width reset** | The ↺ button resets all columns to the default width (288px) |
| **Horizontal scrolling** | Horizontal drag-to-scroll |
| **Lazy loading** | Cards load in batches of 30; an IntersectionObserver automatically loads more as you scroll |
| **Unsorted deals** | Loaded automatically into the first column of the pipeline (the «Unsorted» status) |
| **Auto-refresh** | Every 30 seconds |
| **Deal card** | Title, amount, responsible user, contact |

### Tab: Deals (deal table)

A table view of all deals (`CrmDeals.vue`):

| Feature | Description |
|---------|----------|
| **Search** | Filtering deals by title |
| **Pagination** | «Back/forward» buttons in the toolbar (between the search and the «Create» button) |
| **Deal details** | A modal window: contacts, notes, tags |
| **Creating a deal** | A dialog with fields: title, amount, pipeline, status, contact |

### Tab: Inbox (unified dialogue hub)

A unified inbox with two sub-tabs (`CrmInbox.vue`):

#### Sub-tab: AI Chats (default)

All client dialogues with the AI bots, grouped by source:

| Feature | Description |
|---------|----------|
| **Grouping by source** | Sessions are split into collapsible groups: Telegram, WhatsApp, Widget |
| **Collapsible groups** | A chevron toggle (▶/▼) on the group header, with a session counter |
| **Search** | Filtering sessions by title and last message text (across all groups) |
| **Source icons** | Each source has its own icon: Send (Telegram), MessageCircle (WhatsApp), Globe (Widget) |
| **Viewing the conversation** | Select a session → messages rendered as markdown (`marked` + `DOMPurify`) |
| **Streaming reply** | Enter text → `chatApi.streamMessage()` → streaming AI reply |
| **Auto-refresh** | Every 15 s for the session list, every 10 s for messages |

> **Data**: uses `GET /admin/chat/sessions?group_by=source` (groups: telegram, whatsapp, widget; admin chats are excluded).

#### Sub-tab: amoCRM Inbox

A messenger interface for conversations with contacts via the Amojo API (`CrmInboxAmoCRM.vue`). Visible only if Amojo credentials are configured.

| Feature | Description |
|---------|----------|
| **Contact list** | Searching contacts from amoCRM |
| **Chat resolution** | Select a contact → automatic `getContactChats()` request → get the chat UUID |
| **Message history** | Loading the conversation from the Amojo API |
| **Sending messages** | Enter text → `POST /admin/crm/chats/{chat_id}/messages` |
| **Auto-refresh** | Every 10 seconds |

> **Requirements**: amoCRM Inbox needs Amojo credentials (Amojo Scope ID, Channel Secret) configured on the «Settings» tab.

---

### Tab: Settings

#### Connection status

| Indicator | Description |
|-----------|----------|
| 🟢 Connected | OAuth2 tokens are active, the account is reachable |
| 🔴 Not connected | No tokens, or they have expired |
| 🟡 Error | The last request failed |

### Settings form

| Field | Description |
|------|----------|
| **Subdomain** | The amoCRM subdomain (for example, `mycompany` for `mycompany.amocrm.ru`) |
| **Client ID** | OAuth2 Client ID from the integration settings |
| **Client Secret** | OAuth2 Client Secret |
| **Redirect URI** | URI for the OAuth callback (filled in automatically, read-only: `https://yourdomain.com/admin/crm/oauth-redirect`) |
| **Sync contacts** | Enable contact sync |
| **Sync leads** | Enable lead sync |
| **Auto-create lead on new inquiry** | Automatically create a lead on first contact |
| **Amojo Base URL / Scope ID / Channel Secret** | Access to the Amojo API for the «Inbox» tab → amoCRM Inbox |

The pipeline and status IDs for new leads (`lead_pipeline_id`, `lead_status_id`) are stored in the configuration and set via the API (`POST /admin/crm/config`); they are not in the form.

### OAuth2 flow

#### Step 1: Setting up the integration in amoCRM

1. Go to **Settings → Integrations → Create integration**
2. Choose the **Private app** type (for private access) or **OAuth2** (for a public integration)
3. Copy the **Client ID** and **Client Secret**
4. Set the **Redirect URI**: `https://yourdomain.com/admin/crm/oauth-redirect`
5. Choose the access scope: `crm` (contacts, deals, tasks)

#### Step 2: Connecting in the admin panel

1. Paste the **Subdomain**, **Client ID** and **Client Secret** into the form
2. Click **«Connect»** (the settings are saved automatically)
3. The amoCRM OAuth page opens
4. Confirm access in amoCRM
5. After the redirect, the system receives the tokens and shows the **"Connected"** status

#### Private integrations (no OAuth redirect)

For private amoCRM integrations, the authorization code (`authorization_code`) is taken from the integration settings:

1. Create a private integration in amoCRM
2. Copy the authorization code from the **"Get code"** section
3. Use this code instead of the OAuth2 flow
4. The system automatically exchanges the code for tokens

### Account info

After connecting, the following is shown:

| Field | Description |
|------|----------|
| **Account Name** | Account name |
| **Subdomain** | Subdomain |
| **User Name** | User name |
| **User Email** | User email |

### Sync controls

| Button | Action |
|--------|----------|
| **Sync now** | Start syncing contacts/leads |
| **Test connection** | Request account info |
| **Open amoCRM** | Open the amoCRM account in a new tab |
| **Disconnect** | Revoke the OAuth2 tokens |

### Sync log

History of sync operations:

| Field | Description |
|------|----------|
| **Timestamp** | Date and time |
| **Operation** | Operation type (`sync_contacts`, `sync_leads`, `create_lead`) |
| **Status** | Status (`success`, `error`) |
| **Details** | Details (number of synced records, errors) |

## Statistics

| Metric | Description |
|---------|----------|
| **Contacts Count** | Number of contacts in amoCRM |
| **Leads Count** | Number of deals |
| **Last Sync Time** | Time of the last successful sync |

## CRM Dataset (a knowledge base from amoCRM)

Syncing amoCRM data into a RAG collection so the LLM can search deals. It lets the AI secretary answer questions about specific deals, clients, amounts and managers.

### How it works

1. **Data collection**: `POST /admin/crm/dataset-sync` loads all pipelines, deals, contacts and users from amoCRM
2. **Enrichment**: contacts get phones/emails added (`get_contacts_by_ids()`), responsible managers are resolved to names (`get_users()`)
3. **Markdown generation**: a `crm-pipeline-{id}.md` is created for each pipeline, plus an overall summary `crm-summary.md`
4. **Indexing**: the files are written to `data/crm-dataset/`, an "amoCRM" collection is created, and the BM25/embedding index is updated

### Document contents

Each deal is written as a section with full data for search:

```markdown
## Сделка #8847291: Разработка сайта — Переговоры (100 000 ₽)
- **ID сделки**: 8847291
- **Сумма**: 100 000 ₽ (100000)
- **Контакт**: Иванов Пётр | тел: +7 (999) 123-45-67 (79991234567) | email: ivanov@mail.ru
- **Тип продукта**: Корпоративный сайт
- **Источник**: Яндекс Директ
- **Теги**: VIP, срочно
- **Создана**: 15.01.2026
- **Обновлена**: 18.02.2026
- **Ответственный**: Алексей Сидоров
```

### Search optimization (BM25)

| Problem | Solution |
|----------|---------|
| The formatted price `100 000` does not match the query `100000` | The price is duplicated: `100 000 ₽ (100000)` |
| The phone `+7 (999) 123-45-67` gets fragmented by the tokenizer | A digits-only duplicate: `(79991234567)` |
| `responsible_user_id` is a numeric ID | Resolved to the manager's name via `get_users()` |
| Custom fields (product, source) were ignored | `custom_fields_values` are extracted into the markdown |
| The deal ID was not written | The heading `## Сделка #8847291:` + the `**ID сделки**` line |

### API endpoints

| Method | Endpoint | Description |
|-------|----------|----------|
| POST | `/admin/crm/dataset-sync` | Full sync: pipelines + deals + contacts + users → markdown → RAG |
| GET | `/admin/crm/dataset-status` | Status: number of documents and sections, date of the last sync |
| DELETE | `/admin/crm/dataset` | Clear the dataset (admin only) |

### dataset-sync response

```json
{
  "status": "ok",
  "pipelines": 3,
  "leads_total": 150,
  "contacts_enriched": 89,
  "users_resolved": 5,
  "files_written": 4,
  "files_removed": 4,
  "collection_id": 2,
  "synced_at": "19.02.2026 14:30"
}
```

### Architecture

```
modules/crm/router.py (crm_dataset_sync)
  ├── get_pipelines()           → pipelines + statuses
  ├── get_all_leads_paginated() → all deals (250/page)
  ├── get_contacts_by_ids()     → contacts with phones/emails (50/batch)
  ├── get_users()               → users → {id: name}
  └── app/services/crm_dataset_service.py
        ├── build_pipeline_document()  → markdown per pipeline
        └── build_summary_document()   → summary + statistics
```

> **Files**: `data/crm-dataset/crm-pipeline-*.md`, `data/crm-dataset/crm-summary.md`
> **Collection**: slug `amocrm`, `base_dir="data/crm-dataset"`

---

## Docker/VPN proxy

If the Docker container cannot reach amoCRM directly (for example, the VPN is set up on the host), use a proxy:

### Step 1: Start the proxy on the host

```bash
python scripts/amocrm_proxy.py
```

The proxy starts on port `8899` (pass another port as the first argument) and forwards requests to amoCRM.

### Step 2: Point Docker at the proxy

Add to `.env`:

```bash
AMOCRM_PROXY=http://172.17.0.1:8899
```

Where `172.17.0.1` is the host machine's IP on the Docker network.

## Webhook

Endpoint for receiving events from amoCRM: **`POST /webhooks/amocrm`**

### Setting up the webhook in amoCRM

1. Go to **Settings → Integrations → Webhooks**
2. Set the URL: `https://yourdomain.com/webhooks/amocrm`
3. Choose the events: `add`, `update`, `delete` for contacts, deals and tasks
4. Save

### Handled events

| Event | Description |
|---------|----------|
| `contacts:add` | Contact created |
| `contacts:update` | Contact updated |
| `leads:add` | Deal created |
| `leads:update` | Deal updated |
| `leads:status` | Deal status changed |
| `tasks:add` | Task created |
| `tasks:update` | Task updated |

## Automatic lead creation

If **«Auto-create lead on new inquiry»** is enabled, on the first message in a new dialogue:

- **Widget**: a deal (lead) is created in the specified pipeline (`lead_pipeline_id`) and status (`lead_status_id`); the first message, the page and the UTM tags are recorded as a note. A contact is created and linked to the deal when the visitor fills in the contact form.
- **WhatsApp**: a contact with the client's phone number and a deal are created right away and linked (if WhatsApp did not pass a number, the deal is created without a contact).

After that, every turn of the conversation is appended to the deal as a note. Telegram bots do not create deals.

## API endpoints

| Method | Endpoint | Description |
|-------|----------|----------|
| GET | `/admin/crm/config` | Get the CRM configuration |
| POST | `/admin/crm/config` | Update the configuration |
| GET | `/admin/crm/auth-url` | Get the URL for OAuth2 authorization |
| GET | `/admin/crm/oauth-redirect` | OAuth2 callback (exchanges the code for tokens) |
| GET | `/admin/crm/status` | Connection status (are the tokens active?) |
| POST | `/admin/crm/disconnect` | Disconnect amoCRM (revoke the tokens) |
| POST | `/admin/crm/test` | Test the connection (account info) |
| POST | `/admin/crm/refresh-token` | Force a token refresh |
| GET | `/admin/crm/contacts` | List contacts from amoCRM |
| POST | `/admin/crm/contacts` | Create a contact |
| GET | `/admin/crm/leads` | List deals from amoCRM |
| POST | `/admin/crm/leads` | Create a deal |
| POST | `/admin/crm/leads/{id}/notes` | Add a note to a deal |
| GET | `/admin/crm/leads/unsorted` | Unsorted deals |
| GET | `/admin/crm/triage` | Triage of unsorted requests: category, supplier, matched items with prices and a suggested action (sends nothing) |
| GET | `/admin/crm/pipelines` | List pipelines and statuses |
| POST | `/admin/crm/sync` | Start a sync |
| GET | `/admin/crm/sync-log` | Get the sync log |
| GET | `/admin/crm/leads/{id}` | Deal details |
| PATCH | `/admin/crm/leads/{id}` | Update a deal (status, pipeline) |
| GET | `/admin/crm/leads/by-pipeline/{pipeline_id}` | Deals by pipeline (for Kanban) |
| GET | `/admin/crm/events` | Event feed |
| GET | `/admin/crm/contacts/{id}/chats` | Contact chats (Amojo) |
| GET | `/admin/crm/chats/{chat_id}/history` | Chat message history (Amojo) |
| POST | `/admin/crm/chats/{chat_id}/messages` | Send a message to a chat (Amojo) |
| POST | `/admin/crm/dataset-sync` | Sync data into the RAG collection |
| GET | `/admin/crm/dataset-status` | CRM dataset status |
| DELETE | `/admin/crm/dataset` | Clear the CRM dataset (admin only) |

### Example request: get contacts

```http
GET /admin/crm/contacts?limit=50&offset=0
Authorization: Bearer <jwt_token>
```

### Example response: contact list

```json
{
  "_embedded": {
    "contacts": [
      {
        "id": 12345,
        "name": "Иван Иванов",
        "custom_fields_values": [
          {
            "field_code": "PHONE",
            "values": [{"value": "+79001234567"}]
          },
          {
            "field_code": "EMAIL",
            "values": [{"value": "ivan@example.com"}]
          }
        ]
      }
    ]
  }
}
```

## Error handling

### AmoCRMAPIError

A general amoCRM API error:

```python
raise AmoCRMAPIError(f"API error: {response.status_code}")
```

### AmoCRMTokenExpired

The access token has expired (401):

```python
raise AmoCRMTokenExpired("Access token expired")
```

The system refreshes the token **automatically** on a 401 and retries the request.

### Rate limiting (429)

When the request limit is exceeded (429 Too Many Requests):

- Maximum retries: **3** (`MAX_429_RETRIES`)
- Delay between retries: **1.5 seconds** (`RETRY_DELAY_SECONDS`)
- The system uses exponential backoff

```python
if response.status_code == 429 and retry_count < MAX_429_RETRIES:
    await asyncio.sleep(RETRY_DELAY_SECONDS * (retry_count + 1))
    return await self._request(...)
```

## Redis caching of the API

To reduce the load on the amoCRM API (limit ~7 req/s), responses are cached in Redis. The Kanban board refreshes every 30 seconds, and each refresh calls `GET /leads/by-pipeline/{id}`, which paginates through all deals (250/page). Without a cache this creates a large number of requests to amoCRM.

### Cached endpoints

| Endpoint | TTL | Cache key |
|----------|-----|-----------|
| `GET /pipelines` | 300s (5 min) | `amocrm:pipelines:{subdomain}` |
| `GET /leads/by-pipeline/{id}` | 60s (1 min) | `amocrm:pipeline_leads:{subdomain}:{pipeline_id}` |
| `GET /leads/unsorted` | 30s | `amocrm:unsorted:{subdomain}:{page}:{limit}` |
| `GET /leads/{id}` | 120s (2 min) | `amocrm:lead:{subdomain}:{lead_id}` |

> `GET /leads` (search with a query) is **not cached**: the requests are dynamic and infrequent.

### Cache invalidation

The cache is reset automatically on mutations:

| Mutation | What is invalidated |
|---------|-------------------|
| `PATCH /leads/{id}` | `amocrm:lead:*:{lead_id}` + `amocrm:pipeline_leads:*` + `amocrm:unsorted:*` |
| `POST /leads` | `amocrm:pipeline_leads:*` + `amocrm:unsorted:*` |
| `POST /webhooks/amocrm` (events: `leads[*]`) | `amocrm:pipeline_leads:*` + `amocrm:unsorted:*` + `amocrm:lead:*` |
| `POST /disconnect` | `amocrm:*` (all keys) |

### Graceful fallback

Redis is optional. If Redis is unavailable, all endpoints work directly with the amoCRM API, as they did before the cache was introduced. When Redis comes back, caching resumes automatically.

### Checking

```bash
# Show the cache keys
redis-cli keys "amocrm:*"

# Clear the whole CRM cache
redis-cli keys "amocrm:*" | xargs redis-cli del
```

## Service architecture

```
modules/crm/router.py
  → app/services/amocrm_service.py (AmoCRMService)
    → AmoCRMService (modules/crm/service.py)
      → AmoCRMRepository (db/repositories/amocrm.py)
        → AmoCRMConfig, AmoCRMToken (modules/crm/models.py)
```

### AmoCRMService

A pure async HTTP client **with no direct DB access**. Methods:

- `get_contacts(limit, offset)`: list contacts
- `get_contacts_by_ids(contact_ids, batch_size=50)`: batch request of contacts by ID with phones/emails
- `get_leads(limit, offset)`: list deals
- `get_all_leads_paginated()`: all deals (250/page, paginating to the end)
- `get_users()`: all account users → `{id: name}`
- `create_lead(name, price, pipeline_id, status_id, contact_id)`: create a deal
- `get_pipelines()`: list pipelines and statuses
- `refresh_tokens()`: refresh tokens on a 401
- `exchange_code(code)`: exchange the `authorization_code` for tokens

### AmoCRMService

The domain service in `modules/crm/service.py` (formerly `AsyncAmoCRMManager` in `db/integration.py`) for working with the configuration and tokens in the DB:

- `get_config()`: get the configuration
- `save_config(config)`: save the configuration
- `get_tokens()`: get the tokens
- `save_tokens(tokens)`: save the tokens
- `delete_tokens()`: delete the tokens (disconnect)

### Proxy support

If the **`AMOCRM_PROXY`** environment variable is set, all requests go through the proxy:

```python
proxies = {"http://": os.getenv("AMOCRM_PROXY"), "https://": os.getenv("AMOCRM_PROXY")}
async with httpx.AsyncClient(proxies=proxies) as client:
    response = await client.get(url)
```

## RBAC

Access follows the `sales` module permissions (see [[RBAC]]): viewing — `sales:view`, actions — `sales:edit`, connection settings, disconnecting and clearing the dataset — `sales:manage`.

- **Admin**: full access to the CRM integration
- **User**: viewing and actions, without connection settings
- **Guest**: read-only

---

← [[Sales]] | [[Usage]] →
