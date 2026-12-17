"""search() resolves superseded hits to their live head (the burial fix).

Decided 2026-12-16: a hit that a newer live memory supersedes is REPLACED by its
head at the hit's rank; the head lists the versions it stands for in
``resolved_from``. The head must pass the same filters as the search, or the
ancestor stays. ``include_superseded=True`` returns the raw ranking. Because
``memory_context``'s task bucket calls search(), it inherits the fix.
"""

from __future__ import annotations

from gingugu import context
from gingugu import search as search_mod
from gingugu.config import _DEFAULT_WEIGHTS
from gingugu.models import MemoryType, RelationType
from gingugu.search_filters import advanced_search

W = dict(_DEFAULT_WEIGHTS)


def _mem(store, ns, title, content, *, type=MemoryType.WORKFLOW, created_at=None) -> str:
    mem = store.create(namespace_id=ns, type=type, title=title, content=content)
    if created_at:
        store.conn.execute("UPDATE memories SET created_at = ? WHERE id = ?", (created_at, mem.id))
        store.conn.commit()
    return mem.id


def _sup(relations, new, old) -> None:
    relations.relate(source_id=new, target_id=old, relation_type=RelationType.SUPERSEDES)


def _chain(store, namespaces, relations):
    """v1 matches 'zebra'; v2 supersedes it and never says 'zebra'."""
    ns = namespaces.get_or_create("p").id
    old = _mem(store, ns, "zebra rollout plan", "zebra zebra steps for the rollout",
               created_at="2026-01-01T00:00:00+00:00")  # fmt: skip
    head = _mem(store, ns, "rollout plan, current", "use the new pipeline instead",
                created_at="2026-02-01T00:00:00+00:00")  # fmt: skip
    _sup(relations, head, old)
    return ns, old, head


def _ids(results) -> list[str]:
    return [m.id for m in results]


def test_superseded_hit_is_replaced_by_its_head(store, namespaces, relations) -> None:
    ns, old, head = _chain(store, namespaces, relations)
    results = search_mod.search(store.conn, query="zebra", namespace_id=ns, weights=W)
    assert _ids(results) == [head]
    assert results[0].resolved_from == [old]


def test_head_takes_the_ancestor_rank_and_at_least_its_score(
    store, namespaces, relations, monkeypatch
):
    # Two searches compare scores, and freshness decays between them: freeze the clock.
    import gingugu.decay as decay_mod

    frozen = decay_mod.datetime.now(decay_mod.UTC)

    class _Frozen(decay_mod.datetime):
        @classmethod
        def now(cls, tz=None):
            return frozen

    monkeypatch.setattr(decay_mod, "datetime", _Frozen)
    ns, old, head = _chain(store, namespaces, relations)
    other = _mem(store, ns, "misc", "one passing zebra mention among many other words here")
    raw = search_mod.search(
        store.conn, query="zebra", namespace_id=ns, weights=W, include_superseded=True
    )
    assert _ids(raw)[0] == old and other in _ids(raw)
    resolved = search_mod.search(store.conn, query="zebra", namespace_id=ns, weights=W)
    assert _ids(resolved)[0] == head
    assert other in _ids(resolved) and old not in _ids(resolved)
    assert resolved[0].score >= raw[0].score


def test_include_superseded_returns_the_raw_ranking(store, namespaces, relations) -> None:
    ns, old, head = _chain(store, namespaces, relations)
    raw = search_mod.search(
        store.conn, query="zebra", namespace_id=ns, weights=W, include_superseded=True
    )
    assert _ids(raw) == [old]
    assert raw[0].resolved_from is None


def test_unsuperseded_hits_carry_no_resolved_from(store, namespaces) -> None:
    ns = namespaces.get_or_create("p").id
    _mem(store, ns, "zebra notes", "zebra facts")
    results = search_mod.search(store.conn, query="zebra", namespace_id=ns, weights=W)
    assert len(results) == 1 and results[0].resolved_from is None


