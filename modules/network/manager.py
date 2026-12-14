"""Runs and watches the local edge (Caddy) and the tunnel client (frpc).

``AccessManager`` is the only owner of both processes: ``apply()`` (re)starts
them from the saved settings, the ``network-access-watchdog`` task restarts a
crashed one, ``stop_all()`` runs on shutdown. Works the same on Linux, Windows
and macOS — plain ``subprocess.Popen`` and ``psutil``, no shell.
"""

from __future__ import annotations

import asyncio
import logging
import os
import socket
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import httpx

from modules.network import binaries
from modules.network.render import FRPC_ADMIN_PORT, render_caddyfile, render_frpc
from modules.network.settings import CONFIG_KEY, AccessSettings, SettingsError


logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parents[2]
WORK_DIR = BASE_DIR / "data" / "network"
LOG_DIR = BASE_DIR / "logs"

_PROXY_ENV = ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy")
# After this many restarts in a row the watchdog stops trying until the next apply().
MAX_RESTARTS = 20
STABLE_AFTER = 600  # seconds of uptime that reset the restart counter


class _Proc:
    """One supervised helper process with its log file and pid file."""

    def __init__(self, name: str, cmd: list[str]) -> None:
        self.name = name
        self.cmd = cmd
        self.log_path = LOG_DIR / f"network-{name}.log"
        self.pid_path = WORK_DIR / f"{name}.pid"
        self.process: subprocess.Popen | None = None
        self.started_at: float | None = None
        self.restarts = 0
        self.last_exit: int | None = None

    @property
    def alive(self) -> bool:
        return self.process is not None and self.process.poll() is None

    def kill_orphan(self) -> None:
        """A copy left running by a crashed orchestrator would hold our ports."""
        try:
            pid = int(self.pid_path.read_text().strip())
        except (OSError, ValueError):
            return
        try:
            import psutil
        except ImportError:
            return
        try:
            proc = psutil.Process(pid)
            if self.name in proc.name().lower():
                logger.warning("network: stopping orphaned %s (pid %s)", self.name, pid)
                proc.terminate()
                proc.wait(timeout=5)
        except psutil.TimeoutExpired:
            proc.kill()
        except psutil.Error:
            pass
        self.pid_path.unlink(missing_ok=True)

    def start(self) -> None:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        env = {k: v for k, v in os.environ.items() if k not in _PROXY_ENV}
        kwargs: dict[str, Any] = {}
        if sys.platform == "win32":
            kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP | getattr(
                subprocess, "CREATE_NO_WINDOW", 0
            )
        else:
            kwargs["start_new_session"] = True
        with open(self.log_path, "a", encoding="utf-8") as log:
            log.write(f"\n=== {time.strftime('%Y-%m-%d %H:%M:%S')} start: {self.cmd[0]}\n")
            log.flush()
            self.process = subprocess.Popen(
                self.cmd,
                cwd=str(WORK_DIR),
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=subprocess.STDOUT,
                **kwargs,
            )
        self.started_at = time.time()
        self.pid_path.write_text(str(self.process.pid))
        logger.info("network: %s started (pid %s)", self.name, self.process.pid)

    async def stop(self) -> None:
        proc = self.process
        if proc is not None and proc.poll() is None:
            proc.terminate()
            try:
                await asyncio.to_thread(proc.wait, 5)
            except subprocess.TimeoutExpired:
                proc.kill()
                await asyncio.to_thread(proc.wait, 3)
            logger.info("network: %s stopped", self.name)
        self.process = None
        self.started_at = None
        self.pid_path.unlink(missing_ok=True)

    def tail(self, lines: int = 15) -> str:
        try:
            with open(self.log_path, "rb") as fh:
                fh.seek(0, os.SEEK_END)
                fh.seek(max(0, fh.tell() - 8192))
                text = fh.read().decode("utf-8", errors="replace")
        except OSError:
            return ""
        return "\n".join(text.splitlines()[-lines:])

    def status(self) -> dict[str, Any]:
        running = self.alive
        data: dict[str, Any] = {
            "running": running,
            "pid": self.process.pid if running and self.process else None,
            "uptime_seconds": int(time.time() - self.started_at)
            if running and self.started_at
            else None,
            "restarts": self.restarts,
            "last_exit": self.last_exit,
            "log_file": str(self.log_path),
        }
        if not running:
            data["log_tail"] = self.tail()
        return data


