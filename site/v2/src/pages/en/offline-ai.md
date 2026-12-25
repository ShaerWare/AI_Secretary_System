<!--
name: Offline AI for a company
nav: AI without internet
title: Offline AI for business — an AI assistant in an air-gapped network
description: A local AI that works without internet: staff chat, document search and voice inside the company's isolated network. What hardware you need and what works offline.
-->

Most "AI" is a website that sends your question to the provider's data centre. Without internet it does not work, and everything you type passes through someone else's servers. Sekretar24 with a local model works differently: the model, knowledge base and history live on your server, and you can cut that server off from the internet entirely.

## What works without internet

| Feature | Offline | Powered by |
|---|---|---|
| Staff chat with the assistant (web and Android) | yes | a local model via llama.cpp, vLLM or Strata |
| Search across documents, rules and price lists | yes | local vector and full-text search |
| Files and photos in a conversation | yes | processed on the server |
| Voice input and spoken answers | yes | Whisper or Vosk, Piper or XTTS |
| Roles, permissions, audit log | yes | the admin panel on your server |
| WhatsApp, Telegram, email, widget on a public website | no | these are external services and need internet |
| Cloud models (Gemini, Claude, OpenAI) | no | not connected by default |

## How an air-gapped setup works

1. **A server in your network** — your own computer with a GPU or a rack in the server room.
2. **The model and software are loaded once**: Docker images, model files, the codes for the knowledge base.
3. **Internet access is closed.** Staff work with the assistant from the local network: in a browser, the mobile app or by voice.
4. **Need an external channel — open only that one.** For example, just the staff Telegram bot, while the model and the knowledge base stay inside.

The code is open (MIT licence): your security team can check where every request goes and confirm the software sends no data or statistics — not to us, not to anyone.

## What hardware you need

- **Minimum:** an NVIDIA GPU with 8 GB of video memory and 32 GB of RAM.
- **Our setup:** one RTX 3060 with 12 GB running Qwen4-35B-A3B — the chat on this site answers from it.
- More on choosing a GPU and server — [«Server for a local LLM»](/local-llm/).

## Frequently asked questions

### Is there an AI that works without internet?

Yes. Open language models — Qwen, DeepSeek, Llama — run on your own computer with a GPU. Sekretar24 turns such a model into a company tool: with a knowledge base, staff roles, voice and a mobile app.

### How much worse is an offline model than a cloud one?

For work tasks — answers from documents, draft letters, search in internal rules — current open models are enough. Cloud models still reason better on the hardest problems, but you would have to give your data to the provider. The choice is yours, and you can set it per assistant.

### Can AI run on an ordinary PC without internet?

Yes, if it has a GPU with 8 GB or more and 32 GB of RAM. That is enough for a team of several people; a large company needs a server with a stronger card.

### How do we update the system in an air-gapped network?

New versions and models reach the server the same way as at installation: downloaded on another computer and copied inside. The server itself does not need internet for that.

### Will you help with installation in an isolated network?

Yes. A turnkey setup costs [from 5,000 ₽](/ai-implementation/); for an air-gapped network we agree on how we access the server in advance.
