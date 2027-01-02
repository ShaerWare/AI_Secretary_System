<!--
source: 59f06a59f6b9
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

1. Мәтін чанктарға бөлінеді (әдепкі бойынша 500 таңба, 50 таңба қабаттасумен)
2. Әр чанк 768 саннан тұратын векторға айналады
3. Вектор + метадеректер ChromaDB-ге сақталады (әр `group` үшін бір ChromaDB коллекциясы)
4. Жазба ID-і `doc_id`, чанк нөмірі және мәтін бойынша есептеледі — сол мәтінді қайта upsert жасау жазбаны қайта жазады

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
4. `limit`-ке дейін нәтиже қайтару

### Chunking (мәтінді бөлу)

| Қадам | Сипаттама |
|-----|----------|
| **Чанктарды жинау** | Мәтін `chunk_size` таңбадан бөліктерге кесіледі (әдепкі бойынша 500) |
| **Overlap** | Соңғы `chunk_overlap` таңба (әдепкі бойынша 50) келесі чанктың басында қайталанады |
| **Бөлусіз** | Мәтін `chunk_size`-тан қысқа болса — бір жазба ретінде сақталады |

## API

**Base URL:** `http://localhost:8003` (Docker profile `vector-search`)
**Swagger UI:** `/docs`
**Auth:** `Authorization: Bearer <VECTOR_SEARCH_TOKEN>` тақырыбы (`/health`-тен басқа; `VECTOR_SEARCH_TOKEN` бос болса — авторизация өшірулі)

### Деректерді жүктеу

| Әдіс | Жол | Сипаттама |
|-------|------|----------|
| `POST` | `/upsert` | Мәтінді жүктеу (авто-chunking + embedding) |
| `POST` | `/upsert-batch` | Көп қысқа мәтінді бір шақырумен жүктеу (chunking-сіз, әр мәтінге бір жазба) |

**Сұраныс денесі:**
```json
{
  "text": "Құжат мәтіні...",
  "doc_id": "catalog-v2",
  "group": "products",
  "chunk_size": 500,
  "chunk_overlap": 50,
  "metadata": {}
}
```

- `doc_id` (міндетті емес) — құжат идентификаторы, ол бойынша сүзгілеуге және жоюға болады
- `group` (міндетті емес, әдепкі бойынша `default`) — топ; іздеу бір топ ішінде жүреді
- `chunk_size` (міндетті емес) — чанк көлемі таңбамен (әдепкі бойынша 500)
- `chunk_overlap` (міндетті емес) — чанктардың қабаттасуы (әдепкі бойынша 50)

**Жауап:** `{"status": "ok", "record_ids": ["...", "..."], "chunks": 2}`

**`/upsert-batch` денесі:** `{"group": "products", "items": [{"text": "...", "doc_id": "...", "metadata": {}}]}`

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
  "group": "default",
  "min_similarity": 0.3,
  "limit": 5
}
```

**Жауап:**
```json
{
  "results": [
    {
      "record_id": "...",
      "text": "табылған чанк...",
      "similarity": 0.87,
      "metadata": {"doc_id": "catalog-v2", "chunk_index": 0, "chunk_count": 1}
    }
  ],
  "total": 1
}
```

**`/compare` денесі:**
```json
{
  "text": "салыстыруға арналған мәтін",
  "record_id": "нақты жазбаның uuid-і"
}
```

**Жауап:** `{"similarity": 0.87, "record_id": "..."}`

### Деректерді алу

| Әдіс | Жол | Сипаттама |
|-------|------|----------|
| `GET` | `/count` | Топтағы жазбалар саны (query params: `group?`) |
| `GET` | `/ids` | Жазбалар ID тізімі (query params: `doc_id?`, `group?`) |
| `GET` | `/records` | Мәтіні мен метадеректері бар жазбалар (query params: `doc_id?`, `group?`, `limit?`) |

### Жою

| Әдіс | Жол | Сипаттама |
|-------|------|----------|
| `POST` | `/delete/record` | Бір жазбаны жою (`{"record_id": "..."}`) |
| `POST` | `/delete/document` | Құжаттың барлық чанктарын жою (`{"doc_id": "...", "group": "..."}`) |
| `POST` | `/delete/group` | Бүкіл топты жою (`{"group": "..."}`) |
| `POST` | `/clear` | Барлығын тазалау |

### Денсаулық

| Әдіс | Жол | Auth | Сипаттама |
|-------|------|------|----------|
| `GET` | `/health` | Жоқ | `{"status": "ok", "model": "paraphrase-multilingual-mpnet-base-v2", "dims": 768, "collections": 3}` |

## Деплой

Микросервис репозиторийге кіреді (`services/vector-search/`, бір `main.py` файлы) және Docker profile ретінде іске қосылады — төмендегі [Docker Compose](#docker-compose) бөлімін қараңыз.

| Айнымалы | Әдепкі | Сипаттама |
|------------|--------------|----------|
| `VECTOR_SEARCH_TOKEN` | бос | Bearer-токен; бос — авторизациясыз |
| `VECTOR_SEARCH_MODEL` | `paraphrase-multilingual-mpnet-base-v2` | sentence-transformers моделі |
| `VECTOR_SEARCH_DATA_DIR` | `./data` | ChromaDB деректерінің каталогы |

Модель образды жинау кезінде жүктеледі, сондықтан `main.py` өзгерістері қайта жинауды талап етеді: `docker compose --profile vector-search build vector-search`.

## Стек

| Компонент | Технология |
|-----------|-----------|
| **Тіл** | Python 3.11 |
| **Фреймворк** | FastAPI + Uvicorn |
| **Embeddings** | sentence-transformers (paraphrase-multilingual-mpnet-base-v2, 768d) |
| **Векторлық ДҚ** | ChromaDB (persistent, cosine similarity) |
| **Конфигурация** | орта айнымалылары |
| **RAM тұтынуы** | ~1.1GB (модель + ChromaDB) |

## Пайдалану мысалдары

### curl арқылы

```bash
AUTH="Authorization: Bearer YOUR_KEY"
URL="http://localhost:8003"

# Құжатты жүктеу
curl -X POST $URL/upsert \
  -H "$AUTH" -H "Content-Type: application/json" \
  -d '{"text": "Құжат мәтіні...", "doc_id": "doc-1", "group": "knowledge"}'

# Мағынасы бойынша іздеу
curl -X POST $URL/search \
  -H "$AUTH" -H "Content-Type: application/json" \
  -d '{"text": "сұраныс", "group": "knowledge", "min_similarity": 0.4}'

# Топтағы жазбалар саны
curl "$URL/count?group=knowledge" -H "$AUTH"

# Құжатты жою
curl -X POST $URL/delete/document \
  -H "$AUTH" -H "Content-Type: application/json" \
  -d '{"doc_id": "doc-1", "group": "knowledge"}'
```

### Секретарь24-пен интеграция (RAG)

PR #637-ден бастап Vector Search WikiRAGService-ке параллель іздеу қозғалтқышы ретінде **автоматты түрде біріктірілген**.

#### Архитектура

```
WikiRAGService.search_async() / retrieve_async()
      │
      ├── BM25 (әрқашан, sync → asyncio.to_thread)
      ├── Embeddings (кірістірілген модель, sync → asyncio.to_thread; VECTOR_SEARCH_URL берілсе, құрылмайды)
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
