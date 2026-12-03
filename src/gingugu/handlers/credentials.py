"""Credential vault tool handlers: store / get / list / delete.

``credential_delete`` needs a confirmation (see ``confirm``): the caller's
``confirm=true``, or the user's in a dialog when it is omitted. No
``from __future__ import annotations``: ``Resolve(_ask_delete)`` names a closure.
"""

import json
import logging
from typing import Annotated

from mcp.server.elicitation import ElicitationResult
from mcp.server.mcpserver import Context
from mcp.server.mcpserver.resolve import Resolve

from .. import confirm as confirmation
from .. import destructive
from ..credentials import CredentialVault
from . import ServerContext
from .helpers import _err

logger = logging.getLogger(__name__)


def register(mcp, ctx: ServerContext) -> None:
    vault = CredentialVault(ctx.conn)

    def _exists(service_name: str, field_name: str | None) -> bool:
        """From the metadata alone: never touches the keychain."""
        entry = next((e for e in vault.list(False) if e["service_name"] == service_name), None)
        if entry is None or field_name is None:
            return entry is not None
        return field_name in entry["non_secret_fields"] or field_name in entry["secret_field_names"]

    async def _ask_delete(
        ctx_: Context,
        service_name: str,
        confirm: bool | None = None,
        field_name: str | None = None,
    ) -> object:
        if confirmation.fenced(ctx, "credential_delete") is None:
            return confirmation.FENCED
        if not _exists(service_name, field_name):
            return confirmation.NOT_NEEDED  # the body answers "not found" before the answer
        shown = confirmation.shown
        target = (
            f"field {shown(field_name)} of {shown(service_name)}"
            if field_name
            else shown(service_name)
        )
        return confirmation.ask(
            ctx_,
            f"Permanently delete credential {target} from this machine's keychain? "
            "This cannot be undone.",
            ctx.transport,
            confirm,
            destructive.gate(
                ctx,
                "credential_delete",
                {"service_name": service_name, "field_name": field_name},
            ),
        )

    def _write_into(service_name: str, field_list, into: str, reveal: bool) -> dict:
        if reveal:
            return _err("into and reveal cannot be combined")
        if ctx.transport != "stdio":
            # Over HTTP the path would be on the SERVER's disk: useless to a
            # remote caller, and an arbitrary-file-write for any token holder.
            return _err("into is not available under `gingugu serve`")
        if not field_list or len(field_list) != 1:
            return _err("into needs exactly one secret field in `fields`")
        try:
            result = vault.write_secret(service_name, field_list[0], into)
        except (LookupError, ValueError, RuntimeError) as exc:
            return _err(str(exc))
        return {"ok": True, **result}

    @mcp.tool()
    def credential_store(
        service_name: str,
        fields: str,
        description: str | None = None,
        expires_at: str | None = None,
    ) -> dict:
        """Store or update a credential bundle (API keys, tokens, passwords) securely.
        Secret fields are written to the OS keychain; non-secret fields are stored in
        the database. Use instead of environment variables for credentials that need to
        be accessible to the agent across sessions.

        ``fields`` is a JSON object mapping field names to objects with "value" (required)
        and "is_secret" (optional, defaults true). ``expires_at`` is an optional ISO 8601
        datetime for expiry tracking. ``description`` is a human-readable label for the
        service. Example fields: {"api_token": {"value": "sk-...", "is_secret": true}}."""
        try:
            try:
                parsed = json.loads(fields)
            except json.JSONDecodeError as exc:
                return _err(f"fields must be valid JSON: {exc}")
            if not isinstance(parsed, dict) or not parsed:
                return _err("fields must be a non-empty JSON object")
            result = vault.store(
                service_name=service_name,
                fields=parsed,
                description=description,
                expires_at=expires_at,
            )
            return {"ok": True, **result}
        except Exception as exc:
            logger.exception("credential_store failed")
            return _err(f"credential_store failed: {exc}")

    @mcp.tool()
    def credential_get(
        service_name: str,
        fields: str | None = None,
        reveal: bool = False,
        into: str | None = None,
    ) -> dict:
        """Retrieve a stored credential bundle. Secret values are REDACTED by default
        (``{"is_secret": true, "redacted": true}``) so they never enter the transcript;
        non-secret fields are returned as-is. Returns an error if the service is not
        found — use credential_list first to discover available services.

        To USE a secret, pass ``into`` - an absolute path - with exactly one secret
        field in ``fields``. The raw value (no trailing newline) is written to that
        file with mode 0600 and the response carries only the path, never the value;
        read it with e.g. ``$(cat /path)``. Not available under ``gingugu serve``.

        ``reveal=True`` returns secret values inline. Every use puts the secret in
        the transcript and any tool logs, so prefer ``into``. Cannot be combined
        with ``into``. Not available under ``gingugu serve``.

        ``fields`` is an optional comma-separated list of field names to retrieve —
        omit to return all fields."""
        try:
            field_list = [f.strip() for f in fields.split(",") if f.strip()] if fields else None
            if into is not None:
                return _write_into(service_name, field_list, into, reveal)
            if reveal and ctx.transport != "stdio":
                # An inline secret over HTTP leaves the serve host unlogged, and
                # no token, the owner's included, makes that safe. The proxy
                # already refuses it; this closes the direct-client path.
                return _err(
                    "reveal is not available under `gingugu serve`; "
                    "read secrets through a stdio server on the machine that holds them"
                )
            bundle = vault.get(service_name, field_list, reveal=reveal)
            if bundle is None:
                return _err(f"service {service_name!r} not found")
            return {"ok": True, "service": bundle}
        except Exception as exc:
            logger.exception("credential_get failed")
            return _err(f"credential_get failed: {exc}")

    @mcp.tool()
    def credential_list(check_expiry: bool = True) -> dict:
        """List all stored credential services and their non-secret fields. Does NOT
        access the OS keychain — safe to call for discovery without triggering keychain
        prompts. Shows expiry status and flags expired or soon-to-expire credentials.
        Secret field values are never returned; use credential_get to retrieve secrets.

        ``check_expiry=False`` skips expiry calculation for faster results."""
        try:
            services = vault.list(check_expiry=check_expiry)
            return {"ok": True, "count": len(services), "services": services}
        except Exception as exc:
            logger.exception("credential_list failed")
            return _err(f"credential_list failed: {exc}")

    @mcp.tool()
    def credential_delete(
        service_name: str,
        confirm: bool | None = None,
        field_name: str | None = None,
        answer: Annotated[ElicitationResult[confirmation.Confirm], Resolve(_ask_delete)] = None,
    ) -> dict:
        """Permanently remove a credential service or a single field. Secret data is
        deleted from the OS keychain. This action is irreversible — there is no
        soft-delete for credentials. Use credential_list first to confirm what exists.

        Ask the user first and pass ``confirm=true`` once they agree;
        ``confirm=false`` refuses. Omitted, a client that can show a dialog asks the
        user there.
        ``field_name`` deletes only that field from the service; omit to delete the
        entire service and all its fields."""
        try:
            target = field_name or service_name
            if not _exists(service_name, field_name):
                return _err(f"nothing deleted; {target!r} not found")
            refused = confirmation.refusal(answer, f"deleting credential {target!r}")
            if refused is not None:
                return _err(refused)
            ok = vault.delete(service_name, field_name)
            if not ok:
                target = field_name or service_name
                return _err(f"nothing deleted; {target!r} not found")
            return {
                "ok": True,
                "deleted": field_name or service_name,
                "scope": "field" if field_name else "service",
            }
        except Exception as exc:
            logger.exception("credential_delete failed")
            return _err(f"credential_delete failed: {exc}")
