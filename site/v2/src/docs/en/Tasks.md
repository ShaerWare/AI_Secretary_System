<!--
source: aef140547455
name: Tasks: Kanban and Gantt Chart
description: The Tasks tab in Sekretar24: a drag-and-drop kanban board and a Gantt roadmap with checklists, dependencies, deadlines and access rights.
-->
# Tasks

The **Tasks** tab offers two display modes: a **Kanban board** with drag-and-drop and a **Gantt chart** (Roadmap) for visualizing timelines. You switch between modes with the toggle button in the header (Board / Roadmap). On the left is the list of boards: «Local Tasks» and projects linked to GitHub repositories (see [[Kanban]]).

## Task Statuses

| Status | Description | Color |
|--------|----------|------|
| **Draft** | Legacy draft status, visible only to its author; shown on the board in the «To Do» column | Gray |
| **To Do** | Planned task | Blue |
| **In Progress** | Task being worked on | Yellow |
| **Review** | Task under review | Purple |
| **Done** | Completed task | Green |

## Kanban Board

### Columns

The board shows 4 columns: «To Do», «In Progress», «Review», «Done». Tasks within a column are sorted by the `position` field.

### Task Cards

Each card shows:
- **Title** — the task heading (truncated on overflow)
- **Dependency icon** (🔗) — if the task is blocked by other tasks
- **Tags** — up to 2 tags + a counter for the rest (`+N`)
- **Assignee** — with a user icon
- **Due date** — the deadline; highlighted in red if overdue
- **Checklist progress** — an `X/Y` progress bar (if there are checklist items)

Private tasks (drafts) are shown with a dashed border.

### Drag-and-drop

- **Between columns** — dragging a card from one column to another changes the task status
- **Within a column** — changes the task's order (position)
- On its first move (to any status except Draft) a private task automatically becomes public
- In guest mode, dragging is disabled

### Resizable Columns

- There is a resize handle (drag handle) between columns
- Drag it left/right to change the column width
- Minimum: 180px, maximum: 600px, default: 288px
- The width is saved in `localStorage` and restored on reload
- The **"Reset width"** button returns all columns to the default size

### Collapsing Columns

- Each column has a collapse button (◄) in its header
- When collapsed, it shows: a colored status dot, the number of tasks and a vertical title
- Clicking a collapsed column expands it
- The state is saved in `localStorage`

### Board Scrolling

- Horizontal scrolling when many columns are visible
- Drag-to-scroll: grab an empty area of the board and drag to scroll

### The "+ New task" Button

A «+» button in the header of each column. Opens the creation form with these fields:
- **Title** (required)
- **Description** (text field)
- **Assignee**
- **Tags** (comma-separated)
- **Start date / Due date**

A new task is created with the status of the column where «+» was clicked and is visible only to its author until its first status change or move.

## Gantt Chart (Roadmap)

