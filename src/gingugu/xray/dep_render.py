"""Text for ``code_xray deps``: one line per package, versions and lock depth included."""

from __future__ import annotations

from .hook_common import _show

MAX_CHARS = 8800
SHOWN = 3


def _fit(lines: list[str]) -> str:
    text = "\n".join(lines)
    if len(text) <= MAX_CHARS:
        return text
    cut = text.rfind("\n", 0, MAX_CHARS)  # whole lines, never one cut mid-way
    return text[: cut if cut > 0 else MAX_CHARS]


def _where(locs: list[dict]) -> str:
    shown = ", ".join(f"{_show(w['path'])}:{w['line']}" for w in locs[:SHOWN])
    return shown + (f" (+{len(locs) - SHOWN} more)" if len(locs) > SHOWN else "")


def _count(n: int, what: str) -> str:
    return f"{n} {what} file" + ("" if n == 1 else "s")


def _row_line(r: dict) -> str:
    where = f"declared in {_where(r['declared_in'])}" if r["declared_in"] else ""
    name = _show(r["name"])
    if r.get("versions"):
        name += "@" + ",".join(_show(v) for v in r["versions"])
    if r["flag"] is None:
        pulls = f", pulls in {r['transitive']}" if r.get("transitive") else ""
        used = r.get("used_as")
        if used and not r["importers"]:
            at = f"{_show(used['path'])}:{used['line']}"
            return f"- {name}: {where}, not imported, used as {used['how']} ({at})"
        return f"- {name}: {where}, imported by {_count(r['source_importers'], 'source')}{pulls}"
    parts = [where] if where else []
    if r.get("via"):
        said = "locked via " + "/".join(_show(v) for v in r["via"])
        if (r.get("depth") or 0) > 1:
            said += f" at depth {r['depth']}"
        parts.append(said)
    if r["importers"]:
        parts.append(f"imported by {r['importers']} {'file' if r['importers'] == 1 else 'files'}")
    return f"- {name}: {r['flag']}" + (f" ({', '.join(parts)})" if parts else "")


def render(data: dict, name: str) -> str:
    """Compact text for an agent; every path and name is quoted by ``_show``."""
    if "files" in data:
        lines = [
            f"GINGUGU X-RAY DEPS: {_show(name)} - packages of {len(data['files'])} named files"
        ]
        for f in data["files"]:
            lines.append(f"- {_show(f['path'])}" + ("" if f["packages"] else ": none"))
            lines.extend("  " + _row_line(r) for r in f["packages"])
        return _fit(lines)
    t = data["totals"]
    locked = ""
    if t.get("locked"):
        n, k = t["locked"], len(t["lockfiles"])
        locked = (
            f" {n} package{'' if n == 1 else 's'} locked in {k} lockfile{'' if k == 1 else 's'}."
        )
    lines = [
        f"GINGUGU X-RAY DEPS: {_show(name)} - {t['packages']} packages, {t['not_declared']} "
        f"imported but not declared, {t['dev_in_source']} dev dependencies imported by source, "
        f"{t['imported_nowhere']} declared but imported nowhere.{locked} One-sided first:"
    ]
    lines.extend(_row_line(r) for r in data["packages"])
    return _fit(lines)
