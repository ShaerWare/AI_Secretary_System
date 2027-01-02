<!--
source: a8d3e3e1ad08
name: Knowledge Base (RAG)
title: Knowledge Base for an AI Assistant from Your Documents — Sekretar24
description: Wiki RAG in Sekretar24: search over your documents with BM25 and embeddings, knowledge collections, RSS feeds, and automatic injection into the LLM prompt.
-->
# Wiki RAG (Knowledge Base)

A contextual search system over documentation with automatic injection into the LLM system prompt.

> **Workspace filtering:** Collections and documents are filtered by `workspace_id` from the JWT. The in-memory BM25/embedding indexes remain global — filtering is applied at the API endpoint level.

## Screenshot

<!-- Insert a screenshot of the Wiki RAG page -->
![Wiki RAG](images/wiki-rag.png)

## Concept

Wiki RAG is a two-tier search system over markdown documents built into the AI secretary:
- **Semantic Embeddings** — understands meaning: "how much does it cost" → finds "plans and prices". The model runs inside Sekretar24, on the CPU, with no cloud
- **BM25 Okapi** (always available) — morphological search with Russian/English stemming
- Automatically indexes all `.md` files from the `wiki-pages/` directory
- Splits documents into sections by `##` and `###` headings
- On an LLM request, automatically injects the relevant documentation sections into the system prompt
- **Minimal dependencies** — BM25 works without a GPU and without external APIs

## How it works

### Indexing

```
1. Parse markdown by ## and ### headings
2. Tokenize text (Unicode-aware, Russian + English)
3. Stemming: "настройки" → "настройк", "settings" → "set"
4. Filter stop words (Russian + English)
5. Build the BM25 index (document frequency, avg doc length)
6. Tokens from headings get 4x weight
```

### Filtering

| Parameter | Value |
|----------|----------|
| **MIN_TOKEN_LEN** | 2 characters |
| **MIN_SCORE** | 0.3 (minimum relevance threshold) |
| **Minimum section length** | 50 characters (shorter ones are ignored) |
| **Stop words** | Filtered for Russian and English |

### Search (two-tier)

```
1. The user sends a request to the LLM
2. Word search (BM25): tokenization + stemming → sections with score ≥ 0.3
3. Meaning search: query vector → closest collection sections (similarity ≥ 0.83);
   the two lists are merged by position (reciprocal rank fusion), meaning weighs more
   While vectors are not computed yet, only word search works
4. Format into markdown context (up to max_chars characters)
5. Inject into the system prompt (after the main prompt)
6. If the context is empty — an anti-hallucination instruction is added
7. The LLM answers taking the found documentation into account
```

### BM25 Okapi

BM25 is a ranking algorithm that improves on TF-IDF through:
- **TF saturation** (k1=1.5) — the 10th repetition of a word matters less than the 1st
- **Length normalization** (b=0.75) — short precise sections don't lose to long ones
- **Stemming** — "настройки", "настройка", "настроить" → one stem "настройк"

### Semantic Embeddings

Meaning search works together with BM25. It finds the answer even when the document has none of the words in the question: "extra pay for night work" → "Remuneration at night time".

| Parameter | Value |
|----------|----------|
| **Model** | `multilingual-e5-small` (int8), 384 dimensions, Russian / Kazakh / English and other languages |
| **Where it runs** | Inside Sekretar24, on the CPU (ONNX Runtime). No GPU or API key needed, texts are not sent anywhere |
| **Model files** | ~135 MB, downloaded once to `models/embeddings/` |
| **What is indexed** | Sections of all enabled collections. New and changed documents are processed every 10 minutes; until then word search finds them |
| **Large collections** | Over 20,000 sections — word search only (`KB_EMBEDDINGS_MAX_SECTIONS`) |
| **Turn off** | `KB_EMBEDDINGS=0` in `.env` |

The model does not depend on the selected LLM. If [[Vector-Search]] is connected (`VECTOR_SEARCH_URL`), the built-in embeddings are not used — vector search is performed by the microservice.

Vectors are stored in `data/kb_embeddings.npz` and are not recomputed after a restart. The first fill of a large knowledge base takes hours on a weak server; it can be computed on another machine with `scripts/kb_embeddings.py`.

## Knowledge collections

Documents are grouped into **collections** — containers for logically separating the knowledge base.

### Concept

