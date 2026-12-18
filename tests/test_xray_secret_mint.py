"""Minting a credential is a ``secret`` sink, mode ``mint``.

Found on gingugu (bench/xray V2/V5 after unit 4, 2026-12-18): ``POST /token/derive``
reaches ``DerivedTokens.mint``, which makes the token with ``secrets.token_urlsafe``
(derived_tokens.py:73) - and the catalogue's ``secret`` category held only keyring
reads and writes, so the route that hands out credentials reached nothing.

Rule: ``secrets.token_urlsafe``, ``secrets.token_hex`` and ``secrets.token_bytes``
(Python) are sinks: the ``secrets`` module exists to make credentials. TS/JS
``crypto.randomBytes``/``crypto.randomUUID`` are not added - they make ids and
nonces as often as keys. Category ``secret``, ``"mode": "mint"`` on the tool row (keyring rows
carry ``read``/``write``/``delete`` from now on: ``get_password`` is ``read``,
``set_password`` ``write``, ``delete_password`` ``delete``); text
``secret mint secrets.token_urlsafe``. ``uuid.uuid4`` and ``os.urandom`` stay out:
they make identifiers and nonces far more often than credentials.

``POST /token/release`` (``DerivedTokens.release``: an in-memory dict pop under a
lock, serve_derive.py:169-176, derived_tokens.py:102-107) is a TRUE zero - no IO, no
catalogued sink - so the self-test lists it under ``true_zero`` and no longer under
``factory_routes`` (V2/V5).
"""

from __future__ import annotations

from gingugu.xray import surface_catalog as cat
from gingugu.xray import surface_tool
from tests.test_xray_edit_hook import _repo


def test_the_catalogue_names_the_mint_calls_and_not_the_lookalikes():
    for name in ("secrets.token_urlsafe", "secrets.token_hex", "secrets.token_bytes"):
        assert cat.sink("python", name) == "secret", name
    for name in ("uuid.uuid4", "os.urandom", "secrets.choice", "random.random"):
        assert cat.sink("python", name) != "secret", name
    assert cat.sink("typescript", "crypto.randomBytes") is None


def test_a_route_that_mints_reaches_a_secret_sink_with_mode_mint(tmp_path, monkeypatch):
    monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_path / "x.db"))
    files = {
        "app/__init__.py": "",
        "app/main.py": (
            "import secrets\n"  # 1
            "import keyring\n"  # 2
            "from fastapi import FastAPI\n"  # 3
            "app = FastAPI()\n"  # 4
            "@app.post('/token')\n"  # 5
            "def token():\n"  # 6
            "    return secrets.token_urlsafe(32)\n"  # 7
            "@app.get('/key')\n"  # 8
            "def key():\n"  # 9
            "    return keyring.get_password('svc', 'u')\n"  # 10
        ),
    }
    out = surface_tool.answer(str(_repo(tmp_path, files)))
    rows = {e["route"]: e["reach"] for e in out["entries"]}
    (mint,) = rows["/token"]
    assert (mint["sink"], mint["category"], mint["mode"]) == (
        "secrets.token_urlsafe",
        "secret",
        "mint",
    )
    (read,) = rows["/key"]
    assert read["mode"] == "read"
    assert "secret mint secrets.token_urlsafe at app/main.py:7 (in the handler)" in out["text"]
