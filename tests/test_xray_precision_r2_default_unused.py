"""Precision round 2, E1 follow-up (main-thread spec from the per-unit blind check).

E1 gives a lambda in a parameter default its own synthetic definition
``<fn>.__default_<param>`` so its calls stop belonging to the class body. That def is
an implementation detail, not a symbol anyone wrote or can call by name, and ``unused``
listed it as dead: dify ``ResendProviderGateway.__init__.__default_id_factory``
(api/services/human_input_v2/resend_channel.py:53), ``TextSplitter.__init__.
__default_length_function`` (core/rag/splitter/text_splitter.py:64), all stored on self
and called - graded wrong 4/4.

Rule: ``unused`` never lists a synthetic default def. Guard: a real unused function in
the same file is still listed.
"""

from __future__ import annotations

import pytest

from gingugu.xray import unused_tool
from tests.test_xray_edit_hook import _repo


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_path / "x.db"))


FILES = {
    "app/__init__.py": "",
    "app/m.py": (
        "import secrets\n"
        "class Issuer:\n"
        "    def __init__(self, *, key, jti=lambda: secrets.token_urlsafe(24)):\n"
        "        self._jti = jti\n"
        "    def issue(self):\n"
        "        return self._jti()\n"
        "def never_called():\n"
        "    return 1\n"
    ),
    "app/main.py": "from app.m import Issuer\nprint(Issuer(key=1).issue())\n",
}


def test_a_synthetic_default_def_is_never_an_unused_row(env, tmp_path):
    out = unused_tool.answer(str(_repo(tmp_path, FILES)), None, 200)
    names = [r["symbol"] for r in out["unused"]]
    assert not [n for n in names if "__default_" in n], names
    assert "never_called" in names, names
