<!--
source: ab8d94c7c99c
name: Unified Product Search
description: Where the Sekretar24 sales assistant gets prices, SKUs, stock and delivery times: store catalog and supplier price lists. The assistant never invents items.
-->
# Unified Product Search

The subsystem the sales assistant takes prices, SKUs, availability and delivery times from. The main principle: **the assistant does not invent items**. If the search finds nothing, it says so and offers to pass the request to a manager. This is enforced in code, not by a request in the prompt, so it cannot be bypassed.

## Data sources

| Source | What it provides | Volume | Updates |
|---|---|---|---|
| **Site catalog** (WooCommerce) | name, SKU, retail price, specifications, link, availability and delivery time for some items | 30,163 items | automatically, every night |
| **Supplier price lists** (xlsx/xls/pdf) | purchase price, supplier stock | 7 suppliers, incl. Promsitekh | automatically, every night — from a Google Drive folder or a folder on the server |
| **Store availability feed** (YML, `PROCUREMENT_FEED_URL`) | stock and delivery time on top of catalog items | ~2,300 items | automatically, every night — after the catalog, before the price lists |
| EKF IMS (API) | — | not connected | — |

Purchase prices are confidential. **Only a manager** sees them in the admin chat; the site widget, WhatsApp and Telegram get only the catalog's retail prices, with no mention of suppliers.

## Availability: what each phrase means

This is the most delicate part. The store **does not keep its own inventory** — stock tracking in WooCommerce is turned off for all 30,163 products, and the "in stock" status is set by default on every one of them. It cannot be taken as availability: the assistant would answer "✅ In stock" for any item in the catalog.

Real availability data comes from three places — the store availability feed, supplier stock in the product card and supplier price lists:

| What the assistant says | What is behind it | How many items |
|---|---|---|
| **in stock: N pcs, delivery within X days** | the card has a specific supplier's stock filled in — both the quantity and that supplier's own delivery time are known | ~1,300 |
| **available from the supplier — only the delivery time needs checking** | the SKU is found in a supplier price list, and the supplier confirms stock | depends on how fresh the price lists are |
| **listed in the supplier's price list — delivery time to be confirmed** | the SKU is in the price list, no stock quantity given | — |
| **availability being checked** | the item is in the catalog, but neither the site nor the suppliers confirm stock | the rest |
| **NOT in stock** | an explicitly stated zero stock | rarely |

An important rule: **"stock not specified" ≠ "not in stock"**. Stock files list only what the supplier HAS, so a missing line means "we don't know", not "no". This used to get mixed up, and the assistant turned customers away on 20 thousand items that are actually supplied.

The same goes for the product card: if all the suppliers whose stock the store tracks show zero, that is not yet a refusal — the item may be supplied by someone whose data is not on the site.

### The delivery time comes from the supplier that has the item

The store keeps stock and delivery time **separately for each supplier**, and their delivery times differ: one day for one, 1–2 days for another, 3–4 for a third. The assistant quotes the delivery time of the supplier that actually has the item in stock, and always the **upper bound**: "3-4 days" becomes "within 4 days". Promising faster than the supplier confirmed is not allowed.

If several suppliers have the item, the fastest one is chosen, and its stock is shown, not the sum of all warehouses. Otherwise "12 pcs, within 2 days" would mean that the seven units held by the supplier with four-day delivery would also arrive in two days.

> **Why not the summary on the card.** The card also has a summary availability block, but after the store's theme change (Sept 28, 2026) it diverged from the source data: it shows the same delivery time — "1-2 days" — for every supplier, although for some delivery takes 3–4 days, and its quantities differ from the real stock. The assistant does not use it, except for one supplier (PROMSITEKH) that has no fields of its own — and it does not take the delivery time from there.

## How the assistant searches

The search is exact, by words and SKUs — not "by meaning". For a commercial quote this is essential: the price and SKU must match the price list literally.

What the search can do:

