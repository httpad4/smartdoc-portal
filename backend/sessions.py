"""Cookie-session helpers shared by the portal and kiosk sign-in endpoints."""
from datetime import timedelta

from fastapi import Request, Response

from .config import settings
from .security import COOKIES, make_token


def sign_in(response: Response, scope: str, faculty_id: int, remember: bool = False) -> None:
    """Issue a signed session cookie for `scope` ("portal" or "kiosk")."""
    ttl = timedelta(days=settings.PORTAL_REMEMBER_DAYS) if remember and scope == "portal" else None
    token, max_age = make_token(faculty_id, scope, ttl)
    response.set_cookie(COOKIES[scope], token, max_age=max_age, httponly=True,
                        samesite="lax", secure=settings.COOKIE_SECURE, path="/")


def sign_out(response: Response, scope: str) -> None:
    response.delete_cookie(COOKIES[scope], path="/")


def client_ip(request: Request) -> str:
    """A stable key for login throttling, even when the client address is unknown."""
    return request.client.host if request.client else "unknown"
