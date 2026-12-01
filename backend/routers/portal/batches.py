"""Batch listing, scanned-page review and image delivery."""
import json
import re
import sqlite3
from difflib import SequenceMatcher

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse

from ...db import DB
from ...deps import audit, owned_batch, owned_course, portal_user
from ...schemas import RejectIn, VerifyIn
from ...services.storage import image_path

router = APIRouter()


def _normalize_name(value: str) -> str:
    """Compare names without punctuation or repeated spaces ("Santos, Maria" == "Maria Santos")."""
    return " ".join(re.findall(r"[a-z0-9]+", (value or "").casefold()))


def _candidates(ocr_name: str, roster: list[sqlite3.Row], limit: int = 3) -> list[dict]:
    """Local fuzzy suggestions for the review form. Never sent to the cloud."""
    target = _normalize_name(ocr_name)
    if not target:
        return []
    scored = []
    for student in roster:
        ratio = SequenceMatcher(None, target, _normalize_name(student["full_name"])).ratio()
        if ratio >= 0.55:
            scored.append({
                "student_id": student["student_id"],
                "student_number": student["student_number"],
                "full_name": student["full_name"],
                "match_score": round(ratio, 3),
            })
    scored.sort(key=lambda item: (-item["match_score"], item["full_name"]))
    return scored[:limit]


@router.get("/batches")
def list_batches(user: dict = Depends(portal_user), conn: sqlite3.Connection = DB):
    rows = conn.execute(
        """SELECT b.batch_id, b.course_id, c.course_code, c.course_title, b.assessment_type, b.started_at,
                  b.expected_count, b.actual_count, b.status,
                  (SELECT COUNT(*) FROM pages p WHERE p.batch_id=b.batch_id
                     AND p.needs_review=1 AND p.review_status='pending') AS flagged,
                  (SELECT COUNT(*) FROM pages p WHERE p.batch_id=b.batch_id
                     AND p.review_status='rejected') AS rejected
           FROM batches b JOIN courses c ON c.course_id=b.course_id
           WHERE c.faculty_id=? ORDER BY b.batch_id DESC LIMIT 100""", (user["faculty_id"],)).fetchall()
    return {"batches": [dict(r) for r in rows]}


@router.get("/batches/{batch_id}/pages")
def batch_pages(batch_id: int, needs_review: bool = True, user: dict = Depends(portal_user),
                conn: sqlite3.Connection = DB):
    batch = owned_batch(conn, user, batch_id)
    rows = conn.execute(
        """SELECT p.page_id, p.sequence_index, p.ocr_confidence, p.student_id, p.score,
                  p.needs_review, p.review_status, p.raw_image_path IS NOT NULL AS has_image,
                  p.created_at, p.ocr_raw_json, s.full_name AS student_name,
                  (SELECT v.outcome FROM validation_runs v WHERE v.page_id=p.page_id
                     ORDER BY v.validation_id DESC LIMIT 1) AS validation_outcome,
                  (SELECT v.reason_code FROM validation_runs v WHERE v.page_id=p.page_id
                     ORDER BY v.validation_id DESC LIMIT 1) AS validation_reason_code,
                  (SELECT v.reason_detail FROM validation_runs v WHERE v.page_id=p.page_id
                     ORDER BY v.validation_id DESC LIMIT 1) AS validation_reason_detail,
                  st.reason_code AS staging_reason_code,
                  st.reason_detail AS staging_reason_detail,
                  st.outcome AS staging_outcome,
                  st.resolution AS staging_resolution,
                  st.resolved_at AS staging_resolved_at
           FROM pages p LEFT JOIN students s ON s.student_id=p.student_id
           LEFT JOIN staging_assessment_buffer st ON st.page_id=p.page_id
           WHERE p.batch_id=? AND (?=0 OR (p.needs_review=1 AND p.review_status='pending'))
           ORDER BY p.sequence_index""", (batch_id, int(needs_review))).fetchall()
    roster = conn.execute(
        "SELECT student_id, student_number, full_name FROM students WHERE course_id=? ORDER BY full_name",
        (batch["course_id"],)).fetchall()

    pages = []
    for r in rows:
        d = dict(r)
        raw = json.loads(d.pop("ocr_raw_json") or "{}")
        d["ocr_name"] = raw.get("name", {}).get("text", "")
        d["field_confidence"] = {
            "name": raw.get("name", {}).get("confidence"),
            "score": raw.get("score", {}).get("confidence"),
        }
        d["validation"] = {
            "outcome": d.pop("validation_outcome"),
            "reason_code": d.pop("validation_reason_code"),
            "reason_detail": d.pop("validation_reason_detail"),
        }
        if not d["validation"]["outcome"]:
            d["validation"] = None
        d["staging"] = {
            "reason_code": d.pop("staging_reason_code"),
            "reason_detail": d.pop("staging_reason_detail"),
            "outcome": d.pop("staging_outcome"),
            "resolution": d.pop("staging_resolution"),
            "resolved_at": d.pop("staging_resolved_at"),
        }
        if not d["staging"]["reason_code"]:
            d["staging"] = None
        d["candidates"] = _candidates(d["ocr_name"], roster)
        d["image_url"] = f"/api/portal/pages/{d['page_id']}/image" if d["has_image"] else None
        pages.append(d)
    return {"pages": pages, "expected_count": batch["expected_count"]}


