<!--
source: 8912e1fef6f3
name: Chats with Assistants
title: AI Assistant Chat: Voice, Files, Conversation Branches — Sekretar24
description: A full-featured AI assistant chat: streaming, voice input and output, conversation branching, context files, choice of LLM and knowledge base collections.
-->
# Chats with Assistants

A full-featured chat with an AI assistant: streaming, voice input/output, conversation branching, Markdown rendering, session management, context files, choice of LLM and RAG collections.

## Main features

### AI chat

- **Streaming** — answers appear character by character via SSE (`POST /admin/chat/sessions/{id}/stream`)
- **Markdown rendering** — full markup support via `marked` + `DOMPurify`: headings, **code** with highlighting, tables, lists, quotes, links. Styles in `.chat-markdown` (main.css) use the theme's HSL variables, including separate styles for user messages (`.bg-primary .chat-markdown`)
- **Context** — the whole active session history is passed to the LLM
- **Automatic title** — the first message becomes the session name

### Voice features

| Feature | Description | Activation |
|---------|----------|-----------|
| **Voice Mode** | Automatically reads every AI answer aloud | 🔊 button in the header |
| **TTS** | Read a specific answer aloud manually | 🔊 button on an assistant message |
| **STT** | Voice input via the microphone: on press you choose the engine — Vosk (fast) or Whisper small (more accurate, with punctuation) | 🎙 button next to the input field |

## Chat header

The header contains the session name (click to edit) and a row of control buttons. From left to right:

### Session name

- Shows the current chat name
- **Click** — switches to edit mode (inline input)
- A pencil icon appears on hover
- Enter — save, Esc — cancel

### Context information (Token Usage)

Under the name is a line with metrics:
- Number of messages
- A `(custom prompt)` label if a custom prompt is set

**Context bar** — a bar under the input field (for all users, including on a phone and in zen mode) that shows how full the context window is for the model answering in this chat:
  - Green — < 70%
  - Orange — 70–90%
  - Red — > 90% (with the warning "Context nearly full")
  - Captions: "N used · %" on the left and "N free of N" on the right; if older messages no longer fit — "older messages no longer fit"

### Header buttons

| Button | Icon | Description |
|--------|--------|----------|
| **Switch assistant** | Bot | List of assistants and the "+ New assistant" button (see below) |
| **LLM picker** | Brain + dropdown | Switch the LLM provider for the current session |
| **RAG collections** | BookOpen + checkboxes | Choose knowledge base collections (if any) |
| **Export** | Download | Chat export dropdown menu |
| **Input position** | ArrowDownToLine / ArrowUpToLine | Move the input field between top and bottom |
| **Voice Mode** | Volume2 / VolumeX | Turn automatic reading of answers on/off |
| **Branch tree** | GitBranch | Show/hide the BranchTree panel |
| **Settings** | Settings2 | Show/hide the settings panel |
| **Delete chat** | Trash2 (red) | Delete the current session (with confirmation) |

### Choosing the LLM provider

The dropdown in the chat header lets you switch the LLM on the fly:

- **Default** — uses the global setting from the LLM section
- **vLLM (Local)** — a local model (Qwen/Llama/DeepSeek)
- **Cloud providers** — any configured cloud provider (Gemini, Claude, OpenAI, etc.)

It is stored in localStorage — it applies to the current browser, not to the session. It does not affect the global settings.

### RAG collections

If the system has knowledge base collections (Wiki RAG), checkboxes appear next to the LLM picker:

- Each collection is a separate checkbox
- You can select several collections at once
- The setting is **bound to the session** — it is saved on the server via `rag_mode` and `knowledge_collection_ids`
- When you switch between chats, it is restored from the session data

### Chat export

A dropdown menu with three options:

| Action | Description |
|----------|----------|
| **Copy chat** | Copies the whole conversation to the clipboard as Markdown |
| **Export .md** | Downloads a `chat_name.md` file |
| **Export .json** | Downloads a `chat_name.json` file (role, content, timestamp) |

## Message input field

The input field can be at the top (default) or at the bottom — toggled with a button in the header. The position is saved in localStorage.

