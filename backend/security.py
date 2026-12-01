"""Password/PIN hashing, session tokens and login throttling."""
import hashlib
import hmac
import secrets
import time
from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import HTTPException

from .config import settings

_hasher = PasswordHasher()
COOKIES = {"portal": "sd_portal", "kiosk": "sd_kiosk"}


def hash_secret(value: str) -> str:
    return _hasher.hash(value)


def verify_secret(stored: str, value: str) -> bool:
    try:
        return _hasher.verify(stored, value)
    except (VerificationError, InvalidHashError):
        return False


def pin_lookup(pin: str) -> str:
    """Keyed fingerprint so the kiosk can find an account from a PIN without scanning every hash."""
    return hmac.new(settings.SECRET_KEY.encode(), pin.encode(), hashlib.sha256).hexdigest()


def make_token(faculty_id: int, scope: str,
               ttl: timedelta | None = None) -> tuple[str, int]:
    """Issue a signed session token. `ttl` overrides the scope's default lifetime."""
    if ttl is None:
        ttl = (timedelta(hours=settings.PORTAL_SESSION_HOURS) if scope == "portal"
               else timedelta(minutes=settings.KIOSK_SESSION_MINUTES))
    exp = datetime.now(timezone.utc) + ttl
    token = jwt.encode({"sub": str(faculty_id), "scope": scope, "exp": exp},
                       settings.SECRET_KEY, algorithm="HS256")
    return token, int(ttl.total_seconds())


def new_reset_token() -> tuple[str, str]:
    """A one-time password-reset token: (raw value for the email link, sha256 to store)."""
    raw = secrets.token_urlsafe(32)
    return raw, hash_token(raw)


def hash_token(raw: str) -> str:
    """Fingerprint a reset token so a leaked database copy can't be replayed."""
    return hashlib.sha256(raw.encode()).hexdigest()


def read_token(token: str, scope: str) -> int | None:
    try:
        data = jwt.decode(token, settings.SECRET_KEY, algorithms=["HS256"])
    except jwt.PyJWTError:
        return None
    return int(data["sub"]) if data.get("scope") == scope else None


class LoginLimiter:
    """Blocks a client after too many failed sign-ins (in memory, per process).

    Entries are pruned periodically so a stream of unique usernames cannot grow
    the dictionary without bound.
    """

    _SWEEP_EVERY = 60.0
    _FAILURE_TTL = max(300.0, settings.LOCKOUT_SECONDS * 4)

    def __init__(self) -> None:
        self._fails: dict[str, tuple[int, float, float]] = {}
        self._last_sweep = 0.0

    def _sweep(self, now: float) -> None:
        if now - self._last_sweep < self._SWEEP_EVERY:
            return
        self._last_sweep = now
        for key, (_, locked_until, last_seen) in list(self._fails.items()):
            if locked_until <= now and now - last_seen > self._FAILURE_TTL:
                self._fails.pop(key, None)

    def check(self, key: str) -> None:
        now = time.time()
        self._sweep(now)
        entry = self._fails.get(key)
        if not entry:
            return
        _, locked_until, last_seen = entry
        if locked_until > now:
            wait = int(locked_until - now) + 1
            raise HTTPException(429, detail={"message": "Too many attempts.", "retry_after": wait})
        if now - last_seen > self._FAILURE_TTL:
            self._fails.pop(key, None)

    def fail(self, key: str) -> None:
        now = time.time()
        count, _, _ = self._fails.get(key, (0, 0.0, now))
        count += 1
        locked = now + settings.LOCKOUT_SECONDS if count >= settings.MAX_LOGIN_FAILURES else 0.0
        self._fails[key] = (0 if locked else count, locked, now)

    def ok(self, key: str) -> None:
        self._fails.pop(key, None)


limiter = LoginLimiter()
