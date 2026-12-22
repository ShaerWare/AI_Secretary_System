"""Token counting and context window management."""

import logging
import os
import threading
import time
from pathlib import Path
from typing import Any


logger = logging.getLogger(__name__)

# tiktoken downloads its BPE file (~1.7 MB) on first use of an encoding and
# caches it under tempfile.gettempdir()/data-gym-cache by default — i.e. in
# /tmp, which is wiped on reboot and not persisted in containers. Point it at
# a directory inside the project so the download happens at most once per
# install instead of once per boot.
_DEFAULT_CACHE_DIR = Path(__file__).resolve().parents[2] / "models" / "tiktoken"

# How long to wait before retrying an encoding load that failed (usually a
# blocked/proxied download). Without this every single request would re-try
# the network call.
_ENCODING_RETRY_SECONDS = 600.0


def _configure_cache_dir() -> None:
    """Give tiktoken a persistent cache dir unless the env already sets one."""
    if os.environ.get("TIKTOKEN_CACHE_DIR") or os.environ.get("DATA_GYM_CACHE_DIR"):
        return
    try:
        _DEFAULT_CACHE_DIR.mkdir(parents=True, exist_ok=True)
        os.environ["TIKTOKEN_CACHE_DIR"] = str(_DEFAULT_CACHE_DIR)
    except OSError as e:  # read-only install dir — fall back to tiktoken's default
        logger.warning(f"tiktoken cache dir {_DEFAULT_CACHE_DIR} unavailable: {e}")


# Lazy import tiktoken to avoid import errors if not installed
_tiktoken = None


def _get_tiktoken():
    """Lazy load tiktoken."""
    global _tiktoken
    if _tiktoken is None:
        try:
            _configure_cache_dir()
            import tiktoken

            _tiktoken = tiktoken
        except ImportError:
            logger.warning("tiktoken not installed, token counting will use approximations")
            _tiktoken = False
    return _tiktoken


class TokenCounter:
    """
    Token counter supporting multiple model families.

    Uses tiktoken for accurate counting when available,
    falls back to character-based approximation otherwise.
    """

    # Model family to tiktoken encoding mapping
    ENCODING_MAP = {
        "gpt-4": "cl100k_base",
        "gpt-4o": "o200k_base",
        "gpt-4-turbo": "cl100k_base",
        "gpt-3.5-turbo": "cl100k_base",
        "o1": "o200k_base",
        "o1-mini": "o200k_base",
        "o1-preview": "o200k_base",
        "claude": "cl100k_base",
        "sonnet": "cl100k_base",
        "opus": "cl100k_base",
        "haiku": "cl100k_base",
        "gemini": "cl100k_base",
    }

    CHARS_PER_TOKEN = 4

    def __init__(self):
        self._encodings: dict[str, Any] = {}
        self._lock = threading.Lock()
        self._loading: set[str] = set()
        self._failed_at: dict[str, float] = {}

    def _encoding_name(self, model: str) -> str:
        model_lower = model.lower()
        for prefix, enc in self.ENCODING_MAP.items():
            if model_lower.startswith(prefix):
                return enc
        return "cl100k_base"

    def _load_encoding(self, encoding_name: str) -> Any | None:
        """Load an encoding — may block for seconds on the first download."""
        tiktoken = _get_tiktoken()
        enc = None
        if tiktoken:
            try:
                enc = tiktoken.get_encoding(encoding_name)
            except Exception as e:
                logger.warning(f"Failed to get encoding {encoding_name}: {e}")
        with self._lock:
            self._loading.discard(encoding_name)
            if enc is not None:
                self._encodings[encoding_name] = enc
                self._failed_at.pop(encoding_name, None)
            else:
                self._failed_at[encoding_name] = time.monotonic()
        return enc

    def _get_encoding(self, model: str, *, blocking: bool = False) -> Any | None:
        """Get a tiktoken encoding without ever blocking the caller.

        The first `get_encoding` call downloads the BPE file over the network,
        which under a dead/slow proxy hangs for tens of seconds — and this runs
        inside FastAPI request handlers, i.e. on the event loop, freezing the
        whole orchestrator. So callers never wait: the load is kicked off in a
        background thread and the character-based approximation is used until
        it is ready. Failures are remembered for `_ENCODING_RETRY_SECONDS` so a
        blocked download isn't retried on every request.

        `blocking=True` is for the startup prewarm, which runs off the loop.
        """
        if not _get_tiktoken():
            return None

        encoding_name = self._encoding_name(model)

        with self._lock:
            enc = self._encodings.get(encoding_name)
            if enc is not None:
                return enc
            if encoding_name in self._loading:
                return None
            failed_at = self._failed_at.get(encoding_name)
            if failed_at is not None and time.monotonic() - failed_at < _ENCODING_RETRY_SECONDS:
                return None
            self._loading.add(encoding_name)

        if blocking:
            return self._load_encoding(encoding_name)

        threading.Thread(
            target=self._load_encoding,
            args=(encoding_name,),
            name=f"tiktoken-load-{encoding_name}",
            daemon=True,
        ).start()
        return None

    def count_text(self, text: str, model: str = "gpt-4") -> int:
        if not text:
            return 0

        encoding = self._get_encoding(model)
        if encoding:
            try:
                return len(encoding.encode(text))
            except Exception as e:
                logger.warning(f"Token encoding failed, using approximation: {e}")

        return len(text) // self.CHARS_PER_TOKEN

    def count_messages(self, messages: list[dict[str, Any]], model: str = "gpt-4") -> int:
        total = 0
        message_overhead = 4

        for msg in messages:
            content = msg.get("content", "")
            if isinstance(content, str):
                total += self.count_text(content, model)
            elif isinstance(content, list):
                for part in content:
                    if isinstance(part, dict) and part.get("type") == "text":
                        total += self.count_text(part.get("text", ""), model)
            total += message_overhead

        total += 3
        return total


