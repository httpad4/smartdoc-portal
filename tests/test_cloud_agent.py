"""FR-17 tests: cloud validation client, PII boundary, and quarantine routing."""
import json

import httpx
import pytest

from backend.config import settings
from backend.db import connect, init_db
from backend.services import cloud_agent, pipeline

VALID_TOKEN = "psn_unit_test_token"


def _payload(**overrides) -> dict:
    payload = {
        "student_token": VALID_TOKEN,
        "program": "BSCpE",
        "year_block": "3-A",
        "submission_date": "2026-11-09",
        "score": 80,
        "paper_classification": "Quiz 1",
    }
    payload.update(overrides)
    return payload


def _model_output(**overrides) -> dict:
    output = {
        "verified_score": 88,
        "assessment_activity_type": "Quiz 1",
        "score_confidence": 0.95,
        "classification_confidence": 0.92,
        "outcome": "pass",
        "reason": "",
    }
    output.update(overrides)
    return output


class _Response:
    def __init__(self, data):
        self._data = data

    def raise_for_status(self) -> None:
        return None

    def json(self):
        return self._data


def _openai_response(output: dict) -> dict:
    return {"choices": [{"message": {"content": json.dumps(output)}}]}


@pytest.fixture
def configured(monkeypatch):
    monkeypatch.setattr(settings, "CLOUD_AGENT_ENABLED", True)
    monkeypatch.setattr(settings, "CLOUD_AGENT_URL", "https://cloud.example/v1/chat/completions")
    monkeypatch.setattr(settings, "CLOUD_AGENT_API_KEY", "test-key")
    monkeypatch.setattr(settings, "CLOUD_AGENT_SCHEMA_RETRIES", 1)
    monkeypatch.setattr(settings, "CLOUD_AGENT_CONFIDENCE_THRESHOLD", 0.80)
    return settings


# ---------- unit: outbound payload and response schema ----------
def test_successful_validation_parses_strict_schema(configured, monkeypatch):
    calls = []

    def fake_post(url, json=None, headers=None, timeout=None):
        calls.append(json)
        return _Response(_openai_response(_model_output()))

    monkeypatch.setattr(cloud_agent.httpx, "post", fake_post)

    result = cloud_agent.validate_assessment(_payload())

    assert isinstance(result, cloud_agent.CloudAssessment)
    assert result.verified_score == 88
    assert result.assessment_activity_type == "Quiz 1"
    assert result.score_confidence == 0.95
    assert result.classification_confidence == 0.92
    assert len(calls) == 1
    body = json.dumps(calls[0])
    assert VALID_TOKEN in body
    assert "Maria" not in body and "Santos" not in body
    assert "2024-00123" not in body
    assert calls[0]["messages"][1]["content"].startswith("{")


def test_raw_identity_fields_are_rejected_before_any_http_call(configured, monkeypatch):
    def should_not_run(*args, **kwargs):
        raise AssertionError("HTTP must not be called for a raw PII payload")

    monkeypatch.setattr(cloud_agent.httpx, "post", should_not_run)

    with pytest.raises(cloud_agent.CloudPayloadError):
        cloud_agent.validate_assessment(_payload(student_name="Maria Santos"))
    with pytest.raises(cloud_agent.CloudPayloadError):
        cloud_agent.validate_assessment(_payload(student_number="2024-00123"))
    with pytest.raises(cloud_agent.CloudPayloadError):
        cloud_agent.validate_assessment(_payload(ocr_raw_json="Name: Maria Santos"))


def test_schema_failure_is_retried_with_a_repair_hint(configured, monkeypatch):
    replies = [
        _Response({"choices": [{"message": {"content": "not-json"}}]}),
        _Response(_openai_response(_model_output())),
    ]
    calls = []

    def fake_post(url, json=None, headers=None, timeout=None):
        calls.append(json)
        return replies.pop(0)

    monkeypatch.setattr(cloud_agent.httpx, "post", fake_post)

    result = cloud_agent.validate_assessment(_payload())

    assert result.verified_score == 88
    assert len(calls) == 2
    assert "previous response was invalid" in calls[1]["messages"][1]["content"]


