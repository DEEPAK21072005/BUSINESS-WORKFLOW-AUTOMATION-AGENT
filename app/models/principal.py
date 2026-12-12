from __future__ import annotations

from dataclasses import dataclass, field

from app.models.enums import Permission, RoleName


@dataclass(frozen=True)
class Principal:
    user_id: str
    name: str
    email: str
    role: RoleName
    department: str | None = None
    permissions: frozenset[str] = field(default_factory=frozenset)

    def has(self, permission: Permission | str) -> bool:
        return str(permission) in self.permissions

    @property
    def is_admin(self) -> bool:
        return self.role == RoleName.ADMIN

    def can_view_all_requests(self) -> bool:
        return self.has(Permission.REQUEST_VIEW_ALL)

    def can_view_request(self, owner_user_id: str) -> bool:
        return self.can_view_all_requests() or owner_user_id == self.user_id
