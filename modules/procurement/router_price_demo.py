"""Public endpoints of the «КП по моему прайсу» panel on the website.

Under ``/widget/``: nginx already proxies that prefix.
"""

import json
from pathlib import Path
from typing import Any, Optional

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response
from starlette.datastructures import UploadFile

from modules.procurement.catalog_import import MAX_COLUMNS
from modules.procurement.price_demo import (
    CURRENCY_SIGNS,
    MAX_FILE_BYTES,
    MAX_READ_ROWS,
    MAX_REQUEST_CHARS,
    MAX_TEXT_CHARS,
    DemoError,
    price_demo_service,
    questions,
    uploads,
)


router = APIRouter(prefix="/widget", tags=["price-demo"])

SCRIPT = Path(__file__).parent / "assets" / "price-demo.js"


def _fail(code: str, message: str, status: int) -> HTTPException:
    return HTTPException(status, {"code": code, "message": message})


def _ip(request: Request) -> str:
    # X-Real-IP is set by nginx; the first X-Forwarded-For entry is the visitor's own word.
    return request.headers.get("x-real-ip") or (request.client.host if request.client else "")


def _chosen(raw: str) -> Optional[dict[str, int]]:
    if not raw:
        return None
    try:
        value = json.loads(raw)
        chosen = {k: value[k] for k in ("header_row", "name", "price")}
    except (ValueError, TypeError, KeyError) as e:
        raise _fail("columns", "Неверные колонки", 422) from e
    if (
        any(isinstance(v, bool) or not isinstance(v, int) for v in chosen.values())
        or not -1 <= chosen["header_row"] < MAX_READ_ROWS
        or not all(0 <= chosen[k] < MAX_COLUMNS for k in ("name", "price"))
        or chosen["name"] == chosen["price"]
    ):
        raise _fail("columns", "Выберите две разные колонки", 422)
    return chosen


@router.get("/price-demo.js", include_in_schema=False)
async def price_demo_script() -> Response:
    return Response(
        SCRIPT.read_text(encoding="utf-8"),
        media_type="application/javascript",
        headers={"Cache-Control": "public, max-age=300"},
    )


@router.post("/price-demo")
async def create_price_demo(request: Request) -> dict[str, Any]:
    """A file or pasted lines → a catalog and the first КП, or a question about columns."""
    # Before the body is read: an oversized one must not reach the disk.
    try:
        length = int(request.headers.get("content-length", ""))
    except ValueError as e:
        raise _fail("file", "Не указан размер файла", 411) from e
    if length > MAX_FILE_BYTES + 100_000:
        raise _fail("too_big", f"Файл больше {MAX_FILE_BYTES // 1024 // 1024} МБ", 413)
    if not uploads.take(_ip(request)):
        raise _fail("limit", "Слишком много загрузок за сутки. Напишите нам — покажем сами", 429)

    async with request.form(max_files=1, max_fields=10) as form:
        file = form.get("file")
        data, filename = None, ""
        if isinstance(file, UploadFile):
            data, filename = await file.read(MAX_FILE_BYTES + 1), file.filename or ""
            if len(data) > MAX_FILE_BYTES:
                raise _fail("too_big", f"Файл больше {MAX_FILE_BYTES // 1024 // 1024} МБ", 413)
        fields = {k: v for k, v in form.items() if isinstance(v, str)}
    text = fields.get("text", "")[:MAX_TEXT_CHARS]
    if data is None and not text.strip():
        raise _fail("empty", "Приложите файл или вставьте строки прайса", 422)
    currency = fields.get("currency", "")
    try:
        return await price_demo_service.create(
            data,
            filename,
            text,
            currency if currency in CURRENCY_SIGNS else "RUB",
            _chosen(fields.get("columns", "")),
        )
    except DemoError as e:
        raise _fail(e.code, str(e), e.status_code) from e


@router.get("/price-demo/{token}")
async def get_price_demo(token: str) -> dict[str, Any]:
    try:
        return await price_demo_service.state(token)
    except DemoError as e:
        raise _fail(e.code, str(e), e.status_code) from e


@router.post("/price-demo/{token}/ask")
async def ask_price_demo(token: str, request: Request) -> dict[str, Any]:
    """The visitor writes as a client would → a КП from their own price list."""
    try:
        body = await request.json()
        text = str(body.get("text") or "").strip()[:MAX_REQUEST_CHARS]
    except (ValueError, AttributeError) as e:
        raise _fail("empty", "Неверный запрос", 400) from e
    if not text:
        raise _fail("empty", "Напишите, что нужно", 422)
    if not questions.take(_ip(request)):
        raise _fail("limit", "Слишком много запросов за сутки", 429)
    try:
        return await price_demo_service.ask(token, text)
    except DemoError as e:
        raise _fail(e.code, str(e), e.status_code) from e


@router.get("/price-demo/{token}/pdf")
async def price_demo_pdf(token: str) -> Response:
    try:
        pdf = await price_demo_service.pdf(token)
    except DemoError as e:
        raise _fail(e.code, str(e), e.status_code) from e
    return Response(
        pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": 'inline; filename="KP-demo.pdf"'},
    )


@router.delete("/price-demo/{token}")
async def delete_price_demo(token: str) -> dict[str, str]:
    """The visitor takes the price list back without waiting for the expiry."""
    try:
        await price_demo_service.delete(token)
    except DemoError as e:
        raise _fail(e.code, str(e), e.status_code) from e
    return {"status": "ok"}
