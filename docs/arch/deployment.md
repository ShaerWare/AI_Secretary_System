# Deployment

> Part of the project map in [CLAUDE.md](../../CLAUDE.md). Split out of CLAUDE.md verbatim on 2026-10-31; update it in the same PR as the code it describes.

## Server Deployment (Production)

Server (since 2026-12-24): Yandex Cloud VM `ai-relay`, `yc-user@89.169.155.130` (root through `sudo`), Russia. Ubuntu 24.04, 2 vCPU at 50 %, 4 GB RAM + 2 GB swap, 20 GB disk; `DEPLOYMENT_MODE=cloud`, systemd services `ai-secretary`, `ai-secretary-whatsapp-bridge`, `preferans`, `xray-egress`, `frps` (no Docker Compose). It is slow: the orchestrator needs ~2 min to start and the collection indexes another 15–20 min.

From the workstation SSH must bind to the physical uplink — through the happ-xray VPN it hangs on the banner exchange:

```bash
IF=$(ip route show default | grep -v -e 'dev happ-xray' -e 'dev tailscale' | awk '{print $5; exit}')
ssh -B "$IF" yc-user@89.169.155.130 "sudo bash /opt/ai-secretary/deploy.sh"
# then apply pending migrations by hand:
ssh -B "$IF" yc-user@89.169.155.130 "cd /opt/ai-secretary && sudo venv/bin/alembic upgrade head"
```

Check ssh's own exit status, not that of a `| tail` pipeline: a timed-out ssh looks like a quiet success.

Earlier hosts: `root@91.188.238.39` (CZ, hostname `p665914.kvmvps`, prod until 2026-12-24; the secretary and preferans are stopped there and its nginx only proxies `ai-sekretar24.ru`/`admin.*`/preferans to the VM until stale DNS expires — it still hosts other sites and the VPN), before that `178.208.81.231` and `155.212.231.7` (down).

