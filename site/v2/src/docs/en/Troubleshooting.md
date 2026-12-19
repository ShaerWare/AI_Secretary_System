<!--
source: 2e3498a26a82
name: Troubleshooting
description: Common Sekretar24 problems and fixes: vLLM and cloud LLMs, TTS, Telegram bots, widgets, amoCRM, Docker, database, logs and monitoring.
-->

# Troubleshooting

Common problems, their causes and how to fix them.

## vLLM / LLM

### vLLM does not start

**Symptoms:**
- "CUDA out of memory" error
- The vllm container crashes on startup
- Timeout when calling the vLLM API

**Causes and solutions:**

| Cause | Solution |
|---------|---------|
| Not enough GPU memory | vLLM needs ~6GB. Check `nvidia-smi` and close other GPU processes |
| Incompatible CUDA version | Update the NVIDIA drivers (CUDA 11.8+ required) |
| Image not pulled | Run `docker pull vllm/vllm-openai:latest` (~9GB) |
| Model not loaded | Check the model path in `docker-compose.yml` |

**Check:**
```bash
# vLLM container logs
docker logs ai-secretary-vllm

# API availability
curl http://localhost:11434/v1/models
```

### Cloud LLM does not respond

**Symptoms:**
- Timeout on a request to the cloud provider
- "API key invalid" error
- 429 Too Many Requests

**Solutions:**

| Problem | Solution |
|----------|---------|
| Wrong API key | Check the key in Admin Panel → LLM → Cloud LLM Providers |
| Provider unavailable | Click "Test" to check availability |
| Gemini is blocked | Set up a VLESS proxy (see [[VLESS-Proxy]]) |
| Rate limit exceeded | Switch to another provider or wait for the quota to reset |

**Check:**
```bash
# Test a provider via the API (provider ID from the LLM section)
curl -X POST http://localhost:8002/admin/llm/providers/<id>/test \
  -H "Authorization: Bearer <token>"
```

### Slow LLM responses

**Causes:**
- The model is too large (>7B parameters)
- The GPU is busy with other tasks
- High temperature / max_tokens

**Solutions:**
1. Switch to a faster model (Qwen2.5-3B instead of 7B)
2. Check GPU utilization in Admin Panel → Monitoring
3. Lower `max_tokens` in the LLM settings (2048 → 1024)
4. Lower `temperature` for more predictable answers

## TTS (speech synthesis)

### XTTS CUDA error

**Symptoms:**
- "RuntimeError: CUDA error: no kernel image is available"
- TTS stops working after switching to XTTS

**Cause:** XTTS requires a GPU with Compute Capability >= 7.0

| GPU | Compute Capability | XTTS support |
|-----|-------------------|----------------|
| RTX 3060+ | 8.6 | ✅ |
| RTX 2060+ | 7.5 | ✅ |
| GTX 1080 Ti | 6.1 | ❌ (use OpenVoice) |
| GTX 1060 | 6.1 | ❌ (use Piper) |

**Solution:** Switch to OpenVoice or Piper in Admin Panel → TTS

### No sound in the chat

**Check:**
1. Admin Panel → TTS → choose a voice of the engine you need (XTTS, OpenVoice, Piper)
2. Admin Panel → TTS → choose an XTTS preset
3. Test the voice: in the "Test Synthesis" section enter text → "Synthesize"

**Possible causes:**

| Problem | Solution |
|----------|---------|
| No TTS engine selected | Choose XTTS, OpenVoice or Piper |
| No voice preset | Create a preset in Admin Panel → TTS |
| Synthesis error | Check the orchestrator logs: `docker logs ai-secretary` |

### GPU out of memory during TTS

**Symptoms:**
- XTTS works but crashes with OOM after a while
- The system hangs after synthesizing several audio clips

**Cause:** vLLM (50%, ~6GB) + XTTS (~5GB) do not fit into a 12GB GPU

**Solutions:**
1. Use XTTS only for short phrases (<100 characters)
2. Switch to Piper (runs on CPU, 0 GPU memory)
3. Lower vLLM `gpu_memory_utilization` to 0.4 in `docker-compose.yml`
4. Use OpenVoice (needs less GPU memory)

