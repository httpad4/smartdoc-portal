"""Optional demo data:  python -m backend.seed
Creates one admin (username demo / password demo-pass-123 / kiosk PIN 246810), two sections and sample students.
Only runs on an empty database. Delete this account before real use."""
from .db import connect, init_db
from .security import hash_secret, pin_lookup

STUDENTS = ["Santos, Maria L.", "Cruz, Juan P.", "Dela Rosa, Ana", "Mendoza, Carlo", "Reyes, Paolo",
            "Garcia, Liza", "Bautista, Miguel", "Torres, Bea", "Ramos, Daniel", "Aquino, Clara"]


def main() -> None:
    init_db()
    with connect() as conn:
        if conn.execute("SELECT COUNT(*) FROM faculty").fetchone()[0]:
            print("The database already has accounts; nothing was added.")
            return
        fid = conn.execute(
            """INSERT INTO faculty(username, full_name, email, department, password_hash, pin_hash, pin_lookup, role)
               VALUES ('demo','Demo Instructor','demo@school.edu','Computer Engineering',?,?,?,'admin')""",
            (hash_secret("demo-pass-123"), hash_secret("246810"), pin_lookup("246810"))).lastrowid
        for code, title in (("BSCpE 3-A", "Computer Network Design"), ("BSCpE 3-B", "Computer Network Design")):
            cid = conn.execute("INSERT INTO courses(faculty_id, course_code, course_title) VALUES (?,?,?)",
                               (fid, code, title)).lastrowid
            conn.executemany("INSERT INTO students(course_id, student_number, full_name) VALUES (?,?,?)",
                             [(cid, f"2026-{i:04d}", name) for i, name in enumerate(STUDENTS, 1)])
    print("Demo data added. Sign in with  demo / demo-pass-123  (kiosk PIN 246810).")


if __name__ == "__main__":
    main()
