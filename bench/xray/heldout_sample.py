"""``python -m bench.xray.heldout_sample``: blind hand verification of held-out runs.

Counting is not checking: a fix that turns 28 zero-reach entries into 0 could
have done it with invented edges. So each claim class is sampled and read
against the source by a person (or a reviewer agent) who does not know which
run a row came from.

Claim classes (what a reader would act on):

- ``zero_reach``   no path from an entry point to a catalogued sink was found. Reach
                   under-approximates (unresolved types, decorators), so this is
                   scored as a recall signal - a wrong row is reach X-ray missed -
                   and never gated: see ``NOT_GATED``.
- ``reach_first``  the first path an entry is shown to take really exists.
- ``by_value``     a path marked "by value" (through a callback, closure or bound
                   parameter) really exists; empty before the value-flow round.
- ``by_interface`` a path marked "by interface" (a call on a repo interface linked
                   to an implementer) really exists; empty before the TS/Go round.
- ``orm_first``    an entry's first path ends in a typed ORM/DB-client sink (unit 7,
                   chained returns) and that call really is one.
- ``dead`` / ``tests_only`` / ``maybe_external``  an ``unused`` row's label is right.
- ``unserved``     a route call is served nowhere in the repo.
- ``route_edge``   a joined call -> route edge (code callers only) is real.
- ``catch_all_edge`` a call joined only through a catch-all route really is meant
                   for it (a dispatcher), not a route X-ray failed to find.

**Rubric for path claims** (``reach_first``, ``by_value``, ``by_interface``):
a claim reads "may reach <sink> at <file:line> via A > B > C" because a static
call graph never evaluates a branch condition. It is ``correct`` when every hop
in the chain is a real call (or the marked value or interface flow) in the
source, and the last hop really is that sink, even if a branch condition could
stop it at runtime. It is ``wrong`` when any hop is not a real call, or the
sink is not what is named. A path the surface cut short ends ``> ... (N hops)``:
the listed hops must be real calls and the sink reachable from the last listed one
through real calls; the unlisted hops are not missing, only not shown.

``sample`` pools the rows of one or more runs per class, drops duplicates (a row
both runs make is verified once), draws ``--per-class`` per class with a fixed
seed, and writes a sheet (no run named on any row) plus a key (row -> the runs
that make the claim). The verifier fills ``verdict`` with ``correct``, ``wrong``
or ``unclear`` and a one-line ``why``. ``score`` reads both back: per class and
run, the precision over decided rows with a Wilson 95% lower bound.

**Pass bar** (``score --bar``): for every class the after-run makes, at least
``MIN_N`` decided rows, precision >= ``MIN_PRECISION`` and a Wilson lower bound
>= ``MIN_LOWER``; and no class falls more than ``MAX_DROP`` below the before-run.
Both files hold corpus paths: keep them in the gitignored ``bench/local/``.

Usage::

    python -m bench.xray.heldout_sample sample --runs before.json after.json \
        --per-class 20 --seed 7 --sheet bench/local/sheet.jsonl --key bench/local/key.json
    python -m bench.xray.heldout_sample score --sheet ... --key ... [--bar before.json after.json]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
from pathlib import Path

CLASSES = (
    "zero_reach",
    "reach_first",
    "by_value",
    "by_interface",
    "orm_first",
    "dead",
    "tests_only",
    "maybe_external",
    "unserved",
    "route_edge",
    "catch_all_edge",
)
VERDICTS = ("correct", "wrong", "unclear")
MIN_N = 15  # decided rows (correct + wrong) per class
MIN_PRECISION = 0.90
MIN_LOWER = 0.70
MAX_DROP = 0.05
NOT_GATED = frozenset({"zero_reach"})  # negative claims of an under-approximate walk
NO_PATH = "no path to a catalogued sink found (reach may be incomplete)"
_LABELS = {"dead": "dead", "tests only": "tests_only", "maybe external": "maybe_external"}


def _may_reach(f: dict) -> str:
    """A path claim; one the surface cut at ``MAX_VIA`` names says so, with its hop count."""
    path = " > ".join(f.get("via") or ()) or "(in the handler)"
    if f.get("via_cut"):
        path += f" > ... ({f.get('hops', '?')} hops)"
    return f"may reach {f['sink']} at {f['path']}:{f['line']} via {path}"


def claims(run: dict) -> dict[str, list[dict]]:
    """Every row of a run, by claim class, each with a stable identity ``id``."""
    out: dict[str, list[dict]] = {c: [] for c in CLASSES}
    for r in run["repos"]:
        cite = f"{r['repo']}@{r['sha']}"
        for e in r.get("surface", {}).get("entries", []):
            base = {"repo": cite, "entry": e["name"], "at": f"{e['path']}:{e['line']}"}
            base["handler"] = e["handler"]
            if not e["reach_total"]:
                out["zero_reach"].append({**base, "claim": NO_PATH})
            for cls in ("by_value", "by_interface"):
                out[cls] += [{**base, "claim": _may_reach(f)} for f in e.get(cls, [])]
            first = e.get("first") or {}
            if first.get("category") == "db" and not str(first.get("sink", "")).startswith("db:"):
                out["orm_first"].append(
                    {**base, "claim": f"calls {first['sink']} at {first['path']}:{first['line']}"}
                )
            if e["reach_total"] and e.get("first"):
                out["reach_first"].append({**base, "claim": _may_reach(e["first"])})
        for u in r.get("unused", {}).get("rows", []):
            cls = _LABELS.get(u["label"])
            if cls:
                out[cls].append(
                    {
                        "repo": cite,
                        "at": f"{u['path']}:{u['line']}",
                        "symbol": u["symbol"],
                        "claim": f"{u['label']}: no non-test caller and no code mention",
                    }
                )
        ro = r.get("routes", {})
        for m in ro.get("unserved", []):
            out["unserved"].append(
                {"repo": cite, "at": m["at"], "route": m["key"], "claim": "served nowhere here"}
            )
        for e in ro.get("edges", []):
            if e["call_class"] == "code" and e.get("catch_all"):
                out["catch_all_edge"].append(
                    {
                        "repo": cite,
                        "at": e["call"],
                        "route": e["call_key"],
                        "claim": f"is meant for the catch-all {e['serve_key']} at {e['serve']}",
                    }
                )
            elif e["call_class"] == "code":
                out["route_edge"].append(
                    {
                        "repo": cite,
                        "at": e["call"],
                        "route": e["call_key"],
                        "claim": f"is served by {e['serve_key']} at {e['serve']}",
                    }
                )
    for cls, rows in out.items():
        for row in rows:
            row["id"] = _id(cls, row)
    return out


def _id(cls: str, row: dict) -> str:
    body = json.dumps({k: v for k, v in row.items() if k != "id"}, sort_keys=True)
    return hashlib.sha256(f"{cls}|{body}".encode()).hexdigest()[:12]


def sample(runs: list[dict], per_class: int, seed: int) -> tuple[list[dict], dict]:
    """A shuffled sheet with no run named on any row, and the key."""
    pooled: dict[str, dict[str, dict]] = {c: {} for c in CLASSES}
    owners: dict[str, list[int]] = {}
    for i, run in enumerate(runs):
        for cls, rows in claims(run).items():
            for row in rows:
                pooled[cls].setdefault(row["id"], row)
                owners.setdefault(row["id"], []).append(i)
    rng = random.Random(seed)
    sheet, key = [], {"runs": len(runs), "rows": {}}
    for cls in CLASSES:
        ids = sorted(pooled[cls])
        for rid in rng.sample(ids, min(per_class, len(ids))):
            sheet.append({"class": cls, **pooled[cls][rid], "verdict": "", "why": ""})
            key["rows"][rid] = {"class": cls, "runs": sorted(set(owners[rid]))}
    rng.shuffle(sheet)
    return sheet, key


def wilson_lower(ok: int, n: int, z: float = 1.96) -> float:
    if n == 0:
        return 0.0
    p = ok / n
    den = 1 + z * z / n
    centre = p + z * z / (2 * n)
    spread = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (centre - spread) / den


def score(sheet: list[dict], key: dict) -> dict:
    """Per run and class: decided rows, correct, precision, Wilson lower bound."""
    out: dict[int, dict[str, dict]] = {}
    for row in sheet:
        verdict = row.get("verdict")
        if verdict not in VERDICTS:
            continue
        meta = key["rows"].get(row["id"])
        if meta is None:
            continue
        for run in meta["runs"]:
            cell = out.setdefault(run, {}).setdefault(
                meta["class"], {"correct": 0, "wrong": 0, "unclear": 0}
            )
            cell[verdict] += 1
    for classes in out.values():
        for cell in classes.values():
            n = cell["correct"] + cell["wrong"]
            cell["n"] = n
            cell["precision"] = round(cell["correct"] / n, 3) if n else None
            cell["lower"] = round(wilson_lower(cell["correct"], n), 3)
    return out


def bar(scores: dict, before: int, after: int) -> list[str]:
    """The pass bar's failures; empty when it passes."""
    fails = []
    for cls, cell in sorted(scores.get(after, {}).items()):
        if cls in NOT_GATED:
            continue
        if cell["n"] < MIN_N:
            fails.append(f"{cls}: only {cell['n']} decided rows (need {MIN_N})")
            continue
        if cell["precision"] < MIN_PRECISION or cell["lower"] < MIN_LOWER:
            fails.append(f"{cls}: precision {cell['precision']} lower {cell['lower']}")
        old = scores.get(before, {}).get(cls)
        if old and old["n"] and old["precision"] - cell["precision"] > MAX_DROP:
            fails.append(f"{cls}: fell {old['precision']} -> {cell['precision']}")
    return fails


