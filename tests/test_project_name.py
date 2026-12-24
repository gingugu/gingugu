"""A git worktree's project namespace is its main checkout's.

The hooks name the project namespace after the session's folder. A linked
worktree (``git worktree add``, Claude Code's ``.claude/worktrees/<name>``)
names a branch, not a repo, so recall, tripwires and board mail asked for a
namespace nobody writes to. Its ``.git`` is a file pointing into
``<main>/.git/worktrees/<name>``: read that, never spawn git, since the prompt
and tool hooks run on every prompt and every tool call.
"""

from __future__ import annotations

import os
import subprocess
import sys

import pytest

from gingugu import prompt_hook
from gingugu.project_name import project_name


def _git(cwd, *args):
    subprocess.run(
        ["git", "-c", "user.email=t@t", "-c", "user.name=t", *args],
        cwd=cwd,
        check=True,
        capture_output=True,
    )


@pytest.fixture
def repo(tmp_path):
    main = tmp_path / "myrepo"
    main.mkdir()
    _git(main, "init", "-q")
    (main / "a.py").write_text("")
    _git(main, "add", "-A")
    _git(main, "commit", "-q", "-m", "i")
    return main


def test_a_main_checkout_is_its_folder(repo):
    assert project_name(str(repo)) == "myrepo"


def test_a_worktree_is_its_main_checkout(repo, tmp_path):
    wt = tmp_path / "elsewhere" / "feature-x"
    _git(repo, "worktree", "add", "-q", str(wt))
    assert project_name(str(wt)) == "myrepo"


def test_a_worktree_under_the_repo_is_its_main_checkout(repo):
    wt = repo / ".claude" / "worktrees" / "fix-y"
    _git(repo, "worktree", "add", "-q", str(wt))
    assert project_name(str(wt)) == "myrepo"


def test_a_relative_gitdir_is_resolved(repo, tmp_path):
    wt = tmp_path / "rel"
    wt.mkdir()
    (wt / ".git").write_text("gitdir: ../myrepo/.git/worktrees/rel\n")
    assert project_name(str(wt)) == "myrepo"


def test_a_submodule_keeps_its_own_name(tmp_path):
    sub = tmp_path / "parent" / "vendored"
    sub.mkdir(parents=True)
    (sub / ".git").write_text("gitdir: ../.git/modules/vendored\n")
    assert project_name(str(sub)) == "vendored"


@pytest.mark.parametrize("text", ["", "nonsense", "gitdir:", "gitdir: \x00", "gitdir: /"])
def test_an_odd_git_file_falls_back_to_the_folder(tmp_path, text):
    here = tmp_path / "plain"
    here.mkdir()
    (here / ".git").write_text(text)
    assert project_name(str(here)) == "plain"


def test_no_git_at_all_is_the_folder(tmp_path):
    assert project_name(str(tmp_path / "nope")) == "nope"


def test_the_hooks_namespaces_follow_the_main_checkout(repo, tmp_path):
    wt = tmp_path / "wt" / "branch-z"
    _git(repo, "worktree", "add", "-q", str(wt))
    assert prompt_hook.namespaces_for(str(wt)) == ["crow", "myrepo"]


def _session_start(tmp_path):
    """The shipped SessionStart template, loaded as the hook would run it."""
    import importlib.util

    from gingugu.bootstrap import _read_template

    script = tmp_path / "session_start.py"
    script.write_text(_read_template("session_start.py.tmpl"))
    spec = importlib.util.spec_from_file_location("ss_under_test", script)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_the_session_start_contract_names_the_main_checkout(repo, tmp_path):
    wt = tmp_path / "wt2" / "branch-q"
    _git(repo, "worktree", "add", "-q", str(wt))
    assert 'namespace="crow,myrepo"' in _session_start(tmp_path).build_startup_contract(str(wt))


# --- a session started below the repo root still belongs to the repo ---------


