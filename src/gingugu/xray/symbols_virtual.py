"""Interface dispatch, the language-neutral half (class-hierarchy analysis).

A call ``x.m()`` whose receiver is typed as a repo interface links to ``m`` of every repo
type that implements the interface. The language linkers find the implementers; this
records them, apart from ``Symbols.edges`` (which are calls the source names) in
``Symbols.virtual``, so every path through one can be labelled ``by_interface``.

At most ``MAX_IMPLEMENTERS`` per call: past it none are linked and the call goes to
``Symbols.capped`` - reported, never silently cut. A call whose interface has no repo
implementer links nothing (a library's interface is not followed).
"""

from __future__ import annotations

from .symbols_model import Node, Symbols

MAX_IMPLEMENTERS = 16


def record(out: Symbols, rel: str, caller: str, method: str, impls: list[Node]) -> None:
    """Link ``caller`` (in ``rel``) to each implementing method in ``impls``, or note the cap."""
    found = sorted(set(impls))
    if len(found) > MAX_IMPLEMENTERS:
        out.capped.append((rel, caller, method, len(found)))
        return
    for path, qual in found:
        if (rel, caller) != (path, qual):
            key = (rel, caller, path, qual)
            out.virtual[key] = out.virtual.get(key, 0) + 1
