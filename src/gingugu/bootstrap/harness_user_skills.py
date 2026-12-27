"""Retire user-level copies of the skills gingugu ships per repo.

A skill in ``~/.claude/skills/<name>/`` overrides a project's skill of the same
name (measured 2026-12-23: ``/sink-the-ship`` loaded the user-level copy, not
the repo's). gingugu installs ``sink-the-ship`` per project only - ``init
--path ~`` skips it - so a user-level copy is a leftover from an older install
that nothing refreshes, and every repo runs its stale text.

The harness moves such a copy into ``~/.claude/gingugu-retired/skills/`` so the
repo's copy loads again. A move, never a delete: the bytes stay on disk, and
outside ``skills/`` Claude Code no longer loads them. Same content test as
``write_file``: a stock copy (current or any older shipped version) moves on a
plain run; one carrying our marker but edited moves only with ``--force``; one
that was never ours is reported and never touched.
"""

from __future__ import annotations

from pathlib import Path

from . import settings as _user
from ._files import TEMPLATE_SIGNATURE, read_template
from .shipped import fingerprint, previous_versions

# Skill directory name -> the template gingugu ships it from.
SKILLS = {"sink-the-ship": "sink-the-ship.md.tmpl"}
RETIRED_DIR = "gingugu-retired"


def _free_dest(dest: Path) -> Path:
    """``dest``, or ``dest.1``, ``dest.2``... - an earlier retirement is never overwritten."""
    candidate, n = dest, 0
    while candidate.exists() or candidate.is_symlink():
        n += 1
        candidate = dest.with_name(f"{dest.name}.{n}")
    return candidate


def _retire_one(
    claude_dir: Path, name: str, template: str, *, force: bool, dry_run: bool
) -> str | None:
    skill_dir = claude_dir / "skills" / name
    skill = skill_dir / "SKILL.md"
    if skill_dir.is_symlink() or skill.is_symlink():
        return f"  skip   {skill_dir}  (a symlink; never moved)"
    if not skill.is_file():
        return None
    data = skill.read_bytes()
    current = read_template(template).encode()
    stock = fingerprint(data) in previous_versions(template) | {fingerprint(current)}
    ours = TEMPLATE_SIGNATURE.encode() in data
    shadow = f"it overrides every repo's /{name}"
    if not stock and not (ours and force):
        hint = "; --force retires it" if ours else "; move it out to use the repo's copy"
        why = "edited" if ours else "not gingugu's"
        return f"  keep   {skill_dir}  ({why}; {shadow}{hint})"
    dest = _free_dest(claude_dir / RETIRED_DIR / "skills" / name)
    if dry_run:
        return f"  would retire {skill_dir} -> {dest}  ({shadow})"
    dest.parent.mkdir(parents=True, exist_ok=True)
    skill_dir.rename(dest)
    return f"  retire {skill_dir} -> {dest}  ({shadow})"


def retire_user_skills(*, force: bool, dry_run: bool, claude_dir: Path | None = None) -> list[str]:
    """Move stale user-level copies of our per-repo skills out of ``skills/``."""
    claude_dir = claude_dir or _user.user_settings_path().parent
    results: list[str] = []
    for name, template in SKILLS.items():
        try:
            line = _retire_one(claude_dir, name, template, force=force, dry_run=dry_run)
        except OSError as exc:
            line = f"  WARNING: could not retire {claude_dir / 'skills' / name}: {exc}"
        if line:
            results.append(line)
    return results
