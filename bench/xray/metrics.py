"""Collect X-ray's answers on one checkout as comparable numbers and names."""

from __future__ import annotations

import collections
import importlib.util
import json
import subprocess
from pathlib import Path

from gingugu_xray import (
    callers_tool,
    dep_tool,
    env_tool,
    extract,
    rank,
    route_tool,
    surface_tool,
    table_tool,
)
from gingugu_xray.scan import toplevel

BIG = 100_000  # "every row": the answers page, the harness wants all of them


def _size(obj) -> int:
    return len(json.dumps(obj, default=str))


def _word_counts(root: Path) -> collections.Counter:
    out = subprocess.run(
        ["git", "-C", str(root), "grep", "-I", "-h", "-o", "-w", "-E", r"[A-Za-z_][A-Za-z0-9_]*"],
        capture_output=True,
        text=True,
        check=False,
    ).stdout
    return collections.Counter(out.split())


def graph(x) -> dict:
    """Overview's unreachable list, plus what only tests keep alive."""
    files = {f.path: f.is_test for f in x.files if f.kind == "file"}
    every = {f.path: f.is_test for f in x.files}
    links = [rank.Link(e.src, e.dst, e.certain, e.implicit) for e in x.edges]
    tests = {f.path for f in x.files if f.is_test}
    entries = {f.path for f in x.files if f.is_entry}
    dead = rank.unreachable(every, links, roots=tests | entries) or []
    prod = rank.unreachable(every, links, roots=entries) or []
    test_only = sorted(p for p in prod if p not in dead and not files.get(p, True))
    return {
        "files": len(x.files),
        "edges": len(x.edges),
        "entries": len(entries),
        "unreachable": [p for p in dead if p in files],
        "test_only": test_only,
    }


def symbols(x, words: collections.Counter) -> dict:
    """Definitions no non-test code calls (the call graph alone), and how many of
    them the text says nothing else names: the dead-code signal before ``unused``."""
    s = x.symbols
    tests = {f.path for f in x.files if f.is_test}
    called = collections.defaultdict(set)
    for key in s.edges:
        called[(key[2], key[3])].add(key[0])
    none, silent = 0, []
    for path, defs in s.defs.items():
        if path in tests:
            continue
        for qual in defs:
            name = qual.split(".")[-1]
            if name.startswith("__"):
                continue
            if any(c not in tests for c in called.get((path, qual), ())):
                continue
            none += 1
            if words[name] <= 1:
                silent.append(f"{path}::{qual}")
    return {
        "defs": sum(len(d) for d in s.defs.values()),
        "call_edges": len(s.edges),
        "resolved": s.resolved,
        "unresolved": s.unresolved,
        "external": s.external,
        "no_prod_caller": none,
        "no_prod_caller_unnamed": sorted(silent),
    }


def env(root: str) -> dict:
    a = env_tool.answer(root, None, BIG)
    return {
        "totals": a["totals"],
        "never_read": sorted(n["name"] for n in a["names"] if n["flag"] == "never read here"),
        "never_set": sorted(n["name"] for n in a["names"] if n["flag"] == "never set here"),
        "bytes": _size(env_tool.answer(root, None, 50)),
    }


def tables(root: str) -> dict:
    a = table_tool.answer(root, None, BIG)
    return {
        "totals": a["totals"],
        "flagged": {t["name"]: t["flag"] for t in a["tables"] if t["flag"]},
        "listed": len(a["tables"]),
        "bytes": _size(table_tool.answer(root, None, 50)),
    }


def deps(root: str) -> dict:
    a = dep_tool.answer(root, None, BIG)
    return {
        "totals": a["totals"],
        "flagged": {f"{p['ecosystem']}:{p['name']}": p["flag"] for p in a["packages"] if p["flag"]},
        "bytes": _size(dep_tool.answer(root, None, 50)),
    }


def routes(root: str) -> dict:
    a = route_tool.answer(root, None, BIG)
    served = sorted({f"{r.get('method', '')} {r.get('route', '')}".strip() for r in a["routes"]})
    unserved = sorted(f"{u['route']} {u['path']}:{u['line']}" for u in a.get("unserved", []))
    return {"totals": a["totals"], "served": served, "unserved": unserved, "bytes": _size(a)}


def surface(root: str) -> dict:
    a = surface_tool.answer(root, None, BIG)
    zero = sorted(
        f"{e['kind']} {e['name']} {e['path']}" for e in a["entries"] if not e.get("reach_total")
    )
    reach = {
        f"{e['kind']} {e['name']} {e['path']}": [
            [r["sink"], r["via"], bool(r.get("by_value"))] for r in e["reach"]
        ]
        for e in a["entries"]
    }
    out = {
        "totals": a["totals"],
        "entries": len(a["entries"]),
        "zero_reach": zero,
        "reach": reach,
        "unresolved": sorted(f"{e['path']}:{e['line']}" for e in a["entries"] if not e["resolved"]),
        "bytes_all": _size(a),
        "bytes_default": _size(surface_tool.answer(root, None, 50)),
    }
    if importlib.util.find_spec("gingugu_xray.summary") is not None:
        from gingugu_xray import summary  # the handler's summary=True

        out["bytes_summary"] = _size(summary.shrink(a))
    return out


def callers(root: str, probes: list[tuple[str, str]]) -> dict:
    """Direct caller count per probe; None when the symbol is not found."""
    out = {}
    for rel, sym in probes:
        a = callers_tool.answer(root, rel, sym, BIG)
        out[f"{rel}::{sym}"] = a.get("direct_total", 0) if a.get("ok") else None
    return out


def actions() -> list[str]:
    from gingugu.handlers import xray as handler

    return list(handler._ACTIONS)


def collect(path: str, probes: list[tuple[str, str]], extra=None) -> dict:
    root = toplevel(path)
    x = extract.extract(root)
    words = _word_counts(root)
    out = {
        "commit": x.commit,
        "extractor_version": extract.EXTRACTOR_VERSION,
        "actions": actions(),
        "graph": graph(x),
        "symbols": symbols(x, words),
        "env": env(str(root)),
        "tables": tables(str(root)),
        "deps": deps(str(root)),
        "routes": routes(str(root)),
        "surface": surface(str(root)),
        "callers": callers(str(root), probes),
    }
    for name, fn in (extra or {}).items():  # features that may not exist yet
        try:
            out[name] = fn(str(root), x)
        except Exception as exc:  # noqa: BLE001 - a missing feature is a fail, not a crash
            # The class only: a message can carry an absolute path, and runs are committed.
            out[name] = {"error": type(exc).__name__}
    return out
