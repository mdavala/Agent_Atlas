"""
Teams message handler.
Processes Graph webhook notifications, runs RAG, and replies only when confident.
If confidence is below threshold → stays silent (Mohan handles it).
"""

import re
from typing import Optional

import structlog

from .graph_client import GraphClient
from ..core.use_cases.query_rag import QueryRAGUseCase
from ..core.use_cases.route_message import RouteMessageUseCase, RoutingDecision
from ..slack_bot.guardrails import detect_greeting, detect_farewell, is_neysa_related

logger = structlog.get_logger()

# Simple HTML tag stripper for Teams message bodies
_HTML_TAG_RE = re.compile(r"<[^>]+>")
_MENTION_RE = re.compile(r'<at[^>]*>.*?</at>', re.IGNORECASE)


def _extract_text(body: dict) -> Optional[str]:
    """Extract clean plain text from a Teams message body dict."""
    content = body.get("content", "").strip()
    if not content:
        return None

    if body.get("contentType") == "html":
        # Strip @mentions first, then all HTML tags
        content = _MENTION_RE.sub("", content)
        content = _HTML_TAG_RE.sub("", content)
        content = content.strip()

    return content or None


async def process_teams_notification(
    notification: dict,
    graph_client: GraphClient,
    query_rag: QueryRAGUseCase,
    route_message: RouteMessageUseCase,
) -> None:
    """
    Core handler for a single Microsoft Graph change notification.

    Flow:
      1. Validate the notification is ours.
      2. Fetch the full message from Graph.
      3. Skip messages sent BY Mohan (avoid reply loops).
      4. Extract plain text.
      5. Run RAG query.
      6. Reply if confidence >= threshold; otherwise stay completely silent.
    """
    log = logger.bind(component="teams_handler")

    # Validate client state to ensure this notification is for us
    if notification.get("clientState") != "agent_atlas_teams":
        log.warning("Ignoring notification with unexpected clientState")
        return

    resource_data = notification.get("resourceData", {})
    chat_id = resource_data.get("chatId")
    message_id = resource_data.get("id")

    if not chat_id or not message_id:
        log.warning("Notification missing chatId or messageId", data=resource_data)
        return

    # Fetch the actual message content from Graph
    try:
        message = await graph_client.get_message(chat_id, message_id)
    except Exception as e:
        log.error("Failed to fetch Teams message", error=str(e), chat_id=chat_id)
        return

    # Skip non-standard message types (system messages, call ended, etc.)
    if message.get("messageType") != "message":
        return

    # Skip messages sent by Mohan himself to avoid reply loops
    from_user = message.get("from", {}) or {}
    sender_id = (
        (from_user.get("user") or {}).get("id")
        or (from_user.get("application") or {}).get("id")
    )
    if sender_id and sender_id == graph_client.my_user_id:
        log.debug("Skipping own message", chat_id=chat_id)
        return

    # Extract clean text
    text = _extract_text(message.get("body", {}))
    if not text:
        log.debug("Empty message body, skipping", chat_id=chat_id)
        return

    log.info("Processing Teams message", chat_id=chat_id, text=text[:100])

    # ── Greetings / farewells: reply gracefully, skip RAG ─────────────────
    greeting = detect_greeting(text)
    if greeting:
        log.info("Teams: greeting detected — responding gracefully", chat_id=chat_id)
        try:
            await graph_client.send_message(chat_id, greeting)
        except Exception as e:
            log.error("Failed to send Teams greeting", error=str(e))
        return

    farewell = detect_farewell(text)
    if farewell:
        log.info("Teams: farewell detected — responding gracefully", chat_id=chat_id)
        try:
            await graph_client.send_message(chat_id, farewell)
        except Exception as e:
            log.error("Failed to send Teams farewell", error=str(e))
        return

    # ── RAG query ──────────────────────────────────────────────────────────
    try:
        answer, confidence, chunks = await query_rag.execute(text)
    except Exception as e:
        log.error("RAG query failed for Teams message", error=str(e))
        return

    result = route_message.execute(text, answer, confidence, chunks)

    # ── Route: reply, or stay silent ──────────────────────────────────────
    if result.decision == RoutingDecision.ANSWER:
        log.info(
            "Teams: replying with RAG answer",
            confidence=f"{confidence:.0%}",
            chunks=len(chunks),
            chat_id=chat_id,
        )
        reply = f"{answer}\n\n_(Confidence: {confidence:.0%} | {len(chunks)} source(s))_"
        try:
            await graph_client.send_message(chat_id, reply)
        except Exception as e:
            log.error("Failed to send Teams reply", error=str(e), chat_id=chat_id)

    elif is_neysa_related(text):
        # Low confidence but in-domain — stay silent, let Mohan respond
        log.info(
            "Teams: staying silent (Neysa-related, low confidence — Mohan will respond)",
            confidence=f"{confidence:.0%}",
            chat_id=chat_id,
        )

    else:
        # Completely off-topic — stay silent (Teams is a passive monitor)
        log.info(
            "Teams: staying silent (off-topic question)",
            confidence=f"{confidence:.0%}",
            chat_id=chat_id,
        )
