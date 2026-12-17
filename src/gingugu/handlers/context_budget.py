"""Fit a ``memory_context`` payload inside ``max_chars``.

Claude Code spills a tool result past ~50K chars to a file the agent then has to
read in pieces, so an oversized session-start load defeats its own purpose.
Trimming is ordered cheapest-loss first and stops as soon as the payload fits.
"""

from __future__ import annotations

import json

DEFAULT_MAX_CHARS = 40_000
TAG_CAP = 5


def _size(payload: dict) -> int:
    return len(json.dumps(payload))


def _shape(entries: list[dict], *, drop_ns: bool, cap_tags: bool) -> list[dict]:
    out = []
    for entry in entries:
        entry = dict(entry)
        if drop_ns:
            entry.pop("namespace_id", None)
        if cap_tags and isinstance(entry.get("tags"), list):
            entry["tags"] = entry["tags"][:TAG_CAP]
        out.append(entry)
    return out


def fit_payload(payload: dict, is_pin: list[bool], max_chars: int) -> dict:
    """Return ``payload`` trimmed to ``max_chars`` where the exempt part allows.

    Order: drop ``namespace_id``, cap tags, then drop ranked memories from the
    tail. Pins and the ``resume`` field are never dropped. ``is_pin`` runs
    parallel to ``payload["memories"]``. The ``truncated`` / ``over_budget``
    keys are part of the measured payload, so the fit accounts for them.
    """
    if _size(payload) <= max_chars:
        return payload
    entries: list[dict] = payload["memories"]

    def build(keep: list[int], drop_ns: bool, cap_tags: bool, **extra: dict) -> dict:
        shaped = _shape([entries[i] for i in keep], drop_ns=drop_ns, cap_tags=cap_tags)
        report = {
            "dropped": len(entries) - len(keep),
            "fields": ["namespace_id"] if drop_ns else [],
            "tags_capped_at": TAG_CAP if cap_tags else None,
        }
        return {**payload, "count": len(shaped), "memories": shaped, "truncated": report, **extra}

    keep = list(range(len(entries)))
    for drop_ns, cap_tags in ((True, False), (True, True)):
        candidate = build(keep, drop_ns, cap_tags)
        if _size(candidate) <= max_chars:
            return candidate

    # Ranked memories go from the tail; pins sit at the front and stay.
    for idx in [i for i in reversed(keep) if not is_pin[i]]:
        keep.remove(idx)
        candidate = build(keep, True, True)
        if _size(candidate) <= max_chars:
            return candidate

    # Only pins and the resume remain, and they alone overflow.
    pinned = candidate["memories"]
    over = {
        "max_chars": max_chars,
        "pinned_chars": len(json.dumps(pinned)),
        "resume_chars": len(json.dumps(payload.get("resume", {}))),
    }
    return build(keep, True, True, over_budget=over)
