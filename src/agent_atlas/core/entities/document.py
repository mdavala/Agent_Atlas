from dataclasses import dataclass, field
from typing import Dict, Any
from datetime import datetime


@dataclass
class Document:
    id: str                              # Unique identifier (e.g., canvas file ID)
    content: str                         # Raw text content
    source: str                          # Human-readable source label
    metadata: Dict[str, Any] = field(default_factory=dict)
    fetched_at: datetime = field(default_factory=datetime.utcnow)
