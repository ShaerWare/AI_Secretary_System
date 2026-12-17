"""StaticFiles for the built admin panel with explicit cache headers.

Without Cache-Control the browser caches index.html heuristically (≈10% of its
age), so after a deploy it can keep loading the previous bundle for hours —
new routes (e.g. #/demo from the landing) then fall through to the login page.
Vite fingerprints everything under assets/, so those can be cached forever.
"""

from starlette.responses import Response
from starlette.staticfiles import StaticFiles
from starlette.types import Scope


_NO_CACHE = "no-cache"
_IMMUTABLE = "public, max-age=31536000, immutable"


def cache_control_for(path: str) -> str:
    """Cache-Control value for a path relative to the mount ('' = index)."""
    if path.startswith("assets/"):
        return _IMMUTABLE
    # index.html, sw.js, manifest.json, icons: revalidate every time (ETag → 304)
    return _NO_CACHE


class AdminStaticFiles(StaticFiles):
    async def get_response(self, path: str, scope: Scope) -> Response:
        response = await super().get_response(path, scope)
        if response.status_code in (200, 304):
            response.headers["Cache-Control"] = cache_control_for(path.lstrip("./"))
        return response
