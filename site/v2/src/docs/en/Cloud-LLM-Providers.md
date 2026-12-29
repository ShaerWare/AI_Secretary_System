<!--
source: b1c233af0220
name: Cloud language models
title: Cloud LLMs: OpenRouter, Claude, Gemini, GPT, DeepSeek — Sekretar24
description: Cloud models for the AI secretary: OpenRouter with free models, Claude, Gemini, OpenAI, DeepSeek, Kimi. Connection, models and automatic fallback.
-->
# Cloud LLM providers

Setting up and using cloud LLM providers.

> **Workspace filtering:** Providers are filtered by the `workspace_id` from the JWT. CRUD endpoints use `workspace_context()` to isolate data between workspaces. System methods (default provider, first enabled) remain unfiltered.

## Supported providers

| Provider | Type | Free models |
|-----------|-----|-------------------|
| **OpenRouter** | Aggregator | ✅ Yes |
| **Google Gemini** | Direct | ❌ |
| **OpenAI** | Direct | ❌ |
| **Anthropic** | Direct | ❌ |
| **DeepSeek** | Direct | ❌ |
| **Kimi (Moonshot)** | Direct | ❌ |
| **llama.cpp (Local)** | Local, your own graphics card | ✅ Free |
| **Strata (Local)** | Local, your own graphics card | ✅ Free |

## OpenRouter

### Description

OpenRouter is an aggregator that gives access to many models through a single API. The project uses it as a **free cloud backend**: a chain of free models from the strongest to the weakest; if the first one is unavailable (rate limit or 5xx), it automatically moves on to the next. The assistant keeps working without interruption.

### Default free chain (May 2026)

Ordered from the strongest to the weakest, exactly as the seeder `scripts/seed_openrouter_provider.py` writes it:

| # | Model | ID |
|---|--------|-----|
| 1 | DeepSeek R1 (reasoning) | `deepseek/deepseek-r1:free` |
| 2 | DeepSeek V3.1 (671B MoE) | `deepseek/deepseek-chat-v3.1:free` |
| 3 | Llama 3.3 70B Instruct | `meta-llama/llama-3.3-70b-instruct:free` |
| 4 | Qwen 2.5 72B Instruct (multilingual) | `qwen/qwen-2.5-72b-instruct:free` |
| 5 | NVIDIA Nemotron 70B | `nvidia/llama-3.1-nemotron-70b-instruct:free` |
| 6 | Gemini 2.0 Flash Experimental | `google/gemini-2.0-flash-exp:free` |
| 7 | Llama 3.2 11B Vision Instruct | `meta-llama/llama-3.2-11b-vision-instruct:free` |
| 8 | Mistral Nemo (12B) | `mistralai/mistral-nemo:free` |
| 9 | Llama 3.1 8B Instruct | `meta-llama/llama-3.1-8b-instruct:free` |

> Free models on OpenRouter come and go, so review this list once a quarter.

### Automatic fallback

Triggers for switching to the next model (in `cloud_llm_service.py:_RETRIABLE_STATUSES`):

| HTTP | What it means |
|------|------------|
| 402 | Payment Required: the model became paid for the current account tier |
| 404 | Not Found: the model was removed from OpenRouter |
| 429 | Rate limit (free models are limited to ~20 req/min per account) |
| 500, 502, 503 | Server error at the model provider |

`fallback_models` is stored in the provider's `config` (JSON); `OpenAICompatibleProvider.__init__` reads it and builds `_model_chain = [primary] + fallback_models`. When a retriable code fires, we move on to the next model, and so on.

### Setup (seeder)

An idempotent one-off script writes the chain into the database and creates the `openrouter-default` provider:

```bash
venv/bin/python scripts/seed_openrouter_provider.py
```

What it does:
- Creates `CloudLLMProvider(id="openrouter-default", provider_type="openrouter", enabled=False)` with a chain of 9 models in `config.fallback_models`
- If the provider already exists, it only updates `fallback_models` + `model_name` and **keeps the API key and the `enabled` / `is_default` flags**

