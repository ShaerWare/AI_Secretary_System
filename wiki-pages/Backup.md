# Backup (Резервное копирование)

Экспорт и импорт конфигурации системы для резервного копирования и миграции между окружениями.

## Скриншот

<!-- Вставьте скриншот страницы Backup -->
![Backup](images/backup.png)

## Концепция

Резервное копирование устроено на двух уровнях:
- **Быстрый экспорт/импорт** в браузере — раздел **Settings → export**: JSON-файлы с FAQ, TTS-пресетами и параметрами LLM
- **Серверные бэкапы** через API `/admin/backup/*` — ZIP-архивы с базой данных SQLite и, по выбору, голосовыми сэмплами и LoRA-адаптерами
- **Мигрировать** настройки между окружениями (dev → prod) можно скачав архив и восстановив его на другом сервере

## Типы экспорта

### 1. FAQ (База знаний)

Кнопка **FAQ Only** в Settings → export. Экспортирует все FAQ-записи (триггер → ответ):

```json
{
  "version": "1.0",
  "exportedAt": "2026-02-11T12:00:00.000Z",
  "type": "faq",
  "data": {
    "Как настроить бота?": "Перейдите в раздел Telegram..."
  }
}
```

**Формат:** `faq-export-<timestamp>.json`

### 2. TTS Presets (Пресеты голосов)

Кнопка **TTS Presets** — экспортирует пользовательские пресеты голоса (`GET /admin/tts/presets/custom`).

**Формат:** `presets-export-<timestamp>.json`

### 3. Full Config (Полная конфигурация)

Кнопка **Full Configuration** — в одном файле FAQ, TTS-пресеты и параметры LLM (`GET /admin/llm/params`):

```json
{
  "version": "1.0",
  "exportedAt": "2026-02-11T12:00:00.000Z",
  "type": "full",
  "data": {
    "faq": {...},
    "presets": {...},
    "llmParams": {...}
  }
}
```

**Формат:** `full-config-export-<timestamp>.json`

Персоны, боты, виджеты, облачные провайдеры и пользователи в JSON-экспорт не входят — они хранятся в базе данных и сохраняются серверным бэкапом (ниже).

### 4. Серверный бэкап (ZIP)

`POST /admin/backup/create` создаёт архив `backups/backup_YYYYMMDD_HHMMSS.zip`:

| Содержимое | Когда |
|------------|-------|
| `data/secretary.db` (+ WAL/SHM) | Всегда (перед копированием выполняется WAL checkpoint) |
| `data/*sales*.db` | Всегда, если такие базы есть |
| `voices/...` — голосовые сэмплы (`.wav`, `.mp3`, `.ogg`) | `include_voices: true` |
| `adapters/...` — LoRA-адаптеры из `finetune/adapters/` | `include_adapters: true` |
| `manifest.json` | Всегда: версия, дата, описание, размеры и MD5 каждого файла |

### Маскировка sensitive данных

Серверный бэкап — это копия базы данных целиком, **включая API-ключи и токены ботов**. Храните архивы как секреты и не передавайте третьим лицам.

## Импорт

### Загрузка файла

1. Перейдите в **Settings → export**
2. Нажмите **«Импорт»** в блоке импорта
3. Выберите JSON-файл (FAQ, TTS Presets или Full Config)

### Стратегия слияния

Импорт JSON **добавляет** записи (не полная перезапись):

| Ситуация | Действие |
|----------|----------|
| **FAQ / пресет из файла** | Отправляется в систему (`POST /admin/faq`, `POST /admin/tts/presets/custom`) |
| **Параметры LLM** из Full Config | Не импортируются |
| **Запись есть в системе, но нет в импорте** | **Не удаляется** (остаётся) |

### Восстановление серверного бэкапа

`POST /admin/backup/restore` с `filename` и флагами `restore_database` (по умолчанию `true`), `restore_voices`, `restore_adapters`:
- Перед восстановлением архив проверяется (наличие `manifest.json`, наличие файлов, MD5)
- Текущая база сохраняется рядом как `*.db.bak`, старые WAL/SHM удаляются

### Валидация

`POST /admin/backup/{filename}/validate` проверяет:
- ✅ ZIP не повреждён
- ✅ `manifest.json` есть и читается
- ✅ Все файлы из манифеста есть в архиве
- ✅ MD5 каждого файла совпадает с манифестом

## Архитектура

### Сервис

`app/services/backup_service.py` — создание, проверка и восстановление ZIP-архивов:

