"""Precision round 2, final-sample follow-up (main-thread spec).

Rule 7 (a public TS method in a private app with repo-only bases is dead) labelled
framework hooks dead: outline ``UserAuthentication.setValidated`` (@BeforeCreate,
server/models/UserAuthentication.ts:67), ``updateValidated`` (@BeforeUpdate, :72),
``UserMembership.publishAddUserEventAfterUpdate`` (@AfterUpdate, :334),
``Collection.deleteDocuments`` (@BeforeDestroy, :445) - Sequelize calls them on every
save. And paperless-ngx ``AppFrameComponent.onWindowResize`` (@HostListener, src-ui
app-frame.component.ts:414) read "tests only" though Angular calls it on resize.

Rule: a decorated TS method is called by its framework: never "dead" and never "tests
only"; with no in-repo caller it is "maybe external". Guard: an undecorated method in
the same private app is still dead.
"""

from __future__ import annotations

import pytest

from gingugu.xray import unused_tool
from tests.test_xray_edit_hook import _repo


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_path / "x.db"))


FILES = {
    "app/package.json": '{"name": "app", "private": true}\n',
    "app/models/Base.ts": "export abstract class Base { id = 0; }\n",
    "app/models/User.ts": (
        "import { Base } from './Base';\n"
        "const BeforeCreate = (t: any, k: string) => {};\n"
        "const HostListener = (e: string) => (t: any, k: string) => {};\n"
        "export class User extends Base {\n"
        "  @BeforeCreate\n"
        "  static setValidated(model: User) { return model; }\n"
        "  @HostListener('window:resize')\n"
        "  onResize() { return 1; }\n"
        "  neverCalled() { return 2; }\n"
        "}\n"
    ),
    "app/main.ts": "import { User } from './models/User';\nconsole.log(new User());\n",
    "app/models/User.test.ts": (
        "import { User } from './User';\n" "test('r', () => { new User().onResize(); });\n"
    ),
}


def test_a_decorated_ts_method_is_never_dead_or_tests_only(env, tmp_path):
    out = unused_tool.answer(str(_repo(tmp_path, FILES)), None, 200)
    rows = {r["symbol"]: r["label"] for r in out["unused"]}
    for sym in ("User.setValidated", "User.onResize"):
        assert rows.get(sym) in (None, "maybe external"), (sym, rows)
    assert rows.get("User.neverCalled") == "dead", rows


def test_a_decorated_method_reports_its_real_test_callers(env, tmp_path):
    """The hook rule changes the label, never the counts the row reports."""
    out = unused_tool.answer(str(_repo(tmp_path, FILES)), None, 200)
    (row,) = [r for r in out["unused"] if r["symbol"] == "User.onResize"]
    assert row["label"] == "maybe external" and row["text_refs"]["tests"] >= 1, row
