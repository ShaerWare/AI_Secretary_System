# Internet access to a self-hosted secretary

> Part of the project map in [CLAUDE.md](../../CLAUDE.md). Update it in the same PR as the code it describes.

A secretary running on a customer's own computer (Linux, Windows or macOS) has to be reachable from outside for website widgets, webhooks (Meta WhatsApp, amoCRM, PIM) and the admin panel. Telegram bots (polling) and the QR WhatsApp bridge only make outgoing connections and work without it.

## Modes (`modules/network/`)

Chosen in the admin panel: *Settings → Internet access*, tab visible to admins outside cloud mode. Stored as one JSON value under config key `network.access` (`settings.py`).

| Mode | When | Path of a request |
|------|------|-------------------|
| `off` (default) | LAN only | — |
| `direct` | static public IP (e.g. the customer's office line) | router forwards TCP 443→`https_port` (18443), 80→`http_port` (18080) → Caddy → orchestrator :8002 |
| `relay` | no public IP (mobile internet, CGNAT) | relay VPS (frps, SNI routing) ⇐ outgoing tunnel ⇐ frpc → Caddy → orchestrator |

Both modes use the same local **Caddy**: it terminates TLS and gets certificates from Let's Encrypt itself (TLS-ALPN-01 or HTTP-01). The certificates and keys stay in `data/network/caddy-data/`, on the secretary's machine. Caddy listens on high ports, so it needs no root on any OS. In `relay` mode frpc sends a PROXY v2 header and Caddy reads the real client IP from it (`proxy_protocol` listener wrapper, allowed from localhost only). Caddy's admin API is on `127.0.0.1:2119`, so it does not clash with a system Caddy on 2019. frpc's admin API is on `127.0.0.1:7400`: the panel reads tunnel state from it.

The **relay** (`services/tunnel-relay/`) is frps on any small Linux VPS, installed by `install.sh` (systemd, own user, checksum-verified binary). It routes HTTPS by SNI and never decrypts it. It has no dashboard and no request log. Clients log in with a token over TLS (`transport.tls.force`). Proxy names are prefixed by the frpc `user` (the "machine name" field), so several trusted machines can share one relay. Anyone holding the token can claim any domain, so untrusted customers each need a relay of their own.

## Processes

`manager.py` → `AccessManager` (singleton `access_manager`) is the only owner of the Caddy and frpc processes:

- `apply()` — stop both, render `data/network/Caddyfile` + `frpc.toml` (`render.py`, token file `0600`), run `caddy validate`, start what the mode needs, report a process that died within 2 s. A pid file per process: an orphan left by a crashed orchestrator is killed before a new start (needs `psutil`; without it the check is skipped).
- `network-access-watchdog` task (TaskRegistry, 30 s) restarts a dead helper; it gives up after 20 restarts in a row. The counter resets after 10 minutes of uptime.
- `graceful_shutdown()` stops both. `HTTP(S)_PROXY` is stripped from their environment (known issue #4: `GeminiProvider` sets a process-wide proxy).
- Logs: `logs/network-caddy.log`, `logs/network-frpc.log`; the panel shows their tail when a process is down.

Binaries (`binaries.py`): our copy in `data/network/bin/` first, then `PATH`. *Install components* downloads the latest GitHub release for the current OS/arch. The release's checksum file is required (sha256 for frp, sha512 for Caddy), and only the binary itself is extracted. A running copy is stopped first, because Windows locks a running `.exe`.

## API (`router.py`, `/admin/network/access`)

`GET` status and settings (token masked) · `PUT` validate + save + apply (an empty or masked token keeps the stored one) · `POST /restart` · `POST /install` · `POST /check`: per domain, the A record is compared with the relay IP (relay mode) or our egress IP from `api.ipify.org` (direct mode), then `GET https://<domain>/health`. In direct mode the check from inside the LAN can fail on routers without NAT hairpinning; check from a phone on mobile data instead.

Startup: `init_network_access()` in `modules/network/startup.py`, skipped in cloud mode (a VPS already runs nginx).

## Not covered yet

- The widget snippet's server URL is not switched automatically when a domain is added.
- frpc reaches the relay only directly. Behind a corporate proxy, set `transport.proxyURL` by hand.
