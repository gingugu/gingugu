"""The project a working directory belongs to, as the hooks name its namespace.

The repo root's folder name, wherever below it the session started; with no repo
above, the folder itself. A ``.git`` in the home directory (a dotfiles repo) only
names home, never the folders under it. In a linked git worktree the root names a
branch (``.claude/worktrees/fix-y``), so the name is the main checkout's. A
worktree's ``.git`` is a file, ``gitdir: <main>/.git/worktrees/<name>``; it is
read, never git spawned, because the prompt and tool hooks run on every prompt
and every tool call. A submodule's ``.git`` points into ``.git/modules`` and
keeps its own name. Any surprise falls back to the folder name.

The SessionStart template (``bootstrap/templates/session_start.py.tmpl``) is
pure stdlib and carries its own copy of this; keep the two in step.
"""

from __future__ import annotations

from pathlib import Path


def _same(a: Path, b: Path) -> bool:
    """One folder, whatever symlink or letter case spells it."""
    try:
        return a == b or a.samefile(b)
    except OSError:
        return False


def _repo_root(cwd: Path) -> Path:
    """The nearest folder at or above ``cwd`` holding a ``.git``, else ``cwd``."""
    try:
        home = Path.home()
        for folder in (cwd, *cwd.parents):
            if folder != cwd and _same(folder, home):
                break
            # A plain file or folder only: reading a pipe would hang the hook.
            if (folder / ".git").is_dir() or (folder / ".git").is_file():
                return folder
    except (OSError, ValueError, RuntimeError):
        pass
    return cwd


def project_name(cwd: str) -> str:
    here = _repo_root(Path(cwd))
    try:
        if not (here / ".git").is_file():
            return here.name  # a main checkout, or no repo at all
        text = (here / ".git").read_text(errors="replace").strip()
    except (OSError, ValueError):
        return here.name
    if not text.startswith("gitdir:"):
        return here.name
    try:
        gitdir = Path(text[len("gitdir:") :].strip())
        if not gitdir.is_absolute():
            gitdir = here / gitdir
    except (OSError, ValueError):
        return here.name
    parts = [p for p in gitdir.as_posix().split("/") if p not in ("", ".")]
    # <main>/.git/worktrees/<name>, ``..`` folded lexically: no resolve(), so a
    # symlink on the way cannot move the answer.
    folded: list[str] = []
    for p in parts:
        if p == ".." and folded:
            folded.pop()
        elif p != "..":
            folded.append(p)
    if len(folded) >= 4 and folded[-2] == "worktrees" and folded[-3] == ".git":
        return folded[-4]
    return here.name
