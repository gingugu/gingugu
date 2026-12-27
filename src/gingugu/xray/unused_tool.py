"""``code_xray`` action ``unused``: definitions nothing calls, with a text check.

The call graph is a lower bound, so a definition with no caller is only a
candidate: a function passed as a value, put in a dispatch dict or called by a
library has no call edge. For every definition outside test files that has no
non-test caller, count the name's word-bounded text occurrences in tracked code
(``unused_refs``) and label what is left: ``dead``, ``tests only`` or
``maybe external`` (a public method a protocol or library may call, or a public
method of a class whose value escapes into an external call).

Built where the checkout is, from the hook symbol cache. Shared by the stdio
handler, the proxy and the X-ray CLI, like ``callers_tool``.
"""

from __future__ import annotations

import io
import re
from pathlib import Path

from . import (
    dep_usage,
    hook_common,
    local,
    symbols_stored,
    unused_conventions,
    unused_refs,
    unused_ts_bases,
)
from .hook_common import _show
from .lang import is_test
from .symbols_model import link_failed

_TS_EXT = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".mts", ".cts")
ACTIONS = ("unused",)
MAX_LIMIT = 200
MAX_CHARS = 8800
LABELS = ("dead", "tests only", "maybe external")
CAVEAT = (
    "A lower bound of callers plus a text check: the static call graph misses calls "
    "through untyped values, interfaces and callbacks, and the text check counts a "
    "name anywhere, so a listed definition is a candidate to inspect, not a verdict. "
    "'maybe external' is a public method a protocol, framework or library may call, "
    "or a public method of a class whose value or instance is passed to a package "
    "outside the repo or the standard library (escapes_at is the first such call; "
    "the linker's escape record, so it is a lower bound); "
    "decorated definitions and entry-point handlers are not listed."
)


def _short(qual: str) -> str:
    return qual.rsplit(".", 1)[-1]


def _lines(repo: Path, rel: str, cache: dict[str, list[str]]) -> list[str]:
    if rel not in cache:  # capped, and never through a symlink (dep_usage's reader)
        # Lines as ast and tokenize count them: splitlines() also breaks on \x0c and
        # friends, which would shift which line reads as a decorator.
        cache[rel] = io.StringIO(dep_usage._read(repo, rel)).readlines()
    return cache[rel]


def _decorated(repo: Path, rel: str, line: int, cache: dict[str, list[str]]) -> bool:
    # The definition's recorded line is its first decorator's line.
    text = _lines(repo, rel, cache)
    return 0 < line <= len(text) and text[line - 1].lstrip().startswith("@")


def _live_callers(
    sym, prod: frozenset[str] = frozenset()
) -> dict[tuple[str, str], tuple[int, int]]:
    """Definition -> (non-test, test) distinct callers; a self call does not count."""
    seen: dict[tuple[str, str], set[tuple[str, str]]] = {}
    for sp, sq, dp, dq in [*sym.edges, *sym.virtual]:  # a dispatch caller is a caller
        if (sp, sq) != (dp, dq):
            seen.setdefault((dp, dq), set()).add((sp, sq))
    out = {}
    for dst, srcs in seen.items():
        tested = sum(is_test(p) and p not in prod for p, _ in srcs)
        out[dst] = (len(srcs) - tested, tested)
    return out


