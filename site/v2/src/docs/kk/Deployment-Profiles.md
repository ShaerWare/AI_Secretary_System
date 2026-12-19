<!--
source: b8a74c770552
name: Өрістету профильдері
description: DEPLOYMENT_MODE айнымалысы арқылы жүйенің жұмыс режимін басқару: GPU-сервердегі толық жиынтық немесе тек бұлттық LLM-мен жұмыс істейтін cloud режимі.
-->
# Өрістету профильдері

Жүйенің жұмыс режимі `DEPLOYMENT_MODE` орта айнымалысы арқылы басқарылады. Бір кодты GPU-серверде (толық жиынтық) және бұлтта (тек бұлттық LLM, ауыр GPU-тәуелділіктерсіз) іске қосуға мүмкіндік береді.

## Бұл не үшін керек

Өрістету профильдерінсіз жүйе **әрқашан** барлық сервистерді жүктейді — XTTS, Piper, OpenVoice, STT, GSM, GPU мониторингі. GPU жоқ бұлттық серверде бұл мыналарға әкеледі:
- Инициализациялау әрекеті кезінде логтардағы артық қателер
- Әкімші панеліндегі мағынасыз қойындылар (TTS, Models, Monitoring)
- API-дегі қажетсіз роутерлер мен эндпоинттер

Deployment Profiles бұл мәселені **инфрақұрылым** деңгейінде шешеді, пайдаланушы рөлдеріне (олар **қолжетімділік құқықтарын** басқарады) ортогональ түрде.

## Үш режим

| Режим | Айнымалы | Не жүктеледі |
|-------|-----------|-----------------|
| **Full** (әдепкі) | `DEPLOYMENT_MODE=full` | Барлық сервистер: GPU, TTS, STT, GSM, бұлттық LLM |
| **Cloud** | `DEPLOYMENT_MODE=cloud` | Тек бұлттық LLM, боттар, виджеттер, FAQ, Wiki RAG |
| **Local** | `DEPLOYMENT_MODE=local` | Full-мен бірдей (конфигурация анық болу үшін айқын opt-in) |

## Баптау

### Docker

`.env` файлына қосыңыз:

```bash
DEPLOYMENT_MODE=cloud    # GPU жоқ бұлттық сервер үшін
```

`docker-compose.yml` бұл айнымалыны контейнерге өзі бермейді: `orchestrator` сервисінің `environment:` секциясына `- DEPLOYMENT_MODE=${DEPLOYMENT_MODE:-full}` жолын қосыңыз.

Содан кейін қайта жинаңыз:

```bash
docker compose build && docker compose up -d
```

### Жергілікті орнату

`.env` файлына қосыңыз немесе іске қосар алдында экспорттаңыз:

```bash
export DEPLOYMENT_MODE=cloud
./start_cpu.sh
```

### Тексеру

```bash
# Health эндпоинті ағымдағы режимді көрсетеді
curl -s http://localhost:8002/health | python3 -m json.tool

# Немесе тікелей
curl -s http://localhost:8002/admin/deployment-mode
# → {"mode": "cloud"}
```

## Cloud режимінде не өшіріледі

### Backend (orchestrator.py + modules/*/startup.py)

**Тіркелмейтін роутерлер:**
- `services.router` — vLLM басқару (start/stop/restart)
- `monitor.router` — GPU метрикалары, логтар
- `gsm.router` — GSM телефония (SIM7600E-H)
- `stt.router` — сөйлеуді танудың қызметтік эндпоинттері (күй, модельдер, тест). Чаттағы дауыспен енгізу (`/admin/stt/engines`, `/admin/stt/transcribe`) әрқашан тіркеледі және cloud режимінде жазбаны туннель арқылы жұмыс станциясына жібереді
- `tts.router` — дауыс пресеттері (XTTS/Piper)
- LLM мен TTS-ті қосымша оқыту, дауыстар, модельдер, интернеттен қолжетімділік (`modules/network`)

**Инициализацияланбайтын сервистер:**
- Piper TTS
- OpenVoice v2
- XTTS v2 (Анна және Марина)
- STT (Vosk/Whisper)
- GSM Service

