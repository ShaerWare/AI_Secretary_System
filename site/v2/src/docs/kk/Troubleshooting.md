<!--
source: 2e3498a26a82
name: Мәселелерді шешу
description: Секретарь24-те жиі кездесетін мәселелер және оларды шешу: vLLM және бұлттық LLM, TTS, Telegram-боттар, виджеттер, amoCRM, Docker, дерекқор және логтар.
-->
# Мәселелерді шешу

Жиі кездесетін мәселелер, олардың себептері және жою тәсілдері.

## vLLM / LLM

### vLLM іске қосылмайды

**Белгілері:**
- "CUDA out of memory" қатесі
- vllm контейнері іске қосылғанда құлайды
- vLLM API-ге жүгінгенде таймаут

**Себептері мен шешімдері:**

| Себеп | Шешім |
|---------|---------|
| GPU жады жеткіліксіз | vLLM ~6GB талап етеді. `nvidia-smi` тексеріңіз, басқа GPU процестерін жабыңыз |
| CUDA нұсқасы үйлесімсіз | NVIDIA драйверлерін жаңартыңыз (CUDA 11.8+ қажет) |
| Образ жүктелмеген | `docker pull vllm/vllm-openai:latest` орындаңыз (~9GB) |
| Модель жүктелмеген | `docker-compose.yml` ішіндегі модель жолын тексеріңіз |

**Тексеру:**
```bash
# vLLM контейнерінің логтары
docker logs ai-secretary-vllm

# API қолжетімділігі
curl http://localhost:11434/v1/models
```

### Cloud LLM жауап бермейді

**Белгілері:**
- Бұлттық провайдерге сұраныс кезінде таймаут
- "API key invalid" қатесі
- 429 Too Many Requests

**Шешімдері:**

| Мәселе | Шешім |
|----------|---------|
| API кілті қате | Кілтті Admin Panel → LLM → Бұлттық LLM провайдерлер ішінде тексеріңіз |
| Провайдер қолжетімсіз | Қолжетімділікті тексеру үшін «Тест» батырмасын басыңыз |
| Gemini бұғатталған | VLESS прокси баптаңыз ([[VLESS-Proxy]] қараңыз) |
| Лимит асып кетті | Басқа провайдерге ауысыңыз немесе квота қалпына келгенше күтіңіз |

**Тексеру:**
```bash
# API арқылы провайдер тесті (провайдер ID-і LLM бөлімінен)
curl -X POST http://localhost:8002/admin/llm/providers/<id>/test \
  -H "Authorization: Bearer <token>"
```

### LLM-нен баяу жауаптар

**Себептері:**
- Модель тым үлкен (>7B параметр)
- GPU басқа тапсырмалармен жүктелген
- Жоғары temperature / max_tokens

**Шешімдері:**
1. Жылдамырақ модельге ауысыңыз (7B орнына Qwen2.5-3B)
2. Admin Panel → Monitoring ішінде GPU utilization тексеріңіз
3. LLM баптауларында `max_tokens` азайтыңыз (2048 → 1024)
4. Болжамдырақ жауаптар үшін `temperature` төмендетіңіз

## TTS (сөйлеу синтезі)

### XTTS CUDA қатесі

**Белгілері:**
- "RuntimeError: CUDA error: no kernel image is available"
- XTTS-ке ауысқаннан кейін TTS жұмыс істемейді

**Себебі:** XTTS Compute Capability >= 7.0 бар GPU талап етеді

| GPU | Compute Capability | XTTS қолдауы |
|-----|-------------------|----------------|
| RTX 3060+ | 8.6 | ✅ |
| RTX 2060+ | 7.5 | ✅ |
| GTX 1080 Ti | 6.1 | ❌ (OpenVoice пайдаланыңыз) |
| GTX 1060 | 6.1 | ❌ (Piper пайдаланыңыз) |

**Шешім:** Admin Panel → Дауыс ішінде OpenVoice немесе Piper-ге ауысыңыз

### Чатта дыбыс жоқ

