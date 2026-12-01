"""SQLite access (raw sqlite3, WAL mode, foreign keys enforced)."""
import sqlite3
from contextlib import contextmanager
from typing import Iterator

from fastapi import Depends

from .config import settings
from .migrations import apply_migrations

SCHEMA = """
CREATE TABLE IF NOT EXISTS faculty (
    faculty_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT NOT NULL UNIQUE,
    full_name     TEXT NOT NULL,
    email         TEXT NOT NULL DEFAULT '',
    department    TEXT NOT NULL DEFAULT '',
    password_hash TEXT NOT NULL,
    pin_hash      TEXT NOT NULL,
    pin_lookup    TEXT NOT NULL UNIQUE,
    role          TEXT NOT NULL DEFAULT 'instructor',
    created_at    TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS courses (
    course_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    faculty_id   INTEGER NOT NULL REFERENCES faculty(faculty_id) ON DELETE CASCADE,
    course_code  TEXT NOT NULL,
    course_title TEXT NOT NULL DEFAULT '',
    created_at   TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (faculty_id, course_code)
);
CREATE TABLE IF NOT EXISTS students (
    student_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    course_id      INTEGER NOT NULL REFERENCES courses(course_id) ON DELETE CASCADE,
    student_number TEXT NOT NULL DEFAULT '',
    full_name      TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS batches (
    batch_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    course_id       INTEGER NOT NULL REFERENCES courses(course_id) ON DELETE CASCADE,
    assessment_type TEXT NOT NULL,
    expected_count  INTEGER NOT NULL,
    actual_count    INTEGER NOT NULL DEFAULT 0,
    status          TEXT NOT NULL DEFAULT 'in_progress',
    started_at      TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    completed_at    TEXT
);
CREATE TABLE IF NOT EXISTS pages (
    page_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_id       INTEGER NOT NULL REFERENCES batches(batch_id) ON DELETE CASCADE,
    sequence_index INTEGER NOT NULL,
    raw_image_path TEXT,
    ocr_confidence REAL,
    ocr_raw_json   TEXT,
    student_id     INTEGER REFERENCES students(student_id) ON DELETE SET NULL,
    score          REAL,
    needs_review   INTEGER NOT NULL DEFAULT 0,
    verified_by    INTEGER REFERENCES faculty(faculty_id) ON DELETE SET NULL,
    verified_at    TEXT,
    created_at     TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS results (
    result_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    page_id       INTEGER NOT NULL UNIQUE REFERENCES pages(page_id) ON DELETE CASCADE,
    student_id    INTEGER NOT NULL REFERENCES students(student_id) ON DELETE CASCADE,
    batch_id      INTEGER NOT NULL REFERENCES batches(batch_id) ON DELETE CASCADE,
    score         REAL NOT NULL,
    max_score     REAL NOT NULL DEFAULT 100,
    date_recorded TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS audit_log (
    log_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    faculty_id  INTEGER REFERENCES faculty(faculty_id) ON DELETE SET NULL,
    action      TEXT NOT NULL,
    batch_id    INTEGER,
    detail_json TEXT,
    created_at  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS password_resets (
    reset_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    faculty_id INTEGER NOT NULL REFERENCES faculty(faculty_id) ON DELETE CASCADE,
    token_hash TEXT NOT NULL,                          -- sha256 of the emailed token; the raw token is never stored
    method     TEXT NOT NULL DEFAULT 'email',
    expires_at TEXT NOT NULL,
    used_at    TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS idx_reset_token ON password_resets(token_hash);
CREATE INDEX IF NOT EXISTS idx_pages_batch ON pages(batch_id);
CREATE INDEX IF NOT EXISTS idx_results_batch ON results(batch_id);
CREATE INDEX IF NOT EXISTS idx_audit_created ON audit_log(created_at);
"""


def _open() -> sqlite3.Connection:
    conn = sqlite3.connect(settings.DB_PATH, timeout=15, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db() -> None:
    conn = _open()
    try:
        conn.execute("PRAGMA journal_mode = WAL")      # kiosk writes while portal reads
        conn.executescript(SCHEMA)
        conn.execute("INSERT OR IGNORE INTO settings(key, value) VALUES ('retention_days', ?)",
                     (str(settings.DEFAULT_RETENTION_DAYS),))
        conn.commit()
        # The legacy SCHEMA keeps fresh databases working. Schema changes on an
        # existing database happen only through numbered forward migrations.
        apply_migrations(conn)
    finally:
        conn.close()


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    """Use in background code: commits on success, rolls back on error."""
    conn = _open()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def get_db() -> Iterator[sqlite3.Connection]:
    """FastAPI dependency: one connection per request."""
    with connect() as conn:
        yield conn


# Use `conn: sqlite3.Connection = DB` in endpoints. scope="function" makes FastAPI commit and close the
# connection BEFORE the response is sent, so the client's very next request always sees the saved data.
DB = Depends(get_db, scope="function")
