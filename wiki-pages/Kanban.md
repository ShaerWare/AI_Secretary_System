# Kanban (Задачи)

Канбан-доска для управления задачами проекта: drag & drop колонки, карточки с чеклистами, зависимости между задачами, дорожная карта Ганта.

## Скриншот

<!-- Вставьте скриншот страницы Kanban -->
![Kanban](images/kanban.png)

## Концепция

Встроенная система управления задачами в стиле **Trello/Kanban**. Позволяет:

- **Визуальное управление** — перетаскивание карточек между колонками статусов
- **Приватные задачи** — новая задача видна только автору, пока её не переместят или не сменят ей статус
- **Несколько досок** — «Локальные задачи» и доски проектов, связанные с репозиториями GitHub (двусторонняя синхронизация Issues)
- **Чеклисты** — подзадачи внутри каждой карточки с отслеживанием выполнения
- **Зависимости** — связи «блокирует / зависит от» между задачами
- **Дорожная карта** — визуализация задач на временной шкале Ганта
- **Теги и назначение** — фильтрация и группировка задач по ответственным и меткам

## Статусы задач

Статусов 5 (`KanbanTaskStatus`), колонок на доске 4 — черновики (`draft`) показываются в колонке «К выполнению»:

| Статус | Значение | Описание |
|--------|----------|----------|
| **Draft** | `draft` | Черновик — видна только автору; отдельной колонки нет (статус сохранён для старых задач) |
| **To Do** | `todo` | Запланирована — готова к работе |
| **In Progress** | `in_progress` | В работе — задача выполняется |
| **Review** | `review` | На проверке — ожидает ревью |
| **Done** | `done` | Выполнена — задача завершена |

Задача создаётся кнопкой «+» в заголовке колонки — со статусом этой колонки (по умолчанию `todo`) и флагом `is_private=true`. Публичной она становится автоматически при первой смене статуса или перемещении на доске (в любой статус, кроме `draft`).

## Канбан-доска

Визуальная доска с колонками по статусам (`KanbanBoard.vue`):

| Функция | Описание |
|---------|----------|
| **Колонки по статусам** | 4 колонки: «К выполнению», «В работе», «На проверке», «Готово» |
| **Drag & Drop** | Перетаскивание карточек между колонками меняет статус и позицию |
| **Порядок карточек** | Внутри колонки задачи упорядочены по полю `position` |
| **Автообновление** | Список задач обновляется при каждом действии |

Перетаскивание карточки вызывает `POST /admin/kanban/reorder` с новым статусом и позицией.

### Фронтенд-компоненты

| Компонент | Назначение |
|-----------|------------|
| `KanbanView.vue` | Основная страница — список досок слева, переключение между доской и дорожной картой |
| `KanbanBoard.vue` | Доска с колонками и drag & drop |
| `KanbanCard.vue` | Карточка задачи в колонке |
| `KanbanCardDetail.vue` | Модальное окно с деталями задачи |
| `KanbanTaskForm.vue` | Форма создания/редактирования задачи |
| `KanbanRoadmap.vue` | Дорожная карта Ганта (временная шкала) |
| `KanbanStatusBadge.vue` | Бейдж статуса с цветовой индикацией |
| `KanbanProjectForm.vue` | Форма создания/настройки проекта (GitHub-репозиторий) |

## Карточка задачи

Модель `KanbanTask` (таблица `kanban_tasks`):

| Поле | Тип | Описание |
|------|-----|----------|
| `id` | int | Уникальный идентификатор |
| `title` | string(500) | Название задачи (обязательное) |
| `description` | text | Описание задачи (markdown) |
| `status` | string(20) | Статус: `draft`, `todo`, `in_progress`, `review`, `done` |
| `is_private` | bool | Приватная задача — видна только автору и админам (по умолчанию `true`) |
| `assignee` | string(100) | Ответственный (имя пользователя) |
| `created_by` | string(100) | Автор задачи |
| `start_date` | string(10) | Дата начала (формат `YYYY-MM-DD`) |
| `due_date` | string(10) | Дедлайн (формат `YYYY-MM-DD`) |
| `position` | int | Позиция в колонке для drag-reorder (по умолчанию `0`) |
| `tags` | JSON text | Массив тегов в формате JSON (`["backend", "urgent"]`) |
| `owner_id` | int | FK на пользователя-владельца (проверка прав) |
| `project_id` | int | FK на проект (`kanban_projects.id`); пусто — «Локальные задачи» |
| `github_issue_number` | int | Номер связанного GitHub Issue |
| `workspace_id` | int | FK на workspace |
| `created` | datetime | Дата создания |
| `updated` | datetime | Дата последнего обновления |

### Видимость задач

