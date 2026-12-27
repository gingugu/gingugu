"""Interface dispatch: a call on a repo interface reaches the repo types that implement it.

Found 2026-12-18 on the held-out corpus (memos@ffa686698b): 206 of 217 zero-reach
entries reach no DB code at all. Its gRPC gateways call a generated
``UserServiceServer`` interface whose implementation is the repo's ``APIV1Service``,
which calls ``Store``, which holds its ``driver Driver`` - a repo interface
implemented by ``store/db/{sqlite,mysql,postgres}``, where database/sql runs. Every
hop through an interface is unresolved today (go_symbols.py docstring: "an
interface method ... stay unresolved").

Rule (class-hierarchy analysis; Go, TS/JS, Python):
- A call ``x.m()`` whose receiver is typed as a REPO interface ``I`` (Go
  ``type I interface``; TS ``interface I`` or an ``abstract class``; Python an
  ``abc.ABC`` / ``typing.Protocol`` class) links to ``T.m`` for every repo type
  ``T`` implementing ``I``: Go by method set (every method of ``I``, by name, on
  ``T`` or ``*T``); TS by ``implements I`` / ``extends I``; Python by subclassing
  ``I`` (a Protocol: by defining every method ``I`` declares).
- Those links are kept apart from call edges (``Symbols.virtual``) and every path
  through one is labelled: ``Reach.by_interface``, the tool row's
  ``"by_interface": true`` (only when true) and ", by interface" in the text.
- At most ``MAX_IMPLEMENTERS`` (16) per call; past it none are linked and the call
  is listed in ``Symbols.capped`` (reported, never silently cut).
- An interface with no repo implementer (a library's, like gitea's xorm-backed
  ``Engine``) links nothing; the caveat says so.
"""

from __future__ import annotations

from gingugu.xray import surface
from gingugu.xray.lang import golang, python, typescript

GOMOD = {"go.mod": b"module example.com/m\n\ngo 1.22\n"}


def _go(files):
    return golang.ADAPTER.extract({k: v.encode() for k, v in files.items()}, GOMOD).symbols


def _ts(files):
    raw = {"package.json": '{"name": "x"}\n', **files}
    return typescript.ADAPTER.extract({k: v.encode() for k, v in raw.items()}, {}).symbols


def _py(files):
    return python.ADAPTER.extract({k: v.encode() for k, v in files.items()}, {}).symbols


def _virtual(sym, path, qual):
    return {(k[2], k[3]) for k in sym.virtual if (k[0], k[1]) == (path, qual)}


GO_STORE = {
    "store/driver.go": (
        "package store\n\ntype Driver interface {\n\tGetUser(id int) string\n\tClose() error\n}\n"
    ),
    "store/store.go": (
        "package store\n\ntype Store struct {\n\tdriver Driver\n}\n\n"
        "func (s *Store) GetUser(id int) string {\n\treturn s.driver.GetUser(id)\n}\n"
    ),
    "store/sqlite/db.go": (
        'package sqlite\n\nimport "os"\n\ntype DB struct{}\n\n'
        'func (d *DB) GetUser(id int) string {\n\tos.Remove("x")\n\treturn ""\n}\n\n'
        "func (d *DB) Close() error {\n\treturn nil\n}\n"
    ),
    "store/mysql/db.go": (
        "package mysql\n\ntype DB struct{}\n\n"
        'func (d DB) GetUser(id int) string {\n\treturn ""\n}\n\n'
        "func (d DB) Close() error {\n\treturn nil\n}\n"
    ),
    "other/cache.go": (  # same method name, but not the whole method set: not a Driver
        "package other\n\ntype Cache struct{}\n\n"
        'func (c *Cache) GetUser(id int) string {\n\treturn ""\n}\n'
    ),
}


def test_go_a_struct_field_typed_as_a_repo_interface_reaches_every_implementer():
    v = _virtual(_go(GO_STORE), "store/store.go", "Store.GetUser")
    assert v == {("store/sqlite/db.go", "DB.GetUser"), ("store/mysql/db.go", "DB.GetUser")}


def test_go_reach_through_an_interface_is_labelled():
    files = {
        **GO_STORE,
        "cmd/main.go": (
            'package main\n\nimport "example.com/m/store"\n\n'
            "func main() {\n\tvar s store.Store\n\ts.GetUser(1)\n}\n"
        ),
    }
    data = surface.build(_go(files))
    rows = {e.handler: found for e, found in data["entries"] if e.path == "cmd/main.go"}
    (hit,) = [r for r in rows["main"] if r.sink == "os.Remove"]
    assert hit.by_interface is True and hit.via[-1] == "DB.GetUser"


