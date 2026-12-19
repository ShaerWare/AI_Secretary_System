<!--
source: 272ab173c9aa
name: Жүйе сервистері
description: Секретарь24 фондық сервистерін басқару: vLLM, XTTS, Piper, STT іске қосу, тоқтату, қайта іске қосу, күйді бақылау және логтарды қарау.
-->

# Сервистер

Жүйенің фондық сервистерін басқару: іске қосу, тоқтату, қайта іске қосу, күйді бақылау және логтарды қарау.

> **Көрінуі:** `cloud` режимінде және `web` рөлі үшін жасырылған (жергілікті сервистер жоқ).

## Тіркелген сервистер

`ServiceManager` (`service_manager.py`) мына сервистерді басқарады:

| Сервис | Сипаттама | Порт | GPU | Басқару |
|--------|----------|------|-----|------------|
| **vLLM** | Жергілікті LLM сервері | 11434 | Иә | Subprocess / Docker |
| **Orchestrator** | Негізгі FastAPI сервері | 8002 | — | Internal (systemd) |
| **XTTS** (Анна, Марина) | Дауысты клондау | — | Иә (CC ≥ 7.0) | Internal |
| **OpenVoice** | Балама TTS | — | Иә (CC ≥ 6.1) | Internal |
| **Piper** | Алдын ала оқытылған TTS (CPU) | — | Жоқ | Internal |

**Internal** сервистер orchestrator-мен бірге іске қосылады және оларды бөлек басқаруға болмайды.

### Docker режиміндегі vLLM

Docker анықталса, vLLM Docker API арқылы басқарылады:
- GPU бар `ai-secretary-vllm` контейнерін жасау/іске қосу
- Модельдерді ауыстыру: контейнерді жою → жаңасын жасау
- `ai-secretary` желісіне автоматты қосылу

## Күй карточкалары

Әр сервис карточка ретінде көрсетіледі:

| Өріс | Сипаттама |
|------|----------|
| **Күйі** | Running (жасыл) / Not running (қызыл) |
| **PID** | Процесс ID-і (немесе Docker үшін container_id) |
| **Memory** | RAM пайдалану (MB) |
| **Port** | Сервис порты (болса) |
| **Last Error** | Соңғы қате (тоқтатылған сервис үшін) |

## Басқару

### Батырмалар

| Батырма | Әрекет | API |
|--------|----------|-----|
| **Start** | Сервисті іске қосу | `POST /admin/services/{name}/start` |
| **Stop** | Тоқтату (SIGTERM → 10 сек кейін SIGKILL) | `POST /admin/services/{name}/stop` |
| **Restart** | Қайта іске қосу (stop → wait 2s → start) | `POST /admin/services/{name}/restart` |
| **Start All** | Барлық сыртқы сервистерді іске қосу | `POST /admin/services/start-all` |
| **Stop All** | Барлық сыртқы сервистерді тоқтату | `POST /admin/services/stop-all` |

### vLLM моделін ауыстыру

1. Модельдің HuggingFace ID-ін көрсетіңіз (мысалы, `Qwen/Qwen2.5-7B-Instruct-AWQ`)
2. Жүйе ағымдағы контейнерді жойып, жаңасын жасайды
3. Модельді жүктеу 2-3 минут алады

## Логтар

### Лог файлдарының тізімі

`GET /admin/logs` барлық қолжетімді логтарды қайтарады: сервистер конфигурацияларынан + `logs/` ішіндегі файлдар.

### Логтарды қарау

| Функция | Сипаттама |
|---------|----------|
| **Оқу** | Соңғы N жол (`GET /admin/logs/{logfile}?lines=100&offset=0`) |
| **Іздеу** | Ішкі жол бойынша сүзу (`&search=ERROR`) |
| **SSE стриминг** | Нақты уақыттағы жаңа жолдар (`GET /admin/logs/stream/{logfile}`) |

### Қолжетімді логтар

| Лог | Жол |
|-----|------|
| **orchestrator** | `logs/orchestrator.log` |
| **vllm** | `logs/vllm.log` |
| **telegram_bot** | `logs/telegram_bot_{instance_id}.log` |
| **whatsapp_bot** | `logs/whatsapp_bot_{instance_id}.log` |

## vLLM конфигурациясы

| Параметр | Сипаттама | Әдепкі |
|----------|----------|--------------|
| `VLLM_API_URL` | Сервер API-інің URL-і | `http://localhost:11434` |
| `VLLM_CONTAINER_NAME` | Docker контейнерінің аты | `ai-secretary-vllm` |
| `VLLM_GPU_ID` | Контейнерге арналған GPU ID-і | `1` |
| `--gpu-memory-utilization` | VRAM лимиті (контейнер жалауы, `service_manager.py` ішінде берілген) | `0.5` (50%) |

## API

| Endpoint | Сипаттама |
|----------|----------|
| `GET /admin/services/status` | Барлық сервистердің күйі |
| `POST /admin/services/{name}/start` | Іске қосу |
| `POST /admin/services/{name}/stop` | Тоқтату |
| `POST /admin/services/{name}/restart` | Қайта іске қосу |
| `POST /admin/services/start-all` | Барлығын іске қосу |
| `POST /admin/services/stop-all` | Барлығын тоқтату |
| `GET /admin/logs` | Лог файлдарының тізімі |
| `GET /admin/logs/{logfile}` | Логты оқу |
| `GET /admin/logs/stream/{logfile}` | Логты SSE стримингі |

---

← [[Chat]] | [[LLM]] →
