"""Core typed data contracts shared across all RAG pipeline stages."""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class DocumentMetadata:
    """Metadata describing an ingested source document."""

    source_path: str
    file_name: str
    file_type: str
    file_size_bytes: int
    content_hash: str = ""
    created_at: str = field(default_factory=_utc_now_iso)
    extra: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        """Serialize metadata into a flat dictionary suitable for ChromaDB."""
        base: Dict[str, Any] = {
            "source_path": self.source_path,
            "file_name": self.file_name,
            "file_type": self.file_type,
            "file_size_bytes": self.file_size_bytes,
            "content_hash": self.content_hash,
            "created_at": self.created_at,
        }
        for key, value in self.extra.items():
            if isinstance(value, (str, int, float, bool)):
                base[key] = value
            else:
                base[key] = str(value)
        return base


@dataclass
class RawDocument:
    """Normalized document produced by the ingestion stage."""

    document_id: str
    content: str
    metadata: DocumentMetadata


@dataclass
class DocumentChunk:
    """A single text chunk derived from a RawDocument."""

    chunk_id: str
    document_id: str
    chunk_index: int
    content: str
    metadata: Dict[str, Any] = field(default_factory=dict)
    token_count: int = 0


@dataclass
class RetrievedChunk:
    """A chunk returned by the vector store / retrieval pipeline with relevance score."""

    chunk_id: str
    document_id: str
    content: str
    score: float
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class RAGQuery:
    """Structured query request passed into the retrieval and generation pipeline."""

    query: str
    top_k: int = 5
    metadata_filter: Optional[Dict[str, Any]] = None
    score_threshold: Optional[float] = None


@dataclass
class RAGResponse:
    """Final grounded response returned by the RAG pipeline."""

    query: str
    answer: str
    sources: List[RetrievedChunk] = field(default_factory=list)
    latency_ms: float = 0.0
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class IngestionResult:
    """Outcome summary for ingesting a single document."""

    document_id: str
    file_name: str
    status: str  # e.g., "ingested", "skipped", "failed"
    chunks_created: int = 0
    skipped: bool = False
    error: Optional[str] = None
