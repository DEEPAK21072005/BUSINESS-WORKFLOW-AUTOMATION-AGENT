"""Initialize the SQLite schema and verify default users."""

from __future__ import annotations

import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.core.config import get_settings  # noqa: E402
from app.database.connection import Database  # noqa: E402


def main() -> int:
    load_dotenv()
    settings = get_settings()
    db = Database()
    print(f"Applying SQLite schema to '{settings.resolved_sqlite_path}' ...")
    db.apply_schema()
    with db.transaction() as conn:
        for table in ("users", "documents", "requests"):
            row = conn.execute(f"SELECT count(*) AS count FROM {table}").fetchone()
            print(f"  {table}: {row['count']} row(s)")
    print("SQLite schema initialized successfully.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
