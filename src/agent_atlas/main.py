"""
Entry point: starts Slack bot + APScheduler + FastAPI (+ optional Teams) in a single async process.
"""

import asyncio
import sys
import os

# Ensure the project root is on the path when run as a module
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import uvicorn
from .slack_bot.bot import start_slack_bot
from .api.app import app as fastapi_app
from .infrastructure.logger import setup_logging
from .config.settings import get_settings
import structlog

logger = structlog.get_logger()


async def _start_teams(settings, log) -> None:
    """
    Authenticate with Microsoft Graph, subscribe to Mohan's Teams messages,
    and wire the webhook handler. Runs once at startup; APScheduler renews
    the subscription every 50 min to stay within Graph's 60-min limit.
    """
    from .teams_bot.graph_client import GraphClient
    from .teams_bot.webhook import configure_webhook
    from .infrastructure.container import get_container

    graph_client = GraphClient(
        client_id=settings.teams_client_id,
        tenant_id=settings.teams_tenant_id,
    )

    # Authenticate (device code flow prints to terminal on first run)
    await graph_client.authenticate()

    # Wire the webhook router so it can call RAG + Graph
    container = get_container()
    configure_webhook(
        graph_client=graph_client,
        query_rag_use_case=container.query_rag_use_case(),
        route_message_use_case=container.route_message_use_case(),
    )

    # Subscribe to all messages in Mohan's chats
    await graph_client.create_subscription(settings.teams_notification_url)
    log.info("Teams: subscribed to personal chat messages")

    # Schedule subscription renewal every 50 minutes
    from apscheduler.schedulers.asyncio import AsyncIOScheduler
    renewal_scheduler = AsyncIOScheduler()
    renewal_scheduler.add_job(
        graph_client.renew_subscription,
        trigger="interval",
        minutes=50,
        id="teams_subscription_renewal",
    )
    renewal_scheduler.start()
    log.info("Teams: subscription renewal job scheduled (every 50 min)")


async def main():
    setup_logging()
    settings = get_settings()
    log = logger.bind(service="agent_atlas")
    log.info("Agent Atlas starting", model=settings.openai_model, embedder=settings.embedder_type)

    # Import scheduler here to avoid circular imports
    from scheduler.jobs import create_scheduler
    scheduler = create_scheduler()
    scheduler.start()
    log.info("Scheduler started — RAG refresh every Friday 3PM")

    # Start FastAPI in background
    config = uvicorn.Config(
        fastapi_app,
        host=settings.api_host,
        port=settings.api_port,
        log_level="warning",
    )
    server = uvicorn.Server(config)

    # Start Teams integration if enabled
    if settings.teams_enabled:
        if not settings.teams_client_id or not settings.teams_tenant_id or not settings.teams_notification_url:
            log.warning(
                "Teams integration enabled but missing config — skipping. "
                "Set TEAMS_CLIENT_ID, TEAMS_TENANT_ID, TEAMS_NOTIFICATION_URL in .env"
            )
        else:
            try:
                await _start_teams(settings, log)
            except Exception as e:
                log.error("Teams integration failed to start", error=str(e))

    # Run Slack bot + API concurrently
    await asyncio.gather(
        start_slack_bot(),
        server.serve(),
    )


if __name__ == "__main__":
    asyncio.run(main())
