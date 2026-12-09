"""Shared fixtures for the X4 drift tests: tiny real git repos, and graphs by hand.

Every repo is built in ``tmp_path`` with real commits, so nothing needs a
network or a sibling checkout. Git runs hermetically: a ``GIT_DIR`` or
``GIT_INDEX_FILE`` inherited from the shell (a test run from inside a git hook)
would point every call at the wrong repository, so the ``no_git_env`` fixture
strips every ``GIT_*`` variable. Import it into a test module to make it apply.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

from gingugu.xray import scan
from gingugu.xray.extract import Extraction
from gingugu.xray.model import Edge, FileInfo


@pytest.fixture(autouse=True)
def no_git_env(monkeypatch):
    for name in list(os.environ):
        if name.startswith("GIT_"):
            monkeypatch.delenv(name, raising=False)


def git(repo: Path, *args, input: bytes | None = None) -> str:
    proc = subprocess.run(
        ["git", "-c", "user.email=t@t", "-c", "user.name=t", "-c", "core.autocrlf=false", *args],
        cwd=repo,
        input=input,
        check=True,
        capture_output=True,
    )
    return proc.stdout.decode("utf-8", "replace").strip()


def write(repo: Path, files: dict[str, str | None]) -> None:
    """Write each file; ``None`` deletes it."""
    for rel, text in files.items():
        p = repo / rel
        if text is None:
            p.unlink()
            continue
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(text.encode())  # no newline translation: git stores these bytes


def commit(repo: Path, files: dict[str, str | None], msg: str = "c") -> str:
    write(repo, files)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "--allow-empty", "-m", msg)
    return git(repo, "rev-parse", "HEAD")


def make_repo(tmp_path: Path, files: dict[str, str]) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir(parents=True)
    git(repo, "init", "-q", "-b", "main")
    commit(repo, files, "init")
    return repo


def add_raw_entry(repo: Path, mode: str, name: bytes, blob: bytes | None = None) -> str:
    """Stage an index entry by plumbing - a name the filesystem may refuse, or a
    gitlink - without the working tree ever holding it. Returns the oid."""
    if blob is None:
        oid = git(repo, "rev-parse", "HEAD")  # a gitlink names a commit
    else:
        oid = git(repo, "hash-object", "-w", "--stdin", input=blob)
    subprocess.run(
        [b"git", b"update-index", b"--add", b"--cacheinfo", f"{mode},{oid},".encode() + name],
        cwd=repo,
        check=True,
        capture_output=True,
    )
    return oid


def blob_oid(repo: Path, sha: str, rel: str) -> str:
    return git(repo, "rev-parse", f"{sha}:{rel}")


@pytest.fixture
def git_calls(monkeypatch) -> list[dict]:
    """Every ``scan.git`` call: its argv, its timeout and its stdin, in order."""
    calls: list[dict] = []
    real = scan.git

    def spy(cwd, *args, **kwargs):
        calls.append({"args": args, "timeout": kwargs.get("timeout"), "input": kwargs.get("input")})
        return real(cwd, *args, **kwargs)

    monkeypatch.setattr(scan, "git", spy)
    return calls


def requested_oids(calls: list[dict]) -> set[str]:
    """The object ids handed to ``git cat-file`` on stdin, one per line."""
    found: set[str] = set()
    for call in calls:
        if call["args"] and call["args"][0] == "cat-file" and call["input"]:
            for line in call["input"].decode().splitlines():
                if line.strip():
                    found.add(line.split()[0])
    return found


def graph(
    edges: list[tuple[str, str] | tuple[str, str, str]], extra: tuple[str, ...] = ()
) -> Extraction:
    """An extraction by hand: files are every endpoint plus ``extra``; an edge is
    (src, dst) at kind ``module`` or (src, dst, kind)."""
    es = [Edge(e[0], e[1], e[2] if len(e) == 3 else "module", True) for e in edges]
    paths = sorted({p for e in es for p in (e.src, e.dst)} | set(extra))
    return Extraction(
        root="/nowhere",
        commit=None,
        fingerprint="f",
        files=[FileInfo(p, False, False) for p in paths],
        edges=sorted(es, key=lambda e: (e.src, e.dst)),
    )
