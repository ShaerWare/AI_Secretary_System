<!--
name: Private self-hosted AI assistant on your own server
nav: Private AI
title: Private self-hosted AI assistant for business — on-premise LLM
description: Private self-hosted AI for business: the model, knowledge base and chats run on your server — no third-party cloud, no telemetry. Open source, from 5,000 ₽.
-->

A **private AI assistant** is an assistant built on a language model where the model, memory and requests stay with the owner: they don't go to the vendor's cloud, aren't used to train someone else's models and aren't visible to outsiders. Real privacy comes from the architecture, not from a "we keep no logs" promise: where the model runs, where every request goes and who can read the history.

Sekretar24 is a private, self-hosted AI assistant for your staff and customers that runs entirely on your hardware. The language model, knowledge base, documents, conversation history and customer cards are stored with you. There is no cloud AI subscription, no per-token billing, and no outsider reads your requests.

## Who needs it

- **Lawyers, accountants and auditors.** Contracts, financial reports and client correspondence are exactly what you can't paste into someone else's chatbot.
- **Healthcare.** Patient data is a special category of personal data.
- **Manufacturing and design firms.** Drawings, cost estimates and purchase prices are trade secrets.
- **The public sector and its contractors**, who are prohibited from using foreign cloud services.
- **Anyone already paying for ChatGPT, GigaChat or YandexGPT** for their staff who wants to stop paying for every request.

## What stays inside your perimeter

| What | Where it runs |
|---|---|
| Language model (Qwen, DeepSeek, Llama and other open models) | on your server: llama.cpp, vLLM or Strata |
| Knowledge base: policies, price lists, manuals | on your server: local vector search and full-text search |
| Chat history, customer cards, quotes | in the database on your server |
| Speech recognition and synthesis | on your server: Whisper or Vosk, Piper or XTTS |
| Staff access | admin panel and mobile app with roles and permissions |

With a local model, the secretary works even without internet access. The chat on our website answers exactly this way: from the Qwen4 model on our workstation with a single RTX 3060 GPU.

## "Private" in the cloud vs private on your server

Many personal AI agents call themselves private because they keep user data in a separate virtual machine. But that machine sits in the vendor's cloud, the model runs on the vendor's servers, and you can't check what happens to your requests — you have to trust the privacy policy.

| | Cloud "private" agent | Sekretar24 with a local model |
|---|---|---|
| Where the model runs | on the vendor's servers | on your server |
| Where memory and history are stored | in the vendor's cloud, even if in an isolated VM | in the database on your server |
| Who can technically read requests | the vendor and its contractors | only people you give access to |
| Can you verify where data goes | no, the code is closed | yes, the code is open (MIT) |
| Works without internet | no | yes |
| Pricing | subscription per user or per token | one-off hardware cost, the software is free |

## How to check that an assistant is really private

1. **Where the model runs.** If requests go to the OpenAI, Google or another cloud API, privacy depends on that provider. In Sekretar24, no cloud providers are connected by default.
2. **Where calls go.** Ask for the list of every external address the system contacts. Our code is open — you or your security team can check it.
3. **Is there telemetry.** Sekretar24 sends nothing to its developers: no statistics, no request text.
4. **Where memory lives and can it be erased.** Chats are deleted from the admin panel; a customer card can be deleted permanently — for example, when a customer asks to be forgotten.
5. **Access rights.** Staff see only what they are allowed to: roles and permissions are set per section, and each company has its own workspace.

How it works inside — a model on one GPU, a knowledge base without the cloud, customer memory and internet access without a static IP — see ["How a private AI assistant works"](/private-ai-guide/).

## Honest about the limits

- **Cloud models are optional.** You can connect Gemini, Claude, OpenAI or DeepSeek, but then the request text goes to that provider. If you need a closed environment, don't connect cloud providers — there are none by default.
- **Messengers are still messengers.** If the secretary replies to customers on WhatsApp or Telegram, the messenger itself sees the conversation. Processing, the knowledge base and the history still stay with you. For internal work there is a web chat, a mobile app and a widget on your website — they all go through your server.
- **The product has no FSTEC certification (the Russian security regulator).** If you require it, write to us and we'll discuss your case.

## What the assistant can do

- Answers staff questions from internal documents, policies and price lists — with knowledge base search.
- Replies to customers on WhatsApp, Telegram, email and your website without making up prices: only from your catalog.
- Drafts [commercial quotes](/ai-kp/) on its own; a manager approves each one before it is sent.
- Works with files, photos and voice, and keeps a customer card between conversations.
- Ready-made assistants are enabled in one click: lawyer and accountant for Russia and Kazakhstan (already connected to the legal codes), sales and quotes, SEO and marketing, programmer — or your own.

## How it is implemented

1. **We choose the model and hardware.** For a local model, a GPU with at least 8 GB and 32 GB of RAM is enough — see ["Server for a local LLM"](/local-llm/) for details.
2. **We install it on your server.** Docker, one business day, [from 5,000 ₽](/ai-implementation/). You can also install it yourself using the [installation guide](/docs/installation/).
3. **We load your knowledge** — documents, price lists, FAQs — and set up staff roles.
4. **We connect channels**: website, WhatsApp, Telegram, email, telephony.

The code is open (MIT license): you can check where every request goes, or hand the audit over to your security team.

## Frequently asked questions

### What is a private AI assistant?

An AI assistant whose language model, memory and request history are under the owner's control rather than in the developer's cloud. The most reliable option is a model on your own server: requests then physically never leave your network.

### How is a private assistant different from ChatGPT?

ChatGPT, Gemini, GigaChat and YandexGPT process requests on their companies' servers. A private assistant with a local model runs on your server: the text of a contract or customer data is not sent anywhere, and it works without internet access too.

### Does our data go to the cloud?

No, if you use a local model and don't connect cloud providers. The model, knowledge base and history are stored on your server. The exception is the messengers themselves: conversations on WhatsApp and Telegram are visible to their owners.

### Does the assistant work without internet access?

Yes. With a local model, chat, the knowledge base and voice work in an isolated network. Internet access is only needed for external channels — WhatsApp, Telegram, email, the website.

### What GPU do I need?

At least 8 GB of VRAM and 32 GB of RAM. We ourselves use a single 12 GB RTX 3060 with the Qwen4-35B-A3B model. Without a GPU you can run the secretary with a cloud model, but then requests go to the provider.

### Why is this better than a corporate ChatGPT or GigaChat subscription?

Data doesn't leave the company, and you pay once for hardware rather than for every employee and every request. See the comparison on the ["Cloud AI or your own model"](/cloud-vs-local/) page.

### Is this legal from a personal data perspective?

Processing on your own server removes the question of cross-border transfer. Learn more about 152-FZ and Kazakhstan's law on the ["AI and personal data"](/personal-data/) page.
