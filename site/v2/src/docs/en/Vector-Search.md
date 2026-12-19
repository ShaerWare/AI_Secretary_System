<!--
source: 193418625697
name: Vector Search
description: A local semantic search microservice for text documents: chunking, multilingual embeddings and ChromaDB storage, with no external APIs.
-->
# Vector Search

A microservice for semantic search over text documents. It runs fully locally — no external APIs.

## Screenshot

<!-- Insert a Swagger UI screenshot -->
![Vector Search](images/vector-search.png)

## Concept

**Vector Search** is a separate HTTP microservice that:

- **Takes text** → splits it into chunks → turns them into numeric vectors (embeddings)
- **Stores vectors** in ChromaDB (persistent, on disk)
- **Searches by meaning** — cosine similarity between the query and the stored documents
- **Is multilingual** — Russian, English, Kazakh and 50+ languages (model `paraphrase-multilingual-mpnet-base-v2`)
- **Is self-contained** — all computation is local, no external services

### Why you need it

| Task | How it helps |
|--------|-----------|
| **RAG** | Indexing documentation/FAQ, finding relevant context for the LLM |
| **Product catalog** | Searching product descriptions "by meaning" (not by keywords) |
| **Deduplication** | Detecting paraphrases and duplicates (similarity > 0.85) |
| **Classification** | Comparing new text with reference categories |

## How it works

### Upload process (Upsert)

```
Document text
     │
     ▼
┌──────────┐     ┌──────────┐     ┌──────────┐
│ Chunker  │────►│ Embedder │────►│ ChromaDB │
│ (split   │     │ (vectors │     │ (storage │
│ in parts)│     │  768-dim) │     │ on disk) │
└──────────┘     └──────────┘     └──────────┘
```

1. The text is split into chunks (500 characters with an overlap of 50 by default)
2. Each chunk is turned into a vector of 768 numbers
3. The vector + metadata are saved in ChromaDB (one ChromaDB collection per `group`)
4. The record ID is computed from the `doc_id`, the chunk number and the text — a repeated upsert of the same text overwrites the record

### Search process (Search)

```
"search query"
     │
     ▼
┌──────────┐     ┌──────────┐     Results
│ Embedder │────►│ ChromaDB │────► (top-N by
│ (query   │     │ (cosine  │     similarity)
│ vector)  │     │ search)  │
└──────────┘     └──────────┘
```

1. The query is turned into a vector
2. ChromaDB finds the nearest vectors (cosine similarity)
3. Filtering by `min_similarity`, `doc_id`, `group`
4. Returning up to `limit` results

### Chunking (splitting text)

| Step | Description |
|-----|----------|
| **Chunk assembly** | The text is cut into pieces of `chunk_size` characters (500 by default) |
| **Overlap** | The last `chunk_overlap` characters (50 by default) are repeated at the start of the next chunk |
| **No splitting** | If the text is shorter than `chunk_size`, it is saved as a single record |

## API

**Base URL:** `http://localhost:8003` (Docker profile `vector-search`)
**Swagger UI:** `/docs`
**Auth:** header `Authorization: Bearer <VECTOR_SEARCH_TOKEN>` (except `/health`; if `VECTOR_SEARCH_TOKEN` is empty, authorization is off)

### Uploading data

| Method | Path | Description |
|-------|------|----------|
| `POST` | `/upsert` | Upload text (auto-chunking + embedding) |
| `POST` | `/upsert-batch` | Upload many short texts in one call (no chunking, one record per text) |

**Request body:**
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

- `doc_id` (optional) — document identifier; you can filter and delete by it
- `group` (optional, `default` by default) — the group; search runs within one group
- `chunk_size` (optional) — chunk size in characters (500 by default)
- `chunk_overlap` (optional) — chunk overlap (50 by default)

**Response:** `{"status": "ok", "record_ids": ["...", "..."], "chunks": 2}`

**`/upsert-batch` body:** `{"group": "products", "items": [{"text": "...", "doc_id": "...", "metadata": {}}]}`

### Search

| Method | Path | Description |
|-------|------|----------|
| `POST` | `/search` | Semantic search by meaning |
| `POST` | `/compare` | Compare text with a specific record |

**`/search` body:**
```json
{
  "text": "поисковый запрос",
  "doc_id": "optional",
  "group": "default",
  "min_similarity": 0.3,
  "limit": 5
}
```

**Response:**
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

**`/compare` body:**
```json
{
  "text": "текст для сравнения",
  "record_id": "uuid конкретной записи"
}
```

**Response:** `{"similarity": 0.87, "record_id": "..."}`

### Reading data

| Method | Path | Description |
|-------|------|----------|
| `GET` | `/count` | Number of records in a group (query params: `group?`) |
| `GET` | `/ids` | List of record IDs (query params: `doc_id?`, `group?`) |
| `GET` | `/records` | Records with text and metadata (query params: `doc_id?`, `group?`, `limit?`) |

### Deleting

| Method | Path | Description |
|-------|------|----------|
| `POST` | `/delete/record` | Delete one record (`{"record_id": "..."}`) |
| `POST` | `/delete/document` | Delete all chunks of a document (`{"doc_id": "...", "group": "..."}`) |
| `POST` | `/delete/group` | Delete the whole group (`{"group": "..."}`) |
| `POST` | `/clear` | Clear everything |

