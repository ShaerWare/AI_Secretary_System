<!--
source: b233c949fada
name: Email
title: AI Assistant Answers Email: Attachments, Files, IMAP — Sekretar24
description: An AI assistant answers your business mailbox: reads photos and attachments, replies in the same thread and attaches the price list itself. Gmail, Outlook, Yandex.
-->
# Email

The assistant answers the letters of a business mailbox the same way it chats in WhatsApp or Telegram: it reads incoming letters together with photos and attachments, replies in the same thread and attaches the right files to the reply on its own — a price list, a catalog, a company profile.

Page in the admin panel: **Channels → Email** (`/email`).

## What it can do

- **Any mail service with IMAP/SMTP** — Yandex, Mail.ru, Gmail, Outlook / Microsoft 365, a corporate server. Popular services have quick setup buttons.
- **One conversation per client** — all letters from one address go into one chat, and the assistant remembers the earlier correspondence.
- **Photos and attachments** — text on photos is recognized, PDF, DOCX and XLSX are read. Models that work with images (Claude, OpenAI) see the photos themselves: a wiring diagram, a switchboard, a label.
- **Reply in the same thread** — with a «Re: …» subject, the right headers for mail programs, a signature and a copy in the Sent folder.
- **Files from the assistant** — each mailbox has its own file library; the assistant attaches from it whatever the client asks for.
- **Manager approval** — replies go out at once or wait for a check, as in WhatsApp.
- **No needless replies** — the assistant doesn't answer auto-replies, bounce reports, mailing lists or no-reply addresses.

## Connecting a mailbox

1. Open **Channels → Email** and click **+**.
2. On the **Mailbox** tab, enter a name, the mailbox address and the sender name.
3. Click your service's button under **Quick setup** — servers and ports are filled in automatically.
4. Enter the login and password. The SMTP fields can stay empty — the IMAP ones are used.
5. Click **Test connection**: you should see `IMAP: OK` and `SMTP: OK`.
6. On the **Assistant** tab, pick the model, write the assistant instructions, choose the knowledge base and the letter signature.
7. Tick **Mailbox on** and save.

> **App password.** Yandex, Mail.ru, Gmail and Outlook don't let third-party programs in with the regular mail password. Create an app password in the mail security settings and switch on IMAP access.

| Service | IMAP | SMTP |
|--------|------|------|
| Yandex | `imap.yandex.ru:993` SSL | `smtp.yandex.ru:465` SSL |
| Mail.ru | `imap.mail.ru:993` SSL | `smtp.mail.ru:465` SSL |
| Gmail | `imap.gmail.com:993` SSL | `smtp.gmail.com:465` SSL |
| Outlook / Microsoft 365 | `outlook.office365.com:993` SSL | `smtp.office365.com:587` STARTTLS |

Gmail and Outlook put sent letters into Sent themselves, so for them the **Put a copy of each reply into Sent** checkbox is switched off.

### Universal mailbox (workstation + server)

If the workstation and the server are paired (see [[LLM]]), the mailbox form has a **“Universal (workstation + server)”** checkbox. The mailbox appears on both machines with a **“Universal”** badge, but only the server checks the mail — so a client never gets two replies to one email, and the assistant answers even when the workstation is off.

The approval mode and the mark of the last processed email move together with the mailbox. **The file library is not copied** — upload the files you need on the server.

## How it works

The secretary checks the mailbox at the set interval (every 60 seconds by default, no more often than every 30 seconds) or at once with the **Check mail now** button.

- **The first check** only remembers where the mailbox currently ends. The assistant leaves old letters alone and answers only letters that arrive after it is connected.
- A handled letter is marked as read: colleagues who also open this mailbox see the letter has been taken.
- From a letter the assistant gets the subject and the new text. Quotes of earlier correspondence («wrote:», «On … wrote:», lines starting with `>`) are cut off.
- Attachments (up to 10, up to 20 MB each) are read the same way as files in the admin panel chat. Small images from signatures (logos) are skipped.
- The correspondence with each address shows up in the admin panel chats as a separate conversation.

## File library

On the **File library** tab, upload what the assistant may send to clients: a price list, a catalog, a company profile, a presentation (up to 20 MB per file).

The assistant sees the list of files. When a client asks for the price list, the assistant writes this line in its reply:

```
[[файл: Прайс-лист.pdf]]
```

When the letter is sent, the line is cut out of the text and the file is attached (no more than 5 files per letter). If replies go through approval, the manager sees this line in the queue and can remove or change the file.

> Put into the library only what any client may receive: a letter can talk the assistant into attaching any file from the library.

## Approving replies

The mode is chosen in **CRM → Approval** — the same as for WhatsApp:

- **Send immediately** — the reply goes to the client without a check.
- **Approval** — the client gets a short «your message has been received» letter, and the assistant's reply waits for a manager. The manager can edit the text and send it, or reject it.

Mailboxes are also shown on the **CRM → Monitoring** tab (connection errors, letters without a reply) and on the **CRM → Clients** tab: there you switch on the client card — the assistant remembers who the client is and what was agreed.

## When the assistant stays silent

Skipped letters appear in the log on the **Letters** tab with the status «skipped» and the reason:

| Reason | Example |
|---------|--------|
| Auto-reply, bounce report, mailing list | «I'm on vacation», `MAILER-DAEMON`, a newsletter |
| Service address | `no-reply@…`, `notifications@…` |
| Letter from the mailbox itself | A copy of its own reply |
| Blocklist | An address or domain in the **Never reply** field |
| Not on the allowlist | The **Reply only to these addresses** field is filled in and the sender is not there |
| Reply limit | More than **N replies per address per hour** (5 by default) — protection against two autoresponders writing to each other |

## Letter log

The **Letters** tab shows the mailbox's incoming and outgoing letters: address, subject, the beginning of the text, attachments and status — received, sent, awaiting approval, skipped, not sent.

If the mailbox has stopped answering, the reason is shown in a red banner above the log (for example, a wrong password or an unreachable server) and in **CRM → Monitoring**.

## For the administrator

- A server in Russia: mail servers are reached directly, without a proxy. Yandex Cloud blocks outgoing port 25 — use SMTP on port 465 or 587.
- The `email_instances` and `email_messages` tables are created by the `alembic upgrade head` migration.
- API: `GET/POST /admin/email/instances`, `PUT/DELETE /admin/email/instances/{id}`, `POST /admin/email/test`, `POST /admin/email/instances/{id}/poll`, `GET /admin/email/instances/{id}/messages`, `GET/POST /admin/email/instances/{id}/files`.

## See also

- [[WhatsApp]] — the same scenario in a messenger
- [[KP]] — quotes from correspondence
- [[CRM]] — reply approval, monitoring, client cards
- [[Wiki-RAG]] — the assistant's knowledge base
