"""Run this once to do the initial RAG ingestion from Slack Canvas."""
import asyncio
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.agent_atlas.infrastructure.logger import setup_logging
from src.agent_atlas.infrastructure.container import get_container


async def main():
    setup_logging()
    container = get_container()
    print("🔄 Starting ingestion from Slack Canvas...")
    result = await container.ingest_use_case().execute(full_refresh=True)
    print(f"✅ Done! Documents: {result['documents']} | Chunks: {result['chunks']} | Vectors: {result['vectors']}")


if __name__ == "__main__":
    asyncio.run(main())
