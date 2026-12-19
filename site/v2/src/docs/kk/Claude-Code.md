<!--
source: 81f1b1c1748c
name: Әкімші панеліндегі Claude Code
description: Әкімші панеліне кіріктірілген Claude Code CLI үшін WebSocket терминалы: сұраулар, ағынды мәтін, модельдің ойлауы және құралдар шақырулары тікелей браузерде.
-->
# Claude Code (веб-интерфейс)

Әкімші панеліне кіріктірілген Claude Code CLI үшін WebSocket терминалы. Әкімшілерге Claude Code-пен тікелей браузерден жұмыс істеуге мүмкіндік береді: сұраулар жіберу, ағынды мәтін шығысын, модельдің ойлауын, құралдар шақыруларын және олардың орындалу нәтижелерін көру.

**Қолжетімділік:** тек admin | **Жолы:** Chat View ішіне кіріктірілген

## Тұжырымдама

Claude Code Web UI — Claude Code CLI-ге арналған браузерлік интерфейс. Терминалда жұмыс істеудің орнына әкімші Claude-пен әкімші панеліндегі WebSocket байланысы арқылы әрекеттеседі.

Архитектура:

```
Браузер (Vue 3)  ←→  WebSocket  ←→  Orchestrator  ←→  Claude CLI (subprocess)
                     /admin/claude-code/ws              claude -p --output-format stream-json
```

Үдеріс:
1. Пайдаланушы интерфейсте промпт енгізеді
2. Orchestrator Claude CLI-ді `--output-format stream-json --verbose --permission-mode acceptEdits` жалаушаларымен subprocess ретінде іске қосады
3. CLI stdout-қа оқиғалардың NDJSON ағынын шығарады
4. Orchestrator әр жолды талдап, оқиғаларды WebSocket арқылы әрі қарай жібереді
5. Frontend мәтінді, ойлауды және құралдарды нақты уақытта көрсетеді

CLI жұмыс директориясы рұқсат етілген жолдар тізімімен (`_ALLOWED_CWDS`) шектелген. Әдепкі — жоба каталогы: `/opt/ai-secretary` (Docker-де — `/app`).

**Жобалар.** Кірістірілген директориялардан бөлек өз жобаларыңызды сақтауға болады: жергілікті (осы сервердегі жол) немесе SSH (хост, пайдаланушы, порт, кілт) — бұл жағдайда `claude` командасы қашықтағы машинада SSH арқылы орындалады. Жоба сессияны бастау кезінде таңдалады (`project_id`).

## Қосылу

### WebSocket

**URL:** `ws://{host}/admin/claude-code/ws?token=<jwt>`

Аутентификация `token` query-параметріндегі JWT-токен арқылы жүзеге асады. Токенді `_ws_auth()` функциясы тексереді:
- JWT-ті `decode_token()` арқылы декодтайды
- Пайдаланушы атының `_ALLOWED_USERS` тізімінде бар-жоғын тексереді
- Қате болса — байланыс `4003` кодымен жабылады

Сол пайдаланушы қайта қосылғанда алдыңғы байланыс `4001` кодымен жабылады (жаңасымен ауыстырылды).

### Алмасу хаттамасы

**Клиент → Сервер** (JSON):

| Әрекет | Өрістер | Сипаттамасы |
|----------|------|----------|
| `start` | `prompt`, `cwd?`, `context_files?`, `project_id?`, `chat_session_id?`, `kanban_task_id?` | Жаңа сессия. ДҚ-да жазба жасап, CLI-ді іске қосады; чатқа және канбан тапсырмасына байланыстырылуы мүмкін |
| `message` | `prompt`, `session_id?`, `cli_session_id?` | Сессияны жалғастыру (resume). `session_id` немесе `cli_session_id` қажет |
| `abort` | — | Процесті мәжбүрлі аяқтау (`kill`) |
| `save_transcript` | `session_id`, `transcript` | Сессия транскриптін ДҚ-ға сақтау |

**Контекстік файлдар** (`context_files`) — `{name, content}` объектілерінің массиві. Уақытша директорияға жазылады, жолы CLI-ге `--add-dir` арқылы беріледі. Файлдардың мазмұны промпттың басына қосылады.

## Оқиға түрлері

**Сервер → Клиент** (WebSocket арқылы JSON):

### Инициализация

| Түрі | Өрістер | Сипаттамасы |
|-----|------|----------|
| `session_created` | `session` | ДҚ сессиясы жасалды (`id` қамтиды) |
| `session_init` | `session_id`, `model`, `tools`, `mcp_servers` | CLI инициализацияланды, метадеректер алынды |

### Ағынды шығыс

