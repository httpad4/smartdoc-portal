"""FR-17: cloud AI validation of one pseudonymized assessment record.

Trust boundary
--------------
This module accepts a payload dict, never an ORM row, page, OCR blob, or
student record. ``_assert_pseudonymous`` rejects unexpected keys and requires
the ``psn_`` token. That gives the thesis a testable outbound contract:

    {student_token, program, year_block, submission_date, score,
     paper_classification}

Provider adapter
----------------
The default request is OpenAI-compatible chat completions, the shape used by
most LLM harnesses (including OpenCode GO-style endpoints). The response parser
also accepts Anthropic-style ``content[].text`` and a direct ``output`` string,
so changing providers is configuration, not a rewrite. See ADR-0011.

Failure policy
--------------
* Transport/HTTP failure  -> ``CloudUnavailable`` (pipeline quarantines).
* Invalid/non-JSON model output -> one repair retry, then ``CloudSchemaError``.
* Valid JSON but low confidence -> the pipeline quarantines. The model is not
  trusted to override the confidence threshold.
"""
import hashlib
import json
import re
from typing import Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from ..config import settings
from .pseudonym import TOKEN_PREFIX

PAYLOAD_FIELDS = {"student_token", "program", "year_block", "submission_date",
                  "score", "paper_classification"}
FORBIDDEN_PAYLOAD_FIELDS = {"name", "full_name", "student_name", "student_number",
                            "number", "ocr_raw_json", "image", "raw_image_path"}

SYSTEM_PROMPT = """You validate one pseudonymized student assessment record.
You never receive or return student names, student numbers, or images.
Return ONE JSON object and nothing else. Required keys:
  verified_score: number from 0 to 100
  assessment_activity_type: short label such as "Quiz 1" or "Major Exam 1"
  score_confidence: number from 0.0 to 1.0
  classification_confidence: number from 0.0 to 1.0
  outcome: one of "pass", "needs_review", "reject"
  reason: short explanation (empty when outcome is pass)
Do not invent missing values. If the record is inconsistent or unreadable,
return outcome "needs_review" or "reject" with a reason."""


class CloudAgentError(Exception):
    """Base class for expected cloud-boundary failures."""


class CloudUnavailable(CloudAgentError):
    """The provider could not be reached or returned an HTTP error."""


class CloudConfigError(CloudUnavailable):
    """The cloud agent is enabled but not configured."""


class CloudSchemaError(CloudAgentError):
    """The provider responded, but its output did not match the schema."""


class CloudPayloadError(CloudAgentError):
    """A caller tried to send a payload outside the pseudonymized allowlist."""


class CloudAssessment(BaseModel):
    """Strict model output. ``extra='forbid'`` turns drift into a schema failure."""

    model_config = ConfigDict(extra="forbid")

    verified_score: float = Field(ge=0, le=100)
    assessment_activity_type: str = Field(min_length=1, max_length=120)
    score_confidence: float = Field(ge=0, le=1)
    classification_confidence: float = Field(ge=0, le=1)
    outcome: Literal["pass", "needs_review", "reject"] = "pass"
    reason: str = Field(default="", max_length=500)


def _assert_pseudonymous(payload: dict) -> None:
    """Fail closed if a caller adds any raw identity field."""
    if not isinstance(payload, dict):
        raise CloudPayloadError("The cloud payload must be a dictionary.")
    forbidden = FORBIDDEN_PAYLOAD_FIELDS.intersection(payload)
    if forbidden:
        raise CloudPayloadError("Raw identity fields are not allowed in a cloud payload.")
    unexpected = set(payload) - PAYLOAD_FIELDS
    if unexpected:
        raise CloudPayloadError("The cloud payload contains fields outside the allowlist.")
    required = {"student_token", "score", "paper_classification"}
    if required - set(payload):
        raise CloudPayloadError("The cloud payload is missing required validation fields.")
    token = payload["student_token"]
    if not isinstance(token, str) or not token.startswith(TOKEN_PREFIX):
        raise CloudPayloadError("The student token is not a local pseudonym token.")


def payload_hash(payload: dict) -> str:
    """Hash the pseudonymized payload for audit/replay without storing raw data."""
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def is_low_confidence(assessment: CloudAssessment,
                      threshold: float | None = None) -> bool:
    """A record is uncertain if either the score or classification is weak."""
    limit = settings.CLOUD_AGENT_CONFIDENCE_THRESHOLD if threshold is None else threshold
    return min(assessment.score_confidence, assessment.classification_confidence) < limit


