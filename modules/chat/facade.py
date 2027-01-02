"""ChatService facade — unified entry point for chat CRUD + LLM generation.

Implements the ``ChatService`` Protocol from ``modules.chat.protocols``.
Delegates to existing services (Strangler Fig pattern):
- Session/message CRUD  -> ``ChatService`` (modules/chat/service.py)
- Sharing               -> ``ChatShareService`` (modules/chat/service.py)
- LLM generation        -> underlying LLM service via ``ServiceContainer``
- RAG / tool execution  -> ``wiki_rag_service``, ``web_search_service``

The router stays responsible for HTTP concerns (auth, rate limiting,
request parsing, LLM backend resolution, image uploads). The facade
owns the core flow: prompt assembly -> RAG -> LLM call -> save response.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
from typing import TYPE_CHECKING, Optional

from modules.chat.schemas import ShareInfo, StreamChunk


if TYPE_CHECKING:
    from collections.abc import AsyncIterator

    from app.dependencies import ServiceContainer

logger = logging.getLogger(__name__)

# Max agentic tool-call iterations (matches router constant)
MAX_TOOL_ITERATIONS = 10

# Sessions attached to one of these knowledge collections get unified product
# offer injection (procurement code-pipeline). Opt-in so other tenants are
# unaffected. Default: the WooCommerce catalog collection (id 6).
_PROCUREMENT_CATALOG_COLLECTIONS = {
    int(x)
    for x in os.getenv("PROCUREMENT_CATALOG_COLLECTIONS", "6").split(",")
    if x.strip().isdigit()
}


def _is_procurement_session(collection_ids: list[int], rag_mode: str | None = None) -> bool:
    """True if the session is EXPLICITLY attached to a procurement catalog collection.

    ``rag_mode == "all"`` never counts: it expands to every enabled collection,
    the catalog included, so any assistant without its own collections (the
    prompt-only «Программист») was silently turned into the StalkerElectric
    sales desk — on «напиши бота для Binance» it answered «помогаю только по
    электротехнике, могу передать менеджеру». Procurement is opt-in by attaching
    the catalog, not by default.
    """
    if rag_mode == "all":
        return False
    return bool(collection_ids) and (
        bool(_PROCUREMENT_CATALOG_COLLECTIONS.intersection(collection_ids))
        or _has_uploaded_catalog(collection_ids, rag_mode)
    )


def _has_uploaded_catalog(collection_ids: list[int], rag_mode: str | None = None) -> bool:
    """A price list uploaded in the panel is attached to this session.

    Its collection holds no documents, so a model with tools would search it and
    find nothing: positions are put into the prompt whatever the model can do.
    """
    from modules.procurement.catalogs import uploaded_sources

    return rag_mode != "all" and bool(uploaded_sources(collection_ids))


_NO_TOOLS_SUFFIX = (
    "\n\nВАЖНО: Ты — чат-бот без доступа к инструментам, файлам и командам. "
    "НИКОГДА не генерируй вызовы функций, tool_use, function_calls, "
    "filesystem, code execution или любые блоки вида `command { ... }`. "
    "Отвечай только обычным текстом. Используй markdown для форматирования."
)

_AGENTIC_RAG_SUFFIX = (
    "\n\nУ тебя есть инструмент knowledge_search для поиска по базе знаний. "
    "Используй его когда вопрос связан с документацией или требует фактических данных. "
    "Можешь вызвать несколько раз с разными запросами. "
    "Поиск возвращает фрагменты; когда нужен документ целиком (например, все шаги "
    "алгоритма или все пункты списка), открой его инструментом knowledge_open_document "
    "по названию из результатов поиска или из каталога в инструкции. "
    "Имена файлов, функций, задач, адреса и расписания называй, только если они дословно "
    "есть в найденном. "
    "Не выдумывай — если не нашёл информацию, честно скажи."
)

_WEB_SEARCH_SUFFIX = (
    "\n\nУ тебя есть доступ в интернет через два инструмента:\n"
    "- web_search — поиск: возвращает список ссылок с короткими описаниями. "
    "Используй его, когда нужна актуальная информация (новости, цены, погода, события, "
    "факты, конкуренты, рынок). Можно вызывать несколько раз с разными запросами.\n"
    "- fetch_url — открывает страницу по адресу и возвращает её текст. Если пользователь "
    "дал ссылку — открой её. Если описаний из поиска мало — открой 1–3 самых подходящих "
    "результата.\n"
    "Не говори, что не можешь открывать ссылки или читать страницы — у тебя есть fetch_url. "
    "Если страница действительно не открылась, скажи, какая ошибка, и работай с тем, "
    "что удалось получить. Указывай источники (URL)."
)

# Pages the system opened for the links in the user's message (injected into
# the prompt before the LLM call, so it works even for models without tools).
_FETCHED_PAGES_HEADER = (
    "--- Содержимое страниц по ссылкам из сообщения пользователя ---\n"
    "Система уже открыла эти страницы за тебя. Опирайся на этот текст; не говори, "
    "что не можешь открыть ссылку."
)

# One-shot search results for models without tool calling.
_WEB_RESULTS_HEADER = (
    "--- Результаты поиска в интернете по запросу пользователя ---\n"
    "Система выполнила поиск за тебя. Используй эти результаты и указывай источники."
)

MAX_PREFETCH_URLS = 2
PREFETCH_MAX_CHARS = 10000


async def _resolve_session_persona(session: dict, persona_id: str | None):
    """Resolve the persona backing a session.

    An explicit ``persona_id`` (channel instance the message came through)
    wins over the one stored on the session itself. Returns None when nothing
    is attached — existing chats keep their current behaviour.
    """
    from modules.llm.persona import resolve_persona

    persona = await resolve_persona(persona_id)
    if persona:
        return persona
    return await resolve_persona(session.get("llm_persona"))


# Channels that belong to a client, not to our platform. An unconfigured widget
# or bot still answers with the LLM service's own prompt; our own web/mobile
# chats get no built-in prompt at all — the model "out of the box".
_CLIENT_CHANNELS = {"widget", "telegram", "whatsapp", "email"}


def _build_prompt(
    explicit: str | None,
    session: dict,
    persona,
    llm,
) -> str | None:
    """System prompt precedence: explicit → session → persona → (client channels) service.

    The persona sits below the session's own prompt so a per-chat override
    always wins. A chat of our own (web, mobile, the user's assistants) with
    nothing set goes to the model with no system prompt: the person adds one
    themselves if they want. ``prompts/platform-agent.md`` is no longer a
    silent fallback — it is an ordinary preset now (``modules/chat/presets.py``).
    """
    prompt = explicit or session.get("system_prompt")
    if not prompt and persona:
        prompt = persona.system_prompt
    if (
        not prompt
        and session.get("source") in _CLIENT_CHANNELS
        and hasattr(llm, "get_system_prompt")
    ):
        prompt = llm.get_system_prompt()
    return prompt or None


def _llm_accepts_params(llm) -> bool:
    """True if the LLM service takes per-call generation params.

    Guards against provider classes that predate the persona feature.
    """
    import inspect

    try:
        sig = inspect.signature(llm.generate_response_from_messages)
    except (TypeError, ValueError):
        return False
    return "params" in sig.parameters


def _generate(llm, messages, *, stream: bool, tools=None, params=None):
    """Call the LLM, passing per-call params only when supported."""
    kwargs: dict = {"stream": stream}
    if tools:
        kwargs["tools"] = tools
    if params and _llm_accepts_params(llm):
        kwargs["params"] = params
    return llm.generate_response_from_messages(messages, **kwargs)


_STREAM_END = object()


async def _iterate_in_thread(iterable):
    """Drive a blocking iterator (sync httpx stream) from worker threads.

    LLM providers stream through a sync httpx client; iterating it directly in
    an async handler parks the event loop on every socket read, so one slow
    bridge answer froze the whole orchestrator (health, login, widgets).
    """
    iterator = iter(iterable)
    while True:
        item = await asyncio.to_thread(next, iterator, _STREAM_END)
        if item is _STREAM_END:
            return
        yield item


# An answer cut off by max_tokens (finish_reason=length) is continued in the same
# message, up to this many extra calls. A request like «a detailed summary by month»
# of a long transcript needs more than one call's budget, and the user wants the
# whole result in one message, not a «continue» ping-pong.
MAX_CONTINUATIONS = 3
CONTINUE_PROMPT = (
    "Продолжи ровно с того места, где оборвался твой предыдущий ответ. "
    "Не повторяй уже написанное, без вступлений и пояснений — только продолжение текста."
)


async def _stream_continuations(llm, base_messages, answer, params, state):
    """Continue a truncated answer, yielding the new text chunks.

    ``base_messages`` is what produced the answer, ``answer`` its chunks so far
    (extended in place). ``state["finish_reason"]`` is updated after every call,
    so the caller can tell whether the answer is still cut off. Stops early when
    the continuation would not fit ``state["max_input"]`` tokens or the model
    produced no visible text (a reasoning model that spent the budget thinking).
    """
    from app.utils.tokens import count_message_tokens

    for _ in range(MAX_CONTINUATIONS):
        messages = [
            *base_messages,
            {"role": "assistant", "content": "".join(answer)},
            {"role": "user", "content": CONTINUE_PROMPT},
        ]
        if count_message_tokens(messages) > state["max_input"]:
            return
        gen = await asyncio.to_thread(_generate, llm, messages, stream=True, params=params)
        produced = False
        async for chunk in _iterate_in_thread(gen):
            if isinstance(chunk, dict):
                chunk = chunk.get("content") or ""
            if chunk:
                produced = True
                answer.append(chunk)
                yield chunk
        state["finish_reason"] = getattr(gen, "finish_reason", None)
        if state["finish_reason"] != "length" or not produced:
            return


def _join_response(llm, messages, params=None) -> str:
    """Non-streaming call that always returns a string (some LLMs return a generator)."""
    response = _generate(llm, messages, stream=False, params=params)
    if hasattr(response, "__iter__") and not isinstance(response, str):
        response = "".join(response)
    return response


KNOWLEDGE_SEARCH_TOOL = {
    "type": "function",
    "function": {
        "name": "knowledge_search",
        "description": (
            "Search the knowledge base for relevant information. "
            "Use when the user asks something that might be answered by documentation."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Search query. Be specific."}
            },
            "required": ["query"],
        },
    },
}

KNOWLEDGE_OPEN_TOOL = {
    "type": "function",
    "function": {
        "name": "knowledge_open_document",
        "description": (
            "Open a whole document from the knowledge base by its title: a full "
            "algorithm with all steps, a complete summary or list. Use when search "
            "snippets are not enough. Take the title from search results or the catalog."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "Document title (exact or close)."}
            },
            "required": ["title"],
        },
    },
}

WEB_SEARCH_TOOL = {
    "type": "function",
    "function": {
        "name": "web_search",
        "description": (
            "Search the internet for current information. "
            "Use when the user asks about recent events, prices, weather, news, "
            "or anything that requires up-to-date data from the web."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Search query in the language of the user's question.",
                }
            },
            "required": ["query"],
        },
    },
}

FETCH_URL_TOOL = {
    "type": "function",
    "function": {
        "name": "fetch_url",
        "description": (
            "Open a web page by its URL and return the page text. Use it for links the "
            "user gives and to read search results in full."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "url": {"type": "string", "description": "Full http(s) URL of the page."}
            },
            "required": ["url"],
        },
    },
}


# ---------------------------------------------------------------------------
# Helper functions (extracted from router)
# ---------------------------------------------------------------------------


def _supports_tools(llm_service) -> bool:
    """Check if the LLM provider supports tool calling."""
    if getattr(llm_service, "supports_tools", False):
        return True
    return hasattr(llm_service, "provider") and getattr(
        llm_service.provider, "supports_tools", False
    )


def _supports_web_search(llm_service) -> bool:
    """Web search needs tool calling — native or emulated by the endpoint.

    The Claude bridge has no native function calling but emulates it in the
    prompt, so web search works there even though agentic RAG stays off.
    """
    if _supports_tools(llm_service):
        return True
    if getattr(llm_service, "supports_tools_emulated", False):
        return True
    return hasattr(llm_service, "provider") and getattr(
        llm_service.provider, "supports_tools_emulated", False
    )


def _should_use_agentic_rag(
    llm_service, rag_mode: str, collection_ids: list[int], wiki_rag
) -> bool:
    """Check if agentic RAG loop should be used instead of one-shot injection."""
    if rag_mode == "none" or not collection_ids or not wiki_rag:
        return False
    if _supports_tools(llm_service):
        return True
    # Emulated tools (Claude bridge) cost streaming, so other collections stay one-shot.
    # Source code is the exception: a question in Russian shares no words with English
    # code, the model has to search with its own terms and follow what it finds.
    if rag_mode == "all" or not _supports_web_search(llm_service):
        return False
    from modules.knowledge.access import PROJECT_KB_SLUG

    return any(wiki_rag.collection_slug(cid) == PROJECT_KB_SLUG for cid in collection_ids)


def _build_tools(use_agentic: bool, use_web_search: bool) -> list[dict]:
    """Build the tools list based on enabled features."""
    tools: list[dict] = []
    if use_agentic:
        tools.append(KNOWLEDGE_SEARCH_TOOL)
        tools.append(KNOWLEDGE_OPEN_TOOL)
    if use_web_search:
        tools.append(WEB_SEARCH_TOOL)
        tools.append(FETCH_URL_TOOL)
    return tools


def _finalize_prompt(
    prompt: str | None, agentic_rag: bool = False, web_search: bool = False
) -> str:
    """Add suffix to system prompt.

    No prompt and no tools → "" (no system message: the bare model). With tools
    on, only the tool instructions go in.
    """
    base = prompt or ""
    if not agentic_rag and not web_search:
        return base + _NO_TOOLS_SUFFIX if base else ""
    result = base
    if agentic_rag:
        result += _AGENTIC_RAG_SUFFIX
    if web_search:
        result += _WEB_SEARCH_SUFFIX
    return result.strip()


_LAST_ITERATION_NOTE = {
    "role": "user",
    "content": (
        "[Лимит вызовов инструментов исчерпан. Ответь на мой вопрос сейчас, без новых вызовов, "
        "по тому, что уже найдено. Если ответа там нет — так и скажи.]"
    ),
}
_NO_ANSWER = "Не нашёл ответа в подключённых источниках. Попробуйте уточнить вопрос."


def _tool_query(fn_name: str, args: dict) -> str:
    """What the UI shows while a tool runs."""
    if fn_name == "fetch_url":
        return args.get("url", "")
    if fn_name == "knowledge_open_document":
        return args.get("title", "")
    return args.get("query", "")


def _prefetch_web_context(content: str, use_tools: bool) -> tuple[str, list[str]]:
    """Open the links in the user's message; without tools, also search once.

    Runs in a thread. Returns (prompt block, list of opened URLs). Links are opened
    for every model: a model that has fetch_url still often refuses instead of
    calling it, so the page text is put in front of it up front.
    """
    from modules.search.fetch import extract_urls, fetch_url_safe

    urls = extract_urls(content, limit=MAX_PREFETCH_URLS)
    blocks: list[str] = []
    for url in urls:
        text, _ok = fetch_url_safe(url, max_chars=PREFETCH_MAX_CHARS)
        logger.info("prefetch %s: %s", url, "ok" if _ok else text)
        blocks.append(text if _ok else f"URL: {url}\nНе удалось открыть: {text}")
    if blocks:
        return _FETCHED_PAGES_HEADER + "\n\n" + "\n\n=====\n\n".join(blocks), urls

    if not use_tools and content.strip():
        from modules.search.service import web_search_service

        query = content.strip()[:200]
        result = web_search_service.search(query, max_results=5)
        logger.info("one-shot web_search (no tools): %r", query)
        return _WEB_RESULTS_HEADER + "\n\n" + result, []
    return "", []


def _append_block(prompt: str | None, block: str) -> str | None:
    """Add a context block; with no prompt the block stands alone (no stand-in persona)."""
    if not block:
        return prompt
    return f"{prompt}\n\n{block}" if prompt else block


def _inject_context_files(prompt: str | None, session: dict) -> str | None:
    """Inject context file contents into system prompt if session has any."""
    context_files = session.get("context_files")
    if not context_files:
        return prompt
    from app.utils.tokens import FILES_END, FILES_START

    files_text = "\n\n".join(f"# {f['name']}\n{f['content']}" for f in context_files)
    # The markers let trim_messages cut this block first when the context overflows.
    return _append_block(prompt, f"{FILES_START}\n{files_text}\n{FILES_END}")


async def _inject_client_card(prompt: str | None, session: dict) -> str | None:
    """Append what is known about this client from earlier dialogues.

    Only for channel instances with client memory switched on; a lookup failure
    never breaks the reply.
    """
    try:
        from modules.clients.service import client_memory_service

        block = await client_memory_service.prompt_block(session)
    except Exception:
        logger.exception("client card lookup failed for session %s", session.get("id"))
        return prompt
    return _append_block(prompt, block)


def _execute_knowledge_search(wiki_rag, query: str, collection_ids: list[int]) -> str:
    """Execute a knowledge base search (sync)."""
    if len(collection_ids) == 1:
        return wiki_rag.retrieve(query, top_k=5, max_chars=3000, collection_id=collection_ids[0])
    return wiki_rag.retrieve_multi(query, collection_ids, top_k=5, max_chars=3000)


async def _execute_knowledge_search_async(wiki_rag, query: str, collection_ids: list[int]) -> str:
    """Execute knowledge search with vector search support (async)."""
    if not wiki_rag.vector_search_available:
        return await asyncio.to_thread(_execute_knowledge_search, wiki_rag, query, collection_ids)

    if len(collection_ids) == 1:
        return await wiki_rag.retrieve_async(
            query, top_k=5, max_chars=3000, collection_id=collection_ids[0]
        )
    return await wiki_rag.retrieve_multi_async(query, collection_ids, top_k=5, max_chars=3000)


def _execute_tool_call(
    fn_name: str,
    args: dict,
    wiki_rag,
    collection_ids: list[int],
) -> tuple[str, bool]:
    """Execute a tool call and return (result_text, found)."""
    if fn_name == "knowledge_search":
        query = args.get("query", "")
        if not query:
            return "Пустой поисковый запрос.", False
        result = _execute_knowledge_search(wiki_rag, query, collection_ids)
        found = bool(result and result.strip())
        return result or "Ничего не найдено в базе знаний.", found
    elif fn_name == "knowledge_open_document":
        title = (args.get("title") or "").strip()
        if not title:
            return "Не указано название документа.", False
        logger.info("tool knowledge_open_document: %r", title)
        return wiki_rag.open_document(title, collection_ids)
    elif fn_name == "web_search":
        query = args.get("query", "")
        if not query:
            return "Пустой поисковый запрос.", False
        from modules.search.service import web_search_service

        logger.info("tool web_search: %r", query)
        result = web_search_service.search(query, max_results=5)
        found = bool(result and "No web results" not in result and "failed" not in result)
        return result, found
    elif fn_name == "fetch_url":
        url = (args.get("url") or "").strip()
        if not url:
            return "Не указан адрес страницы.", False
        from modules.search.fetch import fetch_url_safe

        logger.info("tool fetch_url: %s", url)
        return fetch_url_safe(url)
    else:
        return f"Неизвестный инструмент: {fn_name}", False


def _inject_rag_context(
    wiki_rag,
    user_content: str,
    base_prompt: str | None,
    rag_mode: str,
    collection_ids: list[int],
) -> str | None:
    """Inject RAG context into system prompt (sync, one-shot mode)."""
    if not wiki_rag or not user_content or rag_mode == "none" or not collection_ids:
        return base_prompt

    if len(collection_ids) == 1:
        wiki_context = wiki_rag.retrieve(
            user_content, top_k=7, max_chars=4000, collection_id=collection_ids[0]
        )
    else:
        wiki_context = wiki_rag.retrieve_multi(
            user_content, collection_ids, top_k=7, max_chars=4000
        )

    base = base_prompt or ""
    if wiki_context:
        rag_instruction = (
            "\n\n--- КОНТЕКСТ ИЗ БАЗЫ ЗНАНИЙ (обязательно к использованию) ---\n"
            "Ниже приведена релевантная информация из базы знаний. "
            "ОБЯЗАТЕЛЬНО используй эти данные при ответе. "
            "Если информация ниже отвечает на вопрос пользователя — ответь на основе неё. "
            "НЕ выдумывай информацию, которой нет в контексте ниже.\n"
        )
        return f"{base}{rag_instruction}\n{wiki_context}".lstrip()

    no_context_instruction = (
        "\n\n--- ВАЖНО ---\n"
        "По данному запросу в базе знаний не найдено релевантной информации. "
        "НЕ выдумывай ответ. Если ты не уверен в точности информации — "
        "честно скажи, что не нашёл данных в базе знаний, и предложи "
        "обратиться к менеджеру или уточнить вопрос.\n"
    )
    return f"{base}{no_context_instruction}".lstrip()


async def _inject_rag_context_async(
    wiki_rag,
    user_content: str,
    base_prompt: str | None,
    rag_mode: str,
    collection_ids: list[int],
) -> str | None:
    """Async version of _inject_rag_context — includes vector search results."""
    if not wiki_rag or not user_content or rag_mode == "none" or not collection_ids:
        return base_prompt

    if not wiki_rag.vector_search_available:
        return await asyncio.to_thread(
            _inject_rag_context, wiki_rag, user_content, base_prompt, rag_mode, collection_ids
        )

    if len(collection_ids) == 1:
        wiki_context = await wiki_rag.retrieve_async(
            user_content, top_k=7, max_chars=4000, collection_id=collection_ids[0]
        )
    else:
        wiki_context = await wiki_rag.retrieve_multi_async(
            user_content, collection_ids, top_k=7, max_chars=4000
        )

    base = base_prompt or ""
    if wiki_context:
        rag_instruction = (
            "\n\n--- КОНТЕКСТ ИЗ БАЗЫ ЗНАНИЙ (обязательно к использованию) ---\n"
            "Ниже приведена релевантная информация из базы знаний. "
            "ОБЯЗАТЕЛЬНО используй эти данные при ответе. "
            "Если информация ниже отвечает на вопрос пользователя — ответь на основе неё. "
            "НЕ выдумывай информацию, которой нет в контексте ниже.\n"
        )
        return f"{base}{rag_instruction}\n{wiki_context}".lstrip()

    no_context_instruction = (
        "\n\n--- ВАЖНО ---\n"
        "По данному запросу в базе знаний не найдено релевантной информации. "
        "НЕ выдумывай ответ. Если ты не уверен в точности информации — "
        "честно скажи, что не нашёл данных в базе знаний, и предложи "
        "обратиться к менеджеру или уточнить вопрос.\n"
    )
    return f"{base}{no_context_instruction}".lstrip()


def _supply_label(supply: dict | None, manager_ctx: bool) -> str:
    """Наличие позиции сайта по данным поставщиков — формулировка для промпта.

    Сайт остатки не ведёт, поэтому «в наличии» про его позиции мы сказать не
    можем никогда. Но если артикул есть в прайсе поставщика, позиция точно
    поставляемая — клиенту надо уточнить только срок. Имя поставщика и остаток
    видит лишь менеджер (``manager_ctx``), клиентским каналам их показывать
    нельзя.
    """
    if not supply:
        return "наличие уточняется"
    # `as_of` — дата, когда МЫ разобрали прайс, а не дата самого файла: «ОСТАТКИ
    # 14.07» могли перечитать сегодня. Поэтому «загружен», а не «от» — иначе
    # менеджер читает вчерашнюю дату и считает остаток свежим.
    as_of = f", загружен {supply['as_of']}" if supply.get("as_of") else ""
    if supply.get("available") is True:
        if manager_ctx:
            qty = f", остаток {supply['qty']:g}" if supply.get("qty") else ""
            return (
                f"есть у поставщика ({supply.get('supplier_name') or '—'}{qty},"
                f" прайс{as_of}) — уточнить только срок"
            )
        # «не на нашем складе» прямо в тексте: прежнюю формулировку модель
        # сжимала в «✅ В наличии», и клиент отвечал «их же нет в наличии».
        return "есть у поставщика (не на нашем складе) — уточнить только срок поставки"
    if supply.get("available") is False:
        return (
            f"у поставщика остатка не было (прайс{as_of}) — только под заказ, срок уточнить"
            if manager_ctx
            else "под заказ у поставщика — срок уточнить"
        )
    if manager_ctx:
        return (
            f"есть в прайсе поставщика ({supply.get('supplier_name') or '—'}{as_of}),"
            " остаток не указан — уточнить срок"
        )
    return "есть в прайсе поставщика — уточнить срок поставки"


async def _inject_offer_context(
    prompt: str | None,
    content: str,
    session: dict,
    collection_ids: list[int],
    *,
    llm=None,
    history: list[dict] | None = None,
) -> str | None:
    """Inject real product offers (unified search) for procurement sessions.

    Opt-in: only when the session is attached to a catalog collection
    (``_PROCUREMENT_CATALOG_COLLECTIONS``). Deterministic search returns only
    real rows — never invented. Dealer (supplier) prices are gated to internal
    contexts (``source == 'admin'``); client channels (widget/telegram/mobile)
    see own-site retail offers only. Best-effort: never breaks the chat.
    """
    if not content or not collection_ids:
        return prompt
    if not _is_procurement_session(collection_ids):
        return prompt
    try:
        from modules.procurement.catalogs import offer_sources
        from modules.procurement.models import is_upload_source
        from modules.procurement.service import offer_service

        sources = offer_sources(collection_ids)
        scope = {"sources": sources} if sources else {}
        own_catalog = bool(sources) and all(is_upload_source(s) for s in sources)
        # Purchase prices, supplier routing and the КП table are about the
        # built-in catalog; an uploaded one holds only what clients may see.
        manager_ctx = session.get("source") == "admin" and not own_catalog
        # A follow-up («модульный не подходит, нужен промышленный») is a
        # refinement, not a request: searching its raw text returned exactly the
        # positions the client had just rejected. Build the query from the
        # dialogue instead; falls back to `content` when there is no history.
        from modules.procurement.query_builder import build_search_query

        search_query, exclude = await build_search_query(
            llm, history or [], content, any_goods=own_catalog
        )
        # Exact keyword search for offers (prices/stock/articles — КП-exact rule).
        # Остатки из прайсов идут и клиенту: директор подтвердил (03.10.2026),
        # что файлы актуальны, а «есть у поставщика, срок уточняется» — ровно
        # то, что он просил показывать. Беда 02.10 была не в источнике, а в
        # формулировке: пометку сжимали в «✅ В наличии», и клиент справедливо
        # отвечал «их же нет в наличии». Поэтому склад и поставщик теперь
        # разведены словами (см. `_supply_label` и правила ниже), а имя
        # поставщика и закупочная цена по-прежнему только менеджеру.
        offers = await offer_service.search(search_query, limit=8, exclude=exclude, **scope)

        # Supplementary meaning-based context — helps vague/functional queries
        # («чем питать насос»). Prices/stock/articles still come ONLY from the
        # exact offers above.
        #
        # Читаем ВСЕ коллекции сессии, а не только ту, что включила
        # procurement-инъекцию: раньше брался `cat_ids[0]`, то есть каталог, и
        # любая другая привязанная коллекция в такой сессии игнорировалась
        # целиком. Коллекция наличия (`stalker-stock`) ровно такая — её
        # привязывают рядом с каталогом, и без этого она была бы мёртвым
        # грузом. Выбор «первого элемента пересечения множеств» заодно был
        # невоспроизводим при двух каталожных коллекциях.
        semantic_ctx = ""
        try:
            from app.dependencies import get_container

            wiki = get_container().wiki_rag_service
            if wiki and collection_ids:
                ctx = await wiki.retrieve_multi_async(
                    search_query, collection_ids, top_k=3, max_chars=1200
                )
                semantic_ctx = (ctx or "").strip()
        except Exception as e:
            logger.warning("catalog semantic context failed: %s", e)

        if not manager_ctx:
            # Клиенту — только собственный ассортимент: каталог сайта и позиции
            # фида наличия (там розничная цена и наш же остаток). Строки
            # поставщиков с дилерскими ценами клиентским каналам не показываем.
            offers = [
                o
                for o in offers
                if o.get("source") in ("site", "feed") or is_upload_source(o.get("source"))
            ]
        if not offers:
            block = (
                "\n\n--- ПОИСК ПО КАТАЛОГУ ---\n"
                "По этому запросу в каталоге компании ничего не найдено. НЕ выдумывай товар, "
                "цену и артикул. Если клиент спрашивал о товаре — уточни, что именно нужно, "
                "и предложи передать запрос менеджеру."
                if own_catalog
                else "\n\n--- ПОИСК ПО БАЗЕ ---\n"
                "По этому запросу точных позиций в базе (каталог сайта"
                + (" + прайсы поставщиков" if manager_ctx else "")
                + ") не найдено. НЕ выдумывай цену/артикул. Уточни параметры "
                "(производитель, номинал, характеристику) и предложи передать "
                "запрос менеджеру для подбора у поставщиков."
            )
            # Managers get routing: which supplier(s) to request from.
            if manager_ctx:
                from modules.procurement.routing import route

                r = route(search_query)
                if r["suppliers"]:
                    names = ", ".join(
                        f"{s['name']} (тип {s['type']})"
                        + (" ⚠️конкурент, не раскрывать объект/клиента" if s["competitor"] else "")
                        for s in r["suppliers"]
                    )
                    cat = f"«{r['category']}»" if r["category"] else "по профилю"
                    block += (
                        f"\nМАРШРУТ ({cat}"
                        + (", клиент из Атырау → ЭКТ первым" if r["atyrau_priority"] else "")
                        + f"): запросить в порядке — {names}."
                    )
            if semantic_ctx:
                block += (
                    "\n\n--- СПРАВОЧНО ИЗ КАТАЛОГА (описания; точные цены/наличие "
                    "уточнит менеджер) ---\n" + semantic_ctx[:1200]
                )
            return (prompt or "") + block

        # For managers, compute purchase + client (КП) prices for supplier
        # offers. Rate fetched once (cached per day).
        rate_info = None
        if manager_ctx and any(o.get("source") == "supplier" for o in offers):
            from modules.procurement.rate_service import get_usd_kzt

            rate_info = await get_usd_kzt()

        lines = []
        for o in offers:
            # price=0 — это «цены нет в базе» (#841), а не бесплатный товар:
            # печатать «0 KZT» значит подсказать ассистенту назвать нулевую цену
            price = f"{o['price']:g} {o['currency']}" if o.get("price") else "цена не указана"
            if o.get("in_stock") is True:
                # Сайт знает наличие только по блокам остатков поставщиков
                # (мета `_remote_stock_blocks`) — там же лежит и срок поставки.
                stock = "в наличии"
                if o.get("stock_qty"):
                    stock += f" {o['stock_qty']:g} шт."
                if o.get("lead_time_days"):
                    stock += f", срок поставки до {o['lead_time_days']} дн."
            elif o.get("in_stock") is False:
                stock = "НЕТ в наличии"
            else:
                # Сайт учёт остатков не ведёт (manage_stock выключен), поэтому
                # «в наличии» здесь было бы утверждением того, чего мы не знаем.
                # Зато 18 тыс. из 30 тыс. артикулов каталога есть в прайсах
                # поставщиков — по ним уточняется только СРОК, а не сам факт
                # доступности позиции.
                stock = _supply_label(o.get("supply"), manager_ctx)
            art = f"арт. {o['article']}" if o.get("article") else ""
            src = ""
            if manager_ctx and o.get("source") == "supplier":
                from modules.procurement.pricing import price_offer

                p = await price_offer(o, rate_info=rate_info)
                supplier_lbl = o.get("supplier_name") or ""
                if p.get("ok"):
                    flag = " ⚠️НУЛЕВАЯ МАРЖА→директору" if p.get("zero_margin_flag") else ""
                    purchase = (
                        f"закуп {p['purchase_price']:.0f}₸"
                        if p.get("purchase_price") is not None
                        else "закуп не раскрывается"
                    )
                    src = f" · {supplier_lbl}: {purchase} → клиенту {p['client_price']:.0f}₸{flag}"
                else:
                    src = f" · {supplier_lbl} (закупочная)"
            parts = [o.get("name") or "", art, price, stock]
            lines.append("- " + " | ".join(p for p in parts if p) + src)

        block = (
            "\n\n--- РЕАЛЬНЫЕ ПОЗИЦИИ ИЗ БАЗЫ (только эти данные для цен, наличия, артикулов) ---\n"
            + "\n".join(lines)
            + "\n\nПравила ответа: цену, артикул и наличие бери ТОЛЬКО отсюда, не выдумывай. "
            "Позицию с пометкой «НЕТ в наличии» так и назови — нет в наличии — и сразу предложи "
            "из этого же списка технически подходящую замену (близкий номинал, то же напряжение "
            "и тип контактов), прямо сказав, что это замена и чем она отличается. "
            "«в наличии N шт.» — ЕДИНСТВЕННАЯ пометка, при которой можно сказать «в наличии» "
            "и поставить ✅: это подтверждённый остаток. "
            "«есть у поставщика» / «есть в прайсе поставщика» — позиция поставляемая, но это "
            "НЕ наш склад: пиши «есть у поставщика, срок уточним», без ✅ и без слова «наличии». "
            "Сам факт поставляемости под сомнение не ставь и не отказывай — уточнить надо только срок. "
            "«наличие уточняется» значит, что остаток НЕ подтверждён ни складом, ни прайсом: "
            "за наличие не выдавай, галочку не ставь и количество не придумывай. "
            "«цена не указана» значит, что цены у тебя нет: не называй её и не оценивай — "
            "такую позицию предлагай только через менеджера. "
            "Если подходящего нет вообще — честно скажи "
            "«не нашёл» и предложи передать запрос менеджеру."
        )
        if manager_ctx:
            block += (
                " «клиенту» — цена для КП (наценка+НДС уже учтены); «закуп» — закупочная, "
                "конфиденциальна, клиенту не называть. Позиции с ⚠️НУЛЕВОЙ МАРЖОЙ не ставить в "
                "КП автоматически — показать директору."
            )
            if rate_info and rate_info.get("rate"):
                stale = " (fallback, подтвердить у директора)" if rate_info.get("stale") else ""
                block += (
                    f" Курс USD/KZT {rate_info['rate']} на {rate_info.get('date')}"
                    f" ({rate_info.get('source')}){stale} — указывать в КП."
                )
            block += (
                " Если просят КП/счёт — таблица (№|Наименование|Артикул|Кол-во|Цена клиенту|Сумма) "
                "по ценам «клиенту», итог с разбивкой НДС 16%, строка про доставку по факту веса/"
                "габаритов и срок действия цен. Поставщиков клиенту НЕ раскрывать; свет Мегазаказа — "
                "как бренд Stalker Electric. Это ЧЕРНОВИК на подтверждение директора."
            )
        if semantic_ctx:
            block += (
                "\n\n--- СПРАВОЧНО ИЗ КАТАЛОГА (описания/характеристики для понимания; "
                "цены, наличие и артикулы бери ТОЛЬКО из позиций выше) ---\n" + semantic_ctx[:1200]
            )
        return (prompt or "") + block
    except Exception as e:
        logger.warning("offer injection failed: %s", e)
        return prompt


def _get_model_name(llm_service) -> str:
    """Extract model name from LLM service for token counting."""
    if hasattr(llm_service, "model_name") and llm_service.model_name:
        return llm_service.model_name
    if hasattr(llm_service, "config") and isinstance(llm_service.config, dict):
        return llm_service.config.get("model_name", "")
    return "claude"


def _get_context_window(llm_service) -> int:
    """Размер контекста модели.

    Локальный vLLM сообщает реальный max_model_len (например 4096) — эвристика
    по имени модели его не знает и вернула бы 128k, из-за чего запрос уходил бы
    в vLLM без обрезки и получал 400 "maximum context length".
    """
    from app.utils.tokens import get_context_window

    reported = getattr(llm_service, "max_model_len", None)
    if isinstance(reported, int) and reported > 0:
        return reported
    return get_context_window(_get_model_name(llm_service))


# Providers that take OpenAI-style ``image_url`` parts and show them to a vision
# model. OpenRouter is left out on purpose: its free chains are mostly text-only
# models that answer 400 — enable it per provider with ``"supports_vision": true``.
VISION_PROVIDER_TYPES = frozenset({"claude_bridge", "claude", "openai"})
VISION_MAX_IMAGES = 8
# Long edge the model actually uses (larger photos are downscaled by the API anyway);
# sending less keeps tokens and the bridge's stdin small.
VISION_MAX_SIDE = 1568
VISION_EXTENSIONS = frozenset({".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp"})


def _supports_vision(llm_service) -> bool:
    provider = getattr(llm_service, "provider", None)
    if provider is None:
        return False
    runtime = getattr(provider, "runtime_params", None) or {}
    if "supports_vision" in runtime:
        return bool(runtime["supports_vision"])
    return getattr(provider, "provider_type", None) in VISION_PROVIDER_TYPES


def _image_data_url(path) -> str | None:
    """Downscaled JPEG of a chat image as a data URL (runs in a worker thread)."""
    import base64
    import io

    from PIL import Image

    try:
        with Image.open(path) as img:
            img.thumbnail((VISION_MAX_SIDE, VISION_MAX_SIDE))
            if img.mode != "RGB":
                img = img.convert("RGB")
            buf = io.BytesIO()
            img.save(buf, format="JPEG", quality=85)
    except Exception as e:
        logger.warning(f"Vision: cannot read image {path}: {e}")
        return None
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


async def _attach_images(
    messages: list[dict], session_id: str, metadata: dict | None, llm_service
) -> list[dict]:
    """Give the current turn its photos as images, not only as OCR text.

    OCR catches labels but not the picture itself — a switchboard, a wiring
    diagram or a burnt terminal has almost no text. Only the last user message
    gets pixels: earlier photos were already answered, and the assistant's own
    description of them stays in the history.
    """
    images = (metadata or {}).get("images") or []
    if not images or not _supports_vision(llm_service):
        return messages
    from modules.chat.image_service import get_image_path

    parts: list[dict] = []
    for meta in images[:VISION_MAX_IMAGES]:
        path = get_image_path(session_id, meta.get("filename") or "")
        if not path or path.suffix.lower() not in VISION_EXTENSIONS:
            continue
        url = await asyncio.to_thread(_image_data_url, path)
        if url:
            parts.append({"type": "image_url", "image_url": {"url": url}})
    if not parts:
        return messages
    for i in range(len(messages) - 1, -1, -1):
        if messages[i].get("role") == "user":
            text = messages[i].get("content") or ""
            out = list(messages)
            out[i] = {**messages[i], "content": [{"type": "text", "text": text}, *parts]}
            return out
    return messages


def _is_claude_provider(llm_service) -> bool:
    """True if llm_service is a Claude provider (claude / claude_bridge)."""
    # A cloud model may have stood in for a local one (modules/llm/failover.py)
    ptype = getattr(llm_service, "last_provider_type", None)
    if ptype is None:
        ptype = getattr(llm_service, "provider_type", None)
    if ptype in ("claude", "claude_bridge"):
        return True
    cfg = getattr(llm_service, "config", None)
    return isinstance(cfg, dict) and cfg.get("provider_type") in ("claude", "claude_bridge")


async def _log_llm_usage(
    llm_service,
    *,
    user_id: int | None,
    source: str | None,
    source_id: str | None,
    action: str = "chat",
) -> None:
    """Persist last_usage from llm_service to UsageLog. Best-effort, never raises."""
    try:
        usage = getattr(llm_service, "last_usage", None)
        if not usage or not _is_claude_provider(llm_service):
            return
        total = int(usage.get("total_tokens") or 0)
        if total <= 0:
            return
        from db.database import AsyncSessionLocal
        from db.repositories.usage import UsageRepository

        async with AsyncSessionLocal() as session:
            repo = UsageRepository(session)
            await repo.log_usage(
                service_type="llm",
                action=action,
                units_consumed=total,
                source=source,
                source_id=source_id,
                user_id=user_id,
                details={
                    "input_tokens": int(usage.get("input_tokens") or 0),
                    "output_tokens": int(usage.get("output_tokens") or 0),
                    "model": usage.get("model"),
                    "estimated": bool(usage.get("estimated")),
                },
            )
            await session.commit()
    except Exception as e:  # pragma: no cover — never break chat on logging failure
        logger.debug(f"_log_llm_usage failed: {e}")


# ---------------------------------------------------------------------------
# Facade
# ---------------------------------------------------------------------------


class ChatServiceImpl:
    """Facade implementing the ChatService Protocol.

    Wraps existing ``ChatService`` (CRUD) and ``ChatShareService`` singletons,
    adds LLM generation methods (``send_message``, ``stream_message``).

    Receives ``ServiceContainer`` for lazy access to LLM and RAG services
    which may change at runtime.
    """

    def __init__(self, container: ServiceContainer) -> None:
        self._container = container
        # Lazy import to avoid circular deps
        from modules.chat.service import chat_service, chat_share_service

        self._crud = chat_service
        self._share = chat_share_service

    # -- Sessions (delegate to CRUD) ------------------------------------------

    async def create_session(
        self,
        *,
        source: str = "admin",
        source_id: str | None = None,
        title: str | None = None,
        system_prompt: str | None = None,
        owner_id: int | None = None,
        workspace_id: int = 1,
    ) -> dict:
        return await self._crud.create_session(
            title=title,
            system_prompt=system_prompt,
            source=source,
            source_id=source_id,
            owner_id=owner_id,
            workspace_id=workspace_id,
        )

    async def get_session(self, session_id: str) -> dict | None:
        return await self._crud.get_session(session_id)

    async def list_sessions(
        self,
        *,
        owner_id: int | None = None,
        workspace_id: int | None = None,
    ) -> list[dict]:
        return await self._crud.list_sessions(owner_id=owner_id, workspace_id=workspace_id)

    async def delete_session(self, session_id: str) -> bool:
        return await self._crud.delete_session(session_id)

    # -- Messages (delegate to CRUD) ------------------------------------------

    async def get_history(self, session_id: str) -> list[dict]:
        return await self._crud.get_active_messages(session_id)

    async def add_message(
        self,
        session_id: str,
        role: str,
        content: str,
        *,
        parent_id: str | None = None,
    ) -> dict | None:
        return await self._crud.add_message(session_id, role, content, parent_id=parent_id)

    # -- Generation (LLM) ----------------------------------------------------

    async def send_message(
        self,
        session_id: str,
        content: str,
        *,
        llm_service=None,
        session_data: dict | None = None,
        system_prompt: str | None = None,
        persona_id: str | None = None,
        gen_params: dict | None = None,
        rag_mode: str = "all",
        collection_ids: list[int] | None = None,
        parent_id: str | None = None,
        extra_data: str | None = None,
    ) -> dict:
        """Send a user message, call LLM (non-streaming), save and return assistant reply.

        Args:
            session_id: Chat session ID.
            content: User message text (already includes OCR if any).
            llm_service: Resolved LLM service instance (CloudLLMService/VLLMLLMService).
            session_data: Pre-fetched session dict (avoids redundant DB call).
            system_prompt: Override system prompt (from widget/mobile/override).
            persona_id: Persona (LLM preset) from the channel instance; falls
                back to the one stored on the session.
            gen_params: Explicit generation parameters overriding the persona's.
            rag_mode: RAG mode ("all", "selected", "collection", "none").
            collection_ids: Knowledge collection IDs for RAG.
            parent_id: Parent message ID (for branching on edit/regenerate).
            extra_data: JSON string with image metadata etc.

        Returns:
            Saved assistant message dict.
        """
        llm = llm_service or self._container.llm_service
        if not llm:
            raise RuntimeError("LLM service not available")

        session = session_data or await self._crud.get_session(session_id)
        if not session:
            raise RuntimeError(f"Session {session_id} not found")

        wiki_rag = self._container.wiki_rag_service
        coll_ids = collection_ids or []
        use_agentic = _should_use_agentic_rag(llm, rag_mode, coll_ids, wiki_rag)
        use_web_search = bool(session.get("web_search_enabled")) and _supports_web_search(llm)

        # Build prompt + generation params from the attached persona
        from modules.llm.persona import merge_params

        persona = await _resolve_session_persona(session, persona_id)
        prompt = _build_prompt(system_prompt, session, persona, llm)
        params = merge_params(gen_params, persona)

        if not use_agentic or _has_uploaded_catalog(coll_ids, rag_mode):
            if _is_procurement_session(coll_ids, rag_mode):
                # Procurement sessions use structured offer search (real prices/
                # stock across site + suppliers) instead of wiki-RAG injection.
                prompt = await _inject_offer_context(
                    prompt,
                    content,
                    session,
                    coll_ids,
                    llm=llm,
                    history=await self._crud.get_messages_for_llm(session_id),
                )
            else:
                prompt = await _inject_rag_context_async(
                    wiki_rag, content, prompt, rag_mode, coll_ids
                )

        prompt = _inject_context_files(prompt, session)
        prompt = await _inject_client_card(prompt, session)
        if session.get("web_search_enabled"):
            web_block, _ = await asyncio.to_thread(_prefetch_web_context, content, use_web_search)
            prompt = _append_block(prompt, web_block)

        messages = await self._crud.get_messages_for_llm(
            session_id,
            _finalize_prompt(prompt, agentic_rag=use_agentic, web_search=use_web_search),
        )

        # Trim context
        from app.utils.tokens import trim_messages

        context_window = _get_context_window(llm)
        messages, _ = trim_messages(messages, context_window)
        metadata = None
        if extra_data:
            try:
                metadata = json.loads(extra_data)
            except (TypeError, ValueError):
                metadata = None
        messages = await _attach_images(messages, session_id, metadata, llm)

        # Generate
        if use_agentic or use_web_search:
            tools = _build_tools(use_agentic, use_web_search)
            loop_messages = list(messages)
            response_text = ""

            for iteration in range(MAX_TOOL_ITERATIONS):
                if iteration == MAX_TOOL_ITERATIONS - 1:
                    loop_messages.append(_LAST_ITERATION_NOTE)
                result = await asyncio.to_thread(
                    _generate, llm, loop_messages, stream=False, tools=tools, params=params
                )
                if isinstance(result, str):
                    response_text = result
                    break
                tool_calls = result.get("tool_calls")
                if not tool_calls:
                    response_text = (result.get("content") or "").strip()
                    break
                loop_messages.append(result)
                for tc in tool_calls:
                    fn_name = tc["function"]["name"]
                    try:
                        args = json.loads(tc["function"]["arguments"])
                    except json.JSONDecodeError:
                        args = {}
                    result_text, _ = await asyncio.to_thread(
                        _execute_tool_call, fn_name, args, wiki_rag, coll_ids
                    )
                    loop_messages.append(
                        {"role": "tool", "tool_call_id": tc["id"], "content": result_text}
                    )
            response_text = response_text or _NO_ANSWER
        else:
            response_text = await asyncio.to_thread(_join_response, llm, messages, params)

        assistant_msg = await self._crud.add_message(
            session_id, "assistant", response_text, parent_id=parent_id
        )
        await _log_llm_usage(
            llm,
            user_id=session.get("owner_id"),
            source=session.get("source") or "admin",
            source_id=session_id,
        )
        return assistant_msg

    async def stream_message(
        self,
        session_id: str,
        content: str,
        *,
        llm_service=None,
        session_data: dict | None = None,
        user_msg: dict | None = None,
        system_prompt: str | None = None,
        persona_id: str | None = None,
        gen_params: dict | None = None,
        rag_mode: str = "all",
        collection_ids: list[int] | None = None,
        web_search: bool | None = None,
    ) -> AsyncIterator[StreamChunk]:
        """Send a user message, stream the LLM response, save the result.

        Yields ``StreamChunk`` dicts that the router serialises to SSE events.
        The user message should already be saved before calling this method
        (``user_msg`` is the saved dict echoed back to the client).

        Args:
            session_id: Chat session ID.
            content: User message text (already includes OCR if any).
            llm_service: Resolved LLM service instance.
            session_data: Pre-fetched session dict.
            user_msg: Already-saved user message dict (echoed as first SSE event).
            system_prompt: Override system prompt.
            rag_mode: RAG mode.
            collection_ids: Knowledge collection IDs for RAG.

        Yields:
            StreamChunk dicts with ``type`` field for SSE serialization.
        """
        llm = llm_service or self._container.llm_service
        if not llm:
            yield StreamChunk(type="error", content="LLM service not available")
            return

        session = session_data or await self._crud.get_session(session_id)
        if not session:
            yield StreamChunk(type="error", content=f"Session {session_id} not found")
            return

        wiki_rag = self._container.wiki_rag_service
        coll_ids = collection_ids or []
        use_agentic = _should_use_agentic_rag(llm, rag_mode, coll_ids, wiki_rag)
        # web_search override lets non-session callers (widget) enable it from
        # their own config; otherwise fall back to the session flag.
        want_web_search = (
            web_search if web_search is not None else bool(session.get("web_search_enabled"))
        )
        use_web_search = want_web_search and _supports_web_search(llm)

        # Build prompt + generation params from the attached persona
        from modules.llm.persona import merge_params

        persona = await _resolve_session_persona(session, persona_id)
        prompt = _build_prompt(system_prompt, session, persona, llm)
        params = merge_params(gen_params, persona)

        if not use_agentic or _has_uploaded_catalog(coll_ids, rag_mode):
            if _is_procurement_session(coll_ids, rag_mode):
                # Procurement sessions use structured offer search (real prices/
                # stock across site + suppliers) instead of wiki-RAG injection.
                prompt = await _inject_offer_context(
                    prompt,
                    content,
                    session,
                    coll_ids,
                    llm=llm,
                    history=await self._crud.get_messages_for_llm(session_id),
                )
            else:
                prompt = await _inject_rag_context_async(
                    wiki_rag, content, prompt, rag_mode, coll_ids
                )

        prompt = _inject_context_files(prompt, session)
        prompt = await _inject_client_card(prompt, session)

        # Echo user message
        if user_msg:
            yield StreamChunk(type="user_message", message=user_msg)

        if want_web_search:
            from modules.search.fetch import extract_urls

            links = extract_urls(content, limit=MAX_PREFETCH_URLS)
            if links:
                yield StreamChunk(type="tool_start", name="fetch_url", query=", ".join(links))
            elif not use_web_search:
                yield StreamChunk(type="tool_start", name="web_search", query=content[:100])
            web_block, _ = await asyncio.to_thread(_prefetch_web_context, content, use_web_search)
            if links or not use_web_search:
                yield StreamChunk(type="tool_end", name="fetch_url", found=bool(web_block))
            prompt = _append_block(prompt, web_block)

        messages = await self._crud.get_messages_for_llm(
            session_id,
            _finalize_prompt(prompt, agentic_rag=use_agentic, web_search=use_web_search),
        )

        # Trim context
        from app.utils.tokens import (
            FILES_CUT_NOTE,
            count_message_tokens,
            input_budget,
            trim_messages,
        )

        model = _get_model_name(llm)
        context_window = _get_context_window(llm)
        messages, was_trimmed = trim_messages(messages, context_window)
        files_cut = bool(
            was_trimmed
            and messages
            and messages[0].get("role") == "system"
            and FILES_CUT_NOTE in (messages[0].get("content") or "")
        )
        if was_trimmed:
            logger.info(
                f"Trimmed context for session {session_id}"
                + (" (attached files cut)" if files_cut else "")
            )
        # Why the last call stopped; "length" = cut off by max_tokens.
        cont_state: dict = {"finish_reason": None, "max_input": input_budget(context_window)}
        # Token accounting below stays on the text-only list.
        text_messages = messages
        messages = await _attach_images(messages, session_id, (user_msg or {}).get("metadata"), llm)

        full_response: list[str] = []

        try:
            if use_agentic or use_web_search:
                # Agentic RAG loop
                tools = _build_tools(use_agentic, use_web_search)
                loop_messages = list(messages)

                for iteration in range(MAX_TOOL_ITERATIONS):
                    if iteration == MAX_TOOL_ITERATIONS - 1:
                        loop_messages.append(_LAST_ITERATION_NOTE)
                    content_chunks: list[str] = []
                    tool_calls_result = None

                    gen = await asyncio.to_thread(
                        _generate, llm, loop_messages, stream=True, tools=tools, params=params
                    )
                    async for event in _iterate_in_thread(gen):
                        if isinstance(event, dict):
                            if event["type"] == "content":
                                content_chunks.append(event["content"])
                                full_response.append(event["content"])
                                yield StreamChunk(type="chunk", content=event["content"])
                            elif event["type"] == "tool_calls":
                                tool_calls_result = event["tool_calls"]
                        else:
                            full_response.append(event)
                            yield StreamChunk(type="chunk", content=event)

                    if not tool_calls_result:
                        cont_state["finish_reason"] = getattr(gen, "finish_reason", None)
                        if cont_state["finish_reason"] == "length" and content_chunks:
                            async for piece in _stream_continuations(
                                llm, loop_messages, content_chunks, params, cont_state
                            ):
                                full_response.append(piece)
                                yield StreamChunk(type="chunk", content=piece)
                        break

                    # Execute tool calls
                    assistant_content = "".join(content_chunks) or None
                    loop_messages.append(
                        {
                            "role": "assistant",
                            "content": assistant_content,
                            "tool_calls": tool_calls_result,
                        }
                    )

                    for tc in tool_calls_result:
                        fn_name = tc["function"]["name"]
                        try:
                            args = json.loads(tc["function"]["arguments"])
                        except json.JSONDecodeError:
                            args = {}
                        query = _tool_query(fn_name, args)
                        yield StreamChunk(type="tool_start", name=fn_name, query=query)

                        result_text, found = await asyncio.to_thread(
                            _execute_tool_call, fn_name, args, wiki_rag, coll_ids
                        )
                        yield StreamChunk(type="tool_end", name=fn_name, found=found)

                        loop_messages.append(
                            {"role": "tool", "tool_call_id": tc["id"], "content": result_text}
                        )
                if not "".join(full_response).strip():
                    full_response.append(_NO_ANSWER)
                    yield StreamChunk(type="chunk", content=_NO_ANSWER)
            else:
                # One-shot streaming
                gen = await asyncio.to_thread(_generate, llm, messages, stream=True, params=params)
                async for chunk in _iterate_in_thread(gen):
                    full_response.append(chunk)
                    yield StreamChunk(type="chunk", content=chunk)
                cont_state["finish_reason"] = getattr(gen, "finish_reason", None)
                if cont_state["finish_reason"] == "length" and full_response:
                    answer = list(full_response)
                    async for piece in _stream_continuations(
                        llm, messages, answer, params, cont_state
                    ):
                        full_response.append(piece)
                        yield StreamChunk(type="chunk", content=piece)

            # Save full response
            response_text = "".join(full_response)
            assistant_msg = await self._crud.add_message(session_id, "assistant", response_text)

            # Per-user LLM token accounting (Claude only — see _is_claude_provider)
            await _log_llm_usage(
                llm,
                user_id=session.get("owner_id"),
                source=session.get("source") or "admin",
                source_id=session_id,
            )

            # Token usage
            all_msgs = text_messages + [{"role": "assistant", "content": response_text}]
            tokens = count_message_tokens(all_msgs, model)
            percent = round(tokens / context_window * 100, 1) if context_window else 0
            token_usage = {
                "tokens": tokens,
                "context_window": context_window,
                "percent": percent,
                "trimmed": was_trimmed,
                "files_cut": files_cut,
                # Still cut off after the automatic continuations: the UI offers
                # a «Continue» button.
                "truncated": cont_state["finish_reason"] == "length",
            }
            if token_usage["truncated"]:
                logger.warning(f"Answer still truncated after continuations: {session_id}")

            yield StreamChunk(
                type="assistant_message", message=assistant_msg, token_usage=token_usage
            )
            yield StreamChunk(type="done", done=True)

        except Exception as e:
            logger.error(f"Chat stream error: {e}")
            # Save partial response so the user doesn't lose what was already streamed
            partial_text = "".join(full_response).strip()
            if partial_text:
                try:
                    partial_msg = await self._crud.add_message(
                        session_id, "assistant", partial_text
                    )
                    logger.info(
                        f"Saved partial response ({len(partial_text)} chars) for session {session_id}"
                    )
                    yield StreamChunk(
                        type="assistant_message", message=partial_msg, token_usage=None
                    )
                except Exception as save_err:
                    logger.error(f"Failed to save partial response: {save_err}")
            yield StreamChunk(type="error", content=str(e))

    # -- Sharing (delegate to ChatShareService) -------------------------------

    async def share_session(
        self,
        session_id: str,
        user_id: int,
        *,
        permission: str = "read",
        shared_by: int | None = None,
        branch_message_id: str | None = None,
    ) -> ShareInfo:
        result = await self._share.add_share(
            session_id, user_id, permission, shared_by, branch_message_id
        )
        return ShareInfo(
            id=result.get("id", 0),
            session_id=result.get("session_id", session_id),
            user_id=result.get("user_id", user_id),
            permission=result.get("permission", permission),
            shared_by=result.get("shared_by"),
            shared_at=result.get("shared_at"),
        )

    async def unshare_session(
        self,
        session_id: str,
        user_id: int,
    ) -> bool:
        return await self._share.remove_share(session_id, user_id)


# Module-level singleton — NOT created here because it needs ServiceContainer.
# Created in startup and set via: chat_service_facade = ChatServiceImpl(container)
chat_service_facade: Optional[ChatServiceImpl] = None
