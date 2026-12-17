---
description: We're sinking the ship matey! Grab what you need and jump in the lifeboat!
---

## Sink the Ship

I'm about to end this session. Before it's gone, save everything worth keeping.

## Grab what you can, not just what you need

Use Gingugu to save everything you can from this session - for the repo and for
yourself. Don't just save what you think is important; save the decisions, bugs,
patterns, outcomes, and lessons. Unsaved sessions vanish.

Then wire the new memories with `memory_relate` - selectively. An edge is worth
writing only when it records something search cannot infer: what this memory
**supersedes**, **contradicts**, was **caused_by**, or belongs under. Topical
similarity is already handled by recall, so skip `related_to` unless a real
connection exists that no other type describes. A few precise edges beat a dense
mesh of vague ones.

## Leave a resume note

Finish with ONE resume note for the repo: what shipped, what is open, what comes
next. Tag it `resume,start-here,session-end` and relate it **supersedes** the
previous resume note. The next session's `memory_context` serves the newest such
note in its own `resume` field; a note missing `resume` or `start-here` is just
another memory and will not be served there.
