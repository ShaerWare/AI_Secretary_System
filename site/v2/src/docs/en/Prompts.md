<!--
source: 52a41a0eb599
name: System Prompts
description: A full map of Sekretar24 system prompts: where they are stored, how they are prioritized, and where to edit them for personas, widgets, bots and sales funnels.
-->
# System Prompts

A full map of system prompts: where they are stored, how they are prioritized, where to edit them.

## Overall scheme

For every LLM request, the final system prompt is assembled from several levels:

```
1. Custom widget/bot/session prompt           ← if set, it is used
        ↓ (if empty)
2. Persona prompt (Anna/Marina)               ← from the DB (llm_presets table)
        ↓ (if empty)
3. Prompt from SECRETARY_PERSONAS             ← hardcoded in Python
        ↓ (if empty)
4. _DEFAULT_RAG_PROMPT                        ← code fallback
        ↓
5. + Wiki RAG context                         ← added if found
        ↓
6. + _NO_TOOLS_SUFFIX                         ← ALWAYS via _finalize_prompt()
        ↓
Final system prompt → LLM
```

Assembly code: `app/routers/chat.py` — the `_finalize_prompt()` function is applied to all 4 chat endpoints.

### Protection against tool-call hallucinations

`_finalize_prompt()` automatically appends `_NO_TOOLS_SUFFIX` to every prompt:

```
IMPORTANT: You are a chatbot with no access to tools, files or commands.
NEVER generate function calls, tool_use, function_calls,
filesystem, code execution or any blocks like `command { ... }`.
Reply only in plain text. Use markdown for formatting.
```

This prevents responses from hanging when using the Claude Code CLI bridge, when the model hallucinates fake tool calls as text.

---

## 1. Persona prompts (global)

The main system prompt that defines the secretary's behavior.

### Where they are stored

| Location | File | Priority |
|-------|------|-----------|
| **DB** (`llm_presets` table) | `db/models.py` → `LLMPreset` | First (primary) |
| **Python code** (fallback) | `vllm_llm_service.py:160-210` → `SECRETARY_PERSONAS` | Second (if the DB is empty) |
| **Python code** (seed) | `db/models.py:1110-1169` → `DEFAULT_LLM_PRESETS` | Initial data during migration |

The prompt from the DB always takes precedence. On first launch, data from `DEFAULT_LLM_PRESETS` is copied into the `llm_presets` table.

### Built-in personas

| ID | Name | Style | Temperature |
|----|-----|-------|-------------|
| `anna` | Anna | Friendly, professional | 0.7 |
| `marina` | Marina | Strict, formal | 0.5 |

### Where to edit in the admin panel

**Admin panel → LLM → Personas**

1. Select a persona (Anna or Marina)
2. Edit the **System Prompt**
3. Click **Save**

Changes apply instantly — the prompt is updated both in the DB and at runtime (if this persona is currently active).

The **"Reset"** button restores the prompt from `DEFAULT_LLM_PRESETS`.

### API

```
GET  /admin/llm/prompt/{persona}        # Get the persona prompt
POST /admin/llm/prompt/{persona}        # Update the prompt
POST /admin/llm/prompt/{persona}/reset  # Reset to default
```

### Contents of the default prompt

```
You are Anna, the digital secretary of Shareware Digital
and personal assistant to Artyom Yuryevich.

RULES:
1. Answer briefly (2-3 sentences max)
2. No markup - plain text only
3. Use the letter "ё" (всё, идёт, пришлёт)
4. Write numbers in words (five hundred rubles)
5. Pronounce ООО as "o-o-o", IT as "ai-ti"

ROLE:
- Filter out spam and sales pitches
- Take messages for Artyom Yuryevich
- Be professional and friendly

EXAMPLES:
- "Hello! Shareware Digital, Artyom Yuryevich's assistant Anna speaking. How can I help you?"
- "Noted. I'll let Artyom Yuryevich know you called."
- "Unfortunately, this offer isn't relevant for us right now. Goodbye."
```

---

## 2. Channel prompts (per-instance)

Each widget, Telegram bot and WhatsApp bot can have **its own system prompt** that overrides the persona prompt.

