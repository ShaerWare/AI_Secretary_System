# Failover: local model → cloud, and universal bots/widgets/mailboxes

> Part of the project map in [CLAUDE.md](../../CLAUDE.md). Update it in the same PR as the code it describes.

A paired install is a **workstation** (GPU, may be off or offline) and an always-on **server**. Two independent mechanisms keep clients answered when the workstation disappears.

| | What it covers | Code |
|---|---|---|
| LLM failover | the local model is stopped, unreachable or dies mid-answer → a cloud model answers the same message | `modules/llm/failover.py`, `CloudLLMService` |
| Universal instances | the bot, widget or mailbox itself must not live on a machine that may be off | `modules/channels/universal/` |

## Pairing

```bash
# both machines, the same value, ≥ 32 characters
FAILOVER_TOKEN=
# workstation only
FAILOVER_SERVER_URL=https://ai-sekretar24.ru
```

`failover.role()`: `workstation` (URL + token), `server` (token only), `None` (a single install: no switch in the forms, remote endpoints are 404). The token is separate from `LOCAL_ENGINE_TOKEN` because it opens far more: bot tokens and mailbox passwords travel under it. The workstation always calls the server; the server never calls the workstation for this.

## LLM failover

Works for every `CloudLLMService` built on a `llamacpp`/`strata` provider: web chat, widgets, bots, email, WhatsApp, client cards, KP, the public «КП по моему прайсу» panel. **Not** for the legacy `vllm` backend.

- **Default**: on if `FAILOVER_TOKEN` is set, otherwise off. A local model is often chosen so that dialogues stay on the machine, so an unpaired install must opt in. Switch and choice of stand-in: LLM page, «Автопереключение на облако» (`GET/PUT /admin/llm/failover`, `system_config.llm_failover`).
- **Health**: task `local-llm-probe` (every 3 s) asks each local engine for `/models`. A refused connection means down at once; silence means down after 3 probes of 2 s in a row (a powered-off PC leaves the SSH tunnel's port open and silent); two good probes mean up again. A verdict older than 60 s is ignored.
- **Known down** → the request goes straight to the stand-in. `CloudLLMService.provider`/`provider_type`/`model_name` then describe the stand-in, so tools, vision and the context window are chosen for the model that will answer.
- **Dies during the request** → the request is abandoned when the probe says «down» (not by a first-token timeout: a local model may think for 100 s) and re-asked. A half-streamed answer is continued by the stand-in, not restarted.
- **Who stands in** (`auto`): on the server — its own cloud provider (pin → `LLM_BACKEND` → `claude_bridge` → default). On the workstation — the *server's* cloud provider through `/admin/llm/failover/relay/v1` (OpenAI-compatible, Bearer `FAILOVER_TOKEN`), then the workstation's own.
- Providers signal failure with `ProviderFailed` only while `raise_failures` is set; elsewhere they still return an error text.
- **Self-registered users** never fail over (`CloudLLMService(config, failover=False)`): strangers must not spend the paid plan. The provider «Test» button is also strict.
- With no internet *and* no local model the workstation has nobody to ask.

## Universal instances

Telegram gives updates to one poller, and a mailbox read twice is answered twice. So a universal instance is stored on both machines under one id but **works on the server only**, always. The server thinks with the workstation's model through the tunnel (`:18090`) while it is up. Nothing is handed over when the workstation vanishes, so nothing is lost.

- Checkbox «Универсальный» in the bot/widget/mailbox form, badge next to the name. API: `PUT /admin/universal/{telegram|widget|email}/{id}` (`channels:manage`). State: table `universal_instances` (alembic `0031`, also `create_all`).
- **Guards on the workstation**: `MultiBotManager.start_bot` and email `poll_instance` refuse an instance whose record is `active`/`moving` (`universal_service.runs_on_server`). Start/stop/restart buttons are carried out on the server.
- **Switching on**: record `moving` → stop locally, wait for a poll in progress → push. A definite refusal or no connection puts the bot back to work locally. A lost *reply* keeps `moving` (the server may have taken it) and the sync task finishes the job.
- **Every write is read back and repeated** (`_until_kept`): the shared SQLite connection can lose a committed write ([known-issues](known-issues.md) #13), and here that would leave the bot running nowhere. A server that cannot save answers 503 and the bot stays on the workstation.
- **Syncing** (`universal-sync`, 20 s, workstation only): edits are pushed when saved; the server's edits are pulled by comparing a hash of the settings with the last common one. Both changed → the workstation's edit wins. An instance made universal on the server appears on the workstation by itself.
- **Not synced**: owner, `tunnel_url`/`api_url`, dialogue history, the email file library, workroom projects, sales-funnel tables, contents of knowledge collections. Collections are matched **by slug**; the ones missing on the other side are listed in the badge's tooltip and survive a round trip. A mailbox takes its IMAP position and its approval mode along.
- Switching off on the workstation needs the server (otherwise two pollers); switching off or deleting on the server leaves a switched-off copy on the workstation.
- WhatsApp has no switch: a QR session cannot live in two places, and those bots already run on the server, where LLM failover covers them.

## nginx: widgets embedded through `/local/`

Pages that load `https://ai-sekretar24.ru/local/widget.js?instance=…` must reach the **server's** copy first, and the workstation only for instances the server doesn't have:

```nginx
location = /local/widget.js {
    proxy_pass http://127.0.0.1:8002/widget.js$is_args$args;
    # … the same proxy_set_header lines as in location /widget/ …
    proxy_intercept_errors on;
    error_page 404 = @local_widget_workstation;   # not universal → the tunnel, as before
}
location @local_widget_workstation {
    rewrite ^ /widget.js break;
    proxy_pass http://127.0.0.1:18002;
    # … the same proxy_set_header lines …
    proxy_connect_timeout 3s;
    proxy_read_timeout 10s;
    proxy_intercept_errors on;
    error_page 502 503 504 = @local_widget_fallback;
}
```

`recursive_error_pages on;` is needed in the first two blocks. `/local/widget/` stays: only non-universal widgets use it, because the server's copy has no `tunnel_url` and talks to `/widget/` directly.

Tests: `tests/unit/test_llm_failover.py`, `tests/unit/test_universal_channels.py` (two databases).
