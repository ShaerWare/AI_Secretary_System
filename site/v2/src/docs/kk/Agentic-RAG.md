<!--
source: bbb68c8937b3
name: Білім базасы бойынша агенттік іздеу
title: Agentic RAG: ассистент білім базасынан өзі іздейді — Секретарь24
description: Agentic RAG режимі: LLM білім базасынан қашан және не іздеу керектігін өзі шешеді, бір жауап ішінде әртүрлі сұраныстармен бірнеше рет іздей алады.
-->

# Agentic RAG: білім базасы бойынша ақылды іздеу

LLM білім базасынан қашан және не іздеу керектігін өзі шешетін режим. Сұраныс алдында контекстті бір рет енгізудің орнына LLM `knowledge_search` құралын алады және оны қажетіне қарай шақырады — бір жауап шеңберінде әртүрлі сұраныстармен бірнеше рет іздей алады.

## Қалай жұмыс істейді

### One-shot RAG (бұрынғы режим)

```
1. Пайдаланушы: "Қосылу тарифтері қандай?"
2. Жүйе: retrieve("қосылу тарифтері") → контекст
3. Контекст → system prompt
4. LLM: табылған контекст негізіндегі жауап
```

LLM қосымша іздеуді сұрай алмайды. Бірінші сұраныс мақсатқа тимесе — ақпарат жоғалады.

### Agentic RAG (жаңа режим)

```
1. Пайдаланушы: "Бизнеске және жеке тұлғаларға арналған тарифтерді салыстыр"
2. LLM жүйелік промптта knowledge_search tool-ын алады
3. LLM шақырады: knowledge_search("бизнеске арналған тарифтер")
   → Жүйе іздейді, нәтижені қайтарады
4. LLM шақырады: knowledge_search("жеке тұлғаларға арналған тарифтер")
   → Жүйе іздейді, нәтижені қайтарады
5. LLM: екі нәтиже негізіндегі салыстырмалы жауап
```

LLM іздеу сұраныстарын өзі құрастырады, оларды нақтылап, қайта тұжырымдай алады.

## Архитектура

### Server-side loop

Agentic цикл серверде орындалады. Фронтенд кәдімгі мәтіндік чанктерді + іздеуді көрсетуге арналған `tool_start`/`tool_end` оқиғаларын алады.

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

### Жұмыс циклі (streaming endpoint)

```python
for iteration in range(MAX_TOOL_ITERATIONS):  # max 10
    # 1. messages-ті tools=[knowledge_search] бар LLM-ге жібереміз
    for event in llm.generate(messages, stream=True, tools=tools):
        if event.type == "content":
            yield SSE chunk  # пайдаланушыға мәтін
        elif event.type == "tool_calls":
            tool_calls = event.tool_calls

    if not tool_calls:
        break  # LLM мәтінмен жауап берді — дайын

    # 2. Іздеуді орындаймыз
    for tc in tool_calls:
        yield SSE tool_start(query)
        result = wiki_rag.retrieve(query, collection_ids)
        yield SSE tool_end(found)
        messages.append(tool_result)

    # 3. Байытылған messages-пен циклді қайталаймыз
```

### Негізгі параметрлер

| Параметр | Мәні | Сипаттама |
|----------|----------|----------|
| `MAX_TOOL_ITERATIONS` | 10 | Цикл итерацияларының ең көп саны (шексіз іздеуден қорғау) |
| `top_k` | 5 | Бір іздеу сұранысына нәтижелер саны |
| `max_chars` | 3000 | Бір іздеудегі контексттің ең көп таңба саны |

### Дерекқорда не сақталады

Тек **соңғы мәтіндік жауап**. Аралық `tool_call` және `tool_result` хабарламалары — эфемерлі, тек цикл уақытында ғана болады. Бұл чат тарихын таза ұстайды және контекст терезесін үнемдейді.

## Провайдерлерді қолдау

Agentic RAG тек OpenAI-үйлесімді tool calling API-ін қолдайтын провайдерлермен жұмыс істейді.

| Провайдер | `supports_tools` | RAG режимі |
|-----------|-------------------|-----------|
| **OpenAI** | `true` | Agentic |
| **Anthropic (Claude)** | `true` | Agentic |
| **DeepSeek** | `true` | Agentic |
| **OpenRouter** | `true` | Agentic |
| **Kimi (Moonshot)** | `true` | Agentic |
| **Claude Bridge** | `false` (+ `supports_tools_emulated = true`) | One-shot (fallback), бірақ веб-іздеу жұмыс істейді |
| **vLLM (Qwen2.5)** | `true` | Agentic |
| **llama.cpp / Strata** (жергілікті модель) | `true` | Agentic |
| **Google Gemini SDK** | `false` | One-shot (fallback) |
| **Custom** | `true` | Agentic |

### Fallback

Егер провайдер tools-ты қолдамаса (`supports_tools = False`), бұрынғы one-shot режимі автоматты түрде қолданылады: LLM сұранысы алдында іздеу, system prompt-қа енгізу. Ауысу мөлдір — пайдаланушы бірдей нәтижені көреді.

### Claude Bridge: tool calling эмуляциясы

Бридж артындағы CLI `--tools ""` арқылы іске қосылады, сондықтан модельдің өз құралдары жоқ және `supports_tools = false` — бриджде агенттік RAG қосылмайды, білім one-shot түрінде қойылады.

