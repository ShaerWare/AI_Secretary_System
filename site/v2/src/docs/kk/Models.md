<!--
source: 07a24b32c39c
name: Жергілікті модельдер
description: ЖИ модельдерін басқару: HuggingFace Hub-тан жүктеу, қарау, жою және ауыстыру. LLM, TTS, STT модельдері мен LoRA адаптерлері, VRAM бойынша таңдау.
-->
# Модельдер

ЖИ модельдерін басқару: HuggingFace Hub-тан жүктеу, қарау, жою, ауыстыру.

> **Көрінуі:** `cloud` режимінде және `web` рөлі үшін жасырылған.

## Модель санаттары

### LLM модельдері (vLLM үшін)

| Модель | Параметрлер | Формат | VRAM | Жылдамдық |
|--------|-----------|--------|------|----------|
| Qwen2.5-7B-Instruct-AWQ | 7B | AWQ-Int4 | ~6 GB | Жылдам |
| Qwen2.5-7B-Instruct | 7B | FP16 | ~14 GB | Жылдам |
| Llama-3.1-8B-Instruct-GPTQ | 8B | GPTQ-Int4 | ~8 GB | Жылдам |
| DeepSeek-7B-Chat | 7B | FP16 | ~14 GB | Орташа |

**Ұсыныс:** 12 GB VRAM бар GPU үшін AWQ/GPTQ модельдері.

### TTS модельдері

| Модель | Қозғалтқыш | Өлшемі | GPU |
|--------|--------|--------|-----|
| XTTS v2 | Coqui TTS | ~2 GB | CC ≥ 7.0 |
| ru_RU-dmitri-medium | Piper | ~60 MB | CPU |
| ru_RU-irina-medium | Piper | ~60 MB | CPU |

XTTS алғаш қолданылғанда `~/.cache/tts_models/` ішіне автоматты түрде жүктеледі. Piper модельдері `models/piper/` ішінде жатады.

### STT модельдері

| Модель | Қозғалтқыш | Тіл | Өлшемі |
|--------|--------|------|--------|
| vosk-model-ru-0.42 | Vosk | Орыс | ~1.5 GB |
| vosk-model-small-ru | Vosk | Орыс (шағын) | ~45 MB |
| Whisper | OpenAI Whisper | Көптілді | Авто |

Vosk моделін `models/vosk/` ішіне қолмен жүктеу керек. Whisper автоматты түрде жүктеледі.

### LoRA адаптерлері

[[Finetune]] арқылы оқытылған LoRA адаптерлері:

| Адаптер | Негіз | Мақсаты |
|---------|------|------------|
| qwen2.5-7b-anna-lora | Qwen2.5-7B | Анна персонасы |
| qwen2.5-7b-marina-lora | Qwen2.5-7B | Марина персонасы |

Орналасуы: `models/lora/` немесе `finetune/output/`.

## Модельді жүктеу

### Әкімші панелі арқылы

1. «Модельді жүктеу» батырмасын басыңыз
2. HuggingFace ID енгізіңіз: `Qwen/Qwen2.5-7B-Instruct-AWQ`
3. Жүктелуін күтіңіз (прогресс-бар, жылдамдық, ETA)
4. Модель тізімде пайда болады

### API арқылы

```bash
POST /admin/llm/models/download
{"model_id": "Qwen/Qwen2.5-7B-Instruct-AWQ"}
```

SSE арқылы прогресс: `GET /admin/llm/models/download/progress`

## Басқару

### Жою

1. Модельді таңдаңыз → себет белгішесі
2. Жоюды растаңыз

Белсенді vLLM пайдаланып отырған модельді жоюға болмайды.

### LoRA белсендіру

```bash
POST /admin/finetune/adapters/activate
{"adapter": "qwen2.5-7b-anna-lora"}
```

vLLM-ді қайта іске қоспай hot-swap (егер vLLM қолдаса).

## Сақтау жолдары

| Түрі | Жол |
|-----|------|
| LLM | `~/.cache/huggingface/` (HF Hub cache) |
| XTTS | `~/.cache/tts_models/` |
| Piper | `models/piper/` |
| Vosk | `models/vosk/` |
| LoRA | `models/lora/` немесе `finetune/output/` |

## VRAM бойынша модель таңдау

| VRAM | Ұсыныс |
|------|-------------|
| 8 GB | Qwen2.5-7B AWQ (+ Piper TTS) |
| 12 GB | Qwen2.5-7B AWQ + XTTS v2 |
| 16 GB+ | Llama-3.1-8B FP16 + XTTS v2 |
| GPU жоқ | Cloud LLM + Piper TTS |

## API

| Endpoint | Сипаттамасы |
|----------|----------|
| `GET /admin/llm/models` | Модельдер тізімі |
| `POST /admin/llm/models/download` | Жүктеуді бастау |
| `GET /admin/llm/models/download/progress` | Прогресс SSE |
| `DELETE /admin/llm/models/{model_id}` | Модельді жою |
| `GET /admin/finetune/adapters` | LoRA адаптерлерінің тізімі |
| `POST /admin/finetune/adapters/activate` | LoRA белсендіру |

---

← [[Monitoring]] | [[Widget]] →
