<!--
source: 0ba2e85d25b7
name: Боттарда төлем қабылдау
title: Telegram-боттағы төлем: Stars, ЮKassa, ЮMoney — Секретарь24
description: Секретарь24 Telegram-боттарында Telegram Stars, YooKassa және YooMoney арқылы төлем қабылдауды баптау: тауарлар, вебхуктар, статистика.
-->
# Төлемдер

Telegram-боттарда Telegram Stars, YooKassa және YooMoney арқылы төлем қабылдауды баптау.

## Скриншот

<!-- Вставьте скриншот страницы Payments -->
![Payments](images/payments.png)

## Тұжырымдама

Әрбір Telegram-бот төлемдерді үш тәсілмен қабылдай алады:
- **Telegram Stars (XTR)** — Telegram-ның төл валютасы, комиссиясыз
- **YooKassa (RUB)** — банк карталарын қолдайтын Telegram Payments API арқылы
- **YooMoney (RUB)** — ЮMoney әмиянымен OAuth2 интеграциясы

Үш әдіс те қатар жұмыс істейді — әр бот үшін біреуін немесе бірнешеуін баптауға болады.

Баптау — **Telegram** бетінде бот карточкасында, **«Төлемдер»** блогы: «Төлемдерді қосу» ауыстырғышы, содан кейін төлем тәсілдері мен «Тауарлар/қызметтер» тізімі.

## Telegram Stars (XTR)

### Баптау

| Параметр | Сипаттама |
|----------|----------|
| **Қосулы** | «Telegram Stars (XTR) арқылы төлем қабылдау» ауыстырғышы |

### Қалай жұмыс істейді

```
1. Бот /pay командасын алады
2. Stars (XTR) бағасымен Telegram Invoice жасайды — тауардың «Бағасы (Stars)» өрісі
3. Пайдаланушы Telegram арқылы stars-пен төлейді
4. Telegram PreCheckoutQuery жібереді → бот растайды
5. Сәтті төлемнен кейін → SuccessfulPayment update
6. Бот төлемді өңдеп, өнімді береді
```

### Артықшылықтары

- Алушы үшін **комиссиясыз**
- **Лезде өңдеу** — кідірістер жоқ
- **Кроссплатформалық** — Telegram бар жердің бәрінде жұмыс істейді

## YooKassa (RUB)

### Баптау

| Параметр | Сипаттама |
|----------|----------|
| **YooKassa токені** | Telegram Payments үшін YooKassa provider token (берілсе — тәсіл қосулы) |

### Provider Token алу

