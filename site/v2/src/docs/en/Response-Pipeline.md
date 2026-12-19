<!--
source: 833491a8fae4
name: How the assistant builds an answer
description: The full message pipeline in Sekretar24: knowledge base indexing (RAG), FAQ check, prompt assembly and the LLM call in the chat, widget and Telegram.
-->
# Response pipeline

A full description of the message processing pipeline, from knowledge base indexing (RAG) to the assistant's final answer in the chat, the widget and Telegram.

## Overview

Three entry points for user messages:

| Channel | Endpoint | RAG | FAQ | Auth |
|-------|----------|-----|-----|------|
| **Admin Chat** | `POST /admin/chat/sessions/{id}/stream` | yes | yes | JWT |
| **Telegram bot** | → proxies to Admin Chat over HTTP | yes | yes | internal token |
| **WhatsApp bot** | → proxies to Admin Chat over HTTP (`source="whatsapp"`) | yes | yes | internal token |
| **Widget (public)** | `POST /widget/chat/session/{id}/stream` | yes | yes | no |
| **Widget (in the admin panel)** | → goes through Admin Chat with `widget_instance_id` | yes | yes | JWT |

## 1. RAG: knowledge base indexing

When the orchestrator starts (`modules/knowledge/startup.py:init_wiki_rag()`), a `WikiRAGService` is created:

```
WikiRAGService(Path("wiki-pages"))
  │
  ├─ Read all *.md from wiki-pages/ (except _*)
  ├─ Split by ## and ### headings → WikiSection (heading + body)
  ├─ Drop sections < 50 characters
  ├─ Tokenize with stemming (snowball: Russian + English)
  ├─ Heading repeated 4x to boost relevance
  └─ Build the BM25 index (doc_freqs, avg_dl)
```

### Embedding providers (tiered system)

Chosen automatically at startup, from best to worst:

| Priority | Provider | Condition | Dimensions |
|-----------|-----------|---------|-------------|
| 1 | `LocalEmbeddingProvider` | `DEPLOYMENT_MODE=full` + `sentence-transformers` installed | 384 |
| 2 | `GeminiEmbeddingProvider` | a Gemini API key is available | 768 |
| 2 | `OpenAIEmbeddingProvider` | an OpenAI-compatible API key is available | depends on the model |
| 3 | none (BM25 only) | none of the above | — |

Embeddings are cached in `data/wiki_embeddings.json` with a provider/model fingerprint.

### Search: `WikiRAGService.retrieve()`

```
retrieve(query, top_k=3, max_chars=2500)          # default values; the chat calls it with top_k=7, max_chars=4000
  │
  ├─ 1. Embedding search (cosine similarity > 0.3) — if a provider is available
  ├─ 2. Fallback to BM25 Okapi (k1=1.5, b=0.75, min_score=0.3)
  │    (+ Vector Search if VECTOR_SEARCH_URL is set — see [[Vector-Search]])
  └─ 3. Format the result:
       "[Документация по теме:]\n\n## Title (source_file)\nbody..."
```

The result is a markdown string that is **appended to the system prompt** (not sent as a separate message).

## 2. FAQ: the quick check

The FAQ is loaded from the database at startup (`FAQService.get_all()` / the `async_faq_manager` singleton) and reloaded on changes through `/admin/faq`.

### Matching algorithm

The same in all LLM services (`CloudLLMService`, `VLLMLLMService`, `LLMService`):

```
_check_faq(user_message):
  │
  ├─ Normalize: lower().strip().rstrip("?!.,")
  ├─ 1. Exact match — exact match with a key
  ├─ 2. Partial match — substring both ways (key in query OR query in key)
  └─ 3. Templates: {current_time}, {current_date}, {day_of_week} are substituted into the answer
```

### When the FAQ is checked

- **`generate_response()` / `generate_response_stream()`**: always checked
- **`generate_response_from_messages()`**: only when `len(user_messages) == 1` (the first message in a session)
- If the FAQ matches, **the LLM is not called** and the answer is returned instantly

## 3. Admin Chat: the full pipeline

Endpoint: `POST /admin/chat/sessions/{id}/stream` (`modules/chat/router.py` → `modules/chat/facade.py`)

