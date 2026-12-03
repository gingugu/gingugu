"""``gingugu harness --attribution TEXT``: Claude Code's commit and PR signature.

Claude Code reads ``attribution: {"commit": ..., "pr": ...}`` from the user-level
``settings.json`` and tells every session (minions too) to end commits and PRs
with exactly that text; an empty string drops the line. A persona signature kept
only in memory loses to the harness's own reminder, so this writes the key.

Written only on request, one key merged, ``settings.json.bak`` first; a file
that does not parse, or an ``attribution`` that is not an object, is left alone.
"""

from __future__ import annotations

import json
from pathlib import Path

from . import settings as _user

FIELDS = ("commit", "pr")


def init_user_attribution(text: str, *, dry_run: bool, path: Path | None = None) -> list[str]:
    """Set ``attribution.commit`` and ``.pr`` to ``text`` ("" clears both)."""
    path = path or _user.user_settings_path()
    try:
        raw = path.read_text(encoding="utf-8") if path.exists() else None
        data = json.loads(raw) if raw else {}
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return [f"  WARNING: {path} does not parse; attribution not set"]
    current = data.get("attribution") if isinstance(data, dict) else None
    if not isinstance(data, dict) or (current is not None and not isinstance(current, dict)):
        return [f"  WARNING: {path} has no usable attribution object; attribution not set"]
    shown = json.dumps(text, ensure_ascii=False)
    if all((current or {}).get(f) == text for f in FIELDS):
        return [f"  attribution already {shown} (no change) {path}"]
    verb = "clear attribution" if text == "" else f"set attribution to {shown}"
    if dry_run:
        return [f"  would {verb} in {path}"]
    data["attribution"] = {**(current or {}), **{f: text for f in FIELDS}}
    if raw is not None:
        path.with_name("settings.json.bak").write_text(raw, encoding="utf-8")
    path.parent.mkdir(parents=True, exist_ok=True)
    # ASCII escapes, like every other settings writer here: gingugu's own readers use the
    # platform encoding, and raw UTF-8 would not decode under Windows' cp1252.
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    note = " (backed up existing to settings.json.bak)" if raw is not None else ""
    done = "cleared attribution" if text == "" else f"set attribution to {shown}"
    return [f"  {done} in {path}{note}"]
