"""FR-16: edge-side pseudonymization with a local-only mapping.

Trust boundary
--------------
Raw Student Name and Student Number are direct identifiers. They may exist in
local SQLite, local OCR output, and the local review UI, but they must never be
part of a cloud-bound payload.

The token is an opaque random value, not a hash of the student number. A hash
would be guessable by brute force for short student numbers; a random token
carries no information about the student. ``resolve()`` is the only way back,
and it runs locally against ``student_pseudonyms``.

This module deliberately builds cloud payloads from an explicit allowlist of
fields. It never copies a page/OCR dictionary through, so a future caller cannot
accidentally leak raw fields by adding one to an input dict.
"""
import secrets
import sqlite3

TOKEN_PREFIX = "psn_"
TOKEN_BYTES = 24  # ~32 URL-safe characters of entropy


def get_or_create(conn: sqlite3.Connection, student_id: int) -> str:
    """Return the student's active token, creating one on first use.

    The partial unique index in migration 0001 allows only one active token per
    student. If another writer wins the insert race, we read its token instead
    of failing the scan.
    """
    row = conn.execute(
        "SELECT pseudonym_token FROM student_pseudonyms "
        "WHERE student_id=? AND retired_at IS NULL",
        (student_id,)).fetchone()
    if row:
        return row[0]

    # Reject unknown students instead of creating orphan mappings.
    if not conn.execute("SELECT 1 FROM students WHERE student_id=?",
                        (student_id,)).fetchone():
        raise ValueError("Unknown student.")

    token = f"{TOKEN_PREFIX}{secrets.token_urlsafe(TOKEN_BYTES)}"
    try:
        conn.execute(
            "INSERT INTO student_pseudonyms(student_id, pseudonym_token) VALUES (?,?)",
            (student_id, token))
    except sqlite3.IntegrityError:
        row = conn.execute(
            "SELECT pseudonym_token FROM student_pseudonyms "
            "WHERE student_id=? AND retired_at IS NULL",
            (student_id,)).fetchone()
        if row:
            return row[0]
        raise
    return token


def resolve(conn: sqlite3.Connection, token: str) -> dict | None:
    """Map a token back to local student identity. Returns None for unknown tokens.

    Callers must keep the result on the edge: it is for local display, review,
    and template population, never for a cloud response.
    """
    row = conn.execute(
        """SELECT pseudonym_id, student_id, pseudonym_token, created_at, retired_at
           FROM student_pseudonyms WHERE pseudonym_token=?""", (token,)).fetchone()
    return dict(row) if row else None


def pseudonymized_payload(conn: sqlite3.Connection, *, student_id: int, score: float,
                          paper_classification: str, program: str | None = None,
                          year_block: str | None = None,
                          submission_date: str | None = None) -> dict:
    """Build the only shape a cloud validator may receive for one result.

    Allowed fields: opaque token plus non-unique assessment/class context.
    Names, student numbers, images, and raw OCR text are not parameters, so they
    cannot appear in the output.
    """
    return {
        "student_token": get_or_create(conn, student_id),
        "program": program,
        "year_block": year_block,
        "submission_date": submission_date,
        "score": score,
        "paper_classification": paper_classification,
    }
