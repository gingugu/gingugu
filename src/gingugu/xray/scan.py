"""Read a repo's sources and manifests from disk, naming everything it declines to read.

The tree being scanned is untrusted: it may hold symlinks aimed outside the
repo, a source file too big to be real, or a git config that tries to run a
program. Every file we decline is returned with a reason rather than dropped
silently, because a graph that quietly omits files looks complete and is not.

Git is invoked with ``core.fsmonitor`` forced off and optional locks disabled.
A repo's own config can set ``core.fsmonitor`` to an arbitrary command that git
then runs on ``ls-files``/``status``; ``-c`` outranks the repo config, and a
read-only analysis has no business taking index locks.
"""

from __future__ import annotations

import fnmatch
import os
import subprocess
from pathlib import Path


class XrayError(Exception):
    """The path cannot be X-rayed (not a git repo, git missing, unreadable)."""


def git(
    cwd: Path, *args: str, timeout: float | None = None, input: bytes | None = None
) -> subprocess.CompletedProcess[bytes]:
    """``timeout`` is for a git call whose size someone else chose (a brief's range);
    ``input`` is stdin (the object ids handed to ``cat-file --batch``)."""
    env = {**os.environ, "GIT_OPTIONAL_LOCKS": "0"}
    try:
        return subprocess.run(
            ["git", "-c", "core.fsmonitor=false", *args],
            cwd=cwd,
            env=env,
            capture_output=True,
            check=False,
            timeout=timeout,
            input=input,
        )
    except subprocess.TimeoutExpired as exc:
        raise XrayError(f"git {args[0] if args else ''} took over {timeout}s") from exc
    except OSError as exc:
        raise XrayError(f"cannot run git in {cwd}: {exc}") from exc


def toplevel(path: str | Path) -> Path:
    proc = git(Path(path), "rev-parse", "--show-toplevel")
    if proc.returncode != 0:
        raise XrayError(f"not a git repository: {path}")
    return Path(proc.stdout.decode().strip()).resolve()


def commit(root: Path, timeout: float | None = None) -> str | None:
    proc = git(root, "rev-parse", "--verify", "-q", "HEAD", timeout=timeout)
    if proc.returncode != 0:
        return None  # unborn branch
    return proc.stdout.decode().strip() or None


def is_manifest(rel: str, patterns: tuple[str, ...]) -> bool:
    """Whether ``rel``'s basename matches a manifest pattern, case-sensitively."""
    name = rel.rpartition("/")[2]
    return any(fnmatch.fnmatchcase(name, pat) for pat in patterns)