## Telegram bots

### The bot does not start

**Symptoms:**
- Status "stopped" in Admin Panel → Telegram Bots
- Error in the logs: "Unauthorized"

**Check:**
```bash
# Bot logs (ID from the admin panel)
cat logs/telegram_bot_1.log

# Or in real time
tail -f logs/telegram_bot_1.log
```

**Solutions:**

| Error | Solution |
|--------|---------|
| "401 Unauthorized" | Wrong token — get a new one from @BotFather |
| "Conflict: terminated by other getUpdates" | The bot is running somewhere else — stop the duplicate |
| "Network error" | Check the internet connection |

### The bot does not reply to messages

**Causes:**

1. **LLM backend not configured:** Admin Panel → Telegram Bots → [Bot] → AI Settings → choose an LLM backend
2. **vLLM unavailable:** check `curl http://localhost:11434/v1/models`
3. **Cloud LLM provider disabled:** Admin Panel → LLM → Cloud LLM Providers → enable the provider
4. **Error in the prompt:** check that the bot's system prompt is correct

**Debug:**
```bash
# Check the bot status
curl -X GET http://localhost:8002/admin/telegram/instances/<id>/status \
  -H "Authorization: Bearer <token>"

# The last lines of the bot log
curl -X GET http://localhost:8002/admin/telegram/instances/<id>/logs \
  -H "Authorization: Bearer <token>"
```

### Payments do not work

**YooMoney:**

1. Check the Payment Config in the bot settings
2. Make sure the webhook URL is correct
3. Check the secret key in the YooMoney settings

**Telegram Stars:**

1. Make sure Stars is enabled in the bot settings (the «Payments» section in the bot edit dialog)
2. Check that the bot has permission to accept payments (@BotFather → /mybots → Bot Settings → Payments)

## Widgets

### The widget does not show on the website

**Symptoms:**
- The `widget.js` script loads, but the icon does not appear
- No errors in the console — a disabled widget is simply not rendered

**Causes:**

| Problem | Solution |
|----------|---------|
| The widget is disabled | Admin Panel → Chat Widget → enable the widget |
| Domain not whitelisted | Add the domain to `allowed_domains` (for example: `example.com`) |
| `/widget/status` returns `enabled: false` | Check the widget status via the API |

**Status check (public endpoint):**
```bash
curl http://localhost:8002/widget/status?instance=<id>
# Response: {"enabled": true}
```

### CORS errors

**Symptoms:**
- The browser blocks requests to the API
- "Access-Control-Allow-Origin" error

**Solution:** the CORS headers are set by the server. By default `CORS_ORIGINS=*` allows any domain; if `CORS_ORIGINS` holds a list of domains, only those and the domains from the widgets' `allowed_domains` are allowed. If the problem persists:

1. Check that you are using the current version of the widget
2. Make sure the tunnel URL is correct (ngrok, cloudflare, etc.)
3. Check `CORS_ORIGINS` in `.env` and the widget's `allowed_domains`

## amoCRM

### Cannot connect to amoCRM

**Symptoms:**
- The OAuth redirect does not work
- "invalid_client" error
- Timeout on the connection test

**Solutions:**

| Problem | Solution |
|----------|---------|
| Wrong subdomain | It must be `yourcompany` (not `yourcompany.amocrm.ru`) |
| Wrong client_id / secret | Copy them from the integration settings in amoCRM |
| Wrong redirect_uri | It must match the one set in the integration (for example: `http://localhost:8002/admin/crm/oauth-redirect`) |

**Connecting:**
1. Admin Panel → CRM → «Settings» tab: enter the subdomain, Client ID, Client Secret and Redirect URI
2. Click «Connect» and confirm access in amoCRM
3. After you return, the system exchanges the code for tokens by itself

### Docker cannot reach amoCRM (VPN on the host)

**Symptoms:**
- The amoCRM API is reachable from the host but not from the Docker container
- "Connection timeout" error

**Cause:** The VPN is configured only on the host; the Docker bridge has no access to it

**Solution:** Run a proxy on the host

