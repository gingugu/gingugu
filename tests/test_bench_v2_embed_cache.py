"""bench v2: the on-disk embedding cache for track E.

LongMemEval M re-embeds the same session text in ~4.8 questions on average
(237,655 slots, 49,018 unique texts). The cache wraps a provider so each text is
encoded once, across questions and across runs.
"""

from __future__ import annotations

import json

import pytest

from bench.v2.embed_cache import CachedEmbedder
from gingugu.embeddings import pack, unpack
from tests.test_bench_v2_longmemeval import _inst


class FakeEmbedder:
    model_name = "fake-model"
    dim = 3
    max_tokens = 7

    def __init__(self) -> None:
        self.encoded: list[str] = []

    @property
    def enabled(self) -> bool:
        return True

    def _vec(self, text: str) -> list[float] | None:
        self.encoded.append(text)
        if text == "FAIL":
            return None
        return [float(len(text)), 1.0, 0.5]

    def encode(self, text: str) -> list[float] | None:
        return self._vec(text)

    def encode_many(self, texts: list[str]) -> list[list[float] | None]:
        return [self._vec(t) for t in texts]

    def token_offsets(self, text: str) -> list[tuple[int, int]]:
        return [(0, len(text))]


@pytest.fixture
def lme_data(tmp_path):
    path = tmp_path / "lme.json"
    path.write_text(json.dumps([_inst(), _inst(qid="q3", qtype="multi-session")]))
    return path


def _roundtrip(v: list[float]) -> list[float]:
    return unpack(pack(v))


def test_encode_hits_the_inner_provider_once_per_text(tmp_path):
    inner = FakeEmbedder()
    cache = CachedEmbedder(inner, tmp_path / "c.db")
    first = cache.encode("hello")
    second = cache.encode("hello")
    assert first == second == _roundtrip([5.0, 1.0, 0.5])
    assert inner.encoded == ["hello"]


def test_encode_many_encodes_only_misses_in_one_batch_and_keeps_order(tmp_path):
    inner = FakeEmbedder()
    cache = CachedEmbedder(inner, tmp_path / "c.db")
    cache.encode("bb")
    inner.encoded.clear()
    out = cache.encode_many(["a", "bb", "ccc", "a"])
    assert out == [_roundtrip([float(n), 1.0, 0.5]) for n in (1, 2, 3, 1)]
    assert inner.encoded == ["a", "ccc"]  # duplicates within a batch encode once


def test_cache_survives_a_new_process(tmp_path):
    path = tmp_path / "c.db"
    CachedEmbedder(FakeEmbedder(), path).encode_many(["x", "yy"])
    fresh = FakeEmbedder()
    again = CachedEmbedder(fresh, path)
    assert again.encode("yy") == _roundtrip([2.0, 1.0, 0.5])
    assert fresh.encoded == []


def test_failures_are_not_cached(tmp_path):
    inner = FakeEmbedder()
    cache = CachedEmbedder(inner, tmp_path / "c.db")
    assert cache.encode("FAIL") is None
    assert cache.encode_many(["FAIL", "ok"]) == [None, _roundtrip([2.0, 1.0, 0.5])]
    assert inner.encoded.count("FAIL") == 2


def test_key_includes_the_model_name(tmp_path):
    path = tmp_path / "c.db"
    CachedEmbedder(FakeEmbedder(), path).encode("same")
    other = FakeEmbedder()
    other.model_name = "other-model"
    CachedEmbedder(other, path).encode("same")
    assert other.encoded == ["same"]


def test_forwards_what_storage_and_chunking_read(tmp_path):
    cache = CachedEmbedder(FakeEmbedder(), tmp_path / "c.db")
    assert cache.model_name == "fake-model"
    assert cache.dim == 3
    assert cache.max_tokens == 7
    assert cache.enabled is True
    assert cache.token_offsets("abcd") == [(0, 4)]


def test_missing_attribute_still_raises(tmp_path):
    cache = CachedEmbedder(FakeEmbedder(), tmp_path / "c.db")
    with pytest.raises(AttributeError):
        cache.no_such_thing  # noqa: B018


def test_track_e_cli_routes_embeddings_through_the_cache(tmp_path, monkeypatch, lme_data):
    import gingugu.embeddings as emb_mod
    from bench.v2 import longmemeval

    made: list[FakeEmbedder] = []

    def factory() -> FakeEmbedder:
        made.append(FakeEmbedder())
        return made[-1]

    monkeypatch.setattr(emb_mod, "FastEmbedProvider", factory)
    cache = tmp_path / "embed.db"
    args = ["--data", str(lme_data), "--embed-cache", str(cache), "--out", str(tmp_path / "o")]
    longmemeval.main(args)
    first = len(made[-1].encoded)
    longmemeval.main(args)
    assert first > 0
    # Second run: every session text is a hit; only the per-question query is new work.
    assert all(t.startswith("What breed") for t in made[-1].encoded)
