# Agentic RAG (Умный поиск по базе знаний)

Режим, в котором LLM сам решает, когда и что искать в базе знаний. Вместо одноразовой инжекции контекста перед запросом, LLM получает инструмент `knowledge_search` и вызывает его по мере необходимости — может искать несколько раз с разными запросами в рамках одного ответа.

## Как работает

### One-shot RAG (прежний режим)

```
1. Пользователь: "Какие тарифы на подключение?"
2. Система: retrieve("тарифы подключение") → контекст
3. Контекст → system prompt
4. LLM: ответ на основе найденного контекста
```

LLM не может запросить дополнительный поиск. Если первый запрос не попал — информация потеряна.

### Agentic RAG (новый режим)

```
1. Пользователь: "Сравни тарифы для бизнеса и для частных лиц"
2. LLM получает tool knowledge_search в системном промпте
3. LLM вызывает: knowledge_search("тарифы для бизнеса")
   → Система ищет, возвращает результат
4. LLM вызывает: knowledge_search("тарифы для частных лиц")
   → Система ищет, возвращает результат
5. LLM: сравнительный ответ на основе обоих результатов
```

LLM сам формулирует поисковые запросы, может уточнять и переформулировать.

## Архитектура

### Server-side loop

Agentic цикл выполняется на сервере. Фронтенд получает обычные текстовые чанки + события `tool_start`/`tool_end` для индикации поиска.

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

### Цикл работы (streaming endpoint)

```python
for iteration in range(MAX_TOOL_ITERATIONS):  # max 10
    # 1. Отправляем messages в LLM с tools=[knowledge_search]
    for event in llm.generate(messages, stream=True, tools=tools):
        if event.type == "content":
            yield SSE chunk  # текст пользователю
        elif event.type == "tool_calls":
            tool_calls = event.tool_calls

    if not tool_calls:
        break  # LLM ответил текстом — готово

    # 2. Выполняем поиск
    for tc in tool_calls:
        yield SSE tool_start(query)
        result = wiki_rag.retrieve(query, collection_ids)
        yield SSE tool_end(found)
        messages.append(tool_result)

    # 3. Повторяем цикл с обогащёнными messages
```

### Ключевые параметры

| Параметр | Значение | Описание |
|----------|----------|----------|
| `MAX_TOOL_ITERATIONS` | 10 | Максимум итераций цикла (защита от бесконечного поиска) |
| `top_k` | 5 | Результатов на один поисковый запрос |
| `max_chars` | 3000 | Макс. символов контекста за один поиск |

### Что сохраняется в БД

Только **финальный текстовый ответ**. Промежуточные `tool_call` и `tool_result` сообщения — эфемерные, существуют только на время цикла. Это сохраняет историю чата чистой и экономит контекстное окно.

## Поддержка провайдеров

Agentic RAG работает только с провайдерами, поддерживающими OpenAI-совместимый tool calling API.

| Провайдер | `supports_tools` | Режим RAG |
|-----------|-------------------|-----------|
| **OpenAI** | `true` | Agentic |
| **Anthropic (Claude)** | `true` | Agentic |
| **DeepSeek** | `true` | Agentic |
| **OpenRouter** | `true` | Agentic |
| **Kimi (Moonshot)** | `true` | Agentic |
| **Claude Bridge** | `false` (+ `supports_tools_emulated = true`) | One-shot (fallback), но веб-поиск работает |
| **vLLM (Qwen2.5)** | `true` | Agentic |
| **llama.cpp / Strata** (локальная модель) | `true` | Agentic |
| **Google Gemini SDK** | `false` | One-shot (fallback) |
| **Custom** | `true` | Agentic |

### Fallback

Если провайдер не поддерживает tools (`supports_tools = False`), автоматически используется прежний one-shot режим: поиск перед LLM-запросом, инжекция в system prompt. Переключение прозрачно — пользователь видит одинаковый результат.

### Claude Bridge: эмуляция tool calling

CLI за бриджем запускается с `--tools ""`, поэтому своих инструментов у модели нет и `supports_tools = false` — агентный RAG на бридже не включается, знания подставляются one-shot.

