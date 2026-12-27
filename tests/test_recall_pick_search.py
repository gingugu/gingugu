"""The prompt hook picks through production search(), behind a score cutoff.

``bench/v2/hook_sweep.py`` measured it on 600 real prompts: search()'s top-1,
injected only when its composite score clears 0.836, served a right answer to
74 prompts at 42% precision, against the cosine gate's 25 at 28%.

These pin the policy around search(), not search() itself: what is eligible,
that only the top eligible hit can be injected, and the cutoff. search() is
faked, so they run offline and instantly.
"""

from __future__ import annotations

import uuid
from types import SimpleNamespace

import pytest

from gingugu import recall_pick
from gingugu.database import Database
from gingugu.recall_gate import DEFAULT_SCORE_BAR, GateConfig

NS = "test-brain"


@pytest.fixture
def brain(tmp_path):
    path = tmp_path / "memories.db"
    db = Database(path)
    db.connect()
    ns_id = str(uuid.uuid4())
    db.conn.execute(
        "INSERT INTO namespaces (id, name, created_at, updated_at) VALUES (?,?,'t','t')",
        (ns_id, NS),
    )
    db.conn.commit()
    db.close()
    return path, ns_id


def _mem(ns_id, mid, score, *, type="bug", pinned=False):
    return SimpleNamespace(
        id=mid, title=f"t-{mid}", content=f"body of {mid}", type=SimpleNamespace(value=type),
        namespace_id=ns_id, pinned=pinned, score=score,
    )  # fmt: skip


def _pick(monkeypatch, brain, hits, *, cfg=None, suppressed=frozenset()):
    path, ns_id = brain
    seen = {}

    def fake_search(conn, **kw):
        seen.update(kw)
        return [_mem(ns_id, *h[:2], **(h[2] if len(h) > 2 else {})) for h in hits]

    monkeypatch.setattr("gingugu.search.search", fake_search)
    logged = []
    monkeypatch.setattr("gingugu.prompt_hook.log_prompt", lambda *a: logged.append(a))
    provider = SimpleNamespace(enabled=True)
    picked = recall_pick.pick(
        path, provider, "why does the wal grow", [NS], cfg or GateConfig(), set(suppressed), "s1"
    )
    return picked, seen, logged


def test_the_top_hit_above_the_cutoff_is_injected(monkeypatch, brain):
    picked, seen, _ = _pick(monkeypatch, brain, [("a", 0.90), ("b", 0.88)])
    assert [c.id for c in picked] == ["a"]  # top-1 only: that is what was measured
    assert picked[0].namespace == NS and picked[0].type == "bug"
    assert picked[0].similarity == pytest.approx(0.90)
    assert seen["namespace_id"] == brain[1]
    assert seen["query"] == "why does the wal grow"


def test_a_top_hit_below_the_cutoff_injects_nothing(monkeypatch, brain):
    picked, _, logged = _pick(monkeypatch, brain, [("a", DEFAULT_SCORE_BAR - 0.001)])
    assert picked == []
    assert logged and logged[0][3] == []  # a silent prompt is still logged


def test_ineligible_hits_are_skipped_not_counted(monkeypatch, brain):
    hits = [("ctx", 0.95, {"type": "context"}), ("pin", 0.94, {"pinned": True}), ("a", 0.90)]
    picked, _, _ = _pick(monkeypatch, brain, hits)
    assert [c.id for c in picked] == ["a"]


def test_a_suppressed_memory_gives_way_to_the_next(monkeypatch, brain):
    picked, _, _ = _pick(monkeypatch, brain, [("a", 0.95), ("b", 0.90)], suppressed={"a"})
    assert [c.id for c in picked] == ["b"]


def test_the_cutoff_judges_the_top_eligible_hit_only(monkeypatch, brain):
    """A weak top hit is not rescued by a later one: a lower rank cannot score higher."""
    picked, _, _ = _pick(monkeypatch, brain, [("a", 0.80)])
    assert picked == []


def test_the_score_bar_is_tunable(monkeypatch, brain):
    picked, _, _ = _pick(monkeypatch, brain, [("a", 0.80)], cfg=GateConfig(score_bar=0.75))
    assert [c.id for c in picked] == ["a"]


def test_search_runs_on_the_calibrated_weights(monkeypatch, brain):
    """The cutoff is a number on one scoring formula; a configured one would move it."""
    from gingugu.config import _DEFAULT_WEIGHTS

    _, seen, _ = _pick(monkeypatch, brain, [("a", 0.9)])
    assert seen["weights"] == _DEFAULT_WEIGHTS
    assert seen["decay_lambda"] == recall_pick.DECAY_LAMBDA


def test_an_unknown_namespace_injects_nothing(monkeypatch, brain):
    path, _ = brain
    monkeypatch.setattr("gingugu.search.search", lambda *a, **k: pytest.fail("searched"))
    monkeypatch.setattr("gingugu.prompt_hook.log_prompt", lambda *a: None)
    provider = SimpleNamespace(enabled=True)
    assert recall_pick.pick(path, provider, "q", ["nope"], GateConfig(), set(), "s") == []


def test_a_disabled_encoder_injects_nothing(monkeypatch, brain):
    path, _ = brain
    monkeypatch.setattr("gingugu.search.search", lambda *a, **k: pytest.fail("searched"))
    provider = SimpleNamespace(enabled=False)
    assert recall_pick.pick(path, provider, "q", [NS], GateConfig(), set(), "s") == []
