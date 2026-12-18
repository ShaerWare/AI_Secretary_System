<!--
source: b2ab31e02f60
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

1. **Main way**: the **Sales** tab in a specific bot's settings (Telegram → select a bot → Sales tab)
2. **Overview panel**: a separate **Sales** page with overall analytics for all funnels

Each bot can have its own independent funnel with:
- A **quiz** (questions with answer options)
- **Segments** (routing users into paths)
- **Agent prompts** (distinct AI assistants for each segment)
- **Follow-up rules** (automatic reminders)
- **Testimonials** (social proof)

## Standalone Sales page

An overview panel with statistics for all funnels.

### Tabs

| Tab | Description |
|---------|----------|
| **Funnel** | Overall funnel statistics across all bots |
| **Segments** | View all segments |
| **Quiz** | View all quiz questions |
| **Testimonials** | Manage testimonials |

### Funnel metrics

| Metric | Description |
|---------|----------|
| **Total Leads** | Total number of leads |
| **Converted Leads** | Converted leads (completed the funnel) |
| **Conversion Rate** | Conversion percentage (converted / total * 100%) |
| **Avg Response Time** | Average bot response time |

## Configuring the funnel in a bot

The **main configuration** is done in **Telegram → [Bot] → Sales**.

### Agent Prompts

System prompts for each funnel segment. Each prompt is a separate AI personality with its own behavior.

| Field | Description |
|------|----------|
| **Prompt Key** | Unique prompt identifier |
| **Name** | Prompt name (for example, "DIY Sales Agent") |
| **Description** | Prompt description |
| **System Prompt** | System prompt text for the LLM |
| **Temperature** | Generation temperature (0.0 - 1.0) |
| **Max Tokens** | Maximum answer length |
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
| **Agent Prompt** | Reference to a prompt_key from Agent Prompts |
| **Description** | Segment description |

#### Available paths

| Path | Description |
|------|----------|
| `diy` | DIY clients (want to build it themselves) |
| `basic` | Basic product |
| `custom` | Custom development |
| `qualified` | Qualified lead |
| `unqualified` | Unqualified lead |
| `needs_analysis` | Needs analysis required |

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
  "agent_prompt": "diy_agent",
  "description": "Experienced users with a limited budget"
}
```

### Follow-up Rules (Automatic messages)

Triggers that send automatic messages after a set time.

| Field | Description |
|------|----------|
| **Rule Key** | Unique rule identifier |
| **Name** | Rule name |
| **Trigger** | Trigger: `segment_enter`, `payment`, `inactivity` |
| **Delay Hours** | Delay before sending (hours) |
| **Message Template** | Message template (supports variables: `{name}`, `{segment}`) |
| **Max Sends** | Maximum number of sends |
| **Enabled** | Enabled/disabled |

#### Rule example

```json
{
  "rule_key": "diy_followup_24h",
  "name": "DIY Follow-up 24h",
  "trigger": "segment_enter",
  "delay_hours": 24,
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
| **Source** | Source (for example, "Telegram", "Email") |
| **Enabled** | Enabled/disabled |

### Hardware Specs

For **TZ Generator** bots (generators of technical specifications) — hardware configuration for recommendations.

| Field | Description |
|------|----------|
| **GPU Models** | Array of supported GPUs |
| **Min RAM GB** | Minimum RAM |
| **Recommended CPU** | Recommended processor |

### A/B Tests

Testing variants of prompts, messages or flows.

| Field | Description |
|------|----------|
| **Test Key** | Unique test key |
| **Variant A** | Variant A (prompt/message) |
| **Variant B** | Variant B (prompt/message) |
| **Active** | Whether the test is active |
| **Stats** | Statistics (impressions, conversions) |

### Subscribers

Bot subscriber statistics.

| Metric | Description |
|---------|----------|
| **Total Subscribers** | Total number of subscribers |
| **Active Today** | Active today |
| **New This Week** | New this week |

### Funnel Analytics

| Section | Description |
|--------|----------|
| **Events** | List of funnel events (quiz_start, quiz_complete, segment_enter, payment_success) |
| **Daily Report** | Daily statistics by event |

### GitHub Config (GitHub integration)

Setting up automatic submission of specifications to GitHub Issues.

| Field | Description |
|------|----------|
| **Repo URL** | GitHub repository URL |
| **Token** | Personal Access Token |
| **Auto Create Issue** | Automatically create an Issue when a specification is generated |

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
| PUT | `.../prompts/{prompt_key}` | Update a prompt |
| DELETE | `.../prompts/{prompt_key}` | Delete a prompt |

### Quiz

| Method | Endpoint | Description |
|-------|----------|----------|
| GET | `.../quiz` | List questions |
| POST | `.../quiz` | Create a question |
| PUT | `.../quiz/{question_key}` | Update a question |
| DELETE | `.../quiz/{question_key}` | Delete a question |

### Segments

| Method | Endpoint | Description |
|-------|----------|----------|
| GET | `.../segments` | List segments |
| POST | `.../segments` | Create a segment |
| PUT | `.../segments/{segment_key}` | Update a segment |
| DELETE | `.../segments/{segment_key}` | Delete a segment |

### Follow-ups

| Method | Endpoint | Description |
|-------|----------|----------|
| GET | `.../followups` | List rules |
| POST | `.../followups` | Create a rule |
| PUT | `.../followups/{rule_key}` | Update a rule |
| DELETE | `.../followups/{rule_key}` | Delete a rule |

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
| GET | `.../hardware` | Get the hardware configuration |
| PUT | `.../hardware` | Update the configuration |

### A/B Tests

| Method | Endpoint | Description |
|-------|----------|----------|
| GET | `.../abtests` | List tests |
| POST | `.../abtests` | Create a test |
| PUT | `.../abtests/{test_key}` | Update a test |
| DELETE | `.../abtests/{test_key}` | Delete a test |

### Subscribers

| Method | Endpoint | Description |
|-------|----------|----------|
| GET | `.../subscribers` | Subscriber statistics |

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

### User Profiles

| Method | Endpoint | Description |
|-------|----------|----------|
| GET | `.../users` | User profiles in the funnel |

### GitHub Config

| Method | Endpoint | Description |
|-------|----------|----------|
| GET | `.../github-config` | Get the GitHub configuration |
| PUT | `.../github-config` | Update the configuration |

## RBAC

- **Admin** — full access to all funnels
- **User/Web** — only their own bots (by `owner_id`)
- **Guest** — read only

---

← [[Telegram]] | [[CRM]] →
