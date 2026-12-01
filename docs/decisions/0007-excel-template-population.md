# ADR-0007: `openpyxl` cell-mapped template population

- **Status:** Proposed
- **Date:** 2026-11-05
- **Related requirements:** FR-06, FR-07, FR-08, FR-22, FR-23; O3b

## Context

The system must populate a faculty-uploaded Microsoft Excel class record template, place scores in the correct student row and paper-type column, and preserve the instructor’s original formulas. It must not support macros, embedded objects, or nonstandard structures. The write must be auditable and must not leave a partially modified template.

## Options considered

1. **`openpyxl` load/save.**
   - Pure Python, reads/writes `.xlsx`, preserves normal formulas and styles, fits the existing stack.
2. **LibreOffice headless/UNO.**
   - Very compatible with Excel, but adds a desktop office dependency and a heavier process.
3. **`xlsxwriter`.**
   - Good for writing new files, but not suitable for editing an uploaded template while preserving its formulas.
4. **Direct OOXML patch.**
   - Maximum control, but high implementation and validation risk.

## Decision

Use **`openpyxl`** with explicit cell mapping:

- Load with `data_only=False` so formulas are preserved, not replaced by cached values.
- Reject macros and embedded objects; validate the expected sheet/roster/column structure before writing.
- Resolve the target cell from `template_roster_rows` + `template_paper_columns`; never accept an arbitrary cell reference from the browser.
- Write only confirmed score cells; do not create or replace formulas.
- Write to a temporary file, verify the checksum/structure, then atomically replace the original.
- Keep the original upload and the populated version separately for audit.

## Consequences

### Positive

- Preserves formulas and most formatting for standard `.xlsx` files.
- No office suite dependency; works on the mini PC.
- The explicit mapping makes FR-22 testable cell-by-cell.

### Negative / risks

- `openpyxl` may not preserve every advanced Excel feature (charts, some shapes, external links); those are outside the stated supported template anyway.
- Large templates can be slow; population should happen after review, not during feeding.
- One writer at a time; concurrent writes to the same template must be serialized.

### Mitigations

- Maintain a reference template fixture and a formula-diff test.
- Reject unsupported features explicitly rather than silently dropping them.
- Serialize template writes with a database lock or application lock.
- Keep a backup of the original file before replacement.
