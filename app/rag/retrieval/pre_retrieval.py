"""Pre-retrieval query optimization: normalization, expansion, metadata extraction, and rewrite hook."""

from dataclasses import dataclass, field
import re
from typing import Any, Callable, Dict, List, Optional
import unicodedata

from app.rag.exceptions import RetrievalError
from app.rag.schemas import RAGQuery

_WHITESPACE_RE = re.compile(r"\s+")

_BUSINESS_ACRONYMS: Dict[str, str] = {
    "hr": "human resources",
    "it": "information technology",
    "sop": "standard operating procedure",
    "hitl": "human in the loop approval",
    "vpn": "virtual private network",
    "nda": "non disclosure agreement",
    "dag": "directed acyclic graph",
}

_FILE_TYPE_HINTS: Dict[str, str] = {
    "pdf": ".pdf",
    "docx": ".docx",
    "word": ".docx",
    "csv": ".csv",
    "markdown": ".md",
}


@dataclass
class PreRetrievalResult:
    """Result of pre-retrieval query optimization."""

    original_query: str
    optimized_query: str
    expanded_terms: List[str] = field(default_factory=list)
    metadata_filter: Optional[Dict[str, Any]] = None
    rewritten: bool = False


class QueryOptimizer:
    """Optimizes incoming RAGQuery objects before embedding and vector search."""

    def __init__(
        self,
        acronyms: Optional[Dict[str, str]] = None,
        enable_acronym_expansion: bool = True,
        enable_file_type_inference: bool = True,
        query_rewriter: Optional[Callable[[str], str]] = None,
    ) -> None:
        self._acronyms = acronyms if acronyms is not None else dict(_BUSINESS_ACRONYMS)
        self._enable_acronym_expansion = enable_acronym_expansion
        self._enable_file_type_inference = enable_file_type_inference
        self._query_rewriter = query_rewriter

    def optimize(self, request: RAGQuery) -> tuple[RAGQuery, PreRetrievalResult]:
        """Normalize, optionally rewrite/expand, and build a metadata-aware RAGQuery."""
        if not isinstance(request.query, str) or not request.query.strip():
            raise RetrievalError("Query cannot be empty for pre-retrieval optimization.")

        normalized = self.normalize_query(request.query)
        rewritten = False
        working_query = normalized

        if self._query_rewriter is not None:
            try:
                candidate = self._query_rewriter(working_query).strip()
                if candidate:
                    working_query = self.normalize_query(candidate)
                    rewritten = working_query != normalized
            except Exception as exc:
                raise RetrievalError(f"Query rewriter failed: {exc}", cause=exc) from exc

        expanded_terms: List[str] = []
        if self._enable_acronym_expansion:
            working_query, expanded_terms = self._expand_acronyms(working_query)

        merged_filter = self._build_metadata_filter(normalized, request.metadata_filter)

        optimized_request = RAGQuery(
            query=working_query,
            top_k=request.top_k,
            metadata_filter=merged_filter,
            score_threshold=request.score_threshold,
        )
        result = PreRetrievalResult(
            original_query=request.query,
            optimized_query=working_query,
            expanded_terms=expanded_terms,
            metadata_filter=merged_filter,
            rewritten=rewritten,
        )
        return optimized_request, result

    @staticmethod
    def normalize_query(query: str) -> str:
        """Normalize unicode, strip excess whitespace, and trim trailing noise."""
        text = unicodedata.normalize("NFKC", query)
        text = _WHITESPACE_RE.sub(" ", text).strip()
        return text

    def _expand_acronyms(self, query: str) -> tuple[str, List[str]]:
        tokens = re.findall(r"\b[a-zA-Z]{2,6}\b", query)
        expansions: List[str] = []
        lower_query = query.lower()

        for token in tokens:
            key = token.lower()
            expansion = self._acronyms.get(key)
            if expansion and expansion not in lower_query and expansion not in expansions:
                expansions.append(expansion)

        if not expansions:
            return query, []
        return f"{query} ({', '.join(expansions)})", expansions

    def _build_metadata_filter(
        self,
        normalized_query: str,
        explicit_filter: Optional[Dict[str, Any]],
    ) -> Optional[Dict[str, Any]]:
        if explicit_filter is not None:
            return dict(explicit_filter)

        if not self._enable_file_type_inference:
            return None

        lower = normalized_query.lower()
        for keyword, ext in _FILE_TYPE_HINTS.items():
            if re.search(rf"\bin\s+{keyword}\b|\b{keyword}\s+file\b", lower):
                return {"file_type": ext}
        return None
