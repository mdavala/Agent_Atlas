"""
Agentic Hybrid RAG Query Pipeline.

Architecture:
  1. Query decomposition — LLM generates 2 alternative phrasings of the question
  2. Parallel hybrid retrieval — for each query variant:
       a. Dense search   (Qdrant cosine similarity)
       b. Sparse search  (BM25 keyword match)
  3. Reciprocal Rank Fusion — merge all result lists into a single ranked list
  4. Generate answer with merged context
  5. Confidence scoring — based on RRF-fused scores + LLM certainty signal

Why this is better than plain dense search:
  - Dense catches semantic synonyms ("auto scaling" ↔ "dynamic worker provisioning")
  - BM25  catches exact product names / acronyms ("L4 GPU", "VKE", "NVMe")
  - Query decomposition surfaces answers buried under different phrasing
  - RRF is rank-stable and handles partial overlaps gracefully
"""

import asyncio
from typing import List, Tuple, Optional

from ..ports.embedder import BaseEmbedder
from ..ports.vector_store import BaseVectorStore
from ..ports.llm import BaseLLM, Message
from ..entities.query_result import QueryResult
import structlog

logger = structlog.get_logger()

# ──────────────────────────────────────────────────────────────────────────────
# Prompts
# ──────────────────────────────────────────────────────────────────────────────

RAG_SYSTEM_PROMPT = """You are Agent Atlas, Mohan's personal AI assistant for Neysa Velocis platform questions.
Answer questions using ONLY the provided context from the knowledge base.
Be concise, direct, and professional.
If the context does not contain enough information to answer confidently, respond with exactly:
INSUFFICIENT_CONTEXT

Context:
{context}
"""

DECOMPOSE_PROMPT = """You are a search query optimizer. Given a user question, generate 2 alternative search queries that:
- Use different phrasings or synonyms
- Focus on different aspects of the question
- Help retrieve relevant information that the original query might miss

Output ONLY the 2 alternative queries, one per line. No numbering, no explanation.

User question: {question}"""


# ──────────────────────────────────────────────────────────────────────────────
# Reciprocal Rank Fusion
# ──────────────────────────────────────────────────────────────────────────────

def reciprocal_rank_fusion(
    result_lists: List[List[QueryResult]],
    k: int = 60,
) -> List[QueryResult]:
    """
    Merge multiple ranked result lists using Reciprocal Rank Fusion.

    RRF score = Σ 1 / (k + rank_i)
    Higher score = higher merged rank. k=60 is the standard from the original paper.

    Returns deduplicated list sorted by fused score descending.
    """
    scores: dict[str, float] = {}
    best: dict[str, QueryResult] = {}

    for result_list in result_lists:
        for rank, result in enumerate(result_list, start=1):
            cid = result.chunk_id
            scores[cid] = scores.get(cid, 0.0) + 1.0 / (k + rank)
            # Keep the result with the highest individual score as representative
            if cid not in best or result.score > best[cid].score:
                best[cid] = result

    # Sort by RRF score descending
    ranked_ids = sorted(scores.keys(), key=lambda cid: scores[cid], reverse=True)

    # Normalize fused scores to [0, 1]
    max_fused = scores[ranked_ids[0]] if ranked_ids else 1.0
    results = []
    for cid in ranked_ids:
        r = best[cid]
        results.append(QueryResult(
            chunk_id=r.chunk_id,
            document_id=r.document_id,
            content=r.content,
            score=scores[cid] / max_fused,
            metadata=r.metadata,
        ))

    return results


# ──────────────────────────────────────────────────────────────────────────────
# Use case
# ──────────────────────────────────────────────────────────────────────────────

