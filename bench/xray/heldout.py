"""``python -m bench.xray.heldout``: X-ray on public repos it was never tuned on.

The self-test (``python -m bench.xray``) grades X-ray on gingugu against an
answer key written by the people who fixed it; that overfits by construction.
This harness runs the same answers over a held-out corpus of public checkouts
and records the claims a reader acts on, so a fix is judged on code nobody
designed it against:

- surface: every entry point, how many sinks it reaches, which reach nothing,
  and each entry's first reach (the path a reader would trust);
- unused: every row and its label (dead / tests only / maybe external);
- routes: served routes, joined call -> route edges, calls served nowhere.

``run`` writes the full detail (paths and lines from the corpus) to ``--out``,
which belongs in the gitignored ``bench/local/``; ``--summary`` writes only
aggregate numbers and ``repo@sha`` cites, the one form fit to commit (this is a
public repo). ``compare`` diffs two runs per repo. Sampling for hand
verification and its scoring live in ``bench.xray.heldout_sample``.

The corpus is read only. X-ray's caches go to a scratch brain directory
(``MEMORY_DB_PATH`` is pointed into ``--state``), never to the live brain's.

Usage::

    python -m bench.xray.heldout run --corpus DIR --state DIR \
        --out bench/local/heldout-before.json \
        [--summary bench/xray/runs/heldout-before.json] [--repos mealie,gitea]
    python -m bench.xray.heldout compare OLD.json NEW.json
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

BIG = 100_000  # every row: the harness wants all of them
PAGE = 200  # unused caps a page at 200 rows


def _sha(repo: Path) -> str:
    out = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "--short=10", "HEAD"],
        capture_output=True,
        text=True,
        check=False,
    )
    return out.stdout.strip()


def _surface(root: str) -> dict:
    """Every entry, uncapped: the tool's answer stops at its row cap (200), which
    would hide the zero-reach entries of a big repo (they sort last)."""
    from gingugu_xray import hook_common, local, surface, surface_tool, table_map
    from gingugu_xray.lang import is_test

    from gingugu.config import load_config

    repo = local.root(root)
    state = load_config().db_path.parent / "hook-sessions"
    sym = hook_common.symbols(repo, state)
    extra = surface.db_sinks(sym, table_map.read(repo, state).uses) if table_map.enabled() else []
    data = surface.build(sym, extra, skip=is_test)
    totals = {
        "entries": len(data["entries"]),
        "reaching": sum(bool(f) for _, f in data["entries"]),
        "unresolved": sum(not (e.nodes or e.inline) for e, _ in data["entries"]),
        "sinks": data["sinks"],
        "unreached": len(data["unreached"]),
    }
    a = {"totals": totals, "entries": [surface_tool._entry(e, f) for e, f in data["entries"]]}
    rows = []
    for e in a["entries"]:
        first = e["reach"][0] if e["reach"] else None
        rows.append(
            {
                "kind": e["kind"],
                "name": e["name"],
                "path": e["path"],
                "line": e["line"],
                "handler": e["handler"],
                "resolved": e["resolved"],
                "reach_total": e["reach_total"],
                "first": first,
                "by_value": [r for r in e["reach"] if r.get("by_value")][:5],
                "by_interface": [r for r in e["reach"] if r.get("by_interface")][:5],
            }
        )
    return {"totals": a["totals"], "entries": rows}


def _unused(root: str) -> dict:
    from gingugu_xray import unused_tool

    rows, offset = [], 0
    while True:
        a = unused_tool.answer(root, None, PAGE, offset)
        rows += a["unused"]
        if len(a["unused"]) < PAGE:
            break
        offset += PAGE
    return {"totals": a["totals"], "rows": rows}


def _routes(root: str) -> dict:
    from gingugu_xray import local, route_map
    from gingugu_xray.route_join import caller_class

    from gingugu.config import load_config

    if not route_map.enabled():
        return {"totals": {}, "edges": [], "unserved": []}
    repo = local.root(root)
    m = route_map.read(repo, load_config().db_path.parent / "hook-sessions")
    edges = [
        {
            "call": f"{e.call.path}:{e.call.line}",
            "call_key": e.call.key,
            "call_class": caller_class(e.call.path),
            "serve": f"{e.serve.path}:{e.serve.line}",
            "serve_key": (e.serve.head + e.serve.key) if e.serve.partial else e.serve.key,
            "exact": e.exact,
            "catch_all": getattr(e, "catch_all", False),
            "ambiguous": e.ambiguous,
        }
        for e in m.edges
    ]
    miss = [{"key": u.key, "at": f"{u.path}:{u.line}"} for u in m.unserved]
    totals = {
        "served": len(m.serves),
        "edges": len(m.edges),
        "code_edges": sum(e["call_class"] == "code" for e in edges),
        "unserved": len(m.unserved),
        "catch_all_only": sum(1 for e in edges if e["catch_all"]),
        "complete": m.complete,
    }
    return {"totals": totals, "edges": edges, "unserved": miss}


def _symbols(root: str) -> dict:
    from gingugu_xray import hook_common, local

    from gingugu.config import load_config

    sym = hook_common.symbols(local.root(root), load_config().db_path.parent / "hook-sessions")
    return {
        "defs": sum(len(d) for d in sym.defs.values()),
        "call_edges": len(sym.edges),
        "resolved": sym.resolved,
        "unresolved": sym.unresolved,
        "external": sym.external,
    }


def _one(repo: Path, only: set[str], old: dict | None = None) -> dict:
    root = str(repo)
    out: dict = dict(old or {}) | {"repo": repo.name, "sha": _sha(repo)}
    for name, fn in (
        ("symbols", _symbols),
        ("surface", _surface),
        ("unused", _unused),
        ("routes", _routes),
    ):
        if only and name not in only:
            continue
        t0 = time.perf_counter()
        try:
            out[name] = fn(root)
        except Exception as exc:  # noqa: BLE001 - one bad answer must not sink the run
            out[name] = {"error": f"{type(exc).__name__}: {exc}"}
        out.setdefault("seconds", {})[name] = round(time.perf_counter() - t0, 2)
    return out


def summarize(run: dict) -> dict:
    """Aggregate numbers and repo@sha cites only: the committable form."""
    out = {"version": run.get("version"), "repos": {}}
    for r in run["repos"]:
        s, u, ro = r.get("surface", {}), r.get("unused", {}), r.get("routes", {})
        ents = s.get("entries", [])
        out["repos"][f"{r['repo']}@{r['sha']}"] = {
            "symbols": r.get("symbols"),
            "surface": s.get("totals"),
            "zero_reach": sum(1 for e in ents if not e["reach_total"]),
            "zero_reach_by_kind": _count(e["kind"] for e in ents if not e["reach_total"]),
            "unused": u.get("totals"),
            "routes": ro.get("totals"),
            "seconds": r.get("seconds"),
            "errors": sorted(k for k, v in r.items() if isinstance(v, dict) and "error" in v),
        }
    return out


def _count(items) -> dict:
    out: dict[str, int] = {}
    for i in items:
        out[i] = out.get(i, 0) + 1
    return dict(sorted(out.items()))


def compare(old: dict, new: dict) -> str:
    a, b = summarize(old)["repos"], summarize(new)["repos"]
    names = {k.split("@")[0]: k for k in a} | {}
    lines = []
    for key_b in sorted(b):
        repo = key_b.split("@")[0]
        ra, rb = a.get(names.get(repo, ""), {}), b[key_b]
        lines.append(f"{key_b}:")
        for path in (
            ("surface", "entries"),
            ("surface", "reaching"),
            ("zero_reach",),
            ("surface", "unreached"),
            ("symbols", "resolved"),
            ("symbols", "unresolved"),
            ("unused", "dead"),
            ("unused", "tests only"),
            ("unused", "maybe external"),
            ("routes", "served"),
            ("routes", "edges"),
            ("routes", "unserved"),
        ):
            va, vb = _dig(ra, path), _dig(rb, path)
            if va != vb:
                lines.append(f"  {'.'.join(path)}: {va} -> {vb}")
    return "\n".join(lines)


def _dig(d, path):
    for p in path:
        if not isinstance(d, dict):
            return None
        d = d.get(p)
    return d


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m bench.xray.heldout")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--corpus", required=True)
    r.add_argument("--state", required=True, help="scratch dir for X-ray's caches")
    r.add_argument("--out", required=True)
    r.add_argument("--summary")
    r.add_argument("--repos", default="")
    r.add_argument("--sections", default="", help="only these, merged into an existing --out")
    c = sub.add_parser("compare")
    c.add_argument("old")
    c.add_argument("new")
    args = p.parse_args(argv)
    if args.cmd == "compare":
        print(
            compare(json.loads(Path(args.old).read_text()), json.loads(Path(args.new).read_text()))
        )
        return 0
    state = Path(args.state).resolve()
    state.mkdir(parents=True, exist_ok=True)
    os.environ["MEMORY_DB_PATH"] = str(state / "memories.db")  # caches beside a scratch brain
    from gingugu_xray.extract import EXTRACTOR_VERSION

    wanted = {w for w in args.repos.split(",") if w}
    only = {w for w in args.sections.split(",") if w}
    repos = sorted(d for d in Path(args.corpus).iterdir() if (d / ".git").exists())
    prior = json.loads(Path(args.out).read_text()) if only and Path(args.out).exists() else None
    old = {r["repo"]: r for r in (prior or {}).get("repos", [])}
    run = {"version": EXTRACTOR_VERSION, "repos": []}
    for repo in repos:
        if wanted and repo.name not in wanted:
            continue
        t0 = time.perf_counter()
        run["repos"].append(_one(repo, only, old.get(repo.name)))
        print(f"{repo.name}: {time.perf_counter() - t0:.1f}s", file=sys.stderr)
        Path(args.out).write_text(json.dumps(run, indent=1))  # partial runs survive a crash
    if args.summary:
        Path(args.summary).write_text(json.dumps(summarize(run), indent=1, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