```
User message
  │
  ├─ 1. Pick the LLM service
  │     llm_override (per-request) > widget_instance config > container.llm_service (global)
  │
  ├─ 2. Save the user message to the DB
  │     ChatService.add_message(session_id, "user", content)
  │
  ├─ 3. System prompt
  │     Override > session/instance prompt > persona > platform-agent.md (not for client channels) > llm.get_system_prompt()
  │
  ├─ 4. RAG injection
  │     wiki_rag.retrieve(query, top_k=7, max_chars=4000) → appended to the system prompt
  │     (if the provider supports tools, the model calls knowledge_search itself, see [[Agentic-RAG]])
  │
  ├─ 5. Build the messages for the LLM
  │     get_messages_for_llm(session_id, system_prompt) →
  │     [{"role":"system","content":"prompt + RAG"}, user1, assistant1, user2, ...]
  │     (only is_active=True messages — respects branching)
  │
  ├─ 6. FAQ check (inside the LLM service)
  │     First message only → on a match, the LLM is not called
  │
  ├─ 7. LLM call
  │     generate_response_from_messages(messages, stream=True)
  │     └─ CloudLLMService → provider:
  │           GeminiProvider (SDK) / OpenAICompatibleProvider (httpx → /chat/completions)
  │
  ├─ 8. SSE stream
  │     user_message → chunk* → assistant_message → [DONE]
  │
  └─ 9. Save the answer to the DB
        ChatService.add_message(session_id, "assistant", full_text)
```

### System prompt assembly (summary)

The final system prompt the LLM sees is built in layers:

```
┌─────────────────────────────────────────────────┐
│ Base prompt                                     │
│   llm_override.system_prompt / widget           │
│   OR session/instance system_prompt             │
│   OR persona prompt (bound persona)             │
│   OR prompts/platform-agent.md                  │
│       (except widget, Telegram, WhatsApp)       │
│   OR llm.get_system_prompt()                    │
├─────────────────────────────────────────────────┤
│ + RAG context (if found)                        │
│   --- КОНТЕКСТ ИЗ БАЗЫ ЗНАНИЙ ... ---           │
│   [Документация по теме:]                       │
│   ## Section heading (source.md)                │
│   Content of the relevant section...            │
│   ## Another section (other_source.md)          │
│   ...                                           │
└─────────────────────────────────────────────────┘
```

## 4. Telegram bot: proxying through the orchestrator

The Telegram bot runs as a **separate process** (aiogram) and talks to the orchestrator over HTTP.

### The full message path

```
Message in Telegram
  │
  ├─ 1. aiogram handler: on_text_message()                    [handlers/messages.py]
  │     Per-user lock for serialization
  │
  ├─ 2. Session
  │     session_store.get_or_create(user_id)                  [services/session_store.py]
  │     └─ conversation_id = "tg-{user_id}-{uuid[:8]}"
  │     └─ system_prompt from BotConfig (DB) or TelegramSettings (env)
  │     session.append_message("user", text)
  │
  ├─ 3. LLM Router                                           [services/llm_router.py]
  │     llm_router.chat_stream(messages, session_id)
  │     │
  │     ├─ _ensure_session()
  │     │   POST /admin/chat/sessions → creates a session in the orchestrator if missing
  │     │
  │     └─ POST /admin/chat/sessions/{id}/stream
  │         body: { content, llm_override: { llm_backend, system_prompt } }
  │         │
  │         └─ *** Full Admin Chat pipeline: RAG → FAQ → LLM ***
  │
  ├─ 4. Stream rendering                                     [services/stream_renderer.py]
  │     render_stream(bot, chat_id, stream)
  │     ├─ Placeholder: ⏳
  │     ├─ Progressive message editing (by interval / minimum characters)
  │     ├─ Handling TelegramRetryAfter (rate limit)
  │     └─ Split into several messages if > 4096 characters
  │
  └─ 5. session.append_message("assistant", full_text)
```

### Spec generation (Claude)

A separate flow for estimating an order: a 6-step quiz via FSM (`handlers/tz.py`):

```
Quiz: project type → description → business goal → features → timeline → budget
  │
  └─ llm_router.generate_tz(TZ_SYSTEM_PROMPT, user_text)
       └─ backend = LLMBackend.CLAUDE → "cloud:claude-bridge-..."
            └─ POST /admin/chat/sessions/{id}/stream (llm_override → Claude)
```

