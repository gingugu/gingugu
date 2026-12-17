"""TypeScript and JavaScript: parsed with tree-sitter, resolved by path.

Edges come from static ``import``/``export ... from``/``require`` (``module``),
``import type`` (``type_checking``) and ``import()`` (``lazy``). Specifiers resolve
relative to the file, through the nearest tsconfig/jsconfig (``paths``,
``baseUrl``, ``extends``) and through in-repo workspace packages named by a
``package.json``. Entries are package.json ``main``/``module``/``bin``/``exports``
and ``index.html`` script tags. Configs are data: nothing is run, nothing is read.

The same parse also walks each file into symbol records (``ts_symbols_walk``), linked
into a call graph by ``ts_symbols``.
"""

from __future__ import annotations

import re
from pathlib import PurePosixPath

from ..model import Edge, FileInfo, LangResult
from . import ts_symbols, ts_symbols_walk
from .symbols_guard import contained
from .ts_config import Manifests
from .ts_parse import LAZY, MODULE, TYPE, parse_tree, scan
from .ts_paths import ASSET_EXTS, MAX_SPEC, asset_ext, is_relative, strip_query
from .ts_resolve import Resolver

TS_EXTENSIONS = (".ts", ".tsx", ".mts", ".cts")
JS_EXTENSIONS = (".js", ".jsx", ".mjs", ".cjs")

_STRENGTH = {TYPE: 1, LAZY: 2, MODULE: 3}
_TEST_FILE = re.compile(r"\.(test|spec)\.[cm]?[jt]sx?$")
_TEST_DIRS = ("__tests__", "tests", "test")


_TOOL_CONFIG = re.compile(r"^[^.].*\.config\.(?:js|cjs|mjs|ts|cts|mts)$")


def _loaded_by_tool(rel: str) -> bool:
    """A ``<name>.config.<js|ts...>`` file or a ``.d.ts``: a tool or the compiler
    loads it, nothing imports it."""
    base = rel.rsplit("/", 1)[-1]
    return base.endswith(".d.ts") or _TOOL_CONFIG.match(base) is not None


def is_test(path: str) -> bool:
    p = PurePosixPath(path)
    return any(part in _TEST_DIRS for part in p.parts[:-1]) or bool(_TEST_FILE.search(p.name))


class TypeScriptAdapter:
    name = "typescript"
    extensions = TS_EXTENSIONS + JS_EXTENSIONS
    manifests = ("tsconfig*.json", "jsconfig*.json", "package.json", "index.html")

    def parse(self, rel: str, data: bytes) -> dict:
        """Specifiers and counts from the bytes; ``rel`` only picks the grammar by extension."""
        tree = parse_tree(rel, data)
        imports = scan(tree)
        return {
            "specs": [[spec, kind] for spec, kind in imports.specs],
            "dyn": imports.dynamic,
            "err": imports.has_error,
            "sym": ts_symbols_walk.walk(tree),
        }

    @staticmethod
    def valid(raw: object) -> bool:
        """Whether ``raw`` has exactly the shape ``parse`` returns (a cache is untrusted)."""
        return (
            isinstance(raw, dict)
            and set(raw) == {"specs", "dyn", "err", "sym"}
            and ts_symbols_walk.valid(raw["sym"])
            and isinstance(raw["err"], bool)
            and isinstance(raw["dyn"], int)
            and not isinstance(raw["dyn"], bool)
            and raw["dyn"] >= 0
            and isinstance(raw["specs"], list)
            and all(
                isinstance(s, list)
                and len(s) == 2
                and isinstance(s[0], str)
                and isinstance(s[1], str)  # before ``in``: a list there is unhashable
                and s[1] in _STRENGTH
                for s in raw["specs"]
            )
        )

    def extract(self, sources: dict[str, bytes], manifests: dict[str, bytes]) -> LangResult:
        return self.link({rel: self.parse(rel, data) for rel, data in sources.items()}, manifests)

    def link(self, raws: dict[str, dict], manifests: dict[str, bytes]) -> LangResult:
        out = LangResult()
        mf = Manifests(manifests, out.skipped)
        resolver = Resolver(raws, mf)
        entries = mf.entries(raws)
        for rel, raw in raws.items():
            lang = "typescript" if rel.endswith(TS_EXTENSIONS) else "javascript"
            out.files.append(
                FileInfo(rel, is_test(rel), rel in entries or _loaded_by_tool(rel), lang)
            )
            if raw["err"]:
                out.parse_errors.append(rel)
            out.dynamic += raw["dyn"]
            found: dict[str, tuple[str, bool]] = {}
            for spec, kind in raw["specs"]:
                self._resolve(rel, spec, kind, resolver, out, found)
            out.edges.extend(Edge(rel, dst, k, c) for dst, (k, c) in found.items())
        syms = {rel: raw["sym"] for rel, raw in raws.items()}
        out.symbols = contained(self.name, ts_symbols.link, syms, resolver)
        return out

    @staticmethod
    def _resolve(rel, spec, kind, resolver, out, found) -> None:
        spec = strip_query(spec)
        if not spec:
            return
        if len(spec) > MAX_SPEC:  # no real module name is this long; never resolved
            out.external += 1
            return
        certain = True
        if is_relative(spec):
            dst = resolver.relative(rel, spec)
            if dst is None:
                if not asset_ext(spec):
                    out.unresolved += 1
                return
        else:
            if asset_ext(spec) in ASSET_EXTS:
                return
            hit = resolver.bare(rel, spec)
            if hit is None:
                out.external += 1
                return
            dst, certain = hit
        if dst == rel:
            return
        old = found.get(dst)
        if old is None or _STRENGTH[kind] > _STRENGTH[old[0]]:
            found[dst] = (kind, certain)


ADAPTER = TypeScriptAdapter()
