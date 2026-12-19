"""``unused`` text references: one pass over the code, whatever the name count.

Root cause, measured 2026-12-18: the old version ran ``git grep -o -w -F -e n1 ...
-e n500`` per batch. With several ``-e`` patterns git tries each against every line,
and with ``-o`` it restarts across the pattern list after every hit, so cost grows
with patterns x matches. It timed out ("git grep took over 60s") on dify, langflow
and outline.

Now ``git ls-files -z`` (the only git call) lists the tracked code files, each is
read once, split into ``[A-Za-z0-9_]+`` words (git's ``-w`` word characters, so
counts are unchanged) and the words are counted against a set.

Contract of ``count(repo, names, own=None, *, stats=None, production=())`` (returns ``(totals,
unchecked)``): ``stats`` (a dict, filled when given) gets ``files`` read, ``bytes``
read and ``git_calls``. A file is skipped when it is a symlink, missing from the work
tree, over ``MAX_FILE_BYTES`` or binary (a NUL in its first 8,000 bytes, git's rule).
Past ``MAX_SCAN_BYTES`` or ``DEADLINE_S`` the pass ends early, never with an error:
every name not yet seen in code more often than its own definitions is *unchecked*,
never called dead.
"""

from __future__ import annotations

import io
import os
import re
import subprocess
import time
import tokenize
from collections import Counter
from pathlib import Path

from .lang import extensions, is_test
from .scan import XrayError

MAX_FILE_BYTES = 8_000_000
MAX_SCAN_BYTES = 1 << 30
DEADLINE_S = 30.0
GIT_TIMEOUT_S = 60.0
_WORD = re.compile(rb"[A-Za-z0-9_]+")
# Mention-only files: templates and packaging manifests name code the parsers never read.
# Not ``lang.extensions()`` (that drives the parsers), not .md / generic .json (prose,
# and langflow's component index embeds each class's own source).
_TEMPLATE_EXT = (".html", ".vue", ".svelte", ".mdx", ".astro", ".tmpl", ".gohtml")
_MANIFESTS = ("pyproject.toml", "setup.cfg")
# An entry point's target, ``package.module:Name`` or ``:Obj.attr``: only the part after
# the colon is a code reference (a manifest's other words are metadata).
_ENTRY = re.compile(rb"[A-Za-z0-9_.]+:([A-Za-z_][A-Za-z0-9_.]*)")


def is_snapshot(path: str) -> bool:
    """A Docusaurus frozen docs copy (``versioned_docs/version-*``): not code anyone wires."""
    parts = path.split("/")
    return any(
        parts[i] == "versioned_docs" and parts[i + 1].startswith("version-")
        for i in range(len(parts) - 1)
    )


def _code_words(data: bytes) -> bytes:
    """A test module's source without comments and statement-level strings (docstrings):
    prose there names a method without using it. A string inside an expression stays
    (``mock.patch("pkg.Cls.meth")``). Unchanged on a tokenize error."""
    keep: list[str] = []
    at_start, dropping = True, False
    try:
        for tok in tokenize.tokenize(io.BytesIO(data).readline):
            kind = tok.type
            if kind in (tokenize.ENCODING, tokenize.NL, tokenize.INDENT, tokenize.DEDENT):
                continue
            if kind == tokenize.COMMENT:
                continue
            if kind == tokenize.NEWLINE:
                at_start, dropping = True, False
                continue
            if kind == tokenize.STRING and (at_start or dropping):
                dropping = True  # a docstring, or an implicit concatenation of one
                continue
            at_start = dropping = False
            keep.append(tok.string)
    except (tokenize.TokenError, SyntaxError, UnicodeDecodeError, ValueError):
        return data
    return "\n".join(keep).encode("utf-8", "replace")


