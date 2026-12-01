"""Scan pipeline.

SIMULATED: stands in for OpenCV deskew + PaddleOCR-VL + name matching + redaction.
To use the real pipeline, keep the signature `process_page(batch_id, sequence_index)`
and have it insert the same `pages` / `results` rows. Nothing else in the app changes.
"""
import json
import random
from html import escape

from ..config import settings
from ..db import connect
from . import cloud_agent, pseudonym


def _write_image(batch_id: int, seq: int, name: str, score: int) -> str:
    rel = f"batch_{batch_id}/page_{seq}.svg"
    path = settings.IMAGE_DIR / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 480 300" width="480" height="300">'
        '<rect width="480" height="300" fill="#fffdf8"/>'
        '<g font-family="sans-serif" fill="#2a2a2a" font-size="18">'
        f'<text x="24" y="44">Name: {escape(name)}</text>'
        f'<text x="24" y="78" font-size="13" fill="#777">Paper {seq} - simulated scan</text></g>'
        '<rect x="300" y="150" width="150" height="90" rx="8" fill="none" stroke="#c0510a" stroke-width="3"/>'
        f'<text x="375" y="205" text-anchor="middle" font-family="sans-serif" font-size="36" '
        f'font-weight="700" fill="#c0510a">{score}</text></svg>',
        encoding="utf-8")
    return rel


def _record_validation(conn, page_id: int, payload: dict | None, outcome: str,
                       reason_code: str, reason_detail: str | None = None,
                       response: dict | None = None) -> None:
    """Keep one auditable validation outcome per processed page (FR-17)."""
    conn.execute(
        """INSERT INTO validation_runs
               (page_id, attempt_no, agent_version, request_hash, outcome,
                reason_code, reason_detail, response_json)
           VALUES (?,?,?,?,?,?,?,?)""",
        (page_id, 1,
         settings.CLOUD_AGENT_MODEL if settings.CLOUD_AGENT_ENABLED else "local-sim",
         cloud_agent.payload_hash(payload) if payload else "",
         outcome, reason_code, reason_detail,
         json.dumps(response, default=str) if response is not None else None))


def _quarantine(conn, page_id: int, batch_id: int, payload: dict | None,
                outcome: str, reason_code: str, reason_detail: str | None) -> None:
    """Route an uncertain record to the buffer; the official ledger is untouched."""
    conn.execute(
        """INSERT INTO staging_assessment_buffer
               (page_id, batch_id, student_token, payload_json, outcome,
                reason_code, reason_detail)
           VALUES (?,?,?,?,?,?,?)
           ON CONFLICT(page_id) DO UPDATE SET
               outcome=excluded.outcome,
               reason_code=excluded.reason_code,
               reason_detail=excluded.reason_detail,
               resolved_at=NULL""",
        (page_id, batch_id,
         payload.get("student_token") if payload else None,
         json.dumps(payload) if payload else None,
         outcome, reason_code, reason_detail))


def _mark_needs_review(conn, page_id: int) -> None:
    """Nothing uncertain may look accepted in the review queue."""
    conn.execute("UPDATE pages SET needs_review=1 WHERE page_id=?", (page_id,))


