"""Central configuration. Every value can be overridden with an environment variable
(see .env.example). Nothing secret is hard-coded."""
import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"


def _bool(name: str, default: bool) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


def _secret_key(data_dir: Path) -> str:
    """Use SECRET_KEY from the environment, otherwise create one once and keep it on disk."""
    env = os.getenv("SECRET_KEY")
    if env:
        return env
    key_file = data_dir / "secret.key"
    if not key_file.exists():
        key_file.write_text(secrets.token_urlsafe(48))
        key_file.chmod(0o600)
    return key_file.read_text().strip()


def load_env_file(path: Path = BASE_DIR / ".env") -> bool:
    """Load KEY=VALUE pairs from a .env file next to the project (optional dependency).

    Values already present in the real environment win, so systemd's EnvironmentFile
    and shell exports keep working. Returns True when a file was loaded.
    """
    try:
        from dotenv import load_dotenv
    except ImportError:                      # python-dotenv is optional
        return False
    return bool(load_dotenv(path))


# Read .env (if present) before any setting below is evaluated.
load_env_file()


class Settings:
    DATA_DIR = Path(os.getenv("SMARTDOC_DATA_DIR", BASE_DIR / "data"))
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    DB_PATH = Path(os.getenv("DB_PATH", DATA_DIR / "smartdoc.db"))
    IMAGE_DIR = Path(os.getenv("IMAGE_DIR", DATA_DIR / "images"))
    IMAGE_DIR.mkdir(parents=True, exist_ok=True)
    SECRET_KEY = _secret_key(DATA_DIR)

    # Sessions
    COOKIE_SECURE = _bool("COOKIE_SECURE", False)      # set true behind HTTPS
    PORTAL_SESSION_HOURS = float(os.getenv("PORTAL_SESSION_HOURS", "8"))
    PORTAL_REMEMBER_DAYS = int(os.getenv("PORTAL_REMEMBER_DAYS", "30"))   # "Remember me"
    KIOSK_SESSION_MINUTES = float(os.getenv("KIOSK_SESSION_MINUTES", "30"))

    # Account sign-up. If REGISTRATION_CODE is set, new accounts must enter it.
    REGISTRATION_OPEN = _bool("REGISTRATION_OPEN", True)
    REGISTRATION_CODE = os.getenv("REGISTRATION_CODE", "")

    # Login protection
    MAX_LOGIN_FAILURES = int(os.getenv("MAX_LOGIN_FAILURES", "5"))
    LOCKOUT_SECONDS = int(os.getenv("LOCKOUT_SECONDS", "60"))

    # Password reset ("Forgot password?"). A kiosk-PIN reset needs no extra setup;
    # the "email me a link" option only appears when SMTP_HOST below is set.
    RESET_TOKEN_MINUTES = int(os.getenv("RESET_TOKEN_MINUTES", "30"))
    # Public address used in emailed links, e.g. https://smartdoc.school.edu
    # (leave empty to build the link from the incoming request).
    PORTAL_BASE_URL = os.getenv("PORTAL_BASE_URL", "").rstrip("/")

    # Email (SMTP) for reset links and other notifications. Empty SMTP_HOST disables email resets.
    SMTP_HOST = os.getenv("SMTP_HOST", "")
    SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
    SMTP_USER = os.getenv("SMTP_USER", "")
    SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
    SMTP_STARTTLS = _bool("SMTP_STARTTLS", True)      # upgrade to TLS on port 587
    SMTP_SSL = _bool("SMTP_SSL", False)               # implicit TLS on port 465
    SMTP_FROM = os.getenv("SMTP_FROM", "") or os.getenv("SMTP_USER", "") or "smartdoc@localhost"
    SMTP_TIMEOUT = float(os.getenv("SMTP_TIMEOUT", "10"))

    # Scanner hardware. "simulated" needs no Arduino; replace services/hardware.py
    # with a serial implementation for the real machine (see README).
    SIMULATE_HARDWARE = _bool("SIMULATE_HARDWARE", True)
    SIM_SHEET_SECONDS = float(os.getenv("SIM_SHEET_SECONDS", "1.5"))
    MAX_PAPERS_PER_BATCH = int(os.getenv("MAX_PAPERS_PER_BATCH", "50"))
    REVIEW_THRESHOLD = float(os.getenv("REVIEW_THRESHOLD", "0.85"))

    # AI assistant (optional). Without a key it falls back to built-in question templates.
    ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
    LLM_MODEL = os.getenv("LLM_MODEL", "claude-sonnet-5-5")

    # FR-17 cloud validation agent. Disabled unless CLOUD_AGENT_URL is set, so the
    # offline kiosk demo keeps working. Set the URL (and key) to enable the cloud
    # boundary; the pipeline then validates every confident, matched page.
    CLOUD_AGENT_URL = os.getenv("CLOUD_AGENT_URL", "").rstrip("/")
    CLOUD_AGENT_API_KEY = os.getenv("CLOUD_AGENT_API_KEY", "")
    CLOUD_AGENT_MODEL = os.getenv("CLOUD_AGENT_MODEL", "opencode-go")
    CLOUD_AGENT_TIMEOUT = float(os.getenv("CLOUD_AGENT_TIMEOUT", "20"))
    CLOUD_AGENT_SCHEMA_RETRIES = int(os.getenv("CLOUD_AGENT_SCHEMA_RETRIES", "1"))
    CLOUD_AGENT_CONFIDENCE_THRESHOLD = float(
        os.getenv("CLOUD_AGENT_CONFIDENCE_THRESHOLD", "0.80"))
    CLOUD_AGENT_ENABLED = _bool("CLOUD_AGENT_ENABLED", bool(CLOUD_AGENT_URL))

    DEFAULT_RETENTION_DAYS = int(os.getenv("RETENTION_DAYS", "180"))


settings = Settings()
