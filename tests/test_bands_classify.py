"""Governance bands, slice 1: the pure half - class keys and the Wilson bound.

A class is the unit of trust, so its key has to be arithmetic over the row and
nothing else: same row in, same key out, no model, no clock, no database.
"""

from __future__ import annotations

import copy

import pytest

from gingugu import bands


def _edge(
    sim: float = 0.85,
    a: str = "alpha note",
    b: str = "beta note",
    ns_a: str = "ns-1",
    ns_b: str = "ns-1",
) -> dict:
    return {
        "kind": "edge",
        "score": sim,
        "namespace": "proj",
        "subject_namespace_id": ns_a,
        "object_namespace_id": ns_b,
        "subject_title": a,
        "object_title": b,
        "evidence": {"similarity": sim, "orphan_title": a, "candidate_title": b},
    }


def _cluster(size: int, namespaces: list[str] | None = None) -> dict:
    return {
        "kind": "cluster",
        "score": 1.0,
        "namespace": "proj",
        "subject_namespace_id": "ns-1",
        "object_namespace_id": None,
        "subject_title": "anchor",
        "object_title": None,
        "evidence": {
            "size": size,
            "members": [f"m{i}" for i in range(size)],
            "namespaces": namespaces or ["proj"],
        },
    }


def _core(namespace: str, rank: int) -> dict:
    return {
        "kind": "core",
        "score": 1.0,
        "namespace": namespace,
        "subject_namespace_id": "ns-1",
        "object_namespace_id": None,
        "subject_title": "a rule",
        "object_title": None,
        "evidence": {"rank_position": rank},
    }


# --- title templates -----------------------------------------------------------


@pytest.mark.parametrize(
    ("title", "template"),
    [
        ("Reflection (2026-08-17, 16th sail): the edges session", "Reflection ("),
        ("SESSION END 2026-12-03 (board fan-out sail): forks", "SESSION END"),
        ("RULE (2026-11-19): tickets go to In Progress", "RULE ("),
        ("2026-12-04: status.md resynced", None),
        ("alpha note", None),
        ("", None),
        (None, None),
    ],
)
def test_title_template(title, template) -> None:
    assert bands.title_template(title) == template


# --- edge classes --------------------------------------------------------------


def test_edge_template_pair_is_tpl_1() -> None:
    row = _edge(a="Reflection (2026-08-17): one", b="Reflection (2026-09-10): two")
    assert ":tpl=1:" in bands.classify(row)


def test_edge_one_side_not_a_template_is_tpl_0() -> None:
    row = _edge(a="Reflection (2026-08-17): one", b="deploy rollback notes")
    assert ":tpl=0:" in bands.classify(row)


def test_edge_two_different_templates_is_tpl_0() -> None:
    row = _edge(a="Reflection (2026-08-17): one", b="SESSION END 2026-12-03: two")
    assert ":tpl=0:" in bands.classify(row)


def test_edge_titles_come_from_the_evidence_snapshot() -> None:
    # A retitle after the decision must not move a decided row between classes.
    row = _edge(a="Reflection (2026-08-17): one", b="Reflection (2026-09-10): two")
    row["subject_title"] = "renamed later"
    row["object_title"] = "also renamed"
    assert ":tpl=1:" in bands.classify(row)


def test_edge_falls_back_to_joined_titles_without_evidence_titles() -> None:
    row = _edge(a="Reflection (2026-08-17): one", b="Reflection (2026-09-10): two")
    row["evidence"] = {"similarity": 0.85}
    assert ":tpl=1:" in bands.classify(row)


@pytest.mark.parametrize(
    ("sim", "bucket"),
    [(0.79, "lo"), (0.8, "mid"), (0.85, "mid"), (0.8999, "mid"), (0.9, "hi"), (0.93, "hi")],
)
def test_edge_similarity_buckets(sim, bucket) -> None:
    assert bands.classify(_edge(sim=sim)).endswith(f":sim={bucket}")


def test_edge_cross_namespace() -> None:
    assert ":xns=0:" in bands.classify(_edge(ns_a="ns-1", ns_b="ns-1"))
    assert ":xns=1:" in bands.classify(_edge(ns_a="ns-1", ns_b="ns-2"))


def test_edge_full_key_shape() -> None:
    row = _edge(sim=0.93, a="Reflection (2026-08-17): one", b="Reflection (2026-09-10): two")
    assert bands.classify(row) == "edge:tpl=1:xns=0:sim=hi"


# --- cluster classes -----------------------------------------------------------


@pytest.mark.parametrize(
    ("size", "bucket"), [(3, "s"), (4, "s"), (5, "m"), (6, "m"), (7, "l"), (9, "l")]
)
def test_cluster_size_buckets(size, bucket) -> None:
    assert bands.classify(_cluster(size)) == f"cluster:size={bucket}:xns=0"


def test_cluster_cross_namespace_from_evidence() -> None:
    assert bands.classify(_cluster(5, ["crow", "proj"])) == "cluster:size=m:xns=1"


def test_cluster_never_reads_score() -> None:
    a, b = _cluster(6), _cluster(6)
    b["score"] = 0.01
    assert bands.classify(a) == bands.classify(b)


# --- core classes --------------------------------------------------------------


@pytest.mark.parametrize(
    ("namespace", "rank", "key"),
    [
        ("crow", 2, "core:crow=1:rank=top"),
        ("crow", 3, "core:crow=1:rank=top"),
        ("crow", 4, "core:crow=1:rank=mid"),
        ("crow", 8, "core:crow=1:rank=mid"),
        ("gingugu", 1, "core:crow=0:rank=top"),
        ("gingugu", 10, "core:crow=0:rank=mid"),
    ],
)
def test_core_classes(namespace, rank, key) -> None:
    assert bands.classify(_core(namespace, rank)) == key


# --- purity --------------------------------------------------------------------


@pytest.mark.parametrize(
    "row",
    [_edge(), _cluster(5), _core("crow", 2)],
    ids=["edge", "cluster", "core"],
)
def test_classify_is_pure_and_deterministic(row) -> None:
    before = copy.deepcopy(row)
    first = bands.classify(row)
    assert all(bands.classify(row) == first for _ in range(5))
    assert row == before, "classify must not mutate its input"


# --- Wilson bound --------------------------------------------------------------


@pytest.mark.parametrize(
    ("accepts", "n", "upper"),
    [(0, 4, 0.4035), (0, 6, 0.3108), (0, 8, 0.2527), (0, 9, 0.2311)],
)
def test_wilson_upper_at_zero_accepts_matches_the_design(accepts, n, upper) -> None:
    # For 0 accepts the upper bound is z^2 / (n + z^2), z^2 = 2.7055.
    lower, got = bands.wilson_bounds(accepts, n)
    assert lower == pytest.approx(0.0, abs=1e-9)
    assert got == pytest.approx(upper, abs=5e-4)


def test_wilson_no_record_is_the_whole_interval() -> None:
    assert bands.wilson_bounds(0, 0) == (0.0, 1.0)


def test_wilson_is_symmetric_and_ordered() -> None:
    lo, hi = bands.wilson_bounds(5, 10)
    assert 0.0 < lo < 0.5 < hi < 1.0
    assert lo == pytest.approx(1.0 - hi, abs=1e-9)
