<!--
name: AI quote generator that uses your catalog
nav: AI quotes
title: AI quote generator for sales — commercial quotes from your catalog
description: AI drafts a quote from a WhatsApp or Telegram chat: items, prices and stock only from your catalog, a manager approves with one tap. Runs on your server.
-->

A regular AI writes a commercial quote beautifully — and just as beautifully makes up SKUs, prices and lead times. Sekretar24 works differently: it builds quotes only from your live catalog and stock feed, and sends them to the customer only after a manager says "ok".

## How it works

1. **The customer writes** on WhatsApp, Telegram or in the website chat — in their own words, with typos or as a list. A request sent as a photo or file is read when it arrives by email.
2. **The secretary looks up the items** in your catalog and YML feed: prices, stock, lead times. It adds nothing of its own.
3. **It prepares a draft quote** with the total and an honest "not included in the quote" list — what isn't in the catalog.
4. **The manager decides** in Telegram: "Send", "Edit" or "Cancel" — with a button, or with the command "ok 18" in WhatsApp.
5. **Timers send reminders**: the quote hasn't been approved, the customer opened it and went quiet, it is about to expire.

Instead of 20 minutes of manual work, a quote takes the manager a single tap, and the customer gets a reply within minutes — including at night and on weekends.

## Why you can trust it with your customers

- **It doesn't make up products or prices.** This restriction is built into the code, not a request to the model: if a product isn't in the catalog, you get an honest empty answer.
- **"In stock" only for confirmed stock** from your feed.
- **Purchase prices and suppliers** are visible only to managers; they never reach the customer.
- **Nothing goes to the customer without human approval.** The secretary only prepares the draft.

## Catalog, prices and conversations stay on your server

Your catalog, price lists, markups and negotiation history are trade secrets. Sekretar24 is installed on your server and can work with a [local model](/private-ai/), so neither the catalog nor the conversations go to a cloud AI.

## Where it already works

An electrical equipment distributor: customers write on WhatsApp, the secretary builds a quote from the catalog and the stock feed, and a manager approves it with a button in Telegram. For buyers — supplier price list comparison and amoCRM integration.

## Try it on your price list

[Upload 20 items from your price list](/en/#price-demo) and see a quote with your own products in a few seconds, no sign-up. By default requests are read by the local Qwen4 model; when our computer running it is off, by Claude in the cloud. If you only have a photo or a PDF, send it [on WhatsApp or Telegram](/en/#lead). How the assistant handles the whole request, from the first message to reminders, is on the ["AI sales assistant"](/ai-sales-manager/) page.

## Frequently asked questions

### Can I make a quote with ChatGPT?

You can get the text of a quote, but the model will take prices and availability "out of thin air" — you'll have to check every line. Sekretar24 takes items and prices only from your catalog and flags what isn't in it.

### What catalog format do you need?

A YML feed (like the one for Yandex Market) and uploaded price lists. Stock and lead times are updated automatically from the feed. If your catalog is in 1C, an export will do; direct exchange with the database is built to order, usually in a couple of days.

### How much does it cost?

The secretary itself is free and open source. Installation on your server is [5,000 ₽](/ai-implementation/); configuration for your catalog and processes is from 50,000 ₽.
