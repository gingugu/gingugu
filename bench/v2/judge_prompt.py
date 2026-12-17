"""The relevance judge's prompt (bench v2).

Owned by the main thread, not generated: the prompt IS the labelling standard,
so changing it changes every label. Bump ``PROMPT_VERSION`` on any edit to the
text below - the judge cache keys on it, so old grades are never silently mixed
with grades given under a different standard.

The LLM grades the benchmark, never the memory. Retrieval itself stays pure
math; this only builds the answer key it is measured against.
"""

from __future__ import annotations

PROMPT_VERSION = "v2"

# How a question reached the brain changes what "useful" means, so the judge is
# told which kind of asker it is grading for.
ASKER = {
    "A": (
        "An AI coding agent sent this as a search query to its long-term memory "
        "while working. Judge whether each memory would have helped the agent "
        "with what it was looking for at that moment."
    ),
    "B": (
        "A human sent this message to their AI coding agent. The agent's memory "
        "system can quietly surface memories next to the message. Judge whether "
        "each memory would have helped the agent respond to or act on THIS "
        "message. Grade 2 only if seeing the memory would change or materially "
        "improve what the agent does next; a merely similar past situation is 1 "
        "at most. Chit-chat, thanks, approvals and greetings usually need no "
        "memory at all: grade 0 everywhere is a correct and common answer."
    ),
    "C": (
        "An AI coding agent asked its memory for the CURRENT state of something. "
        "A memory that was later replaced or corrected is not the answer even if "
        "it is on topic: grade it 1 at most, and grade the up-to-date one 2."
    ),
    "D": (
        "An AI coding agent searched its memory with this phrase. Judge whether "
        "each memory is what the phrase is looking for."
    ),
}

TEMPLATE = """You are grading search results for a memory system. Be strict and consistent.

{asker}

Asked at: {asked_at}
Query:
<<<
{query}
>>>

Candidate memories (each was written on the date shown):
{candidates}

Grade EVERY candidate:
2 = directly answers or is exactly what the query needs
1 = on topic and useful background, but not the answer
0 = not useful here

Rules:
- Judge each memory on its own merit; the order shown means nothing.
- A memory written AFTER the asked-at time could not have been seen then: grade it 0.
- Do not reward a memory for sharing keywords with the query if it would not help.

Reply with ONLY this JSON, no prose:
{{"grades": {{{example}}}}}"""

CANDIDATE = """[{alias}] ({type}, {namespace}, written {created_at})
{title}
{content}
"""
