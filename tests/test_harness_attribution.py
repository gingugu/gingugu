"""``gingugu harness --attribution TEXT`` sets Claude Code's commit and PR signature.

Claude Code reads ``attribution: {commit, pr}`` from the user-level settings and
tells the session to end commits and PRs with exactly that text; ``""`` drops
the lines. A signature kept only in memory loses to that reminder - minions and
the main thread both slipped - so the harness writes the key itself. Only on
request: without the flag the key is never touched.
"""

from __future__ import annotations

import json

from gingugu.bootstrap.harness import main
from gingugu.bootstrap.harness_attribution import init_user_attribution

SIG = "- BeepBoop \U0001f3f4‍☠️"


def _run(path, text, dry_run=False):
    return "\n".join(init_user_attribution(text, dry_run=dry_run, path=path))


def test_sets_commit_and_pr_in_a_missing_file(tmp_path):
    path = tmp_path / ".claude" / "settings.json"
    out = _run(path, SIG)
    assert json.loads(path.read_text(encoding="utf-8"))["attribution"] == {"commit": SIG, "pr": SIG}
    assert "set" in out


def test_merges_one_key_and_backs_up(tmp_path):
    path = tmp_path / "settings.json"
    original = json.dumps({"model": "opus", "attribution": {"commit": "old", "extra": 1}})
    path.write_text(original)

    _run(path, SIG)

    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["model"] == "opus"
    assert data["attribution"] == {"commit": SIG, "pr": SIG, "extra": 1}
    assert (tmp_path / "settings.json.bak").read_text() == original


def test_an_empty_text_clears_the_lines(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"attribution": {"commit": SIG, "pr": SIG}}))
    out = _run(path, "")
    assert json.loads(path.read_text(encoding="utf-8"))["attribution"] == {"commit": "", "pr": ""}
    assert "cleared" in out


def test_the_same_value_is_no_change(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"attribution": {"commit": SIG, "pr": SIG}}))
    before = path.read_text()
    assert "no change" in _run(path, SIG)
    assert path.read_text() == before
    assert not (tmp_path / "settings.json.bak").exists()


def test_the_file_stays_ascii_so_every_reader_decodes_it(tmp_path):
    path = tmp_path / "settings.json"
    _run(path, SIG)
    path.read_bytes().decode("ascii")  # Windows cp1252 readers elsewhere in gingugu
    assert json.loads(path.read_bytes())["attribution"]["pr"] == SIG


def test_unparseable_or_odd_shapes_are_never_touched(tmp_path):
    path = tmp_path / "settings.json"
    for raw in ("{ not json", '{"attribution": "x"}', "[]"):
        path.write_text(raw)
        assert "WARNING" in _run(path, SIG)
        assert path.read_text() == raw


def test_a_file_that_is_not_utf8_is_never_touched(tmp_path):
    path = tmp_path / "settings.json"
    path.write_bytes(b'{"model": "\xff"}')
    assert "WARNING" in _run(path, SIG)
    assert path.read_bytes() == b'{"model": "\xff"}'


def test_dry_run_writes_nothing(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text("{}")
    assert "would set" in _run(path, SIG, dry_run=True)
    assert path.read_text() == "{}"


def test_harness_flag_writes_it_and_no_flag_leaves_it(tmp_path, sandboxed_user_settings):
    repo = tmp_path / "repo"
    repo.mkdir()

    assert main(["--path", str(repo)]) == 0
    assert "attribution" not in json.loads(sandboxed_user_settings.read_text(encoding="utf-8"))

    assert main(["--path", str(repo), "--attribution", SIG]) == 0
    data = json.loads(sandboxed_user_settings.read_text(encoding="utf-8"))
    assert data["attribution"] == {"commit": SIG, "pr": SIG}
