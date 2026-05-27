"""
Quick RAG test — no server needed, no Slack bot needed.
Runs: embed query → retrieve from Qdrant → generate answer via OpenAI.

Usage:
    # Test with a specific question:
    python scripts/test_rag.py "does neysa velocis support auto scaling?"

    # Run default battery of FAQ questions:
    python scripts/test_rag.py
"""
import asyncio
import sys
import os
import logging

# Suppress all INFO/DEBUG logs — show only the answer
logging.disable(logging.WARNING)

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.agent_atlas.infrastructure.logger import setup_logging
from src.agent_atlas.infrastructure.container import get_container
from src.agent_atlas.core.use_cases.route_message import RoutingDecision

DEFAULT_QUESTIONS = [
    "Does Neysa Velocis support auto scaling of worker nodes?",
    "Which GPU models are available in production?",
    "Does Neysa Velocis support object storage?",
    "What is the pricing model for GPU nodes?",
    "Where are the servers hosted?",
]


async def run_query(question: str):
    container = get_container()

    count = await container.vector_store().count()
    if count == 0:
        print("\n⚠️  Vector DB is empty — run `make ingest` first!")
        return

    print(f"\n{'='*60}")
    print(f"❓ {question}")
    print(f"{'='*60}")
    print(f"   (DB has {count} vectors)")

    query_uc = container.query_rag_use_case()
    answer, confidence, chunks = await query_uc.execute(question)

    router = container.route_message_use_case()
    result = router.execute(question, answer, confidence, chunks)

    print(f"\n{answer}")
    print(f"\n— Confidence: {confidence:.0%} | {'✅ Answered' if result.decision == RoutingDecision.ANSWER else '🔔 Escalated to Mohan'}")
    print()


async def main():
    setup_logging()

    # Single question passed as CLI arg
    if len(sys.argv) > 1:
        question = " ".join(sys.argv[1:])
        await run_query(question)
        return

    # Default: run all sample questions
    print("🧪 Agent Atlas — RAG Test Suite")
    container = get_container()
    try:
        count = await container.vector_store().count()
    except Exception as e:
        print(f"❌ Cannot reach Qdrant: {e}")
        print("   Make sure Docker is running: docker-compose up -d")
        return

    if count == 0:
        print("⚠️  Vector DB is empty. Run `make ingest` first.")
        return

    for q in DEFAULT_QUESTIONS:
        await run_query(q)

    print("✅ All tests complete.")


async def shutdown(container):
    """Close open connections cleanly to suppress asyncio warnings."""
    embedder = container.embedder()
    if hasattr(embedder, "close"):
        await embedder.close()


async def run():
    await main()
    from src.agent_atlas.infrastructure.container import get_container
    await shutdown(get_container())


if __name__ == "__main__":
    asyncio.run(run())
