"""AI assistant: plain-language question -> one safe, read-only, instructor-scoped SELECT.

Safety layers (all must pass):
 1. sqlglot parses the SQL: exactly one SELECT, only whitelisted tables/functions,
    no schema-qualified names. The statement is re-serialised from the parse tree,
    so comments, stray text and stacked statements cannot survive.
 2. The query runs against TEMP VIEWS that only contain this instructor's rows
    (the views shadow the real table names), so other instructors' data is unreachable.
 3. SQLite itself is locked down: PRAGMA query_only, an authorizer that allows reads only,
    a time limit and a hard row limit.
"""
import re
import sqlite3
import time

import httpx
import sqlglot
from sqlglot import exp

from ..config import settings

ALLOWED_TABLES = {"results", "students", "courses", "batches"}
DENIED_BASE_TABLES = {"faculty", "audit_log", "settings", "pages", "sqlite_master", "sqlite_schema"}
SAFE_FUNCTIONS = {"round", "lower", "upper", "length", "coalesce", "ifnull", "nullif",
                  "substr", "substring", "abs", "strftime", "date", "datetime", "printf",
                  "cast", "avg", "count", "sum", "min", "max", "total",
                  # sqlglot rewrites some datetime functions to these internal nodes:
                  "time_to_str", "ts_or_ds_to_timestamp"}
ROW_LIMIT = 500
# Operator-like nodes that inherit from Func but are not function calls.
_OPERATORS = (exp.Binary, exp.Unary, exp.Connector, exp.Predicate, exp.Paren)

SCHEMA_TEXT = """SQLite tables (read-only):
courses(course_id, course_code, course_title)                      -- class sections
students(student_id, course_id, student_number, full_name)
batches(batch_id, course_id, assessment_type, expected_count, actual_count, status, started_at)
results(result_id, student_id, batch_id, score, max_score, date_recorded)
Joins: results.student_id=students.student_id, results.batch_id=batches.batch_id,
batches.course_id=courses.course_id, students.course_id=courses.course_id."""


class NLQError(Exception):
    """A user-facing problem with the question or the generated SQL."""


# ---------- 1. validation ----------
def validate_sql(sql: str) -> str:
    sql = sql.strip()
    if not sql:
        raise NLQError("No query was produced.")
    try:
        statements = sqlglot.parse(sql, read="sqlite")
    except sqlglot.errors.SqlglotError:
        raise NLQError("The generated query could not be understood.") from None
    if len(statements) != 1 or not isinstance(statements[0], exp.Select):
        raise NLQError("Only a single plain SELECT statement is allowed.")
    tree = statements[0]
    for node in tree.walk():
        if isinstance(node, (exp.Insert, exp.Update, exp.Delete, exp.Drop, exp.Create,
                             exp.Command, exp.With, exp.Pragma, exp.Attach)):
            raise NLQError("That kind of statement is not allowed.")
    for table in tree.find_all(exp.Table):
        if table.name.lower() not in ALLOWED_TABLES or table.db or table.catalog:
            raise NLQError("The query uses data this assistant cannot access.")
    for func in tree.find_all(exp.Func):
        if isinstance(func, _OPERATORS):
            continue
        # Known SQL functions get their own node class; unknown ones are Anonymous.
        # Both must be checked, otherwise the whitelist is trivially bypassed.
        name = func.sql_name().lower()
        if name == "anonymous":
            name = func.name.lower()
        if name not in SAFE_FUNCTIONS:
            raise NLQError("The query uses a function that is not allowed.")
    # Run the re-serialised statement: comments, stray text and extra statements
    # cannot survive the round-trip through the parser.
    return tree.sql(dialect="sqlite")


# ---------- 2 + 3. scoped, read-only execution ----------
def _authorizer(action, arg1, arg2, dbname, source):
    if action in (sqlite3.SQLITE_SELECT, sqlite3.SQLITE_FUNCTION, sqlite3.SQLITE_RECURSIVE):
        return sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_READ:
        return sqlite3.SQLITE_DENY if (arg1 or "").lower() in DENIED_BASE_TABLES else sqlite3.SQLITE_OK
    return sqlite3.SQLITE_DENY


def run_query(faculty_id: int, sql: str) -> tuple[list[str], list[list]]:
    fid = int(faculty_id)
    conn = sqlite3.connect(settings.DB_PATH, timeout=5)
    try:
        for stmt in (
            f"CREATE TEMP VIEW courses AS SELECT * FROM main.courses WHERE faculty_id={fid}",
            f"""CREATE TEMP VIEW students AS SELECT s.* FROM main.students s
                JOIN main.courses c ON c.course_id=s.course_id WHERE c.faculty_id={fid}""",
            f"""CREATE TEMP VIEW batches AS SELECT b.* FROM main.batches b
                JOIN main.courses c ON c.course_id=b.course_id WHERE c.faculty_id={fid}""",
            f"""CREATE TEMP VIEW results AS SELECT r.* FROM main.results r
                JOIN main.batches b ON b.batch_id=r.batch_id
                JOIN main.courses c ON c.course_id=b.course_id WHERE c.faculty_id={fid}"""):
            conn.execute(stmt)
        conn.execute("PRAGMA query_only = ON")
        conn.set_authorizer(_authorizer)
        deadline = time.time() + 3
        conn.set_progress_handler(lambda: 1 if time.time() > deadline else 0, 10000)
        cur = conn.execute(f"SELECT * FROM ({sql}) LIMIT {ROW_LIMIT}")
        columns = [d[0] for d in cur.description]
        return columns, [list(r) for r in cur.fetchall()]
    except sqlite3.Error:
        raise NLQError("The query could not be run. Try rephrasing the question.") from None
    finally:
        conn.close()


