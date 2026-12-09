"""Concrete embedding providers and batching/retry/caching EmbeddingService."""

import hashlib
import logging
import time
from typing import Dict, List, Optional, Sequence, Tuple

from app.rag.config import RAGSettings
from app.rag.embeddings.base import BaseEmbeddingProvider
from app.rag.exceptions import EmbeddingError, RAGConfigurationError
from app.rag.schemas import DocumentChunk

logger = logging.getLogger(__name__)


class HuggingFaceEmbeddingProvider(BaseEmbeddingProvider):
    """HuggingFace embedding provider via langchain-huggingface and sentence-transformers."""

    def __init__(self, model_name: str = "sentence-transformers/all-MiniLM-L6-v2") -> None:
        self._model_name = model_name
        self._client = None

    @property
    def model_name(self) -> str:
        return self._model_name

    def _get_client(self):
        if self._client is None:
            from langchain_huggingface import HuggingFaceEmbeddings

            self._client = HuggingFaceEmbeddings(
                model_name=self._model_name,
                encode_kwargs={"normalize_embeddings": True},
            )
        return self._client

    def embed_texts(self, texts: Sequence[str]) -> List[List[float]]:
        if not texts:
            return []
        try:
            vectors = self._get_client().embed_documents(list(texts))
            return [[float(x) for x in vec] for vec in vectors]
        except Exception as exc:
            raise EmbeddingError(f"HuggingFace embedding generation failed: {exc}", cause=exc) from exc

    def embed_query(self, query: str) -> List[float]:
        try:
            vector = self._get_client().embed_query(query)
            return [float(x) for x in vector]
        except Exception as exc:
            raise EmbeddingError(f"HuggingFace query embedding failed: {exc}", cause=exc) from exc


class ChromaDefaultEmbeddingProvider(BaseEmbeddingProvider):
    """Local ONNX MiniLM-L6-v2 embedding provider bundled with ChromaDB."""

    def __init__(self, model_name: str = "all-MiniLM-L6-v2") -> None:
        self._model_name = model_name
        self._ef = None

    @property
    def model_name(self) -> str:
        return self._model_name

    def _get_ef(self):
        if self._ef is None:
            from chromadb.utils.embedding_functions import DefaultEmbeddingFunction

            self._ef = DefaultEmbeddingFunction()
        return self._ef

    def embed_texts(self, texts: Sequence[str]) -> List[List[float]]:
        if not texts:
            return []
        try:
            vectors = self._get_ef()(list(texts))
            return [[float(x) for x in vec] for vec in vectors]
        except Exception as exc:
            raise EmbeddingError(f"Local embedding generation failed: {exc}", cause=exc) from exc

    def embed_query(self, query: str) -> List[float]:
        return self.embed_texts([query])[0]


class OpenAIEmbeddingProvider(BaseEmbeddingProvider):
    """OpenAI embedding provider via langchain-openai."""

    def __init__(self, model_name: str, api_key: str) -> None:
        if not api_key:
            raise RAGConfigurationError("LLM_API_KEY must be set when using the 'openai' embedding provider.")
        self._model_name = model_name
        self._api_key = api_key
        self._client = None

    @property
    def model_name(self) -> str:
        return self._model_name

    def _get_client(self):
        if self._client is None:
            from langchain_openai import OpenAIEmbeddings

            self._client = OpenAIEmbeddings(model=self._model_name, api_key=self._api_key)
        return self._client

    def embed_texts(self, texts: Sequence[str]) -> List[List[float]]:
        if not texts:
            return []
        try:
            return self._get_client().embed_documents(list(texts))
        except Exception as exc:
            raise EmbeddingError(f"OpenAI embedding generation failed: {exc}", cause=exc) from exc

    def embed_query(self, query: str) -> List[float]:
        try:
            return self._get_client().embed_query(query)
        except Exception as exc:
            raise EmbeddingError(f"OpenAI query embedding failed: {exc}", cause=exc) from exc


