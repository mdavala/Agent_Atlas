from dataclasses import dataclass
from typing import Dict, Any


@dataclass
class QueryResult:
    chunk_id: str
    document_id: str
    content: str
    score: float                         # Similarity score 0.0–1.0
    metadata: Dict[str, Any]