def test_chain_ancestors_collapse_into_one_head_in_rank_order(store, namespaces, relations):
    ns = namespaces.get_or_create("p").id
    v1 = _mem(store, ns, "zebra plan", "zebra", created_at="2026-01-01T00:00:00+00:00")
    v2 = _mem(store, ns, "zebra plan v2", "zebra zebra zebra details",
              created_at="2026-01-15T00:00:00+00:00")  # fmt: skip
    v3 = _mem(store, ns, "plan, current", "the new pipeline",
              created_at="2026-02-01T00:00:00+00:00")  # fmt: skip
    _sup(relations, v2, v1)
    _sup(relations, v3, v2)
    raw = _ids(search_mod.search(store.conn, query="zebra", namespace_id=ns, weights=W,
                                 include_superseded=True))  # fmt: skip
    results = search_mod.search(store.conn, query="zebra", namespace_id=ns, weights=W)
    assert _ids(results) == [v3]
    assert results[0].resolved_from == [m for m in raw if m in (v1, v2)]


def test_head_already_ranked_is_not_duplicated(store, namespaces, relations) -> None:
    ns = namespaces.get_or_create("p").id
    old = _mem(store, ns, "zebra plan", "zebra zebra", created_at="2026-01-01T00:00:00+00:00")
    head = _mem(store, ns, "zebra plan v2", "zebra", created_at="2026-02-01T00:00:00+00:00")
    _sup(relations, head, old)
    results = search_mod.search(store.conn, query="zebra", namespace_id=ns, weights=W)
    assert _ids(results) == [head]
    assert results[0].resolved_from == [old]


def test_head_failing_the_type_filter_keeps_the_ancestor(store, namespaces, relations) -> None:
    ns = namespaces.get_or_create("p").id
    old = _mem(store, ns, "zebra plan", "zebra", type=MemoryType.WORKFLOW,
               created_at="2026-01-01T00:00:00+00:00")  # fmt: skip
    head = _mem(store, ns, "plan", "new pipeline", type=MemoryType.BUG,
                created_at="2026-02-01T00:00:00+00:00")  # fmt: skip
    _sup(relations, head, old)
    results = search_mod.search(
        store.conn, query="zebra", namespace_id=ns, type="workflow", weights=W
    )
    assert _ids(results) == [old]
    assert results[0].resolved_from is None


def test_head_outside_a_created_before_window_keeps_the_ancestor(store, namespaces, relations):
    ns, old, head = _chain(store, namespaces, relations)
    results = search_mod.search(
        store.conn,
        query="zebra",
        namespace_id=ns,
        created_before="2026-01-20T00:00:00+00:00",
        weights=W,
    )
    assert _ids(results) == [old]


def test_limit_is_still_filled_after_collapsing(store, namespaces, relations) -> None:
    ns = namespaces.get_or_create("p").id
    chain = [
        _mem(store, ns, f"zebra plan v{i}", "zebra " * (5 - i),
             created_at=f"2026-01-0{i + 1}T00:00:00+00:00")  # fmt: skip
        for i in range(3)
    ]
    head = _mem(store, ns, "plan, current", "new pipeline", created_at="2026-02-01T00:00:00+00:00")
    for newer, older in zip([*chain[1:], head], chain, strict=True):
        _sup(relations, newer, older)
    others = [_mem(store, ns, f"note {i}", f"a zebra aside {i}") for i in range(2)]
    results = search_mod.search(store.conn, query="zebra", namespace_id=ns, limit=3, weights=W)
    assert len(results) == 3
    assert set(_ids(results)) == {head, *others}


def test_advanced_search_passes_include_superseded_through(store, namespaces, relations):
    ns, old, head = _chain(store, namespaces, relations)
    assert _ids(advanced_search(store.conn, query="zebra", namespace_id=ns, weights=W)) == [head]
    raw = advanced_search(
        store.conn, query="zebra", namespace_id=ns, weights=W, include_superseded=True
    )
    assert _ids(raw) == [old]


def test_memory_context_task_bucket_surfaces_the_head(
    store, namespaces, relations, backdate
) -> None:
    ns, old, head = _chain(store, namespaces, relations)
    backdate(old, head)  # out of the recency bucket: only search can surface them
    for i in range(12):
        _mem(store, ns, f"filler {i}", f"unrelated recent note {i}")
    out = _ids(context.build_context(store.conn, namespace_id=ns, task_hint="zebra",
                                     limit=6, weights=W))  # fmt: skip
    assert head in out
    assert old not in out
