"""TS/JS ``this.f.m()``: a call through a class property resolves to the property's class.

Found 2026-12-18 on the held-out corpus (Flowise@9291856d1e): every enterprise
service holds its collaborators as typed properties (``private userService:
UserService`` set in the constructor) and calls ``this.userService.saveUser(...)``.
The walk already records those calls (``chains`` form "t", for unit 7's ORM
receivers) and the property types (``types`` on the class), but the linker reads
chains against the ORM catalogue only, so the repo call is never an edge. Python
resolves ``self.f.m()`` (round 12); TS must too.

Rule: ``this.f.m()`` inside class ``C`` resolves to ``T.m`` (or the method ``T``
inherits) when ``C.f`` is typed ``T`` by any of: a property declaration
(``private f: T``, ``f: T = ...``, ``f = new T()``), a constructor parameter
property (``constructor(private readonly f: T)``, the NestJS DI shape), or an
assignment ``this.f = new T(...)`` in a method of ``C`` (constructor first). Two
different types for one property: unresolved, as for a variable.
"""

from __future__ import annotations

from gingugu.xray.lang import typescript

PKG = {"package.json": '{"name": "x"}\n'}
USER = {"src/user.ts": "export class UserService {\n  saveUser(u: string) { return u; }\n}\n"}


def _edges(files: dict[str, str], path: str, qual: str) -> set[tuple[str, str]]:
    raw = {**PKG, **USER, **files}
    sym = typescript.ADAPTER.extract({k: v.encode() for k, v in raw.items()}, {}).symbols
    return {(k[2], k[3]) for k in sym.edges if (k[0], k[1]) == (path, qual)}


SAVE = ("src/user.ts", "UserService.saveUser")


def test_a_declared_property_and_its_constructor_assignment():
    src = (
        "import { UserService } from './user';\n"
        "export class AccountService {\n"
        "  private userService: UserService;\n"
        "  constructor() { this.userService = new UserService(); }\n"
        "  reset() { return this.userService.saveUser('a'); }\n"
        "}\n"
    )
    assert SAVE in _edges({"src/account.ts": src}, "src/account.ts", "AccountService.reset")


def test_a_constructor_parameter_property():
    src = (
        "import { UserService } from './user';\n"
        "export class AccountService {\n"
        "  constructor(private readonly users: UserService) {}\n"
        "  reset() { return this.users.saveUser('a'); }\n"
        "}\n"
    )
    assert SAVE in _edges({"src/account.ts": src}, "src/account.ts", "AccountService.reset")


def test_an_initialised_property_and_an_undeclared_constructor_assignment():
    src = (
        "import { UserService } from './user';\n"
        "export class A {\n"
        "  svc = new UserService();\n"
        "  go() { return this.svc.saveUser('a'); }\n"
        "}\n"
        "export class B {\n"
        "  constructor() { this.svc = new UserService(); }\n"
        "  go() { return this.svc.saveUser('b'); }\n"
        "}\n"
    )
    files = {"src/ab.ts": src}
    assert SAVE in _edges(files, "src/ab.ts", "A.go")
    assert SAVE in _edges(files, "src/ab.ts", "B.go")


def test_an_inherited_method_through_a_property():
    files = {
        "src/base.ts": "export class Base {\n  saveUser(u: string) { return u; }\n}\n",
        "src/sub.ts": "import { Base } from './base';\nexport class Sub extends Base {}\n",
        "src/a.ts": (
            "import { Sub } from './sub';\n"
            "export class A {\n  constructor(private s: Sub) {}\n"
            "  go() { return this.s.saveUser('a'); }\n}\n"
        ),
    }
    assert ("src/base.ts", "Base.saveUser") in _edges(files, "src/a.ts", "A.go")


def test_guards_untyped_conflicting_or_external_properties_add_no_edge():
    src = (
        "import { UserService } from './user';\n"
        "import { Other } from 'some-lib';\n"
        "export class A {\n"
        "  private loose;\n"
        "  private ext: Other;\n"
        "  constructor(x: unknown) {\n"
        "    this.loose = x;\n"
        "    this.twice = new UserService();\n"
        "    this.twice = new Other();\n"
        "  }\n"
        "  go() {\n"
        "    this.loose.saveUser('a');\n"
        "    this.ext.saveUser('a');\n"
        "    this.twice.saveUser('a');\n"
        "  }\n"
        "}\n"
    )
    assert SAVE not in _edges({"src/a.ts": src}, "src/a.ts", "A.go")
