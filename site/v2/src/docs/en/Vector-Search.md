<!--
source: 55a7756ca6a6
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

1. The text is normalized and split into chunks (~2000 characters)
2. Each chunk is turned into a vector of 768 numbers
3. The vector + metadata are saved in ChromaDB
4. On a repeated upsert with the same `doc_id`, the old chunks are replaced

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
4. Pagination and returning the results

### Chunking (splitting text)

| Step | Description |
|-----|----------|
| **Normalization** | Removes extra spaces and line breaks |
| **Structural split** | By headings (`#`), paragraphs (`\n\n`), sentences (`.!?`) |
| **Chunk assembly** | Accumulates blocks up to `chunk_size` characters (2000 by default) |
| **15% overlap** | The end of the previous chunk is repeated at the start of the next one |
| **Word-safe** | Never cuts a word in half |

## API

**Base URL:** `https://ai-sekretar24.ru/vector-search`
**Swagger UI:** [/vector-search/docs](https://ai-sekretar24.ru/vector-search/docs)
**Auth:** header `Authorization: Bearer <AUTH_KEY>` (except `/health`)

### Uploading data

| Method | Path | Description |
|-------|------|----------|
| `POST` | `/upsert` | Upload text (auto-chunking + embedding) |

**Request body:**
```json
{
  "text": "Текст документа...",
  "doc_id": "catalog-v2",
  "group": "products",
  "chunk_size": 2000
}
```

- `doc_id` (optional) — on a repeated upsert with the same ID, the old chunks are replaced
- `group` (optional) — grouping for filtering during search
- `chunk_size` (optional) — chunk size in characters (2000 by default)

**Response:** `{"ids": ["uuid1", "uuid2", ...]}`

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
  "group": "optional",
  "min_similarity": 0.5,
  "limit": 10,
  "page": 1
}
```

**Response:**
```json
{
  "items": [
    {
      "id": "uuid",
      "text": "найденный чанк...",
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

**`/compare` body:**
```json
{
  "text": "текст для сравнения",
  "record_id": "uuid конкретной записи"
}
```

**Response:** `{"similarity": 0.87}`

### Reading data

| Method | Path | Description |
|-------|------|----------|
| `GET` | `/count` | Number of records (query params: `text?`, `doc_id?`, `group?`, `min_similarity?`) |
| `GET` | `/ids` | List of record IDs (query params: `doc_id?`, `group?`) |
| `GET` | `/records` | Paginated list (query params: `doc_id?`, `group?`, `limit?`, `page?`) |

### Deleting

| Method | Path | Description |
|-------|------|----------|
| `DELETE` | `/record/{id}` | Delete one record |
| `DELETE` | `/document/{doc_id}` | Delete all chunks of a document |
| `DELETE` | `/group/{group}` | Delete all records of a group |
| `DELETE` | `/clear` | Clear everything |

### Health

| Method | Path | Auth | Description |
|-------|------|------|----------|
| `GET` | `/health` | No | `{"status": "ok", "model": "paraphrase-multilingual-mpnet-base-v2"}` |

## Deployment

**Server:** `155.212.231.7` (the same VPS as Sekretar24)
**Port:** 8003 (proxied by nginx as `/vector-search/`)
**Systemd:** `vector-search.service`
**Data:** `/opt/vector-search/data/chroma/`
**Model:** `/opt/vector-search/.cache/huggingface/` (~420MB)

### Managing the service

```bash
systemctl status vector-search     # Status
systemctl restart vector-search    # Restart
journalctl -u vector-search -f     # Logs
```

### Layout on the server

```
/opt/vector-search/
├── app/                    # Source code
│   ├── main.py             # FastAPI + routes
│   ├── auth.py             # Bearer token
│   ├── chunker.py          # Text splitting
│   ├── embedder.py         # sentence-transformers
│   ├── storage.py          # ChromaDB wrapper
│   └── config.py           # Settings (.env)
├── tests/                  # Tests (pytest)
├── data/chroma/            # ChromaDB data
├── .cache/huggingface/     # Model cache
├── venv/                   # Python virtual environment
└── .env                    # Configuration (AUTH_KEY)
```

## Stack

| Component | Technology |
|-----------|-----------|
| **Language** | Python 3.12 |
| **Framework** | FastAPI + Uvicorn |
| **Embeddings** | sentence-transformers (paraphrase-multilingual-mpnet-base-v2, 768d) |
| **Vector DB** | ChromaDB 0.6.x (persistent, cosine similarity) |
| **Configuration** | pydantic-settings + .env |
| **RAM usage** | ~1.1GB (model + ChromaDB) |

## Usage examples

### From curl

```bash
AUTH="Authorization: Bearer YOUR_KEY"
URL="https://ai-sekretar24.ru/vector-search"

# Upload a document
curl -X POST $URL/upsert \
  -H "$AUTH" -H "Content-Type: application/json" \
  -d '{"text": "Текст документа...", "doc_id": "doc-1", "group": "knowledge"}'

# Search by meaning
curl -X POST $URL/search \
  -H "$AUTH" -H "Content-Type: application/json" \
  -d '{"text": "запрос", "min_similarity": 0.4}'

# Number of records
curl "$URL/count" -H "$AUTH"

# Delete a document
curl -X DELETE "$URL/document/doc-1" -H "$AUTH"
```

### Integration with Sekretar24 (RAG)

Starting with PR #637, Vector Search is **automatically integrated** into WikiRAGService as a parallel search engine.

#### Architecture

```
WikiRAGService.search_async() / retrieve_async()
      │
      ├── BM25 (always, sync → asyncio.to_thread)
      ├── Embeddings (Local/Gemini/OpenAI, sync → asyncio.to_thread)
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
