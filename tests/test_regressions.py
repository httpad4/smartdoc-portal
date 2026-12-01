"""Regression tests for issues found during the code review.

These are written to fail against the pre-fix code and pass after the fixes.
"""
import os
import re
import time

import pytest
from fastapi.testclient import TestClient

from backend import config
from backend.db import connect
from backend.main import app
from backend.routers import portal as portal_router
from backend.services import nlq

H = {"X-SmartDoc": "1"}
ROSTER = "Student Number,Full Name\n001,Santos Maria\n002,Cruz Juan\n003,Dela Rosa Ana\n"


def register(c, username, pin, code="REG 1-A", full_name=None):
    return c.post("/api/auth/register", json={
        "full_name": full_name or f"Prof {username}", "email": f"{username}@school.edu",
        "username": username, "password": "correct-horse", "pin": pin,
        "sections": [{"course_code": code, "course_title": "Networks"}]})


@pytest.fixture(scope="module")
def portal():
    with TestClient(app, headers=H) as c:
        assert register(c, "regprof", "246813").status_code == 201
        cid = c.get("/api/account").json()["sections"][0]["course_id"]
        assert c.post(f"/api/account/sections/{cid}/roster",
                      json={"csv_text": ROSTER}).json()["added"] == 3
        yield c


@pytest.fixture(scope="module")
def scanned(portal):
    """Scan one batch through the kiosk and return ids. Pages always get an image."""
    with TestClient(app, headers=H) as k:
        assert k.post("/api/kiosk/auth/login", json={"pin": "246813"}).status_code == 200
        course = k.get("/api/kiosk/courses").json()["courses"][0]
        batch = k.post("/api/kiosk/batches", json={"course_id": course["course_id"],
                        "assessment_type": "Quiz 1", "expected_count": 4}).json()
        bid = batch["batch_id"]
        assert k.post(f"/api/kiosk/batches/{bid}/start").status_code == 200
        for _ in range(400):
            state = k.get(f"/api/kiosk/batches/{bid}/status").json()
            if state["state"] == "done":
                break
            time.sleep(0.05)
        assert state["state"] == "done"
        assert k.post(f"/api/kiosk/batches/{bid}/complete").status_code == 200
        return {"batch_id": bid, "course_id": course["course_id"]}


# ---------- 1. scan images keep their own cache policy ----------
def test_scan_image_allows_private_caching(scanned, portal):
    pages = portal.get(f"/api/portal/batches/{scanned['batch_id']}/pages",
                       params={"needs_review": "false"}).json()["pages"]
    images = [p for p in pages if p["image_url"]]
    assert images, "a scanned batch should have pages with images"
    res = portal.get(images[0]["image_url"])
    assert res.status_code == 200
    assert "max-age=300" in (res.headers.get("cache-control") or "")


def test_api_responses_are_not_cached(portal):
    assert portal.get("/api/portal/batches").headers.get("cache-control") == "no-store"


# ---------- 2 + 3. assistant SQL validation ----------
@pytest.mark.parametrize("sql", [
    "SELECT hex(1) FROM students",
    "SELECT random() FROM students",
    "SELECT unicode(1) FROM students",
])
def test_assistant_rejects_non_whitelisted_functions(sql):
    with pytest.raises(nlq.NLQError):
        nlq.validate_sql(sql)


def test_assistant_allows_aggregate_functions():
    sql = nlq.validate_sql("SELECT ROUND(AVG(score), 1) AS average_score, COUNT(*) AS papers FROM results")
    assert "AVG" in sql.upper() and "COUNT" in sql.upper()


def test_assistant_rejects_stacked_statements():
    with pytest.raises(nlq.NLQError):
        nlq.validate_sql("SELECT * FROM students; DROP TABLE students")


def test_assistant_handles_special_characters_in_section_code(portal):
    assert register(portal, "regprof4", "246814", code="CS 1;2").status_code == 201
    res = portal.post("/api/assistant/ask", json={"prompt": "show students below 60 in CS 1;2"})
    assert res.status_code == 200, res.text
    assert ";2" in res.json()["sql"]


# ---------- 4. roster import header detection ----------
def test_roster_import_skips_wide_header(portal):
    sections = portal.post("/api/account/sections",
                           json={"course_code": "REG 2-A", "course_title": "X"}).json()["sections"]
    cid = next(s["course_id"] for s in sections if s["course_code"] == "REG 2-A")
    res = portal.post(f"/api/account/sections/{cid}/roster",
                      json={"csv_text": "No,Name,Section\n9,New Student,Z\n"})
    assert res.json()["added"] == 1
    students = portal.get(f"/api/portal/courses/{cid}/students").json()["students"]
    assert [s["full_name"] for s in students] == ["New Student"]


