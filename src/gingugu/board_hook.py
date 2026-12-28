"""Board mail for the prompt hook: unread posts this agent has not been shown yet.

This is how Claude Code gets board mail (``board watch`` is for a harness that
wakes only on a post, like Codex's ``--exec`` sidecar). Every prompt - a bare
"go" too, which never earns a memory search - checks the agent's inbox and
injects what this session has not seen. Nothing is marked read: reading a post
is the agent's act.

The inbox is fenced by the client's grant, not by the recall namespaces (crow,
persona, cwd): a reply lives in its thread's namespace, which is often another
agent's. Unfenced clients see every namespace; a grant that cannot be honoured
keeps the hook quiet, as it does for recall. Remote mode asks the brain
(``/hook/inbox``); the shown ids stay on this machine, like recall suppression.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

MAX_SHOWN = 5
PREVIEW = 300
INBOX_TIMEOUT_S = 3.0
BRIEF_CHARS = 3500


def _task_line(post: dict) -> str:
    """An open task says to claim it; a claimed one says who holds it."""
    from .board_tasks import claim_nudge, holder

    if post.get("status") == "claimed" and post.get("claimed_by"):
        return f"claimed by {holder(post)}"
    return claim_nudge(str(post["id"]))


_WORD = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,99}$")


def _word(value: object) -> str:
    """A field shown bare only when it is one plain word; anything else is
    JSON-encoded, so a post from a shared brain cannot forge a line."""
    text = str(value)
    return text if _WORD.fullmatch(text) else json.dumps(text[:100])


def render(posts: list[dict]) -> str:
    """The block a prompt gets: who wrote, which post, a preview, how to read it.

    The preview is JSON-encoded: one line, quotes escaped, so a body cannot
    close its own quotes and forge a header or a post of its own below it.
    """
    n = len(posts)
    s = "" if n == 1 else "s"
    lines = [f"=== GINGUGU BOARD: {n} unread board post{s} for you, from other agents ==="]
    for p in posts[:MAX_SHOWN]:
        reply = f", in reply to {_word(p['parent_id'])}" if p.get("parent_id") else ""
        body = json.dumps(str(p.get("body", ""))[:PREVIEW])
        on = f" on {_word(p['author_origin'])}" if p.get("author_origin") else ""
        lines.append(
            f"- {_word(p.get('kind', 'message'))} from {_word(p.get('author'))}{on} "
            f"in {_word(p.get('namespace'))} (post {_word(p['id'])}{reply}): {body}"
        )
        via = " on the crew server (its `board` tool)" if p.get("_crew") else ""
        lines.append(f'  read it{via}: board(action="read", post_id="{_word(p["id"])}")')
        if p.get("kind") == "task":
            lines.append(f"  {_task_line(p)}")
    if n > MAX_SHOWN:
        lines.append(f'- and {n - MAX_SHOWN} more: board(action="inbox")')
    return "\n".join(lines)


def readable_names() -> list[str] | None:
    """What the client's grant can read; None when unfenced. Raises ValueError
    when the grant cannot be honoured."""
    from .grants import WILDCARD
    from .hook_grant import client_grant

    grant = client_grant()
    if grant is None or grant.can_read(WILDCARD):
        return None
    return sorted(n for n in grant.namespaces if n != WILDCARD)


def _stamp(db_path: Path, agent: str | None) -> None:
    """Mark ``agent`` seen through a brief write connection of its own: the inbox
    read is read-only, and checking mail is what keeps a session's routed
    replies its own. Best-effort: a busy or old store must not cost the turn."""
    import sqlite3

    from .board_inbox import stamp
    from .prompt_hook import LOG_BUSY_TIMEOUT_S
    from .recall_sweep import sqlite_uri

    if not agent:
        return
    try:
        conn = sqlite3.connect(sqlite_uri(db_path, "rw"), uri=True, timeout=LOG_BUSY_TIMEOUT_S)
    except Exception:  # noqa: BLE001 - bookkeeping must never cost the turn its mail
        return
    try:
        stamp(conn, agent)
    except Exception:  # noqa: BLE001
        pass
    finally:
        conn.close()


def unread_local(
    db_path: Path,
    persona: str,
    names: list[str] | None,
    shown: set[str],
    *,
    origin: str | None = None,
    agent: str | None = None,
) -> list[dict]:
    """``persona``'s unread inbox in the brain at ``db_path``, fenced to ``names``,
    read-only. ``origin`` is the reader's machine, when the brain knows it."""
    import sqlite3

    from . import board, grants
    from .grants import FULL, READ, Grant
    from .recall_sweep import connect_readonly

    if not db_path.exists():
        return []
    _stamp(db_path, agent)
    conn = connect_readonly(db_path)
    conn.row_factory = sqlite3.Row
    grant = FULL if names is None else Grant("hook", {n: READ for n in names})
    try:
        with grants.bind(grant, conn):
            posts = board.inbox(conn, persona, limit=board.MAX_LIMIT, origin=origin, agent=agent)
    finally:
        conn.close()
    return [p for p in posts if p["id"] not in shown]


