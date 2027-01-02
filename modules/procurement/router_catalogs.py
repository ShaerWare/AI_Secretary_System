"""Uploaded price lists: inspect a file, import it, try it out.

The file is sent twice — to look at the guessed columns and then to import — so
nothing unfinished is ever kept on the server.
"""

import asyncio
import json
from typing import Any, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field, ValidationError

from auth_manager import User, require_permission, workspace_context
from modules.kp.local_offers import CURRENCIES
from modules.monitoring.service import audit_service
from modules.procurement import catalog_import as ci
from modules.procurement.catalogs import CatalogError, catalog_service, source_of


router = APIRouter(prefix="/admin/procurement/catalogs", tags=["procurement"])


class ImportOptions(BaseModel):
    name: str = Field("", max_length=150)
    currency: str = "RUB"
    vat_add_percent: float = Field(0, ge=0, le=100)
    sheet: Optional[str] = None
    header_row: int = -1
    columns: Optional[dict[str, Optional[int]]] = None
    # Titles of the columns the previous file of this catalog was read by.
    headers: Optional[dict[str, str]] = None


class TryKpRequest(BaseModel):
    text: str = Field(..., min_length=2, max_length=4000)


def _options(raw: str) -> ImportOptions:
    try:
        options = ImportOptions.model_validate(json.loads(raw or "{}"))
    except (ValueError, ValidationError) as e:
        raise HTTPException(422, "Неверные параметры загрузки") from e
    if options.currency not in CURRENCIES:
        raise HTTPException(422, f"Неизвестная валюта {options.currency!r}")
    return options


async def _read(file: UploadFile) -> bytes:
    data = await file.read(ci.MAX_FILE_BYTES + 1)
    if len(data) > ci.MAX_FILE_BYTES:
        raise HTTPException(413, f"Файл больше {ci.MAX_FILE_BYTES // 1024 // 1024} МБ")
    return data


async def _visible(catalog_id: int, user: User, modify: bool = False) -> dict[str, Any]:
    """The catalog is as private as its collection; a foreign one is 404."""
    from modules.knowledge.access import scope_for
    from modules.knowledge.service import knowledge_collection_service

    catalog = await catalog_service.get(catalog_id)
    _owner, ws_id = workspace_context(user, "sales")
    collection = (
        await knowledge_collection_service.get_by_id(catalog["collection_id"], workspace_id=ws_id)
        if catalog
        else None
    )
    scope = await scope_for(user)
    if not catalog or not collection or not scope.sees(collection["owner_id"]):
        raise HTTPException(404, "Каталог не найден")
    if modify and not scope.can_modify(collection["owner_id"]):
        raise HTTPException(403, "Этот каталог меняет только его владелец")
    return catalog


def _same_columns(rows: list[list], header_row: int, headers: dict[str, str]) -> dict[str, int]:
    """The choice made for the previous file, if the new one has the same titles."""
    if header_row < 0:
        return {}
    titles = [ci._text(v) for v in rows[header_row]]
    found = {
        f: titles.index(t) for f, t in headers.items() if f in ci.FIELDS and titles.count(t) == 1
    }
    return found if len(found) == len(headers) and "name" in found else {}


def _inspect(data: bytes, filename: str, options: ImportOptions) -> dict[str, Any]:
    table = ci.read_table(data, filename, options.sheet)
    rows = table["rows"]
    guess = ci.detect_mapping(rows)
    warnings = guess.pop("warnings")
    mapping = guess
    if options.headers and options.columns is None:
        columns = _same_columns(rows, guess["header_row"], options.headers)
        if columns:
            mapping, warnings = {**guess, "columns": columns}, []
        else:
            warnings.append("Колонки не такие, как в прошлом файле: проверьте, что выбрано верно")
    if options.columns is not None:  # the person has corrected the guess
        warnings = []
        mapping = {
            "header_row": options.header_row,
            "columns": {k: v for k, v in options.columns.items() if v is not None},
        }
    sample, report = [], None
    if "name" in mapping["columns"]:
        mapping = ci.clean_mapping(mapping)
        offers, report = ci.build_offers(rows, mapping, options.currency, options.vat_add_percent)
        sample = offers[:10]
    start = max(mapping["header_row"] - 2, 0)
    return {
        "sheets": table["sheets"],
        "sheet": table["sheet"],
        "total_rows": len(rows),
        "width": max((len(r) for r in rows[: start + ci.PREVIEW_ROWS]), default=0),
        "preview": [
            {"index": i, "cells": [ci._text(v)[:80] for v in row]}
            for i, row in enumerate(rows[start : start + ci.PREVIEW_ROWS], start)
        ],
        "mapping": mapping,
        "warnings": warnings,
        "report": report,
        "sample": sample,
    }


