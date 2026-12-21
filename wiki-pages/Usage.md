# Usage (Статистика)

Отслеживание использования LLM, TTS и STT сервисов с настраиваемыми лимитами и автоматической очисткой логов.

## Скриншот

<!-- Вставьте скриншот страницы Usage -->
![Usage](images/usage.png)

## Концепция

Система **Usage** отслеживает потребление AI-сервисов в реальном времени:

- **Логирование запросов**: автоматически пишутся ответы LLM-провайдеров `claude` и `claude_bridge` в чатах; другие события (в т.ч. TTS и STT) можно записать через `POST /admin/usage/log`
- **Лимиты потребления**: дневные и месячные ограничения по сервисам
- **Hard/Soft лимиты**: флаг блокировки хранится и проверяется через `GET /admin/usage/check/{service_type}`; сама система запросы по лимитам не блокирует
- **Очистка**: удаление старых логов через API
- **Аналитика**: агрегированная статистика по периодам и источникам
- **Per-user учёт токенов Claude**: каждая запись в `usage_log` от Claude-провайдера хранит `user_id` владельца чата → видно кто сколько потратил за период

## Per-user учёт токенов Claude

Для общего тарифа Anthropic ($100/мес на всех) — отдельный учёт по юзерам:

- **Период**: с 30-го числа каждого месяца по 30-е следующего (для коротких месяцев — последний день). Helper в `modules/monitoring/period.py:current_period_bounds`.
- **Что считается**: только провайдеры `claude` и `claude_bridge`. Gemini/OpenAI/vLLM не учитываются.
- **Запись**: `modules/chat/facade.py:_log_llm_usage` пишет в `usage_log` после каждого ответа Claude — `user_id=session.owner_id`, `units_consumed=input+output`, `details={input_tokens, output_tokens, model, estimated}`.
- **Точность**: для non-stream — реальные числа из ответа Anthropic. Для streaming — оценка через `tiktoken` (bridge пока не эмитит `usage` в стриме).
- **Без лимитов**: чисто информативно, без блокировок (по запросу пользователя).

### Эндпоинты

| Метод | Путь | Доступ | Что возвращает |
|-------|------|--------|----------------|
| `GET` | `/admin/usage/me` | Любой авторизованный | `{user_id, username, tokens, period_start, period_end}` — собственный счётчик |
| `GET` | `/admin/usage/by-user` | Admin (`usage:view`) | `{period_start, period_end, users: [{user_id, username, tokens, requests}, ...]}` — отсортировано по убыванию токенов |

### Где видно в UI

- **Мобильное приложение** ([Mobile-App](Mobile-App)): тонкая оранжево-красная полоска под индикатором контекста в чате.
- **Админка** ([Users](Users)): колонка «Токены» в таблице участников воркспейса.

## Страница Usage

Страница `#/usage` (`UsageView.vue`; в боковом меню ссылки на неё нет) — одна страница без вкладок: карточки TTS/STT/LLM с дневным и месячным потреблением относительно лимитов, итоги, журнал и окно «Настроить лимиты».

### Статистика

Агрегированные данные о потреблении сервисов.

#### Фильтры

| Фильтр | Описание |
|--------|----------|
| **service_type** | Тип сервиса: `tts`, `llm`, `stt` (только в API) |
| **period_days** | Период статистики, 1–365 дней (на странице — всегда 30 дней) |

#### Метрики

| Метрика | Описание |
|---------|----------|
| **Всего запросов** | Общее количество запросов за период |
| **Общая стоимость** | Сумма `cost_usd` за период |
| **Активных лимитов** | Сколько лимитов включено |
| **По сервисам** | Запросы и единицы (`units`) по каждому сервису |

#### График потребления

Графика на странице нет. API (`GET /admin/usage/stats`) возвращает разбивку по дням за последние 7 дней (`daily`: запросы, единицы, стоимость) и по источникам (`by_source`).

### Журнал использования

Детальная таблица всех запросов к AI-сервисам.

#### Колонки таблицы

