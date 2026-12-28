"""The one door between X-ray and the gingugu that runs it.

X-ray is a gingugu add-on: it keeps its caches beside the memory DB, stores its
snapshots in that DB under gingugu's namespace grants, and reads a file's scar
tissue from the memories. Every one of those questions is asked here and answered
by ``gingugu.xray_host``, so no other X-ray module imports anything from outside
the package (``tests/test_xray_host_fence.py`` holds that line).

Without gingugu installed X-ray still works on a checkout: its own state
directory, no scars, and nobody to refuse a snapshot.
"""

from __future__ import annotations

import os
from pathlib import Path

_OWN = "xray-state"

__all__ = ["can_read", "namespace", "require_write", "scar_hits", "state_dir", "version"]


def _import():
    from .. import xray_host

    return xray_host


def _load():
    """The host module, or None when X-ray runs on its own. Asked on every call:
    a hook process makes one or two, and a test swaps the answer.

    Only gingugu itself being absent means "no host". A gingugu that is installed
    but cannot supply its host module is broken, and that raises: answering for
    ourselves there would turn a bad install into an open grant fence."""
    try:
        return _import()
    except ModuleNotFoundError as exc:
        if exc.name == "gingugu":
            return None
        raise


def state_dir() -> Path:
    """Where X-ray keeps caches, claims and its ledger: owner-only, rebuildable."""
    h = _load()
    if h is not None:
        return h.state_dir()
    # Always a directory of X-ray's own: the hooks sweep old ``xray-*`` entries out
    # of it, so it must never be a folder that holds anything else. A relative
    # path would land in whatever checkout the hook ran from, so it is ignored.
    raw = Path(os.environ.get("GINGUGU_XRAY_STATE") or "").expanduser()
    if raw.is_absolute():
        return raw / _OWN
    from platformdirs import user_data_dir

    return Path(user_data_dir("gingugu-xray")) / _OWN


def version() -> str:
    """The version a cached parse belongs to: an upgrade must empty the cache."""
    h = _load()
    if h is not None:
        return h.version()
    from importlib import metadata

    try:
        return metadata.version("gingugu-xray")
    except metadata.PackageNotFoundError:
        return "0"


def namespace(root: Path) -> str:
    """The project namespace of the checkout at ``root``."""
    h = _load()
    return h.namespace(root) if h is not None else Path(root).name


def scar_hits(root: Path, namespace_name: str, basename: str) -> list[dict]:
    """The brain's memories naming ``basename`` in ``namespace_name``; [] with no brain."""
    h = _load()
    return h.scar_hits(root, namespace_name, basename) if h is not None else []


def can_read(namespace_id: str) -> bool:
    h = _load()
    return True if h is None else h.can_read(namespace_id)


def require_write(namespace_id: str, what: str) -> None:
    h = _load()
    if h is not None:
        h.require_write(namespace_id, what)
