"""bench v2: graded metrics and the question schema (spec written ahead of the code)."""

from __future__ import annotations

import math

import pytest

from bench.v2.metrics import (
    answerable,
    first_relevant_rank,
    mrr,
    ndcg_at_k,
    recall_at_k,
    unjudged_at_k,
)
from bench.v2.schema import Question, load_questions, save_questions
from bench.v2.score import aggregate, score_question

# --- ndcg ------------------------------------------------------------------


def test_ndcg_perfect_order_is_one():
    grades = {"a": 2, "b": 1, "c": 0}
    assert ndcg_at_k(grades, ["a", "b", "c"], 10) == pytest.approx(1.0)


def test_ndcg_uses_exponential_gain_and_log2_discount():
    grades = {"a": 2, "b": 1}
    # DCG for [b, a]: (2^1-1)/log2(2) + (2^2-1)/log2(3)
    dcg = 1 / math.log2(2) + 3 / math.log2(3)
    idcg = 3 / math.log2(2) + 1 / math.log2(3)
    assert ndcg_at_k(grades, ["b", "a"], 10) == pytest.approx(dcg / idcg)


def test_ndcg_unjudged_counts_as_zero_and_cutoff_applies():
    grades = {"a": 2}
    assert ndcg_at_k(grades, ["x", "a"], 1) == 0.0
    assert ndcg_at_k(grades, ["x", "a"], 2) == pytest.approx(1 / math.log2(3))


def test_ndcg_ideal_is_capped_at_k():
    # Three grade-2 memories, k=1: the ideal list is ONE grade-2 hit.
    grades = {"a": 2, "b": 2, "c": 2}
    assert ndcg_at_k(grades, ["a"], 1) == pytest.approx(1.0)


def test_ndcg_no_relevant_memory_is_zero_not_nan():
    assert ndcg_at_k({"a": 0}, ["a"], 10) == 0.0
    assert ndcg_at_k({}, [], 10) == 0.0


# --- rank metrics (grade >= 2 is "relevant" by default) --------------------


def test_first_relevant_rank_and_mrr():
    grades = {"a": 1, "b": 2}
    assert first_relevant_rank(grades, ["a", "b"]) == 2
    assert mrr(grades, ["a", "b"]) == 0.5
    assert first_relevant_rank(grades, ["a"]) is None
    assert mrr(grades, ["a"]) == 0.0
    assert mrr(grades, ["a", "b"], min_grade=1) == 1.0


def test_recall_at_k_over_grade_two_set():
    grades = {"a": 2, "b": 2, "c": 1}
    assert recall_at_k(grades, ["a", "c", "b"], 2) == 0.5
    assert recall_at_k(grades, ["a", "c", "b"], 3) == 1.0
    assert recall_at_k({"c": 1}, ["c"], 1) == 0.0


def test_unjudged_at_k():
    assert unjudged_at_k({"a": 0}, ["a", "x", "y"], 2) == 1
    assert unjudged_at_k({"a": 0}, ["a", "x", "y"], 10) == 2


def test_answerable():
    assert answerable({"a": 2})
    assert not answerable({"a": 1, "b": 0})
    assert not answerable({})


# --- schema ----------------------------------------------------------------


def test_questions_roundtrip_jsonl(tmp_path):
    qs = [
        Question(id="A-1", track="A", query="how do we cut a release", namespaces=("gingugu",)),
        Question(id="B-1", track="B", query="yo ho", asked_at="2026-12-01T00:00:00+00:00"),
    ]
    path = tmp_path / "q.jsonl"
    save_questions(path, qs)
    assert len(path.read_text().strip().splitlines()) == 2
    assert load_questions(path) == qs


@pytest.mark.parametrize(
    "bad",
    [
        '{"id": "x", "track": "Z", "query": "q"}',
        '{"id": "x", "track": "A", "query": "   "}',
        '{"id": "x", "track": "A", "query": "q"}\n{"id": "x", "track": "A", "query": "r"}',
    ],
)
def test_load_questions_rejects_bad_rows(tmp_path, bad):
    path = tmp_path / "q.jsonl"
    path.write_text(bad + "\n")
    with pytest.raises(ValueError):
        load_questions(path)


# --- score -----------------------------------------------------------------


def test_score_question_keys():
    s = score_question({"a": 2, "b": 1}, ["b", "a", "z"])
    assert set(s) == {"mrr", "ndcg@10", "recall@1", "recall@5", "recall@10", "unjudged@10"}
    assert s["mrr"] == 0.5
    assert s["unjudged@10"] == 1.0


def test_aggregate_ranks_answerable_only_and_reports_answerable_rate():
    qa = Question(id="A-1", track="A", query="q1")
    qb_yes = Question(id="B-1", track="B", query="q2")
    qb_no = Question(id="B-2", track="B", query="q3")
    rows = [
        (qa, {"a": 2}, ["a"]),
        (qb_yes, {"b": 2}, ["x", "b"]),
        (qb_no, {"c": 0}, ["c"]),  # unanswerable: excluded from rank metrics
    ]
    out = aggregate(rows)
    assert out["A"]["mrr"] == 1.0
    assert out["B"]["mrr"] == 0.5
    assert out["B"]["answerable_rate"] == 0.5
    assert out["B"]["questions"] == 2
    assert out["B"]["answerable"] == 1
    assert out["all"]["mrr"] == pytest.approx(0.75)
    assert out["all"]["questions"] == 3
