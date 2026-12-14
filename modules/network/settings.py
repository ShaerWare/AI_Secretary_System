"""Settings of internet access to a self-hosted secretary.

Three modes:

* ``off``    — nothing is started; the secretary is reachable only on the LAN.
* ``direct`` — the machine has a static public IP: the router forwards TCP 443/80
  to the local Caddy ports, Caddy terminates TLS and proxies to the orchestrator.
* ``relay``  — no public IP (mobile internet, CGNAT): ``frpc`` keeps an outgoing
  tunnel to our own relay (``frps`` on any cheap VPS). The relay routes by SNI and
  never decrypts: the certificate and its key live only on this machine.

Stored as one JSON value under the config key ``network.access``.
"""

from __future__ import annotations

import re
import socket
from dataclasses import asdict, dataclass, field
from typing import Any


CONFIG_KEY = "network.access"
MODES = ("off", "direct", "relay")
SECRET_MASK = "••••••••"

_LABEL = re.compile(r"^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$")
_TLD = re.compile(r"^(xn--[a-z0-9-]{1,59}|[a-z]{2,63})$")
_EMAIL = re.compile(r"^[^@\s\"{}]+@[^@\s\"{}]+\.[^@\s\"{}]+$")
_CLIENT_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,31}$")
_TOKEN = re.compile(r"^[\x21-\x7e]{16,256}$")


class SettingsError(ValueError):
    """Invalid access settings; the message is shown to the admin as is."""


def normalize_domain(raw: str) -> str:
    """Lower-case a domain, punycode an IDN one (ai-секретарь.рф) and check its shape."""
    value = raw.strip().rstrip(".").lower()
    if value.startswith(("http://", "https://")):
        value = value.split("://", 1)[1].split("/", 1)[0]
    try:
        value = value.encode("idna").decode("ascii")
    except UnicodeError as exc:
        raise SettingsError(f"Некорректный домен: {raw}") from exc
    labels = value.split(".")
    if (
        len(value) > 253
        or len(labels) < 2
        or not all(_LABEL.match(label) for label in labels)
        or not _TLD.match(labels[-1])
    ):
        raise SettingsError(f"Некорректный домен: {raw}")
    return value


def default_client_id() -> str:
    """A relay-unique name for this machine: its host name, cut to what frp accepts."""
    host = re.sub(r"[^a-z0-9-]+", "-", socket.gethostname().lower()).strip("-")
    return (host or "secretary")[:32]


@dataclass
class RelaySettings:
    """Where the relay is and how this machine logs in to it."""

    server_addr: str = ""
    server_port: int = 7000
    token: str = ""
    client_id: str = field(default_factory=default_client_id)


@dataclass
class AccessSettings:
    mode: str = "off"
    domains: list[str] = field(default_factory=list)
    acme_email: str = ""
    upstream_port: int = 8002  # the orchestrator
    https_port: int = 18443  # local Caddy; the router (direct) or frpc (relay) feeds it
    http_port: int = 18080
    relay: RelaySettings = field(default_factory=RelaySettings)

    # ── (de)serialization ──────────────────────────────────────────────

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> AccessSettings:
        data = dict(data or {})
        relay = RelaySettings(**_known(RelaySettings, data.pop("relay", None) or {}))
        return cls(relay=relay, **_known(cls, data))

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def public_dict(self) -> dict[str, Any]:
        """What the admin panel sees: the relay token is replaced by a mask."""
        data = self.to_dict()
        data["relay"]["token"] = SECRET_MASK if self.relay.token else ""
        return data

    def merged_with(self, incoming: dict[str, Any]) -> AccessSettings:
        """Apply a form from the admin panel; a masked or empty token keeps the stored one."""
        data = self.to_dict()
        relay_in = dict(incoming.get("relay") or {})
        if relay_in.get("token") in (None, "", SECRET_MASK):
            relay_in["token"] = self.relay.token
        data["relay"].update(relay_in)
        data.update({k: v for k, v in incoming.items() if k != "relay"})
        return AccessSettings.from_dict(data)

    # ── validation ─────────────────────────────────────────────────────

    def validated(self) -> AccessSettings:
        """Return a normalized copy or raise ``SettingsError``."""
        if self.mode not in MODES:
            raise SettingsError(f"Неизвестный режим: {self.mode}")
        domains: list[str] = []
        for raw in self.domains:
            if raw and raw.strip():
                domain = normalize_domain(raw)
                if domain not in domains:
                    domains.append(domain)
        email = self.acme_email.strip()
        if email and not _EMAIL.match(email):
            raise SettingsError("Некорректный e-mail для Let's Encrypt")
        ports = (self.upstream_port, self.https_port, self.http_port)
        if any(not 1 <= int(p) <= 65535 for p in ports) or len(set(ports)) != 3:
            raise SettingsError("Порты должны быть разными и в диапазоне 1–65535")

        relay = RelaySettings(
            server_addr=self.relay.server_addr.strip(),
            server_port=int(self.relay.server_port),
            token=self.relay.token.strip(),
            client_id=self.relay.client_id.strip().lower() or default_client_id(),
        )
        if self.mode != "off" and not domains:
            raise SettingsError("Укажите хотя бы один домен")
        if self.mode == "relay":
            if not relay.server_addr:
                raise SettingsError("Укажите адрес ретранслятора")
            if relay.server_addr.startswith(("http://", "https://")) or "/" in relay.server_addr:
                raise SettingsError("Адрес ретранслятора — только хост или IP, без схемы и пути")
            if not 1 <= relay.server_port <= 65535:
                raise SettingsError("Некорректный порт ретранслятора")
            if not _TOKEN.match(relay.token):
                raise SettingsError(
                    "Токен ретранслятора: 16–256 печатных символов без пробелов "
                    "(его печатает установщик ретранслятора)"
                )
            if not _CLIENT_ID.match(relay.client_id):
                raise SettingsError(
                    "Имя машины на ретрансляторе: латиница, цифры и дефис, до 32 символов"
                )
        return AccessSettings(
            mode=self.mode,
            domains=domains,
            acme_email=email,
            upstream_port=int(self.upstream_port),
            https_port=int(self.https_port),
            http_port=int(self.http_port),
            relay=relay,
        )


def _known(cls: type, data: dict[str, Any]) -> dict[str, Any]:
    """Drop keys the dataclass does not have (older or newer stored values)."""
    names = set(cls.__dataclass_fields__)  # type: ignore[attr-defined]
    return {k: v for k, v in data.items() if k in names}
