"""The answer key: facts about gingugu that X-ray should get right.

Every fact here was verified by hand on 2026-12-17 (git grep, reading the code),
during the dead-code scan that found X-ray getting them wrong. A check reads only
the collected metrics, so an old run can be re-scored against a newer key.

Some code these checks name is dead on purpose and stays: ``_grant_for``,
``file_edges`` and ``_has_command`` are the fixtures ``unused`` must find.
"""

from __future__ import annotations

from collections.abc import Callable

# (file, symbol) pairs whose direct callers ``metrics.callers`` counts.
PROBES = [
    ("src/gingugu/storage_derived.py", "DerivedTables._prune_orphan_tags"),
    ("src/gingugu/storage_derived.py", "DerivedTables._record_access"),
    ("src/gingugu/serve_hooks.py", "_parse_recall"),
]

_CONFIG = ["hatch_build.py", "ui/vite.config.ts", "ui/postcss.config.js", "ui/src/vite-env.d.ts"]
_SIBLINGS = ["ui/demo_corpus.py", "ui/demo_activity.py"]
_READ_VIA_HELPER = [
    "MEMORY_EMBEDDINGS_ENABLED",
    "MEMORY_CREDENTIALS_ENABLED",
    "MEMORY_AUTO_CONTEXT_LIMIT",
    "MEMORY_CONFIRM_DESTRUCTIVE",
    "MEMORY_RECALL_HOOK_BAR",
    "MEMORY_RECALL_HOOK_CAP",
    "MEMORY_RECALL_HOOK_MARGIN",
    "GINGUGU_TEST_SHARD",
]
_TEST_ONLY_ENV = ["NEVER_SET_ANYWHERE", "KRAKEN_TOKEN", "BRAND_NEW", "ANOTHER_NEW", "AB"]
_DEV_TOOLS = [
    "python:ruff",
    "python:black",
    "python:pytest-asyncio",
    "python:pytest-timeout",
    "python:pytest-xdist",
    "npm:@types/react",
    "npm:@types/react-dom",
    "npm:@types/three",
    "npm:typescript",
    "npm:tailwindcss",
    "npm:@tailwindcss/postcss",
    "npm:postcss",
]
_SERVED = ["/token/derive", "/token/release", "/hook/recall", "/hook/inbox"]
_ZERO_REACH_TOOLS = ["memory_forget", "memory_namespaces", "memory_excerpt", "memory_unrelate"]
_DEAD = [
    "src/gingugu/serve.py::BearerAuthMiddleware._grant_for",
    "src/gingugu/xray/resolve.py::file_edges",
    "src/gingugu/bootstrap/settings.py::_has_command",
]
_TEST_ONLY_DEFS = [
    "src/gingugu/storage_derived.py::DerivedTables.get_embeddings_for",
    "src/gingugu/promote.py::already_promoted_ids",
    "src/gingugu/stats.py::count_dormant",
]
_LIVE = [
    "src/gingugu/storage_derived.py::DerivedTables._prune_orphan_tags",
    "src/gingugu/serve_hooks.py::_parse_recall",
    "src/gingugu/migrations/board.py::_migration_017_board",
    "src/gingugu/board_events.py::BoardBus.subscribe",
]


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
