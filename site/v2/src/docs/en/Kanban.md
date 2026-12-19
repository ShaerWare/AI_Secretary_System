<!--
source: 053b5670ffbd
name: Kanban Task Board
description: The built-in Sekretar24 kanban board: drag-and-drop columns, cards with checklists, task dependencies, a Gantt roadmap, API and access roles.
-->
# Kanban (Tasks)

A kanban board for managing project tasks: drag & drop columns, cards with checklists, dependencies between tasks, and a Gantt roadmap.

## Screenshot

<!-- Insert a screenshot of the Kanban page -->
![Kanban](images/kanban.png)

## Concept

A built-in task management system in the **Trello/Kanban** style. It provides:

- **Visual management** — dragging cards between status columns
- **Private tasks** — a new task is visible only to its author until it is moved or its status is changed
- **Multiple boards** — «Local Tasks» and project boards linked to GitHub repositories (two-way Issues sync)
- **Checklists** — subtasks inside each card with completion tracking
- **Dependencies** — "blocks / depends on" links between tasks
- **Roadmap** — visualizing tasks on a Gantt timeline
- **Tags and assignment** — filtering and grouping tasks by assignee and label

## Task Statuses

There are 5 statuses (`KanbanTaskStatus`) and 4 columns on the board — drafts (`draft`) are shown in the «To Do» column:

| Status | Value | Description |
|--------|----------|----------|
| **Draft** | `draft` | Draft — visible only to its author; there is no separate column (the status is kept for old tasks) |
| **To Do** | `todo` | Planned — ready to be worked on |
| **In Progress** | `in_progress` | In progress — the task is being worked on |
| **Review** | `review` | Under review — awaiting review |
| **Done** | `done` | Done — the task is complete |

A task is created with the «+» button in a column header — with that column's status (`todo` by default) and the `is_private=true` flag. It becomes public automatically on its first status change or move on the board (to any status except `draft`).

## Kanban Board

A visual board with columns by status (`KanbanBoard.vue`):

| Feature | Description |
|---------|----------|
| **Columns by status** | 4 columns: «To Do», «In Progress», «Review», «Done» |
| **Drag & Drop** | Dragging cards between columns changes their status and position |
| **Card order** | Within a column, tasks are ordered by the `position` field |
| **Auto-refresh** | The task list refreshes after every action |

Dragging a card calls `POST /admin/kanban/reorder` with the new status and position.

### Frontend Components

| Component | Purpose |
|-----------|------------|
| `KanbanView.vue` | Main page — the list of boards on the left, switching between the board and the roadmap |
| `KanbanBoard.vue` | Board with columns and drag & drop |
| `KanbanCard.vue` | Task card in a column |
| `KanbanCardDetail.vue` | Modal window with task details |
| `KanbanTaskForm.vue` | Task create/edit form |
| `KanbanRoadmap.vue` | Gantt roadmap (timeline) |
| `KanbanStatusBadge.vue` | Color-coded status badge |
| `KanbanProjectForm.vue` | Project create/settings form (GitHub repository) |

## Task Card

The `KanbanTask` model (`kanban_tasks` table):

| Field | Type | Description |
|------|-----|----------|
| `id` | int | Unique identifier |
| `title` | string(500) | Task title (required) |
| `description` | text | Task description (markdown) |
| `status` | string(20) | Status: `draft`, `todo`, `in_progress`, `review`, `done` |
| `is_private` | bool | Private task — visible only to its author and admins (default `true`) |
| `assignee` | string(100) | Assignee (username) |
| `created_by` | string(100) | Task author |
| `start_date` | string(10) | Start date (`YYYY-MM-DD` format) |
| `due_date` | string(10) | Deadline (`YYYY-MM-DD` format) |
| `position` | int | Position in the column for drag-reorder (default `0`) |
| `tags` | JSON text | Array of tags in JSON format (`["backend", "urgent"]`) |
| `owner_id` | int | FK to the owning user (permission checks) |
| `project_id` | int | FK to the project (`kanban_projects.id`); empty — «Local Tasks» |
| `github_issue_number` | int | Number of the linked GitHub Issue |
| `workspace_id` | int | FK to the workspace |
| `created` | datetime | Creation date |
| `updated` | datetime | Last update date |

### Task Visibility

- **Private tasks** (`is_private=true`) — visible only to their author (`owner_id`) and administrators
- **Public tasks** (`is_private=false`) — visible to all users
- The `GET /admin/kanban/tasks` endpoint filters tasks via `get_visible_tasks_for_project(project_id, user_id, is_admin)`; the `project_id` parameter selects the board

