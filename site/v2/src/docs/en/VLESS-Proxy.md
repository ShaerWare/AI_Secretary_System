<!--
source: 8ba1ff374bfe
name: VLESS Proxy for Gemini
description: Set up a VLESS proxy (xray-core) so Sekretar24 can reach the Google Gemini API from regions where it is restricted.
-->
# VLESS Proxy for Gemini

Setting up a VLESS proxy to access the Google Gemini API from restricted regions.

## When you need a proxy

The Google Gemini API may be unavailable in some regions. A VLESS proxy lets you get around these restrictions.

## How it works

```
Your server → xray-core (local) → VLESS server → Google API
```

1. `xray-core` runs locally
2. It creates a SOCKS5/HTTP proxy on localhost
3. Requests to Gemini go through this proxy
4. The proxy forwards them to the remote VLESS server
5. The VLESS server calls the Google API

## Requirements

### xray-core

**Docker:** Already installed in the image

**Local:**
```bash
mkdir -p bin && cd bin
wget https://github.com/XTLS/Xray-core/releases/download/v1.8.7/Xray-linux-64.zip
unzip Xray-linux-64.zip && chmod +x xray
```

### VLESS server

You need a VLESS server with Reality or TLS support. You can:
- Rent a VPS and set it up yourself
- Use a commercial VPN service with VLESS

## VLESS URL format

```
vless://UUID@HOST:PORT?security=SECURITY&pbk=PUBLIC_KEY&sid=SHORT_ID&type=TRANSPORT&flow=FLOW#NAME
```

### Parameters

| Parameter | Description | Example |
|----------|----------|--------|
| `UUID` | Unique identifier | `a1b2c3d4-...` |
| `HOST` | Server address | `vless.example.com` |
| `PORT` | Port | `443` |
| `security` | Security protocol | `reality`, `tls`, `none` |
| `pbk` | Public key (for Reality) | `abc123...` |
| `sid` | Short ID (for Reality) | `1234` |
| `type` | Transport | `tcp`, `ws`, `grpc` |
| `flow` | Flow control | `xtls-rprx-vision` |
| `#NAME` | Name (optional) | `#MyProxy` |

### Examples

**Reality + TCP:**
```
vless://uuid@host:443?security=reality&pbk=PUBLIC_KEY&sid=SHORT_ID&type=tcp&flow=xtls-rprx-vision#MyVLESS
```

**TLS + WebSocket:**
```
vless://uuid@host:443?security=tls&type=ws&path=/ws#MyVLESS
```

## Setup in the admin panel

### Step 1: Create a Gemini provider

1. Go to LLM → Cloud Providers
2. Click "Add Provider"
3. Type: Gemini
4. Enter the API key

### Step 2: Configure the proxy

1. In the provider dialog, find "VLESS Proxy"
2. Paste the VLESS URL
3. Click "Test proxy"

### Step 3: Verify

The test checks:
- That the VLESS URL is valid
- That xray-core is available
- The connection to the VLESS server
- Access to the Google API through the proxy

### Step 4: Save

After a successful test, save the provider.

## API endpoints

| Endpoint | Description |
|----------|----------|
| `GET /admin/llm/proxy/status` | xray and proxy status |
| `POST /admin/llm/proxy/test` | Test a VLESS URL |
| `GET /admin/llm/proxy/validate` | Validate the URL format |

## Statuses

| Status | Description |
|--------|----------|
| 🟢 **Running** | The proxy is running |
| 🟡 **Configured** | Configured but not running |
| 🔴 **Not configured** | No VLESS URL set |
| ⚪ **xray not found** | xray-core is not installed |

## Storage

The VLESS URL is stored in the provider's `config` field:

```json
{
  "temperature": 0.7,
  "vless_url": "vless://uuid@host:port?..."
}
```

## Errors

| Error | Cause | Fix |
|--------|---------|---------|
| `xray not found` | xray-core is not installed | Install xray |
| `Invalid VLESS URL` | Wrong URL format | Check the format |
| `Connection refused` | The VLESS server is unreachable | Check the server |
| `Timeout` | Slow connection | Check the network |

## Fallback

If the proxy is unavailable, the system tries to connect directly and logs a warning.

## The proxy is global — what this means for localhost

`GeminiProvider` sets `HTTP_PROXY`/`HTTPS_PROXY` **for the whole process** (otherwise the Gemini SDK does not pick up the proxy). Side effect: every other HTTP request from the orchestrator also goes through VLESS — including calls to **local** services.

Hence two rules, already built into the code:

1. **Anything that talks to localhost creates its httpx client with `trust_env=False`.** This is how `VLLMLLMService.client`, the vLLM health check in `modules/llm/router.py` and `BridgeClient` (the WhatsApp bridge) are built. Without it, a request to `127.0.0.1:11434` went into the proxy, and the admin panel showed "vLLM unavailable" while the server was running.
2. **The proxy variables are set only if xray actually started.** Previously, when xray failed to start, `HTTP_PROXY` kept pointing to a closed port — and broke everything: the health check, `tiktoken`, downloads from HuggingFace. Now, if startup fails, the provider removes its values and works directly, leaving a warning in the log.

The symptom that gives it away: "the local model is listed as unavailable, although `curl localhost:11434/v1/models` responds" — check whether a Gemini provider with a proxy is enabled.

---

← [[Cloud-LLM-Providers]] | [[Home]]
