"""Centralized configuration for the RAG pipeline."""

from dataclasses import dataclass
from pathlib import Path
import os
from typing import Tuple

from app.rag.exceptions import RAGConfigurationError


def _project_root() -> Path:
    """Return the repository root directory."""
    return Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class RAGSettings:
    """Immutable configuration settings for the ChromaDB-backed RAG pipeline."""

    documents_dir: Path
    chroma_persist_dir: Path
    collection_name: str
    supported_extensions: Tuple[str, ...]
    max_file_size_mb: int
    chunk_size: int
    chunk_overlap: int
    embedding_provider: str
    embedding_model: str
    embedding_batch_size: int
    default_top_k: int
    similarity_threshold: float
    max_context_tokens: int
    llm_model: str
    llm_api_key: str

    def __post_init__(self) -> None:
        if not self.collection_name:
            raise RAGConfigurationError("collection_name cannot be empty.")
        if not self.supported_extensions or any(not ext.startswith(".") for ext in self.supported_extensions):
            raise RAGConfigurationError("supported_extensions must contain extensions starting with '.'.")
        if self.max_file_size_mb <= 0:
            raise RAGConfigurationError("max_file_size_mb must be greater than 0.")
        if self.chunk_size <= 0:
            raise RAGConfigurationError("chunk_size must be greater than 0.")
        if self.chunk_overlap < 0:
            raise RAGConfigurationError("chunk_overlap cannot be negative.")
        if self.chunk_overlap >= self.chunk_size:
            raise RAGConfigurationError("chunk_overlap must be smaller than chunk_size.")
        if self.embedding_batch_size <= 0:
            raise RAGConfigurationError("embedding_batch_size must be greater than 0.")
        if self.default_top_k <= 0:
            raise RAGConfigurationError("default_top_k must be greater than 0.")
        if not (0.0 <= self.similarity_threshold <= 1.0):
            raise RAGConfigurationError("similarity_threshold must be between 0.0 and 1.0.")
        if self.max_context_tokens <= 0:
            raise RAGConfigurationError("max_context_tokens must be greater than 0.")


def _load_dotenv_file(dotenv_path: Path) -> None:
    """Populate os.environ from a .env file without overriding existing env vars."""
    if not dotenv_path.is_file():
        return
    for raw_line in dotenv_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def _require_env(name: str) -> str:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        raise RAGConfigurationError(f"Missing required environment variable: {name}")
    return raw.strip()


def _require_int_env(name: str) -> int:
    raw = _require_env(name)
    try:
        return int(raw)
    except ValueError as exc:
        raise RAGConfigurationError(f"{name} must be a valid integer, got {raw!r}.", cause=exc) from exc


def _require_float_env(name: str) -> float:
    raw = _require_env(name)
    try:
        return float(raw)
    except ValueError as exc:
        raise RAGConfigurationError(f"{name} must be a valid float, got {raw!r}.", cause=exc) from exc


def _require_extensions_env(name: str) -> Tuple[str, ...]:
    raw = _require_env(name)
    items = tuple(part.strip().lower() for part in raw.split(",") if part.strip())
    if not items:
        raise RAGConfigurationError(f"{name} must list at least one file extension.")
    return items


def _resolve_path_env(name: str, root: Path) -> Path:
    candidate = Path(_require_env(name))
    return candidate if candidate.is_absolute() else (root / candidate)


def get_rag_settings(dotenv_path: Path | None = None) -> RAGSettings:
    """Load RAGSettings strictly from environment variables (and .env file)."""
    root = _project_root()
    _load_dotenv_file(dotenv_path if dotenv_path is not None else (root / ".env"))

    return RAGSettings(
        documents_dir=_resolve_path_env("RAG_DOCUMENTS_DIR", root),
        chroma_persist_dir=_resolve_path_env("RAG_CHROMA_DIR", root),
        collection_name=_require_env("RAG_COLLECTION_NAME"),
        supported_extensions=_require_extensions_env("RAG_SUPPORTED_EXTENSIONS"),
        max_file_size_mb=_require_int_env("RAG_MAX_FILE_SIZE_MB"),
        chunk_size=_require_int_env("RAG_CHUNK_SIZE"),
        chunk_overlap=_require_int_env("RAG_CHUNK_OVERLAP"),
        embedding_provider=_require_env("RAG_EMBEDDING_PROVIDER"),
        embedding_model=_require_env("RAG_EMBEDDING_MODEL"),
        embedding_batch_size=_require_int_env("RAG_EMBEDDING_BATCH_SIZE"),
        default_top_k=_require_int_env("RAG_TOP_K"),
        similarity_threshold=_require_float_env("RAG_SIMILARITY_THRESHOLD"),
        max_context_tokens=_require_int_env("RAG_MAX_CONTEXT_TOKENS"),
        llm_model=os.getenv("LLM_MODEL", "").strip(),
        llm_api_key=os.getenv("LLM_API_KEY", "").strip(),
    )
