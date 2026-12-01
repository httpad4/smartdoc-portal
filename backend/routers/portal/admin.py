"""Administrator-only instructor account management."""
import secrets
import sqlite3

from fastapi import APIRouter, Depends, HTTPException

from ...db import DB
from ...deps import admin_user, audit, clear_resets
from ...security import hash_secret

router = APIRouter()


@router.get("/instructors")
def list_instructors(user: dict = Depends(admin_user), conn: sqlite3.Connection = DB):
    rows = conn.execute(
        """SELECT faculty_id, username, full_name, email, department, role
           FROM faculty ORDER BY full_name COLLATE NOCASE""").fetchall()
    return {"instructors": [dict(r) for r in rows]}


@router.post("/instructors/{faculty_id}/reset")
def reset_instructor_password(faculty_id: int, user: dict = Depends(admin_user),
                              conn: sqlite3.Connection = DB):
    """Issue an instructor a fresh temporary password they change after signing in."""
    if faculty_id == user["faculty_id"]:
        raise HTTPException(400, "Change your own password in Account settings.")
    row = conn.execute("SELECT * FROM faculty WHERE faculty_id=?", (faculty_id,)).fetchone()
    if not row:
        raise HTTPException(404, "That account no longer exists.")
    temporary = secrets.token_urlsafe(9)
    conn.execute("UPDATE faculty SET password_hash=? WHERE faculty_id=?",
                 (hash_secret(temporary), faculty_id))
    clear_resets(conn, faculty_id)
    audit(conn, user["faculty_id"], "ADMIN_PASSWORD_RESET", detail={"username": row["username"]})
    return {"username": row["username"], "full_name": row["full_name"], "password": temporary}
