"""Find or download the two helper binaries: Caddy (local TLS edge) and frpc (tunnel).

Both ship as single static binaries for Linux, Windows and macOS on GitHub
releases. A download is verified against the release's checksum file before
anything is written next to the project; only the binary itself is extracted
from the archive (never a path taken from it).
"""

from __future__ import annotations

import hashlib
import io
import logging
import platform
import re
import shutil
import stat
import tarfile
import zipfile
from dataclasses import dataclass
from pathlib import Path

import httpx


logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parents[2]
BIN_DIR = BASE_DIR / "data" / "network" / "bin"


@dataclass(frozen=True)
class Tool:
    name: str  # binary name without extension
    repo: str  # GitHub owner/repo
    os_names: dict[str, str]  # platform.system().lower() → name in the asset
    arch_names: dict[str, str]  # normalized machine → name in the asset


_ARCH_FRP = {"amd64": "amd64", "arm64": "arm64", "armv7": "arm"}
_ARCH_CADDY = {"amd64": "amd64", "arm64": "arm64", "armv7": "armv7"}

TOOLS: dict[str, Tool] = {
    "caddy": Tool(
        name="caddy",
        repo="caddyserver/caddy",
        os_names={"linux": "linux", "windows": "windows", "darwin": "mac"},
        arch_names=_ARCH_CADDY,
    ),
    "frpc": Tool(
        name="frpc",
        repo="fatedier/frp",
        os_names={"linux": "linux", "windows": "windows", "darwin": "darwin"},
        arch_names=_ARCH_FRP,
    ),
}


class BinaryError(RuntimeError):
    """Download or install failed; the message is shown to the admin."""


def current_platform() -> tuple[str, str]:
    """(os, arch) of this machine: os in linux/windows/darwin, arch in amd64/arm64/armv7."""
    system = platform.system().lower()
    machine = platform.machine().lower()
    arch = {
        "x86_64": "amd64",
        "amd64": "amd64",
        "aarch64": "arm64",
        "arm64": "arm64",
        "armv7l": "armv7",
        "armv7": "armv7",
    }.get(machine, machine)
    return system, arch


def exe_name(tool: str, system: str | None = None) -> str:
    system = system or current_platform()[0]
    return tool + (".exe" if system == "windows" else "")


def find_binary(tool: str) -> str | None:
    """Our downloaded copy first (known version, no clash with a system service), then PATH."""
    local = BIN_DIR / exe_name(tool)
    if local.is_file():
        return str(local)
    return shutil.which(tool)


def asset_pattern(tool: str, system: str, arch: str) -> re.Pattern[str]:
    """Regex for the release asset of ``tool`` built for this os/arch."""
    spec = TOOLS[tool]
    os_name = spec.os_names.get(system)
    arch_name = spec.arch_names.get(arch)
    if not os_name or not arch_name:
        raise BinaryError(f"{tool}: нет готовой сборки для {system}/{arch}")
    prefix = "frp" if tool == "frpc" else "caddy"
    ext = r"\.zip" if system == "windows" else r"\.tar\.gz"
    return re.compile(rf"^{prefix}_[\d.]+_{os_name}_{arch_name}{ext}$")


def pick_assets(tool: str, assets: list[dict], system: str, arch: str) -> tuple[dict, dict]:
    """(archive, checksums) assets from a GitHub release's asset list."""
    pattern = asset_pattern(tool, system, arch)
    archive = next((a for a in assets if pattern.match(a.get("name", ""))), None)
    # caddy also ships checksums.txt.sig / .pem next to it — take the list itself
    checksums = next((a for a in assets if a.get("name", "").endswith("checksums.txt")), None)
    if archive is None:
        raise BinaryError(f"{tool}: в релизе нет файла для {system}/{arch}")
    if checksums is None:
        raise BinaryError(f"{tool}: в релизе нет файла контрольных сумм — не ставлю непроверенное")
    return archive, checksums


def expected_digest(checksums_text: str, filename: str) -> str:
    """Hex digest for ``filename`` from a ``<hex>  <name>`` checksum list."""
    for line in checksums_text.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[-1].lstrip("*") == filename:
            return parts[0].lower()
    raise BinaryError(f"{filename}: нет в списке контрольных сумм")


def verify_digest(data: bytes, digest: str) -> None:
    algo = {64: hashlib.sha256, 128: hashlib.sha512}.get(len(digest))
    if algo is None:
        raise BinaryError("Неизвестный формат контрольной суммы")
    if algo(data).hexdigest() != digest:
        raise BinaryError("Контрольная сумма не совпала — файл повреждён или подменён")


def extract_binary(archive: bytes, archive_name: str, binary: str) -> bytes:
    """Bytes of the member whose base name is ``binary``; nothing else is unpacked."""
    if archive_name.endswith(".zip"):
        with zipfile.ZipFile(io.BytesIO(archive)) as zf:
            for info in zf.infolist():
                if not info.is_dir() and Path(info.filename).name == binary:
                    return zf.read(info)
    else:
        with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as tf:
            for member in tf.getmembers():
                if member.isfile() and Path(member.name).name == binary:
                    fileobj = tf.extractfile(member)
                    if fileobj is not None:
                        return fileobj.read()
    raise BinaryError(f"В архиве {archive_name} нет {binary}")


async def install(tool: str) -> dict:
    """Download the latest release of ``tool`` for this machine into ``BIN_DIR``."""
    system, arch = current_platform()
    spec = TOOLS[tool]
    binary = exe_name(tool, system)
    # External download: the process-wide proxy (if any) is welcome here.
    async with httpx.AsyncClient(timeout=120, follow_redirects=True) as client:
        try:
            resp = await client.get(
                f"https://api.github.com/repos/{spec.repo}/releases/latest",
                headers={"Accept": "application/vnd.github+json"},
            )
            resp.raise_for_status()
            release = resp.json()
            archive_asset, sums_asset = pick_assets(tool, release.get("assets", []), system, arch)
            sums = await client.get(sums_asset["browser_download_url"])
            sums.raise_for_status()
            digest = expected_digest(sums.text, archive_asset["name"])
            archive = await client.get(archive_asset["browser_download_url"])
            archive.raise_for_status()
        except httpx.HTTPError as exc:
            raise BinaryError(f"{tool}: не удалось скачать с GitHub ({exc})") from exc

    verify_digest(archive.content, digest)
    data = extract_binary(archive.content, archive_asset["name"], binary)

    BIN_DIR.mkdir(parents=True, exist_ok=True)
    target = BIN_DIR / binary
    tmp = target.with_suffix(target.suffix + ".tmp")
    tmp.write_bytes(data)
    if system != "windows":
        tmp.chmod(tmp.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    tmp.replace(target)
    version = release.get("tag_name", "")
    logger.info("network: installed %s %s → %s", tool, version, target)
    return {"tool": tool, "version": version, "path": str(target)}