| Колонка | Описание |
|---------|----------|
| **Timestamp** | Дата и время запроса |
| **Сервис** | Тип сервиса (`tts`, `llm`, `stt`) |
| **Действие** | Действие (для чата LLM — `chat`) |
| **Источник** | Источник запроса (`admin`, `telegram`, `widget` и т.д.) |
| **Единицы** | Токены (LLM) или другие единицы потребления |
| **Стоимость** | `cost_usd`, если передана |

#### Фильтры логов

| Фильтр | Описание |
|--------|----------|
| **Service Type** | Фильтр по типу сервиса |
| **Action** | Фильтр по действию (только API) |
| **Source** | Фильтр по источнику |
| **From Date** | Дата начала (только API) |
| **To Date** | Дата окончания (только API) |
| **Limit** | Количество записей (в API по умолчанию 100, максимум 500; на странице — 50) |
| **Offset** | Смещение для пагинации |

#### Пример лога

```json
{
  "id": 12345,
  "timestamp": "2026-02-11T14:30:00Z",
  "service_type": "llm",
  "action": "chat",
  "source": "telegram",
  "source_id": "<id сессии>",
  "user_id": 3,
  "units_consumed": 450,
  "details": {
    "input_tokens": 400,
    "output_tokens": 50,
    "model": "claude-sonnet-4-6",
    "estimated": false
  }
}
```

### Лимиты (окно «Настроить лимиты»)

Настройка ограничений потребления с возможностью создания, редактирования и удаления правил.

#### Поля лимита

| Поле | Описание |
|------|----------|
| **Service Type** | Тип сервиса: `tts`, `llm`, `stt` |
| **Limit Type** | Тип лимита: `daily` (дневной), `monthly` (месячный) |
| **Limit Value** | Значение лимита (токены для LLM, секунды для TTS/STT) |
| **Hard Limit** | Жёсткий лимит (блокировать при превышении) или мягкий (только предупреждение) |
| **Warning Threshold** | Порог предупреждения (процент от лимита, например 80%) |

#### Пример конфигурации

```json
{
  "service_type": "llm",
  "limit_type": "daily",
  "limit_value": 100000,
  "hard_limit": true,
  "warning_threshold": 80
}
```

**Поведение:**
- При достижении **80%** (80 000 токенов) `GET /admin/usage/check/llm` вернёт предупреждение
- При превышении **100%** (100 000 токенов) проверка вернёт запрет (hard_limit = true); сами чаты по лимитам не блокируются

#### Мягкий лимит (Soft Limit)

```json
{
  "service_type": "tts",
  "limit_type": "monthly",
  "limit_value": 36000,
  "hard_limit": false,
  "warning_threshold": 90
}
```

**Поведение:**
- При достижении **90%** (32 400 секунд) предупреждение
- При превышении **100%** проверка не запрещает запрос

### Summary (Сводка)

Сводка по каждому сервису (`tts`, `stt`, `llm`) — карточки вверху страницы, `GET /admin/usage/summary`:

| Метрика | Описание |
|---------|----------|
| **daily.used / daily.limit** | Потребление за сегодня и дневной лимит |
| **monthly.used / monthly.limit** | Потребление за месяц и месячный лимит |
| **percent** | Процент от лимита |

## Cleanup (Очистка старых логов)

Очистка устаревших логов для экономии места в БД — только через API, кнопки на странице нет.

### Параметры

| Параметр | Описание |
|----------|----------|
| **days** | Количество дней для хранения логов (по умолчанию 90, от 7 до 365) |

### Запрос очистки

Удаляются все логи старше указанного количества дней.

**Пример:**
- `days=30` → удалятся все логи старше 30 дней от текущей даты

### Автоматическая очистка

Можно настроить cron-задачу для периодической очистки:

```bash
# Каждый день в 3:00 удалять логи старше 90 дней
0 3 * * * curl -X POST "http://localhost:8002/admin/usage/cleanup?days=90" \
  -H "Authorization: Bearer <admin_token>"
```

