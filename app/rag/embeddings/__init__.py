"""Embedding provider abstraction and batching/caching embedding service."""

from app.rag.embeddings.base import BaseEmbeddingProvider
from app.rag.embeddings.provider import (
    ChromaDefaultEmbeddingProvider,
    EmbeddingService,
    HuggingFaceEmbeddingProvider,
    OpenAIEmbeddingProvider,
    create_embedding_service,
)

__all__ = [
    "BaseEmbeddingProvider",
    "ChromaDefaultEmbeddingProvider",
    "HuggingFaceEmbeddingProvider",
    "OpenAIEmbeddingProvider",
    "EmbeddingService",
    "create_embedding_service",
]
