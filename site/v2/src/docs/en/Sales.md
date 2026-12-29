<!--
source: 7d17649a5ef6
name: Telegram Sales Funnel
title: Sales Funnel in a Telegram Bot: Quizzes and Segments — Sekretar24
description: A sales funnel for Telegram bots: quizzes, user segments, a separate AI agent prompt per segment, follow-up messages and conversion analytics.
-->
# Sales Funnel

Managing the sales funnel for Telegram bots: quizzes, segmentation, agent prompts, follow-up messages and conversion analytics.

## Screenshot

<!-- Insert a screenshot of the Sales page -->
![Sales](images/sales.png)

## Concept

The sales funnel is built into **Telegram bots**. It is configured in two ways:

1. **Main way**: the **Funnel** tab in a specific bot's settings (Telegram → select a bot → Funnel tab)
2. **Overview panel**: a separate **Sales** page — an overview of the sections and a hint on where to configure them

Each bot can have its own independent funnel with:
- A **quiz** (questions with answer options)
- **Segments** (routing users into paths)
- **Agent prompts** (distinct AI assistants for each segment)
- **Follow-up rules** (automatic reminders)
- **Testimonials** (social proof)

## Standalone Sales page

An overview panel. Combined statistics for all funnels are not wired up on it yet (the counters show 0) — the data and settings live in the **Funnel** tab of a specific bot.

### Tabs

| Tab | Description |
|---------|----------|
| **Funnel** | Description of the funnel stages |
| **Segments** | Description of segmentation |
| **Quiz** | Description of quiz questions |
| **Testimonials** | Description of testimonials |

### Funnel metrics

| Metric | Description |
|---------|----------|
| **Total leads** | Total number of leads |
| **Converted** | Converted leads (completed the funnel) |
| **Conversion** | Conversion percentage (converted / total * 100%) |
| **Response time** | Average bot response time |

## Configuring the funnel in a bot

The **main configuration** is done in **Telegram → [Bot] → Funnel**. Sections of the tab: «Agent Prompts», «Quiz», «Segments», «Follow-ups», «Testimonials», «Hardware», «Funnel», «Subscribers», «GitHub». A/B tests and user profiles are available only through the API.

### Agent Prompts

System prompts for each funnel segment. Each prompt is a separate AI personality with its own behavior.

| Field | Description |
|------|----------|
| **Prompt Key** | Unique prompt identifier |
| **Name** | Prompt name (for example, "DIY Sales Agent") |
| **Description** | Prompt description |
| **System Prompt** | System prompt text for the LLM |
| **Temperature** | Generation temperature (0.0 - 1.0) |
| **Max Tokens** | Maximum answer length (1024 by default) |
| **Enabled** | Enabled/disabled |
| **Order** | Display order |

#### Prompt example

```json
{
  "prompt_key": "diy_agent",
  "name": "DIY Sales Agent",
  "description": "For users who want to build the bot themselves",
  "system_prompt": "You are a technical consultant. You help users choose a stack...",
  "temperature": 0.7,
  "max_tokens": 500,
  "enabled": true,
  "order": 1
}
```

### Quiz Questions

Questions with answer options, shown in Telegram as inline buttons.

| Field | Description |
|------|----------|
| **Question Key** | Unique question key |
| **Text** | Question text |
| **Order** | Display order (1, 2, 3...) |
| **Enabled** | Enabled/disabled |
| **Options** | Array of answer options (see below) |

#### Option structure

```json
{
  "label": "Up to 100k ₽",
  "value": "low",
  "icon": "📉"
}
```

| Field | Description |
|------|----------|
| **label** | Button text |
| **value** | Value for match_rules |
| **icon** | Emoji icon |

### Segments

Rules for routing users into paths based on their quiz answers.

| Field | Description |
|------|----------|
| **Segment Key** | Unique segment identifier |
| **Name** | Segment name |
| **Path** | Segment path (see below) |
| **Match Rules** | JSON rules for matching quiz answers |
| **Priority** | Rule priority |
| **Agent Prompt Key** | Reference to a prompt_key from Agent Prompts |
| **Description** | Segment description |
| **Enabled** | Enabled/disabled |

#### Available paths

