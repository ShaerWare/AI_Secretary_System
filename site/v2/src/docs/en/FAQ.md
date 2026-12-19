<!--
source: 0a111f09705f
name: Quick Answers (FAQ)
description: Manage a base of common questions with predefined answers: exact, wildcard and regex matching, instant replies without calling the LLM.
-->
# FAQ (Quick Answers)

Manage a base of common questions for instant answers without calling the LLM.

> **Workspace filtering:** FAQ entries are filtered by `workspace_id` from the JWT. The Redis FAQ cache is used only when there is no workspace filter. System calls (LLM FAQ reload, startup) load the global dictionary without filtering.

## Concept

The FAQ provides instant answers to frequent questions:

1. A user asks a question (from the chat, a bot, a widget)
2. The system looks for a match in the FAQ base
3. **Found** → instant answer (0 ms, no LLM)
4. **Not found** → request to the LLM (+ Wiki RAG context, if configured)

This saves tokens/resources and gives predictable answers to typical questions.

## FAQ table

All entries are shown in a table:

| Column | Description |
|---------|----------|
| **Question (trigger)** | Pattern or exact text |
| **Answer** | Predefined answer |
| **Priority** | Check order (higher number = checked earlier) |
| **Active** | Whether the entry is enabled |
| **Actions** | Edit / Delete |

## Question patterns

### Exact match

```
Как связаться с поддержкой?
```

Fires only on the exact text.

### Keywords (wildcard)

```
*поддержка*
*контакт*связаться*
```

The `*` character matches any number of characters.

### Regular expressions

```
/^(как|где) (связаться|найти)/i
```

Full regex support with flags. Syntax: `/pattern/flags`.

## CRUD operations

### Adding

1. Click "Add FAQ"
2. Enter the trigger (question pattern)
3. Enter the answer (Markdown is supported)
4. Set the priority (100 by default)
5. Save

### Editing

Click the edit icon → modal window → save.

### Deleting

Click the trash icon → confirm.

## Testing

The "FAQ Test" section lets you check how it works:

1. Enter a test question
2. Click "Test"
3. Result:
   - **Found** — trigger, answer, search time
   - **Not found** — "FAQ match not found"

**API:** `POST /admin/faq/test` with the body `{"question": "question text"}`

## Import / Export

### Export

The "Export" button downloads all FAQ entries as JSON.

### Import

1. Click "Import"
2. Select a JSON file
3. Confirm

### JSON format

```json
[
  {
    "trigger": "Как связаться с поддержкой?",
    "response": "Напишите на support@example.com",
    "priority": 100,
    "enabled": true
  }
]
```

## Hot reload

The "Reload" button (`POST /admin/faq/reload`) refreshes the FAQ in memory from the DB without a restart.

## Interaction with Wiki RAG

The FAQ is checked **before** Wiki RAG. Answer priority:
1. FAQ (exact/wildcard/regex match) → instant answer
2. Wiki RAG (semantic search over wiki-pages/) → context for the LLM
3. LLM without additional context

## API

| Endpoint | Description |
|----------|----------|
| `GET /admin/faq` | List all FAQ entries |
| `POST /admin/faq` | Add an entry |
| `PUT /admin/faq/{trigger}` | Update an entry |
| `DELETE /admin/faq/{trigger}` | Delete an entry |
| `POST /admin/faq/reload` | Hot reload |
| `POST /admin/faq/test` | Test a match |
| `GET /admin/faq/export` | Export to JSON |

---

← [[TTS]] | [[Finetune]] →
