"""Reusable FastAPI dependencies: who is signed in, and what they own."""
import json
import sqlite3
from typing import Callable

from fastapi import Depends, HTTPException, Request

from .db import DB
from .security import COOKIES, read_token


def audit(conn: sqlite3.Connection, faculty_id: int | None, action: str,
          batch_id: int | None = None, detail: dict | None = None) -> None:
    conn.execute("INSERT INTO audit_log(faculty_id, action, batch_id, detail_json) VALUES (?,?,?,?)",
                 (faculty_id, action, batch_id, json.dumps(detail) if detail else None))


def user_for(scope: str) -> Callable:
    def dependency(request: Request, conn: sqlite3.Connection = DB) -> dict:
        token = request.cookies.get(COOKIES[scope])
        faculty_id = read_token(token, scope) if token else None
        row = conn.execute("SELECT * FROM faculty WHERE faculty_id = ?", (faculty_id,)).fetchone() if faculty_id else None
        if not row:
            raise HTTPException(401, "Please sign in.")
        return dict(row)
    return dependency


portal_user = user_for("portal")
kiosk_user = user_for("kiosk")


def admin_user(user: dict = Depends(portal_user)) -> dict:
    if user["role"] != "admin":
        raise HTTPException(403, "Administrator access required.")
    return user


def clear_resets(conn: sqlite3.Connection, faculty_id: int) -> None:
    """Burn any outstanding password-reset links once a password changes."""
    conn.execute("UPDATE password_resets SET used_at=CURRENT_TIMESTAMP "
                 "WHERE faculty_id=? AND used_at IS NULL", (faculty_id,))


def owned_course(conn: sqlite3.Connection, user: dict, course_id: int) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM courses WHERE course_id=? AND faculty_id=?",
                       (course_id, user["faculty_id"])).fetchone()
    if not row:
        raise HTTPException(404, "Section not found.")
    return row


def owned_batch(conn: sqlite3.Connection, user: dict, batch_id: int) -> sqlite3.Row:
    row = conn.execute(
        """SELECT b.*, c.course_code, c.course_title, c.faculty_id FROM batches b
           JOIN courses c ON c.course_id = b.course_id
           WHERE b.batch_id=? AND c.faculty_id=?""", (batch_id, user["faculty_id"])).fetchone()
    if not row:
        raise HTTPException(404, "Batch not found.")
    return row
