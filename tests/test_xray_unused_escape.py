"""``unused``: a class whose value escapes to external code is 'maybe external'.

Found on gingugu (2026-12-18, memory 40cd3b69): ``BoardBus.subscribe`` was labelled
"tests only". Nothing in the repo calls it, and tests do, but ``server.py`` hands
the ``BoardBus()`` instance to the MCP SDK (``MCPServer(subscriptions=bus)``) and
the SDK calls ``subscribe``. ``_label`` decided "tests only" before it looked at
anything else, and "maybe external" was a name rule only (a public method with no
reference at all).

Rule (all languages X-ray reads): a class (TS/JS class, Go named type) **escapes**
when its value or an instance of it reaches an external callee - passed as an
argument (positional or keyword), or inside a dict/object/list literal that is
an argument, or as the receiver's value assigned to a variable that is then
passed. "External" is what the linker already calls external: a package outside
the repo, or the standard library. A public method (Python: no leading ``_``;
Go: exported; TS/JS: not ``#private`` and not ``private``) of an escaping class
is "maybe external" even when tests reference it, and its row carries
``"escapes_at": "<path>:<line>"`` (the first such call). Private methods of an
escaping class are judged as before (a library calls the hooks, not your
helpers). Passing it to code in this repo is not an escape. The name-only
fallback (a public method with no reference at all -> "maybe external") stays.
"""

from __future__ import annotations

import pytest

from gingugu.xray import unused_tool
from tests.test_xray_edit_hook import _repo


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_path / "x.db"))


def _rows(tmp_path, files) -> dict[str, dict]:
    out = unused_tool.answer(str(_repo(tmp_path, files)), None, 200)
    return {r["symbol"]: r for r in out["unused"]}


PY = {
    "app/__init__.py": "",
    "app/bus.py": (
        "class Bus:\n"
        "    def subscribe(self, fn):\n        pass\n"
        "    def _drain(self):\n        pass\n"
        "class Store:\n"
        "    def grant_named(self, n):\n        pass\n"
        "class Plugin:\n"
        "    def run(self):\n        pass\n"
        "class Kept:\n"
        "    def touch(self):\n        pass\n"
    ),
    "app/server.py": (
        "from mcp.server import MCPServer\n"  # 1
        "from somelib import register_plugin\n"  # 2
        "from app.bus import Bus, Kept, Plugin, Store\n"  # 3
        "from app.local import keep\n"  # 4
        "def build():\n"  # 5
        "    bus = Bus()\n"  # 6
        "    Store()\n"  # 7
        "    register_plugin(Plugin)\n"  # 8
        "    keep(Kept())\n"  # 9
        "    return MCPServer('x', subscriptions=bus)\n"  # 10
        "if __name__ == '__main__':\n    build()\n"
    ),
    "app/local.py": "def keep(x):\n    return x\n",
    "tests/test_bus.py": (
        "from app.bus import Bus, Kept, Plugin, Store\n"
        "def test_x():\n"
        "    Bus().subscribe(None)\n    Store().grant_named('a')\n"
        "    Plugin().run()\n    Kept().touch()\n"
    ),
}


def test_an_instance_passed_to_an_external_call_escapes(tmp_path, env):
    rows = _rows(tmp_path, PY)
    assert rows["Bus.subscribe"]["label"] == "maybe external"
    assert rows["Bus.subscribe"]["escapes_at"] == "app/server.py:10"


def test_a_class_value_passed_to_an_external_call_escapes(tmp_path, env):
    rows = _rows(tmp_path, PY)
    assert rows["Plugin.run"]["label"] == "maybe external"
    assert rows["Plugin.run"]["escapes_at"] == "app/server.py:8"


def test_what_does_not_escape_keeps_its_label(tmp_path, env):
    rows = _rows(tmp_path, PY)
    assert rows["Store.grant_named"]["label"] == "tests only"
    assert "escapes_at" not in rows["Store.grant_named"]
    assert rows["Kept.touch"]["label"] == "tests only"  # passed to repo code: no escape
    assert rows["Bus._drain"]["label"] == "dead"  # a private helper of an escaping class