**Тексеру:**
1. Admin Panel → Дауыс → қажетті қозғалтқыштың дауысын таңдаңыз (XTTS, OpenVoice, Piper)
2. Admin Panel → Дауыс → XTTS пресетін таңдаңыз
3. Дауысты тестілеңіз: "Test Synthesis" секциясында мәтін енгізіңіз → "Synthesize"

**Ықтимал себептер:**

| Мәселе | Шешім |
|----------|---------|
| TTS engine таңдалмаған | XTTS, OpenVoice немесе Piper таңдаңыз |
| Voice preset жоқ | Admin Panel → TTS ішінде пресет құрыңыз |
| Синтез қатесі | orchestrator логтарын тексеріңіз: `docker logs ai-secretary` |

### TTS кезінде GPU out of memory

**Белгілері:**
- XTTS жұмыс істейді, бірақ біраз уақыттан кейін OOM-мен құлайды
- Бірнеше аудио синтезделгеннен кейін жүйе қатып қалады

**Себебі:** vLLM (50%, ~6GB) + XTTS (~5GB) 12GB GPU-ға сыймайды

**Шешімдері:**
1. XTTS-ті тек қысқа фразалар үшін пайдаланыңыз (<100 таңба)
2. Piper-ге ауысыңыз (CPU-да жұмыс істейді, GPU жады 0)
3. `docker-compose.yml` ішінде vLLM `gpu_memory_utilization` мәнін 0.4-ке дейін азайтыңыз
4. OpenVoice пайдаланыңыз (GPU жадын азырақ талап етеді)

## Telegram боттары

### Бот іске қосылмайды

**Белгілері:**
- Admin Panel → Telegram Bots ішінде "stopped" статусы
- Логтардағы қате: "Unauthorized"

**Тексеру:**
```bash
# Бот логтары (ID әкімші панелінен)
cat logs/telegram_bot_1.log

# Немесе нақты уақытта
tail -f logs/telegram_bot_1.log
```

**Шешімдері:**

| Қате | Шешім |
|--------|---------|
| "401 Unauthorized" | Токен қате — @BotFather-дан жаңасын алыңыз |
| "Conflict: terminated by other getUpdates" | Бот басқа жерде іске қосылған — көшірмесін тоқтатыңыз |
| "Network error" | Интернет қосылымын тексеріңіз |

### Бот хабарламаларға жауап бермейді

**Себептері:**

1. **LLM backend бапталмаған:** Admin Panel → Telegram Bots → [Bot] → AI Settings → LLM backend таңдаңыз
2. **vLLM қолжетімсіз:** `curl http://localhost:11434/v1/models` тексеріңіз
3. **Cloud LLM провайдері өшірулі:** Admin Panel → LLM → Бұлттық LLM провайдерлер → провайдерді қосыңыз
4. **Промптта қате бар:** боттың жүйелік промптының дұрыстығын тексеріңіз

**Дебаг:**
```bash
# Бот статусын тексеру
curl -X GET http://localhost:8002/admin/telegram/instances/<id>/status \
  -H "Authorization: Bearer <token>"

# Бот логының соңғы жолдары
curl -X GET http://localhost:8002/admin/telegram/instances/<id>/logs \
  -H "Authorization: Bearer <token>"
```

### Төлемдер жұмыс істемейді

**YooMoney (ЮMoney):**

1. Бот баптауларында Payment Config тексеріңіз
2. Дұрыс webhook URL көрсетілгеніне көз жеткізіңіз
3. ЮMoney баптауларындағы құпия кілтті тексеріңіз

**Telegram Stars:**

1. Бот баптауларында (ботты өңдеу терезесіндегі «Төлемдер» бөлімі) Stars қосылғанына көз жеткізіңіз
2. Боттың төлем қабылдауға құқығы бар екенін тексеріңіз (@BotFather → /mybots → Bot Settings → Payments)

## Виджеттер

### Виджет сайтта көрінбейді

**Белгілері:**
- `widget.js` скрипті жүктеледі, бірақ белгіше пайда болмайды
- Консольде қателер жоқ — өшірулі виджет жай ғана сызылмайды

**Себептері:**

