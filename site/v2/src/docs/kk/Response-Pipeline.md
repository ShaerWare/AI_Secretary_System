<!--
source: 833491a8fae4
name: Ассистент жауапты қалай құрады
description: Хабарларды өңдеу пайплайны: білім базасын индекстеуден (RAG) және FAQ тексеруден бастап чаттағы, виджеттегі және Telegram-дағы ассистенттің соңғы жауабына дейін.
-->
# Жауаптар тізбегі

Хабарларды өңдеу пайплайнының толық сипаттамасы — білім базасын индекстеуден (RAG) бастап чаттағы, виджеттегі және Telegram-дағы ассистенттің соңғы жауабына дейін.

## Шолу

Пайдаланушы хабарларының үш кіру нүктесі:

| Арна | Эндпоинт | RAG | FAQ | Auth |
|-------|----------|-----|-----|------|
| **Admin Chat** | `POST /admin/chat/sessions/{id}/stream` | иә | иә | JWT |
| **Telegram бот** | → HTTP арқылы Admin Chat-қа проксилейді | иә | иә | internal token |
| **WhatsApp бот** | → HTTP арқылы Admin Chat-қа проксилейді (`source="whatsapp"`) | иә | иә | internal token |
| **Виджет (жария)** | `POST /widget/chat/session/{id}/stream` | иә | иә | жоқ |
| **Виджет (әкімші панелінде)** | → `widget_instance_id` арқылы Admin Chat-тан өтеді | иә | иә | JWT |

## 1. RAG — білім базасын индекстеу

Оркестратор іске қосылғанда (`modules/knowledge/startup.py:init_wiki_rag()`) `WikiRAGService` жасалады:

```
WikiRAGService(Path("wiki-pages"))
  │
  ├─ wiki-pages/ ішіндегі барлық *.md оқу (_* басқа)
  ├─ ## және ### тақырыптары бойынша бөлу → WikiSection (тақырып + мәтін)
  ├─ < 50 таңбалы секцияларды сүзу
  ├─ Стеммингпен токенизация (snowball: орыс + ағылшын)
  ├─ Релеванттылықты күшейту үшін тақырып 4x қайталанады
  └─ BM25 индексін құру (doc_freqs, avg_dl)
```

### Эмбеддинг провайдерлері (деңгейлік жүйе)

Іске қосылғанда автоматты түрде, ең жақсыдан нашарға қарай таңдалады:

| Басымдық | Провайдер | Шарт | Өлшемділік |
|-----------|-----------|---------|-------------|
| 1 | `LocalEmbeddingProvider` | `DEPLOYMENT_MODE=full` + `sentence-transformers` орнатылған | 384 |
| 2 | `GeminiEmbeddingProvider` | Gemini API-кілті қолжетімді | 768 |
| 2 | `OpenAIEmbeddingProvider` | OpenAI-compatible API-кілті қолжетімді | модельге байланысты |
| 3 | жоқ (тек BM25) | жоғарыдағылардың ешқайсысы жоқ | — |

Эмбеддингтер провайдер/модель фингерпринтімен бірге `data/wiki_embeddings.json` ішінде кэштеледі.

### Іздеу: `WikiRAGService.retrieve()`

```
retrieve(query, top_k=3, max_chars=2500)          # әдепкі мәндер; чат top_k=7, max_chars=4000 мәндерімен шақырады
  │
  ├─ 1. Embedding search (cosine similarity > 0.3) — провайдер қолжетімді болса
  ├─ 2. BM25 Okapi-ге фолбэк (k1=1.5, b=0.75, min_score=0.3)
  │    (+ VECTOR_SEARCH_URL берілсе, Vector Search — [[Vector-Search]] қараңыз)
  └─ 3. Нәтижені пішімдеу:
       "[Документация по теме:]\n\n## Title (source_file)\nbody..."
```

Нәтиже — markdown жолы, ол **жүйелік промптқа қосып жазылады** (бөлек хабар ретінде емес).

## 2. FAQ — жылдам тексеру

FAQ іске қосылғанда ДҚ-дан жүктеледі (`FAQService.get_all()` / `async_faq_manager` синглтоны), `/admin/faq` арқылы өзгергенде қайта жүктеледі.

### Сәйкестендіру алгоритмі

Барлық LLM-сервистерде бірдей (`CloudLLMService`, `VLLMLLMService`, `LLMService`):

```
_check_faq(user_message):
  │
  ├─ Нормализация: lower().strip().rstrip("?!.,")
  ├─ 1. Exact match — кілтпен дәл сәйкестік
  ├─ 2. Partial match — екі жақты ішкі жол (key in query НЕМЕСЕ query in key)
  └─ 3. Үлгілер: {current_time}, {current_date}, {day_of_week} жауапқа қойылады
```

### FAQ қашан тексеріледі

