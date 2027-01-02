"""Procurement startup: which knowledge collections are uploaded catalogs."""

import logging


logger = logging.getLogger(__name__)


async def init_catalogs() -> None:
    from modules.procurement.catalogs import catalog_service

    try:
        count = await catalog_service.load()
        if count:
            logger.info("Uploaded product catalogs: %d", count)
    except Exception:
        logger.exception("Uploaded product catalogs were not loaded")
