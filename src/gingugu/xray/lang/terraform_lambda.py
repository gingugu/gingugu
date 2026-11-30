"""Terraform -> Lambda code: what one file says about where a function's code lives.

Read from the structure-only skeleton ``terraform_parse`` builds (strings keep
their text, with any brace inside one blanked to ``_``, so ``"${path.module}/x"``
reads ``"$_path.module_/x"``). Two record kinds, bytes alone, never raising:

- ``archives``: ``[name, "dir"|"file", path]`` of each ``data "archive_file"``;
- ``lambdas``: ``[handler, how, value]`` of each ``aws_lambda_function`` resource
  or ``module`` block with a Python ``handler``: ``how`` is ``archive`` (value: the
  archive's name), ``path`` (a ``source_path``) or ``zip`` (value: the stem of the
  package's ``.zip`` name, from ``s3_key``/``key``/``filename``/``local_existing_package``).

A path is kept only when it is literal past a ``${path.module}`` or
``${path.root}`` prefix; ``link`` resolves it against the file's directory.
"""

from __future__ import annotations

import re

MAX_ITEMS = 10_000
MAX_VALUE = 1024

_TOK = re.compile(
    r"(?P<b>[{}])"
    r'|(?P<hdr>^[ \t]*(?:(?P<k2>resource|data)[ \t]+"(?P<t>[^"\n]*)"[ \t]+"(?P<n>[^"\n]*)"'
    r'|(?P<mod>module)[ \t]+"[^"\n]*"))'
    r"|(?P<kv>^[ \t]*(?P<key>[A-Za-z_][\w-]*)[ \t]*=(?!=)[ \t]*"
    r'(?P<val>"[^"\n]*"|data\.archive_file\.(?P<arc>[A-Za-z_][\w-]*)\.output_path)?)',
    re.MULTILINE,
)
_HANDLER = re.compile(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)+")
_STEM = re.compile(r"[\w.-]{1,200}")
_PREFIXES = ("$_path.module_/", "$_path.root_/")
_ZIP_KEYS = ("s3_key", "key", "filename", "local_existing_package")


def _local(text: str) -> str | None:
    """A literal path, its ``${path.module}``/``${path.root}`` prefix dropped."""
    if text in ("$_path.module_", "$_path.root_"):
        return "."
    for prefix in _PREFIXES:
        if text.startswith(prefix):
            text = text[len(prefix) :]
            break
    if not text or "$" in text or len(text) > MAX_VALUE:
        return None
    return text


def _stem(text: str) -> str | None:
    base = text.rsplit("/", 1)[-1]
    if "$" in base or not base.endswith(".zip"):
        return None
    stem = base[: -len(".zip")]
    return stem if _STEM.fullmatch(stem) else None


Values = dict[str, list[tuple[str | None, str | None]]]  # key -> [(literal, archive name)]


def _first(kv: Values, key: str, at: int = 0) -> str | None:
    found = kv.get(key) or [(None, None)]
    return found[0][at]


def _lambda(kv: Values) -> list[str] | None:
    handler = _first(kv, "handler")
    runtime = _first(kv, "runtime")
    if not handler or not _HANDLER.fullmatch(handler) or len(handler) > MAX_VALUE:
        return None
    if runtime is not None and not runtime.startswith("python"):
        return None
    archive = _first(kv, "filename", 1)
    if archive:
        return [handler, "archive", archive]
    source = _first(kv, "source_path")
    if source is not None:
        path = _local(source)
        return [handler, "path", path] if path else None
    for key in _ZIP_KEYS:
        for lit, _ in kv.get(key, []):
            stem = _stem(lit) if lit else None
            if stem:
                return [handler, "zip", stem]
    return None


def _archive(name: str, kv: Values) -> list[str] | None:
    for key, kind in (("source_dir", "dir"), ("source_file", "file")):
        lit = _first(kv, key)
        path = _local(lit) if lit is not None else None
        if path:
            return [name[:MAX_VALUE], kind, path]
    return None


def scan(skel: str) -> tuple[list[list[str]], list[list[str]]]:
    """(lambdas, archives) of one file's skeleton."""
    lambdas: list[list[str]] = []
    archives: list[list[str]] = []
    depth = 0
    pending: tuple[str, str] | None = None
    cur: tuple[str, str] | None = None
    kv: Values = {}
    for m in _TOK.finditer(skel):
        if m["b"] == "{":
            if depth == 0:
                cur, pending, kv = pending, None, {}
            depth += 1
        elif m["b"] == "}":
            depth = max(depth - 1, 0)
            if depth == 0 and cur is not None:
                row = _lambda(kv) if cur[0] == "fn" else _archive(cur[1], kv)
                into = lambdas if cur[0] == "fn" else archives
                if row and len(into) < MAX_ITEMS:
                    into.append(row)
                cur = None
        elif m["kv"] and depth > 0 and cur is not None and m["val"]:
            lit = m["val"][1:-1] if m["val"].startswith('"') else None
            found = kv.setdefault(m["key"], [])
            if len(found) < 64:
                found.append((lit, m["arc"]))
        elif m["hdr"] and depth == 0:
            if m["mod"] or (m["k2"] == "resource" and m["t"] == "aws_lambda_function"):
                pending = ("fn", "")
            elif m["k2"] == "data" and m["t"] == "archive_file":
                pending = ("archive", m["n"])
            else:
                pending = None
    return lambdas, archives


def _rows(value: object) -> bool:
    return (
        isinstance(value, list)
        and len(value) <= MAX_ITEMS
        and all(
            isinstance(r, list)
            and len(r) == 3
            and all(isinstance(s, str) and len(s) <= MAX_VALUE for s in r)
            for r in value
        )
    )


def valid(raw: dict) -> bool:
    return _rows(raw.get("lambdas")) and _rows(raw.get("archives"))
