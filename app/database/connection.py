"""SQLite database access with explicit transactions and schema seeding."""

from __future__ import annotations

import os
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from app.core.config import PROJECT_ROOT, get_settings

try:
    from app.core.security import utcnow
except ModuleNotFoundError:
    def utcnow() -> datetime:
        return datetime.now(timezone.utc)

SCHEMA_FILE = Path(__file__).with_name("schemas.sql")

_SEED_USERS = (
    (
        "Ravi",
        "ravi@company.com",
        "$2b$10$Ws/XST3nk07F5r/Jg72hPO.bQEt7ICXK5qJ9gss08jCbkaqL7heEO",
        "admin",
        "IT",
    ),
)


def _dict_factory(cursor: sqlite3.Cursor, row: tuple[Any, ...]) -> dict[str, Any]:
    return {col[0]: row[idx] for idx, col in enumerate(cursor.description)}


class Database:
    def __init__(self, db_path: str | Path | None = None) -> None:
        settings = get_settings()
        raw = db_path if db_path is not None else settings.sqlite_db_path
        if str(raw) == ":memory:":
            self.db_path: str | Path = ":memory:"
        else:
            path = Path(raw).expanduser()
            self.db_path = path if path.is_absolute() else PROJECT_ROOT / path

    def _connect(self) -> sqlite3.Connection:
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(
            str(self.db_path),
            timeout=30.0,
            isolation_level=None,
            check_same_thread=False,
        )
        conn.row_factory = _dict_factory
        conn.execute("PRAGMA foreign_keys = ON")
        if self.db_path != ":memory:":
            conn.execute("PRAGMA journal_mode = WAL")
        return conn

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """Open a SQLite connection inside an explicit transaction."""
        conn = self._connect()
        try:
            conn.execute("BEGIN")
            yield conn
            conn.execute("COMMIT")
        except Exception:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            raise
        finally:
            conn.close()

    def apply_schema(self, script: str | None = None) -> None:
        """Create tables/indexes and seed default accounts idempotently."""
        ddl = script if script is not None else SCHEMA_FILE.read_text(encoding="utf-8")
        conn = self._connect()
        try:
            conn.executescript(ddl)
            now_iso = utcnow().isoformat()
            conn.execute("BEGIN")
            for name, email, password_hash, role_name, department in _SEED_USERS:
                conn.execute(
                    """
                    INSERT INTO users (user_id, name, email, password_hash, role_name, department, is_active, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, 1, ?)
                    ON CONFLICT (email) DO NOTHING
                    """,
                    (
                        str(uuid.uuid4()),
                        name,
                        email,
                        password_hash,
                        role_name,
                        department,
                        now_iso,
                    ),
                )
            conn.execute("COMMIT")
        except Exception:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            raise
        finally:
            conn.close()

    def health(self) -> dict[str, object]:
        with self.transaction() as conn:
            row = conn.execute(
                "SELECT datetime('now') AS checked_at, sqlite_version() AS version"
            ).fetchone()
            return {
                "backend": "sqlite",
                "path": str(self.db_path),
                "version": row["version"] if row else None,
                "checked_at": row["checked_at"] if row else None,
            }


def get_database() -> Database:
    return Database()


class NeonDatabase:
    """Neon PostgreSQL database access using psycopg with pooler-safe settings."""

    def __init__(self, dsn: str | None = None) -> None:
        settings = get_settings()
        resolved = dsn or settings.neon_database_url or os.getenv("DATABASE_URL")
        if not resolved:
            raise ValueError("NEON_DATABASE_URL or DATABASE_URL must be configured.")
        self.dsn = resolved

    @contextmanager
    def transaction(self) -> Iterator[Any]:
        """Open a psycopg connection inside an explicit transaction."""
        import psycopg
        from psycopg.rows import dict_row

        conn = psycopg.connect(
            self.dsn,
            prepare_threshold=None,
            row_factory=dict_row,
        )
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def health(self) -> dict[str, object]:
        """Verify Neon PostgreSQL connectivity and return server version."""
        with self.transaction() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT NOW() AS checked_at, version() AS version")
                row = cur.fetchone()
        return {
            "backend": "postgresql",
            "version": row["version"] if row else None,
            "checked_at": str(row["checked_at"]) if row else None,
        }


def get_neon_database() -> NeonDatabase:
    return NeonDatabase()