## API эндпоинты

| Метод | Endpoint | Описание |
|-------|----------|----------|
| GET | `/admin/usage/logs` | Список логов с фильтрами |
| GET | `/admin/usage/stats` | Агрегированная статистика |
| GET | `/admin/usage/summary` | Сводка по всем сервисам |
| GET | `/admin/usage/limits` | Список лимитов |
| POST | `/admin/usage/limits` | Создать или обновить лимит |
| DELETE | `/admin/usage/limits/{service_type}/{limit_type}` | Удалить лимит |
| GET | `/admin/usage/check/{service_type}` | Проверить потребление против лимита |
| POST | `/admin/usage/log` | Записать событие использования |
| POST | `/admin/usage/cleanup?days=` | Очистить старые логи |

### Пример: Получить статистику

```http
GET /admin/usage/stats?service_type=llm&period_days=30
Authorization: Bearer <jwt_token>
```

### Пример ответа: Статистика

```json
{
  "stats": {
    "period_days": 30,
    "from_date": "2026-01-12T10:00:00",
    "by_service": {
      "llm": {"units": 856340, "requests": 1523, "cost_usd": 0.0}
    },
    "by_source": {
      "telegram": {"units": 256000, "requests": 450}
    },
    "daily": [
      {"date": "2026-02-01", "units": 28400, "requests": 52, "cost_usd": 0.0}
    ]
  }
}
```

### Пример: Установить лимит

```http
POST /admin/usage/limits
Authorization: Bearer <jwt_token>
Content-Type: application/json

{
  "service_type": "llm",
  "limit_type": "daily",
  "limit_value": 100000,
  "hard_limit": true,
  "warning_threshold": 80
}
```

### Пример: Очистка логов

```http
POST /admin/usage/cleanup?days=90
Authorization: Bearer <jwt_token>
```

**Ответ:**

```json
{
  "status": "ok",
  "deleted": 3542,
  "retention_days": 90
}
```

## Мониторинг лимитов

Проверка лимитов доступна через `GET /admin/usage/check/{service_type}?limit_type=daily|monthly`; оркестратор сам её перед запросами к AI-сервисам не вызывает:

### Поток проверки

```
1. Запрос к LLM/TTS/STT
   ↓
2. GET /admin/usage/check/{service_type} → check_limit()
   ↓
3. Получить текущее потребление за период (день/месяц)
   ↓
4. Сравнить с лимитом
   ↓
5а. Если < warning_threshold → within_limits: true
5б. Если ≥ warning_threshold < limit → within_limits: true + warnings
5в. Если ≥ limit и hard_limit=true → blocked: true
5г. Если ≥ limit и hard_limit=false → within_limits: true + warnings
```

### Ответ проверки

```json
{
  "service_type": "llm",
  "limit_type": "daily",
  "current_usage": 105000,
  "within_limits": false,
  "blocked": true,
  "warnings": ["llm daily лимит превышен (105000/100000)"],
  "limits": [...]
}
```

## Интеграция с источниками

Источник пишется в поле `source`, а идентификатор (для чатов — ID сессии) — в `source_id`:

| Источник | Формат `source` | Пример |
|----------|-----------------|--------|
| **Telegram Bot** | `telegram` | `telegram` |
| **Widget** | `widget` | `widget` |
| **Admin Panel** | `admin` | `admin` |

## Аналитика по источникам

Статистика разбита по источникам:

```json
{
  "by_source": {
    "telegram": {
      "requests": 450,
      "units": 256000
    },
    "widget": {
      "requests": 120,
      "units": 68000
    },
    "admin": {
      "requests": 30,
      "units": 15000
    }
  }
}
```

## RBAC

- **Admin** — полный доступ ко всей статистике, лимитам и очистке (`usage:manage`)
- **User** (роль в воркспейсе `operator`) — только чтение статистики (`usage:view`), лимиты менять нельзя
- **Guest** (роль `viewer`) — доступа к Usage нет

---

← [[CRM]] | [[Settings]] →
