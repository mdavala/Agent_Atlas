from abc import ABC, abstractmethod
from typing import List


class BaseEmbedder(ABC):
    """
    PORT: Embedding interface.
    Swap nomic ↔ OpenAI ↔ any future model = zero core changes.
    """

    @abstractmethod
    async def embed_texts(self, texts: List[str]) -> List[List[float]]:
        """Batch embed multiple texts. Prefer batching for throughput."""
        ...

    @abstractmethod
    async def embed_query(self, text: str) -> List[float]:
        """Embed a single query. May use a different prompt prefix than embed_texts."""
        ...

    @property
    @abstractmethod
    def dimension(self) -> int:
        """Vector dimension. Used to configure vector store collection."""
        ...

    @property
    @abstractmethod
    def model_name(self) -> str:
        """Human-readable model identifier for logging and metadata."""
        ...
