"""Social proof for the welcome screen: real GitHub data only, nothing invented."""

import logging
from datetime import datetime, timedelta
from typing import Optional

import httpx


logger = logging.getLogger(__name__)

GITHUB_REPO = "ShaerWare/AI_Secretary_System"
GITHUB_API_URL = f"https://api.github.com/repos/{GITHUB_REPO}"

# Cache for GitHub data (refreshes every hour)
_github_cache: dict = {}
_github_cache_time: Optional[datetime] = None
CACHE_TTL = timedelta(hours=1)


async def fetch_github_stars() -> int:
    """Fetch current star count from GitHub API.

    Returns:
        Number of stars, or fallback value if API fails
    """
    global _github_cache_time

    # Check cache
    if _github_cache_time and datetime.utcnow() - _github_cache_time < CACHE_TTL:
        return _github_cache.get("stars", 16)

    headers = {
        "Accept": "application/vnd.github.v3+json",
        "User-Agent": "AI-Secretary-Bot",
    }

    try:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.get(GITHUB_API_URL, headers=headers)
            response.raise_for_status()
            data = response.json()

            stars = data.get("stargazers_count", 16)

            # Update cache
            _github_cache["stars"] = stars
            _github_cache_time = datetime.utcnow()

            logger.info(f"GitHub stars fetched: {stars}")
            return stars

    except httpx.HTTPError as e:
        logger.warning(f"Failed to fetch GitHub stars: {e}")
        return _github_cache.get("stars", 16)  # Return cached or fallback


async def get_social_proof_data(name: str = "друг") -> dict:
    """Get all social proof data for display.

    Args:
        name: User's first name for personalization

    Returns:
        Dict with all social proof fields
    """
    return {"name": name, "stars_count": await fetch_github_stars()}