## 5. Widget: two modes

### Public widget (no authorization)

Endpoint: `POST /widget/chat/session/{id}/stream` (`modules/channels/widget/router_public.py`)

```
Message in the widget
  │
  ├─ Validation: session.source == "widget"
  ├─ LLM from the widget instance config (widget.llm_backend)
  ├─ Per-instance rate limit (rate_limit_count / rate_limit_hours)
  ├─ System prompt from the widget config
  ├─ RAG over the widget's collections (+ web_search) — through the shared chat facade, as in Admin Chat
  ├─ FAQ → LLM → SSE stream
  └─ Save to the DB
```

### Widget in the admin panel (with JWT)

If the widget is opened inside the admin panel, the JS widget picks up the JWT from `localStorage('admin_token')` and sends the request through the **Admin Chat** endpoint with `widget_instance_id`:

```
POST /admin/chat/sessions/{id}/stream
  body: { content, widget_instance_id: "..." }
  │
  └─ Full pipeline: RAG + FAQ + LLM (with the widget settings)
```

### Session persistence (Replain-style)

The widget keeps the history across page navigation:
- The session ID is stored in a cookie (`SameSite=None; Secure`, 30 days) + `localStorage` (fallback)
- On page load: `preloadHistory()` → `GET /widget/chat/session/{id}`
- The open/closed state is kept in `sessionStorage` (auto-open on navigation)

## 6. LLM services

Three implementations with a single interface (`generate_response_from_messages()`):

| Service | File | When it is used |
|--------|------|--------------------|
| `CloudLLMService` | `cloud_llm_service.py` | `LLM_BACKEND=cloud:*` (the main one in cloud mode) |
| `VLLMLLMService` | `vllm_llm_service.py` | `LLM_BACKEND=vllm` (local GPU) |
| `LLMService` | `llm_service.py` | legacy (deprecated, `LLM_BACKEND=gemini`) |

### CloudLLMService: the provider factory

```
CloudLLMService
  │
  ├─ GeminiProvider          — google-generativeai SDK
  │   └─ Converts: system→system_instruction, assistant→"model" role
  │
  └─ OpenAICompatibleProvider — httpx → /chat/completions
      └─ Covers: OpenAI, Claude, DeepSeek, Kimi, OpenRouter, claude_bridge, llama.cpp, Strata, Custom
      └─ claude_bridge: read timeout 300s, max_tokens 4096 (vs 60s/512 default)
```

### VLLMLLMService: personas

Local vLLM with the persona system (Anna, Marina). If the messages have no system prompt, it inserts the prompt of the current persona. It adds `repetition_penalty` to the generation parameters.

## 7. Summary diagram

```
                    ┌─────────────┐     ┌──────────────┐     ┌──────────────┐
                    │ Admin Panel │     │ Telegram Bot │     │  Widget JS   │
                    │  (Vue 3)    │     │  (aiogram)   │     │  (iframe)    │
                    └──────┬──────┘     └──────┬───────┘     └──────┬───────┘
                           │                   │                    │
                           │            HTTP POST with           JWT present?
                           │            llm_override             ├─ yes → Admin endpoint
                           │                   │                 └─ no → Widget endpoint
                           ▼                   ▼                    ▼
              ┌────────────────────────────────────────────────────────────┐
              │                   Orchestrator (FastAPI :8002)             │
              │                                                           │
              │  /admin/chat/sessions/{id}/stream    /widget/.../stream   │
              │         │                                  │              │
              │         ├─ RAG: wiki_rag.retrieve()       ├─ RAG        │
              │         ├─ FAQ check                       ├─ FAQ check  │
              │         ├─ LLM call                        ├─ LLM call   │
              │         └─ SSE stream                      └─ SSE stream │
              │                         │                                │
              │              ┌──────────┴──────────┐                     │
              │              ▼                     ▼                     │
              │     CloudLLMService         VLLMLLMService              │
              │     (Gemini, OpenAI,        (vLLM + personas)           │
              │      Claude, etc.)                                      │
              └─────────────────────────────────────────────────────────┘
```
