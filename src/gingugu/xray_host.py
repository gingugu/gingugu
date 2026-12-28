"""Gingugu's answers to the questions X-ray asks its host (``xray/host.py``).

X-ray is an add-on: it imports nothing from gingugu and asks here instead. The
answers are read on every call, never cached, so an environment change (a test's
``MEMORY_DB_PATH``, a grant) is seen at once.
"""

from __future__ import annotations

from pathlib import Path


def state_dir() -> Path:
    """The hook state directory beside the memory DB, shared with every hook."""
    from .config import load_config

    return load_config().db_path.parent / "hook-sessions"


def version() -> str:
    import gingugu  # read at call time: an upgrade in a long-lived process must show

    return gingugu.__version__


def namespace(root: Path) -> str:
    """The checkout's project namespace, named as every hook names it: its
    folder, or for a worktree its main checkout's (``project_name``)."""
    from .project_name import project_name

    return project_name(str(root))


def scar_hits(root: Path, namespace_name: str, basename: str) -> list[dict]:
    """Memories in ``namespace_name`` naming ``basename``: from the remote brain when
    this machine proxies to one, else from the local DB. A grant that cannot read
    the namespace reads nothing."""
    from . import hook_grant, hook_remote

    try:
        grant = hook_grant.client_grant()
    except ValueError:
        return []  # a grant that cannot be honoured reads nothing
    if grant is not None and not grant.can_read(namespace_name):
        return []
    target = hook_remote.target()
    if target is not None:
        from .hook_remote_flows import remote_scars

        return remote_scars(target, namespace_name, basename) or []
    from gingugu_xray.scar_query import scars

    from .config import load_config
    from .recall_sweep import connect_readonly

    db_path = load_config().db_path
    if not db_path.exists():
        return []
    conn = connect_readonly(db_path)
    try:
        return scars(conn, namespace_name, basename)
    finally:
        conn.close()


def can_read(namespace_id: str) -> bool:
    from . import grants

    return grants.can_read_id(namespace_id)


def require_write(namespace_id: str, what: str) -> None:
    from . import grants

    grants.require_write_id(namespace_id, what)
