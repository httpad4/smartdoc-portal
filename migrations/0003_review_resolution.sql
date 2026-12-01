-- FR-18: explicit review state and resolution of staged records.
-- A page is pending until faculty confirms or rejects it. Rejection is stored
-- separately from the ledger so no score can be written by accident.

ALTER TABLE pages ADD COLUMN review_status TEXT NOT NULL DEFAULT 'pending';
UPDATE pages SET review_status='verified' WHERE needs_review=0;

ALTER TABLE staging_assessment_buffer ADD COLUMN resolution TEXT;
ALTER TABLE staging_assessment_buffer ADD COLUMN resolved_by INTEGER
    REFERENCES faculty(faculty_id) ON DELETE SET NULL;

CREATE INDEX IF NOT EXISTS idx_pages_review_status
    ON pages(batch_id, review_status);
