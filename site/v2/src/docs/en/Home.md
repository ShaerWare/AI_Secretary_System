<!--
source: 2ffcedcd7b75
name: Overview
-->
# Sekretar24 Documentation

Welcome to the documentation for **Sekretar24** — a virtual secretary with voice cloning and support for local and cloud LLMs.

## Demo

| Resource | Link |
|--------|--------|
| **Demo** (full mode) | [demo.ai-sekretar24.ru/full/](https://demo.ai-sekretar24.ru/full/) |
| **Demo** (cloud mode) | [demo.ai-sekretar24.ru/cloud/](https://demo.ai-sekretar24.ru/cloud/) |
| **Project website** | [ai-sekretar24.ru](https://ai-sekretar24.ru/) |
| **Support chatbot** | [@shaerware_digital_bot](https://t.me/shaerware_digital_bot) |

## Features

- ⭐ **Quotes from conversations** — the assistant drafts a commercial quote from the catalog, and a manager approves it with a button in Telegram or a command in WhatsApp ([[KP]])
- 🗂 **Work projects in Telegram** — an internal bot for the team: shared and private projects, chats, continuing from any message, files and photos ([[Workroom]])
- **Voice cloning** — XTTS v2, OpenVoice, Piper TTS
- **Local LLM** — vLLM + Qwen/Llama/DeepSeek with LoRA
- **Cloud LLMs** — Claude (Anthropic) by default + Gemini, OpenAI, DeepSeek, Kimi, OpenRouter (a free chain with automatic fallback from stronger to weaker models) + Claude Code CLI bridge
- **Telegram bots** — multi-instance, with a sales funnel and payments
- **WhatsApp bots** — multi-instance, with a sales funnel; connected via the Meta Cloud API **or** a self-hosted provider (a regular phone linked by QR code, no intermediaries)
- **Web widgets** — chat for websites (multi-instance)
- **Mobile app** — native Android client (Capacitor), role-based AI chat
- **amoCRM** — OAuth2 integration, contacts, deals, pipelines
- **WooCommerce** — syncing products and orders into the knowledge base for RAG
- **GSM telephony** — SIM7600E-H, voice calls, SMS
- **Fine-tuning** — LoRA for LLMs + TTS fine-tuning (Qwen3-TTS)
- **Vector Search** — semantic search microservice (sentence-transformers + ChromaDB)
- **Wiki RAG** — knowledge base with BM25 search and stemming for LLM context
- **Chat branching** — OpenWebUI-style: non-destructive editing, regeneration, branch tree
- **Pinning and sharing chats** — organizing sessions, collaboration between users
- **Kanban and Gantt** — task management with a kanban board, checklists, dependencies and a roadmap
- **Knowledge collections** — grouping RAG documents into collections with per-instance settings
- **Claude Code Web UI** — the Claude Code CLI terminal right in the admin panel (WebSocket)
- **Rate Limiting** — per-instance limits for bots and widgets
- 🔐 **Self-registration** — login + password, recovery with 12 words, anti-bot protection without captcha, local Qwen4 and an animated walkthrough in the chat ([[Registration]])
- **Admin panel** — Vue 3 PWA, i18n (ru/en/kk), 4 roles (admin/user/web/guest)
- **Marketing landing page** — `ai-sekretar24.ru`, a static site in 3 languages (RU/EN/KZ, with the brand localized as "Хатшы24" for KZ), AEO optimization (llms.txt, AI crawlers allowed). See [[Landing-Site]]

## Documentation Navigation

### Admin Panel

| Page | Description |
|----------|----------|
| [[Dashboard]] | Main dashboard with service statuses |
| [[Chat]] | Assistants — voice mode, session management |
| [[Services]] | Managing the vLLM service |
| [[LLM]] | LLM settings, personas, cloud providers |
| [[TTS]] | Speech synthesis settings, voice presets |
| [[FAQ]] | Managing quick answers |
| [[Finetune]] | Model fine-tuning (LoRA for LLMs, TTS fine-tuning) |
| [[Monitoring]] | GPU/CPU monitoring, logs |
| [[Models]] | Managing HuggingFace models |
| [[Widget]] | Configuring web widgets (multi-instance) |
| [[Telegram]] | Managing Telegram bots (multi-instance) |
| [[Workroom]] | Staff workspace in Telegram: projects, chats, branches |
| [[WhatsApp]] | Managing WhatsApp bots (Cloud API or a phone via QR, multi-instance) |
| [[Mobile-App]] | Android mobile app (AI chat, role-based UX) |
| [[GSM]] | GSM telephony (calls, SMS) |
| [[Kanban]] | Kanban task board with a Gantt chart and checklists |
| [[Sales]] | Telegram bot sales funnel (quiz, segments, follow-up) |
| [[KP]] | ⭐ Quotes from conversations: catalog-based draft, approval in Telegram/WhatsApp, timers |
| [[CRM]] | amoCRM integration (contacts, deals, pipelines) |
| [[WooCommerce]] | WooCommerce integration (products, orders, RAG sync) |
| [[Usage]] | Usage statistics, limits, analytics |
| [[Audit]] | Audit of user actions |
| [[Settings]] | Profile, settings, backups, language, theme |
| [[Users]] | Managing users, roles, invitations |

### Architecture and Reference

| Page | Description |
|----------|----------|
| [[Architecture]] | System architecture, modules, diagrams |
| [[Landing-Site]] | Marketing landing page ai-sekretar24.ru: 3 locales, AEO, nginx config |

### Integrations and Reference

| Page | Description |
|----------|----------|
| [[Cloud-LLM-Providers]] | Configuring cloud LLM providers |
| [[VLESS-Proxy]] | Configuring a VLESS proxy for Gemini |
| [[Payments]] | Payments: Telegram Stars, YooKassa, YooMoney |
| [[Personas]] | Secretary personas (Anna, Marina), prompts |
| [[Prompts]] | Map of system prompts: priorities, storage, editing |
| [[Wiki-RAG]] | Knowledge base: documents, BM25 search |
| [[Chat-Sharing]] | Shared access to chat sessions between users |
| [[Claude-Code]] | Claude Code CLI terminal in the admin panel (WebSocket) |
| [[Vector-Search]] | Semantic search microservice (embeddings + ChromaDB) |
| [[Backup]] | Configuration export/import |
| [[Deployment-Profiles]] | Deployment profiles (full/cloud/local) |
| [[API-Reference]] | API reference (REST, OpenAI-compatible) |
| [[Installation]] | Installation guide (Docker and local) |
| [[Cloud-AI-Training]] | Wiki RAG — training cloud LLMs on documentation |
| [[Troubleshooting]] | Solving common problems |

---

## Quick Start

### Docker (recommended)

```bash
# GPU mode
cp .env.docker.example .env && docker compose up -d

# CPU mode
docker compose -f docker-compose.yml -f docker-compose.cpu.yml up -d
```

### Admin Panel Access

- URL: `http://localhost:8002/admin/`
- Login: `admin` / Password: `admin`
- Demo (read-only): `demo` / `demo`

### User Roles

| Role | Access |
|------|--------|
| **admin** | Full access to all features |
| **user** | Read + write access to own resources |
| **web** | Like user, but hidden: Dashboard, Services, vLLM, XTTS, Models, Finetune |
| **guest** | Read-only (demo access) |

---

**Documentation version:** 2.2
**Last updated:** May 2026
