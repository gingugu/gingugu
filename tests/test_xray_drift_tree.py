"""X4 drift, slice 1: ``scan.read_tree`` - a past tree as a source reader.

A past commit is read straight from git objects (``ls-tree`` for names, modes and
sizes, one ``cat-file --batch`` for the bytes) and returns exactly what
``read_sources`` returns on a clean checkout of that commit. Nothing is checked
out and nothing in the tree is written to disk or run. A past tree is as
untrusted as today's: symlinks and gitlinks are never followed, a size cap is
applied from ``ls-tree -l`` *before* a byte is read, and a name the brain would
refuse is named and never shipped.
"""

from __future__ import annotations

import sys

import pytest

from gingugu.xray import extract, lang, scan
from tests.drift_fixtures import (  # noqa: F401 - no_git_env is an autouse fixture
    add_raw_entry,
    blob_oid,
    commit,
    git,
    git_calls,
    make_repo,
    no_git_env,
    requested_oids,
)

FILES = {
    "pyproject.toml": '[project]\nname = "app"\n',
    "app/__init__.py": "",
    "app/core.py": "X = 1\n",
    "app/a.py": "from app import core\n",
    "ui/package.json": '{"dependencies": {}}\n',
    "ui/src/index.ts": "import { x } from './util';\n",
    "ui/src/util.ts": "export const x = 1;\n",
    "README.md": "not a source\n",
}


def _args():
    return (
        extract.MAX_FILE_BYTES,
        lang.extensions(),
        lang.manifests(),
        extract.MAX_TOTAL_BYTES,
    )


@pytest.fixture
def repo(tmp_path):
    return make_repo(tmp_path, FILES)


def test_a_past_tree_reads_exactly_what_a_clean_checkout_of_it_reads(repo):
    old = git(repo, "rev-parse", "HEAD")
    then = scan.read_sources(repo, *_args())
    commit(repo, {"app/a.py": "from app import core\nimport os\n", "app/b.py": "Y = 2\n"})
    assert scan.read_tree(repo, old, *_args()) == then  # byte for byte, skips included


def test_a_file_deleted_since_is_read_and_one_added_since_is_absent(repo):
    old = git(repo, "rev-parse", "HEAD")
    commit(repo, {"app/core.py": None, "app/new.py": "Z = 3\n"})
    (repo / "app" / "untracked.py").write_text("U = 4\n")
    sources, manifests, skipped = scan.read_tree(repo, old, *_args())
    assert sources["app/core.py"] == b"X = 1\n"
    assert "app/new.py" not in sources
    assert "app/untracked.py" not in sources
    assert set(manifests) == {"pyproject.toml", "ui/package.json"}
    assert skipped == []


def test_reading_a_past_tree_checks_nothing_out_and_touches_no_file(repo):
    old = git(repo, "rev-parse", "HEAD")
    commit(repo, {"app/core.py": "X = 2\n"})
    (repo / "app" / "a.py").write_text("dirty\n")
    head, status = git(repo, "rev-parse", "HEAD"), git(repo, "status", "--porcelain")
    index = (repo / ".git" / "index").stat().st_mtime_ns
    scan.read_tree(repo, old, *_args())
    assert (repo / ".git" / "index").stat().st_mtime_ns == index  # before status refreshes it
    assert git(repo, "rev-parse", "HEAD") == head
    assert git(repo, "status", "--porcelain") == status
    assert (repo / "app" / "a.py").read_text() == "dirty\n"
    assert (repo / "app" / "core.py").read_text() == "X = 2\n"


@pytest.mark.skipif(sys.platform == "win32", reason="symlinks need privileges on Windows")
def test_a_symlink_blob_is_named_and_its_target_never_read(repo, git_calls):  # noqa: F811
    (repo / "secret.txt").write_text("TOP SECRET\n")
    (repo / "app" / "link.py").symlink_to("../secret.txt")
    sha = commit(repo, {})
    link = blob_oid(repo, sha, "app/link.py")
    secret = blob_oid(repo, sha, "secret.txt")
    git_calls.clear()
    sources, _, skipped = scan.read_tree(repo, sha, *_args())
    assert ("app/link.py", "symlink") in skipped
    assert "app/link.py" not in sources
    assert not {link, secret} & requested_oids(git_calls)


def test_a_gitlink_is_skipped_silently(repo, git_calls):  # noqa: F811
    gitlink = add_raw_entry(repo, "160000", b"vendor/sub.py")
    git(repo, "commit", "-q", "-m", "submodule")
    sha = git(repo, "rev-parse", "HEAD")
    git_calls.clear()
    sources, manifests, skipped = scan.read_tree(repo, sha, *_args())
    assert "vendor/sub.py" not in sources
    assert all(p != "vendor/sub.py" for p, _ in skipped)
    assert gitlink not in requested_oids(git_calls)  # a gitlink's oid is a commit, never read


def test_a_blob_over_the_file_cap_is_too_large_and_never_read(repo, git_calls):  # noqa: F811
    sha = commit(repo, {"app/big.py": "# " + "x" * 200 + "\n"})
    big = blob_oid(repo, sha, "app/big.py")
    git_calls.clear()
    sources, _, skipped = scan.read_tree(repo, sha, 100, (".py",), (), None)
    assert ("app/big.py", "too_large") in skipped
    assert "app/big.py" not in sources
    assert "app/core.py" in sources
    assert big not in requested_oids(git_calls)


def test_past_the_total_budget_later_files_are_too_large_and_never_read(
    tmp_path, git_calls  # noqa: F811
):
    repo = make_repo(tmp_path, {"a.py": "A = 1\n", "b.py": "B = 1\n", "c.py": "C = 1\n"})
    sha = git(repo, "rev-parse", "HEAD")
    git_calls.clear()
    sources, _, skipped = scan.read_tree(repo, sha, 1000, (".py",), (), 13)
    assert set(sources) == {"a.py", "b.py"}  # sorted order, 6 + 6 bytes
    assert skipped == [("c.py", "too_large")]
    assert blob_oid(repo, sha, "c.py") not in requested_oids(git_calls)


@pytest.mark.skipif(sys.platform == "win32", reason="git for Windows refuses to index these names")
@pytest.mark.parametrize(
    "name, shown",
    [(b"app/we\\ird.py", "app/we�ird.py"), (b"app/bad\xff.py", "app/bad�.py")],
)
def test_a_name_the_brain_would_refuse_is_unreadable_and_never_shipped(
    repo, git_calls, name, shown  # noqa: F811
):
    oid = add_raw_entry(repo, "100644", name, b"import os\n")
    git(repo, "commit", "-q", "-m", "odd name")
    sha = git(repo, "rev-parse", "HEAD")
    git_calls.clear()
    sources, _, skipped = scan.read_tree(repo, sha, *_args())
    assert (shown, "unreadable") in skipped
    assert all("�" not in p and "\\" not in p for p in sources)
    assert oid not in requested_oids(git_calls)


def test_every_git_call_goes_through_scan_git_with_a_timeout(repo, git_calls):  # noqa: F811
    old = git(repo, "rev-parse", "HEAD")
    commit(repo, {"app/b.py": "Y = 2\n"})
    git_calls.clear()
    scan.read_tree(repo, old, *_args())
    assert {c["args"][0] for c in git_calls} >= {"ls-tree", "cat-file"}
    assert all(c["timeout"] is not None for c in git_calls)


def test_an_unknown_sha_is_an_xray_error(repo):
    with pytest.raises(scan.XrayError):
        scan.read_tree(repo, "0" * 40, *_args())
