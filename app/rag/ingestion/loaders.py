"""LangChain document loader factory and file validation."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List

from langchain_community.document_loaders import (
    CSVLoader,
    Docx2txtLoader,
    PyPDFLoader,
    TextLoader,
)
from langchain_core.documents import Document as LangChainDocument

from app.rag.config import RAGSettings
from app.rag.exceptions import (
    DocumentIngestionError,
    DocumentValidationError,
    UnsupportedFileTypeError,
)


@dataclass(frozen=True)
class LoadedDocumentPayload:
    """Intermediate payload returned by LangChain loaders before normalization."""

    content: str
    loader_name: str
    extra_metadata: Dict[str, Any] = field(default_factory=dict)


LoaderBuilder = Callable[[Path], Any]


class DocumentLoaderFactory:
    """Validates source files and loads them using LangChain document loaders."""

    def __init__(self, settings: RAGSettings) -> None:
        self._settings = settings
        self._loader_builders: Dict[str, LoaderBuilder] = {
            ".pdf": lambda path: PyPDFLoader(str(path)),
            ".docx": lambda path: Docx2txtLoader(str(path)),
            ".txt": lambda path: TextLoader(str(path), encoding="utf-8", autodetect_encoding=True),
            ".md": lambda path: TextLoader(str(path), encoding="utf-8", autodetect_encoding=True),
            ".csv": lambda path: CSVLoader(str(path), encoding="utf-8"),
        }

    def validate_file(self, file_path: Path) -> None:
        """Validate that a file exists, is a regular file, has a supported extension, and is within size limits."""
        if not file_path.exists() or not file_path.is_file():
            raise DocumentValidationError(f"File does not exist or is not a regular file: {file_path}")

        ext = file_path.suffix.lower()
        if ext not in self._settings.supported_extensions or ext not in self._loader_builders:
            raise UnsupportedFileTypeError(
                f"Unsupported file extension {ext!r} for {file_path.name}. "
                f"Supported: {', '.join(self._settings.supported_extensions)}"
            )

        size_bytes = file_path.stat().st_size
        if size_bytes == 0:
            raise DocumentValidationError(f"File is empty (0 bytes): {file_path.name}")

        max_bytes = self._settings.max_file_size_mb * 1024 * 1024
        if size_bytes > max_bytes:
            raise DocumentValidationError(
                f"File {file_path.name} ({size_bytes} bytes) exceeds max size of "
                f"{self._settings.max_file_size_mb} MB."
            )

    def load(self, file_path: Path) -> LoadedDocumentPayload:
        """Load a validated file using the appropriate LangChain document loader."""
        self.validate_file(file_path)
        ext = file_path.suffix.lower()
        loader = self._loader_builders[ext](file_path)
        loader_name = type(loader).__name__

        try:
            docs: List[LangChainDocument] = loader.load()
        except Exception as exc:
            raise DocumentIngestionError(
                f"Failed to load {file_path.name} using {loader_name}: {exc}",
                cause=exc,
            ) from exc

        if not docs:
            raise DocumentValidationError(f"No content extracted from {file_path.name} by {loader_name}.")

        merged_text = "\n\n".join(doc.page_content for doc in docs if doc.page_content and doc.page_content.strip())
        if not merged_text.strip():
            raise DocumentValidationError(f"Extracted text is empty/whitespace for {file_path.name}.")

        extra_meta: Dict[str, Any] = {"loader": loader_name, "lc_document_count": len(docs)}
        if ext == ".pdf":
            extra_meta["page_count"] = len(docs)
        elif ext == ".csv":
            extra_meta["row_count"] = len(docs)

        return LoadedDocumentPayload(
            content=merged_text,
            loader_name=loader_name,
            extra_metadata=extra_meta,
        )