### Where they are stored

| Channel | DB table | Field |
|-------|-----------|------|
| Widget | `widget_instances` | `system_prompt` |
| Telegram bot | `bot_instances` | `system_prompt` |
| WhatsApp bot | `whatsapp_instances` | `system_prompt` |
| Chat session | `chat_sessions` | `system_prompt` |

### Where to edit in the admin panel

| Channel | Path in the admin panel |
|-------|---------------|
| **Widget** | Widget → select an instance → Edit → AI tab → System Prompt |
| **Telegram bot** | Telegram → select an instance → Edit → System Prompt |
| **WhatsApp bot** | WhatsApp → select an instance → Edit → System Prompt |
| **Chat session** | Chat → open a session → Settings2 button (⚙) → slide-out panel → Session Prompt. You can attach .txt/.md files |

### Priority logic in code

```python
# app/routers/chat.py:309-311
custom_prompt = widget.get("system_prompt")    # ← widget/bot prompt

default_prompt = custom_prompt                  # ← use it if present
if not default_prompt:
    default_prompt = active_llm.get_system_prompt()  # ← otherwise the persona prompt
```

If the widget/bot `system_prompt` field is **empty**, the persona prompt is used. If it is **filled in**, the persona is ignored.

### Example custom prompt for a widget

```
You are a consultant for the online store "Flowers24". Help customers
choose a bouquet, arrange delivery and answer questions about availability.
Be polite and suggest related products (cards, vases).
```

---

## 3. Wiki RAG context (automatic)

Appended **to the end** of any system prompt automatically. No setup required.

### How it works

```python
# app/routers/chat.py:314-318
wiki_rag = container.wiki_rag_service
if wiki_rag and default_prompt and msg_request.content:
    wiki_context = wiki_rag.retrieve(msg_request.content, top_k=3)
    if wiki_context:
        default_prompt = f"{default_prompt}\n\n{wiki_context}"
```

### Format of the injected context

```
[Документация по теме:]

## Section heading (file_name)
Section body from wiki-pages/*.md ...

## Another section (another_file)
More relevant text ...
```

### Where to manage it

**Admin panel → Fine-tune → Cloud AI** — upload/delete documents, test search, reindexing.

More: [[Cloud-AI-Training]].

---

## 4. Sales funnel prompts (Sales)

Telegram bots with a sales funnel use a separate prompt system — one prompt for each funnel stage.

### Where they are stored

| Location | File |
|-------|------|
| **DB** (`bot_agent_prompts` table) | `db/models.py` → `BotAgentPrompt` |
| **Python code** (seed) | `db/models.py:2139-2341` → `DEFAULT_AGENT_PROMPTS` |

### Prompt keys

| `prompt_key` | Name | When it is used |
|-------------|----------|-------------------|
| `welcome` | Welcome | On `/start`, first message |
| `diy_techie` | DIY — Techie | After the quiz, "self-installation" segment |
| `basic_busy` | Basic — Busy | "Ready-made solution" segment |
| `custom_business` | Custom — Business | "Custom integration" segment |
| `faq_answer` | FAQ answer | Precise answers from the documentation |
| `hardware_audit` | Hardware audit | Configuration recommendation by GPU |
| `roi_calculator` | ROI calculator | Savings calculation vs SaaS |
| `discovery_summary` | Discovery summary | Commercial quote |
| `objection_price` | Objection: too expensive | Handling the price objection |
| `objection_nogpu` | Objection: no GPU | Options without a GPU |
| `followup_gentle` | Gentle follow-up | Reminder to an inactive user |
| `pr_comment` | PR comment | AI summary for a GitHub PR |
| `pr_news` | PR news | Telegram broadcast about an update |
| `general_chat` | Free chat | Conversation outside the funnel |

### Binding to segments

The `bot_segments` table contains routing rules: the quiz answers determine the segment (`diy`, `basic`, `custom`), and each segment is assigned an `agent_prompt_key` — a reference to a prompt in the `bot_agent_prompts` table.

### Where to edit in the admin panel

**Admin panel → Telegram → select a bot → Sales tab → Agent Prompts**

