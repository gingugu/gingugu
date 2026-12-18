"""Cost pin for manifest-declared roots: every root's name map is built once, not
once per view. At ~40 declared roots a per-view rebuild was roots^2 x paths."""

from __future__ import annotations

from collections import Counter

from gingugu.xray.resolve import ModuleIndex


def test_one_name_pass_per_root_and_path(monkeypatch):
    n = 12
    paths = []
    for i in range(n):
        paths += [f"libs/p{i}/src/m{i}/__init__.py", f"libs/p{i}/src/m{i}/a.py", f"app{i}.py"]
    roots = tuple(f"libs/p{i}/src/" for i in range(n))
    seen: Counter = Counter()
    orig = ModuleIndex._name

    def spy(path, root):
        seen[(root, path)] += 1
        return orig(path, root)

    monkeypatch.setattr(ModuleIndex, "_name", staticmethod(spy))
    idx = ModuleIndex(paths, extra_roots=roots)
    for i in range(n):
        v = idx.view(f"libs/p{i}/src/m{i}/a.py")
        assert v.names.get(f"m{i}.a") == f"libs/p{i}/src/m{i}/a.py"
    assert idx.roots[-n:] == roots
    assert seen and max(seen.values()) == 1
