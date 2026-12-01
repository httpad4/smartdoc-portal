"""Activity log, data-retention settings and manual purge."""
import json
import sqlite3

from fastapi import APIRouter, Depends

from ...db import DB
from ...deps import admin_user, audit, portal_user
from ...schemas import RetentionIn
from ...services import retention

router = APIRouter()


def _describe(action: str, raw: str | None) -> str:
    if not raw:
        return ""
    try:
        detail = json.loads(raw)
    except (TypeError, ValueError):
        return ""
    if not isinstance(detail, dict):
        return ""
    if action == "PAGE_VERIFIED":
        before, after = detail.get("before", {}), detail.get("after", {})
        return (f"Paper {detail.get('paper')}: student {before.get('student_id') or 'unmatched'}, "
                f"{before.get('score')} → student {after.get('student_id')}, {after.get('score')}")
    if action == "PAGE_REJECTED":
        reason = detail.get("reason") or ""
        return f"Paper {detail.get('paper')} rejected" + (f": {reason}" if reason else "")
    if action == "SCAN_COMPLETED":
        return f"{detail.get('papers')} papers, {detail.get('flagged')} flagged"
    if action == "DATA_PURGED":
        return f"{detail.get('images')} images older than {detail.get('older_than_days')} days"
    return ", ".join(f"{k}: {v}" for k, v in detail.items())


@router.get("/audit")
def audit_log(date_from: str | None = None, date_to: str | None = None, user: dict = Depends(portal_user),
              conn: sqlite3.Connection = DB):
    where, params = ["1=1"], []
    if user["role"] != "admin":
        where.append("""(a.faculty_id=? OR a.batch_id IN (SELECT b.batch_id FROM batches b
                        JOIN courses c ON c.course_id=b.course_id WHERE c.faculty_id=?))""")
        params += [user["faculty_id"], user["faculty_id"]]
    if date_from:
        where.append("a.created_at >= ?"); params.append(date_from)
    if date_to:
        where.append("a.created_at < date(?, '+1 day')"); params.append(date_to)
    rows = conn.execute(
        f"""SELECT a.log_id, a.created_at, a.action, a.batch_id, a.detail_json, f.full_name AS actor
            FROM audit_log a LEFT JOIN faculty f ON f.faculty_id=a.faculty_id
            WHERE {' AND '.join(where)} ORDER BY a.log_id DESC LIMIT 200""", params).fetchall()
    return {"entries": [{"created_at": r["created_at"], "action": r["action"], "batch_id": r["batch_id"],
                         "actor": r["actor"] or "System", "detail": _describe(r["action"], r["detail_json"])}
                        for r in rows]}


@router.get("/retention")
def get_retention(user: dict = Depends(portal_user), conn: sqlite3.Connection = DB):
    return {"days": retention.get_days(conn), "can_edit": user["role"] == "admin"}


@router.put("/retention")
def set_retention(body: RetentionIn, user: dict = Depends(admin_user), conn: sqlite3.Connection = DB):
    conn.execute("INSERT INTO settings(key, value) VALUES ('retention_days', ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                 (str(body.days),))
    audit(conn, user["faculty_id"], "RETENTION_CHANGED", detail={"days": body.days})
    return {"days": body.days}


@router.post("/purge")
def purge_now(user: dict = Depends(admin_user), conn: sqlite3.Connection = DB):
    count = retention.purge_old_images(conn, retention.get_days(conn), user["faculty_id"], always_log=True)
    return {"purged": count}