- Each collection has its own name, slug, description and a separate file directory (`base_dir`)
- Documents are bound to a collection via `collection_id`
- On first launch, a **"Default"** collection is created automatically — all existing documents go into it
- Each collection is indexed separately (`CollectionIndex` with its own BM25 index)
- The "Default" collection cannot be deleted

### Shared and private collections

- A **shared** collection (no owner) is visible to all knowledge base users; only managers (`wiki: manage`, administrators) can change it
- A **private** collection (has an owner) is visible only to the owner and managers; the owner and managers can change it
- Collections created by a user without manager rights are always private; only a manager can assign an owner — the **"Access"** selector above the document list ("Shared — visible to all users" / "Private — …"). Private collections are marked with a lock icon
- In chat, the "all collections" mode searches only the shared collections and the user's own

### Ready-made collections (DigiTax + Legal/Accountancy)

The `scripts/scrape_digitax/` script collects fixed corpora for ready-made assistants:

**Accountant Ireland (DigiTax)** — 7 collections, 3670 MD:
- `irish-tax` (revenue.ie), `chartered-accountants-ie`, `cpa-ireland`, `accounting-technicians-ie`
- `boards-ie-accountancy`, `accountant-forums-ireland` (Q&A forums)
- `icaew-ireland` (standards)

**Accountant Russia (USN, simplified tax system)** — 3 collections:
- `ru-fns-usn` (nalog.gov.ru), `ru-nk-rf-glava-26-2` (Tax Code of the Russian Federation, NK RF), `ru-moedelo-usn` (MoyeDelo)

**Lawyer Russia** — 10 codes from consultant.ru, ~5450 MD:
- `ru-uk-rf` (Criminal Code), `ru-koap-rf` (Code of Administrative Offenses), `ru-upk-rf` (Code of Criminal Procedure)
- `ru-gk-rf-1`/`-2`/`-3`/`-4` (Civil Code, parts 1–4)
- `ru-tk-rf` (Labor Code), `ru-sk-rf` (Family Code), `ru-zhk-rf` (Housing Code)

**Lawyer Kazakhstan / Accountant Kazakhstan** — 7 codes from adilet.zan.kz, 21 MD:
- `kz-nk-rk` (Tax Code), `kz-uk-rk` (Criminal Code), `kz-koap-rk` (Code of Administrative Offenses), `kz-upk-rk` (Code of Criminal Procedure)
- `kz-tk-rk` (Labor Code), `kz-gk-rk-general`/`-special` (Civil Code, general + special part)

**Secretary24 — wiki, docs and code** — `dev-architecture` (slug, files in `data/project-kb/`), a single private collection about the system itself: the wiki, `CLAUDE.md`, `docs/arch/`, `Code-Patterns.md` and the source code (by function and class, with line numbers). Only its owner and administrators can see it; widgets, bots and mailboxes use the regular wiki.

The collection and the wiki update themselves from the repository every 15 minutes, no restart needed. To update right away, press **«Обновить вики и код»** ("Update wiki and code") in Training → Cloud AI → Collections. The collection is created once per installation with `python scripts/migrate_project_kb.py`.

