"""The note after an edit: who calls what the edit touched, and the tests nearest it.

Called from ``gingugu hook edit`` (PostToolUse) after an ``Edit``, ``Write`` or
``MultiEdit`` of a file in any language X-ray parses. The edit tripwire denies
only a *blind* edit, so this is where an informed one learns what it reached:
for each definition the
new text landed in, the callers in other files and the test files nearest them.
A definition with no cross-file caller says nothing, and each is named once per
session.

It answers from the caches the Read/Grep hooks and the tripwire already built -
the file on disk has just changed, so a fingerprint-checked lookup would rebuild
the whole graph for a number that is only stale in the file just edited. Call
counts are a lower bound: the symbol graph never guesses.

Like every hook it must never break a session: any failure returns None.
"""

from __future__ import annotations

from pathlib import Path

from . import (
    dep_hook,
    docs_hook,
    edit_hook,
    edit_symbols,
    env_hook,
    hook_common,
    ledger,
    literals,
    rank,
    route_hook,
    surface_hook,
    symbols,
    table_hook,
)
from .hook_common import _claim, _show
from .lang import is_test
from .scan import XrayError

HEADER = "GINGUGU X-RAY after edit (calls, a lower bound):"
MAX_DEFS = 3
_NAMED = 3
_MAX_CHARS = 8800


def _news(payload: dict) -> list[str] | None:
    """The new strings of an Edit or MultiEdit; None for a Write or anything else."""
    tool_input = payload.get("tool_input", {})
    if payload.get("tool_name") == "Edit":
        found = [tool_input.get("new_string")]
    elif payload.get("tool_name") == "MultiEdit" and isinstance(tool_input.get("edits"), list):
        found = [e.get("new_string") for e in tool_input["edits"] if isinstance(e, dict)]
    else:
        return None
    return [n for n in found if isinstance(n, str) and n]


def _quals(sym: symbols.Symbols, rel: str, text: str, news: list[str]) -> list[str]:
    """The definitions the new strings now sit in, first seen first, each once."""
    out: list[str] = []
    text = text.replace("\r\n", "\n")  # line endings are compared, not their bytes
    for new in (n.replace("\r\n", "\n") for n in news):
        i = text.find(new)
        if i < 0:
            continue
        start = text.count("\n", 0, i) + 1
        end = start + new.rstrip("\n").count("\n")
        out += [q for q in symbols.enclosing(sym, rel, start, end) if q not in out]
    return out


def _tests(found: dict, rel: str) -> list[str]:
    """Distinct test files among everything that reaches the definition, nearest first."""
    nearest: dict[str, int] = {}
    for row in found["reach"]:
        if is_test(row["path"]):
            nearest[row["path"]] = min(row["hops"], nearest.get(row["path"], row["hops"]))
    rows = [{"path": p, "hops": h} for p, h in nearest.items()]
    return hook_common.nearest_tests(rows, seed=rel)


def _line(qual: str, found: dict, rel: str) -> tuple[str, list[str]] | None:
    """(the definition's line, its tests), or None without a cross-file caller."""
    others = [d for d in found["direct"] if d["path"] != rel]
    if not others:
        return None
    files = {d["path"] for d in others}
    n = len(others)
    named = ", ".join(f"{_show(d['path'])}:{symbols.label(d['symbol'])}" for d in others[:_NAMED])
    more = f" (+{n - _NAMED} more)" if n > _NAMED else ""
    text = (
        f"`{symbols.label(qual)}` (L{found['line']}): {n} caller{'' if n == 1 else 's'} "
        f"in {len(files)} other file{'' if len(files) == 1 else 's'} - {named}{more}."
    )
    tests = _tests(found, rel)
    if tests:
        text += f" Tests: {hook_common.named(tests, _NAMED)}."
    return text, tests


def _read(root: Path, rel: str) -> str | None:
    with open(root / rel, "rb") as handle:
        data = handle.read(edit_symbols.MAX_READ_BYTES + 1)
    if len(data) > edit_symbols.MAX_READ_BYTES:
        return None
    return data.decode("utf-8", errors="replace")


def _import_tests(root: Path, rel: str, state_dir: Path) -> list[str]:
    """The tests nearest ``rel`` by import, from the graph cached before the edit."""
    g = hook_common.cached_graph(root, state_dir)
    if g is None or rel not in g.files or rel in g.packages:
        return []
    blast = edit_hook._without_seed(
        rank.blast([rel], g.files, g.links, g.ranks, hidden=g.packages), rel
    )
    return hook_common.nearest_tests(blast["tests"], seed=rel)


