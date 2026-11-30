"""Small reusable helper functions."""
import re
from datetime import datetime
import time
import uuid


def safe_filename(text: str) -> str:
    """Turn a pytest node name such as 'test_x[Network Explorer]' into a safe file name."""
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", text).strip("_")


def timestamp() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def unique(prefix: str) -> str:
    """Avoid name collisions across re-runs."""
    return f"{prefix}_{uuid.uuid4().hex[:6]}"

def unique_with_length(length: int, filler: str = "Q") -> str:
    """Unique name of EXACTLY `length` characters (suffix replaces filler)."""
    suffix = unique("")
    body_len = length - len(suffix)
    if body_len < 1:
        return suffix[:length]
    return (filler * body_len) + suffix


def unique_numeric(base: str = "20260") -> str:
    """Unique numeric-only name: base digits + 6 time-derived digits."""
    return f"{base}{int(time.time_ns()) % 1_000_000:06d}"


def padded_name(base: str, length: int) -> str:
    """
    Name of exactly `length` characters that still ends with a unique suffix.

    The first `length - len(suffix)` characters of `base` are kept, so `base`
    must be at least that long (e.g. ``FILLER * length`` or a long display text).
    Unlike `unique_with_length`, the visible prefix comes from `base` itself.
    """
    suffix = unique("")
    return base[: length - len(suffix)] + suffix


# Backwards-compatible aliases (these helpers used to be "private" but were
# imported by several test modules).
_unique_with_length = unique_with_length
_unique_numeric = unique_numeric