def read_sources(
    root: Path,
    max_bytes: int,
    extensions: tuple[str, ...],
    manifests: tuple[str, ...] = (),
    max_total: int | None = None,
) -> tuple[dict[str, bytes], dict[str, bytes], list[tuple[str, str]]]:
    """Return (sources, manifests, skipped) for every listed file the adapters want.

    ``sources`` are files ending in one of ``extensions``; ``manifests`` are
    files whose basename matches one of the ``manifests`` patterns (``fnmatch``,
    e.g. ``tsconfig*.json``), wherever they sit. Both map a repo-relative path
    to its bytes, and both pass the same checks. Past ``max_total`` bytes read,
    every further file is ``too_large``: the parse runs inside a hook.
    """
    total = 0
    specs = [f"*{ext}" for ext in extensions] + [f"*{name}" for name in manifests]
    proc = git(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", *specs)
    if proc.returncode != 0:
        raise XrayError(f"git ls-files failed: {proc.stderr.decode().strip()}")
    sources: dict[str, bytes] = {}
    found: dict[str, bytes] = {}
    skipped: list[tuple[str, str]] = []
    for raw in sorted({p for p in proc.stdout.split(b"\0") if p}):
        rel = raw.decode("utf-8", errors="replace")
        if rel.endswith(extensions):
            into = sources
        elif is_manifest(rel, manifests):
            into = found
        else:
            continue  # a pathspec glob also matches e.g. "foogo.mod"
        if "\ufffd" in rel or "\\" in rel:
            # Git allows any bytes in a name; the brain takes only plain UTF-8 paths
            # and refuses a payload whole over one. Named (mangled), never shipped.
            skipped.append((rel.replace("\\", "\ufffd"), "unreadable"))
            continue
        full = root / rel
        if full.is_symlink():
            skipped.append((rel, "symlink"))
            continue
        if not full.is_file():  # --cached still lists a deleted tracked file
            continue
        if not full.resolve().is_relative_to(root):  # e.g. a parent dir is a symlink
            skipped.append((rel, "outside"))
            continue
        try:
            size = full.stat().st_size
            if size > max_bytes or (max_total is not None and total + size > max_total):
                skipped.append((rel, "too_large"))
                continue
            into[rel] = full.read_bytes()
            total += size
        except OSError:
            skipped.append((rel, "unreadable"))
    return sources, found, skipped


MAX_REF_CHARS = 200
TREE_TIMEOUT_S = 60  # one commit's listing, or its batch read, however big the repo


def check_ref(ref: str) -> None:
    """Refused before git sees it: an option or smuggled text, not a revision."""
    if not ref or ref.startswith("-") or len(ref) > MAX_REF_CHARS:
        raise XrayError("ref must be a git revision of at most 200 characters, not an option")
    if any(c.isspace() or not c.isprintable() for c in ref):
        raise XrayError("ref must not contain whitespace or control characters")


def resolve_commit(root: Path, ref: str, timeout: float = TREE_TIMEOUT_S) -> str:
    """The commit id ``ref`` names. ``ref`` reaches git once, after the option
    terminator, to be verified; from then on only the id travels."""
    check_ref(ref)
    found = git(root, "rev-parse", "--verify", "-q", "--end-of-options", ref, timeout=timeout)
    oid = found.stdout.decode().strip()
    if found.returncode != 0 or not oid:
        raise XrayError(f"unknown revision: {ref}")
    peeled = git(root, "rev-parse", "--verify", "-q", f"{oid}^{{commit}}", timeout=timeout)
    if peeled.returncode != 0:
        raise XrayError(f"not a commit: {ref}")
    return peeled.stdout.decode().strip()


def _batch(out: bytes, count: int) -> list[bytes | None]:
    """``cat-file --batch`` output -> each object's bytes, None where it is missing."""
    found: list[bytes | None] = []
    pos = 0
    for _ in range(count):
        end = out.find(b"\n", pos)
        head = out[pos:end].split() if end >= 0 else []
        if len(head) == 3 and head[2].isdigit():
            size = int(head[2])
            found.append(out[end + 1 : end + 1 + size])
            pos = end + 1 + size + 1
        else:  # "<oid> missing", or output that stopped short
            found.append(None)
            pos = end + 1 if end >= 0 else len(out)
    return found


def read_tree(
    root: Path,
    sha: str,
    max_bytes: int,
    extensions: tuple[str, ...],
    manifests: tuple[str, ...] = (),
    max_total: int | None = None,
) -> tuple[dict[str, bytes], dict[str, bytes], list[tuple[str, str]]]:
    """``read_sources`` for the tree of commit ``sha``, read from git objects.

    Names, modes and sizes come from ``ls-tree -r -z -l --full-tree``; bytes from
    one ``cat-file --batch``. A symlink (mode 120000) is ``symlink`` and never
    read; a gitlink is skipped silently; the size caps are applied from the
    listing before a byte is read. Nothing is checked out (X4 drift)."""
    if not sha or sha.startswith("-"):
        raise XrayError("sha must be a commit id")
    proc = git(root, "ls-tree", "-r", "-z", "-l", "--full-tree", sha, timeout=TREE_TIMEOUT_S)
    if proc.returncode != 0:
        raise XrayError(f"git ls-tree failed: {proc.stderr.decode(errors='replace').strip()}")
    entries: dict[bytes, tuple[bytes, bytes, int]] = {}
    for record in proc.stdout.split(b"\0"):
        meta, _, raw = record.partition(b"\t")
        fields = meta.split()
        if raw and len(fields) == 4:
            entries[raw] = (fields[0], fields[2], int(fields[3]) if fields[3].isdigit() else 0)
    total = 0
    picked: list[tuple[str, bytes, bool]] = []  # (rel, oid, is_source), in read order
    skipped: list[tuple[str, str]] = []
    for raw in sorted(entries):
        mode, oid, size = entries[raw]
        rel = raw.decode("utf-8", errors="replace")
        if rel.endswith(extensions):
            is_source = True
        elif is_manifest(rel, manifests):
            is_source = False
        else:
            continue
        if "�" in rel or "\\" in rel:
            skipped.append((rel.replace("\\", "�"), "unreadable"))
            continue
        if mode == b"120000":
            skipped.append((rel, "symlink"))
            continue
        if mode not in (b"100644", b"100755"):
            continue  # a gitlink (submodule) is a directory in a checkout
        if size > max_bytes or (max_total is not None and total + size > max_total):
            skipped.append((rel, "too_large"))
            continue
        total += size
        picked.append((rel, oid, is_source))
    sources: dict[str, bytes] = {}
    found: dict[str, bytes] = {}
    if picked:
        ask = b"".join(oid + b"\n" for _, oid, _ in picked)
        read = git(root, "cat-file", "--batch", timeout=TREE_TIMEOUT_S, input=ask)
        if read.returncode != 0:
            raise XrayError(f"git cat-file failed: {read.stderr.decode(errors='replace').strip()}")
        for (rel, _, is_source), data in zip(picked, _batch(read.stdout, len(picked)), strict=True):
            if data is None:
                skipped.append((rel, "unreadable"))
            else:
                (sources if is_source else found)[rel] = data
    return sources, found, skipped
