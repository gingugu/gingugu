"""X8b: lockfile parsers - what each package resolved to and what it pulls in.

``dep_locks.locked`` reads ``uv.lock``, ``package-lock.json`` (v2/v3),
``pnpm-lock.yaml`` (v6 and v9) and ``go.sum``; the project's own root and
workspace entries are not packages. ``closure`` walks the lock graph, cycle-safe.
A malformed lockfile locks nothing and never raises.
"""

from __future__ import annotations

import json

import pytest

from gingugu.xray import dep_locks

UV_LOCK = """version = 1
requires-python = ">=3.11"

[[package]]
name = "app"
version = "0.1.0"
source = { editable = "." }
dependencies = [
    { name = "requests" },
    { name = "typer" },
]

[[package]]
name = "requests"
version = "2.32.3"
source = { registry = "https://pypi.org/simple" }
dependencies = [
    { name = "certifi" },
    { name = "idna" },
    { name = "urllib3" },
]

[[package]]
name = "typer"
version = "0.12.5"
source = { registry = "https://pypi.org/simple" }
dependencies = [
    { name = "click" },
    { name = "rich" },
]

[package.optional-dependencies]
all = [
    { name = "shellingham" },
]

[[package]]
name = "rich"
version = "13.7.1"
source = { registry = "https://pypi.org/simple" }
dependencies = [
    { name = "markdown-it-py" },
    { name = "pygments" },
]

[[package]]
name = "markdown-it-py"
version = "3.0.0"
source = { registry = "https://pypi.org/simple" }
dependencies = [
    { name = "mdurl" },
]
"""
UV_LEAVES = ["certifi", "idna", "urllib3", "click", "shellingham", "pygments", "mdurl"]
UV_LOCK += "".join(
    f'\n[[package]]\nname = "{n}"\nversion = "1.0.0"\nsource = {{ registry = "x" }}\n'
    for n in UV_LEAVES
)

PACKAGE_LOCK = {
    "name": "ui",
    "lockfileVersion": 3,
    "packages": {
        "": {"name": "ui", "dependencies": {"react": "^18"}, "devDependencies": {"vite": "^5"}},
        "packages/shared": {"name": "@ui/shared", "version": "0.0.1"},
        "node_modules/@ui/shared": {"resolved": "packages/shared", "link": True},
        "node_modules/react": {
            "version": "18.2.0",
            "dependencies": {"loose-envify": "^1.1.0", "scheduler": "^0.23.0"},
        },
        "node_modules/loose-envify": {"version": "1.4.0", "dependencies": {"js-tokens": "^4"}},
        "node_modules/js-tokens": {"version": "4.0.0"},
        "node_modules/scheduler": {
            "version": "0.23.0",
            "dependencies": {"loose-envify": "^1.1.0"},
        },
        "node_modules/vite": {
            "version": "5.0.0",
            "dev": True,
            "dependencies": {"esbuild": "^0.19"},
            "optionalDependencies": {"fsevents": "~2.3"},
        },
        "node_modules/vite/node_modules/js-tokens": {"version": "3.0.2"},
        "node_modules/esbuild": {"version": "0.19.0", "dev": True},
        "node_modules/@babel/core": {"version": "7.23.0"},
    },
}

PNPM_V9 = """lockfileVersion: '9.0'

importers:

  .:
    dependencies:
      react:
        specifier: ^18
        version: 18.2.0
      react-dom:
        specifier: ^18
        version: 18.2.0(react@18.2.0)

packages:

  '@babel/core@7.23.0':
    resolution: {integrity: sha512-aaa}

  loose-envify@1.4.0:
    resolution: {integrity: sha512-bbb}
    hasBin: true

  react-dom@18.2.0:
    resolution: {integrity: sha512-ccc}
    peerDependencies:
      react: ^18.2.0

  react@18.2.0:
    resolution: {integrity: sha512-ddd}

snapshots:

  '@babel/core@7.23.0': {}

  loose-envify@1.4.0: {}

  react-dom@18.2.0(react@18.2.0):
    dependencies:
      loose-envify: 1.4.0
      react: 18.2.0

  react@18.2.0:
    dependencies:
      loose-envify: 1.4.0
"""

PNPM_V6 = """lockfileVersion: '6.0'

dependencies:
  react:
    specifier: ^18
    version: 18.2.0

packages:

  /loose-envify@1.4.0:
    resolution: {integrity: sha512-bbb}
    dev: false

  /react@18.2.0:
    resolution: {integrity: sha512-ddd}
    dependencies:
      loose-envify: 1.4.0
    dev: false
"""

GO_SUM = """github.com/gin-gonic/gin v1.9.1 h1:4idEAncQnU5cB7BeOkPtxjfCSye0AAm1R0RVIqJ+Jmg=
github.com/gin-gonic/gin v1.9.1/go.mod h1:hPrL7YrpYKXt5YId3A/Tnip5kqbEAP+KLuI3SUcPTeU=
github.com/google/uuid v1.6.0 h1:NIvaJDMOsjHA8n1jAhLSgzrAzy1Hgr+hNrb57e+94F0=
github.com/google/uuid v1.6.0/go.mod h1:TIyPZe4MgqvfeYDBFedMoGGpEw/LqOeaOT+nhxU+yHo=
github.com/old/thing v0.1.0/go.mod h1:zzz=
github.com/legacy/lib v2.0.0+incompatible h1:yyy=
"""


def _by(locks, eco):
    out: dict[str, list] = {}
    for lk in locks:
        if lk.eco == eco:
            out.setdefault(lk.name, []).append(lk)
    return out


