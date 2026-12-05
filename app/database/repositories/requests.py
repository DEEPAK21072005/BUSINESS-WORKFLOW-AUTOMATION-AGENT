"""SQLite persistence for Human-in-the-Loop requests & Q&A approvals."""

from __future__ import annotations

import sqlite3
import uuid
from typing import Any

from app.core.security import utcnow

_COLUMNS = """
    r.request_id, r.user_id, r.request_type, r.title, r.question,
    r.proposed_answer, r.approved_answer, r.answer_chunk_doc_id,
    r.status, r.decided_by_user_id, r.decision_note,
    r.created_at, r.expires_at, r.decided_at,
    requester.name AS user_name, requester.email AS user_email,
    decider.name AS decided_by_name, decider.email AS decided_by_email
"""


def expire_stale(conn: sqlite3.Connection) -> int:
    """Mark overdue PENDING requests as EXPIRED."""
    now_iso = utcnow().isoformat()
    cur = conn.execute(
        """
        UPDATE requests
        SET status = 'EXPIRED'
        WHERE status = 'PENDING' AND expires_at < ?
        """,
        (now_iso,),
    )
    return cur.rowcount


def create(
    conn: sqlite3.Connection,
    *,
    user_id: str,
    request_type: str,
    title: str,
    question: str,
    proposed_answer: str | None,
    expires_at: str,
) -> dict[str, Any]:
    request_id = str(uuid.uuid4())
    created_at = utcnow().isoformat()
    conn.execute(
        """
        INSERT INTO requests
            (request_id, user_id, request_type, title, question, proposed_answer,
             status, created_at, expires_at)
        VALUES (?, ?, ?, ?, ?, ?, 'PENDING', ?, ?)
        """,
        (
            request_id,
            user_id,
            request_type,
            title,
            question,
            proposed_answer,
            created_at,
            expires_at,
        ),
    )
    row = get(conn, request_id)
    assert row is not None
    return row


def get(conn: sqlite3.Connection, request_id: str) -> dict[str, Any] | None:
    return conn.execute(
        f"""
        SELECT {_COLUMNS}
        FROM requests r
        JOIN users requester ON requester.user_id = r.user_id
        LEFT JOIN users decider ON decider.user_id = r.decided_by_user_id
        WHERE r.request_id = ?
        """,
        (request_id,),
    ).fetchone()


def list_requests(
    conn: sqlite3.Connection,
    *,
    user_id: str | None = None,
    status: str | None = None,
    limit: int = 200,
) -> list[dict[str, Any]]:
    expire_stale(conn)
    clauses: list[str] = []
    params: list[Any] = []
    if user_id:
        clauses.append("r.user_id = ?")
        params.append(user_id)
    if status:
        clauses.append("r.status = ?")
        params.append(status)
    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    params.append(limit)
    return conn.execute(
        f"""
        SELECT {_COLUMNS}
        FROM requests r
        JOIN users requester ON requester.user_id = r.user_id
        LEFT JOIN users decider ON decider.user_id = r.decided_by_user_id
        {where}
        ORDER BY r.created_at DESC
        LIMIT ?
        """,
        tuple(params),
    ).fetchall()


def decide(
    conn: sqlite3.Connection,
    request_id: str,
    *,
    status: str,
    decided_by_user_id: str,
    decision_note: str | None,
    approved_answer: str | None,
    answer_chunk_doc_id: str | None,
) -> dict[str, Any] | None:
    decided_at = utcnow().isoformat()
    cur = conn.execute(
        """
        UPDATE requests
        SET status = ?,
            decided_by_user_id = ?,
            decision_note = ?,
            approved_answer = ?,
            answer_chunk_doc_id = ?,
            decided_at = ?
        WHERE request_id = ? AND status = 'PENDING'
        """,
        (
            status,
            decided_by_user_id,
            decision_note,
            approved_answer,
            answer_chunk_doc_id,
            decided_at,
            request_id,
        ),
    )
    if cur.rowcount == 0:
        return None
    return get(conn, request_id)
