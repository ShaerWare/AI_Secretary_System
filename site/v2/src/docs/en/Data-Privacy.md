<!--
source: 5b78766abab4
name: Data privacy
title: Data Privacy with Cloud LLMs in an AI Secretary — Sekretar24
description: What data leaves your infrastructure when Sekretar24 uses cloud LLMs, how RAG gradually exposes your knowledge base, and how to keep data private.
-->

# Data privacy

## Important warning

When you use cloud LLM providers (Anthropic Claude, Google Gemini, OpenAI, DeepSeek, Kimi, OpenRouter and any others), **all data sent in requests leaves your infrastructure and is passed to third parties**.

This applies to:
- **System prompts** (the secretary's instructions, personas, business logic)
- **RAG context** (fragments of your knowledge base inserted into the prompt)
- **Datasets** from connected sources (WooCommerce products, amoCRM deals, Knowledge Base documents)
- **User messages** and assistant replies
- **Metadata** (names, phone numbers, emails from CRM contacts, if they end up in the context)

## How cloud providers get your data

### How RAG leaks data

```
A client asks: "How much is the iPhone 16?"
        │
        ▼
RAG searches your product database
        │
        ▼
Finds: "iPhone 16 Pro Max, 256GB, 149 990 ₸, 12 in stock, Almaty warehouse"
        │
        ▼
The prompt is built = system instruction + retrieved context + client's question
        │
        ▼
The whole prompt is sent to the Cloud LLM (Anthropic, Google, OpenAI...)
        │
        ▼
The provider sees: your prompt, prices, stock, warehouse address
```

### Cumulative effect

With high traffic and varied client questions, a cloud provider will over time **receive practically your entire database**, because:

1. **Every request contains a piece of data** — RAG inserts relevant documents into the prompt
2. **Different questions reveal different parts of the database** — a question about iPhones shows some products, a question about Samsung shows others
3. **Prompts contain business logic** — how to answer, what discounts to offer, how to handle objections
4. **CRM data ends up in the context** — manager names, deal statuses, client contacts

After thousands of requests the provider effectively gets:
- The full product catalog with prices and stock
- Your sales funnel and handling scripts
- Client contact details
- Your business's unique know-how

### What providers do with the data

Each provider has its own policy:

| Provider | Uses data for training | Request retention | Policy |
|-----------|-------------------------------|-------------------|----------|
| **Anthropic** | No (by default via the API) | Up to 30 days | [Usage Policy](https://www.anthropic.com/policies) |
| **Google Gemini** | Depends on the plan | Varies | [Terms](https://ai.google.dev/terms) |
| **OpenAI** | No (via the API) | Up to 30 days | [API Data Usage](https://openai.com/policies) |
| **DeepSeek** | Unknown | Unknown | PRC jurisdiction |
| **OpenRouter** | Depends on the sub-provider | Varies | Aggregator, different rules |

**Even if a provider does not use the data for training:**
- Requests are stored for moderation and debugging (usually 30 days)
- Company employees may get access to logs
- The data is subject to the jurisdiction of the provider's country
- Leaks and breaches of cloud services do happen

## What the provider sees in different modes

### Cloud LLM (Gemini, Claude, OpenAI, etc.)

| Data | Sent? | Comment |
|--------|-------------|-------------|
| System prompt | **Yes** | Sent with every request |
| User message | **Yes** | The text of the client's question |
| RAG context | **Yes** | Knowledge base fragments inserted into the prompt |
| Dialogue history | **Yes** | Previous messages to keep the context |
| Assistant reply | **Yes** | Generated on the provider's side |
| The whole database | No | But it is gradually revealed through RAG fragments |
| Passwords and JWT tokens | No | Not included in prompts |
| Voice data (TTS) | No* | TTS runs locally (XTTS/Piper), except when cloud TTS is used |

### Local LLM (vLLM, llama.cpp, Strata + Qwen/Llama/DeepSeek)

| Data | Sent? | Comment |
|--------|-------------|-------------|
| System prompt | **No** | Processed on your server |
| User message | **No** | Does not leave your infrastructure |
| RAG context | **No** | Search and insertion are all local |
| Knowledge base | **No** | Stored and indexed on your server |
| Fine-tuning datasets | **No** | LoRA training runs on your GPU |
| Voice data | **No** | XTTS/Piper/OpenVoice — all local |

### Local LLM with the automatic switch to the cloud

If **“Automatic switch to the cloud”** is on (the [[LLM]] page), then whenever the local model is unavailable the whole request (prompt, conversation history, RAG context) goes to the cloud provider, as in the Cloud LLM table. Universal bots, widgets and mailboxes work on the server and keep their conversations there. To keep data on your computer, turn the automatic switch off and do not make channels universal.

### CLI-OpenAI Bridge (Claude Code)

A special case: the bridge uses the Claude Code CLI, which **sends data to Anthropic**. If the bridge is used as the LLM backend, the same risks apply as for regular Cloud LLMs.

## Data protection recommendations

### For maximum privacy

1. **Use only local LLMs** (`LLM_BACKEND=vllm` or a local llama.cpp / Strata provider) — data does not leave the server
2. **Semantic search over the knowledge base is already local** — the embedding model runs inside Sekretar24, document texts do not go to the cloud for search
3. **Use local TTS** (XTTS v2, Piper) — voice data stays with you
4. **Disable cloud providers** — delete or deactivate the Cloud LLM providers
5. **Do not use the Claude Code bridge** as the main backend for sensitive data

### For hybrid use

If you need cloud models for some tasks:

1. **Split by channel** — route Telegram/WhatsApp bots that handle confidential data to a local LLM, and the general chat to a cloud one
2. **Control RAG** — in the bot/widget settings choose `rag_mode: none` for channels that run on a cloud LLM
3. **Use separate collections** — do not connect collections with confidential documents to channels with a cloud backend
4. **Minimize prompts** — do not put trade secrets into system prompts if the backend is in the cloud
5. **Monitor usage** — the Usage tab shows which channels and providers handle requests

### For enterprise scenarios

- Consider an **on-premise** deployment with local models (vLLM + GPU server)
- Use a **VPN/proxy** to isolate network traffic
- Enable **audit** to track all LLM requests
- Carry out a **risk assessment** before connecting confidential datasets

## Deleting personal data and consents

- The public pages `/privacy-policy`, `/terms` and `/consent` (consent to personal data processing for the lead form) are in Russian, English via `?lang=en`. The personal data operator in `/consent` is set in `.env`: `LEGAL_OPERATOR_NAME`, `LEGAL_OPERATOR_ID`, `LEGAL_OPERATOR_ADDRESS`, `LEGAL_OPERATOR_EMAIL`, `LEGAL_OPERATOR_PHONE`, `LEGAL_OPERATOR_SITE`.
- `POST /admin/legal/gdpr/delete` (permission `settings: manage`) deletes the data of an admin panel user (`user_id`) or of an external channel contact (`provider`: telegram / whatsapp / widget + `provider_uid`); it requires `"confirm": true`. Personal data is deleted in cascade, audit and payment records are anonymized; the operation is written to the [[Audit]] log as `gdpr_delete`.

## Summary

| Mode | Privacy | Who sees the data |
|-------|-------------------|------------------|
| **Local LLM** (vLLM, llama.cpp, Strata) | Full | Only you |
| **Local LLM + local embeddings** | Maximum | Only you |
| **Cloud LLM without RAG** | Partial | The provider sees prompts and dialogues |
| **Cloud LLM + RAG** | Minimal | The provider gradually gets the whole knowledge base |
| **Claude Code Bridge** | Partial | Anthropic sees all requests through the CLI |

**True privacy is possible only with fully local models.** If your data is a competitive advantage (unique product databases, know-how, client base), use `DEPLOYMENT_MODE=full` with a local model (`LLM_BACKEND=vllm` or a llama.cpp / Strata provider) and local embeddings.

---

← [[Cloud-LLM-Providers]] | [[RBAC]] →
