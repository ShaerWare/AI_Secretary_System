<!--
source: 83956d6dca0e
name: Backup and Settings Transfer
description: Quick JSON export/import of FAQ, TTS presets and LLM parameters, plus server ZIP backups of the database for recovery and migration.
-->
# Backup

Export and import the system configuration for backups and migration between environments.

## Screenshot

<!-- Insert a screenshot of the Backup page -->
![Backup](images/backup.png)

## Concept

Backup works on two levels:
- **Quick export/import** in the browser — the **Settings → export** section: JSON files with FAQ, TTS presets and LLM parameters
- **Server backups** via the `/admin/backup/*` API — ZIP archives with the SQLite database and, optionally, voice samples and LoRA adapters
- **Migrating** settings between environments (dev → prod) is done by downloading an archive and restoring it on another server

## Export types

### 1. FAQ (knowledge base)

The **FAQ Only** button in Settings → export. Exports all FAQ entries (trigger → answer):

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

**Format:** `faq-export-<timestamp>.json`

### 2. TTS Presets (voice presets)

The **TTS Presets** button exports custom voice presets (`GET /admin/tts/presets/custom`).

**Format:** `presets-export-<timestamp>.json`

### 3. Full Config (complete configuration)

The **Full Configuration** button puts FAQ, TTS presets and LLM parameters (`GET /admin/llm/params`) into one file:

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

**Format:** `full-config-export-<timestamp>.json`

Personas, bots, widgets, cloud providers and users are not part of the JSON export — they live in the database and are saved by the server backup (below).

### 4. Server backup (ZIP)

`POST /admin/backup/create` creates the archive `backups/backup_YYYYMMDD_HHMMSS.zip`:

| Contents | When |
|------------|-------|
| `data/secretary.db` (+ WAL/SHM) | Always (a WAL checkpoint runs before copying) |
| `data/*sales*.db` | Always, if such databases exist |
| `voices/...` — voice samples (`.wav`, `.mp3`, `.ogg`) | `include_voices: true` |
| `adapters/...` — LoRA adapters from `finetune/adapters/` | `include_adapters: true` |
| `manifest.json` | Always: version, date, description, sizes and the MD5 of each file |

### Masking sensitive data

A server backup is a copy of the whole database, **including API keys and bot tokens**. Store archives as secrets and do not share them with third parties.

## Import

### Uploading a file

1. Go to **Settings → export**
2. Click **«Import»** in the import block
3. Select a JSON file (FAQ, TTS Presets or Full Config)

### Merge strategy

JSON import **adds** records (not a full overwrite):

| Situation | Action |
|----------|----------|
| **FAQ / preset from the file** | Sent to the system (`POST /admin/faq`, `POST /admin/tts/presets/custom`) |
| **LLM parameters** from Full Config | Not imported |
| **Record exists in the system but not in the import** | **Not deleted** (stays) |

### Restoring a server backup

`POST /admin/backup/restore` with `filename` and the flags `restore_database` (default `true`), `restore_voices`, `restore_adapters`:
- Before restoring, the archive is checked (`manifest.json` present, files present, MD5)
- The current database is saved alongside as `*.db.bak`, old WAL/SHM files are deleted

### Validation

`POST /admin/backup/{filename}/validate` checks that:
- ✅ The ZIP is not corrupted
- ✅ `manifest.json` exists and is readable
- ✅ All files from the manifest are in the archive
- ✅ The MD5 of each file matches the manifest

## Architecture

### Service

`app/services/backup_service.py` — creating, checking and restoring ZIP archives:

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

Quick JSON export/import — `admin/src/composables/useExportImport.ts` (runs in the browser through the regular FAQ and TTS APIs).

### Router

`modules/admin/router_backup.py` — HTTP API (prefix `/admin/backup`).

### Date format

All timestamps are ISO 8601: `2026-02-11T12:00:00`

## API endpoints

### Export

| Method | Endpoint | Description |
|-------|----------|----------|
| GET | `/admin/backup/system-info` | Sizes of the database, voices, adapters; number of backups |
| GET | `/admin/backup/list` | List of archives |
| GET | `/admin/backup/{filename}` | Manifest and archive contents |
| GET | `/admin/backup/{filename}/download` | Download the archive |
| POST | `/admin/backup/create` | Create an archive (`include_voices`, `include_adapters`, `description`) |
| DELETE | `/admin/backup/{filename}` | Delete an archive |

### Import

| Method | Endpoint | Description |
|-------|----------|----------|
| POST | `/admin/backup/{filename}/validate` | Check integrity |
| POST | `/admin/backup/restore` | Restore from an archive |

**Request format:**

```json
{
  "filename": "backup_20260211_120000.zip",
  "restore_database": true,
  "restore_voices": false,
  "restore_adapters": false
}
```

**Response:**

```json
{
  "success": true,
  "restored_files": ["data/secretary.db"],
  "manifest": {...}
}
```

## RBAC

| Permission (`system`) | What is allowed |
|------------------|---------------|
| **view** | system-info, list, info, downloading an archive |
| **edit** | + checking an archive |
| **manage** | + creating, restoring, deleting |

Quick JSON export/import uses the permissions of the FAQ and TTS modules.

## Usage

### Backing up

**Weekly backup:**

```bash
# Create an archive
curl -X POST -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"description": "weekly"}' \
  https://api.example.com/admin/backup/create

# Download it
curl -H "Authorization: Bearer $TOKEN" \
  https://api.example.com/admin/backup/backup_20260211_120000.zip/download \
  -o backup_$(date +%Y%m%d).zip
```

### Migrating dev → prod

```bash
# 1. Create and download an archive on the dev server (see above)

# 2. Put the archive into the backups/ directory on prod

# 3. Restore on prod
curl -X POST -H "Authorization: Bearer $PROD_TOKEN" -H "Content-Type: application/json" \
  -d '{"filename": "backup_20260211_120000.zip"}' \
  https://prod.example.com/admin/backup/restore
```

### Recovering after a failure

```bash
# Restore the latest archive
curl -X POST -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"filename": "backup_latest.zip", "restore_database": true}' \
  https://api.example.com/admin/backup/restore
```

## Security

| Mechanism | Description |
|----------|----------|
| **Secrets in the archive** | The archive contains the whole database, including API keys and tokens — store it as a secret |
| **RBAC check** | Creating, restoring and deleting — `system: manage` only |
| **Integrity check** | The MD5 of each file is verified before restoring |
| **Safety copy** | The current database is saved as `*.db.bak` before restoring |

## Limitations

- **Not included in the server backup:**
  - Wiki pages and knowledge base indexes
  - Models (LLM, TTS, STT)
  - The `.env` file

- **Voice samples** — only the default voice directories (`Анна/`, `Марина/`)

- **Restoring** replaces the whole database (no merge)

## Common problems

### Restore rejected: "Backup validation failed"

**Cause:** The archive is corrupted or a file does not match the checksum in the manifest

**Fix:** Download the archive again or use another backup

### "Invalid export file format" error

**Cause:** The JSON file for the quick import is corrupted or did not come from Settings → export

**Fix:** Check the JSON validity with `jq` and that it has the `version`, `type`, `data` fields

---

← [[Settings]] | [[Home]] →