| Element | Description |
|---------|----------|
| **Text field** | Disabled automatically during streaming or voice recording |
| **Microphone** | Opens the engine choice (Vosk / Whisper), then records voice; pressing again stops. Pulses red while recording. The last choice is remembered |
| **Send** | Send the message. Shows a spinner during streaming |

- **Ctrl+Enter** / **⌘+Enter** — send the message
- **Enter** — new line (handy for long multi-line messages)
- While recording voice, a "Recording..." indicator with a pulsing dot is shown

### Voice input: where speech is recognized

- **Local install (`full`)** — Vosk and Whisper run on the same machine. Whisper always runs on the CPU (`STT_WHISPER_MODEL`, default `small`; `STT_WHISPER_THREADS`) and does not take the GPU away from the local LLM. `ffmpeg` is needed to convert the browser recording.
- **Cloud server (`cloud`)** — it has no engines of its own; the recording is forwarded to the workstation through the tunnel (`LOCAL_ENGINE_REMOTE_URL` + `LOCAL_ENGINE_TOKEN`, the same ones used to control the local LLM). If the workstation is off, the microphone menu shows "Workstation is unreachable through the tunnel".
- If recognition fails or no speech is found, a notification is shown.

## Message action buttons

When you hover over a message, an action panel appears. The set of buttons depends on the role (user/assistant).

### Assistant messages

| Button | Icon | Description |
|--------|--------|----------|
| **Read aloud** | Volume2 / Square | Read aloud via TTS. Press again to stop |
| **Regenerate** | RefreshCw | Create a new version of the answer (keeps the old one as a sibling) |
| **Copy** | Copy | Copy the message text to the clipboard |
| **Download as file (.txt)** | Download | Download the answer text as a file |
| **Summarize branch** | ListChecks | Summarize the conversation up to this message → saved as a context file |
| **To context** | FileOutput | Save the answer text as a context file (`response_YYYY-MM-DD_HH:MM.md`) |
| **Edit** | Edit3 | Edit the answer text (without regeneration) |
| **Delete** | Trash2 (red) | Delete this message and all following ones |

### User messages

| Button | Icon | Description |
|--------|--------|----------|
| **Copy** | Copy | Copy the text to the clipboard |
| **Summarize branch** | ListChecks | Summarize the conversation up to this message |
| **Edit** | Edit3 | Edit the text → the AI generates a new answer (creates a sibling) |
| **Regenerate** | RefreshCw | Resend this message to get a new answer |
| **Delete** | Trash2 (red) | Delete this message and all following ones |

### Saving an answer to context

The **"To context"** button (FileOutput) on assistant messages:
1. Creates a context file named `response_YYYY-MM-DD_HH:MM.md`
2. Its content is the full answer text
3. The file is saved on the server right away and appears in settings → "Context Files"
4. On the next request, the file text is inserted into the system prompt
5. Shows the toast "Saved to context"

Handy for pinning important instructions, conclusions and analysis results straight from the chat.

### Summarize Branch

The **ListChecks** button sends `POST /admin/chat/sessions/{id}/messages/{msg_id}/summarize`:
1. The server analyzes the whole conversation up to the given message
2. Generates a short summary via the LLM
3. The result is automatically saved as the context file `summary_YYYY-MM-DD_HH:MM.md`
4. A spinner spins on the button during generation

## Settings panel

A slide-out panel on the right (not a modal window), toggled by the Settings2 button in the chat header. Its width is changed by dragging the divider (300–800px, saved in localStorage). It has two tabs.

### "Session Prompt" tab

A custom system prompt for the current session. A session can have several named prompts and switch between them — handy for keeping several assistant roles in one chat (for example, "methodologist", "coach", "business consultant") and switching them during the conversation without losing context.

- **Prompt list** — on the left, can be renamed; the active one is marked with an indicator
- **`+` button** — creates a new prompt; the first one created automatically inherits the session's current `system_prompt`, so earlier work is not lost
- **Text field** — the content of the selected prompt; takes up as much space as possible, monospace font
- **"Activate"** — switches the active prompt; the conversation history is kept, and from the next message the assistant plays the new role
- **"Save"** — saves the content of the selected prompt; if the prompt is active, it is synced with the session's `system_prompt`
- **"Delete"** — the last remaining prompt cannot be deleted; when the active one is deleted, the most recent of the remaining ones becomes active

