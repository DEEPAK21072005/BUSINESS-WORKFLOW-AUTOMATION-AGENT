"""Pydantic schemas for authentication, manager registration, and admin RBAC."""

from __future__ import annotations

from typing import List, Optional

from pydantic import BaseModel, Field

from app.models.enums import RoleName


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=254)
    password: str = Field(..., min_length=1, max_length=128)


class SignupRequest(BaseModel):
    """Standard self-service employee signup."""

    name: str = Field(..., min_length=2, max_length=160)
    email: str = Field(..., min_length=3, max_length=254)
    password: str = Field(..., min_length=8, max_length=128)
    department: Optional[str] = Field(default=None, max_length=120)


class ManagerSignupRequest(BaseModel):
    """Dedicated department manager registration requiring a department."""

    name: str = Field(..., min_length=2, max_length=160)
    email: str = Field(..., min_length=3, max_length=254)
    password: str = Field(..., min_length=8, max_length=128)
    department: str = Field(..., min_length=2, max_length=120)
    manager_code: Optional[str] = Field(default=None, max_length=128)


class UserOut(BaseModel):
    user_id: str
    name: str
    email: str
    role: RoleName
    department: Optional[str] = None
    is_active: bool = True
    created_at: Optional[str] = None
    permissions: List[str] = Field(default_factory=list)


class AuthTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class MeResponse(BaseModel):
    user: UserOut


class RoleUpdateRequest(BaseModel):
    role: RoleName


class AdminUsersResponse(BaseModel):
    items: List[UserOut] = Field(default_factory=list)
