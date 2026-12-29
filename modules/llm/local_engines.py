"""Local LLM engines on the workstation's single GPU (llama.cpp / Strata).

One RTX 3060 holds one engine at a time, so the engine variants are *profiles*
and a provider row (type ``llamacpp`` or ``strata``) names its profile in the
``config`` JSON (``{"local_profile": "strata-text"}``). «Запустить» on the
provider card switches the GPU to that profile: the running engine is stopped,
XTTS is unloaded (text-only profiles) or loaded back (voice profiles), and the
new engine is started. The active profile survives restarts in
``data/local_engine.json``; the orchestrator brings it back up on startup and
skips loading XTTS at all when it is a text-only profile.

Every profile serves the same model (Qwen4-35B-A3B) on the same port :8090 —
the reverse SSH tunnel hands :8090 to prod's web chat — so a local provider is
answered by whichever profile is on the GPU; with no engine up the request fails
to connect and goes to the fallback chain.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import subprocess
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Optional

import httpx


logger = logging.getLogger(__name__)

ENGINE_PORT = 8090
STRATA_MODEL_ID = "qwen4-35b-a3b-ud-iq4_xs"

STATE_FILE = Path(os.getenv("LOCAL_ENGINE_STATE_FILE", "data/local_engine.json"))


def _llm_dir() -> Path:
    return Path(os.getenv("LOCAL_LLM_DIR", str(Path.home() / "llm")))


def _strata_bin() -> Path:
    return Path(os.getenv("STRATA_BIN", str(Path.home() / ".local/bin/strata")))


@dataclass(frozen=True)
class EngineProfile:
    id: str
    title: str
    engine: str  # "llamacpp" | "strata"
    xtts: bool  # True: XTTS stays on the GPU next to the engine
    port: int
    ncmoe: Optional[int] = None  # llama.cpp: MoE layers whose experts stay on the CPU
    mtp: bool = False  # llama.cpp: --spec-type draft-mtp
    vram_reserve_mib: Optional[int] = None  # Strata: VRAM left free for other programs

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.port}/v1"

    @property
    def model(self) -> str:
        return STRATA_MODEL_ID if self.engine == "strata" else "qwen4"


# Measured 2026-12-15 on the RTX 3060 12 GB, Qwen4-35B-A3B UD-IQ4_XS, 64K ctx, 2 slots
# (Strata runs 128K since 2026-12-16: KV past the VRAM-resident cells sits in pinned RAM).
# XTTS (Анна + Марина) holds ~3.8 GB and a synthesis needs headroom on top, so the
# XTTS profiles keep ~1.4 GB free (the original llama.cpp setup: 10.85 GB in use).
# decode tok/s, one request:          XTTS on        text only
#   llama.cpp      (NCMOE 36 | 26)    21-23          27-28
#   llama.cpp MTP  (NCMOE 38 | 28)    28-35 (at 36)  29-41
#   Strata                            34-42          50-60, 8.6K prompt in 6.6 s
# NCMOE 24 and lower does not fit the KV cache next to the model.
PROFILES: dict[str, EngineProfile] = {
    p.id: p
    for p in (
        EngineProfile("llamacpp", "llama.cpp + XTTS", "llamacpp", True, ENGINE_PORT, ncmoe=36),
        EngineProfile(
            "llamacpp-mtp", "llama.cpp MTP + XTTS", "llamacpp", True, ENGINE_PORT, 38, True
        ),
        EngineProfile(
            "strata", "Strata + XTTS", "strata", True, ENGINE_PORT, vram_reserve_mib=1536
        ),
        EngineProfile(
            "llamacpp-text", "llama.cpp, только текст", "llamacpp", False, ENGINE_PORT, 26
        ),
        EngineProfile(
            "llamacpp-mtp-text",
            "llama.cpp MTP, только текст",
            "llamacpp",
            False,
            ENGINE_PORT,
            28,
            True,
        ),
        EngineProfile("strata-text", "Strata, только текст", "strata", False, ENGINE_PORT),
    )
}


def profile_of_provider(provider: dict[str, Any]) -> Optional[EngineProfile]:
    """Profile a provider row launches: ``config.local_profile``, else the
    family default (a bare llamacpp row is the original llama.cpp + XTTS)."""
    ptype = provider.get("provider_type")
    if ptype not in ("llamacpp", "strata"):
        return None
    config = provider.get("config") or {}
    if isinstance(config, str):
        try:
            config = json.loads(config) or {}
        except ValueError:
            config = {}
    pid = config.get("local_profile")
    if pid in PROFILES and PROFILES[pid].engine == ptype:
        return PROFILES[pid]
    return PROFILES["strata-text" if ptype == "strata" else "llamacpp"]


# ---------------------------------------------------------------- state file


def read_state() -> dict[str, Any]:
    try:
        return json.loads(STATE_FILE.read_text())
    except (OSError, ValueError):
        return {}


def _write_state(**fields: Any) -> None:
    state = read_state()
    state.update(fields)
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATE_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=1))
    tmp.replace(STATE_FILE)


def active_profile() -> Optional[EngineProfile]:
    return PROFILES.get(read_state().get("active") or "")


def xtts_wanted() -> bool:
    """Whether XTTS should be on the GPU: False under a text-only profile, or when it was
    switched off by hand (``gpu_free``: «Освободить видеокарту полностью», «Остановить XTTS»)."""
    if read_state().get("gpu_free"):
        return False
    profile = active_profile()
    return profile is None or profile.xtts


# ---------------------------------------------------------------- engine control


def engine_on_port() -> Optional[str]:
    """Which engine answers on :8090 — "strata", "llamacpp" or None."""
    try:
        with httpx.Client(trust_env=False, timeout=3.0) as client:
            resp = client.get(f"http://127.0.0.1:{ENGINE_PORT}/v1/models")
            if resp.status_code != 200:
                return None
            models = resp.json().get("data") or []
    except (httpx.HTTPError, ValueError):
        return None
    return "strata" if any(m.get("owned_by") == "strata" for m in models) else "llamacpp"


def _wait_port_free(port: int, timeout: float = 60.0) -> None:
    import psutil

    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if not any(
            c.laddr and c.laddr.port == port and c.status == psutil.CONN_LISTEN
            for c in psutil.net_connections(kind="tcp")
        ):
            return
        time.sleep(1)


def _stop_llamacpp() -> None:
    """Stop whatever still listens on :8090 (llama-server, or a Strata left behind)."""
    import psutil

    for conn in psutil.net_connections(kind="tcp"):
        if conn.laddr and conn.laddr.port == ENGINE_PORT and conn.status == psutil.CONN_LISTEN:
            if not conn.pid:
                continue
            proc = psutil.Process(conn.pid)
            logger.info("🛑 llama-server pid %s остановлен", conn.pid)
            proc.terminate()
            try:
                proc.wait(timeout=30)
            except psutil.TimeoutExpired:
                proc.kill()
    _wait_port_free(ENGINE_PORT)


def _stop_strata() -> None:
    if not _strata_bin().exists():
        return
    subprocess.run(
        [str(_strata_bin()), "launch", "--stop"], capture_output=True, text=True, timeout=120
    )
    _wait_port_free(ENGINE_PORT)


def _start_llamacpp(profile: EngineProfile) -> None:
    script = _llm_dir() / "start_qwen4.sh"
    if not script.exists():
        raise RuntimeError(f"{script} не найден")
    env = {**os.environ, "NCMOE": str(profile.ncmoe), "MTP": "1" if profile.mtp else ""}
    log = open(_llm_dir() / "server.log", "ab")  # handed to the child, closed here after
    subprocess.Popen(
        [str(script)],
        cwd=str(_llm_dir()),
        env=env,
        stdout=log,
        stderr=subprocess.STDOUT,
        stdin=subprocess.DEVNULL,
        start_new_session=True,  # survives an orchestrator restart
    )
    log.close()
    deadline = time.monotonic() + 300
    while time.monotonic() < deadline:
        if engine_on_port() == "llamacpp":
            return
        time.sleep(2)
    raise RuntimeError("llama-server не ответил за 5 минут (см. ~/llm/server.log)")


def strata_command(profile: EngineProfile) -> list[str]:
    cmd = [
        str(_strata_bin()),
        "launch",
        "--family",
        "qwen4-35b-a3b",
        "--model",
        "UD-IQ4_XS",
        "--model-path",
        str(_llm_dir() / "models/Qwen4-35B-A3B/UD-IQ4_XS"),
        "--context",
        "128k",
        "--parallel",
        "2",
        "--vision",
        "off",
        "--port",
        str(profile.port),
        "--yes",
        "--no-tui",
        "--restart",
    ]
    if profile.vram_reserve_mib:
        cmd += ["--set", f"vram-reserve-mib={profile.vram_reserve_mib}"]
    return cmd


def _start_strata(profile: EngineProfile) -> None:
    if not _strata_bin().exists():
        raise RuntimeError(f"{_strata_bin()} не найден — Strata не установлена")
    proc = subprocess.run(
        strata_command(profile),
        capture_output=True,
        text=True,
        timeout=900,
        stdin=subprocess.DEVNULL,
    )
    if proc.returncode != 0 or engine_on_port() != "strata":
        tail = (proc.stdout + proc.stderr).strip().splitlines()[-5:]
        raise RuntimeError("Strata не запустилась: " + " | ".join(tail))


def engine_up(profile: EngineProfile) -> bool:
    return engine_on_port() == profile.engine


# ---------------------------------------------------------------- manager


class LocalEngineManager:
    """Switches the GPU between profiles; one switch at a time."""

    def __init__(self) -> None:
        self._lock = asyncio.Lock()
        self._task: Optional[asyncio.Task[None]] = None
        self.switching_to: Optional[str] = None
        self.last_error: Optional[str] = None

    def status(self) -> dict[str, Any]:
        active = active_profile()
        engine = engine_on_port()
        return {
            "available": (_llm_dir() / "start_qwen4.sh").exists() or _strata_bin().exists(),
            "active": active.id if active else None,
            "engine": engine,  # what answers on :8090 now
            "running": {"llamacpp": engine == "llamacpp", "strata": engine == "strata"},
            "switching_to": self.switching_to,
            "last_error": self.last_error,
            "profiles": [
                asdict(p) | {"base_url": p.base_url, "model": p.model} for p in PROFILES.values()
            ],
        }

    def request_switch(self, profile_id: str) -> None:
        """Start a switch in the background (a cold start takes 30 s – several minutes)."""
        if profile_id not in PROFILES:
            raise ValueError(f"неизвестный профиль {profile_id}")
        if self._task and not self._task.done():
            raise RuntimeError(f"уже идёт переключение на {self.switching_to}")
        self._task = asyncio.create_task(self.switch(profile_id), name="local-engine-switch")

    async def switch(self, profile_id: str) -> None:
        profile = PROFILES[profile_id]
        async with self._lock:
            self.switching_to = profile_id
            self.last_error = None
            try:
                await self._switch(profile)
                logger.info("✅ Локальный движок: %s", profile.title)
            except Exception as e:
                self.last_error = str(e)
                logger.error("❌ Переключение на %s: %s", profile.title, e)
            finally:
                self.switching_to = None

    async def _switch(self, profile: EngineProfile) -> None:
        from modules.speech.startup import load_xtts, unload_xtts

        # The GPU is shared: stop every engine first, then fix XTTS, then start.
        await asyncio.to_thread(_stop_strata)
        await asyncio.to_thread(_stop_llamacpp)
        _write_state(active=profile.id, switched_at=time.time(), gpu_free=False)
        if profile.xtts:
            await load_xtts()
        else:
            await unload_xtts()
        if profile.engine == "strata":
            await asyncio.to_thread(_start_strata, profile)
        else:
            await asyncio.to_thread(_start_llamacpp, profile)

    async def ensure_active(self) -> None:
        """Startup: bring the saved profile's engine up if it is down."""
        profile = active_profile()
        if profile is None or await asyncio.to_thread(engine_up, profile):
            return
        logger.info("🔁 Поднимаю локальный движок после старта: %s", profile.title)
        await self.switch(profile.id)

    async def stop(self, free_gpu: bool = False) -> None:
        """Stop every local engine. XTTS comes back, unless ``free_gpu``: then XTTS and
        vLLM leave the GPU too, and XTTS stays off until a voice profile is started."""
        from modules.speech.startup import load_xtts, unload_xtts

        async with self._lock:
            await asyncio.to_thread(_stop_strata)
            await asyncio.to_thread(_stop_llamacpp)
            _write_state(active=None, gpu_free=free_gpu)
            if not free_gpu:
                await load_xtts()
                return
            await unload_xtts()
            from service_manager import get_service_manager

            result = await get_service_manager().stop_service("vllm")
            if result.get("status") != "ok":
                raise RuntimeError(result.get("message") or "vLLM не остановлена")

    async def set_xtts(self, on: bool) -> None:
        """Load / unload both XTTS voices by hand; the choice survives a restart."""
        from app.dependencies import get_container
        from modules.speech.startup import load_xtts, unload_xtts

        if self._lock.locked():
            raise RuntimeError("Видеокарта сейчас переключается, повторите через минуту")
        async with self._lock:
            if not on:
                await unload_xtts()
                _write_state(gpu_free=True)
                return
            profile = active_profile()
            if profile and not profile.xtts:
                raise RuntimeError(
                    f"Видеокарту целиком занимает «{profile.title}». Остановите эту модель "
                    "или запустите профиль с XTTS на странице LLM"
                )
            await load_xtts()
            container = get_container()
            if not (container.anna_voice_service or container.voice_service):
                raise RuntimeError(
                    "XTTS не загрузилась: возможно, не хватило видеопамяти (см. лог orchestrator)"
                )
            _write_state(gpu_free=False)


local_engine_manager = LocalEngineManager()