- **`generate_response()` / `generate_response_stream()`** — әрқашан тексеріледі
- **`generate_response_from_messages()`** — тек `len(user_messages) == 1` болғанда (сессиядағы бірінші хабар)
- Егер FAQ іске қосылса — **LLM шақырылмайды**, жауап бірден қайтарылады

## 3. Admin Chat — толық пайплайн

Эндпоинт: `POST /admin/chat/sessions/{id}/stream` (`modules/chat/router.py` → `modules/chat/facade.py`)

```
Пайдаланушы хабары
  │
  ├─ 1. LLM-сервисті анықтау
  │     llm_override (per-request) > widget_instance config > container.llm_service (жаһандық)
  │
  ├─ 2. User message-ті ДҚ-ға сақтау
  │     ChatService.add_message(session_id, "user", content)
  │
  ├─ 3. Жүйелік промпт
  │     Оверрайд > сессия/инстанс промпты > персона > platform-agent.md (клиенттік арналар үшін емес) > llm.get_system_prompt()
  │
  ├─ 4. RAG-инъекция
  │     wiki_rag.retrieve(query, top_k=7, max_chars=4000) → жүйелік промптқа қосып жазылады
  │     (провайдер құралдарды қолдаса — модель knowledge_search-ті өзі шақырады, [[Agentic-RAG]] қараңыз)
  │
  ├─ 5. LLM үшін хабарларды жинау
  │     get_messages_for_llm(session_id, system_prompt) →
  │     [{"role":"system","content":"промпт + RAG"}, user1, assistant1, user2, ...]
  │     (тек is_active=True хабарлар — тармақталуды ескереді)
  │
  ├─ 6. FAQ-тексеру (LLM-сервис ішінде)
  │     Тек бірінші хабар үшін → сәйкес келсе, LLM шақырылмайды
  │
  ├─ 7. LLM-шақыру
  │     generate_response_from_messages(messages, stream=True)
  │     └─ CloudLLMService → провайдер:
  │           GeminiProvider (SDK) / OpenAICompatibleProvider (httpx → /chat/completions)
  │
  ├─ 8. SSE стрим
  │     user_message → chunk* → assistant_message → [DONE]
  │
  └─ 9. Жауапты ДҚ-ға сақтау
        ChatService.add_message(session_id, "assistant", full_text)
```

### Жүйелік промптты жинау (қорытынды)

LLM көретін соңғы жүйелік промпт қабат-қабат жиналады:

```
┌─────────────────────────────────────────────────┐
│ Базалық промпт                                  │
│   llm_override.system_prompt / виджет           │
│   НЕМЕСЕ сессия/инстанс system_prompt           │
│   НЕМЕСЕ persona prompt (байланған персона)     │
│   НЕМЕСЕ prompts/platform-agent.md              │
│       (виджет, Telegram, WhatsApp-тан басқа)    │
│   НЕМЕСЕ llm.get_system_prompt()                │
├─────────────────────────────────────────────────┤
│ + RAG-контекст (табылса)                        │
│   --- КОНТЕКСТ ИЗ БАЗЫ ЗНАНИЙ ... ---           │
│   [Документация по теме:]                       │
│   ## Секция тақырыбы (дереккөз.md)              │
│   Релевантты секцияның мазмұны...               │
│   ## Тағы секция (басқа_дереккөз.md)            │
│   ...                                           │
└─────────────────────────────────────────────────┘
```

## 4. Telegram бот — оркестратор арқылы проксилеу

Telegram бот **бөлек процесс** (aiogram) ретінде жұмыс істейді, оркестраторға HTTP арқылы жүгінеді.

### Хабардың толық жолы

```
Telegram-дағы хабар
  │
  ├─ 1. aiogram handler: on_text_message()                    [handlers/messages.py]
  │     Сериализация үшін per-user lock
  │
  ├─ 2. Сессия
  │     session_store.get_or_create(user_id)                  [services/session_store.py]
  │     └─ conversation_id = "tg-{user_id}-{uuid[:8]}"
  │     └─ system_prompt BotConfig (ДҚ) немесе TelegramSettings (env) ішінен
  │     session.append_message("user", text)
  │
  ├─ 3. LLM Router                                           [services/llm_router.py]
  │     llm_router.chat_stream(messages, session_id)
  │     │
  │     ├─ _ensure_session()
  │     │   POST /admin/chat/sessions → жоқ болса, оркестраторда сессия жасайды
  │     │
  │     └─ POST /admin/chat/sessions/{id}/stream
  │         body: { content, llm_override: { llm_backend, system_prompt } }
  │         │
  │         └─ *** Admin Chat толық пайплайны: RAG → FAQ → LLM ***
  │
  ├─ 4. Стримді рендерлеу                                    [services/stream_renderer.py]
  │     render_stream(bot, chat_id, stream)
  │     ├─ Placeholder: ⏳
  │     ├─ Хабарды біртіндеп өңдеу (интервал/ең аз таңба саны бойынша)
  │     ├─ TelegramRetryAfter өңдеу (rate limit)
  │     └─ > 4096 таңба болса, бірнеше хабарға бөлу
  │
  └─ 5. session.append_message("assistant", full_text)
```

