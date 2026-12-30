<!--
source: 0e9ec166828e
name: Model fine-tuning (LoRA)
description: Fine-tune Sekretar24 models locally: LoRA adapters for Qwen2.5-7B from Telegram exports or project data, and Qwen3-TTS voice training on your GPU.
-->

# Fine-tuning

The fine-tuning system includes two independent pipelines: **LLM fine-tuning** (LoRA adapters for the language model) and **TTS fine-tuning** (training the Qwen3-TTS voice model). Both are available in the admin panel in the «Fine-tune» section (Finetune; two sub-tabs: LLM Training and TTS Training). LoRA training is the Local (LoRA) mode of the LLM Training sub-tab; the Cloud AI mode is described in [[Cloud-AI-Training]].

## Screenshot

<!-- Insert a screenshot of the Finetune page -->
![Finetune](images/finetune.png)

---

## LLM Fine-tuning (LoRA)

The language model is fine-tuned with **LoRA (Low-Rank Adaptation)** — only low-rank matrices in the attention layers are modified, which needs far less VRAM and time than full fine-tuning.

Base model: `Qwen/Qwen2.5-7B-Instruct`. Quantization: 4-bit NF4 (bitsandbytes). Target modules: `q_proj`, `k_proj`, `v_proj`.

### Process overview

```
1. Data preparation      →  Upload a Telegram JSON or generate from the project
2. Dataset processing    →  Parsing → filtering → JSONL
3. Parameter setup       →  Pick a preset or tune manually
4. Training              →  Run train.py as a subprocess, real-time monitoring
5. Adapter activation    →  Select the adapter → restart vLLM
```

### 1. Data preparation

There are two ways to get a training dataset:

#### From a Telegram export

1. Export a chat from Telegram Desktop (JSON format — the `result.json` file)
2. In Fine-tune → LLM Training, in the Dataset (Telegram Export) block, click **"Select File"**, choose the file and click **"Upload"**
3. Set the processing parameters:

| Parameter | Description | Default |
|----------|----------|--------------|
| **owner_name** | Owner's name (whose messages become the assistant's replies) | — |
| **transcribe_voice** | Transcribe voice messages with Whisper | false |
| **min_dialog_messages** | Minimum messages in a dialogue for it to be included | 2 |
| **max_message_length** | Maximum message length (characters) | 2000 |
| **max_dialog_length** | Maximum messages in one dialogue (long ones are split) | 20 |
| **include_groups** | Include group chats | false |

4. Click **"Process Telegram Export"** — the system parses the JSON, filters it, merges consecutive messages from the same author and splits it into chunks

**Output JSONL format:**

```json
{"messages": [{"from": "user", "value": "Hi, how are you?"}, {"from": "assistant", "value": "Hello! All good, how can I help?"}]}
```

The file is saved to `finetune/datasets/{output_name}_dataset.jsonl`.

#### Generating from the project

The **"Generate Project Dataset"** button creates training data automatically from several sources:

| Source | Flag | What it includes |
|----------|------|-------------|
| **Sales scenarios** | include_tz | Dialogues from the bot's spec (docs/tz/) |
| **FAQ** | include_faq | All question-answer pairs from the database |
| **Documentation** | include_docs | Technical Q&A from CLAUDE.md and docs/ |
| **Escalation** | include_escalation | Templates for handing a client over to an operator |
| **Code** | include_code | Python routers, ORM models, Pydantic schemas, docstrings |
| **GitHub** | github_repo_url + github_branch | Shallow clone of an external repository (GitHub or GitLab), parsing *.py and *.md |

Result: `finetune/datasets/project_dataset.jsonl`.

#### From a knowledge collection

The **"Датасет из коллекции знаний"** ("Dataset from a knowledge collection") block: choose a collection and click **"Собрать датасет"** ("Build dataset"). Every section of the documents becomes a question-answer pair, with no neural network involved, so the answers contain nothing that is not in the documents. The file is named `collection-<collection code>.jsonl`. When training starts on such a dataset, it is first rebuilt from the current documents.

The "Секретарь24 — вики, документация и код" (wiki, docs and code) collection updates itself every 15 minutes, and so does the wiki.

> For accurate answers about documents, attaching the collection to the chat is enough: search always sees the latest text. Fine-tuning reinforces terms and style, while the facts in it go out of date.

#### How Q&A pairs are generated

The dataset is built **without a neural network** — pure pattern matching over code and documentation:

**From Python code:**
- `@router.get/post` + docstring → *"What does the GET /admin/... endpoint do?"*
- SQLAlchemy models → *"What fields does table X have?"* + list of fields
- `SECRETARY_PERSONAS`, `PROVIDER_TYPES` and other dict configs → *"Which personas/providers are available?"*
- Pydantic BaseModel → *"What parameters does X accept?"* + fields with types

