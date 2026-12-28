# Конкуренты: проверенные факты (2026-12-28)

Только то, что подтверждено первоисточником или крупным изданием; ссылка — у каждого факта.
Частоты — [wordstat-2026-12-competitors.tsv](wordstat-2026-12-competitors.tsv). Перед публикацией
перепроверять: продукты меняются быстро.

| | OpenClaw | Dots (OpenAI) | Muse (Meta*) | LiberClaw | Instinct | Open WebUI / AnythingLLM / LibreChat |
|---|---|---|---|---|---|---|
| Где модель | облачные API или локальная (Ollama, режим «только локальные») | облако OpenAI | облако Meta | облако LibertAI (Qwen, Gemma) | облако | локальная (Ollama) или API |
| Где данные | на машине пользователя / его VPS | облако OpenAI | VM в облаке Meta | VM в сети Aleph Cloud (EU) | облако | у пользователя |
| Код | открыт, MIT | закрыт | закрыт | агент открыт, AGPL-3.0 | не подтверждено | открыт (Open WebUI License / MIT / MIT) |
| Для кого | личный агент, «shared multiplayer claw»; роли для компании не найдены | личный; командные — пилот | только личный | по числу агентов, тариф Team | личный | веб-чат с пользователями и ролями |
| Каналы | WhatsApp, Telegram, Discord, Slack, Teams, Signal и 20+; почты нет | ChatGPT, Slack, Teams | приложение, веб, WhatsApp | веб, API | SMS, звонок, WhatsApp | только веб-чат |
| Цена | бесплатно | от $100/мес на старте, с 14.12.2026 и Plus | бесплатно + $20/$100 (по словам Meta в Axios) | €0–49/мес | пока бесплатно | бесплатно |
| РФ / КЗ | ставится сам; зависит от провайдера модели | РФ нет в списке стран, КЗ есть | только США | не подтверждено | не подтверждено | ставится сам |

\* Meta Platforms Inc. признана экстремистской организацией, её деятельность в РФ запрещена — на сайте упоминать только с этой оговоркой, а лучше не упоминать.

## OpenClaw — подробно (14 372 запроса в месяц, главный конкурент по спросу)

- Открытая платформа-агент «runs on your own computer and meets you in the channels you already use»; автор Peter Steinberger — https://github.com/openclaw/openclaw
- Названия: WhatsApp Relay → Clawd (ноябрь 2025, сменили по просьбе юристов Anthropic) → Moltbot → OpenClaw (29.01.2026) — https://openclaw.ai/blog/introducing-openclaw ; «Clawdbot» — в СМИ: https://techcrunch.com/2026/01/30/openclaws-ai-assistants-are-now-building-their-own-social-network
- Февраль 2026: автор ушёл в OpenAI, проект передан в фонд и остаётся открытым — https://www.helpnetsecurity.com/2026/02/16/openclaw-creator-peter-steinberger-joins-openai/
- Модели: «Claude, Codex, local models»; Ollama, режим «local models only» — https://docs.openclaw.ai/providers/ollama
- «State, memory, and credentials live on your hardware»; ноутбук, домашний сервер или VPS
- Безопасность:
  - CVE-2026-25253 (удалённое выполнение кода в один клик), исправлено в 2026.2.26; открытых в интернет инсталляций, по разным оценкам, от ~30 до 135 тыс. — https://adversa.ai/blog/openclaw-security-101-vulnerabilities-hardening-2026/
  - вредоносные навыки в ClawHub — https://www.darkreading.com/cyber-risk/malicious-openclaw-skills-clawhub-threaten-ai-supply-chain , https://www.theregister.com/2026/02/05/openclaw_skills_marketplace_leaky_security/
  - сам проект: «prompt injection is still an industry-wide unsolved problem» (у нас тоже — не выдавать это за преимущество)

## Остальные — ключевые ссылки

- Dots: https://openai.com/index/introducing-dots/ (29.09.2026, «its own cloud computer»); цена — https://techcrunch.com/2026/10/26/how-openai-turned-its-coding-tools-into-dots-an-always-on-personal-assistant/ ; страны — https://help.openai.com/en/articles/7947663-chatgpt-supported-countries
- Muse: https://about.fb.com/news/2026/09/introducing-muse-personal-ai-agent/ (Secure VM; Confidential VM — позже); в Secure VM доступ к данным закрыт политикой, а не технически — https://forkast.news/when-the-building-owner-doesnt-have-the-key-metas-muse-confidential-vm-and-the-third-trust-architecture/ ; «Hatch» и роль Marlinspike — только вторичные источники
- LiberClaw: https://liberclaw.ai , https://liberclaw.ai/pricing , https://github.com/Libertai/liberclaw-agent
- Instinct: https://builtin.com/articles/instinct-ai
- Open WebUI RBAC: https://docs.openwebui.com/features/authentication-access/rbac/ ; AnythingLLM: https://github.com/Mintplex-Labs/anything-llm ; LibreChat: https://github.com/danny-avila/LibreChat

## Не подтверждено

