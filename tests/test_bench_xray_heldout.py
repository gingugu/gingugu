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
    before, after = _run([f"GET /{i}" for i in range(20)], []), _run(
        [f"GET /{i}" for i in range(20)], []
    )
    sheet, key = hs.sample([before, after], per_class=20, seed=1)
    for i, row in enumerate(sheet):
        row["verdict"] = "wrong" if i < 1 else "correct"
    scores = hs.score(sheet, key)
    cell = scores[1]["zero_reach"]
    assert (cell["n"], cell["correct"], cell["precision"]) == (20, 19, 0.95)
    assert 0.7 < cell["lower"] < 0.95
    assert hs.bar(scores, 0, 1) == []
    for row in sheet[:5]:
        row["verdict"] = "wrong"
    assert any("zero_reach" in f for f in hs.bar(hs.score(sheet, key), 0, 1))


def test_wilson_bounds():
    assert hs.wilson_lower(0, 0) == 0.0
    assert round(hs.wilson_lower(20, 20), 3) == 0.839


def test_the_summary_keeps_only_numbers_and_cites():
    s = heldout.summarize(_run(["GET /a"], ["f"]))
    (repo,) = s["repos"]
    assert repo == "r@abc"
    text = str(s)
    assert "a.py" not in text and "b.py" not in text and s["repos"][repo]["zero_reach"] == 1
