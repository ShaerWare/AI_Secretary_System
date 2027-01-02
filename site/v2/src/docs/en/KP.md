<!--
source: 0e7d49b0f007
name: Quotes from client chats
title: Quotes from WhatsApp, Telegram and email chats — Sekretar24
description: A client asks for a quote in WhatsApp, Telegram, website chat or email; the assistant drafts it from your live catalog, a manager approves it.
-->
# Quotes: commercial quotes built from client chats

> ⭐ **Killer feature.** A client asks for a commercial quote in WhatsApp, Telegram, the website chat or by email, the assistant drafts it from the live catalog on its own, and a manager approves, edits or cancels it **right in Telegram or WhatsApp**, without opening the admin panel. The messenger becomes a remote control for quotes.

## Why you need it

The usual way to make a quote: a manager reads the conversation, looks up item codes in the catalog, checks prices, puts the document together, sends the link, and later remembers that the client never replied. Here the assistant does all the preparation, and the human is left with a single decision: **send it or not**.

- **Speed**: the draft is ready a minute after the client asks, and the manager sees it in the messenger they already work in.
- **No invented items**: only what was found in the catalog with confidence and with a price goes into the quote. The manager sees everything else in a separate «⚠ Not included in the quote» block and decides on their own.
- **A human approves every send**: no quote ever goes to a client automatically.
- **Deals don't get lost**: timers send a reminder if a draft is not approved, the client has not opened the quote, opened it and went quiet, or the validity period is about to end.

## What the manager sees

### Telegram

A card with buttons arrives in the notification chat:

```
🧾 Quote-0018 — draft, awaiting approval
Client: Alfa-Stroy LLP
Total: 87,600 ₸ · valid until 04.11.2026
Send via: WhatsApp +77010000000

What the client asks for:
16A circuit breakers for the panel, 12 pcs, and VVGng 3×2.5 cable — 100 m

What the assistant picked:
1. Circuit breaker 1P 16A C (item MVA20-1-016-C) — 12 × 1,550 = 18,600 ₸
   for the request "16A breakers"
2. VVGng-LS 3×2.5 cable (item VVG3x25) — 100 × 690 = 69,000 ₸
   for the request "3 by 2.5 cable"

⚠ Not included in the quote:
• "RCD 30 mA" — no exact match in the catalog

Text to the client:
Hello! We have prepared a quote for your request: [quote link]

[ ✅ Send ]  [ ✏️ Edit text ]
[ ❌ Cancel ]   [ 📄 Open in PIM ]
```
<sub>Example, the data is made up.</sub>

| Button | What happens |
|--------|----------------|
| **✅ Send** | The quote is published, the link is inserted into the text, the message goes to the client |
| **✏️ Edit text** | The bot asks you to reply with the new text; an updated card comes back, the quote is still a draft |
| **❌ Cancel** | Nothing is sent to the client |
| **📄 Open in PIM** | The quote document itself: adjust items, discounts, company details |

You can also skip the buttons and reply in the chat with «ок 18».

### WhatsApp

Manager numbers listed in the «WhatsApp numbers for notifications» setting receive the same card and control it with commands. Messages from these numbers **are not passed to the assistant**: this is a service channel.

WhatsApp has no buttons, so the card is followed by a «Send a digit» menu: **1** — send to the client, **2** — change the text to the client (your next message becomes the new text, «0» keeps the old one; the quote stays a draft), **3** — do not send. The digits refer to the last card shown. To see the card of another quote, send its number (`18` or `кп 18`).

| Command | Action |
|---------|----------|
| `ок 18` | Send the quote to the client |
| `текст 18: новый текст` | Replace the text to the client (the quote stays a draft) |
| `отмена 18` | Do not send |
| `кп` | List quotes awaiting approval |

"18" is the quote number without leading zeros (Quote-0018 → 18). If exactly one quote is awaiting approval, you can leave the number out.

### Admin panel

All the same is in **CRM → Offers** and **CRM → Approval**: a list with filters (awaiting approval, with the client, expired, errors, accepted, closed), editing of items and text, «Reissue», «Accepted by client», «Lost», an event history and a «Needs attention» block. The «Build from a dialogue» button makes a draft from any chat session by hand. The messenger and the panel call the same code, so the result is the same wherever you click.

## How it works

