"""
BM25 sparse retrieval index with pickle persistence.
Complements dense Qdrant search — great for exact keyword matches
(product names, acronyms, model numbers) where cosine similarity struggles.
"""
import re
import pickle
from pathlib import Path
from typing import List, Optional

from rank_bm25 import BM25Okapi

from ..core.entities.chunk import Chunk
from ..core.entities.query_result import QueryResult
import structlog

logger = structlog.get_logger()

# Project root: bm25_store.py → infrastructure/ → agent_atlas/ → src/ → agent_atlas/
_PROJECT_ROOT = Path(__file__).resolve().parents[3]
_INDEX_PATH = _PROJECT_ROOT / "data" / "bm25_index.pkl"


def _tokenize(text: str) -> List[str]:
    """Simple whitespace + punctuation tokenizer (lowercase)."""
    return re.findall(r"\w+", text.lower())


class BM25Store:
    """
    Sparse BM25Okapi index over all ingested chunks.
    Persists to disk so it survives process restarts without re-ingestion.

    Usage:
        store = BM25Store()                 # auto-loads saved index
        store.build(chunks)                 # rebuilds + saves
        results = store.search(query, k=5)  # keyword retrieval
    """

    def __init__(self, index_path: Path = _INDEX_PATH):
        self.index_path = index_path
        self._bm25: Optional[BM25Okapi] = None
        self._chunks: List[Chunk] = []
        self._load_if_exists()

    # ─────────────────────────── persistence ────────────────────────────

    def _load_if_exists(self) -> None:
        if not self.index_path.exists():
            return
        try:
            with open(self.index_path, "rb") as f:
                data = pickle.load(f)
            self._bm25 = data["bm25"]
            self._chunks = data["chunks"]
            logger.info(
                "BM25 index loaded",
                path=str(self.index_path),
                docs=len(self._chunks),
            )
        except Exception as e:
            logger.warning("Failed to load BM25 index — will rebuild on next ingest", error=str(e))

    def _save(self) -> None:
        self.index_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.index_path, "wb") as f:
            pickle.dump({"bm25": self._bm25, "chunks": self._chunks}, f)
        logger.info("BM25 index saved", path=str(self.index_path), docs=len(self._chunks))

    # ─────────────────────────── public API ─────────────────────────────

    def build(self, chunks: List[Chunk]) -> None:
        """Build (or rebuild) BM25 index from chunks and persist to disk."""
        self._chunks = list(chunks)
        tokenized_corpus = [_tokenize(c.content) for c in self._chunks]
        self._bm25 = BM25Okapi(tokenized_corpus)
        self._save()
        logger.info("BM25 index built", docs=len(self._chunks))

    def search(self, query: str, top_k: int = 5) -> List[QueryResult]:
        """
        Search index for query.
        Returns QueryResult list with scores normalized to [0, 1].
        """
        if not self.is_ready:
            return []

        tokens = _tokenize(query)
        raw_scores = self._bm25.get_scores(tokens)

        # Sort descending and keep top_k
        indexed = sorted(enumerate(raw_scores), key=lambda x: x[1], reverse=True)[:top_k]

        # Normalize against max score so scores are comparable with dense scores
        max_score = indexed[0][1] if indexed else 0.0
        if max_score <= 0:
            return []

        results = []
        for idx, score in indexed:
            if score <= 0:
                continue
            chunk = self._chunks[idx]
            results.append(
                QueryResult(
                    chunk_id=chunk.id,
                    document_id=chunk.document_id,
                    content=chunk.content,
                    score=float(score) / float(max_score),  # 0–1 normalized
                    metadata=chunk.metadata,
                )
            )
        return results

    @property
    def is_ready(self) -> bool:
        return self._bm25 is not None and len(self._chunks) > 0
