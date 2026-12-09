"""Domain-specific exception hierarchy for the RAG pipeline."""

from typing import Optional


class RAGError(Exception):
    """Base exception for all RAG pipeline errors."""

    def __init__(self, message: str, cause: Optional[Exception] = None) -> None:
        super().__init__(message)
        self.message = message
        self.cause = cause


class RAGConfigurationError(RAGError):
    """Raised when RAG configuration settings are invalid or missing."""


class DocumentIngestionError(RAGError):
    """Raised when a document cannot be discovered, read, or parsed."""


class UnsupportedFileTypeError(DocumentIngestionError):
    """Raised when attempting to ingest a file with an unsupported extension."""


class DocumentValidationError(DocumentIngestionError):
    """Raised when a document fails size, emptiness, or integrity validation."""


class ChunkingError(RAGError):
    """Raised when text cleaning or splitting fails."""


class EmbeddingError(RAGError):
    """Raised when embedding generation fails."""


class VectorStoreError(RAGError):
    """Raised when ChromaDB storage, query, or deletion operations fail."""


class RetrievalError(RAGError):
    """Raised when pre-retrieval, search, or post-retrieval processing fails."""


class GenerationError(RAGError):
    """Raised when grounded LLM response generation fails."""
