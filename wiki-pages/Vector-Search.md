# Vector Search (Векторный поиск)

Микросервис семантического поиска по текстовым документам. Работает полностью локально — без внешних API.

## Скриншот

<!-- Вставьте скриншот Swagger UI -->
![Vector Search](images/vector-search.png)

## Концепция

**Vector Search** — отдельный HTTP-микросервис, который:

- **Принимает текст** → разбивает на чанки → превращает в числовые векторы (embeddings)
- **Хранит векторы** в ChromaDB (persistent, на диске)
- **Ищет по смыслу** — cosine similarity между запросом и сохранёнными документами
- **Мультиязычный** — русский, английский, казахский и 50+ языков (модель `paraphrase-multilingual-mpnet-base-v2`)
- **Самодостаточный** — все вычисления локальные, без внешних сервисов

### Зачем нужен

| Задача | Как решает |
|--------|-----------|
| **RAG** | Индексация документации/FAQ, поиск релевантного контекста для LLM |
| **Каталог товаров** | Поиск по описаниям товаров «по смыслу» (а не по ключевым словам) |
| **Дедупликация** | Обнаружение перефразов и дубликатов (similarity > 0.85) |
| **Классификация** | Сравнение нового текста с эталонными категориями |

## Как это работает

### Процесс загрузки (Upsert)

```
Текст документа
     │
     ▼
┌──────────┐     ┌──────────┐     ┌──────────┐
│ Chunker  │────►│ Embedder │────►│ ChromaDB │
│ (разбивка│     │ (векторы │     │ (хранение│
│ на части)│     │  768-dim) │     │ на диске)│
└──────────┘     └──────────┘     └──────────┘
```

1. Текст разбивается на чанки (по умолчанию 500 символов с перекрытием 50)
2. Каждый чанк превращается в вектор из 768 чисел
3. Вектор + метаданные сохраняются в ChromaDB (одна коллекция ChromaDB на `group`)
4. ID записи вычисляется из `doc_id`, номера чанка и текста — повторный upsert того же текста перезаписывает запись

### Процесс поиска (Search)

```
"поисковый запрос"
     │
     ▼
┌──────────┐     ┌──────────┐     Результаты
│ Embedder │────►│ ChromaDB │────► (top-N по
│ (вектор  │     │ (cosine  │     similarity)
│ запроса) │     │ поиск)   │
└──────────┘     └──────────┘
```

1. Запрос превращается в вектор
2. ChromaDB находит ближайшие векторы (cosine similarity)
3. Фильтрация по `min_similarity`, `doc_id`, `group`
4. Возврат до `limit` результатов

### Chunking (разбивка текста)

| Шаг | Описание |
|-----|----------|
| **Сборка чанков** | Текст режется на куски по `chunk_size` символов (по умолчанию 500) |
| **Overlap** | Последние `chunk_overlap` символов (по умолчанию 50) повторяются в начале следующего чанка |
| **Без разбивки** | Если текст короче `chunk_size` — сохраняется одной записью |

## API

**Base URL:** `http://localhost:8003` (Docker profile `vector-search`)
**Swagger UI:** `/docs`
**Auth:** заголовок `Authorization: Bearer <VECTOR_SEARCH_TOKEN>` (кроме `/health`; если `VECTOR_SEARCH_TOKEN` пустой — авторизация выключена)

### Загрузка данных

| Метод | Путь | Описание |
|-------|------|----------|
| `POST` | `/upsert` | Загрузить текст (авто-chunking + embedding) |
| `POST` | `/upsert-batch` | Загрузить много коротких текстов за один вызов (без chunking, одна запись на текст) |

**Тело запроса:**
```json
{
  "text": "Текст документа...",
  "doc_id": "catalog-v2",
  "group": "products",
  "chunk_size": 500,
  "chunk_overlap": 50,
  "metadata": {}
}
```