Но **сам сервер бриджа умеет function calling**: `services/bridge/src/utils/tools.py` подмешивает схемы инструментов в системный промпт и парсит ```` ```tool_call ```` блоки обратно в OpenAI-совместимые `tool_calls`. Эта возможность отмечена отдельным флагом `supports_tools_emulated = true`.

Зачем разделение:

- **Агентный RAG** решает по `supports_tools`. Эмуляция буферизует ответ целиком (пока в запросе есть `tools`, бридж не стримит), а one-shot инъекция знаний работает и так — менять потоковую выдачу на агентный цикл смысла нет.
- **Веб-поиск** решает по `supports_tools` **или** `supports_tools_emulated`. У `web_search` нет one-shot фолбэка: без tools кнопка в чате просто ничего не делала бы.

Явный `"supports_tools": false` в JSON-конфиге провайдера гасит оба флага — так у провайдера полностью отключаются инструменты.

Цена эмулированного пути: ход с веб-поиском приходит одним куском, а не по токенам.

## Frontend: индикатор поиска

Во время agentic RAG поиска в ChatView отображается inline-индикатор:

```
🔍 Поиск по базе знаний: «тарифы для бизнеса»
```

### SSE-события

| Тип | Поля | Описание |
|-----|------|----------|
| `tool_start` | `name`, `query` | LLM запросил поиск. Показать индикатор |
| `tool_end` | `name`, `found` | Поиск завершён. Скрыть индикатор |
| `chunk` | `content` | Текстовый чанк (как обычно) |

### Состояния индикатора

- **Нет текста + поиск** — вместо bounce-анимации показывается "Поиск по базе знаний: «запрос»"
- **Есть текст + поиск** — индикатор под текстом ответа
- **Поиск завершён** — индикатор исчезает, LLM продолжает генерацию

### i18n

| Язык | Ключ `chatView.searchingKnowledge` |
|------|-------------------------------------|
| RU | Поиск по базе знаний: «{query}» |
| EN | Searching knowledge base: "{query}" |
| KK | Білім базасынан іздеу: «{query}» |

## Затронутые endpoints

Agentic RAG поддерживается во **всех четырёх** endpoint'ах чата:

| Endpoint | Тип | Agentic RAG |
|----------|-----|-------------|
| `POST /admin/chat/sessions/{id}/stream` | Streaming | SSE loop с `tool_start`/`tool_end` |
| `POST /admin/chat/sessions/{id}/messages` | Non-streaming | Серверный цикл, возвращает финальный текст |
| `PUT /admin/chat/sessions/{id}/messages/{msg_id}` | Edit | При редактировании user-сообщения |
| `POST /admin/chat/sessions/{id}/messages/{msg_id}/regenerate` | Regenerate | При регенерации ответа |

## Системный промпт

### С agentic RAG

К system prompt добавляется суффикс:

```
У тебя есть инструмент knowledge_search для поиска по базе знаний.
Используй его когда вопрос связан с документацией или требует фактических данных.
Можешь вызвать несколько раз с разными запросами.
Не выдумывай — если не нашёл информацию, честно скажи.
```

### Без agentic RAG (one-shot / no tools)

К system prompt добавляется anti-hallucination суффикс:

```
ВАЖНО: Ты — чат-бот без доступа к инструментам, файлам и командам.
НИКОГДА не генерируй вызовы функций, tool_use, function_calls...
```

Выбор суффикса определяется функцией `_finalize_prompt(prompt, agentic_rag=True/False)`.

## Условия активации

Agentic RAG активируется когда **все** условия выполнены:

1. `rag_mode != "none"` — RAG не отключён
2. `collection_ids` не пустой — есть коллекции для поиска
3. `wiki_rag` инициализирован — сервис базы знаний доступен
4. Провайдер поддерживает tools — `supports_tools = True` (эмуляция бриджа сюда НЕ считается, только веб-поиск)

Проверяется функцией `_should_use_agentic_rag()` в `modules/chat/facade.py`.

## Файлы

| Файл | Изменения |
|------|-----------|
| `cloud_llm_service.py` | `BaseLLMProvider.supports_tools` / `supports_tools_emulated`, `generate_with_tools()` в `OpenAICompatibleProvider` |
| `vllm_llm_service.py` | `VLLMLLMService.supports_tools`, `generate_with_tools()` |
| `modules/chat/facade.py` | `KNOWLEDGE_SEARCH_TOOL`, agentic loop, `_should_use_agentic_rag()`, `_execute_knowledge_search()` |
| `admin/src/views/ChatView.vue` | `searchingQuery` ref, обработка `tool_start`/`tool_end`, inline индикатор |
| `admin/src/api/chat.ts` | Расширение типа stream callback (`query`, `name`, `found`) |
| `admin/src/plugins/i18n.ts` | Ключ `chatView.searchingKnowledge` (ru/en/kk) |

---

← [[Wiki-RAG]] | [[Chat]] →