def _candidates(
    repo: Path,
    sym,
    rel: set[str] | None,
    prod: frozenset[str] = frozenset(),
    cache: dict[str, list[str]] | None = None,
) -> tuple[list[dict], int]:
    handlers = {(e.path, e.handler) for e in sym.entries}
    handlers |= {n for e in sym.entries for n in e.nodes}
    callers = _live_callers(sym, prod)
    cache = {} if cache is None else cache
    dirs = unused_conventions.loader_dirs(sym, lambda p: _lines(repo, p, cache))
    rows, decorated = [], 0
    for path, defs in sorted(sym.defs.items()):
        if (is_test(path) and path not in prod) or (rel is not None and path not in rel):
            continue
        if unused_refs.is_snapshot(path):
            continue
        text = _lines(repo, path, cache)
        if unused_conventions.is_generated(path, text):
            continue
        for qual, (kind, line, _) in sorted(defs.items()):
            name = _short(qual)
            if (name.startswith("__") and name.endswith("__")) or (path, qual) in handlers:
                continue
            if symbols_stored.is_default_def(qual):  # a lambda default, not a symbol anyone wrote
                continue
            # A TS constructor is judged by its class, as a dunder is skipped.
            if name == "constructor" and path.endswith(_TS_EXT):
                continue
            if unused_conventions.by_convention(path, qual, kind, line, text, dirs):
                continue
            if _decorated(repo, path, line, cache):
                decorated += 1
                continue
            live, tested = callers.get((path, qual), (0, 0))
            if not live:
                row = {
                    "path": path,
                    "symbol": qual,
                    "kind": kind,
                    "line": line,
                    "test_callers": tested,
                }
                escaped = _escape_of(row, sym.escapes, _lines(repo, path, cache))
                if escaped:
                    row["escapes_at"] = escaped
                rows.append(row)
    return rows, decorated


def _own(sym, prod: frozenset[str] = frozenset()) -> dict[str, list[int]]:
    """Definitions per name, [code, tests]: each accounts for one text occurrence."""
    own: dict[str, list[int]] = {}
    for path, defs in sym.defs.items():
        if unused_refs.is_snapshot(path):
            continue
        for qual in defs:
            own.setdefault(_short(qual), [0, 0])[int(is_test(path) and path not in prod)] += 1
    return own


def _public(row: dict, text: list[str]) -> bool:
    """A method a library may call: not ``_x`` / ``#x`` / ``private x``, and (Go) exported."""
    name = _short(row["symbol"])
    if name.startswith(("_", "#")):
        return False
    if row["path"].endswith(".go"):
        return name[:1].isupper()
    line = row["line"]
    src = text[line - 1] if 0 < line <= len(text) else ""
    return not (row["path"].endswith(_TS_EXT) and re.match(r"\s*(\w+\s+)*private\s", src))


def _escape_of(row: dict, escapes: dict, text: list[str]) -> str | None:
    if row["kind"] != "method" or "." not in row["symbol"]:
        return None
    at = escapes.get((row["path"], row["symbol"].rpartition(".")[0]))
    return f"{at[0]}:{at[1]}" if at and _public(row, text) else None


def _label(
    row: dict,
    code: int,
    tests: int,
    foreign: set[tuple[str, str]],
    public: bool = True,
    closed: bool = False,
) -> str | None:
    if code > 0:
        return None
    if row.get("escapes_at"):
        return "maybe external"
    if tests > 0 or row["test_callers"] > 0:
        return "tests only"
    # Visibility as ``_public`` reads it: ``_x``, ``#x``, TS ``private``, Go unexported.
    public_method = row["kind"] == "method" and public
    # A library instantiates its subclass; it calls public hooks (already "maybe
    # external" above), never your private helpers on it.
    library = row["kind"] == "class" and (row["path"], row["symbol"]) in foreign
    # A private TS app whose class has only repo bases: no library can call the method.
    return "maybe external" if (public_method and not closed) or library else "dead"


def _shared_names(sym, prod: frozenset[str] = frozenset()) -> set[str]:
    """Names a text hit cannot attribute: a method defined on more than one receiver, or
    any definition in more than one non-test file (a copy the tests may not import)."""
    seen: dict[str, int] = {}
    files: dict[str, set[str]] = {}
    for path, defs in sym.defs.items():
        snap = unused_refs.is_snapshot(path)
        code = not (is_test(path) and path not in prod) and not snap
        for qual, d in defs.items():
            name = _short(qual)
            if d[0] == "method":
                seen[name] = seen.get(name, 0) + 1
            if code:
                files.setdefault(name, set()).add(path)
    return {n for n, c in seen.items() if c > 1} | {n for n, f in files.items() if len(f) > 1}


