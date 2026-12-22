<!--
name: Local LLM server for your company
nav: Server & GPU
title: Local LLM server for business: which GPU and hardware to choose
description: Which GPU and how much memory you need to run a local LLM (Qwen, DeepSeek, Llama) for your company's staff. A real configuration and what to run it with.
-->

A local LLM is a language model that runs on your own computer or server rather than in someone else's cloud. Your staff's requests, documents and answers go nowhere. Below is the hardware you need for such a model to work as a business tool for the company, not as a toy for one person.

## Minimum configuration

| Component | Minimum | Comfortable |
|---|---|---|
| GPU | NVIDIA with 8 GB VRAM (e.g., RTX 3070 8 GB) | 12–24 GB (RTX 3060 12 GB, RTX 4090, professional cards) |
| RAM | 32 GB | 64 GB |
| Storage | SSD, 100 GB for models | NVMe, 500 GB or more |
| OS | Linux with Docker | Linux with Docker |

Our own configuration: **a single RTX 3060 with 12 GB**, running **Qwen4-35B-A3B** in IQ4_XS quantization via llama.cpp. It powers the chat on this website, our internal assistants and voice.

## Why one GPU is enough

Modern models with an MoE (mixture of experts) architecture, such as Qwen4-35B-A3B, store many parameters but use only a small fraction of them — about 3 billion — for each token. So most of the model can sit in RAM, while the GPU computes only the active part. Hence the RAM requirement: 32 GB is the minimum not for the operating system, but for the model.

Quantization (for example, 4 bits instead of 16) shrinks a model 3–4 times with almost no loss of quality for business tasks: answering from documents, correspondence, quotes, summaries.

## Which model to choose

- **Qwen** — a strong multilingual model family that writes well in Russian and Kazakh. Our default choice.
- **DeepSeek** — strong in reasoning and code, but the full versions require a server with several GPUs.
- **Llama** and other open models — connect the same way.

You can change the model in the admin panel without reinstalling: the secretary supports several local engines and switches between them with a button.

## What to run it with: Ollama, LM Studio or a server

**Ollama and LM Studio** are handy for trying a model on your laptop. But they are a chat for one person: no staff roles and permissions, no company knowledge base, no WhatsApp and Telegram channels, no customer history.

**Sekretar24** uses the same models (llama.cpp, vLLM, Strata) but builds a company workspace around them: an admin panel with roles, search across your documents, messengers, telephony, quotes from your catalog, a mobile app.

## If you don't have a GPU

The secretary also runs on an ordinary VPS without a GPU — with a cloud model (Gemini, Claude, OpenAI, DeepSeek). That's cheaper to start with, but then the text of your requests goes to the model provider. You can start with the cloud and switch to your own model once you have the hardware: your settings, knowledge base and channels stay in place.

## Frequently asked questions

### Can I run a local LLM without a GPU?

Technically yes, on the CPU, but responses will be many times slower — inconvenient when several employees use it. For a company, we recommend a GPU with at least 8 GB.

### How many employees can one GPU handle?

For staff chat and customer replies, one card is enough for a small company: requests are processed in turn, and a short answer takes seconds. For heavy loads, vLLM and a more powerful card are used.

### Can you set up a turnkey server for us?

Yes. Installation on a ready server is [5,000 ₽](/ai-implementation/); choosing a configuration and adapting it to your tasks is priced by agreement.
