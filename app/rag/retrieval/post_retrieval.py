"""Post-retrieval optimization: deduplication, relevance filtering, reranking, ordering, and token budget."""

from dataclasses import dataclass, field
import re
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from app.rag.config import RAGSettings
from app.rag.exceptions import RetrievalError
from app.rag.schemas import RetrievedChunk

try:
    import tiktoken

    _ENCODING = tiktoken.get_encoding("cl100k_base")
except Exception:  # pragma: no cover
    _ENCODING = None

_WORD_RE = re.compile(r"\b[a-zA-Z0-9_]+\b")
RerankerFn = Callable[[str, Sequence[RetrievedChunk]], List[RetrievedChunk]]


@dataclass
class PostRetrievalResult:
    """Output produced after post-retrieval filtering, reranking, and token budgeting."""

    chunks: List[RetrievedChunk] = field(default_factory=list)
    dropped_duplicates: int = 0
    dropped_low_relevance: int = 0
    dropped_by_budget: int = 0
    total_tokens: int = 0
    metadata: Dict[str, Any] = field(default_factory=dict)


class PostRetrievalProcessor:
    """Configurable post-retrieval pipeline forRetrievedChunks."""

    def __init__(
        self,
        settings: RAGSettings,
        enable_deduplication: bool = True,
        enable_reranking: bool = True,
        enable_token_budget: bool = True,
        ordering_strategy: str = "score_desc",
        lexical_weight: float = 0.2,
        custom_reranker: Optional[RerankerFn] = None,
    ) -> None:
        if not (0.0 <= lexical_weight <= 1.0):
            raise RetrievalError("lexical_weight must be between 0.0 and 1.0.")
        if ordering_strategy not in ("score_desc", "document_order"):
            raise RetrievalError("ordering_strategy must be 'score_desc' or 'document_order'.")

        self._settings = settings
        self._enable_deduplication = enable_deduplication
        self._enable_reranking = enable_reranking
        self._enable_token_budget = enable_token_budget
        self._ordering_strategy = ordering_strategy
        self._lexical_weight = lexical_weight
        self._custom_reranker = custom_reranker

    def process(
        self,
        query: str,
        chunks: Sequence[RetrievedChunk],
        min_score: Optional[float] = None,
        max_tokens: Optional[int] = None,
    ) -> PostRetrievalResult:
        """Run configured post-retrieval steps and return PostRetrievalResult."""
        if not chunks:
            return PostRetrievalResult()

        threshold = min_score if min_score is not None else self._settings.similarity_threshold
        budget = max_tokens if max_tokens is not None else self._settings.max_context_tokens
        if budget <= 0:
            raise RetrievalError(f"max_tokens must be greater than 0, got {budget}.")

        working = list(chunks)
        dropped_low_relevance = 0
        dropped_duplicates = 0
        dropped_by_budget = 0

        # 1. Relevance filtering
        relevant = [c for c in working if c.score >= threshold]
        dropped_low_relevance = len(working) - len(relevant)
        working = relevant

        # 2. Duplicate removal
        if self._enable_deduplication and working:
            before = len(working)
            working = self.deduplicate(working)
            dropped_duplicates = before - len(working)

        # 3. Re-ranking
        if self._enable_reranking and working:
            if self._custom_reranker is not None:
                working = self._custom_reranker(query, working)
            else:
                working = self.rerank_hybrid_lexical(query, working, self._lexical_weight)

        # 4. Context ordering
        working = self.order_chunks(working, strategy=self._ordering_strategy)

        # 5. Token-budget management
        total_tokens = 0
        if self._enable_token_budget and working:
            before = len(working)
            working, total_tokens = self.apply_token_budget(working, budget)
            dropped_by_budget = before - len(working)
        else:
            total_tokens = sum(self.count_tokens(c.content) for c in working)

        return PostRetrievalResult(
            chunks=working,
            dropped_duplicates=dropped_duplicates,
            dropped_low_relevance=dropped_low_relevance,
            dropped_by_budget=dropped_by_budget,
            total_tokens=total_tokens,
            metadata={
                "ordering_strategy": self._ordering_strategy,
                "token_budget": budget,
                "threshold": threshold,
            },
        )

    @staticmethod
    def deduplicate(chunks: Sequence[RetrievedChunk]) -> List[RetrievedChunk]:
        """Remove duplicate chunks by chunk_id or normalized content, keeping highest score."""
        ordered = sorted(chunks, key=lambda c: c.score, reverse=True)
        seen_ids: set[str] = set()
        seen_texts: set[str] = set()
        unique: List[RetrievedChunk] = []

        for chunk in ordered:
            norm_text = " ".join(chunk.content.split()).lower()
            if chunk.chunk_id in seen_ids or norm_text in seen_texts:
                continue
            seen_ids.add(chunk.chunk_id)
            seen_texts.add(norm_text)
            unique.append(chunk)

        return unique

    @staticmethod
    def rerank_hybrid_lexical(
        query: str,
        chunks: Sequence[RetrievedChunk],
        lexical_weight: float = 0.2,
    ) -> List[RetrievedChunk]:
        """Blend semantic score with query-term lexical overlap for exact-term precision."""
        query_terms = set(_WORD_RE.findall(query.lower()))
        if not query_terms:
            return sorted(chunks, key=lambda c: c.score, reverse=True)

        reranked: List[RetrievedChunk] = []
        for chunk in chunks:
            chunk_terms = set(_WORD_RE.findall(chunk.content.lower()))
            overlap = len(query_terms & chunk_terms) / len(query_terms)
            blended = (1.0 - lexical_weight) * chunk.score + lexical_weight * overlap
            reranked.append(
                RetrievedChunk(
                    chunk_id=chunk.chunk_id,
                    document_id=chunk.document_id,
                    content=chunk.content,
                    score=round(min(1.0, max(0.0, blended)), 6),
                    metadata=dict(chunk.metadata),
                )
            )

        reranked.sort(key=lambda c: c.score, reverse=True)
        return reranked

    @staticmethod
    def order_chunks(
        chunks: Sequence[RetrievedChunk],
        strategy: str = "score_desc",
    ) -> List[RetrievedChunk]:
        """Order chunks either by descending score or grouped by document & chunk_index."""
        if strategy == "score_desc":
            return sorted(chunks, key=lambda c: c.score, reverse=True)

        # document_order: rank documents by their highest-scoring chunk, then sort chunks by chunk_index
        doc_best: Dict[str, float] = {}
        for chunk in chunks:
            doc_id = chunk.document_id or chunk.chunk_id
            doc_best[doc_id] = max(doc_best.get(doc_id, 0.0), chunk.score)

        return sorted(
            chunks,
            key=lambda c: (
                -doc_best.get(c.document_id or c.chunk_id, 0.0),
                int(c.metadata.get("chunk_index", 0)),
            ),
        )

    @classmethod
    def apply_token_budget(
        cls,
        chunks: Sequence[RetrievedChunk],
        max_tokens: int,
    ) -> Tuple[List[RetrievedChunk], int]:
        """Select chunks in priority order up to max_tokens."""
        selected: List[RetrievedChunk] = []
        used_tokens = 0

        for chunk in chunks:
            tokens = cls.count_tokens(chunk.content)
            if used_tokens + tokens > max_tokens:
                continue
            selected.append(chunk)
            used_tokens += tokens

        return selected, used_tokens

    @staticmethod
    def count_tokens(text: str) -> int:
        if _ENCODING is not None:
            return len(_ENCODING.encode(text))
        return max(1, len(text) // 4)
