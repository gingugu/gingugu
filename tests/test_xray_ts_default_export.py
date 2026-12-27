"""TS/JS: a member of a default-exported object literal resolves to its definition.

Found 2026-12-18 on the held-out corpus (Flowise@9291856d1e): every controller and
service module ends ``export default { createTool, getAllTools, ... }`` and is used
as ``import toolsController from '...'`` + ``toolsController.createTool``. 129 of
Flowise's 177 zero-reach entries had an unresolved handler for this reason alone,
and the service calls below them (``toolsService.createTool(...)``) broke the
same way.

Rule: when a module's default export is an object literal, each of its
properties is a named alias of that module: a shorthand ``{ f }`` or a pair
``{ f: g }`` (``g`` a definition or import in scope) resolves ``x.f`` / ``x.f()``
to the definition, where ``x`` is the default import. ``module.exports = { f }``
(CommonJS) is the same. A property whose value is not a name in scope
(``{ f: () => 1 }``, ``{ f: lib.g }``) is not guessed.
"""

from __future__ import annotations

from gingugu.xray.lang import typescript

PKG = {"package.json": '{"name": "x", "dependencies": {"express": "4"}}\n'}
SVC = (
    "const createTool = async (b: string) => b;\n"
    "function getTool(id: string) { return id; }\n"
    "export default { createTool, get: getTool, inline: () => 1 };\n"
)


def _sym(files: dict[str, str]):
    raw = {**PKG, **files}
    return typescript.ADAPTER.extract({k: v.encode() for k, v in raw.items()}, {}).symbols


def _edges(sym, path: str, qual: str) -> set[tuple[str, str]]:
    return {(k[2], k[3]) for k in sym.edges if (k[0], k[1]) == (path, qual)}


def test_shorthand_and_pair_members_resolve():
    sym = _sym(
        {
            "src/svc.ts": SVC,
            "src/ctl.ts": (
                "import toolsService from './svc';\n"
                "export const create = async () => toolsService.createTool('x');\n"
                "export const read = async () => toolsService.get('1');\n"
            ),
        }
    )
    assert ("src/svc.ts", "createTool") in _edges(sym, "src/ctl.ts", "create")
    assert ("src/svc.ts", "getTool") in _edges(sym, "src/ctl.ts", "read")


def test_commonjs_module_exports_object():
    sym = _sym(
        {
            "src/svc.js": (
                "function createTool(b) { return b; }\nmodule.exports = { createTool };\n"
            ),
            "src/ctl.js": (
                "const svc = require('./svc');\n"
                "function create() { return svc.createTool('x'); }\n"
                "module.exports = { create };\n"
            ),
        }
    )
    assert ("src/svc.js", "createTool") in _edges(sym, "src/ctl.js", "create")


def test_a_route_handler_through_a_default_export_object_resolves():
    sym = _sym(
        {
            "src/controllers/tools.ts": (
                "import { exec } from 'child_process';\n"
                "const createTool = async (req: unknown, res: unknown) => { exec('ls'); };\n"
                "export default { createTool };\n"
            ),
            "src/routes/tools.ts": (
                "import express from 'express';\n"
                "import toolsController from '../controllers/tools';\n"
                "const router = express.Router();\n"
                "router.post('/', toolsController.createTool);\n"
                "export default router;\n"
            ),
        }
    )
    (entry,) = [e for e in sym.entries if e.path == "src/routes/tools.ts"]
    assert entry.nodes == (("src/controllers/tools.ts", "createTool"),)


def test_guards_inline_and_external_members_are_not_guessed():
    sym = _sym(
        {
            "src/svc.ts": SVC,
            "src/ext.ts": "import lib from 'lib';\nexport default { run: lib.run };\n",
            "src/ctl.ts": (
                "import s from './svc';\n"
                "import e from './ext';\n"
                "export const a = () => s.inline();\n"
                "export const b = () => e.run();\n"
                "export const c = () => s.missing();\n"
            ),
        }
    )
    for q in ("a", "b", "c"):
        assert not {t for t in _edges(sym, "src/ctl.ts", q) if t[0].startswith("src/")}, q
