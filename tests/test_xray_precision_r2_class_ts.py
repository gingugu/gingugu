"""Precision round 2, cause (c): a TS class named as a value runs none of its code.

Blind sample 2 (memory d1984950), four outline by_value rows, all "may reach
sequelize-typescript.Model.save/reload at server/models/<Model>.ts:<n> via ... > <Class>":

- ``POST /notifications.unsubscribe`` (routes/api/notifications/notifications.ts:85):
  ``unsubscribe`` passes ``lock: { of: User }`` to ``findByPk`` (:50-54), a value ref to
  the class node ``User``.
- ``POST /developer.create_test_users`` (developer.ts:33): ``userInviter > Team >
  Collection``; Team's body declares ``@HasMany(() => Collection)`` (models/Team.ts:564).
- ``POST /authorize`` (routes/oauth/index.ts:50) ``... > OAuthClient > User``
  (``@BelongsTo(() => User)``, models/oauth/OAuthClient.ts:172).
- ``POST /documents.list`` (documents.ts:174) ``authorizeFilterFields > User``.

Mechanism, measured on outline's graph: the sinks at User.ts:522/533 sit in class
FIELD arrow functions (``updateActiveAt = (ctx) => {...; return this.save(...)}``).
TS anonymous functions open no scope, so their calls land on the class node itself
(``("server/models/User.ts", "User")`` holds both ``Model.save`` sinks). Any edge into
the class node - a value ref, a decorator's ``() => Collection``, or ``new User()`` -
then reaches every field arrow's sinks, and the class node's own decorator refs chain on
to other model classes.

Rules pinned:

1. A class-field arrow function (or function expression) is its own definition,
   ``Class.field``, a member like a method: ``u.touchArrow()`` on a typed instance calls
   it, and naming or constructing the class does not.
2. A class reached through a value edge (an argument, an object literal, a decorator
   arrow returning it) reaches nothing of its own.
"""

from __future__ import annotations

import pytest

from tests.test_xray_value_flow_ts_go import (
    _by_route,
    env,  # noqa: F401  (fixture)
)

EXEC = "child_process.exec"

FILES = {
    "package.json": (
        '{"name": "x", "dependencies": {"@koa/router": "1", "sequelize-typescript": "2"}}\n'
    ),
    "src/models/Collection.ts": (
        "import { Model, Table } from 'sequelize-typescript';\n"
        "import { exec } from 'child_process';\n"
        "@Table\nexport default class Collection extends Model {\n"
        "  reloadAll() { exec('reload'); }\n"
        "  reloadArrow = () => { exec('reloadArrow'); };\n"
        "}\n"
    ),
    "src/models/Team.ts": (
        "import { Model, Table, HasMany } from 'sequelize-typescript';\n"
        "import Collection from './Collection';\n"
        "@Table\nexport default class Team extends Model {\n"
        "  @HasMany(() => Collection)\n  collections: Collection[];\n"
        "}\n"
    ),
    "src/models/User.ts": (
        "import { Model, Table } from 'sequelize-typescript';\n"
        "import { exec } from 'child_process';\n"
        "@Table\nexport default class User extends Model {\n"
        "  touch() { exec('touch'); }\n"
        "  touchArrow = () => { exec('arrow'); };\n"
        "  static boom() { exec('boom'); }\n"
        "}\n"
    ),
    "src/routes.ts": (
        "import Router from '@koa/router';\n"
        "import User from './models/User';\n"
        "import Team from './models/Team';\n"
        "const router = new Router();\n"
        "const find = async (id: string) => {\n"
        "  return User.findByPk(id, { lock: { of: User } });\n"
        "};\n"
        "router.post('/lock', async (ctx: any) => { await find(ctx.id); });\n"
        "const withTeams = async () => {\n"
        "  return User.findAll({ include: [Team] });\n"
        "};\n"
        "router.post('/team', async (ctx: any) => { await withTeams(); });\n"
        "router.post('/new', async (ctx: any) => { const u = new User(); return u; });\n"
        "router.post('/arrow', async (ctx: any) => { const u = new User(); u.touchArrow(); });\n"
        "router.post('/touch', async (ctx: any) => { const u = new User(); u.touch(); });\n"
        "router.post('/boom', async (ctx: any) => { User.boom(); });\n"
        "export default router;\n"
    ),
}


@pytest.fixture
def routes(tmp_path, env):  # noqa: F811
    return _by_route(tmp_path, FILES)


def _execs(entry) -> list[tuple[str, tuple]]:
    return [(r["symbol"], tuple(r["via"])) for r in entry["reach"] if r["sink"] == EXEC]


def test_a_class_in_an_options_object_reaches_none_of_its_code(routes):
    """outline notifications.ts:50-54 ``lock: { of: User }``."""
    assert _execs(routes["/lock"]) == [], routes["/lock"]["reach"]


def test_a_decorator_arrow_naming_a_model_does_not_chain_to_it(routes):
    """outline Team.ts:564 ``@HasMany(() => Collection)``, developer.ts:33."""
    assert _execs(routes["/team"]) == [], routes["/team"]["reach"]


def test_constructing_a_class_does_not_run_its_field_arrows(routes):
    assert _execs(routes["/new"]) == [], routes["/new"]["reach"]


def test_a_field_arrow_is_a_member_called_through_a_typed_instance(routes):
    assert _execs(routes["/arrow"]) == [("User.touchArrow", ("User.touchArrow",))], routes[
        "/arrow"
    ]["reach"]


def test_guard_an_instance_method_call_still_reaches(routes):
    assert ("User.touch", ("User.touch",)) in _execs(routes["/touch"]), routes["/touch"]["reach"]


def test_guard_a_static_method_call_still_reaches(routes):
    assert _execs(routes["/boom"]) == [("User.boom", ("User.boom",))], routes["/boom"]["reach"]
