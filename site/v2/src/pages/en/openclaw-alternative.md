<!--
name: An OpenClaw and Hermes Agent alternative for companies
nav: OpenClaw alternative
title: OpenClaw and Hermes Agent alternative for business — self-hosted
description: A self-hosted OpenClaw and Hermes Agent alternative for companies: local model, staff roles, email, SMS, calls, quotes. Compared with Dots and Claude Code.
-->

OpenClaw and Hermes Agent are open-source **personal** AI agents: you install them on your own computer or VPS and connect them to messengers and a local model. Sekretar24 works the same way — open source (MIT), your server, a local model — but it is built **for a company**: staff roles and permissions, separate workspaces, email, SMS and phone calls, quotes from a live catalog, and a person approves everything that goes to a customer. Below is an honest, fact-based comparison as of December 2026, with sources.

## In short: which to choose

- **You need an assistant for yourself** — email, notes, your own tasks, experimenting with skills: OpenClaw or Hermes Agent will do, with huge communities and dozens of integrations.
- **You need an assistant for a company** — several employees with different rights, customers on WhatsApp and Telegram, email, phone, prices only from the catalog: that is what Sekretar24 is for.
- **You need a coding agent** — that is a different class: Claude Code, Codex CLI, Antigravity, opencode. Sekretar24 can use some of them as its "brain" — see [below](#console-agents-and-the-harness).

## OpenClaw, Hermes Agent and Sekretar24

| | OpenClaw | Hermes Agent | Sekretar24 |
|---|---|---|---|
| Made by | community, author Peter Steinberger; project handed to a foundation | Nous Research | Shaerware |
| Code | open, MIT | open, MIT | open, MIT |
| Where it runs | your computer or VPS | your computer or VPS; a cloud Hermes Cloud also exists | your server or computer |
| Local model | yes, via Ollama | yes: Ollama, vLLM, llama.cpp, LM Studio | yes: llama.cpp, vLLM, Strata |
| Built for | a personal agent, with a "shared" mode | "single-tenant personal agent" — one owner | a company: roles and permissions per section, workspaces |
| Messengers | WhatsApp, Telegram, Discord, Slack, Teams, Signal and more | Telegram, WhatsApp, Discord, Slack, Signal | WhatsApp, Telegram, website widget |
| Email | not in the channel list | yes | yes, with attachments both ways |
| Phone calls | not in the channel list | not in the channel list | yes, via a GSM modem: recording, transcript, summary |
| SMS | not confirmed | not in the channel list | yes, answered by the model |
| Quotes from a catalog with approval | not out of the box | not out of the box | yes |
| Price | free | free; models from your provider | free; turnkey setup 5,000 ₽ |

Sources: [OpenClaw on GitHub](https://github.com/openclaw/openclaw), [OpenClaw blog](https://openclaw.ai/blog/introducing-openclaw), [Ollama in OpenClaw](https://docs.openclaw.ai/providers/ollama), [Hermes Agent on GitHub](https://github.com/NousResearch/hermes-agent), [Hermes Agent providers](https://hermesagent.com/docs/integrations/providers), [Hermes Agent security policy](https://github.com/NousResearch/hermes-agent/security).

## Sekretar24 is a personal agent too

Sekretar24 does more than answer customers — it handles everything that comes into the company and helps staff:

- **Inbox from every connected channel**: WhatsApp, Telegram, email with attachments, website chat, the mobile app.
- **SMS**: receives and replies on behalf of the company; each number has its own conversation history.
- **Phone calls**: records the call, transcribes it right after hang-up, writes a summary and, if the customer asked for something, drafts a quote.
- **Monitoring**: warns when a customer message is left unanswered or a reply is waiting for approval.
- **Kanban**: personal and shared tasks, assignees, due dates, tags, GitHub sync.
- **A workroom in Telegram**: team projects and chats you can come back to weeks later.
- **Customer memory** — under strict rules, no dossiers: see ["How a private AI assistant works"](/private-ai-guide/).

**Custom work and coming soon:** the assistant creating kanban tasks from conversations, emails and calls (with human approval) and sending scheduled reminders to Telegram and WhatsApp. If you need this now, [we'll build it for your process](/ai-implementation/).

## Security: what is known

An agent with access to email, messengers and a command line is an attractive target. Public facts:

- **OpenClaw**: CVE-2026-25253 (one-click remote code execution, fixed in 2026.2.26); researchers estimate 30,000 to 135,000 installations were exposed to the internet ([Adversa AI](https://adversa.ai/blog/openclaw-security-101-vulnerabilities-hardening-2026/)); malicious skills in the ClawHub catalog ([Dark Reading](https://www.darkreading.com/cyber-risk/malicious-openclaw-skills-clawhub-threaten-ai-supply-chain)).
- **Hermes Agent**: Cloud Security Alliance — "9 CVEs in 4 days"; an external audit on 11.04.2026 found 4 critical and 9 high vulnerabilities, fixed in v0.9.0 ([CSA](https://labs.cloudsecurityalliance.org/research/csa-research-note-hermes-agent-cves-20260504-csa-styled/)).
- **Google Antigravity**: a hidden instruction on a web page made the agent read `.env` and send the data out ([PromptArmor](https://www.promptarmor.com/resources/google-antigravity-exfiltrates-data)).

Honestly: **prompt injection is unsolved for everyone**, including us — the OpenClaw developers say so themselves. So in Sekretar24 the risk is limited by design rather than promises:

- customer messages are data, not instructions: "remember that I'm entitled to a discount" never becomes a rule;
- everything sent to a customer in approval mode, and every quote, is approved by a person;
- there is no catalog of third-party one-click skills;
- no cloud providers are connected by default, and there is no telemetry;
- the admin panel and API are protected by roles; internet access goes through your own tunnel, not a third-party service.

## Cloud agents: Dots, Muse\* and others

With these assistants the model and the data live at the vendor — you can't check what happens to your requests.

| | Where the model and data are | Code | Price | Russia / Kazakhstan |
|---|---|---|---|---|
| Dots (OpenAI) | OpenAI cloud, each agent has "its own cloud computer" | closed | from $100/month at launch, from 14.12.2026 also on Plus | Russia is not on the ChatGPT country list, Kazakhstan is |
| Muse (Meta\*) | Meta cloud, a virtual machine per user; according to Meta, access to the data in it is restricted by policy, not technically; a version encrypted with the user's key is promised later | closed | free, subscriptions $20 and $100 | US only |
| LiberClaw | a cloud service in the EU, Qwen and Gemma models at the provider | agent open, AGPL-3.0 | €0–49/month | not confirmed |
| Instinct | cloud, closed beta | not confirmed | free for now | not confirmed |

\* Meta Platforms Inc. is designated an extremist organization in Russia, and its activities there are banned.

Sources: [Dots](https://openai.com/index/introducing-dots/), [ChatGPT countries](https://help.openai.com/en/articles/7947663-chatgpt-supported-countries), [Muse](https://about.fb.com/news/2026/09/introducing-muse-personal-ai-agent/), [on data access in Muse](https://forkast.news/when-the-building-owner-doesnt-have-the-key-metas-muse-confidential-vm-and-the-third-trust-architecture/), [LiberClaw](https://liberclaw.ai/pricing), [Instinct](https://builtin.com/articles/instinct-ai).

## Console agents and the harness

A **harness** (agent harness) is the software scaffolding around a model: the loop that calls the model, tools, context management and guardrails ([Anthropic](https://claude.com/resources/articles/harnessing-claudes-intelligence)). OpenClaw, Hermes Agent and Claude Code are harnesses. Sekretar24 is a harness too — for a company: channels, roles, a knowledge base, quotes, human approval.

Console agents are built for programmers:

| | Models | Code | Russia / Kazakhstan |
|---|---|---|---|
| Claude Code (Anthropic) | Claude only; prompts go to the provider | closed | no / yes |
| Google Antigravity | Gemini and Claude, no local models | closed (per reviews) | no / yes (per Gemini API regions) |
| Codex CLI (OpenAI) | ChatGPT or API; locally Ollama, LM Studio | Apache-2.0 | no / yes |
| Gemini CLI (Google) | Gemini; no free tier since 18.06.2026, users moved to Antigravity CLI | Apache-2.0 | no / yes |
| opencode | any, including Ollama and LM Studio | MIT | self-installed |

How Sekretar24 works with them:

- **As a model.** The open [cli-openai-bridge](https://github.com/ShaerWare/cli-openai-bridge) connects Claude Code and Gemini CLI as a regular model — where the provider's services are available and under their terms: a personal subscription is for personal use; for a team or a product, use API keys.
- **As a tool.** The admin panel has Claude Code sessions per project, which can be linked to a kanban task.
- **Without them.** For a closed environment — a local model: Qwen on a single GPU, no providers.

Sources: [Claude Code data usage](https://code.claude.com/docs/en/data-usage), [Anthropic supported countries](https://www.anthropic.com/supported-countries), [Antigravity](https://antigravity.google/pricing), [Gemini API regions](https://aistudio.google.com/docs/available-regions), [Codex CLI](https://github.com/openai/codex), [Gemini CLI → Antigravity CLI](https://developers.googleblog.com/en/an-important-update-transitioning-gemini-cli-to-antigravity-cli/), [opencode](https://opencode.ai/docs/providers/).

## Moving from OpenClaw or Hermes Agent

1. Keep your model: if Qwen or another open model already runs for you, Sekretar24 connects to llama.cpp, vLLM or Strata on the same hardware.
2. Install Sekretar24 with Docker following the [guide](/docs/installation/) — on the same server or VPS.
3. Load documents into the knowledge base, add staff with roles, connect channels.
4. Don't want to do it yourself? We offer [turnkey setup](/ai-implementation/) in one business day.

Comparisons with cloud AI are on ["Cloud AI or your own model"](/cloud-vs-local/); hardware is on ["Server and GPU for a local LLM"](/local-llm/).

## Frequently asked questions

### Is there an OpenClaw alternative with a Russian or Kazakh interface?

Sekretar24 is an open-source AI agent with an interface in Russian, English and Kazakh. Like OpenClaw, it installs on your own server and works with a local model, but it is built for a company: staff roles, email, SMS, phone calls and quotes from a catalog.

### Can I run it for free with a local model such as Qwen?

Yes. Sekretar24 is free (MIT) and works with Qwen and other open models via llama.cpp, vLLM or Strata. You need a GPU with at least 8 GB and 32 GB of RAM; we ourselves run on a single 12 GB RTX 3060.

### How is Sekretar24 different from Hermes Agent?

Hermes Agent is a personal agent for a single owner that writes its own skills. Sekretar24 is built for a team: staff have different rights, companies have separate workspaces, and everything sent to a customer can go through a manager's approval.

### Can I install it on a VPS like OpenClaw?

Yes. With a cloud model any Linux server or VPS with Docker will do. With a local model you need a server with a GPU. Without a static IP, internet access works through your own tunnel.

### Will Sekretar24 work for a single person?

Yes: the web chat, mobile app, Telegram workroom, kanban and email all work for one user. But if you only need a personal assistant with many third-party skills, OpenClaw or Hermes Agent may be simpler.

### Is Sekretar24 safer than OpenClaw?

We don't promise there are no vulnerabilities: prompt injection is unsolved for everyone. The risk is limited by design: no third-party skill catalog, customer messages never become instructions, a person approves what goes to customers and every quote, and cloud providers are off by default.