def test_ts_implements_and_abstract_extends():
    files = {
        "src/repo.ts": (
            "export interface Repo { save(x: string): void }\n"
            "export abstract class Base { abstract load(id: string): string }\n"
        ),
        "src/pg.ts": (
            "import { Repo, Base } from './repo';\n"
            "export class PgRepo implements Repo { save(x: string) { return; } }\n"
            "export class PgBase extends Base { load(id: string) { return id; } }\n"
        ),
        "src/svc.ts": (
            "import { Repo, Base } from './repo';\n"
            "export function go(r: Repo, b: Base) { r.save('x'); b.load('1'); }\n"
        ),
    }
    v = _virtual(_ts(files), "src/svc.ts", "go")
    assert v == {("src/pg.ts", "PgRepo.save"), ("src/pg.ts", "PgBase.load")}


def test_python_abc_and_protocol():
    files = {
        "app/__init__.py": "",
        "app/ports.py": (
            "import abc\nfrom typing import Protocol\n"
            "class Repo(abc.ABC):\n    @abc.abstractmethod\n    def save(self, x): ...\n"
            "class Sender(Protocol):\n    def send(self, m): ...\n"
        ),
        "app/impl.py": (
            "from app.ports import Repo\n"
            "class SqlRepo(Repo):\n    def save(self, x):\n        return x\n"
            "class Mailer:\n    def send(self, m):\n        return m\n"
        ),
        "app/svc.py": (
            "from app.ports import Repo, Sender\n"
            "def go(r: Repo, s: Sender):\n    r.save(1)\n    s.send('m')\n"
        ),
    }
    v = _virtual(_py(files), "app/svc.py", "go")
    assert v == {("app/impl.py", "SqlRepo.save"), ("app/impl.py", "Mailer.send")}


def test_fan_out_past_the_cap_links_nothing_and_is_reported():
    impls = "".join(f"type T{i} struct{{}}\n\nfunc (t *T{i}) Do() {{}}\n\n" for i in range(17))
    files = {
        "p/p.go": (
            "package p\n\ntype Doer interface {\n\tDo()\n}\n\n"
            + impls
            + "func Run(d Doer) {\n\td.Do()\n}\n"
        )
    }
    sym = _go(files)
    assert _virtual(sym, "p/p.go", "Run") == set()
    assert ("p/p.go", "Run", "Do") in {tuple(c[:3]) for c in sym.capped}


def test_guards_no_repo_implementer_or_a_plain_call_is_not_by_interface():
    files = {
        "p/p.go": (
            'package p\n\nimport "io"\n\ntype Engine interface {\n\tExec(q string) error\n}\n\n'
            'type Svc struct{}\n\nfunc (s *Svc) Name() string {\n\treturn ""\n}\n\n'
            'func Run(e Engine, r io.Reader, s *Svc) {\n\te.Exec("x")\n\ts.Name()\n}\n'
        )
    }
    sym = _go(files)
    assert _virtual(sym, "p/p.go", "Run") == set()
    assert ("p/p.go", "Run", "p/p.go", "Svc.Name") in sym.edges  # a call edge, not virtual


def test_ts_an_inherited_concrete_method_resolves_through_the_base():
    """Not dispatch: a concrete method a subclass inherits. ``new Sub().helper()``
    and ``s.helper()`` on ``s: Sub`` are plain call edges to ``Base.helper``, as
    Python's MRO already gives (found by T4, 2026-12-18). A method the subclass
    overrides wins over the base's."""
    files = {
        "src/base.ts": (
            "export class Base {\n" "  helper() { return 1; }\n" "  both() { return 2; }\n" "}\n"
        ),
        "src/sub.ts": (
            "import { Base } from './base';\n"
            "export class Sub extends Base { both() { return 3; } }\n"
        ),
        "src/use.ts": (
            "import { Sub } from './sub';\n"
            "export function go(s: Sub) { s.helper(); s.both(); new Sub().helper(); }\n"
        ),
    }
    edges = set(_ts(files).edges)
    assert ("src/use.ts", "go", "src/base.ts", "Base.helper") in edges
    assert ("src/use.ts", "go", "src/sub.ts", "Sub.both") in edges
    assert ("src/use.ts", "go", "src/base.ts", "Base.both") not in edges
