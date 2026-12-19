<!--
source: 67a1e3f56bea
name: WooCommerce Integration
description: WooCommerce integration: sync products, categories and orders into the Sekretar24 knowledge base so the AI assistant answers questions about products and prices.
-->
# WooCommerce Integration

Integration with the WooCommerce REST API v3: syncing products, categories and orders into the knowledge base for RAG search.

## Screenshot

<!-- Insert a screenshot of the WooCommerce page -->
![WooCommerce](images/woocommerce.png)

## Concept

Integration with the **WooCommerce REST API v3** to automatically import an online store's catalog into the knowledge system:

- **Product sync** — names, prices, descriptions, attributes, categories, availability
- **Order sync** — statistics, totals, statuses, recent orders
- **Markdown documents** — data is converted to markdown for RAG indexing
- **Automatic daily sync** — a background task at 23:00 UTC (02:00 Moscow time)
- **Knowledge for the assistant** — the AI uses the catalog to answer questions about products and prices

## WooCommerce page

The integration is managed via `WooCommerceView.vue`. Two sections: **connection** and **knowledge base sync**.

---

### Section: Connection

| Parameter | Description |
|----------|----------|
| **Store URL** | Store address (for example, `https://shop.example.com`) |
| **Consumer Key** | WooCommerce API key (masked: `***1234`) |
| **Consumer Secret** | WooCommerce API secret (masked: `***5678`) |

**Buttons:**

| Button | Description |
|--------|----------|
| **Save** | Saves the URL and keys. The keys are cleared from the form after saving (security) |
| **Test connection** | Tests the connection, shows the store name and WC version |
| **Disconnect** | Clears the keys, resets the connection status |

On a successful check, a green "Connected" indicator and store information are shown:
- Store name
- WooCommerce version
- URL

---

### Section: Knowledge Base Sync

> Appears only after a successful connection (`is_connected=true`).

#### Statistics (2×3 grid)

| Metric | Description |
|---------|----------|
| **Products** | Number of synced products |
| **Categories** | Number of categories |
| **Orders** | Number of orders |
| **Documents** | Number of markdown documents in the knowledge base |
| **Sections** | Total number of sections (for RAG indexing) |
| **Last sync** | Date and time of the last sync |

#### Buttons

| Button | Description | Access |
|--------|----------|--------|
| **Sync** | Runs a full sync (products + categories + orders → markdown → RAG) | sales:edit |
| **Clear** | Deletes all markdown documents and clears the RAG indexes | sales:manage |

## Sync process

When you click "Sync" or on schedule:

1. **Loading data** from WooCommerce:
   - `GET /wp-json/wc/v3/products` — all products (auto-pagination by 100)
   - `GET /wp-json/wc/v3/products/categories` — all categories
   - `GET /wp-json/wc/v3/orders` — all orders (optional, an error is not fatal)

2. **Grouping products** by category

3. **Generating markdown documents** in `data/woocommerce-dataset/`:

   | File | Content |
   |------|-----------|
   | `wc-category-{id}.md` | Products in the category: name, SKU, price (₸), availability, description, attributes |
   | `wc-uncategorized.md` | Products without a category |
   | `wc-orders.md` | Order statistics: total count, revenue, statuses, the last 50 orders |
   | `wc-summary.md` | Overall statistics: number of products, price range, categories |

4. **RAG indexing**:
   - A knowledge collection with slug `"woocommerce"` is created/updated
   - Old documents of the collection are deleted
   - New documents are loaded and their sections counted
   - RAG indexes (BM25 + embeddings) are reloaded

5. **Updating statistics** in the config (counters + timestamp)

## Background task

| Parameter | Value |
|----------|----------|
| **Name** | `woocommerce-sync` |
| **Schedule** | Daily at 23:00 UTC (02:00 Moscow time) |
| **Startup delay** | 120 seconds (warm-up) |
| **Condition** | Runs only if `sync_enabled=true` |
| **On error** | Retry in 1 hour |

The task is registered in `TaskRegistry` at system startup.

## API

