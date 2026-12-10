"""Authentication, department manager registration, and RBAC dependencies."""

from __future__ import annotations

from typing import Annotated, Callable

from fastapi import APIRouter, Depends, Header, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import get_settings
from app.core.exceptions import UnauthorizedError
from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from app.database.connection import Database, get_database
from app.database.repositories import users as users_repo
from app.models.enums import Permission, ROLE_PERMISSIONS, RoleName
from app.models.principal import Principal
from app.schemas.auth_schema import (
    AuthTokenResponse,
    LoginRequest,
    ManagerSignupRequest,
    MeResponse,
    SignupRequest,
    UserOut,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])

_bearer = HTTPBearer(auto_error=False, scheme_name="JWT Bearer")


def get_db() -> Database:
    return get_database()


def get_current_user(
    db: Annotated[Database, Depends(get_db)],
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)] = None,
    x_user_email: Annotated[str | None, Header(alias="X-User-Email")] = None,
) -> Principal:
    """Resolve authenticated Principal from JWT Bearer token (or optional dev header)."""
    settings = get_settings()
    row = None
    if credentials and credentials.scheme.lower() == "bearer":
        try:
            payload = decode_access_token(credentials.credentials)
        except UnauthorizedError as exc:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=exc.message) from exc
        with db.transaction() as conn:
            row = users_repo.get_principal(conn, user_id=str(payload["sub"]))
    elif settings.dev_header_auth and x_user_email:
        with db.transaction() as conn:
            row = users_repo.get_principal(conn, email=x_user_email)
    else:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
        )

    if not row or not row["is_active"]:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or inactive",
        )
    return users_repo.to_principal(row)


def require_permission(permission: Permission) -> Callable[[Principal], Principal]:
    """Dependency factory enforcing RBAC permission on a route."""

    def _checker(user: Annotated[Principal, Depends(get_current_user)]) -> Principal:
        if not user.has(permission):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Missing required permission: {permission.value}",
            )
        return user

    return _checker


def _to_user_out(row: dict) -> UserOut:
    role = RoleName(row["role_name"])
    return UserOut(
        user_id=str(row["user_id"]),
        name=row["name"],
        email=row["email"],
        role=role,
        department=row.get("department"),
        is_active=bool(row.get("is_active", True)),
        created_at=row.get("created_at"),
        permissions=sorted(ROLE_PERMISSIONS[role]),
    )


def _issue_auth_response(row: dict) -> AuthTokenResponse:
    user_out = _to_user_out(row)
    token = create_access_token(
        user_id=user_out.user_id,
        email=user_out.email,
        role=user_out.role.value,
    )
    return AuthTokenResponse(access_token=token, user=user_out)


@router.post("/signup", response_model=AuthTokenResponse, status_code=status.HTTP_201_CREATED)
def signup_employee(
    payload: SignupRequest,
    db: Annotated[Database, Depends(get_db)],
) -> AuthTokenResponse:
    """Register a standard employee account (always assigns 'employee' role)."""
    email = payload.email.strip().lower()
    with db.transaction() as conn:
        if users_repo.get_by_email(conn, email):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this email already exists.",
            )
        row = users_repo.create_user(
            conn,
            name=payload.name.strip(),
            email=email,
            password_hash=hash_password(payload.password),
            role_name=RoleName.EMPLOYEE.value,
            department=payload.department.strip() if payload.department else None,
        )
    return _issue_auth_response(row)


@router.post(
    "/register-manager",
    response_model=AuthTokenResponse,
    status_code=status.HTTP_201_CREATED,
)
def register_department_manager(
    payload: ManagerSignupRequest,
    db: Annotated[Database, Depends(get_db)],
) -> AuthTokenResponse:
    """Register a Department Manager account (department required; optional invite code)."""
    settings = get_settings()
    if settings.manager_registration_code:
        if (payload.manager_code or "").strip() != settings.manager_registration_code:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Invalid manager registration code.",
            )

    department = payload.department.strip()
    if not department:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Department is required for manager registration.",
        )

    email = payload.email.strip().lower()
    with db.transaction() as conn:
        if users_repo.get_by_email(conn, email):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this email already exists.",
            )
        row = users_repo.create_user(
            conn,
            name=payload.name.strip(),
            email=email,
            password_hash=hash_password(payload.password),
            role_name=RoleName.MANAGER.value,
            department=department,
        )
    return _issue_auth_response(row)


@router.post("/login", response_model=AuthTokenResponse)
def login(
    payload: LoginRequest,
    db: Annotated[Database, Depends(get_db)],
) -> AuthTokenResponse:
    """Authenticate with email and password and issue a JWT access token."""
    with db.transaction() as conn:
        row = users_repo.get_by_email(conn, payload.email)

    if not row or not row["is_active"] or not verify_password(payload.password, row["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )
    return _issue_auth_response(row)


@router.get("/me", response_model=MeResponse)
def get_me(user: Annotated[Principal, Depends(get_current_user)]) -> MeResponse:
    """Return the currently authenticated user's profile and RBAC permissions."""
    return MeResponse(
        user=UserOut(
            user_id=user.user_id,
            name=user.name,
            email=user.email,
            role=user.role,
            department=user.department,
            is_active=True,
            permissions=sorted(user.permissions),
        )
    )
