<!--
source: dba951a01fa0
name: Сақтық көшірме және баптауларды көшіру
description: Жүйе конфигурациясын JSON түрінде экспорттау және импорттау: FAQ, TTS пресеттері, толық конфигурация, құпия деректерді жасыру және ортадан ортаға көшіру.
-->

# Сақтық көшірме жасау

Сақтық көшірме жасау және орталар арасында көшіру үшін жүйе конфигурациясын экспорттау және импорттау.

## Скриншот

<!-- Backup бетінің скриншотын қойыңыз -->
![Backup](images/backup.png)

## Тұжырымдама

Backup жүйесі мыналарға мүмкіндік береді:
- Конфигурация мен деректерді JSON файлдарына **экспорттау**
- Конфигурацияны JSON-нан жүйеге қайта **импорттау**
- Баптауларды орталар арасында **көшіру** (dev → prod)
- Конфигурацияны Git арқылы **нұсқалау**

Барлық басқару **Settings → Export/Import** бөлімінен жүзеге асады.

## Экспорт түрлері

### 1. FAQ (білім базасы)

Барлық FAQ жазбаларын (сұрақ-жауап жұптарын) экспорттайды:

```json
{
  "faq": [
    {
      "question": "Ботты қалай баптауға болады?",
      "answer": "Telegram бөліміне өтіңіз...",
      "category": "Жалпы",
      "enabled": true,
      "owner_id": 1
    }
  ],
  "exported_at": "2026-02-11T12:00:00Z",
  "version": "1.0"
}
```

**Пішімі:** `faq_backup_YYYYMMDD_HHMMSS.json`

**Көлемі:** 100 жазбаға ~10KB

### 2. TTS Presets (дауыс пресеттері)

TTS-тің барлық пресеттерін экспорттайды (XTTS v2, OpenVoice, Piper):

```json
{
  "tts_presets": [
    {
      "name": "Anna Default",
      "engine": "xtts",
      "voice_id": "anna",
      "speed": 1.0,
      "pitch": 1.0,
      "owner_id": 1
    }
  ],
  "exported_at": "2026-02-11T12:00:00Z",
  "version": "1.0"
}
```

**Пішімі:** `tts_presets_backup_YYYYMMDD_HHMMSS.json`

**Көлемі:** 50 пресетке ~5KB

### 3. Full Config (толық конфигурация)

**Бүкіл жүйені** экспорттайды:

```json
{
  "version": "1.0",
  "exported_at": "2026-02-11T12:00:00Z",
  "faq": [...],
  "tts_presets": [...],
  "cloud_llm_providers": [
    {
      "name": "Gemini Pro",
      "provider_type": "gemini",
      "api_key": "***MASKED***",
      "model_name": "gemini-2.0-flash-exp",
      "owner_id": 1
    }
  ],
  "bot_instances": [
    {
      "bot_id": "sales-bot",
      "bot_token": "***MASKED***",
      "bot_username": "SalesBot",
      "system_prompt": "Сен — сату жөніндегі менеджерсің...",
      "llm_backend": "cloud:1",
      "tts_engine": "xtts",
      "voice_id": "anna",
      "enabled": true,
      "auto_start": true,
      "owner_id": 1
    }
  ],
  "widget_instances": [
    {
      "instance_id": "support-widget",
      "display_name": "Support Chat",
      "system_prompt": "Сен — қолдау агентісің...",
      "llm_backend": "vllm",
      "persona": "anna",
      "appearance_config": {
        "title": "Қолдау 24/7",
        "greeting": "Сәлеметсіз бе! Қалай көмектесе аламын?",
        "primary_color": "#c2410c"
      },
      "enabled": true,
      "owner_id": 1
    }
  ]
}
```

**Пішімі:** `full_config_backup_YYYYMMDD_HHMMSS.json`

**Көлемі:** Боттар мен виджеттер санына байланысты (орташа жүйе үшін ~100KB)

### Sensitive деректерді жасыру

Экспорт кезінде автоматты түрде **жасырылады**:
- `api_key` → `"***MASKED***"`
- `bot_token` → `"***MASKED***"`
- `client_secret` → `"***MASKED***"`
- `notification_secret` → `"***MASKED***"`

Импорт кезінде:
- Мәні = `"***MASKED***"` болса → **жаңартылмайды** (ескісі қалады)
- Мәні != `"***MASKED***"` болса → **жаңартылады**

## Импорт

### Файлды жүктеу

1. **Settings → Import** бөліміне өтіңіз
2. **"Файлды таңдау"** батырмасын басыңыз
3. JSON-бэкапты таңдаңыз (кез келген түрі: FAQ, TTS Presets немесе Full Config)
4. **"Импорттау"** батырмасын басыңыз

### Біріктіру стратегиясы

Импорт **merge стратегиясын** қолданады (толық қайта жазу емес):

| Жағдай | Әрекет |
|----------|----------|
| **Жазба бар** (ID немесе бірегей өріс бойынша) | Жаңартылады (merge) |
| **Жазба жаңа** | Құрылады |
| **Жазба жүйеде бар, бірақ импортта жоқ** | **Жойылмайды** (қалады) |

### Мысал

**Ағымдағы жүйе:**
- FAQ: 100 жазба
- Боттар: 5 бот

**Импорт файлы:**
- FAQ: 50 жазба (20 жаңа, 30 жаңарту)
- Боттар: 3 бот (1 жаңа, 2 жаңарту)

**Нәтиже:**
- FAQ: **120 жазба** (100 + 20 жаңа)
- Боттар: **6 бот** (5 + 1 жаңа)

### Валидация

