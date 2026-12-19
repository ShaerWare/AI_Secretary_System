<!--
source: cf3f46b8b7fa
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

XTTS is downloaded automatically on first use into `~/.local/share/tts/`. Piper models live in `models/piper/`.

### STT models

| Model | Engine | Language | Size |
|--------|--------|------|--------|
| vosk-model-ru-0.42 | Vosk | Russian | ~1.5 GB |
| vosk-model-small-ru | Vosk | Russian (small) | ~45 MB |
| Whisper | faster-whisper | Multilingual | Auto |

The Vosk model has to be downloaded manually into `models/vosk/`. Whisper is downloaded automatically.

### LoRA adapters

LoRA adapters trained in [[Finetune]]:

| Adapter | Base | Purpose |
|---------|------|------------|
| qwen2.5-7b-lydia-lora | Qwen2.5-7B | The adapter that `start_gpu.sh` loads |

Location: `finetune/adapters/`.

## Downloading a model

### From the admin panel

1. In the "Download from HuggingFace" section, find the model by search or enter the HuggingFace ID: `Qwen/Qwen2.5-7B-Instruct-AWQ`
2. Click "Download"
3. Wait for the download to finish (progress bar, speed, ETA)
4. The model appears in the "Local Models" list (the "Scan Models" button rescans the disk)

### Via the API

```bash
POST /admin/models/download
{"repo_id": "Qwen/Qwen2.5-7B-Instruct-AWQ"}
```

Progress: `GET /admin/models/download/status` (polling)

## Management

### Deleting

1. Select a model → trash icon
2. Confirm the deletion ("Delete")

Only models from the HuggingFace cache, `models/` and `finetune/` can be deleted. There is no check whether vLLM is using the model — don't delete the active model.

### Activating a LoRA

```bash
POST /admin/finetune/adapters/activate
{"adapter": "qwen2.5-7b-lydia-lora"}
```

Hot-swap is not implemented yet: the adapter is only marked active; vLLM loads the adapter from `LORA_PATH` in `start_gpu.sh` — restart vLLM after switching.

## Storage paths

| Type | Path |
|-----|------|
| LLM | `~/.cache/huggingface/` (HF Hub cache) |
| XTTS | `~/.local/share/tts/` |
| Piper | `models/piper/` |
| Vosk | `models/vosk/` |
| LoRA | `finetune/adapters/` |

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
| `GET /admin/models/list` | List models |
| `POST /admin/models/scan` | Rescan the disk |
| `GET /admin/models/search?query=` | Search on HuggingFace |
| `POST /admin/models/download` | Start a download |
| `GET /admin/models/download/status` | Download status |
| `DELETE /admin/models/delete?path=` | Delete a model |
| `GET /admin/finetune/adapters` | List LoRA adapters |
| `POST /admin/finetune/adapters/activate` | Activate a LoRA |

---

← [[Monitoring]] | [[Widget]] →