```python
class BackupService:
    def create_backup(include_voices, include_adapters, description) -> dict
    def list_backups() -> list[dict]
    def get_backup_info(filename) -> dict
    def validate_backup(filename) -> dict
    def restore_backup(filename, restore_database, restore_voices, restore_adapters) -> dict
    def delete_backup(filename) -> dict
    def get_system_info() -> dict
```

Быстрый экспорт/импорт JSON — `admin/src/composables/useExportImport.ts` (работает в браузере через обычные API FAQ и TTS).

### Роутер

`modules/admin/router_backup.py` — HTTP API (префикс `/admin/backup`).

### Формат даты

Все timestamps в ISO 8601: `2026-02-11T12:00:00`

## API эндпоинты

### Экспорт

| Метод | Endpoint | Описание |
|-------|----------|----------|
| GET | `/admin/backup/system-info` | Размеры базы, голосов, адаптеров, число бэкапов |
| GET | `/admin/backup/list` | Список архивов |
| GET | `/admin/backup/{filename}` | Манифест и состав архива |
| GET | `/admin/backup/{filename}/download` | Скачать архив |
| POST | `/admin/backup/create` | Создать архив (`include_voices`, `include_adapters`, `description`) |
| DELETE | `/admin/backup/{filename}` | Удалить архив |

### Импорт

| Метод | Endpoint | Описание |
|-------|----------|----------|
| POST | `/admin/backup/{filename}/validate` | Проверить целостность |
| POST | `/admin/backup/restore` | Восстановить из архива |

**Формат запроса:**

```json
{
  "filename": "backup_20260211_120000.zip",
  "restore_database": true,
  "restore_voices": false,
  "restore_adapters": false
}
```

**Ответ:**

```json
{
  "success": true,
  "restored_files": ["data/secretary.db"],
  "manifest": {...}
}
```

## RBAC

| Право (`system`) | Что разрешено |
|------------------|---------------|
| **view** | system-info, список, информация, скачивание архива |
| **edit** | + проверка архива |
| **manage** | + создание, восстановление, удаление |

Быстрый JSON-экспорт/импорт использует права модулей FAQ и TTS.

## Использование

### Резервное копирование

**Еженедельный бэкап:**

```bash
# Создать архив
curl -X POST -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"description": "weekly"}' \
  https://api.example.com/admin/backup/create

# Скачать его
curl -H "Authorization: Bearer $TOKEN" \
  https://api.example.com/admin/backup/backup_20260211_120000.zip/download \
  -o backup_$(date +%Y%m%d).zip
```

### Миграция dev → prod

```bash
# 1. Создать и скачать архив на dev-сервере (см. выше)

# 2. Положить архив в каталог backups/ на prod

# 3. Восстановить на prod
curl -X POST -H "Authorization: Bearer $PROD_TOKEN" -H "Content-Type: application/json" \
  -d '{"filename": "backup_20260211_120000.zip"}' \
  https://prod.example.com/admin/backup/restore
```

### Восстановление после сбоя

```bash
# Восстановить последний архив
curl -X POST -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"filename": "backup_latest.zip", "restore_database": true}' \
  https://api.example.com/admin/backup/restore
```

## Безопасность

| Механизм | Описание |
|----------|----------|
| **Секреты в архиве** | Архив содержит базу целиком, включая API-ключи и токены — храните его как секрет |
| **RBAC проверка** | Создание, восстановление и удаление — только `system: manage` |
| **Проверка целостности** | MD5 каждого файла сверяется перед восстановлением |
| **Страховочная копия** | Текущая база сохраняется как `*.db.bak` перед восстановлением |

## Ограничения

- **Не входят в серверный бэкап:**
  - Wiki-страницы и индексы базы знаний
  - Модели (LLM, TTS, STT)
  - Файл `.env`

- **Голосовые сэмплы** — только каталоги голосов по умолчанию (`Анна/`, `Марина/`)

- **Восстановление** заменяет базу целиком (не слияние)

## Типичные проблемы

### Восстановление отклонено: "Backup validation failed"

**Причина:** Архив повреждён или файл не совпадает с контрольной суммой в манифесте

**Решение:** Скачайте архив заново или используйте другой бэкап

### Ошибка "Invalid export file format"

**Причина:** JSON-файл для быстрого импорта повреждён или не из Settings → export

**Решение:** Проверьте валидность JSON через `jq` и наличие полей `version`, `type`, `data`

---

← [[Settings]] | [[Home]] →
