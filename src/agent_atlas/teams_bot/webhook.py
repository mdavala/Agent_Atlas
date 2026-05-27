"""
FastAPI router for Microsoft Graph webhook notifications.

Graph sends two types of requests:
  1. GET /teams/webhook?validationToken=... → must return the token as plain text (200)
     This happens when you create a subscription.
  2. POST /teams/webhook → change notification with new messages.
     Must return 202 within 30 seconds or Graph will retry.
"""

import asyncio
from typing import Optional

from fastapi import APIRouter, Query, Request, Response
import structlog

logger = structlog.get_logger()

router = APIRouter(prefix="/teams", tags=["teams"])

# Set during startup via configure_webhook()
_graph_client = None
_query_rag_use_case = None
_route_message_use_case = None


def configure_webhook(graph_client, query_rag_use_case, route_message_use_case) -> None:
    """Wire up dependencies from main.py after startup."""
    global _graph_client, _query_rag_use_case, _route_message_use_case
    _graph_client = graph_client
    _query_rag_use_case = query_rag_use_case
    _route_message_use_case = route_message_use_case


@router.get("/webhook")
async def validate_webhook(
    validationToken: Optional[str] = Query(default=None),
):
    """
    Microsoft Graph subscription validation handshake.
    Graph sends this GET when you POST to /subscriptions.
    Must echo the validationToken back as plain text with 200.
    """
    if validationToken:
        logger.bind(component="teams_webhook").info(
            "Graph subscription validation received"
        )
        return Response(content=validationToken, media_type="text/plain", status_code=200)
    return {"status": "teams webhook active"}


@router.post("/webhook")
async def receive_notification(request: Request):
    """
    Receive Microsoft Graph change notifications.
    Returns 202 immediately and processes each notification in the background.
    """
    log = logger.bind(component="teams_webhook")

    try:
        body = await request.json()
    except Exception as e:
        log.error("Failed to parse notification body", error=str(e))
        return Response(status_code=202)

    notifications = body.get("value", [])
    log.info("Notifications received", count=len(notifications))

    for notification in notifications:
        asyncio.create_task(_dispatch(notification))

    # Must return 202 quickly — Graph retries if we take >30s
    return Response(status_code=202)


async def _dispatch(notification: dict) -> None:
    """Fire-and-forget wrapper that guards against uncaught exceptions."""
    if _graph_client is None:
        return
    try:
        from .handler import process_teams_notification
        await process_teams_notification(
            notification,
            _graph_client,
            _query_rag_use_case,
            _route_message_use_case,
        )
    except Exception as e:
        logger.bind(component="teams_webhook").error(
            "Unhandled error in Teams notification handler", error=str(e)
        )
