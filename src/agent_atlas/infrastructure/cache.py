"""
In-memory LRU cache for RAG query results.
Identical query within TTL returns instantly — zero LLM/DB round trips.
Swap to Redis: implement RedisCache with same interface.
"""

import time
import hashlib
from collections import OrderedDict
from typing import Optional, Tuple, List
from ..core.entities.query_result import QueryResult


class QueryCache:
    def __init__(self, max_size: int = 256, ttl_seconds: int = 300):
        self.max_size = max_size
        self.ttl = ttl_seconds
        self._cache: OrderedDict[str, Tuple[float, str, float, List[QueryResult]]] = OrderedDict()

    def _key(self, question: str) -> str:
        return hashlib.md5(question.lower().strip().encode()).hexdigest()

    def get(self, question: str) -> Optional[Tuple[str, float, List[QueryResult]]]:
        key = self._key(question)
        if key not in self._cache:
            return None
        timestamp, answer, confidence, chunks = self._cache[key]
        if time.time() - timestamp > self.ttl:
            del self._cache[key]
            return None
        self._cache.move_to_end(key)  # LRU: mark as recently used
        return answer, confidence, chunks

    def set(self, question: str, answer: str, confidence: float, chunks: List[QueryResult]):
        key = self._key(question)
        if key in self._cache:
            self._cache.move_to_end(key)
        self._cache[key] = (time.time(), answer, confidence, chunks)
        if len(self._cache) > self.max_size:
            self._cache.popitem(last=False)  # Evict LRU

    def invalidate(self):
        """Call after RAG refresh to clear stale answers."""
        self._cache.clear()
