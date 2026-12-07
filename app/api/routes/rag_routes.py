"""FastAPI routes for RAG document ingestion, management, retrieval, and health checks."""

from functools import lru_cache
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status

from app.rag.exceptions import (
    DocumentIngestionError,
    DocumentValidationError,
    RAGError,
    RetrievalError,
    UnsupportedFileTypeError,
)
from app.rag.pipeline import RAGPipeline
from app.schemas.rag_schema import (
    RAGDeleteResponse,
    RAGDocumentListResponse,
    RAGDocumentSummary,
    RAGHealthResponse,
    RAGIngestDirectoryRequest,
    RAGIngestDirectoryResponse,
    RAGIngestionItem,
    RAGRetrieveRequest,
    RAGRetrieveResponse,
    RetrievedChunkResponse,
)

router = APIRouter(prefix="/rag", tags=["RAG"])


@lru_cache(maxsize=1)
def get_rag_pipeline() -> RAGPipeline:
    """Provide a cached RAGPipeline instance (overridable in FastAPI dependencies/tests)."""
    return RAGPipeline()


@router.get("/health", response_model=RAGHealthResponse)
def rag_health(pipeline: RAGPipeline = Depends(get_rag_pipeline)) -> RAGHealthResponse:
    """Return ChromaDB persistence status and active embedding configuration."""
    try:
        return RAGHealthResponse(**pipeline.health_check())
    except RAGError as exc:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=exc.message) from exc


@router.post("/documents/upload", response_model=RAGIngestionItem, status_code=status.HTTP_201_CREATED)
async def upload_and_ingest_document(
    file: UploadFile = File(...),
    department: Optional[str] = Form(default=None),
    force: bool = Form(default=False),
    pipeline: RAGPipeline = Depends(get_rag_pipeline),
) -> RAGIngestionItem:
    """Upload a document to RAG_DOCUMENTS_DIR and index it into ChromaDB."""
    raw_name = Path(file.filename or "").name
    if not raw_name:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Filename is required.")

    docs_dir = pipeline._settings.documents_dir
    docs_dir.mkdir(parents=True, exist_ok=True)
    target_path = (docs_dir / raw_name).resolve()

    if docs_dir.resolve() not in target_path.parents:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid filename path.")

    content = await file.read()
    target_path.write_bytes(content)

    extra_meta = {"department": department} if department else None
    try:
        result = pipeline.ingest_file(target_path, extra_metadata=extra_meta, force=force)
        return RAGIngestionItem(**result.__dict__)
    except (UnsupportedFileTypeError, DocumentValidationError) as exc:
        target_path.unlink(missing_ok=True)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=exc.message) from exc
    except DocumentIngestionError as exc:
        target_path.unlink(missing_ok=True)
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=exc.message) from exc
    except RAGError as exc:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=exc.message) from exc


@router.post("/documents/ingest-directory", response_model=RAGIngestDirectoryResponse)
def ingest_directory(
    payload: RAGIngestDirectoryRequest,
    pipeline: RAGPipeline = Depends(get_rag_pipeline),
) -> RAGIngestDirectoryResponse:
    """Discover and ingest all supported files from the target or configured directory."""
    target_dir = Path(payload.directory) if payload.directory else None
    try:
        results = pipeline.ingest_directory(
            directory=target_dir,
            extra_metadata=payload.extra_metadata,
            force=payload.force,
        )
    except DocumentIngestionError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=exc.message) from exc
    except RAGError as exc:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=exc.message) from exc

    items = [RAGIngestionItem(**r.__dict__) for r in results]
    return RAGIngestDirectoryResponse(
        total_files=len(items),
        ingested=sum(1 for r in items if r.status == "ingested"),
        skipped=sum(1 for r in items if r.status == "skipped"),
        failed=sum(1 for r in items if r.status == "failed"),
        results=items,
    )


@router.get("/documents", response_model=RAGDocumentListResponse)
def list_documents(pipeline: RAGPipeline = Depends(get_rag_pipeline)) -> RAGDocumentListResponse:
    """List all documents currently indexed in ChromaDB."""
    try:
        docs = [RAGDocumentSummary(**d) for d in pipeline.list_documents()]
        return RAGDocumentListResponse(total_documents=len(docs), documents=docs)
    except RAGError as exc:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=exc.message) from exc


@router.get("/documents/{document_id}/chunks")
def get_document_chunks(
    document_id: str,
    pipeline: RAGPipeline = Depends(get_rag_pipeline),
) -> dict:
    """Inspect all stored chunks and metadata for a specific indexed document."""
    try:
        chunks = pipeline.get_document_chunks(document_id)
    except RAGError as exc:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=exc.message) from exc

    if not chunks:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No chunks found for document {document_id!r}.",
        )
    return {"document_id": document_id, "total_chunks": len(chunks), "chunks": chunks}


@router.delete("/documents/{document_id}", response_model=RAGDeleteResponse)
def delete_document(
    document_id: str,
    pipeline: RAGPipeline = Depends(get_rag_pipeline),
) -> RAGDeleteResponse:
    """Delete all indexed chunks belonging to document_id."""
    try:
        deleted = pipeline.delete_document(document_id)
    except RAGError as exc:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=exc.message) from exc

    if deleted == 0:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document {document_id!r} not found in vector store.",
        )
    return RAGDeleteResponse(document_id=document_id, deleted_chunks=deleted)


@router.post("/retrieve", response_model=RAGRetrieveResponse)
def retrieve_context(
    payload: RAGRetrieveRequest,
    pipeline: RAGPipeline = Depends(get_rag_pipeline),
) -> RAGRetrieveResponse:
    """Run pre-retrieval, semantic ChromaDB search, and post-retrieval optimization."""
    try:
        res = pipeline.retrieve(
            query=payload.query,
            top_k=payload.top_k,
            metadata_filter=payload.metadata_filter,
            score_threshold=payload.score_threshold,
            max_tokens=payload.max_tokens,
        )
    except RetrievalError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=exc.message) from exc
    except RAGError as exc:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=exc.message) from exc

    return RAGRetrieveResponse(
        query=res.query,
        optimized_query=res.optimized_query,
        chunks=[RetrievedChunkResponse(**c.__dict__) for c in res.chunks],
        formatted_context=res.formatted_context,
        total_tokens=res.total_tokens,
        latency_ms=res.latency_ms,
        metadata=res.metadata,
    )