class EmbeddingService:
    """Handles batching, retries, and content-hash caching around a BaseEmbeddingProvider."""

    def __init__(
        self,
        provider: BaseEmbeddingProvider,
        batch_size: int = 32,
        max_retries: int = 3,
        base_delay_seconds: float = 0.5,
    ) -> None:
        if batch_size <= 0:
            raise RAGConfigurationError("batch_size must be greater than 0.")
        self._provider = provider
        self._batch_size = batch_size
        self._max_retries = max_retries
        self._base_delay_seconds = base_delay_seconds
        self._cache: Dict[Tuple[str, str], List[float]] = {}

    @property
    def model_name(self) -> str:
        return self._provider.model_name

    @property
    def cache_size(self) -> int:
        return len(self._cache)

    def clear_cache(self) -> None:
        self._cache.clear()

    def embed_texts(self, texts: Sequence[str]) -> List[List[float]]:
        """Generate embeddings for texts with deduplicated caching, batching, and retries."""
        if not texts:
            return []

        keys: List[Tuple[str, str]] = [self._cache_key(t) for t in texts]
        missing_indices: List[int] = []
        seen_missing: Dict[Tuple[str, str], str] = {}

        for idx, (text, key) in enumerate(zip(texts, keys)):
            if key not in self._cache and key not in seen_missing:
                seen_missing[key] = text
                missing_indices.append(idx)

        if seen_missing:
            unique_items = list(seen_missing.items())
            for start in range(0, len(unique_items), self._batch_size):
                batch = unique_items[start : start + self._batch_size]
                batch_keys = [item[0] for item in batch]
                batch_texts = [item[1] for item in batch]
                vectors = self._embed_batch_with_retry(batch_texts)
                if len(vectors) != len(batch_texts):
                    raise EmbeddingError(
                        f"Provider returned {len(vectors)} embeddings for {len(batch_texts)} texts."
                    )
                for key, vector in zip(batch_keys, vectors):
                    self._cache[key] = vector

        return [list(self._cache[key]) for key in keys]

    def embed_chunks(self, chunks: Sequence[DocumentChunk]) -> List[List[float]]:
        """Generate embeddings for a sequence of DocumentChunks."""
        return self.embed_texts([chunk.content for chunk in chunks])

    def embed_query(self, query: str) -> List[float]:
        """Generate an embedding for a single search query with caching and retries."""
        cleaned = query.strip()
        if not cleaned:
            raise EmbeddingError("Query text cannot be empty.")

        key = self._cache_key(cleaned)
        if key in self._cache:
            return list(self._cache[key])

        vector = self._execute_with_retry(lambda: self._provider.embed_query(cleaned))
        self._cache[key] = vector
        return list(vector)

    def _embed_batch_with_retry(self, texts: Sequence[str]) -> List[List[float]]:
        return self._execute_with_retry(lambda: self._provider.embed_texts(texts))

    def _execute_with_retry(self, fn):
        last_exc: Optional[Exception] = None
        for attempt in range(self._max_retries + 1):
            try:
                return fn()
            except Exception as exc:
                last_exc = exc
                if attempt >= self._max_retries:
                    break
                delay = self._base_delay_seconds * (2**attempt)
                logger.warning(
                    "Embedding call failed (attempt %d/%d): %s. Retrying in %.2fs.",
                    attempt + 1,
                    self._max_retries + 1,
                    exc,
                    delay,
                )
                time.sleep(delay)

        raise EmbeddingError(
            f"Embedding generation failed after {self._max_retries + 1} attempts: {last_exc}",
            cause=last_exc,
        ) from last_exc

    def _cache_key(self, text: str) -> Tuple[str, str]:
        digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
        return (self._provider.model_name, digest)


def create_embedding_service(settings: RAGSettings) -> EmbeddingService:
    """Factory that builds an EmbeddingService from RAGSettings."""
    provider_name = settings.embedding_provider.strip().lower()
    if provider_name in ("huggingface", "sentence-transformers"):
        provider: BaseEmbeddingProvider = HuggingFaceEmbeddingProvider(model_name=settings.embedding_model)
    elif provider_name in ("chroma-default", "local"):
        provider = ChromaDefaultEmbeddingProvider(model_name=settings.embedding_model)
    elif provider_name == "openai":
        provider = OpenAIEmbeddingProvider(
            model_name=settings.embedding_model,
            api_key=settings.llm_api_key,
        )
    else:
        raise RAGConfigurationError(
            f"Unsupported embedding_provider {settings.embedding_provider!r}. "
            "Supported: huggingface, sentence-transformers, chroma-default, local, openai."
        )

    return EmbeddingService(
        provider=provider,
        batch_size=settings.embedding_batch_size,
    )
