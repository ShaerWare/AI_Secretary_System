<!--
source: dba951a01fa0
name: Backup and Settings Transfer
description: Export and import the system configuration (FAQ, TTS presets, bots, widgets, LLM providers) for backups and migration between environments.
-->
# Backup

Export and import the system configuration for backups and migration between environments.

## Screenshot

<!-- Insert a screenshot of the Backup page -->
![Backup](images/backup.png)

## Concept

The backup system lets you:
- **Export** configuration and data to JSON files
- **Import** configuration from JSON back into the system
- **Migrate** settings between environments (dev → prod)
- **Version** the configuration with Git

Everything is managed from the **Settings → Export/Import** section.

## Export types

### 1. FAQ (knowledge base)

Exports all FAQ entries (question-answer pairs):

```json
{
  "faq": [
    {
      "question": "Как настроить бота?",
      "answer": "Перейдите в раздел Telegram...",
      "category": "Общие",
      "enabled": true,
      "owner_id": 1
    }
  ],
  "exported_at": "2026-02-11T12:00:00Z",
  "version": "1.0"
}
```

**Format:** `faq_backup_YYYYMMDD_HHMMSS.json`

**Size:** ~10KB per 100 entries

### 2. TTS Presets (voice presets)

Exports all TTS presets (XTTS v2, OpenVoice, Piper):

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

**Format:** `tts_presets_backup_YYYYMMDD_HHMMSS.json`

**Size:** ~5KB per 50 presets

### 3. Full Config (complete configuration)

Exports **the whole system**:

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
      "system_prompt": "Ты — менеджер по продажам...",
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
      "system_prompt": "Ты — агент поддержки...",
      "llm_backend": "vllm",
      "persona": "anna",
      "appearance_config": {
        "title": "Поддержка 24/7",
        "greeting": "Здравствуйте! Чем могу помочь?",
        "primary_color": "#c2410c"
      },
      "enabled": true,
      "owner_id": 1
    }
  ]
}
```

**Format:** `full_config_backup_YYYYMMDD_HHMMSS.json`

**Size:** Depends on the number of bots and widgets (~100KB for an average system)

### Masking sensitive data

On export, the following are **masked** automatically:
- `api_key` → `"***MASKED***"`
- `bot_token` → `"***MASKED***"`
- `client_secret` → `"***MASKED***"`
- `notification_secret` → `"***MASKED***"`

On import:
- If the value = `"***MASKED***"` → **not updated** (the old value stays)
- If the value != `"***MASKED***"` → **updated**

## Import

### Uploading a file

1. Go to **Settings → Import**
2. Click **"Choose file"**
3. Select a JSON backup (of any type: FAQ, TTS Presets or Full Config)
4. Click **"Import"**

### Merge strategy

Import uses a **merge strategy** (not a full overwrite):

| Situation | Action |
|----------|----------|
| **Record exists** (by ID or a unique field) | Updated (merge) |
| **Record is new** | Created |
| **Record exists in the system but not in the import** | **Not deleted** (stays) |

### Example

**Current system:**
- FAQ: 100 entries
- Bots: 5 bots

**Imported file:**
- FAQ: 50 entries (20 new, 30 updates)
- Bots: 3 bots (1 new, 2 updates)

**Result:**
- FAQ: **120 entries** (100 + 20 new)
- Bots: **6 bots** (5 + 1 new)

### Validation

Before importing, the system checks that:
- ✅ The JSON is valid
- ✅ The format version is compatible
- ✅ Required fields are present
- ✅ Data types are correct

On error → the import is rolled back, and the system stays in its original state.

## Architecture

### Service

`app/services/backup_service.py` — the main export/import logic:

```python
class BackupService:
    async def export_faq() -> dict
    async def export_tts_presets() -> dict
    async def export_full_config() -> dict
    async def import_config(data: dict) -> ImportResult
```

### Router

`app/routers/backup.py` — HTTP API:

```python
@router.get("/admin/backup/export/faq")
@router.get("/admin/backup/export/presets")
@router.get("/admin/backup/export/full")
@router.post("/admin/backup/import")
```

### Date format

All timestamps are ISO 8601: `2026-02-11T12:00:00Z`

## API endpoints

### Export

| Method | Endpoint | Description |
|-------|----------|----------|
| GET | `/admin/backup/export/faq` | Download FAQ (JSON) |
| GET | `/admin/backup/export/presets` | Download TTS presets (JSON) |
| GET | `/admin/backup/export/full` | Download the full configuration (JSON) |

### Import

| Method | Endpoint | Description |
|-------|----------|----------|
| POST | `/admin/backup/import` | Upload and import JSON |

**Request format (multipart/form-data):**

```http
POST /admin/backup/import
Content-Type: multipart/form-data

------WebKitFormBoundary
Content-Disposition: form-data; name="file"; filename="backup.json"
Content-Type: application/json

{...}
------WebKitFormBoundary--
```

**Response:**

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

| Role | Export FAQ | Export Full | Import |
|------|-------------|--------------|--------|
| **Admin** | ✅ All FAQ | ✅ The whole system | ✅ Any data |
| **User/Web** | ✅ Own FAQ | ❌ Forbidden | ✅ Own FAQ |
| **Guest** | ❌ Forbidden | ❌ Forbidden | ❌ Forbidden |

## Usage

### Backing up

**Weekly backup:**

```bash
# Download the full configuration
curl -H "Authorization: Bearer $TOKEN" \
  https://api.example.com/admin/backup/export/full \
  -o backup_$(date +%Y%m%d).json

# Save to Git
git add backups/
git commit -m "Backup $(date +%Y-%m-%d)"
git push
```

### Migrating dev → prod

```bash
# 1. Export from the dev server
curl -H "Authorization: Bearer $DEV_TOKEN" \
  https://dev.example.com/admin/backup/export/full \
  -o dev_config.json

# 2. Edit the sensitive data (API keys, tokens)
vim dev_config.json

# 3. Import on prod
curl -H "Authorization: Bearer $PROD_TOKEN" \
  -F "file=@dev_config.json" \
  https://prod.example.com/admin/backup/import
```

### Recovering after a failure

```bash
# Import the latest backup
curl -H "Authorization: Bearer $TOKEN" \
  -F "file=@backup_latest.json" \
  https://api.example.com/admin/backup/import
```

## Security

| Mechanism | Description |
|----------|----------|
| **Sensitive data masking** | API keys and tokens are exported as `***MASKED***` |
| **RBAC check** | Admin-only for Full Config export/import |
| **Rollback** | The import is rolled back on errors |
| **Audit log** | All imports are logged with `user_id` and a timestamp |

## Limitations

- **Not exported:**
  - Chat sessions (`ChatSession`)
  - GSM call logs (`GSMCallLog`, `GSMSMSLog`)
  - Payment history (`Payment`)
  - Wiki RAG index (reindexed automatically)
  - Users (`User`) — only via `scripts/manage_users.py`

- **Maximum import file size:** 50MB

- **Version format:** The system checks version compatibility; importing older formats may require a migration

## Common problems

### Import does not update bot_token

**Cause:** The token is masked (`"***MASKED***"`)

**Fix:** Edit the JSON before importing and put in the real token

### "Invalid JSON format" error

**Cause:** The file is corrupted or has the wrong format

**Fix:** Check the JSON validity with `jq` or a JSON validator

### Import interrupted, the system is in an inconsistent state

**Cause:** Rollback did not work (a bug)

**Fix:** Restore from a previous backup or recreate the DB through migrations

---

← [[Settings]] | [[Home]] →
