from __future__ import annotations
import re
from typing import Any

from app.core.config import get_settings
from app.core.exceptions import ForbiddenError
from app.database.connection import Database
from app.models.enums import Permission
from app.models.principal import Principal
from app.services.documents import DocumentService
from app.services.requests import RequestService

_INFO_PREFIXES = (
    "what is ",
    "what are ",
    "how many ",
    "how much ",
    "how do i ",
    "how does ",
    "how to ",
    "where ",
    "when ",
    "why ",
    "explain ",
    "tell me about ",
    "summarize ",
)

_DIRECT_REQUEST_RE = re.compile(
    r"\b(i need|give me|provide me|assign me|grant me|can i get|could i get|"
    r"can you assign|can you grant|please approve|requesting|need approval)\b"
)
_REQUEST_INTENT_RE = re.compile(
    r"\b(need|needs|want|assign|assignment|grant|provision|issue|allocate|"
    r"request|requesting|approve|approval|reset|enable|setup|set up|get|give)\b"
)
_HARDWARE_RE = re.compile(
    r"\b(laptop|macbook|notebook|desktop|monitor|workstation|hardware|device|equipment)\b"
)
_CREDENTIAL_RE = re.compile(
    r"\b(credential|credentials|password|passcode|api key|apikey|access key|"
    r"secret|token|ssh|vpn|admin access|root access|database access|db access|"
    r"prod access|production access|login|account|permission|access)\b"
)
_EXPLICIT_APPROVAL_RE = re.compile(
    r"\b(needs? approval|requires? approval|for approval|request approval|"
    r"please approve|approve my)\b"
)
_CLAUSE_SPLIT_RE = re.compile(
    r"(?<=[.?!;\n])\s+|\s*(?:,?\s*\band\s+also\b|,?\s*\balso\b)\s+|"
    r"\s+and\s+(?=(?:also|get|tell|show|find|list|explain|summarize|what|how|where|when|why)\b)",
    re.IGNORECASE,
)
_LEADING_FILLER_RE = re.compile(r"^(?:and\s+)?(?:also|please)\b[\s,:-]*", re.IGNORECASE)


def detect_approval_reason(message: str) -> str|None:
    text = " ".join(message.strip().lower().split())
    if not text:
        return None
    if text.startswith(_INFO_PREFIXES) and not _DIRECT_REQUEST_RE.search(text):
        return None
    if _HARDWARE_RE.search(text) and _REQUEST_INTENT_RE.search(text):
        return "Laptop / Hardware Assignment"
    if _CREDENTIAL_RE.search(text) and _REQUEST_INTENT_RE.search(text):
        return "Credential / Access Request"
    if _EXPLICIT_APPROVAL_RE.search(text):
        return "Approval Request"
    return None


def _clean_approval_title(reason: str, text: str) -> str:
    cleaned = text.strip()
    prefix = f"{reason}:"
    while cleaned.lower().startswith(prefix.lower()):
        cleaned = cleaned[len(prefix) :].strip()
    return f"{reason}: {(cleaned or text.strip())[:80]}"


def _split_approval_and_rag(message: str) -> tuple[str | None, str, str]:
    
    clauses = [c.strip() for c in _CLAUSE_SPLIT_RE.split(message.strip()) if c.strip()]
    approval_parts: list[str] = []
    rag_parts: list[str] = []
    reasons: list[str] = []

    for clause in clauses:
        reason = detect_approval_reason(clause)
        if reason:
            approval_parts.append(clause)
            if reason not in reasons:
                reasons.append(reason)
        else:
            rag_parts.append(clause)

    if not approval_parts:
        return None, "", message.strip()

    reason_label = " & ".join(reasons) if len(reasons) > 1 else reasons[0]
    approval_text = " ".join(approval_parts).strip()
    rag_raw = " ".join(rag_parts).strip()
    rag_query = _LEADING_FILLER_RE.sub("", rag_raw).strip()
    return reason_label, approval_text, rag_query


class AssistantService:
    def __init__(self, db: Database) -> None:
        self.db = db
        self.settings = get_settings()
        self.documents = DocumentService(db)
        self.requests = RequestService(db)

    def chat(
        self,
        principal: Principal,
        message: str,
        *,
        document_ids: list[str] | None = None,
        top_k: int | None = None,
    ) -> dict[str, Any]:
        if not principal.has(Permission.ASSISTANT_CHAT):
            raise ForbiddenError("Your role cannot access the assistant")

        approval_reason, approval_text, rag_query = _split_approval_and_rag(message)
        if approval_reason:
            req = self.requests.create(
                principal,
                title=_clean_approval_title(approval_reason, approval_text),
                question=approval_text,
                request_type="general",
            )
            approval_msg = (
                f"1. Approval Request ({approval_reason}) — Waiting for Approval:\n"
                f'Submitted "{approval_text}" for human approval '
                f"(Status: {req['status']}, valid for {self.settings.approval_expiry_hours} hours)."
            )
            if len(rag_query) >= 2:
                rag = self.documents.ask(
                    principal,
                    rag_query,
                    document_ids=document_ids,
                    top_k=top_k,
                )
                combined_answer = (
                    f"{approval_msg}\n\n"
                    f'2. Answer for "{rag_query}":\n'
                    f"{rag['answer']}"
                )
                return {
                    "answer": combined_answer,
                    "answer_chunks": rag["answer_chunks"],
                    "sources": rag["sources"],
                    "answer_source": f"approval_gate+{rag['answer_source']}",
                    "documents_used": rag["documents_used"],
                    "requires_approval": True,
                    "approval_reason": approval_reason,
                    "approval_request": req,
                    "rag_answer": rag["answer"],
                }

            return {
                "answer": (
                    f"This needs human approval ({approval_reason}). "
                    f"I submitted an approval request for you (Status: {req['status']}, "
                    f"valid for {self.settings.approval_expiry_hours} hours) and it is waiting for approval."
                ),
                "answer_chunks": [],
                "sources": [],
                "answer_source": "approval_gate",
                "documents_used": 0,
                "requires_approval": True,
                "approval_reason": approval_reason,
                "approval_request": req,
                "rag_answer": None,
            }

        return self.documents.ask(
            principal,
            message,
            document_ids=document_ids,
            top_k=top_k,
        )