| Path | Description |
|------|----------|
| `diy` | DIY clients (want to build it themselves) |
| `basic` | Basic product |
| `custom` | Custom development |

#### Segment example

```json
{
  "segment_key": "diy_segment",
  "name": "DIY Clients",
  "path": "diy",
  "match_rules": {
    "budget_q1": "low",
    "experience_q2": "advanced"
  },
  "agent_prompt_key": "diy_agent",
  "description": "Experienced users with a limited budget"
}
```

### Follow-up Rules (Automatic messages)

Triggers that send automatic messages after a set time.

| Field | Description |
|------|----------|
| **Name** | Rule name |
| **Trigger** | Trigger event; in the default rules: `clicked_github_no_return`, `viewed_price_no_action`, `inactive_7_days` |
| **Delay Hours** | Delay before sending (hours) |
| **Segment Filter** | Segment the rule applies to |
| **Message Template** | Message template (supports variables: `{name}`, `{segment}`) |
| **Buttons** | Buttons under the message |
| **Max Sends** | Maximum number of sends (2 by default) |
| **Enabled** | Enabled/disabled |
| **Order** | Order |

#### Rule example

```json
{
  "name": "GitHub without return (24h)",
  "trigger": "clicked_github_no_return",
  "delay_hours": 24,
  "segment_filter": "diy",
  "message_template": "Hi, {name}! Need help with the setup?",
  "max_sends": 1,
  "enabled": true
}
```

### Testimonials

Social proof to build trust.

| Field | Description |
|------|----------|
| **Author** | Testimonial author's name |
| **Text** | Testimonial text |
| **Rating** | Rating (1-5 stars) |
| **Enabled** | Enabled/disabled |
| **Order** | Order |

### Hardware Specs

For **TZ Generator** bots (generators of technical specifications) — a "GPU → recommendations" matrix (the «Hardware» section). Each entry is one graphics card.

| Field | Description |
|------|----------|
| **GPU Name** | Graphics card model |
| **GPU VRAM GB** | Video memory size |
| **GPU Family** | GPU family |
| **Recommended LLM / TTS / STT** | Recommended models (TTS defaults to `xtts`, STT to `whisper`) |
| **Quality Stars** | Quality rating (stars) |
| **Speed Note / Notes** | Speed note and remarks |
| **Enabled / Order** | Enabled / order |

### A/B Tests

Testing variants of prompts, messages or flows.

| Field | Description |
|------|----------|
| **Name** | Test name |
| **Test Key** | Unique test key |
| **Variants** | Variants (JSON) |
| **Metric** | Target metric |
| **Min Sample** | Minimum sample size (100 by default) |
| **Active** | Whether the test is active |
| **Results** | Results |

### Subscribers

Subscribers to the bot's project news: a list marked «Active» / «Unsubscribed», a count of active subscribers, and broadcasting — select subscribers (or «Select all»), enter the text and click «Send message».

### Funnel Analytics

| Section | Description |
|--------|----------|
| **Events** | List of funnel events (quiz_start, quiz_complete, segment_enter, payment_success) |
| **Daily Report** | Daily statistics by event |

### GitHub Config (GitHub integration)

GitHub webhook settings: the bot comments on PRs and sends subscribers a news post — the `## NEWS` section of the merged PR's description.

Each bot has its own subscribers and its own settings: to get the news in two bots, fill in the «GitHub» section of both. The post has an **«Unsubscribe from news»** button (its label is in Russian); anyone who has blocked the bot is dropped from the list automatically.

| Field | Description |
|------|----------|
| **Repo Owner / Repo Name** | GitHub repository |
| **GitHub Token** | Personal Access Token |
| **Webhook Secret** | Webhook secret |
| **Comment Enabled / Comment Prompt** | PR comments and the prompt for them |
| **Broadcast Enabled / Broadcast Prompt** | Subscriber broadcasts and the prompt for them |
| **Events** | Events (`opened`, `merged` by default) |

### User Profiles

Viewing the state of users in the funnel.

| Field | Description |
|------|----------|
| **User ID** | Telegram User ID |
| **Segment** | Current segment |
| **State** | FSM state |
| **Quiz Answers** | Quiz answers |

### Discovery Responses

Users' answers to discovery questions (for TZ Generator bots).

