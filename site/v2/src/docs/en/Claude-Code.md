<!--
source: 81f1b1c1748c
name: Claude Code in the admin panel
description: A WebSocket terminal for the Claude Code CLI built into the admin panel: send prompts and watch streaming text, model thinking and tool calls in the browser.
-->
# Claude Code (Web UI)

A WebSocket terminal for the Claude Code CLI built into the admin panel. It lets administrators work with Claude Code directly from the browser: send prompts and see streaming text output, model thinking, tool calls, and their results.

**Access:** admin only | **Location:** integrated into the Chat View

## Concept

Claude Code Web UI is a browser interface to the Claude Code CLI. Instead of working in a terminal, the administrator interacts with Claude over a WebSocket connection in the admin panel.

Architecture:

```
Browser (Vue 3)  ←→  WebSocket  ←→  Orchestrator  ←→  Claude CLI (subprocess)
                     /admin/claude-code/ws              claude -p --output-format stream-json
```

Process:
1. The user enters a prompt in the interface
2. The Orchestrator launches the Claude CLI as a subprocess with the flags `--output-format stream-json --verbose --permission-mode acceptEdits`
3. The CLI writes an NDJSON stream of events to stdout
4. The Orchestrator parses each line and relays the events over the WebSocket
5. The frontend displays text, thinking, and tools in real time

The CLI's working directory is limited to a list of allowed paths (`_ALLOWED_CWDS`). Default: the project directory `/opt/ai-secretary` (`/app` in Docker).

**Projects.** Besides the built-in directories you can save your own projects: local (a path on this server) or SSH (host, user, port, key) — in that case the `claude` command runs on the remote machine over SSH. The project is chosen when the session starts (`project_id`).

## Connecting

### WebSocket

**URL:** `ws://{host}/admin/claude-code/ws?token=<jwt>`

Authentication uses a JWT token in the `token` query parameter. The token is checked by the `_ws_auth()` function:
- Decodes the JWT via `decode_token()`
- Checks the username against the `_ALLOWED_USERS` list
- On error, the connection is closed with code `4003`

If the same user connects again, the previous connection is closed with code `4001` (replaced by the new one).

### Exchange protocol

**Client → Server** (JSON):

| Action | Fields | Description |
|----------|------|----------|
| `start` | `prompt`, `cwd?`, `context_files?`, `project_id?`, `chat_session_id?`, `kanban_task_id?` | New session. Creates a DB record and launches the CLI; can be linked to a chat and a kanban task |
| `message` | `prompt`, `session_id?`, `cli_session_id?` | Continue a session (resume). Requires `session_id` or `cli_session_id` |
| `abort` | — | Forcefully terminate the process (`kill`) |
| `save_transcript` | `session_id`, `transcript` | Save the session transcript to the DB |

**Context files** (`context_files`) — an array of `{name, content}` objects. They are written to a temporary directory whose path is passed to the CLI via `--add-dir`. The file contents are prepended to the prompt.

## Event types

**Server → Client** (JSON over WebSocket):

### Initialization

| Type | Fields | Description |
|-----|------|----------|
| `session_created` | `session` | DB session created (contains `id`) |
| `session_init` | `session_id`, `model`, `tools`, `mcp_servers` | CLI initialized, metadata received |

### Streaming output

| Type | Fields | Description |
|-----|------|----------|
| `text_delta` | `text` | A fragment of the text response (incremental) |
| `thinking_delta` | `text` | A fragment of model thinking (extended thinking) |

### Tools

| Type | Fields | Description |
|-----|------|----------|
| `tool_use_start` | `tool_use_id`, `name` | Start of a tool call (Read, Write, Bash, etc.) |
| `tool_use_input` | `tool_use_id`, `name`, `input` | Full call parameters |
| `tool_use_input_delta` | `partial_json` | Incremental parameter input (JSON streaming) |
| `tool_result` | `tool_use_id`, `content`, `is_error` | Tool execution result |

### Completion

| Type | Fields | Description |
|-----|------|----------|
| `done` | `session_id`, `cost_usd`, `duration_ms`, `result` | Successful completion |
| `error` | `error` | Error (timeout, invalid request, etc.) |
| `aborted` | — | Process aborted by the user |

### CLI event mapping

The Orchestrator translates the CLI's NDJSON events into WebSocket events:

| CLI event (`type`) | WebSocket event | Note |
|---------------------|-----------------|------------|
| `system` | `session_init` | Extracts `session_id`, `model`, `tools` |
| `assistant` (text) | `text_delta` | Non-streaming fallback |
| `assistant` (thinking) | `thinking_delta` | Non-streaming fallback |
| `assistant` (tool_use) | `tool_use_input` | Full tool_use block |
| `content_block_start` (tool_use) | `tool_use_start` | Start of a streaming call |
| `content_block_delta` (text) | `text_delta` | Streaming text |
| `content_block_delta` (thinking) | `thinking_delta` | Streaming thinking |
| `content_block_delta` (input_json) | `tool_use_input_delta` | Parameter streaming |
| `user` (tool_result) | `tool_result` | Result + turn counter |
| `result` | `done` | Final result + cost |

## Session management

Each Claude CLI run creates a record in the `claude_code_sessions` table (the `ClaudeCodeSession` model).

### Session lifecycle

