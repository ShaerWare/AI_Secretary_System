<!--
source: 36e078194173
name: System Services
description: Manage Sekretar24 background services: start, stop and restart vLLM, TTS and STT, monitor their status and view logs in real time.
-->
# Services

Manage the system's background services: start, stop, restart, monitor status and view logs.

> **Visibility:** Hidden in `cloud` mode and for the `web` role (no local services).

## Registered services

`ServiceManager` (`service_manager.py`) manages the following services:

| Service | Description | Port | GPU | Management |
|--------|----------|------|-----|------------|
| **vLLM** | Local LLM server | 11434 | Yes | Subprocess / Docker |
| **Orchestrator** | Main FastAPI server | 8002 | — | Internal (systemd) |
| **XTTS** (Anna, Marina) | Voice cloning | — | Yes (CC ≥ 7.0) | Internal |
| **OpenVoice** | Alternative TTS | — | Yes (CC ≥ 6.1) | Internal |
| **Piper** | Pre-trained TTS (CPU) | — | No | Internal |

**Internal** services start together with the orchestrator and cannot be managed separately.

### vLLM in Docker mode

If Docker is detected, vLLM is managed through the Docker API:
- Creating/starting the `ai-secretary-vllm` container with GPU
- Switching models: remove the container → create a new one
- Automatic connection to the `ai-secretary` network

## Status cards

Each service is shown as a card:

| Field | Description |
|------|----------|
| **State** | Running (green) / Not running (red) |
| **PID** | Process ID (or container_id for Docker) |
| **Memory** | RAM usage (MB) |
| **Port** | Service port (if any) |
| **Last Error** | The last error (for a stopped service) |

## Management

### Buttons

| Button | Action | API |
|--------|----------|-----|
| **Start** | Start the service | `POST /admin/services/{name}/start` |
| **Stop** | Stop (SIGTERM → SIGKILL after 10 s) | `POST /admin/services/{name}/stop` |
| **Restart** | Restart (stop → wait 2s → start) | `POST /admin/services/{name}/restart` |
| **Start All** | Start all external services | `POST /admin/services/start-all` |
| **Stop All** | Stop all external services | `POST /admin/services/stop-all` |

### XTTS voices

The **«Stop XTTS»** button in the Internal Services block unloads the Anna and Marina voices from video memory (about 4 GB), and Piper takes over speech. The choice is kept after a restart. **«Start XTTS»** brings both voices back, which takes up to a minute. While a local model with a "text only" profile runs on the graphics card, XTTS cannot be started: first stop the model on the **LLM** page or choose a profile with XTTS.

On a server without a graphics card the button is not shown.

### Switching the vLLM model

1. Enter the model's HuggingFace ID (e.g. `Qwen/Qwen2.5-7B-Instruct-AWQ`)
2. The system removes the current container and creates a new one
3. Loading the model takes 2-3 minutes

## Logs

### List of log files

`GET /admin/logs` returns all available logs: from service configurations plus the files in `logs/`.

### Viewing logs

| Feature | Description |
|---------|----------|
| **Read** | Last N lines (`GET /admin/logs/{logfile}?lines=100&offset=0`) |
| **Search** | Filter by substring (`&search=ERROR`) |
| **SSE streaming** | New lines in real time (`GET /admin/logs/stream/{logfile}`) |

### Available logs

| Log | Path |
|-----|------|
| **orchestrator** | `logs/orchestrator.log` |
| **vllm** | `logs/vllm.log` |
| **telegram_bot** | `logs/telegram_bot_{instance_id}.log` |
| **whatsapp_bot** | `logs/whatsapp_bot_{instance_id}.log` |

## vLLM configuration

| Parameter | Description | Default |
|----------|----------|--------------|
| `VLLM_API_URL` | API server URL | `http://localhost:11434` |
| `VLLM_CONTAINER_NAME` | Docker container name | `ai-secretary-vllm` |
| `VLLM_GPU_ID` | GPU ID for the container | `1` |
| `--gpu-memory-utilization` | VRAM limit (container flag, set in `service_manager.py`) | `0.5` (50%) |

## API

| Endpoint | Description |
|----------|----------|
| `GET /admin/services/status` | Status of all services |
| `POST /admin/services/{name}/start` | Start |
| `POST /admin/services/{name}/stop` | Stop |
| `POST /admin/services/{name}/restart` | Restart |
| `POST /admin/services/start-all` | Start all |
| `POST /admin/services/stop-all` | Stop all |
| `GET /admin/logs` | List of log files |
| `GET /admin/logs/{logfile}` | Read a log |
| `GET /admin/logs/stream/{logfile}` | SSE log streaming |

---

← [[Chat]] | [[LLM]] →