class AccessManager:
    def __init__(self) -> None:
        self.settings = AccessSettings()
        self._procs: dict[str, _Proc] = {}
        self._lock = asyncio.Lock()
        self.last_error: str | None = None

    # ── settings ───────────────────────────────────────────────────────

    async def load(self) -> AccessSettings:
        from modules.core.service import config_service

        raw = await config_service.get(CONFIG_KEY)
        self.settings = AccessSettings.from_dict(raw if isinstance(raw, dict) else None)
        return self.settings

    async def save(self, settings: AccessSettings) -> None:
        from modules.core.service import config_service

        await config_service.set(CONFIG_KEY, settings.to_dict())
        self.settings = settings

    # ── lifecycle ──────────────────────────────────────────────────────

    def _expected(self, settings: AccessSettings) -> dict[str, list[str]]:
        """Process name → command line, for what the mode needs."""
        if settings.mode == "off":
            return {}
        caddy = binaries.find_binary("caddy")
        if not caddy:
            raise SettingsError("Caddy не установлен — нажмите «Установить компоненты»")
        cmds = {
            "caddy": [
                caddy,
                "run",
                "--config",
                str(WORK_DIR / "Caddyfile"),
                "--adapter",
                "caddyfile",
            ]
        }
        if settings.mode == "relay":
            frpc = binaries.find_binary("frpc")
            if not frpc:
                raise SettingsError("frpc не установлен — нажмите «Установить компоненты»")
            cmds["frpc"] = [frpc, "-c", str(WORK_DIR / "frpc.toml")]
        return cmds

    def _write_configs(self, settings: AccessSettings) -> None:
        WORK_DIR.mkdir(parents=True, exist_ok=True)
        (WORK_DIR / "Caddyfile").write_text(
            render_caddyfile(settings, WORK_DIR / "caddy-data"), encoding="utf-8"
        )
        frpc_conf = WORK_DIR / "frpc.toml"
        if settings.mode == "relay":
            frpc_conf.write_text(render_frpc(settings), encoding="utf-8")
            if sys.platform != "win32":
                frpc_conf.chmod(0o600)  # holds the relay token
        else:
            frpc_conf.unlink(missing_ok=True)

    async def _validate_caddy(self, caddy_cmd: list[str]) -> None:
        cmd = [caddy_cmd[0], "validate", "--config", str(WORK_DIR / "Caddyfile")]
        cmd += ["--adapter", "caddyfile"]
        result = await asyncio.to_thread(
            subprocess.run, cmd, capture_output=True, text=True, timeout=60, cwd=str(WORK_DIR)
        )
        if result.returncode != 0:
            tail = "\n".join((result.stderr or result.stdout).strip().splitlines()[-5:])
            raise SettingsError(f"Caddy отклонил конфиг:\n{tail}")

    async def apply(self, settings: AccessSettings | None = None) -> dict[str, Any]:
        """Stop what runs, then start what the (new) settings need."""
        async with self._lock:
            if settings is not None:
                self.settings = settings
            await self._stop_locked()
            self.last_error = None
            try:
                cmds = self._expected(self.settings)
                if not cmds:
                    return self.process_status()
                self._write_configs(self.settings)
                await self._validate_caddy(cmds["caddy"])
                for name, cmd in cmds.items():
                    proc = _Proc(name, cmd)
                    proc.kill_orphan()
                    proc.start()
                    self._procs[name] = proc
                await asyncio.sleep(2)
                dead = [p for p in self._procs.values() if not p.alive]
                if dead:
                    self.last_error = "; ".join(
                        f"{p.name} завершился сразу после запуска:\n{p.tail(8)}" for p in dead
                    )
            except (SettingsError, OSError, subprocess.SubprocessError) as exc:
                self.last_error = str(exc)
                logger.error("network: apply failed: %s", exc)
            return self.process_status()

    async def _stop_locked(self) -> None:
        for proc in list(self._procs.values()):
            await proc.stop()
        self._procs.clear()

    async def stop_all(self) -> None:
        async with self._lock:
            await self._stop_locked()

    async def watchdog(self) -> None:
        """Restart a helper that died (TaskRegistry, every 30 s)."""
        if self._lock.locked():
            return
        async with self._lock:
            for proc in self._procs.values():
                if proc.alive:
                    continue
                if proc.process is not None:
                    proc.last_exit = proc.process.poll()
                if proc.started_at and time.time() - proc.started_at > STABLE_AFTER:
                    proc.restarts = 0  # it ran fine for a while: a fresh failure, not a loop
                if proc.restarts >= MAX_RESTARTS:
                    self.last_error = (
                        f"{proc.name} падает раз за разом — перезапуск остановлен, "
                        f"см. лог:\n{proc.tail(8)}"
                    )
                    continue
                proc.restarts += 1
                logger.warning(
                    "network: %s exited (%s), restart #%s", proc.name, proc.last_exit, proc.restarts
                )
                try:
                    proc.start()
                except OSError as exc:
                    self.last_error = f"{proc.name}: {exc}"

    async def install(self, tools: list[str]) -> list[dict[str, Any]]:
        """Download helpers; a running copy is stopped first (Windows locks the .exe)."""
        async with self._lock:
            restart = bool(self._procs)
            await self._stop_locked()
        results = [await binaries.install(tool) for tool in tools]
        if restart:
            await self.apply()
        return results

    # ── status and checks ──────────────────────────────────────────────

    def process_status(self) -> dict[str, Any]:
        return {name: proc.status() for name, proc in self._procs.items()}

    async def status(self) -> dict[str, Any]:
        system, arch = binaries.current_platform()
        data: dict[str, Any] = {
            "settings": self.settings.public_dict(),
            "platform": {"os": system, "arch": arch},
            "binaries": {tool: binaries.find_binary(tool) for tool in binaries.TOOLS},
            "processes": self.process_status(),
            "last_error": self.last_error,
            "lan_ip": lan_ip(),
            "tunnel": None,
        }
        if "frpc" in self._procs and self._procs["frpc"].alive:
            data["tunnel"] = await frpc_proxies()
        return data

    async def check(self) -> dict[str, Any]:
        """Does each domain point where it should, and does it answer over HTTPS?"""
        s = self.settings
        if s.mode == "off":
            return {"mode": "off", "domains": []}
        if s.mode == "relay":
            expected = await resolve(s.relay.server_addr)
            target = s.relay.server_addr
        else:
            ip = await public_ip()
            expected = [ip] if ip else []
            target = ip or "?"
        results = []
        for domain in s.domains:
            resolved = await resolve(domain)
            results.append(
                {
                    "domain": domain,
                    "resolved": resolved,
                    "dns_ok": bool(set(resolved) & set(expected)),
                    "https": await probe_https(domain),
                }
            )
        return {"mode": s.mode, "expected_ip": expected, "target": target, "domains": results}


