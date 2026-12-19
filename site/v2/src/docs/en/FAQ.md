<!--
source: 6a185593d959
name: Quick Answers (FAQ)
description: Manage a base of common questions with predefined answers: exact and partial matching, instant replies without calling the LLM.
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

## FAQ entries

There is no separate FAQ page in the admin panel (the **Wiki** section shows knowledge base documents) — FAQ entries are managed through the API, and export/import is in the **Settings** section.

| Field | Description |
|---------|----------|
| **Question (trigger)** | Question text |
| **Answer** | Predefined answer |
| **Active** | Whether the entry is enabled (disabled entries take no part in the search) |

## Question patterns

### Exact match

```
Как связаться с поддержкой?
```

Case-insensitive comparison; the characters `?!.,` at the end of the message are dropped.

### Partial match

If there is no exact match, an entry fires when the question text is contained in the user's message (or the message in the question text). The first matching entry fires. There are no `*` wildcards or regular expressions.

### Variables in the answer

The answer text substitutes `{current_time}` (HH:MM), `{current_date}` (DD.MM.YYYY) and `{day_of_week}` (the day of the week in Russian).

## CRUD operations

### Adding

`POST /admin/faq` with the body `{"trigger": "question text", "response": "answer"}`.

### Editing

`PUT /admin/faq/{trigger}` with the same body (the question itself can be changed too).

### Deleting

`DELETE /admin/faq/{trigger}`.

## Testing

Check whether the FAQ fires on a question:

**API:** `POST /admin/faq/test` with the body `{"text": "question text"}`

Result:
- **Found** — `{"match": true, "response": "answer"}`
- **Not found** — `{"match": false, "response": null}`

## Import / Export

### Export

**Settings → Export → «FAQ Only»** downloads all FAQ entries as JSON (or «Full Configuration» — the FAQ together with presets and LLM parameters).

### Import

1. **Settings → Import**
2. Select a JSON file with `"type": "faq"`, where `data` is a dictionary `{"question": "answer"}`

### JSON format

```json
{
  "version": "1.0",
  "exportedAt": "2026-01-01T00:00:00.000Z",
  "type": "faq",
  "data": {
    "faq": {
      "как связаться с поддержкой": "Напишите на support@example.com"
    }
  }
}
```

## Hot reload

`POST /admin/faq/reload` refreshes the FAQ in memory from the DB without a restart (adding, changing and deleting entries through the API does this automatically).

## Interaction with Wiki RAG

The FAQ is checked **before** Wiki RAG. Answer priority:
1. FAQ (exact or partial match) → instant answer
2. Wiki RAG (semantic search over wiki-pages/) → context for the LLM
3. LLM without additional context

## API

| Endpoint | Description |
|----------|----------|
| `GET /admin/faq` | All active FAQ entries: `{"faq": {"question": "answer"}}` |
| `POST /admin/faq` | Add an entry |
| `PUT /admin/faq/{trigger}` | Update an entry |
| `DELETE /admin/faq/{trigger}` | Delete an entry |
| `POST /admin/faq/reload` | Hot reload |
| `POST /admin/faq/test` | Test a match |

---

← [[TTS]] | [[Finetune]] →
