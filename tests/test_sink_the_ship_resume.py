"""`/sink-the-ship` teaches the resume note that `memory_context` serves.

`memory_context` serves a namespace's resume note in its own field only when the
note carries BOTH `resume` and `start-here` (decision 2026-12-17). The skill is
where a session ends, so it is where that convention has to be taught; and since
`gingugu init` installed the old wording into every repo, a stock old copy must
refresh on a plain `init`, like the hooks do (bootstrap/shipped.py).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from gingugu.bootstrap import main
from gingugu.bootstrap._files import read_template
from gingugu.bootstrap.shipped import SHIPPED, fingerprint

TEMPLATE = "sink-the-ship.md.tmpl"
OLD = Path(__file__).parent / "fixtures" / "sink-the-ship_0.64.md.txt"
# The copy 0.65-0.66 installed: two tags and a hand-made edge, before resume=True.
OLD_TAGS = Path(__file__).parent / "fixtures" / "sink-the-ship_0.66.md.txt"


def _skill(root: Path) -> Path:
    return root / ".claude" / "skills" / "sink-the-ship" / "SKILL.md"


def test_the_skill_teaches_the_resume_note_tags_and_supersedes():
    section = read_template(TEMPLATE).split("## Leave a resume note")[1]
    assert "resume=True" in section
    assert "`start-here`" in section
    assert "supersedes" in section


@pytest.mark.parametrize("old", [OLD, OLD_TAGS], ids=["0.64", "0.66"])
def test_the_old_skills_are_registered_as_previous_versions(old):
    assert fingerprint(old.read_bytes()) in SHIPPED[TEMPLATE]["previous"]


def test_plain_init_refreshes_the_two_tag_skill(tmp_path):
    skill = _skill(tmp_path)
    skill.parent.mkdir(parents=True)
    skill.write_bytes(OLD_TAGS.read_bytes())

    assert main(["--path", str(tmp_path)]) == 0

    assert skill.read_text() == read_template(TEMPLATE)


def test_plain_init_refreshes_a_stock_old_skill(tmp_path):
    skill = _skill(tmp_path)
    skill.parent.mkdir(parents=True)
    skill.write_bytes(OLD.read_bytes())

    assert main(["--path", str(tmp_path)]) == 0

    assert skill.read_text() == read_template(TEMPLATE)


def test_plain_init_keeps_an_edited_skill(tmp_path):
    skill = _skill(tmp_path)
    skill.parent.mkdir(parents=True)
    mine = OLD.read_text() + "\nMy own extra step.\n"
    skill.write_text(mine)

    assert main(["--path", str(tmp_path)]) == 0

    assert skill.read_text() == mine