The **Roadmap** mode displays tasks on a timeline using the [frappe-gantt](https://github.com/nicedoc/frappe-gantt) library. It is lazy-loaded — the chunk is downloaded only on the first switch.

### Time Scales

Three zoom modes:
- **Day** — detailed day-by-day view
- **Week** — the main mode (default)
- **Month** — overview mode for long-term planning

### Task Bars

- The bar color matches the task status (gray/blue/yellow/purple/green)
- The bar fill reflects checklist progress (if there are items) or 100% for the Done status
- Arrows between bars show dependencies (blockers)
- Clicking a bar opens the task details (the same modal as on the board)

### Editing Dates

- Drag the edge of a bar to change the start date or due date
- Changes are saved via the API (`start_date`, `due_date`)
- In guest mode, dragging is disabled

### Date Handling

- Tasks without `start_date` use `created` as the start
- Tasks without `due_date` get a range of +7 days from the start
- If `due_date < start_date`, the due date is aligned to the start date
- Tasks without any dates are not shown (an empty state is displayed)

### Tooltip

Hovering over a task bar shows:
- The task title
- The period (start date — due date)
- Progress as a percentage

### Dark Theme

The Gantt chart fully supports all three app themes (Dark, Light, Night Eyes) via the `--g-*` CSS variables.

## Task Details

Clicking a card opens a modal with full information:

### Changing the Status

A dropdown for quickly changing the status. When moving to any status except Draft, the task automatically becomes public.

### Checklist

- Adding checklist items
- Marking items as done (checkbox)
- Deleting items

### Dependencies

The dependency system lets you specify which tasks block the current one:
- Adding a blocking task from a dropdown
- Removing a dependency
- **Cycle protection** — the system automatically checks whether a new dependency would create a circular chain (DFS)

### Deleting a Task

The delete button is available only to administrators.

## Access Rights

| Action | guest | user / web | admin |
|----------|-------|------------|-------|
| Viewing tasks | Public | Own + public | All |
| Creating | - | + | + |
| Editing | - | Own only | All |
| Drag-and-drop | - | + | + |
| Deleting | - | - | + |
| Dependencies | - | + (public only) | + |

### Task Visibility

- **Admin** sees all tasks
- **User/Web** sees their own tasks + other users' public (non-draft) tasks
- Tasks with the **Draft** status are visible only to their author and admins

## Components

| File | Description |
|------|----------|
| `views/KanbanView.vue` | Root component: header, view switcher, modals |
| `components/kanban/KanbanBoard.vue` | Board: 4 columns, vuedraggable, resize, collapse, drag-to-scroll |
| `components/kanban/KanbanRoadmap.vue` | Gantt chart: frappe-gantt, Day/Week/Month switching |
| `components/kanban/KanbanCard.vue` | Task card: title, tags, assignee, due date, checklist bar |
| `components/kanban/KanbanCardDetail.vue` | Task details modal |
| `components/kanban/KanbanTaskForm.vue` | Create/edit form |
| `components/kanban/KanbanStatusBadge.vue` | Colored status badge |
| `components/kanban/KanbanProjectForm.vue` | Form for creating/configuring a GitHub project |
| `stores/kanban.ts` | Pinia store with `tasksByStatus`, `ganttTasks` |
| `types/frappe-gantt.d.ts` | TypeScript declarations for frappe-gantt |

## Database

### The `kanban_tasks` Table

| Field | Type | Description |
|------|-----|----------|
| id | INTEGER PK | Identifier |
| title | VARCHAR(500) | Title |
| description | TEXT | Description |
| status | VARCHAR(20) | Status (draft/todo/in_progress/review/done) |
| is_private | BOOLEAN | Private task |
| assignee | VARCHAR(100) | Assignee |
| created_by | VARCHAR(100) | Author |
| owner_id | INTEGER FK | Owner (user) |
| project_id | INTEGER FK | Project (`kanban_projects`); empty — «Local Tasks» |
| github_issue_number | INTEGER | Number of the linked GitHub Issue |
| start_date | VARCHAR(10) | Start date (YYYY-MM-DD) |
| due_date | VARCHAR(10) | Deadline (YYYY-MM-DD) |
| position | INTEGER | Sort position within the column |
| tags | TEXT | JSON array of tags |
| created | DATETIME | Creation date |
| updated | DATETIME | Update date |

### The `kanban_task_dependencies` Table

| Field | Type | Description |
|------|-----|----------|
| blocker_id | INTEGER FK | Blocking task |
| dependent_id | INTEGER FK | Dependent task |

Composite primary key: (blocker_id, dependent_id). CASCADE on delete.

### The `kanban_checklist_items` Table

| Field | Type | Description |
|------|-----|----------|
| id | INTEGER PK | Identifier |
| task_id | INTEGER FK | Task |
| text | VARCHAR(500) | Item text |
| is_done | BOOLEAN | Done |
| position | INTEGER | Order |

## localStorage Keys

| Key | Description |
|------|----------|
| `kanban-column-widths` | Saved column widths (JSON object) |
| `kanban-collapsed` | Array of collapsed statuses (JSON array) |

## API

See the full documentation in [[API-Reference#kanban-задачи]].

---

← [[CRM]] | [[Usage]] →
