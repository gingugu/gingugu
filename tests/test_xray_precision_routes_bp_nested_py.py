"""Nested Flask Blueprints: a child registered under a prefixed parent serves at
parent prefix + the child's own prefix; a ``url_prefix`` on the register call replaces
the child's own (Flask's composition)."""

from __future__ import annotations

from tests.test_xray_precision_routes_bp_py import _map, _served

PARENT = (
    "from flask import Blueprint\nfrom api.child import child\n"
    "parent = Blueprint('p', __name__, url_prefix='/p')\n"
    "parent.register_blueprint(child{kw})\n"
)
CHILD = (
    "from flask import Blueprint\n"
    "child = Blueprint('c', __name__, url_prefix='/c')\n"
    "@child.get('/x')\ndef x():\n    return ''\n"
)
APP = (
    "from flask import Flask\nfrom api.parent import parent\n"
    "app = Flask(__name__)\napp.register_blueprint(parent)\n"
)


def _files(kw: str) -> dict[str, str]:
    return {
        "api/__init__.py": "",
        "api/parent.py": PARENT.format(kw=kw),
        "api/child.py": CHILD,
        "api/app.py": APP,
    }


def test_a_child_blueprint_serves_under_parent_and_own_prefix(tmp_path, monkeypatch):
    assert "/p/c/x" in _served(_map(tmp_path, monkeypatch, _files("")))


def test_guard_a_register_prefix_replaces_the_childs_own(tmp_path, monkeypatch):
    served = _served(_map(tmp_path, monkeypatch, _files(", url_prefix='/z'")))
    assert "/p/z/x" in served and "/p/c/x" not in served
