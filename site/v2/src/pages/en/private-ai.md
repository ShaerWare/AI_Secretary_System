<!--
name: Private self-hosted AI assistant on your own server
nav: Private AI
title: Private self-hosted AI assistant for business — on-premise LLM
description: We install a private self-hosted AI assistant on your server in one day: no third-party cloud, no telemetry, no subscription. Open source, from 5,000 ₽.
-->

A **private AI assistant** is an assistant built on a language model where the model, memory and requests stay with the owner: they don't go to the vendor's cloud and aren't used to train someone else's models. We install one on your company's server in one business day — [from 5,000 ₽](/ai-implementation/), with no subscription.

Sekretar24 is a private, self-hosted AI assistant for your staff and customers. The language model, knowledge base, documents, conversation history and customer cards are stored with you. The software is free and open source: you only pay for installation and setup.

## What you get and how much it costs

| | Do it yourself | Turnkey installation | Customization |
|---|---|---|---|
| Price | 0 ₽ | 5,000 ₽ one-off | from 50,000 ₽ |
| Installation on your server | using the [guide](/docs/installation/) | done by us in one business day | done by us |
| Language model | you connect it | we connect and check it | we choose it for your tasks |
| Knowledge base, price lists, staff roles | you set them up | you set them up | we set them up |
| Channels, quotes, amoCRM, 1C exchange | ready-made channels, on your own | WhatsApp, Telegram, email, widget | for your process |
| Staff training | — | — | included |

Exchange with a 1C database is built to order, usually in a couple of days. [Tell us about your task](/en/#lead), and we'll say which option fits and whether your server is enough.

## What server you need

| Setup | Hardware | Who it suits |
|---|---|---|
| Minimum local | a GPU with 8 GB or more, 32 GB of RAM | data must not leave the company, a small team |
| The one we run | a single 12 GB RTX 3060, the Qwen4-35B-A3B model | it powers the chat on this website |
| With a cloud model | any Linux server with Docker, no GPU | a quick start when requests may go to a provider |

We have tested the minimum setup ourselves. How to choose a GPU and a model: ["Server for a local LLM"](/local-llm/).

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

With a local model, the secretary works even without internet access.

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

How to check privacy yourself and how the system works inside is covered separately in ["How a private AI assistant works"](/private-ai-guide/).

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

## How installation goes

1. **You tell us about the task**: who will use it, what data is involved, which channels. We say whether your server is enough.
2. **You give us access** to the server and send documents or a price list if you need setup.
3. **We install the system** in one business day, connect the model and channels, and check it together with you.
4. **You use it**, and the server, data and code stay with you. Further work is optional.

[Request an installation](/en/#lead)

## Frequently asked questions

### What is a private AI assistant?

An AI assistant whose language model, memory and request history are under the owner's control rather than in the developer's cloud. The most reliable option is a model on your own server: requests then physically never leave your network.

### How is a private assistant different from ChatGPT?

ChatGPT, Gemini, GigaChat and YandexGPT process requests on their companies' servers. A private assistant with a local model runs on your server: the text of a contract or customer data is not sent anywhere, and it works without internet access too.

### Does our data go to the cloud?

No, if you use a local model and don't connect cloud providers. The model, knowledge base and history are stored on your server. The exception is the messengers themselves: conversations on WhatsApp and Telegram are visible to their owners.

### How much does a private AI assistant cost?

The software is free. Turnkey installation on your server is 5,000 ₽ one-off, and setup for your company's processes is from 50,000 ₽. There is no subscription fee.

### What GPU do I need?

At least 8 GB of VRAM and 32 GB of RAM. We ourselves use a single 12 GB RTX 3060 with the Qwen4-35B-A3B model. Without a GPU you can run the secretary with a cloud model, but then requests go to the provider.

### Why is this better than a corporate ChatGPT or GigaChat subscription?

Data doesn't leave the company, and you pay once for hardware rather than for every employee and every request. See the comparison on the ["Cloud AI or your own model"](/cloud-vs-local/) page.

### Is this legal from a personal data perspective?

Processing on your own server removes the question of cross-border transfer. Learn more about 152-FZ and Kazakhstan's law on the ["AI and personal data"](/personal-data/) page.
