"""Small filesystem and formatting helpers."""
import stat
from datetime import datetime, timezone
from os import stat_result
from pathlib import Path


def utc_timestamp(seconds: float | None = None) -> str:
    """Return an ISO 8601 timestamp with a UTC offset."""
    if seconds is None:
        return datetime.now(timezone.utc).isoformat()
    return datetime.fromtimestamp(seconds, timezone.utc).isoformat()


def is_link(info: stat_result) -> bool:
    """Identify symbolic links and Windows reparse points, including junctions."""
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def expand_user_path(path: Path) -> Path:
    """Expand a home-directory prefix or raise a user-facing path error."""
    try:
        return path.expanduser()
    except RuntimeError as error:
        raise ValueError(f"Could not resolve the home directory in {path}") from error


def format_size(size: int) -> str:
    """Format a byte count with binary units."""
    value = float(size)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if value < 1024 or unit == "TiB":
            return f"{size} B" if unit == "B" else f"{value:.2f} {unit}"
        value /= 1024
    raise AssertionError("Missing size unit")
