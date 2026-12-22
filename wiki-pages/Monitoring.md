# Monitoring (Мониторинг)

Полный мониторинг системы: GPU, CPU, RAM, диски, Docker контейнеры, сеть, процессы и логи.

> **Видимость:** Скрыта в режиме `cloud` и для всех, кроме администраторов (без права `users: manage` открывается только чат).

## Обзор

Страница мониторинга использует `SystemMonitor` (`system_monitor.py`) для сбора данных через nvidia-smi, psutil и Docker CLI. Данные обновляются опросом каждые 5 сек, история памяти GPU — через SSE.

## GPU метрики

### Графики реального времени

| Метрика | Описание | Источник |
|---------|----------|----------|
| **Utilization** | Загрузка GPU (%) | nvidia-smi |
| **VRAM Usage** | Использование видеопамяти (MB) | nvidia-smi |
| **Temperature** | Температура (°C) | nvidia-smi |
| **Power Draw** | Потребление энергии (W) | nvidia-smi |
| **Fan Speed** | Скорость вентилятора (%) | nvidia-smi |

Значения обновляются каждые 5 сек. График истории — «GPU #0 Memory History» (память GPU, данные SSE с интервалом 5 сек).

### Детальная информация о GPU

| Поле | Описание |
|------|----------|
| **Название** | NVIDIA RTX 3060 и т.д. |
| **Driver** | Версия драйвера NVIDIA |
| **Compute Capability** | CC версия (напр. 8.6) |
| **PCIe** | Поколение и ширина шины |
| **Memory** | Total / Used / Free (MB) |

Fallback: если nvidia-smi недоступен, данные берутся через PyTorch (`torch.cuda`).

## CPU метрики

| Метрика | Описание |
|---------|----------|
| **Model** | Модель процессора |
| **Cores** | Физические / логические ядра |
| **Frequency** | Текущая / максимальная частота (MHz) |
| **Usage** | Общая загрузка (%) |
| **Per-core** | Загрузка каждого ядра |
| **Temperature** | Температура CPU (coretemp/k10temp) |
| **Load Average** | 1m / 5m / 15m |

## Память

| Метрика | Описание |
|---------|----------|
| **RAM** | Total / Used / Free / Available (GB) + процент |
| **Swap** | Total / Used (GB) + процент |

## Диски

Для каждого раздела (без squashfs/tmpfs/snap):

| Поле | Описание |
|------|----------|
| **Device** | `/dev/sda1` и т.д. |
| **Mount** | Точка монтирования |
| **Type** | Файловая система (ext4, xfs) |
| **Usage** | Total / Used / Free (GB) + процент |

## Bot Process Watcher

Система автоматически отслеживает состояние бот-процессов (Telegram, WhatsApp) через периодический task `bot-process-watcher` (интервал 30с, регистрируется в `TaskRegistry`).

| Параметр | Значение |
|----------|----------|
| **Интервал проверки** | 30 секунд |
| **Initial delay** | 15 секунд |
| **Max auto-restart** | 3 попытки |
| **Backoff** | 10с → 20с → 30с |
| **Сброс счётчика** | После uptime > 60с |

При обнаружении завершённого процесса публикуется `BotProcessDied` через EventBus:
- **Аудит** — запись `process_died` с exit_code и uptime (см. [[Audit#process_died]])
- **Auto-restart** — перезапуск при crash (exit_code ≠ 0) с backoff
- **Graceful stop** (exit_code = 0) — только логирование, без перезапуска

## Docker контейнеры

Если Docker доступен — таблица всех контейнеров:

| Поле | Описание |
|------|----------|
| **Name** | Имя контейнера |
| **Image** | Docker образ |
| **Status** | Running / Exited / Created |
| **CPU** | Использование CPU (%) |
| **Memory** | Использование RAM (MB / лимит) |
| **Ports** | Проброшенные порты |
| **Uptime** | Время работы |

## Сеть

Для каждого физического интерфейса (без lo/docker/veth):

| Поле | Описание |
|------|----------|
| **Interface** | Имя (eth0, ens3) |
| **IP** | IPv4 адрес |
| **MAC** | MAC адрес |
| **Traffic** | Sent / Received (MB) |
| **Packets** | Sent / Received |
| **Status** | Up / Down |

## Процессы

Топ-10 процессов по CPU + RAM:

| Поле | Описание |
|------|----------|
| **PID** | ID процесса |
| **Name** | Имя |
| **CPU** | Использование CPU (%) |
| **Memory** | Использование RAM (%) и MB |
| **Status** | Running / Sleeping / Zombie |
| **Command** | Командная строка (первые 100 символов) |

## Системная информация

| Поле | Описание |
|------|----------|
| **Hostname** | Имя хоста |
| **OS** | ОС и версия ядра |
| **Uptime** | Время работы системы |
| **Boot Time** | Время последней загрузки |

## SSE vs Polling

| Режим | Поведение |
|-------|-----------|
| **SSE** | История памяти GPU через `/admin/monitor/gpu/stream` |
| **Polling** | Запрос каждые 5 секунд к `/admin/monitor/system` и `/admin/monitor/metrics`, каждые 10 секунд — к `/admin/monitor/health` |

На [[Dashboard]] спарклайны GPU переключаются автоматически: SSE → при ошибке → polling `/admin/monitor/gpu`.

## API

| Endpoint | Описание |
|----------|----------|
| `GET /admin/monitor/gpu` | GPU статистика |
| `GET /admin/monitor/gpu/stream` | SSE поток GPU |
| `GET /admin/monitor/health` | Компонентный health check |
| `GET /admin/monitor/metrics` | Метрики запросов |
| `GET /admin/monitor/errors` | Последние ошибки |
| `POST /admin/monitor/metrics/reset` | Сброс счётчиков |
| `GET /admin/monitor/system` | Полный статус (GPU + CPU + RAM + Disk + Docker + Network + Processes) |
| `GET /admin/monitor/rate-limits` | Текущие настройки rate limiting |
| `GET /admin/monitor/security` | Конфигурация безопасности (rate limits, CORS, security headers) |

---

← [[Finetune]] | [[Models]] →