def render(data: dict, repo: str) -> str:
    t = data["totals"]
    lines = [
        f"GINGUGU X-RAY UNUSED: {repo} - {t['dead']} dead, {t['tests only']} tests only, "
        f"{t['maybe external']} maybe external ({t['referenced_by_name']} referenced by "
        f"name, {t['decorated']} decorated, not listed):"
    ]
    if t["unchecked"]:
        lines.insert(
            1, f"{t['unchecked']} unchecked: the text scan hit its size or time limit, none called dead"
        )
    for r in data["unused"]:
        lines.append(
            f"- {r['label']} {r['kind']} {r['symbol']} {_show(r['path'])}:{r['line']}"
            f" (test callers {r['test_callers']}, text refs {r['text_refs']['code']}"
            f" code / {r['text_refs']['tests']} tests)"
            + (f" escapes into external code at {r['escapes_at']}" if "escapes_at" in r else "")
        )
    text = "\n".join(lines)
    if len(text) > MAX_CHARS:
        text = text[: max(text.rfind("\n", 0, MAX_CHARS), 1)]
    return text


def answer(
    path: str | None = None,
    files=None,
    limit: int = 50,
    offset: int = 0,
    *,
    session_id: str | None = None,
) -> dict:
    """Definitions with no non-test caller and no code mention by name, labelled."""
    from ..config import load_config

    repo = local.root(path)
    named = local.file_list(files)
    rel = {p for p in local.seeds(named, repo) if p} if named else None
    state = load_config().db_path.parent / "hook-sessions"
    sym = hook_common.symbols(repo, state, session_id)
    cache: dict[str, list[str]] = {}
    trees: dict = {}  # parsed once, shared by the conventions
    prod = unused_conventions.production_tests(sym, lambda p: _lines(repo, p, cache), trees)
    rows, decorated = _candidates(repo, sym, rel, prod, cache)
    own = _own(sym, prod)
    shared = _shared_names(sym, prod)
    asked = sorted({_short(r["symbol"]) for r in rows})
    hits: dict[str, dict[str, int]] = {}
    refs, unchecked = unused_refs.count(
        repo, asked, {n: own[n][0] for n in asked}, production=prod, test_hits=hits
    )
    tokens: dict = {}  # per test file, tokenized at most once, only when a row needs it
    foreign = (
        unused_conventions.foreign_bases(sym, lambda p: _lines(repo, p, cache), trees)
        if rows
        else set()
    )
    totals = {label: 0 for label in LABELS}
    totals |= {"referenced_by_name": 0, "decorated": decorated, "unchecked": 0}
    found = []
    ours, pkgs, heritage, dec = unused_ts_bases.repo_types(sym), {}, {}, {}
    for r in rows:
        name = _short(r["symbol"])
        if name in unchecked:
            totals["unchecked"] += 1
            continue
        code = max(0, refs[name][0] - own[name][0])
        tests = refs[name][1]
        if code == 0 and tests > 0 and not (name in shared and not r["test_callers"]):
            # A would-be "tests only": a hit in a test's comment or docstring is not use.
            tests -= unused_refs.prose_hits(repo, hits.get(name, {}), tokens, name)
        tests = max(0, tests - own[name][1])
        if name in shared and not r["test_callers"]:
            tests = 0  # a text hit may name another receiver's method; only an edge counts
        public = _public(r, _lines(repo, r["path"], cache))
        closed = (
            public
            and r["kind"] == "method"
            and r["path"].endswith(_TS_EXT)
            and "escapes_at" not in r
            and unused_ts_bases.closed_app_method(repo, r, ours, pkgs, heritage)
        )
        h, *k = unused_ts_bases.as_hook(repo, r, dec, (code, tests, public, closed))
        label = _label(h, k[0], k[1], foreign, k[2], k[3])
        if label is None:
            totals["referenced_by_name"] += 1
            continue
        totals[label] += 1
        found.append({**r, "label": label, "text_refs": {"code": code, "tests": tests}})
    found.sort(key=lambda r: (LABELS.index(r["label"]), r["path"], r["line"]))
    start, limit = max(0, offset), min(max(0, limit), MAX_LIMIT)
    out = {"unused": found[start : start + limit], "totals": totals}
    out["complete"] = not totals["unchecked"]
    done = {"ok": True, **out, "text": render(out, repo.name), "caveat": CAVEAT}
    return link_failed(sym, done)
