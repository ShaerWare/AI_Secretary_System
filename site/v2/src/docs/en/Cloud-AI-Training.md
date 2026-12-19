<!--
source: 2d06b6d71b5a
name: Cloud AI: dataset and training
description: Manage a knowledge base for cloud LLMs (Gemini, OpenAI, Claude, DeepSeek): upload documents and they are added to the prompt automatically via Wiki RAG.
-->
# Cloud AI — Dataset and Training for Cloud AI

The Cloud AI section lets you manage a **knowledge base** for cloud language models (Gemini, OpenAI, Claude, DeepSeek, etc.). Unlike local LoRA fine-tuning, the model weights are not changed here — instead, a **contextual document base** is built and automatically inserted into the prompt for every user request.

Access: Admin panel → Fine-tune → Cloud AI (for the `web` role and in `cloud` mode it is the only mode on the Fine-tune page). The same page also has collections, RSS subscriptions and connected GitHub repositories; more about them in [[Wiki-RAG]].

## How it works

```
The user asks a question
        ↓
Wiki RAG searches for relevant sections in the knowledge base (semantic search or BM25)
        ↓
The sections found are added to the system prompt
        ↓
The cloud LLM receives the request + context from the documentation
        ↓
The answer takes into account information from your documents
```

This is called **RAG (Retrieval-Augmented Generation)** — retrieval + generation. The model does not "memorize" your data; it receives it as context for each question.

## Advantages over LoRA fine-tuning

