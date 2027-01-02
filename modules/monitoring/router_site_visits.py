"""Visits of the public site: the beacon (no auth) and the owner's widget."""

import json
import logging

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response

from auth_manager import User, require_permission
from modules.monitoring import site_visits
from modules.monitoring.site_visits import site_visits_service


logger = logging.getLogger(__name__)

router = APIRouter(tags=["site-visits"])

MAX_BODY = 2048


# Under /widget/, which nginx already proxies for the static site (like /widget/lead)
@router.post("/widget/seen", status_code=204)
async def site_seen(request: Request) -> Response:
    """Beacon of a site page. Always 204: the page has nothing to do with the answer."""
    if site_visits.enabled():
        try:
            raw = await request.body()
            body = json.loads(raw) if len(raw) <= MAX_BODY else None
            if isinstance(body, dict):
                await site_visits_service.record(
                    body, site_visits.client_ip(request), request.headers.get("user-agent", "")
                )
        except ValueError:
            pass
        except Exception:
            logger.warning("Site visit not stored", exc_info=True)
    return Response(status_code=204)


@router.get("/admin/site-visits")
async def get_site_visits(
    request: Request,
    days: int = Query(30, ge=1, le=90),
    user: User = Depends(require_permission("users", "manage")),
):
    if not site_visits.enabled():
        return {"enabled": False}
    await site_visits_service.mark_own(site_visits.client_ip(request))
    return await site_visits_service.stats(days)
