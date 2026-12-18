<!--
source: f4bd686ce905
name: Registration and Access Recovery
description: Create a Sekretar24 account yourself with a login and password, no email or phone. Access is recovered only with a 12-word recovery phrase.
-->
# Registration and Access Recovery

On the sign-in page [ai-sekretar24.ru/admin/](https://ai-sekretar24.ru/admin/) any visitor can create an account on their own — no invitation, email or phone number needed.

## How to Sign Up

1. On the sign-in page, switch to the **"Sign up"** tab.
2. Choose a login (Latin letters, digits, `.`, `-`, `_`, at least 3 characters) and a password (at least 8 characters).
3. While you fill in the form, the browser quietly passes an "I'm not a bot" check — a ✓ appears below the form.
4. After sign-up the system shows **12 words** — the recovery phrase — **only once**. Write them down in order (there are "Copy" and "Download .txt" buttons), check "I have written down the phrase" and go to the chat.

New users are connected to the **local Qwen4 model**: it runs on our own server, and your conversations are not sent to cloud services.

## Forgot Your Login or Password

Click **"Forgot login or password?"** below the sign-in form, enter the 12 words and a new password. The system finds the account by the phrase, sets the new password, shows your login and ends all other sessions.

> ⚠️ **The phrase is the only way to recover access.** We store only its hash and cannot remind you of it. If the phrase is lost or does not match, the only option is to register a new account.

## What a New User Gets

- The **member** role: only your own chats (not an administrator).
- First in the list is an empty **"My assistant"** — you define its role yourself with a prompt. Ready-made assistants are also available: Marketer, Programmer, Lawyer and Accountant.
- **Unlimited custom assistants**: the assistant picker button (🤖) → "+ New assistant" → name → "Create". The new assistant opens right away with the prompt panel; each one has its own history; to delete one, use the trash icon in the list.
- "My assistant" and all new assistants start **without a system prompt** — no hidden instructions; the assistant behaves exactly as you configure it.
- The first time you open the chat, an **animated walkthrough** starts: arrows show where to set the prompt, how to add context files, where the input field, paperclip, web search, assistant switcher and dialogue branches are. To replay the walkthrough, use the **"?"** button in the chat header.
- Limits: message attachments up to 20 MB, chats cannot be shared with other users, all answers come from the local model.

## Demo

The demo credentials `admin` / `admin` still open the offline demo of the full admin panel — registration does not affect it.

## For Administrators

| `.env` variable | Purpose |
|---|---|
| `SELF_SIGNUP_ENABLED=1` | Enables sign-up (off by default) |
| `SELF_SIGNUP_LLM_BACKEND` | `cloud:<id>` of the model for self-registered users; empty — the first `llamacpp`/`strata` provider |
| `SELF_SIGNUP_MODEL_LABEL` | Model name shown in the interface |
| `SELF_SIGNUP_POW_BITS` | Difficulty of the anti-bot check (default 18) |

Bot protection works without third-party captchas: an in-browser proof-of-work on a one-time signed challenge, a minimum form-filling time, a hidden honeypot field, and a limit of 10 sign-ups per hour per IP. Details — `docs/arch/frontend-admin.md` in the repository.
