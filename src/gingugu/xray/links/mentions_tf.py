"""X23 mentions: a Terraform module sourced from git - a pin on that repo at its ``ref``.

``module "x" { source = "git::https://github.com/acme/mod.git?ref=v1" }`` leans
on what ``acme/mod`` ships, the same fact as a ``git+https://...@ref`` line in a
requirements file: ``REPO_DEP`` with the ref as its detail. The forms are
Terraform's (developer.hashicorp.com, "Module Sources") and go-getter's: the
``git::`` prefix, scp-style ``git@host:owner/name``, the ``github.com/owner/name``
shorthand, a ``//subdir`` and query parameters (``ref``, ``depth``). A local,
registry, archive or templated source is not a repo pin. Terragrunt's
``terraform { source = ... }`` in ``.hcl`` reads the same way.
"""

from __future__ import annotations

import re
from urllib.parse import parse_qs

from .mentions_sink import Sink, repo_from_url
from .model import REPO_DEP

_SOURCE = re.compile(r'^\s*source\s*=\s*"([^"\n]{1,1000})"')
_GIT_FORMS = ("git::", "git@", "github.com/")


def _pin(value: str) -> tuple[str, str] | None:
    """(owner/name, ref) of a git module source, else None."""
    if "$" in value or not value.startswith(_GIT_FORMS):
        return None
    url, _, query = value.removeprefix("git::").partition("?")
    refs = parse_qs(query).get("ref") or [""]
    scheme, sep, rest = url.rpartition("://")
    rest = rest.split("//", 1)[0]  # a //subdir inside the repo
    repo = repo_from_url(f"{scheme}{sep}{rest}")
    return (repo, refs[0]) if repo else None


def scan_tf_sources(path: str, lines: list[str], sink: Sink) -> None:
    for i, ln in enumerate(lines):
        if "source" not in ln:
            continue
        m = _SOURCE.match(ln)
        if not m:
            continue
        pin = _pin(m.group(1))
        if pin:
            sink.add(REPO_DEP, pin[0], path, i + 1, pin[1])
