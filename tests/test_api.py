"""End-to-end smoke tests: sign-up -> kiosk scan -> review -> ledgers -> export -> AI assistant."""
import time

import pytest
from fastapi.testclient import TestClient

from backend.main import app

H = {"X-SmartDoc": "1"}
ROSTER = "student_number,full_name\n001,Santos Maria\n002,Cruz Juan\n003,Dela Rosa Ana\n004,Mendoza Carlo\n"


@pytest.fixture(scope="module")
def portal():
    with TestClient(app, headers=H) as c:
        yield c


def register(c, username, pin, code="BSCpE 3-A"):
    return c.post("/api/auth/register", json={
        "full_name": f"Prof {username}", "email": f"{username}@school.edu", "username": username,
        "password": "correct-horse", "pin": pin, "sections": [{"course_code": code, "course_title": "Networks"}]})


def test_blocked_without_csrf_header():
    with TestClient(app) as raw:
        assert raw.post("/api/auth/login", json={"username": "x", "password": "y"}).status_code == 403


def test_full_flow(portal):
    assert register(portal, "reyes", "123456").status_code == 201
    assert register(portal, "other", "123456").status_code == 409          # PIN already used
    me = portal.get("/api/auth/me").json()["user"]
    assert me["role"] == "admin"                                             # first account

    sections = portal.get("/api/account").json()["sections"]
    cid = sections[0]["course_id"]
    r = portal.post(f"/api/account/sections/{cid}/roster", json={"csv_text": ROSTER})
    assert r.json()["added"] == 4

    with TestClient(app, headers=H) as kiosk:
        assert kiosk.post("/api/kiosk/auth/login", json={"pin": "000000"}).status_code == 401
        assert kiosk.post("/api/kiosk/auth/login", json={"pin": "123456"}).status_code == 200
        course = kiosk.get("/api/kiosk/courses").json()["courses"][0]
        assert kiosk.post("/api/kiosk/batches", json={"course_id": course["course_id"], "assessment_type": "Quiz 1", "expected_count": 99}).status_code == 422
        batch = kiosk.post("/api/kiosk/batches", json={"course_id": course["course_id"], "assessment_type": "Quiz 1", "expected_count": 12}).json()
        bid = batch["batch_id"]
        assert kiosk.post(f"/api/kiosk/batches/{bid}/start").status_code == 200
        assert kiosk.post(f"/api/kiosk/batches/{bid}/dev-fault", json={"kind": "jam"}).status_code == 200
        state = {}
        for _ in range(200):
            state = kiosk.get(f"/api/kiosk/batches/{bid}/status").json()
            if state["state"] == "fault":
                break
            time.sleep(0.05)
        assert state["fault"] == "PAPER_JAM_ERROR"
        assert kiosk.post(f"/api/kiosk/batches/{bid}/complete").status_code == 409
        assert kiosk.post(f"/api/kiosk/batches/{bid}/resume").status_code == 200
        for _ in range(400):
            state = kiosk.get(f"/api/kiosk/batches/{bid}/status").json()
            if state["state"] == "done":
                break
            time.sleep(0.05)
        assert state["state"] == "done" and state["index"] == 12
        assert kiosk.post(f"/api/kiosk/batches/{bid}/complete").status_code == 200
        summary = kiosk.get(f"/api/kiosk/batches/{bid}/summary").json()
        assert summary["total"] == 12

    batches = portal.get("/api/portal/batches").json()["batches"]
    assert batches[0]["status"] == "completed" and batches[0]["actual_count"] == 12

    pages = portal.get(f"/api/portal/batches/{bid}/pages").json()["pages"]
    students = portal.get(f"/api/portal/courses/{course['course_id']}/students").json()["students"]
    if pages:
        p = pages[0]
        assert portal.get(p["image_url"]).status_code == 200
        ok = portal.patch(f"/api/portal/pages/{p['page_id']}", json={"student_id": students[0]["student_id"], "score": 88})
        assert ok.status_code == 200
        assert portal.patch(f"/api/portal/pages/{p['page_id']}", json={"student_id": 9999, "score": 5}).status_code == 422

    recs = portal.get("/api/portal/records", params={"course_id": course["course_id"]}).json()
    assert recs["total"] >= 1
    assert portal.get("/api/portal/tree").json()["years"][0]["courses"][0]["assessments"] == ["Quiz 1"]
    csv_resp = portal.get("/api/portal/export/csv")
    assert csv_resp.status_code == 200 and b"Section" in csv_resp.content
    assert portal.get("/api/portal/export/xlsx").content[:2] == b"PK"
    actions = {e["action"] for e in portal.get("/api/portal/audit").json()["entries"]}
    assert {"SCAN_STARTED", "SCAN_COMPLETED", "FAULT_CLEARED"} <= actions


def test_assistant_templates_and_guards(portal):
    ok = portal.post("/api/assistant/ask", json={"prompt": "Show all students in 3-A who scored below 101 in Quiz 1"})
    assert ok.status_code == 200 and ok.json()["rows"] and "SELECT" in ok.json()["sql"]
    avg = portal.post("/api/assistant/ask", json={"prompt": "What is the average score per assessment?"})
    assert avg.json()["columns"][-2:] == ["average_score", "papers"]
    assert portal.post("/api/assistant/ask", json={"prompt": "tell me a joke"}).status_code == 422

    from backend.services import nlq
    for bad in ["DELETE FROM results", "SELECT * FROM faculty", "SELECT * FROM students; DROP TABLE x",
                "SELECT * FROM main.results", "SELECT * FROM pragma_table_info('faculty')"]:
        with pytest.raises(nlq.NLQError):
            nlq.validate_sql(bad)


def test_other_instructor_cannot_see_data(portal):
    with TestClient(app, headers=H) as other:
        assert register(other, "second", "654321", "ECE 2-B").status_code == 201
        assert other.get("/api/portal/batches").json()["batches"] == []
        assert other.get("/api/portal/records").json()["total"] == 0
        assert other.get("/api/portal/export/csv").content.count(b"\n") == 1          # header only
        assert other.get("/api/portal/pages/1/image").status_code == 404
        assert other.get("/api/portal/batches/1/pages").status_code == 404
        res = other.post("/api/assistant/ask", json={"prompt": "show the top 5"})
        assert res.status_code in (200, 422) and not res.json().get("rows")
        assert other.get("/api/portal/retention").json()["can_edit"] is False
        assert other.put("/api/portal/retention", json={"days": 5}).status_code == 403
        assert other.post("/api/portal/purge").status_code == 403


def test_login_lockout_and_logout(portal):
    with TestClient(app, headers=H) as c:
        for _ in range(3):
            assert c.post("/api/auth/login", json={"username": "reyes", "password": "nope"}).status_code == 401
        locked = c.post("/api/auth/login", json={"username": "reyes", "password": "correct-horse"})
        assert locked.status_code == 429 and locked.json()["detail"]["retry_after"] > 0
    portal.post("/api/auth/logout")
    assert portal.get("/api/auth/me").status_code == 401
