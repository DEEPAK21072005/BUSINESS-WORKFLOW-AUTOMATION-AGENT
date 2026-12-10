"""Authentication API schemas."""

from __future__ import annotations

import re
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=256)


class SignupRequest(BaseModel):
    """Public self-service signup. The role is never accepted from the client."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=2, max_length=160)
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=8, max_length=128)
    department: str | None = Field(default=None, max_length=120)

    @field_validator("name")
    @classmethod
    def _name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Name is required")
        return cleaned

    @field_validator("department")
    @classmethod
    def _department(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @field_validator("email")
    @classmethod
    def _email(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if not _EMAIL_RE.match(cleaned):
            raise ValueError("Enter a valid email address")
        return cleaned


class UserOut(BaseModel):
    user_id: UUID
    name: str
    email: str
    role: str
    department: str | None = None
    permissions: list[str] = Field(default_factory=list)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserOut


class MeResponse(BaseModel):
    user: UserOut


class AdminUserOut(BaseModel):
    user_id: UUID
    name: str
    email: str
    role: str
    department: str | None = None
    is_active: bool = True
    created_at: datetime | None = None


class UserList(BaseModel):
    items: list[AdminUserOut]
    total: int


class RoleUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: str = Field(min_length=3, max_length=32)

    @field_validator("role")
    @classmethod
    def _role(cls, value: str) -> str:
        allowed = {"admin", "employee", "it_team"}
        cleaned = re.sub(r"[\s\-]+", "_", value.strip().lower())
        if cleaned not in allowed:
            raise ValueError("role must be one of: admin, employee, it_team")
        return cleaned