### Health

| Method | Path | Auth | Description |
|-------|------|------|----------|
| `GET` | `/health` | No | `{"status": "ok", "model": "paraphrase-multilingual-mpnet-base-v2", "dims": 768, "collections": 3}` |

## Deployment

The microservice is part of the repository (`services/vector-search/`, a single file `main.py`) and runs as a Docker profile — see the [Docker Compose](#docker-compose) section below.

| Variable | Default | Description |
|------------|--------------|----------|
| `VECTOR_SEARCH_TOKEN` | empty | Bearer token; empty — no authorization |
| `VECTOR_SEARCH_MODEL` | `paraphrase-multilingual-mpnet-base-v2` | sentence-transformers model |
| `VECTOR_SEARCH_DATA_DIR` | `./data` | ChromaDB data directory |

The model is downloaded when the image is built, so changes to `main.py` require a rebuild: `docker compose --profile vector-search build vector-search`.

## Stack

| Component | Technology |
|-----------|-----------|
| **Language** | Python 3.11 |
| **Framework** | FastAPI + Uvicorn |
| **Embeddings** | sentence-transformers (paraphrase-multilingual-mpnet-base-v2, 768d) |
| **Vector DB** | ChromaDB (persistent, cosine similarity) |
| **Configuration** | environment variables |
| **RAM usage** | ~1.1GB (model + ChromaDB) |

## Usage examples

### From curl

```bash
AUTH="Authorization: Bearer YOUR_KEY"
URL="http://localhost:8003"

# Upload a document
curl -X POST $URL/upsert \
  -H "$AUTH" -H "Content-Type: application/json" \
  -d '{"text": "Текст документа...", "doc_id": "doc-1", "group": "knowledge"}'

# Search by meaning
curl -X POST $URL/search \
  -H "$AUTH" -H "Content-Type: application/json" \
  -d '{"text": "запрос", "group": "knowledge", "min_similarity": 0.4}'

# Number of records in a group
curl "$URL/count?group=knowledge" -H "$AUTH"

# Delete a document
curl -X POST $URL/delete/document \
  -H "$AUTH" -H "Content-Type: application/json" \
  -d '{"doc_id": "doc-1", "group": "knowledge"}'
```

### Integration with Sekretar24 (RAG)

Starting with PR #637, Vector Search is **automatically integrated** into WikiRAGService as a parallel search engine.

#### Architecture

```
WikiRAGService.search_async() / retrieve_async()
      │
      ├── BM25 (always, sync → asyncio.to_thread)
      ├── Embeddings (Local/Gemini/OpenAI, sync → asyncio.to_thread; not built if VECTOR_SEARCH_URL is set)
      └── Vector Search (async HTTP → microservice)
      │
      └── asyncio.gather → Merge + Deduplicate → Top-K results
```

#### Enabling

1. Set the environment variables:
   ```bash
   VECTOR_SEARCH_URL=http://localhost:8003  # or http://ai-secretary-vector-search:8000 in Docker
   VECTOR_SEARCH_TOKEN=your_secret_token    # optional
   ```

2. Start the microservice:
   ```bash
   docker compose --profile vector-search up -d
   ```

3. Restart the orchestrator — the client initializes automatically.

4. Sync the data:
   ```bash
   curl -X POST http://localhost:8002/admin/wiki-rag/vector-search/sync \
     -H "Authorization: Bearer YOUR_JWT"
   ```

#### Automatic sync

- **On startup** — the `vector-search-sync` background task loads all sections from WikiRAG
- **On update** — the `DatasetSynced` event triggers an incremental sync
- **On collection deletion** — the group in Vector Search is deleted automatically

#### Admin API

| Method | Path | Description |
|-------|------|----------|
| `GET` | `/admin/wiki-rag/vector-search/status` | Health + connection statistics |
| `POST` | `/admin/wiki-rag/vector-search/sync` | Manual full sync |

#### Health Check

The `/health` response gets a `vector_search` section:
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

### Using the API directly (without the integration)

```python
import httpx

VECTOR_URL = "http://localhost:8003"
AUTH = {"Authorization": "Bearer YOUR_KEY"}

# 1. Index wiki pages
for page in wiki_pages:
    httpx.post(f"{VECTOR_URL}/upsert", headers=AUTH, json={
        "text": page.content,
        "doc_id": page.filename,
        "group": "wiki",
    })

# 2. Find context for the user's question
results = httpx.post(f"{VECTOR_URL}/search", headers=AUTH, json={
    "text": user_question,
    "group": "wiki",
    "min_similarity": 0.4,
    "limit": 5,
}).json()

# 3. Insert it into the LLM prompt
context = "\n\n".join(r["text"] for r in results["results"])
prompt = f"Context:\n{context}\n\nQuestion: {user_question}"
```

## Docker Compose

The microservice is available as a Docker profile:

```bash
docker compose --profile vector-search up -d   # Start
docker compose --profile vector-search logs -f  # Logs
docker compose --profile vector-search down     # Stop
```

The `vector-search` service listens on port **8003** (mapping `8003:8000`). ChromaDB data is stored in the `vector_search_data` volume.

---

**See also:** [[Wiki-RAG]], [[Cloud-LLM-Providers]], [[Architecture]]