**From Markdown documentation (wiki-pages/, README.md):**
- `##`/`###` sections → a question based on keywords in the heading:
  - `install/setup` → *"How do I set up..."*
  - `api/endpoint` → *"How do I use the API..."*
  - `error/problem` → *"How do I fix..."*
- Code blocks (\`\`\`bash/python) → a question based on the command type:
  - `docker` → *"How do I run it with Docker?"*
  - `curl` → *"How do I call the API?"*
  - `pytest` → *"How do I run the tests?"*
- Tables → *"Which parameters are available?"* + the whole table

**Sales scenarios** and **escalations** are hardcoded in `finetune_manager.py` (~15 realistic dialogues with objections, prices and cases).

**FAQ** — copied directly from the DB: question → answer, unmodified.

**GitHub** — shallow clone (`--depth 1`), parsing `*.py` + `*.md` with the same methods, deleted after processing. Timeout: 60 s.

### 2. Training parameters

Three ready-made presets plus manual tuning:

| Parameter | Quick | Standard | Thorough | Description |
|----------|-------|----------|----------|----------|
| **LoRA Rank** | 4 | 8 | 16 | Adapter rank (higher = more parameters) |
| **LoRA Alpha** | 8 | 16 | 32 | Scaling factor |
| **LoRA Dropout** | 0.05 | 0.05 | 0.05 | Dropout in LoRA layers |
| **Batch Size** | 1 | 1 | 1 | Batch size (limited by VRAM) |
| **Grad Accumulation** | 32 | 64 | 128 | Accumulation steps (effective batch) |
| **Learning Rate** | 2e-4 | 2e-4 | 2e-4 | Initial learning rate |
| **Epochs** | 1 | 1 | 2 | Number of epochs |
| **Max Seq Length** | 512 | 768 | 1024 | Maximum sequence length |

Additionally: `warmup_ratio` (0.03), `weight_decay` (0.01), `gradient_checkpointing` (true), `fp16` (true).

The configuration is saved to `finetune/training_config.json`.

### 3. Training

**Start:** choose a dataset in the Training block (the newest one by default) and click **"Start"**. The system runs `finetune/train.py` as a subprocess in a separate virtualenv (`~/qwen-finetune/train_venv`) with the chosen dataset and the saved parameters. It needs about 6 GB of free video memory: stop the local model on the LLM page first.

**Real-time monitoring:**

- **Progress bar** — current step / total steps, percentage
- **Metrics** — epoch, loss, learning rate, ETA (estimated time remaining)
- **Logs** — the last 100 lines in a scrollable window (up to 10K lines are kept)
- **SSE stream** — `GET /admin/finetune/train/log` for real-time logs

**Stopping:** the **"Stop"** button ends the process. Checkpoints are saved every 200 steps.

> Only one training run can be active at a time (process-level lock).

### 4. Adapter management

When training finishes, the adapter appears in the list. Storage: `finetune/adapters/{name}/final/` (files `adapter_config.json` + `adapter_model.safetensors`).

| Action | Description |
|----------|----------|
| **Activate** | Mark the adapter as active (written to `finetune/adapters/.active`) |
| **Delete** | Delete the adapter directory |

**Deployment:** vLLM does not read `.active` — `start_gpu.sh` loads the adapter from the `LORA_PATH` path (default `finetune/adapters/qwen2.5-7b-lydia-lora/final`). To apply a different adapter, set its path in `LORA_PATH` and **restart vLLM**. Hot swapping via the vLLM API is planned.

**Alternative — merging weights:** the `finetune/merge_lora.py` script merges the LoRA weights into the base model, producing a single model. It needs ~30GB of RAM (loaded on the CPU). After merging, the adapter is not needed for inference.

### Dataset statistics

The tab shows statistics for the current dataset:
- Number of sessions/dialogues
- Total number of messages
- Approximate token count
- File size
- Breakdown by source (for the project dataset)

---

## TTS Fine-tuning (Qwen3-TTS)

Fine-tuning the voice model to create a custom voice.

Base model: `Qwen/Qwen3-TTS-12Hz-1.7B-Base`. Base directory: `~/qwen3-tts/`.

### Process overview

```
1. Upload voice samples        →  WAV/MP3/OGG files
2. Transcription               →  Whisper (auto) or manual text entry
3. Dataset preparation         →  Extract audio codes with the tokenizer
4. Training                    →  sft_12hz.py, checkpoints per epoch
```

### 1. Uploading voice samples

Upload audio files (WAV, MP3, OGG): **"Select Files"**, then **"Upload All"**. The system automatically gets the duration via `soundfile`. Metadata is stored in `~/qwen3-tts/samples_metadata.json`.

Each sample shows: file name, duration, size, transcript.

### 2. Transcription

The **"Transcribe with Whisper"** button runs speech recognition on all samples.

| Parameter | Description | Options |
|----------|----------|----------|
| **whisper_model** | Whisper model size | tiny, base, small, medium, large |
| **language** | Language | ru, en, etc. |
| **min_duration_sec** | Minimum sample duration | 1.0 |
| **max_duration_sec** | Maximum sample duration | 30.0 |

You can edit a transcript manually with the edit button next to each sample.

### 3. Dataset preparation

The **"Prepare Dataset"** button calls `prepare_data.py`, which:
1. Creates a raw JSONL with audio paths and transcripts
2. Extracts audio codes with the base model's tokenizer
3. Builds the final JSONL for training

### 4. Training

| Parameter | Default | Description |
|----------|--------------|----------|
| **batch_size** | 2 | Batch size |
| **gradient_accumulation_steps** | 4 | Accumulation steps |
| **learning_rate** | 2e-5 | Learning rate |
| **num_epochs** | 3 | Number of epochs |

Checkpoints are saved per epoch: `checkpoint-epoch-1/`, `checkpoint-epoch-2/`, etc.

Monitoring works the same as for the LLM: progress, loss, logs.

### Trained models

The list of trained models shows the number of epochs and the modification date.

---

## Requirements

| Resource | LLM Fine-tuning | TTS Fine-tuning |
|--------|-----------------|-----------------|
| **GPU** | RTX 3060+ (12GB VRAM) | RTX 3060+ (12GB VRAM) |
| **RAM** | 16GB+ (30GB for merge_lora) | 16GB+ |
| **Disk** | ~50MB per adapter | ~500MB per checkpoint |
| **Virtualenv** | `~/qwen-finetune/train_venv` | `~/qwen3-tts/tts_venv` |

> All training happens locally; no data is sent to the cloud.

---

## API endpoints

### LLM Fine-tuning

```
# Dataset
POST /admin/finetune/dataset/upload              # Upload a Telegram export
POST /admin/finetune/dataset/process             # Process into JSONL
GET  /admin/finetune/dataset/config              # Processing settings
POST /admin/finetune/dataset/config              # Update settings
GET  /admin/finetune/dataset/processing-status   # Processing progress
GET  /admin/finetune/dataset/stats               # Dataset statistics
GET  /admin/finetune/dataset/list                # List datasets
POST /admin/finetune/dataset/augment             # Dataset augmentation
POST /admin/finetune/dataset/generate-project    # Generate from the project

# Training
GET  /admin/finetune/config                      # Training parameters + presets
POST /admin/finetune/config                      # Update parameters
POST /admin/finetune/train/start                 # Start training
POST /admin/finetune/train/stop                  # Stop training
GET  /admin/finetune/train/status                # Training progress
GET  /admin/finetune/train/log                   # SSE log stream

# Adapters
GET    /admin/finetune/adapters                  # List adapters
POST   /admin/finetune/adapters/activate         # Activate an adapter
DELETE /admin/finetune/adapters/{name}            # Delete an adapter
```

### TTS Fine-tuning

```
# Samples
GET    /admin/tts-finetune/samples                        # List samples
POST   /admin/tts-finetune/samples/upload                 # Upload audio
DELETE /admin/tts-finetune/samples/{filename}              # Delete a sample
PUT    /admin/tts-finetune/samples/{filename}/transcript   # Set a transcript

# Processing
POST /admin/tts-finetune/transcribe              # Transcribe samples
POST /admin/tts-finetune/prepare                 # Prepare the dataset
GET  /admin/tts-finetune/processing-status       # Processing progress

# Training
GET  /admin/tts-finetune/config                  # Configuration
POST /admin/tts-finetune/config                  # Update the configuration
POST /admin/tts-finetune/train/start             # Start training
POST /admin/tts-finetune/train/stop              # Stop training
GET  /admin/tts-finetune/train/status            # Training progress
GET  /admin/tts-finetune/train/log               # Training logs
GET  /admin/tts-finetune/models                  # List trained models
```

---

## File structure

```
finetune/                              # LLM fine-tuning scripts and data
├── train.py                           # SFT trainer (HuggingFace TRL)
├── prepare_dataset.py                 # Telegram JSON → JSONL parser
├── merge_lora.py                      # Merge LoRA weights into the base model
├── quantize_awq.py                    # AWQ quantization
├── training_config.json               # Saved training parameters
├── datasets/
│   ├── result.json                    # Raw Telegram export
│   └── *_dataset.jsonl                # Processed datasets
└── adapters/
    ├── .active                        # Name of the active adapter
    └── {adapter_name}/final/
        ├── adapter_config.json        # LoRA configuration
        └── adapter_model.safetensors  # Adapter weights

finetune_manager.py                    # LLM fine-tuning manager (singleton)
tts_finetune_manager.py                # TTS fine-tuning manager (singleton)

~/qwen3-tts/                           # TTS fine-tuning (external directory)
├── voice_samples/                     # Uploaded audio files
├── samples_metadata.json              # Sample metadata
├── tts_config.json                    # TTS training configuration
├── finetuning/                        # Training data
└── tts_venv/                          # Python virtualenv
```

---

← [[FAQ]] | [[Monitoring]] →
