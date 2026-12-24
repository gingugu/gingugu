"""Compaction drops what X-ray showed, so X-ray must be free to show it again.

Every X-ray hook says a thing once per session and records that it did. After a
compaction the session id is the same and the text is gone: a file read before it
is a blind edit after it. ``gingugu hook compact`` clears those records and keeps
the ones that are working state rather than something the agent was told.
"""

from __future__ import annotations

import io
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

import gingugu.xray
from gingugu import compact_hook
from gingugu.xray import bash_hook, bash_state, edit_hook, hook_common, read_hook, shown

FILES = {
    "pkg/__init__.py": "",
    "pkg/core.py": "X = 1\n",
    "pkg/a.py": "from pkg import core\n",
}


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "repo"
    for rel, text in FILES.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    for args in (["init", "-q"], ["add", "-A"], ["commit", "-q", "-m", "init"]):
        subprocess.run(
            ["git", "-c", "user.email=t@t", "-c", "user.name=t", *args],
            cwd=root,
            check=True,
            capture_output=True,
        )
    return root


@pytest.fixture
def state(tmp_path, monkeypatch):
    monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_path / "data" / "memories.db"))
    return tmp_path / "data" / "hook-sessions"


def _call(repo, tool, session="s1"):
    return {
        "session_id": session,
        "cwd": str(repo),
        "tool_name": tool,
        "tool_input": {"file_path": str(repo / "pkg/core.py")},
    }


def _compact(monkeypatch, session="s1"):
    payload = {"session_id": session, "source": "compact"}
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(payload)))
    assert compact_hook.main() == 0


def test_a_file_read_before_compaction_is_a_blind_edit_after_it(repo, state, monkeypatch):
    read_hook.check(_call(repo, "Read"), state)
    assert edit_hook.check(_call(repo, "Edit"), state) is None
    _compact(monkeypatch)
    reason = edit_hook.check(_call(repo, "Edit"), state)
    assert reason is not None and "pkg/a.py" in reason
    assert edit_hook.check(_call(repo, "Edit"), state) is None  # the re-issue passes


def test_an_edit_denied_before_compaction_is_denied_once_more(repo, state, monkeypatch):
    assert edit_hook.check(_call(repo, "Edit"), state) is not None
    _compact(monkeypatch)
    assert edit_hook.check(_call(repo, "Edit"), state) is not None
    assert edit_hook.check(_call(repo, "Edit"), state) is None


def test_a_read_brings_the_map_and_the_neighbourhood_again(repo, state, monkeypatch):
    first = read_hook.check(_call(repo, "Read"), state)
    assert first and read_hook.check(_call(repo, "Read"), state) is None
    _compact(monkeypatch)
    assert read_hook.check(_call(repo, "Read"), state) == first


def test_another_session_keeps_its_records(repo, state, monkeypatch):
    for session in ("s1", "x-s1"):  # an id that ends in the other's
        read_hook.check(_call(repo, "Read", session), state)
    _compact(monkeypatch)
    assert edit_hook.check(_call(repo, "Edit", "x-s1"), state) is None


def test_working_state_survives(repo, state, monkeypatch):
    bash_state.remember(state, "s1", repo)
    snapshot = bash_hook._snapshot_path(state, "s1", "use-1")
    build = hook_common.claim_path(state, "xray-build", "s1", repo)
    assert hook_common._claim(snapshot) and hook_common._claim(build)
    _compact(monkeypatch)
    assert bash_state.touched(state, "s1") == [repo]
    assert snapshot.exists() and build.exists()


@pytest.mark.skipif(sys.platform == "win32", reason="symlinks need a privilege there")
def test_a_link_planted_as_a_record_is_not_followed(tmp_path, state):
    victim = tmp_path / "victim"
    victim.mkdir()
    (victim / "keep").write_text("x")
    state.mkdir(parents=True)
    (state / "xray-read-s1").symlink_to(victim)
    hook_common._claim(state / "xray-shown-s1" / "c")
    shown.forget(state, "s1")
    assert (victim / "keep").exists()
    assert not (state / "xray-shown-s1").exists()  # one bad entry stops nothing


def test_every_per_session_record_is_one_kind_or_the_other():
    """A new hook must say which: left out, its line would stay lost after compaction."""
    package = Path(gingugu.xray.__file__).parent
    files = [p for p in package.rglob("*.py") if p.name != "shown.py"]  # it loops over them
    source = "\n".join(p.read_text(encoding="utf-8") for p in files)
    calls = re.findall(r"(?<!def )(?<!_)claim_path\(\s*([\w.]+),\s*([^,]+),", source)
    prefixes = {arg.strip() for _, arg in calls}
    assert all(re.fullmatch(r'"xray-[a-z-]+"', p) for p in prefixes), prefixes
    assert {p.strip('"') for p in prefixes} == set(shown.TOLD) | set(shown.WORKING)
    assert not set(shown.TOLD) & set(shown.WORKING)
