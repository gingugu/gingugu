"""X4 drift, slice 1: ``drift.diff(old, new)`` - what a change did to the architecture.

Pure math over two graphs, no model anywhere (the design law). Four signals:

1. **Load-time cycles**: strongly connected components over edges whose kind
   is neither ``lazy`` (an import inside a function) nor ``type_checking``. New,
   broken, and grown (an old cycle that gained a member is grown, not new).
   Counting every edge kind turns the answer into lazy-import noise.
2. **Top-k by PageRank**: the files entering and leaving it. Deterministic:
   ties are broken by path.
3. **Cross-area dependencies**: the first edge between two areas (the directory
   at depth 2, e.g. ``pkg/x``), reported once however many edges follow it.
4. **Deltas**: edges and files added and removed, and fan-in growth.

Each list is sorted, so the same two graphs always give the same answer.
"""

from __future__ import annotations

from gingugu.xray import drift
from tests.drift_fixtures import commit, git, graph, make_repo, no_git_env  # noqa: F401

# --- cycles ---------------------------------------------------------------


def test_a_new_module_level_import_loop_is_one_new_cycle():
    old = graph([("a.py", "b.py")])
    new = graph([("a.py", "b.py"), ("b.py", "a.py")])
    out = drift.diff(old, new)
    assert out["cycles"]["new"] == [["a.py", "b.py"]]
    assert out["cycles"]["broken"] == []
    assert out["cycles"]["grown"] == []


def test_a_lazy_or_type_checking_back_edge_is_not_a_cycle():
    old = graph([("a.py", "b.py")])
    for kind in ("lazy", "type_checking"):
        new = graph([("a.py", "b.py"), ("b.py", "a.py", kind)])
        assert drift.diff(old, new)["cycles"]["new"] == [], kind


def test_a_conditional_back_edge_is_still_load_time():
    old = graph([("a.py", "b.py")])
    new = graph([("a.py", "b.py"), ("b.py", "a.py", "conditional")])
    assert drift.diff(old, new)["cycles"]["new"] == [["a.py", "b.py"]]


def test_a_cycle_the_change_breaks_is_reported_broken():
    old = graph([("a.py", "b.py"), ("b.py", "a.py")])
    new = graph([("a.py", "b.py")])
    out = drift.diff(old, new)
    assert out["cycles"]["broken"] == [["a.py", "b.py"]]
    assert out["cycles"]["new"] == []


def test_a_cycle_that_gains_a_member_is_grown_not_new():
    old = graph([("a.py", "b.py"), ("b.py", "a.py"), ("c.py", "a.py")])
    new = graph([("a.py", "b.py"), ("b.py", "c.py"), ("c.py", "a.py")])
    out = drift.diff(old, new)
    grown = {"before": ["a.py", "b.py"], "after": ["a.py", "b.py", "c.py"]}
    assert out["cycles"]["grown"] == [grown]
    assert out["cycles"]["new"] == []
    assert out["cycles"]["broken"] == []


def test_an_unchanged_cycle_is_not_reported():
    both = graph([("a.py", "b.py"), ("b.py", "a.py"), ("c.py", "a.py")])
    cycles = drift.diff(both, both)["cycles"]
    assert cycles == {"new": [], "broken": [], "grown": []}


# --- top-k ----------------------------------------------------------------

_LEAVES = [f"f{i}.py" for i in range(1, 9)]


def test_a_file_whose_importers_triple_enters_the_top_k():
    base = [("f1.py", "core.py"), ("f2.py", "core.py"), ("f3.py", "core.py")]
    base += [("f4.py", "other1.py"), ("f5.py", "other2.py")]
    old = graph([*base, ("f6.py", "zhub.py")], extra=tuple(_LEAVES))
    new = graph(
        [*base, ("f6.py", "zhub.py"), ("f7.py", "zhub.py"), ("f8.py", "zhub.py")],
        extra=tuple(_LEAVES),
    )
    out = drift.diff(old, new, top_k=3)
    # Old top 3: core, then other1 / other2 / zhub tie at one importer each and
    # the tie goes by path. New: zhub has three importers and pushes other2 out.
    assert out["top"]["entered"] == ["zhub.py"]
    assert out["top"]["left"] == ["other2.py"]
    assert out["top"]["k"] == 3
    assert drift.diff(old, new, top_k=3) == out  # deterministic


def test_top_k_defaults_to_the_module_constant():
    g = graph([("a.py", "b.py")])
    assert drift.diff(g, g)["top"]["k"] == drift.TOP_K


# --- cross-area -----------------------------------------------------------


