"""Config files for the local edge (Caddy) and the tunnel client (frpc).

Pure functions: settings in, file text out. Values reaching here are already
validated (``AccessSettings.validated``), escaping is a second line of defence.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING


if TYPE_CHECKING:
    from pathlib import Path

    from modules.network.settings import AccessSettings


FRPC_ADMIN_PORT = 7400
CADDY_ADMIN_PORT = 2119  # not 2019: a system Caddy may already sit there


def _toml(value: str) -> str:
    # A JSON string is a valid TOML basic string.
    return json.dumps(value, ensure_ascii=False)


def _caddy_path(path: Path) -> str:
    return '"' + path.as_posix().replace('"', "") + '"'


def render_caddyfile(settings: AccessSettings, storage_dir: Path) -> str:
    """Caddy terminates TLS for every domain and proxies to the orchestrator.

    In relay mode connections arrive from frpc with a PROXY protocol header, so
    Caddy reads the real client address from it and hands it on in X-Forwarded-For.
    """
    lines = [
        "{",
        f"\tadmin 127.0.0.1:{CADDY_ADMIN_PORT}",
        f"\thttp_port {settings.http_port}",
        f"\thttps_port {settings.https_port}",
        f"\tstorage file_system {_caddy_path(storage_dir)}",
    ]
    if settings.acme_email:
        lines.append(f"\temail {settings.acme_email}")
    if settings.mode == "relay":
        lines += [
            f"\tservers :{settings.https_port} {{",
            "\t\tlistener_wrappers {",
            "\t\t\tproxy_protocol {",
            "\t\t\t\tallow 127.0.0.1/32 ::1/128",
            "\t\t\t}",
            "\t\t\ttls",
            "\t\t}",
            "\t}",
        ]
    lines += [
        "}",
        "",
        ", ".join(settings.domains) + " {",
        f"\treverse_proxy 127.0.0.1:{settings.upstream_port} {{",
        # stream chat/SSE answers as they come instead of buffering them
        "\t\tflush_interval -1",
        "\t}",
        "}",
        "",
    ]
    return "\n".join(lines)


def render_frpc(settings: AccessSettings) -> str:
    """frpc: one HTTPS proxy routed by SNI (encrypted end to end) and one HTTP
    proxy for the Let's Encrypt HTTP-01 challenge and the http→https redirect."""
    relay = settings.relay
    domains = "[" + ", ".join(_toml(d) for d in settings.domains) + "]"
    return "\n".join(
        [
            f"serverAddr = {_toml(relay.server_addr)}",
            f"serverPort = {relay.server_port}",
            # proxy names on the relay become "<user>.<name>" — unique per machine
            f"user = {_toml(relay.client_id)}",
            'auth.method = "token"',
            f"auth.token = {_toml(relay.token)}",
            "transport.tls.enable = true",
            # keep retrying while the mobile link is down instead of exiting
            "loginFailExit = false",
            'log.to = "console"',
            'log.level = "info"',
            'webServer.addr = "127.0.0.1"',
            f"webServer.port = {FRPC_ADMIN_PORT}",
            "",
            "[[proxies]]",
            'name = "https"',
            'type = "https"',
            'localIP = "127.0.0.1"',
            f"localPort = {settings.https_port}",
            f"customDomains = {domains}",
            'transport.proxyProtocolVersion = "v2"',
            "",
            "[[proxies]]",
            'name = "http"',
            'type = "http"',
            'localIP = "127.0.0.1"',
            f"localPort = {settings.http_port}",
            f"customDomains = {domains}",
            "",
        ]
    )
