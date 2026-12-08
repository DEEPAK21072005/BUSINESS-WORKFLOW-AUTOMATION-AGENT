"""API schemas for Human-in-the-Loop requests and decisions."""

from __future__ import annotations

from datetime import datetime

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class RequestCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, max_length=240)
    question: str = Field(min_length=2, max_length=4000)
    proposed_answer: str | None = Field(default=None, max_length=12000)
    request_type: str = Field(default="general")

    @field_validator("question")
    @classmethod
    def _clean_question(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("question must be at least 2 characters")
        return cleaned

    @field_validator("request_type")
    @classmethod
    def _clean_type(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if cleaned not in {"general", "qa_review"}:
            raise ValueError("request_type must be 'general' or 'qa_review'")
        return cleaned


class RequestDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: str = Field(min_length=4, max_length=16)
    note: str | None = Field(default=None, max_length=2000)
    approved_answer: str | None = Field(default=None, max_length=12000)

    @field_validator("decision")
    @classmethod
    def _clean_decision(cls, value: str) -> str:
        cleaned = value.strip().upper()
        if cleaned in {"APPROVE", "APPROVED", "ACCEPT", "ACCEPTED"}:
            return "APPROVED"
        if cleaned in {"REJECT", "REJECTED", "DECLINE", "DECLINED"}:
            return "REJECTED"
        raise ValueError("decision must be APPROVED or REJECTED")


class RequestOut(BaseModel):
    request_id: UUID
    user_id: UUID
    user_name: str | None = None
    user_email: str | None = None
    request_type: str
    title: str
    question: str
    proposed_answer: str | None = None
    approved_answer: str | None = None
    answer_chunk_doc_id: UUID | None = None
    answer_chunks_indexed: int = 0
    status: str
    decided_by_user_id: UUID | None = None
    decided_by_name: str | None = None
    decided_by_email: str | None = None
    decision_note: str | None = None
    created_at: datetime
    expires_at: datetime
    decided_at: datetime | None = None


class RequestList(BaseModel):
    items: list[RequestOut]
    total: int
