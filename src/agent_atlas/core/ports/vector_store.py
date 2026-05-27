from abc import ABC, abstractmethod
from typing import List, Optional
from ..entities.chunk import Chunk
from ..entities.query_result import QueryResult


class BaseVectorStore(ABC):
    """
    PORT: Vector store interface.
    Swap Qdrant ↔ Weaviate ↔ Pinecone = zero core changes.
    """

    @abstractmethod
    async def upsert(self, chunks: List[Chunk]) -> None:
        """Insert or update chunks with their embeddings."""
        ...

    @abstractmethod
    async def search(
        self,
        query_vector: List[float],
        top_k: int = 5,
        score_threshold: Optional[float] = None,
    ) -> List[QueryResult]:
        """Dense vector similarity search. Returns results with scores."""
        ...

    @abstractmethod
    async def delete_collection(self) -> None:
        """Drop and recreate the collection. Used during full re-ingestion."""
        ...

    @abstractmethod
    async def ensure_collection(self, vector_size: int) -> None:
        """Create collection if it doesn't exist. Idempotent."""
        ...

    @abstractmethod
    async def count(self) -> int:
        """Return total number of vectors stored."""
        ...
