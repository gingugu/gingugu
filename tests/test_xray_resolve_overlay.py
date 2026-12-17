"""Security review F1 (2026-12-17): a script directory's view of the module index
is an overlay of that directory's own subtree on the shared index, not a fresh
index of every path. Thousands of plain directories (``tests/``, ``scripts/``,
hostile or not) must not cost O(directories x files) time and memory, and the
answers must be the ones the full re-index gave."""

from __future__ import annotations

import time

from gingugu.xray.resolve import ModuleIndex


def _paths(dirs: int, per: int) -> list[str]:
    out = ["src/pkg/__init__.py", "src/pkg/core.py", "util.py"]
    for d in range(dirs):
        out += [f"d{d}/m{i}.py" for i in range(per)] + [f"d{d}/sub/x.py"]
    return out


def test_many_script_dirs_stay_fast():
    idx = ModuleIndex(_paths(3000, 5))
    t = time.monotonic()
    for d in range(3000):
        v = idx.view(f"d{d}/m0.py")
        assert v.names.get("m1") == f"d{d}/m1.py"
    assert time.monotonic() - t < 5.0


def test_an_overlay_answers_as_the_full_reindex_did():
    paths = _paths(3, 3)
    idx = ModuleIndex(paths)
    full = ModuleIndex(paths, ("d1/", "src/", ""))  # what view() used to build
    v = idx.view("d1/m0.py")
    for name in ("m1", "sub.x", "pkg", "pkg.core", "util", "d0.m1", "nope", "sub"):
        assert v.names.get(name) == full.names.get(name), name
        assert (name in v.packages) == (name in full.packages), name
        assert v.prefixes(name) == full.prefixes(name), name
    assert ("sub" in v.tops) and ("pkg" in v.tops) and ("m2" in v.tops)
    assert v.package_of("d1/sub/x.py") == full.package_of("d1/sub/x.py") == "sub"
    assert v.package_of("src/pkg/core.py") == full.package_of("src/pkg/core.py") == "pkg"
    assert v.view("d1/m0.py") is v