# Singleton
_counter: TokenCounter | None = None


def get_token_counter() -> TokenCounter:
    global _counter
    if _counter is None:
        _counter = TokenCounter()
    return _counter


def count_tokens(text: str, model: str = "gpt-4") -> int:
    return get_token_counter().count_text(text, model)


def count_message_tokens(messages: list[dict[str, Any]], model: str = "gpt-4") -> int:
    return get_token_counter().count_messages(messages, model)


def prewarm_token_encodings(models: tuple[str, ...] = ("claude", "gpt-4o")) -> None:
    """Load tiktoken encodings in the background at startup.

    Off the request path the first-use download costs nothing user-visible;
    on it, it used to add seconds (or a hang) to every chat-session fetch.
    """
    counter = get_token_counter()

    def _warm() -> None:
        for model in models:
            counter._get_encoding(model, blocking=True)

    threading.Thread(target=_warm, name="tiktoken-prewarm", daemon=True).start()


# ============== Context Window Management ==============

CONTEXT_WINDOWS = {
    "claude": 200_000,
    "sonnet": 200_000,
    "opus": 200_000,
    "haiku": 200_000,
    "gemini-2": 1_048_576,
    "gemini-1": 1_048_576,
    "kimi": 131_072,
    "moonshot": 131_072,
    "gpt-4o": 128_000,
    "gpt-4": 128_000,
    "gpt-3.5": 16_385,
    "deepseek": 64_000,
    # Local Qwen4-35B-A3B (llama.cpp alias "qwen4", Strata "qwen4-35b-a3b-…"): Strata is
    # launched with --context 128k (modules/llm/local_engines.py); KV past the VRAM-resident
    # cells streams from pinned RAM.
    "qwen4": 131_072,
}
DEFAULT_CONTEXT_WINDOW = 128_000


def get_context_window(model: str) -> int:
    model_lower = model.lower()
    for prefix, size in CONTEXT_WINDOWS.items():
        if model_lower.startswith(prefix):
            return size
    return DEFAULT_CONTEXT_WINDOW


