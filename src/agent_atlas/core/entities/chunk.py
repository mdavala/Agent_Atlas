from dataclasses import dataclass, field
from typing import List, Dict, Any


@dataclass
class Chunk:
    id: str                              # Unique chunk ID (doc_id + chunk_index)
    document_id: str                     # Parent document ID
    content: str                         # Chunk text
    embedding: List[float] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)
    chunk_index: int = 0
