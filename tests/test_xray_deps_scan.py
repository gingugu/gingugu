"""X8a: the dependency scan - what a manifest declares and which package an import names.

Pure functions, no checkout: ``declared`` reads manifest bytes keyed by their
repo-relative path, ``import_package`` names the package one import spec belongs
to (None for the standard library, builtins and relative imports), and ``match``
joins that name to a declaration across the usual spelling gaps (PEP 503
normalisation, a short alias table, Go module prefixes).
"""

from __future__ import annotations

import pytest

from gingugu.xray import dep_scan

PYPROJECT = b"""[project]
name = "app"
dependencies = [
    "requests>=2.31",
    "Pillow",
    "PyYAML>=6 ; python_version >= '3.11'",
    "tree-sitter[core]>=0.26",
]

[project.optional-dependencies]
server = ["uvicorn>=0.30"]

[dependency-groups]
dev = ["pytest>=8.0", "ruff"]
"""

REQS = b"""# runtime
requests[security]>=2.0 ; python_version > '3.8'  # pinned elsewhere
-r base.txt
-e .
--index-url https://example.invalid/simple

Flask==3.0.0
"""

PACKAGE_JSON = b"""{
  "name": "ui",
  "dependencies": {"react": "^18.2.0", "@tanstack/react-virtual": "^3"},
  "devDependencies": {"vitest": "^1.0.0"},
  "peerDependencies": {"react-dom": "^18"},
  "optionalDependencies": {"fsevents": "^2"}
}
"""

GO_MOD = b"""module example.com/svc

go 1.22

require github.com/google/uuid v1.6.0

require (
\tgithub.com/gin-gonic/gin v1.9.1
\tgithub.com/stretchr/testify v1.8.4 // indirect
)
"""


def _by_name(decls):
    return {d.name: d for d in decls}


def test_pyproject_dependencies_groups_and_extras_are_declared_with_lines():
    d = _by_name(dep_scan.declared({"pyproject.toml": PYPROJECT}))
    assert set(d) == {"requests", "Pillow", "PyYAML", "tree-sitter", "uvicorn", "pytest", "ruff"}
    assert d["requests"].eco == "python" and d["requests"].path == "pyproject.toml"
    assert d["requests"].line == 4 and d["requests"].spec == ">=2.31"
    assert d["tree-sitter"].line == 7  # extras stripped from the name
    assert d["requests"].dev is False and d["uvicorn"].dev is False  # optional is not dev
    assert d["pytest"].dev is True and d["ruff"].dev is True  # dependency-groups dev


def test_requirements_files_skip_options_and_mark_dev_by_filename():
    d = _by_name(dep_scan.declared({"requirements.txt": REQS}))
    assert set(d) == {"requests", "Flask"}  # -r, -e and --index-url are not packages
    assert d["requests"].line == 2 and d["Flask"].line == 7
    assert d["Flask"].spec == "==3.0.0" and d["Flask"].dev is False
    dev = dep_scan.declared({"requirements-dev.txt": b"pytest\n"})
    assert [(x.name, x.dev) for x in dev] == [("pytest", True)]


def test_package_json_sections_and_a_nested_path():
    d = _by_name(dep_scan.declared({"ui/package.json": PACKAGE_JSON}))
    assert set(d) == {"react", "@tanstack/react-virtual", "vitest", "react-dom", "fsevents"}
    assert d["react"].eco == "npm" and d["react"].path == "ui/package.json"
    assert d["react"].line == 3
    assert d["vitest"].dev is True and d["react-dom"].dev is False


def test_go_mod_single_and_block_requires_mark_indirect():
    d = _by_name(dep_scan.declared({"go.mod": GO_MOD}))
    assert set(d) == {
        "github.com/google/uuid",
        "github.com/gin-gonic/gin",
        "github.com/stretchr/testify",
    }
    assert d["github.com/google/uuid"].line == 5 and d["github.com/google/uuid"].spec == "v1.6.0"
    assert d["github.com/gin-gonic/gin"].line == 8
    assert d["github.com/stretchr/testify"].indirect is True
    assert d["github.com/gin-gonic/gin"].indirect is False


@pytest.mark.parametrize(
    "path,data",
    [
        ("package.json", b"{not json"),
        ("pyproject.toml", b"[project\n"),
        ("package.json", b'{"dependencies": ["react"]}'),
        ("pyproject.toml", b"[project]\ndependencies = 'requests'\n"),
        ("go.mod", b"\xff\xfe garbage"),
    ],
)
def test_a_malformed_manifest_declares_nothing_and_never_raises(path, data):
    assert dep_scan.declared({path: data}) == []


@pytest.mark.parametrize(
    "lang,spec,want",
    [
        ("python", "os.path", None),
        ("python", "__future__", None),
        ("python", "PIL.Image", "PIL"),
        ("python", "yaml", "yaml"),
        ("typescript", "./util", None),
        ("typescript", "../x", None),
        ("typescript", "node:fs", None),
        ("typescript", "fs", None),
        ("typescript", "path/posix", None),
        ("typescript", "react-dom/client", "react-dom"),
        ("typescript", "@tanstack/react-virtual/core", "@tanstack/react-virtual"),
        ("typescript", "@scope", None),
        ("go", "fmt", None),
        ("go", "net/http", None),
        ("go", "github.com/gin-gonic/gin/binding", "github.com/gin-gonic/gin/binding"),
    ],
)
def test_import_package_names_the_package_or_none_for_stdlib(lang, spec, want):
    assert dep_scan.import_package(lang, spec) == want


def test_normalize_is_pep_503():
    assert dep_scan.normalize("Typing_Extensions") == "typing-extensions"
    assert dep_scan.normalize("zope.interface") == "zope-interface"
    assert dep_scan.normalize("a__-.b") == "a-b"


def test_match_joins_an_import_to_its_declaration_across_spellings():
    decls = dep_scan.declared({"pyproject.toml": PYPROJECT, "go.mod": GO_MOD})
    name = lambda d: d.name if d else None  # noqa: E731
    assert name(dep_scan.match("python", "requests", decls)) == "requests"
    assert name(dep_scan.match("python", "tree_sitter", decls)) == "tree-sitter"
    assert name(dep_scan.match("python", "PIL", decls)) == "Pillow"  # alias
    assert name(dep_scan.match("python", "yaml", decls)) == "PyYAML"  # alias
    assert dep_scan.match("python", "rich", decls) is None
    gin = dep_scan.match("go", "github.com/gin-gonic/gin/binding", decls)
    assert name(gin) == "github.com/gin-gonic/gin"  # longest module prefix
    assert dep_scan.match("go", "github.com/gin-gonic/ginx", decls) is None  # segment-wise
    # an npm import never matches a python declaration of the same name
    assert dep_scan.match("typescript", "requests", decls) is None
