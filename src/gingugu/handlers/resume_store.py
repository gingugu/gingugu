"""``memory_store``'s side of the resume-note contract; ``context_resume`` is the
read side.

``memory_context`` serves a namespace's resume note by identity: tagged BOTH
``resume`` and ``start-here``, resolved to its supersedes head. Asking the writer
to remember two tags and look up the previous note's id by hand failed in
practice (a sink note tagged ``resume`` alone was never served), so
``resume=True`` does both here, and a half-tagged note is flagged on write.
"""

from __future__ import annotations

from ..context_resume import RESUME_TAGS, find_resumes
from ..models import RelationType
from ..relations import RelationManager

_RESUME, _START_HERE = RESUME_TAGS

HALF_TAGGED = (
    "tagged `resume` without `start-here`: memory_context will NOT serve this as "
    "the namespace's resume note. If it is one, store it with resume=True (adds "
    "both tags and supersedes the current resume), or add `start-here` with "
    "memory_update."
)


def with_resume_tags(tags: list[str]) -> list[str]:
    """The caller's tags plus both resume tags, order kept, no duplicates."""
    return list(dict.fromkeys([*tags, *RESUME_TAGS]))


def current_head(conn, namespace_id: str) -> str | None:
    """The namespace's served resume note now. Call BEFORE storing the new one."""
    heads, _ = find_resumes(conn, [namespace_id])
    return heads.get(namespace_id)


def supersede_previous(conn, memory_id: str, previous_id: str | None) -> dict:
    """Relate the new resume note **supersedes** the one it replaces."""
    if previous_id is not None:
        RelationManager(conn).relate(
            source_id=memory_id, target_id=previous_id, relation_type=RelationType.SUPERSEDES
        )
    return {"supersedes": previous_id}


def half_tagged_warning(stored_tags: list[str]) -> str | None:
    """A warning when stored (normalized) tags make a resume note that won't be served."""
    tags = set(stored_tags)
    return HALF_TAGGED if _RESUME in tags and _START_HERE not in tags else None
