"""Precision round 2, causes (a) and (b): a callable handed over is not run by the hander.

Blind sample 2 (2026-12-18, tip 14b3756, memory d1984950): by_value 0.45. Graded
against the "may reach" rubric (bench/xray/heldout_sample.py): a claim is wrong when
a hop is not a real call.

(a) dify ``build_file_service`` (api/services/file_adapters.py:94) builds
``FileService(..., extract_text=_extract_text)``. ``symbols_flow.FlowBase.run`` adds a
``refs`` edge from the scope that NAMES a value to it for every ref that is not
``new``, even when the ref is an argument bound to a repo parameter (``_bind``). So
``build_file_service > _extract_text`` is walked as if constructing the service ran
the extractor. Five wrong rows, e.g. dify ``POST /workflows/tasks/<task_id>/stop``
(web/workflow.py:161) "may reach httpx.post at core/rag/extractor/notion_extractor.py:90
via ... > build_file_service > _extract_text", and completion.py:133 -> os.unlink.
``FileService`` keeps it (``self._extract_text = extract_text``, file_service.py:102)
and calls it only in ``preview`` (:313).

(b) dify ``KnowledgeFSCapabilityIssuer.__init__`` (services/knowledge_fs_capability.py:
1274-1285) declares ``random_jti=lambda: secrets.token_urlsafe(24)``. The lambda's call
is recorded in the CLASS BODY scope (a default is evaluated where the def is), and a
call of the class has an edge to the class node, so constructing the issuer "may reach
secrets.token_urlsafe". Rows: reach_first service_api/knowledge_fs/resources.py:1737,
by_value commands/knowledge_fs.py:186 (shadow-approve).

Rules pinned (each with the real edge next to it):

1. A def passed as an argument that binds to a repo parameter is not a value use of
   the passing scope: reach follows the parameter (``pcalls``) instead. A value handed
   to an external call, or one that binds to no parameter, keeps its ``refs`` edge.
2. A parameter stored on ``self`` in ``__init__`` and called through that attribute in
   another method reaches the values bound to the parameter from that method.
3. A call inside a lambda that is a parameter default does not belong to the scope
   that declares the def (nor to the class body).
"""

from __future__ import annotations

from tests.test_xray_precision_escape_py import _reach

POST = "httpx.post"
TOKEN = "secrets.token_urlsafe"

FILES = (
    "import httpx\n"
    "def _extract_text(f):\n"
    "    return httpx.post('http://x', data=f)\n"
    "class FileService:\n"
    "    def __init__(self, *, files, extract_text):\n"
    "        self._files = files\n"
    "        self._extract_text = extract_text\n"
    "    def preview(self, f):\n"
    "        return self._extract_text(f)\n"
    "    def size(self, f):\n"
    "        return len(f)\n"
    "def build_file_service() -> FileService:\n"
    "    return FileService(files=1, extract_text=_extract_text)\n"
    "def run_with(cb, f):\n"
    "    return cb(f)\n"
)
API = (
    "import threading\n"
    "from flask import Flask\n"
    "from app.files import _extract_text, build_file_service, run_with\n"
    "app = Flask(__name__)\n"
    "@app.post('/stop')\n"
    "def stop():\n"
    "    svc = build_file_service()\n"
    "    return svc.size(b'x')\n"
    "@app.post('/preview')\n"
    "def preview():\n"
    "    return build_file_service().preview(b'x')\n"
    "@app.post('/run')\n"
    "def run():\n"
    "    return run_with(_extract_text, b'x')\n"
    "@app.post('/thread')\n"
    "def thread():\n"
    "    return threading.Thread(target=_extract_text, args=(b'x',)).start()\n"
)
DIFY = {"app/__init__.py": "", "app/files.py": FILES, "app/api.py": API}


def _vias(rows: list[tuple], sink: str) -> list[tuple]:
    return [via for s, via in rows if s == sink]


# --- rule 1: the binder is not the caller ---------------------------------------------


def test_constructing_a_service_with_a_callback_does_not_reach_the_callback():
    """dify web/workflow.py:161 (stop) and completion.py:133: the service is built and
    used for something else; the extractor is never run on this path."""
    r = _reach(DIFY)
    assert _vias(r["/stop"], POST) == [], r["/stop"]


def test_no_path_has_the_binding_scope_call_the_callback():
    r = _reach(DIFY)
    for route, rows in r.items():
        for via in _vias(rows, POST):
            pairs = list(zip(via, via[1:], strict=False))
            assert ("build_file_service", "_extract_text") not in pairs, (route, via)


def test_guard_a_callback_bound_to_a_parameter_the_callee_calls_still_reaches():
    r = _reach(DIFY)
    assert _vias(r["/run"], POST), r["/run"]


def test_a_bound_callback_is_reached_through_the_callee_that_calls_it():
    """Today the shortest path is ``run > _extract_text``: ``run`` never calls it."""
    r = _reach(DIFY)
    assert _vias(r["/run"], POST) == [("run", "run_with", "_extract_text")], r["/run"]


def test_guard_a_callback_handed_to_a_library_still_reaches():
    r = _reach(DIFY)
    assert _vias(r["/thread"], POST), r["/thread"]


# --- rule 2: stored on self, called in a method ----------------------------------------


def test_a_callback_stored_in_init_is_reached_from_the_method_that_calls_it():
    """file_service.py:102 stores it, :313 (preview) calls it: that is the real path."""
    r = _reach(DIFY)
    vias = _vias(r["/preview"], POST)
    assert any(v[-2:] == ("FileService.preview", "_extract_text") for v in vias), vias


# --- rule 3: a lambda default runs when the parameter is called ----------------------


ISSUER = {
    "app/__init__.py": "",
    "app/m.py": (
        "import secrets\n"
        "import threading\n"
        "from fastapi import FastAPI\n"
        "app = FastAPI()\n"
        "class Issuer:\n"
        "    def __init__(self, *, key, random_jti=lambda: secrets.token_urlsafe(24)):\n"
        "        self._key = key\n"
        "        self._random_jti = random_jti\n"
        "    def issue(self):\n"
        "        return self._random_jti()\n"
        "def make() -> Issuer:\n"
        "    return Issuer(key=1)\n"
        "@app.post('/a')\n"
        "def a():\n"
        "    return make()\n"
        "@app.post('/b')\n"
        "def b():\n"
        "    return make().issue()\n"
        "@app.post('/t')\n"
        "def t():\n"
        "    return threading.Thread(target=lambda: secrets.token_urlsafe(8)).start()\n"
    ),
}


def test_constructing_a_class_does_not_run_a_lambda_default():
    """dify resources.py:1737 / commands/knowledge_fs.py:186: via ends
    ``create_knowledge_fs_runtime > KnowledgeFSCapabilityIssuer`` at the lambda's call."""
    r = _reach(ISSUER)
    assert _vias(r["/a"], TOKEN) == [], r["/a"]


def test_guard_a_lambda_in_a_body_still_belongs_to_its_enclosing_def():
    r = _reach(ISSUER)
    assert _vias(r["/t"], TOKEN), r["/t"]


def test_a_lambda_default_called_through_self_is_reached_from_that_method():
    """Main-thread spec (review of Fork E): dropping a default lambda's calls would lose
    the real path. A default is a value bound to its parameter, so rule 2 applies:
    ``issue`` calls ``self._random_jti()`` and reaches the lambda's sink through
    ``Issuer.issue``, never through the class node."""
    r = _reach(ISSUER)
    vias = _vias(r["/b"], TOKEN)
    assert vias and all("Issuer.issue" in v for v in vias), r["/b"]
