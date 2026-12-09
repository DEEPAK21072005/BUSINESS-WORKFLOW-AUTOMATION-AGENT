"""Persistent ChromaDB vector store manager with CRUD, deduplication, and search."""

from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import chromadb
from chromadb.config import Settings as ChromaSettings

from app.rag.config import RAGSettings
from app.rag.exceptions import VectorStoreError
from app.rag.schemas import DocumentChunk, RetrievedChunk


class ChromaVectorStore:
    """Manages a persistent ChromaDB collection for document chunks and embeddings."""

    def __init__(self, settings: RAGSettings) -> None:
        self._settings = settings
        self._persist_dir: Path = settings.chroma_persist_dir
        self._collection_name: str = settings.collection_name

        try:
            self._persist_dir.mkdir(parents=True, exist_ok=True)
            self._client = chromadb.PersistentClient(
                path=str(self._persist_dir),
                settings=ChromaSettings(anonymized_telemetry=False),
            )
            self._collection = self._client.get_or_create_collection(
                name=self._collection_name,
                metadata={"hnsw:space": "cosine"},
            )
        except Exception as exc:
            raise VectorStoreError(
                f"Failed to initialize ChromaDB at {self._persist_dir}: {exc}",
                cause=exc,
            ) from exc

    @property
    def collection_name(self) -> str:
        return self._collection_name

    def count_chunks(self) -> int:
        """Return total number of stored chunks in the collection."""
        try:
            return int(self._collection.count())
        except Exception as exc:
            raise VectorStoreError(f"Failed to count chunks in ChromaDB: {exc}", cause=exc) from exc

    def is_document_indexed(self, document_id: str, content_hash: str) -> bool:
        """Check whether a document with the exact content_hash is already stored."""
        try:
            existing = self._collection.get(
                where={"$and": [{"document_id": document_id}, {"content_hash": content_hash}]},
                limit=1,
                include=[],
            )
            return len(existing.get("ids", [])) > 0
        except Exception as exc:
            raise VectorStoreError(f"Failed to check existing document {document_id}: {exc}", cause=exc) from exc

    def upsert_document_chunks(
        self,
        document_id: str,
        content_hash: str,
        chunks: Sequence[DocumentChunk],
        embeddings: Sequence[List[float]],
        force: bool = False,
    ) -> int:
        """Insert or replace all chunks for a document, skipping unchanged content unless forced."""
        if len(chunks) != len(embeddings):
            raise VectorStoreError(
                f"Chunk count ({len(chunks)}) does not match embedding count ({len(embeddings)})."
            )
        if not chunks:
            return 0

        if not force and self.is_document_indexed(document_id, content_hash):
            return 0

        # Remove stale chunks if this document was previously indexed with different content.
        self.delete_document(document_id)

        ids = [chunk.chunk_id for chunk in chunks]
        documents = [chunk.content for chunk in chunks]
        metadatas = [self._sanitize_metadata(chunk.metadata) for chunk in chunks]

        try:
            self._collection.upsert(
                ids=ids,
                embeddings=[list(vec) for vec in embeddings],
                documents=documents,
                metadatas=metadatas,
            )
            return len(chunks)
        except Exception as exc:
            raise VectorStoreError(
                f"Failed to upsert {len(chunks)} chunks for document {document_id}: {exc}",
                cause=exc,
            ) from exc

    def query(
        self,
        query_embedding: List[float],
        top_k: Optional[int] = None,
        where: Optional[Dict[str, Any]] = None,
    ) -> List[RetrievedChunk]:
        """Run semantic similarity search against ChromaDB and return normalized RetrievedChunks."""
        n_results = top_k or self._settings.default_top_k
        total = self.count_chunks()
        if total == 0:
            return []

        n_results = min(n_results, total)
        try:
            kwargs: Dict[str, Any] = {
                "query_embeddings": [list(query_embedding)],
                "n_results": n_results,
                "include": ["documents", "metadatas", "distances"],
            }
            if where:
                kwargs["where"] = where

            raw = self._collection.query(**kwargs)
        except Exception as exc:
            raise VectorStoreError(f"ChromaDB similarity query failed: {exc}", cause=exc) from exc

        ids = (raw.get("ids") or [[]])[0]
        docs = (raw.get("documents") or [[]])[0]
        metas = (raw.get("metadatas") or [[]])[0]
        dists = (raw.get("distances") or [[]])[0]

        results: List[RetrievedChunk] = []
        for chunk_id, content, meta, dist in zip(ids, docs, metas, dists):
            metadata = dict(meta or {})
            similarity = max(0.0, min(1.0, 1.0 - float(dist)))
            results.append(
                RetrievedChunk(
                    chunk_id=chunk_id,
                    document_id=str(metadata.get("document_id", "")),
                    content=content or "",
                    score=round(similarity, 6),
                    metadata=metadata,
                )
            )
        return results

    def delete_document(self, document_id: str) -> int:
        """Delete all chunks belonging to document_id and return the number removed."""
        try:
            existing = self._collection.get(where={"document_id": document_id}, include=[])
            ids = existing.get("ids", [])
            if not ids:
                return 0
            self._collection.delete(ids=ids)
            return len(ids)
        except Exception as exc:
            raise VectorStoreError(f"Failed to delete document {document_id}: {exc}", cause=exc) from exc

    def list_documents(self) -> List[Dict[str, Any]]:
        """Return summary metadata for all distinct documents currently stored."""
        try:
            data = self._collection.get(include=["metadatas"])
        except Exception as exc:
            raise VectorStoreError(f"Failed to list documents in ChromaDB: {exc}", cause=exc) from exc

        by_doc: Dict[str, Dict[str, Any]] = {}
        for meta in data.get("metadatas") or []:
            if not meta:
                continue
            doc_id = str(meta.get("document_id", ""))
            if not doc_id:
                continue
            if doc_id not in by_doc:
                by_doc[doc_id] = {
                    "document_id": doc_id,
                    "file_name": meta.get("file_name", ""),
                    "file_type": meta.get("file_type", ""),
                    "content_hash": meta.get("content_hash", ""),
                    "chunk_count": 0,
                }
            by_doc[doc_id]["chunk_count"] += 1

        return list(by_doc.values())

    def get_document_chunks(self, document_id: str) -> List[Dict[str, Any]]:
        """Return all stored chunks and metadata for a specific document_id."""
        try:
            data = self._collection.get(
                where={"document_id": document_id},
                include=["documents", "metadatas"],
            )
        except Exception as exc:
            raise VectorStoreError(f"Failed to fetch chunks for {document_id}: {exc}", cause=exc) from exc

        chunks: List[Dict[str, Any]] = []
        for cid, content, meta in zip(
            data.get("ids") or [],
            data.get("documents") or [],
            data.get("metadatas") or [],
        ):
            metadata = dict(meta or {})
            chunks.append(
                {
                    "chunk_id": cid,
                    "chunk_index": int(metadata.get("chunk_index", 0)),
                    "content": content or "",
                    "metadata": metadata,
                }
            )
        chunks.sort(key=lambda item: item["chunk_index"])
        return chunks

    def reset_collection(self) -> None:
        """Delete and recreate the collection cleanly."""
        try:
            self._client.delete_collection(name=self._collection_name)
            self._collection = self._client.get_or_create_collection(
                name=self._collection_name,
                metadata={"hnsw:space": "cosine"},
            )
        except Exception as exc:
            raise VectorStoreError(f"Failed to reset collection {self._collection_name}: {exc}", cause=exc) from exc

    def health_check(self) -> Dict[str, Any]:
        """Return ChromaDB persistence status and collection chunk count."""
        return {
            "status": "healthy",
            "collection_name": self._collection_name,
            "persist_dir": str(self._persist_dir),
            "chunk_count": self.count_chunks(),
        }

    def close(self) -> None:
        """Release underlying ChromaDB client resources."""
        system = getattr(self._client, "_system", None)
        if system is not None and hasattr(system, "stop"):
            try:
                system.stop()
            except Exception:
                pass
        try:
            from chromadb.api.client import SharedSystemClient

            SharedSystemClient.clear_system_cache()
        except Exception:
            pass

    @staticmethod
    def _sanitize_metadata(metadata: Dict[str, Any]) -> Dict[str, Any]:
        """Ensure all metadata values are ChromaDB-supported primitives."""
        sanitized: Dict[str, Any] = {}
        for key, value in metadata.items():
            if isinstance(value, (str, int, float, bool)):
                sanitized[key] = value
            elif value is None:
                continue
            else:
                sanitized[key] = str(value)
        return sanitized