def _build(data: bytes, filename: str, options: ImportOptions) -> tuple[list[dict], dict]:
    table = ci.read_table(data, filename, options.sheet)
    mapping = ci.clean_mapping({"header_row": options.header_row, "columns": options.columns or {}})
    offers, report = ci.build_offers(
        table["rows"], mapping, options.currency, options.vat_add_percent
    )
    header = table["rows"][mapping["header_row"]] if mapping["header_row"] >= 0 else []
    mapping["headers"] = {
        field: ci._text(header[col])
        for field, col in mapping["columns"].items()
        if col < len(header)
    }
    return offers, {
        "filename": filename[:300],
        "currency": options.currency,
        "vat_add_percent": options.vat_add_percent,
        "mapping": {**mapping, "sheet": table["sheet"]},
        "report": report,
    }


@router.get("")
async def list_catalogs(user: User = Depends(require_permission("sales", "view"))):
    from modules.knowledge.access import scope_for
    from modules.knowledge.service import knowledge_collection_service

    _owner, ws_id = workspace_context(user, "sales")
    scope = await scope_for(user)
    owners = {
        c["id"]: c["owner_id"]
        for c in await knowledge_collection_service.get_all(workspace_id=ws_id)
    }
    return {
        "catalogs": [
            {**c, "can_edit": scope.can_modify(owners[c["collection_id"]])}
            for c in await catalog_service.get_all()
            if c["collection_id"] in owners and scope.sees(owners[c["collection_id"]])
        ],
        "currencies": list(CURRENCIES),
    }


@router.post("/inspect")
async def inspect_file(
    file: UploadFile = File(...),
    options: str = Form("{}"),
    user: User = Depends(require_permission("sales", "edit")),
):
    """Columns as we understood them and what the import would give. Saves nothing."""
    opts, data = _options(options), await _read(file)
    try:
        return await asyncio.to_thread(_inspect, data, file.filename or "", opts)
    except ci.CatalogFileError as e:
        raise HTTPException(422, str(e)) from e


@router.post("")
async def create_catalog(
    file: UploadFile = File(...),
    options: str = Form(...),
    user: User = Depends(require_permission("sales", "edit")),
):
    opts, data = _options(options), await _read(file)
    name = opts.name.strip()
    if not name:
        raise HTTPException(422, "Укажите название каталога")
    _owner, ws_id = workspace_context(user, "sales")
    try:
        offers, fields = await asyncio.to_thread(_build, data, file.filename or "", opts)
        catalog = await catalog_service.create(
            name, offers, fields, owner_id=user.id, workspace_id=ws_id, created_by=user.username
        )
    except ci.CatalogFileError as e:
        raise HTTPException(422, str(e)) from e
    except CatalogError as e:
        raise HTTPException(e.status_code, str(e)) from e
    await audit_service.log(
        action="create",
        resource="product_catalog",
        resource_id=str(catalog["id"]),
        user_id=user.username,
        details={"name": name, "offers": len(offers)},
    )
    return catalog


@router.post("/{catalog_id}/file")
async def replace_catalog_file(
    catalog_id: int,
    file: UploadFile = File(...),
    options: str = Form(...),
    user: User = Depends(require_permission("sales", "edit")),
):
    """A fresh price list instead of the old one; channels stay attached."""
    await _visible(catalog_id, user, modify=True)
    opts, data = _options(options), await _read(file)
    try:
        offers, fields = await asyncio.to_thread(_build, data, file.filename or "", opts)
        catalog = await catalog_service.replace(catalog_id, offers, fields)
    except ci.CatalogFileError as e:
        raise HTTPException(422, str(e)) from e
    except CatalogError as e:
        raise HTTPException(e.status_code, str(e)) from e
    await audit_service.log(
        action="update",
        resource="product_catalog",
        resource_id=str(catalog_id),
        user_id=user.username,
        details={"offers": len(offers)},
    )
    return catalog


@router.delete("/{catalog_id}")
async def delete_catalog(
    catalog_id: int, user: User = Depends(require_permission("sales", "edit"))
):
    await _visible(catalog_id, user, modify=True)
    await catalog_service.delete(catalog_id)
    await audit_service.log(
        action="delete",
        resource="product_catalog",
        resource_id=str(catalog_id),
        user_id=user.username,
    )
    return {"status": "ok"}


@router.get("/{catalog_id}/search")
async def search_catalog(
    catalog_id: int, q: str, user: User = Depends(require_permission("sales", "view"))
):
    """What the assistant would find for these words."""
    from modules.procurement.service import offer_service

    await _visible(catalog_id, user)
    return {"results": await offer_service.search(q, limit=10, sources=[source_of(catalog_id)])}


@router.post("/{catalog_id}/try-kp")
async def try_kp(
    catalog_id: int,
    request: TryKpRequest,
    user: User = Depends(require_permission("sales", "edit")),
):
    """A rehearsal: the client's words → КП positions. No document is created."""
    from app.dependencies import get_container
    from modules.kp.extract import extract_request, resolve_items

    await _visible(catalog_id, user)
    parsed = await extract_request(
        get_container().llm_service, [{"role": "user", "content": request.text}]
    )
    if parsed is None:
        raise HTTPException(503, "Нейросеть не ответила: проверьте её на странице LLM")
    items, flags = await resolve_items(parsed["items"], sources=[source_of(catalog_id)])
    return {
        "items": items,
        "flags": flags,
        "total": round(sum(i["price"] * i["count"] for i in items), 2),
    }
