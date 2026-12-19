<!--
source: d88f27e91a68
name: Telegram workspace
title: Telegram workspace for your team — Sekretar24
description: Turn the company Telegram bot into an internal workspace: shared and private projects, chats, replies from any point, files and photos.
-->
# Telegram workspace

The company Telegram bot becomes a working tool for the director and staff, like projects in Claude. Clients never see this bot: it is internal.

## What it can do

- **Projects.** Shared (👥, visible to the whole team) and private (🔒). A project has instructions: what the project is about, what matters, how to format answers. The assistant takes them into account in every reply.
- **Chats.** A project can have any number of chats. You can come back to any of them a week or a month later and continue. The position is stored on the server and survives restarts.
- **Continue from any point.** Reply to any assistant message and the conversation continues from that point. Replying to your own question asks it again. The previous continuation is kept as a separate branch, visible in the admin panel chat.
- **Files and photos.** PDF, DOCX, XLSX, TXT, photos and albums, up to 20 MB (a Telegram limit). The file caption becomes the question. The assistant **sees photos as images**: diagrams, nameplates, switchboards, equipment, not just the text on them.
- **Projects in the admin panel and the app.** The same projects and chats open in the admin panel chat (the «Projects» section in the sidebar) and in the Android app. To link the account to your staff record, click «Get code» and send the bot `/link CODE` (the code is valid for 10 minutes).

Menu: «📁 Projects», «💬 Chats», «🆕 New chat». Commands: `/projects`, `/chats`, `/new`, `/project`, `/instructions`, `/staff`, `/link`, `/cancel`.

## Access

Administrators are the bot's `admin_users` plus staff members who were added as administrators. A new person messages the bot and gets their Telegram ID, and the administrators receive a card with the buttons «✅ Allow / ⭐ As admin / ✖️ Decline». The staff list: the `/staff` command.

## Enabling

On the server:

```bash
python scripts/workroom.py list                       # bots and their state
python scripts/workroom.py add <bot_id> <tg_id> Name --admin
python scripts/workroom.py on <bot_id>                # the bot becomes internal
python scripts/workroom.py off <bot_id>
python scripts/workroom.py link <bot_id> <tg_id> <login>  # link an admin panel account to a staff member
```

The bot picks up the change within 30 seconds, no restart needed. While the mode is on, the sales funnel, technical specs and news do not work in this bot.

## Assistant rules

The assistant takes prices and stock only from the data of the current request and never recalls them from memory. It sends nothing to clients: it prepares drafts, and a human sends them.

## What's next

A project file library (shared across all chats, with search), widget monitoring, WhatsApp and Telegram from the bot, documents from the assistant, background tasks.