- **Приватные задачи** (`is_private=true`) — видны только автору (`owner_id`) и администраторам
- **Публичные задачи** (`is_private=false`) — видны всем пользователям
- Endpoint `GET /admin/kanban/tasks` фильтрует задачи через `get_visible_tasks_for_project(project_id, user_id, is_admin)`; параметр `project_id` выбирает доску

## Чеклисты

Каждая задача может содержать список подзадач — чеклист. Модель `KanbanChecklistItem` (таблица `kanban_checklist_items`):

| Поле | Тип | Описание |
|------|-----|----------|
| `id` | int | Уникальный идентификатор |
| `task_id` | int | FK на задачу (`kanban_tasks.id`) |
| `text` | string(500) | Текст пункта чеклиста |
| `is_done` | bool | Выполнен ли пункт (по умолчанию `false`) |
| `position` | int | Порядок в списке |

### Действия с чеклистом

| Действие | Endpoint | Описание |
|----------|----------|----------|
| Добавить пункт | `POST /admin/kanban/tasks/{task_id}/checklist` | Создаёт новый пункт чеклиста |
| Переключить | `PATCH /admin/kanban/checklist/{item_id}/toggle` | Отмечает/снимает галочку (`is_done`) |
| Удалить | `DELETE /admin/kanban/checklist/{item_id}` | Удаляет пункт |

При удалении задачи все её пункты чеклиста удаляются каскадно (`CASCADE`).

## Зависимости

Связи между задачами вида **«блокирует / зависит от»**. Модель `KanbanTaskDependency` (таблица `kanban_task_dependencies`):

| Поле | Тип | Описание |
|------|-----|----------|
| `blocker_id` | int | FK — задача-блокер (PK, `kanban_tasks.id`) |
| `dependent_id` | int | FK — зависимая задача (PK, `kanban_tasks.id`) |

Составной первичный ключ: `(blocker_id, dependent_id)`.

### Правила

- Задача **blocker** блокирует выполнение задачи **dependent**
- Нельзя создать зависимость на **приватную** задачу другого пользователя (только автор и админ)
- При попытке создать дублирующую зависимость — ошибка `409 Conflict`
- При удалении задачи все её зависимости удаляются каскадно (`CASCADE`)

### Действия

| Действие | Endpoint | Описание |
|----------|----------|----------|
| Добавить | `POST /admin/kanban/dependencies` | Тело: `{"blocker_id": 1, "dependent_id": 2}` |
| Удалить | `DELETE /admin/kanban/dependencies` | Query-параметры: `blocker_id=1&dependent_id=2` |

## Дорожная карта Ганта

Визуализация задач на временной шкале (`KanbanRoadmap.vue`):

- **Горизонтальная ось** — время (дни/недели)
- **Вертикальная ось** — задачи
- Задачи без `start_date` начинаются с даты создания, без `due_date` — получают 7 дней
- Полоски окрашены в цвет статуса задачи
- Зависимости между задачами показаны стрелками-связями

Доступ к дорожной карте — через переключатель вида в `KanbanView.vue` (вкладки «Доска» / «Дорожная карта»).

## Проекты и синхронизация с GitHub

Слева на странице — список досок: **«Локальные задачи»** (задачи без проекта) и проекты, каждый связан с репозиторием GitHub. Проект добавляет пользователь с правом `kanban:manage` кнопкой «Добавить проект»; настройки — значок ⚙ у проекта.

| Поле | Описание |
|------|----------|
| **Название проекта** | Как доска называется в списке |
| **GitHub Owner / GitHub Repo** | Репозиторий, Issues которого попадают на доску |
| **GitHub Token** | Токен доступа к репозиторию (хранится, в ответах API не показывается) |
| **Webhook Secret** | Секрет для проверки подписи вебхука GitHub |
| **Маппинг статусов** | Какая метка GitHub соответствует статусу (по умолчанию `status:todo`, `status:in_progress`, `status:review`) |
| **Синхронизация включена** | Участвует ли проект в автосинхронизации |

Как работает синхронизация (`app/services/github_kanban_sync.py`):

- **GitHub → доска**: кнопка «Sync» в заголовке доски, фоновая задача `kanban-sync` каждые 15 минут и вебхук `POST /webhooks/github` (события Issues: открыт, изменён, закрыт, переоткрыт, метки, назначение). Закрытый Issue — статус «Готово», остальные статусы — по меткам.
- **Доска → GitHub**: смена статуса задачи меняет метку Issue; «Готово» закрывает Issue, возврат из «Готово» — открывает.
- Кнопка **«База знаний»** выгружает задачи проекта в коллекцию базы знаний (RAG), чтобы ассистент мог отвечать по ним.

## API эндпоинты

Все эндпоинты находятся в `modules/kanban/router.py` под префиксом `/admin/kanban`. Доступ — по уровню прав модуля `kanban` (view / edit / manage, см. [[RBAC]]).

