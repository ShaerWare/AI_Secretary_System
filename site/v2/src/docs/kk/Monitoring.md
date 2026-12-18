<!--
source: e2e77557ecae
name: Сервер мониторингі
description: Жүйені толық бақылау: GPU, CPU, RAM, дискілер, Docker контейнерлері, желі, процестер және логтар — нақты уақыттағы графиктермен.
-->
# Мониторинг

Жүйені толық бақылау: GPU, CPU, RAM, дискілер, Docker контейнерлері, желі, процестер және логтар.

> **Көрінуі:** `cloud` режимінде және `web` рөлі үшін жасырылған.

## Шолу

Мониторинг беті деректерді nvidia-smi, psutil және Docker CLI арқылы жинау үшін `SystemMonitor` (`system_monitor.py`) қолданады. Деректер SSE арқылы нақты уақытта жаңартылады, қажет болғанда polling-ке ауысады.

## GPU метрикалары

### Нақты уақыттағы графиктер

| Метрика | Сипаттамасы | Дереккөз |
|---------|----------|----------|
| **Utilization** | GPU жүктемесі (%) | nvidia-smi |
| **VRAM Usage** | Бейнежадыны пайдалану (MB) | nvidia-smi |
| **Temperature** | Температура (°C) | nvidia-smi |
| **Power Draw** | Энергия тұтыну (W) | nvidia-smi |
| **Fan Speed** | Желдеткіш жылдамдығы (%) | nvidia-smi |

Графиктер Chart.js негізінде, 5 минуттық тарих (5 секунд аралықпен 60 нүкте).

### GPU туралы толық ақпарат

| Өріс | Сипаттамасы |
|------|----------|
| **Атауы** | NVIDIA RTX 3060 және т.б. |
| **Driver** | NVIDIA драйверінің нұсқасы |
| **Compute Capability** | CC нұсқасы (мысалы, 8.6) |
| **PCIe** | Шинаның буыны мен ені |
| **Memory** | Total / Used / Free (MB) |

Fallback: nvidia-smi қолжетімсіз болса, деректер PyTorch (`torch.cuda`) арқылы алынады.

## CPU метрикалары

| Метрика | Сипаттамасы |
|---------|----------|
| **Model** | Процессор моделі |
| **Cores** | Физикалық / логикалық ядролар |
| **Frequency** | Ағымдағы / максималды жиілік (MHz) |
| **Usage** | Жалпы жүктеме (%) |
| **Per-core** | Әр ядроның жүктемесі |
| **Temperature** | CPU температурасы (coretemp/k10temp) |
| **Load Average** | 1m / 5m / 15m |

## Жады

| Метрика | Сипаттамасы |
|---------|----------|
| **RAM** | Total / Used / Free / Available (GB) + пайыз |
| **Swap** | Total / Used (GB) + пайыз |

## Дискілер

Әр бөлім үшін (squashfs/tmpfs/snap қоспағанда):

| Өріс | Сипаттамасы |
|------|----------|
| **Device** | `/dev/sda1` және т.б. |
| **Mount** | Тіркеу нүктесі |
| **Type** | Файлдық жүйе (ext4, xfs) |
| **Usage** | Total / Used / Free (GB) + пайыз |

## Bot Process Watcher

Жүйе бот процестерінің (Telegram, WhatsApp) күйін `bot-process-watcher` мерзімді тапсырмасы арқылы автоматты түрде бақылайды (аралығы 30с, `TaskRegistry` ішінде тіркеледі).

| Параметр | Мәні |
|----------|----------|
| **Тексеру аралығы** | 30 секунд |
| **Initial delay** | 15 секунд |
| **Max auto-restart** | 3 әрекет |
| **Backoff** | 10с → 20с → 30с |
| **Есептегішті нөлдеу** | Uptime > 60с болғаннан кейін |

Аяқталған процесс анықталғанда EventBus арқылы `BotProcessDied` жарияланады:
- **Аудит** — exit_code және uptime көрсетілген `process_died` жазбасы ([[Audit#process_died]] қараңыз)
- **Auto-restart** — crash кезінде (exit_code ≠ 0) backoff-пен қайта іске қосу
- **Graceful stop** (exit_code = 0) — тек логқа жазу, қайта іске қоспайды

## Docker контейнерлері

Docker қолжетімді болса — барлық контейнерлер кестесі:

| Өріс | Сипаттамасы |
|------|----------|
| **Name** | Контейнер атауы |
| **Image** | Docker бейнесі |
| **Status** | Running / Exited / Created |
| **CPU** | CPU пайдалану (%) |
| **Memory** | RAM пайдалану (MB / лимит) |
| **Ports** | Бағытталған порттар |
| **Uptime** | Жұмыс уақыты |

## Желі

Әр физикалық интерфейс үшін (lo/docker/veth қоспағанда):

| Өріс | Сипаттамасы |
|------|----------|
| **Interface** | Атауы (eth0, ens3) |
| **IP** | IPv4 мекенжайы |
| **MAC** | MAC мекенжайы |
| **Traffic** | Sent / Received (MB) |
| **Packets** | Sent / Received |
| **Status** | Up / Down |

## Процестер

CPU + RAM бойынша үздік 10 процесс:

| Өріс | Сипаттамасы |
|------|----------|
| **PID** | Процесс ID |
| **Name** | Атауы |
| **CPU** | CPU пайдалану (%) |
| **Memory** | RAM пайдалану (%) және MB |
| **Status** | Running / Sleeping / Zombie |
| **Command** | Командалық жол (алғашқы 100 таңба) |

## Жүйелік ақпарат

| Өріс | Сипаттамасы |
|------|----------|
| **Hostname** | Хост атауы |
| **OS** | ОЖ және ядро нұсқасы |
| **Uptime** | Жүйенің жұмыс уақыты |
| **Boot Time** | Соңғы жүктелу уақыты |

## SSE және Polling

| Режим | Әрекеті |
|-------|-----------|
| **SSE** (басым) | `/admin/monitor/gpu/stream` арқылы лезде жаңарту |
| **Polling** (fallback) | `/admin/monitor/gpu` мекенжайына әр 5 секунд сайын сұрау |

Ауысу автоматты: SSE → қате болса → polling.

## API

| Endpoint | Сипаттамасы |
|----------|----------|
| `GET /admin/monitor/gpu` | GPU статистикасы |
| `GET /admin/monitor/gpu/stream` | GPU SSE ағыны |
| `GET /admin/monitor/health` | Компоненттер бойынша health check |
| `GET /admin/monitor/metrics` | Сұраулар метрикалары |
| `GET /admin/monitor/errors` | Соңғы қателер |
| `POST /admin/monitor/metrics/reset` | Есептегіштерді нөлдеу |
| `GET /admin/monitor/system` | Толық күй (GPU + CPU + RAM + Disk + Docker + Network + Processes) |

---

← [[Finetune]] | [[Models]] →