| Түрі | Өрістер | Сипаттамасы |
|-----|------|----------|
| `text_delta` | `text` | Мәтіндік жауаптың фрагменті (инкременттік) |
| `thinking_delta` | `text` | Модель ойлауының фрагменті (extended thinking) |

### Құралдар

| Түрі | Өрістер | Сипаттамасы |
|-----|------|----------|
| `tool_use_start` | `tool_use_id`, `name` | Құрал шақыруының басталуы (Read, Write, Bash және т.б.) |
| `tool_use_input` | `tool_use_id`, `name`, `input` | Шақырудың толық параметрлері |
| `tool_use_input_delta` | `partial_json` | Параметрлерді инкременттік енгізу (JSON стримингі) |
| `tool_result` | `tool_use_id`, `content`, `is_error` | Құралдың орындалу нәтижесі |

### Аяқталу

| Түрі | Өрістер | Сипаттамасы |
|-----|------|----------|
| `done` | `session_id`, `cost_usd`, `duration_ms`, `result` | Сәтті аяқталу |
| `error` | `error` | Қате (таймаут, жарамсыз сұрау және т.б.) |
| `aborted` | — | Процесті пайдаланушы үзді |

### CLI оқиғаларын сәйкестендіру

Orchestrator CLI-дің NDJSON оқиғаларын WebSocket оқиғаларына аударады:

| CLI event (`type`) | WebSocket event | Ескертпе |
|---------------------|-----------------|------------|
| `system` | `session_init` | `session_id`, `model`, `tools` алады |
| `assistant` (text) | `text_delta` | Non-streaming fallback |
| `assistant` (thinking) | `thinking_delta` | Non-streaming fallback |
| `assistant` (tool_use) | `tool_use_input` | Толық tool_use блогы |
| `content_block_start` (tool_use) | `tool_use_start` | Стримингтік шақырудың басталуы |
| `content_block_delta` (text) | `text_delta` | Стримингтік мәтін |
| `content_block_delta` (thinking) | `thinking_delta` | Стримингтік ойлау |
| `content_block_delta` (input_json) | `tool_use_input_delta` | Параметрлер стримингі |
| `user` (tool_result) | `tool_result` | Нәтиже + turn санауышы |
| `result` | `done` | Қорытынды нәтиже + құны |

## Сессияларды басқару

Claude CLI-дің әр іске қосылуы `claude_code_sessions` кестесінде (`ClaudeCodeSession` моделі) жазба жасайды.

### Сессияның өмірлік циклі

1. **Жасау** — `action: "start"` кезінде әдепкі мәртебесі бар ДҚ жазбасы жасалады
2. **Белсенділік** — `action: "message"` кезінде мәртебе `active` болып жаңартылады
3. **Аяқталу** — `completed` (exit code 0), `error` (exit code != 0), `aborted` (kill)

Метадеректер жұмыс барысында жаңартылады: `cli_session_id` (resume үшін), `model`, `total_turns`.

### Жалғастыру (Resume)

`cli_session_id` бар `message` әрекеті CLI-ді `--resume {session_id}` жалаушасымен іске қосып, диалогты сол жерден жалғастырады.

## Frontend

### `useClaudeCode` composable

Жаһандық синглтон (күйі роуттар ауысқанда сақталады). Реактивті айнымалылар мен функцияларды экспорттайды:

**Күйі:**

| Айнымалы | Түрі | Сипаттамасы |
|------------|-----|----------|
| `isActive` | `boolean` | Claude Code режимі қосылған |
| `isConnected` | `boolean` | WebSocket байланысы орнатылған |
| `isProcessing` | `boolean` | CLI сұрауды орындап жатыр |
| `cliSessionId` | `string?` | CLI сессиясының ID (resume үшін) |
| `dbSessionId` | `string?` | ДҚ-дағы жазба ID |
| `streamingText` | `string` | Жауаптың ағымдағы мәтіні (жинақталатын) |
| `thinkingText` | `string` | Ағымдағы ойлау (жинақталатын) |
| `currentToolBlocks` | `CcToolBlock[]` | Құралдардың ағымдағы блоктары |
| `messages` | `CcMessage[]` | Хабарлар тарихы |
| `currentModel` | `string?` | Claude моделі (мысалы, `claude-opus-4-6`) |
| `error` | `string?` | Қате мәтіні |
| `workingDir` | `string` | CLI жұмыс директориясы |
| `projectId` | `number?` | Таңдалған жоба |
| `chatSessionId` | `string?` | Байланыстырылған чат |
| `kanbanTaskId` | `number?` | Байланыстырылған канбан тапсырмасы |
| `pendingContextFiles` | `CcContextFile[]` | Бірінші сұрауға арналған файлдар |