# ---------- 5. case-variant sections on registration ----------
def test_register_dedupes_case_variant_sections():
    with TestClient(app, headers=H) as c:
        res = c.post("/api/auth/register", json={
            "full_name": "Prof Dup", "email": "dup@school.edu", "username": "regprof2",
            "password": "correct-horse", "pin": "246815",
            "sections": [{"course_code": "DUP 1", "course_title": "A"},
                         {"course_code": "dup 1", "course_title": "B"}]})
        assert res.status_code == 201
        codes = [s["course_code"] for s in c.get("/api/account").json()["sections"]]
        assert codes == ["DUP 1"]


# ---------- 15. blank values ----------
def test_whitespace_only_section_code_is_rejected(portal):
    assert portal.post("/api/account/sections",
                       json={"course_code": "   ", "course_title": ""}).status_code == 422


def test_whitespace_only_full_name_is_rejected():
    with TestClient(app, headers=H) as c:
        res = c.post("/api/auth/register", json={
            "full_name": "   ", "email": "blank@school.edu", "username": "regprofblank",
            "password": "correct-horse", "pin": "246816",
            "sections": [{"course_code": "BLANK 1", "course_title": ""}]})
        assert res.status_code == 422


# ---------- audit trail for sections ----------
def test_section_changes_are_audited(portal):
    sections = portal.post("/api/account/sections",
                           json={"course_code": "AUD 1", "course_title": ""}).json()["sections"]
    cid = next(s["course_id"] for s in sections if s["course_code"] == "AUD 1")
    portal.delete(f"/api/account/sections/{cid}")
    actions = [e["action"] for e in portal.get("/api/portal/audit").json()["entries"]]
    assert "SECTION_ADDED" in actions and "SECTION_REMOVED" in actions


# ---------- create batch returns trimmed assessment ----------
def test_create_batch_returns_stripped_assessment(portal):
    with TestClient(app, headers=H) as k:
        k.post("/api/kiosk/auth/login", json={"pin": "246813"})
        course = k.get("/api/kiosk/courses").json()["courses"][0]
        batch = k.post("/api/kiosk/batches", json={"course_id": course["course_id"],
                       "assessment_type": "  Quiz 9  ", "expected_count": 1}).json()
        assert batch["assessment_type"] == "Quiz 9"


# ---------- 10. timestamp parsing ----------
def test_academic_year_parses_sqlite_timestamp():
    assert portal_router._academic_year("2026-09-28 09:14:00") == "2026\u20132027"
    assert portal_router._academic_year("2026-02-01 00:00:00") == "2025\u20132026"


# ---------- 7. .env loading ----------
def test_env_file_loader(tmp_path, monkeypatch):
    key = "SMARTDOC_TEST_ENV_KEY"
    monkeypatch.delenv(key, raising=False)
    env = tmp_path / ".env"
    env.write_text(f"{key}=hello\n", encoding="utf-8")
    assert config.load_env_file(env) is True
    assert os.environ.get(key) == "hello"


# ---------- 9. assistant falls back when the model is unreachable ----------
def test_llm_failure_falls_back_to_templates(portal, monkeypatch):
    monkeypatch.setattr(config.settings, "ANTHROPIC_API_KEY", "test-key")

    def boom(prompt):
        raise nlq.NLQError("AI model is not reachable right now.")

    monkeypatch.setattr(nlq, "_llm_sql", boom)
    res = portal.post("/api/assistant/ask", json={"prompt": "What is the average score per assessment?"})
    assert res.status_code == 200
    assert res.json()["source"] == "template"


# ---------- 11. score scale is consistent ----------
def test_verify_score_model_rejects_above_100():
    from pydantic import ValidationError
    from backend.routers.portal import VerifyIn
    with pytest.raises(ValidationError):
        VerifyIn(student_id=1, score=150)


# ---------- records query helpers ----------
def test_records_helper_keeps_zero_course_id_and_escapes_like():
    where, params = portal_router._records_where({"faculty_id": 1}, 0, None, None)
    assert "c.course_id=?" in where and 0 in params
    assert portal_router._like("50%_x") == "%50\\%\\_x%"


# ---------- remember me ----------
def _login_cookie_max_age(client, password="correct-horse", **extra):
    res = client.post("/api/auth/login", json={"username": "regprof", "password": password, **extra})
    assert res.status_code == 200, res.text
    match = re.search(r"Max-Age=(\d+)", res.headers.get("set-cookie", ""))
    return int(match.group(1)) if match else None


def test_remember_me_extends_the_portal_session(portal):
    with TestClient(app, headers=H) as c:
        short = _login_cookie_max_age(c)
        checked = _login_cookie_max_age(c, remember=True)
    assert short == int(config.settings.PORTAL_SESSION_HOURS * 3600)
    assert checked == config.settings.PORTAL_REMEMBER_DAYS * 86400
    assert checked > short


