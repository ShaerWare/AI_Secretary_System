<!--
source: 329ba3cb1f3b
name: System Prompts
description: A full map of Sekretar24 system prompts: where they are stored, how they are prioritized, and where to edit them for personas, widgets, bots and sales funnels.
-->
# System Prompts

A full map of system prompts: where they are stored, how they are prioritized, where to edit them.

## Overall scheme

For every LLM request, the final system prompt is assembled from several levels:

```
1. Explicit override from the request / custom widget/bot/session prompt  ← if set, it is used
        ↓ (if empty)
2. Prompt of the linked persona                ← from the DB (llm_presets table), see [[Personas]]
        ↓ (if empty)
3. prompts/platform-agent.md                   ← not for client channels (widget/Telegram/WhatsApp)
                                                 and not for the user's "blank" assistants
        ↓ (if empty)
4. LLM service prompt                          ← the service's active persona (SECRETARY_PERSONAS)
        ↓ (if empty)
5. _DEFAULT_RAG_PROMPT                         ← code fallback
        ↓
6. + Wiki RAG context                          ← one-shot; in agentic mode — via the knowledge_search tool
        ↓
7. + session context files, web search results
        ↓
8. + suffix via _finalize_prompt()             ← _NO_TOOLS_SUFFIX if there are no tools
        ↓
Final system prompt → LLM
```

Assembly code: `modules/chat/facade.py` — the `_build_prompt()` and `_finalize_prompt()` functions, shared by all chat endpoints.

### Protection against tool-call hallucinations

`_finalize_prompt()` appends `_NO_TOOLS_SUFFIX` to the prompt if the model is given no tools (with agentic RAG or web search, a description of the tools is appended instead, see [[Agentic-RAG]]):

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
| **DB** (`llm_presets` table) | `modules/llm/models.py` → `LLMPreset` | First (primary) |
| **Python code** (fallback) | `vllm_llm_service.py` → `SECRETARY_PERSONAS` | Second (if the DB is empty) |
| **Python code** (seed) | `modules/llm/models.py` → `DEFAULT_LLM_PRESETS` | Initial data during migration |

The prompt from the DB always takes precedence. On first launch, data from `DEFAULT_LLM_PRESETS` is copied into the `llm_presets` table.

### Built-in personas

| ID | Name | Style | Temperature |
|----|-----|-------|-------------|
| `anna` | Anna | Friendly, professional | 0.7 |
| `marina` | Marina | Strict, formal | 0.5 |

### Where to edit in the admin panel

**Admin panel → LLM → Secretary Personas**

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

Each widget, Telegram bot, WhatsApp bot and mobile app assistant can have **its own system prompt** that overrides the persona prompt.

### Where they are stored

| Channel | DB table | Field |
|-------|-----------|------|
| Widget | `widget_instances` | `system_prompt` |
| Telegram bot | `bot_instances` | `system_prompt` |
| WhatsApp bot | `whatsapp_instances` | `system_prompt` |
| Mobile assistant | `mobile_app_instances` | `system_prompt` |
| Chat session | `chat_sessions` | `system_prompt` |

### Where to edit in the admin panel

| Channel | Path in the admin panel |
|-------|---------------|
| **Widget** | Widget → select an instance → Edit → AI tab → System Prompt |
| **Telegram bot** | Telegram → select an instance → Edit → System Prompt |
| **WhatsApp bot** | WhatsApp → select an instance → Edit → System Prompt |
| **Chat session** | Assistants → open a session → Settings2 button (⚙) → slide-out panel → «Session Prompt» tab. .txt/.md files are attached in the «Context Files» tab |

### Priority logic in code