def decision(assessment: CloudAssessment,
             expected_classification: str | None = None) -> tuple[str, str]:
    """Map model output to (outcome, reason_code) for the ledger/staging buffer."""
    if is_low_confidence(assessment):
        return "needs_review", "LOW_CONFIDENCE"
    if (expected_classification
            and assessment.assessment_activity_type.strip().casefold()
            != expected_classification.strip().casefold()):
        return "needs_review", "CLASSIFICATION_MISMATCH"
    if assessment.outcome == "reject":
        return "rejected", "MODEL_REJECTED"
    if assessment.outcome == "needs_review":
        return "needs_review", "MODEL_NEEDS_REVIEW"
    return "pass", "PASS"


def _request_body(payload: dict, repair: str = "") -> dict:
    content = json.dumps(payload, ensure_ascii=True, sort_keys=True)
    if repair:
        content += ("\n\nYour previous response was invalid: " + repair +
                    "\nReturn corrected JSON only. Do not add any other text.")
    return {
        "model": settings.CLOUD_AGENT_MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": content},
        ],
        "temperature": 0,
        "response_format": {"type": "json_object"},
    }


def _post(body: dict) -> dict:
    """Send one request. Only transport/HTTP failures become CloudUnavailable."""
    if not settings.CLOUD_AGENT_URL:
        raise CloudConfigError("The cloud agent URL is not configured.")
    headers = {"Content-Type": "application/json"}
    if settings.CLOUD_AGENT_API_KEY:
        headers["Authorization"] = f"Bearer {settings.CLOUD_AGENT_API_KEY}"
    try:
        response = httpx.post(settings.CLOUD_AGENT_URL, json=body, headers=headers,
                              timeout=settings.CLOUD_AGENT_TIMEOUT)
    except httpx.TimeoutException:
        raise CloudUnavailable("The cloud agent timed out.") from None
    except httpx.HTTPError:
        raise CloudUnavailable("The cloud agent is unreachable.") from None

    try:
        response.raise_for_status()
    except httpx.HTTPStatusError:
        # Never include the response body: it could echo request or model data.
        raise CloudUnavailable("The cloud agent rejected the request.") from None

    try:
        data = response.json()
    except ValueError:
        raise CloudSchemaError("The cloud agent returned a non-JSON HTTP body.") from None
    if not isinstance(data, dict):
        raise CloudSchemaError("The cloud agent returned an unexpected HTTP body.")
    return data


def _strip_fences(text: str) -> str:
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.I)
    text = re.sub(r"\s*```$", "", text)
    return text.strip()


def _extract_text(data: dict) -> str:
    """Accept OpenAI-compatible, Anthropic-style, or direct-output responses."""
    if "choices" in data:
        try:
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError):
            raise CloudSchemaError("The cloud response has no message content.") from None
        if isinstance(content, str):
            return content
    if isinstance(data.get("content"), str):
        return data["content"]
    if isinstance(data.get("content"), list):
        parts = [block.get("text", "") for block in data["content"] if isinstance(block, dict)]
        if any(parts):
            return "".join(parts)
    if isinstance(data.get("output"), str):
        return data["output"]
    raise CloudSchemaError("The cloud response did not contain a JSON result.")


def _parse_response(data: dict) -> CloudAssessment:
    text = _strip_fences(_extract_text(data))
    try:
        raw = json.loads(text)
    except (TypeError, ValueError):
        raise CloudSchemaError("The model output was not valid JSON.") from None
    try:
        return CloudAssessment.model_validate(raw)
    except ValidationError:
        raise CloudSchemaError("The model output did not match the required schema.") from None


def validate_assessment(payload: dict) -> CloudAssessment:
    """Validate one pseudonymized record against the strict cloud schema.

    Schema failures are retried ``CLOUD_AGENT_SCHEMA_RETRIES`` times with the
    validation error as a repair hint. Transport failures are not retried here;
    the caller quarantines immediately so the feeder never stalls.
    """
    _assert_pseudonymous(payload)
    attempts = max(0, settings.CLOUD_AGENT_SCHEMA_RETRIES)
    last_error = ""

    for attempt in range(attempts + 1):
        try:
            data = _post(_request_body(payload, repair=last_error if attempt else ""))
            return _parse_response(data)
        except CloudSchemaError as err:
            last_error = str(err)

    raise CloudSchemaError(last_error or "The model output did not match the required schema.")
