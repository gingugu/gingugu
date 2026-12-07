"""X8d in the hooks: what an edit of a manifest does to the packages the code imports.

Compares the manifest's declarations before and after the edit. A dependency dropped
while code still imports it, or one whose version constraint changed, is named once per
package per session; adding one, dropping one nothing imports, or a lockfile edit is
silent. The text before is rebuilt from the file on disk by undoing the edit, or, for a
rewrite (or an edit it cannot undo), taken from the committed version. Names and lines only.

Like every hook it must never break a session: any failure returns nothing.
"""

from __future__ import annotations

from pathlib import Path

from . import dep_facts, dep_map, dep_scan, docs_map, hook_common, scan
from .hook_common import _claim, _show
from .table_hook import _files

MAX_EDIT = 3
GIT_TIMEOUT_S = 10


def _undone(payload: dict, after: str) -> str | None:
    """``after`` with the edit taken back out; None when it cannot be."""
    tool_input = payload.get("tool_input") or {}
    if payload.get("tool_name") == "Edit":
        edits = [tool_input]
    elif payload.get("tool_name") == "MultiEdit" and isinstance(tool_input.get("edits"), list):
        edits = [e for e in tool_input["edits"] if isinstance(e, dict)]
    else:
        return None
    text = after
    for e in reversed(edits):
        new, old = e.get("new_string"), e.get("old_string")
        if not isinstance(new, str) or not isinstance(old, str) or not new or new not in text:
            return None  # a deletion leaves nothing to find
        text = text.replace(new, old) if e.get("replace_all") else text.replace(new, old, 1)
    return text


def _committed(root: Path, rel: str) -> str | None:
    proc = scan.git(root, "show", f"HEAD:{rel}", timeout=GIT_TIMEOUT_S)
    return proc.stdout.decode("utf-8", errors="replace") if proc.returncode == 0 else None


def _before(payload: dict, root: Path, rel: str, after: str) -> str | None:
    text = _undone(payload, after) if payload.get("tool_name") != "Write" else None
    return text if text is not None else _committed(root, rel)


def _by_key(decls: list[dep_scan.Declared]) -> dict[tuple[str, str], dep_scan.Declared]:
    out: dict[tuple[str, str], dep_scan.Declared] = {}
    for d in decls:
        out.setdefault(dep_facts._key(d.eco, d.name), d)
    return out


def _importers(imports: dict[str, list[tuple]], before: list[dep_scan.Declared], key) -> list[str]:
    found = []
    for rel, items in imports.items():
        for lang, pkg in items:
            hit = dep_scan.match(lang, pkg, before)
            if hit is not None and dep_facts._key(hit.eco, hit.name) == key:
                found.append(rel)
    return found


def lines(
    payload: dict,
    root: Path,
    rel: str,
    state_dir: Path,
    session_id: str,
    budget_s: float,
    lock_cap: int,
) -> list[str]:
    """Lines for dependencies this edit of manifest ``rel`` drops or re-constrains."""
    try:
        full = docs_map._inside(root, rel)  # a regular file in the checkout, no link
        if full is None or full.stat().st_size > docs_map.MAX_DOC_BYTES:
            return []  # cut short, its tail would read as dropped
        after_text = docs_map._read_text(full)
        before_text = _before(payload, root, rel, after_text)
        if before_text is None:
            return []
        old = _by_key(dep_scan.declared({rel: before_text.encode()}))
        new = _by_key(dep_scan.declared({rel: after_text.encode()}))
        read = dep_facts.read_for_hook(root, lock_cap)
        if read is None:
            return []
        manifests, _ = read
        manifests[rel] = after_text.encode()
        everywhere = _by_key(dep_scan.declared(manifests))
        gone = [k for k in old if k not in everywhere]
        moved = [k for k in old if k in new and old[k].spec != new[k].spec]
        if not gone and not moved:
            return []
        imap = dep_map.read(root, state_dir, budget_s=budget_s)
        if not imap.complete:
            return []  # 'still imported' needs every file read
        imports = dep_map.third_party(imap, manifests)
        before_decls = dep_scan.declared({**manifests, rel: before_text.encode()})
        out: list[str] = []
        for kind, keys in (("drops", gone), ("spec", moved)):
            for key in keys:
                files = _importers(imports, before_decls, key)
                d = old[key]
                name = _show(d.name)
                if kind == "drops" and files:
                    line = f"- Packages: drops {name}, still imported by {_files(files)}."
                else:
                    n = len({f for f in files if dep_facts.is_source(f)})
                    if kind == "drops" or not n:
                        continue
                    was, now = dep_facts.clip(d.spec or "any"), dep_facts.clip(
                        new[key].spec or "any"
                    )
                    line = (
                        f"- Packages: {name} {was} -> {now}, imported by {n} source "
                        f"file{'' if n == 1 else 's'} (code_xray deps symbol={name} for its reach)."
                    )
                claim = hook_common.claim_path(
                    state_dir, "xray-deps-edit", session_id, root, f"{kind}:{key[0]}:{key[1]}"
                )
                if _claim(claim):
                    out.append(line)
                    if len(out) == MAX_EDIT:
                        return out
        return out
    except Exception:  # noqa: BLE001 - a hook never raises
        return []
