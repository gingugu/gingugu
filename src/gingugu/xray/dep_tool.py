"""``code_xray`` action ``deps`` (X8a), answered locally.

Third-party packages on the graph: which ones the code imports, where each is
declared, and how many (source) files lean on it, load-bearing first. One-sided
rows lead: "not declared", "dev dependency, imported by source", "declared,
imported nowhere". With files, the packages each named file imports. Built where
the checkout is, like ``table_tool``; switch ``MEMORY_XRAY_DEPS``.

STUB: signatures only, pinned by tests/test_xray_deps_tool.py.
"""

from __future__ import annotations

ACTIONS = ("deps",)
MAX_LIMIT = 200
MAX_CHARS = 8800


def answer(
    path: str | None = None,
    files=None,
    limit: int = 50,
    *,
    session_id: str | None = None,
) -> dict:
    """The packages the named files import, or (no files) every package in the repo."""
    raise NotImplementedError