# ---------- generation ----------
def _llm_sql(prompt: str) -> str:
    system = ("You turn a teacher's question into ONE SQLite SELECT statement. Use only these tables.\n"
              f"{SCHEMA_TEXT}\nRules: return only the SQL, no explanation, no markdown, no semicolon. "
              "Prefer readable column aliases and include student names, not ids.")
    try:
        resp = httpx.post("https://api.anthropic.com/v1/messages", timeout=30, headers={
            "x-api-key": settings.ANTHROPIC_API_KEY, "anthropic-version": "2023-06-01"},
            json={"model": settings.LLM_MODEL, "max_tokens": 400, "system": system,
                  "messages": [{"role": "user", "content": prompt}]})
        resp.raise_for_status()
        text = "".join(b.get("text", "") for b in resp.json()["content"])
    except (httpx.HTTPError, KeyError, ValueError):
        raise NLQError("The AI model is not reachable right now. Please try again.") from None
    return re.sub(r"^```(?:sql)?|```$", "", text.strip(), flags=re.M).strip()


def _q(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _template_sql(prompt: str, codes: list[str], assessments: list[str]) -> str | None:
    """Offline fallback that understands the most common questions."""
    p = prompt.lower()
    conds = []
    for code in codes:
        words = [w for w in re.findall(r"[a-z0-9-]+", code.lower())]
        if code.lower() in p or any(len(w) > 1 and any(ch.isdigit() for ch in w) and w in p for w in words):
            conds.append(f"c.course_code = {_q(code)}")
            break
    for name in assessments:
        if name.lower() in p:
            conds.append(f"b.assessment_type = {_q(name)}")
            break
    def number_after(words: str) -> str | None:
        m = re.search(rf"\b(?:{words})\s*(\d+(?:\.\d+)?)", p)
        return m.group(1) if m else None
    where = lambda extra=(): (" WHERE " + " AND ".join([*conds, *extra])) if (conds or extra) else ""
    base = ("FROM results r JOIN students s ON s.student_id=r.student_id "
            "JOIN batches b ON b.batch_id=r.batch_id JOIN courses c ON c.course_id=b.course_id")
    cols = ("s.full_name AS student, c.course_code AS section, "
            "b.assessment_type AS assessment, r.score AS score")
    if re.search(r"(n't|\bnot\b|\bnever\b|\bmissing\b).*\b(scanned|recorded|submitted)|\b(scanned|recorded|submitted)\b.*\byet\b|no score", p):
        sub = ("SELECT r.student_id FROM results r JOIN batches b ON b.batch_id=r.batch_id"
               + (f" WHERE b.assessment_type = {_q(next(a for a in assessments if a.lower() in p))}"
                  if any(a.lower() in p for a in assessments) else ""))
        sec = [c for c in conds if c.startswith("c.")]
        return ("SELECT s.full_name AS student, c.course_code AS section FROM students s "
                "JOIN courses c ON c.course_id=s.course_id "
                f"WHERE s.student_id NOT IN ({sub})" + "".join(f" AND {c}" for c in sec) + " ORDER BY s.full_name")
    if re.search(r"\b(average|mean)\b", p):
        return ("SELECT c.course_code AS section, b.assessment_type AS assessment, "
                f"ROUND(AVG(r.score),1) AS average_score, COUNT(*) AS papers {base}{where()} "
                "GROUP BY c.course_code, b.assessment_type ORDER BY c.course_code, b.assessment_type")
    below = number_after("below|under|less than|lower than")
    above = number_after("above|over|more than|greater than|higher than")
    if below:
        return f"SELECT {cols} {base}{where([f'r.score < {below}'])} ORDER BY r.score"
    if above:
        return f"SELECT {cols} {base}{where([f'r.score > {above}'])} ORDER BY r.score DESC"
    top = re.search(r"\b(top|highest|best)\b", p)
    low = re.search(r"\b(bottom|lowest|worst)\b", p)
    if top or low:
        n = int(number_after("top|highest|best|bottom|lowest|worst") or 5)
        n = min(max(n, 1), 50)
        return f"SELECT {cols} {base}{where()} ORDER BY r.score {'DESC' if top else 'ASC'} LIMIT {n}"
    if conds:
        return f"SELECT {cols} {base}{where()} ORDER BY s.full_name"
    return None


def answer(conn: sqlite3.Connection, faculty_id: int, prompt: str) -> dict:
    codes = [r[0] for r in conn.execute("SELECT course_code FROM courses WHERE faculty_id=?", (faculty_id,))]
    assessments = [r[0] for r in conn.execute(
        """SELECT DISTINCT b.assessment_type FROM batches b JOIN courses c ON c.course_id=b.course_id
           WHERE c.faculty_id=?""", (faculty_id,))]
    source = "ai" if settings.ANTHROPIC_API_KEY else "template"
    sql = None
    if source == "ai":
        try:
            sql = validate_sql(_llm_sql(prompt))
        except NLQError:
            source, sql = "template", None        # model unreachable or produced unusable SQL
    if sql is None:
        sql = _template_sql(prompt, codes, assessments)
    if not sql:
        raise NLQError("I can answer questions like “Who scored below 60 in Quiz 1?”, "
                       "“What is the average score per assessment?” or “Show the top 5 in the Midterm Exam”. "
                       "Connect an AI model (ANTHROPIC_API_KEY) to ask anything.")
    sql = validate_sql(sql)
    columns, rows = run_query(faculty_id, sql)
    return {"sql": sql, "columns": columns, "rows": rows, "source": source,
            "checks": ["SELECT only", "Scoped to your classes", f"Max {ROW_LIMIT} rows"]}
