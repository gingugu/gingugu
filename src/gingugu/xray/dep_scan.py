"""X8a: the dependency scan - what a manifest declares, and which package an import names.

Pure and checkout-free. ``declared`` reads manifest bytes keyed by repo-relative
path (``pyproject.toml``, ``requirements*.txt``, ``package.json``, ``go.mod``,
at any depth); ``import_package`` names the package one import spec belongs to,
None for the standard library, builtins and relative imports; ``match`` joins
that name to a declaration across PEP 503 spelling, a short alias table and Go
module prefixes. A malformed manifest declares nothing and never raises.
"""

from __future__ import annotations

import fnmatch
import re
import sys
from typing import NamedTuple

from . import dep_manifests as mf


class Declared(NamedTuple):
    eco: str  # "python" | "npm" | "go"
    name: str  # as the manifest spells it
    spec: str  # the version constraint, "" when none
    path: str  # repo-relative manifest path
    line: int  # 1-based line of the declaration
    dev: bool = False  # a dev group, devDependencies, requirements-dev*.txt
    indirect: bool = False  # go.mod `// indirect`: transitive, never "imported nowhere"
    build: bool = False  # [build-system].requires: never a one-sided finding


MANIFESTS = ("pyproject.toml", "requirements*.txt", "package.json", "go.mod")

# import name -> normalized distribution name, where the two differ
ALIASES = {
    "pil": "pillow",
    "yaml": "pyyaml",
    "cv2": "opencv-python",
    "sklearn": "scikit-learn",
    "bs4": "beautifulsoup4",
    "dateutil": "python-dateutil",
    "dotenv": "python-dotenv",
    "attr": "attrs",
    "jwt": "pyjwt",
    "serial": "pyserial",
    "git": "gitpython",
    "magic": "python-magic",
    "openssl": "pyopenssl",
    "crypto": "pycryptodome",
    "skimage": "scikit-image",
    "mysqldb": "mysqlclient",
    "psycopg2": "psycopg2-binary",
    "slugify": "python-slugify",
    "multipart": "python-multipart",
}

NODE_BUILTINS = frozenset(
    "assert async_hooks buffer child_process cluster console constants crypto dgram "
    "diagnostics_channel dns domain events fs http http2 https inspector module net os "
    "path perf_hooks process punycode querystring readline repl stream string_decoder "
    "sys timers tls trace_events tty url util v8 vm wasi worker_threads zlib".split()
)


def normalize(name: str) -> str:
    """PEP 503: lowercase, every run of ``-``, ``_`` and ``.`` becomes ``-``."""
    return re.sub(r"[-_.]+", "-", name).lower()


def _parse(path: str, data: bytes) -> tuple[str, list[mf.Entry]]:
    base = path.rsplit("/", 1)[-1]
    try:
        text = data.decode("utf-8")
        if base == "pyproject.toml":
            return "python", mf.pyproject(text)
        if fnmatch.fnmatchcase(base, "requirements*.txt"):
            return "python", mf.requirements(text, base)
        if base == "package.json":
            return "npm", mf.package_json(text)
        if base == "go.mod":
            return "go", mf.go_mod(text)
    except Exception:  # noqa: BLE001 - a hostile manifest declares nothing, never raises
        pass
    return "", []


MAX_NAME = 214  # npm's own cap; PyPI and Go names in a manifest fit it too
_NAME_OK = re.compile(r"[A-Za-z0-9._@/+~!-]+")


def valid_name(name: object) -> bool:
    """A package name as a manifest or an import may spell one. Anything else is
    dropped: the name is rendered into the agent's context, and a manifest key of
    prose would be an instruction there."""
    return isinstance(name, str) and 0 < len(name) <= MAX_NAME and bool(_NAME_OK.fullmatch(name))


def declared(manifests: dict[str, bytes]) -> list[Declared]:
    """Every dependency the manifests declare, in file then line order; a name that
    does not look like a package name is dropped (``valid_name``)."""
    out: list[Declared] = []
    for path in sorted(manifests):
        eco, entries = _parse(path, manifests[path])
        entries = [e for e in entries if valid_name(e.name)]
        out += [
            Declared(eco, e.name, e.spec, path, e.line, e.dev, e.indirect, e.build) for e in entries
        ]
    return out


def eco_of(lang: str) -> str:
    return {"python": "python", "go": "go"}.get(lang, "npm")


def import_package(lang: str, spec: str) -> str | None:
    """The package an import names, or None for stdlib, builtins and relative imports."""
    if not spec:
        return None
    if lang == "python":
        top = spec.split(".", 1)[0]
        if not top or top in sys.stdlib_module_names or top in sys.builtin_module_names:
            return None
        return top
    if lang == "go":
        return spec if "." in spec.split("/", 1)[0] else None
    if spec.startswith((".", "/", "~", "#", "@/", "node:", "data:", "http:", "https:")):
        return None
    parts = spec.split("/")
    if spec.startswith("@"):
        return "/".join(parts[:2]) if len(parts) >= 2 and parts[1] else None
    return None if parts[0] in NODE_BUILTINS else parts[0]


def match(lang: str, package: str, decls: list[Declared]) -> Declared | None:
    """The declaration ``package`` (from ``import_package``) belongs to, or None."""
    eco = eco_of(lang)
    mine = [d for d in decls if d.eco == eco]
    if eco == "python":
        want = normalize(package)
        want = ALIASES.get(want, want)
        return next((d for d in mine if normalize(d.name) == want), None)
    if eco == "npm":
        return next((d for d in mine if d.name == package), None)
    hits = [d for d in mine if package == d.name or package.startswith(d.name + "/")]
    return max(hits, key=lambda d: len(d.name), default=None)
