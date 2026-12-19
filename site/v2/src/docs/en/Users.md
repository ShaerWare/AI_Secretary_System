<!--
source: 293e6f711180
name: Users and invitations
description: Managing users, roles, invite links and sessions on the Users page of the Sekretar24 admin panel, plus the CLI tool and the API.
-->
# User Management

Manage users, roles, invitations and sessions on the Users page of the admin panel.

## Screenshot

<!-- Insert a screenshot of the Users page -->
![Users](images/users.png)

## Concept

The Users page (`UsersView.vue`) is the single place to manage your team:

- **Workspace members** — a table with roles, statuses, dates
- **Role changes** — right from the table via a dropdown
- **Invitation system** — create invite links with settings
- **Self-registration** — visitors create their own accounts with the `member` role (only their own chats), see [[Registration]]
- **Safeguards** — you cannot change your own role, delete yourself or the workspace owner

## Users page

### Workspace information

A card at the top of the page with 3 metrics:

| Metric | Description |
|---------|----------|
| **Name** | Workspace name |
| **Members** | Number of members |
| **Created** | Creation date |

### Members table

| Column | Description |
|---------|----------|
| **Name** | Display name (👑 icon for the workspace owner) |
| **Username** | User login |
| **Role** | Dropdown selector (interactive for the manage level) |
| **Joined** | Date added |
| **Last login** | Date and time of the last login |
| **Tokens** | How many Claude tokens the user spent in the current period (from the 30th to the 30th). Source: `GET /admin/usage/by-user`. A dash (—) if there were no requests in the period |
| **Status** | Active (green) / Inactive (gray) |
| **Actions** | Delete button (manage level only) |

**Role badge colors:**

| Role | Color |
|------|------|
| owner | Amber |
| admin | Red |
| operator | Blue |
| viewer | Gray |

**Error protection:**
- You cannot change your own role
- You cannot change the workspace owner's role
- You cannot delete yourself
- You cannot delete the owner

### Invitations (Invites)

> The section is visible only to users with the `manage` level for the `users` module.

#### Invitations table

| Column | Description |
|---------|----------|
| **Role** | Role for the new user (badge) |
| **Email** | Recipient email (optional) |
| **Usage** | Counter: current / maximum |
| **Expires** | Expiration date (or "never") |
| **Status** | Active (green) / Expired (gray) |
| **Actions** | Copy link / Delete |

#### Creating an invitation (InviteDialog)

| Parameter | Description | Default |
|----------|----------|--------------|
| **Role** | Dropdown list (except owner) | — |
| **Email** | Recipient email (optional) | — |
| **Max uses** | Limit of sign-ups via the link | Unlimited |
| **Expires in** | 24h / 3 days / 7 days / 30 days / Never | — |

The generated link: `{origin}#/invite/{invite_code}`

#### Signing up by invitation (InviteView)

The recipient opens the link and sees a form:

1. Invitation details (workspace, role, expiration)
2. Display Name (optional)
3. Username (required, allowed characters: a-z, 0-9, `-._`)
4. Password (min. 6 characters)
5. Password confirmation

After sign-up — automatic login and a redirect to `/chat`.

## Roles and permissions

### System roles

| Role | Description | Deletion |
|------|----------|----------|
| **owner** | System owner, full access to all modules | Not allowed |
| **admin** | Full access to all modules | Not allowed |
| **operator** | Read + write resources | Not allowed |
| **viewer** | Read only | Not allowed |
| **member** | Self-registered users: only their own chats (`chat: edit`). Permissions are reset to this set on every startup | Not allowed |

Custom roles with any set of permissions can be created via the API.

### Permission structure

Permissions are `{module: level}` pairs:

**Levels** (hierarchy):
- `view` (1) — read only
- `edit` (2) — read + write
- `manage` (3) — full control (includes view + edit)

**Modules:**
`chat`, `channels`, `knowledge`, `llm`, `tts`, `sales`, `system`, `users`, `speech`, `gsm` and others.

> In cloud mode (`DEPLOYMENT_MODE=cloud`) the `speech` and `gsm` modules are hidden.

### Mapping to legacy roles

The CLI tool `manage_users.py` uses legacy roles. The mapping:

| Legacy (users.role) | Workspace (roles.name) |
|---------------------|----------------------|
| admin | admin |
| user | operator |
| web | operator |
| guest | viewer |
| member | member |

