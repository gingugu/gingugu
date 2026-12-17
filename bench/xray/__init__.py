"""X-ray self-test: run every ``code_xray`` answer on a checkout and score it.

The unit tests pin each X-ray module's behaviour on fixtures. They cannot say
whether the answers are RIGHT on a real repository, because the failures that
matter - a false "unreachable", a "never read" env var that is read through a
helper, a route parser that sees nothing - only show up on real code. This
harness is that check, run on gingugu itself:

    uv run python -m bench.xray --out bench/local/xray-before.json
    # ... change X-ray ...
    uv run python -m bench.xray --out bench/local/xray-after.json \\
        --compare bench/local/xray-before.json

``metrics.collect`` runs the same in-process ``answer()`` functions the MCP tool
calls and records counts, flagged names and response sizes. ``checks`` is the
answer key: facts about gingugu verified by hand (grep, reading the source),
each a pass or a fail. ``--compare`` prints both runs side by side.

Nothing is stored in the brain. The answers do write the usual hook caches in
the data dir, exactly as the tool does.
"""
