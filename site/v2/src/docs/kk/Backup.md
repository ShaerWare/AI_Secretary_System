<!--
source: 83956d6dca0e
name: Сақтық көшірме және баптауларды көшіру
description: FAQ, TTS пресеттері мен LLM параметрлерін JSON түрінде жылдам экспорттау/импорттау және қалпына келтіру мен көшіруге арналған дерекқордың серверлік ZIP-бэкаптары.
-->
# Сақтық көшірме жасау

Сақтық көшірме жасау және орталар арасында көшіру үшін жүйе конфигурациясын экспорттау және импорттау.

## Скриншот

<!-- Backup бетінің скриншотын қойыңыз -->
![Backup](images/backup.png)

## Тұжырымдама

Сақтық көшірме жасау екі деңгейде құрылған:
- Браузердегі **жылдам экспорт/импорт** — **Settings → export** бөлімі: FAQ, TTS пресеттері және LLM параметрлері бар JSON файлдары
- `/admin/backup/*` API арқылы **серверлік бэкаптар** — SQLite дерекқоры және, қалауыңызша, дауыс сэмплдері мен LoRA-адаптерлері бар ZIP-архивтер
- Баптауларды орталар арасында (dev → prod) архивті жүктеп алып, оны басқа серверде қалпына келтіру арқылы **көшіруге** болады

## Экспорт түрлері

### 1. FAQ (білім базасы)

Settings → export бөліміндегі **FAQ Only** батырмасы. Барлық FAQ жазбаларын (триггер → жауап) экспорттайды:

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

**Пішімі:** `faq-export-<timestamp>.json`

### 2. TTS Presets (дауыс пресеттері)

**TTS Presets** батырмасы пайдаланушылық дауыс пресеттерін экспорттайды (`GET /admin/tts/presets/custom`).

**Пішімі:** `presets-export-<timestamp>.json`

### 3. Full Config (толық конфигурация)

**Full Configuration** батырмасы — бір файлда FAQ, TTS пресеттері және LLM параметрлері (`GET /admin/llm/params`):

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

**Пішімі:** `full-config-export-<timestamp>.json`

Персоналар, боттар, виджеттер, бұлттық провайдерлер және пайдаланушылар JSON-экспортқа кірмейді — олар дерекқорда сақталады және серверлік бэкап арқылы сақталады (төменде).

### 4. Серверлік бэкап (ZIP)

`POST /admin/backup/create` `backups/backup_YYYYMMDD_HHMMSS.zip` архивін жасайды:

| Мазмұны | Қашан |
|------------|-------|
| `data/secretary.db` (+ WAL/SHM) | Әрқашан (көшірмес бұрын WAL checkpoint орындалады) |
| `data/*sales*.db` | Әрқашан, мұндай базалар болса |
| `voices/...` — дауыс сэмплдері (`.wav`, `.mp3`, `.ogg`) | `include_voices: true` |
| `adapters/...` — `finetune/adapters/` ішіндегі LoRA-адаптерлер | `include_adapters: true` |
| `manifest.json` | Әрқашан: нұсқа, күн, сипаттама, әр файлдың көлемі мен MD5 |

### Sensitive деректерді жасыру

Серверлік бэкап — бүкіл дерекқордың көшірмесі, **API-кілттер мен бот токендерін қоса**. Архивтерді құпия ретінде сақтаңыз және үшінші тұлғаларға бермеңіз.

## Импорт

### Файлды жүктеу

1. **Settings → export** бөліміне өтіңіз
2. Импорт блогындағы **«Импорт»** батырмасын басыңыз
3. JSON файлын таңдаңыз (FAQ, TTS Presets немесе Full Config)

### Біріктіру стратегиясы

JSON импорты жазбаларды **қосады** (толық қайта жазу емес):

| Жағдай | Әрекет |
|----------|----------|
| **Файлдағы FAQ / пресет** | Жүйеге жіберіледі (`POST /admin/faq`, `POST /admin/tts/presets/custom`) |
| Full Config ішіндегі **LLM параметрлері** | Импортталмайды |
| **Жазба жүйеде бар, бірақ импортта жоқ** | **Жойылмайды** (қалады) |

### Серверлік бэкапты қалпына келтіру

`filename` және `restore_database` (әдепкі бойынша `true`), `restore_voices`, `restore_adapters` жалаушаларымен `POST /admin/backup/restore`:
- Қалпына келтірер алдында архив тексеріледі (`manifest.json` бар-жоғы, файлдардың бар-жоғы, MD5)
- Ағымдағы база қасында `*.db.bak` ретінде сақталады, ескі WAL/SHM файлдары жойылады

### Валидация

`POST /admin/backup/{filename}/validate` мыналарды тексереді:
- ✅ ZIP бүлінбеген
- ✅ `manifest.json` бар және оқылады
- ✅ Манифесттегі барлық файлдар архивте бар
- ✅ Әр файлдың MD5-і манифестпен сәйкес келеді

## Архитектура

### Сервис

