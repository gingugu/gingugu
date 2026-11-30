"""X4: when no pair couples, the answer says why instead of an empty list.

Measured on a real repo: 158 commits read, coupling 0, and nothing to tell a
thin history from a bulk one from a code-maat threshold. The thresholds stay
code-maat's (5 revisions each, 5 shared, 30% degree); what changes is that the
summary keeps ``best``, the most commits any two files shared outside bulk
commits, and an empty coupling list is explained with it and with ``bulk``.
"""

from __future__ import annotations

from gingugu.xray import history, history_tool
from gingugu.xray.history import Commit, summarize


def commits(*files: tuple[str, ...]) -> list[Commit]:
    return [Commit("a@x", frozenset(f)) for f in files]


def test_best_is_the_most_any_pair_shared_outside_bulk_commits():
    h = summarize(commits(("a", "b"), ("a", "b"), ("a", "c"), tuple(f"f{i}" for i in range(31))))
    assert h.best == 2
    assert h.pairs == {}  # under MIN_SHARED: nothing kept, but the near miss is known


def test_best_round_trips_and_an_old_cache_is_reread():
    h = summarize(commits(("a", "b"), ("a", "b")))
    assert history.from_json(history.to_json(h)) == h
    old = history.to_json(h)
    del old["best"]
    assert history.from_json(old) is None  # cached before best existed: read the log again


def _data(h, pairs=()):
    return {
        "window": history_tool._window(h),
        "hotspots": [],
        "others": [],
        "coupling": list(pairs),
        "coupling_why": history_tool.why(h, list(pairs)),
        "hidden_total": 0,
    }


def test_an_empty_coupling_names_the_closest_pair_and_the_bulk():
    bulk = tuple(f"f{i}" for i in range(31))
    h = summarize(commits(("a", "b"), ("a", "b"), ("a", "b"), bulk, bulk))
    why = history_tool.why(h, [])
    assert "3 commits" in why and "5" in why
    assert "2 of 5 commits" in why
    assert "No files change together" in history_tool.render(_data(h), "repo")


def test_pairs_past_shared_but_short_of_the_rest_say_so():
    h = summarize(commits(*[("a", "b", f"x{i}") for i in range(5)] + [("a",)] * 20))
    assert h.best >= 5
    assert "degree" in history_tool.why(h, [])


def test_no_explanation_when_something_couples_or_nothing_was_read():
    h = summarize(commits(*[("a", "b")] * 5))
    assert history_tool.why(h, [{"a": "a", "b": "b"}]) is None
    assert history_tool.why(history.EMPTY, []) is None