```python
# modules/chat/facade.py: _build_prompt()
prompt = explicit or session.get("system_prompt")   # ← widget/bot/session prompt
if not prompt and persona:
    prompt = persona.system_prompt                  # ← otherwise the persona prompt
if not prompt and _is_blank_assistant(session):
    return None                                     # ← "blank" assistant: no prompt
if not prompt and session.get("source") not in _CLIENT_CHANNELS:
    prompt = _load_platform_agent_prompt()          # ← platform-agent.md
if not prompt and hasattr(llm, "get_system_prompt"):
    prompt = llm.get_system_prompt()                # ← LLM service prompt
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

Appended **to the end** of the system prompt automatically if collections are selected for the chat/channel (`rag_mode` is not `none`). If the model supports tools, it searches by itself through `knowledge_search` instead — see [[Agentic-RAG]].

### How it works

```python
# modules/chat/facade.py: _inject_rag_context()
wiki_context = wiki_rag.retrieve_multi(user_content, collection_ids, top_k=7, max_chars=4000)
base = base_prompt or _DEFAULT_RAG_PROMPT
if wiki_context:
    return f"{base}{rag_instruction}\n{wiki_context}"   # "КОНТЕКСТ ИЗ БАЗЫ ЗНАНИЙ…" (knowledge base context)
return f"{base}{no_context_instruction}"               # "не найдено… НЕ выдумывай" (nothing found, do not make things up)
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
| **DB** (`bot_agent_prompts` table) | `modules/channels/telegram/models.py` → `BotAgentPrompt` |
| **Python code** (seed) | `modules/channels/telegram/models.py` → `DEFAULT_AGENT_PROMPTS` |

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

**Admin panel → Telegram → select a bot → «Funnel» tab → «Agent Prompts»**

For each prompt you can change:
- System prompt text
- Temperature
- Max tokens

### API

```
GET    /admin/telegram/instances/{instance_id}/prompts              # List the bot's prompts
POST   /admin/telegram/instances/{instance_id}/prompts              # Create a prompt
PUT    /admin/telegram/instances/{instance_id}/prompts/{prompt_id}  # Update
DELETE /admin/telegram/instances/{instance_id}/prompts/{prompt_id}  # Delete
```

---

## 5. Action Button prompts (Telegram)

Each button of a Telegram bot's reply keyboard can have its own system prompt.

### Where they are stored

The `action_buttons` configuration is stored in the JSON settings field of the bot (`BotInstance.config`). Default buttons: `modules/channels/telegram/models.py` → `DEFAULT_ACTION_BUTTONS`.

### Buttons with their own prompts

| Button | Prompt |
|--------|--------|
| **❓ Ask a question** | The project's AI assistant, answers questions about installation, configuration, features |
| **📋 Calculate an order** | A specialist in writing technical specifications |

The other buttons (📦 Install it yourself, 💳 Payment, 🛠 Support, 📚 Wiki, 📰 News, 🚀 Start) have `system_prompt: null` — they use the default prompt or perform an action without the LLM.

### Where to edit in the admin panel

**Admin panel → Telegram → select a bot → «Buttons» tab**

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
# cloud_llm_service.py (CloudLLMService.__init__)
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
│    → mobile_app_instances.system_prompt          │
│    → chat_sessions.system_prompt                 │
│                                                  │
│ 2. If empty → linked persona prompt              │
│    → llm_presets.system_prompt (from the DB)     │
│ 3. If empty → platform-agent.md (not for         │
│    client channels), then the LLM service prompt │
│                                                  │
│ 4. Wiki RAG → at the end (one-shot mode)         │
│    → retrieve(message, top_k=7, max_chars=4000)  │
│    → "[Документация по теме:]\n..."              │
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

1. **Start with a persona** — adapt Anna's/Marina's prompt to your business (LLM → Secretary Personas)
2. **For different channels** — set a custom prompt in the widget/bot settings if you need a different style
3. **Upload documentation** — Wiki RAG will automatically enrich any prompt with context from your `.md` files
4. **Test** — use the chat in the admin panel or a test widget to check the behavior
5. **Don't duplicate** — don't copy information from wiki-pages into the prompt; RAG will do it automatically

---

← [[Personas]] | [[Wiki-RAG]] →
