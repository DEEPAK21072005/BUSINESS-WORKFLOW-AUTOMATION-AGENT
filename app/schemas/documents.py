"""API schemas for documents and Assistant RAG chat."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class DocumentOut(BaseModel):
    document_id: UUID
    owner_user_id: UUID
    owner_name: str | None = None
    owner_email: str | None = None
    scope: str
    title: str
    filename: str
    content_type: str | None = None
    size_bytes: int
    chunk_count: int = 0
    created_at: datetime | None = None


class DocumentList(BaseModel):
    items: list[DocumentOut]
    total: int


class ChatSource(BaseModel):
    document_id: UUID | None = None
    title: str | None = None
    scope: str | None = None
    chunk_index: int | None = None
    source_type: str = "document"
    snippet: str = ""
    score: float | None = None


class AssistantChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: str = Field(min_length=2, max_length=4000)
    document_ids: list[UUID] = Field(default_factory=list)
    top_k: int = Field(default=5, ge=1, le=12)


class AssistantChatResponse(BaseModel):
    answer: str
    answer_chunks: list[str] = Field(default_factory=list)
    sources: list[ChatSource] = Field(default_factory=list)
    answer_source: str = "extractive"
    documents_used: int = 0