## Sessions and authentication

### JWT tokens

| Parameter | Value |
|----------|----------|
| **Algorithm** | HS256 |
| **Lifetime** | 24 hours (default) |
| **Contents** | username, user_id, role, workspace_id, exp, iat, jti |
| **Storage** | `localStorage['admin_token']` (admin panel), Capacitor Preferences (mobile) |

### Session management

Every login creates a record in the `user_sessions` table with a JTI (JWT ID). This enables:

- **Viewing active sessions** — `GET /admin/auth/sessions`
- **Revoking a specific session** — `DELETE /admin/auth/sessions/{jti}`
- **Bulk revocation** — all sessions are invalidated on a password change or deactivation
- **Auto-cleanup** — the `session-cleanup` background task removes expired sessions older than 7 days

### Caching

Three in-memory caches for performance:
- **SessionCache** — JTI → user_id (fast revocation check)
- **PermissionsCache** — role_name → {module: level}
- **MemberRoleCache** — (user_id, workspace_id) → role_name

## CLI tool

```bash
python scripts/manage_users.py list                          # List users
python scripts/manage_users.py create alice pass123 --role admin  # Create a user
python scripts/manage_users.py set-password alice newpass     # Change password
python scripts/manage_users.py set-role alice operator        # Change role
python scripts/manage_users.py disable alice                  # Deactivate
python scripts/manage_users.py enable alice                   # Activate
python scripts/manage_users.py delete alice                   # Delete
```

`list` output: ID, Username, Role, WS Role, Active, Display Name, Last Login.

## API

### Authentication

| Method | Path | Description | Access |
|-------|------|----------|--------|
| `POST` | `/admin/auth/login` | Login (username + password) | Rate-limited |
| `GET` | `/admin/auth/me` | Current user | Authenticated |
| `GET` | `/admin/auth/profile` | Full profile | Authenticated |
| `PUT` | `/admin/auth/profile` | Update display name | Authenticated (except guest) |
| `POST` | `/admin/auth/change-password` | Change password (revokes all sessions) | Authenticated (except guest) |
| `GET` | `/admin/auth/sessions` | Active sessions | Authenticated |
| `DELETE` | `/admin/auth/sessions/{jti}` | Revoke a session | Authenticated |
| `GET` | `/admin/auth/permissions` | Current user's permissions | Authenticated |
| `GET` | `/admin/auth/signup/config` | Whether self-registration is enabled | Public |
| `POST` | `/admin/auth/signup/challenge` | Anti-bot check challenge | Public |
| `POST` | `/admin/auth/register` | Self-registration (see [[Registration]]) | Rate-limited |
| `POST` | `/admin/auth/recover` | Access recovery with the 12 words | Rate-limited |

### Workspace and members

| Method | Path | Description | Access |
|-------|------|----------|--------|
| `GET` | `/admin/workspace` | Workspace information | users:view |
| `GET` | `/admin/workspace/members` | List of members | users:view |
| `PUT` | `/admin/workspace/members/{user_id}/role` | Change a member's role | users:manage |
| `DELETE` | `/admin/workspace/members/{user_id}` | Remove a member | users:manage |

### Invitations

| Method | Path | Description | Access |
|-------|------|----------|--------|
| `POST` | `/admin/workspace/invites` | Create an invitation | users:manage |
| `GET` | `/admin/workspace/invites` | List invitations | users:manage |
| `DELETE` | `/admin/workspace/invites/{id}` | Delete an invitation | users:manage |
| `GET` | `/admin/workspace/invites/{code}/info` | Invitation details | Public |
| `POST` | `/admin/workspace/invites/accept` | Sign up by invitation | Rate-limited |

### Roles

| Method | Path | Description | Access |
|-------|------|----------|--------|
| `GET` | `/admin/roles` | List roles with permissions | users:manage |
| `POST` | `/admin/roles` | Create a custom role | users:manage |
| `GET` | `/admin/roles/{id}` | Get a role | users:manage |
| `PUT` | `/admin/roles/{id}` | Update a role | users:manage |
| `DELETE` | `/admin/roles/{id}` | Delete a custom role | users:manage |

---

**See also:** [[RBAC]], [[Settings]], [[Data-Privacy]]