def test_a_subfolder_is_its_repo(repo):
    deep = repo / "ui" / "src"
    deep.mkdir(parents=True)
    assert project_name(str(repo / "ui")) == "myrepo"
    assert project_name(str(deep)) == "myrepo"


def test_a_subfolder_of_a_worktree_is_the_main_checkout(repo, tmp_path):
    wt = tmp_path / "elsewhere" / "feature-x"
    _git(repo, "worktree", "add", "-q", str(wt))
    (wt / "ui").mkdir()
    assert project_name(str(wt / "ui")) == "myrepo"


def test_a_subfolder_of_a_submodule_is_the_submodule(tmp_path):
    (tmp_path / "parent" / ".git").mkdir(parents=True)
    sub = tmp_path / "parent" / "vendored"
    (sub / "src").mkdir(parents=True)
    (sub / ".git").write_text("gitdir: ../.git/modules/vendored\n")
    assert project_name(str(sub / "src")) == "vendored"


def test_a_dotfiles_repo_in_home_does_not_claim_every_folder(tmp_path, monkeypatch):
    home = tmp_path / "someone"
    (home / ".git").mkdir(parents=True)
    (home / "notes").mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    assert project_name(str(home / "notes")) == "notes"
    assert project_name(str(home)) == "someone"


def test_the_hooks_and_the_contract_agree_on_a_subfolder(repo, tmp_path):
    ui = repo / "ui"
    ui.mkdir()
    assert prompt_hook.namespaces_for(str(ui)) == ["crow", "myrepo"]
    assert 'namespace="crow,myrepo"' in _session_start(tmp_path).build_startup_contract(str(ui))


@pytest.mark.parametrize("where", ["", "ui", "wt", "wt/ui", "sub", "sub/src", "odd", "plain/x"])
def test_the_session_start_copy_answers_the_same(tmp_path, where):
    """The template cannot import the package, so its copy is held to it here."""
    top = tmp_path / "top"
    for d in (".git", "ui", "wt/ui", "sub/src", "odd", "plain/x"):
        (top / d).mkdir(parents=True)
    (top / "wt" / ".git").write_text("gitdir: ../.git/worktrees/wt\n")
    (top / "sub" / ".git").write_text("gitdir: ../.git/modules/sub\n")
    (top / "odd" / ".git").write_text("nonsense")
    cwd = str(top / where)
    assert _session_start(tmp_path)._project(cwd) == project_name(cwd)


def _both(tmp_path, cwd):
    """The package's answer, and the SessionStart copy's, which must match."""
    name = project_name(str(cwd))
    assert _session_start(tmp_path)._project(str(cwd)) == name
    return name


@pytest.mark.skipif(sys.platform == "win32", reason="symlinks need a privilege on Windows")
def test_home_is_recognised_through_a_symlink(tmp_path, monkeypatch):
    real = tmp_path / "data" / "someone"
    (real / ".git").mkdir(parents=True)
    (real / "notes").mkdir()
    link = tmp_path / "home-link"
    link.symlink_to(real)
    monkeypatch.setenv("HOME", str(link))
    assert _both(tmp_path, real / "notes") == "notes"


def test_a_missing_home_does_not_stop_the_walk(repo, tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path / "gone"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "gone"))
    (repo / "ui").mkdir()
    assert _both(tmp_path, repo / "ui") == "myrepo"


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="no named pipes here")
@pytest.mark.parametrize("where", ["", "x"])
def test_a_git_entry_that_is_a_pipe_is_never_read(tmp_path, where):
    """Reading one blocks forever, and the hooks run on every prompt."""
    top = tmp_path / "top"
    (top / "x").mkdir(parents=True)
    os.mkfifo(top / ".git")
    code = "import sys; from gingugu.project_name import project_name as p; print(p(sys.argv[1]))"
    cwd = top / where
    done = subprocess.run(
        [sys.executable, "-c", code, str(cwd)], capture_output=True, text=True, timeout=20
    )
    assert done.stdout.strip() == cwd.name
