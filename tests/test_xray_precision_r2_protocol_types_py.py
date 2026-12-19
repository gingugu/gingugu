"""Precision round 2, E3 follow-up (main-thread spec from the per-unit blind check).

E3 matches a structural Protocol implementer by parameter NAMES. Removing test doubles
also brought dify Protocols under ``symbols_virtual.MAX_IMPLEMENTERS`` (16), so they now
link - and ``issue(self, request)`` is a name almost every service shares. Blind check
(truncated rows, graded with the whole chain): ``KnowledgeFSCapabilityBroker.
_issue_reserved`` calls ``issuer.issue(request)`` on ``KnowledgeFSCapabilityIssuerPort``
(services/knowledge_fs/capability_broker.py:349; implementer knowledge_fs_capability.py:
1297), and it linked to ``WebPassportService.issue(self, request: WebPassportRequest)``
(services/web_passport_service.py:205); ``WebIdentityService.require_account`` calls
``self._accounts.get`` on ``AccountSnapshotQuery`` and linked to an unrelated
``SQLAlchemyStepByStepTourStateRepository.get``.

Rule: when the Protocol's method annotates a parameter, a structural implementer's
same-named parameter must carry the same annotation (by its last dotted name), or none
at all; a different annotation is not an implementer. Unannotated Protocol parameters
keep the name-only rule. Subclasses are unaffected.
"""

from __future__ import annotations

from tests.test_xray_precision_escape_py import _reach

RUN = "subprocess.run"
REMOVE = "os.remove"

FILES = {
    "app/__init__.py": "",
    "app/proto.py": (
        "from typing import Protocol\n"
        "class IssueRequest: ...\n"
        "class PassportRequest: ...\n"
        "class Issuer(Protocol):\n"
        "    def issue(self, request: IssueRequest): ...\n"
    ),
    "app/impls.py": (
        "import subprocess\n"
        "import os\n"
        "from app.proto import IssueRequest, PassportRequest\n"
        "class CapabilityIssuer:\n"
        "    def issue(self, request: IssueRequest):\n"
        "        return subprocess.run(['cap'])\n"
        "class PassportService:\n"
        "    def issue(self, request: PassportRequest):\n"
        "        return os.remove('passport')\n"
        "class Loose:\n"
        "    def issue(self, request):\n"
        "        return subprocess.run(['loose'])\n"
    ),
    "app/api.py": (
        "from flask import Flask\n"
        "from app.proto import Issuer\n"
        "app = Flask(__name__)\n"
        "def go(issuer: Issuer, request):\n"
        "    return issuer.issue(request)\n"
        "@app.post('/issue')\n"
        "def issue():\n"
        "    return go(None, 'r')\n"
    ),
}


def _sinks(rows) -> set[str]:
    return {s for s, _ in rows}


def test_a_differently_annotated_parameter_is_not_an_implementer():
    r = _reach(FILES)
    assert REMOVE not in _sinks(r["/issue"]), r["/issue"]


def test_guard_the_matching_and_the_unannotated_implementers_still_link():
    r = _reach(FILES)
    vias = [v for s, v in r["/issue"] if s == RUN]
    hops = {h for v in vias for h in v}
    assert {"CapabilityIssuer.issue", "Loose.issue"} <= hops, r["/issue"]
