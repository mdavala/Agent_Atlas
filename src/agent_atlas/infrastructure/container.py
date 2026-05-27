"""
Dependency Injection Container.
ALL adapter instantiation happens HERE.
To swap Qdrant → Weaviate: add WeaviateVectorStore to vector_stores/,
then change one line in this file. Core domain is untouched.
"""

from functools import lru_cache
from ..config.settings import Settings, get_settings
from ..core.ports.embedder import BaseEmbedder
from ..core.ports.vector_store import BaseVectorStore
from ..core.ports.llm import BaseLLM
from ..core.ports.data_loader import BaseDataLoader
from ..core.use_cases.ingest_documents import IngestDocumentsUseCase
from ..core.use_cases.query_rag import QueryRAGUseCase
from ..core.use_cases.route_message import RouteMessageUseCase


class Container:
    def __init__(self, settings: Settings):
        self.settings = settings
        self._embedder: BaseEmbedder | None = None
        self._vector_store: BaseVectorStore | None = None
        self._llm: BaseLLM | None = None
        self._loader: BaseDataLoader | None = None
        self._bm25_store = None

    def embedder(self) -> BaseEmbedder:
        if self._embedder is None:
            if self.settings.embedder_type == "nomic_ollama":
                from ..adapters.embedders.nomic_ollama import NomicOllamaEmbedder
                self._embedder = NomicOllamaEmbedder(
                    base_url=self.settings.ollama_base_url,
                    model=self.settings.ollama_embed_model,
                )
            elif self.settings.embedder_type == "openai":
                from ..adapters.embedders.openai_embedder import OpenAIEmbedder
                self._embedder = OpenAIEmbedder(
                    api_key=self.settings.openai_api_key,
                    model=self.settings.openai_embedding_model,
                )
            else:
                raise ValueError(f"Unknown embedder_type: {self.settings.embedder_type}")
        return self._embedder

    def vector_store(self) -> BaseVectorStore:
        if self._vector_store is None:
            if self.settings.vector_store_type == "qdrant":
                from ..adapters.vector_stores.qdrant_store import QdrantVectorStore
                self._vector_store = QdrantVectorStore(
                    url=self.settings.qdrant_url,
                    collection_name=self.settings.qdrant_collection,
                )
            else:
                raise ValueError(f"Unknown vector_store_type: {self.settings.vector_store_type}")
        return self._vector_store

    def llm(self) -> BaseLLM:
        if self._llm is None:
            from ..adapters.llm.openai_llm import OpenAILLM
            self._llm = OpenAILLM(
                api_key=self.settings.openai_api_key,
                model=self.settings.openai_model,
            )
        return self._llm

    def bm25_store(self):
        if self._bm25_store is None:
            from .bm25_store import BM25Store
            self._bm25_store = BM25Store()
        return self._bm25_store

    def data_loader(self) -> BaseDataLoader:
        if self._loader is None:
            from ..adapters.data_loaders.slack_canvas_loader import SlackCanvasLoader
            self._loader = SlackCanvasLoader(
                bot_token=self.settings.slack_bot_token,
                file_id=self.settings.slack_canvas_file_id,
            )
        return self._loader

    def ingest_use_case(self) -> IngestDocumentsUseCase:
        return IngestDocumentsUseCase(
            loader=self.data_loader(),
            embedder=self.embedder(),
            vector_store=self.vector_store(),
            chunk_size=self.settings.chunk_size,
            chunk_overlap=self.settings.chunk_overlap,
            bm25_store=self.bm25_store(),
        )

    def query_rag_use_case(self) -> QueryRAGUseCase:
        return QueryRAGUseCase(
            embedder=self.embedder(),
            vector_store=self.vector_store(),
            llm=self.llm(),
            top_k=self.settings.top_k_retrieval,
            bm25_store=self.bm25_store(),
            use_query_decomposition=True,
        )

    def route_message_use_case(self) -> RouteMessageUseCase:
        return RouteMessageUseCase(
            confidence_threshold=self.settings.confidence_threshold
        )


@lru_cache()
def get_container() -> Container:
    return Container(settings=get_settings())