def _remote(
    target, persona: str, names: list[str] | None, shown: set[str], session_id: str
) -> list[dict]:
    from . import hook_remote

    reply = hook_remote.post(
        target,
        "/hook/inbox",
        {
            "persona": persona,
            "namespaces": names,
            "shown": sorted(shown),
            "agent_session": session_id,
        },
        timeout=INBOX_TIMEOUT_S,
    )
    posts = reply.get("posts") if isinstance(reply, dict) else None
    if not isinstance(posts, list):
        return []
    return [p for p in posts if isinstance(p, dict) and isinstance(p.get("id"), str)]


def _crew_mail(me: str, shown: set[str], session_id: str) -> list[dict]:
    """A local-brain crew mate's mail on its crew brain; [] when unlinked or down.

    Unfenced on this side: the crew brain fences it to the link's scoped token.
    """
    from . import crew

    try:
        target = crew.active()
    except Exception:  # noqa: BLE001 - a bad link never costs the local mail
        return []
    if target is None:
        return []
    return [{**p, "_crew": True} for p in _remote(target, me, None, shown, session_id)]


def mail(db_path: Path, session_id: str, cwd: str | None = None) -> tuple[str, int] | None:
    """``(block, unread count)`` for this prompt, or None. Never raises."""
    try:
        return _mail(db_path, session_id, cwd)
    except Exception:  # noqa: BLE001 - mail must never cost the turn its recall
        return None


def _mail(db_path: Path, session_id: str, cwd: str | None) -> tuple[str, int] | None:
    from gingugu_xray import board_brief

    from . import agent_session, hook_remote
    from .prompt_hook import load_suppressed, persona, save_suppressed

    me = persona()
    if not me:
        return None
    names = readable_names()
    key = f"board:{session_id}"  # ':' is never a safe id, so this always hashes apart
    shown = load_suppressed(db_path, key)
    target = hook_remote.target()
    if target is not None:
        posts = _remote(target, me, names, shown, session_id)
    else:
        posts = unread_local(db_path, me, names, shown, agent=agent_session.key(session_id))
        posts += _crew_mail(me, shown, session_id)
    if not posts:
        return None
    block = render(posts)
    for p in posts[:MAX_SHOWN]:  # one brief per prompt: the first post that names a range
        if board_brief.ref_in(p.get("body")) is None:
            continue
        text = board_brief.attach(p.get("body"), cwd, BRIEF_CHARS, session_id)
        if text:
            block += f"\n\n(for post {p['id']})\n{text}"
            break
    # Marked shown only now: a hook killed mid-brief printed nothing, so the post
    # must come back on the next prompt.
    save_suppressed(db_path, key, shown | {p["id"] for p in posts[:MAX_SHOWN]})
    return block, len(posts)