**"Persona" block** (at the top of the tab) — binds the chat to an LLM preset:

- **Dropdown** — choose a persona or "— no persona —". The choice is saved in `chat_sessions.llm_persona`
- **Hint line** — where the prompt currently comes from: from this chat, from the persona or from the platform prompt
- **Persona prompt editor** — shows the current preset text; the persona's generation parameters are below it
- **"Save to persona"** — writes the edit into the preset; the change applies to **all** chats, widgets and bots with this persona (requires `llm:edit` permission)
- **"This chat only"** — copies the text into the current session's prompt, does not touch the persona
- **"Back to persona prompt"** — removes the local override; the chat follows the persona again

**Persona list endpoint:** `GET /admin/chat/personas` (`chat:view` permission, so the picker works even without access to the LLM section)
- Activation and saving apply from the next request; existing answers are not recalculated

**Endpoints:** `GET/POST /admin/chat/sessions/{id}/prompts`, `PATCH /admin/chat/sessions/{id}/prompts/{pid}`, `POST /admin/chat/sessions/{id}/prompts/{pid}/activate`, `DELETE /admin/chat/sessions/{id}/prompts/{pid}`. The active prompt is mirrored into `ChatSession.system_prompt` — this keeps the simple "one system_prompt per session" model in the streaming pipeline while still letting the user switch roles.

### "Context Files" tab

Files whose content is inserted into the system prompt on every request:

- **File list** — name, content preview (up to 200 characters)
- **Editing** — the Edit3 button opens an inline editor with name and content fields
- **Deleting** — the X button removes the file from the list

**Actions:**

| Button | Description |
|--------|----------|
| **Upload file** | Opens a file picker (.txt, .md, .json, .csv, .xml, .yaml, .yml, .log, .py, .js, .ts) |
| **Empty file** | Creates a new file and opens the editor right away |
| **Save** | Saves all files to the server (`PUT /admin/chat/sessions/{id}` with `context_files`) |

**Sources of context files:**
- Upload from disk ("Upload file" button)
- Manual creation ("Empty file" button)
- Branch summary (ListChecks button on a message → `summary_*.md`)
- Saving an answer (FileOutput button on an assistant message → `response_*.md`)

## Conversation branching

An OpenWebUI-style branching system — non-destructive editing and regeneration of answers.

### How it works

Each message (`ChatMessage`) has:
- `parent_id` — a reference to the parent message
- `is_active` — whether this version is active

### Editing a message

1. Click the edit icon on a message
2. Change the text → Send
3. The old version is deactivated (`is_active=False`), and a new sibling is created
4. For user messages: the AI generates a new answer to the edited message
5. For assistant messages: the text is saved without regeneration

### Regenerating an answer

1. Click the regenerate icon on an AI answer
2. The old answer is deactivated and a new one is generated
3. All previous versions are kept

### New branch from a clean slate

The **"New branch"** button (Plus) creates a fresh conversation branch within the same session — it keeps the system_prompt + context files but starts with an empty history (0 tokens from the old branches).

The button is available in **two places**:
1. **Input field** — the yellow button next to the input field
2. **Branch Tree panel** — in the panel header

Mechanics: `POST /admin/chat/sessions/{id}/branches/new` deactivates all `is_active` messages → the next message sent automatically becomes a new root.

### Switching branches

Clicking a node in the branch tree (or the `< 1/3 >` arrows on a message) calls `POST /admin/chat/sessions/{id}/branches/switch`. The server activates the path **target → all ancestors → further down the chain of the most recent descendants**, and turns off diverging branches at every level of the path to the root — including separate root chains created by the "New branch" button. So after switching, exactly one branch remains on screen.

While the request is in flight, the tree is dimmed and repeated clicks are ignored: two simultaneous switches race for the same state on the server, and the responses may arrive out of order.

Regression tests for the mechanics — `tests/unit/test_branch_switch.py`.

### Version navigation

- Messages with alternatives show a `< 1/3 >` switcher
- **BranchTree** — a slide-out panel on the right in the style of a file explorer:
  - Role icons: 👤 User (blue), 🤖 Bot (green), ⚙️ System (yellow)
  - **Collapse/expand** — click the chevrons (▶/▼) on nodes with descendants
  - **Assistant answers** — smaller font (11px), extra left indent
  - **Branch badges** — a count of alternatives on nodes with several descendants
  - Vertical indicator lines at branch points
