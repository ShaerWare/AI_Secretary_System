<!--
source: c14e70b0ae48
name: Mobile app
title: AI Secretary Mobile App for Android — Sekretar24
description: Native Android app for chatting with the Sekretar24 AI assistant: role-based UX, streaming replies, file upload, TTS and admin-configured mobile instances.
-->

# Mobile app

A native Android app for chatting with the AI assistant. It connects to the `ai-sekretar24.ru` server and provides a role-based UX: admins get full control, regular users get a preconfigured experience.

## Current version

| Parameter | Value |
|----------|----------|
| **versionName** | `2.5` |
| **versionCode** | `28` |
| **Release date** | 2026-12-01 |
| **GitHub Release** | [mobile-v2.5](https://github.com/ShaerWare/AI_Secretary_System/releases/tag/mobile-v2.5) |

**📲 [Download ai-secretary-2.5.apk](https://github.com/ShaerWare/AI_Secretary_System/releases/download/mobile-v2.5/ai-secretary-2.5.apk)**

> Versions 2.4 and older are outdated — updating is mandatory: 2.5 adds projects from the Telegram bot, 2.4 fixed switching between dialogue branches (it could fail before), 2.3 added assistant presets in the new-chat picker and working personas.
>
> A separate note on 2.0/2.1: push notifications **did not appear in the tray** on them because of an Android notification channel bug — do not use these versions.

### What's new in 2.5

- **Projects from the Telegram bot — now in the app too.** Workspace projects (shared and private, with instructions) and all their chats open in the app: "Projects" screen → project → chat. A conversation started in Telegram continues on the phone and vice versa. To connect: "Projects" → "Connect" → send `/link CODE` to the bot. Details — PR #885.

### What's new in 2.4

- **Switching dialogue branches is now instant and no longer "sticks".** Previously, moving between branches could take tens of seconds, and sometimes the old branch stayed on screen as if nothing had been tapped. Three causes were fixed: counting the context no longer stalls the server (loading the tokenizer vocabulary was moved off the request path), the selected branch is now always the one you tapped, and quick repeated taps no longer confuse the state — while a switch is in progress, the buttons in the branch tree are locked. Details — PR #824.
- **Debug** build: the signature matches 2.3, the update installs over it, no data is lost.

### What's new in 2.3

- **Assistant presets in the new-chat picker.** When creating a chat, you can pick a ready-made role right away (lawyer, accountant, marketer, programmer) — the assistant picks up the right prompt and knowledge base collections with no manual setup. Component `AssistantPresetPicker.vue`, preset catalog on the server in `modules/chat/presets.py`, endpoint `GET /admin/chat/assistant-presets`.
- **Personas really affect the answers.** A persona (LLM preset) is now a live link: its system prompt and generation parameters are applied to every message. More — [[Personas]].
- **Debug** build: no release keystore is configured in the project. When updating over an old version the signatures match, no manual uninstall is needed.

### What's new in 2.2

- **Fix: push notifications now actually reach** the user. On v2.0/v2.1 the server sent an FCM message, Firebase accepted it (all "200 OK" in the logs), but Android silently dropped it — because the app did not create a notification channel with id `default`, while the server sent `channel_id="default"`. On Android 8+ this means an instant drop with no trace.
- `usePush.ts` now calls `PushNotifications.createChannel({id: "default", importance: 5, sound, lights, vibration})` before `register()`, after the permission is granted. The channel is created explicitly, with HIGH priority (heads-up).
- `AndroidManifest.xml` gained a fallback meta-data `com.google.firebase.messaging.default_notification_channel_id="default"` — if the server sends a payload without `channel_id`, the Firebase SDK will not fall back to the low-priority "Miscellaneous".
- After installation the system asks for notification permission (Android 13+) — be sure to allow it, otherwise there will be no pushes.

### What's new in 2.1

- **"Account" panel in the chat list** — the gear button in the `ChatListView` header (and on the welcome screen for non-admins and in the footer button) now opens the same account panel as in the chat, right over the list. No need to go to a separate `/settings` screen.
- The same resize mechanism as in `ChatView`: portrait — a bottom sheet with a handle, landscape — a right-side panel.
- The duplicate gear button was removed from the chat menu — it led to `/settings` and overlapped with the account panel already working next to it.
- The "Account" button icon in the chat header became a gear (it used to be a person icon) — for visual consistency with the gear button in the list.

### What's new in 2.0

- A **person-icon button** appeared in the chat header to the right of the session settings button — tapping it opens a fifth panel with account settings without leaving the chat.
- The "Account" panel has the **nickname** (display_name), **password change**, **Google** (Drive/Docs/Sheets/Gmail) with connection via the `_system` browser and disconnection, and **sign out**.
- The same resize mechanism as the other four panels: portrait — on top at full width, landscape — on the right at full height, size adjusted by dragging (100–90% of the screen).
- The profile and Google status load automatically every time the panel opens — no need to tap "refresh".

### What was in 1.9

- A chevron-↓ to the right of the chat title → opens the resizable assistants panel
- A "Create new assistant" button in the same panel
- In portrait — on top at full width, in landscape — on the right at full height

### What was in 1.8

- A **"+" (new branch)** button to the left of the assistant's name
- LoginView shows the real cause of a login error

Installing the APK over 1.9 works without a manual uninstall; on `INSTALL_FAILED_UPDATE_INCOMPATIBLE` — `adb uninstall com.shaerware.aisecretary`.

## Screenshot

<!-- Insert a screenshot of the mobile app -->
![Mobile App](images/mobile-app.png)

## Concept

The mobile app is a **separate Android client** (Vue 3 + Capacitor), not a PWA wrapper around the admin panel:

- **Hardcoded server** — `https://ai-sekretar24.ru`, no URL setup
- **JWT authentication** — the token is stored in Capacitor Preferences (not localStorage)
- **Role-based interface** — an admin sees all chats and controls, a regular user sees only shared chats
- **Mobile Instances** — the admin creates preconfigured instances (LLM, voice, prompt, RAG) and assigns them to users via ResourceShare
- **Default assistants** — at registration every user immediately gets a set of assistants (marketer, programmer, plus a lawyer and an accountant for their country — RU or KZ), without manual assignment
- **Projects** — projects and chats of the Telegram bot's workspace ([[Workroom]])
- **Streaming** — SSE streaming of responses
- **TTS** — reading messages aloud for all roles
- **Theme** — Night-eyes (warm brown/amber/gold), no switching

## App screens

### Login

- Fields: username + password
- No server URL setting
- On login, the config of the assigned Mobile Instance is loaded automatically (`GET /admin/mobile/my-config`)
- On success — redirect to `/chats`

### Chat List

**For an admin:**

| Element | Description |
|---------|----------|
| **Session list** | Cards: title, last message, count, date |
| **FAB (Floating Action Button)** | Create a new chat |
| **Delete** | Delete button on each card (with confirmation) |
| **Settings** | Button to go to Settings |

**For a regular user:**

| Element | Description |
|---------|----------|
| **Greeting** | A centered "Hi, {username}" in Claude style |
| **Input field** | Send the first message right from the screen |
| **Shared chats** | Cards of shared sessions only (`is_shared_with_me`) |
| **Auto-routing** | 1) Default mobile session → 2) First shared chat → 3) Create a new one |

