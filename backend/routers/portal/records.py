"""Class ledgers: browsing, searching, paging and exporting verified scores."""
import csv
import io
import sqlite3
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

from ...db import DB
from ...deps import audit, portal_user

router = APIRouter()


def _academic_year(ts: str) -> str:
    # SQLite stores "YYYY-MM-DD HH:MM:SS"; older Pythons need the space turned into "T".
    dt = datetime.fromisoformat(str(ts).strip().replace(" ", "T", 1))
    start = dt.year if dt.month >= 8 else dt.year - 1
    return f"{start}–{start + 1}"


@router.get("/tree")
def tree(user: dict = Depends(portal_user), conn: sqlite3.Connection = DB):
    rows = conn.execute(
        """SELECT DISTINCT c.course_id, c.course_code, c.course_title, b.assessment_type, b.started_at
           FROM batches b JOIN courses c ON c.course_id=b.course_id WHERE c.faculty_id=?
           ORDER BY b.started_at DESC""", (user["faculty_id"],)).fetchall()
    years: dict[str, dict[int, dict]] = {}
    for r in rows:
        course = years.setdefault(_academic_year(r["started_at"]), {}).setdefault(
            r["course_id"], {"course_id": r["course_id"], "course_code": r["course_code"],
                             "course_title": r["course_title"], "assessments": []})
        if r["assessment_type"] not in course["assessments"]:
            course["assessments"].append(r["assessment_type"])
    return {"years": [{"label": y, "courses": list(c.values())} for y, c in sorted(years.items(), reverse=True)]}


def _like(value: str) -> str:
    """A LIKE pattern for a substring search, with wildcards escaped."""
    escaped = value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def _records_where(user: dict, course_id: int | None, assessment: str | None, q: str | None):
    where, params = ["c.faculty_id=?"], [user["faculty_id"]]
    if course_id is not None:
        where.append("c.course_id=?"); params.append(course_id)
    if assessment:
        where.append("b.assessment_type=?"); params.append(assessment)
    if q:
        where.append("s.full_name LIKE ? ESCAPE '\\'"); params.append(_like(q))
    return " AND ".join(where), params


_RECORDS_FROM = """FROM results r JOIN students s ON s.student_id=r.student_id
                   JOIN batches b ON b.batch_id=r.batch_id JOIN courses c ON c.course_id=b.course_id"""


@router.get("/records")
def records(course_id: int | None = None, assessment_type: str | None = None, q: str | None = None,
            page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=100),
            user: dict = Depends(portal_user), conn: sqlite3.Connection = DB):
    where, params = _records_where(user, course_id, assessment_type, q)
    total = conn.execute(f"SELECT COUNT(*) {_RECORDS_FROM} WHERE {where}", params).fetchone()[0]
    rows = conn.execute(
        f"""SELECT s.full_name, s.student_number, r.score, r.max_score, r.date_recorded,
                   b.assessment_type, c.course_code {_RECORDS_FROM} WHERE {where}
            ORDER BY s.full_name LIMIT ? OFFSET ?""", [*params, page_size, (page - 1) * page_size]).fetchall()
    return {"total": total, "page": page, "page_size": page_size, "records": [dict(r) for r in rows]}


def _safe(value):
    """Stop spreadsheet formula injection from student names."""
    return "'" + value if isinstance(value, str) and value[:1] in "=+-@" else value


@router.get("/export/{fmt}")
def export(fmt: str, course_id: int | None = None, assessment_type: str | None = None,
           q: str | None = None, user: dict = Depends(portal_user), conn: sqlite3.Connection = DB):
    if fmt not in ("csv", "xlsx"):
        raise HTTPException(404, "Unknown format.")
    where, params = _records_where(user, course_id, assessment_type, q)
    rows = conn.execute(
        f"""SELECT c.course_code, b.assessment_type, s.student_number, s.full_name, r.score, r.max_score, r.date_recorded
            {_RECORDS_FROM} WHERE {where} ORDER BY c.course_code, b.assessment_type, s.full_name""", params).fetchall()
    header = ["Section", "Assessment", "Student number", "Student", "Score", "Out of", "Date recorded (UTC)"]
    data = [[_safe(v) for v in r] for r in rows]
    audit(conn, user["faculty_id"], "EXPORT", detail={"format": fmt, "rows": len(data)})
    if fmt == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(header); writer.writerows(data)
        return Response(buf.getvalue().encode("utf-8-sig"), media_type="text/csv",
                        headers={"Content-Disposition": 'attachment; filename="smartdoc-records.csv"'})
    wb = Workbook()
    ws = wb.active
    ws.title = "Class record"
    ws.append(header)
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1B3A6B")
    for row in data:
        ws.append(row)
    for col in ws.columns:
        ws.column_dimensions[col[0].column_letter].width = min(40, max(len(str(c.value or "")) for c in col) + 3)
    out = io.BytesIO()
    wb.save(out)
    return Response(out.getvalue(), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": 'attachment; filename="smartdoc-records.xlsx"'})
