-- FR-16: local-only pseudonym mapping.
-- The cloud boundary receives pseudonym_token only; the student_id link stays here.
CREATE TABLE IF NOT EXISTS student_pseudonyms (
    pseudonym_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id      INTEGER NOT NULL REFERENCES students(student_id) ON DELETE CASCADE,
    pseudonym_token TEXT NOT NULL UNIQUE,
    created_at      TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    retired_at      TEXT
);

-- One active token per student. Retired rows are kept for audit, so the
-- uniqueness rule is partial rather than a plain UNIQUE(student_id).
CREATE UNIQUE INDEX IF NOT EXISTS idx_pseudonym_active_student
    ON student_pseudonyms(student_id)
    WHERE retired_at IS NULL;
