<!--
source: a2d50d36d140
name: Language Models
title: Language Models for the AI Secretary: Local and Cloud — Sekretar24
description: Language models for the AI secretary: local and cloud, personas and generation settings. How to choose a model and connect it in the admin panel.
-->
# Language Models (LLM)

Configure language models, personas, generation parameters and cloud providers.

## Screenshot

<!-- Insert a screenshot of the LLM page -->
![LLM](images/llm.png)

## Choosing a backend

### Available backends

| Backend | Description | Requirements |
|--------|----------|------------|
| **vLLM** | Local model | GPU 12GB+ |
| **Cloud AI** | Cloud providers | API key |
| **llama.cpp / Strata** | Local engines, connected as providers (the «Start» button), see [[Cloud-LLM-Providers]] | GPU |

### Switching the backend

1. Click «vLLM (Local)» or «Cloud AI» (turns on the default provider)
2. To choose a specific provider, click its tile under the switch
3. An LLM chosen manually is pinned («Pinned manually»); the «Auto» button returns automatic switching: online — Claude bridge or the default provider, offline — the local model

## Personas

The system supports several personas (personalities) of the AI assistant:

| Persona | Name | Description |
|---------|-----|----------|
| **anna** | Anna | Friendly secretary |
| **marina** | Marina | Professional assistant |

### Choosing a persona

- Click a persona's card to make it active
- The «Add» button creates a new persona; built-in personas cannot be deleted
- Each persona has its own system prompt
- You can edit the prompt for each persona

## Generation parameters

| Parameter | Description | Range | Default |
|----------|----------|----------|--------------|
| **Temperature** | Creativity of responses | 0.0 - 2.0 | 0.7 |
| **Max Tokens** | Max. response length | 64 - 2048 | 512 |
| **Top P** | Nucleus sampling | 0.1 - 1.0 | 0.9 |
| **Top K** | Pick from the K most likely tokens (local models only) | 1 - 100 | 20 |
| **Repetition Penalty** | Penalty for repetition | 1.0 - 2.0 | 1.1 |

The sliders apply to the **active** model and are saved in its settings — the values stay after a restart.

**Local Qwen (llama.cpp / Strata)** runs in every profile with Temperature **0.3**, Top P **0.8**, Top K **20** by default: at higher values the model now and then spliced English into Russian words. To change them for one provider, open its card → «Generation parameters» (an empty field means the default). If a local model's reply still contains a word mixing Latin and Cyrillic letters, the reply is regenerated once automatically.

## Cloud providers

> **Workspace filtering:** Providers are isolated by `workspace_id`. Users see only the providers of their own workspace. More: [[Cloud-LLM-Providers]].

### Configured providers

A list of all added cloud LLM providers:
- Status (enabled/disabled)
- Default provider (⭐)
- Buttons: Test / Use / Edit / Delete (local engines also have «Start»)

### Adding a provider

1. Click "Add provider"
2. Select the provider type
3. Enter the API key
4. Select a model
5. (Optional) Configure a VLESS proxy for Gemini
6. Click "Save"

### Supported providers

| Provider | Free models | Paid models |
|-----------|-------------------|----------------|
| **Anthropic (Claude)** ⭐ | — | claude-opus-4-7, claude-sonnet-4-6, claude-haiku-4-5 |
| **Claude Bridge** ⭐ | via Claude Code CLI (no API key) | — |
| **OpenRouter** | DeepSeek R1, Llama 3.3 70B, Qwen 2.5 72B, Nemotron 70B + 5 models in the fallback chain (see the seeder) | gpt-4o, gemini-2.5-pro, etc. |
| **Google Gemini** | — | gemini-2.0-flash, gemini-2.5-pro |
| **OpenAI** | — | gpt-4o, gpt-4o-mini |
| **DeepSeek** | — | deepseek-chat, deepseek-coder |
| **Kimi** | — | kimi-k2, moonshot-v1-128k |

> **For free**, the secretary runs on a local model or on a chain of free OpenRouter models with automatic fallback from stronger to weaker ones. Claude, GPT, Gemini and other providers are connected with your own keys. More: [[Cloud-LLM-Providers]].

### VLESS proxy for Gemini

For regions with restricted access to the Google API:

1. In the provider dialog, find the "VLESS Proxy" section
2. Paste the VLESS URL
3. Click "Test proxy" to check it
4. Save — all requests to Gemini will go through the proxy

More: [[VLESS-Proxy]]

## System prompt

### Editing

1. On the persona's card, click «Edit Persona»
2. Edit the prompt in the «System Prompt» field
3. Click "Update"

---

← [[Services]] | [[TTS]] →
