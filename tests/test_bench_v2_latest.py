"""bench v2 track C: latest-state questions built from supersession chains.

A chain is a head memory plus everything it (transitively) supersedes. The
right answer to "what is the current state of X" is the head; every ancestor is
on topic but stale. That makes the labels structural - no judge needed for the
chain itself - and it is exactly the resume-note burial bug as a metric.
"""

from __future__ import annotations

import json

import pytest

from bench.dataset import FixtureMemory, FixtureRelation, GoldenDataset
from bench.dataset import Question as V1Question
from bench.runner import build_fixture_db
from bench.v2.latest import (
    build_question_prompt,
    find_chains,
    latest_at_1,
    make_questions,
    parse_question,
    stale_above_head,
)


def _m(key, age, ns="gingugu", conf="verified"):
    return FixtureMemory(
        key=key,
        namespace=ns,
        type="workflow",
        title=f"resume note {key}",
        content=f"state as of {key}",
        confidence=conf,
        age_days=age,
    )


def _sup(src, tgt):
    return FixtureRelation(source=src, target=tgt, type="supersedes")


@pytest.fixture
def brain():
    ds = GoldenDataset(
        name="t",
        description="",
        questions=[V1Question(id="x", query="x", relevant=["r3"])],
        memories=[
            _m("r1", 30),
            _m("r2", 20),
            _m("r3", 10),  # head of r3 -> r2 -> r1
            _m("lone", 5),  # no chain
            _m("d_old", 30),
            _m("d_head", 10, conf="deprecated"),  # deprecated head: skipped
            _m("inv_old", 5),
            _m("inv_head", 30),  # head OLDER than what it supersedes: skipped
            _m("x_old", 30, ns="crow"),
            _m("x_head", 10),  # cross-namespace edge: not followed
            _m("c1", 20),
            _m("c2", 10),  # cycle c1 <-> c2 must not hang
        ],
        relations=[
            _sup("r3", "r2"),
            _sup("r2", "r1"),
            _sup("d_head", "d_old"),
            _sup("inv_head", "inv_old"),
            _sup("x_head", "x_old"),
            _sup("c1", "c2"),
            _sup("c2", "c1"),
        ],
    )
    return build_fixture_db(ds)


def test_find_chains_valid_heads_only(brain):
    conn, ids = brain
    chains = {c.head_id: c for c in find_chains(conn)}
    assert ids["r3"] in chains
    chain = chains[ids["r3"]]
    assert chain.ancestor_ids == (ids["r2"], ids["r1"])  # newest -> oldest
    assert chain.namespace == "gingugu"
    for skipped in ("r2", "lone", "d_head", "inv_head", "x_head", "c1", "c2"):
        assert ids[skipped] not in chains, skipped


def test_question_prompt_comes_from_oldest_ancestor_only(brain):
    conn, ids = brain
    (chain,) = [c for c in find_chains(conn) if c.head_id == ids["r3"]]
    prompt = build_question_prompt(conn, chain)
    assert "resume note r1" in prompt
    assert "resume note r3" not in prompt and "resume note r2" not in prompt


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("What is the current state of the release?", "What is the current state of the release?"),
        ('  "Where do we stand on the Pi brain?"  \n', "Where do we stand on the Pi brain?"),
        ("\n\nQuestion: latest status of X7 hooks\nextra", "latest status of X7 hooks"),
    ],
)
def test_parse_question(raw, expected):
    assert parse_question(raw) == expected


@pytest.mark.parametrize("raw", ["", "   ", "short", "x" * 301])
def test_parse_question_rejects(raw):
    with pytest.raises(ValueError):
        parse_question(raw)


def test_make_questions_structural_labels(brain):
    conn, ids = brain
    chains = find_chains(conn)
    calls = []

    def call(prompt):
        calls.append(prompt)
        return "What is the latest resume point for this work?"

    out = make_questions(conn, chains, n=10, seed="s", call=call)
    assert len(out) == len(chains) == 1
    q, grades = out[0]
    assert q.track == "C"
    assert q.id == f"C-{ids['r3'][:12]}"
    assert q.source == f"chain:{ids['r3']}"
    assert q.namespaces == ("gingugu",)
    assert q.asked_at is None
    assert grades == {ids["r3"]: 2, ids["r2"]: 0, ids["r1"]: 0}
    assert len(calls) == 1


def test_make_questions_sampling_deterministic(brain):
    conn, _ = brain
    chains = find_chains(conn)
    a = make_questions(
        conn, chains, n=1, seed="s", call=lambda p: "What is the current state here?"
    )
    b = make_questions(
        conn, chains, n=1, seed="s", call=lambda p: "What is the current state here?"
    )
    assert json.dumps([q.id for q, _ in a]) == json.dumps([q.id for q, _ in b])


def test_latest_metrics():
    assert latest_at_1("h", ["h", "a"]) == 1.0
    assert latest_at_1("h", ["a", "h"]) == 0.0
    assert latest_at_1("h", []) == 0.0
    assert stale_above_head("h", ("a", "b"), ["a", "h"]) is True
    assert stale_above_head("h", ("a", "b"), ["h", "a"]) is False
    assert stale_above_head("h", ("a",), ["x", "a"]) is True  # head missing, stale present
    assert stale_above_head("h", ("a",), ["x", "y"]) is False
    assert stale_above_head("h", ("a",), ["x"] * 10 + ["a"], k=10) is False
