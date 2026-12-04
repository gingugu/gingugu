"""X4 drift, slice 1: a past commit's graph, and the union parse cache behind it.

``extract.extract(path, ref=sha)`` builds the graph of a past commit through the
unchanged pipeline, from ``scan.read_tree`` instead of the working tree, and
equals the graph a checkout of that commit would give. ``drift.snapshot`` is
that plus a **union** parse cache: the hook's cache prunes to today's sources on
every save, so history kept there would be evicted by the next hook build and
re-parsed by the next history read. The union file keeps every snapshot's
parses, capped by evicting the least recently used, and the two caches never
touch each other.
"""

from __future__ import annotations

import pytest

from gingugu.xray import drift, extract, parse_cache
from tests.drift_fixtures import (  # noqa: F401 - no_git_env is an autouse fixture
    commit,
    git,
    git_calls,
    make_repo,
    no_git_env,
)
from tests.test_xray_incremental import parses  # noqa: F401 - a fixture

FILES = {
    "pyproject.toml": '[project]\nname = "app"\n',
    "app/__init__.py": "",
    "app/core.py": "X = 1\n",
    "app/a.py": "from app import core\n",
    "app/b.py": "import app.core\n",
    "ui/src/index.ts": "import { x } from './util';\n",
    "ui/src/util.ts": "export const x = 1;\n",
}


@pytest.fixture
def repo(tmp_path):
    return make_repo(tmp_path, FILES)


def test_extract_at_a_ref_equals_extract_on_a_checkout_of_it(repo):
    old = git(repo, "rev-parse", "HEAD")
    then = extract.extract(repo).payload()
    commit(repo, {"app/b.py": None, "app/c.py": "from app import a\n", "app/core.py": "X = 2\n"})
    (repo / "app" / "dirty.py").write_text("import app.a\n")
    past = extract.extract(repo, ref=old)
    assert past.payload() == then  # files, edges, kinds, fingerprint and commit
    assert past.commit == old


def test_a_symbolic_ref_resolves_to_its_commit(repo):
    old = git(repo, "rev-parse", "HEAD")
    commit(repo, {"app/c.py": "Z = 3\n"})
    assert extract.extract(repo, ref="HEAD~1").commit == old


def test_an_unknown_ref_is_an_xray_error(repo):
    with pytest.raises(extract.XrayError):
        extract.extract(repo, ref="no-such-branch")


def test_snapshot_without_a_ref_is_the_working_tree(repo):
    (repo / "app" / "dirty.py").write_text("import app.a\n")
    snap = drift.snapshot(repo, None, None)
    assert "app/dirty.py" in {f.path for f in snap.files}
    assert snap.payload()["edges"] == extract.extract(repo).payload()["edges"]


def test_the_union_cache_keeps_every_snapshot_parsed(repo, tmp_path, parses):  # noqa: F811
    a = git(repo, "rev-parse", "HEAD")
    b = commit(repo, {"app/core.py": "X = 2\n", "app/c.py": "from app import b\n"})
    union = tmp_path / "state" / "xray-drift-parse-test.json"
    drift.snapshot(repo, a, union)
    drift.snapshot(repo, b, union)
    parses.clear()
    assert drift.snapshot(repo, a, union).payload() == extract.extract(repo, ref=a).payload()
    parses.clear()
    drift.snapshot(repo, a, union)
    drift.snapshot(repo, b, union)
    assert parses == []  # neither commit is parsed twice: B's save did not prune A


def test_the_hook_cache_and_the_union_cache_never_touch(repo, tmp_path, parses):  # noqa: F811
    a = git(repo, "rev-parse", "HEAD")
    commit(repo, {"app/core.py": "X = 2\n"})
    union = tmp_path / "state" / "xray-drift-parse-test.json"
    hook = tmp_path / "state" / "parse.json"
    drift.snapshot(repo, a, union)
    union_bytes = union.read_bytes()
    extract.extract(repo, parse_cache=hook)  # a working-tree build prunes its own file
    hook_bytes = hook.read_bytes()
    assert union.read_bytes() == union_bytes
    parses.clear()
    drift.snapshot(repo, a, union)
    assert parses == []
    assert hook.read_bytes() == hook_bytes


def _many(prefix: str, n: int) -> dict[str, str | None]:
    # Distinct bytes per file, so no slot is shared between the two sets.
    return {
        f"app/{prefix}{i}.py": (
            f"import os\nimport json\nfrom app import core\nN_{prefix}{i} = {i}\n"
        )
        for i in range(n)
    }


def test_the_union_cache_is_capped_by_evicting_the_least_recently_used(
    tmp_path, parses, monkeypatch  # noqa: F811
):
    repo = make_repo(tmp_path, {"app/__init__.py": "", "app/core.py": "X = 1\n", **_many("a", 30)})
    a = git(repo, "rev-parse", "HEAD")
    b = commit(repo, {**dict.fromkeys(_many("a", 30)), **_many("b", 30)})
    alone = tmp_path / "alone.json"
    drift.snapshot(repo, b, alone)
    cap = alone.stat().st_size + 512  # room for B, nowhere near room for A and B
    monkeypatch.setattr(drift, "UNION_MAX_BYTES", cap)
    union = tmp_path / "union.json"
    drift.snapshot(repo, a, union)
    drift.snapshot(repo, b, union)
    assert union.exists()  # evicted down to the cap, never deleted whole
    assert union.stat().st_size <= cap
    parses.clear()
    drift.snapshot(repo, b, union)
    assert parses == []  # the most recent snapshot survived
    drift.snapshot(repo, a, union)
    assert {p for p in parses if p.startswith("app/a")}  # the older one was evicted


def test_the_union_cap_defaults_to_the_parse_cache_cap():
    assert drift.UNION_MAX_BYTES == parse_cache.MAX_BYTES


def test_a_snapshot_runs_every_git_call_with_a_timeout(repo, git_calls):  # noqa: F811
    old = git(repo, "rev-parse", "HEAD")
    commit(repo, {"app/c.py": "Z = 3\n"})
    git_calls.clear()
    drift.snapshot(repo, old, None)
    past = [c for c in git_calls if c["args"][:2] != ("rev-parse", "--show-toplevel")]
    assert {c["args"][0] for c in past} >= {"ls-tree", "cat-file"}
    assert all(c["timeout"] is not None for c in past)