Бірақ **бридж серверінің өзі function calling жасай алады**: `services/bridge/src/utils/tools.py` құралдар схемаларын жүйелік промптқа қосады және ```` ```tool_call ```` блоктарын кері OpenAI-үйлесімді `tool_calls`-қа талдайды. Бұл мүмкіндік бөлек `supports_tools_emulated = true` жалаушасымен белгіленген.

Неге бөлінген:

- **Агенттік RAG** `supports_tools` бойынша шешеді. Эмуляция жауапты толығымен буферлейді (сұраныста `tools` болғанда бридж стримдемейді), ал one-shot білім инъекциясы онсыз да жұмыс істейді — ағындық шығаруды агенттік циклге ауыстырудың мағынасы жоқ.
- **Веб-іздеу** `supports_tools` **немесе** `supports_tools_emulated` бойынша шешеді. `web_search`-тің one-shot фолбэгі жоқ: tools болмаса, чаттағы батырма ештеңе істемес еді.

Провайдердің JSON-конфигіндегі айқын `"supports_tools": false` екі жалаушаны да өшіреді — осылайша провайдерде құралдар толығымен ажыратылады.

Эмуляцияланған жолдың бағасы: веб-іздеу бар жүріс токендер бойынша емес, бір бөлікпен келеді.

## Frontend: іздеу индикаторы

Agentic RAG іздеуі кезінде ChatView-да inline-индикатор көрсетіледі:

```
🔍 Білім базасынан іздеу: «бизнеске арналған тарифтер»
```

### SSE оқиғалары

| Түрі | Өрістер | Сипаттама |
|-----|------|----------|
| `tool_start` | `name`, `query` | LLM іздеуді сұрады. Индикаторды көрсету |
| `tool_end` | `name`, `found` | Іздеу аяқталды. Индикаторды жасыру |
| `chunk` | `content` | Мәтіндік чанк (әдеттегідей) |

### Индикатор күйлері

- **Мәтін жоқ + іздеу** — bounce-анимацияның орнына "Білім базасынан іздеу: «сұраныс»" көрсетіледі
- **Мәтін бар + іздеу** — индикатор жауап мәтінінің астында
- **Іздеу аяқталды** — индикатор жоғалады, LLM генерацияны жалғастырады

### i18n

| Тіл | `chatView.searchingKnowledge` кілті |
|------|-------------------------------------|
| RU | Поиск по базе знаний: «{query}» |
| EN | Searching knowledge base: "{query}" |
| KK | Білім базасынан іздеу: «{query}» |

## Қамтылған endpoints

Agentic RAG чаттың **барлық төрт** endpoint-інде қолдау табады:

| Endpoint | Түрі | Agentic RAG |
|----------|-----|-------------|
| `POST /admin/chat/sessions/{id}/stream` | Streaming | `tool_start`/`tool_end` бар SSE loop |
| `POST /admin/chat/sessions/{id}/messages` | Non-streaming | Серверлік цикл, соңғы мәтінді қайтарады |
| `PUT /admin/chat/sessions/{id}/messages/{msg_id}` | Edit | User-хабарламаны өңдегенде |
| `POST /admin/chat/sessions/{id}/messages/{msg_id}/regenerate` | Regenerate | Жауапты қайта генерациялағанда |

## Жүйелік промпт

### Agentic RAG бар кезде

System prompt-қа суффикс қосылады:

```
У тебя есть инструмент knowledge_search для поиска по базе знаний.
Используй его когда вопрос связан с документацией или требует фактических данных.
Можешь вызвать несколько раз с разными запросами.
Не выдумывай — если не нашёл информацию, честно скажи.
```

### Agentic RAG жоқ кезде (one-shot / no tools)

System prompt-қа anti-hallucination суффиксі қосылады:

```
ВАЖНО: Ты — чат-бот без доступа к инструментам, файлам и командам.
НИКОГДА не генерируй вызовы функций, tool_use, function_calls...
```

Суффиксті таңдау `_finalize_prompt(prompt, agentic_rag=True/False)` функциясымен анықталады.

## Іске қосылу шарттары

Agentic RAG **барлық** шарттар орындалғанда іске қосылады:

1. `rag_mode != "none"` — RAG өшірілмеген
2. `collection_ids` бос емес — іздеуге арналған коллекциялар бар
3. `wiki_rag` инициализацияланған — білім базасы сервисі қолжетімді
4. Провайдер tools-ты қолдайды — `supports_tools = True` (бридж эмуляциясы мұнда есептелмейді, тек веб-іздеуде)

`modules/chat/facade.py` ішіндегі `_should_use_agentic_rag()` функциясымен тексеріледі.

## Файлдар

| Файл | Өзгерістер |
|------|-----------|
| `cloud_llm_service.py` | `BaseLLMProvider.supports_tools` / `supports_tools_emulated`, `OpenAICompatibleProvider` ішіндегі `generate_with_tools()` |
| `vllm_llm_service.py` | `VLLMLLMService.supports_tools`, `generate_with_tools()` |
| `modules/chat/facade.py` | `KNOWLEDGE_SEARCH_TOOL`, agentic loop, `_should_use_agentic_rag()`, `_execute_knowledge_search()` |
| `admin/src/views/ChatView.vue` | `searchingQuery` ref, `tool_start`/`tool_end` өңдеу, inline индикатор |
| `admin/src/api/chat.ts` | Stream callback түрін кеңейту (`query`, `name`, `found`) |
| `admin/src/plugins/i18n.ts` | `chatView.searchingKnowledge` кілті (ru/en/kk) |

---

← [[Wiki-RAG]] | [[Chat]] →
