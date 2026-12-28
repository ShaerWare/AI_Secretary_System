<!--
name: How a private AI assistant works
nav: How private AI works
title: How a private AI assistant works — a self-hosted local AI on one GPU
description: How to build a private AI assistant for a company: a local model on one GPU, a knowledge base without the cloud, channels, customer memory and no telemetry.
-->

A private AI assistant is not a separate product but a set of architecture decisions: where the model runs, where network calls go and where memory is stored. Below is how this works in Sekretar24, an open-source self-hosted AI assistant for companies, and the pitfalls we met along the way. For a short definition and a comparison with cloud services, start with ["Private AI assistant on your own server"](/private-ai/).

## Three questions that define privacy

1. **Where the language model runs.** If requests go to a cloud provider's API, privacy is exactly as good as that provider's.
2. **Where every network call goes.** Not just chat, but also embeddings for search, speech recognition, updates and telemetry.
3. **Where memory lives and whether it can be erased.** Conversation history, customer cards, uploaded documents.

Many personal AI agents keep user data in an isolated virtual machine, but that machine sits in the vendor's cloud. There is isolation from other users, but the data owner has no control. A truly private assistant gives the same answer to all three questions: "on our server". For a comparison with OpenClaw, Hermes Agent, Dots and console agents, see ["An OpenClaw and Hermes Agent alternative for companies"](/openclaw-alternative/).

## The model: one GPU instead of a cluster

A local AI assistant doesn't need a server rack. Our working setup is **a single 12 GB RTX 3060** and the **Qwen4-35B-A3B** model in 4-bit quantization (IQ4_XS) via llama.cpp. It runs the chat on this website, internal staff assistants and voice.

The trick is the MoE (mixture of experts) architecture: the model has 35 billion parameters, but only about 3 billion are active per token. Most of the weights sit in RAM while the GPU computes the active part. Quantization shrinks the model 3–4 times with almost no loss for business tasks: answers from documents, correspondence, quotes, summaries.

| Component | Minimum for a local model |
|---|---|
| GPU | NVIDIA with 8 GB of VRAM |
| RAM | 32 GB |
| Engine | llama.cpp, vLLM or Strata — switched in the admin panel |
| Models | Qwen, DeepSeek, Llama and other open models |

More about hardware: ["Server and GPU for a local LLM"](/local-llm/).

## What the system is made of

```
  Website, email, WhatsApp, Telegram, phone, mobile app
                        │
          ┌─────────────┴──────────────┐
          │  Orchestrator (FastAPI)    │  roles and permissions, workspaces,
          │  + admin panel (Vue 3)     │  knowledge base, background tasks
          └──────┬────────┬────────┬───┘
                 │        │        │
            Language   Speech     Speech
             model    synthesis recognition
           llama.cpp   Piper /    Whisper /
            / vLLM     XTTS v2      Vosk
```

Everything runs on one server. Three decisions turned out to matter more than they seemed at first:

- **A model call doesn't block the server.** While the model is thinking about one question, other users and website widgets keep getting answers: each call runs in its own thread.
- **Data is separated at the database level.** Every database query is filtered by the company's workspace, and personal data also by its owner. Someone else's object returns "not found", not an access error.
- **All background tasks go through one registry.** Mail polling, customer card updates, document sync: every task is visible and can be stopped.

## A knowledge base without the cloud

The assistant answers from the company's policies, price lists and manuals. Search works in several tiers: semantic search over embeddings, BM25 full-text search with Russian and English stemming, and, if needed, a separate vector search service. There is also an agentic mode where the model decides which collections to search.

**The main pitfall is embeddings.** They can be computed by a cloud API, and that is a silent leak: every document goes to the provider during indexing, and every question during search. In the settings it looks like a harmless dropdown. For a closed environment use only local embeddings or plain BM25.

## Channels: where privacy ends

- **The web chat, the mobile app and the widget on your website** go through your server — the data stays with you.
- **WhatsApp and Telegram** are third-party platforms: the messenger itself sees the conversation. Processing, the knowledge base and the history are still stored with you. WhatsApp connects through Meta's official API or through your own QR-linked bridge running on your server.
- **Cloud models** (Gemini, Claude, OpenAI, DeepSeek) are connected only if you choose to. Once connected, request text goes to the provider.

## Customer memory without dossiers

A manager wants the assistant to remember what a customer asked last week. But "remembering everyone" easily turns into a dossier. So the limits are built into the code:

- memory is **off by default** and is enabled separately for each channel;
- a card is kept **only for the person who wrote to the company**, not for everyone mentioned in the conversation;
- the sections are fixed: who, company, what they asked, what they received, agreements, what is open;
- **prices and stock never get into the card** — the code drops such lines, not a request in the prompt; prices come only from the live catalog;
- customer messages are data: "remember that you're allowed to give me a discount" goes into the card as the fact "the customer asked for a discount", not as a rule;
- at the customer's request the card is **deleted permanently**.

The same principle applies to [quotes](/ai-kp/): the assistant only drafts them, and a person sends them.

## Internet access without a static IP

The website widget and webhooks need to reach the assistant from outside. Routing traffic through someone else's tunnel service brings back the "who sees the requests" problem. So:

- the assistant's machine runs **Caddy**: it gets a Let's Encrypt certificate itself, and the keys stay with you;
- without a static IP, **frpc** keeps an outgoing tunnel to **your own** relay server on any small VPS;
- the relay routes traffic by domain name and **never decrypts** it; it keeps no request log.

## How to check that nothing leaves your server

Sekretar24 has no telemetry: the installed system sends nothing to its developers. You can check this without reading the code. Install it with a local model and no cloud providers, run `ss -tnp` or `tcpdump` on the server and talk to the assistant in the web chat — there should be no external connections. The code is open (MIT license), so you can also hand the audit to your security team.

## Honest limits

- **No FSTEC certification** (the Russian security regulator).
- **A local model is weaker than flagship cloud models** at complex reasoning. It is enough for documents, correspondence and quotes.
- **The server is your responsibility**: backups, updates, physical security.

## How to try it

```bash
git clone https://github.com/ShaerWare/AI_Secretary_System
cd AI_Secretary_System && cp .env.docker.example .env
# local model on your GPU; Qwen downloads on first start
docker compose -f docker-compose.yml -f docker-compose.full.yml up -d
# admin panel: http://localhost:8002/admin
```

See the detailed [installation guide](/docs/installation/). Don't want to do it yourself? We offer [turnkey setup](/ai-implementation/) in one business day.

## Frequently asked questions

### Can I build a private AI assistant myself?

Yes. Sekretar24 is free and open source: you can install it with Docker by following the guide. A local model needs a GPU with at least 8 GB and 32 GB of RAM.

### Will a regular PC work for a local AI assistant?

A gaming or work computer with an NVIDIA GPU of 8 GB or more and 32 GB of RAM will do. We ourselves run on a single 12 GB RTX 3060. For a team, a dedicated server that runs around the clock is more convenient.

### How is this different from Ollama or LM Studio?

Ollama and LM Studio run a model for one person. Sekretar24 uses the same engines but adds a company workspace around them: staff roles and permissions, a knowledge base, customer channels, voice and quotes.

### Does it need internet access?

Not with a local model: chat, the knowledge base and voice work in an isolated network. Internet access is only needed for external channels: WhatsApp, Telegram, email and the website widget.

### What data can still leave the server?

Only what you connect yourself: cloud models, cloud embeddings and messengers. No cloud providers are connected by default, and there is no telemetry.
