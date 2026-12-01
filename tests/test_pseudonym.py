"""Tests for FR-16 edge pseudonymization.

The key claim is negative: a cloud-bound payload contains zero raw names and
zero raw student numbers. These tests assert that directly.
"""
import json
import sqlite3

import pytest

from backend.config import settings
from backend.db import connect, init_db
from backend.migrations import apply_migrations
from backend.services import pipeline, pseudonym


def _db() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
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
    apply_migrations(conn)
    return conn


def _add_student(conn: sqlite3.Connection, number: str, name: str) -> int:
    conn.execute("INSERT INTO students(student_number, full_name) VALUES (?,?)",
                 (number, name))
    return conn.execute("SELECT student_id FROM students WHERE student_number=?",
                        (number,)).fetchone()[0]


# ---------- token lifecycle ----------
def test_token_is_stable_and_opaque():
    conn = _db()
    student_id = _add_student(conn, "2024-00123", "Maria Santos")

    first = pseudonym.get_or_create(conn, student_id)
    second = pseudonym.get_or_create(conn, student_id)

    assert first == second
    assert first.startswith(pseudonym.TOKEN_PREFIX)
    assert "Maria" not in first
    assert "Santos" not in first
    assert "00123" not in first


def test_different_students_get_different_tokens():
    conn = _db()
    one = _add_student(conn, "001", "Maria Santos")
    two = _add_student(conn, "002", "Juan Cruz")

    assert pseudonym.get_or_create(conn, one) != pseudonym.get_or_create(conn, two)


def test_resolve_returns_local_mapping_and_unknown_token_is_none():
    conn = _db()
    student_id = _add_student(conn, "001", "Maria Santos")
    token = pseudonym.get_or_create(conn, student_id)

    mapping = pseudonym.resolve(conn, token)
    assert mapping["student_id"] == student_id
    assert mapping["pseudonym_token"] == token
    assert pseudonym.resolve(conn, "psn_not_a_real_token") is None


def test_retired_token_is_replaced_by_a_new_active_token():
    conn = _db()
    student_id = _add_student(conn, "001", "Maria Santos")
    old = pseudonym.get_or_create(conn, student_id)
    conn.execute("UPDATE student_pseudonyms SET retired_at=CURRENT_TIMESTAMP "
                 "WHERE pseudonym_token=?", (old,))

    new = pseudonym.get_or_create(conn, student_id)

    assert new != old
    assert pseudonym.resolve(conn, old) is not None      # kept for audit
    assert pseudonym.resolve(conn, new)["student_id"] == student_id


def test_unknown_student_is_rejected():
    """Failure path: a token is never minted for a student that does not exist."""
    conn = _db()
    with pytest.raises(ValueError):
        pseudonym.get_or_create(conn, 9999)


# ---------- cloud payload boundary ----------
def test_cloud_payload_contains_zero_raw_identifiers():
    conn = _db()
    student_id = _add_student(conn, "2024-00123", "Maria Santos")

    payload = pseudonym.pseudonymized_payload(
        conn, student_id=student_id, score=91, paper_classification="Quiz 1",
        program="BSCpE", year_block="3-A", submission_date="2026-11-09")
    encoded = json.dumps(payload)
    token = pseudonym.get_or_create(conn, student_id)

    assert payload["student_token"] == token
    assert payload["score"] == 91
    assert payload["paper_classification"] == "Quiz 1"
    assert "Maria" not in encoded and "Santos" not in encoded
    assert "2024-00123" not in encoded
    for forbidden in ("name", "full_name", "student_name", "student_number",
                      "number", "ocr_raw_json"):
        assert forbidden not in payload


# ---------- pipeline integration ----------
def _seed_scan_database(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DB_PATH", tmp_path / "scan.db")
    monkeypatch.setattr(settings, "IMAGE_DIR", tmp_path / "images")
    init_db()
    with connect() as conn:
        conn.execute(
            """INSERT INTO faculty(username, full_name, password_hash, pin_hash, pin_lookup)
               VALUES ('prof','Prof','x','x','lookup')""")
        faculty_id = conn.execute("SELECT faculty_id FROM faculty").fetchone()[0]
        conn.execute(
            "INSERT INTO courses(faculty_id, course_code, course_title) VALUES (?,?,?)",
            (faculty_id, "BSCpE 3-A", "Networks"))
        course_id = conn.execute("SELECT course_id FROM courses").fetchone()[0]
        conn.execute("INSERT INTO students(course_id, student_number, full_name) "
                     "VALUES (?,?,?)", (course_id, "001", "Maria Santos"))
        student_id = conn.execute("SELECT student_id FROM students").fetchone()[0]
        conn.execute(
            "INSERT INTO batches(course_id, assessment_type, expected_count) VALUES (?,?,?)",
            (course_id, "Quiz 1", 2))
        batch_id = conn.execute("SELECT batch_id FROM batches").fetchone()[0]
    return batch_id, student_id


def test_pipeline_creates_token_only_for_matched_students(tmp_path, monkeypatch):
    batch_id, student_id = _seed_scan_database(tmp_path, monkeypatch)
    monkeypatch.setattr(pipeline.random, "choice", lambda roster: roster[0])
    monkeypatch.setattr(pipeline.random, "randint", lambda a, b: 80)
    monkeypatch.setattr(pipeline.random, "uniform", lambda a, b: 0.95)

    # 0.5 > 0.08, so the simulated matcher assigns the roster student.
    monkeypatch.setattr(pipeline.random, "random", lambda: 0.5)
    pipeline.process_page(batch_id, 1)

    with connect() as conn:
        tokens = conn.execute("SELECT student_id FROM student_pseudonyms").fetchall()
        page = conn.execute("SELECT student_id FROM pages WHERE sequence_index=1").fetchone()
    assert [row[0] for row in tokens] == [student_id]
    assert page[0] == student_id

    # 0.0 <= 0.08, so the page is unmatched and must not mint a token.
    monkeypatch.setattr(pipeline.random, "random", lambda: 0.0)
    pipeline.process_page(batch_id, 2)

    with connect() as conn:
        count = conn.execute("SELECT COUNT(*) FROM student_pseudonyms").fetchone()[0]
        page = conn.execute("SELECT student_id FROM pages WHERE sequence_index=2").fetchone()
    assert count == 1
    assert page[0] is None
