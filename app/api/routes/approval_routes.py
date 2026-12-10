"""FastAPI routes for Human-in-the-Loop (HITL) approval checkpoints and decisions."""

from functools import lru_cache
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status

from app.approvals import (
    ApprovalConflictError,
    ApprovalNotFoundError,
    ApprovalPermissionError,
    ApprovalService,
)
from app.database.connection import get_database
from app.models.enums import ROLE_PERMISSIONS, RoleName
from app.models.principle import Principal
from app.schemas.approval_schema import (
    ApprovalCheckpointResponse,
    ApprovalDecisionRequest,
    ApprovalDecisionResponse,
    ApprovalListResponse,
    ApprovalRequestItem,
    CreateCheckpointRequest,
)

router = APIRouter(prefix="/approvals", tags=["Approvals"])


@lru_cache(maxsize=1)
def get_approval_service() -> ApprovalService:
    """Provide a cached ApprovalService (overridable in FastAPI dependencies/tests)."""
    return ApprovalService(db=get_database())


def get_acting_principal(
    x_user_id: Optional[str] = Header(default=None, alias="X-User-Id"),
    x_user_email: Optional[str] = Header(default=None, alias="X-User-Email"),
    x_user_role: Optional[str] = Header(default=None, alias="X-User-Role"),
) -> Principal:
    """Resolve acting Principal from headers (override with JWT dependency in production)."""
    if not x_user_id or not x_user_email or not x_user_role:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing X-User-Id, X-User-Email, or X-User-Role header.",
        )
    try:
        role = RoleName(x_user_role.strip().lower())
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid role {x_user_role!r}.",
        ) from exc

    return Principal(
        user_id=x_user_id,
        name=x_user_email.split("@")[0],
        email=x_user_email,
        role=role,
        permissions=ROLE_PERMISSIONS[role],
    )


@router.post("/checkpoints", response_model=ApprovalCheckpointResponse, status_code=status.HTTP_201_CREATED)
def create_approval_checkpoint(
    payload: CreateCheckpointRequest,
    service: ApprovalService = Depends(get_approval_service),
) -> ApprovalCheckpointResponse:
    """Create a PENDING approval checkpoint for a paused workflow step."""
    cp = service.create_checkpoint(
        requester_user_id=payload.requester_user_id,
        title=payload.title,
        question=payload.question,
        request_type=payload.request_type,
        proposed_answer=payload.proposed_answer,
        workflow_id=payload.workflow_id,
        task_id=payload.task_id,
    )
    return ApprovalCheckpointResponse(**cp.__dict__)


@router.get("/pending", response_model=ApprovalListResponse)
def list_pending_approvals(
    limit: int = Query(default=200, ge=1, le=500),
    viewer: Principal = Depends(get_acting_principal),
    service: ApprovalService = Depends(get_approval_service),
) -> ApprovalListResponse:
    """List pending approval requests visible to the current user/manager."""
    rows = service.list_pending(viewer=viewer, limit=limit)
    items = [ApprovalRequestItem(**row) for row in rows]
    return ApprovalListResponse(total=len(items), items=items)


@router.get("", response_model=ApprovalListResponse)
def list_approvals(
    request_status: Optional[str] = Query(default=None, alias="status"),
    limit: int = Query(default=200, ge=1, le=500),
    viewer: Principal = Depends(get_acting_principal),
    service: ApprovalService = Depends(get_approval_service),
) -> ApprovalListResponse:
    """List approval requests with optional status filter."""
    rows = service.list_all(viewer=viewer, status=request_status, limit=limit)
    items = [ApprovalRequestItem(**row) for row in rows]
    return ApprovalListResponse(total=len(items), items=items)


@router.get("/{request_id}", response_model=ApprovalRequestItem)
def get_approval_detail(
    request_id: str,
    viewer: Principal = Depends(get_acting_principal),
    service: ApprovalService = Depends(get_approval_service),
) -> ApprovalRequestItem:
    """Fetch a single approval request by ID."""
    try:
        row = service.get_by_id(request_id=request_id, viewer=viewer)
        return ApprovalRequestItem(**row)
    except ApprovalNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ApprovalPermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc


@router.post("/{request_id}/approve", response_model=ApprovalDecisionResponse)
def approve_request(
    request_id: str,
    payload: ApprovalDecisionRequest,
    approver: Principal = Depends(get_acting_principal),
    service: ApprovalService = Depends(get_approval_service),
) -> ApprovalDecisionResponse:
    """Approve a PENDING request and trigger workflow resume callback."""
    try:
        decision = service.approve(
            request_id=request_id,
            approver=approver,
            decision_note=payload.decision_note,
            approved_answer=payload.approved_answer,
            answer_chunk_doc_id=payload.answer_chunk_doc_id,
        )
        return ApprovalDecisionResponse(**decision.__dict__)
    except ApprovalPermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except ApprovalNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ApprovalConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.post("/{request_id}/reject", response_model=ApprovalDecisionResponse)
def reject_request(
    request_id: str,
    payload: ApprovalDecisionRequest,
    approver: Principal = Depends(get_acting_principal),
    service: ApprovalService = Depends(get_approval_service),
) -> ApprovalDecisionResponse:
    """Reject a PENDING request."""
    try:
        decision = service.reject(
            request_id=request_id,
            approver=approver,
            decision_note=payload.decision_note,
        )
        return ApprovalDecisionResponse(**decision.__dict__)
    except ApprovalPermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except ApprovalNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ApprovalConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