| Method | Path | Description | Access |
|-------|------|----------|--------|
| `GET` | `/admin/woocommerce/config` | Get config (keys masked) | sales:view |
| `POST` | `/admin/woocommerce/config` | Save/update config | sales:edit |
| `POST` | `/admin/woocommerce/test` | Test connection | sales:edit |
| `POST` | `/admin/woocommerce/disconnect` | Disconnect (clear keys) | sales:edit |
| `POST` | `/admin/woocommerce/dataset-sync` | Run sync | sales:edit |
| `GET` | `/admin/woocommerce/dataset-status` | Dataset status (documents, sections, files) | sales:view |
| `DELETE` | `/admin/woocommerce/dataset` | Clear dataset | sales:manage |

### dataset-sync response

```json
{
  "status": "ok",
  "products": 150,
  "categories": 8,
  "orders": 42,
  "files_written": 5,
  "files_removed": 3,
  "collection_id": 7,
  "synced_at": "20.03.2026 14:30"
}
```

### dataset-status response

```json
{
  "synced": true,
  "collection_id": 7,
  "collection_name": "WooCommerce",
  "documents": 5,
  "total_sections": 127,
  "last_sync": "20.03.2026 14:30",
  "files": ["wc-category-1.md", "wc-orders.md", "wc-summary.md"]
}
```

## Data model

**`woocommerce_config` table** (singleton, id=1):

| Field | Type | Description |
|------|-----|----------|
| `store_url` | string | Store URL |
| `consumer_key` | string | API key (masked in API responses) |
| `consumer_secret` | string | API secret (masked) |
| `is_connected` | boolean | Connection status |
| `sync_enabled` | boolean | Enable auto-sync |
| `last_sync_at` | string | Time of the last sync |
| `products_count` | integer | Number of products |
| `categories_count` | integer | Number of categories |
| `orders_count` | integer | Number of orders |
| `workspace_id` | integer | FK to workspace |

## Module architecture

```
modules/ecommerce/
  ├── models.py          → WooCommerceConfig (SQLAlchemy)
  ├── router.py          → 7 API endpoints
  ├── service.py         → WooCommerceService (config CRUD)
  ├── sync.py            → run_woocommerce_sync() — main logic
  └── tasks.py           → woocommerce_daily_sync() — background task

app/services/
  ├── woocommerce_service.py          → HTTP client for WC REST API v3
  └── woocommerce_dataset_service.py  → Markdown generation from WC data
```

## Notes

- **Authentication** — via query parameters (`consumer_key` + `consumer_secret`), not HTTP Basic Auth (compatibility with hosting providers)
- **Secret masking** — the API always returns `***{last 4 characters}`
- **Fault tolerance** — a failure to load categories/orders does not abort the sync (products are required)
- **Auto-pagination** — the REST client automatically walks all pages (100 records each)
- **Prices in tenge** — formatted with a thousands separator and the ₸ sign
- **HTML cleanup** — product descriptions are stripped of tags, whitespace is normalized

## Availability and delivery times

The store's own inventory tracking is turned off: all 30,163 products have the "in stock" status by default, so **it does not count as availability** — otherwise the assistant would answer "✅ In stock" for any item in the catalog.

The store keeps the real availability data in the product card — **separately for each supplier**: the stock quantity and that supplier's delivery time side by side. Their delivery times differ: one day, 1–2 days, 3–4 days. The sync reads exactly these fields and writes into the offer the quantity and delivery time of the supplier that actually has the item.

The sync **does not use** the summary availability block rendered by the theme: after the theme change (Sept 28, 2026) it diverged from the source data — it shows the same delivery time for every supplier, and its quantities differ from the real stock. There is one exception — PROMSITEKH, which has no fields of its own; for it, only the stock quantity is taken, without a delivery time.

Important: these fields are **not visible in the store's public API** — they come only in an authorized request together with the product's other internal fields. And since Sept 28, 2026 the site itself is behind an anti-bot "Security check" page, so reading the pages instead of the API is not possible.

What the assistant tells the client in each state — see [[Product-Search]].

---

**See also:** [[Product-Search]], [[Wiki-RAG]], [[Sales]], [[FAQ]]