@router.get("/courses/{course_id}/students")
def course_students(course_id: int, user: dict = Depends(portal_user), conn: sqlite3.Connection = DB):
    owned_course(conn, user, course_id)
    rows = conn.execute("SELECT student_id, student_number, full_name FROM students WHERE course_id=? ORDER BY full_name",
                        (course_id,)).fetchall()
    return {"students": [dict(r) for r in rows]}


@router.get("/pages/{page_id}/image")
def page_image(page_id: int, user: dict = Depends(portal_user), conn: sqlite3.Connection = DB):
    row = conn.execute(
        """SELECT p.raw_image_path FROM pages p JOIN batches b ON b.batch_id=p.batch_id
           JOIN courses c ON c.course_id=b.course_id WHERE p.page_id=? AND c.faculty_id=?""",
        (page_id, user["faculty_id"])).fetchone()
    path = image_path(row["raw_image_path"] if row else None)
    if not path or not path.is_file():
        raise HTTPException(404, "Image not available.")
    return FileResponse(path, headers={"Cache-Control": "private, max-age=300"})


@router.patch("/pages/{page_id}")
def verify_page(page_id: int, body: VerifyIn, user: dict = Depends(portal_user),
                conn: sqlite3.Connection = DB):
    page = conn.execute(
        """SELECT p.*, b.course_id, s.full_name AS old_name FROM pages p
           JOIN batches b ON b.batch_id=p.batch_id JOIN courses c ON c.course_id=b.course_id
           LEFT JOIN students s ON s.student_id=p.student_id
           WHERE p.page_id=? AND c.faculty_id=?""", (page_id, user["faculty_id"])).fetchone()
    if not page:
        raise HTTPException(404, "Paper not found.")
    if page["review_status"] == "rejected":
        raise HTTPException(409, "This paper was rejected and cannot be written to the ledger.")
    student = conn.execute("SELECT * FROM students WHERE student_id=? AND course_id=?",
                           (body.student_id, page["course_id"])).fetchone()
    if not student:
        raise HTTPException(422, "Choose a student from this section.")
    conn.execute(
        """UPDATE pages SET student_id=?, score=?, needs_review=0, review_status='verified',
               verified_by=?, verified_at=CURRENT_TIMESTAMP WHERE page_id=?""",
        (body.student_id, body.score, user["faculty_id"], page_id))
    conn.execute("""INSERT INTO results(page_id, student_id, batch_id, score) VALUES (?,?,?,?)
                    ON CONFLICT(page_id) DO UPDATE SET student_id=excluded.student_id, score=excluded.score,
                    date_recorded=CURRENT_TIMESTAMP""", (page_id, body.student_id, page["batch_id"], body.score))
    conn.execute(
        """UPDATE staging_assessment_buffer
           SET resolution='accepted', resolved_by=?, resolved_at=CURRENT_TIMESTAMP
           WHERE page_id=?""", (user["faculty_id"], page_id))
    # Audit stores ids, not student names: the audit log is not a PII store.
    audit(conn, user["faculty_id"], "PAGE_VERIFIED", page["batch_id"], {
        "paper": page["sequence_index"],
        "before": {"student_id": page["student_id"], "score": page["score"]},
        "after": {"student_id": body.student_id, "score": body.score}})
    return {"ok": True}


@router.post("/pages/{page_id}/reject")
def reject_page(page_id: int, body: RejectIn, user: dict = Depends(portal_user),
                conn: sqlite3.Connection = DB):
    page = conn.execute(
        """SELECT p.page_id, p.batch_id, p.sequence_index, p.student_id, p.needs_review, p.review_status
           FROM pages p JOIN batches b ON b.batch_id=p.batch_id
           JOIN courses c ON c.course_id=b.course_id
           WHERE p.page_id=? AND c.faculty_id=?""", (page_id, user["faculty_id"])).fetchone()
    if not page:
        raise HTTPException(404, "Paper not found.")
    if page["review_status"] == "rejected":
        raise HTTPException(409, "This paper is already rejected.")
    if page["review_status"] == "verified" and not page["needs_review"]:
        raise HTTPException(409, "Only a paper awaiting review can be rejected.")

    # Rejection is final for this paper: no ledger row survives.
    conn.execute(
        """UPDATE pages SET needs_review=1, review_status='rejected',
               verified_by=NULL, verified_at=NULL WHERE page_id=?""", (page_id,))
    conn.execute("DELETE FROM results WHERE page_id=?", (page_id,))
    conn.execute(
        """UPDATE staging_assessment_buffer
           SET resolution='rejected', resolved_by=?, resolved_at=CURRENT_TIMESTAMP
           WHERE page_id=?""", (user["faculty_id"], page_id))
    audit(conn, user["faculty_id"], "PAGE_REJECTED", page["batch_id"], {
        "paper": page["sequence_index"], "reason": body.reason})
    return {"ok": True, "review_status": "rejected"}

