<!--
source: a203c85140e3
name: Website Chat Widget
title: AI Chatbot for Your Website: a Widget in One Tag — Sekretar24
description: An AI assistant chat widget for any website with a single script tag: separate answer settings, voice and look for each widget.
-->
# Web Widgets

Setting up multi-instance chat widgets to embed on websites.

## Screenshot

<!-- Insert a screenshot of the Widget page -->
![Widget](images/widget.png)

## Concept

A widget is a chat window that you embed on any website with a single `<script>` tag:
- Website visitors talk to the AI assistant
- Each widget has **independent** AI, TTS and appearance settings
- A widget can be **disabled remotely** without redeploying the website
- All messages are saved in the system and linked to the widget

## Widget list

The left panel shows all instances:

| Element | Description |
|---------|----------|
| **Indicator** | Green = enabled, gray = disabled |
| **Name** | Widget name |
| **Actions** | Settings / Delete |

## Creating a widget

1. Click **"Create widget"**
2. Enter a name (a slug ID is generated from it)
3. Configure the parameters (see below)
4. Save
5. Copy the embed code for your website

## Widget settings

The configuration is organized into tabs:

### General (Settings)

| Parameter | Description |
|----------|----------|
| **Name** | Instance name |
| **Description** | Widget description |
| **Enabled** | Enable/disable the widget |

### Appearance

| Parameter | Description | Default |
|----------|----------|--------------|
| **Title** | Text in the chat window header | `AI Ассистент` |
| **Greeting** | The bot's first message | `Здравствуйте! Чем могу помочь?` |
| **Placeholder** | Text in the input field | `Введите сообщение...` |
| **Color** | Primary color (hex). 6 presets + custom | `#c2410c` |
| **Position** | Chat button: `right` or `left` | `right` |

### Domains

| Parameter | Description |
|----------|----------|
| **Allowed Domains** | List of domains on which the widget works |
| **Tunnel URL** | API URL override (for ngrok/Cloudflare Tunnel) |

**Domain rules:**
- Empty list = the widget works on **any** domain
- Substring match: `example.com` allows `www.example.com`, `shop.example.com`
- Checked on the server side when `widget.js` is loaded

### AI settings

| Parameter | Description |
|----------|----------|
| **LLM Backend** | `vllm`, `gemini` or `cloud:{provider_id}` |
| **Persona** | `anna` or `marina` |
| **System Prompt** | Custom system prompt |
| **LLM Params** | JSON with parameters: `temperature`, `max_tokens` |

### TTS settings

| Parameter | Description |
|----------|----------|
| **Engine** | `xtts`, `piper` or `openvoice` |
| **Voice** | Voice ID (`anna`, `marina`) |
| **Preset** | Optional TTS preset |

### RAG (Knowledge base)

| Parameter | Description |
|----------|----------|
| **RAG Mode** | `all` — all collections, `selected` — chosen ones, `none` — disabled |
| **Collections** | Multi-select checkboxes for choosing knowledge collections (with mode=`selected`) |

RAG settings define which documents from the knowledge base (Wiki RAG) are added to the LLM context when the widget answers. More about collections: [[Wiki-RAG]].

**Quick selection on the "AI" tab.** You can change the knowledge bases right in the widget card, without opening the edit form — just as for a Telegram bot: the "All documents / Selected / Disabled" switch, a search across collections, the document count for each, and "Save" and "Cancel" buttons. New settings take effect from the visitor's next message; no restart needed.

### Rate Limiting

| Parameter | Description | Default |
|----------|----------|--------------|
| **Rate Limit Count** | Maximum messages per period | 5 |
| **Rate Limit Hours** | Period in hours | 5 |

### Embed code (Code)

The tab automatically generates an HTML snippet to paste into your website. The **"Copy"** button copies the code to the clipboard.

### Test

A built-in test chat right in the admin panel:
- Uses the AI/TTS settings of **this particular widget**
- Creates a temporary session
- Lets you check the behavior before putting it on your website

## Embed code

### Format

