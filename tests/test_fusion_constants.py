"""RRF fusion constants: k=10, semantic weight 0.75 (decision 2026-12-17).

Chosen on measured evidence, not tuned by feel (bench/v2, 2026-12-15 snapshot,
paired bootstrap 95% CIs vs the old k=60 / weight 1.0):
- judged tracks A/B/C, 1,400 real queries: MRR +0.053 [+0.041, +0.066],
  nDCG@10 +0.028, R@10 +0.018; latest@1 0.505 -> 0.63;
- track D (live targets): MRR +0.065; LongMemEval M recall_all@5 +0.023.

Why it helps: at k=60 rank 1 and rank 10 differ by ~13% in relevance, so the
freshness/access/confidence priors decided much of the order and a clear #1
keyword hit was routinely out-ranked. At k=10 they differ by ~45%. The weight
keeps the semantic list in the fusion (dropping it cost LongMemEval -0.030
all@10) while letting a strong keyword hit lead.
"""

from __future__ import annotations

import pytest

from gingugu import search


def test_the_fusion_constants_are_the_measured_ones():
    assert search._RRF_K == 10
    assert search._SEMANTIC_WEIGHT == 0.75


def test_rank_one_in_both_lists_is_still_exactly_one():
    fused = search._fuse_ranks({"a": 1, "b": 2}, {"a": 1, "c": 2})
    assert fused["a"] == pytest.approx(1.0)


def test_a_single_list_is_normalised_on_its_own_scale():
    fused = search._fuse_ranks({"a": 1, "b": 2}, None)
    assert fused["a"] == pytest.approx(1.0)
    assert fused["b"] == pytest.approx(11 / 12)


def test_the_semantic_term_is_weighted_against_the_keyword_term():
    fused = search._fuse_ranks({"kw": 1}, {"sem": 1})
    assert fused["kw"] == pytest.approx(1 / 1.75)
    assert fused["sem"] == pytest.approx(0.75 / 1.75)
    assert fused["kw"] > fused["sem"]


def test_a_lone_keyword_first_beats_a_weak_double_appearance():
    """The ranking k=60 got wrong: rank 10 in both lists used to beat a clean #1.

    k=60: 2/70 = 0.0286 > 1/61 = 0.0164. k=10, w=0.75: 1.75/20 = 0.0875 < 1/11.
    """
    fused = search._fuse_ranks({"top": 1, "both": 10}, {"both": 10, "x": 1})
    assert fused["top"] > fused["both"]


def test_overlap_still_wins_when_both_appearances_are_strong():
    fused = search._fuse_ranks({"top": 1, "both": 2}, {"both": 2, "x": 1})
    assert fused["both"] > fused["top"]
