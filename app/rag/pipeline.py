"""End-to-end retrieval-first RAGPipeline facade for Agents, Tools, and FastAPI routes."""

from dataclasses import dataclass, field
import logging
from pathlib import Path
import time
from typing import Any, Dict, List, Optional

from app.rag.chunking.splitter import RecursiveDocumentSplitter
from app.rag.config import RAGSettings, get_rag_settings
from app.rag.embeddings.provider import EmbeddingService, create_embedding_service
from app.rag.exceptions import RAGError
from app.rag.ingestion.service import DocumentIngestionService
from app.rag.retrieval.post_retrieval import PostRetrievalProcessor
from app.rag.retrieval.pre_retrieval import QueryOptimizer
from app.rag.retrieval.retriever import SemanticRetriever
from app.rag.schemas import IngestionResult, RAGQuery, RetrievedChunk
from app.rag.vectorstore.chroma_store import ChromaVectorStore

logger = logging.getLogger(__name__)


@dataclass
class PipelineRetrieveResponse:
    """Structured retrieval payload returned to Agents, Tools, and API callers."""

    query: str
    optimized_query: str
    chunks: List[RetrievedChunk] = field(default_factory=list)
    formatted_context: str = ""
    total_tokens: int = 0
    latency_ms: float = 0.0
    metadata: Dict[str, Any] = field(default_factory=dict)


class RAGPipeline:
    """Orchestrates Phases 2-8 (ingestion, chunking, embeddings, ChromaDB, pre/post retrieval)."""

    def __init__(
        self,
        settings: Optional[RAGSettings] = None,
        ingestion_service: Optional[DocumentIngestionService] = None,
        splitter: Optional[RecursiveDocumentSplitter] = None,
        embedding_service: Optional[EmbeddingService] = None,
        vector_store: Optional[ChromaVectorStore] = None,
        query_optimizer: Optional[QueryOptimizer] = None,
        retriever: Optional[SemanticRetriever] = None,
        post_processor: Optional[PostRetrievalProcessor] = None,
    ) -> None:
        self._settings = settings or get_rag_settings()
        self._ingestion = ingestion_service or DocumentIngestionService(self._settings)
        self._splitter = splitter or RecursiveDocumentSplitter(self._settings)
        self._embedder = embedding_service or create_embedding_service(self._settings)
        self._vector_store = vector_store or ChromaVectorStore(self._settings)
        self._optimizer = query_optimizer or QueryOptimizer()
        self._retriever = retriever or SemanticRetriever(
            settings=self._settings,
            embedding_service=self._embedder,
            vector_store=self._vector_store,
        )
        self._post_processor = post_processor or PostRetrievalProcessor(self._settings)

    def ingest_file(
        self,
        file_path: Path,
        extra_metadata: Optional[Dict[str, Any]] = None,
        force: bool = False,
    ) -> IngestionResult:
        """Ingest, chunk, embed, and store a single document in ChromaDB."""
        raw_doc = self._ingestion.ingest_file(file_path, extra_metadata=extra_metadata)

        if not force and self._vector_store.is_document_indexed(
            raw_doc.document_id, raw_doc.metadata.content_hash
        ):
            return IngestionResult(
                document_id=raw_doc.document_id,
                file_name=raw_doc.metadata.file_name,
                status="skipped",
                chunks_created=0,
                skipped=True,
            )

        chunks = self._splitter.split_document(raw_doc)
        embeddings = self._embedder.embed_chunks(chunks)
        inserted = self._vector_store.upsert_document_chunks(
            document_id=raw_doc.document_id,
            content_hash=raw_doc.metadata.content_hash,
            chunks=chunks,
            embeddings=embeddings,
            force=force,
        )
        return IngestionResult(
            document_id=raw_doc.document_id,
            file_name=raw_doc.metadata.file_name,
            status="ingested",
            chunks_created=inserted,
            skipped=False,
        )

    def ingest_directory(
        self,
        directory: Optional[Path] = None,
        extra_metadata: Optional[Dict[str, Any]] = None,
        force: bool = False,
    ) -> List[IngestionResult]:
        """Discover and ingest all supported documents in a directory, isolating per-file errors."""
        files = self._ingestion.discover_files(directory)
        results: List[IngestionResult] = []

        for file_path in files:
            try:
                results.append(self.ingest_file(file_path, extra_metadata=extra_metadata, force=force))
            except RAGError as exc:
                logger.warning("Failed to ingest %s: %s", file_path, exc.message)
                results.append(
                    IngestionResult(
                        document_id="",
                        file_name=file_path.name,
                        status="failed",
                        error=exc.message,
                    )
                )

        return results

    def retrieve(
        self,
        query: str,
        top_k: Optional[int] = None,
        metadata_filter: Optional[Dict[str, Any]] = None,
        score_threshold: Optional[float] = None,
        max_tokens: Optional[int] = None,
    ) -> PipelineRetrieveResponse:
        """Run pre-retrieval -> semantic retrieval -> post-retrieval and return Agent-ready context."""
        started = time.perf_counter()

        raw_request = RAGQuery(
            query=query,
            top_k=top_k if top_k is not None else self._settings.default_top_k,
            metadata_filter=metadata_filter,
            score_threshold=score_threshold,
        )
        optimized_request, pre_info = self._optimizer.optimize(raw_request)
        retrieval_res = self._retriever.retrieve(optimized_request)
        post_res = self._post_processor.process(
            query=pre_info.original_query,
            chunks=retrieval_res.chunks,
            min_score=score_threshold,
            max_tokens=max_tokens,
        )

        formatted = SemanticRetriever.format_context(post_res.chunks)
        elapsed_ms = round((time.perf_counter() - started) * 1000.0, 3)

        return PipelineRetrieveResponse(
            query=query,
            optimized_query=pre_info.optimized_query,
            chunks=post_res.chunks,
            formatted_context=formatted,
            total_tokens=post_res.total_tokens,
            latency_ms=elapsed_ms,
            metadata={
                "expanded_terms": pre_info.expanded_terms,
                "metadata_filter": pre_info.metadata_filter,
                "total_candidates": retrieval_res.total_candidates,
                "dropped_duplicates": post_res.dropped_duplicates,
                "dropped_low_relevance": post_res.dropped_low_relevance,
                "dropped_by_budget": post_res.dropped_by_budget,
            },
        )

    def delete_document(self, document_id: str) -> int:
        """Delete all chunks for a document from ChromaDB."""
        return self._vector_store.delete_document(document_id)

    def list_documents(self) -> List[Dict[str, Any]]:
        """List all indexed documents and their chunk counts."""
        return self._vector_store.list_documents()

    def get_document_chunks(self, document_id: str) -> List[Dict[str, Any]]:
        """Return all stored chunks for a given document_id."""
        return self._vector_store.get_document_chunks(document_id)

    def health_check(self) -> Dict[str, Any]:
        """Return pipeline and ChromaDB health status."""
        store_health = self._vector_store.health_check()
        return {
            "status": store_health["status"],
            "collection_name": store_health["collection_name"],
            "persist_dir": store_health["persist_dir"],
            "chunk_count": store_health["chunk_count"],
            "embedding_provider": self._settings.embedding_provider,
            "embedding_model": self._embedder.model_name,
        }

    def close(self) -> None:
        """Release vector store resources."""
        self._vector_store.close()
