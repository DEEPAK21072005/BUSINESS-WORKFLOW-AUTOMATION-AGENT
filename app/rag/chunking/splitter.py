"""Recursive character text splitting with metadata preservation and deterministic IDs."""

import hashlib
from typing import Dict, List, Optional, Sequence

from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.rag.chunking.cleaner import TextCleaner
from app.rag.config import RAGSettings
from app.rag.exceptions import ChunkingError
from app.rag.schemas import DocumentChunk, RawDocument

try:
    import tiktoken

    _ENCODING = tiktoken.get_encoding("cl100k_base")
except Exception:  # pragma: no cover - fallback when tiktoken encoding is unavailable
    _ENCODING = None


class RecursiveDocumentSplitter:
    """Splits RawDocuments into overlapping DocumentChunks using LangChain's recursive splitter."""

    DEFAULT_SEPARATORS: tuple[str, ...] = ("\n\n", "\n", ". ", " ", "")

    def __init__(
        self,
        settings: RAGSettings,
        cleaner: Optional[TextCleaner] = None,
        separators: Optional[Sequence[str]] = None,
    ) -> None:
        self._settings = settings
        self._cleaner = cleaner or TextCleaner()
        self._separators = list(separators) if separators is not None else list(self.DEFAULT_SEPARATORS)
        self._splitter = RecursiveCharacterTextSplitter(
            chunk_size=settings.chunk_size,
            chunk_overlap=settings.chunk_overlap,
            separators=self._separators,
            length_function=len,
            is_separator_regex=False,
        )

    def split_document(self, document: RawDocument) -> List[DocumentChunk]:
        """Clean and split a single RawDocument into deterministic DocumentChunks."""
        try:
            cleaned_text = self._cleaner.clean(document.content)
            raw_chunks = self._splitter.split_text(cleaned_text)
        except ChunkingError:
            raise
        except Exception as exc:
            raise ChunkingError(
                f"Failed to split document {document.metadata.file_name}: {exc}",
                cause=exc,
            ) from exc

        if not raw_chunks:
            raise ChunkingError(f"Splitter produced 0 chunks for {document.metadata.file_name}.")

        base_metadata: Dict[str, object] = document.metadata.to_dict()
        total_chunks = len(raw_chunks)
        chunks: List[DocumentChunk] = []

        for idx, chunk_text in enumerate(raw_chunks):
            chunk_id = f"{document.document_id}_chunk_{idx:04d}"
            chunk_hash = hashlib.sha256(chunk_text.encode("utf-8")).hexdigest()
            chunk_metadata = dict(base_metadata)
            chunk_metadata.update(
                {
                    "document_id": document.document_id,
                    "chunk_index": idx,
                    "total_chunks": total_chunks,
                    "char_count": len(chunk_text),
                    "chunk_hash": chunk_hash,
                }
            )
            chunks.append(
                DocumentChunk(
                    chunk_id=chunk_id,
                    document_id=document.document_id,
                    chunk_index=idx,
                    content=chunk_text,
                    metadata=chunk_metadata,
                    token_count=self._count_tokens(chunk_text),
                )
            )

        return chunks

    def split_documents(self, documents: Sequence[RawDocument]) -> List[DocumentChunk]:
        """Split a sequence of RawDocuments into a flat list of DocumentChunks."""
        all_chunks: List[DocumentChunk] = []
        for doc in documents:
            all_chunks.extend(self.split_document(doc))
        return all_chunks

    @staticmethod
    def _count_tokens(text: str) -> int:
        if _ENCODING is not None:
            return len(_ENCODING.encode(text))
        return max(1, len(text) // 4)
