<!--
name: AI for healthcare and clinics on your own server
nav: For clinics
title: AI for healthcare and clinics — patient data stays in the clinic
description: An AI assistant for a clinic on its own server: answers patients, takes appointment requests, helps staff with internal rules. Medical data never goes to the cloud.
-->

Health data is a special category of personal data, and information about a patient is protected by medical confidentiality. So a clinic needs more than a "handy AI": it matters exactly where patient questions and documents are processed. Sekretar24 runs on the clinic's server with a local model — the conversations and the knowledge base stay inside.

## What the assistant does in a clinic

- **Answers patients 24/7** on the website, WhatsApp and Telegram: opening hours, test preparation, prices from the clinic's price list, addresses and doctors.
- **Takes appointment requests** and passes them to the front desk in Telegram.
- **Helps staff** with internal rules, instructions and the price list — the answer comes from the clinic's own documents.
- **Picks up the phone** — GSM telephony on an ordinary SIM card (beta): answers calls and identifies the caller.
- **Remembers a patient between visits** — the card is stored in the database on your server.

## What the assistant does not do

- **It does not diagnose or prescribe.** It answers from the clinic's documents and passes medical questions to a doctor.
- **It does not invent prices or services.** If a service is not in the price list, it says so.
- **It sends no data out** with a local model. Cloud models can be connected, but then the request text goes to their provider — that mode does not suit patient data.

## Where the privacy line runs

| Channel | Where data is processed |
|---|---|
| Internal staff chat, web and Android | only on the clinic's server |
| Widget on the clinic's website | on the clinic's server |
| WhatsApp and Telegram | on the clinic's server, but the messenger also sees the conversation |
| Language model | locally, on the GPU of the clinic's server |

More on the law — [«AI and personal data»](/personal-data/).

## How to roll it out

1. Start with the [admin demo](/admin/#/demo) — no sign-up.
2. Choose a server: a local model needs a GPU with 8 GB or more, see [«Server for a local LLM»](/local-llm/).
3. Upload the price list, internal rules and answers to common questions; connect the website and messengers.
4. Don't want to deal with it — [we set it up from 5,000 ₽](/ai-implementation/).

## Frequently asked questions

### Can AI be used with patient data?

Yes, if processing stays under the clinic's control: on its server, without passing data to third parties. Public chatbots process text on the provider's servers, often abroad. Sekretar24 with a local model runs on the clinic's server and sends this data nowhere.

### Will the assistant replace the receptionist?

It takes routine questions and night-time messages off the receptionist, collects requests and hands them to a person. Confirming appointments and handling unusual cases stays with staff.

### Can the assistant give health advice?

No, and it should not. It answers from information the clinic uploaded itself: preparation for procedures, services, prices, opening hours. Medical questions go to a doctor.

### Does it suit clinics in Kazakhstan?

Yes. The interface and conversations are in Russian, Kazakh and English, and the data stays on the clinic's server in the country.
