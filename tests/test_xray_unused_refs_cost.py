"""``unused`` text references: one pass over the code, whatever the name count.

Root cause, measured 2026-12-18 (memory a2ddac01 follow-up): ``unused_refs`` ran one
``git grep -o -w -F -e n1 ... -e n500`` per batch. With several ``-e`` patterns git
tries each pattern against every line, and with ``-o`` it starts over across the
pattern list after every hit, so the cost grows with patterns x matches - not with
``-w`` (dropping it changed nothing). On outline (2.9k files) 24 names sharing the
prefix "on" took 0.09 s at 3 names, 0.65 s at 6, 2.0 s at 12, 6.5 s at 24; the
lowercase batch (``on``, ``open``, ``out``, ``path``, ``options``...) ran past 120 s,
and a 60 s timeout failed the whole action on dify, langflow and outline.

The fix reads each tracked code file once (``git ls-files -z`` with the code
extensions, the only git call), splits it into ``[A-Za-z0-9_]+`` words (git's ``-w``
word characters, so counts are unchanged: 0 differences against git grep on gingugu
and linkding) and counts the words in a set. Measured: outline 0.58 s, langflow
1.9 s, dify 4.4 s (16k names, 140 MB).

Contract of ``unused_refs.count(repo, names, own=None, *, stats=None)`` (returns
``(totals, unchecked)`` as before):

- ``stats`` (a dict, filled when given): ``files`` read, ``bytes`` read, ``git_calls``.
- A file is skipped when it is a symlink, missing from the work tree, larger than
  ``MAX_FILE_BYTES`` (8 MB), or binary (a NUL in its first 8,000 bytes, git's rule).
- Budgets end the pass early, never with an error: past ``MAX_SCAN_BYTES`` (1 GB)
  or ``DEADLINE_S`` (30 s), every name not yet seen in code more often than its own
  definitions is *unchecked* - never called dead - and the action stays ``ok``.
"""

from __future__ import annotations

import subprocess
import time

from gingugu.xray import unused_refs
from tests.test_xray_edit_hook import _repo

FILES = {
    "app/a.py": "foo foobar foo_bar $foo foo.bar x.foo() # foo\n",
    "app/b.ts": "const foo = 1; foo(); export { foo };\n",
    "tests/test_a.py": "foo()\nfoo()\n",
    "README.md": "foo foo foo\n",  # not a code file
    "app/data.json": '{"foo": 1}\n',  # not a code file either
}


def test_counts_are_word_bounded_split_by_tests_and_code_only(tmp_path):
    repo = _repo(tmp_path, FILES)
    totals, unchecked = unused_refs.count(repo, ["foo", "bar", "nowhere"])
    # a.py: foo, $foo, foo.bar, x.foo(), # foo -> 5 (foobar and foo_bar are other words)
    # b.ts: 3; tests: 2
    assert totals["foo"] == [8, 2]
    assert totals["bar"] == [1, 0]  # foo.bar
    assert totals["nowhere"] == [0, 0]
    assert unchecked == set()


def test_binary_untracked_symlinked_and_deleted_files_are_not_read(tmp_path):
    repo = _repo(tmp_path, {"app/a.py": "foo\n", "app/bin.py": "foo\x00foo\n"})
    outside = tmp_path / "outside.py"
    outside.write_text("foo foo foo\n")
    (repo / "app" / "link.py").symlink_to(outside)
    (repo / "app" / "gone.py").write_text("foo\n")
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "more"],
        cwd=repo,
        check=True,
    )
    (repo / "app" / "gone.py").unlink()
    (repo / "app" / "untracked.py").write_text("foo\n")
    totals, _ = unused_refs.count(repo, ["foo"])
    assert totals["foo"] == [1, 0]


def test_one_git_call_and_one_read_per_file_whatever_the_name_count(tmp_path, monkeypatch):
    repo = _repo(tmp_path, {f"app/m{i}.py": "on open out path options\n" for i in range(20)})
    calls: list[list[str]] = []
    real_run, real_popen = subprocess.run, subprocess.Popen

    def spy_run(args, *a, **k):
        calls.append(list(args))
        return real_run(args, *a, **k)

    def spy_popen(args, *a, **k):
        calls.append(list(args))
        return real_popen(args, *a, **k)

    monkeypatch.setattr(subprocess, "run", spy_run)
    monkeypatch.setattr(subprocess, "Popen", spy_popen)
    for names in (["on"], ["on"] + [f"on{i}" for i in range(5000)]):
        calls.clear()
        stats: dict = {}
        unused_refs.count(repo, names, stats=stats)
        assert stats["git_calls"] == 1 and stats["files"] == 20
        assert not any("grep" in c for c in calls)


def test_the_pathological_shape_is_fast(tmp_path):
    # outline's shape: many names sharing a short, everywhere-common prefix, on long
    # lines. The batched git grep took minutes here; one pass takes well under a second.
    line = " ".join(["on", "onClick", "open", "out", "option", "path"] * 2000) + "\n"
    repo = _repo(tmp_path, {f"web/f{i}.ts": line * 5 for i in range(40)})
    names = ["on", "open", "out", "path"] + [f"on{c}{i}" for c in "ABCDEFGH" for i in range(250)]
    t0 = time.perf_counter()
    totals, unchecked = unused_refs.count(repo, names)
    assert time.perf_counter() - t0 < 10.0
    assert totals["on"] == [40 * 5 * 2000, 0] and not unchecked


def test_budgets_end_the_pass_with_unchecked_names_not_an_error(tmp_path, monkeypatch):
    repo = _repo(tmp_path, {f"app/m{i}.py": "alpha\n" for i in range(5)} | {"app/z.py": "omega\n"})
    monkeypatch.setattr(unused_refs, "MAX_SCAN_BYTES", 6)  # one file's worth
    totals, unchecked = unused_refs.count(repo, ["alpha", "omega"])
    assert "omega" in unchecked  # never reached: unchecked, not dead
    monkeypatch.setattr(unused_refs, "MAX_SCAN_BYTES", 1 << 30)
    monkeypatch.setattr(unused_refs, "DEADLINE_S", 0.0)
    _, unchecked = unused_refs.count(repo, ["alpha", "omega"])
    assert unchecked == {"alpha", "omega"}


def test_a_file_over_the_size_cap_is_skipped(tmp_path, monkeypatch):
    repo = _repo(tmp_path, {"app/big.py": "foo " * 100 + "\n", "app/small.py": "foo\n"})
    monkeypatch.setattr(unused_refs, "MAX_FILE_BYTES", 50)
    totals, _ = unused_refs.count(repo, ["foo"])
    assert totals["foo"] == [1, 0]
