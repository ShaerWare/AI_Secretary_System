<!--
source: abae3741863b
name: Gemini-ге арналған VLESS прокси
description: Шектеулері бар өңірлерден Google Gemini API-ге қол жеткізу үшін VLESS прокси баптау: xray-core, VLESS URL форматы, тексеру және жиі қателер.
-->

# Gemini-ге арналған VLESS прокси

Шектеулері бар өңірлерден Google Gemini API-ге қол жеткізу үшін VLESS проксиін баптау.

## Прокси қашан қажет

Google Gemini API кейбір өңірлерде қолжетімсіз болуы мүмкін. VLESS прокси бұл шектеулерді айналып өтуге мүмкіндік береді.

## Бұл қалай жұмыс істейді

```
Сіздің серверіңіз → xray-core (жергілікті) → VLESS сервер → Google API
```

1. `xray-core` жергілікті түрде іске қосылады
2. localhost-та SOCKS5/HTTP прокси жасайды
3. Gemini-ге сұраныстар осы прокси арқылы өтеді
4. Прокси оларды қашықтағы VLESS серверіне береді
5. VLESS сервер Google API-ге сұраныс жасайды

## Талаптар

### xray-core

**Docker:** Бейнеде орнатылған

**Жергілікті:**
```bash
mkdir -p bin && cd bin
wget https://github.com/XTLS/Xray-core/releases/download/v1.8.7/Xray-linux-64.zip
unzip Xray-linux-64.zip && chmod +x xray
```

### VLESS сервер

Сізге Reality немесе TLS қолдайтын VLESS сервер қажет. Мыналар мүмкін:
- VPS жалға алып, өзіңіз баптау
- VLESS бар коммерциялық VPN сервистерін пайдалану

## VLESS URL форматы

```
vless://UUID@HOST:PORT?security=SECURITY&pbk=PUBLIC_KEY&sid=SHORT_ID&type=TRANSPORT&flow=FLOW#NAME
```

### Параметрлер

| Параметр | Сипаттама | Мысал |
|----------|----------|--------|
| `UUID` | Бірегей идентификатор | `a1b2c3d4-...` |
| `HOST` | Сервер мекенжайы | `vless.example.com` |
| `PORT` | Порт | `443` |
| `security` | Қауіпсіздік протоколы | `reality`, `tls`, `none` |
| `pbk` | Public key (Reality үшін) | `abc123...` |
| `sid` | Short ID (Reality үшін) | `1234` |
| `type` | Транспорт | `tcp`, `ws`, `grpc` |
| `flow` | Flow control | `xtls-rprx-vision` |
| `#NAME` | Атауы (міндетті емес) | `#MyProxy` |

### Мысалдар

**Reality + TCP:**
```
vless://uuid@host:443?security=reality&pbk=PUBLIC_KEY&sid=SHORT_ID&type=tcp&flow=xtls-rprx-vision#MyVLESS
```

**TLS + WebSocket:**
```
vless://uuid@host:443?security=tls&type=ws&path=/ws#MyVLESS
```

## Әкімші панелінде баптау

### 1-қадам: Gemini провайдерін жасаңыз

1. LLM → Cloud Providers бөліміне өтіңіз
2. "Провайдер қосу" батырмасын басыңыз
3. Түрі: Gemini
4. API кілтін енгізіңіз

### 2-қадам: Проксиді баптаңыз

1. Провайдердің модаль терезесінде "VLESS Proxy (optional)" табыңыз
2. Бір немесе бірнеше VLESS URL қойыңыз — әр жолға біреуден (бірнеше мекенжай ағымдағы прокси қолжетімсіз болса, келесі проксиге автоматты түрде ауысуға мүмкіндік береді)
3. "Test All Proxies" батырмасын басыңыз — нәтиже әр прокси бойынша көрсетіледі

### 3-қадам: Тексеріңіз

Тест мыналарды тексереді:
- VLESS URL жарамдылығы
- xray-core қолжетімділігі
- VLESS серверіне қосылу
- Прокси арқылы Google API-ге қол жеткізу

