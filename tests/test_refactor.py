"""Regression tests for the refactor's safety and lifecycle fixes."""
import sqlite3
import time

from backend.config import settings
from backend.security import LoginLimiter
from backend.services import hardware
from backend.services.retention import purge_old_images
from backend.services.storage import image_path


# ---------- scan images cannot escape IMAGE_DIR ----------
def test_image_path_rejects_traversal(tmp_path, monkeypatch):
    images = tmp_path / "images"
    images.mkdir()
    monkeypatch.setattr(settings, "IMAGE_DIR", images)

    assert image_path("../outside.svg") is None
    assert image_path(str(tmp_path / "outside.svg")) is None
    assert image_path("batch_1/page_1.svg") == (images / "batch_1/page_1.svg").resolve()


def test_purge_clears_the_row_but_never_deletes_outside_files(tmp_path, monkeypatch):
    images = tmp_path / "images"
    images.mkdir()
    monkeypatch.setattr(settings, "IMAGE_DIR", images)
    outside = tmp_path / "outside.svg"
    outside.write_text("keep me", encoding="utf-8")

    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript("""
        CREATE TABLE pages(page_id INTEGER PRIMARY KEY, raw_image_path TEXT, created_at TEXT);
        CREATE TABLE audit_log(log_id INTEGER PRIMARY KEY AUTOINCREMENT, faculty_id INTEGER,
                               action TEXT, batch_id INTEGER, detail_json TEXT,
                               created_at TEXT DEFAULT CURRENT_TIMESTAMP);
    """)
    conn.execute("INSERT INTO pages(raw_image_path, created_at) VALUES (?, ?)",
                 ("../outside.svg", "2000-01-01 00:00:00"))

    assert purge_old_images(conn, 1, always_log=True) == 1
    assert outside.exists()                                  # the traversal was rejected
    assert conn.execute("SELECT raw_image_path FROM pages").fetchone()[0] is None
    conn.close()


# ---------- login throttling does not grow without bound ----------
def test_login_limiter_prunes_stale_entries():
    limiter = LoginLimiter()
    limiter.fail("stale")
    limiter.fail("recent")
    stale_at = time.time() - LoginLimiter._FAILURE_TTL - 10
    limiter._fails["stale"] = (1, 0.0, stale_at)
    limiter._last_sweep = 0.0

    limiter._sweep(time.time())

    assert "stale" not in limiter._fails
    assert "recent" in limiter._fails


# ---------- finished hardware runs release their task reference ----------
def test_hardware_forget_releases_finished_run():
    batch_id = 999_999
    run = hardware.Run(batch_id, 1)
    run.state = "done"
    hardware._runs[batch_id] = run
    hardware._tasks[batch_id] = object()

    hardware.forget(batch_id)

    assert batch_id not in hardware._runs
    assert batch_id not in hardware._tasks