def test_lockfile_patterns():
    assert set(dep_locks.LOCKFILES) == {"uv.lock", "package-lock.json", "pnpm-lock.yaml", "go.sum"}


def test_uv_lock_versions_and_edges_without_the_editable_root():
    locks = dep_locks.locked({"py/uv.lock": UV_LOCK.encode()})
    by = _by(locks, "python")
    assert "app" not in by  # the project itself (source editable/virtual) is not a package
    assert len(by) == 4 + len(UV_LEAVES)  # requests, typer, rich, markdown-it-py
    (req,) = by["requests"]
    assert (req.version, req.path) == ("2.32.3", "py/uv.lock")
    assert set(req.deps) == {"certifi", "idna", "urllib3"}
    # optional-dependencies are edges too
    assert set(by["typer"][0].deps) == {"click", "rich", "shellingham"}


def test_uv_closure_is_transitive_and_excludes_itself():
    locks = dep_locks.locked({"uv.lock": UV_LOCK.encode()})
    assert dep_locks.closure(locks, "python", "requests") == {"certifi", "idna", "urllib3"}
    assert dep_locks.closure(locks, "python", "typer") == {
        "click",
        "rich",
        "shellingham",
        "markdown-it-py",
        "pygments",
        "mdurl",
    }
    assert dep_locks.closure(locks, "python", "mdurl") == set()
    assert dep_locks.closure(locks, "python", "not-locked") == set()


def test_python_names_match_pep503_normalised():
    locks = dep_locks.locked({"uv.lock": UV_LOCK.encode()})
    assert dep_locks.versions(locks, "python", "Markdown_It.Py") == ["3.0.0"]
    assert "markdown-it-py" in dep_locks.closure(locks, "python", "Rich")


def test_a_cycle_terminates():
    cyc = (
        '[[package]]\nname = "a"\nversion = "1"\nsource = { registry = "x" }\n'
        'dependencies = [{ name = "b" }]\n\n'
        '[[package]]\nname = "b"\nversion = "2"\nsource = { registry = "x" }\n'
        'dependencies = [{ name = "a" }]\n'
    )
    locks = dep_locks.locked({"uv.lock": cyc.encode()})
    assert dep_locks.closure(locks, "python", "a") == {"b"}


def test_package_lock_v3_nested_versions_scopes_and_workspace_links():
    locks = dep_locks.locked({"ui/package-lock.json": json.dumps(PACKAGE_LOCK).encode()})
    by = _by(locks, "npm")
    assert "ui" not in by and "" not in by  # the root entry
    assert "@ui/shared" not in by  # a workspace link is the project's own
    assert "@babel/core" in by  # scoped name from the key
    assert dep_locks.versions(locks, "npm", "js-tokens") == ["3.0.2", "4.0.0"]  # nested copy
    assert dep_locks.versions(locks, "npm", "react") == ["18.2.0"]
    assert set(by["vite"][0].deps) == {"esbuild", "fsevents"}  # optional deps are edges
    assert dep_locks.closure(locks, "npm", "react") == {"loose-envify", "scheduler", "js-tokens"}


def test_package_lock_v1_locks_nothing_and_does_not_raise():
    v1 = {"lockfileVersion": 1, "dependencies": {"react": {"version": "16.0.0"}}}
    assert dep_locks.locked({"package-lock.json": json.dumps(v1).encode()}) == []


@pytest.mark.parametrize("text", [PNPM_V9, PNPM_V6], ids=["v9", "v6"])
def test_pnpm_lock_versions_and_edges(text):
    locks = dep_locks.locked({"web/pnpm-lock.yaml": text.encode()})
    assert dep_locks.versions(locks, "npm", "react") == ["18.2.0"]
    assert dep_locks.versions(locks, "npm", "loose-envify") == ["1.4.0"]
    assert dep_locks.closure(locks, "npm", "react") == {"loose-envify"}
    assert all(lk.path == "web/pnpm-lock.yaml" for lk in locks)


def test_pnpm_v9_strips_peer_suffixes_and_reads_scoped_keys():
    locks = dep_locks.locked({"pnpm-lock.yaml": PNPM_V9.encode()})
    assert dep_locks.versions(locks, "npm", "react-dom") == ["18.2.0"]
    assert dep_locks.closure(locks, "npm", "react-dom") == {"react", "loose-envify"}
    assert dep_locks.versions(locks, "npm", "@babel/core") == ["7.23.0"]


def test_go_sum_versions_only_built_modules_and_no_graph():
    locks = dep_locks.locked({"go.sum": GO_SUM.encode()})
    by = _by(locks, "go")
    assert set(by) == {
        "github.com/gin-gonic/gin",
        "github.com/google/uuid",
        "github.com/legacy/lib",
    }
    assert dep_locks.versions(locks, "go", "github.com/gin-gonic/gin") == ["v1.9.1"]  # once
    assert dep_locks.versions(locks, "go", "github.com/legacy/lib") == ["v2.0.0+incompatible"]
    assert all(lk.deps == () for lk in locks)
    assert dep_locks.closure(locks, "go", "github.com/gin-gonic/gin") == set()


@pytest.mark.parametrize("name", dep_locks.LOCKFILES)
@pytest.mark.parametrize(
    "data",
    [
        b"",
        b"{",
        b"\xff\xfe\x00garbage",
        b"[[package]]\nname =",
        b"packages:\n  - [",
        b"not a lockfile at all\n",
    ],
)
def test_a_malformed_lockfile_locks_nothing_and_never_raises(name, data):
    assert dep_locks.locked({name: data}) == []


def test_a_file_that_is_not_a_lockfile_is_ignored():
    assert dep_locks.locked({"notes/uv.lock.txt": UV_LOCK.encode()}) == []
