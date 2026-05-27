from abc import ABC, abstractmethod
from typing import List
from ..entities.document import Document


class BaseDataLoader(ABC):
    """
    PORT: Data loading interface.
    Load from Slack Canvas, files, URLs, DB — same interface.
    """

    @abstractmethod
    async def load(self) -> List[Document]:
        """Fetch and return raw documents. Implementations handle auth/parsing."""
        ...

    @abstractmethod
    async def health_check(self) -> bool:
        """Verify the data source is reachable."""
        ...