After the seeder, what remains is:
1. Sign up at [openrouter.ai](https://openrouter.ai) and get an API key
2. In the admin panel, LLM section, paste the key into the `openrouter-default` provider and enable it
3. Optionally, make it the default or choose it in Telegram bots / widgets via `llm_backend = cloud:openrouter-default`

### Manual setup (without the seeder)

1. Sign up at [openrouter.ai](https://openrouter.ai)
2. Get an API key
3. Create a provider in the admin panel:
   - Type: OpenRouter
   - API Key: your key
   - Model: the first one in the chain
   - The form has no field for the chain: `"fallback_models": [...]` in the desired order is passed in `config` via the API (`PUT /admin/llm/providers/{id}`)

## Google Gemini

### Models

| Model | Context | Speed |
|--------|----------|----------|
| gemini-2.0-flash | 1M tokens | Fast |
| gemini-2.5-pro | 1M tokens | Medium |

### VLESS proxy

For regions where access to the Google API is restricted:

1. In the provider settings, find the "VLESS Proxy" section
2. Paste the VLESS URL
3. Test the connection
4. Save

More details: [[VLESS-Proxy]]

### Setup

1. Get an API key in [Google AI Studio](https://aistudio.google.com)
2. Create a provider:
   - Type: Gemini
   - API Key: your key
   - Model: gemini-2.0-flash

## OpenAI

### Models

| Model | Description |
|--------|----------|
| gpt-4o | Flagship model |
| gpt-4o-mini | Fast and cheap |

### Setup

1. Get an API key at [platform.openai.com](https://platform.openai.com)
2. Create a provider:
   - Type: OpenAI
   - API Key: your key
   - Model: gpt-4o-mini

## Anthropic (Claude)

### Models

| Model | Description |
|--------|----------|
| claude-opus-4-7 | Flagship (1M context), the best reasoning quality |
| claude-sonnet-4-6 | Balance of speed and quality |
| claude-haiku-4-5 | Fast and cheap |

> Claude is connected with your own Anthropic API key or through [Claude Bridge](#alternative-claude-bridge-no-api-key) with a Claude subscription. For free, the secretary runs on a local model or on the OpenRouter chain.

### Alternative: Claude Bridge (no API key)

The `claude_bridge` provider type uses a locally installed Claude Code CLI (via subprocess) instead of the Anthropic API. It needs no API key and runs on the user's Claude CLI account. More details: [[Claude-Code]].

**Server in Russia.** Anthropic does not serve Russian IP addresses: from Yandex Cloud and other Russian clouds the Claude CLI gets a 403 error ("unsupported region"). Put the address of your own HTTP proxy with an exit abroad into `.env`:

```bash
BRIDGE_HTTPS_PROXY=http://127.0.0.1:10809
```

Only the bridge and the Claude CLI use the proxy. The rest of the secretary's traffic goes direct, and so do requests to `localhost`.

### Setup

1. Get an API key at [console.anthropic.com](https://console.anthropic.com)
2. Create a provider:
   - Type: Anthropic
   - API Key: your key
   - Model: claude-sonnet-4-6 (a good all-round choice)

## DeepSeek

### Models

| Model | Description |
|--------|----------|
| deepseek-chat | Chat model |
| deepseek-coder | Code and programming |

### Setup

1. Get an API key at [platform.deepseek.com](https://platform.deepseek.com)
2. Create a provider of type DeepSeek

## Kimi (Moonshot)

### Models

| Model | Context |
|--------|----------|
| kimi-k2 | 200K tokens |
| moonshot-v1-128k | 128K tokens |

### Setup

1. Get an API key at [platform.moonshot.cn](https://platform.moonshot.cn)
2. Create a provider of type Kimi

## Local engines: llama.cpp and Strata

The Qwen4-35B-A3B model can run right on your graphics card, without the cloud: your data goes nowhere. Two engines are supported:

- **llama.cpp**, plus its **MTP** variant: the model guesses the next words ahead, which gives +30–50% speed;
- **Strata**: keeps the most needed parts of the model in video memory. It is the fastest option, especially for long questions over the knowledge base.

There is one graphics card, so only one engine runs at a time. Each option comes in two flavors:

| Option | XTTS voice | Speed on RTX 3060 |
|---|---|---|
| llama.cpp + XTTS | Anna/Marina | ~22 tok/s |
| llama.cpp MTP + XTTS | Anna/Marina | ~30 tok/s |
| Strata + XTTS | Anna/Marina | ~38 tok/s |
| llama.cpp, text only | Piper | ~27 tok/s |
| llama.cpp MTP, text only | Piper | ~35 tok/s |
| **Strata, text only** | Piper | **50–60 tok/s**, a long question over the knowledge base takes 6 s |

The "text only" options give the model the whole graphics card: the XTTS voice is unloaded for that time and speech switches to Piper. When you go back to an option with XTTS, the voice comes back.

### How to switch

1. Open the **LLM** section.
2. Find the card of the local provider you need (type `llamacpp` or `strata`). It shows the status: «Running», «Starting…», «Answering (other profile)» or «Stopped».
3. Click **«Start»**. Switching takes from 30 seconds to a couple of minutes, and the card shows the progress all that time.

All options answer at the same address, so widgets and bots bound to any local provider keep working during a switch: whichever option is running now answers them. The chosen option is remembered and comes back up by itself after a restart.

### How to stop

Click **«Stop»** on the card of the running local provider and confirm. The model stays off, even after a restart, until you click «Start» again. The XTTS voice returns to the graphics card.

To leave the graphics card empty, tick **«Free the GPU completely»** in the confirmation window: vLLM stops too, and the XTTS voices are unloaded. Piper speaks instead, also after a restart, until you start a profile with XTTS.

If «Automatic switch to the cloud» is on, chats and bots on this model move to the cloud. If the cloud cannot stand in for the model, the confirmation window warns that they will stop answering.

### From a server

If the secretary is deployed on a server and the model runs on a separate machine with a graphics card, the server connects to it through an SSH tunnel. Local providers on the server work the same way, with the same statuses and the «Start» and «Stop» buttons, and the command goes to the machine with the graphics card. This needs a shared secret `LOCAL_ENGINE_TOKEN` in the `.env` of both machines, plus `LOCAL_ENGINE_REMOTE_URL` on the server. If the machine is off, a «Workstation is unreachable through the tunnel» warning appears above the provider list.

## Data privacy

> **Warning:** With any cloud provider, **all data in the prompts is passed to a third party**: system instructions, RAG context from the knowledge base, user messages. With heavy traffic the provider will eventually receive practically your whole database through RAG fragments. More details: [[Data-Privacy]]

If data privacy is critical (product catalogs, customer base, know-how), use a **local LLM** (`LLM_BACKEND=vllm`).

## Usage

### In the admin panel

1. Go to the LLM tab
2. Choose the "Cloud AI" backend
3. Choose a provider from the list
4. The provider will be used for all requests

### In the chat

1. The chat header has an LLM drop-down list
2. Choose a specific provider
3. Messages will be handled by the chosen provider

### In Telegram bots

In the bot settings:
- `llm_backend`: `cloud:{provider_id}`
- Or choose from the drop-down list

---

← [[VLESS-Proxy]] | [[API-Reference]] →