| Метод | Endpoint | Описание | Доступ |
|-------|----------|----------|--------|
| GET | `/admin/kanban/tasks` | Получить видимые задачи (query: `project_id`) | view |
| POST | `/admin/kanban/tasks` | Создать задачу (статус из запроса, по умолчанию `todo`; `is_private=true`) | edit |
| PATCH | `/admin/kanban/tasks/{task_id}` | Обновить задачу (не-админ — только свои) | edit |
| DELETE | `/admin/kanban/tasks/{task_id}` | Удалить задачу | manage |
| GET | `/admin/kanban/tasks/{task_id}/cc-sessions` | Сессии Claude Code, связанные с задачей | view |
| POST | `/admin/kanban/reorder` | Переместить задачу (статус + позиция) | edit |
| POST | `/admin/kanban/dependencies` | Добавить зависимость между задачами | edit |
| DELETE | `/admin/kanban/dependencies` | Удалить зависимость (query: `blocker_id`, `dependent_id`) | edit |
| POST | `/admin/kanban/tasks/{task_id}/checklist` | Добавить пункт чеклиста | edit |
| PATCH | `/admin/kanban/checklist/{item_id}/toggle` | Переключить состояние пункта чеклиста | edit |
| DELETE | `/admin/kanban/checklist/{item_id}` | Удалить пункт чеклиста | edit |
| GET | `/admin/kanban/projects` | Список проектов | view |
| POST | `/admin/kanban/projects` | Создать проект | manage |
| PATCH | `/admin/kanban/projects/{project_id}` | Изменить проект | manage |
| DELETE | `/admin/kanban/projects/{project_id}` | Удалить проект | manage |
| POST | `/admin/kanban/projects/{project_id}/sync` | Синхронизировать Issues из GitHub | edit |
| POST | `/admin/kanban/projects/{project_id}/dataset-sync` | Выгрузить задачи проекта в базу знаний | edit |
| GET | `/admin/kanban/projects/{project_id}/dataset-status` | Статус коллекции базы знаний | view |
| DELETE | `/admin/kanban/projects/{project_id}/dataset` | Удалить коллекцию задач из базы знаний | manage |

### Пример: создание задачи

```http
POST /admin/kanban/tasks
Authorization: Bearer <jwt_token>
Content-Type: application/json

{
  "title": "Реализовать экспорт в CSV",
  "description": "Добавить кнопку экспорта в таблицу аудита",
  "assignee": "admin",
  "start_date": "2026-02-21",
  "due_date": "2026-02-28",
  "tags": ["backend", "feature"]
}
```

### Пример ответа

```json
{
  "task": {
    "id": 1,
    "title": "Реализовать экспорт в CSV",
    "description": "Добавить кнопку экспорта в таблицу аудита",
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

### Пример: перемещение задачи (reorder)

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

| Роль | Доступ |
|------|--------|
| **admin** | Полный доступ: все задачи (включая приватные), создание, редактирование, удаление |
| **user** | Создание задач, редактирование только своих задач, видимость — свои + публичные |
| **web** | Аналогично `user` (вкладка Tasks доступна) |
| **guest** | Только просмотр публичных задач, без создания и редактирования |

Все действия по задачам (создание, обновление, удаление) записываются в аудит-лог через `audit_service`.

## Миграция

Таблицы канбан-доски создаются миграциями Alembic:

```bash
alembic upgrade head
```

Таблицы:
- `kanban_tasks` — задачи
- `kanban_task_dependencies` — зависимости между задачами
- `kanban_checklist_items` — пункты чеклистов
- `kanban_projects` — проекты (связь с репозиториями GitHub)

> **Примечание**: таблицы также автоматически создаются через `Base.metadata.create_all` при запуске приложения. Миграции нужны при обновлении уже работающей системы.

## Архитектура

```
modules/kanban/router.py
  -> modules/kanban/service.py (KanbanService)
    -> db/repositories/kanban.py (KanbanRepository)
      -> modules/kanban/models.py (KanbanTask, KanbanTaskDependency, KanbanChecklistItem)
```

> **Примечание:** Синглтон `kanban_service` определён в `modules/kanban/service.py`. В `db/integration.py` доступен как `async_kanban_manager` (backward-compatible алиас).

Frontend:
```
admin/src/views/KanbanView.vue
  -> KanbanBoard.vue (drag & drop колонки)
     -> KanbanCard.vue (карточка задачи)
  -> KanbanCardDetail.vue (модальное окно)
  -> KanbanTaskForm.vue (форма создания/редактирования)
  -> KanbanRoadmap.vue (дорожная карта Ганта)
  -> KanbanStatusBadge.vue (бейдж статуса)
```

---

<- [[Chat]] | [[Telegram]] ->