1. [YooKassa](https://yookassa.ru/) жүйесінде тіркеліңіз
2. Дүкен құрыңыз
3. [@BotFather](https://t.me/BotFather) ішінде: ботты таңдаңыз → Payments → YooKassa
4. Берілген `provider_token` көшіріп алыңыз

### Қалай жұмыс істейді

```
1. Бот provider_token-мен Telegram Invoice жасайды
2. Баға тиынмен көрсетіледі (100 = 1₽)
3. Пайдаланушы Telegram арқылы картамен төлейді
4. YooKassa төлемді өңдейді
5. Telegram PreCheckoutQuery жібереді → бот растайды
6. SuccessfulPayment → өнім берілді
```

### Комиссия

- **YooKassa**: транзакция үшін 2.8% + 10₽ (стандартты тариф)

## YooMoney (RUB)

### Тұжырымдама

YooMoney **OAuth2 + Quickpay URL** арқылы біріктіріледі:
- Бот OAuth2 арқылы ЮMoney әмиянына қол жеткізеді
- Жекелендірілген төлем сілтемелерін (Quickpay) жасайды
- Төлемдер туралы хабарламаларды webhook арқылы алады

### OAuth2 баптау

#### 1-қадам: Қосымшаны тіркеу

1. [YooMoney Apps](https://yoomoney.ru/myservices/new) ашыңыз
2. **«Веб-сервис»** түріндегі қосымша құрыңыз
3. Redirect URI көрсетіңіз: `https://your-server.com/admin/telegram/instances/{bot_id}/yoomoney/callback`
4. `client_id` және `client_secret` алыңыз

#### 2-қадам: Әкімші панелінде баптау

| Параметр | Сипаттама |
|----------|----------|
| **client_id** | YooMoney-дегі қосымша ID-і |
| **client_secret** | Қосымшаның құпия кілті; вебхук қолтаңбасы да сол арқылы тексеріледі |
| **redirect_uri** | Кері шақыру URL, сырттан қолжетімді болуы тиіс |

Әмиян нөмірі бөлек енгізілмейді — ол авторизация кезінде анықталып, «Әмиян» жолында көрсетіледі.

#### 3-қадам: Авторизация

1. **«YooMoney авторизациясы»** батырмасын басыңыз (батырма client_id толтырылғанда көрінеді)
2. Ашылған терезеде әмиянға қол жеткізуді растаңыз
3. Редиректтен кейін жүйе `code`-ты `access_token`-ге автоматты түрде алмастырады
4. Токен ДҚ-да сақталады

### OAuth2 Flow

```
1. GET /admin/telegram/instances/{id}/yoomoney/auth-url
   → authorization URL қайтарады

2. Пайдаланушы сілтеме бойынша өтеді → қол жеткізуді растайды

3. YooMoney ?code=... параметрімен callback-ке редирект жасайды

4. GET /admin/telegram/instances/{id}/yoomoney/callback?code=...
   → жүйе code-ты access_token-ге алмастырады

5. Token yoomoney_access_token (ДҚ) ішінде сақталады
```

### Quickpay URL

Бот жеке төлем сілтемелерін жасайды:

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

| Параметр | Сипаттама |
|----------|----------|
| **receiver** | Алушының әмиян нөмірі |
| **targets** | Төлем сипаттамасы (мысалы, «X қызметі үшін төлем») |
| **sum** | Сома рубльмен |
| **label** | Сәйкестендіруге арналған белгі (формат: `bot_id_product_id_user_id`) |
| **successURL** | Төлемнен кейін редирект жасалатын URL |

### Webhook

YooMoney төлемдер туралы хабарламаларды `POST /webhooks/yoomoney` мекенжайына жібереді.

#### YooMoney-де баптау

1. Әмиян баптауларын ашыңыз → Хабарламалар
2. URL көрсетіңіз: `https://your-server.com/webhooks/yoomoney`
3. HTTP-хабарламаларды қосыңыз
4. Хабарламалар құпиясын көрсетіңіз — әкімші панеліндегі `client_secret` өрісіндегімен бірдей жол

#### Хабарлама форматы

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

#### Қолтаңбаны тексеру

Вебхук мына жолдан SHA-1 есептейді:

```
notification_type&operation_id&amount&currency&datetime&sender&codepro&notification_secret&label
```

Егер сұраныстағы `sha1_hash` сәйкес келсе — төлем расталды.

#### Өңдеу

```
1. Webhook хабарламаны алады
2. sha1_hash тексереді
3. label-ді талдайды → bot_id, product_id, user_id шығарады
4. Төлемді ДҚ-ға сақтайды (PaymentRepository), сома — тиынмен
5. data/payment_notifications/{bot_id}_{operation_id}.json ішіне JSON-файл жазады
```

### Статусты тексеру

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

### Ажырату

API: `POST /admin/telegram/instances/{id}/yoomoney/disconnect`

`access_token`-ді ДҚ-дан жояды (OAuth2 токені YooMoney жағында әмиян баптауларында анық күшін жойғаннан кейін ғана жарамсыз болады).

## Өнімдер

Әр боттың сатуға арналған өнімдер тізімі бар:

| Өріс | Сипаттама |
|------|----------|
| **Атауы** | Өнім атауы |
| **Сипаттамасы** | Сипаттама (255 таңбаға дейін) |
| **Бағасы (тиын)** | Тиынмен баға (YooKassa және YooMoney үшін) |
| **Бағасы (Stars)** | XTR-мен баға (Telegram Stars үшін) |

Өнімдер бот баптауларындағы **«Төлемдер» → «Тауарлар/қызметтер»** блогында бапталады; «Төлемнен кейінгі хабарлама» да сонда.

## Төлемдер статистикасы

### Төлемдер тізімі

API: `GET /admin/telegram/instances/{id}/payments`

Нақты боттың барлық төлемдерін қайтарады:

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

### Жиынтық статистика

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

## API эндпоинттері

### YooMoney OAuth2

| Әдіс | Endpoint | Сипаттама |
|-------|----------|----------|
| GET | `/admin/telegram/instances/{id}/yoomoney/auth-url` | OAuth2 authorization URL алу |
| GET | `/admin/telegram/instances/{id}/yoomoney/callback` | OAuth2 callback (code-ты token-ге алмастыру) |
| GET | `/admin/telegram/instances/{id}/yoomoney/status` | Қосылу статусы |
| POST | `/admin/telegram/instances/{id}/yoomoney/disconnect` | Интеграцияны ажырату |

### Төлемдер

| Әдіс | Endpoint | Сипаттама |
|-------|----------|----------|
| GET | `/admin/telegram/instances/{id}/payments` | Бот төлемдерінің тізімі |
| GET | `/admin/telegram/instances/{id}/payments/stats` | Төлемдер статистикасы |

### Webhook (жария, JWT-сіз)

| Әдіс | Endpoint | Сипаттама |
|-------|----------|----------|
| POST | `/webhooks/yoomoney` | YooMoney хабарламаларын қабылдау |

## RBAC

- **Admin** — барлық боттардың төлемдерін көреді және басқарады
- **User/Web** — тек өз боттары (`owner_id`)
- **Guest** — тек статистиканы қарау (sensitive деректерге қол жеткізусіз: tokens, secrets)

## Қауіпсіздік

| Механизм | Сипаттама |
|----------|----------|
| **SHA-1 тексеру** | YooMoney webhook `sha1_hash` қолтаңбасын тексереді |
| **Label format** | `bot_id_product_id_user_id` белгісі төлемді біржақты сәйкестендіреді |
| **client_secret** | Ол хабарламалар құпиясы да; ДҚ-да сақталады, API responses ішінде берілмейді |
| **OAuth2 tokens** | `access_token` ДҚ-да шифрланып сақталады (бапталған болса) |

## Жиі кездесетін мәселелер

### YooMoney webhook іске қосылмайды

**Шешім:**
1. ЮMoney әмиянының баптауларында HTTP-хабарламалар қосылғанын тексеріңіз
2. Әмиян баптауларындағы хабарламалар құпиясы әкімші панеліндегі `client_secret`-пен сәйкес келетініне көз жеткізіңіз
3. Логтарды тексеріңіз: `data/payment_notifications/` — файлдар жазылып жатыр ма?

### Telegram Stars қолжетімсіз

**Шешім:**
- Боттың [@BotFather](https://t.me/BotFather) арқылы тіркелгеніне көз жеткізіңіз
- Telegram Stars тек верификацияланған боттар үшін қолжетімді

### YooKassa PreCheckoutQuery қабылданбайды

**Шешім:**
1. `provider_token` дұрыстығын тексеріңіз
2. YooKassa-дағы дүкеннің белсенді екеніне көз жеткізіңіз
3. `PreCheckoutQuery` өңдеу кезіндегі қателерді бот логтарынан тексеріңіз

---

← [[Telegram]] | [[Sales]] →
