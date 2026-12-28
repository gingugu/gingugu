"""``gingugu hook compact`` - forget what this session was already shown.

The prompt hook injects a memory once per session, a tripwire denies once per
session and X-ray says each thing once per session, because the text is then in
context. Compaction drops that text but keeps the session id, so without this all
three stay quiet about something the agent can no longer see. Claude Code fires
SessionStart with ``source: compact`` when it is done, and the shipped
``session_start.py`` passes that payload here.

Board mail keeps its list: a post shown again would read as a new one, and it is
still in the inbox. Never raises and never prints: SessionStart output goes into
the agent's context.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path


def forget_shown(db_path: Path, session_id: str) -> None:
    """Drop the session's recall, tripwire and X-ray records; the next hook starts afresh."""
    from gingugu_xray import shown

    from . import prompt_hook, tool_hook

    for path in (
        prompt_hook.state_path(db_path, session_id),
        tool_hook.state_path(db_path, session_id),
    ):
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass  # one list that will not go must not keep the rest
    shown.forget(db_path.parent / "hook-sessions", session_id)


def main() -> int:
    try:
        payload = json.loads(sys.stdin.read() or "{}")
        if isinstance(payload, dict) and payload.get("source") == "compact":
            session_id = payload.get("session_id")
            if isinstance(session_id, str) and session_id:
                from .config import load_config

                forget_shown(load_config().db_path, session_id)
    except Exception:  # noqa: BLE001 - a hook must never break the session
        pass
    return 0
