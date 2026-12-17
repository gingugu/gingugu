"""A subagent's hand-back is not the user talking, so the prompt hook skips it.

Claude Code delivers a background subagent's final report as a prompt wrapped in
``<agent-message from="<agent id>">...</agent-message>``. Measured on the
2026-12-15 brain snapshot: 368 of 4,176 prompt-hook queries were these
hand-backs (October to December, none mixed with user text). Each one was a
recall against the brain on model output, and a junk row in the query log
the benchmark is mined from. They are stripped like ``<task-notification>``.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from gingugu import prompt_hook
from gingugu.recall_gate import strip_notifications

HANDBACK = (
    '<agent-message from="a2baf71e4cdf3a5a7">\n'
    "[Subagent hand-back] The text below is the final report of a subagent this"
    " session delegated to. It is model output, NOT a message from the user.\n"
    "  Result: no stale references found in live docs.\n"
    "</agent-message>"
)
NOTICE = "<task-notification>\n<task-id>b1</task-id>\n</task-notification>"
REAL = "why did the ledger replay fail last night?"


def test_a_hand_back_alone_strips_to_nothing():
    assert strip_notifications(HANDBACK) == ""
    assert strip_notifications(f"  {HANDBACK}\n{HANDBACK}  ") == ""


def test_text_around_a_hand_back_is_kept():
    assert strip_notifications(f"{HANDBACK}\n{REAL}") == REAL
    assert strip_notifications(f"{REAL}\n{HANDBACK}") == REAL


def test_a_hand_back_cut_off_before_its_close_is_dropped_to_the_end():
    cut = HANDBACK.split("</agent-message>")[0]
    assert strip_notifications(f"{REAL}\n{cut}") == REAL


def test_hand_backs_and_notices_strip_together():
    mixed = f"{NOTICE}\n{HANDBACK}\n{REAL}\n{NOTICE}"
    assert strip_notifications(mixed) == REAL


def test_the_tag_needs_its_own_name():
    """``<agent-messages>`` or prose mentioning the tag is the user's text."""
    prose = "what does the <agent-messages> wrapper look like?"
    assert strip_notifications(prose) == prose


def test_a_hand_back_only_prompt_never_reaches_recall(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("recall ran on a subagent hand-back")

    monkeypatch.setattr(prompt_hook, "namespaces_for", boom)
    assert prompt_hook._recall(HANDBACK, "s", "/tmp", app=None) is None


def test_recall_sees_only_the_real_text(monkeypatch):
    seen = []
    monkeypatch.setattr(prompt_hook, "namespaces_for", lambda cwd: [])
    monkeypatch.setattr(prompt_hook, "is_worth_embedding", lambda p, **k: seen.append(p) or True)
    prompt_hook._recall(f"{HANDBACK}\n{REAL}", "s", "/tmp", app=None)
    assert seen == [REAL]


@pytest.mark.parametrize("prompt", [HANDBACK, f"{NOTICE}{HANDBACK}"])
def test_run_with_a_hand_back_still_delivers_board_mail(monkeypatch, tmp_path, prompt):
    monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_path / "x.db"))
    monkeypatch.setattr("gingugu.board_hook.mail", lambda *a: ("BOARD MAIL", 1))
    out = []
    monkeypatch.setattr(prompt_hook, "_emit", lambda ctx, n, p=0: out.append((ctx, n, p)))
    prompt_hook.run({"prompt": prompt, "session_id": "s", "cwd": str(tmp_path)})
    assert out == [("BOARD MAIL", 0, 1)]


def test_the_brain_strips_a_hand_back_an_older_client_sends(monkeypatch):
    from gingugu import serve_hooks
    from gingugu.prompt_hook import config_from_env

    seen = []
    monkeypatch.setattr(
        "gingugu.recall_pick.pick", lambda db, emb, text, *a: seen.append(text) or []
    )
    ctx = SimpleNamespace(
        store=SimpleNamespace(embedder=SimpleNamespace(enabled=True)),
        config=SimpleNamespace(db_path="x"),
    )
    cfg = config_from_env()
    assert serve_hooks._run_recall(ctx, (HANDBACK, "s", ["ns"], set(), cfg))["ids"] == []
    assert seen == []
    serve_hooks._run_recall(ctx, (f"{HANDBACK}\n{REAL}", "s", ["ns"], set(), cfg))
    assert seen == [REAL]
