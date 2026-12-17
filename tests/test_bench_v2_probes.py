"""bench v2 track D: the unique-phrase probes, wired into the v2 pipeline.

A probe asks for a phrase that occurs in exactly one memory of its namespace,
so its label is proven by a corpus scan, not judged. The track therefore needs
no LLM at all: it is scored closed-world, and its per-position rows (head,
middle, tail) keep the embedder's 512-token truncation visible.
"""

from __future__ import annotations

import json

import pytest

from bench.dataset import FixtureMemory, GoldenDataset
from bench.dataset import Question as V1Question
from bench.runner import build_fixture_db
from bench.v2.probes import (
    closed_world_grades,
    kind_of,
    make_questions,
    score_track,
    stage_mine_d,
    stage_score_d,
)
from bench.v2.schema import load_questions

BODIES = {
    "s1": "alpha bravo charlie delta echo shared filler words keep going onward kilo lima mike",
    "s2": "november oscar papa quebec romeo shared filler words keep going onward sierra tango",
    "s3": "uniform victor whiskey xray yankee shared filler words keep going onward zulu amber",
}


def _m(key, ns="gingugu", conf="verified", title=None, body=None):
    return FixtureMemory(
        key=key,
        namespace=ns,
        type="workflow",
        title=title or f"Session end 2026-12-0{key[-1]} notes",
        content=body or BODIES[key],
        confidence=conf,
        age_days=5,
    )


@pytest.fixture
def brain():
    ds = GoldenDataset(
        name="t",
        description="",
        questions=[V1Question(id="x", query="x", relevant=["s1"])],
        memories=[
            _m("s1"),
            _m("s2"),
            _m("s3"),
            _m("lone", title="Completely different shape", body="nothing to see here at all"),
        ],
    )
    return build_fixture_db(ds)


def test_make_questions_are_track_d_with_proven_labels(brain):
    conn, ids = brain
    out = make_questions(conn, n=100, seed="s")
    assert out, "a three-member family must yield probes"
    targets = {ids[k] for k in ("s1", "s2", "s3")}
    seen_ids = set()
    for q, labels in out:
        assert q.track == "D"
        assert q.id.startswith("D-") and q.id not in seen_ids
        seen_ids.add(q.id)
        assert q.namespaces == ("gingugu",)
        assert q.asked_at is None
        assert q.query.startswith("what did we say about ")
        ((target, grade),) = labels.items()
        assert grade == 2 and target in targets
        assert kind_of(q) in ("head", "middle", "tail")
        assert q.source == f"probe:{kind_of(q)}:{target}"
        # The label proof: the phrase occurs in the target and in no sibling.
        phrase = q.query.removeprefix("what did we say about ").lower()
        holders = [k for k, body in BODIES.items() if phrase in body.lower()]
        assert [ids[h] for h in holders] == [target]


def test_make_questions_sampling_is_deterministic_and_capped(brain):
    conn, _ = brain
    full = make_questions(conn, n=100, seed="s")
    a = make_questions(conn, n=2, seed="s")
    b = make_questions(conn, n=2, seed="s")
    assert len(a) == 2 and [q.id for q, _ in a] == [q.id for q, _ in b]
    assert {q.id for q, _ in a} <= {q.id for q, _ in full}


def test_kind_of_rejects_non_probe():
    from bench.v2.schema import Question

    with pytest.raises(ValueError):
        kind_of(Question(id="C-1", track="C", query="q", source="chain:x"))


def test_closed_world_grades_zero_fill_retrieved():
    grades = closed_world_grades({"t": 2}, ["a", "t", "b"])
    assert grades == {"t": 2, "a": 0, "b": 0}


def test_score_track_overall_and_per_kind(brain):
    conn, _ = brain
    out = make_questions(conn, n=100, seed="s")
    qs = [q for q, _ in out]
    labels = {q.id: lab for q, lab in out}
    # Perfect retriever: target at rank 1 for every question.
    ranked = {q.id: [next(iter(labels[q.id]))] for q in qs}
    block = score_track(qs, labels, ranked)
    assert block["all"]["questions"] == len(qs)
    assert block["all"]["mrr"] == 1.0
    assert block["all"]["unjudged@10"] == 0.0
    kinds = {kind_of(q) for q in qs}
    for kind in kinds:
        assert block[kind]["mrr"] == 1.0
    # Target at rank 2 behind an unlabelled memory: closed world, still judged.
    ranked = {q.id: ["noise", next(iter(labels[q.id]))] for q in qs}
    block = score_track(qs, labels, ranked)
    assert block["all"]["mrr"] == 0.5
    assert block["all"]["recall@1"] == 0.0
    assert block["all"]["unjudged@10"] == 0.0


def test_stages_write_d_files_only(brain, tmp_path):
    conn, _ = brain
    (tmp_path / "questions.jsonl").write_text("sentinel\n")
    stage_mine_d(conn, tmp_path, n=100, seed="s")
    assert (tmp_path / "questions.jsonl").read_text() == "sentinel\n"  # untouched
    qs = load_questions(tmp_path / "d_questions.jsonl")
    labels = json.loads((tmp_path / "d_labels.json").read_text())
    assert qs and set(labels) == {q.id for q in qs}

    def perfect(q, k):
        return [next(iter(labels[q.id]))]

    def empty(q, k):
        return []

    report = stage_score_d(tmp_path, {"perfect": perfect, "empty": empty})
    on_disk = json.loads((tmp_path / "report-d.json").read_text())
    assert on_disk == report
    assert report["perfect"]["all"]["mrr"] == 1.0
    assert report["empty"]["all"]["mrr"] == 0.0


def test_no_n_keeps_every_probe(brain):
    """Decided 2026-12-17: probes are free, so the default run takes all of them."""
    conn, _ = brain
    every = make_questions(conn, n=None, seed="s")
    assert len(every) > 2
    assert [q.id for q, _ in make_questions(conn, n=2, seed="s")] == [q.id for q, _ in every[:2]]


def test_a_probe_aimed_at_a_superseded_memory_is_not_asked(brain):
    """Production serves a superseded memory's newest version (since 0.64.0), so
    a probe whose target was replaced would score the right answer as a miss.
    Measured on the 2026-12-15 snapshot: 284 of 1,006 probes."""
    conn, ids = brain
    old, new = ids["s1"], ids["s2"]
    before = {next(iter(lab)) for _, lab in make_questions(conn, n=None, seed="s")}
    assert old in before, "fixture must yield a probe at the soon-superseded memory"
    conn.execute(
        "INSERT INTO relations (id, source_id, target_id, relation_type, created_at) "
        "VALUES ('r1', ?, ?, 'supersedes', '2026-12-17T00:00:00+00:00')",
        (new, old),
    )
    after = {next(iter(lab)) for _, lab in make_questions(conn, n=None, seed="s")}
    assert old not in after
    assert new in after, "the superseder is live and keeps its probes"