- **Click on the active branch** → scrolls the chat to that message and highlights it (ring-primary, 1.5 s)
- **Click on an inactive branch** → switches to it + scrolls to the switched message
- Switching a branch activates the chosen version and all its descendants

### Optimistic updates

- **Editing** — when you click "Save", the edited text is visible in the chat immediately (optimistic update via the vue-query cache), the form closes instantly, and an answer-loading spinner is shown
- **Regeneration** — likewise: the loading spinner appears as soon as you click

### Branching API

| Endpoint | Description |
|----------|----------|
| `PUT /admin/chat/sessions/{id}/messages/{msg_id}` | Non-destructive editing (creates a sibling) |
| `POST /admin/chat/sessions/{id}/messages/{msg_id}/regenerate` | Regenerate an answer |
| `GET /admin/chat/sessions/{id}/branches` | Branch tree |
| `POST /admin/chat/sessions/{id}/branches/switch` | Switch the active branch |
| `POST /admin/chat/sessions/{id}/branches/new` | Start a new branch from a clean slate |

## Session management

### Sidebar

- **Chat list** — only chats from the admin panel (`source=admin`), with a preview of the last message. API filtering: `GET /admin/chat/sessions?source=admin&exclude_source=...`. The value `telegram` in the API is transparently mapped to `telegram_bot` in the DB
- **Creating** — the "+" button creates a new session
- **Pinning** — Pin/Unpin via a button on hover; pinned chats are shown with a Pin icon and sorted to the top of the list. The `pinned` field (boolean) in the `ChatSession` model. Migration: `alembic/versions/20260216_0001_add_chat_pinned.py`
- **Collapsing** — the PanelLeftClose button collapses the sidebar to icons (desktop only)
- **Resizing** — the panel width is changed by dragging the divider (200–480px, saved in localStorage)
- **Mobile version** — the panel opens over the content with a dimmed background

> **Note**: chats from Telegram, WhatsApp and Widget bots have been moved to **CRM → Inbox** for a unified inbox.

### Chat actions

| Action | How |
|----------|-----|
| **Renaming** | Double-click the name → edit → Enter. Or the Edit3 button on hover |
| **Pinning** | Pin button on hover over a chat. Pinned chats are marked with an icon |
| **Deleting** | Trash icon on hover (with a confirmation dialog) |
| **Bulk deletion** | ListChecks button → selection mode → tick the checkboxes → "Delete selected" |

### Selection Mode

Activated by the ListChecks button in the sidebar header:
- A checkbox appears next to every chat
- The toolbar shows how many are selected
- **Select all** — tick all chats
- **Clear selection** — remove all ticks
- **Delete selected** — bulk deletion with confirmation (`POST /admin/chat/sessions/bulk-delete`)

## System prompt

The session prompt is chosen by priority (`modules/chat/facade.py:_build_prompt`):
1. Explicit override from the request (`llm_override.system_prompt`, the widget/mobile instance prompt)
2. The session's custom prompt (settings panel, "Session Prompt" tab)
3. The bound persona's prompt — see [[Personas]]
4. Client channels only (widget, Telegram, WhatsApp) — the LLM service prompt

If none of these is set, a chat in the admin panel or the mobile app (a plain "New chat", "My assistant", your own assistants) goes to the model **with no system prompt at all** — the bare model out of the box; if you want a character or rules, write your own prompt. Context files, the knowledge base and web search still work. `prompts/platform-agent.md` (the setup helper) is no longer applied automatically — it can be picked as an ordinary preset. The ready-made assistants (lawyer, accountant, marketer, programmer) carry their own prompt in the session and work as before.

The persona sits **below** the chat prompt (a local edit always wins) — binding a persona really changes the assistant's behavior. When a persona is set, the generation parameters (`temperature`, `max_tokens`, `top_p`, `repetition_penalty`) are taken from it and passed to the model on every call.

On top of that, Wiki RAG context is added automatically (if Wiki RAG is initialized).

### Generation architecture (ChatService facade)