# Attached session files are injected into the system prompt between these markers
# (modules/chat/facade.py::_inject_context_files) so trimming can shrink them.
FILES_START = "--- Прикреплённые файлы ---"
FILES_END = "--- Конец прикреплённых файлов ---"
FILES_CUT_NOTE = "\n[…остальная часть прикреплённых файлов не поместилась в контекст модели]\n"

# A user message at least this long is treated as a document (a pasted
# transcript, an article) that the next questions are about.
DOC_MIN_TOKENS = 1500


def input_budget(context_window: int, reserve_output: int = 4096) -> int:
    """Tokens left for the prompt once room for the answer is reserved."""
    # Для коротких окон (локальный vLLM с max-model-len 4096) фиксированный
    # резерв в 4096 съел бы весь бюджет — ограничиваем его четвертью окна.
    return context_window - min(reserve_output, context_window // 4)


def _msg_tokens(msg: dict) -> int:
    return count_message_tokens([msg])


def _split_turns(conversation: list[dict]) -> list[list[dict]]:
    """Group messages into turns: a user message and the replies that follow it."""
    turns: list[list[dict]] = []
    for msg in conversation:
        if msg.get("role") == "user" or not turns:
            turns.append([msg])
        else:
            turns[-1].append(msg)
    return turns


def _shrink_attached_files(system: dict, excess: int) -> dict | None:
    """Cut ``excess`` tokens off the tail of the attached-files block.

    Returns the new system message, or None when there is no block to cut.
    """
    content = system.get("content")
    if not isinstance(content, str) or FILES_START not in content:
        return None
    head, rest = content.split(FILES_START, 1)
    files, sep, tail = rest.partition(FILES_END)
    files_tokens = count_tokens(files)
    if files_tokens <= 0:
        return None
    # Keep the same chars-per-token ratio the counter sees, plus a margin.
    keep_tokens = max(files_tokens - int(excess * 1.05) - 64, 0)
    keep_chars = int(len(files) * keep_tokens / files_tokens)
    cut = files[:keep_chars].rstrip() + FILES_CUT_NOTE if keep_chars else FILES_CUT_NOTE
    return {**system, "content": head + FILES_START + cut + sep + tail}


def trim_messages(
    messages: list[dict], context_window: int, reserve_output: int = 4096
) -> tuple[list[dict], bool]:
    """Fit messages into the context window.

    Order of sacrifice, cheapest first:

    1. the oldest turns — except the latest long user message (a document the
       conversation is about) and the current request;
    2. the tail of the attached session files in the system prompt;
    3. the protected document itself, as a last resort.

    Dropping the document first made the model answer the follow-up «I asked for
    a DETAILED one!» with «I don't have the source text» while 250K characters of
    attached files stayed in the prompt.

    Returns (trimmed_messages, was_trimmed).
    """
    max_input = input_budget(context_window, reserve_output)
    if count_message_tokens(messages) <= max_input:
        return messages, False

    system = [messages[0]] if messages and messages[0]["role"] == "system" else []
    turns = _split_turns(messages[len(system) :])
    if not turns:
        return messages, False

    def total() -> int:
        return count_message_tokens(system + [m for t in turns for m in t])

    # The latest long user message before the current request.
    protected = None
    for turn in reversed(turns[:-1]):
        if turn[0].get("role") == "user" and _msg_tokens(turn[0]) >= DOC_MIN_TOKENS:
            protected = turn
            break

    # 1. Oldest unprotected turns, never the current request.
    i = 0
    while total() > max_input and i < len(turns) - 1:
        if turns[i] is protected:
            i += 1
            continue
        del turns[i]

    # 2. The attached files block in the system prompt.
    excess = total() - max_input
    if excess > 0 and system:
        shrunk = _shrink_attached_files(system[0], excess)
        if shrunk is not None:
            system = [shrunk]

    # 3. The protected document, if it still does not fit.
    while total() > max_input and len(turns) > 1:
        del turns[0]

    return system + [m for t in turns for m in t], True
