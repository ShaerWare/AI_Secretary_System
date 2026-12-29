<!--
source: ffd52601d001
name: Installing Sekretar24
title: Install an AI secretary on your server: Docker or manual — Sekretar24
description: How to install the Sekretar24 AI secretary on your own server: Docker or manual setup, requirements for cloud and local models, launch. Free and open source.
-->
# Installing Sekretar24

A step-by-step guide to installing and running the system. Two modes are supported: **Docker** (recommended) and **local installation**.

## System requirements

### Minimum (CPU mode, cloud LLMs)

- OS: Ubuntu 22.04+ / Debian 12+ / any Linux with Docker
- CPU: 2 cores
- RAM: 4 GB
- Disk: 5 GB
- An API key for a cloud LLM (Gemini, OpenAI, Claude, DeepSeek, etc.)

### Recommended (GPU mode, local LLM + voice cloning)

- OS: Ubuntu 22.04+ with NVIDIA drivers
- GPU: NVIDIA RTX 3060 12GB or better (CUDA CC >= 7.0)
- CPU: 4 cores
- RAM: 16 GB
- Disk: 30 GB (models ~15GB + Docker images ~9GB)

### GPU memory allocation (RTX 3060 12GB)

| Service | Memory | Purpose |
|--------|--------|------------|
| vLLM | ~6 GB (50%) | Local language model (Qwen/Llama/DeepSeek) |
| XTTS v2 | ~5 GB | Voice cloning |
| System | ~1 GB | Headroom |

## Option 1: Docker (recommended)

### Prerequisites

```bash
# Docker and Docker Compose
curl -fsSL https://get.docker.com | sh
sudo usermod -aG docker $USER
# Log out and back in after this command

# For GPU: NVIDIA Container Toolkit
sudo apt install -y nvidia-container-toolkit
sudo systemctl restart docker
```

### Installation

```bash
# 1. Clone the repository
git clone https://github.com/ShaerWare/AI_Secretary_System.git
cd AI_Secretary_System

# 2. Create the configuration file
cp .env.docker.example .env

# 3. Edit .env — add API keys (if you use cloud LLMs)
nano .env

# 4. Start
docker compose up -d          # GPU mode
# or
docker compose -f docker-compose.yml -f docker-compose.cpu.yml up -d  # CPU mode
```

> **CPU mode (cloud model, no graphics card)**: before starting, put the `GEMINI_API_KEY` key into `.env`; without it compose stops with a hint. An NVIDIA graphics card is not needed in this mode (since December 2026 `docker-compose.cpu.yml` drops the GPU reservation via `deploy: !reset`). The QR-based WhatsApp bridge is a separate profile, `--profile whatsapp-bridge`, and it needs `WHATSAPP_BRIDGE_TOKEN`.

### Checking

```bash
# Container status
docker compose ps

# Logs
docker compose logs -f orchestrator

# Health check
curl http://localhost:8002/health
```

### Access

- Admin panel: `http://localhost:8002/admin/`
- Login: `admin`
- Password: `admin`

> In the admin panel, the `admin` / `admin` pair always opens the offline demo with test data, not your system. Before the first login, set a different password for the administrator: `python scripts/manage_users.py set-password admin <new_password>` (in Docker: `docker exec ai-secretary python scripts/manage_users.py set-password admin <new_password>`).

## Option 2: Local installation

### Prerequisites

```bash
# Python 3.11+
sudo apt install python3.11 python3.11-venv python3.11-dev

# Node.js 18+ (for the admin panel)
curl -fsSL https://deb.nodesource.com/setup_18.x | sudo -E bash -
sudo apt install -y nodejs

# System dependencies
sudo apt install -y git ffmpeg redis-server
```

### Installation

```bash
# 1. Clone the repository
git clone https://github.com/ShaerWare/AI_Secretary_System.git
cd AI_Secretary_System

# 2. Create a Python virtual environment
python3.11 -m venv venv
source venv/bin/activate

# 3. Install Python dependencies
pip install --upgrade pip
pip install -r requirements.txt

# For CPU mode (without the heavy TTS/STT):
pip install fastapi uvicorn python-multipart websockets slowapi \
    aiosqlite sqlalchemy[asyncio] redis pydantic python-dotenv \
    psutil aiohttp requests google-generativeai \
    python-telegram-bot aiogram piper-tts

# 4. Build the admin panel
cd admin
npm install
npm run build
cd ..

# 5. Create .env
cp .env.example .env
nano .env

# 6. Initialize the database
python scripts/migrate_users.py
```

