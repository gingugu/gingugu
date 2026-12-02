"""``POST /token/derive``: trade an owner token for a short-lived persona token.

Body (JSON object, every key optional)::

    {"grant": "tyrone=write,crow=read", "home": "tyrone", "ttl": 3600, "name": "tyrone"}

No ``grant`` means full access. ``home`` is the namespace the derived token's
calls default to; a scoped grant must be able to read it. The reply is
``{"token": ..., "expires_in": ttl}``, sent no-store.

A renewing caller adds ``"replaces": "<the token it is done with>"``. The brain
drops that token as it mints the new one, before any cap is checked, so a proxy
holds one live token rather than two. Only a token the same presented token
derived is dropped; any other value is ignored, never an error.

An owner token may derive anything. A scoped token - a crew mate's - may
derive only a token no wider than itself: no ``grant`` means its own grant,
a narrower one is allowed, a wider one is 403. Its derived token is named for
the scoped token whatever the body says (the name is the board's author),
carries no machine origin, and at most ``SCOPED_LIVE_MAX`` are live at once.
A derived token cannot outlive its TTL by deriving a fresh one, so it can
never call this.

``POST /token/release`` (no body) is the one call a derived token makes
here: it ends the token that authenticates it, 204. A proxy sends it as it
shuts down, so a closed session stops counting against the caps. Holding a
token already lets you use it, so ending it grants nothing new. An owner or
scoped token is 403: those are revoked with ``gingugu token``, never here.
"""

from __future__ import annotations

import dataclasses
import logging
import re

from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from .derived_tokens import DEFAULT_TTL, DerivedTokens
from .grants import FULL, WILDCARD, Grant, origin_name
from .serve import DERIVED, OWNER, SCOPED
from .serve_tokens import _hash, parse_grant_spec

logger = logging.getLogger(__name__)

DERIVE_PATH = "/token/derive"
RELEASE_PATH = "/token/release"
SCOPED_LIVE_MAX = 8  # a proxy holds one; reconnects and hooks need a few more
_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
_NO_STORE = {"Cache-Control": "no-store"}


class _BadRequest(ValueError):
    pass


class _Wider(ValueError):
    pass


def _optional_name(body: dict, key: str) -> str | None:
    value = body.get(key)
    if value is None:
        return None
    if not isinstance(value, str) or not _NAME_RE.fullmatch(value):
        raise _BadRequest(f"{key} must be a name of letters, digits, '.', '_' or '-'")
    return value


def _grant_from(body: dict) -> Grant:
    spec = body.get("grant")
    home = _optional_name(body, "home")
    label = f"derived:{_optional_name(body, 'name') or home or 'client'}"
    if spec is None:
        return Grant(label, dict(FULL.namespaces), home=home, derived=True)
    if not isinstance(spec, str):
        raise _BadRequest("grant must be a string like 'ns=write,other=read'")
    try:
        namespaces = parse_grant_spec(spec)
    except ValueError as exc:
        raise _BadRequest(str(exc)) from exc
    for ns in namespaces:
        if ns != WILDCARD and not _NAME_RE.fullmatch(ns):
            raise _BadRequest(f"invalid namespace name {ns!r}")
    grant = Grant(label, namespaces, home=home, derived=True)
    if home is not None and not grant.can_read(home):
        raise _BadRequest("home must be a namespace the grant can read")
    return grant


def _scoped_grant_from(body: dict, parent: Grant, parent_key: str) -> Grant:
    """A scoped token's derived grant: its own, or narrower, and named for it.
    ``parent_key`` (the presented token's hash) ties it to that very token."""
    home = _optional_name(body, "home")
    requested = _grant_from({**body, "name": None, "home": None})  # validates the grant
    namespaces = dict(parent.namespaces if body.get("grant") is None else requested.namespaces)
    child = Grant(
        f"derived:{parent.name}",
        namespaces,
        home=home,
        derived=True,
        parent=parent.name,
        parent_key=parent_key,
    )
    if not parent.covers(child):
        raise _Wider("a scoped token may not derive a wider grant than its own")
    if child.home is not None and not child.can_read(child.home):
        raise _BadRequest("home must be a namespace the grant can read")
    return child


def _replaces_from(body: dict) -> str | None:
    replaces = body.get("replaces")
    if replaces is not None and not isinstance(replaces, str):
        raise _BadRequest("replaces must be the token string being renewed")
    return replaces


def _ttl_from(body: dict) -> int:
    ttl = body.get("ttl", DEFAULT_TTL)
    if isinstance(ttl, bool) or not isinstance(ttl, int):
        raise _BadRequest("ttl must be an integer number of seconds")
    return ttl


def derive_endpoint(derived: DerivedTokens):
    """The route handler, bound to the server's derived-token store."""

    async def derive(request: Request) -> JSONResponse:
        kind = getattr(request.state, "token_kind", None)
        if kind not in (OWNER, SCOPED):
            return JSONResponse(
                {"error": "only an owner or scoped token may derive"}, status_code=403
            )
        try:
            body = await request.json()
        except ValueError:
            return JSONResponse({"error": "body must be JSON"}, status_code=400)
        caller = getattr(request.state, "grant", None)
        try:
            if not isinstance(body, dict):
                raise _BadRequest("body must be a JSON object")
            ttl = _ttl_from(body)
            replaces = _replaces_from(body)
            presented = request.headers.get("authorization", "").partition(" ")[2]
            by = _hash(presented)  # who derived it: only they may replace it later
            if kind == SCOPED:
                grant = _scoped_grant_from(body, caller, by)
                limit = SCOPED_LIVE_MAX
            else:
                grant = _grant_from(body)
                origin = origin_name(caller.name) if caller else None
                grant = dataclasses.replace(grant, origin=origin)
                limit = None
            token = derived.mint(grant, ttl, per_parent=limit, by=by, replaces=replaces)
        except _Wider as exc:
            return JSONResponse({"error": str(exc)}, status_code=403)
        except ValueError as exc:  # _BadRequest, or mint's ttl bounds
            return JSONResponse({"error": str(exc)}, status_code=400)
        except OverflowError as exc:
            return JSONResponse({"error": str(exc)}, status_code=429)
        logger.info("derived token %s (home=%s, ttl=%ds)", grant.name, grant.home, ttl)
        return JSONResponse({"token": token, "expires_in": ttl}, headers=_NO_STORE)

    return derive


def release_endpoint(derived: DerivedTokens):
    """``POST /token/release``: a derived token ends itself."""

    async def release(request: Request) -> Response:
        if getattr(request.state, "token_kind", None) != DERIVED:
            return JSONResponse({"error": "only a derived token may be released"}, status_code=403)
        derived.release(request.headers.get("authorization", "").partition(" ")[2])
        return Response(status_code=204)

    return release
