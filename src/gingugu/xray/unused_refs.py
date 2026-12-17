"""Text references to names in tracked code, for ``unused``: one ``git grep`` per batch.

Names come from the symbol graph (identifiers already validated) and still travel
as ``-e`` arguments to an argv list, never through a shell. The output is streamed
and capped per batch: a hostile repo can make ``git grep -o`` print without end
(one huge file of one name), so past ``MAX_OUTPUT_BYTES`` git is stopped and the
batch's names not yet seen in code are *unchecked* - never called dead.
"""

from __future__ import annotations

import os
import subprocess
import threading
from collections.abc import Iterator
from pathlib import Path

from .lang import extensions, is_test
from .scan import XrayError

BATCH = 500  # names per git grep
ARGV_BUDGET = 24_000  # chars of -e arguments per call: Windows caps a command line at 32K
MAX_OUTPUT_BYTES = 64_000_000  # per batch
TIMEOUT_S = 60.0


def _batches(names: list[str]) -> Iterator[list[str]]:
    """Runs of names bounded by count and by argument length."""
    chunk: list[str] = []
    size = 0
    for n in names:
        cost = len(n) + 4  # "-e", the name, two separators
        if chunk and (len(chunk) >= BATCH or size + cost > ARGV_BUDGET):
            yield chunk
            chunk, size = [], 0
        chunk.append(n)
        size += cost
    if chunk:
        yield chunk


def _grep(repo: Path, chunk: list[str], specs: list[str], totals: dict) -> bool:
    """Tally one batch into ``totals``; False when the output passed the cap."""
    args = ["git", "-c", "core.fsmonitor=false", "grep", "-I", "-o", "-w", "-F"]
    for n in chunk:
        args += ["-e", n]
    env = {**os.environ, "GIT_OPTIONAL_LOCKS": "0"}
    try:
        proc = subprocess.Popen(
            [*args, "--", *specs],
            cwd=repo,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        )
    except OSError as exc:
        raise XrayError(f"cannot run git: {type(exc).__name__}") from exc
    timed_out = threading.Event()  # explicit: a killed git may still exit 1 (Windows)

    def _expire() -> None:
        timed_out.set()
        proc.kill()

    timer = threading.Timer(TIMEOUT_S, _expire)
    timer.start()
    seen, complete = 0, True
    try:
        assert proc.stdout is not None
        for raw in proc.stdout:
            seen += len(raw)
            if seen > MAX_OUTPUT_BYTES:
                complete = False
                proc.kill()
                break
            path, _, name = raw.decode("utf-8", "replace").rstrip("\n").rpartition(":")
            if name in totals:
                totals[name][int(is_test(path))] += 1
    finally:
        timer.cancel()
        if proc.stdout is not None:
            proc.stdout.close()
        code = proc.wait()
    if timed_out.is_set():
        raise XrayError(f"git grep took over {TIMEOUT_S:.0f}s")
    if complete and code not in (0, 1):
        raise XrayError(f"git grep failed (exit {code})")
    return complete


def count(
    repo: Path, names: list[str], own: dict[str, int] | None = None
) -> tuple[dict[str, list[int]], set[str]]:
    """(``name -> [code, tests]``, unchecked names): word-bounded occurrences in
    tracked code files. A name is unchecked when its batch passed the output cap
    before more code occurrences of it were seen than ``own`` (its definitions)."""
    own = own or {}
    totals: dict[str, list[int]] = {n: [0, 0] for n in names}
    unchecked: set[str] = set()
    specs = [f"*{ext}" for ext in extensions()]
    for chunk in _batches(names):
        if not _grep(repo, chunk, specs, totals):
            unchecked |= {n for n in chunk if totals[n][0] <= own.get(n, 0)}
    return totals, unchecked