The LLM generation logic lives in `ChatServiceImpl` (`modules/chat/facade.py`), which implements the `ChatService` Protocol:

- **`send_message()`** — non-streaming: prompt assembly → RAG injection → agentic tool loop → save response
- **`stream_message()`** — streaming: the same, but returns `AsyncIterator[StreamChunk]` with SSE events (`user_message`, `chunk`, `tool_start`, `tool_end`, `assistant_message`, `done`, `error`)

The router (`modules/chat/router.py`) remains responsible for the HTTP duties: auth, rate limiting, LLM backend resolution (override → widget → mobile → session → default), image OCR, RAG config resolution. Generation is delegated to the facade.

The facade depends on `ServiceContainer` for lazy access to `llm_service`, `wiki_rag_service`, `web_search_service`.

### Protection against tool-call hallucinations

The `_finalize_prompt()` function in `modules/chat/facade.py` automatically appends `_NO_TOOLS_SUFFIX` to every system prompt before sending it to the LLM. This stops Claude from generating fake tool calls (`filesystem read_file`, `function_calls`, `code execution`) as text — a common cause of hanging answers when using the Claude bridge.

## Web search and links

The 🌐 button in the input row turns on internet access for the current chat (the setting is stored in the session; for a widget it is the "Web search" checkbox in the instance settings).

- **Links in a message are opened automatically.** Send a URL (up to two per message) — the server opens the page before the model answers and passes its text to the assistant. This works with any model, including the local Qwen and Gemini. While the page loads, the chat shows "Opening page: …".
- **Search.** Models with tool support (Claude, GPT, Qwen/Strata, OpenRouter) call `web_search` (DuckDuckGo, 5 results) and `fetch_url` themselves to read the found pages in full. For models without tools (Gemini), the system searches once by the question text on its own.
- **JavaScript sites** (Kwork, many SPAs) are read via headless Chromium if Playwright is installed on the server (`venv/bin/pip install playwright && venv/bin/playwright install --with-deps chromium`). Without it, only the title and a short description are extracted from such pages.
- **Security.** Only public addresses are opened: localhost, internal networks and cloud metadata addresses are blocked on every redirect and in every browser request.

## API

