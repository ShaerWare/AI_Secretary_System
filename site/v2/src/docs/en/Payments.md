<!--
source: 0ba2e85d25b7
name: Accepting payments in bots
title: Telegram Bot Payments: Stars, YooKassa, YooMoney — Sekretar24
description: Accept payments in Sekretar24 Telegram bots via Telegram Stars, YooKassa and YooMoney: setup, OAuth2, webhooks, products and payment statistics.
-->

# Payments

Setting up payment acceptance in Telegram bots via Telegram Stars, YooKassa and YooMoney.

## Screenshot

<!-- Insert a screenshot of the Payments page -->
![Payments](images/payments.png)

## Concept

Every Telegram bot can accept payments in three ways:
- **Telegram Stars (XTR)** — Telegram's native currency, no fee
- **YooKassa (RUB)** — through the Telegram Payments API with bank card support
- **YooMoney (RUB)** — OAuth2 integration with a YooMoney wallet

All three methods work in parallel — you can set up one or several for each bot.

Setup is on the **Telegram** page in the bot's card, the **«Payments»** block: the «Enable payments» toggle, then the payment methods and the «Products/Services» list.

## Telegram Stars (XTR)

### Setup

| Parameter | Description |
|----------|----------|
| **Enabled** | The «Accept payments in Telegram Stars (XTR)» toggle |

### How it works

```
1. The bot receives the /pay command
2. Creates a Telegram Invoice priced in stars (XTR) — the product's «Price (Stars)» field
3. The user pays with stars through Telegram
4. Telegram sends a PreCheckoutQuery → the bot confirms it
5. After a successful payment → SuccessfulPayment update
6. The bot processes the payment and delivers the product
```

### Advantages

- **No fee** for the recipient
- **Instant processing** — no delays
- **Cross-platform** — works wherever Telegram does

## YooKassa (RUB)

### Setup

| Parameter | Description |
|----------|----------|
| **YooKassa token** | YooKassa provider token for Telegram Payments (if set, the method is enabled) |

### Getting the Provider Token

