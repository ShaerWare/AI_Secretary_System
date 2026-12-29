<!--
source: ffd52601d001
name: Секретарь24 орнату
title: ЖИ-хатшыны өз серверіңізге орнату: Docker және қолмен — Секретарь24
description: Секретарь24 ЖИ-хатшысын өз серверіңізге қалай орнатуға болады: Docker немесе қолмен, бұлттық және жергілікті модельдерге талаптар, іске қосу. Тегін, ашық код.
-->
# Секретарь24 орнату

Жүйені орнату және іске қосу бойынша қадамдық нұсқаулық. Екі режим қолдау көрсетіледі: **Docker** (ұсынылады) және **жергілікті орнату**.

## Жүйелік талаптар

### Ең төменгі (CPU режимі — бұлттық LLM)

- ОЖ: Ubuntu 22.04+ / Debian 12+ / Docker бар кез келген Linux
- CPU: 2 ядро
- RAM: 4 ГБ
- Диск: 5 ГБ
- Бұлттық LLM API-кілті (Gemini, OpenAI, Claude, DeepSeek және т.б.)

### Ұсынылатын (GPU режимі — жергілікті LLM + дауысты клондау)

- ОЖ: NVIDIA драйверлері бар Ubuntu 22.04+
- GPU: NVIDIA RTX 3060 12GB немесе жақсырақ (CUDA CC >= 7.0)
- CPU: 4 ядро
- RAM: 16 ГБ
- Диск: 30 ГБ (модельдер ~15GB + Docker бейнелері ~9GB)

### GPU жадын бөлу (RTX 3060 12GB)

| Сервис | Жад | Мақсаты |
|--------|--------|------------|
| vLLM | ~6 ГБ (50%) | Жергілікті тілдік модель (Qwen/Llama/DeepSeek) |
| XTTS v2 | ~5 ГБ | Дауысты клондау |
| Жүйе | ~1 ГБ | Буфер |

## 1-тәсіл: Docker (ұсынылады)

### Алдын ала талаптар

```bash
# Docker және Docker Compose
curl -fsSL https://get.docker.com | sh
sudo usermod -aG docker $USER
# Осы командадан кейін жүйеге қайта кіріңіз

# GPU үшін: NVIDIA Container Toolkit
sudo apt install -y nvidia-container-toolkit
sudo systemctl restart docker
```

### Орнату

```bash
# 1. Репозиторийді клондаңыз
git clone https://github.com/ShaerWare/AI_Secretary_System.git
cd AI_Secretary_System

# 2. Конфигурация файлын жасаңыз
cp .env.docker.example .env

# 3. .env файлын өңдеңіз — API кілттерін көрсетіңіз (бұлттық LLM қолдансаңыз)
nano .env

# 4. Іске қосу
docker compose up -d          # GPU режимі
# немесе
docker compose -f docker-compose.yml -f docker-compose.cpu.yml up -d  # CPU режимі
```

> **CPU режимі (бұлттық модель, бейнекартасыз)**: іске қоспас бұрын `.env` ішіне `GEMINI_API_KEY` кілтін жазыңыз — онсыз compose кеңеспен тоқтайды. Бұл режимде NVIDIA бейнекартасы қажет емес (2026 жылғы желтоқсаннан бастап `docker-compose.cpu.yml` GPU резервін `deploy: !reset` арқылы алып тастайды). QR бойынша WhatsApp-көпір — бөлек `--profile whatsapp-bridge` профилі, оған `WHATSAPP_BRIDGE_TOKEN` қажет.

### Тексеру

```bash
# Контейнерлер күйі
docker compose ps

# Логтар
docker compose logs -f orchestrator

# Денсаулықты тексеру
curl http://localhost:8002/health
```

### Қолжетімділік

- Әкімші панелі: `http://localhost:8002/admin/`
- Логин: `admin`
- Құпиясөз: `admin`

