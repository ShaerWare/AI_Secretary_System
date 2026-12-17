# Deployment

> Part of the project map in [CLAUDE.md](../../CLAUDE.md). Split out of CLAUDE.md verbatim on 2026-10-31; update it in the same PR as the code it describes.

## Server Deployment (Production)

Server: `root@91.188.238.39` (hostname `p665914.kvmvps`; IP changed in 2026-12 from `178.208.81.231`) (Ubuntu 24.04, `DEPLOYMENT_MODE=cloud`, systemd service `ai-secretary`, not Docker Compose). RAM 7,8 GB without swap — run anything heavy under `systemd-run -p MemoryMax=…` or the OOM killer takes the orchestrator. The old server `155.212.231.7` is down.

```bash
ssh root@91.188.238.39 "bash /opt/ai-secretary/deploy.sh"
# then apply pending migrations by hand:
ssh root@91.188.238.39 "cd /opt/ai-secretary && venv/bin/alembic upgrade head"
```

`deploy.sh` (in the repo root, safe to re-run, flock-guarded, log in `/var/log/ai-secretary-deploy.log`): `git fetch` + `reset --hard origin/main` (warns about discarded local edits) → `pip install` of `requirements.txt` (cloud mode filters out TTS/whisper/vosk) and `services/bridge/requirements.txt` → admin build under `systemd-run MemoryMax=2500M` with `VITE_DEMO_MODE=` forced empty → checks `index.html` references `/admin/assets/` → `rsync` to `/var/www/admin-ai-sekretar24/` + service-worker cache bump → `systemctl restart ai-secretary` → waits for `/health` up to 300 s (RAG collections take ~2.5 min to load). Any failure before the restart aborts it, so the running version stays up. `DEPLOY_SKIP_ADMIN=1` for backend-only changes. **Do not** set `APPLY_CLOUD_PATCHES=1` / run `apply_patches.py` — it writes `VITE_BASE_PATH=/` and breaks the panel at `/admin/`.

**IMPORTANT**: Nginx serves the admin panel from `/var/www/admin-ai-sekretar24/`, NOT from `/opt/ai-secretary/admin/dist/` (the architecture diagram shows the FastAPI fallback). A manual build must be rsynced there.

**Caching.** The orchestrator serves `admin/dist` through `app/static_files.py`: `index.html`, `sw.js`, `manifest.json` get `Cache-Control: no-cache` (revalidated by ETag on every load), fingerprinted `assets/*` — `immutable` for a year. Before that `index.html` had no Cache-Control and browsers kept the previous bundle for hours after a deploy (new routes such as `#/demo` fell through to the login page).

**Production vs demo build.** Do **not** check with `grep setupDemoInterceptor`: `admin/src/api/client.ts` can switch demo mode on at runtime (`activateDemoMode()`, e.g. an admin/admin login, see [frontend-admin](frontend-admin.md)) through a lazy `import("./demo/index")`, so that name is in **every** bundle. The reliable marker is the base path in `dist/index.html`: production references `/admin/assets/…`, demo builds `/full/` or `/cloud/`. A demo build in the production folder shows up as a white login screen; recovery — build again without `VITE_DEMO_MODE` (or copy back `/var/www/admin-ai-sekretar24`) and restart.

The old server also had GitHub-push auto-deploy (`ai-secretary-webhook.service`); it was not verified on the new one — deploy by hand.

**Orchestrator bind address**: prod `.env` sets `ORCHESTRATOR_HOST=127.0.0.1` — nginx proxies to `127.0.0.1:8002`, and nothing else may reach the port (uvicorn runs with `forwarded_allow_ips="*"`, so a public port lets anyone spoof `X-Forwarded-For`). Docker keeps the default `0.0.0.0`. Do not run a VPN (Xray/AmneziaWG) on the same public IP as the sites: the previous IP got flagged by ТСПУ and stopped working from Russia.

**Local-only files** (not in git): `.env`, `docker-compose.override.yml`, modified `Dockerfile`

## Deployment Checklist

1. Run lint locally — `ruff check . && cd admin && npm run lint:check`
2. Check for pending DB migrations
3. Kill stale processes — `lsof -i :8002`
4. Clean build artifacts — `rm -rf admin/dist admin/node_modules/.vite`
5. Build — `npm run build` (verify `VITE_DEMO_MODE` is NOT set; `dist/index.html` must reference `/admin/assets/`)
6. Prod only: `rsync -a --delete admin/dist/ /var/www/admin-ai-sekretar24/` (nginx serves from there)
7. Restart — `systemctl restart ai-secretary` on prod; `docker compose restart ai-secretary` in Docker setups
8. Verify — `curl http://localhost:8002/health` + test `/admin/auth/login`

`./test_system.sh` — quick health checks and API smoke tests.

## Widgets served by the local workstation (`/local/`)

Two public website widgets answer from the dev workstation's local model (llama.cpp qwen4), not from prod: instance `ai-sekretar24` (the landing `site/`, all three languages) and `shaerware-github` (https://shaerware.github.io, in that repo). Both instances live in the **workstation's** DB with `tunnel_url = https://ai-sekretar24.ru/local`, so the widget's API calls go back through prod.

Path of a request: browser → prod nginx (`ai-sekretar24.ru`, `location = /local/widget.js` and `location /local/widget/` only) → `127.0.0.1:18002` on prod → reverse SSH tunnel → workstation orchestrator `:8002`. The tunnel is the workstation's systemd **user** unit `~/.config/systemd/user/ai-secretary-widget-tunnel.service` (`ssh -N -R 127.0.0.1:18002:127.0.0.1:8002 root@91.188.238.39`, `Restart=always`, linger on). Nothing else of the workstation is reachable: `/local/admin/`, `/local/health` → 404.

The same tunnel also forwards `-R 127.0.0.1:18090:127.0.0.1:8090` — the workstation's local LLM port. Prod's `llamacpp`/`strata` providers point at `http://127.0.0.1:18090/v1` (prod's own `:8090` is an unrelated docker container), and prod's admin switches the workstation's engine through `127.0.0.1:18002` with the shared `LOCAL_ENGINE_TOKEN` (both `.env` files) — see [llm-prompts](llm-prompts.md), «Local engine profiles». Neither port is published by nginx.

When the workstation is off, `/local/widget.js` falls back (`error_page 502 503 504`) to prod's own `default` widget, which allows shaerware.github.io — the portfolio keeps a widget, the landing simply shows none. The nginx block is hand-edited on prod (backup in `/root/ai-sekretar24.nginx.bak.*`); certbot does not touch it.

## Demo Sites

Fully offline demo builds at `demo.ai-sekretar24.ru`:
- Full demo (`/full/`): `npm run build -- --mode demo` (admin role, all features)
- Cloud demo (`/cloud/`): `npm run build -- --mode demo-web` (web role, customer-facing)
- Deploy: `bash /root/deploy-demo.sh` — lived on the old server; the new prod has no demo deploy script yet
