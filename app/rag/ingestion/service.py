"""Document discovery, normalization, metadata extraction, and ingestion service."""

import hashlib
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import uuid

from app.rag.config import RAGSettings
from app.rag.exceptions import DocumentIngestionError
from app.rag.ingestion.loaders import DocumentLoaderFactory
from app.rag.schemas import DocumentMetadata, IngestionResult, RawDocument

logger = logging.getLogger(__name__)


class DocumentIngestionService:
    """Orchestrates document discovery, validation, LangChain loading, and normalization."""

    def __init__(
        self,
        settings: RAGSettings,
        loader_factory: Optional[DocumentLoaderFactory] = None,
    ) -> None:
        self._settings = settings
        self._loader_factory = loader_factory or DocumentLoaderFactory(settings)

    def discover_files(self, directory: Optional[Path] = None) -> List[Path]:
        """Recursively discover supported document files inside the target directory."""
        target_dir = directory or self._settings.documents_dir
        if not target_dir.exists() or not target_dir.is_dir():
            raise DocumentIngestionError(f"Documents directory does not exist: {target_dir}")

        supported = set(self._settings.supported_extensions)
        discovered = [
            path
            for path in sorted(target_dir.rglob("*"))
            if path.is_file()
            and path.name != ".gitkeep"
            and path.suffix.lower() in supported
        ]
        return discovered

    def ingest_file(
        self,
        file_path: Path,
        extra_metadata: Optional[Dict[str, Any]] = None,
    ) -> RawDocument:
        """Load, normalize, and wrap a single document into a RawDocument."""
        resolved_path = file_path.resolve()
        payload = self._loader_factory.load(resolved_path)

        normalized_content = self._normalize_text(payload.content)
        content_hash = self._compute_sha256(normalized_content.encode("utf-8"))
        document_id = self._build_document_id(resolved_path)

        merged_extra: Dict[str, Any] = dict(payload.extra_metadata)
        if extra_metadata:
            merged_extra.update(extra_metadata)

        metadata = DocumentMetadata(
            source_path=str(resolved_path),
            file_name=resolved_path.name,
            file_type=resolved_path.suffix.lower(),
            file_size_bytes=resolved_path.stat().st_size,
            content_hash=content_hash,
            extra=merged_extra,
        )
        return RawDocument(
            document_id=document_id,
            content=normalized_content,
            metadata=metadata,
        )

    def ingest_directory(
        self,
        directory: Optional[Path] = None,
        extra_metadata: Optional[Dict[str, Any]] = None,
    ) -> Tuple[List[RawDocument], List[IngestionResult]]:
        """Discover and ingest all supported files, isolating per-file failures."""
        files = self.discover_files(directory)
        documents: List[RawDocument] = []
        results: List[IngestionResult] = []

        for file_path in files:
            try:
                raw_doc = self.ingest_file(file_path, extra_metadata=extra_metadata)
                documents.append(raw_doc)
                results.append(
                    IngestionResult(
                        document_id=raw_doc.document_id,
                        file_name=raw_doc.metadata.file_name,
                        status="loaded",
                    )
                )
            except DocumentIngestionError as exc:
                logger.warning("Skipping %s during ingestion: %s", file_path, exc.message)
                results.append(
                    IngestionResult(
                        document_id=self._build_document_id(file_path.resolve()),
                        file_name=file_path.name,
                        status="failed",
                        error=exc.message,
                    )
                )

        return documents, results

    @staticmethod
    def _normalize_text(text: str) -> str:
        """Normalize line endings, strip null bytes, and collapse excessive blank lines."""
        cleaned = text.replace("\x00", "").replace("\r\n", "\n").replace("\r", "\n")
        lines = [line.rstrip() for line in cleaned.split("\n")]
        normalized = "\n".join(lines).strip()
        while "\n\n\n" in normalized:
            normalized = normalized.replace("\n\n\n", "\n\n")
        return normalized

    @staticmethod
    def _compute_sha256(data: bytes) -> str:
        return hashlib.sha256(data).hexdigest()

    @staticmethod
    def _build_document_id(resolved_path: Path) -> str:
        """Generate a deterministic UUID5 from the canonical file path."""
        return str(uuid.uuid5(uuid.NAMESPACE_URL, resolved_path.as_posix()))