Импорт алдында жүйе мыналарды тексереді:
- ✅ JSON жарамды
- ✅ Пішім нұсқасы үйлесімді
- ✅ Міндетті өрістер бар
- ✅ Деректер түрлері дұрыс

Қате болса → импорт кері қайтарылады (rollback), жүйе бастапқы күйінде қалады.

## Архитектура

### Сервис

`app/services/backup_service.py` — экспорт/импорттың негізгі логикасы:

```python
class BackupService:
    async def export_faq() -> dict
    async def export_tts_presets() -> dict
    async def export_full_config() -> dict
    async def import_config(data: dict) -> ImportResult
```

### Роутер

`app/routers/backup.py` — HTTP API:

```python
@router.get("/admin/backup/export/faq")
@router.get("/admin/backup/export/presets")
@router.get("/admin/backup/export/full")
@router.post("/admin/backup/import")
```

### Күн пішімі

Барлық timestamps ISO 8601 пішімінде: `2026-02-11T12:00:00Z`

## API эндпоинттері

### Экспорт

| Әдіс | Endpoint | Сипаттама |
|-------|----------|----------|
| GET | `/admin/backup/export/faq` | FAQ жүктеп алу (JSON) |
| GET | `/admin/backup/export/presets` | TTS пресеттерін жүктеп алу (JSON) |
| GET | `/admin/backup/export/full` | Толық конфигурацияны жүктеп алу (JSON) |

### Импорт

| Әдіс | Endpoint | Сипаттама |
|-------|----------|----------|
| POST | `/admin/backup/import` | JSON жүктеу және импорттау |

**Сұраныс пішімі (multipart/form-data):**

```http
POST /admin/backup/import
Content-Type: multipart/form-data

------WebKitFormBoundary
Content-Disposition: form-data; name="file"; filename="backup.json"
Content-Type: application/json

{...}
------WebKitFormBoundary--
```

**Жауап:**

```json
{
  "success": true,
  "message": "Импорт завершён",
  "imported": {
    "faq": 20,
    "tts_presets": 5,
    "bot_instances": 2,
    "widget_instances": 1
  },
  "updated": {
    "faq": 30,
    "bot_instances": 2
  }
}
```

## RBAC

| Рөл | FAQ экспорты | Full экспорты | Импорт |
|------|-------------|--------------|--------|
| **Admin** | ✅ Барлық FAQ | ✅ Бүкіл жүйе | ✅ Кез келген деректер |
| **User/Web** | ✅ Өз FAQ-тары | ❌ Тыйым салынған | ✅ Өз FAQ-тары |
| **Guest** | ❌ Тыйым салынған | ❌ Тыйым салынған | ❌ Тыйым салынған |

## Пайдалану

### Сақтық көшірме жасау

**Апта сайынғы бэкап:**

```bash
# Толық конфигурацияны жүктеп алу
curl -H "Authorization: Bearer $TOKEN" \
  https://api.example.com/admin/backup/export/full \
  -o backup_$(date +%Y%m%d).json

# Git-ке сақтау
git add backups/
git commit -m "Backup $(date +%Y-%m-%d)"
git push
```

### dev → prod көшіру

```bash
# 1. dev-серверден экспорттау
curl -H "Authorization: Bearer $DEV_TOKEN" \
  https://dev.example.com/admin/backup/export/full \
  -o dev_config.json

# 2. Sensitive деректерді өңдеу (API keys, tokens)
vim dev_config.json

# 3. prod-қа импорттау
curl -H "Authorization: Bearer $PROD_TOKEN" \
  -F "file=@dev_config.json" \
  https://prod.example.com/admin/backup/import
```

### Ақаудан кейін қалпына келтіру

```bash
# Соңғы бэкапты импорттау
curl -H "Authorization: Bearer $TOKEN" \
  -F "file=@backup_latest.json" \
  https://api.example.com/admin/backup/import
```

## Қауіпсіздік

| Механизм | Сипаттама |
|----------|----------|
| **Sensitive жасыру** | API keys мен токендер `***MASKED***` ретінде экспортталады |
| **RBAC тексеруі** | Full Config экспорты/импорты тек Admin үшін |
| **Rollback** | Қате болғанда импорт кері қайтарылады |
| **Аудит логы** | Барлық импорттар `user_id` және timestamp-пен логқа жазылады |

## Шектеулер

- **Экспортталмайды:**
  - Чат-сессиялар (`ChatSession`)
  - GSM қоңыраулар логтары (`GSMCallLog`, `GSMSMSLog`)
  - Төлемдер тарихы (`Payment`)
  - Wiki RAG индексі (автоматты түрде қайта индекстеледі)
  - Пайдаланушылар (`User`) — тек `scripts/manage_users.py` арқылы

- **Импорт файлының ең үлкен көлемі:** 50MB

- **Нұсқа пішімі:** Жүйе нұсқалардың үйлесімділігін тексереді; ескі пішімдерді импорттау миграцияны талап етуі мүмкін

## Жиі кездесетін мәселелер

### Импорт bot_token-ді жаңартпайды

**Себебі:** Токен жасырылған (`"***MASKED***"`)

**Шешімі:** Импорт алдында JSON-ды өңдеп, нақты токенді көрсетіңіз

### "Invalid JSON format" қатесі

**Себебі:** Файл бүлінген немесе пішімі дұрыс емес

**Шешімі:** JSON жарамдылығын `jq` немесе JSON-валидатор арқылы тексеріңіз

### Импорт үзілді, жүйе үйлесімсіз күйде

**Себебі:** Rollback іске аспады (баг)

**Шешімі:** Алдыңғы бэкаптан қалпына келтіріңіз немесе ДҚ-ны миграциялар арқылы қайта құрыңыз

---

← [[Settings]] | [[Home]] →
