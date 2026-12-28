"""``python -m bench.xray``: run the X-ray self-test, score it, compare two runs."""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
import uuid
from pathlib import Path

from bench.xray import checks, metrics


def _brain(root: str, x) -> dict:
    """The snapshot-backed answers (overview, importers) on a throwaway in-memory brain."""
    from gingugu_xray import store

    from gingugu.migrations import migrate
    from gingugu.models import utcnow_iso

    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    migrate(conn)
    ns, now = str(uuid.uuid4()), utcnow_iso()
    conn.execute(
        "INSERT INTO namespaces(id, name, created_at, updated_at) VALUES (?, 'selftest', ?, ?)",
        (ns, now, now),
    )
    sid = store.ingest(conn, ns, x.payload())["snapshot_id"]
    ov = store.overview(conn, sid, top=5)
    out = {
        "overview_keys": sorted(ov),
        "unreachable_total": ov["unreachable_total"],
        "test_only_total": ov.get("test_only_total"),
    }
    if hasattr(store, "importers"):
        imp = store.importers(conn, sid, ["src/gingugu/models.py"])
        want = next(t["imported_by"] for t in store.overview(conn, sid, top=1)["top"])
        got = imp["files"][0]["importers_total"]
        out["importers_ok"] = got == want
        out["importers_error"] = f"importers_total {got} vs overview imported_by {want}"
    else:
        out["importers_ok"], out["importers_error"] = False, "no store.importers"
    return out


def _unused(root: str, x) -> dict:
    from gingugu_xray import unused_tool  # absent before the feature: recorded as an error

    rows, offset = [], 0
    while True:  # paged: the action caps a page at 200 rows
        a = unused_tool.answer(root, None, 200, offset)
        rows += a["unused"]
        if len(a["unused"]) < 200:
            break
        offset += 200
    return {"totals": a["totals"], "unused": rows, "bytes": metrics._size(a)}


def run(path: str) -> dict:
    m = metrics.collect(path, checks.PROBES, {"brain": _brain, "unused": _unused})
    m["checks"] = checks.score(m)
    return m


def _flat(m: dict) -> dict[str, object]:
    """The numbers worth a side-by-side: totals and sizes, one level deep."""
    keep = {}
    sections = ("graph", "symbols", "env", "tables", "deps", "routes", "surface", "unused", "brain")
    for sec in sections:
        for k, v in (m.get(sec) or {}).items():
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                keep[f"{sec}.{k}"] = v
            elif isinstance(v, list):
                keep[f"{sec}.{k}#"] = len(v)
            elif isinstance(v, dict) and k == "totals":
                for tk, tv in v.items():
                    if isinstance(tv, (int, float)) and not isinstance(tv, bool):
                        keep[f"{sec}.totals.{tk}"] = tv
    return keep


def report(m: dict, base: dict | None) -> str:
    lines = [f"X-RAY SELF-TEST @ {str(m['commit'])[:10]} (extractor {m['extractor_version']})"]
    passed = sum(c["pass"] for c in m["checks"])
    was = {c["id"]: c["pass"] for c in (base or {}).get("checks", [])}
    lines.append(f"checks: {passed}/{len(m['checks'])} pass")
    for c in m["checks"]:
        mark = "PASS" if c["pass"] else "FAIL"
        before = "" if c["id"] not in was else f" (was {'PASS' if was[c['id']] else 'FAIL'})"
        detail = "" if c["pass"] else f"  [{c['detail'][:160]}]"
        lines.append(f"  {mark} {c['id']} {c['check']}{before}{detail}")
    if base is not None:
        a, b = _flat(base), _flat(m)
        lines.append(f"\nnumbers (before @ {str(base['commit'])[:10]} -> now):")
        for k in sorted(set(a) | set(b)):
            if a.get(k) != b.get(k):
                lines.append(f"  {k}: {a.get(k, '-')} -> {b.get(k, '-')}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m bench.xray", description=__doc__)
    p.add_argument("--path", default=".", help="any directory in the checkout (default: cwd)")
    p.add_argument("--out", help="write the full run as JSON here")
    p.add_argument("--compare", help="a previous run's JSON to compare against")
    p.add_argument("--rescore", action="store_true", help="re-score --compare with today's key")
    args = p.parse_args(argv)
    base = json.loads(Path(args.compare).read_text()) if args.compare else None
    if base is not None and args.rescore:
        base["checks"] = checks.score(base)
    m = run(args.path)
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(json.dumps(m, indent=1, default=str))
    print(report(m, base))
    return 0 if all(c["pass"] for c in m["checks"]) else 1


if __name__ == "__main__":
    sys.exit(main())