- `doc_id` (опционально) — идентификатор документа, по нему можно фильтровать и удалять
- `group` (опционально, по умолчанию `default`) — группа; поиск идёт внутри одной группы
- `chunk_size` (опционально) — размер чанка в символах (по умолчанию 500)
- `chunk_overlap` (опционально) — перекрытие чанков (по умолчанию 50)

**Ответ:** `{"status": "ok", "record_ids": ["...", "..."], "chunks": 2}`

**Тело `/upsert-batch`:** `{"group": "products", "items": [{"text": "...", "doc_id": "...", "metadata": {}}]}`

### Поиск

| Метод | Путь | Описание |
|-------|------|----------|
| `POST` | `/search` | Семантический поиск по смыслу |
| `POST` | `/compare` | Сравнить текст с конкретной записью |

**Тело `/search`:**
```json
{
  "text": "поисковый запрос",
  "doc_id": "optional",
  "group": "default",
  "min_similarity": 0.3,
  "limit": 5
}
```

**Ответ:**
```json
{
  "results": [
    {
      "record_id": "...",
      "text": "найденный чанк...",
      "similarity": 0.87,
      "metadata": {"doc_id": "catalog-v2", "chunk_index": 0, "chunk_count": 1}
    }
  ],
  "total": 1
}
```

**Тело `/compare`:**
```json
{
  "text": "текст для сравнения",
  "record_id": "uuid конкретной записи"
}
```

**Ответ:** `{"similarity": 0.87, "record_id": "..."}`

### Получение данных

| Метод | Путь | Описание |
|-------|------|----------|
| `GET` | `/count` | Количество записей в группе (query params: `group?`) |
| `GET` | `/ids` | Список ID записей (query params: `doc_id?`, `group?`) |
| `GET` | `/records` | Записи с текстом и метаданными (query params: `doc_id?`, `group?`, `limit?`) |

### Удаление

| Метод | Путь | Описание |
|-------|------|----------|
| `POST` | `/delete/record` | Удалить одну запись (`{"record_id": "..."}`) |
| `POST` | `/delete/document` | Удалить все чанки документа (`{"doc_id": "...", "group": "..."}`) |
| `POST` | `/delete/group` | Удалить всю группу (`{"group": "..."}`) |
| `POST` | `/clear` | Очистить всё |

### Здоровье

| Метод | Путь | Auth | Описание |
|-------|------|------|----------|
| `GET` | `/health` | Нет | `{"status": "ok", "model": "paraphrase-multilingual-mpnet-base-v2", "dims": 768, "collections": 3}` |

## Деплой

