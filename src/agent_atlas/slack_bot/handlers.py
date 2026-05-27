from ..infrastructure.container import get_container
from ..infrastructure.cache import QueryCache
from ..core.use_cases.route_message import RoutingDecision
from .human_loop import notify_mohan_for_escalation
from .guardrails import detect_greeting, detect_farewell, is_neysa_related, off_topic_response
import structlog

logger = structlog.get_logger()

_cache = QueryCache(max_size=256, ttl_seconds=300)


async def handle_message(message: dict, say, client):
    """
    Main message handler. Fires on every DM or @mention to the bot.

    Flow:
      1. Ignore empty / bot messages.
      2. Greeting → friendly welcome response, no RAG.
      3. Farewell → graceful goodbye, no RAG.
      4. Cache hit → instant response.
      5. RAG query.
      6. High confidence → answer directly.
      7. Low confidence + Neysa-related → escalate to Mohan.
      8. Low confidence + off-topic → professional decline, no escalation.
    """
    user_id = message.get("user")
    text = message.get("text", "").strip()
    channel = message.get("channel")

    if not text or message.get("bot_id"):
        return  # Ignore bot messages and empty messages

    log = logger.bind(user=user_id, channel=channel, question=text[:80])
    log.info("Message received")

    # ── Step 1: Greetings ──────────────────────────────────────────────────
    greeting = detect_greeting(text)
    if greeting:
        log.info("Greeting detected — responding gracefully")
        await say(greeting)
        return

    # ── Step 2: Farewells ──────────────────────────────────────────────────
    farewell = detect_farewell(text)
    if farewell:
        log.info("Farewell detected — responding gracefully")
        await say(farewell)
        return

    # Show typing indicator for longer queries
    await client.reactions_add(channel=channel, timestamp=message["ts"], name="eyes")

    container = get_container()

    # ── Step 3: Cache hit ──────────────────────────────────────────────────
    cached = _cache.get(text)
    if cached:
        answer, confidence, _ = cached
        log.info("Cache hit", confidence=confidence)
        await say(f"{answer}\n\n_(answered from cache)_")
        await client.reactions_remove(channel=channel, timestamp=message["ts"], name="eyes")
        return

    # ── Step 4: RAG query ──────────────────────────────────────────────────
    try:
        query_uc = container.query_rag_use_case()
        answer, confidence, chunks = await query_uc.execute(text)
        _cache.set(text, answer, confidence, chunks)
    except Exception as e:
        log.error("RAG query failed", error=str(e))
        await say("⚠️ I ran into a technical issue. Please try again in a moment.")
        await client.reactions_remove(channel=channel, timestamp=message["ts"], name="eyes")
        return

    # ── Step 5: Route ──────────────────────────────────────────────────────
    router = container.route_message_use_case()
    result = router.execute(text, answer, confidence, chunks)

    await client.reactions_remove(channel=channel, timestamp=message["ts"], name="eyes")

    if result.decision == RoutingDecision.ANSWER:
        log.info("Answering directly", confidence=confidence)
        await say(
            f"{answer}\n\n"
            f"_Confidence: {confidence:.0%} | Sources: {len(chunks)} chunk(s)_"
        )

    elif is_neysa_related(text):
        # Low confidence but in-domain → escalate to Mohan
        log.info("Escalating to Mohan (low confidence, Neysa-related)", confidence=confidence)
        await say(
            "🤔 I found some relevant information but I'm not confident enough to give you "
            "a reliable answer on this one. I've flagged it for Mohan and he'll get back to you!"
        )
        await notify_mohan_for_escalation(
            client=client,
            question=text,
            from_user=user_id,
            confidence=confidence,
            top_chunks=chunks[:2],
        )

    else:
        # Low confidence and off-topic → decline professionally, no escalation
        log.info("Off-topic question — declining gracefully", confidence=confidence)
        await say(off_topic_response())
