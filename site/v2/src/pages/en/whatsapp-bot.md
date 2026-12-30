<!--
name: AI WhatsApp bot on your own server
nav: WhatsApp AI bot
title: AI WhatsApp bot for business: connect by QR code or Business API
description: A self-hosted AI WhatsApp bot for business: link a phone by QR code or use the Business API, answers from your catalog, quotes approved by a manager.
-->

Customers message you on WhatsApp in the evening, at weekends and five at a time. Sekretar24 is an AI bot for WhatsApp: it answers questions from your catalog and documents, drafts a quote and hands difficult cases to a manager. It runs on your server, with no middleman service and no monthly fee.

## What the WhatsApp bot does

- **Answers around the clock** in plain language rather than a button menu: it copes with typos, lists and abbreviations.
- **Gives prices and stock only from your catalog.** If an item isn't there, it says so.
- **Drafts a quote from the chat.** A manager sends it with the command “ок 18” in WhatsApp or a button in Telegram. More: [“AI quotes”](/ai-kp/).
- **Remembers the customer:** what they bought, what was agreed, how to address them.
- **Replies in the customer's language** — Russian, [Kazakh](/ai-kazakh/) or English.
- **Can wait for approval.** In approval mode a reply goes out only after an employee agrees.

## Two ways to connect WhatsApp

| | Phone by QR code | WhatsApp Business API (Cloud API) |
|---|---|---|
| What you need | an ordinary phone with WhatsApp or WhatsApp Business | a number registered in the WhatsApp Business API and a Meta app |
| Time to connect | a few minutes: scan a code, as in WhatsApp Web | depends on Meta's review |
| Message fees | none | Meta's rates |
| Buttons and lists | a numbered text menu | real buttons |
| Status | unofficial protocol, the number can be blocked | the official route |
| Best for | a small company, a quick start | high volume, or when official status matters |

The bridge for the QR connection is open source and is installed on your server alongside the secretary. It replaces paid middleman services, so your chats don't pass through them. Step-by-step setup is in the [documentation](/docs/whatsapp/).

## What the bot doesn't do

- **It doesn't send bulk messages.** Mass mailing from an ordinary number is a common reason for a block, so there is no such feature. The bot answers people who wrote first.
- **For now it reads text only.** If it gets a photo, document or voice message on WhatsApp, it asks for text. The secretary does read files and photos in email and the web chat.
- **It doesn't work in groups** — only in one-to-one chats.
- **It doesn't hide chats from WhatsApp.** The messenger itself also processes them. The model, knowledge base and history stay on your server.

## How it differs from WhatsApp Business auto-replies

An auto-reply in the WhatsApp Business app sends one canned line: “Thanks, we'll get back to you soon.” The AI bot reads the question, finds the answer in your price list or policy and carries on the conversation: it asks about quantity, suggests items and drafts a quote.

## How to launch

1. **Install Sekretar24** on a server — yourself with the [guide](/docs/installation/) or [turnkey from 5,000 ₽](/ai-implementation/).
2. **Load your knowledge:** a price list or YML feed, delivery and payment terms, common questions.
3. **Connect the number** by QR code or through the Cloud API.
4. **Test it yourself:** message the bot from another phone and correct its answers.
5. **Turn it on for customers.** Approval mode is handy for the first few weeks.

## Where it already works

An electrical distributor takes orders on WhatsApp: the customer sends a list, the secretary matches items against the catalog and stock feed, and a manager approves the quote.

## Frequently asked questions

### How much does a WhatsApp bot cost?

The software is free and open source (MIT). Turnkey setup is 5,000 ₽; tailoring it to your catalog and processes starts at 50,000 ₽. There are no message fees with the QR connection; the Cloud API is billed at Meta's rates.

### Do I need the WhatsApp Business API?

No, you can link an ordinary phone by QR code. You need the API if official status, buttons or high message volume matter to you.

### Can the number be blocked?

With the QR connection the risk exists, because the protocol is unofficial. It is higher if the number behaves like a bulk sender. A bot that only answers incoming messages risks less, but for a company's main number with heavy traffic the Cloud API is safer.

### Can it send bulk messages?

Sekretar24 has no bulk messaging. For that, Meta provides approved templates in the WhatsApp Business API and requires recipients' consent.

### Should customers be told that a bot is answering?

Yes, it is fair to the customer, and in Kazakhstan the law on artificial intelligence requires telling users that AI is involved in a service. Add a line to the greeting. More: [“AI and personal data”](/personal-data/).
