"""Helpers (a linked repo ecosystem) that the X-ray integration tests share.
The tests of X-ray itself live in the gingugu-xray repository."""

import subprocess
from pathlib import Path

import pytest

from tests.xray_helpers_hooks import _git


def _checkout(base: Path, name: str, files: dict[str, str], origin: str | None = None) -> Path:
    repo = base / name
    repo.mkdir(parents=True)
    _git(repo, "init", "-q")
    if origin:
        _git(repo, "remote", "add", "origin", origin)
    for rel, text in files.items():
        p = repo / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "init")
    return repo


GATEWAY = {
    "guardrails/__init__.py": "",
    "guardrails/policy.py": "LIMIT = 3\n",
    "guardrails/resolver.py": (
        "from fastapi import FastAPI\n\nfrom guardrails import policy\n\napp = FastAPI()\n\n"
        '@app.post("/internal/resolve")\ndef resolve():\n    return policy.LIMIT\n'
    ),
    "guardrails/other.py": "X = 1\n",
    "k8s/ingress.yaml": "kind: Ingress\nspec:\n  rules:\n    - host: gateway.acme.io\n",
}

LEDGER = {
    "package.json": '{"name": "@acme/ledger", "version": "1.0.0"}\n',
    "src/hook.ts": "export const r = () => fetch(`${process.env.GATEWAY_URL}/internal/resolve`)\n",
    "charts/ledger/values.yaml": "env:\n  GATEWAY_URL: https://gateway.acme.io\n",
    ".github/workflows/rig.yml": (
        "jobs:\n  rig:\n    steps:\n      - uses: actions/checkout@v4\n        with:\n"
        "          repository: acme/gateway\n          ref: main\n"
    ),
    "docs/GATEWAY-HOOK.md": "The resolver lives in acme/gateway, as guardrails/resolver.py.\n",
}

PORTAL = {"package.json": '{"name": "portal", "dependencies": {"@acme/ledger": "^1.0.0"}}\n'}


def _sha(repo: Path) -> str:
    out = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, capture_output=True, text=True)
    return out.stdout.strip()


@pytest.fixture
def eco(tmp_path, monkeypatch):
    base = tmp_path / "GIT"
    gw = _checkout(base, "gateway", GATEWAY, "git@github.com:acme/gateway.git")
    sha = _sha(gw)
    _checkout(base, "ledger", LEDGER, "https://github.com/acme/ledger.git")
    sidecar = {
        "contracts/shape.json": f'{{"source": "acme/gateway@{sha} guardrails/resolver.py"}}\n'
    }
    _checkout(base, "sidecar", sidecar, "https://github.com/acme/sidecar.git")
    _checkout(base, "portal", PORTAL, "https://github.com/acme/portal.git")
    monkeypatch.setenv("MEMORY_XRAY_REPOS", str(base))
    monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_path / "x.db"))
    monkeypatch.delenv("MEMORY_XRAY_LINKS", raising=False)
    return gw