### Chat

The main screen of a streaming conversation with the AI assistant.

#### Toolbar

| Button | Access | Description |
|--------|--------|----------|
| **Back** | Admin | Return to the chat list |
| **LLM provider** | Admin | Dropdown: Default / vLLM (Local) / ☁️ Cloud providers |
| **RAG collections** | Admin | Multi-select of knowledge base collections |
| **Export** | Admin | Copy / Download .md / Download .json |
| **New branch** | All | Create a new conversation branch |
| **Chat settings** | All | Panel with context files and the system prompt |
| **Web search** | All | Enables searching the internet for fresh information in this chat |
| **Branches** | All | Conversation branch tree |

#### Message actions

| Action | Admin | Regular |
|----------|-------|---------|
| **TTS** (read aloud) | ✓ | ✓ |
| **Copy** | ✓ | ✓ |
| **Edit** | ✓ | — |
| **Regenerate** (user msg) | ✓ | — |
| **Save to context** (assistant msg) | ✓ | — |
| **Summarize branch** | ✓ | — |
| **Delete from this message on** | ✓ | — |

#### Panels (side/bottom)

| Panel | Description |
|--------|----------|
| **Branches** | Message tree with navigation, switching between branches |
| **Context files** | Upload files (.txt, .md, .json, .csv, .py, .js, .ts, etc.) and attach them to the context |
| **Prompt** | Several named prompts ("roles") you can switch between: chips at the top + a text field; the `+` button creates a new one; the active prompt changes the assistant's behavior without losing the history. Available to all users, including non-admins with a write share on the chat. |

