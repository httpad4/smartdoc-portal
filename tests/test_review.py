"""FR-18/FR-19 review tests: reason codes, candidates, accept, reject, isolation."""
import json

import pytest
from fastapi.testclient import TestClient

from backend.db import connect
from backend.main import app

H = {"X-SmartDoc": "1"}
ROSTER = ("student_number,full_name\n"
          "001,Maria Santos\n002,Juan Cruz\n003,Ana Dela Rosa\n004,Carlo Mendoza\n")


def register(client, username, pin, code="BSCpE 3-A"):
    return client.post("/api/auth/register", json={
        "full_name": f"Prof {username}", "email": f"{username}@school.edu",
        "username": username, "password": "correct-horse", "pin": pin,
        "sections": [{"course_code": code, "course_title": "Networks"}]})


@pytest.fixture(scope="module")
def portal():
    with TestClient(app, headers=H) as client:
        assert register(client, "reviewprof", "111111").status_code == 201
        course_id = client.get("/api/account").json()["sections"][0]["course_id"]
        added = client.post(f"/api/account/sections/{course_id}/roster",
                            json={"csv_text": ROSTER}).json()["added"]
        assert added == 4
        yield {"client": client, "course_id": course_id}


def _seed_page(course_id, *, ocr_name="Maria Santoz", score=78, needs_review=1,
               reason_code="LOW_CONFIDENCE", validation_outcome="needs_review",
               student_id=None):
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO batches(course_id, assessment_type, expected_count, actual_count, status) "
            "VALUES (?,?,?,?,?)", (course_id, "Quiz 1", 1, 1, "completed"))
        batch_id = cur.lastrowid
        raw = json.dumps({
            "name": {"text": ocr_name, "confidence": 0.72},
            "score": {"text": str(score), "confidence": 0.91},
        })
        cur = conn.execute(
            """INSERT INTO pages(batch_id, sequence_index, ocr_confidence, ocr_raw_json,
                                 student_id, score, needs_review)
               VALUES (?,?,?,?,?,?,?)""",
            (batch_id, 1, 0.72, raw, student_id, score, needs_review))
        page_id = cur.lastrowid
        conn.execute(
            """INSERT INTO staging_assessment_buffer
                   (page_id, batch_id, student_token, payload_json, outcome, reason_code, reason_detail)
               VALUES (?,?,?,?,?,?,?)""",
            (page_id, batch_id, "psn_review_test",
             json.dumps({"student_token": "psn_review_test", "score": score,
                         "paper_classification": "Quiz 1"}),
             "needs_review", reason_code, "detail for review"))
        conn.execute(
            """INSERT INTO validation_runs
                   (page_id, attempt_no, agent_version, request_hash, outcome,
                    reason_code, reason_detail)
               VALUES (?,?,?,?,?,?,?)""",
            (page_id, 1, "test-model", "hash", validation_outcome,
             reason_code, "validation detail"))
    return batch_id, page_id


def _student_id(client, course_id, name="Maria Santos"):
    roster = client.get(f"/api/portal/courses/{course_id}/students").json()["students"]
    return next(s["student_id"] for s in roster if s["full_name"] == name)


def test_review_queue_exposes_reason_confidence_and_candidates(portal):
    client, course_id = portal["client"], portal["course_id"]
    batch_id, page_id = _seed_page(course_id)

    body = client.get(f"/api/portal/batches/{batch_id}/pages").json()
    assert body["expected_count"] == 1
    page = body["pages"][0]
    assert page["page_id"] == page_id
    assert page["staging"]["reason_code"] == "LOW_CONFIDENCE"
    assert page["validation"]["outcome"] == "needs_review"
    assert page["field_confidence"] == {"name": 0.72, "score": 0.91}
    assert page["candidates"][0]["full_name"] == "Maria Santos"
    assert page["candidates"][0]["match_score"] >= 0.85


