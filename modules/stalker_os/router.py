"""Read-only feed for STALKER OS (StalkerElectric's CRM/ERP) running on the same host.

STALKER OS keeps its own copy of what the secretary already loads: the product
catalog (site + supplier price lists, `product_offers`) and amoCRM. Two rules:

* amoCRM refresh tokens rotate — if two programs refreshed the same OAuth pair,
  the first refresh would log the other one out. So only the secretary refreshes;
  STALKER OS asks here for the current access token and never sees the refresh token.
* Nothing here writes anything. The endpoints answer only a direct local call
  carrying ``STALKER_OS_SYNC_TOKEN`` (≥24 chars); without the env var they are 404,
  and a request that came through nginx (``X-Forwarded-For``/``X-Real-IP``) is refused.
"""

from __future__ import annotations

import hmac
import json
import os
from typing import Optional

from fastapi import APIRouter, Header, HTTPException, Query, Request
from sqlalchemy import select

from db.database import AsyncSessionLocal
from modules.procurement.models import ProductOffer


router = APIRouter(prefix="/internal/stalker-os", tags=["stalker-os"])

MIN_TOKEN_LEN = 24
SOURCES = ("site", "supplier", "feed")


def _token() -> Optional[str]:
    value = os.getenv("STALKER_OS_SYNC_TOKEN", "").strip()
    return value if len(value) >= MIN_TOKEN_LEN else None


def _check(request: Request, authorization: Optional[str]) -> None:
    expected = _token()
    if not expected:
        raise HTTPException(status_code=404)
    if request.headers.get("x-forwarded-for") or request.headers.get("x-real-ip"):
        raise HTTPException(status_code=404)
    presented = (authorization or "").removeprefix("Bearer ").strip()
    if not presented or not hmac.compare_digest(presented, expected):
        raise HTTPException(status_code=401, detail="bad token")


@router.get("/offers")
async def export_offers(
    request: Request,
    source: str = Query(...),
    after_id: int = Query(0, ge=0),
    limit: int = Query(2000, ge=1, le=5000),
    authorization: Optional[str] = Header(None),
):
    """One page of offers of one source, ordered by id (keyset pagination)."""
    _check(request, authorization)
    if source not in SOURCES:
        raise HTTPException(status_code=400, detail=f"source must be one of {SOURCES}")
    async with AsyncSessionLocal() as session:
        rows = (
            await session.execute(
                select(ProductOffer)
                .where(ProductOffer.source == source, ProductOffer.id > after_id)
                .order_by(ProductOffer.id)
                .limit(limit)
            )
        ).scalars()
        items = []
        for o in rows:
            try:
                extra = json.loads(o.extra) if o.extra else None
            except ValueError:
                extra = None
            items.append(
                {
                    "id": o.id,
                    "source_key": o.source_key,
                    "supplier_name": o.supplier_name,
                    "article": o.article,
                    "name": o.name,
                    "brand": o.brand,
                    "category": o.category,
                    "price": o.price,
                    "currency": o.currency,
                    "in_stock": o.in_stock,
                    "stock_qty": o.stock_qty,
                    "lead_time_days": o.lead_time_days,
                    "url": o.url,
                    "extra": extra,
                    "updated": o.updated.isoformat() if o.updated else None,
                }
            )
    return {"items": items, "next_after_id": items[-1]["id"] if len(items) == limit else None}


@router.get("/amo-token")
async def amo_token(request: Request, authorization: Optional[str] = Header(None)):
    """The current amoCRM access token, refreshed by the secretary itself when due."""
    _check(request, authorization)
    from modules.crm.router import _get_valid_token

    config = await _get_valid_token(workspace_id=1)
    return {
        "subdomain": config.get("subdomain"),
        "access_token": config.get("access_token"),
        "expires_at": str(config.get("token_expires_at") or ""),
    }
