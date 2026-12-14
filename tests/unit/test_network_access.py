"""Internet access (Caddy + frpc): settings, rendered configs, release assets, watchdog."""

import hashlib
import io
import tarfile
import zipfile
from pathlib import Path

import pytest

from modules.network import binaries
from modules.network.render import render_caddyfile, render_frpc
from modules.network.settings import SECRET_MASK, AccessSettings, SettingsError


def _relay(**over):
    data = {
        "mode": "relay",
        "domains": ["Home.Example.com", "https://home.example.com/", "секретарь.рф"],
        "acme_email": "ops@example.com",
        "relay": {"server_addr": "203.0.113.7", "token": "t" * 32, "client_id": "Office-PC"},
    }
    data.update(over)
    return AccessSettings.from_dict(data)


# ── settings ───────────────────────────────────────────────────────────


def test_domains_normalized_deduplicated_and_punycoded():
    s = _relay().validated()
    assert s.domains == ["home.example.com", "xn--80ajat4acbm6g.xn--p1ai"]
    assert s.relay.client_id == "office-pc"


@pytest.mark.parametrize("bad", ["localhost", "a..b.com", "-x.com", "x.c", "x .com", "x.com;evil"])
def test_bad_domain_rejected(bad):
    with pytest.raises(SettingsError):
        _relay(domains=[bad]).validated()


def test_relay_needs_address_and_long_token():
    with pytest.raises(SettingsError):
        _relay(relay={"server_addr": "", "token": "t" * 32}).validated()
    with pytest.raises(SettingsError):
        _relay(relay={"server_addr": "203.0.113.7", "token": "short"}).validated()
    with pytest.raises(SettingsError):
        _relay(relay={"server_addr": "https://relay/x", "token": "t" * 32}).validated()


def test_direct_mode_ignores_relay_fields():
    s = AccessSettings.from_dict({"mode": "direct", "domains": ["a.example.com"]}).validated()
    assert s.mode == "direct"


def test_on_without_domain_rejected_off_allowed():
    with pytest.raises(SettingsError):
        AccessSettings.from_dict({"mode": "direct"}).validated()
    assert AccessSettings.from_dict({"mode": "off"}).validated().mode == "off"


def test_ports_must_differ():
    with pytest.raises(SettingsError):
        _relay(https_port=8002).validated()


def test_token_masked_and_kept_on_masked_save():
    stored = _relay().validated()
    public = stored.public_dict()
    assert public["relay"]["token"] == SECRET_MASK
    assert "t" * 32 not in str(public)
    form = dict(public, mode="relay")
    assert stored.merged_with(form).relay.token == "t" * 32
    form["relay"] = dict(public["relay"], token="")
    assert stored.merged_with(form).relay.token == "t" * 32
    form["relay"] = dict(public["relay"], token="n" * 20)
    assert stored.merged_with(form).relay.token == "n" * 20


def test_unknown_stored_keys_ignored():
    s = AccessSettings.from_dict({"mode": "off", "legacy": 1, "relay": {"old": 2}})
    assert s.mode == "off"


# ── rendered configs ───────────────────────────────────────────────────


def test_caddyfile_relay_reads_proxy_protocol(tmp_path):
    text = render_caddyfile(_relay().validated(), tmp_path / "caddy data")
    assert "home.example.com, xn--80ajat4acbm6g.xn--p1ai {" in text
    assert "reverse_proxy 127.0.0.1:8002" in text
    assert "proxy_protocol" in text and "https_port 18443" in text
    assert "email ops@example.com" in text
    assert f'storage file_system "{(tmp_path / "caddy data").as_posix()}"' in text
    assert "admin 127.0.0.1:2119" in text


def test_caddyfile_direct_has_no_proxy_protocol(tmp_path):
    s = AccessSettings.from_dict({"mode": "direct", "domains": ["a.example.com"]}).validated()
    text = render_caddyfile(s, tmp_path)
    assert "proxy_protocol" not in text
    assert "email" not in text


def test_frpc_routes_by_sni_and_passes_real_ip():
    text = render_frpc(_relay().validated())
    assert 'serverAddr = "203.0.113.7"' in text
    assert 'user = "office-pc"' in text
    assert f'auth.token = "{"t" * 32}"' in text
    assert 'type = "https"' in text and 'type = "http"' in text
    assert 'customDomains = ["home.example.com", "xn--80ajat4acbm6g.xn--p1ai"]' in text
    assert 'transport.proxyProtocolVersion = "v2"' in text
    assert "loginFailExit = false" in text
    assert 'webServer.addr = "127.0.0.1"' in text


# ── release assets ─────────────────────────────────────────────────────

FRP_ASSETS = [
    {"name": "frp_0.72.1_linux_amd64.tar.gz"},
    {"name": "frp_0.72.1_linux_arm64.tar.gz"},
    {"name": "frp_0.72.1_windows_amd64.zip"},
    {"name": "frp_0.72.1_darwin_arm64.tar.gz"},
    {"name": "frp_sha256_checksums.txt"},
]
CADDY_ASSETS = [
    {"name": "caddy_2.11.9_checksums.txt.pem"},
    {"name": "caddy_2.11.9_checksums.txt"},
    {"name": "caddy_2.11.9_linux_amd64.deb"},
    {"name": "caddy_2.11.9_linux_amd64.tar.gz.sig"},
    {"name": "caddy_2.11.9_linux_amd64.tar.gz"},
    {"name": "caddy_2.11.9_mac_arm64.tar.gz"},
    {"name": "caddy_2.11.9_windows_amd64.zip"},
]


