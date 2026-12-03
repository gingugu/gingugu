"""X8a: the dependency scan - what a manifest declares, and which package an import names.

Pure and checkout-free. ``declared`` reads manifest bytes keyed by repo-relative
path (``pyproject.toml``, ``requirements*.txt``, ``package.json``, ``go.mod``,
at any depth); ``import_package`` names the package one import spec belongs to,
None for the standard library, builtins and relative imports; ``match`` joins
that name to a declaration across PEP 503 spelling, a short alias table and Go
module prefixes. A malformed manifest declares nothing and never raises.

STUB: signatures only, pinned by tests/test_xray_deps_scan.py.
"""

from __future__ import annotations

from typing import NamedTuple


class Declared(NamedTuple):
    eco: str  # "python" | "npm" | "go"
    name: str  # as the manifest spells it
    spec: str  # the version constraint, "" when none
    path: str  # repo-relative manifest path
    line: int  # 1-based line of the declaration
    dev: bool = False  # a dev group, devDependencies, requirements-dev*.txt
    indirect: bool = False  # go.mod `// indirect`: transitive, never "imported nowhere"


def normalize(name: str) -> str:
    """PEP 503: lowercase, every run of ``-``, ``_`` and ``.`` becomes ``-``."""
    raise NotImplementedError


def declared(manifests: dict[str, bytes]) -> list[Declared]:
    """Every dependency the manifests declare, in file then line order."""
    raise NotImplementedError


def import_package(lang: str, spec: str) -> str | None:
    """The package an import names, or None for stdlib, builtins and relative imports."""
    raise NotImplementedError


def match(lang: str, package: str, decls: list[Declared]) -> Declared | None:
    """The declaration ``package`` (from ``import_package``) belongs to, or None."""
    raise NotImplementedError