def _run_cloud_validation(conn, page_id: int, batch_id: int, student_id: int,
                          payload: dict) -> None:
    """Call the cloud boundary and write either the ledger or the buffer."""
    try:
        assessment = cloud_agent.validate_assessment(payload)
    except cloud_agent.CloudConfigError as err:
        detail = str(err)
        _record_validation(conn, page_id, payload, "error", "CONFIG_ERROR", detail)
        _quarantine(conn, page_id, batch_id, payload, "needs_review", "CONFIG_ERROR", detail)
        _mark_needs_review(conn, page_id)
        return
    except cloud_agent.CloudUnavailable as err:
        detail = str(err)          # safe: no request body or student identity
        _record_validation(conn, page_id, payload, "error", "NETWORK_ERROR", detail)
        _quarantine(conn, page_id, batch_id, payload, "needs_review", "NETWORK_ERROR", detail)
        _mark_needs_review(conn, page_id)
        return
    except cloud_agent.CloudSchemaError as err:
        detail = str(err)
        _record_validation(conn, page_id, payload, "error", "SCHEMA_INVALID", detail)
        _quarantine(conn, page_id, batch_id, payload, "needs_review", "SCHEMA_INVALID", detail)
        _mark_needs_review(conn, page_id)
        return

    outcome, reason_code = cloud_agent.decision(
        assessment, expected_classification=payload["paper_classification"])
    detail = (f"score confidence {assessment.score_confidence:.2f}; "
              f"classification confidence {assessment.classification_confidence:.2f}")
    _record_validation(conn, page_id, payload, outcome, reason_code, detail,
                       response=assessment.model_dump())

    if outcome != "pass":
        _quarantine(conn, page_id, batch_id, payload, outcome, reason_code, detail)
        _mark_needs_review(conn, page_id)
        return

    # Only a strict pass reaches the official ledger, using the verified score.
    conn.execute("INSERT INTO results(page_id, student_id, batch_id, score) VALUES (?,?,?,?)",
                 (page_id, student_id, batch_id, assessment.verified_score))
    conn.execute("UPDATE pages SET score=?, needs_review=0, review_status='verified' WHERE page_id=?",
                 (assessment.verified_score, page_id))


def process_page(batch_id: int, sequence_index: int) -> None:
    with connect() as conn:
        batch = conn.execute(
            "SELECT course_id, assessment_type FROM batches WHERE batch_id=?",
            (batch_id,)).fetchone()
        if not batch:
            return
        roster = conn.execute("SELECT student_id, full_name FROM students WHERE course_id=?",
                              (batch["course_id"],)).fetchall()
        student = random.choice(roster) if roster and random.random() > 0.08 else None
        score = random.randint(35, 100)
        confidence = round(random.uniform(0.88, 0.99) if random.random() < 0.8
                           else random.uniform(0.55, 0.84), 2)
        if student is None:
            confidence = min(confidence, 0.7)
        name_text = student["full_name"] if student else "Unreadable"
        needs_review = int(confidence < settings.REVIEW_THRESHOLD or student is None)

        # FR-16: create the local token while identity is still on the edge and
        # build the only payload shape the cloud may receive. No name, student
        # number, image path, or raw OCR text is passed to the cloud module.
        payload = None
        if student:
            pseudonym.get_or_create(conn, student["student_id"])
            payload = pseudonym.pseudonymized_payload(
                conn, student_id=student["student_id"], score=score,
                paper_classification=batch["assessment_type"])

        raw = {"name": {"text": name_text, "confidence": confidence},
               "score": {"text": str(score), "confidence": confidence}}
        cur = conn.execute(
            """INSERT INTO pages(batch_id, sequence_index, raw_image_path, ocr_confidence,
               ocr_raw_json, student_id, score, needs_review) VALUES (?,?,?,?,?,?,?,?)""",
            (batch_id, sequence_index, _write_image(batch_id, sequence_index, name_text, score),
             confidence, json.dumps(raw), student["student_id"] if student else None,
             score, needs_review))
        page_id = cur.lastrowid

        if needs_review:
            # Local OCR/match uncertainty never reaches the cloud or the ledger.
            reason_code = "UNMATCHED_STUDENT" if student is None else "LOCAL_LOW_CONFIDENCE"
            detail = (f"OCR confidence {confidence:.2f} is below the review threshold "
                      f"{settings.REVIEW_THRESHOLD:.2f}")
            _record_validation(conn, page_id, payload, "needs_review", reason_code, detail)
            _quarantine(conn, page_id, batch_id, payload, "needs_review", reason_code, detail)
        elif settings.CLOUD_AGENT_ENABLED:
            _run_cloud_validation(conn, page_id, batch_id, student["student_id"], payload)
        else:
            # No cloud agent configured: keep the baseline local simulated flow.
            conn.execute("INSERT INTO results(page_id, student_id, batch_id, score) VALUES (?,?,?,?)",
                         (page_id, student["student_id"], batch_id, score))
            conn.execute("UPDATE pages SET review_status='verified' WHERE page_id=?", (page_id,))

        conn.execute("UPDATE batches SET actual_count=? WHERE batch_id=?", (sequence_index, batch_id))
