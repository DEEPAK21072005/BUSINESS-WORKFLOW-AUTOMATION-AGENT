"""Semantic similarity retrieval pipeline backed by EmbeddingService and ChromaVectorStore."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
import time
from typing import Any, Dict, List, Optional, Sequence

from app.rag.config import RAGSettings
from app.rag.embeddings.provider import EmbeddingService
from app.rag.exceptions import EmbeddingError, RetrievalError, VectorStoreError
from app.rag.schemas import RAGQuery, RetrievedChunk
from app.rag.vectorstore.chroma_store import ChromaVectorStore


@dataclass
class RetrievalResult:
    """Structured output produced by a retriever."""

    query: str
    chunks: List[RetrievedChunk] = field(default_factory=list)
    total_candidates: int = 0
    latency_ms: float = 0.0
    metadata: Dict[str, Any] = field(default_factory=dict)


class BaseRetriever(ABC):
    """Abstract retriever interface allowing future hybrid/BM25/multi-query strategies."""

    @abstractmethod
    def retrieve(self, request: RAGQuery) -> RetrievalResult:
        """Retrieve relevant chunks for the given RAGQuery."""


class SemanticRetriever(BaseRetriever):
    """Embeds queries and performs cosine similarity search with threshold & metadata filtering."""

    def __init__(
        self,
        settings: RAGSettings,
        embedding_service: EmbeddingService,
        vector_store: ChromaVectorStore,
    ) -> None:
        self._settings = settings
        self._embedding_service = embedding_service
        self._vector_store = vector_store

    def retrieve(self, request: RAGQuery) -> RetrievalResult:
        """Execute semantic top-K retrieval with score thresholding and latency tracking."""
        cleaned_query = request.query.strip() if isinstance(request.query, str) else ""
        if not cleaned_query:
            raise RetrievalError("Retrieval query cannot be empty.")

        top_k = request.top_k if request.top_k is not None else self._settings.default_top_k
        if top_k <= 0:
            raise RetrievalError(f"top_k must be greater than 0, got {top_k}.")

        threshold = (
            request.score_threshold
            if request.score_threshold is not None
            else self._settings.similarity_threshold
        )
        if not (0.0 <= threshold <= 1.0):
            raise RetrievalError(f"score_threshold must be between 0.0 and 1.0, got {threshold}.")

        started = time.perf_counter()
        try:
            query_vector = self._embedding_service.embed_query(cleaned_query)
            candidates = self._vector_store.query(
                query_embedding=query_vector,
                top_k=top_k,
                where=request.metadata_filter,
            )
        except (EmbeddingError, VectorStoreError) as exc:
            raise RetrievalError(f"Semantic retrieval failed: {exc.message}", cause=exc) from exc
        except Exception as exc:
            raise RetrievalError(f"Unexpected retrieval failure: {exc}", cause=exc) from exc

        filtered = [chunk for chunk in candidates if chunk.score >= threshold]
        filtered.sort(key=lambda item: item.score, reverse=True)
        elapsed_ms = round((time.perf_counter() - started) * 1000.0, 3)

        return RetrievalResult(
            query=cleaned_query,
            chunks=filtered,
            total_candidates=len(candidates),
            latency_ms=elapsed_ms,
            metadata={
                "top_k": top_k,
                "score_threshold": threshold,
                "metadata_filter": request.metadata_filter,
            },
        )

    @staticmethod
    def format_context(chunks: Sequence[RetrievedChunk]) -> str:
        """Format retrieved chunks into a clean source-attributed context block."""
        if not chunks:
            return ""
        sections: List[str] = []
        for idx, chunk in enumerate(chunks, start=1):
            file_name = chunk.metadata.get("file_name", chunk.document_id or "unknown")
            sections.append(
                f"[Source {idx}: {file_name} | score={chunk.score:.3f}]\n{chunk.content}"
            )
        return "\n\n---\n\n".join(sections)