@pytest.mark.parametrize(
    "tool,assets,system,arch,expected",
    [
        ("frpc", FRP_ASSETS, "linux", "amd64", "frp_0.72.1_linux_amd64.tar.gz"),
        ("frpc", FRP_ASSETS, "windows", "amd64", "frp_0.72.1_windows_amd64.zip"),
        ("frpc", FRP_ASSETS, "darwin", "arm64", "frp_0.72.1_darwin_arm64.tar.gz"),
        ("caddy", CADDY_ASSETS, "linux", "amd64", "caddy_2.11.9_linux_amd64.tar.gz"),
        ("caddy", CADDY_ASSETS, "windows", "amd64", "caddy_2.11.9_windows_amd64.zip"),
        ("caddy", CADDY_ASSETS, "darwin", "arm64", "caddy_2.11.9_mac_arm64.tar.gz"),
    ],
)
def test_pick_assets_per_platform(tool, assets, system, arch, expected):
    archive, sums = binaries.pick_assets(tool, assets, system, arch)
    assert archive["name"] == expected
    assert sums["name"].endswith("checksums.txt")


def test_unsupported_platform_rejected():
    with pytest.raises(binaries.BinaryError):
        binaries.pick_assets("frpc", FRP_ASSETS, "plan9", "amd64")


def test_digest_checked_sha256_and_sha512():
    data = b"payload"
    for algo in (hashlib.sha256, hashlib.sha512):
        digest = algo(data).hexdigest()
        sums = f"{digest}  pkg.tar.gz\n{'0' * len(digest)}  other.tar.gz\n"
        binaries.verify_digest(data, binaries.expected_digest(sums, "pkg.tar.gz"))
        with pytest.raises(binaries.BinaryError):
            binaries.verify_digest(b"tampered", digest)
    with pytest.raises(binaries.BinaryError):
        binaries.expected_digest("abc  else.zip", "pkg.tar.gz")


def test_extract_only_the_binary_from_tar_and_zip():
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tf:
        for name, body in [("../../evil", b"x"), ("frp_1_linux_amd64/frpc", b"BIN")]:
            info = tarfile.TarInfo(name)
            info.size = len(body)
            tf.addfile(info, io.BytesIO(body))
    assert binaries.extract_binary(buf.getvalue(), "a.tar.gz", "frpc") == b"BIN"

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("README.md", "x")
        zf.writestr("caddy.exe", b"EXE")
    assert binaries.extract_binary(buf.getvalue(), "a.zip", "caddy.exe") == b"EXE"
    with pytest.raises(binaries.BinaryError):
        binaries.extract_binary(buf.getvalue(), "a.zip", "frpc.exe")


def test_find_binary_prefers_local_copy(tmp_path, monkeypatch):
    monkeypatch.setattr(binaries, "BIN_DIR", tmp_path)
    monkeypatch.setattr(binaries.shutil, "which", lambda _: "/usr/bin/caddy")
    assert binaries.find_binary("caddy") == "/usr/bin/caddy"
    (tmp_path / binaries.exe_name("caddy")).write_bytes(b"")
    assert binaries.find_binary("caddy") == str(tmp_path / binaries.exe_name("caddy"))


# ── manager ────────────────────────────────────────────────────────────


async def test_apply_off_starts_nothing():
    from modules.network.manager import AccessManager

    mgr = AccessManager()
    assert await mgr.apply(AccessSettings()) == {}
    assert mgr.last_error is None


async def test_apply_without_binaries_reports_error(monkeypatch):
    from modules.network import manager as m

    monkeypatch.setattr(m.binaries, "find_binary", lambda _: None)
    mgr = m.AccessManager()
    await mgr.apply(_relay().validated())
    assert "Caddy не установлен" in (mgr.last_error or "")


async def test_watchdog_restarts_dead_process_and_gives_up(monkeypatch, tmp_path):
    from modules.network import manager as m

    monkeypatch.setattr(m, "WORK_DIR", tmp_path)
    monkeypatch.setattr(m, "LOG_DIR", tmp_path)

    class Dead:
        pid = 1

        def poll(self):
            return 1

    proc = m._Proc("frpc", ["frpc"])
    proc.process = Dead()
    starts = []
    monkeypatch.setattr(proc, "start", lambda: starts.append(1))
    mgr = m.AccessManager()
    mgr._procs["frpc"] = proc

    await mgr.watchdog()
    assert starts == [1] and proc.restarts == 1 and proc.last_exit == 1

    proc.restarts = m.MAX_RESTARTS
    await mgr.watchdog()
    assert starts == [1]
    assert "перезапуск остановлен" in mgr.last_error


def test_proc_tail_reads_last_lines(tmp_path, monkeypatch):
    from modules.network import manager as m

    monkeypatch.setattr(m, "LOG_DIR", tmp_path)
    proc = m._Proc("caddy", ["caddy"])
    Path(proc.log_path).write_text("\n".join(f"line {i}" for i in range(50)), encoding="utf-8")
    assert proc.tail(2) == "line 48\nline 49"
