"""RAG (Retrieval-Augmented Generation) package for BUSINESS-WORKFLOW-AUTOMATION-AGENT."""

from app.rag.config import RAGSettings, get_rag_settings
from app.rag.exceptions import (
    ChunkingError,
    DocumentIngestionError,
    DocumentValidationError,
    EmbeddingError,
    GenerationError,
    RAGConfigurationError,
    RAGError,
    RetrievalError,
    UnsupportedFileTypeError,
    VectorStoreError,
)
from app.rag.pipeline import PipelineRetrieveResponse, RAGPipeline
from app.rag.schemas import (
    DocumentChunk,
    DocumentMetadata,
    IngestionResult,
    RAGQuery,
    RAGResponse,
    RawDocument,
    RetrievedChunk,
)

__all__ = [
    "RAGSettings",
    "get_rag_settings",
    "RAGError",
    "RAGConfigurationError",
    "DocumentIngestionError",
    "UnsupportedFileTypeError",
    "DocumentValidationError",
    "ChunkingError",
    "EmbeddingError",
    "VectorStoreError",
    "RetrievalError",
    "GenerationError",
    "DocumentMetadata",
    "RawDocument",
    "DocumentChunk",
    "RetrievedChunk",
    "RAGQuery",
    "RAGResponse",
    "IngestionResult",
    "PipelineRetrieveResponse",
    "RAGPipeline",
]