Роли и права для компании у OpenClaw; хранение памяти Dots; доступность Muse в КЗ; юрлицо LiberClaw; открытость кода Instinct; анализ mouse.dev о Muse (root, SSH-ключи, 113 субагентов) — сторонний, Meta не подтверждала. Hermes Agent («openclaw vs hermes» ≈280 запросов) — ещё не проверяли.

## Hermes Agent (Nous Research) — 27 395 запросов в месяц

- «The self-improving AI agent from Nous Research»: помнит предпочтения, ищет по прошлым сессиям, сам пишет себе навыки — https://github.com/NousResearch/hermes-agent (MIT, ~277 тыс. ★; первый релиз на GitHub v2026.3.12; v1.1.0 — 23.12.2026, https://nousresearch.com/)
- Модели: Nous Portal, OpenRouter, OpenAI, любой OpenAI-совместимый; локально Ollama / vLLM / llama.cpp / LM Studio, контекст ≥ 64K для инструментов — https://hermesagent.com/docs/integrations/providers
- Ставится в `~/.hermes`; есть облачный Hermes Cloud
- «single-tenant personal agent» — https://github.com/NousResearch/hermes-agent/security
- Каналы: CLI, Telegram, Discord, Slack, WhatsApp, Signal, Email; десктоп и мобильные приложения
- Безопасность: CSA «9 CVE за 4 дня», аудит 11.04.2026 — 4 критические и 9 высоких (CVE-2026-7396/7397, исправлены в v0.9.0) — https://labs.cloudsecurityalliance.org/research/csa-research-note-hermes-agent-cves-20260504-csa-styled/

## Консольные агенты (для разработчиков)

| | Claude Code | Antigravity | Codex CLI | Gemini CLI | opencode |
|---|---|---|---|---|---|
| Кто | Anthropic, 24.02.2025 | Google, 18.11.2025 (CLI `agy` — 19.05.2026) | OpenAI, 16.04.2025 | Google, 25.06.2025 | anomalyco, MIT |
| Модели | только Claude | Gemini, Claude; свой ключ Gemini; локальных нет | ChatGPT / API; `--oss` — Ollama, LM Studio | Google OAuth / API / Vertex | любые, Ollama и LM Studio автоматически |
| Код | закрыт | закрыт (по обзорам) | Apache-2.0 | Apache-2.0 | MIT |
| Цена | Pro $20, Max $100, Team/Enterprise | бесплатно с квотой, $19.99 / $99.99 | Free…Pro $100 | с 18.06.2026 без бесплатного тарифа, пользователи переведены на Antigravity CLI | бесплатно |
| РФ / КЗ | нет / да | нет / да (по регионам Gemini API) | нет / да | нет / да | ставится сам |
| Инциденты | утечка исходников через source map в npm 2.1.88 (31.03.2026) | промпт-инъекция → чтение `.env` и отправка наружу (PromptArmor) | — | промпт-инъекция со скрытым выполнением команд, исправлено в v0.1.14 (Tracebit) | — |

Источники: https://www.anthropic.com/news/claude-3-7-sonnet , https://code.claude.com/docs/en/data-usage , https://code.claude.com/docs/en/llm-gateway , https://www.anthropic.com/supported-countries , https://thehackernews.com/2026/04/claude-code-tleaked-via-npm-packaging.html ; https://developers.googleblog.com/en/build-with-google-antigravity-our-new-agentic-development-platform/ , https://antigravity.google/pricing , https://aistudio.google.com/docs/available-regions , https://www.promptarmor.com/resources/google-antigravity-exfiltrates-data ; https://github.com/openai/codex , https://learn.chatgpt.com/docs/config-file/config-advanced , https://help.openai.com/en/articles/5347006-openai-api-supported-countries-and-territories ; https://github.com/google-gemini/gemini-cli , https://developers.googleblog.com/en/an-important-update-transitioning-gemini-cli-to-antigravity-cli/ , https://tracebit.com/blog/code-exec-deception-gemini-ai-cli-hijack ; https://github.com/anomalyco/opencode , https://opencode.ai/docs/providers/

## Харнес (agent harness)

«An agent harness is the software scaffolding around a model: the loop, tools, context management, and guardrails» — https://claude.com/resources/articles/harnessing-claudes-intelligence ; «the loop that calls Claude and routes Claude's tool calls to the relevant infrastructure» — https://anthropic.com/engineering/managed-agents

## Секретарь24 — что подтверждено кодом (для сравнений)

- Входящие: WhatsApp, Telegram, почта (с вложениями), виджет, SMS (ответ модели, сессия на номер — `app/services/gsm_voice_call.py`), звонки (запись → расшифровка → сводка → КП, `docs/arch/telephony-calls.md`; нужен GSM-модем на своём железе)
- Мониторинг неотвеченных и очередь подтверждения — `modules/outbound/`
- Канбан: личные и общие задачи, исполнитель, сроки, теги, синхронизация с GitHub, привязка к сессиям Claude Code — `modules/kanban/`, `modules/claude_code/`
- Рабочая комната — проекты и чаты команды в Telegram (`docs/arch/workroom.md`)
- Мост cli-openai-bridge: Claude Code, Gemini CLI, Shell-GPT как OpenAI-совместимая модель (`services/bridge`)
- **Нет** (под заказ / в планах): задачи в канбан из переписки — #972; напоминания и планировщик — #973
