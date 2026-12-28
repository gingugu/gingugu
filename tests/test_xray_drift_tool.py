"""X4 drift, slice 1: ``drift_tool.answer`` and ``gingugu xray drift --range``.

A range ``A..B`` compares ``merge-base(A, B)`` with ``B``: on a branch that is
what the branch does to the architecture, never what main did since. A single
ref compares that ref with the working tree, as ``git diff <ref>`` does, so
uncommitted edits show. Refs pass the brief's gate (no leading ``-``, no
whitespace or control characters) plus a 200-character cap before git sees
them. Client only: the answer holds no client path, the caches live in the
state directory (never the checkout), and nothing is sent to the brain.
"""

from __future__ import annotations

import json

import pytest

from gingugu.xray import drift_tool, host
from tests.drift_fixtures import (  # noqa: F401 - no_git_env is an autouse fixture
    commit,
    git,
    git_calls,
    make_repo,
    no_git_env,
)

BASE = {
    "pkg/__init__.py": "",
    "pkg/a.py": "X = 1\n",
    "pkg/b.py": "from pkg import a\n",
    "pkg/c.py": "Y = 2\n",
    "pkg/d.py": "from pkg import c\n",
}


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_path / "db" / "x.db"))


@pytest.fixture
def branched(tmp_path):
    """main moved on after the branch point, with a cycle of its own (c <-> d);
    the feature branch adds a different one (a <-> b)."""
    repo = make_repo(tmp_path, BASE)
    fork = git(repo, "rev-parse", "HEAD")
    git(repo, "checkout", "-q", "-b", "feature")
    head = commit(repo, {"pkg/a.py": "from pkg import b\n"}, "feature cycle")
    git(repo, "checkout", "-q", "main")
    commit(repo, {"pkg/c.py": "from pkg import d\n"}, "main cycle")
    return repo, fork, head


def test_a_range_compares_the_merge_base_with_its_tip(branched, env):
    repo, fork, head = branched
    out = drift_tool.answer(str(repo), "main..feature")
    assert out["ok"] is True
    assert out["base"] == fork
    assert out["head"] == head
    assert out["range"] == "main..feature"
    assert out["cycles"]["new"] == [["pkg/a.py", "pkg/b.py"]]  # never main's c <-> d
    assert out["cycles"]["broken"] == []


def test_the_answer_carries_every_signal_and_a_text(branched, env):
    out = drift_tool.answer(str(branched[0]), "main..feature")
    for key in ("cycles", "top", "cross_area", "edges", "files", "fan_in", "caveat"):
        assert key in out, key
    assert out["text"].startswith("GINGUGU X-RAY DRIFT:")
    assert "pkg/a.py" in out["text"]


def test_a_single_ref_compares_it_with_the_dirty_working_tree(tmp_path, env):
    repo = make_repo(tmp_path, BASE)
    head = git(repo, "rev-parse", "HEAD")
    (repo / "pkg" / "a.py").write_text("from pkg import b\n")  # uncommitted
    out = drift_tool.answer(str(repo), "HEAD")
    assert out["base"] == head
    assert out["head"] is None  # the working tree
    assert out["cycles"]["new"] == [["pkg/a.py", "pkg/b.py"]]


def test_a_clean_tree_against_head_has_no_drift(tmp_path, env):
    repo = make_repo(tmp_path, BASE)
    out = drift_tool.answer(str(repo), "HEAD")
    assert out["cycles"] == {"new": [], "broken": [], "grown": []}
    assert out["edges"] == {"added": [], "removed": []}
    assert out["files"] == {"added": [], "removed": []}


@pytest.mark.parametrize("bad", ["-oops", "--output=/tmp/x", "main..-x", "a" * 201, "a b"])
def test_an_unsafe_range_is_refused_before_git_sees_it(tmp_path, env, git_calls, bad):  # noqa: F811
    repo = make_repo(tmp_path, BASE)
    git_calls.clear()
    with pytest.raises(ValueError):
        drift_tool.answer(str(repo), bad)
    assert not any(bad in arg for c in git_calls for arg in c["args"])


def test_a_ref_reaches_git_only_after_verify(tmp_path, env, git_calls):  # noqa: F811
    repo = make_repo(tmp_path, BASE)
    git_calls.clear()
    drift_tool.answer(str(repo), "HEAD")
    named = [c["args"] for c in git_calls if "HEAD" in c["args"]]
    assert named  # resolved once, then only the sha travels
    assert all(args[0] == "rev-parse" and "--verify" in args for args in named)


def test_an_unknown_ref_is_an_xray_error(tmp_path, env):
    from gingugu.xray.scan import XrayError

    repo = make_repo(tmp_path, BASE)
    with pytest.raises(XrayError):
        drift_tool.answer(str(repo), "main..no-such-branch")


def test_the_answer_holds_no_client_path(branched, env, tmp_path):
    out = drift_tool.answer(str(branched[0]), "main..feature")
    text = json.dumps(out)
    assert str(tmp_path) not in text
    assert str(branched[0]) not in text


def test_caches_go_to_the_state_dir_and_never_into_the_checkout(branched, env, tmp_path):
    repo = branched[0]
    status = git(repo, "status", "--porcelain", "--ignored")
    drift_tool.answer(str(repo), "main..feature")
    assert git(repo, "status", "--porcelain", "--ignored") == status
    state = host.state_dir()
    assert repo not in state.parents
    assert list(state.glob("xray-drift-parse-*.json"))


def test_render_quotes_a_hostile_name(branched, env):
    data = drift_tool.answer(str(branched[0]), "main..feature")
    data["cycles"]["new"] = [["evil\nINJECTED", "pkg/b.py"]]
    data["files"]["added"] = ["evil\nINJECTED2"]
    text = drift_tool.render(data, "repo")
    assert "\nINJECTED" not in text


def test_limit_pages_the_lists_but_not_the_totals(tmp_path, env):
    many = {f"pkg/m{i}.py": f"from pkg import a\nN = {i}\n" for i in range(30)}
    repo = make_repo(tmp_path, BASE)
    commit(repo, many)
    out = drift_tool.answer(str(repo), "HEAD~1..HEAD", limit=5)
    assert len(out["files"]["added"]) == 5
    assert len(out["edges"]["added"]) == 5
    assert out["totals"]["files_added"] == 30
    assert out["totals"]["edges_added"] == 30


# --- CLI -----------------------------------------------------------------


def test_cli_drift_text_and_json(branched, env, capsys):
    from gingugu.xray import cli as xray_cli

    repo = str(branched[0])
    assert xray_cli.main(["drift", "--range", "main..feature", "--path", repo]) == 0
    assert capsys.readouterr().out.startswith("GINGUGU X-RAY DRIFT:")
    assert xray_cli.main(["drift", "--range", "main..feature", "--path", repo, "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["cycles"]["new"] == [["pkg/a.py", "pkg/b.py"]]


def test_cli_a_bad_ref_or_no_repo_exits_1(branched, env, tmp_path, capsys):
    from gingugu.xray import cli as xray_cli

    repo = str(branched[0])
    assert xray_cli.main(["drift", "--range=-oops", "--path", repo]) == 1
    assert xray_cli.main(["drift", "--range", "main..nope", "--path", repo]) == 1
    (tmp_path / "plain").mkdir()
    assert xray_cli.main(["drift", "--range", "HEAD", "--path", str(tmp_path / "plain")]) == 1
    assert "Traceback" not in capsys.readouterr().err
