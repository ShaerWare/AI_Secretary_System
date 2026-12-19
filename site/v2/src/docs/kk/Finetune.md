<!--
source: 32a9b4f794e4
name: Модельдерді қосымша оқыту (LoRA)
description: Секретарь24-те модельдерді қосымша оқыту: тілдік модельге арналған LoRA-адаптерлер және Qwen3-TTS дауыстық моделі — датасеттер, параметрлер, оқыту және API.
-->
# Қосымша оқыту (Finetune)

Қосымша оқыту жүйесі екі тәуелсіз пайплайннан тұрады: **LLM fine-tuning** (тілдік модельге арналған LoRA-адаптерлер) және **TTS fine-tuning** (Qwen3-TTS дауыстық моделін қосымша оқыту). Екеуі де әкімші панеліндегі «Оқыту» бөлімінен қолжетімді (Finetune; екі ішкі қойынды: LLM Training және TTS Training). LoRA-оқыту — LLM Training ішкі қойындысының Local (LoRA) режимі; Cloud AI режимі [[Cloud-AI-Training]] бетінде сипатталған.

## Скриншот

<!-- Вставьте скриншот страницы Finetune -->
![Finetune](images/finetune.png)

---

## LLM Fine-tuning (LoRA)

Тілдік модельді **LoRA (Low-Rank Adaptation)** әдісімен қосымша оқыту — attention-қабаттардағы тек төмен рангті матрицалар өзгертіледі, бұл толық қосымша оқытуға қарағанда VRAM мен уақытты едәуір аз талап етеді.

Базалық модель: `Qwen/Qwen2.5-7B-Instruct`. Квантизация: 4-bit NF4 (bitsandbytes). Target modules: `q_proj`, `k_proj`, `v_proj`.

### Процесс реті

```
1. Деректерді дайындау    →  Telegram JSON жүктеу немесе жобадан генерациялау
2. Датасетті өңдеу         →  Парсинг → сүзгілеу → JSONL
3. Параметрлерді баптау    →  Пресет таңдау немесе қолмен баптау
4. Оқыту                   →  train.py-ды subprocess ретінде іске қосу, нақты уақыттағы мониторинг
5. Адаптерді белсендіру    →  Адаптерді таңдау → vLLM рестарты
```

### 1. Деректерді дайындау

Оқыту датасетін алудың екі тәсілі бар:

#### Telegram экспортынан

1. Telegram Desktop-тан чатты экспорттаңыз (JSON форматы — `result.json` файлы)
2. Оқыту → LLM Training бөлімінде, Dataset (Telegram Export) блогында **«Select File»** батырмасын басып, файлды таңдаңыз да, **«Upload»** батырмасын басыңыз
3. Өңдеу параметрлерін баптаңыз:

| Параметр | Сипаттама | Әдепкі |
|----------|----------|--------------|
| **owner_name** | Иесінің аты (кімнің хабарламалары assistant жауаптары болады) | — |
| **transcribe_voice** | Дауыстық хабарламаларды Whisper арқылы транскрипциялау | false |
| **min_dialog_messages** | Диалогты қосу үшін ең аз хабарлама саны | 2 |
| **max_message_length** | Хабарламаның ең үлкен ұзындығы (таңба) | 2000 |
| **max_dialog_length** | Бір диалогтағы ең көп хабарлама саны (ұзындары бөлінеді) | 20 |
| **include_groups** | Топтық чаттарды қосу | false |

4. **«Telegram Export-ты өңдеу»** батырмасын басыңыз — жүйе JSON-ды талдайды, сүзгілейді, бір автордың қатарынан келген хабарламаларын біріктіреді, чанктарға бөледі

**Шығыс JSONL форматы:**

```json
{"messages": [{"from": "user", "value": "Сәлем, қалайсыз?"}, {"from": "assistant", "value": "Сәлеметсіз бе! Бәрі жақсы, қалай көмектесе аламын?"}]}
```

Файл `finetune/datasets/{output_name}_dataset.jsonl` ішінде сақталады.

#### Жобадан генерациялау

**«Жобадан датасет генерациялау»** батырмасы оқыту деректерін бірнеше көзден автоматты түрде жасайды:

| Көз | Жалауша | Не кіреді |
|----------|------|-------------|
| **Сату сценарийлері** | include_tz | Бот ТТ-сындағы диалогтар (docs/tz/) |
| **FAQ** | include_faq | Дерекқордағы барлық сұрақ-жауап жұптары |
| **Құжаттама** | include_docs | CLAUDE.md және docs/ ішіндегі техникалық Q&A |
| **Эскалация** | include_escalation | Клиентті операторға беру үлгілері |
| **Код** | include_code | Python-роутерлер, ORM-модельдер, Pydantic-схемалар, docstrings |
| **GitHub** | github_repo_url + github_branch | Сыртқы репозиторийдің (GitHub немесе GitLab) shallow clone-ы, *.py және *.md парсингі |

