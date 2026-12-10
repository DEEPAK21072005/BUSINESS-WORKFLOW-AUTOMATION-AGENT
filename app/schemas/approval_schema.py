"""Pydantic schemas for Human-in-the-Loop (HITL) approval endpoints."""

from typing import List, Optional

from pydantic import BaseModel, Field


class CreateCheckpointRequest(BaseModel):
    """Request payload to create a PENDING HITL approval checkpoint."""

    requester_user_id: str = Field(..., min_length=1)
    title: str = Field(..., min_length=1, max_length=200)
    question: str = Field(..., min_length=1)
    request_type: str = Field(default="general", pattern="^(general|qa_review)$")
    proposed_answer: Optional[str] = None
    workflow_id: Optional[str] = None
    task_id: Optional[str] = None


class ApprovalCheckpointResponse(BaseModel):
    """Persisted HITL approval checkpoint."""

    request_id: str
    user_id: str
    request_type: str
    title: str
    question: str
    proposed_answer: Optional[str] = None
    status: str
    expires_at: str
    created_at: str
    workflow_id: Optional[str] = None
    task_id: Optional[str] = None


class ApprovalDecisionRequest(BaseModel):
    """Manager decision payload for approving or rejecting a checkpoint."""

    decision_note: Optional[str] = None
    approved_answer: Optional[str] = None
    answer_chunk_doc_id: Optional[str] = None


class ApprovalDecisionResponse(BaseModel):
    """Result returned after an approve/reject decision."""

    request_id: str
    status: str
    decided_by_user_id: str
    decision_note: Optional[str] = None
    approved_answer: Optional[str] = None
    decided_at: Optional[str] = None
    resumed_workflow: bool = False


class ApprovalRequestItem(BaseModel):
    """Approval request row returned by list and detail endpoints."""

    request_id: str
    user_id: str
    request_type: str
    title: str
    question: str
    proposed_answer: Optional[str] = None
    approved_answer: Optional[str] = None
    answer_chunk_doc_id: Optional[str] = None
    status: str
    decided_by_user_id: Optional[str] = None
    decision_note: Optional[str] = None
    created_at: str
    expires_at: str
    decided_at: Optional[str] = None
    user_name: Optional[str] = None
    user_email: Optional[str] = None
    decided_by_name: Optional[str] = None
    decided_by_email: Optional[str] = None


class ApprovalListResponse(BaseModel):
    """List of approval requests."""

    total: int
    items: List[ApprovalRequestItem] = Field(default_factory=list)
