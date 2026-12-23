"""``gingugu harness`` retires user-level copies of the skills gingugu ships per repo.

A skill in ``~/.claude/skills/<name>/`` overrides the repo's own copy of the same
name, and nothing refreshes it: gingugu installs ``sink-the-ship`` per project
only. An older install left one behind, so every repo ran that stale text. The
harness moves such a copy out of ``skills/`` (never deletes it) so the repo's
copy loads again.
"""

from __future__ import annotations

from pathlib import Path

from gingugu.bootstrap import harness
from gingugu.bootstrap import settings as user_settings
from gingugu.bootstrap._files import TEMPLATE_SIGNATURE, read_template
from gingugu.bootstrap.harness_user_skills import RETIRED_DIR, retire_user_skills
from gingugu.bootstrap.shipped import SHIPPED

CURRENT = read_template("sink-the-ship.md.tmpl")
EDITED = CURRENT + "\n## My own extra step\n"
FOREIGN = "---\ndescription: someone else's sink skill\n---\nhand written\n"


def _skill(claude_dir, text: str):
    path = claude_dir / "skills" / "sink-the-ship" / "SKILL.md"
    path.parent.mkdir(parents=True)
    path.write_text(text)
    return path


def _retired(claude_dir):
    return claude_dir / RETIRED_DIR / "skills" / "sink-the-ship" / "SKILL.md"


def test_stock_current_copy_is_retired_without_force(tmp_path):
    path = _skill(tmp_path, CURRENT)

    out = "\n".join(retire_user_skills(force=False, dry_run=False, claude_dir=tmp_path))

    assert not path.parent.exists()
    assert _retired(tmp_path).read_text() == CURRENT
    assert "retire" in out


def test_stock_older_copy_is_retired_without_force(tmp_path, monkeypatch):
    # Any hash in `previous` is a stock copy of an older version.
    old = "old stock sink skill\n"
    from gingugu.bootstrap.shipped import fingerprint

    entry = dict(SHIPPED["sink-the-ship.md.tmpl"])
    entry["previous"] = entry["previous"] | {fingerprint(old.encode())}
    monkeypatch.setitem(SHIPPED, "sink-the-ship.md.tmpl", entry)
    path = _skill(tmp_path, old)

    retire_user_skills(force=False, dry_run=False, claude_dir=tmp_path)

    assert not path.exists()
    assert _retired(tmp_path).read_text() == old


def test_the_real_stale_0_64_copy_is_recognised_as_stock():
    # The copy found in the wild on 2026-12-23 had this fingerprint.
    assert (
        "a0c9be3383ddae80345ed6c21f167c898cc223244cf42f4c1093d8709fb3beeb"
        in SHIPPED["sink-the-ship.md.tmpl"]["previous"]
    )


def test_edited_copy_is_kept_and_warned_without_force(tmp_path):
    assert TEMPLATE_SIGNATURE in EDITED
    path = _skill(tmp_path, EDITED)

    out = "\n".join(retire_user_skills(force=False, dry_run=False, claude_dir=tmp_path))

    assert path.read_text() == EDITED
    assert "--force" in out and "keep" in out


def test_edited_copy_is_retired_with_force(tmp_path):
    path = _skill(tmp_path, EDITED)

    retire_user_skills(force=True, dry_run=False, claude_dir=tmp_path)

    assert not path.exists()
    assert _retired(tmp_path).read_text() == EDITED


def test_foreign_copy_is_never_moved_even_with_force(tmp_path):
    path = _skill(tmp_path, FOREIGN)

    out = "\n".join(retire_user_skills(force=True, dry_run=False, claude_dir=tmp_path))

    assert path.read_text() == FOREIGN
    assert "keep" in out


def test_dry_run_moves_nothing(tmp_path):
    path = _skill(tmp_path, CURRENT)

    out = "\n".join(retire_user_skills(force=False, dry_run=True, claude_dir=tmp_path))

    assert path.read_text() == CURRENT
    assert not (tmp_path / RETIRED_DIR).exists()
    assert "would retire" in out


def test_symlinked_skill_dir_is_left_alone(tmp_path):
    real = tmp_path / "elsewhere"
    real.mkdir()
    (real / "SKILL.md").write_text(CURRENT)
    (tmp_path / "skills").mkdir()
    link = tmp_path / "skills" / "sink-the-ship"
    link.symlink_to(real, target_is_directory=True)

    out = "\n".join(retire_user_skills(force=True, dry_run=False, claude_dir=tmp_path))

    assert link.is_symlink() and (real / "SKILL.md").read_text() == CURRENT
    assert "symlink" in out


def test_an_earlier_retirement_is_never_overwritten(tmp_path):
    first = _retired(tmp_path)
    first.parent.mkdir(parents=True)
    first.write_text("retired last time\n")
    _skill(tmp_path, CURRENT)

    retire_user_skills(force=False, dry_run=False, claude_dir=tmp_path)

    assert first.read_text() == "retired last time\n"
    moved = tmp_path / RETIRED_DIR / "skills" / "sink-the-ship.1" / "SKILL.md"
    assert moved.read_text() == CURRENT


def test_nothing_there_reports_nothing(tmp_path):
    assert retire_user_skills(force=False, dry_run=False, claude_dir=tmp_path) == []


def test_harness_main_retires_the_user_level_copy(tmp_path):
    # The autouse sandbox patches the module attribute, so read it through the
    # module: a name imported at collection time is the real ~/.claude.
    claude_dir = user_settings.user_settings_path().parent
    assert claude_dir != Path.home() / ".claude"
    path = _skill(claude_dir, CURRENT)
    repo = tmp_path / "repo"
    repo.mkdir()

    assert harness.main(["--path", str(repo)]) == 0

    assert not path.exists()
    assert _retired(claude_dir).read_text() == CURRENT
    assert (repo / ".claude" / "skills" / "sink-the-ship" / "SKILL.md").exists()


def test_rules_template_teaches_the_resume_field():
    # `harness --force` rewrites AGENTS.md's managed block from this template;
    # the resume sentence was lost once because only the repo copy carried it.
    text = read_template("rules_protocol.md.tmpl")
    assert "the `resume` field" in text and "`max_chars` (40,000)" in text