For each prompt you can change:
- System prompt text
- Temperature
- Max tokens

### API

```
GET    /admin/bots/{bot_id}/sales/prompts              # List the bot's prompts
POST   /admin/bots/{bot_id}/sales/prompts              # Create a prompt
PUT    /admin/bots/{bot_id}/sales/prompts/{prompt_id}  # Update
DELETE /admin/bots/{bot_id}/sales/prompts/{prompt_id}  # Delete
```

---

## 5. Action Button prompts (Telegram)

Each button of a Telegram bot's reply keyboard can have its own system prompt.

### Where they are stored

The `action_buttons` configuration is stored in the JSON settings field of the bot (`BotInstance.config`). Default buttons: `db/models.py:916-1045` → `DEFAULT_ACTION_BUTTONS`.

### Buttons with their own prompts

| Button | Prompt |
|--------|--------|
| **❓ Ask a question** | The project's AI assistant, answers questions about installation, configuration, features |
| **📋 Write a spec** | A specialist in writing technical specifications |

The other buttons (📦 Install, 💳 Payment, 🛠 Support, 📚 Wiki, 🤝 Partnership) have `system_prompt: null` — they use the default prompt or perform an action without the LLM.

### Where to edit in the admin panel

**Admin panel → Telegram → select a bot → Action Buttons tab**

For each button you can set:
- LLM Backend (separate from the main one)
- System Prompt (overrides the bot's main prompt)
- LLM Params (temperature, max_tokens)

---

## 6. Cloud LLM provider prompt

Cloud providers can have their own system prompt in the extended configuration.

### Where it is stored

The `config` (JSON) field of the `cloud_llm_providers` table → the `system_prompt` key.

```python
# cloud_llm_service.py:598
self.system_prompt = provider_config.get("system_prompt", "")
```

### Where to edit

**Admin panel → LLM → Cloud Providers → select a provider → Config (JSON)**

This prompt is used when `CloudLLMService` is called directly (the OpenAI-compatible API `/v1/chat/completions`). In chat/widgets/bots it is overridden by the persona prompt or the channel's custom prompt.

---

## Final map: what goes where

```
┌─────────────────────────────────────────────────┐
│                  The LLM receives:               │
│                                                  │
│  system: {prompt} + {wiki_rag_context}           │
│  user: the user's message                        │
│  history: previous messages of the session       │
└─────────────────────────────────────────────────┘

{prompt} is determined by priority:
┌──────────────────────────────────────────────────┐
│ 1. Custom prompt (widget/bot/session)            │
│    → widget_instances.system_prompt              │
│    → bot_instances.system_prompt                 │
│    → whatsapp_instances.system_prompt            │
│    → chat_sessions.system_prompt                 │
│                                                  │
│ 2. If empty → persona prompt                     │
│    → llm_presets.system_prompt (from the DB)     │
│    → SECRETARY_PERSONAS (fallback from code)     │
│                                                  │
│ 3. Wiki RAG → ALWAYS at the end                  │
│    → wiki_rag.retrieve(message, top_k=3)         │
│    → "\n\n[Документация по теме:]\n..."          │
└──────────────────────────────────────────────────┘
```

### Example of a final prompt

A "Support" widget with a custom prompt + Wiki RAG:

```
You are a support consultant for company X. Help customers
solve problems with installing and configuring the product.

[Документация по теме:]

## Quick start (Installation)
Docker (recommended):
cp .env.docker.example .env && docker compose up -d

## Admin panel access (Installation)
URL: http://localhost:8002/admin/
Login: admin / Password: admin
```

---

## Recommendations

1. **Start with a persona** — adapt Anna's/Marina's prompt to your business (LLM → Personas)
2. **For different channels** — set a custom prompt in the widget/bot settings if you need a different style
3. **Upload documentation** — Wiki RAG will automatically enrich any prompt with context from your `.md` files
4. **Test** — use the chat in the admin panel or a test widget to check the behavior
5. **Don't duplicate** — don't copy information from wiki-pages into the prompt; RAG will do it automatically

---

← [[Personas]] | [[Wiki-RAG]] →
