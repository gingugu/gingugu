"""Security review of the self-test stack (2026-12-17), ``unused``:

- F2: ``git grep -o`` output is streamed and capped per batch
  (``unused_refs.MAX_OUTPUT_BYTES``); past the cap git is stopped, and every name
  of that batch not already seen in code is *unchecked*: never labelled dead (it
  counts as referenced), and the answer says ``totals.unchecked`` and
  ``complete: false``.
- Batches are bounded by the total length of their ``-e`` arguments
  (``unused_refs.ARGV_BUDGET``) as well as by count, so Windows' 32K command line
  is never exceeded.
- Source lines are split as ``ast``/``tokenize`` split them, so a form feed cannot
  shift which line is read as a decorator.
- ``store.importers`` pages each list by ``limit``/``offset`` and reports totals.
"""

from __future__ import annotations

import pytest
from gingugu_xray import unused_refs, unused_tool

from tests.test_xray_edit_hook import _repo


def test_a_scan_budget_leaves_names_unchecked_never_dead(tmp_path, monkeypatch):
    # The pass reads app.py first and stops at the byte budget, before noise.py:
    # neither name was seen past its own definition, so neither may be called dead.
    monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_path / "x.db"))
    monkeypatch.setattr(unused_refs, "MAX_SCAN_BYTES", 10)
    files = {
        "app.py": "def flood():\n    pass\n\ndef _lonely():\n    pass\n",
        "noise.py": "flood = 1\n" + "flood\n" * 5000,
    }
    out = unused_tool.answer(str(_repo(tmp_path, files)), None, 200)
    labels = {r["symbol"]: r["label"] for r in out["unused"]}
    assert "flood" not in labels and "_lonely" not in labels
    assert out["totals"]["unchecked"] >= 1 and out["complete"] is False
    assert "unchecked" in out["text"]


def test_an_uncapped_run_is_complete(tmp_path, monkeypatch):
    monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_path / "x.db"))
    out = unused_tool.answer(str(_repo(tmp_path, {"a.py": "def _gone():\n    pass\n"})), None)
    assert out["complete"] is True and out["totals"]["unchecked"] == 0
    assert [r["symbol"] for r in out["unused"]] == ["_gone"]


def test_a_form_feed_does_not_hide_a_decorator(tmp_path, monkeypatch):
    monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_path / "x.db"))
    src = "x = 1\n\x0c\ndef reg(f):\n    return f\n\n@reg\ndef _hooked():\n    pass\n"
    out = unused_tool.answer(str(_repo(tmp_path, {"a.py": src})), None)
    assert "_hooked" not in {r["symbol"] for r in out["unused"]}
    assert out["totals"]["decorated"] == 1


def test_importers_pages_its_lists():
    from tests.test_xray_new_actions import _brain

    files = [("hub.py", False, False)] + [(f"m{i}.py", False, False) for i in range(30)]
    edges = [(f"m{i}.py", "hub.py", False) for i in range(30)]
    conn, sid = _brain(files, edges)
    from gingugu_xray import store

    out = store.importers(conn, sid, ["hub.py"], limit=10, offset=5)
    f = out["files"][0]
    assert f["importers_total"] == 30 and len(f["importers"]) == 10
    assert f["importers"][0]["path"] == sorted(p for p, _, _ in files[1:])[5]


@pytest.mark.parametrize("limit", [0, -1])
def test_importers_never_returns_a_negative_or_unbounded_page(limit):
    from gingugu_xray import store

    from tests.test_xray_new_actions import _brain

    conn, sid = _brain([("a.py", False, False), ("b.py", False, False)], [("b.py", "a.py", False)])
    f = store.importers(conn, sid, ["a.py"], limit=limit)["files"][0]
    assert f["importers"] == [] and f["importers_total"] == 1


def test_a_spent_deadline_leaves_names_unchecked_never_dead(tmp_path, monkeypatch):
    # The deadline ends the pass with names unchecked: a partial count is never
    # read as "no references", and nothing raises.
    monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_path / "x.db"))
    monkeypatch.setattr(unused_refs, "DEADLINE_S", 0.0)
    repo = _repo(tmp_path, {"a.py": "def _gone():\n    pass\n" * 2000})
    out = unused_tool.answer(str(repo), None, 200)
    assert all(r["label"] != "dead" for r in out["unused"])
    assert out["totals"]["unchecked"] >= 1 and out["complete"] is False