Микросервис входит в репозиторий (`services/vector-search/`, один файл `main.py`) и запускается как Docker profile — см. раздел [Docker Compose](#docker-compose) ниже.

| Переменная | По умолчанию | Описание |
|------------|--------------|----------|
| `VECTOR_SEARCH_TOKEN` | пусто | Bearer-токен; пусто — без авторизации |
| `VECTOR_SEARCH_MODEL` | `paraphrase-multilingual-mpnet-base-v2` | Модель sentence-transformers |
| `VECTOR_SEARCH_DATA_DIR` | `./data` | Каталог данных ChromaDB |

Модель скачивается при сборке образа, поэтому изменения `main.py` требуют пересборки: `docker compose --profile vector-search build vector-search`.

## Стек

| Компонент | Технология |
|-----------|-----------|
| **Язык** | Python 3.11 |
| **Фреймворк** | FastAPI + Uvicorn |
| **Embeddings** | sentence-transformers (paraphrase-multilingual-mpnet-base-v2, 768d) |
| **Векторная БД** | ChromaDB (persistent, cosine similarity) |
| **Конфигурация** | переменные окружения |
| **Потребление RAM** | ~1.1GB (модель + ChromaDB) |

## Примеры использования

### Из curl

```bash
AUTH="Authorization: Bearer YOUR_KEY"
URL="http://localhost:8003"

# Загрузить документ
curl -X POST $URL/upsert \
  -H "$AUTH" -H "Content-Type: application/json" \
  -d '{"text": "Текст документа...", "doc_id": "doc-1", "group": "knowledge"}'

# Поиск по смыслу
curl -X POST $URL/search \
  -H "$AUTH" -H "Content-Type: application/json" \
  -d '{"text": "запрос", "group": "knowledge", "min_similarity": 0.4}'

# Количество записей в группе
curl "$URL/count?group=knowledge" -H "$AUTH"

# Удалить документ
curl -X POST $URL/delete/document \
  -H "$AUTH" -H "Content-Type: application/json" \
  -d '{"doc_id": "doc-1", "group": "knowledge"}'
```

### Интеграция с AI Secretary (RAG)

Начиная с PR #637, Vector Search **автоматически интегрирован** в WikiRAGService как параллельный движок поиска.

#### Архитектура

```
WikiRAGService.search_async() / retrieve_async()
      │
      ├── BM25 (всегда, sync → asyncio.to_thread)
      ├── Embeddings (Local/Gemini/OpenAI, sync → asyncio.to_thread; не строятся, если задан VECTOR_SEARCH_URL)
      └── Vector Search (async HTTP → микросервис)
      │
      └── asyncio.gather → Merge + Deduplicate → Top-K results
```

#### Включение

1. Задать переменные окружения:
   ```bash
   VECTOR_SEARCH_URL=http://localhost:8003  # или http://ai-secretary-vector-search:8000 в Docker
   VECTOR_SEARCH_TOKEN=your_secret_token    # опционально
   ```

2. Запустить микросервис:
   ```bash
   docker compose --profile vector-search up -d
   ```

3. Перезапустить orchestrator — клиент инициализируется автоматически.

4. Синхронизировать данные:
   ```bash
   curl -X POST http://localhost:8002/admin/wiki-rag/vector-search/sync \
     -H "Authorization: Bearer YOUR_JWT"
   ```

#### Автоматическая синхронизация

- **При старте** — фоновая задача `vector-search-sync` загружает все секции из WikiRAG
- **При обновлении** — событие `DatasetSynced` триггерит инкрементальную синхронизацию
- **При удалении коллекции** — группа в Vector Search удаляется автоматически

#### Admin API

| Метод | Путь | Описание |
|-------|------|----------|
| `GET` | `/admin/wiki-rag/vector-search/status` | Health + статистика подключения |
| `POST` | `/admin/wiki-rag/vector-search/sync` | Ручная полная синхронизация |

#### Health Check

В ответе `/health` появляется секция `vector_search`:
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

### Прямое использование API (без интеграции)

```python
import httpx

VECTOR_URL = "http://localhost:8003"
AUTH = {"Authorization": "Bearer YOUR_KEY"}

# 1. Индексация wiki-страниц
for page in wiki_pages:
    httpx.post(f"{VECTOR_URL}/upsert", headers=AUTH, json={
        "text": page.content,
        "doc_id": page.filename,
        "group": "wiki",
    })

# 2. Поиск контекста для вопроса пользователя
results = httpx.post(f"{VECTOR_URL}/search", headers=AUTH, json={
    "text": user_question,
    "group": "wiki",
    "min_similarity": 0.4,
    "limit": 5,
}).json()

# 3. Подставить в промпт LLM
context = "\n\n".join(r["text"] for r in results["results"])
prompt = f"Контекст:\n{context}\n\nВопрос: {user_question}"
```

## Docker Compose

Микросервис доступен как Docker profile:

```bash
docker compose --profile vector-search up -d   # Запуск
docker compose --profile vector-search logs -f  # Логи
docker compose --profile vector-search down     # Остановка
```

Сервис `vector-search` слушает на порте **8003** (маппинг `8003:8000`). Данные ChromaDB хранятся в volume `vector_search_data`.

---

**См. также:** [[Wiki-RAG]], [[Cloud-LLM-Providers]], [[Architecture]]
