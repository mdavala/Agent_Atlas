"""
APScheduler cron jobs.
RAG refresh runs every Friday at 3:00 PM local time.
After refresh, cache is invalidated so stale answers are evicted.
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
import structlog

logger = structlog.get_logger()


async def refresh_rag_database():
    """Full re-ingestion of Slack Canvas. Clears and rebuilds vector DB."""
    from src.agent_atlas.infrastructure.container import get_container
    from src.agent_atlas.slack_bot.handlers import _cache

    log = logger.bind(job="rag_refresh")
    log.info("Starting scheduled RAG refresh")

    try:
        container = get_container()
        ingest_uc = container.ingest_use_case()
        result = await ingest_uc.execute(full_refresh=True)
        log.info("RAG refresh complete", **result)

        # Invalidate query cache — answers may have changed
        _cache.invalidate()
        log.info("Query cache invalidated")

    except Exception as e:
        log.error("RAG refresh failed", error=str(e), exc_info=True)


def create_scheduler() -> AsyncIOScheduler:
    from src.agent_atlas.config.settings import get_settings
    settings = get_settings()
    scheduler = AsyncIOScheduler()

    scheduler.add_job(
        refresh_rag_database,
        trigger=CronTrigger(
            day_of_week=settings.rag_refresh_day,   # "fri"
            hour=settings.rag_refresh_hour,          # 15
            minute=settings.rag_refresh_minute,      # 0
        ),
        id="rag_friday_refresh",
        name="Weekly RAG Refresh (Friday 3PM)",
        replace_existing=True,
        misfire_grace_time=3600,  # Allow 1hr grace if system was sleeping
    )

    return scheduler
