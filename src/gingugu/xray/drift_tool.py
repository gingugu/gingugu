"""``code_xray`` action ``drift`` and ``gingugu xray drift``: X4 drift for a range.

``A..B`` compares ``merge-base(A, B)`` with ``B``; a single ref compares that
ref with the working tree. Answered where the checkout is, like ``brief``: the
brain is never asked, and the answer holds no client path.
"""

from __future__ import annotations

from pathlib import Path

from . import drift, hook_common, local, scan
from .brief import _check_range
from .hook_common import _show

ACTIONS = ("drift",)
MAX_LIMIT = 100
MAX_CHARS = 8800
CAVEAT = (
    "Import-based: a cycle is load-time imports only (not lazy or TYPE_CHECKING); "
    "a rename shows as a removed file plus an added one."
)


def _sides(rev_range: str) -> tuple[str, str | None]:
    """(base side, tip side) of a range; the tip is None for a single ref. An
    empty side is HEAD, as git reads ``..B``. Nothing here reaches git."""
    _check_range(rev_range)
    if len(rev_range) > drift.MAX_REF_CHARS:
        raise ValueError(f"range must be at most {drift.MAX_REF_CHARS} characters")
    for sep in ("...", ".."):
        if sep in rev_range:
            left, _, right = rev_range.partition(sep)
            sides = (left or "HEAD", right or "HEAD")
            break
    else:
        sides = (rev_range, None)
    if any(s.startswith("-") for s in sides if s):
        raise ValueError("range must be a git revision range, e.g. main..HEAD")
    return sides


def _resolve(root: Path, rev_range: str) -> tuple[str, str | None]:
    """(base sha, head sha or None for the working tree)."""
    left, right = _sides(rev_range)
    base = scan.resolve_commit(root, left, drift.GIT_TIMEOUT_S)
    if right is None:
        return base, None
    tip = scan.resolve_commit(root, right, drift.GIT_TIMEOUT_S)
    found = scan.git(root, "merge-base", base, tip, timeout=drift.GIT_TIMEOUT_S)
    fork = found.stdout.decode().strip()
    if found.returncode != 0 or not fork:
        raise scan.XrayError(f"{rev_range} has no common ancestor")
    return fork, tip


def _page(data: dict, n: int) -> dict:
    """The lists cut to ``n``; ``totals`` keeps the full counts."""
    cycles, top = data["cycles"], data["top"]
    totals = {
        "cycles_new": len(cycles["new"]),
        "cycles_broken": len(cycles["broken"]),
        "cycles_grown": len(cycles["grown"]),
        "cross_area": len(data["cross_area"]),
        "edges_added": len(data["edges"]["added"]),
        "edges_removed": len(data["edges"]["removed"]),
        "files_added": len(data["files"]["added"]),
        "files_removed": len(data["files"]["removed"]),
        "fan_in": len(data["fan_in"]),
    }
    return {
        "cycles": {k: v[:n] for k, v in cycles.items()},
        "top": {**top, "entered": top["entered"][:n], "left": top["left"][:n]},
        "cross_area": data["cross_area"][:n],
        "edges": {k: v[:n] for k, v in data["edges"].items()},
        "files": {k: v[:n] for k, v in data["files"].items()},
        "fan_in": data["fan_in"][:n],
        "totals": totals,
    }


def answer(path: str | None, rev_range: str | None, limit: int = 20) -> dict:
    """Drift over ``rev_range``. Raises ``ValueError`` for a missing or unsafe
    range and ``XrayError`` for an unknown ref."""
    from ..config import load_config

    if not rev_range:
        raise ValueError("range is required for drift, e.g. main..HEAD or HEAD")
    root = local.root(path)
    base, head = _resolve(root, rev_range)
    state = load_config().db_path.parent / "hook-sessions"
    cache = state / f"xray-drift-parse-{hook_common._digest(root)}.json"
    old = drift.snapshot(root, base, cache)
    new = drift.snapshot(root, head, cache)
    data = {
        "ok": True,
        "range": rev_range,
        "base": base,
        "head": head,
        **_page(drift.diff(old, new), min(max(0, limit), MAX_LIMIT)),
        "caveat": CAVEAT,
    }
    return {**data, "text": render(data, root.name)}


def _names(label: str, items: list[str], total: int) -> list[str]:
    if not items:
        return []
    more = f" (+{total - len(items)} more)" if total > len(items) else ""
    return [f"{label} ({total}){more}:", *[f"- {_show(p)}" for p in items]]


def _cycle_lines(cycles: dict, totals: dict) -> list[str]:
    def show(members: list[str]) -> str:
        return " <-> ".join(_show(p) for p in members)

    out = []
    for key, word in (("new", "New"), ("broken", "Broken")):
        if cycles[key]:
            out.append(f"{word} load-time cycles ({totals['cycles_' + key]}):")
            out += [f"- {show(c)}" for c in cycles[key]]
    if cycles["grown"]:
        out.append(f"Grown load-time cycles ({totals['cycles_grown']}):")
        out += [f"- {show(c['before'])} -> {show(c['after'])}" for c in cycles["grown"]]
    return out


def render(data: dict, name: str) -> str:
    """The text form, headed ``GINGUGU X-RAY DRIFT:``; every name quoted."""
    t, top = data["totals"], data["top"]
    head = (
        f"GINGUGU X-RAY DRIFT: {_show(name)} - {_show(data['range'])}: "
        f"{t['files_added']} files added, {t['files_removed']} removed; "
        f"{t['edges_added']} imports added, {t['edges_removed']} removed"
    )
    lines = _cycle_lines(data["cycles"], t)
    if data["cross_area"]:
        lines.append(f"First dependencies between areas ({t['cross_area']}):")
        lines += [f"- {_show(r['from'])} -> {_show(r['to'])}" for r in data["cross_area"]]
    for key, word in (("entered", "entered"), ("left", "left")):
        if top[key]:
            lines.append(f"Top {top['k']} by rank, {word}: " + ", ".join(map(_show, top[key])))
    if data["fan_in"]:
        lines.append("Importers grown:")
        lines += [f"- {_show(r['path'])} ({r['before']} -> {r['after']})" for r in data["fan_in"]]
    lines += _names("Files added", data["files"]["added"], t["files_added"])
    lines += _names("Files removed", data["files"]["removed"], t["files_removed"])
    if not lines:
        lines = ["No architectural drift."]
    text = "\n".join([head, *lines])
    if len(text) > MAX_CHARS:
        cut = text.rfind("\n", 0, MAX_CHARS)
        text = text[: cut if cut > 0 else MAX_CHARS]
    return text
