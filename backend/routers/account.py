"""Account settings: profile, password/PIN, class sections and rosters."""
import csv
import io
import sqlite3

from fastapi import APIRouter, Depends, HTTPException

from ..db import DB
from ..deps import audit, owned_course, portal_user
from ..schemas import ProfileIn, RosterIn, SectionIn, SecurityIn, public_user
from ..security import hash_secret, pin_lookup, verify_secret

router = APIRouter(prefix="/api/account")


def _sections(conn: sqlite3.Connection, faculty_id: int) -> list[dict]:
    rows = conn.execute(
        """SELECT c.course_id, c.course_code, c.course_title,
                  (SELECT COUNT(*) FROM students s WHERE s.course_id=c.course_id) AS students,
                  (SELECT COUNT(*) FROM batches b WHERE b.course_id=c.course_id) AS batches
           FROM courses c WHERE c.faculty_id=? ORDER BY c.course_code""", (faculty_id,)).fetchall()
    return [dict(r) for r in rows]


@router.get("")
def get_account(user: dict = Depends(portal_user), conn: sqlite3.Connection = DB):
    return {"user": public_user(user), "sections": _sections(conn, user["faculty_id"])}


@router.put("/profile")
def update_profile(body: ProfileIn, user: dict = Depends(portal_user), conn: sqlite3.Connection = DB):
    conn.execute("UPDATE faculty SET full_name=?, email=?, department=? WHERE faculty_id=?",
                 (body.full_name, body.email, body.department, user["faculty_id"]))
    audit(conn, user["faculty_id"], "PROFILE_UPDATED")
    return {"ok": True}


@router.put("/security")
def update_security(body: SecurityIn, user: dict = Depends(portal_user), conn: sqlite3.Connection = DB):
    if not verify_secret(user["password_hash"], body.current_password):
        raise HTTPException(403, "Your current password is incorrect.")
    if not body.new_password and not body.new_pin:
        raise HTTPException(422, "Enter a new password or a new PIN.")
    if body.new_password:
        conn.execute("UPDATE faculty SET password_hash=? WHERE faculty_id=?",
                     (hash_secret(body.new_password), user["faculty_id"]))
    if body.new_pin:
        taken = conn.execute("SELECT faculty_id FROM faculty WHERE pin_lookup=?", (pin_lookup(body.new_pin),)).fetchone()
        if taken and taken["faculty_id"] != user["faculty_id"]:
            raise HTTPException(409, "That kiosk PIN is already in use. Choose a different one.")
        conn.execute("UPDATE faculty SET pin_hash=?, pin_lookup=? WHERE faculty_id=?",
                     (hash_secret(body.new_pin), pin_lookup(body.new_pin), user["faculty_id"]))
    audit(conn, user["faculty_id"], "SECURITY_UPDATED",
          detail={"password": bool(body.new_password), "pin": bool(body.new_pin)})
    return {"ok": True}


@router.post("/sections", status_code=201)
def add_section(body: SectionIn, user: dict = Depends(portal_user), conn: sqlite3.Connection = DB):
    code = body.course_code
    if conn.execute("SELECT 1 FROM courses WHERE faculty_id=? AND course_code=? COLLATE NOCASE",
                    (user["faculty_id"], code)).fetchone():
        raise HTTPException(409, "You already have a section with that name.")
    conn.execute("INSERT INTO courses(faculty_id, course_code, course_title) VALUES (?,?,?)",
                 (user["faculty_id"], code, body.course_title))
    audit(conn, user["faculty_id"], "SECTION_ADDED", detail={"course_code": code})
    return {"sections": _sections(conn, user["faculty_id"])}


@router.delete("/sections/{course_id}")
def remove_section(course_id: int, user: dict = Depends(portal_user), conn: sqlite3.Connection = DB):
    course = owned_course(conn, user, course_id)
    if conn.execute("SELECT 1 FROM batches WHERE course_id=?", (course_id,)).fetchone():
        raise HTTPException(409, "This section has scanned records and cannot be removed.")
    conn.execute("DELETE FROM courses WHERE course_id=?", (course_id,))
    audit(conn, user["faculty_id"], "SECTION_REMOVED", detail={"course_code": course["course_code"]})
    return {"sections": _sections(conn, user["faculty_id"])}


_HEADER_TOKENS = {"name", "full name", "student name", "student", "student number",
                  "student_number", "student no", "number", "no", "section", "course"}


def _looks_like_header(cells: list[str]) -> bool:
    """A first row that names columns rather than describing a student."""
    normalized = [c.strip().strip('"').lower() for c in cells]
    return any(n in _HEADER_TOKENS or "name" in n for n in normalized)


@router.post("/sections/{course_id}/roster")
def import_roster(course_id: int, body: RosterIn, user: dict = Depends(portal_user),
                  conn: sqlite3.Connection = DB):
    """CSV lines: `student_number,full name`  or just  `full name`."""
    owned_course(conn, user, course_id)
    added = 0
    first_row = True
    for row in csv.reader(io.StringIO(body.csv_text)):
        cells = [c.strip() for c in row if c.strip()]
        if not cells:
            continue
        if first_row and _looks_like_header(cells):
            first_row = False
            continue
        first_row = False
        number, name = ("", cells[0]) if len(cells) == 1 else (cells[0], cells[1])
        if conn.execute("SELECT 1 FROM students WHERE course_id=? AND full_name=? COLLATE NOCASE",
                        (course_id, name)).fetchone():
            continue
        conn.execute("INSERT INTO students(course_id, student_number, full_name) VALUES (?,?,?)",
                     (course_id, number[:60], name[:120]))
        added += 1
        if added >= 1000:
            break
    audit(conn, user["faculty_id"], "ROSTER_IMPORTED", detail={"course_id": course_id, "added": added})
    return {"added": added, "sections": _sections(conn, user["faculty_id"])}
