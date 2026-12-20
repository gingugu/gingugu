"""The search()-based hook pick, end to end: real encoder, real schema, real SQL.

``test_recall_pick_search.py`` fakes search() to pin the policy around it. This
runs the real thing over the synthetic corpus of ``test_recall_gate_e2e`` and
asserts what the policy promises: the on-topic memory is what surfaces, a pin
is never injected, and replaced knowledge arrives as its replacement.

Not asserted, on purpose: that a conversational prompt surfaces nothing. A
search() relevance is relative to the other hits, so on five fresh memories
any top hit clears the bar. The real cost is measured on 600 real prompts by
``bench/v2/hook_sweep.py`` (6.5 irrelevant picks per 100 prompts), not here.
"""

from __future__ import annotations

import pytest

from gingugu import recall_pick
from gingugu.recall_gate import GateConfig, strip_affect
from tests.test_recall_gate_e2e import NAMESPACE, brain, embedder  # noqa: F401

pytestmark = [pytest.mark.bench_embeddings, pytest.mark.timeout(180)]


def _pick(path, embedder, prompt, **kw):  # noqa: F811 - embedder is the fixture's value
    return recall_pick.pick(
        path, embedder, strip_affect(prompt), [NAMESPACE], GateConfig(**kw), set(), "s1"
    )


def test_an_on_topic_prompt_injects_the_on_topic_memory(brain, embedder):  # noqa: F811
    path, ids = brain
    picked = _pick(path, embedder, "why does the wal file keep growing while a long read is open")
    assert [c.id for c in picked] == [ids["target"]]


def test_a_pinned_memory_is_never_injected(brain, embedder):  # noqa: F811
    path, ids = brain
    prompt = "what is our standing rule on the sqlite wal checkpoint"
    picked = _pick(path, embedder, prompt, score_bar=0.0)
    assert picked and ids["pinned"] not in {c.id for c in picked}


def test_a_superseded_memory_arrives_as_its_replacement(brain, embedder):  # noqa: F811
    path, ids = brain
    prompt = "when does the sqlite wal checkpoint actually run"
    picked = _pick(path, embedder, prompt, score_bar=0.0)
    assert [c.id for c in picked] == [ids["replacement"]]


def test_an_impossible_bar_injects_nothing(brain, embedder):  # noqa: F811
    path, _ = brain
    picked = _pick(path, embedder, "why does the wal file keep growing", score_bar=1.01)
    assert picked == []


def test_the_search_connection_never_writes(brain, embedder, monkeypatch):  # noqa: F811
    """search() runs on the read-only connection; only log_prompt may write."""
    path, _ = brain
    monkeypatch.setattr("gingugu.prompt_hook.log_prompt", lambda *a: None)
    before = path.stat().st_mtime_ns
    _pick(path, embedder, "why does the wal file keep growing while a long read is open")
    assert path.stat().st_mtime_ns == before