class QueryRAGUseCase:
    """
    Orchestrates agentic hybrid RAG retrieval.
    Operates ONLY on abstract ports — zero concrete adapter knowledge.
    """

    def __init__(
        self,
        embedder: BaseEmbedder,
        vector_store: BaseVectorStore,
        llm: BaseLLM,
        top_k: int = 5,
        bm25_store=None,  # Optional[BM25Store] — injected from container
        use_query_decomposition: bool = True,
    ):
        self.embedder = embedder
        self.vector_store = vector_store
        self.llm = llm
        self.top_k = top_k
        self.bm25_store = bm25_store
        self.use_query_decomposition = use_query_decomposition

    # ─────────────────── public entry point ──────────────────────────────

    async def execute(self, question: str) -> Tuple[str, float, List[QueryResult]]:
        """
        Returns: (answer, confidence_score, retrieved_chunks)
        confidence_score: 0.0–1.0. Below threshold → escalate to Mohan.
        """
        log = logger.bind(use_case="query_rag", question=question[:80])

        # ── Step 1: Query decomposition ───────────────────────────────────
        query_variants = [question]
        if self.use_query_decomposition:
            try:
                alternatives = await self._decompose_query(question)
                query_variants.extend(alternatives)
                log.info("Query decomposed", variants=len(query_variants))
            except Exception as e:
                log.warning("Query decomposition failed — using original only", error=str(e))

        # ── Step 2: Parallel hybrid retrieval for all variants ────────────
        retrieval_tasks = []
        for variant in query_variants:
            retrieval_tasks.append(self._hybrid_retrieve(variant))

        all_result_lists = await asyncio.gather(*retrieval_tasks)

        # Flatten to individual lists for RRF
        flat_lists = [r_list for r_list in all_result_lists if r_list]
        log.info("Retrieval complete", variant_count=len(flat_lists))

        if not flat_lists:
            return "INSUFFICIENT_CONTEXT", 0.0, []

        # ── Step 3: Reciprocal Rank Fusion ────────────────────────────────
        fused_results = reciprocal_rank_fusion(flat_lists, k=60)
        top_results = fused_results[: self.top_k]
        log.info("RRF fused", total_unique=len(fused_results), using=len(top_results))

        # ── Step 4: Generate answer ────────────────────────────────────────
        context = "\n\n---\n\n".join(
            f"[Source: {r.metadata.get('source', 'Knowledge Base')}]\n{r.content}"
            for r in top_results
        )

        messages = [
            Message(role="system", content=RAG_SYSTEM_PROMPT.format(context=context)),
            Message(role="user", content=question),
        ]
        response = await self.llm.complete(messages, temperature=0.0)
        answer = response.content.strip()

        # ── Step 5: Confidence scoring ────────────────────────────────────
        top_scores = [r.score for r in top_results[:3]]
        retrieval_confidence = sum(top_scores) / len(top_scores) if top_scores else 0.0

        # LLM uncertainty penalty
        if "INSUFFICIENT_CONTEXT" in answer:
            retrieval_confidence = min(retrieval_confidence, 0.3)
        # Bonus if many variants agreed (high RRF convergence)
        elif len(flat_lists) >= 3 and len(top_results) >= 3:
            retrieval_confidence = min(retrieval_confidence * 1.1, 1.0)

        log.info("Query complete", confidence=retrieval_confidence, answer_len=len(answer))
        return answer, retrieval_confidence, top_results

    # ─────────────────── private helpers ─────────────────────────────────

    async def _decompose_query(self, question: str) -> List[str]:
        """Use LLM to generate 2 alternative search query phrasings."""
        messages = [
            Message(
                role="user",
                content=DECOMPOSE_PROMPT.format(question=question),
            )
        ]
        response = await self.llm.complete(messages, temperature=0.3, max_tokens=128)
        lines = [line.strip() for line in response.content.strip().splitlines()]
        # Return up to 2 non-empty alternative queries
        return [l for l in lines if l and l != question][:2]

    async def _hybrid_retrieve(self, query: str) -> List[QueryResult]:
        """
        Run dense + sparse retrieval for a single query, then RRF-fuse them.
        Returns a single merged ranked list.
        """
        # Dense: embed query → Qdrant cosine search
        dense_task = self._dense_retrieve(query)

        # Sparse: BM25 keyword search (sync, wrapped in executor)
        sparse_task = self._sparse_retrieve(query)

        dense_results, sparse_results = await asyncio.gather(dense_task, sparse_task)

        local_lists = [r for r in [dense_results, sparse_results] if r]
        if not local_lists:
            return []

        return reciprocal_rank_fusion(local_lists, k=60)

    async def _dense_retrieve(self, query: str) -> List[QueryResult]:
        """Embed query and search Qdrant."""
        try:
            query_vector = await self.embedder.embed_query(query)
            return await self.vector_store.search(
                query_vector=query_vector,
                top_k=self.top_k,
                score_threshold=0.35,  # Slightly relaxed to improve recall
            )
        except Exception as e:
            logger.warning("Dense retrieval failed", query=query[:60], error=str(e))
            return []

    async def _sparse_retrieve(self, query: str) -> List[QueryResult]:
        """BM25 keyword search (non-blocking)."""
        if self.bm25_store is None or not self.bm25_store.is_ready:
            return []
        try:
            loop = asyncio.get_event_loop()
            results = await loop.run_in_executor(
                None, self.bm25_store.search, query, self.top_k
            )
            return results
        except Exception as e:
            logger.warning("BM25 retrieval failed", query=query[:60], error=str(e))
            return []
