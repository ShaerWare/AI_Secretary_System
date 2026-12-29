<!--
source: a96f249d3a59
name: Overview
-->
# Sekretar24 Documentation

Welcome to the documentation for **Sekretar24** — a virtual secretary with voice cloning and support for local and cloud LLMs.

## Demo

| Resource | Link |
|--------|--------|
| **Admin panel demo** (offline, sample data) | [ai-sekretar24.ru/admin/#/demo](https://ai-sekretar24.ru/admin/#/demo) |
| **Project website** | [ai-sekretar24.ru](https://ai-sekretar24.ru/) |
| **Support chatbot** | [@shaerware_digital_bot](https://t.me/shaerware_digital_bot) |

## Features

- ⭐ **Quotes from conversations** — the assistant drafts a commercial quote from the catalog, and a manager approves it with a button in Telegram or a command in WhatsApp ([[KP]])
- 🗂 **Work projects in Telegram** — an internal bot for the team: shared and private projects, chats, continuing from any message, files and photos ([[Workroom]])
- **Voice cloning** — XTTS v2, OpenVoice, Piper TTS
- **Local LLM** — vLLM + Qwen/Llama/DeepSeek with LoRA, llama.cpp
- **Cloud LLMs** — OpenRouter (a free chain with automatic fallback from stronger to weaker models) at no cost; Claude (Anthropic), Gemini, OpenAI, DeepSeek, Kimi — with your own keys + Claude Code CLI bridge
- **Automatic switch to the cloud** — if the local model is off or unreachable, a cloud AI answers the same message; universal bots, widgets and mailboxes work on the server even when the workstation is off ([[LLM]])
- **Telegram bots** — multi-instance, with a sales funnel and payments
- **WhatsApp bots** — multi-instance; connected via the Meta Cloud API **or** a self-hosted provider (a regular phone linked by QR code, no intermediaries); the assistant remembers the client between conversations ([[CRM]])
- **Email** — the assistant answers the letters of a business mailbox (IMAP/SMTP): sees photos and attachments, replies in the same thread and attaches files itself — a price list, a catalog ([[Email]])
- **Web widgets** — chat for websites (multi-instance)
- **Mobile app** — native Android client (Capacitor), role-based AI chat
- **amoCRM** — OAuth2 integration, contacts, deals, pipelines
- **Product search** — prices, stock and lead times only from the catalog and supplier price lists, no made-up items ([[Product-Search]])
- **WooCommerce** — syncing products and orders into the knowledge base for RAG
- **GSM telephony** — SIM7600E-H, voice calls, SMS; every conversation recorded, transcript and summary right after the call, a quote draft from the conversation
- **Internet access** — the secretary on your own computer: HTTPS via Caddy, direct mode or your own relay ([[Internet-Access]])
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
- **Marketing landing page** — `ai-sekretar24.ru`, a static site in 3 languages (RU/EN/KZ, with the brand localized as "Хатшы24" for KZ), AEO optimization (llms.txt, AI crawlers allowed), `/docs/` documentation in three languages. See [[Landing-Site]]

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
| [[Email]] | Email: replies to letters with attachments, a file library for replies |
| [[Mobile-App]] | Android mobile app (AI chat, role-based UX) |
| [[GSM]] | GSM telephony (calls, SMS) |
| [[Kanban]] | Kanban task board with a Gantt chart and checklists |
| [[Tasks]] | Tasks: board and roadmap |
| [[Sales]] | Telegram bot sales funnel (quiz, segments, follow-up) |
| [[KP]] | ⭐ Quotes from conversations: catalog-based draft, approval in Telegram/WhatsApp, timers |
| [[CRM]] | amoCRM integration (contacts, deals, pipelines) |
| [[Product-Search]] | Unified product search: catalog, stock, supplier price lists |
| [[WooCommerce]] | WooCommerce integration (products, orders, RAG sync) |
| [[Usage]] | Usage statistics, limits, analytics |
| [[Audit]] | Audit of user actions |
| [[Settings]] | Profile, settings, backups, language, theme |
| [[Users]] | Managing users, roles, invitations |

### Architecture and Reference

| Page | Description |
|----------|----------|
| [[Architecture]] | System architecture, modules, diagrams |
| [[Database]] | Database: SQLite files, migrations |
| [[Response-Pipeline]] | Response pipeline: from the knowledge base to the assistant's reply |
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
| [[Agentic-RAG]] | Smart search: the model searches the knowledge base itself |
| [[Chat-Sharing]] | Shared access to chat sessions between users |
| [[Claude-Code]] | Claude Code CLI terminal in the admin panel (WebSocket) |
| [[Vector-Search]] | Semantic search microservice (embeddings + ChromaDB) |
| [[Backup]] | Configuration export/import |
| [[Deployment-Profiles]] | Deployment profiles (full/cloud/local) |
| [[Internet-Access]] | Internet access to the secretary on your own computer |
| [[RBAC]] | Roles and access rights |
| [[Data-Privacy]] | Data privacy with cloud LLMs |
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
- Login: `admin` / Password: `admin` — in the admin panel this pair always opens the offline demo. For real work, give the administrator a different password: `python scripts/manage_users.py set-password admin <password>`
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
**Last updated:** December 2026