## Checklists

Each task can contain a list of subtasks — a checklist. The `KanbanChecklistItem` model (`kanban_checklist_items` table):

| Field | Type | Description |
|------|-----|----------|
| `id` | int | Unique identifier |
| `task_id` | int | FK to the task (`kanban_tasks.id`) |
| `text` | string(500) | Checklist item text |
| `is_done` | bool | Whether the item is done (default `false`) |
| `position` | int | Order in the list |

### Checklist Actions

| Action | Endpoint | Description |
|----------|----------|----------|
| Add item | `POST /admin/kanban/tasks/{task_id}/checklist` | Creates a new checklist item |
| Toggle | `PATCH /admin/kanban/checklist/{item_id}/toggle` | Checks/unchecks the item (`is_done`) |
| Delete | `DELETE /admin/kanban/checklist/{item_id}` | Deletes the item |

When a task is deleted, all its checklist items are deleted in cascade (`CASCADE`).

## Dependencies

Links between tasks of the **"blocks / depends on"** kind. The `KanbanTaskDependency` model (`kanban_task_dependencies` table):

| Field | Type | Description |
|------|-----|----------|
| `blocker_id` | int | FK — the blocking task (PK, `kanban_tasks.id`) |
| `dependent_id` | int | FK — the dependent task (PK, `kanban_tasks.id`) |

Composite primary key: `(blocker_id, dependent_id)`.

### Rules

- The **blocker** task blocks the **dependent** task
- You cannot create a dependency on another user's **private** task (only the author and an admin can)
- Trying to create a duplicate dependency returns a `409 Conflict` error
- When a task is deleted, all its dependencies are deleted in cascade (`CASCADE`)

### Actions

| Action | Endpoint | Description |
|----------|----------|----------|
| Add | `POST /admin/kanban/dependencies` | Body: `{"blocker_id": 1, "dependent_id": 2}` |
| Delete | `DELETE /admin/kanban/dependencies` | Query parameters: `blocker_id=1&dependent_id=2` |

## Gantt Roadmap

Visualizing tasks on a timeline (`KanbanRoadmap.vue`):

- **Horizontal axis** — time (days/weeks)
- **Vertical axis** — tasks
- Tasks without a `start_date` start at their creation date; tasks without a `due_date` get 7 days
- Bars are colored by task status
- Dependencies between tasks are shown as connecting arrows

The roadmap is opened with the view switcher in `KanbanView.vue` (the "Board" / "Roadmap" tabs).

## Projects and GitHub Sync

On the left of the page is the list of boards: **«Local Tasks»** (tasks without a project) and projects, each linked to a GitHub repository. A user with the `kanban:manage` permission adds a project with the «Add Project» button; settings are behind the ⚙ icon next to the project.

| Field | Description |
|------|----------|
| **Project Name** | What the board is called in the list |
| **GitHub Owner / GitHub Repo** | The repository whose Issues go onto the board |
| **GitHub Token** | Repository access token (stored, not shown in API responses) |
| **Webhook Secret** | Secret for verifying the GitHub webhook signature |
| **Status Label Mapping** | Which GitHub label corresponds to a status (by default `status:todo`, `status:in_progress`, `status:review`) |
| **Sync enabled** | Whether the project takes part in auto-sync |

How the sync works (`app/services/github_kanban_sync.py`):

- **GitHub → board**: the «Sync» button in the board header, the `kanban-sync` background task every 15 minutes, and the `POST /webhooks/github` webhook (Issues events: opened, edited, closed, reopened, labels, assignment). A closed Issue gets the «Done» status, other statuses come from labels.
- **Board → GitHub**: changing a task's status changes the Issue's label; «Done» closes the Issue, moving back out of «Done» reopens it.
- The **«Knowledge Base»** button exports the project's tasks to a knowledge base collection (RAG) so that the assistant can answer questions about them.

## API Endpoints

All endpoints live in `modules/kanban/router.py` under the `/admin/kanban` prefix. Access is by the `kanban` module permission level (view / edit / manage, see [[RBAC]]).