Ready-made system prompts for widget instances are in [`prompts/`](https://github.com/ShaerWare/AI_Secretary_System/tree/main/prompts):
`lawyer-ru.md`, `lawyer-kz.md`, `accountant-kz.md` + `README-roles.md` with a `slug → role` map.

Update workflow: `scrape.py --site <slug>` → `parse.py --site <slug>` → `upload.py --site <slug>` → per-collection `POST /admin/wiki-rag/collections/{id}/reload` (the global `/wiki-rag/reload` indexes only the legacy WIKI_DIR in the root of `wiki-pages/`, not the collection subfolders).

### Managing collections

The Finetune → Cloud AI tab has a collection selector (pill-shaped buttons):

| Action | Description |
|----------|----------|
| **Select a collection** | Click the name — filters the document table |
| **Create** | Inline form: name + description → `POST /admin/wiki-rag/collections` |
| **Reload** | Via the API `POST /admin/wiki-rag/collections/{id}/reload` (`wiki: manage` rights) |
| **Delete** | Delete button (not for Default) → `DELETE /admin/wiki-rag/collections/{id}` |

### Multi-collection search

The `retrieve_multi(query, collection_ids, top_k, max_chars)` function:
- Queries each collection independently
- Merges results by score
- Returns the top_k best sections across all collections

The standard `retrieve()` and `search()` accept an optional `collection_id` to search a specific collection.

### Per-instance RAG configuration

Each bot, widget, WhatsApp instance and mobile app assistant can have its own RAG setting:

| Field | Type | Description |
|------|-----|----------|
| `rag_mode` | `"all"` / `"selected"` / `"none"` | RAG mode |
| `knowledge_collection_ids` | JSON list | List of collection IDs (for mode=`selected`) |

**RAG configuration resolution priority** (in `_resolve_rag_config()`):
1. Override in the request (`LLMOverrideConfig`)
2. Widget settings (`WidgetInstance`)
3. Mobile app assistant settings
4. Telegram bot settings (`BotInstance`)
5. WhatsApp bot settings (`WhatsAppInstance`)
6. Session settings (`ChatSession`)
7. Default: `"all"` + all enabled collections visible to the user (shared + own)

In the frontend: a RAG mode dropdown + multi-select collection checkboxes in the Widget, Telegram and WhatsApp instance edit forms. In ChatView — a collection selection, saved in the session (`rag_mode`, `knowledge_collection_ids`).

### Collections API

| Method | Endpoint | Description |
|-------|----------|----------|
| GET | `/admin/wiki-rag/collections` | List all collections |
| POST | `/admin/wiki-rag/collections` | Create a collection |
| GET | `/admin/wiki-rag/collections/{id}` | Get a collection |
| PUT | `/admin/wiki-rag/collections/{id}` | Update a collection |
| DELETE | `/admin/wiki-rag/collections/{id}` | Delete a collection (except Default) |
| POST | `/admin/wiki-rag/collections/{id}/reload` | Reload the collection index |

### Migrations

- `scripts/migrate_knowledge_collections.py` — the `knowledge_collections` table, FK in `knowledge_documents`
- `scripts/migrate_rag_settings.py` — the `rag_mode` and `knowledge_collection_id` fields in instances
- `scripts/migrate_multi_collection_rag.py` — migration to `knowledge_collection_ids` (multiple selection)

## RSS subscriptions (second knowledge layer)

Knowledge collections can be filled automatically from news RSS feeds. Parsed codes and reference books remain the static base, while RSS adds a fresh layer of updates.

### Concept

Each RSS feed (`RSSFeed`) is bound to one collection. Once an hour, the `rss-sync` background task:
1. Fetches the feed via `feedparser` with ETag/Last-Modified support (304 Not Modified is skipped)
2. Deduplicates entries by `guid` via the `rss_feed_items` table
3. Optionally (`fetch_full_text=true`) downloads the full HTML page of the article (up to 1.5 MB), strips clutter (nav/footer/share/cookie banners) and converts it to markdown via lxml
4. Writes one `.md` file per article into the collection's `wiki-pages/`
5. Creates a `KnowledgeDocument` record
6. Directly calls `wiki_rag.reload_collection()` + `sync_collection_to_vector_search()` — bypassing `DatasetSynced` so as not to "orphan" the `rss_feed_items.document_id` FK

Sync limits: `MAX_ITEMS_PER_FEED=50`, `MAX_FULL_TEXT_BYTES=1.5MB`. The `rss-sync` task runs every hour with initial_delay=120s.

### Managing feeds

The UI is in the **Fine-tune → Cloud AI** tab, "RSS subscriptions" section (below the collections). Fields when creating a feed:

| Field | Description |
|------|----------|
| **Name** | Any name for the feed |
| **URL** | http(s)://... |
| **Collection** | Where to store the articles |
| **Download full text** | If off, only title + summary are taken from the RSS |
| **Verify SSL** | Off for adilet.zan.kz (Kazakh root CA) |

Feed cards show the status (idle/syncing/error), article count, last sync time, an "enabled" toggle, manual refresh + delete.

### API

| Method | Path | Description |
|-------|------|----------|
| `GET` | `/admin/rss/feeds[?collection_id=N]` | List feeds |
| `POST` | `/admin/rss/feeds` | Create |
| `PATCH` | `/admin/rss/feeds/{id}` | Update |
| `DELETE` | `/admin/rss/feeds/{id}` | Delete (cascade items) |
| `POST` | `/admin/rss/feeds/{id}/sync` | Manual sync |
| `POST` | `/admin/rss/sync-all` | Sync all enabled |
| `GET` | `/admin/rss/feeds/{id}/items` | Latest ingested articles |

### Preconfigured collections

`scripts/seed_rss_feeds.py` creates 3 news collections with 13 verified feeds:

- **`ru-bukh-news`** — Russian accounting: ConsultantPlus (News for accountants), Glavbukh, Garant (Accounting/Taxes/Ministry of Finance letters)
- **`ru-pravo-news`** — Russian law: PRAVO.RU, ConsultantPlus (Hot documents / What's new in legislation / Federal), Garant (What's new in federal legislation)
- **`kz-news`** — Kazakhstan: Adilet (latest legal acts), MyBuh.kz, DigitalBusiness.kz

```bash
ssh root@... "cd /opt/ai-secretary && venv/bin/python scripts/seed_rss_feeds.py"
```

### Migration

`alembic/versions/20260427_0001_add_rss_feeds.py` creates the `rss_feeds` and `rss_feed_items` tables (with a uniqueness constraint on `(feed_id, guid)`).

## Google Drive (documents with a daily check)

**Wiki → Google Drive tab → "Connect a folder or files"**: a folder (including one from the "Shared with me" section or via a pasted link) or individual files become a knowledge base collection. PDF, Excel (xlsx/xls), Word (docx), Google Docs, Sheets and Slides, as well as text files are read. Large spreadsheets are split into sections of 200 rows with the header repeated — so the search finds the right chunk rather than the whole table.

With the "Check for changes once a day" box ticked, the secretary checks the file dates on Drive every night and updates the collection only if something changed. If no file could be read, the collection stays as it was.

The same source can also feed supplier price lists — see [Unified product search](Product-Search#как-обновить-прайс-поставщика).

## Managing documents

The **"Knowledge base documents"** section (Fine-tune → Cloud AI) shows the documents of the selected collection:

| Element | Description |
|---------|----------|
| **File** | File name |
| **Name** | File name or title from metadata |
| **Type** | Document source (`source_type`) |
| **Sections** | Number of indexed sections |
| **Size** | File size |
| **Actions** | Delete |

To read documents, use the **Wiki** section ("Documents" tab).

### Uploading a document

1. Click **"Choose file"** and select a `.md` or `.txt` file
2. Click **"Upload"**
3. The document is saved to `wiki-pages/` and indexed automatically

### Sync with disk

When the document list is requested, the system automatically scans `wiki-pages/`:
- New files on disk → added to the DB (to the "Default" collection)

### Editing

Via the API `PUT /admin/wiki-rag/documents/{id}` — the index updates automatically.

### Deleting

Deleting a document:
- **From the DB** — the record is deleted
- **From disk** — the file is physically deleted from `wiki-pages/`

## Search and context

### Search

API: `POST /admin/wiki-rag/search`

```json
{
  "query": "how to set up a telegram bot",
  "top_k": 5
}
```

Result:

```json
{
  "results": [
    {
      "title": "Setting up the funnel in the bot",
      "body": "The main configuration is done in Telegram → [Bot] → Sales.",
      "source_file": "Sales",
      "score": 8.141
    }
  ],
  "query": "how to set up a telegram bot"
}
```

### Context (Retrieve)

The internal `retrieve()` method (there is no separate API endpoint) is called by the chat with `top_k=7`, `max_chars=4000` and returns formatted markdown context for injection into the system prompt:

```markdown
[Документация по теме:]

## Telegram (Telegram bots)
Setting up Telegram bots via webhook or long polling...

## Payments
The YooMoney webhook accepts POST /webhooks/yoomoney...
```

## Statistics and reload

### Statistics

API: `GET /admin/wiki-rag/stats`

```json
{
  "stats": {
    "engine": "embeddings+bm25",
    "embedding_engine": "multilingual-e5-small-int8",
    "embedding_sections": 573,
    "vector_search_available": false,
    "vector_search_url": null,
    "sections_indexed": 573,
    "files_indexed": 32,
    "unique_tokens": 2784,
    "avg_doc_length": 36.0,
    "available": true
  }
}
```

While vectors are not computed yet or embeddings are turned off: `"engine": "bm25"`.

If Vector Search is connected, `+vector_search` is added to `engine`, and the `vector_search_available` and `vector_search_url` fields appear. See [[Vector-Search]] for details.

### Reloading the index

API: `POST /admin/wiki-rag/reload`

Rescans all files in `wiki-pages/` and rebuilds the index.

## API endpoints

### System management

| Method | Endpoint | Description |
|-------|----------|----------|
| GET | `/admin/wiki-rag/stats` | Index statistics |
| POST | `/admin/wiki-rag/reload` | Rebuild the BM25 index |
| POST | `/admin/wiki-rag/search` | Search by query (by words and by meaning) |
| POST | `/admin/wiki-rag/reindex-embeddings` | Recompute all embeddings from scratch (in the background, starts within 10 minutes) |
| GET | `/admin/wiki-rag/vector-search/status` | Vector Search status |
| POST | `/admin/wiki-rag/vector-search/sync` | Sync sections to Vector Search |

### Document management

| Method | Endpoint | Description |
|-------|----------|----------|
| GET | `/admin/wiki-rag/documents` | List all documents |
| POST | `/admin/wiki-rag/documents/upload` | Upload a `.md` or `.txt` |
| POST | `/admin/wiki-rag/documents/bulk-upload` | Upload several `.md`/`.txt` at once |
| GET | `/admin/wiki-rag/documents/{id}` | View a document |
| PUT | `/admin/wiki-rag/documents/{id}` | Edit a document |
| DELETE | `/admin/wiki-rag/documents/{id}` | Delete a document |

## RBAC

Access is determined by the `wiki` module permissions:

- **`view`** — view collections and documents, search
- **`edit`** — create collections, upload, edit and delete documents (in one's own private collections)
- **`manage`** (administrators) — everything, including shared collections, assigning an owner, reloading indexes and Vector Search sync

Another user's private collection is invisible to a user without `manage` (404). More — [[RBAC]].

## Technical details

### Tokenization

- **Unicode-aware** — handles Cyrillic correctly
- **Case-insensitive** — lowercased
- **Stemming** — Snowball stemmer (Russian + English)
- **Separators** — whitespace and punctuation

### BM25 formula

```
BM25(q, d) = Σ IDF(t) × TF_norm(t, d)

IDF(t) = log((N - df(t) + 0.5) / (df(t) + 0.5) + 1)
    N = total number of sections
    df(t) = number of sections containing stem t

TF_norm(t, d) = (tf × (k1 + 1)) / (tf + k1 × (1 - b + b × |d| / avg_dl))
    tf = frequency of stem t in section d
    k1 = 1.5 (TF saturation)
    b = 0.75 (length normalization)
    |d| = section length in tokens
    avg_dl = average section length
```

### Heading weight

Tokens from a section's `title` are added to the index **four times** (4x boost), raising the ranking for heading matches.

### Performance

- **Indexing** — ~1000 sections/sec
- **Search** — <10ms for a query of 5-10 tokens
- **Memory** — ~50KB per 1000 sections + stemmer ~100KB

## LLM integration

When the Wiki RAG feature is enabled:

```
1. User: "How do I set up a webhook for Telegram?"
2. Wiki RAG → retrieve("telegram webhook", top_k=7, max_chars=4000)
3. LLM system prompt:
   ---
   <standard system_prompt>
   --- KNOWLEDGE BASE CONTEXT (must be used) ---
   ... Do NOT make up information that is not in the context below.
   [Документация по теме:]
   <found sections>
   ---
4. The LLM answers taking the documentation into account
```

### Anti-hallucination

If the RAG search found no relevant sections (empty context), a special instruction is added to the system prompt:

```
--- IMPORTANT ---
No relevant information was found in the knowledge base for this request.
Do NOT make up an answer. If you are not sure the information is accurate,
honestly say that you found no data in the knowledge base, and suggest
contacting a manager or clarifying the question.
```

This prevents situations where the LLM "hallucinates" and gives wrong information without context from the knowledge base.

### Context injection parameters

| Parameter | Value | Description |
|----------|----------|----------|
| **top_k** | 7 | Number of sections to search for (embeddings and BM25) |
| **max_chars** | 4000 | Maximum context size in characters |
| **max_tokens** | 1024 | LLM response token limit (default) |

## Usage examples

### Product documentation

Upload all your technical documentation to `wiki-pages/` → the AI secretary will answer customer questions with references to up-to-date documentation.

### Company knowledge base

Upload policies, instructions, FAQs → Telegram bots and website widgets will be able to give precise answers.

### Staff training

New employees ask questions of the AI assistant, which searches the corporate wiki for information.

---

← [[FAQ]] | [[Agentic-RAG]] | [[Personas]] →

**See also:** [[Agentic-RAG]] — a mode in which the LLM itself decides when and what to search for in the knowledge base (tool calling).