- In portrait mode the panels appear at the bottom (horizontal resize)
- In landscape — on the side (vertical resize)

#### Usage indicator

Below the input field there are two usage indicators:

- **Context** (a gradient bar): how many tokens of the model's window limit the current dialogue occupies. Green → yellow → red as it approaches the limit.
- **Claude period** (a thin orange-red bar at the bottom): the total number of tokens the user has spent in the current Anthropic billing period (from the 30th to the 30th). Purely informational, no limits or blocking. Source: `GET /admin/usage/me`.

#### Message input

- An auto-growing textarea (max 120px)
- Enter = send, Shift+Enter = new line
- Pasted code is detected automatically and shown as a chip with the language and line count
- A Stop button during streaming

#### File upload (v1.5+)

The paperclip button sits between the input field and the send button (as in the web version).

| Format | Processing |
|--------|-----------|
| **Images** (JPEG, PNG, WebP, GIF) | OCR (pytesseract, ru+en) |
| **PDF** | Text extraction (pdfplumber, up to 50 pages) |
| **Excel** (.xlsx, .xls) | Data extraction (openpyxl, up to 10 sheets × 500 rows) |
| **Word** (.docx, .doc) | Text extraction (python-docx) |
| **Text** (.txt, .csv, .md, .json, .xml, .html, .log, .yaml, .yml) | Read as UTF-8 |

- Maximum file size: **300 MB**
- Several files at once
- Attached files are shown as chips with the name and a thumbnail
- When the message is sent, the backend inserts the extracted text into the LLM context
- The same endpoint as in the web version is used: `POST /admin/chat/sessions/{id}/upload-image`

### Projects

- The «Projects» item is visible only if there is a Telegram bot with a workspace that is linked or available for linking
- Linking: «Connect» → send `/link CODE` to the bot
- A project chat opens in the regular chat screen marked «📁 project»; the project prompt and the bot's model are set by the server

### Settings

- Username and role (read-only)
- Sign-out button
- Version information

## Mobile Instances (management in the admin panel)

The administrator creates and configures mobile app instances on the **Mobile App** page of the admin panel (`MobileAppView`).

### Instance list

| Element | Description |
|---------|----------|
| **Indicator** | Green = enabled, gray = disabled |
| **Name** | Instance name |
| **Description** | Short description |
| **Sharing** | Users icon + number of assigned users |

### Creating / editing an instance

| Parameter | Description | Default |
|----------|----------|--------------|
| **Name*** | Instance name | — |
| **Description** | Description | — |
| **LLM Backend** | Dropdown: Local vLLM / ☁️ Cloud providers | `vllm` |
| **Persona** | One of the personas ([[Personas]]) | — no persona — |
| **System prompt** | Custom prompt for the assistant | — |
| **TTS Engine** | Speech synthesis engine (xtts, piper, openvoice) | `xtts` |
| **TTS Voice** | Voice for reading aloud | `anna` |
| **RAG Mode** | RAG mode: all / selected / off | `all` |
| **Knowledge collections** | Multi-select of collections (when mode=selected) | — |
| **Rate Limit** | Request limit (count / hours) | Unlimited |

### Detail tabs

| Tab | Contents |
|---------|-----------|
| **Settings** | ID, name, description, TTS, rate limit |
| **AI** | LLM backend, persona, system prompt |
| **RAG** | RAG mode, list of collections (badges) |

### Assigning users (ResourceShare)

The **"Share"** button opens the ResourceShareDialog:
- Pick a user from the list
- Access level: `view` (read-only) or `edit` (editing)
- The assigned user sees the instance via `GET /admin/mobile/my-config`
- A user can be assigned to several instances (assistants); the list is `GET /admin/mobile/my-instances`
- The assistant's settings are shared, but each user has their own dialogue: a private session is created via `GET /admin/mobile/instances/{id}/my-session`

## Data flows

### Authorization

```
LoginView → POST /admin/auth/login → JWT
         → Capacitor Preferences.set("token", jwt)
         → Decode JWT → {user_id, role, workspace_id}
         → GET /admin/mobile/my-config → MobileInstanceConfig
         → router.push("/chats")
```