TS = {
    "package.json": '{"name": "x", "dependencies": {"@modelcontextprotocol/sdk": "1"}}\n',
    "src/bus.ts": (
        "export class Bus {\n"
        "  subscribe(fn: unknown) {}\n"
        "  private drain() {}\n"
        "}\n"
        "export class Store {\n  grantNamed(n: string) {}\n}\n"
    ),
    "src/server.ts": (
        "import { McpServer } from '@modelcontextprotocol/sdk';\n"  # 1
        "import { Bus, Store } from './bus';\n"  # 2
        "export function build() {\n"  # 3
        "  const bus = new Bus();\n"  # 4
        "  new Store();\n"  # 5
        "  return new McpServer({ subscriptions: bus });\n"  # 6
        "}\n"
    ),
    "src/bus.test.ts": (
        "import { Bus, Store } from './bus';\n"
        "new Bus().subscribe(null);\nnew Store().grantNamed('a');\n"
    ),
}


def test_typescript_an_instance_inside_an_object_argument_escapes(tmp_path, env):
    rows = _rows(tmp_path, TS)
    assert rows["Bus.subscribe"]["label"] == "maybe external"
    assert rows["Bus.subscribe"]["escapes_at"] == "src/server.ts:6"
    assert rows["Store.grantNamed"]["label"] == "tests only"


GO = {
    "go.mod": "module example.com/x\n\ngo 1.22\n",
    "srv/srv.go": (
        "package srv\n"  # 1
        "\n"  # 2
        'import "net/http"\n'  # 3
        "\n"  # 4
        "type Handler struct{}\n"  # 5
        "\n"  # 6
        "func (h *Handler) ServeHTTP(w http.ResponseWriter, r *http.Request) {}\n"  # 7
        "\n"  # 8
        "type Store struct{}\n"  # 9
        "\n"  # 10
        "func (s *Store) Grant() {}\n"  # 11
        "\n"  # 12
        "func Run() {\n"  # 13
        '    http.Handle("/", &Handler{})\n'  # 14
        "    _ = &Store{}\n"  # 15
        "}\n"
    ),
    "srv/srv_test.go": (
        "package srv\n\n"
        'import "testing"\n\n'
        "func TestX(t *testing.T) {\n"
        "    (&Handler{}).ServeHTTP(nil, nil)\n    (&Store{}).Grant()\n}\n"
    ),
}


def test_go_a_value_passed_to_a_stdlib_call_escapes(tmp_path, env):
    rows = _rows(tmp_path, GO)
    assert rows["Handler.ServeHTTP"]["label"] == "maybe external"
    assert rows["Handler.ServeHTTP"]["escapes_at"] == "srv/srv.go:14"
    assert rows["Store.Grant"]["label"] == "tests only"


INLINE = {
    "app/__init__.py": "",
    "app/plug.py": (
        "class Widget:\n    def render(self):\n        pass\n"
        "class Shown:\n    def show(self):\n        pass\n"
        "class Kept:\n    def touch(self):\n        pass\n"
    ),
    "app/main.py": (
        "from somelib import register\n"  # 1
        "from app.plug import Kept, Shown, Widget\n"  # 2
        "from app.local import keep\n"  # 3
        "def build():\n"  # 4
        "    register(Widget())\n"  # 5
        "    print(Shown())\n"  # 6
        "    keep(Kept())\n"  # 7
        "if __name__ == '__main__':\n    build()\n"
    ),
    "app/local.py": "def keep(x):\n    return x\n",
    "tests/test_plug.py": (
        "from app.plug import Kept, Shown, Widget\n"
        "def test_x():\n"
        "    Widget().render()\n    Shown().show()\n    Kept().touch()\n"
    ),
}


def test_an_instance_built_inline_as_an_external_argument_escapes(tmp_path, env):
    """``register(Widget())`` hands the library an instance, the same as passing a
    variable holding one. A builtin (``print``) or repo code (``keep``) is no escape."""
    rows = _rows(tmp_path, INLINE)
    assert rows["Widget.render"]["label"] == "maybe external"
    assert rows["Widget.render"]["escapes_at"] == "app/main.py:5"
    assert rows["Shown.show"]["label"] == "tests only"
    assert rows["Kept.touch"]["label"] == "tests only"


def test_the_linker_records_an_inline_instance_escape(tmp_path):
    """The linker half of the rule above: ``escapes`` maps (path, class) to the
    first (path, line) where it escapes."""
    from gingugu.xray import extract

    sym = extract.extract(_repo(tmp_path, INLINE)).symbols
    assert sym.escapes.get(("app/plug.py", "Widget")) == ("app/main.py", 5)
    assert ("app/plug.py", "Shown") not in sym.escapes
    assert ("app/plug.py", "Kept") not in sym.escapes