### ТТ генерациясы (Claude)

Тапсырысты есептеуге арналған бөлек flow — FSM арқылы 6 қадамнан тұратын quiz (`handlers/tz.py`):

```
Quiz: жоба түрі → сипаттама → бизнес-мақсат → фичалар → мерзімдер → бюджет
  │
  └─ llm_router.generate_tz(TZ_SYSTEM_PROMPT, user_text)
       └─ backend = LLMBackend.CLAUDE → "cloud:claude-bridge-..."
            └─ POST /admin/chat/sessions/{id}/stream (llm_override → Claude)
```

## 5. Виджет — екі режим

### Жария виджет (авторизациясыз)

Эндпоинт: `POST /widget/chat/session/{id}/stream` (`modules/channels/widget/router_public.py`)

```
Виджеттегі хабар
  │
  ├─ Валидация: session.source == "widget"
  ├─ Виджет-инстанс конфигінен LLM (widget.llm_backend)
  ├─ Per-instance rate limit (rate_limit_count / rate_limit_hours)
  ├─ Виджет конфигінен жүйелік промпт
  ├─ Виджет коллекциялары бойынша RAG (+ web_search) — Admin Chat-тағыдай, ортақ chat facade арқылы
  ├─ FAQ → LLM → SSE стрим
  └─ ДҚ-ға сақтау
```

### Әкімші панеліндегі виджет (JWT бар)

Егер виджет әкімші панелінің ішінде ашылса, JS-виджет JWT-ны `localStorage('admin_token')` ішінен алып, сұрауды `widget_instance_id` арқылы **Admin Chat** эндпоинті арқылы жібереді:

```
POST /admin/chat/sessions/{id}/stream
  body: { content, widget_instance_id: "..." }
  │
  └─ Толық пайплайн: RAG + FAQ + LLM (виджет баптауларымен)
```

### Сессиялардың тұрақтылығы (Replain-style)

Виджет беттер арасында ауысқанда тарихты сақтайды:
- Session ID cookie-де (`SameSite=None; Secure`, 30 күн) + `localStorage` (фолбэк) ішінде сақталады
- Бет жүктелгенде: `preloadHistory()` → `GET /widget/chat/session/{id}`
- Open/closed күйі — `sessionStorage` ішінде (навигация кезінде автоматты ашылу)

## 6. LLM-сервистер

Бірыңғай интерфейсі бар үш іске асыру (`generate_response_from_messages()`):

| Сервис | Файл | Қашан пайдаланылады |
|--------|------|--------------------|
| `CloudLLMService` | `cloud_llm_service.py` | `LLM_BACKEND=cloud:*` (cloud mode-та негізгі) |
| `VLLMLLMService` | `vllm_llm_service.py` | `LLM_BACKEND=vllm` (жергілікті GPU) |
| `LLMService` | `llm_service.py` | legacy (deprecated, `LLM_BACKEND=gemini`) |

### CloudLLMService — провайдерлер фабрикасы

```
CloudLLMService
  │
  ├─ GeminiProvider          — google-generativeai SDK
  │   └─ Түрлендіреді: system→system_instruction, assistant→"model" role
  │
  └─ OpenAICompatibleProvider — httpx → /chat/completions
      └─ Қамтиды: OpenAI, Claude, DeepSeek, Kimi, OpenRouter, claude_bridge, llama.cpp, Strata, Custom
      └─ claude_bridge: read timeout 300s, max_tokens 4096 (vs 60s/512 default)
```

### VLLMLLMService — персоналар

Персоналар жүйесі (Анна, Марина) бар жергілікті vLLM. Хабарларда system prompt болмаса — ағымдағы персонаның промптын қояды. Генерация параметрлеріне `repetition_penalty` қосады.

## 7. Жиынтық диаграмма

```
                    ┌─────────────┐     ┌──────────────┐     ┌──────────────┐
                    │ Admin Panel │     │ Telegram Bot │     │  Widget JS   │
                    │  (Vue 3)    │     │  (aiogram)   │     │  (iframe)    │
                    └──────┬──────┘     └──────┬───────┘     └──────┬───────┘
                           │                   │                    │
                           │           llm_override               JWT бар ма?
                           │           бар HTTP POST             ├─ иә → Admin endpoint
                           │                   │                 └─ жоқ → Widget endpoint
                           ▼                   ▼                    ▼
              ┌────────────────────────────────────────────────────────────┐
              │                    Оркестратор (FastAPI :8002)             │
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
              │     (Gemini, OpenAI,        (vLLM + персоналар)         │
              │      Claude, etc.)                                      │
              └─────────────────────────────────────────────────────────┘
```