> Әкімші панелінде `admin` / `admin` жұбы әрқашан сіздің жүйеңізді емес, тест деректері бар офлайн-демоны ашады. Алғаш кірмес бұрын әкімшіге басқа құпиясөз орнатыңыз: `python scripts/manage_users.py set-password admin <жаңа_құпиясөз>` (Docker-де — `docker exec ai-secretary python scripts/manage_users.py set-password admin <жаңа_құпиясөз>`).

## 2-тәсіл: Жергілікті орнату

### Алдын ала талаптар

```bash
# Python 3.11+
sudo apt install python3.11 python3.11-venv python3.11-dev

# Node.js 18+ (әкімші панелі үшін)
curl -fsSL https://deb.nodesource.com/setup_18.x | sudo -E bash -
sudo apt install -y nodejs

# Жүйелік тәуелділіктер
sudo apt install -y git ffmpeg redis-server
```

### Орнату

```bash
# 1. Репозиторийді клондаңыз
git clone https://github.com/ShaerWare/AI_Secretary_System.git
cd AI_Secretary_System

# 2. Python виртуалды ортасын жасаңыз
python3.11 -m venv venv
source venv/bin/activate

# 3. Python тәуелділіктерін орнатыңыз
pip install --upgrade pip
pip install -r requirements.txt

# CPU режимі үшін (ауыр TTS/STT-сіз):
pip install fastapi uvicorn python-multipart websockets slowapi \
    aiosqlite sqlalchemy[asyncio] redis pydantic python-dotenv \
    psutil aiohttp requests google-generativeai \
    python-telegram-bot aiogram piper-tts

# 4. Әкімші панелін жинаңыз
cd admin
npm install
npm run build
cd ..

# 5. .env жасаңыз
cp .env.example .env
nano .env

# 6. Дерекқорды инициализациялаңыз
python scripts/migrate_users.py
```

### Іске қосу

```bash
# CPU режимі (Piper TTS + бұлттық LLM)
./start_cpu.sh

# GPU режимі (XTTS, vLLM-сіз)
./start_gpu.sh

# GPU + vLLM
./start_gpu.sh --vllm       # Qwen2.5-7B + LoRA
./start_gpu.sh --llama      # Llama-3.1-8B
./start_gpu.sh --deepseek   # DeepSeek-7B
```

### Тексеру

```bash
curl http://localhost:8002/health
```

## Орнатудан кейінгі баптау

### 1. Пайдаланушыларды жасау

```bash
# Қарапайым пайдаланушы жасау
python scripts/manage_users.py create myuser mypassword --role user

# Веб-пайдаланушы жасау (шектеулі қолжетімділік)
python scripts/manage_users.py create webuser webpass --role web

# Пайдаланушылар тізімі
python scripts/manage_users.py list
```

Рөлдер:
- `admin` — барлық функцияларға толық қолжетімділік
- `user` — оқу + өз ресурстарына жазу, толық әкімші панелі
- `web` — user сияқты, бірақ сервер баптауларынсыз (vLLM, TTS, Models)
- `guest` — тек оқу (демо-қолжетімділік)

### 2. Бұлттық LLM қосу

1. Әкімші панелін ашыңыз → LLM
2. «Провайдер қосу» батырмасын басыңыз
3. Түрін таңдаңыз (Gemini, OpenAI, Claude, DeepSeek, OpenRouter, Kimi)
4. API-кілтін енгізіңіз
5. Тексеру үшін «Тест» батырмасын басыңыз
6. LLM backend-ті бұлттық провайдерге ауыстырыңыз

### 3. Telegram ботын баптау

