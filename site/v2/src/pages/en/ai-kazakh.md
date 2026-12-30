<!--
name: Kazakh-language AI for business
nav: Kazakh-language AI
title: Kazakh-language AI assistant for business in Kazakhstan
description: An AI assistant that speaks Kazakh and Russian: answers customers and staff, knows Kazakhstan's codes and runs on your own server in the country. Open source.
-->

A customer writes in Kazakh, the manager answers in Russian, and the manual exists in only one language. Sekretar24 is an AI assistant for companies that understands both: it answers customers on WhatsApp, Telegram and your website, helps staff and runs on your server in Kazakhstan.

## What the assistant can do in Kazakh

- **Answer customers** in the language they wrote in — on your website, on [WhatsApp](/whatsapp-bot/), Telegram and by email.
- **Find the answer in a Russian document and reply in Kazakh.** You don't have to translate price lists and policies first.
- **Write and translate:** letters, announcements, replies to reviews, product descriptions.
- **Answer from Kazakhstan's laws.** The ready-made lawyer and accountant assistants are connected to the codes and give [a reference to the article](/ai-lawyers/).
- **Work in a Kazakh interface.** The admin panel is available in Kazakh, Russian and English.

## ChatGPT in Kazakh or your own assistant

ChatGPT, Gemini and other cloud chatbots understand Kazakh too, and for personal tasks they are enough. A company needs other things:

| | Cloud chatbot | Sekretar24 on your server |
|---|---|---|
| Kazakh and Russian | yes | yes |
| Knows your prices and documents | only what you paste in | yes, from the catalog and knowledge base |
| Answers customers on WhatsApp and your website | no | yes |
| Where data is stored | with the provider, usually abroad | on your server in Kazakhstan |
| Staff access | separate accounts | roles and permissions in one system |
| Payment | per user or per volume | free, open source |

Detailed comparison: [“Cloud AI or your own model”](/cloud-vs-local/).

## Which model it runs on

By default we install the open **Qwen** model: it runs on a single GPU and writes in Russian and Kazakh. If your requests contain no customer data, you can connect a cloud model — Gemini, Claude or OpenAI — and compare the answers on your own questions. The model is chosen separately for each assistant. For hardware, see [“Server for a local LLM”](/local-llm/).

## Where a human check is needed

- **Language models are weaker in Kazakh than in Russian.** They sometimes produce literal translations or inaccurate terms. A native speaker should proofread official letters, contracts and advertising.
- **Kazakh voice is not part of the standard package.** Speech recognition and synthesis are set up for Russian; Kazakh is available as custom work.
- **The codes are loaded in Russian.** The assistant can explain a provision in Kazakh, but it refers to the Russian text.

## Why a business in Kazakhstan needs it

- **Don't lose requests in Kazakh** when nobody on shift writes it fluently.
- **Keep data in the country.** Kazakhstan's personal data law requires the database to be located there — [details](/personal-data/).
- **Don't depend on a foreign subscription:** the model runs on your own hardware.

## How to try it

1. Open the [admin demo](/admin/#/demo) — no sign-up, and the interface switches to Kazakh.
2. Write in Kazakh in the chat on this site: Sekretar24 answers there.
3. Install it yourself with the [guide](/docs/installation/) or order [turnkey setup from 5,000 ₽](/ai-implementation/).

## Frequently asked questions

### Which AI understands Kazakh?

ChatGPT, Gemini, Claude and open models such as Qwen support Kazakh. There are also models developed in Kazakhstan, including KazLLM. Quality depends on the task, so compare them on your own real questions rather than generic examples.

### Can the bot answer in two languages?

Yes. You tell the assistant in its instructions to reply in the customer's language. If the customer switches from Russian to Kazakh mid-conversation, the assistant follows.

### Do price lists and documents have to be translated into Kazakh?

Not necessarily: the assistant finds the answer in the Russian document and phrases it in Kazakh. Product names and SKUs stay as they are in the catalog.

### Can it be installed on a server in Kazakhstan?

Yes: on your own computer with a GPU, on an office server or in a data centre in Kazakhstan.
