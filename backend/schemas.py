"""Request models and shared serializers for the API.

Keeping the models here means the routers only contain route logic and the same
validation rules (name, e-mail, password, PIN) are applied everywhere.
"""
from typing import Annotated, Any, Mapping

from pydantic import AfterValidator, BaseModel, BeforeValidator, Field

from .config import settings


def _strip(value: Any) -> Any:
    """Trim text before any pattern/length check. Non-strings are untouched."""
    return value.strip() if isinstance(value, str) else value


def _full_name(value: str) -> str:
    value = value.strip()
    if len(value) < 2:
        raise ValueError("Enter your full name.")
    return value


def _section_code(value: str) -> str:
    value = value.strip()
    if not value:
        raise ValueError("Enter a section name.")
    return value


def _identifier(value: str) -> str:
    value = value.strip()
    if not value:
        raise ValueError("Enter your username or email.")
    return value


# ---------- reusable field types ----------
Email = Annotated[str, BeforeValidator(_strip),
                  Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=120)]
FullName = Annotated[str, AfterValidator(_full_name), Field(max_length=80)]
SectionCode = Annotated[str, AfterValidator(_section_code), Field(max_length=40)]
CourseTitle = Annotated[str, AfterValidator(_strip), Field(max_length=120)]
Department = Annotated[str, AfterValidator(_strip), Field(max_length=80)]
Identifier = Annotated[str, AfterValidator(_identifier), Field(max_length=120)]
Username = Annotated[str, BeforeValidator(_strip),
                     Field(pattern=r"^[A-Za-z0-9_.-]{3,32}$")]
LoginUsername = Annotated[str, BeforeValidator(_strip), Field(min_length=1, max_length=64)]
Password = Annotated[str, Field(min_length=8, max_length=128)]
Pin = Annotated[str, Field(pattern=r"^\d{6}$")]


# ---------- account / authentication ----------
class SectionIn(BaseModel):
    course_code: SectionCode
    course_title: CourseTitle = ""


class RegisterIn(BaseModel):
    full_name: FullName
    email: Email
    username: Username
    department: Department = ""
    password: Password
    pin: Pin
    sections: list[SectionIn] = Field(default_factory=list, max_length=20)
    invite_code: str = ""


class PortalLoginIn(BaseModel):
    username: LoginUsername
    password: str = Field(max_length=128)
    remember: bool = False        # keep the portal signed in for PORTAL_REMEMBER_DAYS


class KioskLoginIn(BaseModel):
    pin: Pin | None = None
    username: LoginUsername | None = None
    password: str | None = Field(None, max_length=128)


class ProfileIn(BaseModel):
    full_name: FullName
    email: Email
    department: Department = ""


class SecurityIn(BaseModel):
    current_password: str = Field(max_length=128)
    new_password: str | None = Field(None, min_length=8, max_length=128)
    new_pin: Pin | None = None


class RosterIn(BaseModel):
    csv_text: str = Field(max_length=200_000)


# ---------- password reset ----------
class ResetRequestIn(BaseModel):
    identifier: Identifier     # username or email


class ResetConfirmIn(BaseModel):
    token: str = Field(min_length=10, max_length=200)
    new_password: Password


class ResetPinIn(BaseModel):
    username: LoginUsername
    pin: Pin
    new_password: Password


# ---------- kiosk ----------
class BatchIn(BaseModel):
    course_id: int
    assessment_type: str = Field(min_length=1, max_length=60)
    expected_count: int = Field(ge=1, le=settings.MAX_PAPERS_PER_BATCH)


class FaultIn(BaseModel):
    kind: str


# ---------- portal ----------
class VerifyIn(BaseModel):
    student_id: int
    score: float = Field(ge=0, le=100)   # matches results.max_score, which defaults to 100


class RejectIn(BaseModel):
    reason: str = Field(default="", max_length=200)


class RetentionIn(BaseModel):
    days: int = Field(ge=1, le=3650)


# ---------- assistant ----------
class AskIn(BaseModel):
    prompt: str = Field(min_length=2, max_length=500)


# ---------- serializers ----------
_PUBLIC_FIELDS = ("faculty_id", "username", "full_name", "email", "department", "role")


def public_user(user: Mapping[str, Any]) -> dict:
    """The fields of a faculty row that are safe to send to the browser."""
    return {key: user[key] for key in _PUBLIC_FIELDS}
