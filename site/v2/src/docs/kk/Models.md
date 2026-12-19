<!--
source: cf3f46b8b7fa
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

XTTS алғаш қолданылғанда `~/.local/share/tts/` ішіне автоматты түрде жүктеледі. Piper модельдері `models/piper/` ішінде жатады.

### STT модельдері

| Модель | Қозғалтқыш | Тіл | Өлшемі |
|--------|--------|------|--------|
| vosk-model-ru-0.42 | Vosk | Орыс | ~1.5 GB |
| vosk-model-small-ru | Vosk | Орыс (шағын) | ~45 MB |
| Whisper | faster-whisper | Көптілді | Авто |

Vosk моделін `models/vosk/` ішіне қолмен жүктеу керек. Whisper автоматты түрде жүктеледі.

### LoRA адаптерлері

[[Finetune]] арқылы оқытылған LoRA адаптерлері:

| Адаптер | Негіз | Мақсаты |
|---------|------|------------|
| qwen2.5-7b-lydia-lora | Qwen2.5-7B | `start_gpu.sh` қосатын адаптер |

Орналасуы: `finetune/adapters/`.

## Модельді жүктеу

### Әкімші панелі арқылы

1. «Download from HuggingFace» бөлімінде модельді іздеу арқылы табыңыз немесе HuggingFace ID енгізіңіз: `Qwen/Qwen2.5-7B-Instruct-AWQ`
2. «Download» батырмасын басыңыз
3. Жүктелуін күтіңіз (прогресс-бар, жылдамдық, ETA)
4. Модель «Local Models» тізімінде пайда болады («Scan Models» батырмасы дискіні қайта сканерлейді)

### API арқылы

```bash
POST /admin/models/download
{"repo_id": "Qwen/Qwen2.5-7B-Instruct-AWQ"}
```

Прогресс: `GET /admin/models/download/status` (сұрау арқылы)

## Басқару

### Жою

1. Модельді таңдаңыз → себет белгішесі
2. Жоюды растаңыз («Delete»)

Тек HuggingFace кэшіндегі, `models/` және `finetune/` ішіндегі модельдерді жоюға болады. vLLM модельді пайдаланып отыр ма — тексеру жоқ, белсенді модельді жоймаңыз.

### LoRA белсендіру

```bash
POST /admin/finetune/adapters/activate
{"adapter": "qwen2.5-7b-lydia-lora"}
```

Hot-swap әзірге іске асырылмаған: адаптер тек белсенді деп белгіленеді, vLLM адаптерді `start_gpu.sh` ішіндегі `LORA_PATH`-тен қосады — ауыстырғаннан кейін vLLM-ді қайта іске қосыңыз.

## Сақтау жолдары

| Түрі | Жол |
|-----|------|
| LLM | `~/.cache/huggingface/` (HF Hub cache) |
| XTTS | `~/.local/share/tts/` |
| Piper | `models/piper/` |
| Vosk | `models/vosk/` |
| LoRA | `finetune/adapters/` |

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
| `GET /admin/models/list` | Модельдер тізімі |
| `POST /admin/models/scan` | Дискіні қайта сканерлеу |
| `GET /admin/models/search?query=` | HuggingFace-те іздеу |
| `POST /admin/models/download` | Жүктеуді бастау |
| `GET /admin/models/download/status` | Жүктеу күйі |
| `DELETE /admin/models/delete?path=` | Модельді жою |
| `GET /admin/finetune/adapters` | LoRA адаптерлерінің тізімі |
| `POST /admin/finetune/adapters/activate` | LoRA белсендіру |

---

← [[Monitoring]] | [[Widget]] →
