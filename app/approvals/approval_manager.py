"""Approval Agent managing HITL checkpoints, expiry, RBAC, and resume callbacks."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import logging
from typing import Any, Callable, Dict, List, Optional

from app.database.connection import Database
from app.database.repositories import requests as requests_repo
from app.models.enums import Permission, RequestStatus
from app.models.principle import Principal

logger = logging.getLogger(__name__)


class ApprovalError(Exception):
    """Base exception for approval workflow errors."""


class ApprovalNotFoundError(ApprovalError):
    """Raised when an approval request ID does not exist."""


class ApprovalPermissionError(ApprovalError):
    """Raised when a user lacks permission to view or decide an approval request."""


class ApprovalConflictError(ApprovalError):
    """Raised when attempting to decide a request that is no longer PENDING."""


@dataclass(frozen=True)
class ApprovalCheckpoint:
    """Represents a persisted HITL pause point awaiting manager decision."""

    request_id: str
    user_id: str
    request_type: str
    title: str
    question: str
    proposed_answer: Optional[str]
    status: str
    expires_at: str
    created_at: str
    workflow_id: Optional[str] = None
    task_id: Optional[str] = None


@dataclass(frozen=True)
class ApprovalDecision:
    """Outcome of a manager approval or rejection action."""

    request_id: str
    status: str
    decided_by_user_id: str
    decision_note: Optional[str]
    approved_answer: Optional[str]
    decided_at: Optional[str]
    resumed_workflow: bool = False


DecisionCallback = Callable[[ApprovalDecision], None]


class ApprovalAgent:
    """Coordinates DB-backed HITL pause, RBAC validation, expiry, and Orchestrator resume."""

    def __init__(
        self,
        db: Database,
        expiry_hours: int = 24,
        on_decision: Optional[DecisionCallback] = None,
    ) -> None:
        if expiry_hours <= 0:
            raise ValueError("expiry_hours must be greater than 0.")
        self._db = db
        self._expiry_hours = expiry_hours
        self._on_decision = on_decision

    def set_decision_callback(self, callback: DecisionCallback) -> None:
        """Register or replace the Orchestrator callback invoked after a decision commits."""
        self._on_decision = callback

    def request_approval(
        self,
        *,
        requester_user_id: str,
        title: str,
        question: str,
        request_type: str = "general",
        proposed_answer: Optional[str] = None,
        workflow_id: Optional[str] = None,
        task_id: Optional[str] = None,
        expiry_hours: Optional[int] = None,
    ) -> ApprovalCheckpoint:
        """Persist a PENDING approval request so the workflow can pause safely."""
        hours = expiry_hours if expiry_hours is not None else self._expiry_hours
        if hours <= 0:
            raise ValueError("expiry_hours must be greater than 0.")

        expires_at = (datetime.now(timezone.utc) + timedelta(hours=hours)).isoformat()

        with self._db.transaction() as conn:
            row = requests_repo.create(
                conn,
                user_id=requester_user_id,
                request_type=request_type,
                title=title,
                question=question,
                proposed_answer=proposed_answer,
                expires_at=expires_at,
            )

        logger.info(
            "Created HITL approval checkpoint request_id=%s workflow_id=%s task_id=%s",
            row["request_id"],
            workflow_id,
            task_id,
        )
        return ApprovalCheckpoint(
            request_id=row["request_id"],
            user_id=row["user_id"],
            request_type=row["request_type"],
            title=row["title"],
            question=row["question"],
            proposed_answer=row["proposed_answer"],
            status=row["status"],
            expires_at=row["expires_at"],
            created_at=row["created_at"],
            workflow_id=workflow_id,
            task_id=task_id,
        )

    def process_decision(
        self,
        *,
        request_id: str,
        approver: Principal,
        approve: bool,
        decision_note: Optional[str] = None,
        approved_answer: Optional[str] = None,
        answer_chunk_doc_id: Optional[str] = None,
    ) -> ApprovalDecision:
        """Validate RBAC + expiry, atomically decide PENDING request, and trigger resume callback."""
        if not approver.has(Permission.REQUEST_DECIDE):
            raise ApprovalPermissionError(
                f"User {approver.email} ({approver.role}) lacks '{Permission.REQUEST_DECIDE.value}' permission."
            )

        target_status = RequestStatus.APPROVED.value if approve else RequestStatus.REJECTED.value

        with self._db.transaction() as conn:
            requests_repo.expire_stale(conn)
            existing = requests_repo.get(conn, request_id)
            if existing is None:
                raise ApprovalNotFoundError(f"Approval request {request_id!r} not found.")

            if existing["status"] != RequestStatus.PENDING.value:
                raise ApprovalConflictError(
                    f"Approval request {request_id!r} cannot be decided because status is {existing['status']!r}."
                )

            updated = requests_repo.decide(
                conn,
                request_id,
                status=target_status,
                decided_by_user_id=approver.user_id,
                decision_note=decision_note,
                approved_answer=approved_answer if approve else None,
                answer_chunk_doc_id=answer_chunk_doc_id if approve else None,
            )
            if updated is None:
                raise ApprovalConflictError(
                    f"Approval request {request_id!r} was already decided concurrently."
                )

        resumed = False
        decision = ApprovalDecision(
            request_id=updated["request_id"],
            status=updated["status"],
            decided_by_user_id=approver.user_id,
            decision_note=updated["decision_note"],
            approved_answer=updated["approved_answer"],
            decided_at=updated["decided_at"],
            resumed_workflow=False,
        )

        if self._on_decision is not None:
            self._on_decision(decision)
            resumed = approve
            decision = ApprovalDecision(
                request_id=decision.request_id,
                status=decision.status,
                decided_by_user_id=decision.decided_by_user_id,
                decision_note=decision.decision_note,
                approved_answer=decision.approved_answer,
                decided_at=decision.decided_at,
                resumed_workflow=resumed,
            )

        logger.info(
            "Processed HITL decision request_id=%s status=%s by=%s resumed=%s",
            decision.request_id,
            decision.status,
            approver.user_id,
            decision.resumed_workflow,
        )
        return decision

    def list_requests(
        self,
        *,
        viewer: Principal,
        status: Optional[str] = None,
        limit: int = 200,
    ) -> List[Dict[str, Any]]:
        """List approval requests scoped by RBAC (all for managers/admin, own for employees)."""
        scoped_user_id = None if viewer.can_view_all_requests() else viewer.user_id
        with self._db.transaction() as conn:
            return requests_repo.list_requests(
                conn,
                user_id=scoped_user_id,
                status=status,
                limit=limit,
            )

    def get_request(self, *, request_id: str, viewer: Principal) -> Dict[str, Any]:
        """Fetch a single approval request after verifying viewer permission."""
        with self._db.transaction() as conn:
            requests_repo.expire_stale(conn)
            row = requests_repo.get(conn, request_id)

        if row is None:
            raise ApprovalNotFoundError(f"Approval request {request_id!r} not found.")
        if not viewer.can_view_request(row["user_id"]):
            raise ApprovalPermissionError("You do not have permission to view this approval request.")
        return row