**Cloud режимінде не жұмыс істейді:**
- Бұлттық LLM (Gemini, OpenAI, Claude, DeepSeek, Kimi, OpenRouter)
- Чат (бұлттық LLM-мен)
- Telegram боттары
- WhatsApp боттары
- Веб-виджеттер
- FAQ жүйесі
- Wiki RAG (білім базасы)
- amoCRM интеграциясы
- Аудит және қолданыс
- Сату воронкасы және төлемдер
- Бэкаптар және баптаулар

**Health эндпоинті** — Cloud режимінде `healthy` күйі TTS-ті талап етпейді (тек LLM).

### Frontend (әкімші панелі)

**Cloud режимінде жасырылатын қойындылар:**

| Қойынды | Себебі |
|---------|---------|
| Басқару тақтасы (Dashboard) | GPU жоқ болса, GPU спарклайндарының мағынасы жоқ |
| Сервистер (Services) | vLLM start/stop қолжетімсіз |
| Дауыс (TTS) | XTTS/Piper пресеттері қажет емес |
| Мониторинг (Monitoring) | GPU/CPU метрикалары өзекті емес |
| Модельдер (Models) | HuggingFace модельдері жүктелмейді |
| Телефония (GSM) | Аппараттық модем жоқ |

Жасырын қойындыға URL арқылы тікелей өтуге тырысқанда — `/chat` бетіне редирект жасалады. «Оқыту» қойындысы (Finetune) Cloud режимінде қалады, бірақ тек Cloud AI-ды (білім базасын) көрсетеді — LoRA оқыту GPU-ді талап етеді.

## Deployment Mode және пайдаланушы рөлдері

Бұл екі **ортогональ** механизм:

| Аспект | Deployment Mode | Рөлдер (admin/user/web/guest) |
|--------|----------------|----------------------------|
| **Нені басқарады** | Не **бар** | Кім не **істей алады** |
| **Деңгей** | Инфрақұрылым | Авторизация |
| **Қайда бапталады** | `.env` файлы | Пайдаланушылар БД-сы |
| **Неге әсер етеді** | Роутерлер, сервистер, қойындылар | Қолжетімділік құқықтары, көрінуі |

Мысалдар:
- `DEPLOYMENT_MODE=cloud` + `admin` рөлі — бұлттық функцияларға толық қолжетімділік, бірақ GPU қойындылары жоқ
- `DEPLOYMENT_MODE=full` + `web` рөлі — GPU сервистері жүктелген, бірақ `web` пайдаланушысы оларды көрмейді
- `DEPLOYMENT_MODE=cloud` + `guest` рөлі — тек демо-чат және FAQ

## API

### GET /admin/deployment-mode

Ағымдағы өрістету режимін қайтарады.

**Жауап:**

```json
{
  "mode": "cloud"
}
```

Авторизацияны талап етпейді. Фронтенд қойындылардың көрінуін анықтау үшін пайдаланады.

### GET /health

Жауапқа `deployment_mode` өрісін қосады:

```json
{
  "status": "healthy",
  "deployment_mode": "cloud",
  "services": {
    "voice_clone_xtts_anna": false,
    "voice_clone_xtts_marina": false,
    "piper_tts": false,
    "stt": false,
    "llm": true,
    "llm_backend": "cloud (gemini: gemini-2.5-flash)"
  }
}
```

### GET /admin/auth/me

Пайдаланушы жауабына `deployment_mode` өрісін қосады:

```json
{
  "id": 1,
  "username": "admin",
  "role": "admin",
  "deployment_mode": "cloud"
}
```

## Өрістетудің типтік сценарийлері

### Бұлттық VPS (2 CPU, 4GB RAM)

```bash
DEPLOYMENT_MODE=cloud
LLM_BACKEND=cloud:1          # Gemini/OpenAI
```

Ең аз ресурстар, тек бұлттық LLM және боттар.

### GPU бар жергілікті жұмыс станциясы

```bash
DEPLOYMENT_MODE=full          # немесе мүлдем бермеуге болады
LLM_BACKEND=vllm
```

Толық жиынтық: vLLM + XTTS + STT + GSM.

### Демо-сервер

```bash
DEPLOYMENT_MODE=cloud
VITE_DEMO_MODE=true
```

Көрсетуге арналған бұлттық LLM. Қонақтар тек чат пен FAQ-ты көреді.