1. **Creation** — on `action: "start"` a DB record is created with the default status
2. **Activity** — on `action: "message"` the status is updated to `active`
3. **Completion** — `completed` (exit code 0), `error` (exit code != 0), `aborted` (kill)

Metadata is updated as the session runs: `cli_session_id` (for resume), `model`, `total_turns`.

### Resume

The `message` action with a `cli_session_id` launches the CLI with the `--resume {session_id}` flag, continuing the dialogue from where it left off.

## Frontend

### The `useClaudeCode` composable

A global singleton (state is preserved across route changes). It exports reactive variables and functions:

**State:**

| Variable | Type | Description |
|------------|-----|----------|
| `isActive` | `boolean` | Claude Code mode is enabled |
| `isConnected` | `boolean` | WebSocket connection is established |
| `isProcessing` | `boolean` | The CLI is processing a request |
| `cliSessionId` | `string?` | CLI session ID (for resume) |
| `dbSessionId` | `string?` | DB record ID |
| `streamingText` | `string` | Current response text (accumulated) |
| `thinkingText` | `string` | Current thinking (accumulated) |
| `currentToolBlocks` | `CcToolBlock[]` | Current tool blocks |
| `messages` | `CcMessage[]` | Message history |
| `currentModel` | `string?` | Claude model (e.g. `claude-opus-4-6`) |
| `error` | `string?` | Error text |
| `workingDir` | `string` | CLI working directory |
| `projectId` | `number?` | Selected project |
| `chatSessionId` | `string?` | Linked chat |
| `kanbanTaskId` | `number?` | Linked kanban task |
| `pendingContextFiles` | `CcContextFile[]` | Files for the first request |

**Functions:**

| Function | Description |
|---------|----------|
| `toggle()` | Turn Claude Code mode on/off (connect/disconnect + reset) |
| `newSession()` | Start a new session (abort the current process, reset state) |
| `connect()` | Open the WebSocket connection |
| `disconnect()` | Close the WebSocket connection |
| `sendMessage(prompt)` | Send a prompt. The first call is `start` (with cwd and files), subsequent ones are `message` (resume) |
| `abort()` | Abort the current process |

### Demo mode

In demo mode (`VITE_DEMO_MODE=true`) the WebSocket is not used. Instead, `_demoSimulate()` emulates an event stream with delays (200–2600 ms): thinking, text, a Read tool call, its result, completion.

## Limitations

| Limitation | Description |
|-------------|----------|
| **One WebSocket per user** | On reconnect, the old WebSocket is closed (code `4001`) |
| **Admin only** | REST endpoints require the `claude_code:manage` permission. The WebSocket checks `_ALLOWED_USERS` |
| **User whitelist** | `_ALLOWED_USERS` — a hard-coded set of usernames with WebSocket access |
| **Restricted directories** | The CLI works only in `_ALLOWED_CWDS`: `/opt/ai-secretary`, `/app`, `/root`, `/tmp` (and in the paths of saved projects) |
| **Silence timeout** | 5 minutes without CLI output → timeout error |
| **Maximum turns** | `--max-turns 50` — a limit on the number of CLI iterations |
| **One process per user** | A repeated `start`/`message` while a process is active returns an error |

## API endpoints

### WebSocket

| Endpoint | Description |
|----------|----------|
| `WS /admin/claude-code/ws?token=<jwt>` | Main WebSocket for interacting with the Claude CLI |

### REST (admin-only)

| Endpoint | Method | Description |
|----------|-------|----------|
| `/admin/claude-code/sessions` | `GET` | List the current user's sessions |
| `/admin/claude-code/sessions/by-chat/{chat_session_id}` | `GET` | Sessions linked to a chat |
| `/admin/claude-code/sessions/{id}` | `GET` | Details of a specific session |
| `/admin/claude-code/sessions/{id}/transcript` | `GET` | Session with its full transcript |
| `/admin/claude-code/sessions/{id}` | `PATCH` | Change `title`, `kanban_task_id`, `chat_session_id` |
| `/admin/claude-code/sessions/{id}` | `DELETE` | Delete a session |
| `/admin/claude-code/directories` | `GET` | List of allowed working directories and the default directory |
| `/admin/claude-code/projects` | `GET` | Projects: built-in directories + saved ones |
| `/admin/claude-code/projects` | `POST` | Create a project (`name`, `path`, `type`: `local` or `ssh`; for SSH — `ssh_host`, `ssh_user`, `ssh_port`, `ssh_key_path`) |
| `/admin/claude-code/projects/{id}` | `DELETE` | Delete a project |

### Response format

**GET /sessions:**
```json
{
  "sessions": [
    {"id": "...", "title": "...", "cli_session_id": "...", "model": "...", "status": "completed", "total_turns": 5}
  ]
}
```

**GET /directories:**
```json
{
  "directories": ["/opt/ai-secretary", "/app", "/root", "/tmp"],
  "default": "/opt/ai-secretary"
}
```

## RBAC

| Operation | Required role |
|----------|----------------|
| WebSocket connection | admin + `_ALLOWED_USERS` whitelist |
| List sessions | admin |
| Session details | admin |
| Delete a session | admin |
| List directories | admin |
| Projects (list, create, delete) | admin |

Guests and users with the `user`, `web`, and `guest` roles have no access to Claude Code.

---

← [[Settings]] | [[Home]] →