`app/services/backup_service.py` — ZIP-архивтерді жасау, тексеру және қалпына келтіру:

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

Жылдам JSON экспорт/импорт — `admin/src/composables/useExportImport.ts` (браузерде FAQ және TTS-тің кәдімгі API-лары арқылы жұмыс істейді).

### Роутер

`modules/admin/router_backup.py` — HTTP API (`/admin/backup` префиксі).

### Күн пішімі

Барлық timestamps ISO 8601 пішімінде: `2026-02-11T12:00:00`

## API эндпоинттері

### Экспорт

| Әдіс | Endpoint | Сипаттама |
|-------|----------|----------|
| GET | `/admin/backup/system-info` | Дерекқордың, дауыстардың, адаптерлердің көлемі, бэкаптар саны |
| GET | `/admin/backup/list` | Архивтер тізімі |
| GET | `/admin/backup/{filename}` | Архивтің манифесті мен құрамы |
| GET | `/admin/backup/{filename}/download` | Архивті жүктеп алу |
| POST | `/admin/backup/create` | Архив жасау (`include_voices`, `include_adapters`, `description`) |
| DELETE | `/admin/backup/{filename}` | Архивті жою |

### Импорт

| Әдіс | Endpoint | Сипаттама |
|-------|----------|----------|
| POST | `/admin/backup/{filename}/validate` | Тұтастығын тексеру |
| POST | `/admin/backup/restore` | Архивтен қалпына келтіру |

**Сұраныс пішімі:**

```json
{
  "filename": "backup_20260211_120000.zip",
  "restore_database": true,
  "restore_voices": false,
  "restore_adapters": false
}
```

**Жауап:**

```json
{
  "success": true,
  "restored_files": ["data/secretary.db"],
  "manifest": {...}
}
```

## RBAC

| Құқық (`system`) | Не рұқсат етілген |
|------------------|---------------|
| **view** | system-info, тізім, ақпарат, архивті жүктеп алу |
| **edit** | + архивті тексеру |
| **manage** | + жасау, қалпына келтіру, жою |

Жылдам JSON экспорт/импорт FAQ және TTS модульдерінің құқықтарын пайдаланады.

## Пайдалану

### Сақтық көшірме жасау

**Апта сайынғы бэкап:**

```bash
# Архив жасау
curl -X POST -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"description": "weekly"}' \
  https://api.example.com/admin/backup/create

# Оны жүктеп алу
curl -H "Authorization: Bearer $TOKEN" \
  https://api.example.com/admin/backup/backup_20260211_120000.zip/download \
  -o backup_$(date +%Y%m%d).zip
```

### dev → prod көшіру

```bash
# 1. dev-серверде архив жасап, жүктеп алу (жоғарыны қараңыз)

# 2. Архивті prod-тағы backups/ каталогына салу

# 3. prod-та қалпына келтіру
curl -X POST -H "Authorization: Bearer $PROD_TOKEN" -H "Content-Type: application/json" \
  -d '{"filename": "backup_20260211_120000.zip"}' \
  https://prod.example.com/admin/backup/restore
```

### Ақаудан кейін қалпына келтіру

```bash
# Соңғы архивті қалпына келтіру
curl -X POST -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"filename": "backup_latest.zip", "restore_database": true}' \
  https://api.example.com/admin/backup/restore
```

## Қауіпсіздік

| Механизм | Сипаттама |
|----------|----------|
| **Архивтегі құпиялар** | Архивте бүкіл дерекқор бар, API-кілттер мен токендерді қоса — оны құпия ретінде сақтаңыз |
| **RBAC тексеруі** | Жасау, қалпына келтіру және жою — тек `system: manage` |
| **Тұтастықты тексеру** | Қалпына келтірер алдында әр файлдың MD5-і салыстырылады |
| **Сақтандыру көшірмесі** | Қалпына келтірер алдында ағымдағы база `*.db.bak` ретінде сақталады |

## Шектеулер

- **Серверлік бэкапқа кірмейді:**
  - Wiki беттері және білім базасының индекстері
  - Модельдер (LLM, TTS, STT)
  - `.env` файлы

- **Дауыс сэмплдері** — тек әдепкі дауыс каталогтары (`Анна/`, `Марина/`)

- **Қалпына келтіру** бүкіл базаны ауыстырады (біріктіру емес)

## Жиі кездесетін мәселелер

### Қалпына келтіру қабылданбады: "Backup validation failed"

**Себебі:** Архив бүлінген немесе файл манифесттегі бақылау сомасымен сәйкес келмейді

**Шешімі:** Архивті қайта жүктеп алыңыз немесе басқа бэкапты пайдаланыңыз

### "Invalid export file format" қатесі

**Себебі:** Жылдам импортқа арналған JSON файлы бүлінген немесе Settings → export бөлімінен алынбаған

**Шешімі:** JSON жарамдылығын `jq` арқылы және `version`, `type`, `data` өрістерінің бар-жоғын тексеріңіз

---

← [[Settings]] | [[Home]] →
