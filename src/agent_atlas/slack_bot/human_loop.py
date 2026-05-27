from typing import List
from ..config.settings import get_settings
from ..core.entities.query_result import QueryResult


async def notify_mohan_for_escalation(
    client,
    question: str,
    from_user: str,
    confidence: float,
    top_chunks: List[QueryResult],
):
    """
    DMs Mohan with the question, who asked, confidence score,
    and the best context the system found — so he can reply quickly.
    """
    settings = get_settings()

    context_preview = ""
    if top_chunks:
        best = top_chunks[0]
        preview = best.content[:300].replace("\n", " ")
        context_preview = f"\n\n📄 *Best context I found (score: {best.score:.2f}):*\n>{preview}..."

    message = (
        f"🔔 *Agent Atlas — Escalation Alert*\n\n"
        f"*Question from* <@{from_user}>:\n"
        f">{question}\n\n"
        f"*My confidence:* {confidence:.0%} _(below threshold)_"
        f"{context_preview}\n\n"
        f"👆 Please reply to them directly — I couldn't answer with confidence."
    )

    await client.chat_postMessage(
        channel=settings.mohan_slack_user_id,
        text=message,
        mrkdwn=True,
    )
