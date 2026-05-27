import asyncio
import aiohttp
from typing import List
from ...core.ports.embedder import BaseEmbedder
import structlog

logger = structlog.get_logger()


class NomicOllamaEmbedder(BaseEmbedder):
    """
    ADAPTER: nomic-embed-text via Ollama HTTP API.
    Runs 100% local on MacBook via Apple Silicon Metal acceleration.
    Dimension: 768. Context: 8192 tokens.
    """

    DIMENSION = 768
    # Ollama prefix tokens that improve retrieval accuracy
    DOCUMENT_PREFIX = "search_document: "
    QUERY_PREFIX = "search_query: "

    def __init__(self, base_url: str = "http://localhost:11434", model: str = "nomic-embed-text"):
        self.base_url = base_url.rstrip("/")
        self._model = model
        self._session: aiohttp.ClientSession | None = None

    async def _get_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            timeout = aiohttp.ClientTimeout(total=30)
            self._session = aiohttp.ClientSession(timeout=timeout)
        return self._session

    async def close(self) -> None:
        """Cleanly close the aiohttp session. Call on app shutdown."""
        if self._session and not self._session.closed:
            await self._session.close()
            self._session = None

    async def _embed_single(self, session: aiohttp.ClientSession, text: str) -> List[float]:
        payload = {"model": self._model, "prompt": text}
        async with session.post(f"{self.base_url}/api/embeddings", json=payload) as resp:
            resp.raise_for_status()
            data = await resp.json()
            return data["embedding"]

    async def _embed(self, texts: List[str]) -> List[List[float]]:
        session = await self._get_session()
        # Ollama processes one at a time; fire concurrently for speed
        tasks = [self._embed_single(session, text) for text in texts]
        return list(await asyncio.gather(*tasks))

    async def embed_texts(self, texts: List[str]) -> List[List[float]]:
        # Prepend document prefix for better asymmetric search quality
        prefixed = [self.DOCUMENT_PREFIX + t for t in texts]
        return await self._embed(prefixed)

    async def embed_query(self, text: str) -> List[float]:
        # Queries use a different prefix — nomic-embed-text is asymmetric
        prefixed = self.QUERY_PREFIX + text
        result = await self._embed([prefixed])
        return result[0]

    @property
    def dimension(self) -> int:
        return self.DIMENSION

    @property
    def model_name(self) -> str:
        return "nomic-embed-text@ollama"
