"""Sign-up, sign-in and sign-out for the web portal."""
import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from ..config import settings
from ..db import DB
from ..deps import audit, portal_user
from ..schemas import PortalLoginIn, RegisterIn, public_user
from ..security import hash_secret, limiter, pin_lookup, verify_secret
from ..sessions import client_ip, sign_in, sign_out
from ..services import email as email_service

router = APIRouter(prefix="/api")


@router.get("/auth/config")
def auth_config():
    return {"registration_open": settings.REGISTRATION_OPEN,
            "invite_code_required": bool(settings.REGISTRATION_CODE),
            "email_reset": email_service.is_configured()}


@router.post("/auth/register", status_code=201)
def register(body: RegisterIn, response: Response, conn: sqlite3.Connection = DB):
    if not settings.REGISTRATION_OPEN:
        raise HTTPException(403, "Account sign-up is closed. Ask your administrator.")
    if settings.REGISTRATION_CODE and body.invite_code != settings.REGISTRATION_CODE:
        raise HTTPException(403, "The invitation code is incorrect.")
    if conn.execute("SELECT 1 FROM faculty WHERE username=? COLLATE NOCASE", (body.username,)).fetchone():
        raise HTTPException(409, "That username is taken.")
    if conn.execute("SELECT 1 FROM faculty WHERE pin_lookup=?", (pin_lookup(body.pin),)).fetchone():
        raise HTTPException(409, "That kiosk PIN is already in use. Choose a different one.")
    is_first = conn.execute("SELECT COUNT(*) FROM faculty").fetchone()[0] == 0
    cur = conn.execute(
        """INSERT INTO faculty(username, full_name, email, department, password_hash, pin_hash, pin_lookup, role)
           VALUES (?,?,?,?,?,?,?,?)""",
        (body.username, body.full_name, body.email, body.department, hash_secret(body.password),
         hash_secret(body.pin), pin_lookup(body.pin), "admin" if is_first else "instructor"))
    fid = cur.lastrowid
    seen_codes: set[str] = set()
    for section in body.sections:
        if section.course_code.casefold() in seen_codes:      # drop case-variant duplicates
            continue
        seen_codes.add(section.course_code.casefold())
        conn.execute("INSERT OR IGNORE INTO courses(faculty_id, course_code, course_title) VALUES (?,?,?)",
                     (fid, section.course_code, section.course_title))
    audit(conn, fid, "ACCOUNT_CREATED", detail={"username": body.username})
    sign_in(response, "portal", fid)
    return {"ok": True}


@router.post("/auth/login")
def portal_login(body: PortalLoginIn, request: Request, response: Response,
                 conn: sqlite3.Connection = DB):
    key = f"portal:{client_ip(request)}:{body.username.lower()}"
    limiter.check(key)
    row = conn.execute("SELECT * FROM faculty WHERE username=? COLLATE NOCASE", (body.username,)).fetchone()
    if not row or not verify_secret(row["password_hash"], body.password):
        limiter.fail(key)
        raise HTTPException(401, "Incorrect username or password.")
    limiter.ok(key)
    sign_in(response, "portal", row["faculty_id"], remember=body.remember)
    audit(conn, row["faculty_id"], "PORTAL_LOGIN")
    return {"user": public_user(dict(row))}


@router.post("/auth/logout")
def portal_logout(response: Response):
    sign_out(response, "portal")
    return {"ok": True}


@router.get("/auth/me")
def portal_me(user: dict = Depends(portal_user)):
    return {"user": public_user(user)}