def _jsonl(path: str) -> list[dict]:
    return [json.loads(x) for x in Path(path).read_text().splitlines() if x.strip()]


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m bench.xray.heldout_sample")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("sample")
    s.add_argument("--runs", nargs="+", required=True)
    s.add_argument("--per-class", type=int, default=20)
    s.add_argument("--seed", type=int, default=7)
    s.add_argument("--sheet", required=True)
    s.add_argument("--key", required=True)
    c = sub.add_parser("score")
    c.add_argument("--sheet", required=True)
    c.add_argument("--key", required=True)
    c.add_argument("--bar", nargs=2, type=int, metavar=("BEFORE", "AFTER"))
    args = p.parse_args(argv)
    if args.cmd == "sample":
        runs = [json.loads(Path(r).read_text()) for r in args.runs]
        sheet, key = sample(runs, args.per_class, args.seed)
        Path(args.sheet).write_text("".join(json.dumps(r) + "\n" for r in sheet))
        Path(args.key).write_text(json.dumps(key, indent=1))
        print(f"{len(sheet)} rows to verify -> {args.sheet}")
        return 0
    scores = score(_jsonl(args.sheet), json.loads(Path(args.key).read_text()))
    print(json.dumps(scores, indent=1, sort_keys=True))
    if args.bar:
        fails = bar(scores, *args.bar)
        print("PASS" if not fails else "FAIL:\n  " + "\n  ".join(fails))
        return 1 if fails else 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
