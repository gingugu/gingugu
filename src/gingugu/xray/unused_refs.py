"""Text references to names in tracked code, for ``unused``: one ``git grep`` per batch.

Names come from the symbol graph (identifiers already validated) and still travel
as ``-e`` arguments to an argv list, never through a shell.
"""

from __future__ import annotations

from pathlib import Path

from .lang import extensions, is_test
from .scan import XrayError, git

BATCH = 500
TIMEOUT_S = 60.0


def count(repo: Path, names: list[str]) -> dict[str, list[int]]:
    """``name -> [code, tests]``: word-bounded occurrences in tracked code files."""
    totals: dict[str, list[int]] = {n: [0, 0] for n in names}
    specs = [f"*{ext}" for ext in extensions()]
    for i in range(0, len(names), BATCH):
        chunk = names[i : i + BATCH]
        args = ["grep", "-I", "-o", "-w", "-F"]
        for n in chunk:
            args += ["-e", n]
        proc = git(repo, *args, "--", *specs, timeout=TIMEOUT_S)
        if proc.returncode not in (0, 1):
            raise XrayError("git grep failed: " + proc.stderr.decode("utf-8", "replace")[:200])
        for line in proc.stdout.decode("utf-8", "replace").splitlines():
            path, _, name = line.rpartition(":")
            if name in totals:
                totals[name][int(is_test(path))] += 1
    return totals