### Sending a message (admin with an LLM override)

```
ChatInput → sendMessage(content)
         → overrides: {llm_backend: "cloud:123", rag_mode: "selected", knowledge_collection_ids: [1,2]}
         → POST /admin/chat/sessions/{id}/stream (SSE)
            body: {content, mobile_instance_id, ...overrides}
         → SSE chunks: "chunk" → streamingContent accumulates
         → SSE "assistant_message" → commit to messages array
```

### Uploading a file into a message

```
ChatInput (📎) → pick files → chatApi.uploadImage(sessionId, file)
             → POST /admin/chat/sessions/{id}/upload-image (FormData)
             → Backend: save + extract text (OCR/PDF/Word/Excel)
             → Response: {image: {id, url, ocr_text, original_name, ...}}
             → Show a chip with the file name
             → sendMessage(content) → streamMessage({content, image_ids: [...]})
             → Backend: file text is injected into the LLM context
```

### Assigning to a user

```
Admin: POST /admin/mobile/instances → create an instance
Admin: POST /admin/mobile/instances/{id}/shares → {user_id, permission: "edit"}
User:  GET /admin/mobile/my-config → {id, name, llm_backend, system_prompt, ...}
User:  Defaults applied to all new chat sessions (source="mobile", source_id=instanceId)
```

## API (Mobile Module)

### Instances

| Method | Path | Description | Access |
|--------|------|----------|--------|
| `GET` | `/admin/mobile/instances` | List instances | channels:view |
| `POST` | `/admin/mobile/instances` | Create an instance | channels:edit |
| `GET` | `/admin/mobile/instances/{id}` | Get an instance | channels:view |
| `PUT` | `/admin/mobile/instances/{id}` | Update an instance | channels:edit |
| `DELETE` | `/admin/mobile/instances/{id}` | Delete an instance (cascades to shares) | channels:edit |

### User configuration

| Method | Path | Description | Access |
|--------|------|----------|--------|
| `GET` | `/admin/mobile/my-config` | Config of the instance assigned to the current user | chat:view |
| `GET` | `/admin/mobile/my-instances` | All instances assigned to the current user | chat:view |
| `GET` | `/admin/mobile/instances/{id}/my-session` | Find or create the user's personal session with this assistant | chat:view |

### Sharing (ResourceShare)

| Method | Path | Description | Access |
|--------|------|----------|--------|
| `GET` | `/admin/mobile/instances/{id}/shares` | List assignments | channels:view |
| `POST` | `/admin/mobile/instances/{id}/shares` | Assign a user | channels:edit |
| `PUT` | `/admin/mobile/instances/{id}/shares/{user_id}` | Change the access level | channels:edit |
| `DELETE` | `/admin/mobile/instances/{id}/shares/{user_id}` | Remove an assignment | channels:edit |

## Technology stack

| Component | Technology |
|-----------|-----------|
| **Framework** | Vue 3 + Composition API + TypeScript |
| **Build** | Vite 7 |
| **Native** | Capacitor 8 (Android) |
| **CSS** | TailwindCSS 4 |
| **State** | Pinia |
| **Router** | Vue Router (hash history) |
| **Markdown** | marked + DOMPurify |

## Build and deploy

```bash
cd mobile && npm install           # Install dependencies
cd mobile && npm run build         # Build (vue-tsc + vite)
cd mobile && npx cap sync android  # Sync with the Android project
cd mobile && npx cap open android  # Open in Android Studio → Build APK
```

**App ID**: `com.shaerware.aisecretary`
**Size**: ~77KB gzipped (vs ~2MB for the admin panel)

## Differences from the admin panel

| Characteristic | Admin panel | Mobile app |
|----------------|-------------|---------------------|
| **Platform** | PWA (browser) | Native Android (Capacitor) |
| **Server URL** | Configurable | Hardcoded (`ai-sekretar24.ru`) |
| **JWT storage** | localStorage | Capacitor Preferences |
| **Features** | Full system management | Chat only |
| **Demo mode** | Yes (VITE_DEMO_MODE) | No |
| **Themes** | Light/dark | Night-eyes only |
| **i18n** | ru/en/kk | ru only |
| **Size** | ~2MB gzipped | ~77KB gzipped |

---

**See also:** [[Chat]], [[Chat-Sharing]], [[RBAC]], [[Cloud-LLM-Providers]], [[Wiki-RAG]]