### 4-қадам: Сақтаңыз

Тест сәтті өткеннен кейін провайдерді сақтаңыз.

## API эндпоинттері

| Эндпоинт | Сипаттама |
|----------|----------|
| `GET /admin/llm/proxy/status` | xray және прокси күйі |
| `POST /admin/llm/proxy/test` | VLESS URL тесті |
| `POST /admin/llm/proxy/test-multiple` | VLESS URL тізімінің тесті |
| `GET /admin/llm/proxy/validate` | URL форматын валидациялау |
| `POST /admin/llm/proxy/reset` | Тізімдегі барлық проксиді қайта қосу |
| `POST /admin/llm/proxy/switch-next` | Келесі проксиге қолмен ауысу |

## Күйлер

| Күй | Сипаттама |
|--------|----------|
| 🟢 **Running** | Прокси жұмыс істеп тұр |
| 🟡 **Configured** | Бапталған, бірақ іске қосылмаған |
| 🔴 **Not configured** | VLESS URL көрсетілмеген |
| ⚪ **xray not found** | xray-core орнатылмаған |

## Сақтау

VLESS URL-дер провайдердің `config` өрісінде тізім ретінде сақталады (бір мекенжайы бар ескі `vless_url` өрісі де оқылады):

```json
{
  "temperature": 0.7,
  "vless_urls": ["vless://uuid@host1:port?...#proxy1", "vless://uuid@host2:port?...#proxy2"]
}
```

## Қателер

| Қате | Себебі | Шешімі |
|--------|---------|---------|
| `xray not found` | xray-core орнатылмаған | xray орнатыңыз |
| `Invalid VLESS URL` | URL форматы қате | Форматты тексеріңіз |
| `Connection refused` | VLESS сервер қолжетімсіз | Серверді тексеріңіз |
| `Timeout` | Баяу байланыс | Желіні тексеріңіз |

## Fallback

Бірнеше прокси көрсетілсе, ағымдағысы істен шыққанда провайдер тізімдегі келесісіне ауысады. Прокси көтерілмесе, жүйе логтарда ескерту қалдырып, тікелей қосылуға тырысады.

## Прокси жаһандық — бұл localhost үшін нені білдіреді

`GeminiProvider` `HTTP_PROXY`/`HTTPS_PROXY` айнымалыларын **бүкіл процеске** орнатады (әйтпесе Gemini SDK проксиді қабылдамайды). Жанама әсері: оркестратордан шыққан кез келген басқа HTTP-сұраныс та VLESS арқылы өтеді — оның ішінде **жергілікті** сервистерге жүгіну де.

Осыдан кодқа енгізіліп қойған екі ереже шығады:

1. **localhost-қа баратынның бәрі `trust_env=False` бар httpx-клиент жасайды.** `VLLMLLMService.client`, `modules/llm/router.py` ішіндегі vLLM health-check және `BridgeClient` (WhatsApp көпірі) осылай жасалған. Онсыз `127.0.0.1:11434`-ке сұраныс проксиге кететін, ал әкімші панелі сервер тірі болса да «vLLM қолжетімсіз» деп көрсететін.
2. **Прокси айнымалылары xray шынымен көтерілгенде ғана орнатылады.** Бұрын xray іске қосылмаса, `HTTP_PROXY` жабық портқа нұсқап қала беретін — және бәрін қатарынан бұзатын: health-check, `tiktoken`, HuggingFace-тен жүктеулер. Енді сәтсіз іске қосылғанда провайдер өз мәндерін алып тастап, логта ескерту қалдырып, тікелей жұмыс істейді.

Мұны тануға болатын симптом: «`curl localhost:11434/v1/models` жауап берсе де, жергілікті модель қолжетімсіз болып тұр» — проксиі бар Gemini-провайдер қосулы емес пе, тексеріңіз.

---

← [[Cloud-LLM-Providers]] | [[Home]]
