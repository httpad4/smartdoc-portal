"""Tests for the forward-only migration runner (FR-20, supports FR-16)."""
import sqlite3

import pytest

from backend.migrations import apply_migrations


def _connection() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _legacy_students(conn: sqlite3.Connection) -> None:
    """Stand-in for the pre-migration schema (only the tables migrations touch)."""
    conn.executescript(
        """
        CREATE TABLE faculty (
            faculty_id INTEGER PRIMARY KEY AUTOINCREMENT
        );
        CREATE TABLE students (
            student_id     INTEGER PRIMARY KEY AUTOINCREMENT,
            student_number TEXT NOT NULL DEFAULT '',
            full_name      TEXT NOT NULL
        );
        CREATE TABLE batches (
            batch_id INTEGER PRIMARY KEY AUTOINCREMENT
        );
        CREATE TABLE pages (
            page_id      INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id   INTEGER,
            batch_id     INTEGER,
            needs_review INTEGER NOT NULL DEFAULT 0
        );
        """
    )
    conn.commit()


def test_migration_creates_pseudonym_table_and_records_version():
    conn = _connection()
    _legacy_students(conn)

    applied = apply_migrations(conn)

    assert "0001_student_pseudonyms" in applied
    tables = {row[0] for row in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'")}
    assert "student_pseudonyms" in tables
    assert "schema_migrations" in tables
    version = conn.execute(
        "SELECT version FROM schema_migrations WHERE version='0001_student_pseudonyms'").fetchone()
    assert version is not None


def test_migration_is_idempotent():
    conn = _connection()
    _legacy_students(conn)

    first = apply_migrations(conn)
    assert "0001_student_pseudonyms" in first
    assert apply_migrations(conn) == []
    count = conn.execute("SELECT COUNT(*) FROM schema_migrations").fetchone()[0]
    assert count == len(first) >= 1


def test_migration_enforces_one_active_token_per_student():
    conn = _connection()
    _legacy_students(conn)
    apply_migrations(conn)
    conn.execute("INSERT INTO students(student_number, full_name) VALUES ('001','Maria Santos')")
    student_id = conn.execute("SELECT student_id FROM students").fetchone()[0]

    conn.execute(
        "INSERT INTO student_pseudonyms(student_id, pseudonym_token) VALUES (?,?)",
        (student_id, "psn_one"))
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO student_pseudonyms(student_id, pseudonym_token) VALUES (?,?)",
            (student_id, "psn_two"))


def test_failed_migration_rolls_back_and_is_not_recorded(tmp_path):
    """Failure path: a broken migration must not leave half a schema behind."""
    bad = tmp_path / "migrations"
    bad.mkdir()
    (bad / "0001_bad.sql").write_text(
        "CREATE TABLE should_rollback (id INTEGER PRIMARY KEY);\n"
        "INSERT INTO table_that_does_not_exist(id) VALUES (1);\n",
        encoding="utf-8")

    conn = _connection()
    with pytest.raises(sqlite3.OperationalError):
        apply_migrations(conn, migrations_dir=bad)

    tables = {row[0] for row in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'")}
    assert "should_rollback" not in tables
    assert conn.execute("SELECT COUNT(*) FROM schema_migrations").fetchone()[0] == 0


def test_migration_can_run_against_an_existing_database():
    """The real migrations must upgrade a database that already has legacy tables."""
    conn = _connection()
    _legacy_students(conn)

    apply_migrations(conn)

    index = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='index' "
        "AND name='idx_pseudonym_active_student'").fetchone()
    assert index is not None
    page_columns = {row[1] for row in conn.execute("PRAGMA table_info(pages)")}
    assert "review_status" in page_columns
    staging_columns = {row[1] for row in conn.execute(
        "PRAGMA table_info(staging_assessment_buffer)")}
    assert {"resolution", "resolved_by"} <= staging_columns
