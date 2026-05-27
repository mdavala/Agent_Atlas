from typing import List, Optional
from qdrant_client import AsyncQdrantClient
from qdrant_client.models import (
    Distance, VectorParams, PointStruct, ScoredPoint,
)
from ...core.ports.vector_store import BaseVectorStore
from ...core.entities.chunk import Chunk
from ...core.entities.query_result import QueryResult
import structlog

logger = structlog.get_logger()


class QdrantVectorStore(BaseVectorStore):
    """
    ADAPTER: Qdrant vector store. Compatible with qdrant-client >= 1.7.
    Swap to Weaviate: create WeaviateVectorStore(BaseVectorStore) — done.
    """

    def __init__(self, url: str, collection_name: str):
        self.client = AsyncQdrantClient(url=url, timeout=10)
        self.collection_name = collection_name

    async def ensure_collection(self, vector_size: int) -> None:
        collections = await self.client.get_collections()
        names = [c.name for c in collections.collections]
        if self.collection_name not in names:
            await self.client.create_collection(
                collection_name=self.collection_name,
                vectors_config=VectorParams(
                    size=vector_size,
                    distance=Distance.COSINE,
                ),
            )
            logger.info("Collection created", name=self.collection_name, dim=vector_size)

    async def delete_collection(self) -> None:
        try:
            await self.client.delete_collection(self.collection_name)
            logger.info("Collection deleted", name=self.collection_name)
        except Exception:
            pass  # Collection may not exist yet

    async def upsert(self, chunks: List[Chunk]) -> None:
        points = [
            PointStruct(
                id=abs(hash(chunk.id)) % (2**63),  # Qdrant needs int or UUID
                vector=chunk.embedding,
                payload={
                    "chunk_id": chunk.id,
                    "document_id": chunk.document_id,
                    "content": chunk.content,
                    "chunk_index": chunk.chunk_index,
                    **chunk.metadata,
                },
            )
            for chunk in chunks
        ]
        batch_size = 100
        for i in range(0, len(points), batch_size):
            batch = points[i:i + batch_size]
            await self.client.upsert(
                collection_name=self.collection_name,
                points=batch,
                wait=True,
            )
        logger.info("Upserted chunks", count=len(chunks))

    async def search(
        self,
        query_vector: List[float],
        top_k: int = 5,
        score_threshold: Optional[float] = None,
    ) -> List[QueryResult]:
        # qdrant-client >= 1.7 replaced .search() with .query_points()
        kwargs = dict(
            collection_name=self.collection_name,
            query=query_vector,
            limit=top_k,
            with_payload=True,
        )
        if score_threshold is not None:
            kwargs["score_threshold"] = score_threshold

        response = await self.client.query_points(**kwargs)

        # query_points returns a QueryResponse; results live in .points
        points: List[ScoredPoint] = response.points

        return [
            QueryResult(
                chunk_id=p.payload.get("chunk_id", str(p.id)),
                document_id=p.payload.get("document_id", ""),
                content=p.payload.get("content", ""),
                score=p.score,
                metadata={k: v for k, v in p.payload.items()
                           if k not in ("chunk_id", "document_id", "content")},
            )
            for p in points
        ]

    async def count(self) -> int:
        try:
            info = await self.client.get_collection(self.collection_name)
            return info.points_count or 0
        except Exception:
            return 0