1. Sign up at [YooKassa](https://yookassa.ru/)
2. Create a shop
3. In [@BotFather](https://t.me/BotFather): choose the bot → Payments → YooKassa
4. Copy the issued `provider_token`

### How it works

```
1. The bot creates a Telegram Invoice with the provider_token
2. The price is given in kopecks (100 = 1₽)
3. The user pays by card through Telegram
4. YooKassa processes the payment
5. Telegram sends a PreCheckoutQuery → the bot confirms it
6. SuccessfulPayment → the product is delivered
```

### Fee

- **YooKassa**: 2.8% + 10₽ per transaction (standard plan)

## YooMoney (RUB)

### Concept

YooMoney is integrated via **OAuth2 + Quickpay URL**:
- The bot gets access to the YooMoney wallet via OAuth2
- Generates personalized payment links (Quickpay)
- Receives payment notifications via a webhook

### OAuth2 setup

#### Step 1: Register the application

1. Open [YooMoney Apps](https://yoomoney.ru/myservices/new)
2. Create an application of type **"Web service"**
3. Set the Redirect URI: `https://your-server.com/admin/telegram/instances/{bot_id}/yoomoney/callback`
4. Get the `client_id` and `client_secret`

#### Step 2: Setup in the admin panel

| Parameter | Description |
|----------|----------|
| **client_id** | Application ID from YooMoney |
| **client_secret** | Application secret key; webhook signatures are also verified with it |
| **redirect_uri** | Callback URL, must be publicly accessible |

The wallet number is not entered separately — it is determined during authorization and shown in the «Wallet» line.

#### Step 3: Authorization

1. Click **«Authorize YooMoney»** (the button is visible once client_id is filled in)
2. In the window that opens, approve access to the wallet
3. After the redirect the system automatically exchanges the `code` for an `access_token`
4. The token is saved in the DB

### OAuth2 Flow

```
1. GET /admin/telegram/instances/{id}/yoomoney/auth-url
   → returns the authorization URL

2. The user follows the link → approves access

3. YooMoney redirects to the callback with ?code=...

4. GET /admin/telegram/instances/{id}/yoomoney/callback?code=...
   → the system exchanges the code for an access_token

5. The token is saved in yoomoney_access_token (DB)
```

### Quickpay URL

The bot generates personal payment links:

```
https://yoomoney.ru/quickpay/confirm.xml?
  receiver={wallet_id}&
  quickpay-form=button&
  targets={description}&
  paymentType=AC&
  sum={amount}&
  label={bot_id}_{product_id}_{user_id}&
  successURL={success_url}
```

| Parameter | Description |
|----------|----------|
| **receiver** | Recipient's wallet number |
| **targets** | Payment description (e.g. "Payment for service X") |
| **sum** | Amount in rubles |
| **label** | Identification label (format: `bot_id_product_id_user_id`) |
| **successURL** | Redirect URL after payment |

### Webhook

YooMoney sends payment notifications to `POST /webhooks/yoomoney`.

#### Setup in YooMoney

1. Open the wallet settings → Notifications
2. Enter the URL: `https://your-server.com/webhooks/yoomoney`
3. Enable HTTP notifications
4. Enter the notification secret — the same string as in the `client_secret` field in the admin panel

#### Notification format

```http
POST /webhooks/yoomoney
Content-Type: application/x-www-form-urlencoded

notification_type=p2p-incoming&
operation_id=123456789&
amount=100.00&
currency=643&
datetime=2026-02-11T12:00:00Z&
sender=410011234567890&
codepro=false&
label=bot-instance-id_product_1_user_12345&
sha1_hash=abcdef1234567890
```

#### Signature verification

The webhook computes the SHA-1 of the string:

```
notification_type&operation_id&amount&currency&datetime&sender&codepro&notification_secret&label
```

If it matches the `sha1_hash` from the request, the payment is confirmed.

#### Processing

```
1. The webhook receives the notification
2. Verifies sha1_hash
3. Parses the label → extracts bot_id, product_id, user_id
4. Saves the payment in the DB (PaymentRepository), amount in kopecks
5. Writes a JSON file to data/payment_notifications/{bot_id}_{operation_id}.json
```

### Status check

API: `GET /admin/telegram/instances/{id}/yoomoney/status`

```json
{
  "connected": true,
  "wallet_id": "410011234567890",
  "balance": 1500.0,
  "currency": "RUB",
  "account_type": "personal"
}
```

### Disconnecting

API: `POST /admin/telegram/instances/{id}/yoomoney/disconnect`

Deletes the `access_token` from the DB (the OAuth2 token becomes invalid on the YooMoney side only after it is explicitly revoked in the wallet settings).

## Products

Each bot has a list of products for sale:

| Field | Description |
|------|----------|
| **Title** | Product name |
| **Description** | Description (up to 255 characters) |
| **Price (kopecks)** | Price in kopecks (for YooKassa and YooMoney) |
| **Price (Stars)** | Price in XTR (for Telegram Stars) |

Products are configured in the **«Payments» → «Products/Services»** block of the bot settings; the «Payment success message» is there too.

## Payment statistics

### Payment list

API: `GET /admin/telegram/instances/{id}/payments`

Returns all payments for a specific bot:

```json
{
  "payments": [
    {
      "id": 1,
      "bot_id": "sales-bot",
      "user_id": 12345,
      "username": "410011234567890",
      "payment_type": "yoomoney",
      "product_id": "product_1",
      "amount": 10000,
      "currency": "RUB",
      "telegram_payment_id": "",
      "provider_payment_id": "123456789",
      "status": "completed",
      "created": "2026-02-11T12:00:00"
    }
  ]
}
```

### Aggregated statistics

API: `GET /admin/telegram/instances/{id}/payments/stats`

```json
{
  "stats": {
    "total_count": 150,
    "by_currency": {
      "RUB": {"count": 70, "total_amount": 1500000},
      "XTR": {"count": 80, "total_amount": 8000}
    }
  }
}
```

## API endpoints

### YooMoney OAuth2

| Method | Endpoint | Description |
|-------|----------|----------|
| GET | `/admin/telegram/instances/{id}/yoomoney/auth-url` | Get the OAuth2 authorization URL |
| GET | `/admin/telegram/instances/{id}/yoomoney/callback` | OAuth2 callback (exchange code for token) |
| GET | `/admin/telegram/instances/{id}/yoomoney/status` | Connection status |
| POST | `/admin/telegram/instances/{id}/yoomoney/disconnect` | Disable the integration |

### Payments

| Method | Endpoint | Description |
|-------|----------|----------|
| GET | `/admin/telegram/instances/{id}/payments` | Bot's payment list |
| GET | `/admin/telegram/instances/{id}/payments/stats` | Payment statistics |

### Webhook (public, no JWT)

| Method | Endpoint | Description |
|-------|----------|----------|
| POST | `/webhooks/yoomoney` | Receives notifications from YooMoney |

## RBAC

- **Admin** — sees and manages payments of all bots
- **User/Web** — only their own bots (`owner_id`)
- **Guest** — view statistics only (no access to sensitive data: tokens, secrets)

## Security

| Mechanism | Description |
|----------|----------|
| **SHA-1 check** | The YooMoney webhook verifies the `sha1_hash` signature |
| **Label format** | The `bot_id_product_id_user_id` label uniquely identifies a payment |
| **client_secret** | It is also the notification secret; stored in the DB, never returned in API responses |
| **OAuth2 tokens** | The `access_token` is stored encrypted in the DB (if configured) |

## Common problems

### The YooMoney webhook does not fire

**Solution:**
1. Check that HTTP notifications are enabled in the YooMoney wallet settings
2. Make sure the notification secret in the wallet settings matches the `client_secret` in the admin panel
3. Check the logs: `data/payment_notifications/` — are files being written?

### Telegram Stars are unavailable

**Solution:**
- Make sure the bot is registered via [@BotFather](https://t.me/BotFather)
- Telegram Stars are available only to verified bots

### The YooKassa PreCheckoutQuery is rejected

**Solution:**
1. Check that the `provider_token` is correct
2. Make sure the YooKassa shop is active
3. Check the bot logs for errors while handling the `PreCheckoutQuery`

---

← [[Telegram]] | [[Sales]] →
