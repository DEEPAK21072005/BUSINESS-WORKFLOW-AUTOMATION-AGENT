"""SQLite user persistence and Principal mapping."""

from __future__ import annotations

import sqlite3
import uuid
from typing import Any

from app.core.security import utcnow
from app.models.enums import ROLE_PERMISSIONS, RoleName
from app.models.principal import Principal

_USER_COLUMNS = """
    u.user_id, u.name, u.email, u.password_hash, u.role_name,
    u.department, u.is_active, u.created_at
"""

_ADMIN_COLUMNS = """
    u.user_id, u.name, u.email, u.role_name, u.department,
    u.is_active, u.created_at
"""


def _normalize_user(row: dict[str, Any] | None) -> dict[str, Any] | None:
    if row is None:
        return None
    row["is_active"] = bool(row["is_active"])
    return row


def create_user(
    conn: sqlite3.Connection,
    *,
    name: str,
    email: str,
    password_hash: str,
    role_name: str,
    department: str | None = None,
) -> dict[str, Any]:
    user_id = str(uuid.uuid4())
    created_at = utcnow().isoformat()
    conn.execute(
        """
        INSERT INTO users (user_id, name, email, password_hash, role_name, department, is_active, created_at)
        VALUES (?, ?, ?, ?, ?, ?, 1, ?)
        """,
        (user_id, name, email.strip().lower(), password_hash, role_name, department, created_at),
    )
    row = get_by_id(conn, user_id)
    assert row is not None
    return row


def update_role(
    conn: sqlite3.Connection, user_id: str, role_name: str
) -> dict[str, Any] | None:
    cur = conn.execute(
        "UPDATE users SET role_name = ? WHERE user_id = ? AND is_active = 1",
        (role_name, user_id),
    )
    if cur.rowcount == 0:
        return None
    return get_by_id(conn, user_id)


def list_for_admin(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute(
        f"SELECT {_ADMIN_COLUMNS} FROM users u WHERE u.is_active = 1 "
        "ORDER BY u.created_at DESC, u.name"
    ).fetchall()
    return [_normalize_user(r) for r in rows if r is not None]


def deactivate(conn: sqlite3.Connection, user_id: str) -> dict[str, Any] | None:
    """Soft-delete a user so request/audit history stays intact."""
    cur = conn.execute(
        "UPDATE users SET is_active = 0 WHERE user_id = ? AND is_active = 1",
        (user_id,),
    )
    if cur.rowcount == 0:
        return None
    return get_by_id(conn, user_id)


def get_by_email(conn: sqlite3.Connection, email: str) -> dict[str, Any] | None:
    row = conn.execute(
        f"SELECT {_USER_COLUMNS} FROM users u WHERE lower(u.email) = lower(?)",
        (email.strip(),),
    ).fetchone()
    return _normalize_user(row)


def get_by_id(conn: sqlite3.Connection, user_id: str) -> dict[str, Any] | None:
    row = conn.execute(
        f"SELECT {_USER_COLUMNS} FROM users u WHERE u.user_id = ?",
        (user_id,),
    ).fetchone()
    return _normalize_user(row)


def get_principal(
    conn: sqlite3.Connection, *, user_id: str | None = None, email: str | None = None
) -> dict[str, Any] | None:
    if not user_id and not email:
        raise ValueError("user_id or email is required")
    row = get_by_id(conn, user_id) if user_id else get_by_email(conn, email or "")
    if row is None:
        return None
    role = RoleName(row["role_name"])
    row["permissions"] = sorted(ROLE_PERMISSIONS[role])
    return row


def to_principal(row: dict[str, Any]) -> Principal:
    role = RoleName(row["role_name"])
    return Principal(
        user_id=str(row["user_id"]),
        name=row["name"],
        email=row["email"],
        role=role,
        department=row.get("department"),
        permissions=ROLE_PERMISSIONS[role],
    )