| Мәселе | Шешім |
|----------|---------|
| Виджет өшірулі | Admin Panel → Чат-виджет → виджетті қосыңыз |
| Домен whitelist-те жоқ | Доменді `allowed_domains` ішіне қосыңыз (мысалы: `example.com`) |
| `/widget/status` `enabled: false` қайтарады | Виджет статусын API арқылы тексеріңіз |

**Статусты тексеру (жария эндпоинт):**
```bash
curl http://localhost:8002/widget/status?instance=<id>
# Жауап: {"enabled": true}
```

### CORS қателері

**Белгілері:**
- Браузер API-ге сұраныстарды бұғаттайды
- "Access-Control-Allow-Origin" қатесі

**Шешім:** CORS тақырыптарын сервер қояды. Әдепкі бойынша `CORS_ORIGINS=*` кез келген доменге рұқсат береді; егер `CORS_ORIGINS` ішінде домендер тізімі берілсе, тек солар және виджеттердің `allowed_domains` ішіндегі домендер рұқсат етіледі. Егер мәселе сақталса:

1. Виджеттің өзекті нұсқасын пайдаланып жатқаныңызды тексеріңіз
2. tunnel URL дұрыс екеніне көз жеткізіңіз (ngrok, cloudflare, etc.)
3. `.env` ішіндегі `CORS_ORIGINS` және виджеттің `allowed_domains` тексеріңіз

## amoCRM

### amoCRM-ге қосылу мүмкін емес

**Белгілері:**
- OAuth redirect жұмыс істемейді
- "invalid_client" қатесі
- Қосылымды тексеру кезінде таймаут

**Шешімдері:**

| Мәселе | Шешім |
|----------|---------|
| subdomain қате | Тексеріңіз: `yourcompany` болуы керек (`yourcompany.amocrm.ru` емес) |
| client_id / secret қате | amoCRM-дегі интеграция баптауларынан көшіріп алыңыз |
| redirect_uri қате | Интеграцияда көрсетілгенмен сәйкес келуі керек (мысалы: `http://localhost:8002/admin/crm/oauth-redirect`) |

**Қосылу:**
1. Admin Panel → CRM → «Баптаулар» қойындысы: субдоменді, Client ID, Client Secret және Redirect URI енгізіңіз
2. «Қосу» батырмасын басып, amoCRM-де қолжетімділікті растаңыз
3. Қайтып оралғаннан кейін жүйе кодты токендерге өзі алмастырады

### Docker amoCRM-ді көрмейді (хосттағы VPN)

**Белгілері:**
- amoCRM API хосттан қолжетімді, бірақ Docker контейнерінен қолжетімсіз
- "Connection timeout" қатесі

**Себебі:** VPN тек хостта бапталған, Docker bridge-дің қолжетімділігі жоқ

**Шешім:** Хостта прокси іске қосыңыз

1. **Хостта прокси скриптін іске қосыңыз:**
```bash
python scripts/amocrm_proxy.py
# Прокси http://localhost:8899 мекенжайында тыңдайды
```

2. **Docker-де env айнымалысын баптаңыз:**
```bash
AMOCRM_PROXY=http://host.docker.internal:8899
```

3. **orchestrator-ды қайта іске қосыңыз:**
```bash
docker compose restart orchestrator
```

Енді amoCRM-ге барлық сұраныстар VPN-ге қолжетімділігі бар хост-прокси арқылы өтеді.

## Docker

### Контейнерді іске қосқанда ModuleNotFoundError

**Белгілері:**
- Контейнер іске қосылған бойда құлайды
- Қате: `ModuleNotFoundError: No module named 'modules'` немесе `No module named 'modules.claude_code.router'`

**Себебі:** `modules/` және `whatsapp_bot/` директориялары Docker образында жоқ — Dockerfile-дағы `COPY` нұсқауларында жазылмаған.

**Шешім:** Dockerfile-да (екі сатыда да — GPU және CPU) мына жолдар бар екеніне көз жеткізіңіз:

```dockerfile
COPY modules/ ./modules/
COPY whatsapp_bot/ ./whatsapp_bot/
```

