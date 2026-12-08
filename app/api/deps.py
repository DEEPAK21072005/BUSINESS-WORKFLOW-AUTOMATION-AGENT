from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Header
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import get_settings
from app.core.exceptions import UnauthorizedError
from app.core.security import decode_access_token
from app.database.connection import Database, get_database
from app.database.repositories import users
from app.models.principal import Principal
from app.services.assistant import AssistantService
from app.services.documents import DocumentService
from app.services.requests import RequestService

_bearer = HTTPBearer(auto_error=False, scheme_name="JWT Bearer")

def get_db() -> Database:
    return get_database()

def get_document_service(db: Annotated[Database, Depends(get_db)])->DocumentService:
    return DocumentService(db)

def get_assistant_service(db: Annotated[Database, Depends(get_db)])->AssistantService:
    return AssistantService(db)

def get_request_service(db: Annotated[Database, Depends(get_db)])->RequestService:
    return RequestService(db)


def get_current_user(db: Annotated[Database, Depends(get_db)],
    credentials: Annotated[
        HTTPAuthorizationCredentials | None, Depends(_bearer)
    ] = None,
    x_user_email: Annotated[str | None, Header(alias="X-User-Email")] = None,
) -> Principal:
    settings = get_settings()
    row = None
    if credentials and credentials.scheme.lower() == "bearer":
        payload = decode_access_token(credentials.credentials)
        with db.transaction() as conn:
            row = users.get_principal(conn, user_id=str(payload["sub"]))
    elif settings.dev_header_auth and x_user_email:
        with db.transaction() as conn:
            row = users.get_principal(conn, email=x_user_email)
    else:
        raise UnauthorizedError(
            "Authentication required",
            extra={"hint": "Bearer token or DEV_HEADER_AUTH X-User-Email"},
        )

    if not row or not row["is_active"]:
        raise UnauthorizedError("User not found or inactive")
    return users.to_principal(row)


CurrentUser = Annotated[Principal, Depends(get_current_user)]
DbDep = Annotated[Database, Depends(get_db)]
DocumentServiceDep = Annotated[DocumentService, Depends(get_document_service)]
AssistantServiceDep = Annotated[AssistantService, Depends(get_assistant_service)]
RequestServiceDep = Annotated[RequestService, Depends(get_request_service)]
