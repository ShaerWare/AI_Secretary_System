<!--
name: Private AI assistant on your own server
nav: Self-hosted AI
title: Self-hosted AI assistant for business — private on-premise LLM
description: Private AI for business: the model, knowledge base and chats run on your server, not in someone else's cloud. Open source, setup from 5,000 ₽.
-->

Sekretar24 is an AI assistant for your staff and customers that runs entirely on your hardware. The language model, knowledge base, documents, conversation history and customer cards are stored with you. There is no cloud AI subscription, no per-token billing, and no outsider reads your requests.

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