```html
<script>
  window.aiChatSettings = {
    apiUrl: 'https://your-server.com',
    instanceId: 'sales-widget',
    title: 'Sales Assistant',
    greeting: 'Чем могу помочь?',
    placeholder: 'Введите сообщение...',
    primaryColor: '#c2410c',
    position: 'right'
  };
</script>
<script src="https://your-server.com/widget.js?instance=sales-widget"></script>
```

### Placement

Paste the code before the closing `</body>` tag on your website.

### Several widgets on different pages

Each widget has its own `instanceId` and an isolated session:

```html
<!-- On the sales page -->
<script src="https://api.example.com/widget.js?instance=sales"></script>

<!-- On the support page -->
<script src="https://api.example.com/widget.js?instance=support"></script>
```

## How the widget works

### Loading

```
1. The browser requests GET /widget.js?instance={id}
2. The server loads the instance config from the DB
3. Checks the request domain against allowed_domains
4. Injects window.aiChatSettings into the JS code
5. Returns the full widget script with CORS headers
```

### Runtime status check

```
6. JS calls GET /widget/status?instance={id}  (public, no auth)
7. If enabled=true → renders the chat button
8. If enabled=false → shows nothing
```

This lets you **disable the widget remotely** — on the next page load the chat button disappears.

### Sending messages

```
9.  The user clicks the button → chat window
10. First message → POST /admin/chat/sessions
    (source=widget, source_id={instance_id})
11. Each message → POST /admin/chat/sessions/{id}/stream
    with widget_instance_id → the backend uses the widget's AI/TTS config
12. The response is streamed via SSE: {type: "chunk", content: "..."}
```

### Sessions (Replain-style persistence)

The widget keeps the chat history when the visitor moves between pages:

- The session ID is stored in a **cookie** (`SameSite=None; Secure`, 30 days) and in **localStorage** (cookie first, localStorage as fallback)
- On page load, `preloadHistory()` requests the session via `GET /widget/chat/session/{id}` (public, no auth, `source="widget"`)
- The open/closed state is tracked in `sessionStorage` — if the chat was open, it auto-opens on the next page
- `clearSession()` clears the cookie + localStorage + sessionStorage

## Public JS API

Once the widget is loaded, a global object is available:

```javascript
window.aiChat = {
  open(),         // Open the chat window
  close(),        // Close the chat window
  clearSession()  // Clear the session
};
```

## Responsive design

- **Desktop**: 60x60px button, 380x520px window
- **Mobile** (<=480px): full-screen mode
- CSS variables: `--ai-primary`, `--ai-primary-hover`

## API endpoints

### Instance management

| Method | Endpoint | Description |
|-------|----------|----------|
| GET | `/admin/widget/instances` | List all instances |
| POST | `/admin/widget/instances` | Create an instance |
| GET | `/admin/widget/instances/{id}` | Instance config |
| PUT | `/admin/widget/instances/{id}` | Update an instance |
| DELETE | `/admin/widget/instances/{id}` | Delete an instance |

### Public (no authorization)

| Method | Endpoint | Description |
|-------|----------|----------|
| GET | `/widget.js?instance={id}` | Dynamic widget JS script |
| GET | `/widget/status?instance={id}` | Check the enabled status |
| GET | `/widget/chat/session/{id}` | Load the session history |

## RBAC

- **Admin** — sees and manages all widgets in the workspace
- **User/Web** — only their own widgets (`owner_id`)
- **Guest** — read only

All CRUD endpoints are filtered by `workspace_id` from the JWT. Public endpoints (`widget.js`, `/widget/status`, `/widget/chat/session/{id}`) are not filtered — they work without a JWT context.

## Security

| Mechanism | Description |
|----------|----------|
| **Domain check** | `allowed_domains` are checked server-side when `widget.js` is loaded |
| **CORS** | `/widget.js` returns `Access-Control-Allow-Origin: *` |
| **Session isolation** | Each widget has a separate session in localStorage |
| **Fail-open** | If `/widget/status` is unavailable, the widget still renders |

---

← [[Models]] | [[Telegram]] →
