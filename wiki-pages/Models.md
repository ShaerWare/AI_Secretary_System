# Models (Модели)

Управление AI-моделями: загрузка из HuggingFace Hub, просмотр, удаление, переключение.

> **Видимость:** Скрыта в режиме `cloud` и для роли `web`.

## Категории моделей

### LLM модели (для vLLM)

| Модель | Параметры | Формат | VRAM | Скорость |
|--------|-----------|--------|------|----------|
| Qwen2.5-7B-Instruct-AWQ | 7B | AWQ-Int4 | ~6 GB | Быстро |
| Qwen2.5-7B-Instruct | 7B | FP16 | ~14 GB | Быстро |
| Llama-3.1-8B-Instruct-GPTQ | 8B | GPTQ-Int4 | ~8 GB | Быстро |
| DeepSeek-7B-Chat | 7B | FP16 | ~14 GB | Средне |

**Рекомендация:** AWQ/GPTQ модели для GPU с 12 GB VRAM.

### TTS модели

| Модель | Движок | Размер | GPU |
|--------|--------|--------|-----|
| XTTS v2 | Coqui TTS | ~2 GB | CC ≥ 7.0 |
| ru_RU-dmitri-medium | Piper | ~60 MB | CPU |
| ru_RU-irina-medium | Piper | ~60 MB | CPU |

XTTS скачивается автоматически при первом использовании в `~/.local/share/tts/`. Piper модели лежат в `models/piper/`.

### STT модели

| Модель | Движок | Язык | Размер |
|--------|--------|------|--------|
| vosk-model-ru-0.42 | Vosk | Русский | ~1.5 GB |
| vosk-model-small-ru | Vosk | Русский (мини) | ~45 MB |
| Whisper | faster-whisper | Мульти | Авто |

Vosk модель нужно скачать вручную в `models/vosk/`. Whisper скачивается автоматически.

### LoRA адаптеры

Обученные LoRA адаптеры из [[Finetune]]:

| Адаптер | База | Назначение |
|---------|------|------------|
| qwen2.5-7b-lydia-lora | Qwen2.5-7B | Адаптер, который подключает `start_gpu.sh` |

Расположение: `finetune/adapters/`.

## Загрузка модели

### Через админ-панель

1. В секции "Download from HuggingFace" найдите модель поиском или введите HuggingFace ID: `Qwen/Qwen2.5-7B-Instruct-AWQ`
2. Нажмите "Download"
3. Дождитесь загрузки (прогресс-бар, скорость, ETA)
4. Модель появится в списке "Local Models" (кнопка "Scan Models" пересканирует диск)

### Через API

```bash
POST /admin/models/download
{"repo_id": "Qwen/Qwen2.5-7B-Instruct-AWQ"}
```

Прогресс: `GET /admin/models/download/status` (опрос)

## Управление

### Удаление

1. Выберите модель → иконка корзины
2. Подтвердите удаление ("Delete")

Удалять можно только модели из кэша HuggingFace, `models/` и `finetune/`. Проверки, не использует ли модель vLLM, нет — не удаляйте активную модель.

### Активация LoRA

```bash
POST /admin/finetune/adapters/activate
{"adapter": "qwen2.5-7b-lydia-lora"}
```

Hot-swap пока не реализован: адаптер только помечается активным, vLLM подключает адаптер из `LORA_PATH` в `start_gpu.sh` — после смены перезапустите vLLM.

## Пути хранения

| Тип | Путь |
|-----|------|
| LLM | `~/.cache/huggingface/` (HF Hub cache) |
| XTTS | `~/.local/share/tts/` |
| Piper | `models/piper/` |
| Vosk | `models/vosk/` |
| LoRA | `finetune/adapters/` |

## Выбор модели по VRAM

| VRAM | Рекомендация |
|------|-------------|
| 8 GB | Qwen2.5-7B AWQ (+ Piper TTS) |
| 12 GB | Qwen2.5-7B AWQ + XTTS v2 |
| 16 GB+ | Llama-3.1-8B FP16 + XTTS v2 |
| Без GPU | Cloud LLM + Piper TTS |

## API

| Endpoint | Описание |
|----------|----------|
| `GET /admin/models/list` | Список моделей |
| `POST /admin/models/scan` | Пересканировать диск |
| `GET /admin/models/search?query=` | Поиск на HuggingFace |
| `POST /admin/models/download` | Начать загрузку |
| `GET /admin/models/download/status` | Статус загрузки |
| `DELETE /admin/models/delete?path=` | Удалить модель |
| `GET /admin/finetune/adapters` | Список LoRA адаптеров |
| `POST /admin/finetune/adapters/activate` | Активировать LoRA |

---

← [[Monitoring]] | [[Widget]] →
