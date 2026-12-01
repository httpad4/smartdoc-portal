"""Forward-only SQLite migration runner.

Why this exists
---------------
The legacy ``SCHEMA`` string in ``backend/db.py`` is a bootstrap for new
databases. It must not be used to change an existing database. Every schema
change from now on is a numbered ``.sql`` file under ``migrations/``.

How it works
------------
* ``schema_migrations`` records which files have run.
* Files are applied in filename order (``0001_...``, ``0002_...``).
* A file runs inside ``BEGIN IMMEDIATE``. SQLite makes DDL transactional, so a
  failed migration leaves no half-created tables and is not recorded.
* Applied migrations are never edited; add a new numbered file instead.

Concurrency: the kiosk is a single-writer system. ``BEGIN IMMEDIATE`` takes the
write lock up front, which makes a second process wait rather than race the
schema change. Callers must commit any open transaction before calling this.
"""
import sqlite3
from pathlib import Path

from .config import BASE_DIR

MIGRATIONS_DIR = BASE_DIR / "migrations"


def _split_statements(script: str) -> list[str]:
    """Split a SQL script into complete statements.

    ``sqlite3.executescript()`` performs an implicit COMMIT, which would break
    the all-or-nothing guarantee above. ``sqlite3.complete_statement`` lets us
    execute one statement at a time inside our own transaction instead.
    """
    statements: list[str] = []
    buffer = ""
    for line in script.splitlines(keepends=True):
        buffer += line
        if sqlite3.complete_statement(buffer):
            statement = buffer.strip()
            if statement:
                statements.append(statement)
            buffer = ""
    trailing = buffer.strip()
    if trailing:
        statements.append(trailing)
    return statements


def apply_migrations(conn: sqlite3.Connection,
                     migrations_dir: Path | None = None) -> list[str]:
    """Apply every pending migration and return the versions newly applied.

    ``migrations_dir`` is injectable so tests can use throwaway scripts.
    """
    directory = Path(migrations_dir) if migrations_dir is not None else MIGRATIONS_DIR
    conn.execute(
        """CREATE TABLE IF NOT EXISTS schema_migrations (
               version    TEXT PRIMARY KEY,
               applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
           )"""
    )
    conn.commit()

    applied = {row[0] for row in conn.execute("SELECT version FROM schema_migrations")}
    newly_applied: list[str] = []

    for path in sorted(directory.glob("*.sql")):
        version = path.stem
        if version in applied:
            continue

        statements = _split_statements(path.read_text(encoding="utf-8"))
        conn.execute("BEGIN IMMEDIATE")
        try:
            for statement in statements:
                conn.execute(statement)
            conn.execute("INSERT INTO schema_migrations(version) VALUES (?)", (version,))
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        newly_applied.append(version)

    return newly_applied
