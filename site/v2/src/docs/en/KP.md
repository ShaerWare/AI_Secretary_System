<!--
source: 8c6b5f547611
name: Quotes from client chats
title: Quotes from WhatsApp chats built from your catalog — Sekretar24
description: A client asks for a quote in WhatsApp, the assistant drafts it from your live catalog, a manager approves or edits it in Telegram. Timers keep deals alive.
-->
# Quotes: commercial quotes built from client chats

> ⭐ **Killer feature.** A client asks for a commercial quote in WhatsApp, the assistant drafts it from the live catalog on its own, and a manager approves, edits or cancels it **right in Telegram or WhatsApp**, without opening the admin panel. The messenger becomes a remote control for quotes.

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

1. The client writes in WhatsApp "send me a quote", "issue an invoice" and the like, and the assistant recognizes the request on its own (no more than one draft per dialogue every 30 minutes).
2. A single LLM call extracts items and quantities from the conversation, and each one is looked up in the catalog. Only confident matches with a price go into the document.
3. A quote **draft** is created in PIM, a message to the client enters the approval queue, and the manager gets a card.
4. After «Send» the quote is published, the client gets the link, and the assistant sees in the dialogue history that the quote was sent.
5. Every 10 minutes the `kp-timers` task syncs with PIM and runs the timer rules.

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

## Setup

1. In `.env`: `ARGS_PIM_URL`, `ARGS_PIM_API_KEY` (a key from PIM: Settings → API, with the send permission). Without a key the module stays idle.
2. Telegram notifications: `KP_TELEGRAM_BOT_TOKEN` / `KP_TELEGRAM_CHAT_ID` (if empty, `LEAD_TELEGRAM_*` is used) or the «Telegram chat_id for notifications» field in the quote settings.
3. In **CRM → Offers → Offer settings**:
   - «The assistant drafts an offer when a client asks for one in WhatsApp»: turn it on;
   - «Duplicate notifications to Telegram / WhatsApp»;
   - «WhatsApp numbers for notifications»: manager numbers, comma-separated (`77011234567`);
   - validity options and the default validity period, the quote message template.
4. Optionally, a webhook from PIM: `POST /webhooks/pim` with the `X-Webhook-Secret` header = `ARGS_PIM_WEBHOOK_SECRET`.

## See also

- [[CRM]]: amoCRM and the CRM tabs
- [[WhatsApp]]: connecting a WhatsApp number
- [[Telegram]]: Telegram bots
- Technical description: [docs/arch/outbound-kp.md](https://github.com/ShaerWare/AI_Secretary_System/blob/main/docs/arch/outbound-kp.md)
