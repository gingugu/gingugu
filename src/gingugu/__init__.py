"""Gingugu — the brain your coding agents share.

A local MCP server backed by SQLite + FTS5: structured, searchable,
namespace-scoped memory, plus the code understanding, guardrails, and
agent coordination built on it. Deterministic rules, not an LLM, decide
how memories rank.
"""

from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as _pkg_version

try:
    __version__ = _pkg_version("gingugu")
except PackageNotFoundError:  # not installed (e.g. running from a source tree)
    __version__ = "0.0.0+unknown"
