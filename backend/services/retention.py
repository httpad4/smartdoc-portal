"""Data-retention purge: removes old scan images, keeps the structured results."""
import sqlite3

from ..config import settings
from ..deps import audit
from .storage import image_path


def get_days(conn: sqlite3.Connection) -> int:
    row = conn.execute("SELECT value FROM settings WHERE key='retention_days'").fetchone()
    return int(row["value"]) if row else settings.DEFAULT_RETENTION_DAYS


def purge_old_images(conn: sqlite3.Connection, days: int, actor_id: int | None = None,
                     always_log: bool = False) -> int:
    rows = conn.execute(
        """SELECT page_id, raw_image_path FROM pages
           WHERE raw_image_path IS NOT NULL AND created_at < datetime('now', ?)""",
        (f"-{int(days)} days",)).fetchall()
    for row in rows:
        path = image_path(row["raw_image_path"])
        if path and path.is_file():
            path.unlink(missing_ok=True)
        conn.execute("UPDATE pages SET raw_image_path=NULL WHERE page_id=?", (row["page_id"],))
    if rows or always_log:
        audit(conn, actor_id, "DATA_PURGED", detail={"images": len(rows), "older_than_days": days})
    return len(rows)
