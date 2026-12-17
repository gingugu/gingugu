"""bench v2 track E: the LongMemEval adapter (public, comparable retrieval number).

Each LongMemEval question carries its own haystack of chat sessions. The adapter
ingests one memory per session into a fresh in-memory store, asks the question
through the production search path, and scores the ranked session ids with the
official retrieval metrics (binary relevance against ``answer_session_ids``).
Abstention questions (``_abs``) have no gold session and are skipped, as the
official evaluation does.
"""

from __future__ import annotations

import json
import math

import pytest

from bench.v2.longmemeval import (
    Instance,
    build_store,
    evaluate,
    load_instances,
    ndcg_any,
    recall_all,
    recall_any,
    session_text,
)


def _inst(qid="q1", qtype="single-session-user", answer=("s2",)):
    return {
        "question_id": qid,
        "question_type": qtype,
        "question": "What breed is my dog Biscuit?",
        "answer": "corgi",
        "question_date": "2023/05/30 (Tue) 10:00",
        "haystack_session_ids": ["s1", "s2", "s3"],
        "haystack_dates": [
            "2023/05/01 (Mon) 09:00",
            "2023/05/10 (Wed) 09:00",
            "2023/05/20 (Sat) 09:00",
        ],
        "haystack_sessions": [
            [
                {"role": "user", "content": "Recommend a pasta recipe for tonight."},
                {"role": "assistant", "content": "Try cacio e pepe."},
            ],
            [
                {
                    "role": "user",
                    "content": "My corgi Biscuit keeps chewing shoes.",
                    "has_answer": True,
                },
                {"role": "assistant", "content": "Corgis need chew toys and exercise."},
            ],
            [
                {"role": "user", "content": "How do I change a bike tire?"},
                {"role": "assistant", "content": "Remove the wheel first."},
            ],
        ],
        "answer_session_ids": list(answer),
    }


@pytest.fixture
def lme_file(tmp_path):
    path = tmp_path / "lme.json"
    path.write_text(
        json.dumps(
            [_inst(), _inst(qid="q2_abs", answer=()), _inst(qid="q3", qtype="multi-session")]
        )
    )
    return path


def test_load_instances_parses_and_flags_abstention(lme_file):
    insts = load_instances(lme_file)
    assert [i.question_id for i in insts] == ["q1", "q2_abs", "q3"]
    first = insts[0]
    assert isinstance(first, Instance)
    assert first.abstention is False and insts[1].abstention is True
    assert first.answer_session_ids == ("s2",)
    assert [s[0] for s in first.sessions] == ["s1", "s2", "s3"]
    assert first.sessions[1][1] == "2023/05/10 (Wed) 09:00"


def test_session_text_renders_roles():
    text = session_text([{"role": "user", "content": "hi"}, {"role": "assistant", "content": "yo"}])
    assert text == "user: hi\nassistant: yo"


def test_build_store_one_memory_per_session_backdated(lme_file):
    inst = load_instances(lme_file)[0]
    conn, sid_to_mid = build_store(inst, embedder=None)
    assert set(sid_to_mid) == {"s1", "s2", "s3"}
    rows = conn.execute("SELECT id, created_at, content FROM memories").fetchall()
    assert len(rows) == 3
    by_id = {r["id"]: r for r in rows}
    assert by_id[sid_to_mid["s2"]]["created_at"].startswith("2023-05-10")
    assert "corgi Biscuit" in by_id[sid_to_mid["s2"]]["content"]


def test_official_metrics():
    gold = {"a", "b"}
    assert recall_any(gold, ["x", "a", "y"], 2) == 1.0
    assert recall_any(gold, ["x", "y", "a"], 2) == 0.0
    assert recall_all(gold, ["a", "x", "b"], 2) == 0.0
    assert recall_all(gold, ["a", "x", "b"], 3) == 1.0
    # binary nDCG: DCG([x, a]) / IDCG([a, b]) at k=2
    expected = (1 / math.log2(3)) / (1 / math.log2(2) + 1 / math.log2(3))
    assert ndcg_any(gold, ["x", "a"], 2) == pytest.approx(expected)
    assert ndcg_any(set(), ["x"], 2) == 0.0


def test_evaluate_skips_abstention_and_breaks_down_by_type(lme_file):
    insts = load_instances(lme_file)
    calls = []

    def retrieve(inst, k):
        calls.append(inst.question_id)
        return ["s2", "s1", "s3"][:k] if inst.question_id == "q1" else ["s1", "s3", "s2"][:k]

    report = evaluate(insts, retrieve, ks=(1, 5))
    assert "q2_abs" not in calls
    assert report["all"]["questions"] == 2
    assert report["all"]["recall_any@1"] == 0.5
    assert report["all"]["recall_all@5"] == 1.0
    assert set(report["by_type"]) == {"single-session-user", "multi-session"}
    assert report["by_type"]["single-session-user"]["recall_any@1"] == 1.0
    assert report["skipped_abstention"] == 1


def test_production_search_finds_the_evidence_session(lme_file):
    from bench.v2.longmemeval import search_sessions

    inst = load_instances(lme_file)[0]
    ranked = search_sessions(inst, k=3, embedder=None)
    assert ranked[0] == "s2"