- **SKU** — an exact match outranks a partial one, a partial match outranks a name match;
- **rated current** — for the query "contactor 20 A", a 225 A item will not outrank an 18 A one: for electrical equipment the rating is decisive;
- **the product itself ranks above its accessory** — a "control coil for a contactor" does not replace contactors (but will be found if the coil is exactly what is asked for);
- **abbreviations** — VFD, FC, "frequency drive" → frequency converter; RCD, soft starter, RCBO;
- **the query is built from the dialogue, not from the last message** — on the clarification "modular won't do, I need an industrial one", the assistant will not search for the word "modular", i.e. for what the customer has just rejected;
- **items with a price stay in the results** — part of the catalog has no price filled in, and such rows must not push out the ones for which a figure can be named.

For questions about meaning ("what should power a 5.5 kW pump") the descriptive part of the catalog is used — it helps understand the task, but prices, SKUs and availability come only from the exact search.

## Commercial quote

The assistant assembles a draft quote: a table of items, totals excluding VAT / VAT 16% / including VAT, the US dollar rate with its date (if an item has a foreign-currency price list), a line about delivery charged by actual weight and dimensions, and the price validity period. Suppliers are not disclosed to the customer. Items with zero margin are automatically left out of the total — they are flagged for the director. If the exact model the customer asks for is not in the catalog, a similar product of another brand or rating is not substituted into the quote: it is marked as an analog and not included in the total — the decision on a replacement is up to the manager. **Every quote is a draft awaiting approval**, not a final document.

## How to update a supplier price list

### Via Google Drive (recommended)

1. In the admin panel: **Settings → Google** — connect the account the price-list folder is shared with.
2. **Knowledge base → Google Drive tab → "Connect a folder or files"**.
3. Select the folder (the **"Shared with me"** section holds folders others have shared with you) or paste a link to it. You can tick individual files.
4. Purpose — **"Supplier price lists"** (or "Both"). Leave the "Check for changes once a day" box ticked.

From then on, suppliers can simply replace files in the Drive folder. Every night, right before prices are recalculated, the secretary checks the file dates: if something changed, it downloads and recalculates; if not, it touches nothing. The ↻ button updates immediately.

Replacement happens **per supplier**: the old file is moved to the archive (`_archive/<date>/`) only when a new one arrives for the same supplier. Price lists of suppliers that are not in the Drive folder stay as they were. If the folder suddenly becomes empty or access is revoked, the current price lists are left untouched.

After each sync, a **report** is shown under the source: which file was assigned to which supplier and how many items were parsed. A yellow warning means the file matched no supplier (nobody reads it, that supplier's prices stay old); a red one means the file matched two suppliers at once.

Downloads run on behalf of the admin panel user who created the source — that user must have a connected Google account with access to the folder.

### Manually on the server

Put the new file into the price-list folder on the server — the system will re-read it at night on its own. If there are several files for one supplier, the newest one is used.

### How the system recognizes the supplier

By file name, case-insensitive and ignoring "space / underscore" differences: "Диллер…" and "ОСТАТКИ 15.10…" — SunWell/EKF, "аксима…" / "axima…" — Axima, "Остатки и доступность…" — Chint, "Остатки от …xls" — Promsitekh, "X-Trade…", "Электрокомплект…", "Сталкер прайс…". Columns in the Axima and Promsitekh files are located by their headers, so a column shift in a new 1C export breaks nothing; stock is summed across all warehouses.

If a supplier's file is missing altogether, that supplier is simply skipped — the rest are parsed as usual.

**Promsitekh**: the price from the file goes to the customer as is, without a markup; the supplier does not disclose the purchase price, so the manager sees "purchase price not disclosed".

## What is not done yet

- There is no automatic import of price lists from email yet: freshness depends on how quickly a new file lands in the Google Drive folder.
- 11,378 catalog items (38%) have no price filled in at the store. Supplier price lists do not cover them, so there is nowhere to get a price from — such requests go to a manager.
- The EKF API integration is not connected.

## See also

* [[WooCommerce]] — catalog sync
* [[CRM]] — triage of incoming requests
* [[Widget]], [[WhatsApp]] — channels where the assistant works