Нәтиже: `finetune/datasets/project_dataset.jsonl`.

#### Q&A жұптарын генерациялау логикасы

Датасет **нейрожелісіз** жасалады — код пен құжаттама бойынша таза pattern matching:

**Python-кодтан:**
- `@router.get/post` + docstring → *«GET /admin/... endpoint-і не істейді?»*
- SQLAlchemy модельдері → *«X кестесінде қандай өрістер бар?»* + өрістер тізімі
- `SECRETARY_PERSONAS`, `PROVIDER_TYPES` және басқа dict-конфигтар → *«Қандай персоналар/провайдерлер қолжетімді?»*
- Pydantic BaseModel → *«X қандай параметрлерді қабылдайды?»* + типтері бар өрістер

**Markdown-құжаттамадан (wiki-pages/, README.md):**
- `##`/`###` бөлімдері → тақырыптың кілт сөздері бойынша сұрақ:
  - `install/setup` → *«Қалай баптау керек...»*
  - `api/endpoint` → *«API-ді қалай пайдалану керек...»*
  - `error/problem` → *«Қалай шешу керек...»*
- Код-блоктар (\`\`\`bash/python) → команда түрі бойынша сұрақ:
  - `docker` → *«Docker арқылы қалай іске қосу керек?»*
  - `curl` → *«API-ді қалай шақыру керек?»*
  - `pytest` → *«Тесттерді қалай іске қосу керек?»*
- Кестелер → *«Қандай параметрлер қолжетімді?»* + кесте толығымен

**Сату сценарийлері** мен **эскалациялар** — `finetune_manager.py` ішінде хардкод түрінде жазылған (қарсылықтар, бағалар, кейстер бар ~15 шынайы диалог).

**FAQ** — ДҚ-дан тікелей көшіру: сұрақ → жауап, өзгертусіз.

**GitHub** — shallow clone (`--depth 1`), `*.py` + `*.md` файлдарын сол әдістермен талдау, өңдегеннен кейін жою. Таймаут: 60 сек.

### 2. Оқыту параметрлерін баптау

Үш дайын пресет және қолмен баптау:

| Параметр | Quick | Standard | Thorough | Сипаттама |
|----------|-------|----------|----------|----------|
| **LoRA Rank** | 4 | 8 | 16 | Адаптер рангі (көбірек = параметрлер көбірек) |
| **LoRA Alpha** | 8 | 16 | 32 | Масштабтау коэффициенті |
| **LoRA Dropout** | 0.05 | 0.05 | 0.05 | LoRA-қабаттардағы Dropout |
| **Batch Size** | 1 | 1 | 1 | Батч өлшемі (VRAM-мен шектелген) |
| **Grad Accumulation** | 32 | 64 | 128 | Аккумуляция қадамдары (тиімді батч) |
| **Learning Rate** | 2e-4 | 2e-4 | 2e-4 | Бастапқы оқыту жылдамдығы |
| **Epochs** | 1 | 1 | 2 | Эпохалар саны |
| **Max Seq Length** | 512 | 768 | 1024 | Тізбектің ең үлкен ұзындығы |

Қосымша: `warmup_ratio` (0.03), `weight_decay` (0.01), `gradient_checkpointing` (true), `fp16` (true).

Конфигурация `finetune/training_config.json` ішінде сақталады.

### 3. Оқыту

**Іске қосу:** Training блогындағы **«Start»** батырмасын басыңыз. Жүйе `finetune/train.py`-ды бөлек virtualenv ішінде (`~/qwen-finetune/train_venv`) `CUDA_VISIBLE_DEVICES=1` параметрімен subprocess ретінде іске қосады.

**Нақты уақыттағы мониторинг:**

- **Прогресс-жолақ** — ағымдағы қадам / барлық қадамдар, пайыз
- **Метрикалар** — epoch, loss, learning rate, ETA (аяқталуға дейінгі есептік уақыт)
- **Логтар** — айналдырылатын терезедегі соңғы 100 жол (10K жолға дейін сақталады)
- **SSE-стрим** — real-time логтар үшін `GET /admin/finetune/train/log`

**Тоқтату:** **«Stop»** батырмасы процесті аяқтайды. Чекпоинттер әр 200 қадам сайын сақталады.

> Бір мезгілде тек бір оқыту жұмыс істей алады (process-level lock).

### 4. Адаптерлерді басқару

Оқыту аяқталғаннан кейін адаптер тізімде пайда болады. Сақтау орны: `finetune/adapters/{name}/final/` (`adapter_config.json` + `adapter_model.safetensors` файлдары).

| Әрекет | Сипаттама |
|----------|----------|
| **Activate** | Адаптерді белсенді деп белгілеу (`finetune/adapters/.active` ішіне жазылады) |
| **Жою** | Адаптер директориясын жою |

**Деплой:** vLLM `.active` файлын оқымайды — `start_gpu.sh` адаптерді `LORA_PATH` жолы бойынша қосады (әдепкі `finetune/adapters/qwen2.5-7b-lydia-lora/final`). Басқа адаптерді қолдану үшін оның жолын `LORA_PATH` ішінде көрсетіп, **vLLM-ді қайта іске қосыңыз**. vLLM API арқылы ыстық ауыстыру әзірге жоспарда.

**Балама — салмақтарды біріктіру:** `finetune/merge_lora.py` скрипті LoRA-салмақтарын базалық модельмен бір модельге біріктіреді. ~30GB RAM қажет (CPU-ға жүктеу). Біріктіргеннен кейін инференс кезінде адаптер қажет емес.

### Датасет статистикасы

Қойындыда ағымдағы датасеттің статистикасы көрсетіледі:
- Сессиялар/диалогтар саны
- Хабарламалардың жалпы саны
- Токендердің шамамен саны
- Файл өлшемі
- Көздер бойынша бөліну (жобалық датасет үшін)

---

## TTS Fine-tuning (Qwen3-TTS)

Пайдаланушы дауысын жасау үшін дауыстық модельді қосымша оқыту.

Базалық модель: `Qwen/Qwen3-TTS-12Hz-1.7B-Base`. Базалық директория: `~/qwen3-tts/`.

### Процесс реті

```
1. Дауыс сэмплдерін жүктеу    →  WAV/MP3/OGG файлдары
2. Транскрипциялау            →  Whisper (авто) немесе мәтінді қолмен енгізу
3. Датасетті дайындау          →  Токенизатор арқылы audio codes шығару
4. Оқыту                      →  sft_12hz.py, эпохалар бойынша чекпоинттер
```

### 1. Дауыс сэмплдерін жүктеу

Аудиофайлдарды (WAV, MP3, OGG) жүктеңіз: **«Select Files»**, содан кейін **«Upload All»**. Жүйе ұзақтықты `soundfile` арқылы автоматты түрде шығарады. Метадеректер `~/qwen3-tts/samples_metadata.json` ішінде сақталады.

Әр сэмпл үшін мыналар көрсетіледі: файл аты, ұзақтығы, өлшемі, транскрипті.

### 2. Транскрипциялау

**«Transcribe with Whisper»** батырмасы барлық сэмплдерде сөйлеуді тануды іске қосады.

| Параметр | Сипаттама | Нұсқалар |
|----------|----------|----------|
| **whisper_model** | Whisper моделінің өлшемі | tiny, base, small, medium, large |
| **language** | Тіл | ru, en және т.б. |
| **min_duration_sec** | Сэмплдің ең аз ұзақтығы | 1.0 |
| **max_duration_sec** | Сэмплдің ең үлкен ұзақтығы | 30.0 |

Транскриптті әр сэмплдің жанындағы өңдеу батырмасы арқылы қолмен түзетуге болады.

### 3. Датасетті дайындау

**«Prepare Dataset»** батырмасы `prepare_data.py`-ды шақырады, ол:
1. Аудио жолдары мен транскрипттері бар raw JSONL жасайды
2. Базалық модельдің токенизаторы арқылы audio codes шығарады
3. Оқытуға арналған соңғы JSONL құрастырады

### 4. Оқыту

| Параметр | Әдепкі | Сипаттама |
|----------|--------------|----------|
| **batch_size** | 2 | Батч өлшемі |
| **gradient_accumulation_steps** | 4 | Аккумуляция қадамдары |
| **learning_rate** | 2e-5 | Оқыту жылдамдығы |
| **num_epochs** | 3 | Эпохалар саны |

Чекпоинттер эпохалар бойынша сақталады: `checkpoint-epoch-1/`, `checkpoint-epoch-2/` және т.б.

Мониторинг LLM-дегідей: прогресс, loss, логтар.

### Оқытылған модельдер

Оқытылған модельдер тізімі эпохалар саны мен өзгертілген күні көрсетіліп шығарылады.

---

## Талаптар

| Ресурс | LLM Fine-tuning | TTS Fine-tuning |
|--------|-----------------|-----------------|
| **GPU** | RTX 3060+ (12GB VRAM) | RTX 3060+ (12GB VRAM) |
| **RAM** | 16GB+ (merge_lora үшін 30GB) | 16GB+ |
| **Диск** | бір адаптерге ~50MB | бір чекпоинтке ~500MB |
| **Virtualenv** | `~/qwen-finetune/train_venv` | `~/qwen3-tts/tts_venv` |

> Барлық оқыту жергілікті жүреді, деректер бұлтқа жіберілмейді.

---

## API-эндпоинттер

### LLM Fine-tuning

```
# Датасет
POST /admin/finetune/dataset/upload              # Telegram экспортын жүктеу
POST /admin/finetune/dataset/process             # JSONL-ге өңдеу
GET  /admin/finetune/dataset/config              # Өңдеу баптаулары
POST /admin/finetune/dataset/config              # Баптауларды жаңарту
GET  /admin/finetune/dataset/processing-status   # Өңдеу прогресі
GET  /admin/finetune/dataset/stats               # Датасет статистикасы
GET  /admin/finetune/dataset/list                # Датасеттер тізімі
POST /admin/finetune/dataset/augment             # Датасетті аугментациялау
POST /admin/finetune/dataset/generate-project    # Жобадан генерациялау

# Оқыту
GET  /admin/finetune/config                      # Оқыту параметрлері + пресеттер
POST /admin/finetune/config                      # Параметрлерді жаңарту
POST /admin/finetune/train/start                 # Оқытуды іске қосу
POST /admin/finetune/train/stop                  # Оқытуды тоқтату
GET  /admin/finetune/train/status                # Оқыту прогресі
GET  /admin/finetune/train/log                   # Логтардың SSE-стримі

# Адаптерлер
GET    /admin/finetune/adapters                  # Адаптерлер тізімі
POST   /admin/finetune/adapters/activate         # Адаптерді белсендіру
DELETE /admin/finetune/adapters/{name}            # Адаптерді жою
```

### TTS Fine-tuning

```
# Сэмплдер
GET    /admin/tts-finetune/samples                        # Сэмплдер тізімі
POST   /admin/tts-finetune/samples/upload                 # Аудио жүктеу
DELETE /admin/tts-finetune/samples/{filename}              # Сэмплді жою
PUT    /admin/tts-finetune/samples/{filename}/transcript   # Транскриптті орнату

# Өңдеу
POST /admin/tts-finetune/transcribe              # Сэмплдерді транскрипциялау
POST /admin/tts-finetune/prepare                 # Датасетті дайындау
GET  /admin/tts-finetune/processing-status       # Өңдеу прогресі

# Оқыту
GET  /admin/tts-finetune/config                  # Конфигурация
POST /admin/tts-finetune/config                  # Конфигурацияны жаңарту
POST /admin/tts-finetune/train/start             # Оқытуды іске қосу
POST /admin/tts-finetune/train/stop              # Оқытуды тоқтату
GET  /admin/tts-finetune/train/status            # Оқыту прогресі
GET  /admin/tts-finetune/train/log               # Оқыту логтары
GET  /admin/tts-finetune/models                  # Оқытылған модельдер тізімі
```

---

## Файлдар құрылымы

```
finetune/                              # LLM fine-tuning скрипттері мен деректері
├── train.py                           # SFT-тренер (HuggingFace TRL)
├── prepare_dataset.py                 # Telegram JSON → JSONL парсері
├── merge_lora.py                      # LoRA-салмақтарын базалық модельмен біріктіру
├── quantize_awq.py                    # AWQ-квантизация
├── training_config.json               # Сақталған оқыту параметрлері
├── datasets/
│   ├── result.json                    # Raw Telegram экспорты
│   └── *_dataset.jsonl                # Өңделген датасеттер
└── adapters/
    ├── .active                        # Белсенді адаптердің аты
    └── {adapter_name}/final/
        ├── adapter_config.json        # LoRA конфигурациясы
        └── adapter_model.safetensors  # Адаптер салмақтары

finetune_manager.py                    # LLM fine-tuning менеджері (singleton)
tts_finetune_manager.py                # TTS fine-tuning менеджері (singleton)

~/qwen3-tts/                           # TTS fine-tuning (сыртқы директория)
├── voice_samples/                     # Жүктелген аудиофайлдар
├── samples_metadata.json              # Сэмплдер метадеректері
├── tts_config.json                    # TTS оқыту конфигурациясы
├── finetuning/                        # Оқытуға арналған деректер
└── tts_venv/                          # Python virtualenv
```

---

← [[FAQ]] | [[Monitoring]] →
