"""Safe access to files stored under the configured image directory."""
from pathlib import Path

from ..config import settings


def image_path(relative: str | None) -> Path | None:
    """Resolve a database value to a file inside IMAGE_DIR, or None if it escapes."""
    if not relative:
        return None
    base = settings.IMAGE_DIR.resolve()
    try:
        path = (base / relative).resolve()
    except (OSError, ValueError):
        return None
    return path if path != base and base in path.parents else None
