from typing import List
from openai import AsyncOpenAI
from ...core.ports.embedder import BaseEmbedder
import structlog

logger = structlog.get_logger()


class OpenAIEmbedder(BaseEmbedder):
    """
    ADAPTER: OpenAI text-embedding-3-small.
    Dimension: 1536. Swap to nomic: set EMBEDDER_TYPE=nomic_ollama in .env.
    """

    DIMENSIONS = {
        "text-embedding-3-small": 1536,
        "text-embedding-3-large": 3072,
        "text-embedding-ada-002": 1536,
    }

    def __init__(self, api_key: str, model: str = "text-embedding-3-small"):
        self.client = AsyncOpenAI(api_key=api_key)
        self._model = model

    async def embed_texts(self, texts: List[str]) -> List[List[float]]:
        response = await self.client.embeddings.create(
            model=self._model,
            input=texts,
        )
        return [item.embedding for item in response.data]

    async def embed_query(self, text: str) -> List[float]:
        result = await self.embed_texts([text])
        return result[0]

    @property
    def dimension(self) -> int:
        return self.DIMENSIONS.get(self._model, 1536)

    @property
    def model_name(self) -> str:
        return f"{self._model}@openai"
