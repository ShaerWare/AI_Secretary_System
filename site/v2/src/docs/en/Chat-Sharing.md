<!--
source: b72a9e404f96
name: Chat sharing
description: Share admin panel chat sessions with other users with read or write access, pinned to a dialogue branch, and let recipients fork their own copy.
-->
# Chat Sharing

Chat sharing lets users of the system share chat sessions with each other. The owner of a chat can grant other users read or write access, and the recipient can create their own copy (fork) of the shared chat.

## Concept

In a multi-user system there is often a need to work together on dialogues with the AI. Chat Sharing solves this:

- **Collaboration** — several users can work with one chat
- **Two access levels** — `read` (view only) and `write` (view + send messages)
- **Pinned to a branch** — when a chat is shared, the current dialogue branch is fixed (`branch_message_id`); the recipient sees only messages up to that point
- **Fork** — the recipient can create a deep copy of the chat for themselves to continue the dialogue independently
- **Admin chats only** — only sessions with `source=admin` (chats from the admin panel) can be shared; bots (Telegram, WhatsApp, Widget) are not shared

## How to share a chat

### Opening the dialog

1. Open the chat you need in the **Assistants** section
2. Click the **Share** button in the chat header (or on the zen mode icon bar)
3. The `ChatShareDialog` modal window opens

### Choosing a user

At the top of the dialog:

1. **Search field** — start typing a username or display name
2. **Dropdown list** — filtered users (users who already have access, and you yourself, are excluded automatically)
3. **Permission choice** — `read` or `write` via a `<select>`
4. **Add button** (UserPlus) — add the selected user

### Managing existing shares

Below the add form there is a list of users who have access:

| Element | Description |
|---------|----------|
| **User name** | display_name or username, with an @username caption |
| **Permission badge** | `read` (blue) or `write` (yellow) — clicking toggles between levels |
| **Delete** | Trash2 button — revokes access |

### Indicators in the chat list

- **Share counter** — shared chats show the number of recipients
- **Label** — chats that have been shared with you are marked as `is_shared_with_me`
- **Access level** — the `share_permission` field shows your rights: `owner`, `read`, or `write`

## Access management

### Who can share

| Role | Can share | Note |
|------|-------------------|------------|
| **admin** | Yes, any sessions | Full access to all chats |
| **user** | Yes, own sessions | Only chats with `owner_id = user.id` |
| **web** | Yes, own sessions | Same as user |
| **guest** | No | Guests cannot share |

### Who a chat can be shared with

The candidate list (`GET /admin/chat/shareable-users`) includes:
- All **active** users (`is_active=True`)
- Of any role except **guest** (guests are excluded)
- The current user is excluded from the list (you can't share with yourself)

Self-registered users (see [[Registration]]) cannot share chats and do not see the user list.

### What the recipient sees

- **read** — can view the messages of the shared branch, but cannot send new messages or delete the session
- **write** — can view messages and send new ones to the shared branch
- The recipient **cannot** delete a shared session — only the owner or an admin can
- The recipient sees only messages within the pinned branch (`branch_message_id`)

### Branch Snapshot

When a chat is shared, the system automatically:
1. Finds the last active message in the current branch
2. Writes its `id` to the `branch_message_id` field of the share record
3. The recipient sees only messages from the root up to that branch point
4. Branch switching (`switch_branch`) for users the chat is shared with is limited to the visible area

### Forking a session

Any user with access (except guest) can create a **deep copy** of the chat:

1. Call `POST /admin/chat/sessions/{id}/fork` with an optional `title`
2. The system creates a full copy of the session (messages, prompt, context files)
3. The new chat belongs to the calling user (`owner_id = user.id`)
4. Further changes to the original and the fork are independent

## API endpoints

| Method | Path | Description |
|-------|------|----------|
| `GET` | `/admin/chat/sessions/{id}/shares` | List a session's shares (owner/admin) |
| `POST` | `/admin/chat/sessions/{id}/shares` | Share a session with a user |
| `PUT` | `/admin/chat/sessions/{id}/shares/{user_id}` | Change the access level (read/write) |
| `DELETE` | `/admin/chat/sessions/{id}/shares/{user_id}` | Revoke access |
| `POST` | `/admin/chat/sessions/{id}/fork` | Fork (deep copy) a session |
| `GET` | `/admin/chat/shareable-users` | List of users a chat can be shared with |

### Request body: `POST .../shares`

```json
{
  "user_id": 2,
  "permission": "read"
}
```

`permission` — `"read"` (default) or `"write"`.

### Request body: `PUT .../shares/{user_id}`

```json
{
  "permission": "write"
}
```

### Request body: `POST .../fork`

```json
{
  "title": "Chat copy (optional)"
}
```

### Responses

- `GET .../shares` — `{ "shares": [{ id, session_id, user_id, permission, shared_by, shared_at, username, display_name }] }`
- `POST .../shares` — `{ "share": { ... } }`
- `PUT .../shares/{user_id}` — `{ "status": "ok" }`
- `DELETE .../shares/{user_id}` — `{ "status": "ok" }`
- `POST .../fork` — `{ "session": { id, title, ... } }`

## RBAC

### Actions by role

| Action | admin | user | web | guest |
|----------|-------|------|-----|-------|
| Share own chat | Yes | Yes | Yes | No |
| Share someone else's chat | Yes | No | No | No |
| Change share permissions | Yes (any) | Yes (own) | Yes (own) | No |
| Delete a share | Yes (any) | Yes (own) | Yes (own) | No |
| Fork a shared chat | Yes | Yes | Yes | No |
| View a shared chat | Yes | Yes | Yes | No |
| Delete a shared session | Yes | Own only | Own only | No |

### Data model

Table `chat_session_shares`:

| Field | Type | Description |
|------|-----|----------|
| `id` | INTEGER PK | Primary key |
| `session_id` | VARCHAR(50) FK | Reference to `chat_sessions.id` (CASCADE) |
| `user_id` | INTEGER FK | Reference to `users.id` (CASCADE) — the recipient |
| `permission` | VARCHAR(10) | `"read"` or `"write"` |
| `shared_by` | INTEGER FK | Reference to `users.id` — who shared it (SET NULL) |
| `shared_at` | DATETIME | Time of sharing |
| `branch_message_id` | VARCHAR(50) | ID of the branch's last message at the time of sharing |

Unique index: `(session_id, user_id)` — a user can have only one access record per session.

---

← [[Chat]] | [[Settings]] →
