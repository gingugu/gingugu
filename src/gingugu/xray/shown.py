"""What X-ray has told a session, and forgetting it after a compaction.

Each X-ray hook says a thing once per session and leaves a record
(``hook_common.claim_path``) so it is not said twice. Compaction drops the text
and keeps the session id, so the records must go too: otherwise a file read before
it counts as seen and a blind edit of it passes in silence. Run by
``gingugu hook compact``.
"""

from __future__ import annotations

import shutil
from pathlib import Path

from . import hook_common

# The record means "the agent was told this": worth saying again.
TOLD = (
    "xray-map",
    "xray-read",
    "xray-shown",
    "xray-edit",
    "xray-literal",
    "xray-docs-edit",
    "xray-links-edit",
    "xray-env-edit",
    "xray-tables-edit",
    "xray-routes-edit",
    "xray-deps-edit",
    "xray-surface-edit",
    "xray-surface-skip",
    "xray-board-nudge",
)
# Working state, true whatever the agent remembers: the repos it touched, the
# snapshot a running command is compared with, a build that never finished.
WORKING = ("xray-repos", "xray-bash", "xray-build")


def forget(state_dir: Path, session_id: str) -> None:
    """Drop the session's ``TOLD`` records. Never raises; a link is not followed."""
    for prefix in TOLD:
        # Any key: the records of one kind share the session's directory.
        records = hook_common.claim_path(state_dir, prefix, session_id, Path("/")).parent
        shutil.rmtree(records, ignore_errors=True)
