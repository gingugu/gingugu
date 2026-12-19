"""X23: a route as one key - every parameter form as ``*``, a trailing catch-all as ``**``.

``norm_route`` reads a URL path; ``concrete`` counts the names in a normalized one.
A parameter that spans segments (``{x:path}``, ``<path:x>``, express ``*`` and
``(.*)``, Go ``{x...}``, Next.js ``[...x]``) is ``REST`` (matches zero or more
segments) when it is the LAST segment, and an ordinary ``*`` anywhere else.
"""

from __future__ import annotations

import re

MAX_KEY_CHARS = 300
WILD = "*"  # one segment, whatever it is
REST = "**"  # the last segment only: zero or more segments

_PARAM = re.compile(
    r"^(?:\{[^{}]*\}|<[^<>]*>|:[A-Za-z_]\w*\??|\$\{[^{}]*\}|\$[A-Za-z_]\w*|\*\w*"
    r"|\[\[[^\[\]]*\]\]|\[[^\[\]]*\]|\(\.\*\)|:[A-Za-z_]\w*(?:\*|\(\.\*\)))$"
)
_REST = re.compile(
    r"^(?:\{[^{}]*:path\}|\{\*[^{}]*\}|\{[^{}]*\.\.\.\}|<path:[^<>]*>|\*\w*|\(\.\*\)"
    r"|:[A-Za-z_]\w*(?:\*|\(\.\*\))|\[\[?\.\.\.[^\[\]]*\]?\])$"
)
_SEGMENT = re.compile(r"^[A-Za-z0-9_.~-]+$")
# Case-sensitive on purpose: "/Users/me" is a Mac home, "/users/{id}" is an API.
FS_PREFIXES = (
    "/etc/", "/usr/", "/var/", "/tmp/", "/opt/", "/home/", "/Users/", "/dev/", "/proc/",
    "/bin/", "/sbin/", "/lib/", "/mnt/", "/srv/", "/root/", "/private/", "/sys/",
    "/Library/", "/Applications/", "/Volumes/", "/nix/", "/github/workspace",
)  # fmt: skip


def norm_route(raw: str) -> str | None:
    """A route as one key: no query or fragment, no trailing or doubled slash,
    every parameter form (``{id}``, ``<int:id>``, ``:id``, ``${id}``, ``[id]``,
    ``*``) as ``*``, a last-segment catch-all (``{p:path}``, ``<path:p>``, ``*``,
    ``{p...}``, ``[...p]``) as ``**``. None when it is not a URL path: no leading
    slash, a segment that is neither a name nor a parameter, or a filesystem
    location."""
    if not isinstance(raw, str) or not raw.startswith("/") or len(raw) > MAX_KEY_CHARS:
        return None
    path = re.split(r"[?#]", raw, maxsplit=1)[0]
    if path.startswith(FS_PREFIXES):
        return None
    parts = [seg for seg in path.split("/") if seg]
    segs = []
    for i, seg in enumerate(parts):
        if _PARAM.match(seg):
            last = i == len(parts) - 1
            segs.append(REST if last and _REST.match(seg) else WILD)
        elif seg == "..." and i == len(parts) - 1:
            segs.append(REST)  # a prose ellipsis at the end reads as a glob
        elif _SEGMENT.match(seg):
            segs.append(seg)
        else:
            return None
    return "/" + "/".join(segs)


def concrete(route: str) -> int:
    """How many segments of a normalized route are names, not parameters."""
    return sum(1 for s in route.split("/") if s and s not in (WILD, REST))