def test_schema_failure_after_retries_raises_cloud_schema_error(configured, monkeypatch):
    calls = []

    def fake_post(url, json=None, headers=None, timeout=None):
        calls.append(json)
        return _Response({"choices": [{"message": {"content": '{"verified_score": 400}'}}]})

    monkeypatch.setattr(cloud_agent.httpx, "post", fake_post)

    with pytest.raises(cloud_agent.CloudSchemaError):
        cloud_agent.validate_assessment(_payload())
    assert len(calls) == 2


def test_network_timeout_raises_cloud_unavailable(configured, monkeypatch):
    def fake_post(*args, **kwargs):
        raise httpx.TimeoutException("timed out")

    monkeypatch.setattr(cloud_agent.httpx, "post", fake_post)

    with pytest.raises(cloud_agent.CloudUnavailable):
        cloud_agent.validate_assessment(_payload())


def test_missing_configuration_fails_closed(monkeypatch):
    monkeypatch.setattr(settings, "CLOUD_AGENT_ENABLED", True)
    monkeypatch.setattr(settings, "CLOUD_AGENT_URL", "")

    with pytest.raises(cloud_agent.CloudConfigError):
        cloud_agent.validate_assessment(_payload())


def test_low_confidence_and_classification_mismatch_are_quarantined(configured):
    low = cloud_agent.CloudAssessment(
        verified_score=80, assessment_activity_type="Quiz 1",
        score_confidence=0.72, classification_confidence=0.95)
    assert cloud_agent.decision(low) == ("needs_review", "LOW_CONFIDENCE")

    mismatch = cloud_agent.CloudAssessment(
        verified_score=80, assessment_activity_type="Major Exam 1",
        score_confidence=0.95, classification_confidence=0.95)
    assert cloud_agent.decision(mismatch, expected_classification="Quiz 1") == (
        "needs_review", "CLASSIFICATION_MISMATCH")


def test_anthropic_style_response_is_accepted(configured, monkeypatch):
    output = _model_output(verified_score=77)
    response = {"content": [{"type": "text", "text": json.dumps(output)}]}
    monkeypatch.setattr(cloud_agent.httpx, "post",
                        lambda *a, **k: _Response(response))

    assert cloud_agent.validate_assessment(_payload()).verified_score == 77