def test_reject_removes_the_page_from_the_queue_and_writes_no_result(portal):
    client, course_id = portal["client"], portal["course_id"]
    batch_id, page_id = _seed_page(course_id)

    response = client.post(f"/api/portal/pages/{page_id}/reject",
                           json={"reason": "Unreadable handwriting"})
    assert response.status_code == 200
    assert response.json()["review_status"] == "rejected"

    with connect() as conn:
        page = conn.execute("SELECT * FROM pages WHERE page_id=?", (page_id,)).fetchone()
        staging = conn.execute(
            "SELECT * FROM staging_assessment_buffer WHERE page_id=?", (page_id,)).fetchone()
        results = conn.execute("SELECT * FROM results WHERE page_id=?", (page_id,)).fetchall()
    assert page["review_status"] == "rejected"
    assert page["needs_review"] == 1
    assert results == []
    assert staging["resolution"] == "rejected"
    assert staging["resolved_by"] == client.get("/api/auth/me").json()["user"]["faculty_id"]
    assert staging["resolved_at"]

    assert client.get(f"/api/portal/batches/{batch_id}/pages").json()["pages"] == []
    batch = next(b for b in client.get("/api/portal/batches").json()["batches"]
                 if b["batch_id"] == batch_id)
    assert batch["flagged"] == 0 and batch["rejected"] == 1
    actions = {entry["action"] for entry in client.get("/api/portal/audit").json()["entries"]}
    assert "PAGE_REJECTED" in actions


def test_rejected_page_cannot_be_written_to_the_ledger(portal):
    client, course_id = portal["client"], portal["course_id"]
    _, page_id = _seed_page(course_id)
    student_id = _student_id(client, course_id)

    assert client.post(f"/api/portal/pages/{page_id}/reject",
                       json={"reason": "Rejected"}).status_code == 200
    response = client.patch(f"/api/portal/pages/{page_id}",
                            json={"student_id": student_id, "score": 91})
    assert response.status_code == 409

    with connect() as conn:
        assert conn.execute("SELECT * FROM results WHERE page_id=?", (page_id,)).fetchall() == []


def test_accept_writes_the_ledger_and_resolves_staging(portal):
    client, course_id = portal["client"], portal["course_id"]
    batch_id, page_id = _seed_page(course_id)
    student_id = _student_id(client, course_id)

    response = client.patch(f"/api/portal/pages/{page_id}",
                            json={"student_id": student_id, "score": 91})
    assert response.status_code == 200

    with connect() as conn:
        page = conn.execute("SELECT * FROM pages WHERE page_id=?", (page_id,)).fetchone()
        staging = conn.execute(
            "SELECT * FROM staging_assessment_buffer WHERE page_id=?", (page_id,)).fetchone()
        result = conn.execute("SELECT * FROM results WHERE page_id=?", (page_id,)).fetchone()
    assert page["review_status"] == "verified"
    assert page["needs_review"] == 0
    assert page["verified_by"] == client.get("/api/auth/me").json()["user"]["faculty_id"]
    assert staging["resolution"] == "accepted" and staging["resolved_by"]
    assert result["score"] == 91 and result["student_id"] == student_id

    batch = next(b for b in client.get("/api/portal/batches").json()["batches"]
                 if b["batch_id"] == batch_id)
    assert batch["flagged"] == 0


def test_a_verified_page_cannot_be_rejected(portal):
    client, course_id = portal["client"], portal["course_id"]
    _, page_id = _seed_page(course_id)
    student_id = _student_id(client, course_id)
    assert client.patch(f"/api/portal/pages/{page_id}",
                        json={"student_id": student_id, "score": 90}).status_code == 200

    assert client.post(f"/api/portal/pages/{page_id}/reject",
                       json={"reason": "Too late"}).status_code == 409


def test_reject_validates_input_and_ownership(portal):
    client, course_id = portal["client"], portal["course_id"]
    _, page_id = _seed_page(course_id)

    assert client.post(f"/api/portal/pages/{page_id}/reject",
                       json={"reason": "x" * 201}).status_code == 422
    assert client.post("/api/portal/pages/999999/reject", json={}).status_code == 404

    with TestClient(app, headers=H) as other:
        assert register(other, "reviewother", "222222", "ECE 2-B").status_code == 201
        assert other.post(f"/api/portal/pages/{page_id}/reject",
                          json={"reason": "not mine"}).status_code == 404
        assert other.get(f"/api/portal/batches/{_seed_page(course_id)[0]}/pages").status_code == 404