def test_the_first_edge_between_two_areas_is_reported_once():
    old = graph([("pkg/x/a.py", "pkg/x/b.py")], extra=("pkg/y/c.py", "pkg/y/d.py"))
    new = graph(
        [("pkg/x/a.py", "pkg/x/b.py"), ("pkg/x/a.py", "pkg/y/c.py"), ("pkg/x/b.py", "pkg/y/d.py")]
    )
    assert drift.diff(old, new)["cross_area"] == [{"from": "pkg/x", "to": "pkg/y"}]


def test_an_edge_between_areas_already_linked_is_not_new():
    old = graph([("pkg/x/a.py", "pkg/y/c.py")], extra=("pkg/x/b.py", "pkg/y/d.py"))
    new = graph([("pkg/x/a.py", "pkg/y/c.py"), ("pkg/x/b.py", "pkg/y/d.py")])
    assert drift.diff(old, new)["cross_area"] == []


def test_a_deeper_file_belongs_to_its_depth_two_area():
    old = graph([], extra=("pkg/x/a.py", "pkg/x/sub/c.py"))
    new = graph([("pkg/x/sub/c.py", "pkg/x/a.py")])
    assert drift.diff(old, new)["cross_area"] == []


# --- deltas ---------------------------------------------------------------


def test_edges_files_and_fan_in_deltas():
    old = graph([("a.py", "hub.py"), ("gone.py", "hub.py")], extra=("b.py", "c.py"))
    new = graph([("a.py", "hub.py"), ("b.py", "hub.py"), ("c.py", "hub.py"), ("new.py", "a.py")])
    out = drift.diff(old, new)
    assert out["files"] == {"added": ["new.py"], "removed": ["gone.py"]}
    assert out["edges"]["added"] == [
        {"src": "b.py", "dst": "hub.py", "kind": "module"},
        {"src": "c.py", "dst": "hub.py", "kind": "module"},
        {"src": "new.py", "dst": "a.py", "kind": "module"},
    ]
    assert out["edges"]["removed"] == [{"src": "gone.py", "dst": "hub.py", "kind": "module"}]
    # Growth only, on files in both graphs; most growth first, ties by path.
    assert out["fan_in"] == [
        {"path": "a.py", "before": 0, "after": 1},
        {"path": "hub.py", "before": 2, "after": 3},
    ]


def test_the_same_graph_has_no_drift():
    g = graph([("a.py", "b.py"), ("b.py", "c.py")])
    out = drift.diff(g, g)
    assert out["files"] == {"added": [], "removed": []}
    assert out["edges"] == {"added": [], "removed": []}
    assert out["fan_in"] == []
    assert out["cross_area"] == []
    assert out["top"]["entered"] == [] and out["top"]["left"] == []


# --- through real parses --------------------------------------------------

BOARD = {
    "src/gingugu/__init__.py": "",
    "src/gingugu/board_common.py": "LIMIT = 20\n",
    "src/gingugu/board.py": "from . import board_common\n\ndef post():\n    return 1\n",
    "src/gingugu/board_inbox.py": "from . import board_common\n\ndef inbox():\n    return []\n",
}


def test_the_board_re_export_cycle_is_found_between_two_commits(tmp_path):
    # The shape #223 left on main: board.py re-exports inbox from board_inbox.py,
    # which imports a helper back from board.py, both at module level.
    repo = make_repo(tmp_path, BOARD)
    before = git(repo, "rev-parse", "HEAD")
    after = commit(
        repo,
        {
            "src/gingugu/board.py": (
                "from . import board_common\nfrom .board_inbox import inbox as inbox\n\n"
                "def _where():\n    return 1\n"
            ),
            "src/gingugu/board_inbox.py": (
                "from . import board_common\nfrom .board import _where\n\n"
                "def inbox():\n    return _where()\n"
            ),
        },
    )
    out = drift.diff(drift.snapshot(repo, before, None), drift.snapshot(repo, after, None))
    assert out["cycles"]["new"] == [["src/gingugu/board.py", "src/gingugu/board_inbox.py"]]


def test_a_function_level_import_back_is_not_a_cycle_in_real_code(tmp_path):
    repo = make_repo(tmp_path, BOARD)
    before = git(repo, "rev-parse", "HEAD")
    after = commit(
        repo,
        {
            "src/gingugu/board.py": "from .board_inbox import inbox as inbox\n",
            "src/gingugu/board_inbox.py": (
                "from typing import TYPE_CHECKING\n\nif TYPE_CHECKING:\n"
                "    from . import board\n\n"
                "def inbox():\n    from .board import post\n    return post()\n"
            ),
        },
    )
    out = drift.diff(drift.snapshot(repo, before, None), drift.snapshot(repo, after, None))
    assert out["cycles"]["new"] == []