### Starting

```bash
# CPU mode (Piper TTS + cloud LLMs)
./start_cpu.sh

# GPU mode (XTTS, no vLLM)
./start_gpu.sh

# GPU + vLLM
./start_gpu.sh --vllm       # Qwen2.5-7B + LoRA
./start_gpu.sh --llama      # Llama-3.1-8B
./start_gpu.sh --deepseek   # DeepSeek-7B
```

### Checking

```bash
curl http://localhost:8002/health
```

## Post-installation setup

### 1. Creating users

```bash
# Create a regular user
python scripts/manage_users.py create myuser mypassword --role user

# Create a web user (limited access)
python scripts/manage_users.py create webuser webpass --role web

# List users
python scripts/manage_users.py list
```

Roles:
- `admin`: full access to all features
- `user`: read + write own resources, full admin panel
- `web`: like user, but without server settings (vLLM, TTS, Models)
- `guest`: read-only (demo access)

### 2. Connecting a cloud LLM

1. Open the admin panel → LLM
2. Click «Add provider»
3. Choose the type (Gemini, OpenAI, Claude, DeepSeek, OpenRouter, Kimi)
4. Enter the API key
5. Click «Test» to check it
6. Switch the LLM backend to the cloud provider

### 3. Setting up a Telegram bot

1. Create a bot with [@BotFather](https://t.me/BotFather)
2. Copy the bot token
3. Admin panel → Telegram → «Create bot»
4. Paste the token, set the LLM backend and the prompt
5. Click «Start»

### 4. Setting up the web widget

1. Admin panel → Chat Widget → «Create widget»
2. Configure the look and the LLM backend
3. Copy the embed code:

```html
<script src="http://your-server:8002/widget.js?instance=<widget id>"></script>
```

### 5. Loading the knowledge base

1. Admin panel → Fine-tune → Cloud AI (or, for a web user: Fine-tune)
2. Click «Choose file», then «Upload»: `.md` and `.txt` files are supported
3. After uploading, click «Reindex»
4. Use «Search test» to check

Documents are stored in the `wiki-pages/` folder on the server.

## Key environment variables

| Variable | Default | Description |
|------------|----------------------|----------|
| `LLM_BACKEND` | `vllm` | `vllm` (local GPU) or `cloud:{id}` (cloud provider) |
| `ORCHESTRATOR_PORT` | `8002` | Application port |
| `SECRETARY_PERSONA` | `anna` | Secretary persona: `anna` or `marina` |
| `ADMIN_JWT_SECRET` | (auto) | Secret for JWT tokens (set it in production) |
| `GEMINI_API_KEY` | — | Gemini API key (fallback when vLLM is unavailable) |
| `HF_TOKEN` | — | Hugging Face token (for gated models such as Llama) |
| `REDIS_URL` | `redis://localhost:6379/0` | Redis (optional, caching) |
| `RATE_LIMIT_ENABLED` | `true` | Enable rate limiting |
| `DEPLOYMENT_MODE` | `full` | Deployment profile: `full`, `cloud`, `local` (see [[Deployment-Profiles]]) |
| `DEV_MODE` | — | `1` to proxy to the Vite dev server (:5173) |

## Updating

```bash
# Update the code
git pull origin main

# Rebuild the admin panel
cd admin && npm install && npm run build && cd ..

# Run new migrations (if any)
alembic upgrade head

# Restart
# Docker:
docker compose restart

# Locally:
# Stop the running process (Ctrl+C) and start it again
./start_cpu.sh
```

## Troubleshooting

### The server does not start

```bash
# Check the logs
tail -50 logs/orchestrator.log

# Check dependencies
./venv/bin/pip install slowapi  # A common cause: slowapi is not installed
```

### vLLM does not start (GPU)

```bash
# Check the GPU
nvidia-smi

# Check the vLLM logs
tail -50 logs/vllm.log

# The first run downloads the model (~5-7GB) — wait
```

### XTTS needs a GPU with CUDA CC >= 7.0

- RTX 3060 and newer: works
- For older GPUs use OpenVoice or CPU mode with Piper TTS

### The admin panel does not open

```bash
# Rebuild it
cd admin && npm install && npm run build && cd ..

# Check that the files are in place
ls admin/dist/index.html
```

### Redis is unavailable

Redis is optional. The system works without it: there will be a warning in the logs, but everything works.
