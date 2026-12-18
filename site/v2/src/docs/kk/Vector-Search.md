<!--
source: 55a7756ca6a6
name: Векторлық іздеу
description: Мәтіндік құжаттар бойынша семантикалық іздеу микросервисі: ChromaDB, көптілді embeddings, сыртқы API-сыз толығымен жергілікті жұмыс.
-->

# Векторлық іздеу

Мәтіндік құжаттар бойынша семантикалық іздеу микросервисі. Толығымен жергілікті жұмыс істейді — сыртқы API-сыз.

## Скриншот

<!-- Swagger UI скриншотын қойыңыз -->
![Vector Search](images/vector-search.png)

## Тұжырымдама

**Vector Search** — жеке HTTP-микросервис, ол:

- **Мәтінді қабылдайды** → чанктарға бөледі → сандық векторларға (embeddings) айналдырады
- **Векторларды** ChromaDB-де **сақтайды** (persistent, дискіде)
- **Мағынасы бойынша іздейді** — сұраныс пен сақталған құжаттар арасындағы cosine similarity
- **Көптілді** — орыс, ағылшын, қазақ және 50-ден астам тіл (`paraphrase-multilingual-mpnet-base-v2` моделі)
- **Дербес** — барлық есептеулер жергілікті, сыртқы сервистерсіз

### Не үшін қажет

| Міндет | Қалай шешеді |
|--------|-----------|
| **RAG** | Құжаттама/FAQ индекстеу, LLM үшін релевантты контекст іздеу |
| **Тауарлар каталогы** | Тауар сипаттамалары бойынша кілт сөздермен емес, «мағынасы бойынша» іздеу |
| **Дедупликация** | Перифраздар мен телнұсқаларды анықтау (similarity > 0.85) |
| **Жіктеу** | Жаңа мәтінді эталондық санаттармен салыстыру |

## Бұл қалай жұмыс істейді

### Жүктеу процесі (Upsert)

```
Құжат мәтіні
     │
     ▼
┌──────────┐     ┌──────────┐     ┌──────────┐
│ Chunker  │────►│ Embedder │────►│ ChromaDB │
│ (бөліктер│     │ (векторлар│    │ (дискіде │
│ге бөлу)  │     │  768-dim) │     │ сақтау)  │
└──────────┘     └──────────┘     └──────────┘
```

1. Мәтін қалыпқа келтіріліп, чанктарға бөлінеді (~2000 таңба)
2. Әр чанк 768 саннан тұратын векторға айналады
3. Вектор + метадеректер ChromaDB-ге сақталады
4. Сол `doc_id`-мен қайта upsert жасағанда ескі чанктар ауыстырылады

### Іздеу процесі (Search)

```
"іздеу сұранысы"
     │
     ▼
┌──────────┐     ┌──────────┐     Нәтижелер
│ Embedder │────►│ ChromaDB │────► (similarity
│ (сұраныс │     │ (cosine  │     бойынша top-N)
│ векторы) │     │ іздеу)   │
└──────────┘     └──────────┘
```

1. Сұраныс векторға айналады
2. ChromaDB ең жақын векторларды табады (cosine similarity)
3. `min_similarity`, `doc_id`, `group` бойынша сүзгілеу
4. Беттеу және нәтижелерді қайтару

### Chunking (мәтінді бөлу)

| Қадам | Сипаттама |
|-----|----------|
| **Қалыпқа келтіру** | Артық бос орындар мен жол ауыстыруларды алып тастайды |
| **Құрылымдық бөлу** | Тақырыптар (`#`), абзацтар (`\n\n`), сөйлемдер (`.!?`) бойынша |
| **Чанктарды жинау** | Блоктарды `chunk_size` таңбаға дейін жинайды (әдепкі бойынша 2000) |
| **Overlap 15%** | Алдыңғы чанктың соңы келесісінің басында қайталанады |
| **Word-safe** | Сөзді ешқашан ортасынан үзбейді |

## API

