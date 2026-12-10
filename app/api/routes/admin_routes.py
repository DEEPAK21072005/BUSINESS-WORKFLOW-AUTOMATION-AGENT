"""Admin-only user directory and RBAC role management routes."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from app.api.routes.auth_routes import get_db, require_permission, _to_user_out
from app.database.connection import Database
from app.database.repositories import users as users_repo
from app.models.enums import Permission
from app.models.principal import Principal
from app.schemas.auth_schema import AdminUsersResponse, RoleUpdateRequest, UserOut

router = APIRouter(prefix="/admin", tags=["Admin"])


@router.get("/users", response_model=AdminUsersResponse)
def list_users(
    _admin: Annotated[Principal, Depends(require_permission(Permission.USER_MANAGE))],
    db: Annotated[Database, Depends(get_db)],
) -> AdminUsersResponse:
    """List all active users for the admin dashboard."""
    with db.transaction() as conn:
        rows = users_repo.list_for_admin(conn)
    return AdminUsersResponse(items=[_to_user_out(row) for row in rows])


@router.patch("/users/{user_id}/role", response_model=UserOut)
def update_user_role(
    user_id: str,
    payload: RoleUpdateRequest,
    _admin: Annotated[Principal, Depends(require_permission(Permission.USER_MANAGE))],
    db: Annotated[Database, Depends(get_db)],
) -> UserOut:
    """Update a user's RBAC role."""
    with db.transaction() as conn:
        updated = users_repo.update_role(conn, user_id, payload.role.value)
    if updated is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found or inactive.")
    return _to_user_out(updated)


@router.delete("/users/{user_id}", response_model=UserOut)
def deactivate_user(
    user_id: str,
    admin: Annotated[Principal, Depends(require_permission(Permission.USER_MANAGE))],
    db: Annotated[Database, Depends(get_db)],
) -> UserOut:
    """Soft-deactivate a user account."""
    if user_id == admin.user_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Admins cannot deactivate their own account.",
        )
    with db.transaction() as conn:
        deactivated = users_repo.deactivate(conn, user_id)
    if deactivated is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found or already inactive.")
    return _to_user_out(deactivated)
