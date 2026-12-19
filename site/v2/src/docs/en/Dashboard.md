<!--
source: 7149f0825de5
name: Dashboard
description: The admin panel home page shows overall system state, service status cards, GPU and system metrics, and quick actions, updated in real time.
-->
# Dashboard

The home page of the admin panel shows the overall state of the system, service metrics, and quick access to the main features.

> **Visibility:** Hidden in `cloud` mode and for the `web` role. Redirects to `/chat`.

## Overview

The Dashboard consists of service status cards, GPU sparklines, and a quick actions section. Data is updated in real time via SSE with an automatic fallback to polling (every 5 s).

## Service cards

Each card shows the status of a component with a color indicator:

| Service | Description | Check |
|--------|----------|----------|
| **Orchestrator** | Main API server (port 8002) | HTTP `/health` |
| **vLLM** | Local LLM (Qwen/Llama/DeepSeek) | vLLM HTTP port or Docker API |
| **XTTS v2** | Voice cloning (GPU) | Initialization flag in ServiceContainer |
| **Piper TTS** | Pre-trained voices (CPU) | Initialization flag |
| **STT** | Speech recognition (Vosk/Whisper) | Initialization flag |
| **Redis** | Caching (optional) | PING command |
| **Database** | SQLite storage | File `data/secretary.db` |

### Indicator colors

| Color | Meaning |
|------|----------|
| Green | The service is running normally |
| Yellow | Starting up or warning |
| Red | Error or stopped |
| Gray | Not configured / not required in the current mode |

## GPU metrics

This section shows data from the first available GPU (nvidia-smi → PyTorch fallback):

| Metric | Description |
|---------|----------|
| **Utilization** | GPU load (%), sparkline for 5 min (60 points) |
| **VRAM** | Video memory usage (allocated / total) |
| **Temperature** | GPU temperature (°C) |

Sparklines are built by the `useRealtimeMetrics` composable: SSE `/admin/monitor/gpu/stream` (preferred) → polling `/admin/monitor/gpu` (fallback). The history keeps 60 points at a 5-second interval.

## System metrics

| Metric | Description |
|---------|----------|
| **CPU** | Processor load (%) |
| **RAM** | Memory usage |
| **Streaming TTS** | Active sessions and cache size |
| **LLM** | History length, number of FAQ entries |
| **Requests** | Total, successful, average response time |

## Quick actions

- **Open chat** — go to `/chat`
- **Monitoring** — go to `/monitoring` (detailed charts)
- **Health Check** — calls `/health` and shows the result

## API

| Endpoint | Description |
|----------|----------|
| `GET /admin/monitor/gpu` | GPU statistics |
| `GET /admin/monitor/gpu/stream` | SSE stream of GPU metrics |
| `GET /admin/monitor/health` | Per-component health check |
| `GET /admin/monitor/metrics` | System metrics and request statistics |
| `GET /health` | Overall health check (public) |

---

← [[Home]] | [[Chat]] →
