<!--
source: 7377e0608aa5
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
- **Private tasks** — new tasks are created as drafts (`draft`) and are visible only to their author
- **Checklists** — subtasks inside each card with completion tracking
- **Dependencies** — "blocks / depends on" links between tasks
- **Roadmap** — visualizing tasks on a Gantt timeline
- **Tags and assignment** — filtering and grouping tasks by assignee and label

## Task Statuses

Each task goes through 5 statuses (`KanbanTaskStatus`):

| Status | Value | Description |
|--------|----------|----------|
| **Draft** | `draft` | Draft — visible only to its author, the initial status on creation |
| **To Do** | `todo` | Planned — ready to be worked on |
| **In Progress** | `in_progress` | In progress — the task is being worked on |
| **Review** | `review` | Under review — awaiting review |
| **Done** | `done` | Done — the task is complete |

New tasks are always created with the `draft` status and the `is_private=true` flag. For a task to appear on the shared board, change its status to `todo` and clear the private flag.

## Kanban Board

A visual board with columns by status (`KanbanBoard.vue`):

| Feature | Description |
|---------|----------|
| **Columns by status** | Each column corresponds to one of the 5 statuses |
| **Drag & Drop** | Dragging cards between columns changes their status and position |
| **Card order** | Within a column, tasks are ordered by the `position` field |
| **Auto-refresh** | The task list refreshes after every action |

Dragging a card calls `POST /admin/kanban/reorder` with the new status and position.

### Frontend Components

| Component | Purpose |
|-----------|------------|
| `KanbanView.vue` | Main page — switching between the board and the roadmap |
| `KanbanBoard.vue` | Board with columns and drag & drop |
| `KanbanCard.vue` | Task card in a column |
| `KanbanCardDetail.vue` | Side panel with task details |
| `KanbanTaskForm.vue` | Task create/edit form |
| `KanbanRoadmap.vue` | Gantt roadmap (timeline) |
| `KanbanStatusBadge.vue` | Color-coded status badge |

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
| `created` | datetime | Creation date |
| `updated` | datetime | Last update date |

### Task Visibility

- **Private tasks** (`is_private=true`) — visible only to their author (`created_by`) and administrators
- **Public tasks** (`is_private=false`) — visible to all users
- The `GET /admin/kanban/tasks` endpoint filters tasks via `get_visible_tasks(username, is_admin)`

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
- Only tasks with a `start_date` and/or `due_date` set are shown
- Bars are colored by task status
- Dependencies between tasks are shown as connecting arrows

The roadmap is opened with the view switcher in `KanbanView.vue` (the "Board" / "Roadmap" tabs).

## API Endpoints

All endpoints live in `app/routers/kanban.py` under the `/admin/kanban` prefix.

| Method | Endpoint | Description | Access |
|-------|----------|----------|--------|
| GET | `/admin/kanban/tasks` | Get all visible tasks | Any authenticated user |
| POST | `/admin/kanban/tasks` | Create a task (status `draft`, `is_private=true`) | Not guest |
| PATCH | `/admin/kanban/tasks/{task_id}` | Update a task (non-admins — own tasks only) | Not guest |
| DELETE | `/admin/kanban/tasks/{task_id}` | Delete a task | Admin only |
| POST | `/admin/kanban/reorder` | Move a task (status + position) | Not guest |
| POST | `/admin/kanban/dependencies` | Add a dependency between tasks | Not guest |
| DELETE | `/admin/kanban/dependencies` | Remove a dependency (query: `blocker_id`, `dependent_id`) | Not guest |
| POST | `/admin/kanban/tasks/{task_id}/checklist` | Add a checklist item | Not guest |
| PATCH | `/admin/kanban/checklist/{item_id}/toggle` | Toggle a checklist item's state | Not guest |
| DELETE | `/admin/kanban/checklist/{item_id}` | Delete a checklist item | Not guest |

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
    "status": "draft",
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

All task actions (create, update, delete) are written to the audit log via `async_audit_logger`.

## Migration

A migration script is used to create the kanban board tables:

```bash
python scripts/migrate_kanban.py
```

The script creates 3 tables:
- `kanban_tasks` — tasks
- `kanban_task_dependencies` — dependencies between tasks
- `kanban_checklist_items` — checklist items

> **Note**: the tables are also created automatically via `Base.metadata.create_all` when the application starts. The migration script is only needed when upgrading an already running system.

## Architecture

```
app/routers/kanban.py (10 endpoints)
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
  -> KanbanCardDetail.vue (side panel)
  -> KanbanTaskForm.vue (create/edit form)
  -> KanbanRoadmap.vue (Gantt roadmap)
  -> KanbanStatusBadge.vue (status badge)
```

---

<- [[Chat]] | [[Telegram]] ->