# ── helpers (module level so tests can patch them) ─────────────────────


def lan_ip() -> str | None:
    """The address this machine uses on its LAN — what the router must forward to.
    UDP connect sends no packet; it only picks the outgoing interface."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("192.0.2.1", 9))
            return str(sock.getsockname()[0])
    except OSError:
        return None


async def resolve(host: str) -> list[str]:
    try:
        infos = await asyncio.to_thread(socket.getaddrinfo, host, 443, 0, socket.SOCK_STREAM)
    except OSError:
        return []
    return sorted({str(info[4][0]) for info in infos})


async def public_ip() -> str | None:
    """Our egress address. No proxy: the answer must be this line's own IP."""
    try:
        async with httpx.AsyncClient(timeout=10, trust_env=False) as client:
            resp = await client.get("https://api.ipify.org")
            resp.raise_for_status()
            return resp.text.strip()
    except httpx.HTTPError:
        return None


async def probe_https(domain: str) -> dict[str, Any]:
    try:
        async with httpx.AsyncClient(timeout=15, trust_env=False) as client:
            resp = await client.get(f"https://{domain}/health")
        return {"ok": resp.status_code < 500, "status": resp.status_code}
    except httpx.HTTPError as exc:
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"[:300]}


async def frpc_proxies() -> list[dict[str, Any]] | None:
    """Proxy states from frpc's local admin API (127.0.0.1 only)."""
    try:
        async with httpx.AsyncClient(timeout=3, trust_env=False) as client:
            resp = await client.get(f"http://127.0.0.1:{FRPC_ADMIN_PORT}/api/status")
            resp.raise_for_status()
            data = resp.json()
    except (httpx.HTTPError, ValueError):
        return None
    out = []
    for items in data.values() if isinstance(data, dict) else []:
        for item in items or []:
            out.append(
                {
                    "name": item.get("name"),
                    "type": item.get("type"),
                    "status": item.get("status"),
                    "error": item.get("err") or None,
                }
            )
    return out


access_manager = AccessManager()