1. The client writes "send me a quote", "issue an invoice" and the like, and the assistant recognizes the request on its own (no more than one draft per dialogue every 30 minutes). This works in the channels listed below when a catalog collection is attached to them.
2. A single LLM call extracts items and quantities from the conversation, and each one is looked up in the catalog. Only confident matches with a price go into the document.
3. A quote **draft** is created (in PIM if one is connected, otherwise by the secretary itself), a message to the client enters the approval queue, and the manager gets a card.
4. After «Send» the quote is published, the client gets the link, and the assistant sees in the dialogue history that the quote was sent.
5. Every 10 minutes the `kp-timers` task syncs with PIM (if connected) and runs the timer rules.

### Where an approved quote goes

| The client asked in | How they get the quote |
|---------------------|------------------------|
| WhatsApp | a message in the same chat |
| Telegram bot | a message from the bot in the same dialogue |
| Website widget | a message in the website chat: it appears by itself in an open chat; a closed one shows a mark on the button or the message on the next visit |
| Email | a reply in the same thread; an attached specification is taken into account |

A website visitor may leave before the quote is ready. If they left contacts in the widget form, the phone and email are on the card, and the delivery can be switched to email or WhatsApp. Staff chats in the Workroom never produce quote drafts. Quotes are not drafted from SMS.

## Timers

Configured on the **Offers → Offer timers** tab.

| Trigger | Counted from |
|---------|--------|
| Draft not approved | hours from draft creation |
| Client has not opened it | hours from sending |
| Opened, no reply | hours from viewing |
| Before validity ends | hours before validity ends |
| After validity ends | hours after validity ends |

Actions: **notify the manager** (panel + Telegram + WhatsApp), **message the client** (always via the approval queue, at most once every 6 h), **close as lost**. An expired quote is never silently extended: it is reissued as a new draft.

## Without PIM

PIM is optional. Open **CRM → Offers → Offer settings** and enter the company name: from then on the secretary creates drafts itself. The same place holds the company details, currency, VAT, terms, the address for links and the mailbox for sending.

- The client gets a link to a page with the quote items and a PDF. The page opens only after a manager's approval.
- If the secretary has no address on the internet, the client gets the quote items as text.
- The currency must match the catalog currency: prices are not converted.
- If a PIM key is set, new quotes are created in PIM.

## Try it on your own price list

The website [ai-sekretar24.ru](https://ai-sekretar24.ru/en/#price-demo) has a panel, «Quote from my price list»: a visitor uploads a price list (XLSX, XLS, CSV or lines of text) and sees a draft quote with their own goods in a few seconds. After that they can write requests as a client would and download a PDF.

- **Who reads the requests.** By default, the local **Qwen4** model on the computer with the GPU. While that computer is off, Claude answers from the cloud, just as in widgets and bots with «Automatic switch to the cloud» ([[LLM]]). The model gets the request and the product names with article codes, but not the prices: it points at a line of the price list, and the secretary takes the price from the file.
- **Where the price list is.** In **CRM → Catalog**, marked «Демо с сайта» (demo from the website); only administrators see it. It is deleted within 7 days, and the visitor can delete it right away.
- **Limits.** Up to 5 MB and 300 items, 15 uploads a day from one address. The panel does not read photos or PDFs.
- **Another model.** `PRICE_DEMO_LLM_BACKEND=cloud:<provider id>` in `.env`; `off` reads requests by rules, without a model.

## Setup

1. In `.env`: `ARGS_PIM_URL`, `ARGS_PIM_API_KEY` (a key from PIM: Settings → API, with the send permission). Without a PIM, see «Without PIM» above.
2. Telegram notifications: `KP_TELEGRAM_BOT_TOKEN` / `KP_TELEGRAM_CHAT_ID` (if empty, `LEAD_TELEGRAM_*` is used) or the «Telegram chat_id for notifications» field in the quote settings.
3. In **CRM → Offers → Offer settings**:
   - «The assistant drafts an offer when a client asks for one: WhatsApp, Telegram, website chat, email»: turn it on;
   - «Duplicate notifications to Telegram / WhatsApp»;
   - «WhatsApp numbers for notifications»: manager numbers, comma-separated (`77011234567`);
   - validity options and the default validity period, the quote message template.
4. Optionally, a webhook from PIM: `POST /webhooks/pim` with the `X-Webhook-Secret` header = `ARGS_PIM_WEBHOOK_SECRET`.

## See also

- [[CRM]]: amoCRM and the CRM tabs
- [[WhatsApp]]: connecting a WhatsApp number
- [[Telegram]]: Telegram bots
- [[Widget]]: website chat
- [[Email]]: mailboxes
- Technical description: [docs/arch/outbound-kp.md](https://github.com/ShaerWare/AI_Secretary_System/blob/main/docs/arch/outbound-kp.md)