**Geo-blocking.** From a Russian IP Anthropic, OpenAI, Gemini, OpenRouter, Google Drive API and all of WhatsApp (`*.whatsapp.net`, `graph.facebook.com`) answer 403 or time out; Telegram, DeepSeek, Kimi, GitHub and ar-gs.ru work. `xray-egress.service` on the VM (config `/usr/local/etc/xray/config.json`, root-only) listens on `127.0.0.1:10808` (SOCKS) / `:10809` (HTTP) and sends only those domains abroad. Users of it: `BRIDGE_HTTPS_PROXY=http://127.0.0.1:10809` (Claude CLI) and `WHATSAPP_PROXY_URL` (the WhatsApp bridge's env file). A new external API that is geo-blocked needs its domain added there. The email channel (`modules/channels/email/`) connects to IMAP/SMTP directly, not through the egress proxy (`imaplib`/`smtplib` ignore it): Russian mail providers work as is; Yandex Cloud blocks only outbound port 25, so SMTP must use 465 or 587.

**Do not poll `/health` while the orchestrator starts.** `/health` runs `PRAGMA integrity_check` on the 200 MB DB under a 5 s `wait_for`; on this VM it overruns, the cancellation breaks the shared connection and background tasks (`wiki-collection-indexes`, `kp-telegram`, `kanban-sync`) die with «Cannot operate on a closed database», and the WhatsApp bot falls back to the `.env` config. `deploy.sh` polls `/health` every 5 s — after a deploy check `journalctl -u ai-secretary` for that error; the fix is another `systemctl restart ai-secretary` without polling (a stuck WhatsApp bot process: `kill -9`, auto-restart re-registers it with the bridge).

`deploy.sh` (in the repo root, safe to re-run, flock-guarded, log in `/var/log/ai-secretary-deploy.log`): `git fetch` + `reset --hard origin/main` (warns about discarded local edits) → `pip install` of `requirements.txt` (cloud mode filters out TTS/whisper/vosk) and `services/bridge/requirements.txt` → admin build under `systemd-run MemoryMax=2500M` with `VITE_DEMO_MODE=` forced empty → checks `index.html` references `/admin/assets/` → `rsync` to `/var/www/admin-ai-sekretar24/` + service-worker cache bump (a leftover: nginx no longer serves that folder) → `rsync` of the landing `site/v2/` to `/var/www/landing-ai-sekretar24/` → `systemctl restart ai-secretary` → waits for `/health` up to 300 s (RAG collections take ~2.5 min to load). Any failure before the restart aborts it, so the running version stays up. `DEPLOY_SKIP_ADMIN=1` for backend-only changes. **Do not** set `APPLY_CLOUD_PATCHES=1` / run `apply_patches.py` — it writes `VITE_BASE_PATH=/` and breaks the panel at `/admin/`.

**nginx** takes :443 as an SNI stream: `home.*` goes to frps (`home-relay`, the workstation's tunnel), everything else to the HTTP server on `127.0.0.1:8443` with `proxy_protocol` (hence `absolute_redirect off` in the sites). `admin.ai-sekretar24.ru` and `ai-sekretar24.ru/admin/` are proxied to `127.0.0.1:8002`, and the orchestrator serves `/opt/ai-secretary/admin/dist/` itself — a manual build needs no rsync, only a restart (or not even that: `index.html` is `no-cache`). Sites: `ai-sekretar24` (landing + `/local/`), `admin-ai-sekretar24`, `demo-ai-sekretar24`, `home-relay`, `preferans` (node on `:8097`, `User=preferans`, its `.env` must be `root:preferans 640`).

**TLS certificates: only `certbot certonly --nginx -d <domain>`**, never `certbot --nginx` (install mode): the installer adds `listen 443 ssl` to the site, which clashes with the SNI stream on :443 and nginx no longer starts — every site goes down. A site with TLS is written by hand like `admin-ai-sekretar24`: a `listen 80` block with `location /.well-known/acme-challenge/ { root /var/www/html; }` and a 301 to https, plus a `listen 127.0.0.1:8443 ssl proxy_protocol` block with `ssl_certificate /etc/letsencrypt/live/<domain>/…` and `include /etc/letsencrypt/options-ssl-nginx.conf`. Check with `nginx -t` before `systemctl reload nginx`. Renewal is certbot's own timer (`authenticator = nginx`; deploy hook `xray-restart.sh`); `certbot renew --cert-name <domain> --dry-run` checks it. Certificates on the VM: `admin.ai-sekretar24.ru`, `ai-sekretar24.ru`, `demo.ai-sekretar24.ru` (since 2026-12-25), `shaerware.ru`, `artemshaer.ru`, `xn--h1adkgfq6a5a8a.xn--p1ai`.

**Caching.** The orchestrator serves `admin/dist` through `app/static_files.py`: `index.html`, `sw.js`, `manifest.json` get `Cache-Control: no-cache` (revalidated by ETag on every load), fingerprinted `assets/*` — `immutable` for a year. Before that `index.html` had no Cache-Control and browsers kept the previous bundle for hours after a deploy (new routes such as `#/demo` fell through to the login page).

**Production vs demo build.** Do **not** check with `grep setupDemoInterceptor`: `admin/src/api/client.ts` can switch demo mode on at runtime (`activateDemoMode()`, e.g. an admin/admin login, see [frontend-admin](frontend-admin.md)) through a lazy `import("./demo/index")`, so that name is in **every** bundle. The reliable marker is the base path in `dist/index.html`: production references `/admin/assets/…`, demo builds `/full/` or `/cloud/`. A demo build in the production folder shows up as a white login screen; recovery — build again without `VITE_DEMO_MODE` and restart.

There is no GitHub-push auto-deploy (`ai-secretary-webhook.service` lived on an older server) — deploy by hand. FCM pushes are dead too: `/opt/ai-secretary/firebase-service-account.json` was never copied over (see [mobile](mobile.md)).

**Orchestrator bind address**: prod `.env` sets `ORCHESTRATOR_HOST=127.0.0.1` — nginx proxies to `127.0.0.1:8002`, and nothing else may reach the port (uvicorn runs with `forwarded_allow_ips="*"`, so a public port lets anyone spoof `X-Forwarded-For`). Docker keeps the default `0.0.0.0`. Do not run a VPN (Xray/AmneziaWG) on the same public IP as the sites: the previous IP got flagged by ТСПУ and stopped working from Russia.

**Local-only files** (not in git): `.env`, `docker-compose.override.yml`, modified `Dockerfile`

## Deployment Checklist

1. Run lint locally — `ruff check . && cd admin && npm run lint:check`
2. Check for pending DB migrations
3. Kill stale processes — `lsof -i :8002`
4. Clean build artifacts — `rm -rf admin/dist admin/node_modules/.vite`
5. Build — `npm run build` (verify `VITE_DEMO_MODE` is NOT set; `dist/index.html` must reference `/admin/assets/`)
6. Restart — `systemctl restart ai-secretary` on prod; `docker compose restart ai-secretary` in Docker setups
7. Verify — `curl http://localhost:8002/health` (on prod: once, after the startup has finished) + test `/admin/auth/login`

`./test_system.sh` — quick health checks and API smoke tests.

## Widgets served by the local workstation (`/local/`)

Two public website widgets answer from the dev workstation's local model (llama.cpp qwen4), not from prod: instance `ai-sekretar24` (the landing `site/`, all three languages) and `shaerware-github` (https://shaerware.github.io, in that repo). Both instances live in the **workstation's** DB with `tunnel_url = https://ai-sekretar24.ru/local`, so the widget's API calls go back through prod.

Path of a request: browser → prod nginx (`ai-sekretar24.ru`, `location = /local/widget.js` and `location /local/widget/` only) → `127.0.0.1:18002` on prod → reverse SSH tunnel → workstation orchestrator `:8002`. The tunnel is the workstation's systemd **user** unit `~/.config/systemd/user/ai-secretary-widget-tunnel.service` (`~/.local/bin/ai-secretary-widget-tunnel.sh` → `ssh -B <uplink> -N -R 127.0.0.1:18002:127.0.0.1:8002 … yc-user@89.169.155.130`, `Restart=always`, linger on). Nothing else of the workstation is reachable: `/local/admin/`, `/local/health` → 404.

The same tunnel also forwards `-R 127.0.0.1:18090:127.0.0.1:8090` — the workstation's local LLM port. Prod's `llamacpp`/`strata` providers point at `http://127.0.0.1:18090/v1`, and prod's admin switches the workstation's engine through `127.0.0.1:18002` with the shared `LOCAL_ENGINE_TOKEN` (both `.env` files) — see [llm-prompts](llm-prompts.md), «Local engine profiles». Neither port is published by nginx.

When the workstation is off, `/local/widget.js` falls back (`error_page 502 503 504`) to prod's own `default` widget, which allows shaerware.github.io — the portfolio keeps a widget, the landing simply shows none. The nginx block is hand-edited on prod (backup in `/root/ai-sekretar24.nginx.bak.*`); certbot does not touch it.

## Demo Sites

Fully offline demo builds at `demo.ai-sekretar24.ru`:
- Full demo (`/full/`): `npm run build -- --mode demo` (admin role, all features)
- Cloud demo (`/cloud/`): `npm run build -- --mode demo-web` (web role, customer-facing)
- On the VM they live in `/var/www/demo-ai-sekretar24/{full,cloud}` (nginx site `demo-ai-sekretar24`, static files only — no backend: every API call is answered by the mocks in `admin/src/api/demo/`; HTTPS with its own certificate since 2026-12-25, before that the domain had none and did not open). There is no deploy script: build in `/opt/ai-secretary/admin` with `VITE_BASE_PATH=/full/ npm run build -- --mode demo` (and `/cloud/` with `--mode demo-web`), copy `dist/` into the folder, then rebuild the production admin (the demo build overwrites `admin/dist`).