def test_make_token_accepts_a_ttl_override():
    from datetime import timedelta

    from backend.security import make_token
    _, seven_days = make_token(1, "portal", timedelta(days=7))
    assert seven_days == 7 * 86400
    _, default_age = make_token(1, "portal")
    assert default_age == int(config.settings.PORTAL_SESSION_HOURS * 3600)


# ---------- password reset ----------
def _restore_password(client):
    res = client.post("/api/auth/reset/pin",
                      json={"username": "regprof", "pin": "246813", "new_password": "correct-horse"})
    assert res.status_code == 200, res.text


def test_reset_with_kiosk_pin_changes_the_password(portal):
    with TestClient(app, headers=H) as c:
        wrong = c.post("/api/auth/reset/pin", json={"username": "regprof", "pin": "000000",
                                                    "new_password": "brand-new-pass"})
        assert wrong.status_code == 401
        good = c.post("/api/auth/reset/pin", json={"username": "regprof", "pin": "246813",
                                                   "new_password": "brand-new-pass"})
        assert good.status_code == 200
        assert c.post("/api/auth/login", json={"username": "regprof", "password": "brand-new-pass"}).status_code == 200
        assert c.post("/api/auth/login", json={"username": "regprof", "password": "correct-horse"}).status_code == 401
    _restore_password(portal)


def test_reset_links_are_hashed_before_they_are_stored():
    from backend.security import hash_token, new_reset_token
    raw, digest = new_reset_token()
    assert raw != digest and digest == hash_token(raw) and len(digest) == 64


def test_email_reset_is_off_until_smtp_is_configured(monkeypatch):
    monkeypatch.setattr(config.Settings, "SMTP_HOST", "")
    with TestClient(app, headers=H) as c:
        assert c.get("/api/auth/config").json()["email_reset"] is False
        assert c.post("/api/auth/reset/request", json={"identifier": "regprof"}).status_code == 503


def test_email_reset_sends_a_single_use_link(portal, monkeypatch):
    sent = []
    monkeypatch.setattr("backend.routers.auth.email_service.send_mail",
                        lambda to, subject, text: sent.append({"to": to, "subject": subject, "text": text}))
    monkeypatch.setattr(config.Settings, "SMTP_HOST", "localhost")

    with TestClient(app, headers=H) as c:
        assert c.get("/api/auth/config").json()["email_reset"] is True
        # an unknown account is indistinguishable from a real one
        assert c.post("/api/auth/reset/request", json={"identifier": "nobody@school.edu"}).status_code == 200
        assert sent == []
        assert c.post("/api/auth/reset/request", json={"identifier": "regprof@school.edu"}).status_code == 200
        assert len(sent) == 1 and sent[0]["to"] == "regprof@school.edu"

        token = re.search(r"token=([\w-]+)", sent[0]["text"]).group(1)
        assert c.post("/api/auth/reset/confirm",
                      json={"token": token, "new_password": "via-email-pass"}).status_code == 200
        assert c.post("/api/auth/login", json={"username": "regprof", "password": "via-email-pass"}).status_code == 200
        # the link cannot be replayed
        assert c.post("/api/auth/reset/confirm",
                      json={"token": token, "new_password": "another-pass"}).status_code == 400
    _restore_password(portal)


def test_instructors_cannot_manage_accounts_but_administrators_can(portal):
    with TestClient(app, headers=H) as victim:
        assert register(victim, "victim1", "864209").status_code == 201
        assert victim.get("/api/portal/instructors").status_code == 403     # instructors cannot manage accounts

    with TestClient(app, headers=H) as admin:
        assert register(admin, "adminx", "864210").status_code == 201
        with connect() as conn:                                             # promote it to administrator
            conn.execute("UPDATE faculty SET role='admin' WHERE username='adminx'")

        instructors = admin.get("/api/portal/instructors").json()["instructors"]
        mine = next(i for i in instructors if i["username"] == "adminx")
        assert admin.post(f"/api/portal/instructors/{mine['faculty_id']}/reset").status_code == 400
        target = next(i for i in instructors if i["username"] == "victim1")
        fresh = admin.post(f"/api/portal/instructors/{target['faculty_id']}/reset")
        assert fresh.status_code == 200
        temporary = fresh.json()["password"]
        assert len(temporary) >= 8

    with TestClient(app, headers=H) as c:
        assert c.post("/api/auth/login", json={"username": "victim1", "password": temporary}).status_code == 200
        assert c.post("/api/auth/login", json={"username": "victim1", "password": "correct-horse"}).status_code == 401
