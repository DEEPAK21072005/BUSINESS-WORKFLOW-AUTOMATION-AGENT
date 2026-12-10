"""Service facade wrapping ApprovalAgent for FastAPI routes and Orchestrator integration."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from app.approvals.approval_manager import (
    ApprovalAgent,
    ApprovalCheckpoint,
    ApprovalDecision,
    DecisionCallback,
)
from app.database.connection import Database
from app.models.enums import RequestStatus
from app.models.principle import Principal


class ApprovalService:
    """Application service for creating, listing, approving, and rejecting HITL requests."""

    def __init__(
        self,
        db: Database,
        agent: Optional[ApprovalAgent] = None,
        expiry_hours: int = 24,
        on_decision: Optional[DecisionCallback] = None,
    ) -> None:
        self._db = db
        self._agent = agent or ApprovalAgent(
            db=db,
            expiry_hours=expiry_hours,
            on_decision=on_decision,
        )

    @property
    def agent(self) -> ApprovalAgent:
        return self._agent

    def create_checkpoint(
        self,
        *,
        requester_user_id: str,
        title: str,
        question: str,
        request_type: str = "general",
        proposed_answer: Optional[str] = None,
        workflow_id: Optional[str] = None,
        task_id: Optional[str] = None,
    ) -> ApprovalCheckpoint:
        return self._agent.request_approval(
            requester_user_id=requester_user_id,
            title=title,
            question=question,
            request_type=request_type,
            proposed_answer=proposed_answer,
            workflow_id=workflow_id,
            task_id=task_id,
        )

    def approve(
        self,
        *,
        request_id: str,
        approver: Principal,
        decision_note: Optional[str] = None,
        approved_answer: Optional[str] = None,
        answer_chunk_doc_id: Optional[str] = None,
    ) -> ApprovalDecision:
        return self._agent.process_decision(
            request_id=request_id,
            approver=approver,
            approve=True,
            decision_note=decision_note,
            approved_answer=approved_answer,
            answer_chunk_doc_id=answer_chunk_doc_id,
        )

    def reject(
        self,
        *,
        request_id: str,
        approver: Principal,
        decision_note: Optional[str] = None,
    ) -> ApprovalDecision:
        return self._agent.process_decision(
            request_id=request_id,
            approver=approver,
            approve=False,
            decision_note=decision_note,
        )

    def list_pending(self, *, viewer: Principal, limit: int = 200) -> List[Dict[str, Any]]:
        return self._agent.list_requests(
            viewer=viewer,
            status=RequestStatus.PENDING.value,
            limit=limit,
        )

    def list_all(
        self,
        *,
        viewer: Principal,
        status: Optional[str] = None,
        limit: int = 200,
    ) -> List[Dict[str, Any]]:
        return self._agent.list_requests(viewer=viewer, status=status, limit=limit)

    def get_by_id(self, *, request_id: str, viewer: Principal) -> Dict[str, Any]:
        return self._agent.get_request(request_id=request_id, viewer=viewer)