Қосқаннан кейін образды қайта жинаңыз:

```bash
docker compose up -d --build
```

### CPU build: openai-whisper жиналмайды

**Белгілері:**
- `pip install` `ModuleNotFoundError: No module named 'pkg_resources'` қатесімен құлайды
- CPU stage-де Docker образын жинау кезінде қате

**Себебі:** `openai-whisper` пакеті Docker CPU образындағы setuptools-тың жаңа нұсқаларымен үйлесімсіз.

**Шешім:** Dockerfile-дың CPU сатысында requirements орнату жолын ауыстырыңыз:

```dockerfile
# Мұның орнына:
&& pip install -r requirements.txt
# Мынаны пайдаланыңыз:
&& grep -v whisper requirements.txt > /tmp/req-cpu.txt && pip install -r /tmp/req-cpu.txt
```

CPU режимінде Whisper қажет емес — STT үшін Vosk пайдаланылады.

## Жалпы мәселелер

### Vosk моделі табылмады

**Белгілері:**
- STT жұмыс істемейді
- "Model path not found" қатесі

**Шешім:** Vosk моделін жүктеп алыңыз:

```bash
mkdir -p models/vosk
cd models/vosk
wget https://alphacephei.com/vosk/models/vosk-model-small-ru-0.22.zip
unzip vosk-model-small-ru-0.22.zip
mv vosk-model-small-ru-0.22 model
```

Жол мынадай болуы керек: `models/vosk/model/am/`, `models/vosk/model/graph/` және т.б.

### OpenWebUI vLLM-ге қосылмайды

**Белгілері:**
- OpenWebUI модельдерді көрмейді
- "Connection refused" қатесі

**Себебі:** Docker-де `localhost` пайдаланылады, ол контейнердің ішін көрсетеді

**Шешім:** OpenWebUI баптауларында көрсетіңіз:
```
http://172.17.0.1:11434
```
Бұл — контейнерлерден қолжетімді Docker bridge IP-і.

### Дерекқор қатесі

**Белгілері:**
- "database is locked"
- "unable to open database file"

**Шешімдері:**

| Мәселе | Шешім |
|----------|---------|
| Дискіде орын жеткіліксіз | Дискіні тазалаңыз: `df -h`, ескі логтарды жойыңыз |
| ДҚ файлы зақымданған | Сақтық көшірмеден API арқылы қалпына келтіріңіз: `GET /admin/backup/list`, содан кейін `POST /admin/backup/restore` ([[Backup]] қараңыз) |
| Миграция қолданылмаған | Миграцияларды іске қосыңыз: `alembic upgrade head` (және қажетті `python scripts/migrate_*.py`) |

**ДҚ тұтастығын тексеру:**
```bash
sqlite3 data/secretary.db "PRAGMA integrity_check;"
# Жауап мынадай болуы керек: ok
```

## Логтар және мониторинг

### Логтарды қайдан іздеу керек

| Сервис | Логтар жолы |
|--------|--------------|
| Orchestrator | `docker logs ai-secretary` (жергілікті: `logs/orchestrator.log`) |
| vLLM | `docker logs ai-secretary-vllm` |
| Telegram бот | `logs/telegram_bot_{id}.log` |
| GSM | orchestrator логтарында |

### Пайдалы командалар

```bash
# Барлық логтар нақты уақытта
docker compose logs -f

# Тек orchestrator
docker compose logs -f orchestrator

# Соңғы 100 жол
docker compose logs --tail=100 orchestrator

# Сервистер статусы
curl http://localhost:8002/health

# GPU мониторингі
nvidia-smi -l 1
```

## Қосымша көмек

Егер мәселе шешілмесе:

1. [[Installation]] тексеріңіз — мүмкін, орнату қадамы өткізіліп кеткен
2. [[API-Reference]] зерттеңіз — сұраныстардың дұрыс екеніне көз жеткізіңіз
3. GitHub-та логтар мен мәселе сипаттамасы бар issue ашыңыз
4. Жобаның Telegram-чатында сұрақ қойыңыз

---

← [[API-Reference]] | [[Home]] →
