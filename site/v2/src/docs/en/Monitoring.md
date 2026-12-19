<!--
source: 30d1cf6ae773
name: Server monitoring
description: Full system monitoring in the admin panel: GPU, CPU, RAM, disks, Docker containers, network, processes and logs, updated every 5 seconds.
-->
# Monitoring

Full system monitoring: GPU, CPU, RAM, disks, Docker containers, network, processes, and logs.

> **Visibility:** Hidden in `cloud` mode and for everyone except administrators (without the `users: manage` permission only the chat opens).

## Overview

The monitoring page uses `SystemMonitor` (`system_monitor.py`) to collect data via nvidia-smi, psutil, and the Docker CLI. Data is updated by polling every 5 seconds, the GPU memory history via SSE.

## GPU metrics

### Real-time charts

| Metric | Description | Source |
|---------|----------|----------|
| **Utilization** | GPU load (%) | nvidia-smi |
| **VRAM Usage** | Video memory usage (MB) | nvidia-smi |
| **Temperature** | Temperature (°C) | nvidia-smi |
| **Power Draw** | Power consumption (W) | nvidia-smi |
| **Fan Speed** | Fan speed (%) | nvidia-smi |

Values are updated every 5 seconds. The history chart is «GPU #0 Memory History» (GPU memory, SSE data at a 5-second interval).

### Detailed GPU information

| Field | Description |
|------|----------|
| **Name** | NVIDIA RTX 3060, etc. |
| **Driver** | NVIDIA driver version |
| **Compute Capability** | CC version (e.g. 8.6) |
| **PCIe** | Bus generation and width |
| **Memory** | Total / Used / Free (MB) |

Fallback: if nvidia-smi is unavailable, data is taken from PyTorch (`torch.cuda`).

## CPU metrics

| Metric | Description |
|---------|----------|
| **Model** | Processor model |
| **Cores** | Physical / logical cores |
| **Frequency** | Current / maximum frequency (MHz) |
| **Usage** | Overall load (%) |
| **Per-core** | Load of each core |
| **Temperature** | CPU temperature (coretemp/k10temp) |
| **Load Average** | 1m / 5m / 15m |

## Memory

| Metric | Description |
|---------|----------|
| **RAM** | Total / Used / Free / Available (GB) + percentage |
| **Swap** | Total / Used (GB) + percentage |

## Disks

For each partition (excluding squashfs/tmpfs/snap):

| Field | Description |
|------|----------|
| **Device** | `/dev/sda1`, etc. |
| **Mount** | Mount point |
| **Type** | File system (ext4, xfs) |
| **Usage** | Total / Used / Free (GB) + percentage |

## Bot Process Watcher

The system automatically tracks the state of bot processes (Telegram, WhatsApp) via the periodic task `bot-process-watcher` (30 s interval, registered in `TaskRegistry`).

| Parameter | Value |
|----------|----------|
| **Check interval** | 30 seconds |
| **Initial delay** | 15 seconds |
| **Max auto-restart** | 3 attempts |
| **Backoff** | 10 s → 20 s → 30 s |
| **Counter reset** | After uptime > 60 s |

When a terminated process is detected, `BotProcessDied` is published via the EventBus:
- **Audit** — a `process_died` record with exit_code and uptime (see [[Audit#process_died]])
- **Auto-restart** — restart on crash (exit_code ≠ 0) with backoff
- **Graceful stop** (exit_code = 0) — logging only, no restart

## Docker containers

If Docker is available, a table of all containers:

| Field | Description |
|------|----------|
| **Name** | Container name |
| **Image** | Docker image |
| **Status** | Running / Exited / Created |
| **CPU** | CPU usage (%) |
| **Memory** | RAM usage (MB / limit) |
| **Ports** | Published ports |
| **Uptime** | Running time |

## Network

For each physical interface (excluding lo/docker/veth):

| Field | Description |
|------|----------|
| **Interface** | Name (eth0, ens3) |
| **IP** | IPv4 address |
| **MAC** | MAC address |
| **Traffic** | Sent / Received (MB) |
| **Packets** | Sent / Received |
| **Status** | Up / Down |

## Processes

Top 10 processes by CPU + RAM:

| Field | Description |
|------|----------|
| **PID** | Process ID |
| **Name** | Name |
| **CPU** | CPU usage (%) |
| **Memory** | RAM usage (%) and MB |
| **Status** | Running / Sleeping / Zombie |
| **Command** | Command line (first 100 characters) |

## System information

| Field | Description |
|------|----------|
| **Hostname** | Host name |
| **OS** | OS and kernel version |
| **Uptime** | System uptime |
| **Boot Time** | Time of last boot |

## SSE vs Polling

| Mode | Behavior |
|-------|-----------|
| **SSE** | GPU memory history via `/admin/monitor/gpu/stream` |
| **Polling** | A request to `/admin/monitor/system` and `/admin/monitor/metrics` every 5 seconds, to `/admin/monitor/health` every 10 seconds |

On the [[Dashboard]] the GPU sparklines switch automatically: SSE → on error → polling `/admin/monitor/gpu`.

## API

| Endpoint | Description |
|----------|----------|
| `GET /admin/monitor/gpu` | GPU statistics |
| `GET /admin/monitor/gpu/stream` | SSE GPU stream |
| `GET /admin/monitor/health` | Per-component health check |
| `GET /admin/monitor/metrics` | Request metrics |
| `GET /admin/monitor/errors` | Recent errors |
| `POST /admin/monitor/metrics/reset` | Reset counters |
| `GET /admin/monitor/system` | Full status (GPU + CPU + RAM + Disk + Docker + Network + Processes) |
| `GET /admin/monitor/rate-limits` | Current rate limiting settings |
| `GET /admin/monitor/security` | Security configuration (rate limits, CORS, security headers) |

---

← [[Finetune]] | [[Models]] →