| Method | Endpoint | Description | Access |
|-------|----------|----------|--------|
| GET | `/admin/kanban/tasks` | Get visible tasks (query: `project_id`) | view |
| POST | `/admin/kanban/tasks` | Create a task (status from the request, `todo` by default; `is_private=true`) | edit |
| PATCH | `/admin/kanban/tasks/{task_id}` | Update a task (non-admins — own tasks only) | edit |
| DELETE | `/admin/kanban/tasks/{task_id}` | Delete a task | manage |
| GET | `/admin/kanban/tasks/{task_id}/cc-sessions` | Claude Code sessions linked to the task | view |
| POST | `/admin/kanban/reorder` | Move a task (status + position) | edit |
| POST | `/admin/kanban/dependencies` | Add a dependency between tasks | edit |
| DELETE | `/admin/kanban/dependencies` | Remove a dependency (query: `blocker_id`, `dependent_id`) | edit |
| POST | `/admin/kanban/tasks/{task_id}/checklist` | Add a checklist item | edit |
| PATCH | `/admin/kanban/checklist/{item_id}/toggle` | Toggle a checklist item's state | edit |
| DELETE | `/admin/kanban/checklist/{item_id}` | Delete a checklist item | edit |
| GET | `/admin/kanban/projects` | List projects | view |
| POST | `/admin/kanban/projects` | Create a project | manage |
| PATCH | `/admin/kanban/projects/{project_id}` | Change a project | manage |
| DELETE | `/admin/kanban/projects/{project_id}` | Delete a project | manage |
| POST | `/admin/kanban/projects/{project_id}/sync` | Sync Issues from GitHub | edit |
| POST | `/admin/kanban/projects/{project_id}/dataset-sync` | Export the project's tasks to the knowledge base | edit |
| GET | `/admin/kanban/projects/{project_id}/dataset-status` | Knowledge base collection status | view |
| DELETE | `/admin/kanban/projects/{project_id}/dataset` | Delete the task collection from the knowledge base | manage |

### Example: Creating a Task

```http
POST /admin/kanban/tasks
Authorization: Bearer <jwt_token>
Content-Type: application/json

{
  "title": "Implement CSV export",
  "description": "Add an export button to the audit table",
  "assignee": "admin",
  "start_date": "2026-02-21",
  "due_date": "2026-02-28",
  "tags": ["backend", "feature"]
}
```

### Example Response

```json
{
  "task": {
    "id": 1,
    "title": "Implement CSV export",
    "description": "Add an export button to the audit table",
    "status": "todo",
    "is_private": true,
    "assignee": "admin",
    "created_by": "admin",
    "start_date": "2026-02-21",
    "due_date": "2026-02-28",
    "position": 0,
    "tags": "[\"backend\", \"feature\"]",
    "created": "2026-02-21T10:00:00",
    "updated": "2026-02-21T10:00:00"
  }
}
```

### Example: Moving a Task (reorder)

```http
POST /admin/kanban/reorder
Authorization: Bearer <jwt_token>
Content-Type: application/json

{
  "task_id": 1,
  "new_status": "in_progress",
  "new_position": 0
}
```

## RBAC

| Role | Access |
|------|--------|
| **admin** | Full access: all tasks (including private ones), creating, editing, deleting |
| **user** | Creating tasks, editing only their own tasks; sees their own + public tasks |
| **web** | Same as `user` (the Tasks tab is available) |
| **guest** | View public tasks only, no creating or editing |

All task actions (create, update, delete) are written to the audit log via `audit_service`.

## Migration

The kanban board tables are created by Alembic migrations:

```bash
alembic upgrade head
```

Tables:
- `kanban_tasks` — tasks
- `kanban_task_dependencies` — dependencies between tasks
- `kanban_checklist_items` — checklist items
- `kanban_projects` — projects (link to GitHub repositories)

> **Note**: the tables are also created automatically via `Base.metadata.create_all` when the application starts. Migrations are needed when upgrading an already running system.

## Architecture

```
modules/kanban/router.py
  -> modules/kanban/service.py (KanbanService)
    -> db/repositories/kanban.py (KanbanRepository)
      -> modules/kanban/models.py (KanbanTask, KanbanTaskDependency, KanbanChecklistItem)
```

> **Note:** The `kanban_service` singleton is defined in `modules/kanban/service.py`. In `db/integration.py` it is available as `async_kanban_manager` (a backward-compatible alias).

Frontend:
```
admin/src/views/KanbanView.vue
  -> KanbanBoard.vue (drag & drop columns)
     -> KanbanCard.vue (task card)
  -> KanbanCardDetail.vue (modal window)
  -> KanbanTaskForm.vue (create/edit form)
  -> KanbanRoadmap.vue (Gantt roadmap)
  -> KanbanStatusBadge.vue (status badge)
```

---

<- [[Chat]] | [[Telegram]] ->