## FSM (Finite state machine)

The funnel uses FSM states to track the user's progress:

```
start → quiz → segment → conversation
```

| State | Description |
|-----------|----------|
| **start** | The user started the bot |
| **quiz** | Taking the quiz |
| **segment** | Segment determined, talking to the agent prompt |
| **conversation** | Free conversation |

## API endpoints

All funnel endpoints live under **`/admin/telegram/instances/{id}/...`**

### Agent Prompts

| Method | Endpoint | Description |
|-------|----------|----------|
| GET | `.../prompts` | List all prompts |
| POST | `.../prompts` | Create a prompt |
| PUT | `.../prompts/{prompt_id}` | Update a prompt |
| DELETE | `.../prompts/{prompt_id}` | Delete a prompt |

### Quiz

| Method | Endpoint | Description |
|-------|----------|----------|
| GET | `.../quiz` | List questions |
| POST | `.../quiz` | Create a question |
| PUT | `.../quiz/{question_id}` | Update a question |
| DELETE | `.../quiz/{question_id}` | Delete a question |

### Segments

| Method | Endpoint | Description |
|-------|----------|----------|
| GET | `.../segments` | List segments |
| POST | `.../segments` | Create a segment |
| PUT | `.../segments/{segment_id}` | Update a segment |
| DELETE | `.../segments/{segment_id}` | Delete a segment |

### Follow-ups

| Method | Endpoint | Description |
|-------|----------|----------|
| GET | `.../followups` | List rules |
| POST | `.../followups` | Create a rule |
| PUT | `.../followups/{rule_id}` | Update a rule |
| DELETE | `.../followups/{rule_id}` | Delete a rule |
| GET | `.../followups/queue` | Follow-up send queue |

### Testimonials

| Method | Endpoint | Description |
|-------|----------|----------|
| GET | `.../testimonials` | List testimonials |
| POST | `.../testimonials` | Create a testimonial |
| PUT | `.../testimonials/{id}` | Update a testimonial |
| DELETE | `.../testimonials/{id}` | Delete a testimonial |

### Hardware Specs

| Method | Endpoint | Description |
|-------|----------|----------|
| GET | `.../hardware` | List entries |
| POST | `.../hardware` | Add an entry |
| PUT | `.../hardware/{spec_id}` | Update an entry |
| DELETE | `.../hardware/{spec_id}` | Delete an entry |
| GET | `.../hardware/audit?gpu=...` | Find recommendations by GPU name |

### A/B Tests

| Method | Endpoint | Description |
|-------|----------|----------|
| GET | `.../abtests` | List tests |
| POST | `.../abtests` | Create a test |
| PUT | `.../abtests/{test_id}` | Update a test |
| DELETE | `.../abtests/{test_id}` | Delete a test |

### Subscribers

| Method | Endpoint | Description |
|-------|----------|----------|
| GET | `.../subscribers` | List subscribers |
| GET | `.../subscribers/stats` | Number of active subscribers |
| POST | `.../broadcast` | Broadcast to selected subscribers |

### Funnel Events

| Method | Endpoint | Description |
|-------|----------|----------|
| GET | `.../events` | List funnel events |
| GET | `.../funnel` | Overall funnel statistics |
| GET | `.../funnel/daily` | Daily statistics |

### Discovery

| Method | Endpoint | Description |
|-------|----------|----------|
| GET | `.../discovery` | Answers to discovery questions |
| GET | `.../discovery/{user_id}` | A specific user's answers |

### User Profiles

| Method | Endpoint | Description |
|-------|----------|----------|
| GET | `.../users` | User profiles in the funnel |
| GET | `.../users/{user_id}` | User profile |
| DELETE | `.../users/{user_id}` | Delete a profile |

### GitHub Config

| Method | Endpoint | Description |
|-------|----------|----------|
| GET | `.../github-config` | Get the GitHub configuration |
| PUT | `.../github-config` | Update the configuration |

## RBAC

Access is governed by the `sales` module permissions (see [[RBAC]]): reading — `sales:view`, changes — `sales:edit`.

- **Admin** — full access to all funnels
- **User/Web** — read and change
- **Guest** — read only

---

← [[Telegram]] | [[CRM]] →
