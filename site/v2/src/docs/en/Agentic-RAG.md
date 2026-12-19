<!--
source: bbb68c8937b3
name: Agentic Knowledge Base Search
title: Agentic RAG: the Assistant Searches the Knowledge Base Itself — Sekretar24
description: In agentic RAG mode the LLM decides when and what to search in the knowledge base, calling the knowledge_search tool several times per answer.
-->
# Agentic RAG (Smart Knowledge Base Search)

A mode in which the LLM itself decides when and what to search in the knowledge base. Instead of a one-time context injection before the request, the LLM gets the `knowledge_search` tool and calls it as needed — it can search several times with different queries within a single answer.

## How it works

### One-shot RAG (previous mode)

```
1. User: "What are the connection plans?"
2. System: retrieve("connection plans") → context
3. Context → system prompt
4. LLM: answer based on the retrieved context
```

The LLM cannot request an additional search. If the first query misses, the information is lost.

### Agentic RAG (new mode)

```
1. User: "Compare the plans for businesses and for individuals"
2. The LLM gets the knowledge_search tool in the system prompt
3. The LLM calls: knowledge_search("plans for businesses")
   → The system searches and returns the result
4. The LLM calls: knowledge_search("plans for individuals")
   → The system searches and returns the result
5. LLM: a comparative answer based on both results
```

The LLM writes the search queries itself and can refine and rephrase them.

## Architecture

### Server-side loop

The agentic loop runs on the server. The frontend receives ordinary text chunks plus `tool_start`/`tool_end` events to show that a search is in progress.

```
┌─────────┐     SSE chunks      ┌──────────┐
│ Frontend │◄───────────────────│  Server   │
│ ChatView │  tool_start/end    │  Router   │
└─────────┘                     └────┬─────┘
                                     │ loop (max 10)
                                     ▼
                               ┌──────────┐
                               │   LLM    │
                               │ Provider │
                               └────┬─────┘
                                    │ tool_call?
                                    ▼
                               ┌──────────┐
                               │ Wiki RAG │
                               │ retrieve │
                               └──────────┘
```

### Tool definition

```json
{
  "type": "function",
  "function": {
    "name": "knowledge_search",
    "description": "Search the knowledge base for relevant information. Use when the user asks something that might be answered by documentation.",
    "parameters": {
      "type": "object",
      "properties": {
        "query": {
          "type": "string",
          "description": "Search query. Be specific."
        }
      },
      "required": ["query"]
    }
  }
}
```

### The loop (streaming endpoint)

```python
for iteration in range(MAX_TOOL_ITERATIONS):  # max 10
    # 1. Send messages to the LLM with tools=[knowledge_search]
    for event in llm.generate(messages, stream=True, tools=tools):
        if event.type == "content":
            yield SSE chunk  # text to the user
        elif event.type == "tool_calls":
            tool_calls = event.tool_calls

    if not tool_calls:
        break  # the LLM answered with text — done

    # 2. Run the search
    for tc in tool_calls:
        yield SSE tool_start(query)
        result = wiki_rag.retrieve(query, collection_ids)
        yield SSE tool_end(found)
        messages.append(tool_result)

    # 3. Repeat the loop with the enriched messages
```

### Key parameters

| Parameter | Value | Description |
|----------|----------|----------|
| `MAX_TOOL_ITERATIONS` | 10 | Maximum loop iterations (protection against endless searching) |
| `top_k` | 5 | Results per search query |
| `max_chars` | 3000 | Max context characters per search |

### What is saved to the DB

Only the **final text answer**. The intermediate `tool_call` and `tool_result` messages are ephemeral and exist only for the duration of the loop. This keeps the chat history clean and saves the context window.

## Provider support

Agentic RAG works only with providers that support the OpenAI-compatible tool calling API.

| Provider | `supports_tools` | RAG mode |
|-----------|-------------------|-----------|
| **OpenAI** | `true` | Agentic |
| **Anthropic (Claude)** | `true` | Agentic |
| **DeepSeek** | `true` | Agentic |
| **OpenRouter** | `true` | Agentic |
| **Kimi (Moonshot)** | `true` | Agentic |
| **Claude Bridge** | `false` (+ `supports_tools_emulated = true`) | One-shot (fallback), but web search works |
| **vLLM (Qwen2.5)** | `true` | Agentic |
| **llama.cpp / Strata** (local model) | `true` | Agentic |
| **Google Gemini SDK** | `false` | One-shot (fallback) |
| **Custom** | `true` | Agentic |

### Fallback

If the provider does not support tools (`supports_tools = False`), the previous one-shot mode is used automatically: a search before the LLM request and injection into the system prompt. The switch is transparent — the user sees the same result.

### Claude Bridge: tool calling emulation

The CLI behind the bridge runs with `--tools ""`, so the model has no tools of its own and `supports_tools = false` — agentic RAG is not enabled on the bridge, and knowledge is injected one-shot.

