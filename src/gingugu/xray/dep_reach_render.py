"""Text for ``code_xray deps`` with ``symbol``: the compromise-reach answer, compact."""

from __future__ import annotations

from .dep_render import _fit
from .hook_common import _show

SHOWN = 12  # exposed entries named in the text


def _entry_line(e: dict) -> str:
    path = " > ".join(e["via"]) + (" > ..." if e["via_cut"] else "")
    return (
        f"- {_show(e['name'])} {_show(e['path'])}:{e['line']} -> {_show(e['file'])} "
        f"({e['hops']} hop{'' if e['hops'] == 1 else 's'}: {_show(path)})"
    )


def render(data: dict, repo: str) -> str:
    """Compact text for an agent; every path and name is quoted by ``_show``."""
    pkg, t = data["package"], data["totals"]
    name = _show(f"{pkg['ecosystem']}:{pkg['name']}")
    if not data["found"]:
        return f"GINGUGU X-RAY DEPS REACH: {_show(repo)} - {name} is not in this repo."
    lines = [
        f"GINGUGU X-RAY DEPS REACH: {_show(repo)} - if {name} is compromised: "
        f"{t['carriers']} carrier{'' if t['carriers'] == 1 else 's'}, "
        f"{t['importers']} importing source files ({t['test_importers']} test), "
        f"{t['exposed']} entry points reach them. In those files: {t['sinks']} sinks, "
        f"{t['env']} env reads, {t['tables']} table uses."
    ]
    carried = [f"{_show(c['name'])} (depth {c['depth']})" for c in data["carriers"][:SHOWN]]
    lines.append("Carried by: " + (", ".join(carried) or "nothing"))
    if data["exposed"]:
        lines.append("Exposed entry points, nearest first:")
        lines.extend(_entry_line(e) for e in data["exposed"][:SHOWN])
        if t["exposed"] > SHOWN:
            lines.append(f"  (+{t['exposed'] - SHOWN} more)")
    return _fit(lines)
