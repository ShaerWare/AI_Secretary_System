<!--
source: 07a24b32c39c
name: Local models
description: Manage AI models in Sekretar24: download from the HuggingFace Hub, browse, delete and switch LLM, TTS, STT models and LoRA adapters.
-->
# Models

Managing AI models: downloading from the HuggingFace Hub, browsing, deleting, switching.

> **Visibility:** Hidden in `cloud` mode and for the `web` role.

## Model categories

### LLM models (for vLLM)

| Model | Parameters | Format | VRAM | Speed |
|--------|-----------|--------|------|----------|
| Qwen2.5-7B-Instruct-AWQ | 7B | AWQ-Int4 | ~6 GB | Fast |
| Qwen2.5-7B-Instruct | 7B | FP16 | ~14 GB | Fast |
| Llama-3.1-8B-Instruct-GPTQ | 8B | GPTQ-Int4 | ~8 GB | Fast |
| DeepSeek-7B-Chat | 7B | FP16 | ~14 GB | Medium |

**Recommendation:** AWQ/GPTQ models for a GPU with 12 GB of VRAM.

### TTS models

| Model | Engine | Size | GPU |
|--------|--------|--------|-----|
| XTTS v2 | Coqui TTS | ~2 GB | CC ≥ 7.0 |
| ru_RU-dmitri-medium | Piper | ~60 MB | CPU |
| ru_RU-irina-medium | Piper | ~60 MB | CPU |

XTTS is downloaded automatically on first use into `~/.cache/tts_models/`. Piper models live in `models/piper/`.

### STT models

| Model | Engine | Language | Size |
|--------|--------|------|--------|
| vosk-model-ru-0.42 | Vosk | Russian | ~1.5 GB |
| vosk-model-small-ru | Vosk | Russian (small) | ~45 MB |
| Whisper | OpenAI Whisper | Multilingual | Auto |

The Vosk model has to be downloaded manually into `models/vosk/`. Whisper is downloaded automatically.

### LoRA adapters

LoRA adapters trained in [[Finetune]]:

| Adapter | Base | Purpose |
|---------|------|------------|
| qwen2.5-7b-anna-lora | Qwen2.5-7B | Anna persona |
| qwen2.5-7b-marina-lora | Qwen2.5-7B | Marina persona |

Location: `models/lora/` or `finetune/output/`.

## Downloading a model

### From the admin panel

1. Click "Download model"
2. Enter the HuggingFace ID: `Qwen/Qwen2.5-7B-Instruct-AWQ`
3. Wait for the download to finish (progress bar, speed, ETA)
4. The model appears in the list

### Via the API

```bash
POST /admin/llm/models/download
{"model_id": "Qwen/Qwen2.5-7B-Instruct-AWQ"}
```

Progress via SSE: `GET /admin/llm/models/download/progress`

## Management

### Deleting

1. Select a model → trash icon
2. Confirm the deletion

A model used by the running vLLM cannot be deleted.

### Activating a LoRA

```bash
POST /admin/finetune/adapters/activate
{"adapter": "qwen2.5-7b-anna-lora"}
```

Hot-swap without restarting vLLM (if vLLM supports it).

## Storage paths

| Type | Path |
|-----|------|
| LLM | `~/.cache/huggingface/` (HF Hub cache) |
| XTTS | `~/.cache/tts_models/` |
| Piper | `models/piper/` |
| Vosk | `models/vosk/` |
| LoRA | `models/lora/` or `finetune/output/` |

## Choosing a model by VRAM

| VRAM | Recommendation |
|------|-------------|
| 8 GB | Qwen2.5-7B AWQ (+ Piper TTS) |
| 12 GB | Qwen2.5-7B AWQ + XTTS v2 |
| 16 GB+ | Llama-3.1-8B FP16 + XTTS v2 |
| No GPU | Cloud LLM + Piper TTS |

## API

| Endpoint | Description |
|----------|----------|
| `GET /admin/llm/models` | List models |
| `POST /admin/llm/models/download` | Start a download |
| `GET /admin/llm/models/download/progress` | Progress via SSE |
| `DELETE /admin/llm/models/{model_id}` | Delete a model |
| `GET /admin/finetune/adapters` | List LoRA adapters |
| `POST /admin/finetune/adapters/activate` | Activate a LoRA |

---

← [[Monitoring]] | [[Widget]] →