But **the bridge server itself can do function calling**: `services/bridge/src/utils/tools.py` mixes the tool schemas into the system prompt and parses ```` ```tool_call ```` blocks back into OpenAI-compatible `tool_calls`. This capability is marked with a separate flag, `supports_tools_emulated = true`.

Why the split:

- **Agentic RAG** decides by `supports_tools`. Emulation buffers the whole answer (while the request contains `tools`, the bridge does not stream), and one-shot knowledge injection works anyway — there is no point in trading streaming output for an agentic loop.
- **Web search** decides by `supports_tools` **or** `supports_tools_emulated`. `web_search` has no one-shot fallback: without tools, the button in the chat would simply do nothing.

An explicit `"supports_tools": false` in the provider's JSON config turns off both flags — this fully disables tools for the provider.

The cost of the emulated path: a turn with web search arrives in one piece rather than token by token.

## Frontend: search indicator

During an agentic RAG search, ChatView shows an inline indicator:

```
🔍 Searching knowledge base: "plans for businesses"
```

### SSE events

| Type | Fields | Description |
|-----|------|----------|
| `tool_start` | `name`, `query` | The LLM requested a search. Show the indicator |
| `tool_end` | `name`, `found` | The search is finished. Hide the indicator |
| `chunk` | `content` | Text chunk (as usual) |

### Indicator states

- **No text + search** — instead of the bounce animation, "Searching knowledge base: "query"" is shown
- **Text + search** — the indicator is below the answer text
- **Search finished** — the indicator disappears and the LLM continues generating

### i18n

| Language | Key `chatView.searchingKnowledge` |
|------|-------------------------------------|
| RU | Поиск по базе знаний: «{query}» |
| EN | Searching knowledge base: "{query}" |
| KK | Білім базасынан іздеу: «{query}» |

## Affected endpoints

Agentic RAG is supported in **all four** chat endpoints:

| Endpoint | Type | Agentic RAG |
|----------|-----|-------------|
| `POST /admin/chat/sessions/{id}/stream` | Streaming | SSE loop with `tool_start`/`tool_end` |
| `POST /admin/chat/sessions/{id}/messages` | Non-streaming | Server-side loop, returns the final text |
| `PUT /admin/chat/sessions/{id}/messages/{msg_id}` | Edit | When a user message is edited |
| `POST /admin/chat/sessions/{id}/messages/{msg_id}/regenerate` | Regenerate | When an answer is regenerated |

## System prompt

### With agentic RAG

A suffix is appended to the system prompt (the prompt text itself is in Russian):

```
У тебя есть инструмент knowledge_search для поиска по базе знаний.
Используй его когда вопрос связан с документацией или требует фактических данных.
Можешь вызвать несколько раз с разными запросами.
Не выдумывай — если не нашёл информацию, честно скажи.
```

(It tells the model that it has the knowledge_search tool, to use it when the question concerns documentation or needs facts, that it may call it several times with different queries, and not to make things up — if nothing is found, say so honestly.)

### Without agentic RAG (one-shot / no tools)

An anti-hallucination suffix is appended to the system prompt:

```
ВАЖНО: Ты — чат-бот без доступа к инструментам, файлам и командам.
НИКОГДА не генерируй вызовы функций, tool_use, function_calls...
```

(It says the model is a chatbot with no access to tools, files or commands and must NEVER generate function calls, tool_use, function_calls…)

The suffix is chosen by the `_finalize_prompt(prompt, agentic_rag=True/False)` function.

## Activation conditions

Agentic RAG is activated when **all** conditions are met:

1. `rag_mode != "none"` — RAG is not disabled
2. `collection_ids` is not empty — there are collections to search
3. `wiki_rag` is initialized — the knowledge base service is available
4. The provider supports tools — `supports_tools = True` (bridge emulation does NOT count here, only for web search)

This is checked by the `_should_use_agentic_rag()` function in `modules/chat/facade.py`.

## Files

| File | Changes |
|------|-----------|
| `cloud_llm_service.py` | `BaseLLMProvider.supports_tools` / `supports_tools_emulated`, `generate_with_tools()` in `OpenAICompatibleProvider` |
| `vllm_llm_service.py` | `VLLMLLMService.supports_tools`, `generate_with_tools()` |
| `modules/chat/facade.py` | `KNOWLEDGE_SEARCH_TOOL`, agentic loop, `_should_use_agentic_rag()`, `_execute_knowledge_search()` |
| `admin/src/views/ChatView.vue` | `searchingQuery` ref, handling of `tool_start`/`tool_end`, inline indicator |
| `admin/src/api/chat.ts` | Extended stream callback type (`query`, `name`, `found`) |
| `admin/src/plugins/i18n.ts` | Key `chatView.searchingKnowledge` (ru/en/kk) |

---

← [[Wiki-RAG]] | [[Chat]] →