def prose_hits(
    repo: Path, hits: dict[str, int], cache: dict[str, Counter], name: bytes | str
) -> int:
    """Of ``hits`` (test file -> raw word count of ``name``), how many sit only in
    comments and docstrings of a ``.py`` file. Each file is tokenized at most once."""
    key = name.encode("utf-8") if isinstance(name, str) else name
    dropped = 0
    for rel, n in hits.items():
        if not rel.endswith(".py"):
            continue
        if rel not in cache:
            data = _read(repo, rel)
            cache[rel] = Counter(_WORD.findall(_code_words(data))) if data is not None else None
        kept = cache[rel]
        if kept is not None:
            dropped += max(0, n - kept.get(key, 0))
    return dropped


def _tracked(repo: Path, stats: dict) -> list[str]:
    """Tracked code files, relative to the repo (one git call)."""
    args = ["git", "-c", "core.fsmonitor=false", "ls-files", "-z", "--"]
    args += [f"*{ext}" for ext in (*extensions(), *_TEMPLATE_EXT)]
    args += [f"*{name}" for name in _MANIFESTS]
    env = {**os.environ, "GIT_OPTIONAL_LOCKS": "0"}
    stats["git_calls"] += 1
    try:
        out = subprocess.run(
            args, cwd=repo, env=env, capture_output=True, timeout=GIT_TIMEOUT_S, check=False
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise XrayError(f"cannot run git: {type(exc).__name__}") from exc
    if out.returncode != 0:
        raise XrayError(f"git ls-files failed (exit {out.returncode})")
    paths = out.stdout.decode("utf-8", "replace").split("\0")
    return [
        p
        for p in paths
        if p and not os.path.isabs(p) and ".." not in Path(p).parts and not is_snapshot(p)
    ]


def _read(repo: Path, rel: str) -> bytes | None:
    """The file's bytes, or None for a symlink, missing, oversized or binary file."""
    path = repo / rel
    try:
        st = os.lstat(path)
        if not os.path.isfile(path) or os.path.islink(path) or st.st_size > MAX_FILE_BYTES:
            return None
        with open(path, "rb") as fh:
            data = fh.read(MAX_FILE_BYTES + 1)
    except OSError:
        return None
    if len(data) > MAX_FILE_BYTES or b"\0" in data[:8000]:
        return None
    return data


def count(
    repo: Path,
    names: list[str],
    own: dict[str, int] | None = None,
    *,
    stats: dict | None = None,
    production: frozenset[str] = frozenset(),
    test_hits: dict[str, dict[str, int]] | None = None,
) -> tuple[dict[str, list[int]], set[str]]:
    """(``name -> [code, tests]``, unchecked names): word-bounded occurrences in
    tracked code files. A name is unchecked when a budget ended the pass before more
    code occurrences of it were seen than ``own`` (its definitions). ``test_hits``
    (filled when given) maps a name to ``{test file: raw hits}``; ``prose_hits`` then
    says how many of those a comment or docstring wrote."""
    own = own or {}
    stats = stats if stats is not None else {}
    stats.update(files=0, bytes=0, git_calls=0)
    totals: dict[str, list[int]] = {n: [0, 0] for n in names}
    wanted = {n.encode("utf-8"): n for n in names}
    start = time.monotonic()
    complete = True
    for rel in _tracked(repo, stats):
        if stats["bytes"] >= MAX_SCAN_BYTES or time.monotonic() - start >= DEADLINE_S:
            complete = False
            break
        data = _read(repo, rel)
        if data is None:
            continue
        stats["files"] += 1
        stats["bytes"] += len(data)
        slot = int(is_test(rel) and rel not in production)
        if rel.endswith(_MANIFESTS):
            words = [w for t in _ENTRY.findall(data) for w in _WORD.findall(t)]
        else:
            words = _WORD.findall(data)
        for word, n in Counter(words).items():
            name = wanted.get(word)
            if name is not None:
                totals[name][slot] += n
                if slot and test_hits is not None:
                    test_hits.setdefault(name, {})[rel] = n
    unchecked: set[str] = set()
    if not complete:
        unchecked = {n for n in names if totals[n][0] <= own.get(n, 0)}
    return totals, unchecked