**Base URL:** `https://ai-sekretar24.ru/vector-search`
**Swagger UI:** [/vector-search/docs](https://ai-sekretar24.ru/vector-search/docs)
**Auth:** `Authorization: Bearer <AUTH_KEY>` тақырыбы (`/health`-тен басқа)

### Деректерді жүктеу

| Әдіс | Жол | Сипаттама |
|-------|------|----------|
| `POST` | `/upsert` | Мәтінді жүктеу (авто-chunking + embedding) |

**Сұраныс денесі:**
```json
{
  "text": "Құжат мәтіні...",
  "doc_id": "catalog-v2",
  "group": "products",
  "chunk_size": 2000
}
```

- `doc_id` (міндетті емес) — сол ID-мен қайта upsert жасағанда ескі чанктар ауыстырылады
- `group` (міндетті емес) — іздеу кезінде сүзгілеуге арналған топтастыру
- `chunk_size` (міндетті емес) — чанк көлемі таңбамен (әдепкі бойынша 2000)

**Жауап:** `{"ids": ["uuid1", "uuid2", ...]}`

### Іздеу

| Әдіс | Жол | Сипаттама |
|-------|------|----------|
| `POST` | `/search` | Мағынасы бойынша семантикалық іздеу |
| `POST` | `/compare` | Мәтінді нақты жазбамен салыстыру |

**`/search` денесі:**
```json
{
  "text": "іздеу сұранысы",
  "doc_id": "optional",
  "group": "optional",
  "min_similarity": 0.5,
  "limit": 10,
  "page": 1
}
```

**Жауап:**
```json
{
  "items": [
    {
      "id": "uuid",
      "text": "табылған чанк...",
      "doc_id": "catalog-v2",
      "group": "products",
      "chunk_index": 0,
      "similarity": 0.87
    }
  ],
  "total": 5,
  "page": 1,
  "limit": 10
}
```

**`/compare` денесі:**
```json
{
  "text": "салыстыруға арналған мәтін",
  "record_id": "нақты жазбаның uuid-і"
}
```

**Жауап:** `{"similarity": 0.87}`

### Деректерді алу

| Әдіс | Жол | Сипаттама |
|-------|------|----------|
| `GET` | `/count` | Жазбалар саны (query params: `text?`, `doc_id?`, `group?`, `min_similarity?`) |
| `GET` | `/ids` | Жазбалар ID тізімі (query params: `doc_id?`, `group?`) |
| `GET` | `/records` | Беттелген тізім (query params: `doc_id?`, `group?`, `limit?`, `page?`) |

### Жою

| Әдіс | Жол | Сипаттама |
|-------|------|----------|
| `DELETE` | `/record/{id}` | Бір жазбаны жою |
| `DELETE` | `/document/{doc_id}` | Құжаттың барлық чанктарын жою |
| `DELETE` | `/group/{group}` | Топтың барлық жазбаларын жою |
| `DELETE` | `/clear` | Барлығын тазалау |

### Денсаулық

| Әдіс | Жол | Auth | Сипаттама |
|-------|------|------|----------|
| `GET` | `/health` | Жоқ | `{"status": "ok", "model": "paraphrase-multilingual-mpnet-base-v2"}` |

## Деплой

**Сервер:** `155.212.231.7` (Секретарь24-пен бірдей VPS)
**Порт:** 8003 (nginx арқылы `/vector-search/` ретінде проксиленеді)
**Systemd:** `vector-search.service`
**Деректер:** `/opt/vector-search/data/chroma/`
**Модель:** `/opt/vector-search/.cache/huggingface/` (~420MB)

### Сервисті басқару

```bash
systemctl status vector-search     # Күйі
systemctl restart vector-search    # Қайта іске қосу
journalctl -u vector-search -f     # Логтар
```

### Сервердегі құрылым

```
/opt/vector-search/
├── app/                    # Бастапқы код
│   ├── main.py             # FastAPI + роуттар
│   ├── auth.py             # Bearer token
│   ├── chunker.py          # Мәтінді бөлу
│   ├── embedder.py         # sentence-transformers
│   ├── storage.py          # ChromaDB қабықшасы
│   └── config.py           # Баптаулар (.env)
├── tests/                  # Тесттер (pytest)
├── data/chroma/            # ChromaDB деректері
├── .cache/huggingface/     # Модель кеші
├── venv/                   # Python виртуалды ортасы
└── .env                    # Конфигурация (AUTH_KEY)
```

## Стек

| Компонент | Технология |
|-----------|-----------|
| **Тіл** | Python 3.12 |
| **Фреймворк** | FastAPI + Uvicorn |
| **Embeddings** | sentence-transformers (paraphrase-multilingual-mpnet-base-v2, 768d) |
| **Векторлық ДҚ** | ChromaDB 0.6.x (persistent, cosine similarity) |
| **Конфигурация** | pydantic-settings + .env |
| **RAM тұтынуы** | ~1.1GB (модель + ChromaDB) |

## Пайдалану мысалдары

### curl арқылы

```bash
AUTH="Authorization: Bearer YOUR_KEY"
URL="https://ai-sekretar24.ru/vector-search"

# Құжатты жүктеу
curl -X POST $URL/upsert \
  -H "$AUTH" -H "Content-Type: application/json" \
  -d '{"text": "Құжат мәтіні...", "doc_id": "doc-1", "group": "knowledge"}'

# Мағынасы бойынша іздеу
curl -X POST $URL/search \
  -H "$AUTH" -H "Content-Type: application/json" \
  -d '{"text": "сұраныс", "min_similarity": 0.4}'

# Жазбалар саны
curl "$URL/count" -H "$AUTH"

# Құжатты жою
curl -X DELETE "$URL/document/doc-1" -H "$AUTH"
```

### Секретарь24-пен интеграция (RAG)

PR #637-ден бастап Vector Search WikiRAGService-ке параллель іздеу қозғалтқышы ретінде **автоматты түрде біріктірілген**.

#### Архитектура

```
WikiRAGService.search_async() / retrieve_async()
      │
      ├── BM25 (әрқашан, sync → asyncio.to_thread)
      ├── Embeddings (Local/Gemini/OpenAI, sync → asyncio.to_thread)
      └── Vector Search (async HTTP → микросервис)
      │
      └── asyncio.gather → Merge + Deduplicate → Top-K results
```

#### Қосу

1. Орта айнымалыларын орнатыңыз:
   ```bash
   VECTOR_SEARCH_URL=http://localhost:8003  # немесе Docker-де http://ai-secretary-vector-search:8000
   VECTOR_SEARCH_TOKEN=your_secret_token    # міндетті емес
   ```

2. Микросервисті іске қосыңыз:
   ```bash
   docker compose --profile vector-search up -d
   ```

3. Orchestrator-ды қайта іске қосыңыз — клиент автоматты түрде инициализацияланады.

4. Деректерді синхрондаңыз:
   ```bash
   curl -X POST http://localhost:8002/admin/wiki-rag/vector-search/sync \
     -H "Authorization: Bearer YOUR_JWT"
   ```

#### Автоматты синхрондау

- **Іске қосылғанда** — `vector-search-sync` фондық тапсырмасы WikiRAG-тан барлық секцияларды жүктейді
- **Жаңартылғанда** — `DatasetSynced` оқиғасы инкременттік синхрондауды іске қосады
- **Коллекция жойылғанда** — Vector Search-тегі топ автоматты түрде жойылады

#### Admin API

| Әдіс | Жол | Сипаттама |
|-------|------|----------|
| `GET` | `/admin/wiki-rag/vector-search/status` | Health + қосылым статистикасы |
| `POST` | `/admin/wiki-rag/vector-search/sync` | Қолмен толық синхрондау |

#### Health Check

`/health` жауабында `vector_search` секциясы пайда болады:
```json
{
  "vector_search": {
    "status": "ok",
    "url": "http://localhost:8003",
    "model": "paraphrase-multilingual-mpnet-base-v2",
    "dims": 768,
    "collections": 3
  }
}
```

### API-ды тікелей пайдалану (интеграциясыз)

```python
import httpx

VECTOR_URL = "http://localhost:8003"
AUTH = {"Authorization": "Bearer YOUR_KEY"}

# 1. wiki-беттерді индекстеу
for page in wiki_pages:
    httpx.post(f"{VECTOR_URL}/upsert", headers=AUTH, json={
        "text": page.content,
        "doc_id": page.filename,
        "group": "wiki",
    })

# 2. Пайдаланушы сұрағына контекст іздеу
results = httpx.post(f"{VECTOR_URL}/search", headers=AUTH, json={
    "text": user_question,
    "group": "wiki",
    "min_similarity": 0.4,
    "limit": 5,
}).json()

# 3. LLM промптына қою
context = "\n\n".join(r["text"] for r in results["results"])
prompt = f"Контекст:\n{context}\n\nСұрақ: {user_question}"
```

## Docker Compose

Микросервис Docker profile ретінде қолжетімді:

```bash
docker compose --profile vector-search up -d   # Іске қосу
docker compose --profile vector-search logs -f  # Логтар
docker compose --profile vector-search down     # Тоқтату
```

`vector-search` сервисі **8003** портында тыңдайды (`8003:8000` маппингі). ChromaDB деректері `vector_search_data` volume-інде сақталады.

---

**Сондай-ақ қараңыз:** [[Wiki-RAG]], [[Cloud-LLM-Providers]], [[Architecture]]
