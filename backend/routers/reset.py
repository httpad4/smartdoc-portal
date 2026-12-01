"""Password reset: emailed one-time link or the kiosk PIN."""
import logging
import sqlite3
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request

from ..config import settings
from ..db import DB
from ..deps import audit, clear_resets
from ..schemas import ResetConfirmIn, ResetPinIn, ResetRequestIn
from ..security import (hash_secret, hash_token, limiter, new_reset_token, pin_lookup,
                        verify_secret)
from ..sessions import client_ip
from ..services import email as email_service

router = APIRouter(prefix="/api/auth")
log = logging.getLogger("smartdoc.reset")


def _reset_link(request: Request, token: str) -> str:
    base = settings.PORTAL_BASE_URL or str(request.base_url).rstrip("/")
    return f"{base}/portal/reset.html?token={token}"


def _reset_email(full_name: str, link: str) -> str:
    # Plain ASCII on purpose: the message then travels as 7bit and every mail server accepts it.
    return (f"Hello {full_name},\n\n"
            "Someone asked to reset the SmartDoc password for this account.\n"
            f"Open the link below within {settings.RESET_TOKEN_MINUTES} minutes to choose a new one:\n\n"
            f"{link}\n\n"
            "If this was not you, you can ignore this message: your password stays the same.\n")


@router.post("/reset/request")
def request_password_reset(body: ResetRequestIn, request: Request, conn: sqlite3.Connection = DB):
    """Email a one-time reset link. Always reports success so accounts can't be probed."""
    if not email_service.is_configured():
        raise HTTPException(503, "Email resets aren't set up on this server. Reset with your kiosk PIN instead.")
    row = conn.execute("SELECT * FROM faculty WHERE username=? COLLATE NOCASE OR email=? COLLATE NOCASE",
                       (body.identifier, body.identifier)).fetchone()
    if row and row["email"]:
        raw, token_hash = new_reset_token()
        expires = (datetime.now(timezone.utc) + timedelta(minutes=settings.RESET_TOKEN_MINUTES)).isoformat()
        conn.execute("INSERT INTO password_resets(faculty_id, token_hash, method, expires_at) VALUES (?,?,?,?)",
                     (row["faculty_id"], token_hash, "email", expires))
        try:
            email_service.send_mail(row["email"], "Reset your SmartDoc password",
                                    _reset_email(row["full_name"], _reset_link(request, raw)))
        except Exception as err:                      # rolls back the token; the person is told to retry
            log.warning("password reset email to %s failed: %s", row["email"], err)
            raise HTTPException(502, "The reset email could not be sent. Please try again later.")
        audit(conn, row["faculty_id"], "PASSWORD_RESET_REQUESTED", detail={"method": "email"})
    return {"ok": True}


@router.post("/reset/confirm")
def confirm_password_reset(body: ResetConfirmIn, conn: sqlite3.Connection = DB):
    row = conn.execute("SELECT * FROM password_resets WHERE token_hash=? AND used_at IS NULL",
                       (hash_token(body.token),)).fetchone()
    if not row:
        raise HTTPException(400, "This reset link is invalid or has already been used.")
    if datetime.fromisoformat(row["expires_at"]) < datetime.now(timezone.utc):
        raise HTTPException(400, "This reset link has expired. Request a new one.")
    conn.execute("UPDATE faculty SET password_hash=? WHERE faculty_id=?",
                 (hash_secret(body.new_password), row["faculty_id"]))
    conn.execute("UPDATE password_resets SET used_at=CURRENT_TIMESTAMP WHERE reset_id=?", (row["reset_id"],))
    audit(conn, row["faculty_id"], "PASSWORD_RESET", detail={"method": "email"})
    return {"ok": True}


@router.post("/reset/pin")
def reset_with_pin(body: ResetPinIn, request: Request, conn: sqlite3.Connection = DB):
    """Reset with the kiosk PIN — the second factor every instructor already has. No email needed."""
    key = f"reset:{client_ip(request)}:{body.username.lower()}"
    limiter.check(key)
    row = conn.execute("SELECT * FROM faculty WHERE username=? COLLATE NOCASE", (body.username,)).fetchone()
    if not row or row["pin_lookup"] != pin_lookup(body.pin) or not verify_secret(row["pin_hash"], body.pin):
        limiter.fail(key)
        raise HTTPException(401, "That username and kiosk PIN do not match.")
    limiter.ok(key)
    conn.execute("UPDATE faculty SET password_hash=? WHERE faculty_id=?",
                 (hash_secret(body.new_password), row["faculty_id"]))
    clear_resets(conn, row["faculty_id"])
    audit(conn, row["faculty_id"], "PASSWORD_RESET", detail={"method": "pin"})
    return {"ok": True}