1. **Run the proxy script on the host:**
```bash
python scripts/amocrm_proxy.py
# The proxy listens on http://localhost:8899
```

2. **Set the env variable in Docker:**
```bash
AMOCRM_PROXY=http://host.docker.internal:8899
```

3. **Restart the orchestrator:**
```bash
docker compose restart orchestrator
```

Now all requests to amoCRM go through the host proxy, which has VPN access.

## Docker

### ModuleNotFoundError when the container starts

**Symptoms:**
- The container crashes right after starting
- Error: `ModuleNotFoundError: No module named 'modules'` or `No module named 'modules.claude_code.router'`

**Cause:** The `modules/` and `whatsapp_bot/` directories are missing from the Docker image — they are not listed in the Dockerfile `COPY` instructions.

**Solution:** Make sure the Dockerfile (in both stages — GPU and CPU) contains these lines:

```dockerfile
COPY modules/ ./modules/
COPY whatsapp_bot/ ./whatsapp_bot/
```

After adding them, rebuild the image:

```bash
docker compose up -d --build
```

### CPU build: openai-whisper fails to build

**Symptoms:**
- `pip install` fails with `ModuleNotFoundError: No module named 'pkg_resources'`
- Error while building the Docker image in the CPU stage

**Cause:** The `openai-whisper` package is incompatible with newer setuptools versions in the Docker CPU image.

**Solution:** In the CPU stage of the Dockerfile, replace the requirements install line:

```dockerfile
# Instead of:
&& pip install -r requirements.txt
# Use:
&& grep -v whisper requirements.txt > /tmp/req-cpu.txt && pip install -r /tmp/req-cpu.txt
```

Whisper is not needed in CPU mode — Vosk is used for STT.

## General problems

### Vosk model not found

**Symptoms:**
- STT does not work
- "Model path not found" error

**Solution:** Download the Vosk model:

```bash
mkdir -p models/vosk
cd models/vosk
wget https://alphacephei.com/vosk/models/vosk-model-small-ru-0.22.zip
unzip vosk-model-small-ru-0.22.zip
mv vosk-model-small-ru-0.22 model
```

The path must be: `models/vosk/model/am/`, `models/vosk/model/graph/`, etc.

### OpenWebUI cannot connect to vLLM

**Symptoms:**
- OpenWebUI does not see the models
- "Connection refused" error

**Cause:** In Docker, `localhost` points inside the container

**Solution:** In the OpenWebUI settings, enter:
```
http://172.17.0.1:11434
```
This is the Docker bridge IP, reachable from containers.

### Database error

**Symptoms:**
- "database is locked"
- "unable to open database file"

**Solutions:**

| Problem | Solution |
|----------|---------|
| Not enough disk space | Free up disk space: `df -h`, delete old logs |
| The DB file is corrupted | Restore from a backup via the API: `GET /admin/backup/list`, then `POST /admin/backup/restore` (see [[Backup]]) |
| A migration was not applied | Run the migrations: `alembic upgrade head` (and the needed `python scripts/migrate_*.py`) |

**DB integrity check:**
```bash
sqlite3 data/secretary.db "PRAGMA integrity_check;"
# The response must be: ok
```

## Logs and monitoring

### Where to find logs

| Service | Log path |
|--------|--------------|
| Orchestrator | `docker logs ai-secretary` (locally: `logs/orchestrator.log`) |
| vLLM | `docker logs ai-secretary-vllm` |
| Telegram bot | `logs/telegram_bot_{id}.log` |
| GSM | in the orchestrator logs |

### Useful commands

```bash
# All logs in real time
docker compose logs -f

# Orchestrator only
docker compose logs -f orchestrator

# Last 100 lines
docker compose logs --tail=100 orchestrator

# Service status
curl http://localhost:8002/health

# GPU monitoring
nvidia-smi -l 1
```

## Further help

If the problem is not solved:

1. Check [[Installation]] — an installation step may have been missed
2. Study the [[API-Reference]] — make sure the requests are correct
3. Open an issue on GitHub with logs and a description of the problem
4. Ask a question in the project's Telegram chat

---

← [[API-Reference]] | [[Home]] →
