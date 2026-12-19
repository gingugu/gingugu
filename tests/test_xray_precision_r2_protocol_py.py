"""Precision round 2, cause (d): a Protocol's structural implementers match by signature.

Blind sample 2 (memory d1984950), by_value row dify
``POST /callbacks/human-input/v2/im/<webhook_id>`` (web/human_input_v2_im_webhook.py:22):
"may reach secrets.token_bytes at libs/uuid_utils.py:164 via handle_im_provider_webhook >
IMWebhookIngressService.handle > KnowledgeAgentMcpServer.handle > ... > uuidv7".

``IMWebhookIngressService.handle`` calls ``handler.handle(request)`` on an
``IMWebhookHandler`` (core/human_input_v2/im_integration/adapters/protocols.py:96, a
``typing.Protocol`` declaring ``handle(self, request)``). ``symbols_dispatch.Dispatch.
_protocol`` takes as an implementer every repo class defining a method of that NAME, so
the call links to ``KnowledgeAgentMcpServer.handle(self, principal, message)``
(services/knowledge_agent/mcp_server.py:419), an MCP JSON-RPC server, plus test doubles
(``_CleanupBackend.handle`` in api/tests/...). Further down the same path,
``CapabilityIssuanceAuditor.record(self, event)`` links to
``ExternalObservabilityRepository.record(self, *, owner, trace, now)``
(repositories/external_agents/observability_repository.py:614).

Rules pinned:

1. A class that only matches a Protocol STRUCTURALLY (not a subclass of it) implements
   it when, for every method the Protocol declares, its method takes the same parameter
   names (``self``/``cls`` aside). A subclass of the Protocol or ABC still implements it
   whatever its signature.
2. A class in a test file is never an implementer of a production call.
"""

from __future__ import annotations

from tests.test_xray_precision_escape_py import _reach

RUN = "subprocess.run"

PROTO = (
    "from typing import Protocol\n"
    "class Handler(Protocol):\n"
    "    def handle(self, request): ...\n"
)
IMPLS = (
    "import subprocess\n"
    "import os\n"
    "from app.proto import Handler\n"
    "class SlackHandler:\n"
    "    def handle(self, request):\n"
    "        return subprocess.run(['slack'])\n"
    "class McpServer:\n"
    "    def handle(self, principal, message):\n"
    "        return os.remove('mcp')\n"
    "class Audit:\n"
    "    def handle(self, *, owner, trace):\n"
    "        return os.unlink('audit')\n"
    "class Teams(Handler):\n"
    "    def handle(self, req):\n"
    "        return os.system('teams')\n"
)
DANGER = "import shutil\ndef wipe():\n    return shutil.rmtree('fake')\n"
TEST_DOUBLE = (
    "from app.danger import wipe\n"
    "class FakeHandler:\n"
    "    def handle(self, request):\n"
    "        return wipe()\n"
)
API = (
    "from flask import Flask\n"
    "from app.proto import Handler\n"
    "app = Flask(__name__)\n"
    "def dispatch(handler: Handler, request):\n"
    "    return handler.handle(request)\n"
    "@app.post('/hook')\n"
    "def hook():\n"
    "    return dispatch(None, 'r')\n"
)
FILES = {
    "app/__init__.py": "",
    "app/proto.py": PROTO,
    "app/impls.py": IMPLS,
    "app/api.py": API,
    "app/danger.py": DANGER,
    "tests/__init__.py": "",
    "tests/test_hook.py": TEST_DOUBLE,
}


def _sinks(rows: list[tuple]) -> set[str]:
    return {s for s, _ in rows}


def test_a_same_named_method_with_other_parameters_is_not_an_implementer():
    """KnowledgeAgentMcpServer.handle(self, principal, message), mcp_server.py:419."""
    assert "os.remove" not in _sinks(_reach(FILES)["/hook"])


def test_keyword_only_parameters_of_other_names_are_not_an_implementer():
    """ExternalObservabilityRepository.record(self, *, owner, trace, now), :614."""
    assert "os.unlink" not in _sinks(_reach(FILES)["/hook"])


def test_a_test_double_is_not_an_implementer():
    """dify api/tests/unit_tests/services/agent/test_resource_collection_service.py
    ``_CleanupBackend.handle`` is linked from the production webhook today. The double
    calls a production sink, so dropping test-file sinks does not hide the edge."""
    assert "shutil.rmtree" not in _sinks(_reach(FILES)["/hook"])


def test_guard_a_structural_implementer_with_the_same_signature_still_links():
    rows = _reach(FILES)["/hook"]
    assert any(s == RUN and "SlackHandler.handle" in via for s, via in rows), rows


def test_guard_a_declared_subclass_links_whatever_its_parameter_names():
    rows = _reach(FILES)["/hook"]
    assert any(s == "os.system" and "Teams.handle" in via for s, via in rows), rows
