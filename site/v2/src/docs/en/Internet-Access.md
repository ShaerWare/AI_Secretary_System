<!--
source: feec9a0ed411
name: Internet access
title: Internet Access for a Self-Hosted AI Secretary — Sekretar24
description: How to make widgets, webhooks and the admin panel of a self-hosted Sekretar24 reachable from the internet: direct mode or your own relay, with Caddy TLS.
-->

# Internet access (secretary on your own computer)

You can run the secretary in your office or at home instead of on a cloud server. All data, the model and the certificates then stay on your computer. To make website widgets, webhooks (WhatsApp Cloud API, amoCRM, PIM) and the admin panel work from outside, turn on internet access: **Settings → Internet access**. Only an administrator sees this tab, and only in a local installation.

Telegram bots and QR-linked WhatsApp connect to their servers on their own, so they work without this setting, even over mobile internet.

## Modes

| Mode | When to choose it | What to do outside the secretary |
|-------|---------------|---------------------------|
| **Off** | The secretary is only needed on the local network | — |
| **Direct** | You have a static public IP (office internet) | On the router, forward TCP 443 → `<computer IP>:18443` and TCP 80 → `:18080`. Point the domain's A record to the public IP |
| **Via relay** | No public IP: mobile internet, phone hotspot, CGNAT | Install the relay on any Linux VPS. Point the domain's A record to the relay's IP |

In both modes **Caddy** runs on the computer: it accepts HTTPS and obtains and renews the Let's Encrypt certificate by itself. No system administrator rights are needed for this.

## Relay

This is your own equivalent of ngrok. The computer running the secretary keeps an outgoing tunnel (**frpc**) to a small server (**frps**). The relay uses the domain name to decide which tunnel to send a connection to and **does not decrypt** it: only the secretary has the certificate key. The relay stores no database, no conversations, no tokens and no request log.

Installing on a VPS (1 vCPU and 512 MB of RAM are enough):

```bash
scp services/tunnel-relay/install.sh root@VPS:/root/
ssh root@VPS bash /root/install.sh
```

The script prints the **address and token**; paste them into the form. Ports: 7000 (tunnel), 443 and 80. If port 443 on the server is already taken by nginx, see `services/tunnel-relay/README.md`.

## Turning it on

1. **Install components.** The button downloads Caddy and frpc for your OS (Linux, Windows, macOS) and verifies the checksums.
2. Choose the mode, enter the domain(s), optionally an e-mail for Let's Encrypt, and for the relay also its address and token.
3. **Save and apply.** The process status appears at the bottom. If a process crashes, the secretary restarts it by itself.
4. **Check access.** Shows where the domain's DNS points and whether it opens over HTTPS.
5. In the widget code on your websites, replace the server address with the new domain.

In direct mode the check may fail from inside the network: not every router lets the local network reach its own public IP. In that case check from a phone over mobile internet.

Technical description: `docs/arch/network-access.md` in the repository.
