<!--
source: b8a74c770552
name: Deployment profiles
description: The DEPLOYMENT_MODE variable runs the same Sekretar24 code on a GPU server (full set) or in the cloud (cloud LLMs only, no heavy GPU dependencies).
-->
# Deployment Profiles

Control the system's operating mode with the `DEPLOYMENT_MODE` environment variable. It lets you run the same code on a GPU server (the full set) and in the cloud (cloud LLMs only, without heavy GPU dependencies).

## Why you need it

Without deployment profiles the system **always** loads every service — XTTS, Piper, OpenVoice, STT, GSM, GPU monitoring. On a cloud server without a GPU this means:
- Extra errors in the logs on initialization attempts
- Pointless tabs in the admin panel (TTS, Models, Monitoring)
- Unneeded routers and endpoints in the API

Deployment Profiles solve this at the **infrastructure** level, orthogonally to user roles (which control **access rights**).

## Three modes

| Mode | Variable | What is loaded |
|-------|-----------|-----------------|
| **Full** (default) | `DEPLOYMENT_MODE=full` | All services: GPU, TTS, STT, GSM, cloud LLMs |
| **Cloud** | `DEPLOYMENT_MODE=cloud` | Only cloud LLMs, bots, widgets, FAQ, Wiki RAG |
| **Local** | `DEPLOYMENT_MODE=local` | Same as Full (an explicit opt-in for configuration clarity) |

## Setup

### Docker

Add to `.env`:

```bash
DEPLOYMENT_MODE=cloud    # For a cloud server without a GPU
```

`docker-compose.yml` does not pass this variable into the container by itself: add the line `- DEPLOYMENT_MODE=${DEPLOYMENT_MODE:-full}` to the `environment:` section of the `orchestrator` service.

Then rebuild:

```bash
docker compose build && docker compose up -d
```

### Local installation

Add to `.env` or export before starting:

```bash
export DEPLOYMENT_MODE=cloud
./start_cpu.sh
```

### Checking

```bash
# The health endpoint shows the current mode
curl -s http://localhost:8002/health | python3 -m json.tool

# Or directly
curl -s http://localhost:8002/admin/deployment-mode
# → {"mode": "cloud"}
```

## What is disabled in Cloud mode

### Backend (orchestrator.py + modules/*/startup.py)

**Routers that are NOT registered:**
- `services.router` — vLLM management (start/stop/restart)
- `monitor.router` — GPU metrics, logs
- `gsm.router` — GSM telephony (SIM7600E-H)
- `stt.router` — service endpoints for speech recognition (status, models, test). Voice input in the chat (`/admin/stt/engines`, `/admin/stt/transcribe`) is always registered, and in cloud mode it forwards the recording to the workstation through the tunnel
- `tts.router` — voice presets (XTTS/Piper)
- LLM and TTS fine-tuning, voices, models, internet access (`modules/network`)

**Services that are NOT initialized:**
- Piper TTS
- OpenVoice v2
- XTTS v2 (Anna and Marina)
- STT (Vosk/Whisper)
- GSM Service

**What works in Cloud mode:**
- Cloud LLMs (Gemini, OpenAI, Claude, DeepSeek, Kimi, OpenRouter)
- Chat (with cloud LLMs)
- Telegram bots
- WhatsApp bots
- Web widgets
- FAQ system
- Wiki RAG (knowledge base)
- amoCRM integration
- Audit and usage
- Sales funnel and payments
- Backups and settings

**Health endpoint** — in Cloud mode the `healthy` status does not require TTS (only the LLM).

### Frontend (admin panel)

**Tabs hidden in Cloud mode:**

| Tab | Reason |
|---------|---------|
| Dashboard | GPU sparklines make no sense without a GPU |
| Services | vLLM start/stop is unavailable |
| TTS | XTTS/Piper presets are not needed |
| Monitoring | GPU/CPU metrics are irrelevant |
| Models | HuggingFace models are not loaded |
| GSM | There is no hardware modem |

Navigating directly by URL to a hidden tab redirects to `/chat`. The «Fine-tune» tab (Finetune) stays in Cloud mode but shows only Cloud AI (the knowledge base) — LoRA training requires a GPU.

## Deployment Mode vs user roles

These are two **orthogonal** mechanisms:

| Aspect | Deployment Mode | Roles (admin/user/web/guest) |
|--------|----------------|----------------------------|
| **Controls** | What **exists** | Who **can do** what |
| **Level** | Infrastructure | Authorization |
| **Where it is configured** | `.env` file | User database |
| **Affects** | Routers, services, tabs | Access rights, visibility |

Examples:
- `DEPLOYMENT_MODE=cloud` + role `admin` — full access to cloud features, but no GPU tabs
- `DEPLOYMENT_MODE=full` + role `web` — GPU services are loaded, but the `web` user does not see them
- `DEPLOYMENT_MODE=cloud` + role `guest` — only the demo chat and FAQ

## API

### GET /admin/deployment-mode

Returns the current deployment mode.

**Response:**

```json
{
  "mode": "cloud"
}
```

Does not require authorization. The frontend uses it to decide which tabs are visible.

### GET /health

Includes `deployment_mode` in the response:

```json
{
  "status": "healthy",
  "deployment_mode": "cloud",
  "services": {
    "voice_clone_xtts_anna": false,
    "voice_clone_xtts_marina": false,
    "piper_tts": false,
    "stt": false,
    "llm": true,
    "llm_backend": "cloud (gemini: gemini-2.5-flash)"
  }
}
```

### GET /admin/auth/me

Includes `deployment_mode` in the user response:

```json
{
  "id": 1,
  "username": "admin",
  "role": "admin",
  "deployment_mode": "cloud"
}
```

## Typical deployment scenarios

### Cloud VPS (2 CPU, 4GB RAM)

```bash
DEPLOYMENT_MODE=cloud
LLM_BACKEND=cloud:1          # Gemini/OpenAI
```

Minimal resources, only cloud LLMs and bots.

### Local workstation with a GPU

```bash
DEPLOYMENT_MODE=full          # or just leave it unset
LLM_BACKEND=vllm
```

The full set: vLLM + XTTS + STT + GSM.

### Demo server

```bash
DEPLOYMENT_MODE=cloud
VITE_DEMO_MODE=true
```

A cloud LLM for demonstrations. Guests see only the chat and FAQ.
