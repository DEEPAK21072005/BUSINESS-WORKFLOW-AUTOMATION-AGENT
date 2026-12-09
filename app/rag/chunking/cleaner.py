"""Text cleaning and normalization utilities prior to chunking."""

import re
import unicodedata

from app.rag.exceptions import ChunkingError

_HORIZONTAL_WS_RE = re.compile(r"[ \t\f\v]+")
_MULTI_NEWLINE_RE = re.compile(r"\n{3,}")


class TextCleaner:
    """Cleans raw document text while preserving paragraph structure."""

    @staticmethod
    def clean(text: str) -> str:
        """Normalize unicode characters, strip control chars, and collapse excess whitespace."""
        if not isinstance(text, str):
            raise ChunkingError("Input text must be a string.")

        normalized = unicodedata.normalize("NFKC", text)
        normalized = normalized.replace("\r\n", "\n").replace("\r", "\n")

        # Remove non-printable control characters except newline and tab
        cleaned_chars = [
            ch for ch in normalized if ch in ("\n", "\t") or unicodedata.category(ch)[0] != "C"
        ]
        cleaned = "".join(cleaned_chars)

        lines = [_HORIZONTAL_WS_RE.sub(" ", line).strip() for line in cleaned.split("\n")]
        result = "\n".join(lines).strip()
        result = _MULTI_NEWLINE_RE.sub("\n\n", result)

        if not result:
            raise ChunkingError("Document text is empty after cleaning.")

        return result
