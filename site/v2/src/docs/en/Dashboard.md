<!--
source: ef01aa4b31dc
name: Dashboard
description: The admin panel home page shows overall system state, service status cards, GPU and system metrics, and quick actions, updated in real time.
-->
# Dashboard

The home page of the admin panel shows the overall state of the system, service metrics, and quick access to the main features.

> **Visibility:** Opens at `/dashboard` (after login the chat opens by default). Hidden in `cloud` mode and for everyone except administrators (without the `users: manage` permission only the chat opens). Redirects to `/chat`.

## Overview

The Dashboard consists of an overall status indicator, GPU and request cards with sparklines, a services grid, a quick actions section, and the «Components Health» block. Data is updated in real time via SSE with an automatic fallback to polling (every 5 s).

## Service cards

The **«Services»** section shows the services from `GET /admin/services/status` (vLLM Server, XTTS, Piper TTS, OpenVoice TTS, Orchestrator): status with a color indicator and, for running ones, the PID and memory used. Clicking a card opens the «Services» page. Above the grid is an overall indicator («All Systems Operational» / «Some Services Stopped» / «System Error») with counters of running, stopped and failed services.

The **«Components Health»** block (`GET /admin/monitor/health`) shows the status of the Orchestrator, LLM, XTTS, Piper and the vLLM process.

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
| **GPU Load** | GPU load (%), sparkline for 5 min (60 points), temperature (°C) |
| **GPU Memory** | Video memory usage (allocated / total), sparkline |

Sparklines are built by the `useRealtimeMetrics` composable: SSE `/admin/monitor/gpu/stream` (preferred) → polling `/admin/monitor/gpu` (fallback). The history keeps 60 points at a 5-second interval.

## System metrics

| Metric | Description |
|---------|----------|
| **Avg Response** | Average response time (ms) |
| **Total Requests** | Total number of requests |

Clicking the GPU and request cards opens the «Monitoring» page. CPU, RAM and the other system metrics are on the [[Monitoring]] page.

## Quick actions

- **LLM Settings** — go to `/llm`
- **Voice Settings** — go to `/tts`
- **FAQ Editor** — the knowledge base
- **Fine-tuning** — go to `/finetune`

## API

| Endpoint | Description |
|----------|----------|
| `GET /admin/monitor/gpu` | GPU statistics |
| `GET /admin/monitor/gpu/stream` | SSE stream of GPU metrics |
| `GET /admin/monitor/health` | Per-component health check |
| `GET /admin/monitor/metrics` | System metrics and request statistics |
| `GET /admin/services/status` | Service status |
| `GET /health` | Overall health check (public) |

---

← [[Home]] | [[Chat]] →
