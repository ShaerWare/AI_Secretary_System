"""Universal bots, widgets and mailboxes: one instance, two machines.

A paired install is a workstation (GPU, may be off) and an always-on server
(``modules/llm/failover.py``: ``FAILOVER_SERVER_URL`` / ``FAILOVER_TOKEN``). A
universal instance exists in both databases under the same id but **works on the
server only**: Telegram gives updates to one poller, and a mailbox read twice is
answered twice. The server thinks with the workstation's local model while it is
up and with the cloud when it is not, so nothing has to be handed over — or can
be lost — at the moment the workstation disappears.

The workstation drives all syncing (the server never calls it): it pushes its
own edits at once and every ``SYNC_INTERVAL`` seconds pulls the server's, so
changes made on either side while the workstation was off meet when it is back.
See docs/arch/failover.md.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
from datetime import datetime
from typing import Any, Awaitable, Callable, Optional
from urllib.parse import quote

import httpx
from sqlalchemy import select

from db.database import AsyncSessionLocal
from db.retry import retry_on_busy
from modules.channels.email.models import EmailInstance
from modules.channels.telegram.models import BotInstance
from modules.channels.universal.models import UniversalInstance
from modules.channels.widget.models import WidgetInstance
from modules.llm import failover


logger = logging.getLogger(__name__)

SYNC_INTERVAL = 20
WRITE_ATTEMPTS = 6
TOKEN_HEADER = "X-Failover-Token"
REMOTE_PATH = "/admin/universal/remote"

MODELS: dict[str, Any] = {
    "telegram": BotInstance,
    "widget": WidgetInstance,
    "email": EmailInstance,
}
# Belong to one machine: ownership, routing to it, its polling state. Knowledge
# collections travel by slug, because their ids differ between databases.
_LOCAL_COLUMNS = {
    "id",
    "owner_id",
    "workspace_id",
    "created",
    "updated",
    "api_url",
    "tunnel_url",
    "last_uid",
    "uid_validity",
    "last_poll_at",
    "last_error",
    "knowledge_collection_id",
    "knowledge_collection_ids",
}
_MAILBOX_STATE = ("last_uid", "uid_validity")


class UniversalError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


class ServerUnreachable(UniversalError):
    """No answer from the server. ``sent`` — the request may still have been carried out."""

    def __init__(self, message: str, sent: bool):
        super().__init__(message, 502)
        self.sent = sent


def _loads(raw: Optional[str]) -> list:
    try:
        value = json.loads(raw) if raw else []
    except ValueError:
        return []
    return value if isinstance(value, list) else []


def _dumps(items: list) -> Optional[str]:
    return json.dumps(items, ensure_ascii=False) if items else None


def payload_hash(payload: dict[str, Any]) -> str:
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(raw.encode()).hexdigest()


def synced_columns(kind: str) -> list[str]:
    return [c.key for c in MODELS[kind].__table__.columns if c.key not in _LOCAL_COLUMNS]


async def _until_kept(
    write: Callable[[], Awaitable[None]], kept: Callable[[], Awaitable[bool]], what: str
) -> None:
    """Repeat ``write`` until it is really in the database.

    The engine is one shared SQLite connection (StaticPool): any other session
    closing between our INSERT and COMMIT rolls the INSERT back, and the commit
    still succeeds. Here that loses a client channel — each machine would believe
    the other one runs it (docs/arch/known-issues.md, 13).
    """
    for attempt in range(WRITE_ATTEMPTS):
        await write()
        if await kept():
            return
        logger.warning("%s: запись потеряна, повтор %d", what, attempt + 1)
        await asyncio.sleep(0.05 * (attempt + 1))
    raise UniversalError(f"Не удалось сохранить {what}, попробуйте ещё раз", 503)


class UniversalService:
    def __init__(self) -> None:
        self._lock = asyncio.Lock()  # one sync or switch at a time
        self._running: dict[tuple[str, str], bool] = {}  # server-side state, as last seen
        self._told: set[tuple[str, str]] = set()  # id clashes already logged

    # ─── Records ──────────────────────────────────────────────

    async def record(self, kind: str, instance_id: str) -> Optional[UniversalInstance]:
        async with AsyncSessionLocal() as session:
            return await session.get(UniversalInstance, (kind, instance_id))

    async def records(self) -> list[UniversalInstance]:
        async with AsyncSessionLocal() as session:
            return list((await session.execute(select(UniversalInstance))).scalars().all())

    @retry_on_busy()
    async def _save_record(self, kind: str, instance_id: str, **fields: Any) -> None:
        async def write() -> None:
            async with AsyncSessionLocal() as session:
                row = await session.get(UniversalInstance, (kind, instance_id))
                if not row:
                    row = UniversalInstance(kind=kind, instance_id=instance_id)
                    session.add(row)
                for key, value in fields.items():
                    setattr(row, key, value)
                await session.commit()

        async def kept() -> bool:
            row = await self.record(kind, instance_id)
            return row is not None and all(getattr(row, k) == v for k, v in fields.items())

        await _until_kept(write, kept, f"{kind}/{instance_id}")

    @retry_on_busy()
    async def forget(self, kind: str, instance_id: str) -> None:
        async def write() -> None:
            async with AsyncSessionLocal() as session:
                row = await session.get(UniversalInstance, (kind, instance_id))
                if row:
                    await session.delete(row)
                    await session.commit()

        async def kept() -> bool:
            return await self.record(kind, instance_id) is None

        await _until_kept(write, kept, f"{kind}/{instance_id}")
        self._running.pop((kind, instance_id), None)

    async def runs_on_server(self, kind: str, instance_id: str) -> bool:
        """True on the workstation for an instance the server works for. Such a bot
        must not be started here, such a mailbox must not be polled here."""
        if failover.role() != "workstation":
            return False
        row = await self.record(kind, instance_id)
        return bool(row and row.state in ("active", "moving"))

    async def annotate(self, kind: str, instances: list[dict]) -> list[dict]:
        """Add ``universal`` (badge data or None) and the real ``running`` flag."""
        rows = {r.instance_id: r for r in await self.records() if r.kind == kind}
        here = failover.role() != "workstation"
        for inst in instances:
            row = rows.get(inst["id"])
            if not row or row.state == "released":
                inst["universal"] = None
                continue
            inst["universal"] = {
                "state": row.state,
                "runs_on": "here" if here else "server",
                "warnings": _loads(row.warnings),
                "error": row.last_error,
                "synced_at": row.synced_at.isoformat() + "Z" if row.synced_at else None,
            }
            if not here and "running" in inst:
                inst["running"] = self._running.get((kind, inst["id"]), False)
        return instances

    # ─── Export / import of settings ──────────────────────────

    async def _slugs(self) -> dict[int, str]:
        from modules.knowledge.service import knowledge_collection_service

        return {c["id"]: c["slug"] for c in await knowledge_collection_service.get_all()}

    async def export(self, kind: str, instance_id: str) -> Optional[dict[str, Any]]:
        slugs = await self._slugs()
        async with AsyncSessionLocal() as session:
            row = await session.get(MODELS[kind], instance_id)
            if not row:
                return None
            record = await session.get(UniversalInstance, (kind, instance_id))
            payload = {key: getattr(row, key) for key in synced_columns(kind)}
            ids = _loads(row.knowledge_collection_ids)
            if not ids and getattr(row, "knowledge_collection_id", None):
                ids = [row.knowledge_collection_id]
        missing = _loads(record.missing_collections) if record else []
        known = {slugs[i] for i in ids if i in slugs}
        payload["collections"] = sorted(known | set(missing))
        if kind == "email":
            from modules.outbound.service import outbound_service

            # Without it the server would send replies a manager was meant to approve.
            payload["outbound"] = await outbound_service.instance_config("email", instance_id)
        return payload

    async def _mailbox_state(self, kind: str, instance_id: str) -> dict[str, Any]:
        if kind != "email":
            return {}
        async with AsyncSessionLocal() as session:
            row = await session.get(EmailInstance, instance_id)
            return {k: getattr(row, k) for k in _MAILBOX_STATE} if row else {}

    async def _check_clash(self, kind: str, instance_id: str, payload: dict[str, Any]) -> None:
        model = MODELS[kind]
        unique = {"name": "названием"}
        if kind == "telegram":
            unique["bot_token"] = "токеном"
        elif kind == "email":
            unique["email_address"] = "адресом"
        async with AsyncSessionLocal() as session:
            for column, label in unique.items():
                value = payload.get(column)
                if not value:
                    continue
                other = await session.scalar(
                    select(model.id)
                    .where(getattr(model, column) == value, model.id != instance_id)
                    .limit(1)
                )
                if other:
                    raise UniversalError(f"Экземпляр с таким же {label} уже есть: {other}", 409)

    async def _warnings(
        self, kind: str, payload: dict[str, Any], missing: list[str], files: int
    ) -> list[str]:
        """What will work differently on the machine that took the settings."""
        out = []
        if missing:
            out.append("Нет баз знаний: " + ", ".join(missing))
        backend = payload.get("llm_backend") or ""
        if backend.startswith("cloud:"):
            from modules.llm.service import cloud_provider_service

            if not await cloud_provider_service.get_provider(backend.split(":", 1)[1]):
                out.append(f"Нет провайдера {backend[6:]} — отвечает модель по умолчанию")
        if payload.get("llm_persona"):
            from db.models import LLMPreset

            async with AsyncSessionLocal() as session:
                if not await session.get(LLMPreset, payload["llm_persona"]):
                    out.append(f"Нет персоны {payload['llm_persona']}")
        if files:
            out.append(f"Файлы для вложений не копируются ({files} шт.) — загрузите их там же")
        return out

    @retry_on_busy()
    async def _write(
        self, kind: str, instance_id: str, payload: dict[str, Any], state: dict[str, Any]
    ) -> list[str]:
        """Create or overwrite the instance. Returns collections missing here."""
        by_slug = {slug: cid for cid, slug in (await self._slugs()).items()}
        wanted = payload.get("collections") or []
        ids = [by_slug[s] for s in wanted if s in by_slug]
        missing = [s for s in wanted if s not in by_slug]
        model = MODELS[kind]
        values = {key: payload[key] for key in synced_columns(kind) if key in payload}
        if kind == "email":
            values |= {key: state[key] for key in _MAILBOX_STATE if key in state}
        values["knowledge_collection_ids"] = json.dumps(ids) if ids else None

        async def write() -> None:
            async with AsyncSessionLocal() as session:
                row = await session.get(model, instance_id)
                if not row:
                    row = model(id=instance_id, workspace_id=1)
                    session.add(row)
                for key, value in values.items():  # an older peer may not send every column
                    setattr(row, key, value)
                if hasattr(row, "knowledge_collection_id"):
                    row.knowledge_collection_id = None
                row.updated = datetime.utcnow()
                await session.commit()

        async def kept() -> bool:
            async with AsyncSessionLocal() as session:
                row = await session.get(model, instance_id)
                return row is not None and all(getattr(row, k) == v for k, v in values.items())

        await _until_kept(write, kept, f"{kind}/{instance_id}")
        if kind == "email" and payload.get("outbound"):
            await self._set_outbound(instance_id, payload["outbound"])
        if kind == "widget":
            from app.cors_middleware import get_cors_middleware

            middleware = get_cors_middleware()
            if middleware:
                middleware.invalidate_cache()
        return missing

    async def _set_outbound(self, instance_id: str, cfg: dict[str, Any]) -> None:
        from modules.outbound.service import outbound_service

        if await outbound_service.instance_config("email", instance_id) == cfg:
            return
        instances = (await outbound_service.get_settings())["instances"]
        instances[f"email:{instance_id}"] = cfg
        await outbound_service.save_settings({"instances": instances})

    # ─── Starting and stopping on this machine ────────────────

    async def _halt(self, kind: str, instance_id: str) -> None:
        """Stop working for the instance here; returns once nothing is in flight.
        The caller has already made a new start impossible."""
        if kind == "telegram":
            from multi_bot_manager import multi_bot_manager

            await multi_bot_manager.stop_bot(instance_id)
        elif kind == "email":
            from modules.channels.email.channel import instance_lock

            async with instance_lock(instance_id):  # a poll in progress finishes first
                pass

    async def _is_running(self, kind: str, instance_id: str) -> bool:
        if kind != "telegram":
            return False
        from multi_bot_manager import multi_bot_manager

        return bool((await multi_bot_manager.get_bot_status(instance_id)).get("running"))

    async def _apply_running(self, kind: str, instance_id: str, restart: bool) -> bool:
        """Bring the Telegram subprocess in line with the instance's settings."""
        if kind != "telegram":
            return False
        from modules.channels.telegram.service import bot_instance_service
        from multi_bot_manager import multi_bot_manager

        inst = await bot_instance_service.get_instance_with_token(instance_id)
        wanted = bool(
            inst and inst.get("enabled") and inst.get("auto_start") and inst.get("bot_token")
        )
        running = await self._is_running(kind, instance_id)
        if running and (restart or not wanted):
            await multi_bot_manager.stop_bot(instance_id)
            running = False
        if wanted and not running:
            await multi_bot_manager.start_bot(instance_id)
        return await self._is_running(kind, instance_id)

    # ─── Server side (called by the workstation) ──────────────

    async def server_list(self) -> list[dict[str, Any]]:
        out = []
        for row in await self.records():
            if row.state != "active" or row.kind not in MODELS:
                continue
            payload = await self.export(row.kind, row.instance_id)
            if payload is None:
                await self.forget(row.kind, row.instance_id)
                continue
            out.append(
                {
                    "kind": row.kind,
                    "id": row.instance_id,
                    "payload": payload,
                    "running": await self._is_running(row.kind, row.instance_id),
                    "warnings": _loads(row.warnings),
                }
            )
        return out

    async def server_accept(self, kind: str, instance_id: str, body: dict[str, Any]) -> dict:
        async with self._lock:
            payload = body["payload"]
            row = await self.record(kind, instance_id)
            before = await self.export(kind, instance_id)
            if before is not None and row is None:
                raise UniversalError(
                    f"На сервере уже есть свой экземпляр с id «{instance_id}» — переименуйте", 409
                )
            await self._check_clash(kind, instance_id, payload)
            # The mailbox position is taken only when the mailbox changes hands.
            taking_over = row is None or row.state != "active"
            state = body.get("state") or {}
            missing = await self._write(kind, instance_id, payload, state if taking_over else {})
            warnings = await self._warnings(kind, payload, missing, int(body.get("files") or 0))
            await self._save_record(
                kind,
                instance_id,
                state="active",
                missing_collections=_dumps(missing),
                warnings=_dumps(warnings),
                synced_at=datetime.utcnow(),
            )
            after = await self.export(kind, instance_id)
            restart = bool(body.get("restart")) or before != after
            running = await self._apply_running(kind, instance_id, restart)
            return {"hash": payload_hash(after or {}), "warnings": warnings, "running": running}

    async def server_release(self, kind: str, instance_id: str, delete: bool) -> dict[str, Any]:
        """Give the instance back: stop it here for good, return the mailbox position."""
        async with self._lock:
            row = await self.record(kind, instance_id)
            if not row:
                return {"state": {}}
            await self._switch_off(kind, instance_id)
            await self._halt(kind, instance_id)
            state = await self._mailbox_state(kind, instance_id)
            if delete:
                await self._delete_instance(kind, instance_id)
                await self.forget(kind, instance_id)
            else:
                await self._save_record(kind, instance_id, state="released", last_error=None)
            return {"state": state}

    @retry_on_busy()
    async def _switch_off(self, kind: str, instance_id: str) -> None:
        async def write() -> None:
            async with AsyncSessionLocal() as session:
                row = await session.get(MODELS[kind], instance_id)
                if row:
                    row.enabled = False
                    if kind == "telegram":
                        row.auto_start = False
                    await session.commit()

        async def kept() -> bool:
            async with AsyncSessionLocal() as session:
                row = await session.get(MODELS[kind], instance_id)
                return row is None or not row.enabled

        await _until_kept(write, kept, f"{kind}/{instance_id}")

    async def _delete_instance(self, kind: str, instance_id: str) -> None:
        if kind == "telegram":
            from modules.channels.telegram.service import bot_instance_service

            await bot_instance_service.delete_instance(instance_id)
        elif kind == "widget":
            from modules.channels.widget.service import widget_instance_service

            await widget_instance_service.delete_instance(instance_id)
        else:
            from modules.channels.email import files as email_files
            from modules.channels.email.service import email_instance_service

            await email_instance_service.delete_instance(instance_id)
            await asyncio.to_thread(email_files.delete_all, instance_id)

    # ─── Workstation side ─────────────────────────────────────

    async def _call(self, method: str, path: str = "", json_body: Any = None) -> dict[str, Any]:
        url = failover.server_url()
        if not url:
            raise UniversalError("Сервер не подключён: задайте FAILOVER_SERVER_URL", 400)
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(60.0, connect=10.0)) as client:
                resp = await client.request(
                    method,
                    f"{url}{REMOTE_PATH}{path}",
                    headers={TOKEN_HEADER: failover.token() or ""},
                    json=json_body,
                )
        except httpx.HTTPError as e:
            sent = not isinstance(e, (httpx.ConnectError, httpx.ConnectTimeout))
            raise ServerUnreachable(f"Сервер недоступен ({type(e).__name__})", sent) from e
        if resp.status_code >= 500:
            raise ServerUnreachable(f"Сервер ответил {resp.status_code}", resp.status_code == 504)
        is_json = resp.headers.get("content-type", "").startswith("application/json")
        if resp.status_code >= 400 or not is_json:
            detail = resp.json().get("detail") if is_json else "неожиданный ответ"
            raise UniversalError(f"Сервер: {detail} ({resp.status_code})", 409)
        return resp.json()

    @staticmethod
    def _path(kind: str, instance_id: str) -> str:
        return f"/{kind}/{quote(instance_id, safe='')}"

    async def _push(self, kind: str, instance_id: str, restart: bool = False) -> None:
        payload = await self.export(kind, instance_id)
        if payload is None:
            raise UniversalError("Экземпляр не найден", 404)
        files = 0
        if kind == "email":
            from modules.channels.email import files as email_files

            files = len(await asyncio.to_thread(email_files.list_files, instance_id))
        result = await self._call(
            "PUT",
            self._path(kind, instance_id),
            {
                "payload": payload,
                "state": await self._mailbox_state(kind, instance_id),
                "files": files,
                "restart": restart,
            },
        )
        self._running[(kind, instance_id)] = bool(result.get("running"))
        await self._save_record(
            kind,
            instance_id,
            state="active",
            base_hash=payload_hash(payload),
            warnings=_dumps(result.get("warnings") or []),
            last_error=None,
            synced_at=datetime.utcnow(),
        )

    async def enable(self, kind: str, instance_id: str) -> None:
        role = failover.role()
        if role is None:
            raise UniversalError(
                "Нет пары «локалка + сервер»: задайте FAILOVER_TOKEN на обеих машинах "
                "и FAILOVER_SERVER_URL на локалке"
            )
        async with self._lock:
            row = await self.record(kind, instance_id)
            if row and row.state in ("active", "moving"):
                return
            if role == "server":
                # Works here already; the workstation picks its copy up by itself.
                await self._save_record(kind, instance_id, state="active", last_error=None)
                return
            was_running = await self._is_running(kind, instance_id)
            # The record comes first: from here on nothing can start it locally again.
            await self._save_record(kind, instance_id, state="moving", last_error=None)
            await self._halt(kind, instance_id)
            try:
                await self._push(kind, instance_id)
            except ServerUnreachable as e:
                if e.sent:
                    # The server may have taken it: two pollers would be worse than a pause.
                    await self._save_record(kind, instance_id, last_error=str(e))
                    return
                await self._take_back(kind, instance_id, was_running)
                raise
            except Exception:
                await self._take_back(kind, instance_id, was_running)
                raise

    async def _take_back(self, kind: str, instance_id: str, start: bool) -> None:
        await self.forget(kind, instance_id)
        if start and kind == "telegram":
            from multi_bot_manager import multi_bot_manager

            await multi_bot_manager.start_bot(instance_id)

    async def disable(self, kind: str, instance_id: str) -> None:
        """Back to an ordinary instance on the machine where the button was pressed."""
        async with self._lock:
            row = await self.record(kind, instance_id)
            if not row or row.state == "released":
                return
            if failover.role() != "workstation":
                await self.forget(kind, instance_id)
                return
            result = await self._call(
                "POST", self._path(kind, instance_id) + "/release", {"delete": False}
            )
            state = {k: v for k, v in (result.get("state") or {}).items() if k in _MAILBOX_STATE}
            if state:
                payload = await self.export(kind, instance_id)
                await self._write(kind, instance_id, payload or {}, state)
            await self.forget(kind, instance_id)
            await self._apply_running(kind, instance_id, restart=False)

    async def before_delete(self, kind: str, instance_id: str) -> None:
        """Delete the server's copy first; otherwise it would keep answering clients."""
        async with self._lock:
            row = await self.record(kind, instance_id)
            if not row:
                return
            if failover.role() == "workstation":
                await self._call(
                    "POST", self._path(kind, instance_id) + "/release", {"delete": True}
                )
            await self.forget(kind, instance_id)

    async def changed(self, kind: str, instance_id: str, restart: bool = False) -> None:
        """Settings were edited here: deliver them now. Never raises — the sync task retries."""
        if not await self.runs_on_server(kind, instance_id):
            return
        async with self._lock:
            try:
                await self._push(kind, instance_id, restart)
            except UniversalError as e:
                logger.warning("Универсальный %s/%s не доставлен: %s", kind, instance_id, e)
                await self._save_record(kind, instance_id, last_error=str(e))

    async def sync_tick(self) -> None:
        """Task body (workstation): meet the server's list in the middle."""
        if failover.role() != "workstation":
            return
        async with self._lock:
            try:
                remote = (await self._call("GET"))["instances"]
            except UniversalError as e:
                logger.debug("Universal sync: %s", e)
                return
            theirs = {(i["kind"], i["id"]): i for i in remote if i.get("kind") in MODELS}
            mine = {(r.kind, r.instance_id): r for r in await self.records()}
            for key in theirs.keys() | mine.keys():
                try:
                    await self._reconcile(key, mine.get(key), theirs.get(key))
                except UniversalError as e:
                    if key in mine:
                        await self._save_record(*key, last_error=str(e))
                    logger.warning("Универсальный %s/%s: %s", *key, e)
                except Exception:
                    logger.exception("Universal sync failed for %s/%s", *key)

    async def _reconcile(
        self, key: tuple[str, str], row: Optional[UniversalInstance], remote: Optional[dict]
    ) -> None:
        kind, instance_id = key
        payload = await self.export(kind, instance_id)
        if row and payload is None:
            await self.forget(kind, instance_id)
            return
        if remote is None:
            if row and row.state == "moving":
                await self._push(kind, instance_id)
            elif row:
                # Made ordinary or deleted on the server, where it may still work:
                # the copy here stays, switched off.
                logger.info("%s/%s больше не универсальный (решено на сервере)", *key)
                await self._switch_off(kind, instance_id)
                await self.forget(kind, instance_id)
            return

        self._running[key] = bool(remote.get("running"))
        if row is None and payload is not None:
            if key not in self._told:
                self._told.add(key)
                logger.warning("%s/%s: на локалке уже есть свой экземпляр, копия не создана", *key)
            return
        theirs = payload_hash(remote["payload"])
        ours = payload_hash(payload) if payload is not None else None
        if row and ours not in (theirs, row.base_hash):
            await self._push(kind, instance_id)  # edited here since the last sync
            return
        missing = _loads(row.missing_collections) if row else []
        if ours != theirs:
            await self._check_clash(kind, instance_id, remote["payload"])
            missing = await self._write(kind, instance_id, remote["payload"], {})
        elif row and row.state == "active" and not row.last_error and row.base_hash == theirs:
            return  # nothing new
        await self._save_record(
            kind,
            instance_id,
            state="active",
            base_hash=theirs,
            missing_collections=_dumps(missing),
            warnings=_dumps(remote.get("warnings") or []),
            last_error=None,
            synced_at=datetime.utcnow(),
        )


universal_service = UniversalService()
