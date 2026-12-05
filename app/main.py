"""FastAPI application entry point with all routes registered directly on ``app``."""

from __future__ import annotations

import logging
import sqlite3
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated
from uuid import UUID

from fastapi import FastAPI, File, Form, Query, Request, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from app.api.deps import (
    AssistantServiceDep,
    CurrentUser,
    DbDep,
    DocumentServiceDep,
    RequestServiceDep,
)
from app.core.config import get_settings
from app.core.exceptions import (
    AppError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
    UnauthorizedError,
)
from app.core.security import create_access_token, hash_password, verify_password
from app.database.connection import Database
from app.database.repositories import users
from app.models.enums import Permission, RoleName
from app.schemas.auth import (
    AdminUserOut,
    LoginRequest,
    MeResponse,
    RoleUpdateRequest,
    SignupRequest,
    TokenResponse,
    UserList,
    UserOut,
)
from app.schemas.documents import (
    AssistantChatRequest,
    AssistantChatResponse,
    DocumentList,
    DocumentOut,
)
from app.schemas.requests import (
    RequestCreate,
    RequestDecision,
    RequestList,
    RequestOut,
)

logger = logging.getLogger(__name__)

FRONTEND_DIR = Path(__file__).resolve().parents[1] / "frontend"


def configure_logging() -> None:
    settings = get_settings()
    logging.basicConfig(
        level=getattr(logging, settings.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )


def _auth_user_out(principal) -> UserOut:
    return UserOut(
        user_id=principal.user_id,
        name=principal.name,
        email=principal.email,
        role=principal.role.value,
        department=principal.department,
        permissions=sorted(principal.permissions),
    )


def _token_response(principal) -> TokenResponse:
    token, expires_in = create_access_token(
        user_id=principal.user_id,
        email=principal.email,
        role=principal.role.value,
        name=principal.name,
    )
    return TokenResponse(
        access_token=token,
        expires_in=expires_in,
        user=_auth_user_out(principal),
    )


def _require_admin(principal) -> None:
    if not principal.has(Permission.USER_MANAGE):
        raise ForbiddenError("user:manage permission required")


def _admin_user_out(row) -> AdminUserOut:
    return AdminUserOut(
        user_id=row["user_id"],
        name=row["name"],
        email=row["email"],
        role=row["role_name"],
        department=row.get("department"),
        is_active=row["is_active"],
        created_at=row.get("created_at"),
    )


def _document_out(row) -> DocumentOut:
    return DocumentOut(
        document_id=row["document_id"],
        owner_user_id=row["owner_user_id"],
        owner_name=row.get("owner_name"),
        owner_email=row.get("owner_email"),
        scope=row["scope"],
        title=row["title"],
        filename=row["filename"],
        content_type=row.get("content_type"),
        size_bytes=row["size_bytes"],
        chunk_count=row.get("chunk_count") or 0,
        created_at=row.get("created_at"),
    )


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    configure_logging()
    if settings.auto_init_db:
        logger.info("Initializing SQLite schema at %s", settings.resolved_sqlite_path)
        Database().apply_schema()
    logger.info("%s v%s starting in %s", settings.app_name, settings.app_version, settings.app_env)
    yield
    logger.info("Application stopped")


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging()
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description=(
            "ChromaDB cosine-similarity document RAG assistant with SQLite storage "
            "and Human-in-the-Loop approvals."
        ),
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )

    if not settings.is_production:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=["*"],
            allow_credentials=False,
            allow_methods=["*"],
            allow_headers=["*"],
        )

    @app.middleware("http")
    async def request_context(request: Request, call_next):
        request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        start = time.perf_counter()
        response = None
        try:
            response = await call_next(request)
            return response
        finally:
            elapsed_ms = (time.perf_counter() - start) * 1000
            logger.info(
                "%s %s -> %s %.1fms request_id=%s",
                request.method,
                request.url.path,
                getattr(response, "status_code", 500),
                elapsed_ms,
                request_id,
            )
            if response is not None:
                response.headers["X-Request-ID"] = request_id

    @app.exception_handler(AppError)
    async def app_error_handler(request: Request, exc: AppError):
        content = {
            "detail": exc.detail,
            "code": exc.code,
            **exc.extra,
        }
        headers = {}
        if exc.status_code == 401:
            headers["WWW-Authenticate"] = "Bearer"
        return JSONResponse(
            status_code=exc.status_code, content=content, headers=headers
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception):
        logger.exception("Unhandled error on %s %s", request.method, request.url.path)
        return JSONResponse(
            status_code=500,
            content={
                "detail": "Internal server error",
                "code": "internal_error",
            },
        )

    # -----------------------------------------------------------------------
    # UI shell (hidden from API docs)
    # -----------------------------------------------------------------------
    @app.get("/", include_in_schema=False)
    def root():
        return {
            "name": settings.app_name,
            "version": settings.app_version,
            "ui": "/ui/",
            "docs": "/docs",
            "health": "/health",
        }

    @app.get("/ui", include_in_schema=False)
    def ui_redirect():
        return RedirectResponse(url="/ui/")

    if FRONTEND_DIR.is_dir():
        app.mount(
            "/ui",
            StaticFiles(directory=str(FRONTEND_DIR), html=True),
            name="ui",
        )

    # -----------------------------------------------------------------------
    # Health (1)
    # -----------------------------------------------------------------------
    @app.get("/health", tags=["health"])
    def health(db: DbDep):
        active = get_settings()
        try:
            db_info = db.health()
        except Exception as exc:  # noqa: BLE001
            return JSONResponse(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                content={
                    "status": "unhealthy",
                    "database": "unavailable",
                    "error": type(exc).__name__,
                    "app": active.app_name,
                },
            )
        return {
            "status": "ok",
            "app": active.app_name,
            "version": active.app_version,
            "environment": active.app_env,
            "database": db_info,
        }

    # -----------------------------------------------------------------------
    # Auth & Admin Roles (6)
    # -----------------------------------------------------------------------
    @app.post(
        "/auth/signup",
        response_model=TokenResponse,
        status_code=status.HTTP_201_CREATED,
        tags=["auth"],
    )
    def signup(payload: SignupRequest, db: DbDep) -> TokenResponse:
        try:
            with db.transaction() as conn:
                if users.get_by_email(conn, payload.email):
                    raise ConflictError("An account with this email already exists")
                row = users.create_user(
                    conn,
                    name=payload.name,
                    email=payload.email,
                    password_hash=hash_password(payload.password),
                    role_name=RoleName.EMPLOYEE.value,
                    department=payload.department,
                )
                principal_row = users.get_principal(conn, user_id=str(row["user_id"]))
        except sqlite3.IntegrityError as exc:
            raise ConflictError("An account with this email already exists") from exc
        assert principal_row is not None
        return _token_response(users.to_principal(principal_row))

    @app.post(
        "/auth/login",
        response_model=TokenResponse,
        status_code=status.HTTP_200_OK,
        tags=["auth"],
    )
    def login(payload: LoginRequest, db: DbDep) -> TokenResponse:
        with db.transaction() as conn:
            row = users.get_by_email(conn, payload.email)
            principal_row = users.get_principal(conn, email=payload.email)
        if (
            not row
            or not row["is_active"]
            or not verify_password(payload.password, row["password_hash"])
            or principal_row is None
        ):
            raise UnauthorizedError("Invalid email or password")
        return _token_response(users.to_principal(principal_row))

    @app.get("/auth/me", response_model=MeResponse, tags=["auth"])
    def me(principal: CurrentUser) -> MeResponse:
        return MeResponse(user=_auth_user_out(principal))

    @app.get("/admin/users", response_model=UserList, tags=["admin"])
    def list_users(principal: CurrentUser, db: DbDep) -> UserList:
        _require_admin(principal)
        with db.transaction() as conn:
            rows = users.list_for_admin(conn)
        items = [_admin_user_out(row) for row in rows]
        return UserList(items=items, total=len(items))

    @app.patch("/admin/users/{user_id}/role", response_model=AdminUserOut, tags=["admin"])
    def update_user_role(
        user_id: UUID,
        payload: RoleUpdateRequest,
        principal: CurrentUser,
        db: DbDep,
    ) -> AdminUserOut:
        _require_admin(principal)
        if str(user_id) == principal.user_id and payload.role != "admin":
            raise ForbiddenError(
                "You cannot remove your own admin role",
                code="self_demotion_blocked",
            )
        with db.transaction() as conn:
            row = users.update_role(conn, str(user_id), payload.role)
            if not row:
                raise NotFoundError("User not found")
        return _admin_user_out(row)

    @app.delete("/admin/users/{user_id}", response_model=AdminUserOut, tags=["admin"])
    def remove_user(user_id: UUID, principal: CurrentUser, db: DbDep) -> AdminUserOut:
        _require_admin(principal)
        with db.transaction() as conn:
            row = users.get_by_id(conn, str(user_id))
            if not row:
                raise NotFoundError("User not found")
            if row["role_name"] == "admin":
                raise ForbiddenError(
                    "Admin accounts cannot be removed", code="admin_user_protected"
                )
            if str(user_id) == principal.user_id:
                raise ForbiddenError(
                    "You cannot remove your own account", code="self_removal_blocked"
                )
            updated = users.deactivate(conn, str(user_id))
        if not updated:
            raise NotFoundError("User not found")
        return _admin_user_out(updated)

    # -----------------------------------------------------------------------
    # Documents & ChromaDB Assistant (4)
    # -----------------------------------------------------------------------
    @app.post(
        "/documents",
        response_model=DocumentOut,
        status_code=status.HTTP_201_CREATED,
        tags=["documents"],
    )
    async def upload_document(
        principal: CurrentUser,
        service: DocumentServiceDep,
        file: Annotated[UploadFile, File(description="PDF, DOCX, TXT, Markdown, CSV or JSON")],
        title: Annotated[str | None, Form()] = None,
        scope: Annotated[str, Form()] = "shared",
    ) -> DocumentOut:
        data = await file.read()
        row = service.upload(
            principal,
            filename=file.filename or "document",
            content_type=file.content_type,
            data=data,
            title=title,
            scope=scope,
        )
        return _document_out(row)

    @app.get("/documents", response_model=DocumentList, tags=["documents"])
    def list_documents(
        principal: CurrentUser,
        service: DocumentServiceDep,
        shared_only: bool = Query(default=False),
    ) -> DocumentList:
        rows = service.list_documents(principal, shared_only=shared_only)
        return DocumentList(
            items=[_document_out(row) for row in rows],
            total=len(rows),
        )

    @app.delete("/documents/{document_id}", response_model=DocumentOut, tags=["documents"])
    def delete_document(
        document_id: UUID,
        principal: CurrentUser,
        service: DocumentServiceDep,
    ) -> DocumentOut:
        return _document_out(service.delete(principal, str(document_id)))

    @app.post(
        "/assistant/chat",
        response_model=AssistantChatResponse,
        tags=["assistant"],
    )
    def chat(
        payload: AssistantChatRequest,
        principal: CurrentUser,
        service: AssistantServiceDep,
    ) -> AssistantChatResponse:
        result = service.chat(
            principal,
            payload.message,
            document_ids=[str(item) for item in payload.document_ids],
            top_k=payload.top_k,
        )
        return AssistantChatResponse.model_validate(result)

    # -----------------------------------------------------------------------
    # Human-in-the-Loop Requests & Decisions (3)
    # -----------------------------------------------------------------------
    @app.post(
        "/requests",
        response_model=RequestOut,
        status_code=status.HTTP_201_CREATED,
        tags=["requests"],
    )
    def create_request(
        payload: RequestCreate,
        principal: CurrentUser,
        service: RequestServiceDep,
    ) -> RequestOut:
        row = service.create(
            principal,
            title=payload.title,
            question=payload.question,
            proposed_answer=payload.proposed_answer,
            request_type=payload.request_type,
        )
        return RequestOut.model_validate(row)

    @app.get("/requests", response_model=RequestList, tags=["requests"])
    def list_requests(
        principal: CurrentUser,
        service: RequestServiceDep,
        user_id: UUID | None = Query(default=None),
        status_filter: Annotated[str | None, Query(alias="status")] = None,
        limit: Annotated[int, Query(ge=1, le=200)] = 200,
    ) -> RequestList:
        rows = service.list_requests(
            principal,
            user_id=str(user_id) if user_id else None,
            status=status_filter,
            limit=limit,
        )
        items = [RequestOut.model_validate(row) for row in rows]
        return RequestList(items=items, total=len(items))

    @app.post(
        "/requests/{request_id}/decide",
        response_model=RequestOut,
        tags=["requests"],
    )
    def decide_request(
        request_id: UUID,
        payload: RequestDecision,
        principal: CurrentUser,
        service: RequestServiceDep,
    ) -> RequestOut:
        row = service.decide(
            str(request_id),
            principal,
            decision=payload.decision,
            note=payload.note,
            approved_answer=payload.approved_answer,
        )
        return RequestOut.model_validate(row)

    return app


app = create_app()