# ---------- integration: pipeline -> cloud -> ledger/staging ----------
def _seed_scan_database(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DB_PATH", tmp_path / "scan.db")
    monkeypatch.setattr(settings, "IMAGE_DIR", tmp_path / "images")
    init_db()
    with connect() as conn:
        conn.execute(
            """INSERT INTO faculty(username, full_name, password_hash, pin_hash, pin_lookup)
               VALUES ('prof','Prof','x','x','lookup')""")
        faculty_id = conn.execute("SELECT faculty_id FROM faculty").fetchone()[0]
        conn.execute(
            "INSERT INTO courses(faculty_id, course_code, course_title) VALUES (?,?,?)",
            (faculty_id, "BSCpE 3-A", "Networks"))
        course_id = conn.execute("SELECT course_id FROM courses").fetchone()[0]
        conn.execute("INSERT INTO students(course_id, student_number, full_name) VALUES (?,?,?)",
                     (course_id, "2024-00123", "Maria Santos"))
        student_id = conn.execute("SELECT student_id FROM students").fetchone()[0]
        conn.execute("INSERT INTO batches(course_id, assessment_type, expected_count) VALUES (?,?,?)",
                     (course_id, "Quiz 1", 1))
        batch_id = conn.execute("SELECT batch_id FROM batches").fetchone()[0]
    return batch_id, student_id


def _run_page(tmp_path, monkeypatch, confidence=0.95, matched=True):
    batch_id, student_id = _seed_scan_database(tmp_path, monkeypatch)
    monkeypatch.setattr(pipeline.random, "choice", lambda roster: roster[0])
    monkeypatch.setattr(pipeline.random, "randint", lambda a, b: 80)
    monkeypatch.setattr(pipeline.random, "uniform", lambda a, b: confidence)
    monkeypatch.setattr(pipeline.random, "random", lambda: 0.5 if matched else 0.0)
    pipeline.process_page(batch_id, 1)
    return batch_id, student_id


def _state():
    with connect() as conn:
        page = conn.execute("SELECT * FROM pages WHERE sequence_index=1").fetchone()
        results = conn.execute("SELECT * FROM results").fetchall()
        staging = conn.execute("SELECT * FROM staging_assessment_buffer").fetchall()
        runs = conn.execute("SELECT * FROM validation_runs").fetchall()
    return page, results, staging, runs


def test_pipeline_pass_writes_verified_score_to_ledger(tmp_path, monkeypatch, configured):
    def fake_post(url, **kwargs):
        body = json.dumps(kwargs.get("json"))
        assert "Maria Santos" not in body
        assert "2024-00123" not in body
        return _Response(_openai_response(_model_output(verified_score=88)))

    monkeypatch.setattr(cloud_agent.httpx, "post", fake_post)
    _run_page(tmp_path, monkeypatch)

    page, results, staging, runs = _state()
    assert page["needs_review"] == 0
    assert page["score"] == 88
    assert len(results) == 1 and results[0]["score"] == 88
    assert staging == []
    assert runs[0]["outcome"] == "pass" and runs[0]["reason_code"] == "PASS"


def test_pipeline_low_cloud_confidence_goes_to_staging_only(tmp_path, monkeypatch, configured):
    monkeypatch.setattr(
        cloud_agent.httpx, "post",
        lambda *a, **k: _Response(_openai_response(_model_output(
            score_confidence=0.70, classification_confidence=0.95))))
    _run_page(tmp_path, monkeypatch)

    page, results, staging, runs = _state()
    assert page["needs_review"] == 1
    assert results == []
    assert len(staging) == 1 and staging[0]["reason_code"] == "LOW_CONFIDENCE"
    assert runs[0]["outcome"] == "needs_review"


def test_pipeline_classification_mismatch_goes_to_staging(tmp_path, monkeypatch, configured):
    monkeypatch.setattr(
        cloud_agent.httpx, "post",
        lambda *a, **k: _Response(_openai_response(_model_output(
            assessment_activity_type="Major Exam 1"))))
    _run_page(tmp_path, monkeypatch)

    page, results, staging, _ = _state()
    assert page["needs_review"] == 1
    assert results == []
    assert staging[0]["reason_code"] == "CLASSIFICATION_MISMATCH"


def test_pipeline_schema_failure_goes_to_staging(tmp_path, monkeypatch, configured):
    calls = []

    def fake_post(*args, **kwargs):
        calls.append(1)
        return _Response({"choices": [{"message": {"content": "not-json"}}]})

    monkeypatch.setattr(cloud_agent.httpx, "post", fake_post)
    _run_page(tmp_path, monkeypatch)

    page, results, staging, runs = _state()
    assert page["needs_review"] == 1
    assert results == []
    assert staging[0]["reason_code"] == "SCHEMA_INVALID"
    assert runs[0]["reason_code"] == "SCHEMA_INVALID"
    assert len(calls) == 2          # initial attempt + configured schema retry


def test_pipeline_timeout_goes_to_staging(tmp_path, monkeypatch, configured):
    def fake_post(*args, **kwargs):
        raise httpx.TimeoutException("timed out")

    monkeypatch.setattr(cloud_agent.httpx, "post", fake_post)
    _run_page(tmp_path, monkeypatch)

    page, results, staging, runs = _state()
    assert page["needs_review"] == 1
    assert results == []
    assert staging[0]["reason_code"] == "NETWORK_ERROR"
    assert runs[0]["outcome"] == "error"


def test_pipeline_local_low_confidence_never_calls_the_cloud(tmp_path, monkeypatch, configured):
    def should_not_run(*args, **kwargs):
        raise AssertionError("local low confidence must not call the cloud")

    monkeypatch.setattr(cloud_agent.httpx, "post", should_not_run)
    _run_page(tmp_path, monkeypatch, confidence=0.70)

    page, results, staging, runs = _state()
    assert page["needs_review"] == 1
    assert results == []
    assert staging[0]["reason_code"] == "LOCAL_LOW_CONFIDENCE"
    assert runs[0]["reason_code"] == "LOCAL_LOW_CONFIDENCE"


def test_pipeline_unmatched_page_never_calls_the_cloud(tmp_path, monkeypatch, configured):
    def should_not_run(*args, **kwargs):
        raise AssertionError("unmatched pages have no token and must not call the cloud")

    monkeypatch.setattr(cloud_agent.httpx, "post", should_not_run)
    _run_page(tmp_path, monkeypatch, matched=False)

    page, results, staging, _ = _state()
    assert page["student_id"] is None
    assert results == []
    assert staging[0]["reason_code"] == "UNMATCHED_STUDENT"