def _lines(root: Path, rel: str, state_dir: Path, session_id: str, news: list[str]) -> list[str]:
    text = _read(root, rel)
    if text is None:
        return []
    sym = hook_common.cached_symbols(root, state_dir)
    if sym is None:
        sym = hook_common.symbols(root, state_dir, session_id)
    out: list[str] = []
    for q in _quals(sym, rel, text, news):
        if len(out) >= MAX_DEFS:
            break
        found = symbols.callers(sym, rel, q)
        line = _line(q, found, rel) if found is not None else None
        if line is None:
            continue
        # Once per definition per session: a second edit of it is already informed.
        if not _claim(
            hook_common.claim_path(state_dir, "xray-edit", session_id, root, f"{rel}\0{q}")
        ):
            continue
        out.append(line[0])
        ledger.predict(state_dir, session_id, root, rel, "calls", line[1])
    if out:
        ledger.predict(
            state_dir, session_id, root, rel, "imports", _import_tests(root, rel, state_dir)
        )
    return out


def _edited(sym: symbols.Symbols, root: Path, rel: str, news: list[str] | None) -> list[str]:
    """The definitions an Edit's new strings sit in, by ``sym``; none for a Write."""
    text = _read(root, rel) if news else None
    return _quals(sym, rel, text, news) if text is not None and news else []


def _any_target(payload: dict) -> tuple[Path, str] | None:
    """(repo root, repo-relative path) for an edit of any file, X-ray language or not."""
    if payload.get("tool_name") not in edit_hook.EDIT_TOOLS:
        return None
    raw = payload["tool_input"].get("file_path")
    if not isinstance(raw, str) or not raw:
        return None
    return hook_common.resolve_file(raw, payload.get("cwd"))


def _outside(root: Path, rel: str, state_dir: Path, session_id: str) -> list[str]:
    """X23: the other repos leaning on the edited file, once per file per session."""
    from .links import inbound, tool

    if not tool.enabled():
        return []
    line = inbound.file_line(root, rel, state_dir)
    if not line:
        return []
    claim = hook_common.claim_path(state_dir, "xray-links-edit", session_id, root, rel)
    return [f"- {line}"] if _claim(claim) else []


def _docs(root: Path, rel: str, state_dir: Path, session_id: str) -> list[str]:
    """X22: the docs citing the edited file, once per file per session."""
    line = docs_hook.file_line(root, rel, state_dir)
    if not line:
        return []
    claim = hook_common.claim_path(state_dir, "xray-docs-edit", session_id, root, rel)
    return [f"- {line}"] if _claim(claim) else []


def check(payload: dict, state_dir: Path) -> str | None:
    """The note for the definitions this edit landed in, else None."""
    try:
        if not edit_hook.enabled() or not isinstance(payload.get("tool_input"), dict):
            return None
        target = edit_hook._target(payload)
        session_id = payload.get("session_id")
        if not isinstance(session_id, str) or not session_id:
            return None
        if target is None:
            # Not an X-ray language, but config and IaC are where repos wire to
            # each other: only the X23 outside-repos line can speak for it.
            target = _any_target(payload)
            if target is None:
                return None
            texts = literals.lines(payload, *target, state_dir, session_id)
            outside = _outside(*target, state_dir, session_id)
            both = [*texts, *outside, *_docs(*target, state_dir, session_id)]
            both += env_hook.edit_lines(payload, *target, state_dir, session_id)
            both += table_hook.edit_lines(payload, *target, state_dir, session_id)
            both += dep_hook.edit_lines(payload, *target, state_dir, session_id)
            return "\n".join(["GINGUGU X-RAY after edit:", *both]) if both else None
        root, rel = target
        snap = surface_hook.before(root, state_dir)  # X7d: before any line refreshes a cache
        rsnap = route_hook.before(root, state_dir)  # X7b: likewise
        # The file is seen now, by whoever wrote it, in any X-ray language: the
        # blind-edit deny stands down. The symbol graph says more in every language.
        _claim(hook_common.claim_path(state_dir, "xray-read", session_id, root, rel))
        outside = _outside(root, rel, state_dir, session_id)  # any language: X23
        outside += _docs(root, rel, state_dir, session_id)  # X22
        outside += env_hook.edit_lines(payload, root, rel, state_dir, session_id)  # X7a
        outside += table_hook.edit_lines(payload, root, rel, state_dir, session_id)  # X7c
        outside += dep_hook.edit_lines(payload, root, rel, state_dir, session_id)  # X8d
        outside += route_hook.edit_lines(payload, root, rel, state_dir, session_id, rsnap)  # X7b
        lines: list[str] = []
        news = _news(payload)
        if news:
            lines = _lines(root, rel, state_dir, session_id, news)
        texts = literals.lines(payload, root, rel, state_dir, session_id)
        surf = surface_hook.edit_lines(
            snap, root, rel, lambda sym: _edited(sym, root, rel, news), state_dir, session_id
        )
        if not lines and not outside and not texts and not surf:
            return None
        head = HEADER if lines else "GINGUGU X-RAY after edit:"
        return "\n".join([head, *lines, *surf, *texts, *outside])[:_MAX_CHARS]
    except (XrayError, ValueError, OSError):
        return None
