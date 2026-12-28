"""The answer key: facts about gingugu that X-ray should get right.

Every fact here was verified by hand on 2026-12-17 (git grep, reading the code),
during the dead-code scan that found X-ray getting them wrong. A check reads only
the collected metrics, so an old run can be re-scored against a newer key.

Some code ``key.json`` names is dead on purpose and stays: the two ``dead``
entries are the fixtures ``unused`` must find. Never name them in a code file.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

# The facts live in key.json, not here: a code file naming a dead function is a
# text reference to it, and ``unused`` would rightly stop calling it dead.
_KEY = json.loads((Path(__file__).parent / "key.json").read_text())
PROBES = [tuple(p) for p in _KEY["probes"]]
_CONFIG, _SIBLINGS = _KEY["config"], _KEY["siblings"]
_READ_VIA_HELPER, _TEST_ONLY_ENV = _KEY["read_via_helper"], _KEY["test_only_env"]
_DEV_TOOLS, _SERVED, _ZERO_REACH_TOOLS = _KEY["dev_tools"], _KEY["served"], _KEY["zero_reach_tools"]
_DEAD, _TEST_ONLY_DEFS, _LIVE = _KEY["dead"], _KEY["test_only_defs"], _KEY["live"]
_MAYBE_EXTERNAL = _KEY["maybe_external"]
# 2026-12-18 retest (memories a88b51c0, 40cd3b69): value flow, re-exports, escape, rest routes.
# POST /token/release is a true zero: DerivedTokens.release pops an in-memory dict under a
# lock - no IO, no catalogued sink - so it sits in true_zero, not factory_routes.
# /hook/scars sits there too since X-ray moved to gingugu-xray: its one query runs in
# ``gingugu_xray.scar_query``, and X-ray does not read into an installed dependency.
_ESCAPES_AT, _BOUND, _FACTORY = _KEY["escapes_at"], _KEY["bound_routes"], _KEY["factory_routes"]
_TRUE_ZERO, _CLASS_VALUE, _REEXPORT = (
    _KEY["true_zero"],
    _KEY["class_value_entry"],
    _KEY["reexport_entry"],
)
_REST_PREFIX = _KEY["rest_prefix"]


def _none_in(items, found) -> tuple[bool, str]:
    bad = [i for i in items if i in found]
    return not bad, ", ".join(bad) or "-"


def _all_in(items, found) -> tuple[bool, str]:
    missing = [i for i in items if i not in found]
    return not missing, ("missing " + ", ".join(missing)) if missing else "-"


def _unused(m: dict) -> dict:
    u = m.get("unused") or {}
    return {f"{r['path']}::{r['symbol']}": r for r in u.get("unused", [])}


def _zero_tools(m: dict) -> list[str]:
    zero = m["surface"]["zero_reach"]
    return [t for t in _ZERO_REACH_TOOLS if any(f"mcp {t} " in z for z in zero)]


def _brain(m: dict) -> dict:
    return m.get("brain") or {}


def _flag(m: dict, sec: str, name: str) -> str:
    return m[sec]["flagged"].get(name, "-")


def _labelled(m: dict, label: str) -> set[str]:
    return {k for k, r in _unused(m).items() if r.get("label") == label}


def g1(m):
    return _none_in(_SIBLINGS, m["graph"]["unreachable"])


def g2(m):
    return _none_in(_CONFIG, m["graph"]["unreachable"])


def g3(m):
    return "test_only" in _brain(m).get("overview_keys", []), "-"


def g4(m):
    return _brain(m).get("importers_ok") is True, str(_brain(m).get("importers_error", "-"))


def c1(m):
    counts = {f"{f}::{s}": m["callers"].get(f"{f}::{s}") for f, s in PROBES}
    return all((counts[f"{f}::{s}"] or 0) > 0 for f, s in PROBES[:2]), str(counts)


def s1(m):
    return not _zero_tools(m), ", ".join(_zero_tools(m)) or "-"


def s2(m):
    return not m["surface"]["unresolved"], ", ".join(m["surface"]["unresolved"]) or "-"


def s3(m):
    size = m["surface"].get("bytes_summary", 0)
    return 0 < size < 16_000, str(size)


def e1(m):
    return _none_in(_READ_VIA_HELPER, m["env"]["never_read"])


def e2(m):
    return _none_in(_TEST_ONLY_ENV, m["env"]["never_read"] + m["env"]["never_set"])


def t1(m):
    return "pins" not in m["tables"]["flagged"], _flag(m, "tables", "pins")


def t2(m):
    return _flag(m, "tables", "vec") != "used nowhere here", _flag(m, "tables", "vec")


def t3(m):
    listed = [n for n, f in m["tables"]["flagged"].items() if f == "tests only"]
    return not listed, str(len(listed))


def r1(m):
    return _all_in(_SERVED, " ".join(m["routes"]["served"]))


def r2(m):
    return "/api/" in " ".join(m["routes"]["served"]).replace("/ui/api/", ""), "-"


def d1(m):
    return _flag(m, "deps", "python:hatchling") != "not declared", _flag(
        m, "deps", "python:hatchling"
    )


def d2(m):
    nowhere = [k for k, f in m["deps"]["flagged"].items() if f == "declared, imported nowhere"]
    return _none_in(_DEV_TOOLS, nowhere)


def u1(m):
    return _all_in(_DEAD, _labelled(m, "dead"))


def u2(m):
    return _all_in(_TEST_ONLY_DEFS, _labelled(m, "tests only"))


def u3(m):
    return _none_in(_LIVE, _labelled(m, "dead"))


def u4(m):
    return _all_in(_MAYBE_EXTERNAL, _labelled(m, "maybe external"))


def _reach(m: dict) -> dict[str, list]:
    return m["surface"].get("reach") or {}


def _route_reach(m: dict, route: str) -> list:
    """The reach rows of the HTTP entry serving ``route`` (``"/x"`` or ``"GET /x"``)."""
    for key, rows in _reach(m).items():
        kind, _, rest = key.partition(" ")
        name = rest.rsplit(" ", 1)[0]
        if kind == "http" and (name == route or name.split(" ", 1)[-1] == route):
            return rows
    return []


def v1(m):
    bad = []
    for route, run in _BOUND.items():
        rows = _route_reach(m, route)
        vias = [v for _, v, _ in rows]
        others = {q for v in vias for q in v if q.startswith("_run_") and q != run}
        if not any(run in v for v in vias) or others:
            bad.append(f"{route}: {len(rows)} rows, other runs {sorted(others)}")
    return not bad, "; ".join(bad) or "-"


def v2(m):
    return _none_in(_FACTORY, [r for r in _FACTORY if not _route_reach(m, r)])


def v3(m):
    entry, via = _CLASS_VALUE
    rows = _reach(m).get(entry, [])
    return any(via in v for _, v, _ in rows), f"{len(rows)} rows"


def v4(m):
    entry, sink = _REEXPORT
    rows = _reach(m).get(entry, [])
    return any(s == sink for s, _, _ in rows), f"{len(rows)} rows"


def v5(m):
    zero, want = set(m["surface"]["zero_reach"]), set(_TRUE_ZERO)
    return zero == want, f"extra {sorted(zero - want)} missing {sorted(want - zero)}"


def u5(m):
    rows = _unused(m)
    bad = [
        k
        for k, at in _ESCAPES_AT.items()
        if rows.get(k, {}).get("label") != "maybe external" or rows[k].get("escapes_at") != at
    ]
    return not bad, ", ".join(bad) or "-"


def r3(m):
    # gingugu's GET /ui/api/{rest:path} is a real dispatcher, so its calls are
    # meant to be served only via the catch-all: they must not be unserved, and
    # once catch-all edges are marked (2026-12-18) the detail says how many.
    left = [u for u in m["routes"].get("unserved", []) if u.startswith(_REST_PREFIX)]
    via = m["routes"]["totals"].get("catch_all_only")
    note = f"; {via} only via catch-all (a dispatcher)" if via is not None else ""
    return not left, (", ".join(left) or "-") + note


CHECKS: list[tuple[str, str, Callable[[dict], tuple[bool, str]]]] = [
    ("G1", "sibling imports in a script dir resolve", g1),
    ("G2", "tool-loaded config files are roots", g2),
    ("G3", "overview reports test_only", g3),
    ("G4", "importers action answers from the snapshot", g4),
    ("C1", "self-calls into a base class in another file resolve", c1),
    ("S1", "MCP tools that write the DB reach a sink", s1),
    ("S2", "every HTTP entry's handler resolves", s2),
    ("S3", "surface summary is under 16 KB", s3),
    ("E1", "env read through a helper or a constant counts as read", e1),
    ("E2", "names only tests touch are not one-sided findings", e2),
    ("T1", "SQL keywords in comments are not tables", t1),
    ("T2", "a table used in its defining file is used", t2),
    ("T3", "test-fixture tables are not listed one by one", t3),
    ("R1", "starlette routes added by constant, dict and prefix are served", r1),
    ("R2", "the stdlib UI server's /api/ prefix is served", r2),
    ("D1", "[build-system].requires counts as declared", d1),
    ("D2", "CLI, plugin, type and config packages are used", d2),
    ("U1", "unused finds the dead functions", u1),
    ("U2", "unused finds the test-only functions", u2),
    ("U3", "unused does not call live code dead", u3),
    ("U4", "a subclass of a library class is maybe external", u4),
    ("V1", "each hook route reaches its own _run_ handler and no other", v1),
    ("V2", "routes served by a factory call reach a sink", v2),
    ("V3", "a class handed to the stdlib server reaches its handlers", v3),
    ("V4", "a call through a re-export reaches its target", v4),
    ("V5", "only the true zeros reach nothing", v5),
    ("U5", "an instance passed to an external call is maybe external, with where", u5),
    ("R3", "calls under a catch-all route are served", r3),
]


def score(m: dict) -> list[dict]:
    out = []
    for cid, what, fn in CHECKS:
        try:
            ok, detail = fn(m)
        except Exception as exc:  # noqa: BLE001 - a check that cannot run is a fail
            ok, detail = False, f"{type(exc).__name__}: {exc}"
        out.append({"id": cid, "check": what, "pass": bool(ok), "detail": detail})
    return out
