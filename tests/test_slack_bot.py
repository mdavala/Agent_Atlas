"""Unit tests for core domain logic — no external dependencies needed."""
import pytest
from src.agent_atlas.core.use_cases.route_message import (
    RouteMessageUseCase, RoutingDecision
)
from src.agent_atlas.core.use_cases.ingest_documents import ChunkingStrategy
from src.agent_atlas.infrastructure.cache import QueryCache


class TestRouteMessageUseCase:
    def setup_method(self):
        self.router = RouteMessageUseCase(confidence_threshold=0.72)

    def test_high_confidence_routes_to_answer(self):
        result = self.router.execute(
            question="What is Neysa?",
            answer="Neysa is an AI platform.",
            confidence=0.85,
            retrieved_chunks=[],
        )
        assert result.decision == RoutingDecision.ANSWER

    def test_low_confidence_escalates(self):
        result = self.router.execute(
            question="What is the meaning of life?",
            answer="42",
            confidence=0.50,
            retrieved_chunks=[],
        )
        assert result.decision == RoutingDecision.ESCALATE

    def test_exactly_at_threshold_answers(self):
        result = self.router.execute(
            question="Test?",
            answer="Answer.",
            confidence=0.72,
            retrieved_chunks=[],
        )
        assert result.decision == RoutingDecision.ANSWER

    def test_insufficient_context_always_escalates(self):
        result = self.router.execute(
            question="Unknown question?",
            answer="INSUFFICIENT_CONTEXT",
            confidence=0.99,
            retrieved_chunks=[],
        )
        assert result.decision == RoutingDecision.ESCALATE


class TestChunkingStrategy:
    def setup_method(self):
        self.chunker = ChunkingStrategy(chunk_size=100, chunk_overlap=20)

    def test_short_text_returns_single_chunk(self):
        text = "This is a short text."
        chunks = self.chunker.split(text)
        assert len(chunks) == 1
        assert chunks[0] == text

    def test_long_text_splits_into_multiple_chunks(self):
        text = "sentence one. " * 20  # ~280 chars
        chunks = self.chunker.split(text)
        assert len(chunks) > 1
        for chunk in chunks:
            assert len(chunk) <= 100 + 20  # Some slack for separator

    def test_empty_text_returns_empty_list(self):
        chunks = self.chunker.split("")
        assert chunks == []

    def test_paragraphs_split_on_double_newline(self):
        text = "Para one.\n\nPara two.\n\nPara three."
        # With chunk_size=100, all fit in one chunk; test just that it works
        chunks = self.chunker.split(text)
        assert len(chunks) >= 1
        full = " ".join(chunks)
        assert "Para one" in full
        assert "Para three" in full


class TestQueryCache:
    def setup_method(self):
        self.cache = QueryCache(max_size=3, ttl_seconds=60)

    def test_cache_miss_returns_none(self):
        assert self.cache.get("unknown question") is None

    def test_cache_hit_returns_value(self):
        self.cache.set("question", "answer", 0.9, [])
        result = self.cache.get("question")
        assert result is not None
        answer, confidence, chunks = result
        assert answer == "answer"
        assert confidence == 0.9

    def test_case_insensitive_key(self):
        self.cache.set("What is Neysa?", "answer", 0.9, [])
        result = self.cache.get("what is neysa?")
        assert result is not None

    def test_lru_eviction(self):
        self.cache.set("q1", "a1", 0.9, [])
        self.cache.set("q2", "a2", 0.9, [])
        self.cache.set("q3", "a3", 0.9, [])
        self.cache.set("q4", "a4", 0.9, [])  # Should evict q1
        assert self.cache.get("q1") is None
        assert self.cache.get("q4") is not None

    def test_invalidate_clears_all(self):
        self.cache.set("q1", "a1", 0.9, [])
        self.cache.set("q2", "a2", 0.9, [])
        self.cache.invalidate()
        assert self.cache.get("q1") is None
        assert self.cache.get("q2") is None
