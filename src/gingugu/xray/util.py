"""Two small spellings X-ray shares with gingugu, kept here so it imports neither.

Both must stay byte-identical to gingugu's own: the stamp is what the memory DB
stores everywhere, and the session name is how every hook finds the same state.
"""

from __future__ import annotations

import hashlib
import re
from datetime import UTC, datetime

_SAFE_ID = re.compile(r"[A-Za-z0-9_-][A-Za-z0-9._-]{0,127}")


def utcnow_iso() -> str:
    """Now, UTC, ISO-8601 and timezone-aware."""
    return datetime.now(UTC).isoformat()


def safe_session(session_id: str) -> str:
    """A session id fit for a filename: UUIDs pass, anything else is hashed
    rather than trusted to stay inside the state directory."""
    if not session_id:
        return "unknown"
    if _SAFE_ID.fullmatch(session_id):
        return session_id
    return hashlib.sha256(session_id.encode("utf-8", "replace")).hexdigest()[:32]