| | Cloud AI (RAG) | Local (LoRA) |
|---|---|---|
| **GPU** | Not needed | RTX 3060+ (12GB) |
| **Preparation time** | Instant (upload a file and you're done) | Hours of training |
| **Data updates** | Upload a new file and it works right away | Retraining the model |
| **Cost** | A cloud LLM API key | Your own hardware |
| **Quality** | Exact quotes from documents | The model "knows" the response style |

The best result is a combination of both approaches: LoRA for style and tone, RAG for up-to-date data.

---

## 1. Wiki RAG — Index status

The first block on the Cloud AI page shows the current state of the search base:

| Metric | Description |
|---------|----------|
| **Sections** | How many sections (## and ### headings) have been indexed from all documents |
| **Files** | How many `.md` files have been processed |
| **Unique tokens** | Vocabulary size (number of unique words in the index) |
| **Status** | "Active" (there are documents) or "Empty" (no documents) |

Below is a list of indexed files (names without extension).

### The "Reindex" button

Re-reads all `.md` files from the root of the `wiki-pages/` folder and rebuilds the search index in memory (collections are reindexed separately, see [[Wiki-RAG]]). Use it after:

- Manually adding/changing files on the server
- Changing document contents through the file system
- If search returns outdated results

Reindexing happens automatically on upload/deletion through the UI.

---

## 2. Knowledge base documents

A table of all documents with the columns: file, title, type, number of sections, size.

### Uploading documents

1. Click **"Choose file"** — `.md` and `.txt` formats are supported
2. After selecting, the file name and an **"Upload"** button appear
3. The file is saved on the server to the folder of the selected collection (if none is selected, the default collection)
4. Reindexing happens automatically

`.txt` files are automatically converted to `.md` (the extension changes).

### Document format

Documents are in Markdown format. For better search quality, structure them with headings:

```markdown
# Document title

## Section 1

Section text. At least 50 characters in each section for
it to be included in the index.

## Section 2

Another section. Each ## or ### heading creates
a separate section in the search index.

### Subsection 2.1

Subsections (###) are also indexed as separate sections.
```

Recommendations:
- Use `##` and `###` headings to split content into sections
- Each section should be self-contained (contain a complete answer to a question)
- At least 50 characters per section — short sections are skipped
- Files starting with `_` (for example `_Sidebar.md`) are ignored

### Deleting documents

Click the delete button (trash can) to the right of the document. Both the file on disk and the database record are deleted. The index is updated automatically.

### Auto-sync

When the page is opened for the first time, the system scans the `wiki-pages/` folder and creates DB records for files that are on disk but not yet registered. This is useful if you added files directly through the file system.

---

## 3. Test search

In the interface the block is called **«Search test»**. It lets you check how knowledge base search works before users start asking the bot questions.

### How to use

1. Enter a query in the search field (for example, "how to install the system")
2. Choose the number of results: Top 3, Top 5, or Top 10
3. Click **"Search"** (or press Enter)

### Results

For each result found, the following is displayed:

| Field | Description |
|------|----------|
| **Heading** | Section title (a ## or ### heading from the document) |
| **Score** | Numeric relevance score (BM25 or semantic similarity). The higher, the better the match |
| **Source** | Name of the file the section was taken from |
| **Text** | A preview of the section's contents (up to 500 characters) |

### How to interpret the score

- **> 5.0** — excellent match, the query is well covered by the documentation
- **2.0 – 5.0** — good match, the context is relevant
- **< 2.0** — weak match; it may be worth adding a document on this topic

If there are no results, none of the words in the query were found in the index. Add a document containing the answer to this question.

---

## How RAG affects the bot's answers

Wiki RAG **works automatically** — no special system prompt setup is needed. Just upload documents to the knowledge base and the system will start inserting context on its own.

### What happens with every message

```
The user sends a message
        ↓
1. The backend takes the message text
        ↓
2. WikiRAGService.retrieve(text, top_k=7, max_chars=4000)
   → search (embeddings or BM25) across the channel's collections
   → Returns the top 7 relevant sections
        ↓
3. The sections are formatted into a block:
   [Documentation on the topic:]
   ## Section heading (file_name)
   Section body...
        ↓
4. The block is appended TO THE END of the system prompt together with the instruction
   «--- КОНТЕКСТ ИЗ БАЗЫ ЗНАНИЙ (обязательно к использованию) ---»
   (if nothing is found, an instruction not to make up an answer)
        ↓
5. The LLM receives: system prompt + context + history + question
        ↓
6. The answer takes into account information from the documents
```

### Where RAG works

| Channel | Does RAG work? | How |
|-------|--------------|-----|
| **Chat** (admin panel) | Yes | Directly in `modules/chat/router.py` |
| **Widget** (on a website) | Yes | Through the public widget router → the shared chat module |
| **Telegram bot** | Yes | The bot goes through the orchestrator API → chat router |
| **WhatsApp bot** | Yes | The bot goes through the orchestrator API → chat router |

Bots go through `POST /admin/chat/sessions/{id}/stream`, the widget through `POST /widget/chat/session/{id}/stream`; the RAG injection happens in the shared chat module (`modules/chat`). Which collections to search is set in each channel's settings (all by default). If the provider supports tools, the model searches the knowledge base itself — see [[Agentic-RAG]].

### System prompt configuration

RAG **supplements** the system prompt rather than replacing it. The prompt is built by priority:

1. **Custom prompt** (if set in the widget/bot settings) → it is used
2. **Persona prompt** (Anna/Marina or your own) → the persona linked to the widget/bot; edited in the LLM section
3. **Wiki RAG context** → appended to the end of any prompt (unless RAG is turned off for the channel)

**Example of the final system prompt:**

```
You are Anna, the company's virtual secretary. You help customers
with questions about products and services. Answer politely and to the point.

[Documentation on the topic:]

## Embed code (Widget)
The widget is a chat window that is embedded on any website
with a single <script> tag. Format:
<script>
  window.aiChatSettings = {
    apiUrl: 'https://your-server.com',
    instanceId: 'sales-widget'
  };
</script>

## Placement (Widget)
Insert the code before the closing </body> tag on your website.
```

### How to configure for the best results

1. **Upload documents** — Admin panel → Fine-tune → Cloud AI → upload `.md` files
2. **Structure them with headings** — each `##` creates a separate section in the index
3. **Check the search** — use the test search on the same page
4. **Customize the prompt** (optional) — in the widget/bot settings you can set your own system prompt, for example:

```
You are a consultant for product X. Use the information from the documentation below
to give accurate answers. If the documentation has no answer, say so honestly.
```

The RAG context is added automatically **after** this prompt.

### Search parameters

| Parameter | Value | Description |
|----------|----------|----------|
| **top_k** | 7 | Number of best sections for the context |
| **max_chars** | 4000 | Maximum context size (characters) |
| **min_section_len** | 50 | Minimum section length for indexing |
| **header_boost** | x4 | Words in `##` headings weigh 4 times as much |

These parameters are hard-coded (`modules/chat/facade.py`, `app/services/wiki_rag_service.py`). Changing them requires editing the code.

### Example

The user asks: *"How do I add the widget to my website?"*

The system finds the "Embedding on a website" section from Widget.md in Wiki RAG and adds it to the prompt. The cloud LLM answers based on this documentation — with exact instructions and code examples.

---

## API endpoints

```
# Status and management
GET  /admin/wiki-rag/collections        # Collections (CRUD: POST, PUT/DELETE /collections/{id})
POST /admin/wiki-rag/collections/{id}/reload  # Reindex a collection
GET  /admin/wiki-rag/stats              # Index statistics + file list
POST /admin/wiki-rag/reload             # Reindex wiki-pages/
POST /admin/wiki-rag/search             # Search: query → scored results

# Documents (CRUD)
GET    /admin/wiki-rag/documents            # Document list (+ auto-sync)
POST   /admin/wiki-rag/documents/upload     # Upload a .md/.txt file (into a collection)
POST   /admin/wiki-rag/documents/bulk-upload # Bulk upload
GET    /admin/wiki-rag/documents/{id}       # Metadata + content preview
PUT    /admin/wiki-rag/documents/{id}       # Update title/content
DELETE /admin/wiki-rag/documents/{id}       # Delete the file + DB record
```

---

## File structure

```
wiki-pages/                          # Directory with knowledge base documents
├── Home.md                          # Documentation home page
├── Installation.md                  # Installation guide
├── Chat.md                          # Chat documentation
├── LLM.md                           # LLM documentation
├── ...                              # Other .md files
├── _Sidebar.md                      # Navigation (ignored during indexing)
└── images/                          # Images for documents

app/services/wiki_rag_service.py     # Search engine (embeddings + BM25)
modules/knowledge/router_wiki_rag.py # API router
modules/knowledge/models.py → KnowledgeDocument, KnowledgeCollection  # SQLAlchemy models
db/repositories/knowledge_document.py # Repository
modules/knowledge/service.py → KnowledgeDocService  # Domain service (formerly AsyncKnowledgeDocManager in db/integration.py)
```

---

## Tips for filling the knowledge base

1. **One document — one topic.** A `pricing.md` file is better than "everything in one file"
2. **Headings are key.** Words in `##` headings weigh 4 times as much in search
3. **Write it like an FAQ.** A section with a question in the heading and the answer in the body is the ideal format
4. **Russian and English.** The index works with both languages; stop words are filtered for both
5. **At least 50 characters.** Short sections (< 50 characters) are skipped during indexing
6. **Check with the test search.** After uploading a new document, immediately check that search finds the right sections for typical user queries

---

← [[Finetune]] | [[Cloud-LLM-Providers]] →
