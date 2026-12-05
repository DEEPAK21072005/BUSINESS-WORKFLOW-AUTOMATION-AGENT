"""SQLite document metadata queries (chunks & embeddings live in ChromaDB)."""

from __future__ import annotations

import sqlite3
from typing import Any

from app.core.security import utcnow

_META_FIELDS = (
    "document_id",
    "owner_user_id",
    "scope",
    "title",
    "filename",
    "content_type",
    "size_bytes",
    "sha256",
    "storage_path",
    "chunk_count",
    "created_at",
)

_META_COLUMNS = ", ".join(f"d.{field}" for field in _META_FIELDS)
_FULL_COLUMNS = _META_COLUMNS + ", d.text_content"


def create(
    conn: sqlite3.Connection,
    *,
    document_id: str,
    owner_user_id: str,
    scope: str,
    title: str,
    filename: str,
    content_type: str | None,
    size_bytes: int,
    sha256: str,
    storage_path: str,
    text_content: str,
    chunk_count: int,
) -> dict[str, Any]:
    created_at = utcnow().isoformat()
    conn.execute(
        """
        INSERT INTO documents
            (document_id, owner_user_id, scope, title, filename, content_type,
             size_bytes, sha256, storage_path, text_content, chunk_count, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            document_id,
            owner_user_id,
            scope,
            title,
            filename,
            content_type,
            size_bytes,
            sha256,
            storage_path,
            text_content,
            chunk_count,
            created_at,
        ),
    )
    row = get_meta(conn, document_id)
    assert row is not None
    return row


def find_by_hash(
    conn: sqlite3.Connection, owner_user_id: str, sha256: str
) -> dict[str, Any] | None:
    return conn.execute(
        f"""
        SELECT {_META_COLUMNS} FROM documents d
        WHERE d.owner_user_id = ? AND d.sha256 = ?
        """,
        (owner_user_id, sha256),
    ).fetchone()


def list_visible(
    conn: sqlite3.Connection, user_id: str, *, shared_only: bool = False
) -> list[dict[str, Any]]:
    if shared_only:
        where = "d.scope = 'shared'"
        params: tuple[Any, ...] = ()
    else:
        where = "(d.scope = 'shared' OR d.owner_user_id = ?)"
        params = (user_id,)
    return conn.execute(
        f"""
        SELECT {_META_COLUMNS},
               u.name AS owner_name, u.email AS owner_email
        FROM documents d
        JOIN users u ON u.user_id = d.owner_user_id
        WHERE {where}
        ORDER BY d.created_at DESC
        """,
        params,
    ).fetchall()


def list_all(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    return conn.execute(
        f"SELECT {_FULL_COLUMNS} FROM documents d ORDER BY d.created_at DESC"
    ).fetchall()


def get(conn: sqlite3.Connection, document_id: str) -> dict[str, Any] | None:
    return conn.execute(
        f"""
        SELECT {_FULL_COLUMNS},
               u.name AS owner_name, u.email AS owner_email
        FROM documents d
        JOIN users u ON u.user_id = d.owner_user_id
        WHERE d.document_id = ?
        """,
        (document_id,),
    ).fetchone()


def get_meta(conn: sqlite3.Connection, document_id: str) -> dict[str, Any] | None:
    return conn.execute(
        f"""
        SELECT {_META_COLUMNS},
               u.name AS owner_name, u.email AS owner_email
        FROM documents d
        JOIN users u ON u.user_id = d.owner_user_id
        WHERE d.document_id = ?
        """,
        (document_id,),
    ).fetchone()


def set_chunk_count(
    conn: sqlite3.Connection, document_id: str, chunk_count: int
) -> None:
    conn.execute(
        "UPDATE documents SET chunk_count = ? WHERE document_id = ?",
        (chunk_count, document_id),
    )


def delete(conn: sqlite3.Connection, document_id: str) -> dict[str, Any] | None:
    existing = get_meta(conn, document_id)
    if not existing:
        return None
    conn.execute("DELETE FROM documents WHERE document_id = ?", (document_id,))
    return existing
