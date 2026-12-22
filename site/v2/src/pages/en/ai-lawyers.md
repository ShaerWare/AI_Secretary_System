<!--
name: AI for lawyers on your own server
nav: For lawyers
title: AI for lawyers on your own server — client documents never reach the cloud
description: An AI assistant for lawyers and law firms: answers on Russian and Kazakh codes with article references, contract and correspondence review. Runs on your server, no cloud.
-->

For a lawyer, AI saves hours: finding the right article, drafting a claim, comparing contract versions. But pasting a client's contract into a public chatbot means handing someone else's secret to a third party. Sekretar24 runs on your server: the codes, documents and correspondence stay inside the firm.

## What the legal assistant does

- **Answers on the codes with an article reference.** The ready-made assistants "Lawyer RU" (Criminal, Administrative Offences, Criminal Procedure, Civil, Labour, Family and Housing codes) and "Lawyer KZ" (Criminal, Administrative Offences, Criminal Procedure, Civil, Labour and Tax codes of Kazakhstan) are already connected to the code texts and turn on in one click.
- **Works with your documents.** Contract templates, internal rules, the firm's case practice — loaded into the knowledge base, and the assistant answers from them.
- **Reads files and photos.** A contract, a scanned claim or a photo of a document goes into the conversation, and you ask questions about the text.
- **Writes drafts:** claims, replies to clients, requests, explanations. The final text is always the lawyer's.
- **Answers clients on the website and in messengers** on routine questions and books consultations.

## Why not a public chatbot

| | Public AI | Sekretar24 on your server |
|---|---|---|
| Where client documents are processed | on the provider's servers | on your server |
| Texts of the codes | from the model's memory, may be outdated or invented | from the knowledge base, answer with an article reference |
| Firm documents | pasted by hand every time | loaded into the knowledge base once |
| Staff access | personal accounts | roles and permissions in one system |
| Cost | a subscription per employee | free, open source MIT |

## Where the line is

- **The assistant helps; it is not a lawyer.** It finds the rules and writes drafts. Checking conclusions and signing documents stays with a human.
- **Privacy needs a local model.** The secretary can also work with cloud models (Gemini, Claude, OpenAI), but then the request text goes to their provider. For legal practice use a local model — then nothing leaves.
- **The codes are only as current as the knowledge base.** Answers rely on the version that is loaded, so refresh the knowledge base from time to time.

## How to start

1. Try the [admin demo](/admin/#/demo): the "Lawyer RU" and "Lawyer KZ" assistants are already there.
2. Pick the hardware: a GPU with 8 GB or more is enough for a local model — see [«Server for a local LLM»](/local-llm/).
3. Install it yourself with the [guide](/docs/installation/) or order a [turnkey setup from 5,000 ₽](/ai-implementation/).

## Frequently asked questions

### Which AI is best for lawyers?

One that answers from current legal texts and does not send client documents to outsiders. General chatbots write smoothly but quote articles from memory and process text on their own servers. Sekretar24 looks the answer up in the connected codes and runs on your server.

### Can we upload client contracts?

Yes, if the secretary runs a local model: the document is processed and stored on your server and goes nowhere. With a cloud model the text goes to its provider — that mode does not suit confidential documents.

### Does the assistant know Kazakh law?

Yes. "Lawyer KZ" is connected to the Criminal, Administrative Offences, Criminal Procedure, Civil, Labour and Tax codes of Kazakhstan and answers in Russian, Kazakh and English.

### Do we need a programmer?

No. The assistant is turned on in the admin panel, and documents are uploaded with a mouse. You can leave the setup to us — one working day.

### How much does it cost?

The software is free (open source MIT). You pay once for a server with a GPU and, if you like, for setup from 5,000 ₽.
