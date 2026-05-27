import re
import hashlib
import asyncio
from typing import List, Optional
from ..ports.embedder import BaseEmbedder
from ..ports.vector_store import BaseVectorStore
from ..ports.data_loader import BaseDataLoader
from ..entities.chunk import Chunk
from ..entities.document import Document
import structlog

logger = structlog.get_logger()


# ──────────────────────────────────────────────────────────────────────────────
# Chunking strategies
# ──────────────────────────────────────────────────────────────────────────────

class MarkdownSemanticChunker:
    """
    Section-aware chunker for markdown FAQ documents.

    Strategy:
    - Split on ## (H2) to identify top-level sections
    - Within each section, split on ### (H3) to get individual Q&A blocks
    - Each chunk = [Parent Section Context] + Q&A text
    - Falls back to recursive character splitter for non-markdown or oversized chunks

    Why this beats fixed-size chunking:
    - Q&A pairs stay intact — no question split from its answer
    - Parent section name is embedded in every chunk for richer semantics
    - "List of things to collect from customer" maps correctly to section 8.2
    """

    def __init__(self, max_chunk_size: int = 1500, overlap_sentences: int = 1):
        self.max_chunk_size = max_chunk_size
        self.overlap_sentences = overlap_sentences
        self._fallback = ChunkingStrategy(chunk_size=512, chunk_overlap=64)

    def split(self, text: str) -> List[str]:
        # Detect if this is a markdown document with headers
        has_h2 = bool(re.search(r"^## ", text, re.MULTILINE))
        if not has_h2:
            return self._fallback.split(text)

        chunks = []
        # Split on H2 sections (## prefix)
        h2_sections = re.split(r"\n(?=## )", text)

        for section in h2_sections:
            section = section.strip()
            if not section:
                continue

            # Extract H2 title (first line)
            lines = section.splitlines()
            section_title = lines[0].lstrip("# ").strip() if lines else ""

            # Check for H3 sub-sections (individual Q&A blocks)
            has_h3 = bool(re.search(r"^### ", section, re.MULTILINE))

            if has_h3:
                # Split on H3 blocks
                h3_blocks = re.split(r"\n(?=### )", section)
                # First block might be H2 header + intro text
                for i, block in enumerate(h3_blocks):
                    block = block.strip()
                    if not block:
                        continue

                    # Prepend parent section name for context if this is a Q&A block
                    if block.startswith("###"):
                        enriched = f"[Section: {section_title}]\n\n{block}"
                    else:
                        enriched = block  # H2 header/intro — keep as is

                    if len(enriched) <= self.max_chunk_size:
                        chunks.append(enriched)
                    else:
                        # Oversized block — fall back to recursive splitter
                        sub_chunks = self._fallback.split(enriched)
                        chunks.extend(sub_chunks)
            else:
                # No H3 — keep entire H2 section as one chunk
                if len(section) <= self.max_chunk_size:
                    chunks.append(section)
                else:
                    sub_chunks = self._fallback.split(section)
                    chunks.extend(sub_chunks)

        # Filter out stub chunks (bare section headers with no content)
        return [c for c in chunks if c.strip() and len(c.strip()) >= 60]


class ChunkingStrategy:
    """
    Recursive character text splitter with overlap.
    Pure Python — no LangChain dependency.
    Used as fallback inside MarkdownSemanticChunker.
    """

    def __init__(self, chunk_size: int = 512, chunk_overlap: int = 64):
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.separators = ["\n\n", "\n", ". ", " ", ""]

    def split(self, text: str) -> List[str]:
        return self._recursive_split(text, self.separators)

    def _recursive_split(self, text: str, separators: List[str]) -> List[str]:
        if len(text) <= self.chunk_size:
            return [text.strip()] if text.strip() else []

        separator = separators[0] if separators else ""
        splits = text.split(separator) if separator else list(text)

        chunks, current = [], ""
        for split in splits:
            candidate = current + (separator if current else "") + split
            if len(candidate) <= self.chunk_size:
                current = candidate
            else:
                if current:
                    chunks.append(current.strip())
                    overlap_start = max(0, len(current) - self.chunk_overlap)
                    current = current[overlap_start:] + separator + split
                else:
                    if len(split) > self.chunk_size and len(separators) > 1:
                        chunks.extend(self._recursive_split(split, separators[1:]))
                    else:
                        current = split

        if current:
            chunks.append(current.strip())

        return [c for c in chunks if c]


# ──────────────────────────────────────────────────────────────────────────────
# Use case
# ──────────────────────────────────────────────────────────────────────────────

class IngestDocumentsUseCase:
    """
    Orchestrates: Load → Chunk (semantic) → Embed → Store → Build BM25.
    Operates ONLY on ports. No concrete adapter knowledge.
    """

    def __init__(
        self,
        loader: BaseDataLoader,
        embedder: BaseEmbedder,
        vector_store: BaseVectorStore,
        chunk_size: int = 512,
        chunk_overlap: int = 64,
        batch_size: int = 32,
        bm25_store=None,  # Optional[BM25Store] — avoid hard import cycle
    ):
        self.loader = loader
        self.embedder = embedder
        self.vector_store = vector_store
        # Use semantic chunker; falls back to recursive splitter for non-markdown
        self.chunker = MarkdownSemanticChunker(
            max_chunk_size=max(chunk_size * 3, 1500),
            overlap_sentences=1,
        )
        self.batch_size = batch_size
        self.bm25_store = bm25_store

    async def execute(self, full_refresh: bool = True) -> dict:
        log = logger.bind(use_case="ingest_documents")
        log.info("Starting ingestion")

        documents = await self.loader.load()
        log.info("Documents loaded", count=len(documents))

        all_chunks = self._create_chunks(documents)
        log.info("Chunks created", count=len(all_chunks))

        if full_refresh:
            await self.vector_store.delete_collection()
            log.info("Collection cleared for full refresh")

        await self.vector_store.ensure_collection(
            vector_size=self.embedder.dimension
        )

        # Embed in batches for throughput
        embedded_chunks = await self._embed_batched(all_chunks)

        await self.vector_store.upsert(embedded_chunks)
        total = await self.vector_store.count()

        # Build BM25 sparse index if store is wired up
        if self.bm25_store is not None:
            self.bm25_store.build(embedded_chunks)
            log.info("BM25 index built", docs=len(embedded_chunks))

        log.info("Ingestion complete", total_vectors=total)
        return {"documents": len(documents), "chunks": len(all_chunks), "vectors": total}

    def _create_chunks(self, documents: List[Document]) -> List[Chunk]:
        chunks = []
        for doc in documents:
            text_chunks = self.chunker.split(doc.content)
            for i, text in enumerate(text_chunks):
                chunk_id = hashlib.md5(f"{doc.id}:{i}:{text[:64]}".encode()).hexdigest()
                chunks.append(Chunk(
                    id=chunk_id,
                    document_id=doc.id,
                    content=text,
                    chunk_index=i,
                    metadata={
                        **doc.metadata,
                        "source": doc.source,
                        "chunk_index": i,
                        "total_chunks": len(text_chunks),
                    },
                ))
        return chunks

    async def _embed_batched(self, chunks: List[Chunk]) -> List[Chunk]:
        for i in range(0, len(chunks), self.batch_size):
            batch = chunks[i:i + self.batch_size]
            texts = [c.content for c in batch]
            embeddings = await self.embedder.embed_texts(texts)
            for chunk, emb in zip(batch, embeddings):
                chunk.embedding = emb
        return chunks