1. [@BotFather](https://t.me/BotFather) арқылы бот жасаңыз
2. Бот токенін көшіріңіз
3. Әкімші панелі → Telegram → «Бот жасау»
4. Токенді қойыңыз, LLM backend пен промптты баптаңыз
5. «Іске қосу» батырмасын басыңыз

### 4. Веб-виджетті баптау

1. Әкімші панелі → Чат-виджет → «Виджет жасау»
2. Сыртқы көрінісі мен LLM backend-ті баптаңыз
3. Ендіру кодын көшіріңіз:

```html
<script src="http://your-server:8002/widget.js?instance=<виджет id>"></script>
```

### 5. Білім базасын жүктеу

1. Әкімші панелі → Оқыту → Cloud AI (немесе web-пайдаланушы үшін: Оқыту)
2. «Файлды таңдау», содан кейін «Жүктеу» батырмасын басыңыз — `.md` және `.txt` файлдары қолдау көрсетіледі
3. Жүктегеннен кейін «Қайта индекстеу» батырмасын басыңыз
4. Тексеру үшін «Іздеу тесті» функциясын пайдаланыңыз

Құжаттар серверде `wiki-pages/` қалтасында сақталады.

## Негізгі орта айнымалылары

| Айнымалы | Әдепкі мән | Сипаттамасы |
|------------|----------------------|----------|
| `LLM_BACKEND` | `vllm` | `vllm` (жергілікті GPU) немесе `cloud:{id}` (бұлттық провайдер) |
| `ORCHESTRATOR_PORT` | `8002` | Қолданба порты |
| `SECRETARY_PERSONA` | `anna` | Хатшы персонасы: `anna` немесе `marina` |
| `ADMIN_JWT_SECRET` | (авто) | JWT токендеріне арналған құпия (продакшн үшін орнатыңыз) |
| `GEMINI_API_KEY` | — | Gemini API-кілті (vLLM қолжетімсіз болғанда fallback үшін) |
| `HF_TOKEN` | — | Hugging Face токені (Llama сияқты жабық модельдер үшін) |
| `REDIS_URL` | `redis://localhost:6379/0` | Redis (міндетті емес, кэштеу) |
| `RATE_LIMIT_ENABLED` | `true` | Rate limiting қосу |
| `DEPLOYMENT_MODE` | `full` | Өрістету профилі: `full`, `cloud`, `local` ([[Deployment-Profiles]] қараңыз) |
| `DEV_MODE` | — | Vite dev server-ге (:5173) прокси жасау үшін `1` |

## Жаңарту

```bash
# Кодты жаңарту
git pull origin main

# Әкімші панелін қайта жинау
cd admin && npm install && npm run build && cd ..

# Жаңа миграцияларды орындау (бар болса)
alembic upgrade head

# Қайта іске қосу
# Docker:
docker compose restart

# Жергілікті:
# Ағымдағы процесті тоқтатып (Ctrl+C), қайта іске қосыңыз
./start_cpu.sh
```

## Ақауларды жою

### Сервер іске қосылмайды

```bash
# Логтарды тексеріңіз
tail -50 logs/orchestrator.log

# Тәуелділіктерді тексеріңіз
./venv/bin/pip install slowapi  # Жиі себеп: slowapi орнатылмаған
```

### vLLM іске қосылмайды (GPU)

```bash
# GPU тексеріңіз
nvidia-smi

# vLLM логтарын тексеріңіз
tail -50 logs/vllm.log

# Алғашқы іске қосу модельді жүктейді (~5-7GB) — күтіңіз
```

### XTTS үшін CUDA CC >= 7.0 бар GPU қажет

- RTX 3060 және одан жоғары — жұмыс істейді
- Ескі GPU үшін OpenVoice немесе Piper TTS бар CPU режимін пайдаланыңыз

### Әкімші панелі ашылмайды

```bash
# Қайта жинаңыз
cd admin && npm install && npm run build && cd ..

# Файлдардың орнында екенін тексеріңіз
ls admin/dist/index.html
```

### Redis қолжетімсіз

Redis міндетті емес. Жүйе онсыз да жұмыс істейді — логтарда ескерту болады, бірақ бәрі жұмыс істейді.
