"""Precision round 2, E2 step 2 (main-thread spec): a class used as a VALUE runs nothing.

E2 made class-field arrows their own members (step 1) and stopped a class node reached
through a value edge from expanding (step 2). Step 1 alone passes the class_ts specs, so
this pins step 2: what is left on a class node after step 1 is its class-body code -
static field initializers - which runs once at import, never because some code names the
class as a value (outline ``lock: { of: User }``, ``include: [Team]``).

Guards: a static method called on the class still reaches; ``new`` still constructs.
"""

from __future__ import annotations

import pytest

from tests.test_xray_value_flow_ts_go import (
    _by_route,
    env,  # noqa: F401  (fixture)
)

EXEC = "child_process.exec"

FILES = {
    "package.json": '{"name": "x", "dependencies": {"@koa/router": "1"}}\n',
    "src/Audit.ts": (
        "import { exec } from 'child_process';\n"
        "export default class Audit {\n"
        "  static boot = exec('boot');\n"
        "  static run() { exec('run'); }\n"
        "}\n"
    ),
    "src/routes.ts": (
        "import Router from '@koa/router';\n"
        "import Audit from './Audit';\n"
        "const router = new Router();\n"
        "const lock = (o: any) => o;\n"
        "router.post('/value', async (ctx: any) => { lock({ of: Audit }); });\n"
        "router.post('/run', async (ctx: any) => { Audit.run(); });\n"
        "export default router;\n"
    ),
}


@pytest.fixture
def routes(tmp_path, env):  # noqa: F811
    return _by_route(tmp_path, FILES)


def _execs(entry) -> list[str]:
    return [r["symbol"] for r in entry["reach"] if r["sink"] == EXEC]


def test_a_class_named_as_a_value_reaches_none_of_its_body(routes):
    assert _execs(routes["/value"]) == [], routes["/value"]["reach"]


def test_guard_a_static_method_called_on_the_class_still_reaches(routes):
    assert _execs(routes["/run"]), routes["/run"]["reach"]
