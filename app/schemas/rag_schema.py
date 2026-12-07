"""Pydantic schemas for RAG FastAPI endpoints."""

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class RAGRetrieveRequest(BaseModel):
    """Request payload for semantic retrieval."""

    query: str = Field(..., min_length=1, description="Natural-language search query.")
    top_k: Optional[int] = Field(default=None, gt=0, le=50, description="Maximum chunks to retrieve.")
    metadata_filter: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Optional ChromaDB metadata filter (e.g. {'department': 'HR'}).",
    )
    score_threshold: Optional[float] = Field(
        default=None,
        ge=0.0,
        le=1.0,
        description="Minimum cosine similarity score threshold.",
    )
    max_tokens: Optional[int] = Field(
        default=None,
        gt=0,
        description="Maximum token budget for returned context.",
    )


class RetrievedChunkResponse(BaseModel):
    """Single retrieved chunk with similarity score and metadata."""

    chunk_id: str
    document_id: str
    content: str
    score: float
    metadata: Dict[str, Any] = Field(default_factory=dict)


class RAGRetrieveResponse(BaseModel):
    """Response payload containing Agent-ready retrieved chunks and formatted context."""

    query: str
    optimized_query: str
    chunks: List[RetrievedChunkResponse] = Field(default_factory=list)
    formatted_context: str = ""
    total_tokens: int = 0
    latency_ms: float = 0.0
    metadata: Dict[str, Any] = Field(default_factory=dict)


class RAGIngestionItem(BaseModel):
    """Ingestion result for a single document."""

    document_id: str
    file_name: str
    status: str
    chunks_created: int = 0
    skipped: bool = False
    error: Optional[str] = None


class RAGIngestDirectoryRequest(BaseModel):
    """Request payload for batch directory ingestion."""

    directory: Optional[str] = Field(
        default=None,
        description="Optional directory path; defaults to configured RAG_DOCUMENTS_DIR.",
    )
    extra_metadata: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Optional metadata attached to all ingested documents.",
    )
    force: bool = Field(default=False, description="Re-index even if content hash already exists.")


class RAGIngestDirectoryResponse(BaseModel):
    """Summary of batch directory ingestion."""

    total_files: int
    ingested: int
    skipped: int
    failed: int
    results: List[RAGIngestionItem] = Field(default_factory=list)


class RAGDocumentSummary(BaseModel):
    """Summary of an indexed document in ChromaDB."""

    document_id: str
    file_name: str
    file_type: str
    content_hash: str
    chunk_count: int


class RAGDocumentListResponse(BaseModel):
    """List of all indexed documents."""

    total_documents: int
    documents: List[RAGDocumentSummary] = Field(default_factory=list)


class RAGDeleteResponse(BaseModel):
    """Outcome of deleting an indexed document."""

    document_id: str
    deleted_chunks: int


class RAGHealthResponse(BaseModel):
    """Health check response for ChromaDB and embedding configuration."""

    status: str
    collection_name: str
    persist_dir: str
    chunk_count: int
    embedding_provider: str
    embedding_model: str
