"""Abstract base interface for embedding providers."""

from abc import ABC, abstractmethod
from typing import List, Sequence


class BaseEmbeddingProvider(ABC):
    """Abstract interface that all embedding backends must implement."""

    @property
    @abstractmethod
    def model_name(self) -> str:
        """Return the identifier of the underlying embedding model."""

    @abstractmethod
    def embed_texts(self, texts: Sequence[str]) -> List[List[float]]:
        """Generate embedding vectors for a sequence of texts."""

    @abstractmethod
    def embed_query(self, query: str) -> List[float]:
        """Generate an embedding vector for a single search query."""
