"""bench.xray.heldout_sample: the blind sample and its scoring are what grade a fix."""

from __future__ import annotations

from bench.xray import heldout
from bench.xray import heldout_sample as hs


def _line(name: str) -> int:
    return sum(map(ord, name))  # one entry, one line, in every run


def _run(zero_names: list[str], dead: list[str]) -> dict:
    entries = [
        {"kind": "http", "name": n, "path": "a.py", "line": _line(n), "handler": n}
        | {"resolved": True, "reach_total": 0, "first": None, "by_value": []}
        for n in zero_names
    ]
    rows = [{"path": "b.py", "line": _line(d), "symbol": d, "label": "dead"} for d in dead]
    return {
        "version": 12,
        "repos": [
            {
                "repo": "r",
                "sha": "abc",
                "surface": {"totals": {}, "entries": entries},
                "unused": {"totals": {}, "rows": rows},
                "routes": {"totals": {}, "edges": [], "unserved": []},
            }
        ],
    }


def test_the_sheet_never_names_a_run_and_shared_rows_are_verified_once():
    before, after = _run(["GET /a", "GET /b"], ["f"]), _run(["GET /b"], ["f", "g"])
    sheet, key = hs.sample([before, after], per_class=10, seed=1)
    assert all("run" not in row and "runs" not in row for row in sheet)
    b_rows = [r for r in sheet if r.get("entry") == "GET /b"]
    assert len(b_rows) == 1 and key["rows"][b_rows[0]["id"]]["runs"] == [0, 1]
    assert {r["class"] for r in sheet} == {"zero_reach", "dead"}


def test_the_same_seed_draws_the_same_sheet():
    run = _run([f"GET /{i}" for i in range(50)], [])
    a, _ = hs.sample([run], per_class=5, seed=3)
    b, _ = hs.sample([run], per_class=5, seed=3)
    assert [r["id"] for r in a] == [r["id"] for r in b] and len(a) == 5


def test_score_and_bar():
    names = [f"f{i}" for i in range(20)]
    before, after = _run([], names), _run([], names)
    sheet, key = hs.sample([before, after], per_class=20, seed=1)
    for i, row in enumerate(sheet):
        row["verdict"] = "wrong" if i < 1 else "correct"
    scores = hs.score(sheet, key)
    cell = scores[1]["dead"]
    assert (cell["n"], cell["correct"], cell["precision"]) == (20, 19, 0.95)
    assert 0.7 < cell["lower"] < 0.95
    assert hs.bar(scores, 0, 1) == []
    for row in sheet[:5]:
        row["verdict"] = "wrong"
    assert any("dead" in f for f in hs.bar(hs.score(sheet, key), 0, 1))


def test_zero_reach_is_reported_and_worded_as_incomplete_but_not_gated():
    """An under-approximate analysis cannot make a precise negative claim: zero_reach
    says reach may be incomplete, is still scored (as a recall signal), never gated."""
    run = _run([f"GET /{i}" for i in range(20)], [])
    rows = hs.claims(run)["zero_reach"]
    assert rows[0]["claim"] == "no path to a catalogued sink found (reach may be incomplete)"
    sheet, key = hs.sample([run, run], per_class=20, seed=1)
    for row in sheet:
        row["verdict"] = "wrong"
    scores = hs.score(sheet, key)
    assert scores[1]["zero_reach"]["precision"] == 0.0
    assert not [f for f in hs.bar(scores, 0, 1) if "zero_reach" in f]


def test_path_claims_say_may_reach_and_the_rubric_is_written_down():
    """A static call graph never evaluates a branch: every path claim is a may-reach."""
    run = _run([], [])
    hop = {"sink": "db:t", "path": "s.py", "line": 3, "via": ["h", "q"], "category": "db"}
    entry = {"kind": "http", "name": "GET /x", "path": "a.py", "line": 1, "handler": "h"}
    entry |= {"resolved": True, "reach_total": 1, "first": hop, "by_value": [hop]}
    run["repos"][0]["surface"]["entries"] = [entry]
    rows = hs.claims(run)
    for cls in ("reach_first", "by_value"):
        assert rows[cls][0]["claim"] == "may reach db:t at s.py:3 via h > q"
    doc = hs.__doc__ or ""
    assert "branch condition" in doc and "every hop" in doc


def test_a_truncated_path_says_so_and_carries_its_hop_count():
    """A path keeps its first MAX_VIA names: written as complete, its last listed name
    reads as the hop holding the sink and a correct claim is graded wrong."""
    run = _run([], [])
    hop = {"sink": "db:t", "path": "s.py", "line": 3, "via": ["h", "q"], "category": "db"}
    hop |= {"via_cut": True, "hops": 9}
    entry = {"kind": "http", "name": "GET /x", "path": "a.py", "line": 1, "handler": "h"}
    entry |= {"resolved": True, "reach_total": 1, "first": hop, "by_interface": [hop]}
    run["repos"][0]["surface"]["entries"] = [entry]
    rows = hs.claims(run)
    for cls in ("reach_first", "by_interface"):
        assert rows[cls][0]["claim"] == "may reach db:t at s.py:3 via h > q > ... (9 hops)"
    assert "> ..." in (hs.__doc__ or "")


def test_wilson_bounds():
    assert hs.wilson_lower(0, 0) == 0.0
    assert round(hs.wilson_lower(20, 20), 3) == 0.839


def test_the_summary_keeps_only_numbers_and_cites():
    s = heldout.summarize(_run(["GET /a"], ["f"]))
    (repo,) = s["repos"]
    assert repo == "r@abc"
    text = str(s)
    assert "a.py" not in text and "b.py" not in text and s["repos"][repo]["zero_reach"] == 1