**Функциялар:**

| Функция | Сипаттамасы |
|---------|----------|
| `toggle()` | Claude Code режимін қосу/өшіру (connect/disconnect + reset) |
| `newSession()` | Жаңа сессия бастау (ағымдағы процесті abort ету, күйді тазалау) |
| `connect()` | WebSocket байланысын ашу |
| `disconnect()` | WebSocket байланысын жабу |
| `sendMessage(prompt)` | Промпт жіберу. Бірінші шақыру — `start` (cwd және файлдармен), келесілері — `message` (resume) |
| `abort()` | Ағымдағы процесті үзу |

### Демо режимі

Демо режимінде (`VITE_DEMO_MODE=true`) WebSocket қолданылмайды. Оның орнына `_demoSimulate()` оқиғалар ағынын кідірістермен (200–2600 мс) эмуляциялайды: ойлау, мәтін, Read құралын шақыру, нәтиже, аяқталу.

## Шектеулер

| Шектеу | Сипаттамасы |
|-------------|----------|
| **Бір пайдаланушыға бір WebSocket** | Қайта қосылғанда ескі WebSocket жабылады (`4001` коды) |
| **Тек admin** | REST эндпоинттері `claude_code:manage` құқығын талап етеді. WebSocket `_ALLOWED_USERS` тексереді |
| **Пайдаланушылардың ақ тізімі** | `_ALLOWED_USERS` — WebSocket қолжетімділігіне арналған қатаң белгіленген атаулар жиыны |
| **Шектелген директориялар** | CLI тек `_ALLOWED_CWDS` ішінде жұмыс істейді: `/opt/ai-secretary`, `/app`, `/root`, `/tmp` (және сақталған жобалардың жолдарында) |
| **Үнсіздік таймауты** | CLI-ден 5 минут бойы шығыс болмаса → таймаут қатесі |
| **Turn-дардың ең көп саны** | `--max-turns 50` — CLI итерацияларының санына лимит |
| **Бір пайдаланушыға бір процесс** | Белсенді процесс кезінде қайталанған `start`/`message` қате қайтарады |

## API эндпоинттері

### WebSocket

| Endpoint | Сипаттамасы |
|----------|----------|
| `WS /admin/claude-code/ws?token=<jwt>` | Claude CLI-мен әрекеттесуге арналған негізгі WebSocket |

### REST (тек admin)

| Endpoint | Әдіс | Сипаттамасы |
|----------|-------|----------|
| `/admin/claude-code/sessions` | `GET` | Ағымдағы пайдаланушының сессиялар тізімі |
| `/admin/claude-code/sessions/by-chat/{chat_session_id}` | `GET` | Чатқа байланыстырылған сессиялар |
| `/admin/claude-code/sessions/{id}` | `GET` | Нақты сессияның мәліметтері |
| `/admin/claude-code/sessions/{id}/transcript` | `GET` | Толық транскрипті бар сессия |
| `/admin/claude-code/sessions/{id}` | `PATCH` | `title`, `kanban_task_id`, `chat_session_id` өзгерту |
| `/admin/claude-code/sessions/{id}` | `DELETE` | Сессияны жою |
| `/admin/claude-code/directories` | `GET` | Рұқсат етілген жұмыс директорияларының тізімі және әдепкі директория |
| `/admin/claude-code/projects` | `GET` | Жобалар: кірістірілген директориялар + сақталғандар |
| `/admin/claude-code/projects` | `POST` | Жоба құру (`name`, `path`, `type`: `local` немесе `ssh`; SSH үшін — `ssh_host`, `ssh_user`, `ssh_port`, `ssh_key_path`) |
| `/admin/claude-code/projects/{id}` | `DELETE` | Жобаны жою |

### Жауаптар пішімі

**GET /sessions:**
```json
{
  "sessions": [
    {"id": "...", "title": "...", "cli_session_id": "...", "model": "...", "status": "completed", "total_turns": 5}
  ]
}
```

**GET /directories:**
```json
{
  "directories": ["/opt/ai-secretary", "/app", "/root", "/tmp"],
  "default": "/opt/ai-secretary"
}
```

## RBAC

| Операция | Қажетті рөл |
|----------|----------------|
| WebSocket қосылымы | admin + `_ALLOWED_USERS` whitelist |
| Сессиялар тізімі | admin |
| Сессия мәліметтері | admin |
| Сессияны жою | admin |
| Директориялар тізімі | admin |
| Жобалар (тізім, құру, жою) | admin |

Қонақтар, `user`, `web`, `guest` рөлдері бар пайдаланушылардың Claude Code-қа қолжетімділігі жоқ.

---

← [[Settings]] | [[Home]] →
