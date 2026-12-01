-- FR-17: cloud validation outcomes and the quarantine buffer.
-- Only pseudonymized payloads are hashed/stored here; no raw student identity.

CREATE TABLE IF NOT EXISTS validation_runs (
    validation_id  INTEGER PRIMARY KEY AUTOINCREMENT,
    page_id        INTEGER NOT NULL REFERENCES pages(page_id) ON DELETE CASCADE,
    attempt_no     INTEGER NOT NULL,
    agent_version  TEXT NOT NULL,
    request_hash   TEXT NOT NULL DEFAULT '',
    outcome        TEXT NOT NULL,          -- pass | needs_review | rejected | error
    reason_code    TEXT NOT NULL,
    reason_detail  TEXT,
    response_json  TEXT,                   -- validated model output, not raw PII
    created_at     TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (page_id, attempt_no)
);
CREATE INDEX IF NOT EXISTS idx_validation_page
    ON validation_runs(page_id, created_at);

CREATE TABLE IF NOT EXISTS staging_assessment_buffer (
    staging_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    page_id        INTEGER NOT NULL UNIQUE REFERENCES pages(page_id) ON DELETE CASCADE,
    batch_id       INTEGER NOT NULL REFERENCES batches(batch_id) ON DELETE CASCADE,
    student_token  TEXT,                   -- opaque local token, safe to retain
    payload_json   TEXT,                   -- pseudonymized payload sent/planned
    outcome        TEXT NOT NULL,
    reason_code    TEXT NOT NULL,
    reason_detail  TEXT,
    attempts       INTEGER NOT NULL DEFAULT 1,
    created_at     TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    resolved_at    TEXT
);
CREATE INDEX IF NOT EXISTS idx_staging_reason
    ON staging_assessment_buffer(reason_code, created_at);
