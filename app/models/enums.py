from __future__ import annotations

from enum import StrEnum


class RoleName(StrEnum):
    ADMIN = "admin"
    MANAGER = "manager"
    EMPLOYEE = "employee"
    IT_TEAM = "it_team"


class Permission(StrEnum):
    USER_MANAGE = "user:manage"
    DOCUMENT_UPLOAD = "document:upload"
    DOCUMENT_UPLOAD_SHARED = "document:upload_shared"
    DOCUMENT_DELETE_ANY = "document:delete_any"
    ASSISTANT_CHAT = "assistant:chat"
    REQUEST_CREATE = "request:create"
    REQUEST_VIEW_OWN = "request:view_own"
    REQUEST_VIEW_ALL = "request:view_all"
    REQUEST_DECIDE = "request:decide"


class RequestStatus(StrEnum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    EXPIRED = "EXPIRED"


ROLE_PERMISSIONS: dict[RoleName, frozenset[str]] = {
    RoleName.ADMIN: frozenset(p.value for p in Permission),
    RoleName.MANAGER: frozenset(
        {
            Permission.ASSISTANT_CHAT.value,
            Permission.REQUEST_CREATE.value,
            Permission.REQUEST_VIEW_OWN.value,
            Permission.REQUEST_VIEW_ALL.value,
            Permission.REQUEST_DECIDE.value,
        }
    ),
    RoleName.IT_TEAM: frozenset(
        {
            Permission.ASSISTANT_CHAT.value,
            Permission.REQUEST_CREATE.value,
            Permission.REQUEST_VIEW_OWN.value,
            Permission.REQUEST_VIEW_ALL.value,
            Permission.REQUEST_DECIDE.value,
        }
    ),
    RoleName.EMPLOYEE: frozenset(
        {
            Permission.ASSISTANT_CHAT.value,
            Permission.REQUEST_CREATE.value,
            Permission.REQUEST_VIEW_OWN.value,
        }
    ),
}
