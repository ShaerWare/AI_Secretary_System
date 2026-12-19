<!--
source: c5efa587afc3
name: Assistant Personas
description: A persona is an LLM preset: a system prompt plus generation parameters that you bind to a chat, widget, mobile assistant or Telegram bot.
-->
# Assistant Personas

A persona is an **LLM preset**: a system prompt plus generation parameters. A persona can be bound to a chat, a widget, a mobile assistant or a Telegram bot, and it then defines how the assistant answers.

## The key point about how it works

A binding stores **only the preset id**. The prompt and parameters are re-read from the database on every message — there are no snapshot copies. So an edit to a persona in the LLM section applies immediately in all bound chats and channels, without recreating sessions or restarting bots.

| Where the binding is stored | Field | "No persona" |
|---|---|---|
| Chat session | `chat_sessions.llm_persona` | `NULL` |
| Widget / mobile instance / Telegram bot | `llm_persona` | empty string |

The presets themselves live in the `llm_presets` table; the resolver is `modules/llm/persona.py`.

## System prompt priority

`modules/chat/facade.py:_build_prompt`:

1. Explicit override from the request (`llm_override.system_prompt`)
2. The chat's or instance's own prompt
3. **The persona prompt**
4. `prompts/platform-agent.md` (path via `PLATFORM_AGENT_PROMPT_FILE`) — except for client channels (widget, Telegram, WhatsApp) and "clean" assistants (the user's own assistants and «My assistant»: without their own prompt they have no system prompt at all)
5. The LLM service prompt

The persona sits below the own prompt — local settings always win; and above platform-agent — so binding a persona really changes the answers.

## Generation parameters

If a persona is bound, `temperature`, `max_tokens`, `top_p`, `repetition_penalty` are taken from it. Explicit `llm_params` of the instance override the persona's values.

Parameters are passed **on every call** (`generate_response_from_messages(..., params=...)`) rather than written into the service: the LLM service is a singleton shared by all parallel chats, and writing one chat's parameters into it would spoil the others. This is supported in `VLLMLLMService`, `CloudLLMService`, `OpenAICompatibleProvider` and `GeminiProvider` (for Gemini the parameters go into `generation_config`; `repetition_penalty` is dropped — the API has no equivalent).

## Where it is configured

### LLM section — editing the personas themselves

**Admin Panel → LLM → Secretary Personas.** Full CRUD: id, name, description, system prompt and all four generation parameters. New personas are created here too — **no code changes needed** (the old hardcoded `SECRETARY_PERSONAS` in `vllm_llm_service.py` remains only as the source of defaults for the initial table fill).

The "Reset" button returns the preset's prompt to the value from `DEFAULT_LLM_PRESETS`.

### Chat — binding and editing in place

**Chat settings (gear icon) → "Session Prompt" tab → "Persona" block:**

- a dropdown of personas or "— no persona —";
- a hint line showing where the prompt currently comes from;
- an editor for the persona prompt and its parameters;
- **"Save to persona"** — the edit goes into the preset and applies to everyone subscribed to it (requires `llm:edit` permission);
- **"This chat only"** — the text is copied into the session prompt, the persona is not changed;
- **"Back to persona prompt"** — remove the local override.

### Channels

**Admin Panel → Widgets / Mobile App / Telegram → AI tab.** A dropdown of personas (the real list from the database, not two hardcoded names). The instance card always shows the prompt, labeled with its source: the instance's own prompt, the persona prompt or the platform prompt.

## Built-in personas

The table is filled from `DEFAULT_LLM_PRESETS` on first access:

| id | Name | Style |
|---|---|---|
| `anna` | Anna | Friendly, concise |
| `marina` | Marina | Formal, professional |

Both are designed for the phone scenario: short answers without Markdown, numbers spelled out in words, the letter «ё». For chats and widgets, [[role prompts|Prompts]] or your own persona are usually a better fit.

## API

| Method | Endpoint | Permissions |
|---|---|---|
| `GET` | `/admin/chat/personas` | `chat:view` — list for the picker in the chat |
| `GET` | `/admin/llm/presets` | `llm:view` — full list of presets |
| `POST` / `PUT` / `DELETE` | `/admin/llm/presets[/{id}]` | `llm:edit` — CRUD |
| `GET` / `POST` | `/admin/llm/prompt/{persona}` | `llm:view` / `llm:edit` — persona prompt |
| `POST` | `/admin/llm/prompt/{persona}/reset` | `llm:edit` — reset to default |
| `PUT` | `/admin/chat/sessions/{id}` | `chat:edit` — `llm_persona` field |

A separate `/admin/chat/personas` is needed so the picker works for users without access to the LLM section. Editing the persona itself remains a privileged operation.

## Migration

`scripts/migrate_persona_binding.py` adds `chat_sessions.llm_persona` and **clears** `llm_persona` on existing widgets, mobile instances and bots.

The clearing is intentional: for many releases the field defaulted to `anna` but was read by nobody. If the system started honoring it retroactively, all live widgets without their own prompt would suddenly start talking with the secretary's phone prompt. After the migration a persona is enabled explicitly. Supports `--dry-run`.

## Limitations

- WhatsApp instances do not have an `llm_persona` column yet.
- The `SECRETARY_PERSONA` env variable affects only the global persona of the LLM service (legacy `/chat` paths, telephony), not chat sessions.

---

← [[Wiki-RAG]] | [[Prompts]] | [[API-Reference]] →