All chat endpoints are protected with `require_permission("chat", level)`. Levels: `view` (viewing), `edit` (creating/changing), `manage` (full control, including other users' resources).

All requests are filtered by `workspace_id` from the JWT (`workspace_context(user, "chat")`) — sessions are isolated between workspaces. Managers (`manage` level) see all resources of the workspace; everyone else sees only their own + shared ones.

| Endpoint | Level | Description |
|----------|---------|----------|
| `GET /admin/chat/sessions` | `view` | List of sessions. `manage` sees all, others only their own + shared ones |
| `POST /admin/chat/sessions` | `edit` | Create a session (with source tracking) |
| `GET /admin/chat/sessions/{id}` | `view` | Get a session with messages and sibling_info |
| `PUT /admin/chat/sessions/{id}` | `edit` | Update (rename, change prompt, pinned, context_files, rag_mode) |
| `DELETE /admin/chat/sessions/{id}` | `edit` | Delete a session (owner or `manage`) |
| `POST /admin/chat/sessions/bulk-delete` | `manage` | Bulk deletion |
| `POST /admin/chat/sessions/{id}/messages` | `edit` | Send a message (without streaming) |
| `POST /admin/chat/sessions/{id}/stream` | `edit` | SSE streaming of the answer |
| `PUT /admin/chat/sessions/{id}/messages/{msg_id}` | `edit` | Edit a message (creates a sibling) |
| `DELETE /admin/chat/sessions/{id}/messages/{msg_id}` | `edit` | Delete a message |
| `POST /admin/chat/sessions/{id}/messages/{msg_id}/regenerate` | `edit` | Regenerate an answer |
| `POST /admin/chat/sessions/{id}/messages/{msg_id}/summarize` | `edit` | Summarize the branch up to a message |
| `GET /admin/chat/sessions/{id}/branches` | `view` | Branch tree |
| `POST /admin/chat/sessions/{id}/branches/switch` | `view` | Switch the active branch |
| `POST /admin/chat/sessions/{id}/branches/new` | `edit` | Start a new branch |
| `GET /admin/chat/sessions/{id}/shares` | `edit` | List of session shares |
| `POST /admin/chat/sessions/{id}/shares` | `edit` | Share a session |
| `PUT /admin/chat/sessions/{id}/shares/{user_id}` | `edit` | Change a share's permission |
| `DELETE /admin/chat/sessions/{id}/shares/{user_id}` | `edit` | Remove a share |
| `POST /admin/chat/sessions/{id}/fork` | `edit` | Fork a session (deep copy) |
| `GET /admin/chat/shareable-users` | `view` | List of users to share with |

More about the permission system: [[RBAC]]

## Zen mode (full screen)

A full-screen mode for focused work with the chat. Activated by the Maximize2 button in the chat header or in the sidebar (collapsed mode). Exit — `Esc` or the Minimize2 button.

### Vertical icon bar (Activity Bar)

Instead of the usual header, zen mode shows a narrow vertical bar (48px) on the left in the style of the VS Code Activity Bar. It consists of icon buttons separated by thin lines:

| Position | Icon | Description |
|---------|--------|----------|
| **Top** | Minimize2 | Exit zen mode |
| **Main** | Brain | Choose the LLM provider (dropdown to the right) |
| | BookOpen | RAG collections (dropdown to the right) |
| | Share2 | Share the chat |
| | GitFork | Fork (for read-only sessions) |
| | Bot | Switch assistant / "+ New assistant" |
| | Download | Export (copy / md / json) |
| **Modes** | GitBranch | Branch tree panel |
| | FolderOpen | CC working directory |
| | Paperclip | CC context files |
| **Settings** | Settings2 | Open the full settings panel |
| **Bottom** | Plus | New CC session |
| | ArrowDown/Up | Move the input field up/down |
| | Trash2 | Delete chat / turn off CC |
| | Minimize2 | Exit zen mode |

### Dropdown menus

All dropdown menus in the activity bar open **to the right** of the icon. They use the `zen-glass` style (a translucent background with blur). They close on a click outside the menu.

### Resizable panels

The settings and branch tree panels are fully functional in zen mode — they open on the right and can be drag-resized. The resize handles support both mouse and touch events (for touch screens).

## Assigned assistants (Lawyer / Accountant)

The administrator creates assistants (Lawyer RF/RK, Accountant RF/RK, etc.) in the management section and assigns them to users. Each assistant has its own role, knowledge base (RAG) and system prompt — this is a **shared** setting.

**A personal chat for each user.** When you open an assigned assistant, you go straight to **your own personal, writable** chat with it — you can type questions without any enable buttons. The conversation history is private (other users don't see it), while the assistant's settings stay shared. When you open the same assistant again, you return to the same chat.

> Previously an assistant could open in **"Read-only"** mode — a chat shared by everyone that you could not write to. That no longer happens: every user has a separate conversation with each assistant.

Sending messages requires the `chat: edit` permission (roles user / web / operator). The "view only" role (guest / viewer) stays read-only by design.

### Your own assistants

The **"Switch assistant"** button (Bot) in the chat header opens the list of assistants; at the bottom is **"+ New assistant"**: enter a name → "Create". You can create as many of your own assistants as you like, each with its own history; a new one opens right away with the prompt panel. A new assistant starts **without a system prompt** (the panel shows "No system prompt — the assistant answers without instructions") — it behaves the way you set it up. To delete your assistant, use the trash icon next to it in the list (it is deleted together with all its conversation).

## Keyboard shortcuts

| Key | Action |
|---------|----------|
| `Ctrl+Enter` / `⌘+Enter` | Send a message |
| `Enter` | New line in the input field |
| `Esc` | Cancel editing / exit zen mode |
| `Ctrl+K` / `⌘K` | Command Palette |

---

← [[Dashboard]] | [[Services]] →

## Photos: the assistant sees the image

An image attached to a message is sent to the model as an image, not only as recognized text (OCR). This works for the Claude providers (including via the Claude bridge) and OpenAI; the others still use OCR. The image is scaled down to 1568 px on the long side, up to 8 photos per message. The model sees the photo only in the current message; the history keeps its description. To turn it on or off for a provider: `"supports_vision": true|false` in its config.
