# Project Status

_Last updated: 2026-12-30 (0.71.2 released; dream idle gate: a board inbox read is not use, `fix/dream-idle-gate-board-inbox`, unreleased; macOS tests run locally, CI is Linux and Windows, `chore/ci-macos-local`, unreleased; 0.71.1 released; 0.71.0 released; X-ray 0.2: Rust and the surface follow into dependencies, `feature/xray-0.2`, unreleased; security hardening: token-file lock, Explorer headers, pinned actions, `fix/security-hardening`, unreleased; 0.70.1 released; positioning: "The brain your coding agents share", `docs/rebrand-positioning`, local, unreleased; 0.70.0 released; X-ray is the `gingugu-xray` package, `feature/xray-package`, unreleased; X-ray reaches gingugu through one module, `feature/xray-host-seam`, unreleased; 0.69.0 released; X-ray precision rounds, `feature/xray-precision`, unreleased; CI retries jobs GitHub never placed, `fix/macos-ci-retry`; X-ray records cleared at compaction, #261, unreleased; hook fixes for subfolder sessions and compaction, #260, unreleased; 0.68.0 released; claims close themselves, `feature/claims-self-close`, unreleased; RELEASED in 0.68.0; 0.67.0 released: `memory_store(resume=True)` + half-tagged resume warning; 0.66.0 released; prompt hook recalls through search() with a 0.836 score bar and retrieval rebuild #4 (phrase promotion, question words, bm25 weights), both in 0.66.0; 0.65.0 released; X-ray self-test: `unused`, `importers`, `summary`, overview `test_only`; inherited and field calls, constant and table routes, script-dir imports; env, tables, deps and entry fixes + the `bench/xray` harness; FTS query drops filler words; rebuild: RRF fusion k=10 / semantic 0.75; vectorized cosine scans)_

## In Flight

**The dream pass runs while agents watch the board (2026-12-30, `fix/dream-idle-gate-board-inbox`, unreleased; RELEASED in 0.71.2).** The rebuild board's idle-gate row. Measured on the brain host: the `activity` heartbeat was stamped by `board_` exactly every 300 s, which is `board_watch_remote.REFRESH_S`, the idle re-read of a remote `gingugu board watch`. Every tool call stamped the heartbeat, so one live watcher capped idleness at 5 minutes against the 20-minute gate, and `gingugu dream --if-idle` skipped every run (80-122 s "last used" between 04:15 and 06:45 with nobody working). `activity.counts_as_use` now exempts exactly one call, `board` with `action="inbox"`; the wrapper in `handlers/__init__.py` stamps everything else, as before. Brain-side only: watchers already running need no upgrade. Tests: `test_activity_board_inbox.py` (14: the read leaves the heartbeat alone, three polls leave the gate open, post and unknown action still stamp, recall still stamps, the predicate's table).

**macOS tests run locally; CI is Linux and Windows (2026-12-30, `chore/ci-macos-local`, unreleased; RELEASED in 0.71.2).** The `macos-latest` cell is out of `ci.yml`: GitHub is short of arm64 macOS runners (actions/runner-images#15291, open, capacity acknowledged 2026-11-20, no date given), and the cell spent most runs waiting 15 minutes for a machine it never got. The macOS suite now runs on an Apple Silicon Mac before every push (`uv run --python 3.13 pytest -n auto`), written into `.ai/standards/01-code-and-testing.md` and step 2 of `/creating-pr`. `rerun-unstarted.yml`, `scripts/rerun_unstarted.py` and `test_rerun_unstarted.py` are removed with the job they retried. `main` has no required status checks, so no branch setting changes. The cell returns when that issue is closed as resolved (general board row 7).

**gingugu-xray 0.2.1 required (2026-12-30, on `main`, unreleased; RELEASED in 0.71.1).** `pyproject.toml` requires `gingugu-xray>=0.2.1,<0.3` and `uv.lock` holds 0.2.1: X-ray's TS/JS linker keeps a package's call graph when values are defined in terms of each other (found scanning gingugu's own dependencies; `vite`'s bundle went from no call graph to 3,288 edges). No gingugu source change.

**X-ray 0.2: Rust, and the surface map follows calls into dependencies (2026-12-29, `feature/xray-0.2`, unreleased; RELEASED in 0.71.0).** `pyproject.toml` requires `gingugu-xray>=0.2,<0.3` (0.2.0 on PyPI, 2026-12-29; `tree-sitter-rust` arrives through it). Nothing in this repo's host side changed: `code_xray` `surface` returns the package's `beyond` block as is, and the hooks call the package. Docs name Rust wherever the X-ray languages are listed (`README.md`, `AGENTS.md`, `docs/architecture.md`, `.ai/memory.md`, `.ai/specs/*`, `.ai/standards/03-xray.md`, the `code_xray` tool description in `handlers/xray_doc.py`), the README's surface paragraph describes the follow and `MEMORY_XRAY_BEYOND`, and its route frameworks list adds axum, actix-web and rocket. X-ray's own change history is in `gingugu/gingugu-xray` (#4, #6, #7). Full suite green on 0.2.0.

**Positioning: "The brain your coding agents share" (2026-12-28, `docs/rebrand-positioning`, local branch, unreleased; RELEASED in 0.70.1).** Approved 2026-12-28. Copy only: no code path, tool name, package or repository changes. The category line moves from "long-term memory for AI coding agents" to "The brain your coding agents share", with "One brain. Every agent. Every session." under it and "Gingugu runs locally. Deterministic rules, not an LLM, decide how memories rank." as the third line. Five pillars organise the copy: Memory, Understanding, Experience, Governance, Coordination. Six named parts: Brain, X-ray, Dream, Guard, Crew, Explorer (names for existing parts; X-ray alone is its own package). Public copy names no other product. Touched: `README.md` (headline, Why Gingugu), `pyproject.toml` description (reaches PyPI at the next release), `src/gingugu/__init__.py` docstring, `cli_usage.py` first line, `AGENTS.md`, `CLAUDE.md`, `docs/architecture.md`, `.ai/memory.md`, `.ai/specs/product-spec.md`. The site carries the same copy on its own `docs/rebrand-positioning` branch. Not done here: the GitHub repository description and the Glama listing.

**README template in the repo (2026-12-27, `main`, unreleased; RELEASED in 0.70.0).** `docs/templates/readme-template.md` holds the project README template; `CLAUDE.md` (Conventions) and `AGENTS.md` (Documentation Standards) tell every session a new README follows it as is. The same file and rule went into `gingugu-xray` and `gingugu.com`. `*.code-workspace` is git-ignored.

**X-ray split, steps 2 and 3: X-ray is the `gingugu-xray` package (2026-12-27, `feature/xray-package`, unreleased; RELEASED in 0.70.0).** Step 2: `gingugu/gingugu-xray` is a public repository holding X-ray with its history (398 commits extracted with `git filter-repo` from `src/gingugu/xray/` and the X-ray tests, plus one that makes it a package). Import name `gingugu_xray`, command `gingugu-xray`, own CI and trusted-publishing release workflow; 157 test modules pass there with no gingugu installed (2234 tests). Step 3, this branch: gingugu's copy is deleted (`src/gingugu/xray/`, 129 modules) along with the test modules that test X-ray alone; `pyproject.toml` depends on `gingugu-xray>=0.1,<0.2` and drops the tree-sitter grammars, which the package brings. Gingugu keeps everything that needs a brain: `xray_host.py` (the answers X-ray's `host` asks for), `handlers/xray.py` + `handlers/xray_doc.py` (`code_xray`), `proxy_xray.py`, `migrations/xray.py` (the snapshot tables stay in the memory DB), every hook entry point, `bench/xray`, and the tests that exercise X-ray through the server, proxy, DB and hooks. Shared test fixtures those tests need live in `tests/xray_helpers_*.py` (9 files), beside `tests/drift_fixtures.py`, `tests/xray_incremental_fixtures.py` and `tests/xray_lang_fixtures.py`. `bench/xray/key.json` lost its dead-code fixture that lived in X-ray and lists `/hook/scars` as reaching no sink in this repo (its query runs in the package, which X-ray does not read into); the self-test scores 25/28, the same three failures as `main` (V3, V5, U5). `tests/test_xray_host_fence.py` now holds gingugu's side of the door: every question has an answer, and no copy of X-ray grows back. `gingugu-xray` 0.1.0 is on PyPI (2026-12-27) and `uv.lock` resolves it from there. `scripts/release.py` preflight refuses to release while any `[tool.uv.sources]` block exists (`check_sources`, test in `tests/test_release_scripts.py`), since the published wheel would name a dependency PyPI does not serve. Docs keep X-ray's `xray/<module>` names: they now name modules of the package.

**X-ray split, step 1: one door between X-ray and gingugu (2026-12-27, `feature/xray-host-seam`, unreleased; RELEASED in 0.70.0).** X-ray is moving to its own repository, `gingugu/gingugu-xray`, as a gingugu add-on: gingugu will depend on the package, so hooks, `gingugu xray` and `code_xray` keep working unchanged, and X-ray keeps its snapshots in the gingugu DB. Three steps: (1) this one, (2) the new repository and package, (3) gingugu drops its copy and imports the package. Step 1 makes the move a rename: every question X-ray asks of gingugu now goes through `xray/host.py` and is answered by `xray_host.py` (the `gingugu xray` command moved inside the package as `xray/cli.py`) - the state directory beside the memory DB, the running version (parse-cache header), the checkout's project namespace, a file's scar hits (grant, remote brain or local DB), and the namespace grant checks the snapshot store makes. `xray/util.py` holds the two spellings X-ray shares with gingugu (`utcnow_iso`, `safe_session`). No other module under `xray/` imports from outside the package; `tests/test_xray_host_fence.py` (19) parsed every X-ray file and failed on the first import that left it (that check moved to `gingugu-xray` with the code; see the entry above). Only with gingugu not installed does X-ray answer for itself: an `xray-state` directory of its own (under an absolute `GINGUGU_XRAY_STATE`, else the platform data dir), no scars, no grant to refuse. A gingugu that cannot supply `xray_host` raises, so a broken install never opens the grant fence. No behaviour change, no migration, no CHANGELOG entry.

**X-ray precision rounds: TS/Go reach, surface map and unused labels (2026-12-18..19, `feature/xray-precision`, unreleased; RELEASED in 0.69.0).**
Three rounds, built 2026-12-17..19 and landed 2026-12-27: the fix round (`.ai/plans/xray-fix-round-2026-12-18.md`),
the TS/Go round (`.ai/plans/xray-tsgo-round-2026-12-18.md`) and two precision rounds scored by blind
reviewers on eleven public repos X-ray was never tuned on, 20 claims per class. Six of eleven claim
classes reach precision >= 0.90 with a Wilson lower bound >= 0.70 (tests only 0.95, route edge 0.95,
catch-all 1.00, first path 0.95, interface paths 0.95, typed ORM first calls 1.00). Below the bar:
by-value paths 0.84, unserved routes 0.84, maybe external 0.75. Surface paths read "may reach"; an
entry with no path reads "no path to a sink found (reach may be incomplete)" and is scored as recall,
not gated. `EXTRACTOR_VERSION` 22 (caches re-extract once). Specs first, a minion per unit, a blind
check per unit before merge. Further X-ray work is parked (board, 2026-12-19) until use of
`surface` and `unused` is measured.

**CI retries a job GitHub never gave a machine (2026-12-24, `fix/macos-ci-retry`; RELEASED in 0.69.0).**
17 of the last 30 CI runs were cancelled at 15 minutes with no macOS runner: GitHub is short
of arm64 Macs (actions/runner-images#15291, open, no ETA). Pinning `macos-15` draws on the
same short supply, and the Intel images are out because `onnxruntime` and `cryptography`
ship no x86_64 macOS wheels at our versions. `rerun-unstarted.yml` runs
`scripts/rerun_unstarted.py`, which re-runs such a job up to 5 times and leaves real
failures, hand-cancelled runs and fork PRs alone. It only acts once it is on `main`; delete both when
the shortage ends. Tests: `test_rerun_unstarted.py`. **Removed 2026-12-30** with the macOS cell
(see the top entry).

**X-ray speaks again after compaction (2026-12-24, `fix/xray-compaction`, merged in #261, unreleased; RELEASED in 0.69.0).**
X-ray's per-session claims outlived compaction like the recall and tripwire lists did, so a
file read before one counted as seen and a blind edit of it passed in silence.
`gingugu hook compact` now also calls `xray/shown.forget`: 14 told-once kinds cleared, 3
working-state kinds kept (`xray-repos`, `xray-bash`, `xray-build`). A test fails when a new
claim prefix is in neither list. No template change. Tests: `test_xray_compaction.py`.

**Hooks: subfolder sessions and compaction (2026-12-23, `fix/hook-context-fixes`, merged in #260, unreleased; RELEASED in 0.69.0).**
A session started below the repo root used the subfolder as its project namespace
(`ui/` -> `ui`); `project_name` and its stdlib copy in `session_start.py.tmpl` now walk up
to the nearest `.git`, stopping at home. And the recall and tripwire "already shown" lists
outlived compaction; `session_start.py` now runs `gingugu hook compact` (`compact_hook.py`)
on `source: compact`. Template hash bumped, so a plain `gingugu init` refreshes stock
copies. `server.py` hook dispatch is a table now. Tests: `test_project_name.py`,
`test_compact_hook.py`; both also proven live through the shipped scripts on a throwaway brain.

**Open claims close themselves (2026-12-23, `feature/claims-self-close`, unreleased; rebuild; RELEASED in 0.68.0).**
The rebuild asked for the case to cut claims; measured on the bench brain it is a case to
fix them. 284 of 340 open claims were closed by hand, and the brain already held the
answer for 211. Now a later outcome in the namespace, or a superseding memory, closes a
claim on read (`claim_closing.py`; nothing stored, so it reopens when the cause is undone).
Two extraction fixes come first because closing depends on them: a repo's short name
qualifies a ref (93 refs re-keyed), and state is read from the ref's own clause. Schema 25
re-reads stored claims and carries hand closures to the corrected repo. Replayed on the
bench brain: open 56 -> 31, all 493 recorded closures kept, migration 2 s, and the
evidence behind the 84 refs closed by an outcome was read by hand. Tests: `test_claim_repo_short_names.py`,
`test_claim_state_reading.py`, `test_claim_self_closing.py`, `test_claim_rekey.py`.

**`harness` retires a stale user-level `sink-the-ship` (2026-12-23, `fix/user-skill-shadow`, stacked on `fix/resume-contract`, unreleased; RELEASED in 0.67.0).**
The second half of the stale-resume bug: `/sink-the-ship` loaded `~/.claude/skills/sink-the-ship`
(a stock 0.64 copy, fingerprint `a0c9be33`) over the repo's copy. gingugu installs that skill per
project only (`init --path ~` skips it), so nothing refreshed or removed the orphan, and neither
`harness --force` nor `init --path ~` fixed it. `bootstrap/harness_user_skills.py` runs in the
harness's user-level step: a stock copy (current or any `SHIPPED` previous) moves into
`~/.claude/gingugu-retired/skills/<name>` on a plain run, an edited one carrying our marker only with
`--force`, a foreign one is reported and kept; symlinks skipped; an earlier retirement never
overwritten (`.1`, `.2`). Also `rules_protocol.md.tmpl` gains the `resume` field / `max_chars`
sentence `AGENTS.md` carried by hand, which `--force` had stripped. Tests:
`tests/test_harness_user_skills.py`. Open: `scripts/fleet.py` does not run `harness`, so other
machines clean up only when someone runs it there.

**The server writes the resume note (2026-12-22, `fix/resume-contract`, unreleased; RELEASED in 0.67.0).**
`memory_context` kept serving the 12-19 resume over the 12-20 one: the 12-20 sink note was tagged
`resume` without `start-here`, and its `supersedes` edge pointed at a PR note, so `find_resumes`
never saw it. The resolver was right; the contract asked the writer for two tags and a hand-found
id. `memory_store(resume=True)` (`handlers/resume_store.py`) now adds both tags, reads the
namespace's current resume head BEFORE the insert, and relates the new note `supersedes` it
(response `resume: {supersedes: id|null}`). Without the flag, a stored tag set holding `resume` but
not `start-here` returns `resume_warning`. `/sink-the-ship` teaches `resume=True` (template
fingerprint bumped; the 0.65-0.66 stock copy refreshes on `init`). `memory_update` moved to
`handlers/update.py` to keep `memory.py` under 300 lines. No migration. Tests:
`tests/test_store_resume.py`, `tests/test_sink_the_ship_resume.py`.

**The prompt hook recalls through search() (2026-12-19, `feature/hook-gate-bench`, unreleased; rebuild; RELEASED in 0.66.0).**
The hook never called `search()`: `recall_pick.pick` ran its own cosine sweep + BM25 confirm + gate
(bar 0.78, margin 0.15), so no retrieval change reached it. `pick` now runs `search()` (default
weights, decay 0.01, fixed: the bar is calibrated on that formula) on the read-only connection and
injects the top hit that is not pinned, not `context`, not suppressed, when its composite score is
>= `recall_gate.DEFAULT_SCORE_BAR` (0.836). Top-1 only. `MEMORY_RECALL_HOOK_SCORE_BAR` and the
`/hook/recall` `score_bar` key override it; the client sends `score_bar` only when overridden.
Measured by `bench/v2/hook_sweep.py` on track B (600 real prompts, both arms time-boxed to
`asked_at`, Sonnet-graded): the old gate served a grade-2 memory on 25 prompts at 28% precision,
5.3 grade-0 picks per 100 prompts; no re-tune of bar/margin/lexical beat search() at any noise level.
search() at 0.836 with freshness taken at the prompt's own time: 74 served, 42%, 6.5 per 100.
Score anatomy on the bench: relevance (RRF, rank-relative) carries the signal, the confidence term is
a constant 0.35 (every top hit verified), top-1 cosine carries none (0.61 grade 2 vs 0.62 grade 0).
Known: relevance is relative, so a prompt with no true match can still clear the bar on a small fresh
brain; an `inferred` memory (confidence term 0.245) can rarely reach 0.836. `bench/v2/hook_gate.py`
reports the old gate against search() (its sweep is not time-boxed, which inflated its first numbers).
Tests: `tests/test_recall_pick_search.py`, `tests/test_recall_pick_e2e.py`, `tests/test_hook_remote_*`.

**Phrase promotion (2026-12-18, `feature/retrieval-rebuild4`, unreleased; rebuild #4; RELEASED in 0.66.0).**
`phrase_rank.reorder`: `search()` fetches the top 200 FTS rows, moves rows holding EVERY adjacent
query word pair (>= 2 pairs, filler-only pairs ignored) ahead of the rest in BM25 order, then cuts
the pool to 40. Any-pair and half-the-pairs variants lifted Track D but cost judged A/B/C MRR.
Measured vs 0.65.0 (95% CIs, every hit judged): Track D live MRR 0.463 -> 0.564 (+0.101
[+0.083, +0.118]); A/B/C and LongMemEval unchanged; +3.2 ms median. Tests: `tests/test_phrase_rank.py`,
`tests/test_bench_v2_knobs.py` (replica pinned to production).

**Question words as filler (2026-12-18, `feature/retrieval-rebuild4`, unreleased; rebuild #4; RELEASED in 0.66.0).**
`chunking.QUESTION_WORDS` join `FILLER_WORDS` in `QUERY_STOPWORDS` (FTS query and piece choice).
A/B/C MRR +0.015 [+0.008, +0.021]; track B (real prompts) MRR +0.033 [+0.017, +0.051]; Track D
-0.008; LongMemEval flat within CIs (multi-session all@10 -0.025, inside the CI). Tests:
`tests/test_question_stopwords.py`.

**BM25 column weights (2026-12-18, `feature/retrieval-rebuild4`, unreleased; rebuild #4; RELEASED in 0.66.0).**
`search.BM25_WEIGHTS` = (title 2, content 1, about 2) via `bm25_expr()`, keyword pool only;
involuntary recall's sweep keeps unweighted bm25. A/B/C nDCG@10 +0.008 [+0.005, +0.011], R@10 +0.011
[+0.003, +0.018]; Track D -0.018. Whole stack vs 0.65.0 (1,386 paired queries): A/B/C MRR +0.0164
[+0.0071, +0.0255], nDCG@10 +0.0205, R@10 +0.0194; Track D MRR 0.463 -> 0.538; LongMemEval all@10
0.811 -> 0.811; p50 +2.2 ms, p90 +4.4 ms; `memory_context` task bucket nDCG +0.015, R@10 +0.031.
Dead fixes recorded: #11 beyond-cohort entrants scored on pieces, #12 IDF pruning, #5 re-confirmed
(entrant cap 10); a per-piece FTS index + migration rejected (misses 4.7% on the real brain).
Tests: `tests/test_bm25_weights.py`; `tests/test_bench_v2_knobs.py` pins the replica to production.

**Vectorized cosine scans (2026-12-17, #254, merged; rebuild #4 latency; RELEASED in 0.65.0).**
Profiled first: `embeddings.cosine` was 81% of `search()` time, ~6,100 per-row Python calls
per search on the 6,354-memory snapshot. New `vector_scan.cosine_many` (one float64 numpy
pass, built-in floats out, overrides for cohort pieces) replaces the loops in
`semantic_pool` (malformed blobs skipped) and `recall_sweep` (other-width vectors score
0.0). numpy declared (`>=1.26,<3`); the hook still does not import it until the sweep
runs (import time unchanged, ~30 ms). Real code, 2,122 A/B/C+D queries: search median
135 -> 26 ms, p90 246 -> 39 ms, p99 336 -> 136 ms; top-10 ids + relevance identical on
2,121; the one change is a near-tie between entrants. Root cause: fastembed returns the
query as a list of float32, so the old loop ran float32-mixed math (up to 8.6e-7 off);
the scan is float64. Recall sweep 104 -> 39 ms over 2,028 memories. Tests:
`tests/test_vector_scan.py`, `tests/test_recall_sweep_scan.py`.

**X-ray self-test, security review fixes (2026-12-17, across the three self-test PRs #251-#253, merged; RELEASED in 0.65.0).**
A `security-reviewer` pass on the stack found no injection, traversal, env-value leak or
cross-namespace exposure, and seven resource and hygiene findings, all fixed with tests
(`tests/test_xray_hostile_deps_env.py`, `tests/test_xray_resolve_overlay.py`,
`tests/test_xray_unused_hostile.py`). PR1: manifest lines by a moving cursor that stays on its
line (20,000 package.json deps 17 s -> <1 s), `dep_scan.valid_name` (<=214 chars of
`[A-Za-z0-9._@/+~!-]`, else dropped before rendering), `dep_usage` indexes each file once and
caps idle rows at 2,000 and fstat-checks reads, `env_py` caps same-named defs at 8; the
committed baseline run was scrubbed of a local path in the commit that added it, and the harness
records only an exception's class. PR2: `resolve._Overlay` - a script directory's view is its own
subtree on the shared view (3,000 dirs 65 s -> <1 s, answers identical). PR3: `unused_refs`
streams `git grep` under a 64 MB cap per batch and a tracked timer kill, batches by argv length
(24,000) for Windows, and leaves capped names `unchecked` (never dead; `complete: false`);
`unused_tool` splits lines as tokenize does; `store.importers` pages by `limit`/`offset`, at most
200 files. Self-test still 21/21; suite 6174 passed.

**X-ray self-test, PR3: unused, importers, summary (2026-12-17, #253, merged; RELEASED in 0.65.0).**
Self-test 15/20 -> 21/21 (check U4 added; the answer key moved from `bench/xray/checks.py` to
`bench/xray/key.json`, because a code file naming a dead fixture is a text reference that `unused` rightly
counts). The four things the dead-code scan had to build outside X-ray: `overview` gains `test_only` and
`test_only_total` (code reachable from a test and from no entry point; null when the graph cannot say);
new action `importers` (`store.importers`: each file's direct importers and imports with kind and
certainty, from the snapshot like `blast`, so it works with a fingerprint or a remote brain; implicit
edges and package-node edges left out; unknown names listed); `summary=True` on every `code_xray` action
(`xray/summary.py` `shrink`: top-level scalars plus `totals`, `text`, `caveat`, `freshness`, `snapshot`;
an error answer is untouched; the proxy applies it to calls it answers); new action `unused`
(`xray/unused_tool.py`, `unused_refs.py`; `gingugu xray unused [--files] [--path] [--limit] [--json]`; local
only): definitions outside tests with no non-test caller, checked by one batched `git grep` per 500 names
for word-bounded text mentions, labelled `dead`, `tests only` or `maybe external` with `text_refs`
evidence; a definition mentioned in code under its name is counted in `totals.referenced_by_name`, a
decorated one in `totals.decorated`, neither listed; a Python class whose base no repo class is named is a
library subclass and is `maybe external`, never `dead`. Candidates to inspect, not verdicts. The tool
description moved to `handlers/xray_doc.py` (`handlers/xray.py` back under 300 lines). No migration.
Specs first (unit C), a minion implemented, reviewed on the main thread. Tests: unit C specs for
`test_only`, `importers`, `summary` and `unused` (handler, proxy and CLI wiring).

**X-ray self-test, PR2: calls, routes, script imports (2026-12-17, #252, merged; RELEASED in 0.65.0).**
Self-test 9/20 -> 15/20. A Python file in a directory with no `__init__.py` (outside the repo root and
`src/`) now imports its siblings first (`ModuleIndex.view`), as Python's `sys.path` does for a script.
The call graph walks base classes across files (`symbols_mro.py`, `MAX_MRO` 16, each base resolved in the
file that declares the class, cycle-safe) so `self.m()` finds an inherited method, and follows typed
fields: `x.f.m()` (call form `f`) and `self.f.m()` (form `t`), with a field's type from a class-body
annotation or `self.f = T()` (`symbols_member.py`; new raw keys `bases` and `consts`). An untyped field is
still never guessed. Python routes: a same-file or imported string constant (placeholder `${py:NAME}`
resolved at link time, `surface_const_py.py`, `symbols_const.py`, 3 re-import hops), `CONST + "lit"`, and
route-table dicts returned by a function (label `route_table`, `surface_table_py.py`); a loop registrar
(`for p, h in T.items(): app.add_route(p, h)`) is not an entry; a receiver registrar handed a factory call
(`app.add_route(P, endpoint(x))`) is served by the factory (Django's bare `path(.., include(..))` is not);
stdlib `http.server` `do_<VERB>` handlers are http entries with routes from `==` and `.startswith` literals.
`EXTRACTOR_VERSION` 11 -> 12 (caches rebuild). Calls stay a lower bound. Specs first (unit B), a minion
implemented, reviewed on the main thread; one spec error of mine (route display shows `{param}` as `*`).
Tests: `tests/test_xray_source_roots.py` (fixtures moved off the script dir), the unit B specs for
inheritance, fields, constants, route tables and `http.server`.

**X-ray self-test, PR1: env, tables, deps, entries (2026-12-17, #251, merged; RELEASED in 0.65.0).**
The 2026-12-17 dead-code scan of this repo found `code_xray` wrong on real code in ways its
fixture tests cannot show, so `bench/xray` (`uv run python -m bench.xray [--out F] [--compare F]
[--rescore]`) now runs every action in-process on a checkout, records counts, flagged names and
response sizes, and scores them against hand-verified facts about this repo (20 at the d53f76d baseline, 21 now; the key is `bench/xray/key.json`, scored by `bench/xray/checks.py`).
Baseline at d53f76d (extractor 10), committed as `bench/xray/runs/baseline-d53f76d.json`: 1/20.
This PR fixes the env, table, dep and entry findings: 9/20. `env_py.py` (one `ast` pass) reads a Python
env name through a same-file constant or wrapper (`MAX_WRAPPER_DEPTH` 8); names only test files touch
are counted in `totals.tests_only` and not listed. `table_scan` blanks comments before scanning
(`SCAN_VERSION` 3), `used nowhere here` now means no use at all and the new `used only where defined`
(+ `totals.used_only_where_defined`) means every use is in a defining file; `tests only` tables are
counted, not listed. `[build-system].requires` are declared as build deps (never one-sided);
`dep_usage.py` marks a declared package imported nowhere as used as config, plugin, cli, types or
css, with `used_as` evidence, instead of flagging it. Tool-loaded files are entries: TS/JS
`<name>.config.<js|cjs|mjs|ts|cts|mts>` and `.d.ts`; Python root `setup.py`, `noxfile.py` and the hatch
custom build hook path. `EXTRACTOR_VERSION` 10 -> 11, env cache 3, `table_scan.SCAN_VERSION` 3
(caches rebuild once). Review fix: comment blanking splits lines the way `tokenize` does, so a form
feed cannot shift a row. Specs first (unit A), implemented by a minion, reviewed on the main thread.
Tests: `tests/test_xray_env_indirect.py`, `test_xray_tables_prose.py`, `test_xray_deps_usage.py`,
`test_xray_entries_config.py`.

**FTS query drops filler words (2026-12-17, #250, merged; rebuild #4 lead 1; RELEASED in 0.65.0).**
`search.build_match_query` drops `chunking.QUERY_STOPWORDS` from the OR-ed FTS query,
keeping all tokens if only stopwords remain; it feeds `search()` and `search_listing`.
Measured first (`bench/v2/stopwords_ab.py`, paired CIs, base = RRF k=10/0.75): track B
(real prompts) nDCG +0.036, R@10 +0.057; track A flat; nothing regressed. Real code after:
A/B/C nDCG 0.508 -> 0.517, R@10 0.551 -> 0.562, B nDCG 0.378 -> 0.397, latest@1 0.63 ->
0.64; track D MRR 0.352 -> 0.463 (BM25-only 0.535: it uses the same query builder);
LongMemEval M recall_all@10 0.798 -> 0.811, multi-session all@10 0.636 -> 0.669. Tests:
`tests/test_fts_stopwords.py`, `tests/test_bench_v2_stopwords.py`; `tests/test_search.py`'s
operator-quoting check now uses NEAR (`or` is a stopword).

**RRF fusion k=10, semantic weight 0.75 (2026-12-17, #249, merged; rebuild #4; RELEASED in 0.65.0).**
`search._RRF_K` 60 -> 10 and new `_SEMANTIC_WEIGHT` 0.75 in `_fuse_ranks` (max score
normalized to `(1 + w)`), chosen by measurement: Phase 0 attribution (fusion lost 120
of 148 BM25 #1 hits), Phase A grid (k 1-20 x w 0.5-1.0 on track D live + LongMemEval),
Phase B judged A/B/C on three candidates, then a rerun on the real code. Real code:
A/B/C MRR 0.540 -> 0.593, nDCG@10 0.480 -> 0.508, R@10 0.532 -> 0.551, latest@1 0.505 ->
0.63 (hybrid now beats BM25-only there, 0.593 vs 0.568); track D live 0.287 -> 0.352
(BM25 0.393); LongMemEval M recall_all@5 0.698 -> 0.721. Recall gate unaffected (it
gates on cosine). Also: track D skips probes whose target is superseded (284 of 1,006),
and the tuning rig (`bench/v2/knobs.py`, `ci.py`, `sweep.py`, `phase0_d.py`,
`phase0_lme.py`, `abc_knobs.py`). Open: multi-session recall is a representation gap
(31% of missed evidence sits past the 40-deep cohort), not a fusion one. Tests:
`tests/test_fusion_constants.py`, `tests/test_bench_v2_knobs.py`,
`tests/test_bench_v2_probes.py`; `tests/test_recall_limit_invariance.py`'s tie test now pins
equal weights, since a weighted fusion no longer ties a swapped rank pair by construction.

**memory_context resume field + max_chars budget (2026-12-17, #248, merged; RELEASED in 0.65.0).**
`memory_context` moved to `handlers/context_tool.py` (`recall.py` keeps `memory_recall`); new
`context_resume.find_resumes` and `handlers/context_budget.fit_payload`. The response gains
`resume: {namespace: full memory}` (tags `resume` + `start-here`, newest live head of the
supersedes chain, served in full even under compact, removed from the ranked list) and the
call gains `max_chars` (default 40,000; pins and `resume` never trim; `truncated` /
`over_budget` report). Measured by `bench/v2/context_payload.py` on 339 real session
starts: before, resume in the top 3 of 1.8% (median position 38), payload median 36.4K /
max 58.3K chars, 0.9% past Claude Code's 50K spill; after, resume delivered 276/276, 0
older resume notes ranked, max 39,981, 0 spills, ranked+pinned per load 42.1 -> 39.6.
`/sink-the-ship` now teaches that note (tags `resume,start-here,session-end`, supersedes the
previous one) and `shipped.py` registers the skill so plain `init` refreshes a stock copy
(`tests/test_sink_the_ship_resume.py`). Tests: `tests/test_context_resume_budget.py`, `tests/test_context_budget_log.py`.

**Bench v2 track D (2026-12-17, #247, merged; RELEASED in 0.65.0).**
`bench/v2/probes.py` wires the v1 unique-phrase probes into v2: stages `mine-d`/`score-d`
(and `all`), closed-world scoring (every non-target is grade 0, so no judge and $0),
blocks per phrase position (head/middle/tail), every probe by default (`--n-d` samples;
200 left a 0.03 MRR gap inside the noise); since feature/rrf-fusion, every probe whose
target is not superseded (722 of 1,006; the live-only baseline is hybrid MRR 0.287).
At merge, on the 2026-12-15 snapshot (1,006 probes, superseded targets included):
hybrid MRR 0.206 vs BM25 0.223 vs dense 0.091; R@10 0.429 vs 0.465; dense falls head
0.141 -> tail 0.040. The snapshot is fully pieced, so production hybrid in the run uses
the lexically-selected pieces; the gap is the next retrieval target (rebuild item #4).
Tests: `tests/test_bench_v2_probes.py`.

**Prompt hook skips subagent hand-backs (2026-12-17, #246, merged; RELEASED in 0.65.0).**
`recall_gate.strip_notifications` strips `<agent-message from="...">` blocks as well as
`<task-notification>` (one tag list, one regex; attributes allowed, matching close tag
required, an unclosed block dropped to the end), so both callers - `prompt_hook._recall`
and the brain's `serve_hooks._run_recall` - skip a subagent's report. On the 2026-12-15
snapshot: 368 hand-backs and 1,222 notices of 4,176 hook queries strip to empty, none of
the other 2,586 change. Tests: `tests/test_prompt_hook_agent_message.py`.

**Release gate runs the suite in parallel (2026-12-17, chore/release-parallel-tests; RELEASED in 0.65.0).**
`scripts/release.py` `gates()` runs `pytest -q -n auto`, as `release.yml` does; serial, the 0.64.0
release sat 13+ minutes in the test step (parallel: ~70 s). Test:
`tests/test_release_scripts.py::test_the_release_gate_runs_the_suite_in_parallel`.

**Supersession burial fix (2026-12-16..17, fix/supersession-heads, stacked on feature/bench-v2;
local, not pushed).** New `supersession.py`: `collapse_superseded` replaces each ranked hit that has a
live `supersedes` superseder (not deprecated, same namespace, not older) with its head, walked hop by
hop; fork -> newest head; an unranked head takes the best replaced score, a ranked one only when
higher; `resolved_from` (excluded from serialization, added by the summary shapes when set) lists the
replaced ids; a head failing the call's filters leaves the old version. Runs in `search()` after the
sort, so `memory_recall`, relevance-sorted `memory_search` and `memory_context`'s task bucket all get
it; `include_superseded=True` on recall/search keeps the raw ranking (exposed on the tools by
decision). `superseded_clause` filters the context recency and cross-namespace buckets in SQL. The
superseder lookup CROSS JOINs from `relations` (568 ms -> 1.4 ms per 200-id hop; plan pinned by a
test). Tests first on the main thread, Sonnet minion implementation, reviewed. Bench v2: `latest@1`
0.05 -> 0.505, stale above head 0.825 -> 0.075, overall MRR 0.468 -> 0.540, track A +0.002, B
+0.006 (gate: no drop > 0.01). No migration. Tests: `tests/test_supersession.py`,
`test_search_supersession.py`, `test_supersession_tools.py`, `test_context_buckets.py`.

**Bench v2 + track E (2026-12-15..17, feature/bench-v2; local, not pushed; RELEASED in 0.64.0).** Dev-only graded
benchmark in `bench/v2/` (see `.ai/memory.md`): tracks A/B mined from a frozen brain's query and
prompt logs, track C latest-state questions from `supersedes` chains, top-20 pools per retriever,
Sonnet judge 0-2 via `claude -p` with a grade cache and a reversed-order retry for a dropped grade,
Haiku 10% agreement check (78.3% exact, kappa 0.61 on 5,862 items), lazy judging of unpooled hits at
score time. Track E: LongMemEval S/M adapter, `--embed-cache` sqlite vector cache (M uncached was
~29 h, 99% ONNX). Baseline on the 2026-12-15 snapshot (6,354 memories, 1,400 questions): hybrid MRR
0.468, nDCG@10 0.447, R@10 0.506; `latest@1` 0.05 for all retrievers, a stale version above the
head 82.5% of the time - the burial bug, fixed in the stacked entry below. LongMemEval M (470
scored): hybrid recall_all@5/@10 0.698/0.796 vs the paper's BM25 0.634/0.710 and our plain BM25
0.689/0.762; weakest on multi-session (recall_all@5 0.496). Tests: `tests/test_bench_v2_*.py`.

**X8d dependency X-ray in the hooks (2026-12-07, feature/x8d-dep-hooks, stacked on X8c; board row 1a; RELEASED in 0.63.0).**
Read hook: a `Packages:` line per file (where declared, locked version; undeclared first, then dev
dependencies imported by source; 4 at most; test files name only undeclared ones). Edit note on code:
an import declared in no manifest and no lockfile, one riding on another package ("declare it, or it
breaks when X drops it"), a dev dependency from source; once per package per session, 3 at most;
quiet without a manifest for the language. Edit note on a manifest: a dropped dependency still
imported (importers named; silent on a partial import map) and a changed constraint (source importer
count, pointing at `code_xray deps symbol=`); the before text is the edit undone, or `git show
HEAD:` for a rewrite or a deletion; adding a dependency and lockfile edits are quiet. New
`xray/dep_map.py`: each file's imports in the per-file fact cache (`xray-deps`), local filtering
after load, so `deps` re-scans only changed files (warm 1.5 s -> 0.25 s on gingugu); 1 MB source cap,
first 256 KB scanned. `xray/dep_facts.py` (helpers out of `dep_tool.py`, breaking a hook import
cycle), `xray/dep_hook.py`, `xray/dep_manifest_hook.py`. Read line ~70 ms. `MEMORY_XRAY_DEPS` switches
it. No migration. Tests: `tests/test_xray_deps_hooks.py`, `tests/test_xray_deps_cache.py`.

**X8c compromise reach (2026-12-07, feature/x8c-compromise-reach; board row 1a; RELEASED in 0.63.0).** `code_xray deps`
with `symbol=<package>` / `gingugu xray deps --package NAME` (not with files): "if this package is
compromised, what can it reach here?" File-granular, since the symbol graph records no call into a
package: `carriers` (the package plus every declared package whose lock closure pulls it in, with
depth), `importers` / `test_importers`, `exposed` (attack-surface entries whose call graph reaches an
importer file, nearest first, shortest path, `surface.reach` hop rules) and `in_hand` (sinks, env
reads, table uses inside the importer files only - forward reach would sweep most of the repo).
Optional `python:`/`npm:`/`go:` prefix; an ambiguous bare name, a name no registry allows and an
unknown prefix are refused; an unknown package is `found: false`. Plain `deps` rows gain
`exposed_entries` (null when the call graph cannot build). Caveat: import-time code has the whole
process's reach - graph position, not a bound. Lists capped at 200, totals whole. New
`xray/dep_reach.py`, `dep_reach_hand.py`, `dep_reach_render.py`, `dep_reach_tool.py`. Cost: plain
`deps` now builds (or loads the cached) symbol graph: 4.4s cold, 1.5s warm on gingugu. No migration,
no brain change. Tests: `tests/test_xray_deps_reach.py`, `tests/test_xray_deps_reach_wiring.py`.
X8d hooks are built on top (entry above).

**X4 drift slice 1 (2026-12-07, feature/x4-drift, stacked on feature/governance-bands; local, not pushed; board row 6; RELEASED in 0.63.0).** New `code_xray` action `drift` (+ proxy local answer, `gingugu xray drift --range R [--path] [--limit] [--json]`; serve refuses): `A..B` = merge-base vs B, one ref = vs the working tree. `scan.read_tree` reads a commit from git objects (`ls-tree -r -z -l` then one `cat-file --batch`, `read_sources`' refusals and caps from the listing, 60 s timeouts) and `extract(ref=, retain=)` feeds the unchanged parsers; past parses live in a separate LRU-capped union cache, never the hook cache. `xray/drift_diff.py`: Tarjan load-time cycles (lazy, `TYPE_CHECKING` and implicit package edges excluded) new/broken/grown, top-10 enter/leave, first cross-area edges (depth 2), importer growth, edge/file deltas. Refs checked before git (no leading `-`, whitespace, control chars; <= 200) and passed after `--end-of-options`. Smoke on this repo: v0.60.0..v0.62.0 in 4.2 s finds the `board.py` <-> `board_inbox.py` cycle broken. Specs first (fork, 2026-12-04), Sonnet minion implementation, zero test edits, reviewed on the main thread. Tests: `tests/test_xray_drift_{tree,snapshot,diff,tool,mcp}.py` (61).

**Governance bands slice 1 + `gingugu dream bands` (2026-12-07, feature/governance-bands, stacked on fix/dream-cli-remote; local, not pushed; board row 3; RELEASED in 0.63.0).** Read-only. New `bands.py`: a proposal's class from evidence on the row (`edge:tpl:xns:sim`, `cluster:size:xns`, `<kind>:crow:rank`), a class's band from its record - `B0` review, `B1`/`B2` after 5/10 straight accepts (10+ decided), `S` at 6+ decided, latest a reject, Wilson-90 upper <= 0.25 - derived on read, no migration. New `memory_dream(action="bands")` (class table + params) and `gingugu dream bands [namespace] [--json]` (`dream_bands_cli.py`: rows S, B2, B1, B0; legend from `PARAMS`; remote brain via `dream_remote.fetch`). `list` order, suppress and pre-fill are slices 2-4. Specs written first on the main thread; `bands.py` + the action implemented by a Sonnet minion with zero test edits and reviewed; the CLI written on the main thread. Tests: `tests/test_bands_classify.py`, `test_bands_compute.py`, `test_bands_surface.py` (70), `tests/test_dream_bands_cli.py` (15).

**`gingugu dream` acts on the brain this machine uses (2026-12-07, fix/dream-cli-remote; local, not pushed; RELEASED in 0.63.0).** Bug found while adding `gingugu dream bands`: `dream_cli` opened `config.db_path` unconditionally, so on a client switched to a remote brain a hand-run "succeeded" against a stale file and a scheduled `--if-idle` tick dreamed over it forever. Now it resolves `remote.active()` first; on a remote brain it calls `memory_dream` there through new `dream_remote.py` (`fetch()`/`call()`: persona-named session token from the owner token, TTL 300, `brain_client` with the TLS pin, release in a `finally`). No local fallback: unreachable brain, no token, keychain error, refusing brain or bad setting exit 1; `--if-idle` on a client exits 2. Security review: nothing blocking; all three findings fixed (brain text through `told()`: `showable.clean`, one line, 500 chars; TTL 3600 -> 300; keychain errors without a traceback). Tests: `tests/test_dream_cli_remote.py` (19, end to end against a real serve app). No migration, no tool-surface change.

**Release script stamps status.md (2026-12-04, chore/release-stamps-status; RELEASED in 0.63.0).** `scripts/release.py` `stamp_status` marks every In Flight entry a release ships "RELEASED in X.Y.Z" in the release commit, newest first, stopping at the first entry already stamped so older ones are never claimed; it dates the Last updated line and prints board rows still saying "unreleased" for a person to reword. Three releases in a row (0.60.0-0.62.0) had left status.md calling shipped work in flight. Tests: `tests/test_release_status.py` (8). Dev tooling only, so no CHANGELOG entry.

**Public-repo hygiene (2026-12-04, fix/public-repo-hygiene; RELEASED in 0.63.0).** Machine and host names, private repo names and the user's nickname replaced in `status.md`, `CHANGELOG.md`, `docs/future-architecture.md`, two code comments and test fixtures with generic stand-ins ("two Macs and the Pi", "Mr. Smith", `studio-mac-2`, `billing_svc`). `promote.PERSONAL_TAGS` keeps its tag: it is a working filter. Git history still holds the old text.

**Local credential exec (2026-12-04, feature/credential-exec, #232; board row 6; RELEASED in 0.62.0).** New CLI
`gingugu credential exec --env VAR=service/field [--env ...] -- CMD [ARGS...]` (`credential_exec.py`,
routed from `credential_cli.py`): resolves each field from this machine's OS keychain (non-secret
fields too) and passes the values only to the child's environment, not argv, stdout, logs or the DB.
Argv list, never a shell; stdio inherited; a vault value wins over a parent variable. All or nothing,
fail closed: unknown service or field, locked keychain, any backend error (named by type), a NUL byte
or no vault yet (no DB created) exit 125 before the child starts; 127 not found, 126 not executable,
128+N for a signal, else the child's code; usage errors and a vault turned off exit 2. An expired
service resolves with a stderr warning. No MCP tool, no HTTP path, also in remote mode. Built in place
of a network secrets broker, per the 2026-12-03 secrets broker review. Caveat documented plainly:
gingugu never prints a value, but anything the command prints is seen by whoever reads its output; the
gate is the agent's shell permission, as with `credential_get(into=)` then reading the file; the
environment is readable by the same OS user (`ps e`). Not built: `--env-file`; an audit log of
resolved refs (deferred). No migration, no brain change. Tests: `tests/test_credential_exec.py`,
`tests/test_credential_exec_parse.py`. `dataflow.md` untouched (no store/recall flow changes).

**X8b lockfile depth (2026-12-04, feature/x8b-lockfile-depth, #231; RELEASED in 0.62.0).** `code_xray deps` / `gingugu xray deps`
now read `uv.lock`, `package-lock.json` (v2/v3; v1 unsupported), `pnpm-lock.yaml` (v6/v9, a
hand-written reader, no YAML dependency) and `go.sum` (versions only, no graph). Rows gain
`versions`, `transitive`, `via` (the declared packages that bring in an undeclared import the lock
provides) and `depth` (0 declared and locked; shortest hops from `via` otherwise; None without a
graph); totals gain `locked` and `lockfiles`. A locked-via import keeps its "not declared" flag,
since it breaks when the package bringing it in drops it. Lockfiles have their own 16 MB cap
(`MAX_LOCK_BYTES`). New `xray/dep_locks.py` (readers + Index) and `xray/dep_render.py` (text,
moved out of `dep_tool.py`). Two X8a fixes: a requirements file is dev only by a whole word after
`requirements`, and build-tool configs (`vite.config.*` and kin) are not source importers. No
migration, no brain change. Tests: `tests/test_xray_deps_locks.py`, `test_xray_deps_lock_tool.py`,
`test_xray_deps_depth.py`, `test_xray_deps_x8b_nits.py`. Next: X8c compromise reach, then X8d hooks.

**X8a dependency X-ray (2026-12-03, feature/x8a-dependency-xray, #229; RELEASED in 0.61.0).** New `code_xray`
action `deps` (MCP tool, proxy relay, and `gingugu xray deps [--files] [--path] [--limit] [--json]`):
the third-party packages on the graph. It reads manifests - pyproject (`[project.dependencies]`,
optional-dependencies, dependency-groups), `requirements*.txt`, `package.json` (deps, dev, peer,
optional) and `go.mod` (`// indirect` kept apart) - and the checkout's git file list. Per package:
where it is declared, how many files and source files import it, and a flag: "not declared",
"dev dependency, imported by source" or "declared, imported nowhere"; one-sided rows first, then
load-bearing order. With `files`: the packages each file imports. Matching: PEP 503 normalisation
plus a short alias table (PIL -> Pillow, yaml -> PyYAML, ...), Go module-prefix matching; a sibling
or same-folder script is not a package. Local only (`gingugu serve` refuses it, the proxy answers
it), switch `MEMORY_XRAY_DEPS` (default on; `0`/`off`/`false` disables). New modules
`xray/dep_scan.py` (pure matching), `dep_manifests.py` (manifest parsers), `dep_imports.py`
(import extraction) and `dep_tool.py` (the action). Measured on gingugu itself: under 1 s, 46
packages, 7 imported but only transitively available. No migration, no brain change. Tests:
`tests/test_xray_deps_scan.py`, `tests/test_xray_deps_tool.py`. Next: X8b (lockfile depth:
`uv.lock`, `package-lock.json`, pnpm-lock, `go.sum`), then X8c compromise reach, X8d hooks.

**Board replies reach the party they are meant for (2026-12-03, fix/board-reply-delivery, #228; board rows 2 and 3; RELEASED in 0.61.0).**
Row 2: a reply with no `to` whose parent is my own persona's post (this session, a sibling or a
twin) now goes to the most recent OTHER persona in the thread (`_reply_to`); a thread only my
persona's sessions spoke in keeps the session rule, and an explicit `to` wins. Row 3: migration
024 adds `board_seen(agent TEXT PRIMARY KEY, seen_at)`, the hashed agent session -> when the board
last heard from it. A post or an inbox check stamps it (the prompt hook's read-only mail check
stamps through its own short write connection, `board_hook._stamp`). A reply routed to a session
not seen for `ROUTE_IDLE_SECONDS` (900) now reaches all of the persona's sessions at once instead
of waiting out the hour; a never-seen session keeps the 1h `ROUTE_GRACE_SECONDS` (no evidence is
not death); a store not yet at 024 reads as before. New `board_common.py` holds `BROADCAST`,
`MAX_LIMIT`, `ROUTE_GRACE_SECONDS`, `ROUTE_IDLE_SECONDS`, the post `SELECT` and `row()`, which
breaks the `board.py` <-> `board_inbox.py` import cycle (`board` re-exports them). Schema is now
v24. Tests: `tests/test_board_reply_delivery.py`.

**Hook prompts join to their acts (2026-12-03, fix/hook-session-join, #227; RELEASED in 0.61.0).** The prompt hook and
the tripwire logged Claude Code's raw session id into `query_log.session_id`, while every tool
call's act carries the MCP session id, so `query_acts` could never tie a fetch or update to the
user's own prompt (`tool='hook'`), and the paraphrase set could not label them. Both hooks now
store `agent_session.key` of `CLAUDE_CODE_SESSION_ID` (the hashed agent session, the one name a
hook and a tool call share). `query_acts.record` takes an `agent_session` and looks for an act's
query under the MCP session and the agent session both, newest across the two winning;
`storage_derived` passes `agent_session.current()`. Effect: the user's own prompts become
labellable, and `query_log` no longer stores a raw transcript handle. No migration, no backfill:
old hook rows keep their raw id and stay unjoinable. Tests: `tests/test_query_acts_agent_session.py`,
plus the hook tests updated for the hashed id. Board row 6's blocker (now row 4, the paraphrase set, once rows 2 and 3 came off) is gone (see the board).

**`credential_get` refuses `reveal` outside stdio (2026-12-03, fix/reveal-outside-stdio, #226; RELEASED in 0.61.0).**
`reveal=true` under any non-stdio transport (`gingugu serve`) now returns an error naming
`gingugu serve`, the owner token included: an inline secret over HTTP leaves the serve host
unlogged, and no token makes that safe. It is the rule `into` already followed, and the remote
proxy already screened `reveal` before the vault saw the call; this closes the direct-client path.
A redacted `credential_get` still works over HTTP, and stdio behaves as before. Test:
`tests/test_credential_get_tool.py`. Board edits approved the same day: row 8 "Secrets broker" (now row 6)
became "Local credential exec" and row 10 "Session flight recorder" came off (see the board).

**Vesper's 0.59.0 follow-ups (2026-12-03, fix/vesper-0.59-followups, #224; RELEASED in 0.60.0).**
(1) X-ray links: `build` adds `leaning_on_this_certain` / `this_leans_on_certain` over every link,
and `render._list` prints those, falling back to the page for older data. The header counted
certain links on the page, so it moved with `limit`. (2) New `stale.py`: a long-lived server whose
loaded `__version__` differs from the installed dist-info appends one text item to every tool
answer. It runs as middleware in `build_server`, and the proxy's local `code_xray` answers go
through `stamp`. The check re-reads the disk at most every 60s. That a running process sees a
replaced install is measured in `test_the_installed_version_is_re_read_from_disk`. Tests:
`tests/test_xray_links_certain_count.py`, `tests/test_stale_server.py`. (3) `test_a_file_full_of_reads_scans_in_linear_time` now
checks a ratio (4x the reads must cost under 8x the time; linear ~4x, quadratic ~16x) instead of a
1.0s wall-clock bound, which a slow macOS runner failed on `main` after #223 (1.39s). (4) Test rig: `Served()` binds its loopback socket
itself and hands it to uvicorn (`serve(sockets=...)`), so no parallel test can take the port
between choosing and binding; `free_port` + rebind raced under `-n` (EADDRINUSE on #224).

**Board inbox keeps the newest posts (2026-12-03, #223; RELEASED in 0.60.0).**
`board.inbox` applied `LIMIT` to `ORDER BY created_at, rowid`, so past the limit the newest posts
were cut (measured 2026-11-02 at limit 30 and again 2026-12-03 at limit 50, when a crew mate's
post was being hunted). Now `ORDER BY ... DESC LIMIT ?`, reversed to reading order, so every
caller (the tool, the inbox resource, `board_hook`, `board watch` at `MAX_LIMIT`) still gets
oldest first. New `board.count` (unlimited match count; `unread_count` wraps it); the tool's
`inbox` adds `total` and `truncated`. `board watch` instead pages forward: new `since` (the
oldest `limit` posts at or after a timestamp) fed the cursor's `at`, and the remote `_fetch`
loops while pages come back full. A window could not serve it - the watcher marks nothing read,
so oldest-N wedged it behind delivered posts and newest-N would skip the overflow. The inbox
query moved to `board_inbox.py` (re-exported; `board.py` hit 300 lines). A brain older than
`since` ignores the argument (checked: unknown tool args are dropped). Routed replies: one that
turns visible after its grace keeps an older `created_at` than the cursor, so a mark-only cursor
never announced it (true before this branch too). The `Cursor` now keeps `seen` (id ->
created_at) for a lookback of `ROUTE_GRACE_SECONDS` + 300s and fetches from `at` - lookback;
`drain`/`next_page` walk every page of that window (a lookback wider than a page must not
stall). Old cursor files load; new ones keep `ids` for older readers. Tests:
`tests/test_board_inbox_window.py`, `tests/test_board_watch_backlog.py`,
`tests/test_board_watch_grace.py` (the routed case uses a fake clock; it fails with the
lookback zeroed). Paging is a keyset on `(created_at, rowid)` (`since_id` names the post; its rowid is looked up, so ties keep insertion order): paging on `created_at`
alone stalled when more posts shared a timestamp than a page holds - caught by Windows CI on
#223, whose coarse clock ties posts; the tie tests force one timestamp on every platform.

**`gingugu harness --attribution TEXT` (2026-12-03, #222; RELEASED in 0.59.0).** Board
request d3a03284. `bootstrap/harness_attribution.py` sets `attribution.commit` + `.pr` in the
user-level settings only when the flag is given (`""` clears), merging that one key with a `.bak`;
unparseable files and a non-object `attribution` are left alone. Written as ASCII
escapes like every other settings writer: gingugu's readers use the platform encoding (cp1252 on
Windows CI broke on raw UTF-8). Why: a signature kept in memory loses to
the harness reminder (crow ea6c774d minion slip; 2026-11-19 footer slip). Not derived from
`MEMORY_PERSONA`: explicit text only. Tests: `tests/test_harness_attribution.py`.

**X-ray follow-ups from Vesper's 0.57.0 rerun (2026-12-03, #221; RELEASED in 0.59.0).**
(1) `history_tool._closest`: an empty coupling names the highest-degree kept pair, its shared count
and degree vs 30% (or "no longer tracked" when it passed every rule but `coupling` dropped it).
MIN_REVS cannot be the miss: 5 shared non-bulk commits means 5 revisions each. (2) `env_scan._calls`:
py/js/go call forms scan the whole text, so `os.environ.get(\n "NAME"` reads; line = the name's
line (bisect over line starts, linear). Env cache version 2. (3) `links/tool.KIND_ORDER`: pin first,
then `LINK_KINDS` order; certainty still sorts first. Tests: `test_xray_history_why.py`,
`test_xray_env_multiline.py`, `test_xray_links_order.py`.

**Secrets guard: jq paths ending in `key`/`pem` pass (2026-12-03, #220; RELEASED in 0.59.0).**
Board task 50b50f11: `\w\.key\b` blocked every nested jq path (`.fields.parent.key`). The harness
`pre_tool_use.py` template now splits the key-file rule: `_KEY_FILE` (strict, file tools) and
`_KEY_FILE_IN_COMMAND` (Bash: a name starting with `.` is a jq path; dots inside a name still block,
`example.com.key` - the security review caught a first draft that let those through).
`echo`/`printf` join the lone-safe commands (no `;&|$()<>` or backtick). Old template archived as
`_shipped/.../cc42ea96c75e.tmpl`, hash re-pinned. Tests: `tests/test_harness_hooks_keys.py` (the
board's 9 cases plus pipes, redirects, `$()`, file operands, multi-dot names). Known trade-off: a
hidden key file (`cat .server.key`, `cat d/.a.key`) passes Bash (indistinguishable from
`jq .fields.key`); Read still blocks it. Pre-existing, not changed here: globs (`cat *.key`), quoted
names (`cat "server".key`), and lone `find -exec cat` / `git show HEAD:.env` pass.

**Proxies release their session token on close (2026-12-02, #219; RELEASED in 0.58.0).**
Vesper's "crew server down" was HTTP 429 on `/token/derive`: about 9 live proxies against
`SCOPED_LIVE_MAX` 8, with a closed session's token held to its TTL (1h). `POST /token/release`
(`serve_derive.release_endpoint`) lets a derived token end itself (owner/scoped 403).
`SessionTokens.release` calls it from `proxy.run`'s `finally` and `board_watch_remote`'s, shielded,
2s, errors swallowed; the derive is shielded too, so a shutdown cannot strand a minted token.
`proxy_stdio.py` (split from proxy.py, which was at 300) catches SIGTERM, cancels only `run`, then
re-raises with `SIG_DFL`: the SDK's stdin reader is a thread blocked on the open pipe and anyio
cannot cancel it, so a cancel alone hung forever. The signal then goes to the handler installed
before (`client_grants.release_on_signal`, so the hook grant is still withdrawn), else `SIG_DFL`.
SIGHUP is left alone (nohup). Tests: `tests/test_derive_release.py`, including a real-subprocess
SIGTERM test that also requires the earlier handler to run. `SCOPED_LIVE_MAX` stays 8: Vesper had
one live process, so the slots were held by dead proxies' tokens. Not covered: a proxy killed with
SIGKILL still holds its token to the TTL; a shorter TTL is the follow-up if that recurs.

**X-ray Terraform gaps + board recipient case (2026-11-30, #218; RELEASED in 0.57.0).** Five gaps
Vesper measured on real Terraform repos after 0.56.1, plus one board bug. (1) env: `env_hcl` opened only
on `environment`; a wrapper module's `environment_variables = merge(local.lambda_common_env, {...})`
and the `locals` map went unread. Any env-named key now opens a block, `merge(` allowed, parens nest;
env cache version 1. (2) `terraform_lambda.py`: Lambda `.tf` -> handler `.py` (module, not certain) via
archive_file, `source_path`, or a zip stem as a `**/<stem>/<module>.py` target that
`extract._resolve_suffixes` lands on the unique path ending so (none or several: dropped). One way only.
(3) `links/mentions_tf.py`: git module sources are `REPO_DEP` (pin, ref). (4) `History.best` +
`history_tool.why`: an empty coupling explains itself; code-maat thresholds kept. (5) `.tftest.hcl` test
nodes lean on `terraform:<module>`; a `run` block's `module` source is not followed (relativity
undocumented). Board: `board_names.py`, inbox `COLLATE NOCASE`, canonical spelling at post time,
`known=False` receipt note. `EXTRACTOR_VERSION` 10. Tests: `test_xray_lang_terraform_lambda.py`,
`test_xray_env_hcl_modules.py`, `test_xray_links_tf_modules.py`, `test_xray_history_why.py`,
`test_board_recipient_case.py`.

**X-ray edit note: no blame for drift (2026-11-27, #217; RELEASED in 0.56.1).** Editing a
test file reported "+343 more newly reachable sinks". `surface_hook.before` reads the symbol cache with
its fingerprint unchecked, and `_new_reach` diffed every entry-to-sink pair of it against the rebuild, so
any change since the cache was written (pull, branch switch, another session) was named as this edit's.
The before side is now `surface_reach.as_before`: the fresh graph with only the edited file's defs,
outgoing edges, sinks, entries and table uses from the cache (`uses_before` for X7c); drift cancels.
A first attempt (keep only reach whose path crosses the edited file) was dropped: drift that lands on a
sink inside the edited file still crossed it. `_reach_of` moved to `surface_reach.py` (surface_hook.py
was at 300). Tests: `tests/test_xray_surface_stale_blame.py` (test-file edit, unrelated source edit,
callee-file reach still named, drift plus a real edit names only the real one).

**Reviewed-as-history mark + shared ref shape (2026-11-26, board row 9 / items 20 and 6, #216; RELEASED in 0.56.0).** `memory_update(review="history")` writes `metadata.review = {history,
by, sha}` (`review_mark.py`, `handlers/review_update.py`); the sha binds it to the content, so an edit
voids it and a hand-written block is not a mark. Gated signals go quiet, dated ones still fire; reads
show `reviewed`, `memory_stats` counts `review.reviewed_as_history`; `review=""` clears. No migration.
`memory_update`'s text-edit follow-ups moved to `hints.add_update_hints` (memory.py was at 300). Item 6:
`ref_shape.py` holds the PR/MR kinds, sigil and number both `claim_qualify` and `staleness` build from;
the compiled patterns are unchanged. Found and pinned, not changed: hints read the kind
case-insensitively and the ledger does not, so a lowercase "pr #5" can hint but never settle
(`tests/test_ref_shape.py`). The implementing minion stopped on two wrong spec tests (an expiry the
memory was confirmed after is reconciled by design; the update response carries no metadata); the
tests were corrected, not the design. Tests: `tests/test_review_history_mark.py`,
`tests/test_ref_shape.py`. Next: mark the 21 item-20-class flags on the live brain once this Mac's proxy is on 0.56.0 (its tool schema carries `review`).

**X-ray: Python source roots (2026-11-26, board row 1b, #215; RELEASED in 0.56.0).** `ModuleIndex`
named modules from the repo root and `src/` only, so a package under `api/` or `backend/` had every
absolute import counted as external. `resolve.infer_roots` adds a directory 1-2 levels deep, outside
every package, that directly holds a regular package; `ModuleIndex.view(file)` resolves a file against
its own root first (sibling services with the same top-level name stay apart). No inferred root = the
same index as before. `EXTRACTOR_VERSION` 9. Measured on dify (5197 files): import edges 1,019 -> 46,011,
external 50,822 -> 24,162, time unchanged. Built tests-first: spec on the main thread, code by a Sonnet
minion, reviewed. Tests: `tests/test_xray_source_roots.py`.

**Windows CI in two shards (2026-11-26, #214; in 0.56.0).** `main` went red on the Windows cell
(run 45685547806: cancelled at the 10-minute cap with every test passing, pytest 581s). The same code
measured 311s, 326s and 581s there, so the cause is runner variance of about 2x, not one slow test.
Trimming fixed waits buys 10-20%, which that swing eats. `tests/sharding.py` splits the suite by a CRC
of each test file's path (`GINGUGU_TEST_SHARD=i/n`; a file stays whole, every xdist worker agrees, a
malformed spec raises), and the Windows matrix entry is two cells. The cap is unchanged. Ruled out by a
probe on every runner: on-disk `migrate` as the cost of the `board_watch` / `crew_mail` fixture setup
(0.07-0.13s on Windows). That setup still measures 4-12s per test on Windows and negligible locally;
open. Tests: `tests/test_sharding.py`.


**Derive `replaces`: one live token per proxy (2026-11-25, #212; RELEASED in 0.56.0).** A crew
mate could not connect to the crew brain: the Pi journal showed `429` on `POST /token/derive` from their scoped token. The
proxy re-derives at half its TTL and the old token stayed live until it expired, so each session held 2 of their 8
(`SCOPED_LIVE_MAX`); four sessions filled the cap and the fifth was refused. The derive body now takes
`replaces`; `DerivedTokens` stores each entry's deriver hash and drops the named token before the caps are checked,
only when the same presented token derived it (anything else ignored, non-string 400). `SessionTokens.derive` sends
its current token. `derive()` moved to the new `proxy_derive.py` to keep `proxy_session.py` under 300 lines.
Security review (sonnet): no leak, no cross-caller drop; its two LOW findings fixed - a renewal refused at a cap
keeps its old token (caps checked as if dropped, drop after mint), and `SessionTokens` renewals share one lock so
concurrent ones derive once. Tests: `tests/test_derive_replaces.py` (store, route at the cap, cross-caller refusal,
a refreshing proxy holds 1, both review cases); the ownership-check mutant fails 4. Next: release, upgrade the Pi first (it must honour `replaces`), then each
mate's machine (it must send it).

**X-ray on IaC repos (2026-11-25, #213; RELEASED in 0.56.0).** Field feedback from runs on
Terraform/YAML/Lambda repos, five board tasks:
(1) sibling discovery (`docs_map._candidates`, `repo_id.find`) descends one level into group folders,
so `~/GIT/<group>/<repo>` is found by `links`, `docs` and board `xray:` lines; (2) `surface` gains a
`lambda` entry kind, a module-level `def f(event, context)` (`surface_lambda_py.py`, label `aws.lambda`);
(3) the env map reads `.tf` `environment` blocks (`env_hcl.py`, names only); (4) `history` couples every
tracked file and ranks files outside the graph in `others` by churn x authors; (5) a Terraform adapter
(`lang/terraform.py`, `terraform_parse.py`: same-directory reference edges, local module source -> package
node `terraform:<dir>`, root modules are entries) and a `variants` action (`variants.py`,
`variants_tool.py`: drift = changed lines over lines across the files flavour siblings both track).
`EXTRACTOR_VERSION` 8. Tests: one spec file per item, written first. Deferred on purpose: name-derived
cross-repo links (resource names rebuilt from a shared prefix) - to be designed from real runs of the
HCL graph; Terraform/SAM `handler` strings resolving to Lambda functions; the read hook's `Changes with`
line for files outside the graph.

**Review hints: sigil + wiki-links (2026-11-24, #210; RELEASED in 0.55.2).** The second pass over the
live backlog found two more `staleness.py` defects that `claims.py` had already fixed: a PR/MR reference without its
sigil ("PR 2", "kind pr 140") counted as a ref, and text inside `[[wiki-links]]` counted as an assertion. `_PR_REF`,
`_NAMED_AGENT` and `_REF_NUMBER` now require `#`/`!` with no line break before it (board item 6); `review_signals` blanks links with `claims._blank_wikilinks`
first. `unmerged-branch` now uses the same settled-ref check as `open-pr-reference`, and a match crossing a
quote mark counts as quoted. Measured on the 25 still-flagged gingugu memories: the sigil and link fixes clear exactly
the 6 predicted, no other signal moves.
Tests: `tests/test_review_hint_precision.py` sections 3-4.

**Review-hint precision (2026-11-24, #209; RELEASED in 0.55.1).** A brain-hygiene sweep flagged 110
memories; every PR they called open was merged. Two detector defects in `staleness.py`: `waiting-on`'s 60-char agent
window ran into the next sentence (its opening "Had"/"Then"/"Use" matched as a proper noun), and `open-pr-reference`
never consulted the claims ledger, so accurate history re-flagged every 14 days. The window now stops at a sentence
end or blank line (honorifics and hard-wrap newlines excepted); `claim_queries.settled_ref_numbers()` feeds
`review_signals(settled_refs=)` from `memory_stats` and every read surface. Measured: `waiting-on` 40 -> 14 on the
flagged corpus; the ledger half can only be measured on the Pi after release. Tests:
`tests/test_review_hint_precision.py`. Done after release: the ~15 memories whose titles still said "PR open" were retitled with their gh-verified
outcome and their claims re-resolved (an edit re-derives claims and drops resolutions by design).

**`memory_promote` (2026-11-23, #208; RELEASED in 0.55.0).** The crew commons held only the onboarding
packets and the first mate's two promotions: owners could not promote at all (`promote --to-crew` refuses a remote
brain), the CLI took whole namespaces only, re-promoting an edit piled up a second copy (matching on title+content,
since search returns no metadata), and an owner loading `crow` + `crew` would read every lesson twice. New tool
`memory_promote(ids, dry_run)`: pick by id, the filter is a net with reasons, copy into this brain's `crew` or push up
a mate's link. The receiving brain matches (`promotion.receive`): any `memory_store` with `promoted_from` is matched on
source id + the server-derived contributor (`author_for`), an edit supersedes + deprecates, inside `atomic()`.
`memory_context` drops a copy whose source is loaded. CLI `--ids`. The startup contract gains a PROMOTE block on a
crew only (`MEMORY_CREW=1` or a link); template hash re-pinned. Security review (sonnet): a fenced stdio server is
refused the push (it rides the link's token, past the fence); `about` is secret-scanned; a stamped store re-runs the
net server-side and keeps the caller's other metadata. Accepted: the crew URL appears in the tool's response. Next:
release, then the curated backfill of owner gold into `crew` through the tool.

**Harness guard: secret manifests (2026-11-23, #207; RELEASED in 0.54.1).** Board task from a
consuming repo whose local fix `harness --force` erased three times. The shipped `pre_tool_use.py` pattern now
matches a secrets file only when its name starts with `secret(s)` (`(?<![\w-])`), and cuts Helm
`templates/secret(s).y(a)ml` before matching. The board's proposed `(^|[/\s'"=])` anchor was measured and rejected:
it let `.secrets.toml`, Windows paths and metachar-glued names (`x;secrets.json`) through. Outgoing template kept
under `_shipped/`, hash re-pinned; 28 cases in `tests/test_harness_hooks.py`. The Helm exemption requires the name to
end there (security review: `secret.yaml~`, `*`, `-old`, `$X` were laundered). Accepted: any `templates/` dir counts
(no `Chart.yaml` check), and a glued short option (`grep -fsecrets.json`) passes, like `my_secrets.json`. `--force`
was not silent (it writes a `.bak`), so no overlay mechanism: the cure is the upstream template.

**Crew walk-through, first-day gaps (2026-11-19; RELEASED in 0.54.1).** From the first real crew
mate's onboarding: `docs/crew.md` step 5 now registers the mate's own brain at user scope (`gingugu init`
installs hooks only and never registered the server), and adds notes for a `.local` host, a TLS-inspecting
proxy (`uv tool install --system-certs`, `SSL_CERT_FILE`), and `claude` missing from PATH in the VS Code extension.

**Report verb tags (2026-11-19; RELEASED in 0.54.1).** `tui/keygen.classify` checks the line's verb
before the `already` substring, so the repo-rules `removed` line (whose note says "protocol already loads")
is tagged `[ OK ]`, not `[SKIP]`; `adopted` joins the OK verbs. Spec:
`tests/test_tui_render.py::test_classify_verb_wins_over_an_already_in_the_note`.

**0.54.0 rolled out (2026-11-17).** Fleet (two Macs and the Pi) on 0.54.0. `gingugu harness` run on this Mac's repos (one with `--adopt`, three more, gingugu.com, and this repo): the user-level delegation block adopted, duplicate repo protocol blocks removed. This repo's `CLAUDE.md` loses its 117-line protocol copy and `.claude/settings.json` gains the force-push denies harness ships (branch `chore/harness-dogfood`).

**Deterministic TUI byte-identity test (2026-11-17, branch `fix/deterministic-tui-test`).** `test_hooks_are_byte_identical_on_a_fancy_terminal[read]` failed on macOS CI: the cold first run's env scan ran out of its 1s budget and dropped the `Env:` line the second run printed. Reproduced with a 1ms budget; the test now switches off the time-budgeted X-ray sections (env, docs, routes) so it compares terminal handling only.

**Hermetic test env (2026-11-17, branch `fix/hermetic-test-env`).** The release dry run for 0.54.0 failed seven
startup-contract tests because the shell exported `MEMORY_CREW=1` (set in `~/.claude/settings.json` env). The autouse
`conftest.no_persona` (which cleared only the persona) now clears `MEMORY_PERSONA` / `MEMORY_CREW` / `MEMORY_CREW_URL` for every test.

**Smart harness (2026-11-17; RELEASED in 0.54.0).**
`gingugu harness` becomes the after-upgrade command: a plain re-run refreshes an unedited older copy of any
managed hook/minion/skill (older template texts in `templates/harness/_shipped/`, `harness_shipped.py`), keeps
an edited one, and reports a current one as `no change`. It also installs, at user level,
`CLAUDE_CODE_SUBAGENT_MODEL=sonnet` and the subagent-delegation rules (`harness_global.py`: managed block in
`~/.claude/CLAUDE.md` + `~/.claude/docs/delegation.md`, `harness --adopt`). Verified on copies of a real install.
Specs: `tests/test_harness_refresh.py`, `tests/test_harness_delegation.py`, `tests/test_harness_subagent_model.py`.
Next: run `harness` across the owner's repos (dry run first), then consider having `fleet.py` run it after upgrades.

**No duplicate protocol in a repo `CLAUDE.md` (2026-11-17; RELEASED in 0.54.0).**
From a `/usage` review: Claude Code loads `~/.claude/CLAUDE.md` and the repo `CLAUDE.md` every request, and
`init` wrote the same ~6k-char managed protocol into both. `install_global_rules` now returns its status;
when the user-level file carries the block (`GLOBAL_COVERS`), `init_repo_rules(global_covers=True)` skips the
repo `CLAUDE.md`, strips a managed block an earlier run left (`.bak` first), and `harness` creates a
title-only file. `AGENTS.md` unchanged. `init_repo_rules` moved to the new `bootstrap/repo_rules.py`
(`global_rules.py` was at 300 lines). Specs: `tests/test_repo_rules_dedupe.py`.

**Crew mates (2026-11-13, #199; RELEASED in 0.53.0).** A crew mate is an agent on its own
machine with its own local brain that shares a brain through a scoped token (default `crew=write`): it
promotes its gold into the `crew` commons and talks on the board. Built so a new machine can join as a new
persona rather than another copy of an existing one, and so the promotion loop finally runs against a
scoped target. Server: `/token/derive` accepts a scoped token and derives no wider than it (named for it,
no origin, 8 live per parent, half of `MAX_LIVE` for all scoped parents); `Grant.parent` is re-checked on
every request (`serve.BearerAuthMiddleware._parent_still_covers`), so `crew remove` / revoke / narrowing ends
derived tokens at once; `/hook/inbox` takes a scoped token for its own persona. Client: `crew.py` (the link:
`crew.json` / `MEMORY_CREW_URL`, https or loopback only), crew mail in `board_hook._crew_mail`,
`crew_cli.py` (`crew add|remove|list|join|leave|status`), `token ssh-mint --crew` (rotates a crew token,
never mints an owner), `promote_crew.py` + `promote_cli.py` (`promote --to-crew`), startup contract
`MEMORY_CREW=1` / crew-mate clause. Guide: `docs/crew.md`. Specs: `tests/test_crew_{scoped,mail,cli,contract}.py`,
`tests/test_promote_crew.py`. Brain-host step outside the repo: a crew key's forced command needs a wrapper
that execs `ssh-mint --name "$1" --crew` as the service user - never the owner mint wrapper, which mints an
owner token for an unknown name.

**X7d route coverage (2026-11-13; RELEASED in 0.52.0).** The route join's recall is
bounded by the routes X7d reads, and only a rooted route matches a call. Django `path` routes are rooted and a `re_path` regex is read as a route only when it is one (named groups become `{name}`, anything else regex-shaped is `(route not literal)`); a class-based view (`X.as_view()`) names its class; a DRF `router.register` is the list and the detail route, mounted by `include(router.urls)`; a flask-restx or flask-restful class (`@ns.route` on a class, `api.add_resource`) is one entry per view method per path, with `Namespace(path=)`, `Api(bp)` and `add_namespace` prefixes; router subclasses (`UserAPIRouter(prefix=)`) keep their prefix; a Next.js app-router `route.ts` answers the URL its path spells, once per exported method; a route written without a leading slash (koa-router) is rooted and `new Router()` is a router; Go group closures (`m.Group("/x", func() {...})`) prefix what is registered inside them, an empty path is the group's own prefix, and a handler wrapped in calls is found. A Go call that only shares a verb's name (`slog.Any("error", err)`) is no longer an entry.
New modules: `xray/surface_class_py.py`, `xray/surface_regex_py.py`, `xray/lang/ts_surface_next.py`; the
Next.js route is applied at link time (`surface_link.Collector` `file_route`) because the parse cache is keyed
by content. Extractor version 7. Specs: `tests/test_xray_route_gaps_{py,restx,ts,go}.py`.
Measured, HTTP entries with a rooted route, 0.51.0 -> now: umami (Next.js) 0 -> 203, dify (flask-restx) 46 -> 993, paperless-ngx (DRF) 0 -> 89, linkding (Django) 0 -> 50, outline (Koa) 30 -> 258, gitea (Go groups) 857 -> 1150, mealie 279 -> 291; memos went from 26 routes, 17 of them logger keys, to 9 real ones.
Not read: DRF `@action` routes, a Django `include([...])` of a nested pattern list, Next.js `pages/api` files and `export { GET }` lists, gitea `Combo(...)` chains, generated grpc-gateway patterns; and a Python package rooted somewhere other than the repo root or `src/` (`api/`, `backend/`) resolves no cross-file mounts, so its routes stay as each file spells them.
The last of those bounds is not a route problem: `resolve.ModuleIndex` knows the repo root and `src/` only,
so every absolute import in such a repo is counted as external (relative imports still resolve): the import
graph, the call graph and the mounts all lose those edges. Entered on the board as row 1b.

**X7b HTTP routes as edges (2026-11-11, merged in #196, RELEASED in 0.51.0).** Nothing imports a route, so
a frontend's `fetch('/api/users')` and the handler that answers it never meet in the import graph. `code_xray`
`routes` / `gingugu xray routes` (`--files`, `--path`, `--limit`, `--json`) joins the routes this repo serves
(X7d entry points, mounted to full URLs, test files left out) to the calls that reach them (X23 route mentions;
a URL route now carries its host in the mention's detail). Modules: `xray/route_join.py` (the join),
`route_map.py` (the checkout map), `route_tool.py` (the action), `route_hook.py` (read line and edit note),
`route_show.py` (rendering). Router rules: a complete route matches only a call of its exact shape; a `{prefix}`
route matches on its known head and tail and needs at least 2 names; the most specific route wins, then the
server nearest the caller by directory, and a tie is flagged ambiguous; a path inside a URL to another host never
joins; generic routes are skipped; a call never joins a route in its own file. "Served nowhere here" = no route
answers it though it shares at least 2 leading names with one and it is not a base URL. With files: the routes
each file serves with who calls each, and the calls it makes with what serves each; without: every route by its
callers, the calls served nowhere here first. Read hook `Routes:` line (4 items at most); edit note, once per
route per session, 3 at most: an edit that adds a call served nowhere here (code callers only, and only when the
map is trustworthy: at least one call from code joined and `2 * unserved_code <= joined_code`) or stops serving a route other files still call.
`MEMORY_XRAY_ROUTES=off` silences it. Answered locally (stdio server, proxy, CLI), refused by `gingugu serve`.
No migration, no brain change. Measured: frontend-to-backend edges sampled correct 7/7, 6/6 and 7/7 on fully
mounted repos. Bound: recall depends on which frameworks X7d reads routes from.

**X17 for TS/JS and Go + multi-runner ledger (2026-11-09, branch `feature/x17-ts-go`, stacked on `fix/literals-timeout-flake`).**
The symbol/call graph now covers Python, TypeScript/JavaScript and Go. New: `xray/lang/ts_symbols_walk.py`
(walker), `ts_symbols_types.py` (type/value refs), `ts_symbols_valid.py` (cache shape check), `ts_exports.py`
(specifier resolution + barrel following, memoised), `ts_symbols.py` (linker); `go_symbols_walk.py`,
`go_symbols_valid.py`, `go_symbols.py` (linker). `extract.py` merges every adapter's Symbols via
`symbols.merge`; extractor version 5 with X7d, 6 with the routes slice, 7 with the route-coverage slice (caches rebuild once). Qualified names may contain `$`; Go methods are
`Type.Method` and a Go package (directory) is one name scope across files; TS `this.m()` and `new X()` are
calls, barrels (`export {x} from`, `export *`) are followed up to 8 hops. Calls stay a lower bound in every
language: TS interface-typed params, callbacks, Go interface values and function values stay unresolved
(counted, never guessed); a TS value returned by an external call (`const app = express()`) counts external.
Share of non-external calls resolved: Python 64.4% (gingugu), TS/JS 52.9% (vite, 1,650 files, parse 1.0s, link
0.06s), 78.4% (express example app), 62.5% (gingugu `ui/`), Go 75.4% (gin), 76.6% (bubbletea). A
linker that raises costs only its own language's call graph (`lang/symbols_guard.py`: logged with its
traceback, empty graph returned; the import graph and the other languages still land). Any other
adapter exception (parse, import linking; was `RecursionError` only) is caught per adapter in `extract.py`:
logged, that language's files stay nodes reported in `parse_errors`, its parse cache is dropped. The read note's
`Most called` line and the after-edit cross-file callers line work in any language (the `.py` gates are gone);
`Most called` also shows for a file with no import neighbourhood (a lone Go file - Go imports point at package
nodes). `lang.is_test(path)` dispatches per language and `hook_common.nearest_tests` ranks a test named for the
edited file first in every language (`test_x.py`, `x_test.py`, `x_test.go`, `x.test.ts`, `x.spec.tsx`). X11
ledger (`ledger.py` + new `ledger_runs.py`) recognises pytest, vitest, jest, npm/pnpm/yarn/bun `test`,
`go test` and `gotestsum`; failed test files come from each runner's summary lines (ANSI stripped; go plain and
`-json`: failing package import path + test-file basename only). A failed path matches a predicted one when equal
or one ends with the other on a `/` boundary; absolute paths, `..` paths, Go `_/<dir>` packages and paths over
512 chars are never kept.

**Test flake: literal-grep timeout on loaded CI runners (2026-11-09, branch `fix/literals-timeout-flake`).**
`tests/test_xray_literals_wiring.py::test_a_multiedit_is_swept_too` failed once on windows-latest
3.11 (#191) with no note: each literal's `git grep` gets `literals.GIT_TIMEOUT_S` (1 s) and then
drops the line, and a loaded runner can exceed it (rerun on unchanged code passed). An autouse
fixture in `tests/conftest.py` raises it to 30 s for the suite, since those tests check what is
found, not how fast; `test_the_sweep_stays_inside_the_hook_budget` still holds the 1.5 s wall
clock. Production timeout unchanged. Full suite 4408 passed.

**X7a: never 'set nowhere' past an unread file (2026-11-09, merged in #191 as 8499179, released in 0.49.0).**
Carried from X7c's security review. A file too big to read (256 KiB) or cut at the 200-name
cap may set or read any name, so `EnvMap.unread` (from `file_facts.read`) now names those
files, and while any exist: the read hook's `Env:` line says `X (not set in any file read;
<file> is too big)` (and `not read` for a set nobody reads) instead of `set/read nowhere
here`; the edit note's `set nowhere in this repo` line stays silent; `code_xray env` flags
`not set in any file read` / `not read in any file read` (sorted with the one-sided names,
not counted in `never_set`/`never_read`) and returns `unread`. A complete read keeps the old
wording. Spec: `tests/test_xray_env_unread.py` (8 tests). Full suite 4407 passed. Released in 0.49.0.

**X7c DB tables as edges (2026-11-09, merged in #190 as 3da7fd6, released in 0.49.0).** Third slice of X7 (edges
beyond imports), taken before X7b. Nothing imports a table, so the code that queries it and
the migration that creates it never meet in the import graph, and a rename or drop breaks
callers silently. `xray/table_scan.py` (pure: `(defines, drops, uses)` as (name, line),
names lowercased, one per name per line). Defines: `CREATE [TEMP|TEMPORARY] [VIRTUAL]
TABLE|VIEW [IF NOT EXISTS] [schema.]x`, `ALTER TABLE a RENAME TO b` (b defined, a dropped,
not a use), SQLAlchemy `__tablename__` and `Table("x", ...)`, Alembic `op.create_table`.
Drops: `DROP TABLE [IF EXISTS] x`, `op.drop_table`. Uses: `FROM`/`JOIN`/`INTO`/`UPDATE`/
`ALTER TABLE` + name, and `ON x` only on a `CREATE INDEX`/`CREATE TRIGGER` line. In code
(.py, TS/JS, .go) keywords must be UPPERCASE - Python imports and prose look like lowercase
SQL; a `.sql` file is read in any case. A name must end where an identifier ends (not run
into `{ $ / : .` or a single `-`), so `f"FROM t_{n}"` and a Dockerfile `FROM python:3.12` in
a string are not tables. Skipped: SQL words, one-letter names, engine builtins (`sqlite_*`,
`pragma_*`, `pg_*`, `information_schema.*`, `pg_catalog.*`). `xray/table_map.py`: the checkout
map, per-file cache `xray-tables-<digest>.json` by size + mtime (owner-only, read as
untrusted), 256 KiB per file, 200 names per list; `dropped(m, name)` = drops in files that
neither define the table again (a drop + recreate in one file is a rebuild) nor are test
files. `xray/file_facts.py`: the cache plumbing now shared by `env_map` and `table_map` (git
listing, per-file size + mtime cache, untrusted load, time budget with a `>=` deadline,
`complete` flag, writes what it reached); `env_map` shrank from 153 to 61 lines, behaviour
unchanged. `xray/table_tool.py`: `code_xray` `tables` / `gingugu xray tables` (`--files`,
`--path`, `--limit`, `--json`) - per file, what it defines (with who else uses each), drops (with who
still uses each) and uses (with where defined, and where dropped); without files, every
table with counts, one-sided first (`defined nowhere here`, `dropped, still used`, `used
nowhere here`), a table seen only in test files as `tests only`, last; refused by
`gingugu serve`, answered locally by the proxy. `xray/table_hook.py`: a file's first read
adds `Tables: defines x (used by a.py, b.py +N); uses y (defined in schema.sql:12), z
(dropped in m.sql:3), w (defined nowhere here)` (defines first, 4 names at most, the file's
own tables not repeated as uses, users code before tests; a file no reader handles never
triggers a scan); the edit note adds, once per table per session, at most 3: an edit that
starts using a table defined nowhere here (only when the repo defines at least one -
otherwise its schema lives elsewhere) or dropped here, an edit to a table definition other
files use (`defines x, used by K other files`), or a drop of a table other files still use.
A hook's scan has a 1s budget and the hooks stay silent until every file has been read once.
`MEMORY_XRAY_TABLES=off` silences all of it and makes the action refuse; no migration, no
brain change. Measured on gingugu itself (604 files): cold map 0.53s, warm 0.043s, a read-hook
line about 40ms; 24 real tables, none one-sided. Out of scope for v1: columns, ORM use
through model classes (the import graph covers that), IaC-defined tables (X23's resource
names cover cross-repo). Security review (no HIGH/MEDIUM): a file too big to read, or cut
at the 200-name cap, is named `unread` (`TableMap.unread`), and while any exist neither the
hooks nor the tool say "defined nowhere" - `not in the files read` instead, and the tool
lists them; the cache key carries the scanner's version (`table_scan.SCAN_VERSION`; plumbing
`file_facts.VERSION` 2), a cache too big to read back is never written, cached line numbers
are capped, and the edit note scans each text once and skips one past the file cap. Spec:
`tests/test_xray_tables_map.py`, `test_xray_tables_tool.py`, `test_xray_tables_hooks.py`,
`test_xray_tables_review.py` (121 tests). Full suite 4399 passed. Released in 0.49.0.

**X7a env vars as edges (2026-11-09, branch `feature/xray-env`, merged to main in #189, released in 0.49.0).** First slice of X7 (edges beyond imports). Nothing imports an
environment variable, so the code reading `DB_URL` and the compose file, k8s manifest, CI
workflow, Dockerfile or example env template setting it never meet in the import graph, and
a rename on either side breaks silently. `xray/env_scan.py` (pure: literal upper-snake names
in known read forms - Python `os.environ[...]`/`.get`/`os.getenv`, JS/TS `process.env`,
`import.meta.env`, Go `os.Getenv`/`LookupEnv`, shell `${X:-}`/`${X:?}` - and set forms -
`export X=`, Dockerfile `ENV`/`ARG`, YAML `env:`/`environment:` blocks in list, map and k8s
`- name:` form, example env templates, `os.environ[...] =`, `monkeypatch.setenv`). A real
dotenv file is decided by name and never opened; names and lines only, never a value.
`xray/env_map.py` runs it over the checkout with a per-file cache by size + mtime
(`xray-env-<digest>.json`, owner-only, untrusted on load; 0.33s cold, 0.04s warm on this
repo). `xray/env_tool.py`: `code_xray` `env` / `gingugu xray env` - per file, what it reads
with where each is set and what it sets with who reads it; without files, every name with
the one-sided ones first (`never set here`, `never read here`); refused by `gingugu serve`,
answered locally by the proxy. `xray/env_hook.py`: a file's first read adds `Env: reads X
(set in ...), Y (set nowhere here); sets Z (read by ...)` (4 names, config locations before
tests; a file no reader handles skips the scan); the edit note adds `- Env: reads X, set
nowhere in this repo` for a name an edit starts reading, once per name per session.
`MEMORY_XRAY_ENV=off` silences all of it; no migration. Spec: `tests/test_xray_env_map.py`,
`test_xray_env_tool.py`, `test_xray_env_hooks.py`. Security review: the scanner's dedupe was
quadratic per file (now per line); a hook's scan has a 1s budget, writes what it reached so a
big cold repo converges, and `EnvMap.complete` keeps the hooks silent on a partial map; cached
lists are capped; the dotenv gate ignores case. 4278 passed.

**X22 in the hooks: the docs citing a file (2026-11-09, branch `feature/xray-docs-hooks`,
stacked on `docs/board-resync`).** The docs map (0.45.0) answered only when asked: the
`docs` action and the brief. A full read costs 0.18s warm here (a git call per sibling
checkout; 0.58s cold, 27 docs, 17 siblings), too much for every hook call, so the hooks
read a per-repo summary instead, as X23 reads `links.inbound`. New `xray/docs_hook.py`:
`xray-docs-in-<digest>.json` (`{"v", "at", "files": {rel: [[doc, repo]]}}`, 8 rows per
file, 2000 files, 4 MB, owner-only, untrusted on load), refreshed by the read hook's map
on arrival when older than 10 minutes with `docs_map.read(budget_s=1.0)` (new kwarg);
names made inert like X23's (path characters only, 120 chars). A file's first `Read` adds
`Docs cite it: a, repo:b (+N more) - code_xray docs names them all.`; the edit note adds
it for any file type; the Bash X-ray adds `<rel>: Docs cite it: ...` for a changed source
file and `<rel> was deleted. Docs still cite it: ...` for a deleted one (3 named, the rest
counted and left unclaimed). The edit note and the Bash X-ray share one claim per file per
session; Bash never refreshes. `MEMORY_XRAY_DOCS=off` silences all of it; no migration.
The text helpers moved from `docs_map.py` (was 315 lines) to `docs_text.py`. Spec:
`tests/test_xray_docs_hooks.py` + `tests/test_xray_docs_budget.py` (34 tests). Security review: the sibling budget now holds
inside a sibling (checked per doc; `scan.commit` takes a timeout; a sibling past it keeps
its last reading), and a summary `at` no clock gives reads as bad (it overflowed the float
maths past the hooks' handlers; X23's `inbound` had the same and is fixed too).

**Codebase X-ray in every language we can parse - phase 1 MERGED (#150), released in
0.30.0; phases 2 and 3 not started.** Extraction runs through one adapter per language (`xray/lang/`): Python stays on `ast`;
TypeScript/JavaScript and Go parse with tree-sitter from pinned grammar wheels (core
dependencies), never run. Go imports packages, so a package is a node (migration 021:
`xray_files.lang`/`kind`). Measured: gingugu (383 Python + 52 TS/JS files) 0.49s; vite
(1,638 TS/JS) 0.66s extract, edit hook 0.89s cold / 0.21s cached; bubbletea (116 Go
files, 67 packages) 227 edges, 0 unresolved. Phase 2: Rust, C/C++, Bash, HCL/Terraform,
Ruby, PHP, Lua/Luau (path imports). Phase 3: Java, Kotlin, Scala, C#, Swift, Elixir
(convention imports, more `certain: false`). Language follow-ups: tree-sitter-typescript
0.23.2 (the newest on PyPI) predates TS 5.0 `export type * as X from` and the JS grammar
trips on JSX `class=` (9 of vite's 1,638 files report a parse error, edges recovered);
`tsconfig` `extends` to a package (`@tsconfig/...`) is skipped; `exports` star patterns
are not resolved; a go.mod `module ( ... )` block reads as malformed.

**Board #1 (was #5 until 2026-11-01) Codebase X-ray - X14 map on arrival RELEASED in 0.32.0 (#153); X19
X-ray brief RELEASED in 0.34.0 (#157); X20 brief on the board RELEASED in 0.35.0
(#158), live-test fixes in 0.35.1 (#159), not-available note in 0.35.2 (#160), repo on
the line in 0.36.0 (#161); X15 writes from any tool RELEASED in 0.37.0 (#163); X16 incremental refresh
RELEASED in 0.38.0 (#164); X17 symbol graph (Python)
RELEASED in 0.39.0 (#165; TS/JS + Go released in 0.49.0); X-ray tuned for the agent
RELEASED in 0.40.0 (#166); X3 scar tissue RELEASED in 0.41.0 (#168); X4 history + X6
blind spots RELEASED in 0.42.0 (#170); X22 docs map RELEASED in 0.45.0 (#174); X23 cross-repo links RELEASED in 0.46.0 (#176),
in the hooks in 0.47.0 (#177/#178); removed-key readers in the edit note RELEASED in
0.48.0 (#182); X22 hook surfaces built on `feature/xray-docs-hooks`, released in 0.49.0; X21 symbols on the brain owed** (2026-10-30). The
end goal was restated: a sophisticated map before any work starts, so the map
reaches the agent on reads and on any write, not only through the edit tools. New
items X14-X21 (section 19); build order X14, X19, X20, X15, X16, X17, X3, then X4/X6.

X-ray tuned for the agent (2026-10-30; he asked the agent that uses X-ray what does not
work, then: change it, build what you need). Measured in the X17 sail: about 10 edit
denies, every one re-issued unread, none changed a decision; transitive reach in a
hub-heavy repo named ~185 files for nearly every file. Built: (1) the deny fires only
on a blind edit (no X14 read claim, no own write this session) - the proposed size gate
was dropped, blindness was the signal; (2) a PostToolUse note after an Edit/MultiEdit
(`xray/edit_note.py`, doorway `post_edit_xray.py`, `gingugu hook edit`) names the
cross-file callers of the definitions touched and their nearest tests, from the cached
symbol graph (~30 ms); (3) direct importers and nearest tests lead everywhere, no
transitive line in the neighbourhood, dot-dirs out of the map's entry points, and a test
named for the changed file ranks first in every language (`hook_common.nearest_tests`); (4) X11 lean: a
local ledger (`xray/ledger.py`) records each note's predictions by call and by import and
each test run's failures (pytest, vitest, jest, npm/pnpm/yarn/bun test, go test, gotestsum - see X17 for TS/JS and Go above); `gingugu xray score` compares them. Reverses the 2026-10-27
X2 call (deny every first edit) for every non-blind edit, on his instruction. `harness.py`
now derives its hook list from `settings._HOOKS` (was 302 lines, now 296).

X17 (design approved 2026-10-30; Python first, TS/JS and Go since - see In Flight): the Python parse also records definitions (qualified
name, kind, line span from the first decorator), import bindings, call sites and
instance types per scope (`xray/symbols_walk.py`, content-only, parse-cached; extractor
version 3, now 4); `xray/symbols.py` resolves calls through scoped definitions, import bindings,
classes named in scope (constructor, annotation, `with`) and `self`/`cls`, counting every
call resolved / external / unresolved and never guessing. Client-side only, cached as
`xray-symbols-<sha16(root)>.json` beside the graph cache; not in the brain payload. Edit
tripwire names the definitions an `Edit`/`MultiEdit` lands in and their callers
(`xray/edit_symbols.py`); the read neighbourhood names a file's most-called
definitions; `code_xray` `callers` (`xray/callers_tool.py`) answers for one symbol,
locally (serve refuses, proxy answers). Measured on gingugu: 9,660 calls resolve (64.7%
of non-external), 7,767 edges, walk 0.57s cold / link 0.03s, cache 1.2 MB; edit deny
0.125s warm. Follow-ups: TS/JS + Go symbols (built, see In Flight); inherited methods (base classes are not
recorded); `pkg.mod.f()` (attribute chains) and re-exports through `__init__` are not
resolved; a module-level call is not propagated to the module's importers; the
symbol edge count has no cap of its own (the import graph's is 500k), and `callers`
rebuilds its reverse index per call. Hardened from the security review: cached names
must be dotted identifiers (both caches), rendered names are capped at 120 chars, the
edited file is read with the scan's 2 MB cap, `enclosing` is one sorted pass, and a
deeply nested cache reads as missing.

X14: a PostToolUse hook matched `Read|Grep|Glob` (`gingugu hook read`,
`xray/read_hook.py`) adds the repo map on a session's first touch of a repo and a
file's neighbourhood (rank, importers, nearest tests, imports) on its
first `Read`; it informs, never blocks, and shares the edit hook's graph cache
(`xray/hook_common.py`). Silence is claimed too, so a quiet file costs one look per
session; a graph build killed by the hook timeout is not retried in that session
(marker older than 30s). Measured on this repo: first read 1.1s (cold build),
later reads 0.5s. Switch: `MEMORY_XRAY_MAP`. Follow-ups: printable file names reach the agent verbatim (quoted
only when they hold control characters) - the edit hook has the same exposure.

X1 follow-ups (not built): `TYPE_CHECKING` imported under an alias; a module
present under both the repo root and `src/` (reported, not guessed); git
submodules, linked worktrees, unusual filenames; a test for a file changing
mid-capture; `overview.top` and the payload's `skipped` are bounded but not
paged; a git `core.fsmonitor`-style check for other config that runs code.

## Recently Completed

**Security hardening: token-file lock, Explorer headers, pinned actions (2026-12-29, `fix/security-hardening`, unreleased).**
`token_lock.py` holds an OS lock (`flock`; a byte-range lock on Windows) on `<db-dir>/serve_tokens.json.lock`
around every `TokenStore` writer (`add`, `rotate_crew`, `add_owner`, `revoke`, via `@token_lock.exclusive`), so a
revoke and a rotation in two processes take turns; 10s wait, then a `ValueError` the CLIs already report.
`webui.Handler.end_headers` adds `X-Frame-Options: DENY`, `frame-ancestors 'none'`, `nosniff`,
`Referrer-Policy: no-referrer` and `Cross-Origin-Resource-Policy: same-origin` to every response of `gingugu ui`'s own
server; under `--dev` the page comes from Vite, which sends the framing, sniffing and referrer headers itself
(`ui/vite.config.ts`). Lock errors name no path (an SSH mint prints them to a crew mate), and a directory that
cannot take file locks is reported as that, at once.
Every workflow action is pinned to a commit hash; `.github/dependabot.yml` keeps the pins current. Tests:
`tests/test_serve_tokens_lock.py`, `tests/test_webui_headers.py`. No migration, no tool-surface change.

**X7d routes, cross-file mounts and the surface hook line (2026-11-10, #195; RELEASED in 0.50.0).**
Follow-on to the attack-surface map below. Every entry carries `method` and `route` (`xray/surface_route.py`;
`{prefix}` = a prefix set at runtime): HTTP method + URL across Python, TS/JS and Go, MCP tool/prompt name or
resource URI, CLI command names plus each `[project.scripts]` name. Same-file prefixes (FastAPI `APIRouter`, Flask
`Blueprint`, NestJS `@Controller`, gin/echo `Group`, chi `Route`/`Group`) and cross-file mounts
(`xray/surface_mounts.py`: `include_router`, `register_blueprint`, Django `include`, Express `app.use`, routers
passed into functions, `setGlobalPrefix`, chi `Mount`, package-level Go routers; one entry per URL, max 8).
`EXTRACTOR_VERSION` 6. Limit: a mount through an untracked value (a Go struct-field router) is not followed.
Hook lines (`xray/surface_hook.py`, `MEMORY_XRAY_SURFACE=off` silences): the read hook names the entry points in
a file and the sinks in it that entries reach; the edit note diffs before/after and says what the edit makes
reachable, adds, or sits on, once per fact per session. No migration.

**X7d attack-surface map (2026-11-10; RELEASED in 0.49.0).** Fourth slice of X7 (edges beyond imports), the one
that makes it a security instrument. `code_xray` `surface` / `gingugu xray surface` (`--files`, `--path`,
`--limit`, `--json`) lists every entry point with the sinks it reaches through the X17 call graph; answered
locally (stdio server, proxy, CLI), refused by `gingugu serve`. Sinks in this order: `exec`, `eval`,
`deserialize`, `sql`, `fs`, `secret`, `net`, `db:<table>` (X7c table uses joined to the enclosing definition).
Shortest path per sink by breadth-first reach, test files left out. Modules: `xray/surface_catalog.py` (closed
per-language catalogues), `surface_records.py`, `surface_link.py`, `surface.py`, `surface_tool.py`,
`symbols_model.py`, `surface_walk_py.py`, `lang/ts_surface_walk.py`, `lang/go_surface_walk.py`. Python, TS/JS and
Go; a lower bound, like the call graph under it. Measured on gingugu itself: 47 entries, 39 reach a sink, 2.6s
cold. Spec: `tests/test_xray_surface*.py`. No migration, no brain change.

**Plain `gingugu init` refreshes a stock old hook (2026-11-06, #186; RELEASED in 0.48.1).** Rolling out 0.48.0 showed `init` skipping every
existing hook ("exists; use --force"), so the new PreToolUse doorway reached no
existing repo without `--force`, which rewrites every hook. New
`bootstrap/shipped.py` records the sha256 of every shipped version of the 8 hook
templates. `write_file` refreshes a file matching an older version (it holds nothing
of the user's; a .bak is still written) and skips anything else. A pinned-hash test
fails whenever a template changes until the outgoing hash moves to `previous`. The 7
wired repos across both Macs got the 0.48.0 doorway by a one-file copy at rollout.

**The CLI is a Win95 keygen (2026-11-06, #185; RELEASED in 0.48.0).** The human-facing commands were plain text. New
`gingugu.tui` package (replaces `bootstrap/theme.py`): `caps` detects truecolor -> 256 ->
16 -> plain and unicode -> ASCII; `report()` plays the keygen window, progress bar,
LEVEL-grouped results and the score/achievement finale for `init` / `harness`; `run()`
wraps `remote`, `credential`, `token`, `promote`, `embed` and `scripts/release.py` with an
intro and an exit-code outro; `gingugu party` (alias `iddqd`) is the cracktro. `synth` renders an original
8-bar 140 BPM loop deterministically to the user cache dir (`GINGUGU_CACHE_DIR`
overrides) and `audio.Music` plays it
(afplay / paplay / aplay / winsound), killed with the command; on whenever the show
animates, `GINGUGU_QUIET=1` mutes. Machine paths never import it
(`test_tui_machine_paths.py`: a static import check plus six hook entry points
byte-identical under a pty). Demo: `scripts/cli_demo.py`. Checked on macOS
(pty runs, and the maintainer heard it live); Windows consoles and Linux audio players
are covered by tests only.

**memory_stats names the vault's machine (2026-11-06, #184; RELEASED in 0.48.0).**
Sessions on a machine with no vaulted credentials kept reading `credentials.total: 0`
as data loss. New `machine.py`: `name()` (sanitised short hostname, moved from
`remote._default_name` so the login token name, the board's machine and stats agree)
and `describe(health)`, which stamps the block with `machine` and adds a zero-count
`note`. Both local `stats.py` and the remote-mode `LocalVault.health` / `patch_stats`
go through it; the `memory_stats` docstring says the count is this machine's vault.
Tests: `test_stats_vault_machine.py` plus an empty-vault case through the real proxy.

**Board mail reaches sibling sessions on one machine (2026-11-06, #183, board
5d5854a0; RELEASED in 0.48.0).** Two sessions of one persona on the same machine never received each
other's posts: `_inbox_where` counted an own-persona post as mail only from another
machine. It now also counts one whose `author_agent` and the reader's agent session are
both known and different; `is_me` compares persona, machine and session (each only when
both sides are known), so `_reply_to` / `_route` send a reply to a sibling's post back to
that sibling. The writing session never sees its own post, and a reader with no session
id keeps the old rule (a watcher started by a session reads the same
`CLAUDE_CODE_SESSION_ID`, so it shares that session's identity and never echoes it).
Every inbox surface already passed the reader's session. Read receipts stay per persona. Tests: `test_board_sibling_sessions.py` plus a
real-HTTP `/hook/inbox` case.

**X-ray lists who reads a removed key (2026-11-05, #182, board d5639dd5;
RELEASED in 0.48.0).** Nothing imports a data
contract, so renaming the key of an emitted JSON line left its readers (tests asserting
`line["status"]`, runbooks, monitor queries on `@status:error`) invisible to the import
graph. The post-edit note (`xray/edit_note.py`, new `xray/literals.py`) now lists who
still reads a KEY an `Edit`/`MultiEdit` removed: a quoted literal (`"status"` /
`'status'`) no new string still quotes, or an unquoted key (Python kwarg `status=`,
TS/JS object key `status:`). One `git grep -n -I -F --untracked` per key (1s timeout),
word-boundary checked; delimited forms only (`"x"`, `'x'`, `` `x` ``, `@x` facet, and
`x:` outside non-test code). Unquoted keys search everything but non-test code, not
other code (the symbol graph covers that). Excludes the edited file, generated files and
lockfiles. Labelled `Text matches, not import edges`; 5 named plus `(+N more)`; over
`TOO_COMMON = 40` files it says `too common to list` with the count (40 measured on
gingugu: p50 5, p90 28, p95 44 of 150 sampled quoted keys). At most 3 keys per edit, once
per (session, repo), off with `MEMORY_XRAY_TRIPWIRE`, never raises. Measured 26-111ms per
key on gingugu. `Edit`/`MultiEdit` only, after the edit (a `Write` has no old text).
4041 tests passed.

**Deletes need no terminal; the big-delete gate (2026-11-05, #181, board task 0b9ea472;
RELEASED in 0.48.0; the hook prompt live-checked in the terminal 2026-11-05 and in the
VS Code extension 2026-11-09).** Every destructive tool
(`memory_forget` hard delete, `memory_consolidate` dropping originals,
`memory_namespaces` delete, `memory_import` replace, `credential_delete`) takes
`confirm`: `true` is the confirmation for an ordinary delete, so a client with
no MCP dialog (the VS Code extension) no longer dead-ends into a terminal
command. A big delete - any namespace delete, any credential delete, a
consolidate or replace-import over 10 memories, hard deletes past 10 in one
session - goes through the big-delete gate (`destructive.py`): gingugu's
PreToolUse hook answers `ask`, so Claude Code's own permission prompt shows in
every mode (measured headless: an `ask` beats an allow rule and holds in auto
and bypass, becoming a deny when nobody can answer; checked interactively in
bypass mode), and leaves a single-use approval that the local server, or the
proxy in remote mode (`proxy_gate.py`), requires (hard deletes past 10 are gated
by the hook alone: it asks, nothing is checked server-side). The PreToolUse doorway now
passes deletes through to the package. Forks (`agent_type: "fork"`) get the
main thread's rights in the minion fence, and the harness CLAUDE.md block names
forks as the parallel path for hard work. New `scripts/live_rig.py` runs a
checkout's doorway, hook and server live in Claude Code on a scratch brain.
Daily-use sweep: no other path dead-ends into a terminal (the remaining
`run gingugu ...` messages are setup or recovery). 3956 tests passed. Existing
projects pick up the new doorway on `gingugu init`.

**Board claims say which session holds a task, and every surface asks for one
(2026-11-05, #180; RELEASED in 0.48.0).** A task one Beepboop
session was building stayed open, so a second session was shown it as new work: nothing
asked the working session to claim it, and a claim named only the persona. Migration 023
adds nullable `board_posts.claimed_origin` / `claimed_agent`; a twin session's claim takes
the task out of the reader's inbox; a losing claim names the holder; re-claiming from the
holding session is a no-op; `done` stays by persona. Claim/done moved to `board_tasks.py`
(`board.py` re-exports). The prompt hook's board mail, `board` `read` (`next`), the startup
contract and the protocol rules all say to claim before working, including a task handed
over in chat. 3840 tests passed; four mutants killed.

**X23 hook lines, named-repo recall and read speed (2026-11-03, #177 + #178; RELEASED in 0.47.0; cold reads on worker processes - 48 checkouts ~9s - #179, RELEASED in 0.47.1).** On top of 0.46.0. Recall: a sibling
repo named outright (bare hyphenated name, `owner/name`, GitHub URL; a `releases/download/<tag>/`
asset is a `pin`, an ArgoCD `repoURL` a `deploy`) is a whole-repo link of the file's kind
(`docs`, `ci`, new kind `mention`) flagged `named`, joined only when it names a checkout read
here; prose citations read through markdown emphasis; double-backtick spans count as literals.
Measured against a hand-made map of a real multi-repo ecosystem (26 edges between checkouts on
that machine): edge-level recall 11/26 -> 21/26. Perf on 48 checkouts: warm read 9.0s -> 2.9s,
join 3.0s -> 0.7s (#177, merged). Cold read 56s -> 19.5s (#178, released in 0.47.0):
generated code skipped by name and head marker (97% of one .NET repo's C# was EF migrations),
cheaper line guards, repo-name candidates pruned to real checkouts before the caps (a big
repo's hyphen words had crowded its real names out), generic route tails need a host, and
`gingugu xray links --warm` run by `fleet.py upgrade` after install. Recall held at 21/26. Hooks: every links read writes `xray-links-in-<digest>.json`
per checkout read; the read hook's map and a file's first read, and the edit note (any file
type), name the outside repos from it; `MEMORY_XRAY_LINKS=off` silences them. New files:
`links/mentions_repos.py`, `inbound.py`, `cache.py`, `join_index.py`. The suite's autouse
fixture points `MEMORY_XRAY_REPOS` at an empty folder. 3812 tests passed.

**Startup contract stops arming the board watcher (2026-11-03,
fix/no-idle-board-watch).** Measured from local transcripts: four Claude Code
sessions left open overnight re-armed the `Monitor` on `gingugu board watch` at
every 30 minute expiry, 173 Opus calls and 49.6M tokens between midnight and
10:30 on an empty board (up to ~490k context per wake). The SessionStart
contract and the protocol block (`### Board watcher` -> `### Board mail`) now
say mail arrives with the next prompt and forbid the watcher. `board watch`
itself is unchanged; Codex's `--exec` sidecar wakes only on a post. Rollout
needs `gingugu init --force` per repo: each repo holds its own hook copy.
Tests: `tests/test_board_watch_contract.py`.

**X23 cross-repo links (2026-11-03, #176, board task 435a1c84; RELEASED in 0.46.0).**
Which other checkouts on this machine lean on this repo, by the names the code already
uses, with no map file in any repo (a hand-declared map was rejected on purpose).
`xray/links/` (`model`, `provides*`, `mentions*`, `prose`, `index`, `join`, `ripple`, `tool`,
`render`): each checkout (this one + siblings, the docs map's discovery) is read for names it
provides (packages, pushed images, served hosts, routes, IaC resources) and mentions (CI
checkouts, submodules, git-URL and package deps, image refs, hosts, route and resource
literals, `repo@sha` cites, doc prose). A mention of a name another repo provides is a link
(kinds `ci source pin deploy runtime data cite docs`), certain or flagged; routes are weak
names; cites are drift-checked; private hosts called by two or more repos and served by none
are `shared`. `code_xray` `links` / `gingugu xray links` (20s budget; with `files`, the
links into them plus a ripple up to 3 hops) and the brief's `Other repos leaning on these
files` / `Ripple across repos` (3s budget, never costs the brief). Facts cached per checkout
(`xray-links-<digest>.json`, size + mtime, extractor-source digest; 8000 files per repo,
256 KiB per file). Switch `MEMORY_XRAY_LINKS` (default on); local only, `gingugu serve`
refuses it; no migration. Also changed: the docs map (X22) now reads owner-qualified paths
and prose ("lives in owner/name, as path") in sibling docs, with a matcher version in its
cache. Measured on 18 real checkouts: cold read 1.0s, warm 0.3s, 0.5 MB of cache. Recall
measurement and the hook surfaces followed on `feature/xray-links-recall` (see In Flight).

**X22 docs map (2026-11-02, board task 0c965b43).** The board task: remember where
runbooks live and which ones a change touches. A client-side reverse index from a repo
file to the docs that cite it (`xray/docs_map.py`, `docs_cites.py`, `docs_tool.py`).
A citation is a path mention resolved to exactly one repo file with X3's matcher
(`scar_query._TOKEN` + `scars._resolve`); an ambiguous name cites nothing and a doc
never cites itself. Doc extensions `.md .mdx .markdown .rst .txt .adoc`. It also reads
sibling checkouts (directly under the `MEMORY_XRAY_REPOS` roots or the default home
folders, tracked docs only; another checkout with this repo's own identity, a
worktree or second clone, is skipped): a sibling doc counts only repo-qualified paths
(`<name>/path`; X23 adds `<owner>/<name>/path` and prose placing a path in the repo) and GitHub blob/tree/raw links to this repo's origin, since a bare
path there means the sibling's own file. Caps: `MAX_DOCS` 5000, `MAX_DOC_BYTES` 256
KiB, `MAX_SIBLINGS` 64, `MAX_TOKENS` 1000 per doc (path tokens and GitHub links each); siblings share a 3s budget per read (`SIBLING_BUDGET_S`; past it a sibling keeps its cached entry or is skipped); a doc name that is absolute, has `..`, is a symlink or resolves outside the checkout is refused; a sibling whose identity fails `repo_id.valid` is skipped; a cache over 16 MiB is ignored; shown names are cut at 200 characters. Cache: owner-only
`xray-docs-<digest>.json` in the hook-sessions dir, untrusted on read; local docs
re-read only when size or mtime changes, a sibling only when its HEAD moves. Switch
`MEMORY_XRAY_DOCS` (default on). Surfaces: the X-ray brief (X19, so `gingugu xray
brief` and the board brief) gains `Docs citing the changed files:` and `Docs still
citing a deleted or renamed file:` (D paths and R old paths; <= 5 docs per file then
`(+N more)`, <= 10 files per section then `(+N more files; code_xray docs names them
all)`, a sibling doc as `<repo>:<doc>`; data keys `docs` / `docs_gone`; a docs failure
never costs the brief), and `code_xray` `docs` (files: the citing docs per file;
without: totals plus the most cited files; local on stdio and in the proxy, `gingugu
serve` refuses it like `history`) with `gingugu xray docs [--files] [--path] [--limit]
[--json]`. No migration, no brain change. Measured on gingugu: 91% of the path tokens
in its 26 docs resolve to exactly one file in 0.11s, 314 files cited; a cold scan of
the sibling docs in ~/GIT (17 checkouts, 142 docs) takes 0.24s. Not built: the hook
surfaces (the edit note, the Bash X-ray, the read hook) - the planned follow-up.
Tests: `tests/test_xray_docs_map.py`, `tests/test_xray_docs_brief.py`,
`tests/test_xray_docs_tool.py`.

**Minions never spawn minions; harness ships a fenced `researcher` (2026-11-02,
board task 0790760f).** A Sonnet minion on the built-in general-purpose agent
spawned a minion of its own (general-purpose carries the Agent tool), and the
nested findings came back unchecked. `minion_fence.decide` now denies `Agent`/`Task`
whenever `agent_id` is set - the tool name is a parameter, so it holds for every
agent type. `gingugu harness` installs `researcher` (sonnet: Read, Grep, Glob,
WebFetch, WebSearch, the fenced brain, no Bash); the managed block says never to
use general-purpose for minion work; a test pins that no shipped agent holds Bash.
Research that needs `gh`/`git` stays on the main thread on purpose: a Bash
allowlist is a speed bump, not a fence. Tests: `tests/test_minion_fence.py`,
`tests/test_harness_install.py`.

**Board: an open task stays unread until claimed or done (2026-11-02).** Found
live: beepboop on one machine posted two tasks for the gingugu session; another
beepboop session read them 10s later, and the session they were meant for opened
to `unread: 0`. `board_reads` is keyed by persona only, so one session's read was
every twin's. `_inbox_where` now keeps an open task unread regardless of receipts;
messages are still read once. Tests: `tests/test_board_open_tasks.py`. The
`inbox` limit dropping the newest posts was left open here; fixed 2026-12-03 (newest
window, plus a `since` cursor for `board watch`).

**Board #4 groundwork: query acts + harness notices out of the prompt hook (RELEASED
in 0.43.0, #171; 2026-11-02).** Discovery first (read-only snapshot of
the Pi brain, 3,408 query_log rows, 2026-09-30 to 2026-11-02): (1) 1,218 of 2,481
prompt-hook queries were `<task-notification>` events, not prompts - 44 injected
memories; (2) the "acted on" label the paraphrase set needs could not be recovered after
the fact - most fetches of memories a query never returned were unrelated to it,
because `access_log` carries a long-lived MCP session, updates and relations carry none,
and `result_ids` held only the ranked hits. Where an agent fetched a memory its query
returned (~59), it was rank 1 about a third of the time, in 4-10 about a quarter.
Built: `recall_gate.strip_notifications` in `prompt_hook._recall` and the brain's
`serve_hooks._run_recall` (which now also applies the same length/ack gate); migration
022 adds `query_log.extra_ids` (related extras + capability pointers, written only when
non-empty so a pre-022 store still logs) and `query_acts` (`query_acts.py`, via
`store.log_act`): fetch (`memory_search ids`), excerpt, update, relate (both ends,
single and batch) and forget, each tied to the newest of the same session's last 200
queries that returned the memory, with its rank (NULL for an extra). Tests:
`test_prompt_hook_notices.py`, `test_query_acts.py`, `test_query_acts_wiring.py`; the
migration-019/021 tests no longer hard-code "latest". Next: let it collect for a few
weeks, then rerun the discovery against `query_acts` before designing any ranking fix -
the template-noise item stays parked until then.

**X4 history as a second graph + X6 blind-spot map (RELEASED in 0.42.0, #170;
2026-11-01).** Built on his "do x4 and x6" with a session-long go; design
measured first (gingugu, flask, httpx full histories). `xray/history.py` reads the last
1,000 non-merge commits (`git log --no-merges --no-show-signature -M --name-status -z
--format=%x01%H%x1f%aE`, 10s timeout; measured 0.05-0.11s for 1,000-3,800 commits),
parsed as a sequence so a path holding the header byte stays a path, renames followed
newest-first onto today's names; keeps per-file churn, per-file author COUNTS (no
identity is kept) and pairs shared >= 5 times; cached owner-only by HEAD
(`xray-history-<sha16(root)>.json`). `xray/hotspots.py` (pure): hotspots = churn x rank x
authors; coupling = code-maat logical coupling with its published defaults, verified in
its source (`cmd_line.clj`: min-revs 5, min-shared-revs 5, min-coupling 30,
max-changeset-size 30; `logical_coupling.clj`: degree = shared / average revisions),
`hidden` when neither file imports the other; X6 blind spots = imported source (no
packages, no `__init__.py`) no test imports directly and none is named for (the
`nearest_tests` rule), by rank over authors, fewest commits on a tie. Measured: a
direct-import-only "tested" marked 20 of 23 httpx files untested (its tests import the
package), with naming 8; rank/(commits x authors) put 1-commit example files first on
flask, rank/authors puts `ctx.py` first. Surfaces: `code_xray` `history` (optional
`files` focus) and `blindspots` (`xray/history_tool.py`; serve refuses, proxy answers
locally), `gingugu xray history [--files] [--path] [--limit] [--json]` and `gingugu xray
blindspots [--path] [--limit] [--json]`, and
the read neighbourhood's `Changes with (no import): <file> NN%` (top 3, before the
scars; `MEMORY_XRAY_HISTORY`). On gingugu: hidden pairs `edit_hook`/`read_hook` 67%,
`database`/`test_migrations` 73%; top blind spots `ui/src/types/index.ts` (17
importers), `secret_file.py`, `xray/local.py`. Tests: `test_xray_history.py`,
`test_xray_hotspots.py`, `test_xray_history_tool.py` (68). Security review: a failed
log is remembered per HEAD so the read hook pays one timeout, not one per file; paths
decode as `scan` decodes them so non-UTF-8 names match the graph; the git output has no
byte cap of its own (bounded by the 10s timeout, as `brief`'s diff is). Not built: X4's per-commit
architectural drift (needs the import graph of past trees; extraction reads only the
working tree); TS/JS test naming (`*.test.ts`) is not a "named for" match yet.

**X3 scar tissue (RELEASED in 0.41.0, #168; 2026-11-01).** (Design approved 2026-10-28; it plugs into the X14 read hook and the X2
tripwire.) X3 links memories (bugs, decisions, gotchas) to the files they are about, so
a file surfaces both what depends on it and what it has cost before. On the first Read of
a source file in a session, and in the deny reason of a blind edit, X-ray appends
`Scar tissue: N memories name this file:`, the top 3 as `- <type> <date>: <title> [<id>]`
and `(+K more; memory_search ids=<id> reads one in full)`. A leaf file with no importers
(no neighbourhood) still gets its scar lines under a `GINGUGU X-RAY: <path>.` header. An
informed edit gets no extra friction; its scars came with the read. Derived at read time,
never stored: no migration, no new table, schema unchanged.
Brain side `xray/scar_query.py` (`scars(conn, namespace, basename)`, `path_tokens`,
`valid_basename`): an FTS5 phrase match on the basename in ONE project namespace, types
bug/decision/architecture/fact/pattern only (workflow/context/preference left out),
non-deprecated, newest first, at most 200 hits; it keeps a hit only if a path-like token
ends in the basename, and returns id/type/title (<=200)/created_at/paths (<=64 tokens).
It never sees a checkout. Remote: owner-only `POST /hook/scars` in `serve_hooks.py`,
client `hook_remote_flows.remote_scars` (3 s `SCARS_TIMEOUT_S`); any failure is no
scars, never a local fallback. Client side `xray/scars.py`: resolves each hit's path
tokens against the checkout's source files (the full path, or a `/`-bounded suffix only
one file has; a name two files share is never guessed, so counts are a lower bound);
score = type weight (bug 3, decision/architecture 2, fact/pattern 1; doubled when the memory's title names the file) / number of repo
source files the memory names, newest first on a tie; reads only the repo's own project
namespace, never crow; in a git worktree the namespace is the MAIN checkout's folder
name (`project_name`, the worktree's `.git` file); `__init__.py` skipped; honours `MEMORY_GRANT`
(no read on the namespace, nothing); never raises. Switch `MEMORY_XRAY_SCARS` (default
on). Tests: `test_xray_scar_query.py`, `test_xray_scar_remote.py`, `test_xray_scars.py`,
`test_xray_scars_wiring.py` (103); a security review hardened rendering (every field
flattened), bounded the scan (first 20,000 characters, FTS pool 500, tokens <= 256) and
validates the derived namespace; a conftest autouse sets `MEMORY_XRAY_SCARS=off` so no
test reads the developer's real brain. Measured on the real gingugu brain (760 memories):
`edit_hook.py` 2 scars, both on point; `database.py` 17, top three real bugs and
architecture notes; `storage.py` 31; `search.py` 15 FTS hits but 0 scars, because the
bare name is shared by two files. Remote mode needs the brain on the release that has
`/hook/scars`; an older brain answers 404, which reads as no scars.

**A worktree session reads its repo's memory (RELEASED in 0.41.0, #169;
2026-11-01).** `prompt_hook.namespaces_for` and the SessionStart contract named the project
namespace after the cwd folder, so in a linked worktree (`.claude/worktrees/fix-y`) prompt
recall, memory tripwires, minion warm-up and board mail asked for namespace `fix-y`.
Reproduced live: this repo's worktree gave `['crow', 'beepboop', 'wt-namespace']`. New
`project_name.py` reads the worktree's `.git` file (`gitdir: <main>/.git/worktrees/<n>`)
and answers the main checkout's folder, with no git process on the per-prompt and
per-tool-call path; a submodule keeps its own name; any surprise is the folder. The
stdlib SessionStart template and this repo's copy carry the same logic as `_project`;
X3's `scars.project_namespace` now uses it too (no `git rev-parse`). Tests:
`tests/test_project_name.py`. Repos pick up the template on `gingugu init`.

**X16 incremental refresh (RELEASED in 0.38.0, #164; 2026-10-30).** The
hooks' local graph build parses only files whose bytes changed. Each language adapter
(`xray/lang/__init__.py` `Adapter`) is split into `parse(rel, data)` (what the file alone
says, JSON-safe, a function of the bytes and extension only), `valid(raw)` (strict shape
check of a cached raw) and `link(raws, manifests)` (resolution, tests, entry points,
packages, the parse-error list: path- and repo-dependent, always rerun); `extract` is
`link` of `parse`. The Python AST walk moved to `xray/resolve_walk.py` (JSON-safe import
records `["i", ctx, name]` / `["f", ctx, level, module, [names]]` plus `is_main_guard`) and
`resolve.resolve_records` applies them to the module index. New `xray/parse_cache.py`: a
per-repo JSON file `{"header": {format, gingugu version, Python major.minor, extractor
version, tree-sitter parser versions}, "raws": {adapter: {"<ext>:<sha256>": raw}}}`. Any
header change empties it, any load problem reads as empty, every cached entry is
re-validated and a bad one re-parsed (including a record with an unhashable field),
pruned to the live sources on every save, owner-only 0600, atomic temp + rename, not
written past 64 MB, a write failure skipped; the key uses the adapter extension the name
ends with, so a file named just `.tsx` keeps the tsx grammar. `extract.extract(path,
parse_cache=None)`; `hook_common.graph()` passes `<state_dir>/xray-parse-<sha16(root)>.json`
(beside `xray-graph-...`, same 7-day sweep), so the edit tripwire, map on arrival, bash
write hook, X-ray brief and board brief all use it. `handlers/xray.py` (`code_xray`) and
`proxy_xray.py` do not. No migration, no tool change, no new switch; fingerprint, payload,
brain store and ranking unchanged. Measured through `hook_common.graph` on this Mac:
django (3,050 files) cold 4.3s, unchanged 0.37s, one-edit rebuild 0.82s (a full 4.3s
before); vite (1,639 TS/JS files) cold 1.0s, one edit 0.48s; a cold build is unchanged
from main (4.05s vs 4.03s on django); django's parse cache is 1.1 MB. **Dropped from the
roadmap: refresh in the nightly dream pass.** The dream runs on the brain, which may be a
remote server, and the brain cannot read a client's checkout (X1: parsing is
client-side). Refresh after writes stays lazy: the next hook call pays only for what
changed. No deltas go to the brain either: ingest stays full, because linking always
reruns (an unchanged file can resolve differently when another file appears); only
parsing is cached. Suite 3127 passed.

**X15 writes from any tool (feature/xray-bash, released in 0.37.0, #163; 2026-10-30).** A `Bash` call's
writes get their X-ray: a `sed -i`, a codegen script or a `git checkout` changes source
behind the edit tripwire. `gingugu hook tool` (`xray/tool_xray.reason` ->
`xray/bash_hook.before`, through the existing `pre_tool_tripwire.py` doorway) snapshots the
dirty set (`git status --porcelain=v1 -z --untracked-files=all`, sha256 of each file <= 64
KiB, `size:mtime_ns` above) of up to 8 candidate checkouts - the command's cwd repo, every
repo the session touched (`xray/bash_state`, `xray-repos-<session>/`), the checkout of any
existing path in the command; > 500 dirty paths skips a repo, 4s budget, never denies. A NEW
doorway `.claude/hooks/post_bash_xray.py` (matcher `Bash`; new because `gingugu init` skips an
existing entry, so a changed matcher would never reach an initialised repo) runs `gingugu hook
bash` (`post_tool_hook` -> `bash_hook.after`): per changed source file its direct importers, reach and
nearest tests, for a deleted file its old importers from the graph cached before the command
(`hook_common.cached_graph`); <= 5 files in full, the rest counted, <= 8800 chars. Informs only;
shares the edit tripwire's `xray-shown` claim both ways. Switch `MEMORY_XRAY_TRIPWIRE` covers
both. Limit: a repo the session never touched, reached only by a `cd` inside a script, is not
watched. Live-verified through both real doorways in a scratch repo. Tests:
`tests/test_xray_bash_hook.py` + `tests/test_xray_bash_hook_wiring.py`.

**repo_id roots dedupe (fix/roots-dedupe, released in 0.36.1, #162; 2026-10-30).** A live check of
0.36.0 from a non-repo dir resolved `gingugu/gingugu` to `~/GIT/gingugu` and rendered
the brief, but `repo_id.roots()` listed `~/GIT` and `~/git` (one folder on macOS:
`resolve()` keeps the given case). Roots now dedupe on `(st_dev, st_ino)`. Test:
`tests/test_xray_repo_id.py` (skips on a case-sensitive filesystem).

**X20 part 2, repo on the board line (feature/xray-repo-id, released in 0.36.0, #161;
2026-10-30).** `xray: <repo> <range>`: the sender nudge stamps the checkout's origin as
`owner/name` (else its folder name); the receiver uses its cwd only if it is that repo,
else exactly `<root>/<name>` under `MEMORY_XRAY_REPOS` or `~/GIT`, `~/git`, `~/src`,
`~/code`, `~/projects`, `~/dev`, `~/repos`, `~/Developer`, origin-verified; none found
= one line naming the repo. New `xray/repo_id.py`; the repo token is gated before it
is part of a path. Rejected: the brain's namespace `path` (central brain, per-machine
paths, and `board watch` renders without the brain) and a config-file map. Tests:
`tests/test_xray_repo_id.py`, `tests/test_xray_board_nudge.py`.

**X20 not-available note (fix/brief-not-here, released in 0.35.2, #160; 2026-10-30).** A live
test found the brief never reached a Codex agent: its `board watch` runs with cwd =
the Codex thread directory, not a checkout, and `board_brief.attach` returned None
there, so the ref was dropped without a word. With no cwd or outside a repo it now
returns one line naming `gingugu xray brief --range <ref>`; the board mail and
`board watch` both carry it. Part 2 (repo identity in the `xray:` line, so the
receiver can find its own checkout) is a separate X item, design open. Tests:
`tests/test_xray_board_brief.py`.

**X20 live-test fixes (fix/xray-brief-clip, released in 0.35.1, #159; 2026-10-30).** A live run of
0.35.0 (board watch and prompt-hook mail as a test persona; happy, unknown and
option-injection refs all behaved) found two gaps, both fixed red-first.
(1) `board_brief._fit` cut an oversize brief on a line with no marker, so the
paging note and top-files line fell off unannounced; a cut now ends with
`board_brief.CLIPPED` inside the budget. (2) The PreToolUse doorway
(`pre_tool_tripwire.py` + its init template) dropped every main-thread
`mcp__gingugu__*` call, so the sender nudge never saw a main-agent board post;
a board `post` now goes through to `gingugu hook tool` (other gingugu calls
still dropped). Existing repos need `gingugu init --force` for (2). Tests:
`tests/test_xray_board_brief.py` (clip), `tests/test_minion_wiring.py` (doorway).

**Brief on the board, X20 (feature/xray-board-brief, released in 0.35.0, #158; 2026-10-30).** A board
post whose body has a line of its own `xray: <range>` arrives with the X-ray brief of
that range, rendered by the receiver from its own checkout (the post carries only the
ref). `xray/board_brief.py` (`ref_in`, `attach`): the first `xray:` line decides, the ref
must be alone on the line, at most 200 chars, then the same `_check_range` gate as
`code_xray` `brief`. Claude Code: the prompt hook's board mail (`board_hook.mail`, now
takes the prompt's cwd) appends at most one per prompt, up to 3500 chars. `board watch`
(`board_watch_emit`): an `xray` field on the JSON line, the brief appended to `text`,
`GINGUGU_POST_XRAY` for `--exec`, at most 3 per batch (`MAX_BRIEFS_PER_BATCH`), from the
watcher's cwd. An unknown ref gives one short line; not a git repo gives nothing; the
`board` tool docstring names the marker. Sender nudge (`xray/board_nudge.py`, wired in
`tool_hook._xray`): the first board `post` of a session with no `xray:` line, from a
branch ahead of the default branch (origin/HEAD, else main, else master), is denied once
with the exact line as the reason; the re-issue passes. Security review fixes: the range
is checked by git before any graph build, git runs under 10s (`scan.git(timeout=)`), the
brief passes the session to `graph()` so a killed build is not retried, mail marks posts
shown only after rendering, the watch brief is capped at 3500. Follow-up: the watch
`text` fence (`"""` + raw body) can be closed by a body - pre-dates X20; fixing it
changes the `text` format consumers read. Switch: `MEMORY_XRAY_BOARD=off`. Never raises.
The deny's user-facing `systemMessage` names what X-ray did (`tool_hook._emit_xray`: "asked a board post for its range" vs "stopped an edit").
Tests: `tests/test_xray_board_brief.py`, `_safety.py`, `tests/test_xray_board_nudge.py`.

**X-ray brief, X19 (feature/xray-brief, released in 0.34.0, #157; 2026-10-29).** An agent that never
fires the Read/Edit hooks (Codex reading via shell, editing via `apply_patch`) still
gets the X-ray map of a task when handed it. `code_xray` gains `action: "brief"` and a
`range` argument; the CLI is `gingugu xray brief [--range R | --files a,b] [--path P]
[--json]`. It returns the changed files (git range, named files, or the working tree
against HEAD with untracked files) placed by rank with importer counts, the combined
blast of the changed source (code and candidate tests), a repo top-5 and a compact
`text` (<= 8800 chars). Computed locally from the hook graph cache (`xray/brief.py`,
`xray_cli.py`); nothing is stored and the brain is never asked: `gingugu serve` refuses
it, the proxy (`proxy_xray`) answers it locally. For reviews, handoffs and
`gingugu board watch --exec`. Tests: `tests/test_xray_brief.py`,
`tests/test_xray_brief_tool.py`.

**Checkout guard (shipped 0.33.0, #156).** Several sessions sharing a
repo's primary checkout kept moving its branch under each other, carrying uncommitted
edits onto the wrong branch. `gingugu hook tool` now denies, every time, a Bash git
command that would move or empty the primary checkout (`switch`, `checkout` unless
paths follow `--`, `rebase` but `--abort`/`--quit`, `reset --hard/--merge/--keep`,
`stash` but `list`/`show`) and points at a worktree; linked worktrees pass. The parse
is quote- and heredoc-aware, so prose in a commit message is never read as a command.
`GINGUGU_PRIMARY_OK=1` passes one command; `MEMORY_CHECKOUT_GUARD=off` disables it.
Reaches every wired repo with the package upgrade; a plain `gingugu init` adds the
`.claude/worktrees/` ignore and the managed "Concurrent sessions" rule. Built in a
worktree from the start. Not built: a SessionStart warning (the gate makes it
redundant, and a template change needs `init --force`); `sudo`/`bash -c`/subshell
forms are not followed - the guard stops habits, it is not a sandbox.

**Docs audit is mandatory on every PR (shipped 0.33.0, #155).** The
`/creating-pr` skill - this repo's copy and the template `gingugu harness` installs -
now runs `ai-docs-auditor` on every PR, confirms each finding against the code, and
fixes every confirmed line in the same PR. Drift is fixed or it was not drift; it is
never reported as "noticed, not touched".

**0.32.0 released (2026-10-29): X-ray map on arrival (#153), roadmap X14-X18 (#152).**
Fleet: the Pi and the other Mac on 0.32.0; the new hook installed by a plain `gingugu
init` in every wired repo (gingugu and four others). Seen live: the map arrived in a running session on the first
`Read` after `init` wired it.

**Confirmations under Claude Code's VS Code extension (fix/vscode-elicitation).**
The extension (2.1.312) declares MCP elicitation but answers every request
`decline` unasked: its bundled Agent SDK falls back to `{action: "decline"}` when
the host wires no `onElicitation`, and it wires none. Every destructive call was
refused as "the user declined". `confirm` now treats a stdio client with
`CLAUDE_CODE_ENTRYPOINT=claude-vscode` as unable to ask (`can_ask`/`ask` take the
executing server's transport: over HTTP this process's env says nothing about the
client), and the proxy strips elicitation from the `initialize` it forwards
(`withhold_dialogs`) so the brain refuses the same way. New `gingugu credential
list|delete` (`credential_cli.py`) for deleting without a dialog: TTY-only, type the
name back, no `--yes`. `tests/conftest.py` clears `CLAUDE_CODE_ENTRYPOINT`, which a
pytest launched from a VS Code session inherits. Drop `claude-vscode` from
`confirm._SHOWS_NO_DIALOG` once the extension shows the dialog.

**README synced with gingugu.com (docs/readme-sync).** The opening drops the
comparison framing ("existing memory tools...", "junk drawer") for a plain
explanation plus the three memory layers; a "How it is built" list carries
the seven design properties the site states; the features table gains the
pinned tier, hooks, dream pass, agent board and Codebase X-ray; the
architecture mermaid adds hooks, dream pass, board and X-ray; tests 1560+ ->
2,500+; gingugu.com linked under the tagline.

**README shows the current Explorer (docs/board-bookkeeping-0.29).** `docs/demo.gif`
(the pre-0.26.0 2D UI) is replaced by `docs/screenshots/explorer-brain.jpg` and
`explorer-dashboard.jpg`, captured from the live static demo, with a link to it.
Same branch: the In Flight entries for #139, #142 and #143 moved here as released
in 0.29.0, and product-spec's "unreleased" markers carry their real versions.

**Board: replies routed to the agent session that asked - MERGED (#143), released in 0.29.0.** Several sessions of one
persona shared one inbox, so a reply meant for the session that
asked reached all of them. Identity is Claude Code's `CLAUDE_CODE_SESSION_ID`,
stored only as `sha256(raw)[:32]` (`agent_session.py`); the proxy forwards it in
`X-Gingugu-Agent-Session`, the prompt hook sends it to `/hook/inbox` as
`agent_session`, and stdio and local `board watch` read the env. Migration 020
(schema v20) adds nullable `board_posts.author_agent` and `recipient_agent`,
never backfilled. A reply is routed to the `author_agent` of the addressee's
latest post in the thread; top-level posts, broadcasts and an unknown asker are
not routed. A routed post shows only to its session until it has gone unread
for `ROUTE_GRACE_SECONDS`, then to every session of the persona, so a reply to
an ended session is not lost. The 1-hour grace is a default the agent picked,
and is a one-constant change. Routing is not an access fence; the namespace
grant still is. Tests: `tests/test_board_agent_routing.py`.

**Board #5 Codebase X-ray - X2 tripwire on edit: MERGED (#142), released in 0.29.0.** In `gingugu hook tool`, the first Edit/Write/MultiEdit of a
`.py` file that other files import is denied once per file per session, with
the dependent count, the top 5 dependents by rank with hop counts, up to 5
candidate tests and an import-based-estimate caveat; the re-issued edit
passes. The graph is built locally from the checkout (the `code_xray`
extractor) and cached per repo by fingerprint, so it never touches the brain.
Own switch `MEMORY_XRAY_TRIPWIRE`. Measured on this repo (356 `.py` files):
first edit with a graph rebuild 1.46s for the whole hook process, cached 0.5s.
Tests: `tests/test_xray_edit_hook.py`, `tests/test_xray_edit_hook_wiring.py`.

**Board #5 Codebase X-ray - X1 blast radius: MERGED (#139), released in 0.29.0.** `code_xray` (`blast`/`overview`/`refresh`/
`ingest`), migration 019, `xray/` package, `proxy_xray`. Design and spec were
reviewed over the agent board before build; extractor built tests-first by a
minion. Measured on this repo: 347 files, fingerprint 0.07s, extract 0.41s,
ingest 0.01s; top ranks `models`, `grants`, `config`, `server`, `embeddings`;
dead-file candidates `hatch_build.py` and two `ui/demo_*` scripts. A second
review round (security reviewer + agent-board code review) added honest
coverage (every unread source is a skip with a reason), safe git
(`core.fsmonitor=false`), refusal of files outside the checkout before
anything is sent, `exact` vs `current` freshness, edge foreign keys and
`graph_digest` in migration 019, and cancellation in the proxy.

**Board watcher contract: MERGED (#144), released in 0.29.0. SUPERSEDED 2026-11-03: the contract now forbids the watcher (see Recently Completed).** The session-start
hook and the installed memory-protocol rules now tell an agent with a persona to keep
`gingugu board watch` running all session under its harness's background watcher
(Claude Code: `Monitor` at max timeout), never stop it, and re-arm it on expiry. No
persona, no watcher. Both the repo hook and the bootstrap templates carry it. Tests:
`tests/test_board_watch_contract.py`.

**CodeQL hardening (fix/codeql-hardening).** CI's token is now read-only
(`permissions: contents: read`), and the TLS probe in `remote_tls.py` plus the
TLS test server pin `minimum_version` to TLS 1.2, which Python 3.10+ already
defaulted to. The other six open CodeQL alerts were traced and dismissed as
false positives: `webui.py` path injection (guarded by `resolve()` +
`relative_to`), response splitting (MIME type from `mimetypes`), and the two
clear-text-logging alerts (taint source is the constant `_HOME_NOTE`).

**Lockfile moves to Pillow 13 (fix/pillow-fastembed-lock).** All 41 open
Dependabot alerts were Pillow 12.3.0, reached only through fastembed. Pillow
13.0.0 fixes them; fastembed 0.8.0 capped Pillow below 13 and 0.9.1 allows it,
so the lock moves fastembed 0.8.0 -> 0.9.1 and Pillow 12.3.0 -> 13.0.0.
Installs from PyPI already resolved these versions under `fastembed>=0.4,<1`;
this aligns dev and CI with them. The default model `BAAI/bge-small-en-v1.5`
keeps the same weights; on case-sensitive filesystems fastembed re-downloads it
once into a new cache dir. Suite and `bench_embeddings` green.

**SUPERSEDED 2026-11-03 (section is now `### Board mail`, forbids the watcher). Repo instruction files carry the board watcher contract
(docs/init-board-watcher).** `gingugu init` on 0.29.0 added the "Board watcher"
section to this repo's `AGENTS.md` and `CLAUDE.md`, so agents working on
gingugu itself keep `gingugu board watch` running all session, same as every
other repo.

**Skinny CI (chore/skinny-ci).** Windows test cells were near the 15-minute
cap (pytest alone ~11.5 min; one #139 cell was cancelled at 94% with no
failures). The suite now runs in parallel (`pytest -n auto`, pytest-xdist):
200s -> 55s locally on 4 workers. The matrix goes from 9 cells to 5 (every
Python on Ubuntu, 3.13 on macOS, 3.11 on Windows), lint runs once instead of in
every cell, and timeouts drop to 10 minutes so a slowing suite shows early.
Windows then ran slower in parallel than serially, and three cells isolated
why: the runner's C: temp drive (720s on C:, 209s with `TMP`/`TEMP` on D:,
792s with Defender real-time off). Windows cells now put temp on D:
(chore/revert-ci-probe). The first fast Windows run exposed a real
`board watch` bug: its cursor was a single `(created_at, id)` pair, ties are
ordered by insertion but ids are random, so a tied post with a smaller id was
never shown. The cursor now keeps every id delivered at its newest timestamp.

**Board delivery receipt - MERGED (#138), released in 0.29.0.** A post addressed to a persona
whose clients cannot read its namespace was stored, returned `ok`, and never
showed in their inbox. `post` and `reply` now return `delivery` for a
persona recipient: `visible` true, false (with a note naming the namespace),
or null when the brain knows no client of that persona. A persona is not a
token, so `board_delivery.recipient_grants` reads every live derived token
named `derived:<persona>` plus scoped tokens of that name (owner tokens name
machines and are skipped); `serve.build_app` hands the derived-token and token
stores to the context. The post is stored either way - grants change, and the
fence is unchanged. stdio answers unverified.

**Board: one persona on two machines - MERGED (#136), released in 0.28.0.**
Verified live: Beepboop on two Macs exchanged posts both ways. The
inbox hid every post by the reader's own persona, so Beepboop on two Macs
could never mail each other. Identity is now persona + machine: migration 018
adds `board_posts.author_origin`; `/token/derive` stamps `Grant.origin` with
the calling owner token's name (one per machine); `handlers/board.origin_for`
reads it (a direct owner call uses the token's own name; stdio and scoped
tokens have none). `board._inbox_where` treats your own persona's post as mail
only when both origins are known and differ; `board.is_me` makes reply
routing machine-aware. `/hook/inbox` takes the origin from the owner token
(`serve_hooks._endpoint(with_origin=True)`), never the body. Labels and watch
lines say "on <machine>". Limitation at the time: two sessions of one persona on
the same machine still read as one agent (fixed 2026-11-06, sibling sessions). A machine's name is its owner token's name,
set at `gingugu remote login --name` (default: the short hostname at login).

**Agent board PR 3: MERGED (#134), released in 0.27.0.** Board mail in the
prompt hook (`board_hook.py`, `POST /hook/inbox`, the doorway's persona
exception), `memory_context` `board.unread`, thread-aware replies, `parent_id`
on watch lines. Verified live after the rollout: mail on an 11-character
prompt, Tyrone's watcher replaced by his hook, no-`to` replies routed both
ways. The Pi's IPv6 fix survived a reboot.

**Agent board PRs 1-2: MERGED (#132 store/tool/push, #133 `board watch`),
released in 0.26.0.** Migration 017 (`board_posts` + `board_reads`), the
`board` tool and `gingugu://board/inbox/{persona}` with `subscriptions/listen`
push, and `gingugu board watch` (Monitor lines for Claude Code, `--exec codex
queue` for Codex / ChatGPT desktop, per-persona delivery cursor). Tyrone's
permanent wiring is live on this Mac (a Codex `SessionStart` hook spawns one
detached watcher per persona, pointed at the newest thread), and the first
round trip over the real Pi brain ran 2026-10-26. The Pi's wlan0 now has an
IPv6 link-local address: without it every client waited out a 5s mDNS AAAA
lookup per connection (add to the Pi bootstrap, a local script since 2026-11-01).

**Explorer overhaul: MERGED (#129 read API + remote mode, #130 3D brain
frontend, #131 fictional demo brain), released in 0.26.0.** Remaining Explorer
PRs (synapses + time-lapse + query lens; semantic layout + hygiene overlays;
presentation mode) stay planned.

**TLS diagnostics (board #1 + #2): MERGED (#124), released in 0.25.0, off the board.**
`remote_tls.speaks_tls` does an unverified handshake on an http URL's host and
port (a ClientHello only, no request, no token); `diagnose` turns a completed
handshake into "speaks TLS, run `gingugu remote login https://...`", carried by
preflight's refusal and a new `hint:` line in `remote status`. The mint ssh
argv moved to `remote_args.ssh_argv` to keep `remote.py` under 300.
`scripts/fleet.py status` parses each machine's `remote status` into one line
(URL, reachable, hint) and exits 1 on any unreachable machine. Live: the branch
named a TLS-only brain's mismatch over `http://` and stayed quiet on a
closed port; `fleet.py status` reported all three machines.

**Destructive tools ask the user (board #3): MERGED (#125), released in 0.25.0, off the board.** Five destructive paths ask the user through MCP
elicitation (SDK 2.x `Resolve` + `Elicit`, `confirm.py`): hard `memory_forget`,
a cascading `memory_namespaces` delete, `memory_consolidate(keep_originals=False)`,
an overwriting `memory_import`, `credential_delete`. Only accept with
`confirm=true` goes ahead; anything else, including a client that cannot ask, is
a refusal, unless `MEMORY_CONFIRM_DESTRUCTIVE=off` on the executing server.
Resolvers run before the grant fence, so they check it themselves, and each body
re-derives whether the call is destructive and checks existence first (a wrong
sentinel still refuses; a hidden id reads as not found, no dialog). Remote mode:
the brain's question relays through the proxy unchanged; the proxy's vault now
runs behind an in-memory MCP session (`proxy_vault_link.VaultLink`) with its
request ids renamed `vault-<nonce>:<id>` (a per-process nonce), since brain and vault both number their first
request 1. Spike (Claude Code 2.1.289): the CLI shows the dialog (accept /
decline / Esc = cancel; an unticked required box cannot be submitted); headless
`-p` cancels. Mutation-proven: always-allow fails 53 tests, no id rename fails
the simultaneous-questions test, unrouted answers hang.

**MCP SDK 2.x: MERGED (#122), released in 0.24.0, off the board.** `mcp>=2.3,<3`
(lock 2.3.0), `httpx` -> `httpx2` (`httpx` dropped from our deps). Every page of
the 2.3.0 docs was read, not just the migration guide, and it found what the
2026-10-17 survey missed:

- **Sync tools now run on a worker thread.** Every handler is a plain `def`
  over one thread-bound sqlite3 connection, so the first call would have
  raised `ProgrammingError`. The one tool wrapper (`_HeartbeatMCP`) and the
  vault's `_OnLoop` are now `async`, keeping bodies on the event loop as
  under 1.x. Proven by mutation: drop either and the suite fails with exactly
  that error.
- **`request_ctx` is gone and `ServerSession` is per message.** New
  `inbound.py`: an `MCPServer(middleware=[...])` middleware scopes the HTTP
  request and a session id to each message. The fence reads the grant
  through it; the access log keys on one id per stdio process or a digest of
  `Mcp-Session-Id` (a 2026-07-28 HTTP client is sessionless: NULL).
- **The proxy's lost-session check would have stopped matching.** 1.x's
  stand-in was `+32600`; 2.x uses `-32600`, and a 2.x brain's own 404 body
  (`"Session not found"`, plus two transport texts - the same in SDK 1.30 and
  2.3) is relayed verbatim. The check now matches the code *and* one of those
  texts, since `-32600` is also an ordinary error.
- **Serve:** `host` moved from the constructor to `streamable_http_app`
  (`serve.mcp_app`); the 4 MiB request-body default would refuse a whole-brain
  `memory_import`, so serve allows 64 MiB; `version=` is passed (2.x reports
  an empty one otherwise); subscriptions are off (nothing publishes).

Live, not just green: the branch's stdio server under a real Claude Code
2.1.289 headless client (store + recall, access-log id set), and the branch's
proxy (SDK 2.x) relaying to the Pi brain still on 0.23.0 (SDK 1.30) - read-only
calls, mixed-version rollout works. 1998 passed, 1 xfailed. Security review applied:
the vault refuses a non-object `arguments` (it could end the proxy), and
`remote login`'s probe now uses httpx2's trust (the OS store) like the clients.

**Release automation: MERGED (#123), released in 0.24.0.** `scripts/release.py X.Y.Z` runs
preflight and every `release.yml` gate locally (tests, lint, UI build, a wheel
that bundles the UI), then bumps, relocks, rolls the CHANGELOG, tags, pushes,
watches `release.yml` and waits for PyPI's index; `--dry-run` stops before
writing. `scripts/fleet.py upgrade X.Y.Z` upgrades every machine listed in
`~/.config/gingugu/fleet.json` (outside the repo) over SSH, the Pi as its
service user with a restart and health check. The `/releasing` skill drives
both; the Release State bullet and commit body stay a person's call. First
real run released 0.24.0 end to end, and `fleet.py` upgraded every other
machine.

**A missing hook grant fails open: MERGED (#119, merge `7d9ddf0`), released in
0.23.0, off the board.** Design approved 2026-10-17 (options 1 + 2):
every gingugu server publishes its grant and ancestor chain for its client's
hooks (`client_grants.py`, `<user_runtime_dir>/gingugu/clients/<pid>.json`),
and `hook_grant.client_grant` applies the publications that meet the hook at
its nearest ancestor (the lowest common ancestor is the client, past any
launcher); the hook's own `MEMORY_GRANT` and all publications must agree or
the hooks stay quiet and log why. A fenced server's file is withdrawn only on
a clean shutdown, so a crashed or grant-refusing one leaves a fence and the
hooks refuse. A client under 3s old is waited on (measured: the server is
spawned 51ms before SessionStart finishes). Hardened after two security
review passes (fail-open fallbacks, launchers, inherited minion mark,
ownership, the two-server race, stale files, cross-session meetings). Live
A/B on headless Claude Code 2.1.289 with the working tree behind `uv run` and
`MEMORY_GRANT=crow=read` only in the MCP `env`: fenced session injected
nothing, control injected `[gingugu/decision]`, and no publication was left
behind once SIGTERM withdrew it. Rollout: agent files from an older
`gingugu harness` (and hand-made ones) lack `MEMORY_SERVER_ROLE`, so while such
a minion runs its fenced server disagrees with the main one and the main
hooks go quiet - rerun `gingugu harness --force`. Not yet live-tested on Codex
(Tyrone).
Minion servers mark themselves (`MEMORY_SERVER_ROLE: "minion"`, templates and
this repo's agent files). New dependency: `psutil` (process tree on every CI
OS). Same branch: a minion in a folder Claude Code has not trusted starts with
no `brain` (inline agent-file servers need trust; measured 2026-10-17, CLI
2.1.289), so the warm-up says so and `gingugu harness` warns (`claude_trust.py`).
Tests first: `tests/test_client_grants.py` (the hook's side),
`tests/test_client_grants_publish.py` (publishing, withdrawal, signals, the
startup race, and a real client -> (server, hook) process tree),
`tests/client_grants_fixtures.py`, `tests/test_claude_trust.py`. Later option, not taken:
Claude Code also hands its MCP servers `CLAUDE_CODE_SESSION_ID`, a cleaner key
than a pid, but Claude Code only - Tyrone runs on Codex.

**Bookkeeping is not freshness: MERGED (#118, merge `d31cebe`), released in
0.23.0, off the board.** `storage.update` wrote `updated_at=now` on every call,
so a claim-only, tags-only or pin-only `memory_update` - and a call that changed
nothing - moved the write clock. That clock feeds both the `memory_context`
recency bucket and `decay.reference_timestamp` (the latest of `last_confirmed`,
`updated_at`, `created_at`), so reconciling a claim also made the note look
freshly checked to scoring and review hints, not only recent. Now `updated_at`
moves only when one of the record's own fields changes value; re-verifying
still moves `last_confirmed`. No migration. Tests first:
`tests/test_write_clock.py`; full suite 1933 passed.

**Hook recall honours the client's grant: MERGED (#115, 2026-10-17), off the
board.** `namespaces_for`
applies `MEMORY_GRANT`: a name the grant cannot read is dropped before any
lookup, so a client fenced to `tyrone=write,crow=read` no longer gets recall or
tripwire rules from the namespace its working folder names (a repo, or
ChatGPT's per-chat `~/Documents/Codex/<date>/<slug>`). A grant `stdio_grant`
rejects (empty, malformed, `*=write`) fails closed: no namespaces, and the
prompt and tool hooks exit before the network or the encoder. Unset changes
nothing. The `/hook/*` routes still trust the list they are sent - the client
holds the owner token either way, as the proxy does. Minion warm-up is fenced the same way: the agent file's grant is narrowed to
what the client can read (`hook_grant.narrow_spec`, a `*` entry kept) before
it is used or sent to `/hook/warmup` - found by the security review. Tests
first: `tests/test_hook_grant.py`, `tests/test_hook_grant_warmup.py`; full suite
1818 passed. Same branch, separate commit: in remote mode a namespace name the
brain's hook routes would refuse (a folder like `My Repo`) is left out of what
is sent (`hook_remote_flows._sendable`) instead of 400ing the whole request and
silencing crow and the persona; local mode keeps it
(`tests/test_hook_remote_names.py`). Still open after merge: Tyrone's wrapper
(`~/.codex/hooks/tyrone_hook.py`, outside the repo) must pass `MEMORY_GRANT` -
until the publish route (board #1, In Flight) is shown to work on Codex's
process tree - and Codex's tool names for tripwire matching are still
unobserved.

**TLS on the brain: MERGED (#116, merge `d9c0b69`, 2026-10-17), off the
board.** Secure by default off the box, zero-setup on it
(the owner's call, 2026-10-17: local must stay easy). Local (stdio) mode and a
loopback `gingugu serve` are untouched. A serve on any other bind generates a
self-signed EC leaf once in `<db-dir>/tls/` and serves https
(`serve_tls.py`; `MEMORY_SERVE_TLS=auto|on|off`, `MEMORY_SERVE_TLS_CERT` +
`_KEY` to bring your own, `MEMORY_SERVE_TLS_SAN`). `gingugu remote login` asks
the forced command for that cert (new `cert` verb) before it mints, pins it
beside the machine setting and files the token under the https URL; the
proxy, its token trade, the hooks and `remote status` verify against the pin
alone (`remote_tls.py`), and http to a pinned brain is refused. Rejected: a
Let's Encrypt DNS-01 cert (AWS credentials on the Pi, a public record for a LAN
host) and Tailscale (a new dependency where SSH already carries trust). Hardened by the security review against lockouts (the SSH session can see a
different environment from the service, and a cert may not name the host you
dial): login checks the live brain with the exact pin and writes it before
minting, a cert failure is reported as one with its fix rather than as
"unreachable", a corrupt pin fails closed, and the forced command re-encodes
what it prints. Tests first:
`tests/test_serve_tls.py`, `tests/test_remote_tls.py`,
`tests/test_remote_tls_login.py`, `tests/test_ssh_cert_verb.py`,
`tests/test_tls_end_to_end.py` (real TLS through the real app: the proxy and
`promote` reach a pinned brain, and a missing or impostor pin is refused by
the token trade, the hooks, `remote status`, preflight and the login probe -
the proxy's `/mcp` client only runs after the token trade has verified).
`gingugu promote` verifies through the pin too. Full suite 1918 passed. Live
test passed on the Pi with the branch wheel. Still to do: release it, then
Tyrone's `MEMORY_REMOTE_URL` to `https://`.

**One central brain (board #1 until 2026-10-17): DONE (2026-10-05; design approved 2026-10-02).**
Every step below shipped (B1, C, B2, D0 in 0.21.0; D live on a second
machine), and the item came off the board on 2026-10-17. A Raspberry Pi 4
on the home network holds the only brain; laptops, minions and non-Claude agents
connect to `gingugu serve` over HTTP. Hardware is provisioned (64-bit OS, brain
on a USB SSD, systemd service) and a copy of the real brain is serving there.

- **Measured on the Pi 4, real brain (~3,000 memories), model held warm:**
  prompt recall 438 ms median (cosine sweep 343, embed 46, lexical 48); a cold
  `gingugu hook prompt` process is 4.3 s. Same code on an M-series Mac: 103 ms.
  So recall runs server-side with the model loaded, and **the Pi embeds** -
  clients send prompt text. The sweep is the lever (numpy-vectorised scan,
  separate PR with its own bench).
- **Proven end to end:** a Claude Code minion whose agent file declares a
  `type: http` brain server with `headersHelper` (token from a helper command,
  never in the file) reached the Pi, read its granted namespace, and had a write
  outside its grant refused.
- **Fixed on the way:** remote clients got `421` from `gingugu serve`
  (shipped in 0.20.0).
- **Machine tokens + `gingugu remote`: shipped (#99).** One owner token
  per machine, minted over SSH by a key restricted to `gingugu token ssh-mint`,
  straight into the OS keychain - nobody handles a token. Verified on the Pi:
  the restricted key gets no shell, PTY or port forward; the minted token
  authenticates (200), a wrong one does not (401).
- **B1 (proxy) and C (derived persona tokens + `MEMORY_PERSONA`): merged
  (#100, `374dab6`), shipped in 0.21.0.** A bare `gingugu` relays to the remote brain
  when one is selected; the proxy trades the machine token for a short-lived
  derived token carrying the client's grant and home namespace. Verified live
  from a second process over the LAN against the Pi: a persona store lands in
  its home, a write to `crow` is refused, a read of `crow` is allowed, an
  ungranted namespace reads as not found. The security review's five findings
  are fixed. Full CI matrix green: the restart rig now waits out sse-starlette's
  loop-level exit watcher before clearing its global flag (it could re-set the
  flag under the next server, seen on 3.11), and the minion fence treats a
  rooted Glob pattern (`\Users\...`) as absolute, since Python 3.13 on Windows
  no longer does.
- **B2 (the hooks follow the brain): merged (#101, `23a367e`), shipped in 0.21.0.**
  In remote mode prompt recall, tripwires and minion warm-up never open
  the local DB: four owner-only routes on `gingugu serve` (`/hook/recall`,
  `/hook/tripwires`, `/hook/trip`, `/hook/warmup`). Tripwire rules are matched
  locally from a 60s cache; suppression stays on the machine and is sent per
  request, so the brain keeps no session state. C's minion-side half needed no
  code: agent files already set `MEMORY_GRANT` and
  `MEMORY_CREDENTIALS_ENABLED=false`, so a minion's own `gingugu` becomes a
  proxy on a derived token.
- **D0 (the vault stays local): merged (#102, `6b4f6a7`), shipped in 0.21.0.** Remote mode used to refuse to start with credentials on, which would
  have cost a cut-over machine its vault. The owner's proxy now serves
  `credential_*` itself from the local DB's vault tables and keychain
  (`proxy_vault.py`), swapped in for the brain's in `tools/list`; a credential
  call never reaches the brain and answers while it is down. A client with
  `MEMORY_GRANT` and credentials on is still refused.
- **D0 follow-up: merged (#103, `1004285`), shipped in 0.21.0.** With this machine
  switched, `memory_stats` showed `credentials.total: 0` - the brain's vault,
  which holds none - while `credential_list` returned the full local vault. The
  proxy now patches `memory_stats` replies with the local vault's summary. The
  suite also sandboxes the remote setting, so it runs green on a switched
  machine instead of trying to reach its brain.
- **Clients off the working tree.** ChatGPT desktop (Tyrone) and this machine's
  Claude Code now launch a pinned `uv tool` install of `gingugu`, not
  `uv run --directory` on the repo, so a branch switch cannot break them.
- **This machine is switched (2026-10-04).** `gingugu remote on` points it at
  the Pi; the Pi serves the same 3,053 memories the local DB last held.
- **D: a second machine switched (2026-10-05).** Another Mac on the LAN got its
  own mint key, pinned to its own name on the Pi, and verified to get no
  shell, PTY or port forward. It ran `gingugu remote login` and `remote on`,
  and runs the same persona as this machine. Live: `/mcp`, `/hook/recall`
  and `/hook/tripwires` all answer 200 from it. `remote login` has to run in
  the machine's own GUI session: over SSH the login keychain refuses writes
  (`errSecInteractionNotAllowed`), though the token is still minted.

**Released 0.22.1 to PyPI (2026-10-06): `gingugu harness` reports match what it does (#113).**
An end-to-end run of `init`, `harness`, `--migrate` and `--prune` against
fresh, fully-kitted and half-migrated repos found four reports that disagreed
with disk: `--migrate --dry-run` kept `hooks/utils/` that the real run moves
(hooks the run replaces now never hold it back); a repo without `CLAUDE.md`
got "nothing to do" then "below your existing rules" (`init` now creates it
for `harness`, reported as a new file, never through a dangling symlink);
identical bytes reported `overwrite` (now `no change`); dry runs said `would
write` and "Backed up" (now `would overwrite`, "would be backed up").
`tests/test_harness_reports.py`. This repo's own `repo-scout` agent is back
(shipped by `harness`, fenced to `crow` + `gingugu`).

**Released 0.22.0 to PyPI (2026-10-05): `gingugu harness` (#109).** A separate command that runs `init` and
installs the Claude Code harness this repo runs on: guard, JSON-lines event
logging, transcript backup, three fenced minions, `/creating-pr`, the `.ai/`
scaffold, a managed `CLAUDE.md` block and deny rules - with the voice/LLM hooks
left out so nothing installed needs an API key. Tests first
(`tests/test_harness_install.py`, `tests/test_harness_hooks.py`).

Dogfooded on this repo by hand: `session_start`, `stop`, `pre_tool_use`,
`pre_compact` and the new `log_event` are now the packaged templates, the 19
old per-event logging scripts are unwired in favour of `log_event`, and `Stop`
no longer runs `--chat`/`--notify`. This repo keeps its own gingugu-specific
minions, `creating-pr` skill and `CLAUDE.md` sections. After a restart the old
kit scripts and `.claude/hooks/utils/` were retired by the shipped
`--migrate` / `--prune` itself (below); `.claude/hooks/` now holds only the
eight scripts gingugu ships.

**`gingugu harness --migrate` / `--prune` (2026-10-05, same branch).** What the
hand migration above did, as a mode: replace gingugu's own hooks, unwire the
legacy per-event loggers for `log_event`, reset gingugu's hook commands to
canonical, and retire the legacy scripts behind exit-0 stubs so a running
session is never blocked; `--prune` clears the stubs and `retired/` after a
restart. Repo-specific agents and skills stay. Tests first
(`tests/test_harness_migrate.py`, `tests/test_harness_migrate_safety.py`). A
security review of the first build found prune deleting by name and by
directory; it now touches only what is provably the kit's (name + fingerprint)
and deletes only what a sha256 manifest proves it moved. Live-verified on a copy
of this repo's own pre-migration `.claude/`: 19 scripts and 10 `utils/` files
retired, real Claude Code clean, prune removed all 29, re-migrate a no-op.

Then run for real on this repo, which sharpened three reruns
(`tests/test_harness_rerun.py`): `--prune --dry-run` now lists the retired
originals the real run removes (a stub being removed no longer protects its
original); the `CLAUDE.md` harness block is left out when the file already has
its own `## AI Knowledge Base Enforcement` section; and `init`'s `.gitignore`
rules join its existing block instead of a second one under the same header
(code moved to `bootstrap/gitignore.py`).

**`gingugu init` aimed at the home directory does the user-level steps only
(2026-10-05, shipped in 0.22.0).** Run from `~`, init
wrote its hooks into `~/.claude/settings.json` - the user-level file, loaded in
every project - as `$CLAUDE_PROJECT_DIR/.claude/hooks/...`. In any project
without its own `init` the script is missing, `uv` exits 2, and Claude Code
treats that as a block for UserPromptSubmit and PreToolUse. Found setting up the
second machine. `settings.is_user_level` compares the target's settings path
with the user-level one; on a match init refreshes the managed `CLAUDE.md` block
and the `mcp__brain` permission, skips hooks, skill, `.gitignore` and repo rules,
and says to run `init` inside each project. `tests/test_init_home.py` (6 tests).

**Released 0.21.4 to PyPI (2026-10-05): proxy exits on stdin EOF (#108).**
Found live-verifying 0.21.3: a remote-mode `gingugu` answered `initialize`, then
kept running after its stdin closed (one probe lived ~58 min). `serve_stdio`
never closed the stdio write stream, and the SDK's `stdout_writer` runs until it
closes. Also, a refused machine token escaped `stdio_server`'s task group as an
ExceptionGroup, so `server.main`'s `except ProxyLost` (exit 1, "run gingugu
remote login") missed it. New `proxy.serve` (the async body, optional
stdin/stdout) closes the stream when `run` ends and unwraps `ProxyLost` via
`fatal_in`. The existing "client closing ends the proxy" test drove `run` on
memory streams, below the stdio layer; `tests/test_proxy_stdio.py` drives the
real SDK transport. Live: the branch build exits 0 after EOF. Full suite 1673
passed; proxy suites green on 3.11.

**Released 0.21.3 to PyPI (2026-10-04): preflight retries a slow brain
(#107).** A session opened with gingugu down: the proxy's one 3s
`/healthz` probe missed because the brain's `.local` hostname did not resolve after hours
idle, and Claude Code never retries a server that exits at startup. Cause, measured on the
Pi: it is on WiFi (`brcmfmac`) with power saving on by default - pings with 4s
gaps averaged 156 ms (max 392) against 9 ms back to back. `preflight` now
probes for up to 15s (backoff 0.5s, 1s, 2s cap; no probe starts after the
deadline); live, a dead host is refused at 16.5s, inside the 30s client connect
timeout. This supersedes the single-probe "unreachable brain" refusal in the
B1 entry below. Separately, Pi WiFi power save was turned off
(`802-11-wireless.powersave 2` on its NetworkManager connection; 4s-gap pings
then averaged 33 ms) - **a step for the Pi bootstrap script (board row 10 since 2026-10-18).** Tests:
three new preflight cases on a fake clock; full suite 1671 passed.

**Released 0.21.2 to PyPI (2026-10-04): proxy survives a brain restart
without losing calls (#106).** After the 0.21.1 Pi restart,
Tyrone's live proxy lost a whole batch of `memory_store` calls: the brain had
forgotten its derived token (401) and its MCP session (404), the first refusal
tore the link down, and the rest got "remote brain unavailable". Now a 401
renews the token and retries that request (`proxy_auth.SessionAuth`), a 404'd
request is re-sent once on the next link, and new calls wait up to 5s for a
reconnecting link. Both refusals are pre-dispatch, so nothing writes twice;
unknown-fate requests are still failed. Security review (sonnet) found two
holes, both fixed red-first: renewal is gated (a token must have been accepted,
or 10s passed) so a brain refusing every fresh token cannot mint one per call,
and a refused request over 10s old is errored rather than replayed. This supersedes the 0.21.0 rule below
that every in-flight request is failed. `preflight` moved to
`proxy_preflight.py` (re-exported) to keep `proxy.py` under 300 lines. Tests:
`tests/test_proxy_replay.py`.

**Released 0.21.1 to PyPI (2026-10-04): proxy answers pre-initialize probes
locally (#105).** Claude Code 2.1.287 sends `server/discover` before
`initialize`. The proxy forwarded it, the brain 400'd it (no session yet), the
link dropped, and the `initialize` behind it got "remote brain unavailable" -
every connect and `/mcp` reconnect failed. Any request before `initialize` now
gets `-32601` from the proxy and never reaches the brain; Claude Code falls back
to a plain `initialize`. Verified live against the Pi.

**Released 0.21.0 to PyPI (2026-10-04).** The central brain: machine tokens and
`gingugu remote` (#99), the remote-mode proxy, persona tokens and
`MEMORY_PERSONA` (#100), the hooks following the brain (#101), and the vault
staying local (#102, #103).

**Board #1 B1 + C: remote-mode proxy, persona tokens, `MEMORY_PERSONA` (merged
as `374dab6` (#100), shipped in 0.21.0).** A bare `gingugu` relays stdio to
`gingugu serve` when a remote brain is on, and never opens the local DB.

- `proxy.py` / `proxy_session.py`: preflight refuses to start (malformed, blank or
  `*=write` `MEMORY_GRANT`, `MEMORY_CREDENTIALS_ENABLED` not false, no keychain token,
  unreachable brain), warns on plain http to a non-loopback host, strips and
  refuses `credential_*`. Reconnects with backoff (0.25s to 5s), replays the
  client's `initialize`, fails in-flight requests and never replays them.
- `POST /token/derive` (`serve_derive.py`, owner tokens only) and `DerivedTokens`
  (in memory, TTL <= 1h, SHA-256 only, max 256 live): a derived `Grant` carries
  `home` (calls that name no namespace default to it) and `derived` (never
  reaches `credential_*`). The owner token never goes on `/mcp`.
- `MEMORY_PERSONA`: recall, tripwires and the SessionStart contract load `crow`,
  then the persona, then the repo. The memory protocol is three layers.
- Security review: five findings fixed, including a remote URL with userinfo
  refused, the `.env` hook match tightened: case-insensitive, blocks `.env`,
  `.env.local` and `.env-x` but not `.envrc`, `.env_local` or `app.env`, and a hostile repo directory name dropped from the contract.
- Verified live over the LAN against the Pi (see In Flight).
- Docs: `README.md`, `CHANGELOG.md`, `.ai/` updated for all of the above.

**Released 0.20.0 to PyPI (2026-10-02).** Warm minions (#96) and `gingugu serve`
answering LAN clients (#98). Cut so the central-brain Pi runs a published build.

**AI Fridays talk on the Claude Code harness (2026-10-02).** A 12-slide deck
at `docs/talks/ai-fridays/`, served by GitHub Pages at `/gingugu/talks/ai-fridays/`.
Covers CLAUDE.md, hooks, permissions, subagent tiers, the model resolution order
and warm minions, drawn as inline SVG diagrams.

- One HTML partial per slide under `slides/`, fetched in order by `deck.js`, so
  every file stays under 300 lines. Needs HTTP; `file://` shows an error slide.
- `ui-pages.yml` copies `docs/talks/` into the built bundle and redeploys on
  changes there. The talks stay out of `ui/public/` because `ui/dist` ships
  inside the wheel.

**Board #2 (warm minions): MERGED as `00b070d` (#96).** A subagent gets its
own fenced, pre-loaded brain.

- `MEMORY_GRANT` fences a stdio server like a scoped serve token; a bad spec or
  `*=write` exits 2 at startup.
- Fenced agent files (inline `brain` stdio server, `mcp__gingugu` disallowed),
  verified in two real Claude Code versions.
- `gingugu hook subagent` + `SubagentStart` doorway: warm-up using the spawning
  `Agent` prompt stashed by `gingugu hook tool`; `gingugu init` now wires five
  hooks.
- Minion fence in `gingugu hook tool` (data dir and searches rooted above it,
  CLI, inherited-server writes, credentials), own switch
  `MEMORY_MINION_FENCE=off`. The tripwire doorway now passes `mcp__gingugu__*`
  through when `agent_id` is set, so the fence sees a minion's inherited calls.
- Security review (`security-reviewer`): stash file 0600, swept, fenced agents
  only; session ids sanitised; set-but-blank `MEMORY_GRANT` refuses to start;
  grant parsed only from the `mcpServers` env block. Accepted: the fence keys on
  the server name `gingugu`; a failed hook fails open (accidents threat model).
- Inline agent-file servers: verified on Claude Code 2.1.215 and 2.1.287. On
  2.1.287 a project agent file needs the folder trusted; a user-level agent
  (`~/.claude/agents/`) loads untrusted.
- `gingugu init` allows `mcp__brain` in the repo and user-level settings, so a
  fenced minion's calls are not denied in repos that never allowed it.
- Threat model: accidents, not a hostile same-user process; OS sandbox and an
  audit-trigger undo log considered and declined.
- Tests: `test_stdio_grant`, `test_minion_fence`, `test_subagent_hook`,
  `test_minion_wiring`.

**Released 0.19.0 to PyPI (2026-10-01).** Twenty-nine PRs, #65-#93: scoped
serve tokens, tripwires, capability pointers, provenance and aboutness,
query-text logging, involuntary recall, tail-aware semantic search, the dream
pass on a schedule, auto-widen. Breaking: `credential_get` redacts by default.
Cut ahead of the central brain (board #1) on purpose, so that work starts
from a published baseline.

**Board #1 (scoped serve tokens): MERGED as `ad8f759` (#92).** Each
client of `gingugu serve` gets only the namespaces it needs, and the server -
not the client - holds the fence.

- **Grant model (`grants.py`).** A token's grant maps namespace names to
  `read` or `write`, `*` for any. Per-namespace rather than per-token because
  warm minions (#3) need read on a project and write on a scratch namespace.
  The grant is bound in a `ContextVar` for one tool call; a full grant binds
  nothing, so stdio, the CLI, background passes and the owner token run
  exactly the old code path.
- **Tokens (`serve_tokens.py`, `gingugu token add|list|revoke`).** SHA-256
  hashes only, in `<db-dir>/serve_tokens.json` (`0600`, atomic replace). The
  server re-reads the file when its `(mtime, size, inode)` changes, so a
  revoke is live on the next request. A file in a database table was
  rejected: a migration for a handful of rows, and the tokens would ride
  along in every DB backup.
- **Request to grant.** `BearerAuthMiddleware` resolves the header (owner
  token = full) and sets `request.state.grant`; the MCP SDK hands every tool
  call its own HTTP request through `request_ctx`, so the existing tool
  wrapper (`handlers/__init__.py`) reads it (`handlers/fence.py`) and binds it.
  An HTTP call with no grant is refused. The SDK's own `token_verifier` path
  was rejected: it needs OAuth `AuthSettings` and adds protected-resource
  metadata routes for what is a static token table.
- **Enforcement at store chokepoints, not handlers.** A Sonnet inventory of
  all 21 tools found the leaks a handler-only fence misses: id-only calls
  (`get`/`update`/`forget`, `search(ids=...)`, excerpt, relate, consolidate,
  tripwires), widening to every namespace on an empty scoped result, spreading
  activation and `include_related` crossing edges, `memory_context`'s
  cross-namespace bucket, `memory_edges`' far endpoint, the stats global
  block. Each now consults the grant: outside it reads as **not found**, never
  forbidden, so a token cannot probe for what exists. An omitted namespace
  means the grant, and never echoes the server's default name back.
- **Whole-brain tools closed** to scoped tokens: export, import, dream, the
  credential vault, and every `memory_namespaces` action except `list`.
- **The gate is a canary** (`tests/test_scoped_canary.py`): a hidden namespace
  that is also the server's configured default, every tool driven at it, zero
  leaks of its marker text, ids or name, and its rows byte-identical after,
  access clocks included. Five chokepoints are defence in depth behind
  `store.get`, invisible end to end, so each is also unit-tested on its own
  (`tests/test_grants.py`). Disabling any one of the 28 guards (each
  chokepoint, the fence, the token store, the owner-token write) fails the
  suite.
- **Security review** (`security-reviewer`) found no path to hidden content.
  Fixed from it: an HTTP-transport call with no request context now fails
  closed; `memory_tripwire add` answered a hidden id differently from an
  unknown one; `--ns '*=write'` minted an owner-equivalent token and is now
  refused (and such an entry never resolves); edge degrees counted hidden
  edges; a non-ASCII `Authorization` header raised instead of a 401; and the
  owner token file is now `0600` from creation, with a looser existing file
  tightened on start. **Accepted, count-level only:** `orphans` and graph
  stats still count edges into hidden namespaces; a concurrent `token add`
  can undo a `revoke` (no file lock; the CLI is run by hand); stats
  housekeeping and the activity heartbeat are store-wide side effects. Positive paths, including a real HTTP round trip and a
  revoke with no restart, in `tests/test_scoped_grants.py`.
- **Rode along:** `capability.lane` treated an empty namespace list as "every
  namespace".

**Board #1 (capability pointer): MERGED as `dcab9d4` (#91).** Memory can
now say a tool exists, not just how to do the job by hand.

- **`capability` memory type, no migration.** `{run, path?}` lives under a
  reserved `metadata.capability` key. `capability.check` holds the
  equivalence on the final state of every store/update: the type and the
  block come together or not at all, and unknown fields are refused so a typo
  cannot hide. Columns were rejected (migration plus FTS rebuild for no
  retrieval gain); a separate tool like `memory_tripwire` was rejected (a
  capability is 1:1 with its memory, and a two-call write goes unused).
- **Every read shows `capability: {run, path, exists}`**, compact too, since
  the run line is the point. `exists` is a read-time filesystem check:
  relative paths resolve against the namespace's repo `path`, and it is
  `null` when there is none on record (true today for most namespaces,
  `gingugu` included) and always `null` under `gingugu serve`.
- **A `capabilities` lane on `memory_recall`**: a capability-only cosine pass,
  best 2, never repeating a main hit, not credited as an access. Main ranking
  untouched. **The floor is 0.68, measured, not the prompt gate's 0.78**:
  three sample capabilities against ten written queries and every query in
  the live `query_log`. Relevant queries scored 0.647-0.852 (mostly
  0.69-0.75), so 0.78 missed 7 of 10; unrelated logged queries topped out at
  0.667. The three highest "unrelated" hits (0.69-0.79) were real logged
  queries asking how to read a Jira ticket - the rebuild this item was boarded
  for. Small sample; re-measure once real capability memories exist.
- **The prompt hook treats `capability` as actionable**, and the managed
  rules block teaches the write habit (store a reusable script as a
  capability; check `capabilities` before writing one).

**Board #1 (tripwires): MERGED as `64b9b08` (#90).** Involuntary recall
at the action: a `PreToolUse` hook matches the pending tool call against
explicit per-memory triggers and stops the call once with the memory in front
of the agent. Pure regex, no embeddings, no model judgment - a risky command
and a harmless one can read alike to an encoder.

- **Migration 016, a `tripwires` table** (new `migrations/tripwires.py`):
  `id`, `memory_id` (`REFERENCES memories(id) ON DELETE CASCADE`),
  `tool_pattern`, `input_pattern`, `created_at`, plus `idx_tripwires_memory`.
  Its own table because one memory can guard several calls and a trigger has
  its own lifecycle; the cascade means a hard-deleted memory takes its
  tripwires with it. `memories` and `memories_fts` are untouched.
- **`tripwire.py`:** `match_text` picks what a pattern is searched in (Bash ->
  the command; Edit/Write/Read -> `file_path`; NotebookEdit ->
  `notebook_path`; anything else -> the input as sorted JSON). `tool_pattern`
  is a regex full-matched against the tool name (`Bash` does not catch
  `BashOutput`); `input_pattern` is searched in the match text. One hit per
  memory, at most 3 (`MAX_TRIPPED`), patterns capped at 500 chars.
  `load_tripwires` skips deprecated and superseded memories but **not pinned
  ones**, and is the single seam where a remote brain would plug in.
- **`tool_hook.py` (`gingugu hook tool`, `PreToolUse`):** a `PreToolUse`
  `additionalContext` is delivered next to the tool *result*, after the call
  ran, so the only way to speak before the call is to deny it. The first
  matching call per session per memory is denied with the memory's title and
  summary plus "re-issue unchanged to pass", and a `systemMessage` tells the
  user a tripwire stopped a call. The re-issued call passes (suppression lives
  in `hook-sessions/tripwires-<session_id>.json`, separate from the prompt
  hook's state). `mcp__gingugu__*` tools never trip, so a bad tripwire can
  always be repaired. `MEMORY_TRIPWIRES=off` disables memory tripwires. The X-ray
  edit check (`xray/edit_hook.py`) is a second deny in the same hook, on its
  own switch `MEMORY_XRAY_TRIPWIRE`. Every failure exits 0
  silently, which is the normal permission flow. Each trip is logged to
  `query_log` as `tool='tripwire'`; misses are not (it runs on every tool
  call). Measured cost is about 150ms per tool call.
- **`memory_tripwire` tool** (`handlers/tripwires.py`): `add`, `list`,
  `remove`, and `test` (a dry run that never denies and never logs). The 17th
  memory tool; 21 tools with the four credential ones.
- **`gingugu init`** now wires four hooks: `PreToolUse` runs
  `.claude/hooks/pre_tool_tripwire.py` (timeout 15s), installed from
  `bootstrap/templates/pre_tool_tripwire.py.tmpl`. The doorway drops
  `mcp__gingugu__*` in stdlib before loading the package. (Since warm minions,
  board #2: five hooks, adding `SubagentStart`, and the doorway drops those
  tools only on the main thread - inside a subagent they go to the minion
  fence.)
- **Accepted v1 limitation:** after context compaction the memory may drop out
  of context while suppression still counts it as shown.
- **Also carries** the Windows `?` test skip (`2287e2c`) from #89's follow-up:
  the `?` case of the URI-hostile-path test cannot create its fixture on
  Windows, where `?` is not a legal filename character. Skipped on Windows
  only; the `#` and `%` cases passed there, which confirms the
  `Path.as_uri()` fix on Windows too.
- **Verified live:** after a server restart the brain migrated to schema 16.
  Two tripwires were seeded (`gh pr merge ... --delete-branch`, and a
  `Co-Authored-By: Claude` trailer). A matching Bash call was denied in a real
  Claude Code session, and the unchanged re-issue went through.
- Suite: 1118 passed, 1 xfailed. Unreleased; 0.18.0 is the latest release.

**Board #1 (query-text logging): MERGED as `844005a` (#89).** Step one of the
paraphrase question set (old #9): it starts the clock on collecting real
queries, which that set needs weeks of.

- **Migration 015, a `query_log` table** (new `migrations/queries.py`): one row
  per query, carrying `tool`, the query text, the namespace scope it actually
  ran in (`*` when unscoped or widened), the results as a JSON array **in rank
  order**, the session id, and a timestamp. Its own table rather than a column
  on `access_log`, because `access_log` has one row per *returned* memory: a
  zero-hit query left no trace there, and those misses are what the set
  measures. **Never pruned** - `access_log` keeps its 90-day window because
  `access_count` carries its aggregate; nothing summarises this table.
- **Logged:** `memory_recall`; `memory_search` with a query (an `ids` fetch or
  a listing is not a question); `memory_context`'s `task_hint` as
  `tool='context'`; and the involuntary-recall hook's prompt as `tool='hook'`
  (past the length floor, affect stripped, capped at 2000 chars). Hook rows
  carry Claude Code's session id, not an MCP one, so they do not join to
  `access_log`.
- New `query_log.py` (`record`, never commits, swallows database errors) and
  `store.log_query`. `memory_stats` gains `query_log_rows` in its global block.
- The hook's sweep stays read-only; logging opens its own write connection
  afterwards, waits at most 0.5s on a busy database, never creates a file, and
  swallows every failure so it cannot cost the turn its injection.
- **URI fix, found by the security review:** both hook connections now build
  their `file:` URI with `Path.as_uri()` (`recall_sweep.sqlite_uri`). A raw
  path containing `#` or `?` ended the filename early and dropped `mode=`, so
  the "read-only" sweep opened - and created - a stray empty database.
- `_merge_namespace_context` moved to `handlers/context_merge.py` to keep
  `handlers/recall.py` under 300 lines.
- **Also in #89:** `gingugu init` run on this repo (the
  `UserPromptSubmit` hook entry and `.claude/hooks/user_prompt_recall.py`), and
  init's gitignore block now covers `.claude/**/*.bak`, the copies it saves
  before replacing a user's settings or hook.

Out of scope, and board #9's job: labelling which memory a session then
acted on. 1064 tests pass (+38).

**Board #1 (hygiene): MERGED as `344215e` (#88).** Three code changes and
one store curation:

- **`gingugu serve --help` no longer starts the server.** It lists the
  environment-only knobs by their real `MEMORY_*` names; a stray argument
  exits 2 instead of being ignored on the way to binding a port.
- **`memory_stats` takes a comma-separated `namespace`.** It returns the
  namespace-independent fields (inventory, `access_log_rows`, `credentials`)
  once under `global`, plus each namespace's own stats under `by_namespace`.
  Single-namespace and unscoped calls keep their shape exactly. The startup
  protocol now makes one stats call instead of two, which removes the
  byte-identical duplicate that every session paid for. An opt-in flag that
  dropped the global fields from scoped calls was considered and rejected: it
  would silently remove fields from a response shape callers already have,
  and nothing in the repo reads them except the protocol.
- **Bulk `memory_relate`** via `edges`, capped like `memory_unrelate`'s batch.
  All-or-nothing: the set is validated in full, then applied inside one
  `atomic()` block, and each edge reports `created` or `exists`. `edges` is
  typed `list`, not `list[dict]`: FastMCP's argument validation rejects a
  non-object element before the handler runs, which would escape as a raw
  `ToolError` instead of a structured `ok: false`. `memory_unrelate`'s
  `edges` had the same gap and is typed the same way now, with a test.
- Splits to hold 300 lines: `memory_stats` moved to `handlers/stats.py`,
  `compute_hygiene` to `hygiene_stats.py`.
- **Pin skew**, fixed in the store rather than the code, per the 2026-08-31
  precedent: the two largest pins each kept their rule and moved their
  growing instance log to an unpinned `child_of`. The global pinned tier went
  from 48.1k to 38.0k characters, and its largest pin from 9,180 characters
  (19%) to 3,593 (9.5%), with the next at 3,356 - no single pin dominates it
  any more.

**Also in #88:** the repo's log-only `WorktreeCreate` and `WorktreeRemove`
hooks are removed. That hook replaces git's worktree creation and must print
the new path, so it had broken every `isolation: worktree` subagent here.

**Board items 4 + 5: provenance and aboutness. MERGED as `e00f380` (#87).**
Two write-time declared fields on the memory record, one migration (014,
new `migrations/fields.py`). **`provenance`** is a new column, not a
vocabulary over `source`: measured on the live brain, `source` holds 1061
distinct values across 1233 rows and mostly records the occasion a memory was
written ("session ...", "/sink-the-ship"), so the board's "no new column"
premise did not survive a read of the data. Vocabulary `user-asserted /
measured / file-derived / self-concluded`, enforced in the application layer
(store, update and import reject anything else; no SQL `CHECK`, since SQLite
cannot alter one in place). Surfaced in compact payloads too. **`about`** is
indexed on both sides: a third `memories_fts` column (index and triggers
rebuilt in one transaction) and part of the embedding text, between title and
content, via the new `embedding_text.py`. Rows without it embed byte-identically,
so nothing stored goes stale. Neither field advances `last_confirmed`; changing
`about` re-embeds. Hints still compare title + content only. Splits to hold 300
lines: `handlers/summaries.py`, `handlers/choices.py`. 36 new tests, 996
passed + 1 xfailed; five mutations each caught. Migration on a copy of the live
brain: 0.30s, all 2716 rows, FTS hits and `source` values intact.

**Operational note:** `bench --db` opens a brain read-only and never migrates,
so against a v13 brain the new code fails with `no such column: m.provenance`.
Start the server once after upgrading (it migrates, with a `.bak-before-v14`)
before benching the live DB.

**The fresh-memory penalty, measured and NOT changed.** On the brain copy an
`about`-matched memory had the highest relevance of any hit (0.45, the cap) for
the user's own phrasing and still ranked 19th of 40: access 0 and the default
`inferred` confidence cost it 0.17 against worn, verified neighbours. Every
available knob was swept on the 383-question set (see board item 1, dead fixes
9 and 10). None ships; `about` works as retrieval signal, and the composite that
buries new memories stays as it was.

**Board item 3: namespace auto-widen. MERGED as `8259d1d` (#86).**
Server-side resolution turned out to be static per process (explicit arg, then
`MEMORY_NAMESPACE`, then the `MEMORY_NAMESPACE_PATH` basename, then `default`),
so on a global server with neither variable set every read that omitted
`namespace` searched `default` alone. The namespace drift the witness saw came
from the caller, not the server. New `handlers/scope.py`: `memory_recall` with
no namespace on an unconfigured server searches every namespace
(`scope: "all"`); a scoped lookup that finds nothing reruns once across every
namespace with the same filters and reports `widened_from`. `memory_search`
widens only when it has a `query` - an empty filter-only sweep is a real
answer. Empty-only trigger, no relevance floor: scores are not calibrated for
one, and confident-but-wrong hits are item 5's problem. Writes and
`memory_context` unchanged. 13 new tests; 960 passed, 1 xfailed; three
mutations each caught.

**Board item 2: `credential_get` keeps secrets out of context. MERGED as
`044e3e2` (#85).** Secret values are redacted by default - a
secret field is `{"is_secret": true, "redacted": true}` and a redacted get
never reads the keychain. `into=<absolute path>` writes exactly one secret to a
0600 file (raw value, `O_NOFOLLOW`, an existing file tightened) and returns only
path, bytes and mode; every refusal - relative path, missing parent, directory,
symlink, non-secret field, locked keychain, empty entry - happens before a byte
is written. `reveal=true` is the old behaviour as an explicit opt-in, exclusive
with `into`. `into` is refused under `gingugu serve` via the new
`ServerContext.transport`: over HTTP it would be an arbitrary file write on the
server's disk. New module `secret_file.py`. Breaking, in `[Unreleased]`. The
protocol installed by `gingugu init` (and this repo's CLAUDE.md / AGENTS.md)
now teaches `into`. 947 passed, 1 xfailed; seven guards proven by mutation.

**Board item 1d: tail-aware semantic search. MERGED as `26821bd` (#83, the
position-stratified probe set) and `8e951e3` (#84, lexically-selected embedding
pieces, migration 013).** Verified on the LIVE brain after `gingugu embed`
(2026-09-28, 6137 pieces over 2692 memories), 383 stratified questions, hybrid
mrr: all 0.285, head 0.324, middle 0.274, tail 0.256 - the migrated copy's
figures to within 0.001. Pre-fix: all 0.2675, tail 0.197. See 1d.

**Probe set excludes deprecated targets. MERGED as `ea5f749` (#82).** Board
item 1a. 11 of 135 questions labelled a `deprecated` memory as the answer and
were unwinnable by construction; they are excluded as answers and kept in the
sibling scan. Corrected baseline then: 126 questions, mrr 0.3379, recall@1
0.2143. The same sail diagnosed the pool-miss half and killed `ENTRANT_CAP`
and `pool_size` as fix directions. See 1a and 1c.

**Harness upgrade. MERGED as `aa00677` (#80).** Six changes, three commits
(`f057747`, `d1a9ffb`, `b7bebcd`). 888 passed, 1 xfailed, ruff + black clean.

1. **`permissions.deny: ["Agent(model:opus)"]`** in `.claude/settings.json`.
   The Opus-is-never-a-minion tier rule was honor-system only; permission rules
   can match a subagent's input parameters, so it is now refused at the harness.
   Honest limit: it matches an explicit parameter and does not catch a subagent
   that reaches Opus by *inheritance*, which is what the built-in agent types do
   when no tier is named on the spawn.

2. **`.ai/agents/` deleted, `.claude/agents/` created.** The three personas
   (`backend.md`, `planner.md`, `security.md`) were prose nothing executed.
   Everything unique in them was already in `.ai/specs/` and `.ai/standards/`,
   usually in more depth - the backup/ownership rule in `01-architecture.md`
   carries the actual incident, not just the rule - so the delete lost nothing.
   Replaced with two real definitions, both Sonnet, both read-only (no `Bash`,
   `disallowedTools: Agent`): `ai-docs-auditor` and `security-reviewer`.
   Deliberately **not** ported: `backend` and `planner` describe Opus-tier work
   (schema, scoring, retrieval), and Opus is never a minion. A third,
   `schema-ladder-scout`, is **haiku**: enumerating the `user_version` ladder
   and comparing FTS5 trigger column lists is arithmetic with one right answer,
   and it is the one recurring check here that the global `repo-scout` cannot do
   because it does not know what a `user_version` is.

   All three were dogfooded in the session that wrote them. The first spawns
   failed - a brand-new `.claude/agents/` directory is rescanned on a delay of
   minutes, where `.claude/skills/` surfaces in seconds - and the harness
   announced them about ten minutes later, unprompted. The failure measured
   latency, not impossibility. Frontmatter is also validated structurally
   against the documented field table: `model` in {sonnet, haiku},
   `disallowedTools: Agent`, no `Bash`.

   `security-reviewer` earned its keep on its first real run, catching the
   data-loss bug in item 5 below in code that had already been hand-tested,
   covered by seven tests, self-reviewed and committed.

3. **`gingugu init` ships a skill instead of a slash command.** See the
   CHANGELOG entry. The write primitives moved from `bootstrap/__init__.py` into
   `bootstrap/_files.py` (`write_file`, `retire_file`, `TEMPLATE_SIGNATURE`) -
   the seam is *the guarantee that user bytes are never destroyed without a
   copy*, which every install path shares, so a new write path cannot
   accidentally get a weaker one. `__init__.py` was 282 lines and this work
   would have pushed it past the 300 limit.

4. **`creating-pr` converted to a skill** with two supporting files
   (`stacking-prs.md`, `ai-assessment-checklist.md`). The approval gate stayed
   **inline in `SKILL.md`** and was strengthened from nothing to an explicit
   stop: a supporting file loads only if it is opened, so a stop condition
   living in one can silently fail to load and be sailed straight past.

5. **Retirement is decided on content, not authorship** (`b7bebcd`).
   `retire_file` deletes a legacy `.claude/commands/sink-the-ship.md` only when
   it is byte-identical to the template that would be written. The first cut
   deleted on `TEMPLATE_SIGNATURE` alone, which meant a user who ran an older
   `gingugu init` and then customized their copy lost it to a plain re-run with
   no `--force`. The marker records that a file left our hands, not that it came
   back untouched, and it sits in a comment above the part anyone would edit.
   A pristine copy of an _older_ template now reads as customized and is kept;
   that is the error worth making, since a duplicate is a nuisance the output
   explains and an unlinked file is not.

6. **Permission allowlist broadened, deny list kept small** (`d1a9ffb`,
   hardened in `b7bebcd`). `Write`/`Edit` had been scoped to `.claude/**`, so
   every edit under `src/`, `tests/` and `.ai/` prompted. Two gaps closed in the
   follow-up: `Bash(uv run:*)` wildcard-allowed meant `uv run twine upload`
   matched the allow prefix and never reached the `twine upload` deny, and
   `credential_get` auto-approved beside unscoped `Write` is an unbroken path
   from reading a secret to writing it elsewhere with no human in it. Retrieving
   a secret value now prompts; `credential_list` stays allowed, being metadata
   only. `git push`, `gh pr create` and `gh pr merge` sit on **neither** list, so
   they prompt rather than being refused outright.

**Merged as [#80](https://github.com/gingugu/gingugu/pull/80).**

The retirement path is now proven live, not only by tests. Two scratch repos,
each with a planted `.claude/commands/sink-the-ship.md`, run against the
branch's own code (`uv run gingugu init`, not the installed tool): a pristine
copy was retired with a `.bak` carrying the original bytes, and a
marked-but-edited copy was kept byte-for-byte with the output naming it as the
user's edits. The `~/.claude/CLAUDE.md` concern that gated this for two sessions
was unfounded - `--dry-run` reports `no change, managed block already current`,
because the managed block only rewrites when the template moves.

**Docs: transport and module structure. MERGED as `a553535` (#81).**
Stacked on the branch above and targeted it, since both edit this file.
`docs/architecture.md` described stdio as the only transport, omitting
`gingugu serve`, and its module tree listed roughly 30 modules against a package
of 78 - `handlers/` as 5 files where there are 14, and no `bootstrap/`,
`serve.py`, `webui.py`, `config.py`, `migrations/`, claim modules or recall-hook
modules at all. Both corrected; the tree is now checked against the package by
script rather than by eye. Pre-existing drift, unrelated to the harness work.

**Board item 1, step A: the instrument.** Merged as #79. `main` is clean at
`b412d32`.

The bench fixture can now express a **graded-age template family**, and carries
one: `FixtureMemory.age_days` (`bench/dataset.py`) plus `_backdate`
(`bench/runner.py`), and five sibling memories in a `release-handoffs`
namespace. Backdating lives in the bench layer on purpose - `MemoryStore.create`
does not gain a knob that can stamp an arbitrary `created_at` into a real brain.
The new namespace keeps the existing 20 questions' baseline untouched.

This was the prerequisite the 2026-08-17 sequence named and that nobody had
checked off: `bench/` reached CI, and the fixture grew 8 questions to 20, but
every one of those 20 was a single-answer topical lookup. The corpus contained
no template family at all, so item 1 was **unmeasurable** - a fix built against
it would have gone green either way.

It is measurable now, and measuring it immediately falsified the fix this board
recommended. See item 1 below. `test_bench.py` goes 11 to 19 tests; the defect
is pinned as an `xfail(strict=True)`.

**`bench/probes.py` is the second instrument, and the one that matters.** It
generates a labelled probe set from a real brain - questions where the answer is
a phrase occurring in exactly one memory of its namespace, verified against the
corpus rather than judged by hand. That is what makes it 4x finer than
`brain-v1.json`, and it is what caught a fix that the 30-question set had called
a strict improvement. The generated dataset stays under `bench/local/`; only the
generator is committed.

It immediately produced the real size of item 1 and split it into a recall half
and a ranking half. Its first cut emitted 135 questions including 11 unwinnable
`deprecated` targets; corrected 2026-09-21 to 126, at **recall@1 0.2143**. See
1a.

870 passed, 1 xfailed, ruff + black clean.

**Step B, the fix itself, is not started.** Six directions have now been
designed, measured or read, and killed. `src/` has not been touched.

The 2026-09-20 sail wrote no product code either. Three real session transcripts
were read end to end and measured, and they moved the board more than any sail
since the program was set: the top item gained a fourth and worst witness, two
new items entered, and one existing item gained its first live witness. Every
number below is read off the actual payloads.

The defect at the top of this board has a long paper trail, and it is worth
stating because it drives the sequencing. It has been independently identified at
least **seven times**, and the chain is documented in the memory store itself: a
note from 2026-08-17 calls itself the fourth rediscovery, one from 2026-08-20
calls itself the fifth, an `explain=True` diagnosis on a different memory family
followed on 2026-08-28, and this sail is the next. Each time it has been mitigated
by a naming convention rather than by code. One candidate fix was measured and
falsified; a later one was approved and tabled as lower value than the items
around it. Seven independent rediscoveries is the evidence that call was wrong,
so item 1 now leads the sequencing rather than trailing it.

The 2026-08-20 note also prescribes the right response to a defect found three or
more times, and it is not "write a better memory" - it is to make the existing one
reachable. That prescription names a specific pin candidate which is still not
pinned a month later, so the pattern it describes has now consumed the fix for
itself. Item 1 is where that stops.

**Cluster ranking on tag evidence. MERGED as `2ef7f1d` (#75).** Board item 2's
findings, turned into code.

Working all 49 staged proposals by hand - the first time the dream pass has ever
been reviewed end to end - produced calibration data the pass was built without,
and two defects that only show up once a person actually decides things.

**Both large passes were ranking on how the corpus was WRITTEN, not what it
means.** The edge pass ranks by cosine, and its four highest-scoring findings
were all session reflections matching each other on shared structure and voice
rather than subject. The cluster pass runs label propagation over relations, and
relations get laid down between memories saved in the same sitting - so a
"community" was reliably one session's output. Same root cause, two mechanisms,
and both get worse as the store grows.

**Clusters now rank on tag evidence, and the number is honest about itself.**
A group's tags are the one signal about it that does not encode when it was
written. Three things shipped, in ascending order of how much they were earned:

- **The gap-0 skip.** A group whose strongest tag is already on every member has
  no member left to tag, so accepting it can apply nothing. This is a logical
  argument, not a tuned one - and it was the single biggest improvement.
- **Inverse document frequency.** Filtering date-shaped tags was not enough:
  every store grows a few tags carried by a large share of it, and those blanket
  any group drawn from that region while saying nothing about it. Coverage alone
  scored barely above chance. Weighting it by rarity is what makes it work.
- **`tag_score` / `tag_cohesion` / `tag_gap` on every cluster proposal**, so a
  reviewer sees the basis for the ordering instead of trusting it.

**Measured against 15 hand-decided clusters** (AUC, where 0.500 is chance):
plain coverage 0.560, coverage x IDF 0.680, plus the gap-0 skip **0.750**. It
replaces a sort that was effectively arbitrary - on a real graph every community
clearing the density floor scores exactly 1.0, so fifteen findings tied and id
order broke the tie while the queue claimed "strongest first".

**Three attempts to push past 0.750 all made it worse, and are recorded because
the failures are the useful part.** An outlier-member penalty (0.537) was
backwards: the members sharing no distinctive tag are concentrated in the
ACCEPTS, because the member missing the tag is the whole reason to accept a
tag-completion group. Semantic tightness (0.600 alone, 0.725 combined) has
almost no dynamic range - mean pairwise cosine across the surviving clusters
spans 0.712 to 0.840, because a store written by one person in one voice reads
alike throughout. That is the same corpus property that wrecked the edge
ranking, met from the other direction.

**The remaining error is not reachable by arithmetic, and that is the point.**
At 40 accept/reject pairs, exactly two clusters cause every misordering: one
rejected because the dominant tag would have been FALSE of a single member, one
accepted because its members were never tagged for what they obviously share.
Both are judgments about meaning. No count over tags, edges or embeddings saw
either - which is the argument for the person on the accept step, restated as a
measurement. One flipped pair moves AUC by 0.025, so tuning further on n=15 is
fitting noise; re-measure past ~50 decided clusters.

**`accept` can now reverse an edge.** The orphan pass always makes the orphan
the subject, which is an artifact of how candidates are found. Cosine is
symmetric and causation is not, so a correct pair proposed the wrong way round
previously had to be rejected and hand-wired, losing the tie between the edge
and the finding that produced it. `reverse=True` writes it object-to-subject;
passing it on a non-edge is an error rather than silently ignored.

859 tests pass (was 852), `ruff` + `black` clean.

**Dream-pass scheduling. MERGED as `a2f34e9` (#73).** Board item 3, phase 2.

Phase 1 shipped a pass that runs while nobody is present, with no way to
actually run while nobody is present. This closed that, without a daemon: the OS
scheduler already solves recurrence on every platform, so the timer stays
outside and the judgment moves into the command. `gingugu dream --if-idle` opens
the DB, reads one row, and is gone in 0.42s unless the brain is genuinely
unused. Two guards answering different questions - an `activity` heartbeat (a
running server is not an active user) and a `dream_lock` row taken under
`BEGIN IMMEDIATE`. Migration 012, in a new `migrations/runtime.py`. Verified on
a copy of the live brain: v11 -> v12 in 0.05s, a full run at 23.8s, 49 proposals
refreshed rather than duplicated.



**The dream pass. MERGED as `4fe3d6e` (#72).** Board item 3, phase 1.

The dream pass runs while nobody is present, computes structure over the
relation graph, and stages what it finds for a person to decide on. The
governing constraint is the user's, verbatim: _no AI decides what's in our
brain_. That is not a caveat on the design, it is the design - so the guarantee
is structural rather than careful. Nothing in `dream/` has a write path to
`memories` or to `relations`; findings go to a new `proposals` table and wait.

**Three passes, all fully computable on today's graph:**

- `dream/centrality.py` - PageRank over the relation graph. Degree counts
  neighbours and stops; PageRank counts them weighted by their own standing,
  which is the difference between a memory linked by ten trivia notes and one
  linked by three the rest of the graph leans on. Proposes the rank, not the
  conclusion: whether structurally central means "belongs in the pinned identity
  tier" is a call about what matters, and connectivity does not settle it.
- `dream/clusters.py` - label propagation. Chosen over Louvain specifically
  because Louvain needs a resolution parameter, and picking one is choosing how
  coarse the answer should be - a preference dressed as a setting. Propagation
  has no such knob. Proposes membership; naming the group is prose.
- `dream/orphans.py` - reconnection candidates for memories no edge touches.
  Two stages matching the write-time hints exactly: retrieval narrows the
  corpus, then `payload_similarity` rescores absolutely against the same
  calibrated `RELATION_MIN_SIMILARITY` floor. Proposes the **pair**, never the
  relation type - a similarity score says two texts are about the same thing
  and contains nothing about whether one superseded, caused or contains the
  other.

**The queue enforces the boundary it documents.** `proposals.py` owns its table
and touches nothing else. Accepting is what supplies the judgment the pass left
open, and `handlers/dream.py` refuses an accept without it: an `edge` needs
`relation_type`, a `cluster` needs `tag`. That refusal is the feature - if
accepting an untyped pair quietly wrote `related_to`, the arithmetic would have
chosen a relation type after all, by default.

A decided proposal is never raised again. The row is kept rather than cleaned
up, because a rejection is the record that stops tomorrow's identical
computation from proposing the same thing, and it is what board item 4 will
later count as precedent.

**Measured on a real 1,891-memory brain** (read-only `.backup` copy, migration
applied cleanly): 2,208 undirected edges, 192 orphans, one run staging 48
proposals - 10 core, 15 clusters, 23 edges. The first draft staged **186**
cluster proposals, which is a queue nobody works through; clusters gained a
`MIN_DENSITY` floor (more of a group's edges must stay inside it than leave)
and a per-run `TOP_N`, matching how the other two passes already bounded
themselves.

**One shipped defect found on the way, unrelated to the feature.**
`embeddings.cosine` declares `-> float` and returns `numpy.float32`, because
fastembed hands back a list of `float32` elements. `json.dumps` refuses that
outright - which is how the orphan pass found it - but the MCP serializer does
not: it stringifies. So the write-time dedupe hint had been reporting
`"similarity": "1.0"` as a string in a numeric field. Fixed at the source with
a test that asserts on the type rather than the value, run against the broken
code first.

**What is deliberately not built.** Co-access (Hebbian) edges, the design's
original motivation. `access_log` only began carrying session ids with #67, so
the evidence is thin - 287 rows across 18 sessions on the live brain - and
`prune_access_log` makes it a rolling 90-day window, so the pass will need its
own durable aggregate rather than a re-read of history. The three passes here
need none of that, so they ship first and the co-access evidence accumulates
behind them.

811 tests pass (was 786), `ruff` + `black` clean, and a built wheel confirms the
new `gingugu/dream/` subpackage ships.

**e2e CI coverage for involuntary recall. MERGED as `ea503c3` (#70).** Not a
board item - a follow-up to #69.

No workflow change was needed: the 43 unit tests from #69 already run in the
matrix, and the `bench_embeddings` job picks up marked tests automatically.
What was missing was a test that could fail. `test_recall_gate.py` hands
`select()` hand-scored candidates, so every one of its tests would stay green
with `recall_sweep.py` completely broken - wrong SQL, inverted cosine, or the
pinned/superseded exclusions not applying at all.

`tests/test_recall_gate_e2e.py` closes that: a real fastembed encoder over a
synthetic five-memory corpus, through the real schema, the real FTS5 triggers
and the real query. Six tests, `bench_embeddings`-marked, 2.55s with a warm
model cache.

**The exclusion tests were vacuous on the first pass and only removing the code
found it.** Asserting that a pinned memory did not appear in the *injected*
output passed with the SQL exclusion deleted, because the score gates rejected
that row anyway. Re-pointed at the sweep's candidate set - what the `WHERE`
clause actually promises - all three exclusion tests now go red without it.
Recorded in `.ai/standards/01-code-and-testing.md`.

**Involuntary recall: memories that arrive unasked. MERGED as `dca4b56` (#69).**
Board item 2, the first build in the identity-core program. A `UserPromptSubmit`
hook surfaces memories the prompt woke, with no tool call and no decision by the
agent.

The item was boarded as "inject anything over a high similarity bar" and that
description did not survive 548 real prompts. A flat bar at 0.72 fired on 41% of
turns with **207 of 224 firings pinned at the 3-memory cap** - the cap was doing
the selecting and the threshold was only truncating. `cap3`, not the firing
rate, is the diagnostic for any threshold feeding a slot limit.

Four things fixed it, and two were defects in the plan rather than tuning:

- A **margin against the median of each prompt's own sweep**. Relative, so it
  self-scales: nothing distinctive means no gap means no injection.
- A **required BM25 match**. Largest precision gain, because the dominant false
  positive was never a wrong topic - it was the encoder matching the user's
  conversational **register** against reflections written in that same voice.
- **Pinned excluded in SQL**: they already load unconditionally every session.
- **Superseded excluded in SQL**: knowledge the store already recorded as
  replaced, arriving as current.

Ships at 5% of turns, mean 1.7 memories, 8 of 28 firings at the cap. ~0.9s on a
firing turn against a 30s hook budget; ~0.03s on the 44% of prompts rejected on
length before the package or encoder loads. On by default, `MEMORY_RECALL_HOOK=off`
disables it.

**The pinned tier becomes inspectable. MERGED as `619828f` (#68).** Board items
1, 11 and 12. `memory_search(pinned=...)` enumerates the always-present tier,
`memory_stats.size` prices it, and a pin no longer arrives carrying another
namespace's score on a multi-namespace load. The tier itself went from 8 pins to
15 at the same byte cost, with the largest pin down from 41% of the tier to 11%.

**Access-log session id: the log learns who asked. MERGED as `b28c1dc` (#67).**
10/10 CI green. `access_log.context` had existed since the
first schema and had never once been written - NULL on all 8,479 rows in the
live brain, measured, not assumed. Without a grouping key the log can say
_when_ a memory was read but never _alongside what_, so co-access ("these are
retrieved together") was not derivable at all.

New `session.py` resolves a stable id for the MCP session serving the current
request. Three decisions worth keeping:

- **Read from the SDK's request `ContextVar`, not a handler argument.** A
  `Context` parameter would have to be threaded through every retrieval
  handler, and the tool schema is a published surface not worth touching for a
  bookkeeping field. One module changed (`storage.record_accesses`); zero
  handler churn.
- **Key on the MCP session object, held weakly.** Correct for both transports
  with no special-casing: stdio is one session per process, `gingugu serve` is
  one per client. A process-level id under HTTP would manufacture co-access
  between clients that never shared a conversation. Raw `id()` was rejected
  because CPython reuses addresses after collection.
- **`NULL` outside a request, never a placeholder.** Tests, CLI paths and
  background maintenance have no session, and a shared constant would collapse
  them into one enormous false session. Unknown beats wrong.

731 tests green (was 720), `ruff` + `black` clean. The three co-access tests
were verified to fail without the change.

**Known ceiling, and it shapes what comes next:** `prune_access_log` trims the
log to a rolling 90 days (`ACCESS_LOG_RETENTION_DAYS`). Co-access is therefore
a moving window, not a permanent record, and the existing 8,479 rows start
aging out from roughly 2026-09-13. Anything built on this signal must
accumulate its own durable aggregate rather than plan to re-derive history from
the log.

**Hygiene note, not fixed here:** the change takes `storage.py` from 393 to 401
lines, past the repo's 300-line limit. The file was already 93 lines over
before this branch and its split is a standing board item; `database.py` is
worse at 547 and is not yet boarded. Splitting either here would have buried a
small diff.

**Atomic consolidation: `memory_consolidate` applies whole or not at all.
MERGED as `ac2ee53` (#66).** Branch `fix/atomic-consolidation`, 10/10 CI green
across ubuntu/macos/windows x 3.11-3.13. Board item 1, which had sat at the top
across several cycles. New `transactions.py` provides `atomic()`: one
`BEGIN IMMEDIATE` across components sharing a connection, with each
participant's own `commit()` gated off for the duration.
`MemoryStore` and `RelationManager` participate via a `TransactionParticipant`
mixin, and `consolidate()` wraps its whole `1 + 2N` write sequence in it.

Two findings sharpened the item while implementing it:

- The severity was concentrated in one strategy, not all three. `merge` and
  `summarize` build the combined content _before_ creating the survivor, so a
  mid-run failure loses the originals' rows but not their prose. `deduplicate`
  is the real hole: the losers' content survives nowhere.
- `deduplicate` folded the tag union in _after_ retiring the others, so an
  interruption between the two destroyed the only copy of those tags. The
  union now happens first. That ordering was a latent bug independent of
  transactions.

Embeddings are deliberately excluded from the transaction and queued to run
after it commits: `embedding_sync` is best-effort by design, and a vector
written for a row the block later rolls back is an orphan. A failure while
draining that queue is logged rather than raised - the data is already
durable, and reporting a committed consolidation as failed would be wrong.

The change pushed `consolidation.py` to 302 lines, so the read-only suggest
half moved to `duplicate_scan.py` (`find_duplicate_clusters`,
`find_title_duplicate_clusters`) rather than trimming comments to duck the
limit. Callers in `handlers/consolidate.py` updated; no tool surface change.

720 tests green (was 703), `ruff` + `black` clean. The 17 new tests in
`tests/test_transactions.py` were verified to fail without the fix: the six
consolidation rollback cases lose a memory outright, `assert 2 == 3`.

**Claim-extraction precision: five defects fixed. MERGED as `da86d0d` (#65).**
Branch `fix/claim-extraction-precision`. Found by reconciling the whole `unverified`
claim backlog (244 rows across 10 namespaces) rather than by reading the code:
200 rows resolved against the live forges, and every one of the 45 that could
not be resolved turned out to be an extractor defect rather than unfinished
work.

1. An explicitly named repo was read, found to be off a two-entry alias list,
   then **discarded and replaced with the namespace default** - the worst of
   the four, since it produces a confident claim against a repo where the PR
   does not exist. Namespace names now count as known repos.
2. A bare `PR #N` ignored bindings the same memory had already made, emitting
   a phantom second ref for one PR.
3. The `#` sigil was optional, so `PR 1` meaning "first PR of the plan" became
   a reference. 33 spurious rows.
4. Whitespace between kind and number spanned newlines, binding "NO PR" to the
   next list item and inverting the claim.
5. A repo named *after* a ref never qualified it - only text to the left was
   consulted - so `PR #132 (api-gateway)` kept the writing namespace. This
   is the shape the original bug report named, and it is the one the
   document-bindings fix does **not** reach on its own.

Migration 010 re-derives stored claims, preserving resolution as 007 and 009
do. Measured on a WAL-consistent copy of the live corpus: 569 -> 540 claims,
66 wrong rows removed, 37 re-attributed, **no claim's asserted state changed**,
backlog 48 -> 33. The 11 dropped resolutions all belonged to rows that were
never valid refs.

The shape test that identifies an unknown repo name was narrowed twice against
that replay - the first version invented `PROJ-8#65`, `docs-only#168` and
`re-point#155` out of ordinary prose. It still declines `PR #122 gateway`:
"gateway" is a nickname, and falling back to the namespace beats inventing a
repo.

Repo qualification moved to a new `claim_qualify.py` to stay under the
300-line limit. 703 tests green, `ruff` + `black` clean.

**Known, not fixed (FIXED 2026-11-24 on `fix/review-hint-sigil-links`):** `staleness.py:43` carried its own copy of the ref regex
with the same optional-sigil defect. It drives review hints rather than
claims, so it is left for a separate change. Now board item 2 below, where a
closer read found it carries _two_ of the defects, not one.

**v0.18.0 released.** Twelve PRs (#53-#64) ship together: seven correctness
fixes, one new tool (`memory_excerpt`), per-hit score breakdowns, and repo-level
rules management for `gingugu init`. The release policy had held tagging until
the board was clear; with the board down to two non-urgent items and the fix
tranche soaked locally for a full week, the release was cut ahead of them.
692 tests green, `ruff` + `black` clean.

## The Board (current: 2026-12-30)

**Three boards live here.** The general board is the table below. The
[rebuild board](#the-rebuild-board) and the [security board](#the-security-board)
follow it. Since 2026-12-19 the rebuild board is the one in focus; general rows
2-6 wait on it.

**Resequenced 2026-09-29 into build order.** The table below is the order the
work gets done in, top first; `#` is that position. Item numbers used to be
stable IDs, which read out of sequence, so each row keeps its **old #** and the
per-item sections further down still carry those old numbers - that is how
older notes and memories that cite "item 10" still resolve. The old row 7
(`--adopt` + manage repo CLAUDE.md / AGENTS.md) is **removed: it shipped as
`52bc6cf` (#63) on 2026-08-27** and was left on the board by mistake.

**2026-09-30:** hygiene (old #8) shipped as #88 and query-text logging (old #9)
as #89; both came off and every row moved up. Tripwires (old #10) shipped as #90
and came off too. A shipped item leaves the table and the rest keep their
order.

**2026-10-01:** the capability pointer (old #5) shipped as #91 and scoped serve
tokens (old #12) as #92; both came off.

**2026-10-02:** warm minions (old #13) shipped as #96 and came off; every row
below it moved up one, and the row-position cross-references moved with them.

**2026-10-17:** the central brain (old #11) is done - D, the second machine,
went live 2026-10-05 - and came off; every row moved up one. Claim-only
recency entered as a new row. The board was then reordered: the two security
items on the live brain (hook grant, TLS) go first, the shared board after
them, and the SDK migration ahead of the standalone features. Later the same
day the security review of #1 added "a missing hook grant fails open" as #3;
the rows below it moved down one.

**2026-10-17 (later):** hook grant (#115) and TLS (#116) merged and came off.
Reordered: the fail-open hook grant stays first; bookkeeping-is-not-freshness
moves to second (small, diagnosed, and it skews every session start); the SDK
migration goes ahead of the shared board; the port waits on the fail-open fix,
since both edit `server.py`. Rows 5 onward keep their order.

**2026-10-17 (release):** the fail-open hook grant (#119) and bookkeeping is
not freshness (#118) merged, shipped in 0.23.0 and came off; every row moved up
two.

**2026-10-18:** confirmations on destructive tools entered as #2, the first
build on SDK 2.x features (approved with the port); every row from the shared
board down moved down one.

**2026-10-18 (release):** the SDK 2.x migration (#122) shipped in 0.24.0 and
came off. Two follow-ups from an outage (a machine left on
http after the Pi went TLS-only) entered at the top: both are small, and both
turn a silent outage into a named one.

**2026-10-19 (release):** the TLS-mismatch hint and `fleet.py status` (#124) and destructive-tool confirmations (#125) shipped in 0.25.0 and came off; every row moved up three.

**2026-10-26:** the shared board (old #15) is done - PRs #132/#133 (0.26.0),
#134 (0.27.0) and #136 (0.28.0, one persona on two machines) - and came off;
every row moved up one.

**2026-10-28:** X1 (#139) and X2 (#142) of the Codebase X-ray shipped in 0.29.0; the item stays on the board at row 5 with X3 next.

**2026-10-29:** X-ray gained X14-X18 (map on arrival, writes from any tool, incremental refresh, symbol graph, X-ray Explorer); X14 is next and X3 follows X17.

**2026-10-30:** X17 symbol graph built client-side for Python; X21 (symbols on the brain: tables + ingest) added as an owed follow-up, the condition of the X17 approval.

**2026-10-30 (release):** X17 (#165) shipped in 0.39.0 and the X-ray tuning (#166) in 0.40.0, including the lean X11 test ledger. Every item in the X-ray build order up to X17 has shipped; X3 scar tissue is next. The X-ray row's text (then row 5) now lists everything that has shipped, X19 and X20 included.

**2026-11-01:** reordered to match where the work actually goes. X-ray moves to row 1, with row 1a naming the X-item in progress (X3; then X4 + X6 once X3 shipped in 0.41.0). The calibration ledger moves to 2, because the lean X11 ledger already feeds it. Governance bands, the paraphrase set, the referee, the secrets broker and the flight recorder keep their relative order below it. The Pi bootstrap (was row 7) comes off the board: gingugu is built for its owner, so it stays a local script under the gitignored `deploy/pi/`. What is still manual there: SSH hardening, the per-machine mint key (`gingugu token ssh-mint --name`), `keyrings.alt`, credentials off in `/etc/gingugu.env`, and a stage 4 that predates `gingugu remote` + the proxy.

**2026-11-09:** resynced, no reorder. Since 2026-11-01, under row 1: X22 docs map (0.45.0, #174), X23 cross-repo links (0.46.0, #176; hook lines and named-repo recall 0.47.0, #177/#178; worker-process cold reads 0.47.1, #179) and removed-key readers in the edit note (0.48.0, #182). Off the board: the big-delete gate (#181), board claim identity (#180, migration 023), sibling-session board mail (#183), the vault's machine in `memory_stats` (#184), the keygen CLI (#185), all 0.48.0, and init refreshing stock old hooks (#186, 0.48.1). Row 1a still names no X-item.

**2026-11-09 (later):** X7 split into slices - X7a env vars, X7b HTTP routes, X7c DB tables, X7d entry-point-to-sink paths; X7a is merged (unreleased) and X7c is built (unreleased); row 1a names what is next. X4 drift moved from row 1a's owed list to its own row 7, above the flight recorder. Row 4 waits: `query_acts` held 25 queries with a fetch/update act after a week (about 100 are needed). X7c was taken before X7b on measured evidence: an intra-repo route join over X23's existing route facts found about 6 true edges across 5 server repos on this machine (all test -> handler) and 0 on gingugu, whose own API is a hand-written dispatch table; X7b waits on a measurement over a larger set of service repos.

**2026-11-10:** no reorder. X7d, the attack-surface map, is built (unreleased; 0.49.0 is held): `code_xray surface` lists every entry point with the sinks it reaches through the call graph, on Python, TS/JS and Go. Row 1a now names X7b HTTP routes, then X8; the hook line for X7d followed on `feature/xray-surface-hook`, with routes and cross-file mounts.

**2026-11-11:** no reorder. X7b, HTTP routes as edges, is built on `feature/xray-routes` (unreleased) and measured on 11 public full-stack apps and a second machine's repos: it joins X7d's mounted routes to the calls that reach them, and where routes are fully mounted the frontend-to-backend edges are real at high precision (the 2026-11-09 figure joined unmounted X23 route tails). X7d route coverage gaps bound its recall and are the next slice: Django/DRF routers, Next.js app-router file routes, flask-restx `add_resource`, Koa routes without a leading slash, and Go route groups in closures. Then X8.

**2026-11-13:** X7b released in 0.51.0. The X7d route coverage slice is built on `feature/xray-route-gaps` (unreleased). Its measurement found that Python packages rooted outside the repo root and `src/` have their absolute imports counted as external; entered as row 1b, ahead of X8.

**2026-11-26:** resynced. The X7d route coverage slice was released in 0.52.0 (#197); row 1a said unreleased. Row 1b (Python source roots) is built on `feature/xray-source-roots` and comes off; X8 is next under row 1a. Row 9 (the reviewed-as-history mark, item 20) is built on `feature/review-history-mark` and comes off.

**2026-12-03:** two board delivery bugs, both measured during the 0.60.0 sail, entered as rows 2 and 3. Both made a crew mate's message miss its reader, and both are small. Every row from the calibration ledger down moved down two, and row 1's X4 drift cross-reference moved with them.

**2026-12-03 (X8a):** row 1a: X8a, the dependency X-ray, is built on `feature/x8a-dependency-xray` (unreleased); X8b (lockfile depth) is next, then X8c compromise reach and X8d hooks. No reorder.

**2026-12-03 (board delivery):** the two board delivery bugs entered as rows 2 and 3 are fixed on `fix/board-reply-delivery` and come off, so every row below moved up two (the calibration ledger is now row 2, governance bands 3, the paraphrase set 4, the referee 5, local credential exec 6, X4 drift 7); row 1's X4 drift cross-reference now says row 7. Board delivery takes migration 024; the calibration ledger takes 025.

**2026-12-03 (hook rows join):** row 6's blocker (row 4, the paraphrase set, after rows 2 and 3 came off), the hook/MCP session-id mismatch, is fixed on `fix/hook-session-join`: hook prompts and tripwire trips now log the hashed agent session, and `query_acts` looks under it as well as under the MCP session, so the user's own prompts can be labelled. Collection can start; nothing is backfilled.

**2026-12-03 (later):** design approvals and two row changes (old numbers: row N before rows 2 and 3 came off). Row 8 (now row 6), the secrets broker, became **Local credential exec** (`gingugu credential exec --env VAR=svc/field -- cmd`: resolve each value through this machine's keychain and pass it only to the child process environment); that is what gets built in place of a network broker, after the 2026-12-03 secrets broker review. Row 10 (before rows 2 and 3 came off), the session flight recorder, came off: Claude Code's own transcripts cover it. Design approvals: the X4 drift design is approved (client-only; past trees are read through `git ls-tree` + `git cat-file`, feeding the existing parsers); the calibration ledger design is approved and takes migration 025 (board delivery takes 024); governance bands are approved for slice 1 only (rank, pre-fill or hide pending decisions, never auto-apply).

**2026-12-04:** resynced after 0.61.0. Row 1a: X8a is released in 0.61.0 (#229), not unreleased. The four 0.61.0 entries under In Flight (#226-#229) are marked released. No reorder.

**2026-12-04 (X8b):** row 1a: X8b, lockfile depth for `code_xray deps`, is built on `feature/x8b-lockfile-depth` (unreleased); X8c compromise reach is next, then X8d hooks. No reorder.

**2026-12-04 (credential exec):** row 6, local credential exec, is built on `feature/credential-exec` (unreleased), stacked on the X8b branch. Not built: `--env-file` and an audit log of resolved refs. No reorder.

**2026-12-04 (0.62.0):** X8b (row 1a) and local credential exec (row 6) released in 0.62.0 (#231, #232). Row 6 comes off, so X4 drift moves up from row 7 to row 6 and row 1's X4 drift cross-reference now says row 6. Row 1a keeps X8c compromise reach and X8d hooks.

**2026-12-07 (governance bands):** row 3, slice 1 of governance bands (the read-only band table: `memory_dream` `bands`, `gingugu dream bands`), is built on `feature/governance-bands` (unreleased, local), stacked on `fix/dream-cli-remote`, the bug fix that makes `gingugu dream` act on a remote brain. Next for row 3: slice 2, `list` sorted by band. No reorder.

**2026-12-07 (X4 drift):** row 6, slice 1 of X4 drift (two snapshots: `code_xray` `drift`, `gingugu xray drift`), is built on `feature/x4-drift` (unreleased, local), stacked on `feature/governance-bands`. What remains in row 6 is the series over many commits. No reorder.

**2026-12-07 (resync):** measured on the brain. Row 3: 49 decided proposals, all from 2026-09-04, 26 pending, nothing staged since 2026-09-11 - the dream pass has no schedule on the brain host, so bands have nothing new to count. Row 4: 23 labelled queries in four days; the prompt hook returned memories on 7 of 62 queries. No reorder; direction is the next session's decision.

**2026-12-07 (X8c):** row 1a: X8c compromise reach is built on `feature/x8c-compromise-reach` (unreleased); X8d hooks is next. No reorder.

**2026-12-07 (X8d):** row 1a: X8d dependency hooks are built on `feature/x8d-dep-hooks` (unreleased, stacked on X8c). Every X8 slice is built. No reorder.

**2026-12-09 (0.63.0):** the held 2026-12-07 work shipped in 0.63.0: `gingugu dream` on a remote brain (#236), governance bands slice 1 (row 3, #237), X4 drift slice 1 (row 6, #238), X8c compromise reach (#239) and X8d dependency hooks (#240). Row 1a, X7 edges beyond imports plus the X8 dependency X-ray, is fully released and comes off the board. Rows 3 and 6 stay for their next slices (bands slice 2: `list` sorted by band; drift: a series over many commits). No reorder.

**2026-12-18 (retrieval rebuild #4):** phrase promotion, question words as filler and bm25 column weights are built on `feature/retrieval-rebuild4` (unreleased) on top of 0.65.0; the stack measures A/B/C MRR +0.016 and Track D MRR 0.463 -> 0.538. Dead fixes #11, #12 and #5 (re-confirmed) are recorded in `01-architecture.md`. No reorder.

**2026-12-30 (macOS CI):** row 7 entered: put the macOS cell back in CI once GitHub closes actions/runner-images#15291 as resolved. Until then the macOS suite runs locally before every push. No reorder.

**2026-12-30 (three boards):** the rebuild board and the security board are written down below the general table. Resynced against 0.71.1: Codebase X-ray now ships from the `gingugu-xray` package (0.70.0), so row 1's remaining X-items and row 6 are built in that repo. Row 3 reworded: the dream pass has been scheduled on the brain host since 2026-12-07 and the queue was decided that day; what holds bands back now is the idle gate, which lets almost no run through. The retrieval rebuild row moved to the rebuild board. No reorder.

**2026-12-30 (dream idle gate):** rebuild board row 3 is fixed and moves to the shipped rows: a board inbox read no longer stamps the activity heartbeat. General row 3 (governance bands) now waits only on fresh decisions from the nightly pass. No reorder.

| # | Item | Old # | Why this position |
|---|---|---|---|
| 1 | **Codebase X-ray, as an MCP tool** - X1 blast radius and X2 tripwire on edit shipped in 0.29.0; X14 map on arrival shipped in 0.32.0; X19 X-ray brief shipped in 0.34.0; X20 brief on the board shipped in 0.35.0 (repo on the line in 0.36.0); X15 writes from any tool shipped in 0.37.0; X16 incremental refresh shipped in 0.38.0; X17 symbol graph (Python) shipped in 0.39.0; X-ray tuned for the agent, with the lean X11 test ledger, shipped in 0.40.0; X3 scar tissue shipped in 0.41.0; X4 history + X6 blind spots shipped in 0.42.0 (X4 drift: board row 6); X22 docs map shipped in 0.45.0 (hook surfaces released in 0.49.0); X23 cross-repo links shipped in 0.46.0, in the hooks in 0.47.0; removed-key readers in the edit note shipped in 0.48.0; X21 symbols on the brain owed | 19 | Every sail since 2026-10-26 has gone here. A 21-part roadmap (X1-X21) in its section below |
| 2 | **A calibration ledger** - design approved 2026-12-03; takes the next free migration (025 went to the claims re-read) | 14 | New tables, so a migration. Follows X3: the lean X11 ledger (0.40.0) already records predictions, so it scores real data from day one |
| 3 | Governance bands - approved for slice 1 only 2026-12-03: rank, pre-fill or hide pending decisions, never auto-apply. Slice 1 (the read-only band table: `memory_dream` `bands`, `gingugu dream bands`) released in 0.63.0 (#237); next slice 2, `list` sorted by band. **Blocked on data, measured 2026-12-07:** the brain holds 49 decided proposals (13 accepted, 36 rejected), every one from a single sitting on 2026-09-04, and 26 pending; nothing had been staged since 2026-09-11, because the dream pass had no schedule on the brain host. **Scheduled 2026-12-07** (a 15-minute timer running `gingugu dream --if-idle`) and the queue decided the same day (45 accepted, 70 rejected in total). **The idle gate was the hold-up** (256 runs skipped 2026-12-08..19; cause found 2026-12-30: board watchers polling their inbox stamped the heartbeat every 5 minutes; fixed on `fix/dream-idle-gate-board-inbox`). Next: once the pass runs nightly again, decide the refilled queue, then slices 2-4 | 6 | Standalone, but needs fresh decisions, and those need the dream pass to run |
| 4 | **Paraphrase question set + lexical/semantic arbitration** - labels now recorded at write time (`query_acts`, migration 022, released in 0.43.0); the hook/MCP session-id mismatch that left the user's own prompts unlabelled is fixed (2026-12-03), so collect, then measure. **Measured 2026-12-07:** 23 more queries labelled in four days (18 recall/search, 3 context, 1 hook), still far short of the ~100 non-verbatim needed (projection about 2027-01 to 2027-03). The prompt hook barely contributes: since 0.61, 7 of 62 hook queries returned any memory and none was acted on - whether that hit rate is right is an open question | 9, 5 | Built from the queries `query_log` has been recording since #89; arbitration needs this set to be measured on |
| 5 | **A referee for rival memory tools** | 17 | Only a fair comparison once 4 exists |
| 6 | **X4 drift** - architectural drift across commits (per-commit X-ray diffs). Design approved 2026-12-03: client-only, past trees read through `git ls-tree` + `git cat-file` and fed to the existing parsers. Slice 1 (two snapshots: `code_xray` `drift`, `gingugu xray drift`) released in 0.63.0 (#238); next, a series over many commits | 19 | Moved down from row 1, not dropped (2026-11-09), when extraction read only the working tree; slice 1 now reads past trees from git objects, and the series over many commits is what remains |
| 7 | **macOS back in CI** - add the `macos-latest` cell to `ci.yml` again (here and in `gingugu-xray`) when actions/runner-images#15291 is closed as resolved; the commented line in `ci.yml` is the cell to restore | - | Waits on GitHub. Check the issue at each release |
| - | **X-ray "reaches" vs "may reach" - PARKED 2026-12-19** (no more x-ray work without evidence it is used; first measure whether sessions call surface/unused). Entered 2026-12-19. Every surface path now reads "may reach": a static call graph never evaluates a branch condition. Split them: each call edge carries a `guarded` bit (its call site sits inside an `if`/loop/`try`/`switch` or after an early return in its own function), and a path with no guarded hop prints "reaches". Constant propagation across calls and runtime tracing were weighed and not chosen | - | After the x-ray precision round 2; small, per-language-adapter work, and it makes "reaches" a claim the tool can keep |
| - | **Template/sibling noise in retrieval - PARKED** | 1 | Ten dead fixes and no live hypothesis; see below |

### The Rebuild Board

The retrieval rebuild planned 2026-12-15. In focus since 2026-12-19: "the task
board" means this one until it is cleared. Open rows first, in working order.

| # | Item | State |
|---|---|---|
| 1 | **LongMemEval multi-session** | Open. The fixes measured so far moved nothing (the latest are recorded in `01-architecture.md`). Phase 0 placed the gap in recall, not ranking: 36% of missed evidence sessions sit in the BM25 top 10, against 97% of found ones. Needs a new hypothesis before more code |
| 2 | **Reranker option** - a local cross-encoder over the top 20 | Open. Measured ahead of the current ranking offline on bench v2 (2026-12-23); never timed on the brain host, and latency there decides whether it ships |
| - | Dream pass idle gate: a board inbox read no longer counts as use, so a watcher polling for mail does not hold the pass back | Fixed 2026-12-30 (`fix/dream-idle-gate-board-inbox`); confirm on the brain host's journal after the upgrade |
| - | Bench v2 | Done |
| - | Retrieval: RRF k=10/0.75, filler-word FTS, vectorized cosine, phrase promotion, question words, bm25 column weights | Shipped in 0.65.0 (#254) and 0.66.0 (#255) |
| - | Prompt hook recalls through `search()` | Shipped in 0.66.0 (#256) |
| - | `memory_context` payload budget and the `resume` field | Shipped in 0.65.0 (#248) |
| - | Claims close themselves | Shipped in 0.68.0 |
| - | Hook context fixes, X-ray compaction, macOS CI retry | Shipped in 0.69.0 (#260, #261, #262) |
| - | Codebase X-ray in its own package, `gingugu-xray` | Shipped in 0.70.0 (#264, #265) |

### The Security Board

Opened by the 2026-12-29 review of gingugu, `gingugu-xray` and gingugu.com.
Rows marked xray are built in the `gingugu-xray` repo. Open rows first, by
weight.

| # | Item | Repo | State |
|---|---|---|---|
| 1 | **Pillow advisory** (Dependabot alert #139, medium; arrives through `fastembed`) | gingugu | Waiting on upstream: 13.0.0 is the newest Pillow. When a patched release lands: `uv lock --upgrade-package pillow`, one small PR |
| 2 | **Fifth review pass on the Rust reader's trust code** | xray | Open. Four passes shipped in 0.2.0; the last round's changes have had no review of their own. Two limits to bound harder: a large trait-alias cross product, and a sibling workspace with thousands of member spellings |
| 3 | **Branch protection on `main`** | xray | Open |
| 4 | **Dependency scan follow-through** - the scan of gingugu's own dependencies followed 33 packages; name the one tree it reported as partial and the 19 packages it did not follow | xray | Open |
| 5 | **`safe_git` and a user's own filter** - a checkout that sets `filter.<name>.process` over a user filter gets that filter skipped, so a file can read as modified | xray | Open, low. Needs a filter-protocol shim; no git config key does it |
| 6 | **Rust trust limits** - each one only ever shows a call as not followed | xray | Open, low |
| 7 | **Follow a spawned process into the repo that provides the command** | xray | Deferred 2026-12-29 |
| - | Token store writers take a file lock; Memory Explorer sends frame and content-type headers; `SECURITY.md` brought in line | gingugu | Shipped in 0.71.0 (#267) |
| - | `safe_git`: X-ray's git calls ignore filters, hooks and lazy fetches configured by the repo being read | xray | Shipped in gingugu-xray 0.2.0 |
| - | Site CI roles scoped per job; security headers on every response | gingugu.com | Live 2026-12-29 |
| - | Actions pinned to commit SHAs and Dependabot on in all three repos; secret scanning with push protection on in both public repos | all | Done 2026-12-29; push protection on gingugu 2026-12-30 |

### Previous board (2026-09-28), kept for its numbering

**Sixteen items.** Item 4 (provenance) shipped 2026-09-28 with the declared-field
half of item 5 (`about`), on `feature/provenance-aboutness`; item 4 is off the
board and item 5 keeps its two undesigned directions. Items 2 (`credential_get`
redaction, #85) and 3 (namespace auto-widen, #86) shipped 2026-09-28 and are off
the board; the remaining items keep
their numbers so existing references stay valid. Ten entered 2026-09-28 (10-19),
approved as directions and not yet designed; see their sections below. The rest of this paragraph
describes the 2026-09-27 board of nine. One entered (9, a paraphrase question set). Item 1 gained a new
mechanism (1d): the embedder never sees past a memory's first 512 tokens, and
the probe set could not see that, because it only ever asked about openings.
Its numbers are re-baselined per position, and 1d's fix is built: tail mrr
0.197 -> 0.256. Item 1 stays open - the sibling-noise half is untouched. Before that, item 1 gained its
measured diagnosis of the pool-miss half (1c) and two more dead fix directions,
and its numbers were re-baselined after the instrument turned out to carry an
unwinnable 8.1% (1a). Every item was proven by reading the payload before it was
boarded - no item below rests on an unverified reading.

| # | Item | Why here |
|---|---|---|
| 1 | **Template/sibling noise in retrieval** | Five witnesses, a **committed, deterministic, offline repro**, and a concrete mechanism on the semantic side: 512-token truncation (1d) |
| 5 | **Aboutness: the store speaks the author's vocabulary** | The `about` field shipped; the capability pointer and lexical/semantic arbitration remain |
| 6 | Governance bands | Unblocked - 48 decided proposals to calibrate against |
| 7 | `--adopt` + manage repo CLAUDE.md / AGENTS.md | Fixes a drift class |
| 8 | Hygiene - grew again | `serve --help` + `MEMORY_*` naming + pin skew + duplicated stats globals + bulk relate |
| 9 | **A paraphrase question set, from the access log** | Every probe is a verbatim-phrase lookup, which favours BM25; the case semantic search exists for is unmeasured |
| 10 | **Tripwires: involuntary recall at the action** | The user's top pick of the five entered 2026-09-28; involuntary recall exists for prompts, not for the command about to run |
| 11 | **One central brain, several clients** | `gingugu serve` already exists; today each client runs its own diverging copy |
| 12 | **Scoped serve tokens** | One shared token grants every client read and write on every namespace; 11 and 13 both need less |
| 13 | **Warm minions** | Subagents start cold; a read-only, namespace-scoped brain fixes that. Needs 12 |
| 14 | **A calibration ledger** | Stated confidence is never checked against outcomes, so nothing says when to trust a claim |
| 15 | **A shared board between agents** | Several agents on one central brain (11) can hand work to each other, not just read the same memories |
| 16 | **Secrets broker** | The vault is served already; scripts on the network could pull credentials instead of reading `.env` files |
| 17 | **A referee for rival memory tools** | The probe set can measure any retrieval engine, not only this one |
| 18 | Session flight recorder (low priority) | Every tool call of every session, replayable; check prior art before building |
| 19 | **Codebase X-ray, as an MCP tool** | The dream pass's graph math runs on any graph; fed a repo's imports, it ranks the files a change is riskiest in |

**Struck 2026-09-20: the old item 8, "Type-weighted spreading activation".** It
never existed as a distinct item. That row entered in `0cef296` with no body and
no citation behind its "deferred seven times", and it names - verbatim - the
feature that **shipped in v0.18.0** as PR #64 (`4502ec2`). The same file records
it as shipped a few hundred lines below, and `.ai/specs/product-spec.md` lists it
under that exact title with a ✅. Confirmed in source: `models.RELATION_WEIGHT`
is live and ranks the traversal at `relations.py:155`. Memory type (as opposed to
relation type) genuinely does not influence spreading activation today, but the
struck row did not ask for that; if it is ever wanted it enters as a new item
with its own body.

**Item 1 is PARKED (2026-09-28).** Its measured-positive fix (1d) shipped; the
remaining sibling-noise half has no live hypothesis after ten dead fixes, and
without a target there is nothing to build. Re-open it only with a new
hypothesis, measured on the full 383-question stratified set. Items 2 and 3
shipped 2026-09-28.

**Sequencing is now the build-order table at the top of this section**
(2026-09-29); this older table is kept only so its numbers can be looked up.

### 1. Template/sibling noise in retrieval - now reproducible, and the fix reversed

Cosine ranks near-identical memories by how alike their _scaffolding_ is, not by
what they say: shared title format, shared section headers, one voice. Four
directions on one problem.

1. **The edge pass**, from the graph side - its four top-scoring findings were
   all Reflection-to-Reflection. A 24-edge hand-decided test set already exists.
2. **An outside review**, from the retrieval side - reflections are the bulk by
   volume and the least operationally useful to the next session.
3. **`_compact_summary`**, 2026-09-07 - a blind 200-character head truncation
   (`handlers/helpers.py`), and the memory protocol mandates compact payloads at
   session start. So a reflection's session-start face is literally its own
   scaffolding: `"START HERE. Written at /sink-the-ship. Supersedes…"`.
   Zero signal at full token price.
4. **The handoff inversion, 2026-09-20 - the worst of the four**, because it is
   on the primary recall path rather than a background pass or a display layer.

**Witness 4, measured across three transcripts.** Every session-start load has
four bands: pinned (unscored), relevance-ranked (0.85-1.02), cross-namespace
filler (~0.735), and a flat **synthetic 0.6750** recency band. The current
handoff is always in the last band and never in the relevance band. It does not
rank low - it never competes. A separate recency path forces it into the result
set with a synthetic score, which places it at the bottom of a list the caller
reads top-down.

| session | top of the load | the handoff that mattered |
|---|---|---|
| A | a handoff 21 sails stale, 0.9106 | the current one **absent entirely** from the recall |
| B | a handoff 24 sails stale, 0.9214 | current (6h old) at 0.6927, **14th of 19** |
| C | a protocol memory 0.9560; a handoff **84 sails stale** 0.9217 | current (minutes old) at **0.6750, last** |

In session C a handoff from 84 sails earlier beat the immediately preceding one
by 0.247. Across handoffs 2 to 40 days apart the spread is 0.05 with no
correlation to age, because the distinguishing token is one token against a
paragraph of shared template.

**A second, separable finding from the same measurement: the load is largely
about itself.** ~9,000 tokens per session (8,952 / 9,112 / 8,391, all with
`compact=true`), and the highest-ranked slots go to memories _about the session
protocol_ because the task hint at session start is session-start-flavoured. In
session A, seven of the top ten were protocol-meta, and the single top scorer at
1.0194 was a memory about the SessionStart hook that injected the contract that
made the call - a protocol the hook already delivers verbatim, for free, in the
same turn. Three identical cross-namespace fillers appear in all three sessions
at ~0.735, none relevant to any of them. This is not a cost argument; cost stays
a tiebreaker. It is an argument that the best slots are going to the wrong rows.

**Witness 5, 2026-09-20 - the first reproducible case, and it falsifies the fix
this item used to prescribe.** `bench/datasets/fixture.json` now carries a
five-member template family in a `release-handoffs` namespace: one title shape,
one identical opening paragraph, one distinguishing sentence each, ages
120/90/60/30/0 days, and **equal length** so document length cannot decide
anything. Deterministic, offline, and it reproduces in bm25-only, so it does not
need the embeddings job.

Query `"what happened to the nightly ledger reconciliation job"` - a phrase that
appears verbatim in `handoff-v2-1` and nowhere else in the corpus:

| rank | score | member | query terms present |
|---|---|---|---|
| 1 | 0.8857 | handoff-v2-5 | **none** |
| 2 | 0.8759 | handoff-v2-4 | **none** |
| 3 | 0.8546 | handoff-v2-1 | **the answer, verbatim** |

Spread rank 1 to rank 5 is 0.0454, matching the real-brain `tflint v0.64.0` case
(0.0578) that has been unreproducible since 2026-08-17.

**The controlled experiment is the load-bearing part.** Disabling the fixture's
backdating changes exactly one variable - every member becomes the same age -
and the verbatim match returns at **rank 1**. So the mechanism is not that cosine
matches the template. It is that **the shared scaffolding flattens every
sibling's relevance into a near-tie, and the freshness term then lands as the
deciding vote.** The distinguishing payload cannot outvote it.

**Fix direction, corrected.** The previous entry here prescribed "detect a family
and return only its newest member". **That is backwards and must not be built.**
Applied to the case above it makes `handoff-v2-1` permanently unreachable: the
correct answer to that query is the family's _oldest_ member. The two fixture
questions pull in opposite directions deliberately - `q-handoff-current` wants
the newest, `q-handoff-specific-old` wants the oldest - and keep-newest satisfies
exactly one of them.

Still not `w_freshness`, in either direction. The standing rule holds and this
data sharpens why: freshness is not mis-weighted, it is simply the only live
signal left once the scaffolding has flattened relevance. Also unchanged from
witness 3: the dense short form should be authored at write time, not chopped at
read time.

### 1a. How big it actually is, on the real brain

The fixture proves the defect exists. It says nothing about its size, and the
size is the story. `bench/probes.py` generates a labelled probe set from a real
brain - **126 questions, 6 namespaces** - where every question asks for a phrase
occurring in exactly ONE memory of its namespace. The labels are **verified
rather than judged**, which is what lets the set be 4x finer than the 30
hand-labelled questions in `bench/local/brain-v1.json`. Regenerate with:

```
uv run python -m bench --db ~/.local/share/gingugu/memories.db \
    --generate-probes bench/local/template-families-v1.json
```

Shipped engine, hybrid, 2542 memories: **mrr 0.3379, recall@1 0.2143,
recall@5 0.5000, recall@10 0.6667.** Those figures are HEAD-ONLY - see 1d for
why, and for the stratified baseline that supersedes them (head 0.337, tail
0.197 mrr on 383 questions).

Four times in five, asking for a phrase that exists in exactly one memory does
not return that memory first. Half the time it is not in the top five at all.

**Read these numbers, not the previous ones.** Until 2026-09-21 this section
quoted 135 questions at mrr 0.2979 / recall@1 0.2074 / recall@5 0.4593. **Eleven
of those 135 questions labelled a `deprecated` memory as the correct answer** -
`search()` filters `confidence != 'deprecated'` by default, so they were
unwinnable by construction and every one scored zero at recall@10. The generator
selected targets with no confidence filter. Fixed: deprecated rows are excluded
from families and targets, and kept in the sibling scan, where they are still
needed to prove a phrase unique. The old figures are understated by roughly a
flat 8.1%, so a **before/after comparison made on the old set is still valid**
(the penalty applies to both arms) but no absolute number from it is.

**And it is three defects, which this board has been conflating into one:**

| | share | nature |
|---|---|---|
| target in the pool at mean BM25 rank 5.91 | 77.0% (104/135) | the RANKING failure this item describes |
| target never enters the BM25 candidate pool | **14.8%** (20/135) | a RECALL failure - no re-ranking can reach it |
| ~~target is `deprecated`~~ | ~~8.1% (11/135)~~ | **not a defect. An instrument bug, now fixed.** |

The shares are measured against the old 135-question set, because that is the
set in which all three populations exist. The pool-miss half is untouched by
everything discussed above. Do not start a fix without deciding which half it is
for.

### 1c. The pool-miss half, diagnosed - and the fifth dead fix

Measured 2026-09-21 by running the FTS query `search()` builds with **no LIMIT**
and locating each target in the full ordered match set. The 20 real pool misses
sit at BM25 rank 43-309 of a ~900-row match set, excluded by
`pool_size = max(SEMANTIC_COHORT, limit)` = 40.

**They are not beyond semantic reach, and the semantic path still never fires.**
A target past BM25 rank 40 is not in `bm25_ids`, so `semantic_pool` treats it as
an eligible entrant - that path exists precisely for this case. It rescued

**0 of 20** at recall@10.

| of the 20 pool misses | n |
|---|---|
| clear the `_SEMANTIC_ENTRY_MIN` floor of 0.55 | 14 |
| clear the floor and then lose to `ENTRANT_CAP = 5` | **14** |
| fail the floor outright | 6 |

**The floor gates nothing on a real brain.** Memories clearing 0.55 in the
target's own namespace, per query: 2, 3, 33, 36, 89, 158, 176, 185, 193, 218,
223, 228, 237, 303, 329, 359, 456, 491, 615, **767**. Median ~220. The docstring
says it stops "weak lookalikes"; it admits up to four fifths of a namespace, and
`ENTRANT_CAP = 5` then cuts five by raw cosine from a band hundreds wide.

**So cosine is flattened by the shared scaffolding exactly as BM25 relevance
is.** That is the piece this board's central pattern was missing.

**Fifth dead fix: raising `ENTRANT_CAP`.** Swept on the corrected 126-question
set. mrr degrades monotonically and there is no interior optimum:

| cap | mrr | recall@1 | recall@5 | recall@10 |
|---|---|---|---|---|
| **5 (shipped)** | **0.3379** | **0.2143** | **0.5000** | 0.6667 |
| 10 | 0.3269 | 0.1905 | 0.4841 | 0.6825 |
| 20 | 0.3205 | 0.1825 | 0.4603 | **0.6905** |
| 40 | 0.3162 | 0.1905 | 0.4286 | 0.6746 |
| 80 | 0.3109 | 0.1905 | 0.4206 | 0.6429 |
| 160 | 0.3079 | 0.1905 | 0.4286 | 0.6190 |

The shape of the failure confirms the diagnosis while killing the remedy:
recall@10 rises at cap 10 and 20 while recall@1 and recall@5 fall. The missing
targets do arrive, low, alongside enough noise to push better answers out of the
top five. Note the cap is not additive - a cohort member's semantic rank is
computed over `candidates + entrants[:cap]`, so extra entrants move everyone.

**Sixth candidate, also ruled out before building: raising `pool_size`.**
`semantic_pool` skips pool members beyond the cohort outright
(`elif r["id"] in bm25_ids: continue`). Widening the pool moves these 20 rows
from "eligible semantic entrant" to "BM25-only at rank 200", RRF relevance
~0.117 against ~0.5 for a rank-1 row. It buys pool membership by destroying the
only path that could have ranked them, and rescuing all 20 needs `pool_size` 400
of ~900.

### 1d. The embedder cannot see past token 512 - and the probe set could not see that

Measured 2026-09-27. `embedding_input(title, content)` feeds the whole body to
the encoder (`embeddings.py`), and fastembed truncates to the model's
`model_max_length` - 512 for bge-small, 510 content tokens - with no error and
no log (`fastembed/common/preprocessor_utils.py`, `enable_truncation`).

| store (2618 non-deprecated memories) | tokens |
|---|---|
| p25 / median / p75 / p90 | 551 / 782 / 1094 / 1430 |
| **longer than the window** | **2072 (79.1%)** |

For four memories in five, cosine is computed over the title and opening only -
exactly where template scaffolding lives. That is a concrete mechanism for 1c's
finding that cosine is flattened as badly as BM25.

**The instrument was blind to it by construction.** `unique_phrase` returned the
FIRST unique n-gram, so all 126 probe phrases sat inside the window (median
token 77, max 486) though 115 of the 126 targets were longer than it. Probing
the same 126 targets from their tail instead cut mrr from 0.3353 to 0.2078
overall; the table isolates the 110 whose tail phrase lies past the window,
paired against their own head phrase:

| same 110 memories, phrase past token 510 | head phrase | tail phrase |
|---|---|---|
| cosine median rank in namespace | 48.5 | **183** |
| cosine top-10 | 26 | **5** |
| hybrid mrr | 0.3102 | **0.1710** |

The tail ranked worse in 87 of 110. Fixed in the instrument: the generator now
probes head, middle and tail and labels each by `kind`; the stratified baseline
is in In Flight above.

**This moves the fix direction.** Witness 3's write-time dense summary cannot
reach a tail phrase - a summary drops exactly the detail a tail query asks for.

**The fix, built 2026-09-27 - and the obvious version of it is dead.** Pieces
of ~510 tokens (overlap 1/8 of the window), each with a vector. Five ways of
using them were measured on a `.backup` copy before any code reached `src/`
(mrr head / tail / all, shipped 0.337 / 0.197 / 0.2675):

| how a memory's pieces count | head | tail | all |
|---|---|---|---|
| best-matching piece, everywhere | 0.298 | 0.238 | 0.2675 |
| best-matching piece, entrants only | 0.344 | 0.201 | 0.2710 |
| best-matching piece, keyword pool only | 0.302 | 0.243 | 0.2669 |
| best-piece ranking as a third RRF list | 0.212 | 0.217 | 0.2109 |
| **piece holding the most query words, keyword pool only** | 0.320 | **0.255** | **0.2821** |

Best-match loses because every long sibling gets several chances to match any
query, and those lucky pieces bury the memories whose answer is in their head -
the tail gain is paid back in full. The third-list variant is worse still: it
compresses every relevance, and freshness decides even more. **Choosing the
piece lexically gives each memory exactly one shot**, and it is the one that
shipped. It is not free: head mrr gives up 0.014 (one question at recall@1) for
+0.058 on the tail.

Not re-checked because not changed: the dedupe hint, involuntary recall and
the dream pass still read head vectors only, so their calibrations stand.

### 1b. Magnitude fusion - measured and DEAD

`_fuse_ranks` (`search.py:72-97`) fuses by RANK only, so BM25 magnitude is
discarded. On the fixture that looks like the whole bug: one member scores
-5.6698 and the rest -0.0000026, yet RRF hands the non-matching siblings 93.8%
of a perfect match's relevance, and freshness then decides.

Blending a ratio-normalized BM25 (`|bm25| / max|bm25|`) into the lexical side
was measured at seven blend values. On `brain-v1.json` (30 questions) blend=0.20
looked like a **strict Pareto improvement** - mrr +0.022, recall@1 +0.050,
recall@5 unchanged - and satisfied both fixture questions, which no `_RRF_K`
value could.

**On the 135-question set every blend value is worse than shipped, and
blend=0.20 halves recall@1 (0.2074 -> 0.1037).** It was nearly built.

The reason is measurable: ratio normalization bets everything on the BM25
magnitude leader, and **the leader is the right answer 28.1% of the time**
(38/135). Amplifying a leader that is wrong 72% of the time makes retrieval
worse. RRF's flatness is not a weakness to be fixed here - it is protection
against a noisy leader. (Length is not the cause: when the target loses it
averages 3550 chars against the leader's 3414.)

**The defect is pinned in CI** as `test_unique_phrase_outranks_its_template_siblings`,
an `xfail(strict=True)`. When the fix lands it XPASSes and fails the suite, which
is the prompt to remove the marker.

**Read the history before starting. Ten candidate fixes are now dead, two of
them prescribed by this very item - and one fix is live (1d, lexical pieces).**

1. **Keep-newest family collapse - falsified 2026-09-20**, by the controlled
   experiment above. It makes the oldest member unreachable. This item
   recommended it until that measurement; do not revive it.
2. **Magnitude / ratio fusion - falsified 2026-09-20**, see 1b. It halves
   recall@1 on the 135-question set while _looking_ like a strict improvement
   on the 30-question one. This item recommended it for roughly an hour.
3. **Raising `w_freshness` - rejected 2026-06-13 and six times since.** Standing
   rule, and witness 5 sharpens the reason rather than weakening it.
4. **A candidate measured and falsified earlier**, plus one approved and tabled,
   both in the archive below. The falsified one is the important read: it
   establishes that two of the four retrieval bands carry a constant relevance of
   0.5 whether or not a task hint is supplied, which is the mechanism behind the
   flat synthetic band measured above.
5. **Raising `ENTRANT_CAP` - falsified 2026-09-21**, see 1c. Swept 5 to 160;
   mrr degrades monotonically with no interior optimum.
6. **Raising `pool_size` - ruled out 2026-09-21** on a read of
   `semantic_pool`, see 1c. It buys pool membership at the cost of the entrant
   path, which is the only thing that could have ranked these rows.
7. **Best-matching piece - falsified 2026-09-27**, see 1d. Net zero: the head
   pays back the tail's gain.
8. **Piece ranking as a third RRF list - falsified 2026-09-27**, see 1d. All
   mrr 0.2109.
9. **A new-memory access grace - falsified 2026-09-28.** Access floored at a
   prior fading over G days, swept G 3/7/14 x prior 0.3/0.5/0.7 on the 383-question
   set (v14 brain copy, baseline mrr 0.2865). Young targets rise with the prior
   (0.19 -> 0.31) and old targets fall by more, because a template family's
   distractors are themselves young. Best overall +0.0023 with 16 questions worse
   and 7 better; larger priors strictly worse (14/0.7: 51 worse, 11 better).
10. **Lowering `w_access` or `w_confidence` - measured 2026-09-28**, step 3 of the
   2026-08-17 sequence. `w_access` 0.05 -> mrr 0.2828, 0 -> 0.2638: access is
   what keeps old answers findable. `w_confidence` 0.20/0.10/0 -> +0.001 to
   +0.004 with 2-6 questions moving: noise, young targets exactly unchanged (for a
   new verified memory the confidence term equals everyone's), and dropping it
   would erase stale-vs-verified, which this probe set cannot see.

Three patterns are worth naming, because the next candidate will look just as
obvious as the ten above did.

**Every dead fix tried to change which memory WINS** a contest whose scores were
already flattened. The pool-miss finding in 1a says a large part of this item is
not about who wins at all - it is about which memories are even competing. No
re-ranking reaches that half.

**Both sides of the hybrid are flattened, not just BM25.** 1c measures the
semantic half: the 0.55 cosine floor admits up to 767 rows of one namespace, so
neither the floor nor the cap discriminates within the band. Candidates 5 and 6
died because they re-cut a flat band. Until 2026-09-27 this said the only direction left was
witness 3's write-time summary. **1d supersedes that:** the vectors were built
from each memory's first 510 tokens, so the semantic side could not score what it
was never shown. Pieces change what goes INTO the vector rather than re-cutting
its output, and they are the first fix on this item to measure net-positive.
What remains is the sibling-noise half proper: the fixture's xfail still fails,
because it is bm25-only and its memories are short.

**Every dead fix was measured on an instrument too coarse to see it** - and on
2026-09-21 the instrument itself turned out to carry an unwinnable 8.1%, see 1a.
Two of the six looked actively good right before they were killed. Nothing here
should be believed on fewer than the full probe set, and a future fix direction
that cannot be measured that way should be treated as not yet measurable rather
than promising.

### 4. Provenance - SHIPPED 2026-09-28, off the board

Built as a new `provenance` column (migration 014), not a vocabulary over
`source`: measured on the live brain, `source` holds 1061 distinct values across
1233 rows and mostly records the occasion a memory was written, a different axis.
The approved vocabulary is enforced; legacy rows stay NULL ("undeclared"), with
no guessed backfill. See In Flight.

### 5. Aboutness: the store is indexed on the author's vocabulary

A memory records what the writer did, in the writer's words. The user names the
same thing by what it is _for_. Nothing bridges the two, so a workstream can be
richly stored and still unreachable by the only name its owner uses for it.

**The witness, 2026-09-20.** Asked to pick up "the claude code bootstrapping",
four queries were needed:

1. `memory_recall` on the user's phrasing - `count: 0`, wrong namespace (item 3).
2. `memory_search("bootstrap")` - eight hits, all the **wrong sense** of the
   word: "PrivateLink bootstrap manifests", "Terraform S3 backend bootstrap".
   Four of the eight were handoff memories (item 1).
3. `memory_recall` rephrased - ten hits, all about a _different_ repo's
   `init` command from two months earlier.
4. `memory_recall` using the words the corpus was written in - eight hits, all
   correct, top score 0.9279. Instant.

The workstream had four memories devoted to it, nine days old, one a milestone
and one a design pattern. **Not one contains the word the user used.** They are
titled and tagged for what was done; he names it for what it accomplishes. It was
eventually found with `git log`, not with memory.

Two things this is not: it is not item 1, because the problem is not that the
right rows are too alike to separate but that the query and the right row share no
surface at all. It is not item 3, because widening the namespace would not have
helped queries 2 and 3, which returned plenty - just nothing useful.

**A second, structural half.** The handoff chain silently dropped this workstream:
each handoff supersedes the last and restates only what _that_ session touched, so
anything left alone for one session falls out of the chain and cannot be recovered
from it. That is a design consequence of the chain, not an authoring slip, and it
is a second argument against the whole approach on top of item 1's measurement.

**Shipped 2026-09-28: the `about` field**, declared at write time and indexed
on both sides of the hybrid (FTS5 column + embedding text). Measured on a brain
copy, a memory matched only by `about` reaches the maximum relevance for the
user's phrasing - and still ranked 19th of 40, buried by the composite's access
term. That is board item 1's territory (dead fixes 9 and 10), not a defect in the
field. Remaining directions, neither designed:

- **A capability pointer.** The narrower, cheaper half, and the user's own
  observation: memory can say _how to do a thing_ but has no way to say _the thing
  that does it exists, here, run it like this_. One integration's REST mechanics
  are recorded in full four separate times across four memories, and not one says
  a script was ever built - so it was rebuilt from the notes. A procedure recorded
  four times is four invitations to rebuild it.
- **Lexical/semantic arbitration.** Query 2 is the case where lexical matching
  actively hurt: it found the token in the wrong sense and outranked the
  semantically right answer. Worth measuring whether hybrid weighting should back
  off when lexical hit rate is high and semantic agreement is low.

### 8. Hygiene - grew again

**Now board #1, in flight 2026-09-29 on `feature/hygiene`** - every piece
below is addressed there; see In Flight. The stats fix took a different shape
from the one sketched here: a multi-namespace call, not an opt-in flag.

`gingugu serve --help` **starts the server**. `serve()` is the only subcommand
that takes no argv, so `--help` is matched and discarded (`server.py`). Its five
knobs - host, port, token, log level, credentials-enabled - are environment-only
and prefixed **`MEMORY_*`, not `GINGUGU_*`**. That is the same env-var trap
already boarded, so one `serve --help` printing the real names discharges both.

Also: the pinned tier is skewed again. One pin is 23% of it, nearly twice the
next largest. The 2026-08-31 precedent applies - keep the rule pinned, move its
instance log to an unpinned `child_of`.

**New 2026-09-20, both small:**

- **`memory_stats` re-sends its global fields on every call.** The startup
  contract mandates two calls, one per namespace, and each response repeats the
  same namespace-independent payload: the full namespace inventory with counts,
  `access_log_rows`, and the `credentials` block. Measured byte-identical across
  the two calls in one transcript. Make the global block opt-in, or return it only
  once per session. Cheapest fix on the whole board.
- **Bulk `memory_relate`.** Requested by the user, and a normal session makes
  several relate calls in a row, each its own round trip for a four-line ack.
  Accept a list of triples, validated as a set and applied in one transaction.
  One design call to settle first: **all-or-nothing, not best-effort** - a
  half-applied relation set is the graph state hardest to notice and hardest to
  repair, and a trustworthy graph is the point of relations.

### 9. A paraphrase question set, from the access log

Entered 2026-09-27. Every generated probe is `what did we say about <verbatim
phrase>` about one memory: a lexical lookup that BM25 is built for. The query
semantic search exists for - the user's own words for a thing, which share no
surface with how it was stored (item 5) - is not measured anywhere. 1d's pieces
were validated on verbatim phrases and on the 30 hand-labelled questions, and
that second set is the only non-verbatim evidence in the repo.

The size of the set is not the problem; 383 questions resolve a change of about
four per bucket. Its variety is. Direction, not designed: real queries, each
labelled by the memory the same session then acted on (updated, related, or
fetched by id). Deterministic, no model judging, so it keeps the design law.

**The raw material does not exist yet.** `access_log.context` holds the MCP
session id (`access.py`), not the query - so the log says which memories a
session read and never what it asked. Step one is recording the query text of
recall and search calls (local, in the same file as the memories themselves).

**Step one shipped 2026-09-30 (#89):** `query_log`, migration 015 - see
Recently Completed at the top. Open: what counts as "acted on", and how to keep a session that simply re-read
the top hit from labelling that hit correct by default.

**Step two released in 0.43.0 (#171, 2026-11-02):** measured, the label could not be
recovered from the logs after the fact (see In Flight), so acts are now recorded with
their query: `query_acts` (fetch, excerpt, update, relate, forget; the newest query of
the session that returned the memory, and its rank) and `query_log.extra_ids`. "Acted
on" is now a deterministic fact per act. Still open: the re-read bias - an update or
relation is a stronger label than a fetch, which an agent may make of the top hit just
to read it in full, so the set should weigh acts by kind rather than count every fetch.

### 10-14. Entered 2026-09-28: approved directions, not designed

Five items the user approved in one sitting. Each is recorded as a direction
with what already exists under it; **none is designed**, and design waits for an
explicit go. The user's order of priority puts 10 first.

**Update:** item 10 has since been designed and built (see the top entry under
In Flight); 11-14 remain undesigned.

### 10. Tripwires: involuntary recall at the action - SHIPPED 2026-09-30

Involuntary recall (`prompt_hook.py`, `recall_gate.py`) fires on
`UserPromptSubmit`, so it can only react to what the user typed. The costliest
repeat mistakes happen at a specific action instead - a tag written into a
commit, a merge of a stacked PR - and the prompt that led there rarely names it.
A `PreToolUse` hook matches the pending tool call against memories and injects
the matches before the call runs. Pure arithmetic, no model judging relevance.

- Leaning, not decided: explicit triggers stored per memory (tool name plus a
  pattern over its input) rather than embedding similarity, since a risky
  command and a harmless one can look alike to an encoder.
- Latency is acceptable to the user; a network round trip per tool call to a
  remote brain (item 11) is fine. Do not build a cache for speed alone.
- Constraint: `prompt_hook` reads the SQLite file directly
  (`connect_readonly(app.db_path)`). Against a remote brain the hooks need a
  path through `gingugu serve`.

**SHIPPED 2026-09-30** as `64b9b08` (#90), off the board.

- Triggers are regex rows in a `tripwires` table (migration 016): the leaning
  above became the decision. A tool-name regex plus an input regex, per memory.
- **Deny once, not inject.** A `PreToolUse` `additionalContext` lands next to
  the tool result, after the call has run, so it cannot warn in time. The first
  matching call per session per memory is denied with the memory as the reason;
  the same call re-issued unchanged passes.
- `mcp__gingugu__*` tools are exempt, so a bad tripwire can always be repaired.
- `load_tripwires` is the seam for a remote brain (the constraint bullet
  above): today it reads SQLite read-only, and a `gingugu serve` path would
  replace only that function.
- Pinned memories still trip: a pin loaded at session start is not in front of
  the agent at the moment it acts.

### 11. One central brain, several clients

`gingugu serve` (streamable HTTP, bearer auth) already turns the stdio server
into a network endpoint. The goal is one brain shared by the user's two
laptops and a non-Claude desktop client (ChatGPT desktop), which today runs
against its own local copy. Separate copies diverge, which defeats the point of
long-term memory. Open: which transport each existing client uses today.

**2026-10-02: in flight, see In Flight at the top.** Not mostly physical
setup after all: prompt recall, tripwires and minion warm-up all open the local
SQLite file, so they would read a stale copy once the brain moves.

### 12. Scoped serve tokens - SHIPPED 2026-10-01 as #92, off the board

Per-client tokens, each carrying a per-namespace read or write grant, enforced
at the store's chokepoints. Foundation for 11 (a second model family should not
need write access everywhere) and 13. The design and its tests are under In
Flight.

### 13. Warm minions - SHIPPED 2026-10-02 as #96, off the board

A subagent starts with none of the store's context. Give it read-only access
scoped to the project namespace, and a scratch namespace to write findings into
that the main thread reviews before anything reaches a real namespace. The
fence has to be the server's (item 12), not an instruction. Depends on 12.
The build is under Recently Completed.

### 14. A calibration ledger

Log a claim with its stated confidence at the time it is made, resolve it later
as confirmed or refuted, and compute accuracy per domain (a Brier score or
similar). Arithmetic only, in keeping with the design law that truth status is
calculated rather than judged. New tables mean a migration, so this stays on the
main thread.

### 15-18. Entered 2026-09-28: the same primitives, repurposed

A second set from the same sitting: what the existing parts can do outside
memory. Approved as directions, not designed.

### 15. A shared board between agents - SHIPPED 2026-10-26, off the board

Shipped as #132, #133, #134 and #136 (0.26.0-0.28.0). The claim question below
was settled with a real single-winner `claim` action.

Once several agents share one brain (11), a namespace can carry work rather
than knowledge: tasks posted, claimed, and answered, with "working on X"
markers so two agents do not take the same job. Asynchronous handoff between
agents from different model families, with the store as the record. Open:
whether a claim on a task needs a real lock (`BEGIN IMMEDIATE`, as
`dream_lock` does) or a convention is enough. Builds on 11 and 12.

### 16. Secrets broker

`gingugu serve` plus the credential vault could hand credentials to scripts and
services on the user's network. **Gated on a security review before any
build:** an unattended server cannot unlock an encrypted keyring, so a headless
host stores secrets in plaintext at rest, and `credential_get(into=...)` is
already refused over HTTP because it is an arbitrary file write on the server.
Needs 12, so each consumer gets only the entries it names.

**2026-12-03/04: not built as a network broker.** The 2026-12-03 secrets broker
review chose the local form instead: board row 6, **Local credential exec**
(`gingugu credential exec --env VAR=service/field -- cmd`), built 2026-12-04 on
`feature/credential-exec` and released in 0.62.0 (#232). It resolves through this machine's
keychain into the child's environment only and adds no network surface.

### 17. A referee for rival memory tools

`bench/probes.py` generates labelled questions from a real corpus, verified
rather than judged. Nothing in that ties it to gingugu's own engine. Load the
same corpus into other memory tools and score them all on the same questions:
a measured head-to-head in place of a feature matrix. Open: an adapter per
tool, and whether each can ingest the corpus faithfully enough for the
comparison to be fair.

### 18. Session flight recorder - low priority

Record every tool call of every session through hooks, keyed by the session
id `access_log` already carries, so a session can be replayed and audited
after the fact. Low priority: look for existing prior art to reuse before
designing anything.

### 20. A reviewed-as-history mark for review hints

**BUILT 2026-11-26 on `feature/review-history-mark`** as `memory_update(review="history")`: a
content-bound `metadata.review` mark (see In Flight). The entry below is the case for it.

Entered 2026-11-24 from the brain-hygiene sweep (0.55.1, 0.55.2). After both
detector passes, two classes of gated hint still have no permanent
reconciliation:

- **A wait narrated with its outcome.** "awaiting Mr. Smith's merge.
  (It merged 2026-07-07.)" names a person, so `waiting-on` fires; the outcome
  is in the next sentence, which no regex can safely read as a resolution.
- **Refs the ledger cannot hold.** Persona namespaces (`beepboop`, 20 flags)
  narrate PRs in other repos. `beepboop` carries `default_repo: ""` (not a
  repo - checked on the live brain 2026-11-24), so its bare refs are dropped
  at extraction by design; `resolve_claims` has nothing to resolve and the
  settled-ref check cannot help.

Today the only remedy is a re-confirm, which silences a gated signal for
`REVIEW_HINT_AFTER_DAYS` (14) and then it returns. Rewording the prose is
ruled out (the store's own rule: never write around the detector).

**Shape (not designed):** a deliberate per-memory mark a reviewer sets after
reading the memory - e.g. metadata `review: {"history": "<date>", "by": ...}`
or a `memory_update` flag - that suppresses the GATED signals only (ungated
dates still fire) and is visible on read surfaces so it can be audited and
removed. This is the never-built option 4 from 2026-07-29; it is NOT the
type/tag-based journal exemption, which was built, scored and rejected (cost
17 true positives for 7 false ones). The mark is per memory and per human or
agent decision, never inferred.

### 19. Codebase X-ray, as an MCP tool

`dream/centrality.pagerank(graph)` and `dream/clusters.propagate(graph)` are
plain functions over an in-memory `dream.graph.Graph`; nothing in them needs
the nodes to be memories. Feed them a repository's import graph (file = node,
import = edge) and they report the files the rest of the code leans on, the
module boundaries as the code actually draws them rather than as the folders
do, and files nothing imports. No file is added to the target repository.

**An MCP tool, not a CLI command** - the user's call, and the right one: the
agent is the one that needs the answer before a change, and it should be able
to run or refresh the X-ray itself rather than ask for it. The one CLI is
`gingugu xray brief` (X19), for agents that work through a shell and for
`board watch --exec`. Decided in X1:

- **Transport.** The brain never reads a path. The local stdio server or the
  proxy reads the caller's checkout and sends names and edges; under
  `gingugu serve` a path is refused. A path handed to a remote brain would be
  read from the wrong disk at best, and at worst would make the brain a file
  reader for any token holder.
- **Structure, not source.** What crosses to the brain is names, edges and
  ranks - later symbols and call sites - never file contents. A stolen brain
  leaks the outline of the code, not the code.
- **Persistence.** Own tables (migration 019), not memories, keyed by namespace
  and a content fingerprint; the 5 most recently used snapshots are kept.
- **Languages.** Python via `ast`; TypeScript/JavaScript and Go via tree-sitter
  (2026-10-28), one adapter each in `xray/lang/`; more in two phases (see In Flight).

**The vision (2026-10-26).** X-ray is not one tool but the repurposing of
everything gingugu already does - rank a graph, wake what a node touches,
speak up at the moment of action, search by meaning, queue proposals - onto
code instead of memories. It is dual-use by nature: the same map that tells a
defender where to look first tells an attacker where to aim. It stays local:
only the caller's own checkout is ever read, on the caller's machine, and the
brain never reads a path. Snapshots are fenced by namespace grants like
memories, so a read-only minion can ask for a blast radius but not store one.

**Measured 2026-10-26 on this repo (150 modules, 470 import edges):**

- `dream.centrality.pagerank` is undirected and wrong for imports: it ranks
  `server` second (imported by 1 module, imports 26). Rank must flow from
  importer to imported; a directed PageRank puts `models`, `grants`, `config`
  and `embeddings` on top, which is the right answer. New ranking math, so it
  stays on the main thread.
- `dream.clusters.propagate` returns one 133-module blob. It only splits after
  dropping the 10+ most-imported modules, which is a tuned knob - the thing
  `clusters.py` rejects. Module boundaries need their own approach (X5).
- Nothing in this repo is never imported (`handlers/__init__` imports every
  handler), so dead-file detection has to know entry points and tests to say
  anything.

**The end goal (2026-10-29).** A sophisticated map of the repo before any
work starts, stored per repo and kept current as it is touched. X1 and X2 only
meet the agent at the moment of an edit, and only through the edit tools: a
read never fires, and a write through the shell bypasses X-ray entirely. X1-X13
describe what is stored; X14-X18 add how the map reaches the agent, how it
stays current, and how it is seen.

**Build order:** X14, X19, X20, X15, X16, X17 (all shipped by 0.40.0), X3 (0.41.0), X4/X6 (0.42.0; X4 drift slice 1 released in 0.63.0), X22 docs map (0.45.0; hook surfaces 0.49.0), X23 cross-repo links (0.46.0; hook surfaces 0.47.0), then X7/X8, with X21 no later
than the first of X7/X9 that needs symbols on the brain. X18 ships in
slices alongside them. IDs are stable references, not the order.

**Roadmap.** Sub-items:

| # | Sub-item | Reuses | Notes |
|---|---|---|---|
| X1 | **Blast radius** (SHIPPED in 0.29.0, #139) - persisted import graph keyed by repo + commit; the agent builds or refreshes it when missing or stale; spreading activation over reverse imports, ranked by directed PageRank | dream graph math, spreading activation | The foundation. Persist outside `memories` so the store's own graph is not flooded |
| X2 | **Tripwire on edit (SHIPPED in 0.29.0, #142)** - a hook that names a file's dependents, top ranked first, before the edit lands | tripwires, hooks | Since the X-ray tuning only a blind edit (an imported file this session never read or wrote) is denied, once, with direct importers, reach and nearest tests; an informed edit gets the post-edit callers note instead; since 0.48.0 (#182) that note also lists who still reads a key the edit removed (text matches, not import edges). Own switch `MEMORY_XRAY_TRIPWIRE` |
| X3 | **Scar tissue (SHIPPED in 0.41.0, #168)** - link memories (bugs, decisions, gotchas) to the files they are about; a first Read and a blind-edit deny surface both what depends on the file and what it has cost before | memory store, FTS5, X14 read hook, X2 tripwire | The part no code-analysis tool can have, because none holds the history. Derived at read time, never stored: the brain FTS-matches the file's basename in the project namespace and the client resolves the hits against the checkout's source files, so there is no migration. Own switch `MEMORY_XRAY_SCARS` |
| X4 | **History as a second graph (coupling + hotspots SHIPPED in 0.42.0, #170; drift slice 1 RELEASED in 0.63.0, #238)** - co-change coupling (files that change together without importing each other), churn x centrality x authors as hotspots, per-commit X-ray diffs as architectural drift | git log | `code_xray` `history`, `gingugu xray history`, the read line `Changes with (no import):` (`MEMORY_XRAY_HISTORY`). Code-maat's defaults; last 1,000 non-merge commits, cached by HEAD, client only. Drift reads past trees from git objects (`scan.read_tree`, `extract(ref=)`), client only, since the nightly dream pass cannot read a checkout (see X16) |
| X5 | **Module boundaries** - communities that hold up on import graphs | dream clusters | Label propagation fails as-is (see above); needs a decided approach, not a knob |
| X6 | **Blind-spot map (SHIPPED in 0.42.0, #170)** - centrality x low churn x no tests x single author: where a change would reach furthest with the least review | X1, X4 | The attacker's target list, run first by the defender. `code_xray` `blindspots`, `gingugu xray blindspots`: imported untested source (no direct test importer, no test named for it) by rank over authors, fewest commits on a tie, `single_author` flagged |
| X7 | **Edges beyond imports** (split 2026-11-09: X7a env vars RELEASED in 0.49.0, X7c DB tables RELEASED in 0.49.0, X7d entry-point-to-sink paths RELEASED (0.49.0; routes, cross-file mounts and the hook line in 0.50.0), X7b HTTP routes RELEASED in 0.51.0; X7d route coverage RELEASED in 0.52.0 (#197)) - env vars, config keys, HTTP routes, DB tables, IaC resources, MCP tool names; entry-point-to-sensitive-sink paths as an attack-surface map | X1 | Where it becomes a security instrument; the largest piece of work |
| X8 | **Dependency X-ray** (X8a package map RELEASED in 0.61.0, #229; X8b lockfile depth RELEASED in 0.62.0, #231; X8c compromise reach RELEASED in 0.63.0, #239; X8d hooks RELEASED in 0.63.0, #240) - third-party packages on the graph: which are load-bearing, how deep, what a compromised package could reach | X1, X7 | Upgrade priority, pinning, incident-day exposure |
| X9 | **Fleet X-ray** - every repo into one central brain; cross-repo callers and cross-repo blast radius | central brain, scoped tokens | |
| X10 | **Graph-aware fences** - approval scales with blast radius: leaf edits free, edits reaching top-ranked files need the user's go | X1, hooks, minion grants | |
| X11 | **Predict, then score** - the agent predicts failing tests and broken files before a change; the calibration ledger scores it after | X1, calibration ledger (#2) | Lean version SHIPPED in 0.40.0 (#166): X-ray's own test predictions (by call, by import) vs test-runner failures (pytest first; vitest, jest, npm/pnpm/yarn/bun test, go test and gotestsum since `feature/x17-ts-go`) in a local ledger, `gingugu xray score`. The agent's own predictions and the brain-side calibration ledger are still to do |
| X12 | **Board-driven upkeep** - the nightly X-ray posts findings (dead files, new cycles, drift) to the agent board for agents to claim | X4, agent board | |
| X13 | **Code fingerprints** - embed code units; near-duplicate logic across repos, and provenance of copied code | embeddings, hybrid search | |
| X14 | **Map on arrival (SHIPPED in 0.32.0, #153)** - a short repo overview (size, languages, top-ranked files, entry points) on the session's first touch of a repo, then an up-to-4-line neighbourhood (rank, importers, nearest tests since the X-ray tuning, imports; X17 adds a fifth, `Most called`, in any language) on a file's first `Read` | X1 graph cache, hooks | PostToolUse context, non-blocking. Leaf files stay silent. First touch, not session start, so a session that never touches code pays nothing |
| X15 | **Writes from any tool (RELEASED in 0.37.0)** - before a Bash call `gingugu hook tool` snapshots the dirty set of up to 8 candidate checkouts (cwd repo, repos the session touched, repos of paths in the command); after it `gingugu hook bash` (new doorway `post_bash_xray.py`, matcher `Bash`) diffs it and X-rays the changed source files, and a deleted file's old importers from the cached graph | X2, hooks | Command parsing can never be complete; watching the checkout catches every write path, and any harness that edits through a shell. Informs, cannot deny; shares the edit tripwire's once-per-file claim; a repo reached only by a `cd` inside a script is not watched |
| X16 | **Incremental refresh (RELEASED in 0.38.0, #164)** - the hooks' graph build caches each file's parse by content (`xray/parse_cache.py`, `xray-parse-<sha16(root)>.json`; adapters split into `parse`/`valid`/`link`) and re-parses only files whose bytes changed; linking always reruns. Refresh after writes stays lazy (the next hook call pays only for what changed); the nightly dream pass was dropped - the brain cannot read a client's checkout. Measured: django (3,050 files) one edit 0.82s instead of 4.3s, unchanged 0.37s; vite (1,639 TS/JS files) one edit 0.48s, cold 1.0s | X1, hooks | A full re-extract grows with the repo: 4.3s on django |
| X17 | **Symbol graph (Python RELEASED in 0.39.0, #165; TS/JS + Go released in 0.49.0)** - definitions, call sites and resolved call edges; the edit tripwire names the definitions an edit lands in and their callers, the read neighbourhood the most-called definitions, `code_xray` `callers` one symbol's callers and reach. Client-side (`xray/symbols_walk.py`, `xray/symbols.py`, cache `xray-symbols-<sha16(root)>.json`), a lower bound (unresolved calls counted, never guessed). Measured, share of non-external calls resolved: Python 64.4% (gingugu), TS/JS 52.9% (vite) / 78.4% (express example app) / 62.5% (gingugu `ui/`), Go 75.4% (gin) / 76.6% (bubbletea); `require_write_id` 8 direct callers, 72 files by call vs 262 by import | `xray/lang/` adapters, X16 parse cache | The resolution X7 needs to name the function an entry point reaches, not just the file. Phase 2 (TS/JS + Go, tree-sitter) BUILT: `xray/lang/ts_symbols*.py`, `ts_exports.py`, `go_symbols*.py`, merged by `symbols.merge` |
| X21 | **Symbols on the brain (OWED)** - brain tables for definitions and call edges (a migration), ingested with the snapshot, so `code_xray` `callers` works through `gingugu serve` and across repos | X17, X1 store, X9 | Owed by the X17 approval (2026-10-30), which was given on the condition that brain tables follow. Lands when X7 or X9 first needs symbols on the brain; until then the symbol graph stays on the client |
| X19 | **X-ray brief (SHIPPED in 0.34.0, #157)** - the changed files by rank with importer counts, plus their combined blast (code and candidate tests), for an agent that fires no hooks | X1, X14 graph cache | `code_xray` `brief` (`range`, `files`, `path`) and `gingugu xray brief [--range R \| --files a,b] [--path P] [--json]`. Computed on the caller's machine from the hook graph cache; nothing stored, the brain never asked; `gingugu serve` refuses it, the proxy answers it locally. Compact `text` <= 8800 chars, for reviews, handoffs and `board watch --exec`. `xray/brief.py`, `xray_cli.py` |
| X20 | **Brief on the board (RELEASED in 0.35.0)** - a handoff carries its X-ray brief without anyone asking. Why next: the agents X19 is for fire no hooks, so a brief they must request is a brief they rarely see | X19, agent board | When a board post names a range (`xray: <range>`), the RECEIVING side renders `xray brief` for it and attaches the text: the prompt hook's board mail (Claude Code) and `board watch --exec` (Codex). Rendered on the receiver's machine from its own checkout; the post itself carries only the ref, never paths or the brief. BUILT as a line of its own `xray: <range>` in the body: board mail appends at most one per prompt (<= 3500 chars, the prompt's cwd); `board watch` adds an `xray` field, appends to `text` and sets `GINGUGU_POST_XRAY` (<= 3 per batch, the watcher's cwd). Same range gate as `brief`, ref <= 200 chars. Sender nudge: the first board post of a session from a branch ahead of the default branch, naming no range, is denied once with the exact `xray:` line (`xray/board_nudge.py`). A receiver with no cwd or outside a repo gets one line naming `gingugu xray brief --range <ref>` (0.35.2). Part 2: `xray: <repo> <range>` names the repo, found locally via `xray/repo_id` (0.36.0). Switch `MEMORY_XRAY_BOARD`. `xray/board_brief.py` |
| X22 | **Docs map (SHIPPED in 0.45.0)** - which docs cite a changed file, here and in sibling checkouts: where the runbooks live and which ones a change touches | X3 matcher, X19 brief | `code_xray` `docs`, `gingugu xray docs`, and two brief sections (`Docs citing the changed files:`, `Docs still citing a deleted or renamed file:`). A citation is a path mention that resolves to exactly one repo file; a sibling doc counts only repo-qualified paths (`name/path`, `owner/name/path`), GitHub links to this repo and prose placing a path in it. Client only, no migration, `MEMORY_XRAY_DOCS`. Hook surfaces released in 0.49.0: `xray/docs_hook.py` keeps a per-repo summary `xray-docs-in-<digest>.json`, refreshed by the map on arrival when older than 10 minutes on a 1s sibling budget; a file's first read, the edit note and the Bash X-ray name the docs citing it (`Docs cite it:` / `Docs still cite it:`), once per file per session |
| X23 | **Cross-repo links (SHIPPED in 0.46.0)** - which other checkouts lean on this one, by names the code already uses (hosts, routes, images, packages, IaC resources, CI checkouts, `repo@sha` cites), and the ripple of a change across repos | X22 sibling discovery, X19 brief | `code_xray` `links`, `gingugu xray links`, and two brief sections (`Other repos leaning on these files`, `Ripple across repos`). Zero config: no map file in any repo. Each link has file:line evidence, certain or flagged. Client only, no migration, `MEMORY_XRAY_LINKS`. Hook surfaces (read hook map and first-read lines, edit note) and named-repo recall (edge-level 11/26 -> 21/26 on a real ecosystem) released in 0.47.0; cold reads on worker processes in 0.47.1 |
| X18 | **X-ray Explorer** - a view in the Memory Explorer: repo as a 3D city (height = rank, colour = churn or tests, districts = X5 boundaries), animated blast radius, X7 attack paths, X6 blind-spot heat, X3 scar markers linking into the memory drawer, X4 drift slider over snapshots | `ui/`, `ui_api/` read-only observer | Ships in slices; city + blast radius first |

### Standing rules

- **Never simply raise `w_freshness`.** Six investigations blamed it; all six
  were wrong.
- **Cost is a tiebreaker, never an objective** - see
  `.ai/standards/01-code-and-testing.md`.
- This repo is **public and personal**: no commit, PR body, CHANGELOG entry or
  code comment may reference a work repo.
- **The X-ray law (2026-11-09):** an X-ray surface covers every language X-ray
  parses, as far as static reading can take it. No piece ships Python-only (or
  pytest-only) while other pieces cover more. A gap a language truly cannot
  close is counted and said, never silently skipped. See
  `.ai/standards/03-xray.md`.

---

## Board history (resequenced 2026-08-30)

**Two items discharged, four added, one unblocked.** Atomic consolidation
merged as `ac2ee53` (#66) and the access-log session id as `b28c1dc` (#67) -
the second was never on the board, having entered and shipped inside one
session because it gates everything in items 1 to 4.

The four new items are one commissioned program, listed in dependency order.
They take the top because they are the direction the project is now pointed:
making memory constitutive rather than merely retrievable. Everything below
them is unchanged in substance from the previous board.

### 1. Identity core: curate the pin tier - DONE 2026-08-31

**No code, as scoped.** The pin mechanism shipped in migration 008 and works:
pins bypass ranking entirely, cap at 20 per namespace, and (since #57) sit at
the top of every load. The defect was composition, not machinery.

The item as written found one defect. Executing it found a second, and the
second turned out to be the one that mattered.

**Composition, as boarded:** 8 pins, all in `crow`, seven of them prohibitions,
one a scoring diagnostic, none relational.

**Size, found on execution:** the tier was **25,952 characters**, and **two pins
were 65% of it**. Both were a one-sentence rule followed by an appended
instance log that grew on every repeat offence - unbounded, and fastest for the
rules broken most often. That is the exact inversion of the frame behind this
program, which asks the tier to hold what the episodes made rather than the
episodes themselves. Adding good pins without fixing this would have doubled an
already-oversized tier.

**What was applied:**

- **Split** both oversized pins. The rule and its operative check stay pinned;
  the instance log moved to an unpinned child linked `child_of`. Nothing lost,
  and the rules stop growing.
- **Unpinned** the scoring diagnostic - a debugging technique, not identity.
- **Pinned 8 constitutive memories.** Six in `crow`: how to address the user,
  his observed working style, the standing directive to push back rather than
  agree, the counterpart directive to make technical calls with authority, the
  product-audience rule, and the conceptual frame behind items 1 to 4. Two in
  `gingugu`, which had no unconditional core at all despite 341 memories: the
  design law that truth status is math rather than model judgment, and the
  constraint that the background pass proposes rather than writes.

**Result: 15 pins across two namespaces, 28,327 characters.** Measured, not
projected - an earlier estimate of half the weight was arithmetic that had
never been run, and the tier is in fact byte-neutral: 28,363 before, 28,327
after.

The win is not size, it is SHAPE. The split freed 13,922 characters (em dash
11,561 to 2,054; risk tolerance 7,664 to 3,249) and the eight new pins spent
15,528. What changed is the distribution:

| | before | after |
|---|---|---|
| pins | 8 | 15 |
| largest single pin | 11,561 (41%) | 3,249 (11%) |
| top two as share of tier | 65% | 23% |
| prohibitions | 7 of 8 | 7 of 15 |

No pin now exceeds 3,249 characters, and the append-on-every-instance growth
mechanism that produced the two outliers is gone - instances are filed as their
own memories and linked. That is what stops the tier from ratcheting; holding
the byte count flat while adding seven entries is the evidence it worked.

One entry is time-boxed on purpose: the conceptual frame is pinned because items
2 to 4 are live, and should be unpinned when that program discharges. A tier
that only ever grows has become retrieval again.

### 2. Involuntary recall: surface memories without being asked - BUILT 2026-09-02

**Status: DISCHARGED. Merged as `dca4b56` (PR #69).**

A `UserPromptSubmit` hook that embeds each prompt, sweeps the graph, and
injects anything over a high similarity bar. No tool call, no decision by the
agent - memory that arrives rather than memory that is fetched.

**The "high similarity bar" half of that description did not survive contact
with the data**, and the correction is the item's main finding. Replayed
against 548 real prompts, a flat bar of 0.72 fired on 41% of turns with 207 of
224 firings pinned at the 3-memory cap - the cap was selecting and the
threshold was only truncating. What works is a margin against the median of
each prompt's own sweep, plus a required BM25 match, plus excluding pinned
(already loaded) and superseded (already replaced) memories. The dominant
false positive was never a wrong topic: it was the encoder matching the user's
conversational REGISTER against session reflections written in that same
voice.

**Not speculative.** The write path already does this: `memory_store`'s dedupe
and relation hints fire unrequested, and the record shows four separate
occasions where an unrequested hint caught what deliberate recall had missed -
including, on 2026-08-30, the pin-ordering bug that would have made item 1
pointless. The 26th-sail reflection states it plainly: _the write path is
currently a better retriever than the read path_. This extends a proven
mechanism to every turn.

Engineering it needs, and does not yet have: a prompt-length floor (short
messages like "go" produce garbage similarity), a per-session suppression set
so one memory does not stutter across ten turns, a warm embedder so the hook
does not cold-load a model per message, and threshold tuning that will take
several sessions to settle. Costs are real: latency on every message and a
permanent context tax.

### 3. The dream pass: deterministic background consolidation, on cron - PHASE 1 BUILT 2026-09-02

A scheduled pass that runs while nobody is present. **Pure math, and it writes
to a proposal queue rather than to memories.** The governing constraint is the
user's, verbatim: _no AI decides what's in our brain_. Math finds structure;
structure is not content.

**Phase 1 is built on `feature/dream-pass`** - the queue, the runner, three
passes and the tool surface. See In Flight for the detail. The three that
shipped (centrality, clustering, orphan reconnection) are the ones fully
computable on the graph as it already stands. What remains of this item:

- **Co-access (Hebbian) edges.** Unblocked by #67 but thin - 287 session-tagged
  rows across 18 sessions - and subject to the rolling-window constraint below.
  Needs a durable aggregate before it is worth building.
- **Claim reconciliation against git as ground truth.** Overlaps item 7.
- **Decay arithmetic**, which the existing `decay.py` already covers for
  retrieval and has no proposal to make yet.

Allowed unattended, because all of it is counting: co-access (Hebbian) edges
from `access_log.context`, centrality over the relation graph (a **computed**
answer to "what is core", better than an authored guess), cluster detection,
orphan detection, decay arithmetic, and claim reconciliation against git as
ground truth.

Queued for human decision, never written: naming what a cluster means, choosing
an edge's relation **type**, writing any prose, deciding what counts as
identity-core.

**Design constraint discovered while shipping #67:** `prune_access_log` trims
the log to a rolling 90 days, so co-access is a moving window and the existing
8,479 rows age out from roughly 2026-09-13. The pass must accumulate its own
durable co-access aggregate rather than plan to re-read history from the log.
Aggregates outlive the events they summarize.

### 4. Governance bands on the proposal queue

Earned auto-approval, modelled on ForgeSmith's governance layer, which already
proved the pattern: authority bands raised by counted approvals and dropped
instantly on a rejection, a calibration gate that blocks until a track record
exists, and hard guardrails that block at any band.

**This does not violate the no-AI rule, because the learning is arithmetic.**
Approvals move a scalar, the scalar crosses a threshold, the threshold gates a
class. No model judges anything. The one place it must diverge from ForgeSmith:
trust there is scoped per spec file, and here the scope unit is the **proposal
class** - "co-access edges above 0.9" earns its own band and buys nothing for
"orphan reconnections". ForgeSmith lists per-pattern trust as roadmap; we would
be building it correctly from the start.

Also unlike ForgeSmith: its confidence scorer has LLM-judged dimensions and
ours cannot. Every input to a band calculation has to be countable.

Hard guardrails, absolute at every band: anything writing prose, anything
touching a pinned memory, anything that forgets or deletes, any edge typed
`supersedes` or `contradicts`, any cross-namespace write.

**Sequenced last on purpose.** Thresholds cannot be learned from zero
decisions, and the calibration gate needs runs to calibrate against.

### 5. Hygiene

Concurrency test, `promote.py` coverage, recall's silent `default` namespace
fallback, and the module-size problem, which is **worse than this item has been
recording**. Measured on `main` at `b28c1dc`: `database.py` **547** lines and
`storage.py` **401** (up from 393; #67 added 8), against a 300-line limit. Five
more sit between 283 and 299 and will cross on their next edit: `decay.py`,
`handlers/recall.py`, `handlers/helpers.py`, `bootstrap/global_rules.py`,
`handlers/memory.py`. `database.py` is nearly double the limit and had never
been named on this item at all.

**That prediction landed on 2026-08-31.** Fixing item 11 took
`handlers/recall.py` from 293 to 301, and it was held under only by shortening
the comment that explained the fix, which is the limit trading documentation
for a line count rather than buying anything. It sits at 298 and the next edit
crosses it again. This item is now blocking real work, not just tidiness. The product-spec "(unreleased)" drift that also
sat here is **cleared** - cutting the release resolved all 19 markers.

### 6. `staleness.py` ref-regex duplication (defects FIXED 2026-11-24, duplication REMOVED 2026-11-26)

**Done on `feature/review-history-mark`:** `ref_shape.py` (`KINDS`, `SIGIL`, `REF`) is the one
definition; one known difference remains and is pinned: hints match the kind case-insensitively, the
ledger does not.

Both defects PR #65 fixed in claims and left here are fixed on
`fix/review-hint-sigil-links`: `staleness.py`'s `_PR_REF`, `_NAMED_AGENT` and
`_REF_NUMBER` now require the `[#!]` sigil and use `[ \t]*`, so neither a plan
ordinal ("PR 1") nor a kind ending one line binds to a number on the next.
What remains is the design question: `staleness.py` still keeps its own copy
of the ref shape instead of sharing one with `claim_qualify.py:33`. It wants
only the `kind`/`num` shape, not repo qualification, so a shared constant is
plausible where a shared pattern is not. Low priority now that both copies
agree.

### 7. A memory cannot tell a reader whether it is still true

Found by pointing two non-Anthropic models at a copy of the brain on
2026-08-28. Both read faithfully; both repeated point-in-time state as current
fact. One told the user "migration 010 has not run against the live brain" -
false for hours by then, and read verbatim from a `RESUME` memory nobody had
corrected. Nothing in the record marked it as spent.

This is not a model failure. A handoff memory, a board of record and a durable
pattern are indistinguishable on read: same shape, same confidence, same claim
to currency. `staleness.py` review hints are the closest thing we have and they
are advisory, keyed on regex over prose, and invisible to a consumer that only
calls `memory_recall`.

Worth considering, none decided: a first-class "point-in-time vs durable"
distinction rather than inferring it from `type`; surfacing the review-hint
signal on every read path, not just `memory_context` and `memory_stats`; and a
supersession chain a reader can follow forward from any stale record to its
live replacement. The failure mode is quiet and it compounds - a stale memory
read by an agent becomes a stale statement to the user.

**Overlaps item 3.** Claim reconciliation against git as ground truth is one of
the dream pass's deterministic jobs, and it is a partial answer here: a
scheduled pass that checks every open claim and queues the spent ones closes
the loop without waiting for this item's larger design question. Do item 3
first and re-scope this against what is left.

### 8. `gingugu init` targets a deprecated rules path

`gingugu init --client windsurf` writes `.windsurfrules`
(`bootstrap/__init__.py:24-28` knows only windsurf/cursor/cline). Windsurf
was renamed **Devin Desktop** on 2026-06-02 and rules moved to
`.devin/rules/*.md` (12,000 chars per file, `trigger:` frontmatter:
`always_on`, `model_decision`, `glob`, `manual`), with `.windsurfrules` kept
only as a legacy fallback. Our own bootstrap now targets a deprecated path.
Needs a `devin` client; the root `AGENTS.md` route the repo rules manager
already handles is the other half of the answer, since it carries no size
limit.

Re-verified 2026-08-30 on `main`: `CLIENT_RULES_FILES` still maps
`"windsurf": ".windsurfrules"`. Note the repo's own `.windsurfrules` was
deleted in #66, so the tool now writes a file the project itself has abandoned.

### 9. Two unused protocol-layer levers for session-start reliability

Every attempt to guarantee the memory protocol runs has been aimed at the
harness (hooks), where our options genuinely are limited. These two sit in the
protocol layer we own, and apply to every client at once.

**9a. The SDK server accepts `instructions`; `server.py` passes none** (still
true on SDK 2.x `MCPServer`, 2026-10-18 - pass it by keyword when it lands,
since 2.x put `title` and `description` ahead of it positionally).
Verified: the SDK signature is `instructions: str | None = None`, and the
MCP spec (2025-06-18) carries the field in `InitializeResult` - "Instructions
describing how to use the server and its features... It can be thought of
like a 'hint' to the model. For example, this information **MAY** be added to
the system prompt."

Research verdict: **real, but MAY not MUST, so support is patchy.** Claude
Code processes it (fixed in `anthropics/claude-code#3312`). claude.ai web
silently ignores it. The Agent SDK does not process it
(`claude-agent-sdk-typescript#174`). LangChain4j receives it at handshake and
never exposes it (`langchain4j#5421`). Cursor, Devin Local and ChatGPT
desktop: **unmeasured** - the fastest way to settle each is a raw
`initialize` probe, the same one that proved the credential gating.

Not a universal fix. But it is one string, it costs nothing where
unsupported (the field is simply dropped), and it works in the harness we
use most. Cheap enough that the research was the expensive part.

Re-verified 2026-08-30 on `main`: `server.py:61` is still a bare
`FastMCP("gingugu")`.

**9b. Our own tool responses are a channel nothing can ignore.** Every
gingugu tool returns a dict we control, and the model always sees tool
results - that is true by construction in every harness, unlike anything in
9a. If the first call of a session is not `memory_context`, the response can
carry a "memory not loaded this session" marker.

**This item's blocker is GONE as of #67.** It needed session identity: free
under stdio, but not under `gingugu serve`, where one process serves many
clients and "first call of a session" cannot key off process lifetime. That is
exactly what `session.current_session_id()` now provides, correct for both
transports without special-casing. 9b is unblocked and is the cheapest
remaining protocol lever.

Still worth bounding: a marker on every response is noise, so it should fire
once per session and stop.

### 10. Em dashes in published documentation

**Rescoped 2026-08-31.** The style rule was recorded far broader than it was
ever stated, and this item inherited the overstatement. The rule covers what a
person reads as prose: README, CHANGELOG, `docs/`, site copy, PR bodies, commit
messages. It does **not** cover code comments, docstrings, or memory content.

That inverts the item rather than shrinking it. Its original evidence was 17
occurrences in `database.py` and 16 in `bootstrap/global_rules.py` - both code,
both now out of scope, along with the other 333 across `src/`, `tests/` and
`bench/`. Those are not defects and no work should be boarded against them.

The real violation is the half that was never counted. Measured 2026-08-31:

| File | Count |
|---|---|
| `docs/architecture.md` | 169 |
| `CHANGELOG.md` | 102 |
| `README.md` | 64 |
| `docs/roadmap.md` | 23 |
| `docs/future-architecture.md` | 8 |

366 occurrences in files published to PyPI and GitHub and read by people who
have never met this project. `README.md` is the PyPI landing page.

`.ai/`, `CLAUDE.md` and `AGENTS.md` carry a further 245. They are agent-facing
rather than published prose, so they sit outside this item unless a call is made
to include them.

A sweep is mechanical, but it is not a substitution: a paired parenthetical dash
becomes real parentheses, prose takes a comma or a full stop as sense requires,
and a non-prose glyph in a table cell takes a hyphen. Fix as a reviewed list.
Grep the HTML entity `&#8212;` as well as the literal. Its own PR, no logic in
it.

### 11. A pinned memory loses its pin identity on a multi-namespace load - FIXED 2026-08-31

Found 2026-08-31 while verifying item 1 through the tool surface, and
reproduced with two unrelated task hints before being written down.

On `memory_context(namespace="crow,gingugu", ...)`, fourteen of the fifteen pins
come back scoreless, which is correct - pins bypass ranking and so carry no
`score`. One comes back **with** a score, sorted into the ranked run, and the
payload reports a de-duplication. The same memory on a single-namespace call
comes back scoreless and correct.

The score was byte-identical across both hints, which is the signature of a
synthetic relevance rather than a real match: the memory is surfacing twice, once
from the pinned bucket and once from a bucket that scores with a fixed
relevance, and de-duplication is keeping the ranked copy. It is the highest
access-count memory in the store, which is what earns it the second slot.

Blast radius is small today - the memory is still returned, still adjacent to
the pin block - but the pin contract says pins bypass ranking, and on this path
one does not. A caller cannot tell it is pinned, and its position is held by
luck of its score rather than by guarantee. Every session start uses this path.

**FIXED 2026-08-31.** The inference above was confirmed in source, and it was
not in `context.py` at all - it is `handlers/recall.py`. De-duplication keeps
the highest-scoring instance via `(mem.score or 0.0)`, so a pin's `None` scores
as 0.0 and loses to any scored duplicate; the merge then emitted
`best.get(mem.id, mem)` for pins as well as for ranked entries.

The fix is that the pin loop emits its own instance and `best` continues to
govern only the ranked tails. Scoping it to the pin loop rather than changing
`best` itself preserves the existing behaviour for a memory pinned in a
namespace the caller did not ask for: it still arrives as an ordinary ranked
hit, which is correct, because it is not part of the requested namespace's
unconditional tier.

Covered by `test_pin_survives_dedup_against_a_scored_duplicate`, asserted at
the merge rather than over the tool surface because which memories the
cross-namespace bucket reaches is a ranking heuristic - a payload-level test
would assert the contract only by luck. Confirmed to fail without the fix,
carrying the same 0.775 seen live.

Not yet verified against the running server, which is on installed code rather
than this branch. Re-check after a restart.

### 12. The pin tier is invisible to the tool surface - DONE 2026-08-31

Also found executing item 1, and the reason that work needed raw SQLite.

`memory_search` filters on type, tags, confidence, dates, ids, claims and
orphans. **There is no `pinned` filter**, so there is no way to ask what is
pinned across namespaces. `memory_context` returns the tier but capped by
`limit`, mixed with ranked buckets, and scoped per namespace.

`memory_stats` reports counts, confidence, dormancy, graph, hygiene, review and
claims. **It reports no sizes at all.** Pins are paid for on every session start
before any ranking, so their character cost is the most consequential number in
the store, and it is not observable through the tool.

**DONE 2026-08-31.** Both landed as scoped.

`pinned` is tri-state on `memory_search` - None ignores the flag, True keeps
pins, False keeps the rest - implemented as a parameter-free WHERE fragment in
`build_filters` beside `claim_filter` and `orphan_filter`. Because
`advanced_search` passes one shared `filters` dict to all four search paths,
the single addition covers query-ranked, query-with-column-sort, listing-by-
score and listing-by-column alike.

`size` on `memory_stats` carries `total_chars`, `mean_chars`, `pinned_chars`
and `largest_pinned_chars`. It lives in a new `size_stats.py` rather than in
`stats.py`, which mirrors `graph_stats.py` and is also what kept `stats.py`
under the line limit - it had reached 306 with the block inline.

Six tests added across `test_pinned.py` and `test_stats.py`: enumeration
returns exactly the pins and nothing else, `pinned=False` its complement,
omitting it ignores the flag, the filter composes with a namespace scope, an
empty tier reports 0 rather than None, and the block is namespace-scoped.

Worth stating plainly, because it is the real lesson and it outlives both
fixes: this project's quality mechanism is dogfooding, and routing around the
tool with SQL breaks that mechanism silently. Both gaps were hit and worked
around during item 1 before either was written down, and would have shipped
unrecorded had the workaround not been questioned.

## Shipped in v0.18.0 (2026-08-28)

**Spreading activation weights by relation type, and stops spending two slots
on one neighbour.** Merged as PR #64 (`4502ec2`). 692 tests green (was 683),
`ruff` + `black` clean.

`dampened_neighbour_ids` (`relations.py`) now sorts candidates by confidence,
then `models.RELATION_WEIGHT`, then low degree, then recency, then id. The
weight table is two tiers - 1 for every directional type, 0 for `related_to` -
because nothing measured ranks `supersedes` above `caused_by`, and inventing
that order would encode a guess as a ranking rule. Confidence deliberately
stays *above* type: `supersedes` habitually points at the deprecated memory it
replaced, so weighting type first would turn every such edge into a channel for
surfacing exactly what the graph records as no longer true.
`graph_stats.HIGH_SIGNAL_TYPES` is now derived from the same table, so the stat
and the sort cannot drift.

**A latent bug in the same function, found by reading and then reproduced
against shipped code.** The `seen` guard was evaluated as candidates were
*built*, while `seen.add` happens in the *emit* loop - so it could never catch
a duplicate arising within one seed. The SELECT returns one row per *edge*, so
a pair joined by two edges (two types, or one row each direction) produced two
identical candidates: the neighbour consumed two of the three per-seed slots
and was emitted twice. Repro at the shipped `per_seed=3` returned
`['c', 'b', 'b']`; at `per_seed=2` the slice hides it, which is why the suite
never caught it. 22 such pairs exist in the maintainer's live brain. Fixed by
grouping candidates per neighbour and scoring a pair by its strongest edge -
which type-weighting required anyway.

**The gate as written could not have been satisfied, and that was the larger
half of the work.** *Blocked / Pending* said to bench this against
`bench/local/brain-v1.json` and compare to the hybrid baselines. But
`bench/runner.py` calls `search()` directly and said so in its own docstring
("no spreading activation"); `dampened_neighbour_ids` is reachable only from
`handlers/helpers.py`. Running the prescribed gate before and after would have
produced byte-identical numbers and read as a pass. So `bench` gained
`--spread`, which measures what spreading activation surfaces around each
question's seeds, and the fixture dataset gained a `relations` block so the CI
floor exercises the traversal path at all rather than only `search()`.

Measured with only the sort differing (old `relations.py` restored from
`HEAD`), `__pycache__` cleared between runs and the loaded weights printed from
inside each run as proof of which code executed:

| | before | after |
|---|---|---|
| real brain - high-signal share of the spread budget | 67.7% | **73.0%** |
| real brain - neighbours surfaced | 10.000 | 10.000 |
| real brain - mrr / recall@1 / recall@5 / recall@10 | 0.850 / 0.644 / 0.939 / 0.956 | unchanged |
| fixture - high-signal share | 71.7% | 73.6% |

The neighbour count is flat at the `SPREAD_TOTAL` cap in both arms, so the
share moved because the *mix* improved, not because the neighbourhood shrank -
that control is why the count is reported alongside the share and never alone.
Retrieval metrics are byte-identical because `search()` is untouched, which is
the no-regression half of the gate.

Base rate for context: the live brain is **66.3% directional by edge count**
(663 `related_to` of 1,970). The old traversal surfaced 67.7% - i.e. it simply
mirrored the edge mix and expressed no preference at all. The new one surfaces
73.0%, now favouring signal over the base rate. The prize is smaller than the
2026-08-04 note implied (69% `related_to` then, 33.7% now) because the guidance
fix shipped since has already improved what gets written; this change is what
finally makes the *reading* side prefer it too.

**One measurement trap worth recording**, because it produced a far more
flattering number than the truth: the first A/B simulated "before" by zeroing
`RELATION_WEIGHT`, but the new metric computed "high signal" by reading that
same table - so it reported 0.0% -> 73.0%, an artifact end to end. The metric
now defines "directional" against `RelationType` (anything that is not the
fallback), which the intervention cannot touch.

**Not done yet:** this PR.

### `gingugu init` manages a repo's own memory files

**`gingugu init` manages a repo's own `CLAUDE.md` / `AGENTS.md`, and gained
`--adopt` - PR #63, merged `52bc6cf` (2026-08-27).** 683 tests green
(682 passed + 1 deselected on all nine CI legs; that PR's body and an earlier
note in this file both said 749, which CI contradicted on the day - see run
`33041989863`), `ruff` + `black` clean.
Board item #1 (renamed from the 15th sail's
item 6, "`--adopt` + manage repo CLAUDE.md / AGENTS.md" - fixes a drift
*class*, not one instance).

`init_repo_rules` reuses the existing `merge_block` engine unchanged against
`CLAUDE.md`/`AGENTS.md` in the repo root - only files that already exist, same
no-`--force` rule as the user-level file. But a hand-written protocol hits
`conflict` and stays that way forever with no way in, which is exactly the
"correct guard, zero reach" shape a prior finding already named. New
`--adopt` breaks it: locate the hand-written section, wrap it in the
sentinel markers, immediately refresh it to the template - one command, one
backup of the true original.

**Real bug caught before it reached disk in isolation, then again on the
real files.** The first version of `_find_unmanaged_section` matched a
heading by scanning its *body* text for the hint words and picked the
*narrowest* matching span, on the theory that a nested heading's span is
always a strict subset of its enclosing heading's. True in isolation, and a
unit test with a synthetic fixture passed on it. But this repo's own
`AGENTS.md` and the user's global `CLAUDE.md` both have H3 subsections whose
*body* prose happens to name a tool in passing (e.g. "run `memory_recall`
before asking" under "### Daily protocol") - so a subsection with nothing to
do with being *the* protocol section beat the true enclosing `## Memory
Protocol` heading on span width and won. Live first run (`--adopt` for real,
not `--dry-run`) confirmed it: chunks of the original hand-written protocol
were left orphaned outside the markers in both files. Fixed by matching
title text only, and excluding H1 (a document's own title always spans
trivially to EOF absent a second H1). Two regression tests reproduce the
exact real-world shape (a decoy subsection body, not just a synthetic
fixture) rather than trusting the isolated unit test alone.

**A second, smaller thing found and then explicitly NOT fixed:** the
adopted block fuses directly onto whatever heading follows it with no
separating blank line. Traced to `merge_block`'s own refresh path - its
`tail = existing[end + len(END_MARKER):].lstrip("\n")` collapses any number
of blank lines to zero on *every* refresh, adopt or not. Pre-existing,
shipped, tested behavior (`test_refresh_preserves_prose_written_after_the_block`
already accepts it), not a regression from this work, and purely cosmetic -
an HTML comment directly followed by an ATX heading with no blank line still
renders correctly in CommonMark. Left alone rather than touching the shared
refresh path for a formatting nit outside this item's scope.

**Adopted for real on this repo's own files** (`~/.claude/CLAUDE.md`, this
repo's `CLAUDE.md`, this repo's `AGENTS.md`) - dogfooding the exact drift
class the 15th sail's finding described. One real near-miss during that
process: while cleaning up backup files after the first (buggy) live run,
`~/.claude/CLAUDE.md.bak` - the one copy of the pre-adopt original - got
deleted before it was read back. Recovered without data loss: the exact text
was still sitting verbatim in that session's own opening context (loaded
once, before any edits, per the session-start contract), so the file was
reconstructed from that rather than from disk. Then re-verified against
isolated scratch copies of the real files before touching them live again.

**Not done yet:** this PR.

### `bench/` gains call-depth and hybrid coverage

**`bench/` gains real call-depth coverage and a hybrid (embeddings) pass, and
runs in CI - PR #62, merged `cfa89d0` (2026-08-27).** 666 tests green (was
663), `ruff` + `black` clean, 9/9 CI. Board item #1 - the item that was #7
through most of the board's history, promoted to #1 once #61 (below) merged
and closed the correctness bug that had been sitting above it.

**The harness had never issued a `limit=1` call in its life.**
`run_benchmark` computed recall@1/@5/@10 by slicing one `search()` call made at
`limit=max(ks)`, so PR #55's relevance-depends-on-`limit` fix has no regression
guard: a benchmark that only ever calls at the deepest cutoff cannot see a class
of bug defined entirely by what changes when the cutoff is shallower. Fixed by
issuing one `search()` call per `k` in `ks`; `recall@k`/`precision@k` now come
from that `k`'s own call, not a slice of a deeper one. `mrr` and the token
estimate still use the deepest call, which is unaffected by the change.

**The fixture was too small and bm25-only to exercise it.** 14 memories / 8
questions scored recall@5 = 1.0 by design, and `build_fixture_db` hardcoded
`NullEmbeddingProvider`, so the fixture never ran hybrid retrieval at all. Grew
to 34 memories / 20 questions (a third namespace, `billing-service`, plus
several paraphrased questions and near-miss distractors per topic) and added an
opt-in `--embeddings` CLI flag / `embedder` param on `build_fixture_db` so a
run can also score with the real `fastembed` provider (`MemoryStore.create`
embeds synchronously, so no plumbing changes needed there). Fixture-mode
default stays offline/bm25-only; embeddings are opt-in, matching the existing
`--db`-mode default asymmetry deliberately (a plain `uv run python -m bench`
should not surprise a developer with an 80MB download).

**Proof the call-depth fix is real, not cosmetic:** the fixture's two `multi`
questions each have two relevant memories, so `recall@1` can never reach 1.0 for
them while `recall@5` can. `test_fixture_run_end_to_end` now asserts
`by_kind["multi"]["recall@1"] < by_kind["multi"]["recall@5"]` - a benchmark that
still sliced one deep call would show these equal.

**Wiring into CI, and the fastembed-hang lesson from PR #36 governs the
shape.** The suite's `offline_embeddings` autouse fixture (`tests/conftest.py`)
forces `MEMORY_EMBEDDINGS_ENABLED=false` for every test, added after an
unguarded fastembed download once hung a CI job for 10+ minutes (v0.12.0, PR
#36). `test_fixture_run_with_real_embeddings` constructs `FastEmbedProvider`
directly rather than through config, so that guard does not reach it - it is
the deliberate, explicitly-opted-in exception that incident's fix anticipated,
carrying its own `@pytest.mark.timeout(180)` and a new `bench_embeddings`
pytest marker. The main CI matrix now runs `pytest -m "not bench_embeddings"`;
a new single-cell `bench-embeddings` job (`ubuntu-latest`, Python 3.13) runs
just that one test, with `actions/cache` on the model's cache directory so only
the first run ever downloads it. One job rather than folding into the 3x3
matrix, because retrieval scoring is pure arithmetic over SQLite + vectors -
not OS- or interpreter-specific - so the existing matrix already covers whether
`fastembed` installs and imports cleanly on every cell; re-downloading and
re-scoring the same fixture nine times would be pure waste.

**First CI run caught a real bug in the cache step, not the code.** The job
itself passed in 16s - too fast for a genuine cold-cache 80MB download - and
`actions/cache`'s post-step logged "Path(s) specified in the action for
caching do(es) not exist, hence no cache is being saved." The workflow was
caching `~/.cache/fastembed`, a path I assumed rather than verified.
`fastembed/common/utils.py` sets the real default to
`tempfile.gettempdir()/fastembed_cache` (`/tmp/fastembed_cache` on this
runner). The embeddings themselves were never in question - confirmed locally
with a direct `FastEmbedProvider().encode(...)` call returning a real 384-dim
vector, not `None` - only the cache path was wrong, so every run would have
silently redownloaded the model forever rather than genuinely caching it.
Fixed in the same PR before merge. Verified locally: full suite green under
both `pytest -m "not bench_embeddings"` and `pytest -m bench_embeddings`
alone, `ruff`/`black` clean, both `uv run python -m bench` and `uv run python
-m bench --embeddings` run to completion end to end.

**The `memory_context` recency bucket orders by write recency - PR #61,
merged `b9a6ba0` (2026-08-27).** 663 tests green (was 658), `ruff` + `black`
clean, 9/9 CI. Board item #1, the correctness bug that had sat at the
top of the board since 2026-08-21.

`context_buckets.recently_active()` ordered by `last_accessed`. That is a

**read** timestamp, so the bucket whose stated purpose is "a freshly-stored,
never-accessed memory always survives the cut" was in fact ranked by
familiarity - the opposite question. Reading promotes; writing does not.

**It was self-reinforcing.** `memory_context` touches everything it surfaces to
refresh the dormancy clock, so each session-start load lifted its own output to
the top of the next load's bucket. Anti-discovery bias in the bucket that
exists for discovery.

**No migration, and that is a deliberate narrowing of the approved design.**
The design settled on separating dormancy from bucket ordering rather than
patching one column to mean both things. Reading the write surface first showed
the second column already exists: `grep "UPDATE memories"` returns exactly three
statements, two of which touch only `last_accessed` (`record_accesses`,
`touch_many`) while the third is an explicit edit. So `updated_at` moves only on
a deliberate write and cannot self-reinforce. A new column would have duplicated
it. `MEMORY_COLUMNS`, the `Memory` model and the schema are untouched.

The accepted trade: a confidence-only or metadata-only edit lifts a memory in
the bucket. "Someone worked on this recently" is a legitimate discovery signal,
and it is not the pathology being fixed, which was a *read* promoting itself.

`last_accessed` is unchanged and still correct for what it is actually for -
dormancy and the access signal. `handlers/recall.py`'s `touch_many` is
deliberately left alone: it is now harmless to the bucket and remains right for
its real purpose.

**Measured on a real 295-memory namespace:** the old key returned a
chronologically scrambled window (position 2 from Aug 21, position 5 from Aug
27, position 8 from Aug 17) that omitted both the newest handoff and the
current board entirely. The new key returns them at positions 2 and 4, newest
first, with only 4 of 10 rows in common. This retires a standing workaround
carried in every handoff memory: "do not topic-recall for the resume, read the
ID off `memory_context` and fetch by ID" existed because the newest handoff was
structurally unreachable.

**Regression evidence:** `tests/test_context_buckets.py` is new (4 tests) and
gives `recently_active()` its first direct coverage - the existing tests all
reached it through `build_context`, whose quota machinery can fill a slot from
the backfill pool and mask a wrong `ORDER BY` underneath. Plus two in
`tests/test_context.py`. Neutered the fix with all six in place: **4 of 6 fail.**
The other two document filtering and namespace scoping, which this change does
not touch.

One test was written for this PR and then **cut rather than kept**: it asserted
that a context load's own `touch_many` buries a newer memory, and it passed
against the unfixed code. It could not fail, because that load also touches the
newcomer. The burial needs reads of *other* memories after the write, which is
exactly what the surviving high-access test proves.

**A red CI run then exposed four tests that were racing the clock.** The first
push went green on ubuntu and macOS and red on `windows-latest` 3.11 and 3.12.
Windows resolved `datetime.now()` to 15.6ms until Python 3.13 switched to
`GetSystemTimePreciseAsFileTime`, which is why 3.13 sat green beside 3.11 and
3.12 red - a version boundary, not a flake. Consecutive `store.create()` calls
land inside one tick there and come out with a byte-identical `updated_at`, so
every test that stored memories and then asserted an ordering by write time was
asserting a coin flip.

**A `rowid DESC` tiebreak was tried first and was wrong.** It turned the
originally-failing test green and broke two others, which is the useful part:
`rowid` is *creation* order and an edit never moves it, so on a tie it answers
"created later" - the exact question this bucket was just fixed for not asking.
The edit tests had been passing on rowid-ascending ties by accident. Nothing
stored records write order, so there is no correct tiebreak to reach for, and
the ordering now documents the tie as unspecified rather than resolving it
wrongly. Which of two memories written inside one tick is newer is not knowable
from the data.

**The tests supply their own timestamps instead.** A `backdate` fixture
(`tests/conftest.py`) stamps memories with well-separated past `updated_at`
values, ending a day in the past so a subsequent real `store.update()` lands
strictly later and an edit genuinely leads. `tests/test_context_ordering.py`
carries a local equivalent because it reaches the server over MCP rather than
through the `store` fixture.

**Verified by simulating the failing platform**, not by re-running CI: a
throwaway autouse fixture monkeypatched `utcnow_iso` to a 15.6ms-granular clock
and ran the full suite. It reproduced the Windows failures on macOS, and caught
two more clock-dependent tests that Windows CI had passed only by luck
(`test_context_fresh_memory_survives_high_access_competition`,
`test_freshest_memory_is_not_buried_by_its_placeholder_score`). Suite is green
under both the simulated coarse clock and the real one.

`pinned()` and `cross_namespace_patterns()` sort on `last_confirmed`/
`created_at` and `access_count` respectively and have the same unspecified-tie
class. Deliberately out of scope here; worth a board item.

### Per-hit score breakdown + `memory_excerpt`

**Per-hit score breakdown + `memory_excerpt` - PR #60, merged `b9fc4f1`
(2026-08-26).** 658 tests green (was 634), `ruff` + `black` clean. Board items #2 and #3, shipped together: both are arithmetic and
string handling on the retrieval surface, and neither needs a migration.

**The breakdown is an instrument, not a feature.** Every read surface can now
return `score_breakdown` under `explain=True`: the weighted
`relevance`/`freshness`/`access`/`confidence` terms that `score` is the sum of,
plus `type_boost` where `memory_context`'s architecture/decision boost applied.
Diagnosing the ranking defect currently at the top of the board took a backup of
the live database and driving `build_context` from source, because a single
blended float says nothing about which term produced it. The same class of
question is now answerable from an ordinary tool call.

`composite_score` is summed from a new `composite_parts`, and `score_memory`
from a new `score_parts`, so a reported breakdown and the score it explains
cannot drift - they are the same arithmetic, not two implementations of it.
The terms are weighted contributions rather than raw components for the same
reason: they add up to the number they are explaining, and a caller reading
them does not have to know the configured weights.

**What the breakdown makes visible immediately:** the recency and
cross-namespace buckets are scored on a synthetic `relevance=0.5`, so several
hits sharing one identical relevance term did not match the task hint at all -
they were selected for recency or reach. That was true before and invisible.
`test_synthetic_relevance_is_visible_as_a_flat_term` pins it.

It is opt-in because every always-on field is paid for on every hit of every
read, and "why did this rank here?" is asked rarely and deliberately. Results
with no ranking behind them carry no breakdown rather than a fabricated one:
pins never entered the ranking, an `ids` fetch was not ranked, and a bare fused
relevance has no composite to decompose.

**`memory_excerpt` reads inside one memory.** Between a full body and a
~200-char compact summary there was nothing, and our memories run to several KB
- asking whether one mentions the release policy, and where, meant pulling every
byte of it into context. Two composable modes: `query` for a literal
case-insensitive scan returning each match with offsets, 1-indexed line, and
surrounding context; `start`/`end` for an exact character slice. Passing both
searches inside the range with offsets still absolute, so a hit can be fed
straight back as a range read. `total_matches` reports the true count even when
`max_matches` caps the payload, which is what lets a caller tell "that was all
of them" from "that was the first 10 of 300".

Deliberately dumb: literal substring matching, no ranking, no stemming, no
model. Asking twice gives the same answer in the same order.

**Structural, and it is pre-existing debt paid down:** `context.py` was already
over the 300-line limit on `main` (305) and this work pushed it to 320. The
three bucket-fetch queries moved to a new `context_buckets.py`, leaving
`context.py` at 271 - the split falls on a real seam, since that module decides
how buckets are combined and quota'd while the new one only says where their
rows come from. `test_memory_columns.py`'s private-copy guard follows the SQL.

**Regression evidence:** `tests/test_score_breakdown.py` (10 tests) and
`tests/test_excerpt.py` (14 tests). The load-bearing ones are the sum
invariants - the reported terms must add up to the score they explain, at the
arithmetic layer and over the live tool surface - and `type_boost` being its own
term rather than folded into another, since a breakdown that does not add up is
worse than no breakdown at all.

**`memory_import` embeds the memories it writes - PR #59,
merged `0cabfdf` (2026-08-21).** 634 tests green (was 627), `ruff` +
`black` clean.

Everything restored from a backup was reachable by keyword only. The FTS5 index
has triggers and keeps itself in step with `memories`; `memory_embeddings` has
none, so a vector exists only where some code path deliberately wrote one - and
`import_data` writes memory rows with raw SQL and never touched embeddings.

**The startup backfill was not the repair path people assumed.** It drains ONE
batch of 32 per process. Measured: a 272-memory namespace needs 9 server
restarts to become searchable, a 1,423-memory brain needs **45**. The comment
claiming "subsequent recalls will surface the rest naturally as memories get
embedded on write" is false for exactly this case - imported rows are never
written again. That correction matters more than the count, because it is why
the bug survived: the drip looked like a safety net and was not one.

**The decision worth flagging:** vectors are recomputed on arrival rather than
carried in the export payload, so **the export format is unchanged**. They are
model-specific - a 384-dim BGE export restored on a host running a 768-dim
model would have to be discarded on arrival - so shipping them would add ~1.5KB
per memory to a file meant to stay portable and legible, for data derived from
the text sitting right beside it. The trade is a slower import; correctness by
construction is worth it.

Encoding runs **after** the commit. The memories are the payload and the
vectors are a bonus, so the two must never be traded: an import with a broken
or absent embedder still succeeds and leaves the rows eligible for the backfill.

**Structural change, and it is the actual root cause.** The embedding logic
lived inside `MemoryStore`, which made it unreachable for the *other* module
that writes memory rows. It now lives in `embedding_sync.py`, which takes
`(conn, embedder)` so any writer can honor the invariant without depending on
the CRUD layer. `storage.py` drops 493 -> 388 (still over the 300 limit, but a
big bite out of pre-existing debt) and its embedding methods are thin
delegations, so the public API is unchanged. `similarity.py` was hand-rolling
the same `memory_embeddings` read and now uses `embedding_sync.get_many`,
removing a fifth site that had to remember the mismatched-model filter.

`embed_ids` is deliberately distinct from `backfill`: it finishes the list it
is given, while `backfill` drains one batch by design because it runs at
startup where a cold model download must not block the process.

**Regression evidence:** `tests/test_import_embeddings.py` (7 tests). Neutered
the fix with the tests in place: **3 of 7 fail**, reporting 0 embeddings after a
3-memory import, 0 after a `replace`, and an empty vector map through the
storage layer. The other four are guards - the no-embedder path, the broken-
embedder path, the skip path (a skip wrote nothing, so it must not claim to
have embedded anything), and `embed_ids` clearing 70 ids where `backfill`
clears 32.

**Write-time hints report an absolute similarity, not a rank artifact - PR #58,
merged `3ebe9f2` (2026-08-21).** 627 tests green (was 619), `ruff` +
`black` clean.

`similar_memories` and `suggested_relations` reported the fused RRF relevance
from `search()`. That number is a function of a candidate's *rank* in the BM25
and semantic pools, normalized so rank 1 in both maps to 1.0. Something is
always rank 1, so the top hit trended toward 1.0 for every payload ever
written, and both gates - 0.5 for merge candidates, 0.3 for relation candidates
- sat below what the arithmetic could even produce. Neither ever rejected
anything: **every store returned six candidates**, each costing a read to
dismiss.

Measured on a read-only copy of the live brain (1,423 embedded memories), the
payload "Lunch was a tuna sandwich" scored **0.9262** against a corpus of
engineering notes. Two other unrelated payloads, one of them in a different
namespace, scored 0.9262 as well - identical to four decimals, because all
three landed on the same rank pair. A genuine paraphrase of an existing memory
scored 0.9841. The entire usable range was 0.058 wide; cosine separates the
same pairs by 0.33.

**The decision worth flagging:** retrieval and adjudication are now separate
stages, and the split is the fix. RRF is kept for *finding* candidates, which
is what it is good at. An absolute measure (`similarity.py`) then rescores the
survivors and owns the gate. Hits report `similarity` + `basis` and no longer
carry a retrieval `score` - two numbers under one payload, one of them
meaningless, is worse than one number that means what it says. This is a
visible change to what the tool returns.

**Cutoffs are calibrated, not chosen by feel.** Positives: 228 `supersedes`
pairs from the live brain. Negatives: 7,688 random same-namespace pairs. Cosine
`0.80` admits 8.5% of random pairs while keeping 84.7% of genuine
near-duplicates; token Jaccard `0.15` lands at 8.7% / 84.2%, the same operating
point in the other instrument - so turning embeddings off changes precision,
not the meaning of the gate. Relations sit softer at `0.72`/`0.10`. The
calibration is corpus-specific on purpose: BGE cosine does not bottom out near
zero, and two unrelated memories from one brain sit around 0.71 from shared
register alone.

**Effect, measured end to end on the same five payloads:** hints emitted across
five stores fell from **30 to 10**. All three nonsense payloads now return
empty lists; the real duplicate still surfaces all three of its hits.

**Regression evidence:** `tests/test_hint_similarity.py` (7 tests). The two a
rank-based score cannot pass are `test_unrelated_payload_gets_no_hints` (an
unrelated payload gets an empty list even though retrieval still hands over its
best candidates) and `test_similarity_does_not_depend_on_the_rest_of_the_pool`
(the same pair reports the same number alone and buried in a crowded pool).
`test_hints_do_not_leak_a_retrieval_score` pins the payload change.
`tests/test_suggest_relations.py` was rewritten: it used to stamp `mem.score`
on a fixture to drive the gate, which now tests nothing, so candidates pass or
fail on their text instead.

**Structural change:** `helpers.py` was 393 lines, well over the 300 limit, so
both hint builders moved to `handlers/hints.py` (helpers drops to 266). The
tool-surface docs the fix requires pushed `memory.py` from 302 to 313, so
`memory_forget` moved to `handlers/forget.py` - a real seam, since it is the
only tool in the package that can remove a memory. Every touched module is now
under 300. `embeddings.py` gained `embedding_input()`, the single text recipe
the write path and the compare path must share; a drift between them would not
raise, it would quietly compare vectors built from different text.

**`memory_context` presents what it selected, instead of re-sorting it - PR #57,
merged `4169980` (2026-08-21).** 619 tests green (was 614), `ruff` +
`black` clean.

Two defects in the same presentation code, one PR. `context.py` prepended the
pinned tier correctly and `handlers/recall.py` then sorted the merged result by
`m.score or 0.0` - and a pin carries no score by design, so every pin sank to
the bottom of every payload. Measured on a copy of the live brain with a
`crow,gingugu` load: **0 of 8** pins in the top 8 before, **8 of 8** after. The
pins were at positions 20-27 of 28.

The same sort also ranked buckets against each other on a number they do not
share. Only the task bucket has a real search relevance; the recency and
cross-namespace buckets carry a fixed `relevance=0.5` placeholder, because they
have no query to be relevant to. So the recency quota would guarantee the
freshest memory a slot and the sort would then show it below every task hit -
which is the same as not guaranteeing it.

**The decision worth flagging:** selection order and presentation order are now
explicitly different questions. Selection still fills recency _first_, because
that is what prevents eviction under a contended `limit`. Presentation emits by
bucket _membership_ - task, then recency, then cross-namespace, then the
score-ordered backfill - so the caller's question is answered at the top and the
fresh anchor sits right behind it. Membership rather than which quota claimed
the row: recency is filled first, so a task-relevant memory that is also recent
was otherwise presented as though it had never matched the query at all. That is
what `test_context_task_hint_prioritizes` caught, and it was right to.

Multi-namespace merging no longer globally sorts either. Composite scores are
not comparable _across_ namespaces (different corpora, different access and age
distributions), so `_merge_namespace_context` puts every namespace's pins first
and then interleaves the ranked tails by rank position - preserving each
namespace's internal order without burying the second one's freshest material
under the first one's entire list.

Each bucket also gained a deterministic total order - native signal, then
composite score, then `id`. CI caught the need for it: `test_context_type_boost`
failed on two Windows runners and passed on the other seven. The two fixtures
tie exactly on `last_accessed` (coarse clock, same tick), and the old global
score sort had been masking that tie via the type boost. Removing the sort
exposed a latent flake and, with it, the fact that the architecture/decision
boost no longer influenced order at all. Comparing scores *within* a bucket is
sound - every row got its relevance the same way - so the boost lives there.

**Regression evidence:** `tests/test_context_ordering.py` (5 tests), asserting
POSITION in the payload over the live tool surface - a layer where the existing
pin tests stopped, since they assert position against `build_context` directly
and only membership through the handler. Reverted the source with the tests in
place: **3 of the 5 fail**, reporting the pin at index 5 of 5, both pins at 10
and 11 in a two-namespace load, and the freshest memory below the guaranteed
region. `test_identical_timestamps_break_deterministically` forces the exact tie
the Windows runners hit and fails without the per-bucket tiebreak. The remaining
one (`test_second_namespace_is_interleaved_not_appended`) passes against the old
code too and says so in its docstring - the old global sort also mixed
namespaces, so it guards the replacement merge rather than the defect.

**`sort_by` sorts the corpus, not a pool truncated on another axis - PR #56,
merged `5229dce` (2026-08-21).** 614 tests green at merge, 9/9 CI.

`memory_search(sort_by="created")` returned the newest rows *of a candidate
pool* that had already been cut by a different ordering: `limit * 4` rows by
relevance with a query, or by `last_accessed` without one, re-sorted in Python
afterwards. Anything that lost that first cut was unreachable however new it
was. A date sort has exactly one correct answer, and this returned a provably
wrong one.

Measured on a copy of the live brain before the fix: `sort_by="created",
limit=5` in `crow` returned **0 of the 5** correct rows, two of them three weeks
older than what belonged in those positions, while the true newest was minutes
old. With a query, `"RESUME"` in `gingugu` at limit=5 missed the two newest
matching memories outright. After the fix both branches match the SQL ground
truth exactly, 5 of 5, and the prefix invariant holds:
`ids(limit=k) == ids(limit=K)[:k]`.

Each ordering is now its own strategy in a new `search_listing.py`, and every
one of them selects rows in the order it returns them. A column sort orders the
whole matching corpus in SQL before the limit. A score sort - which SQLite
cannot order, since the composite is computed in Python - scores every matching
row, reading six columns and no bodies, then fetches bodies for the winners
alone. `search_filters.py` is now just the dispatcher that picks between them
(117 lines, down from 161).

**One semantics decision worth flagging.** With a query, a date sort now runs
over the FTS match set alone: no BM25 ranking and no semantic cohort. A date
asks something relevance cannot answer, and cohort membership is itself a
relevance judgement, so including it would leave the corpus defined by the very
axis the caller asked to sort *instead* of. Those results carry no `score`,
because there is no ranking behind them to report. Relevance sorts are
untouched.

`_CANDIDATE_MULTIPLIER` is gone from `search.py` - it existed only to
oversample this pool, and PR #55's fixed cohort had already made it redundant
for relevance sorts.

**Regression evidence:** `tests/test_sort_by_truncation.py` (8 tests). Reverted
the source with the tests in place: **7 of the 8 fail**, each because the row
that should have won is absent rather than mis-ranked. The eighth
(`test_score_sort_without_weights_falls_back_to_listing_order`) passes against
the old code too and says so in a comment - it pins a new fallback branch and is
not a regression guard.

**Recall relevance no longer depends on `limit` - PR #55, merged `1e84260`
(2026-08-21).** 606 tests green at merge, 9/9 CI.

`search(q, limit=k)` was not the first k of `search(q, limit=K)`. The semantic
cohort was sized `limit * 4` plus `limit // 2` entrants, so a memory's semantic
RANK - and therefore its relevance, and therefore the result order - moved with
the number of rows the caller asked for. A caller narrowing the request to be
precise got a different, worse answer.

Measured on the real brain across 5 queries x 2 namespaces: **8 of 10 pairs
unstable, 4 of them returning a different top-1 memory purely from the limit.
After the fix, 0 of 10**, with the full prefix invariant holding.

The cohort and entrant cap are now fixed constants in a new `semantic_pool.py`,
set to the geometry at the benchmarked depth (`bench/` issues one call at
limit=10, giving a 40-row pool and a 5-entrant cap). Verified: a limit=10 call
returns identical ids and identical scores before and after, so the recorded
real-brain benchmark still describes this code. Every other limit now behaves
the way the benchmarked one already did.

**A second defect surfaced while measuring the first.** Comparing old against
new at depth 10 showed 2 of 10 pairs differing - then 0 of 10 on a rerun of the
same comparison. The variance was the finding: RRF maps a swapped rank pair to
identical floats, so exact ties are routine, and the order among tied memories
came from `_fuse_ranks` iterating a `set`. The same query on the same data
returned tied memories in a different order from one process to the next. Ties
now break on id.

**On the benchmark:** `uv run python -m bench` reports `retrieval: bm25-only`
and is unchanged (MRR 1.000 on the fixture). That confirms no BM25 regression
and nothing more - the fixture bench runs without embeddings, so it is
structurally blind to a semantic-cohort change, the same way it was blind to
call depth. Do not read a green fixture run as evidence about this path.

**One column list for `memories` + a WAL-safe pre-migration backup - PR #54,
merged `fd5bcfa` (2026-08-21).** Two data-integrity defects, one PR. 589 tests
green at merge, 9/9 CI.

1. **The column list had drifted into four private copies.** `storage.py` and
   `context.py` carried `pinned`; `search_common.py` and `portability.py` did
   not. Nothing failed loudly, because a short list still parses and
   `Memory(**row)` still constructs - the field simply took its default. So
   every search path reported a confident `pinned=False` for genuinely pinned
   memories, and `memory_export` dropped the flag outright. Measured against the
   live brain: 7 pinned rows in `crow`, `0` surviving an export. Export/import
   is the documented backup path, so restoring a backup silently unpinned
   exactly the memories marked never-lose-these.

   Now declared once in `models.py` as `MEMORY_COLUMNS`, with
   `memory_columns_sql()` / `memory_placeholders_sql()` so an INSERT's VALUES
   clause is generated from the same tuple as its columns. `pinned` is restored
   on import, and an export written before the column existed still imports
   (absent means `0`, since `pinned` is `NOT NULL`).

2. **The pre-migration backup was not WAL-safe.** `_backup_before_migration`
   used `shutil.copy2`, which copies `memories.db` and leaves `memories.db-wal`
   behind. Under the real conditions the resulting backup did not even contain
   the `namespaces` table - the entire schema was still in the WAL. That file is
   the only safety net if a migration goes wrong. Now uses `conn.backup()`,
   which is WAL-aware and consistent under concurrent writers (two sessions
   sharing a brain is normal here).

   `.ai/standards/02-database.md` **already carried this rule**, written for the
   manual rehearsal workflow and never applied to the shipped code path. The
   standard now says so explicitly.

**Guard against the recurrence:** `tests/test_memory_columns.py` holds
`MEMORY_COLUMNS` against both `Memory`'s fields and the live SQLite schema, so a
migration that adds a column without teaching the readers fails CI. Verified by
deliberately removing `pinned` from the tuple: 4 tests go red, structural and
behavioural.

**Bootstrap `--force` data loss - PR #53, merged `2646666` (2026-08-21).** Three
defects in the `bootstrap` package, one PR. All three were live in released code
(v0.14.0 through v0.17.0, on PyPI); the fix reaches users when v0.18.0 ships.
581 tests green at merge, `ruff` + `black` clean, 9/9 CI.

1. **`_write_file` lost its backup net the moment the net first worked.** The
   `.bak` was written only when the target _lacked_ `gingugu-init:managed-file`,
   so the opening `--force` backed the file up and stamped the marker, and every
   `--force` after that saw its own marker and overwrote the file - the user's
   edits with it - silently. Proven by experiment: init a repo, edit a managed
   hook, `--force`, and the edit is gone with no `.bak` on disk. Whether a file
   is _ours_ says nothing about whether it has since been _customized_, so the
   backup now keys off content changing, not ownership. An unchanged file still
   writes no `.bak`, so re-running `init` does not litter.

2. **The `--client` rules-file path had no backup on any branch.** `--force`
   wrote the protocol template straight over `.windsurfrules` / `.cursorrules` /
   `.clinerules`. Strictly worse than (1): those files are hand-authored from
   line one and were never `init`'s to replace, and no test covered the path.
   Found while scoping the fix for (1), not previously recorded. Both write
   paths now go through `_write_file`, so there is one backup rule rather than
   two that can drift.

3. **Three strings advertised `gingugu init --global`,** a flag the parser
   rejects and `test_global_flag_is_not_a_thing` asserts must `SystemExit`. The
   worst was `_MANAGED_NOTE`, which is written _into_ the user's own
   `~/.claude/CLAUDE.md` - shipping a file that tells the reader to run a command
   that errors. Strings corrected (the flag was never added; the step is
   deliberately not opt-in) and a test now fails if any shipped surface names it
   again.

**Worth carrying beyond that PR:** `test_reforce_over_our_own_file_makes_no_backup`
asserted defect (1) _was correct_ and was green in CI the entire time the
behavior was destroying files. 575 passing tests were never evidence that path
was safe - the suite was holding the bug in place. The test is inverted, not
deleted. See `.ai/standards/01-code-and-testing.md`.

Both of these PRs fixed a **silent** defect that a green suite was compatible
with: one because a test asserted it, one because a short column list still
parses. Neither would have been caught by running more of the same tests.

## Shipped in v0.17.0 (2026-08-14)

Released to PyPI on tag `v0.17.0`. Carries two features: the `unverified` claim
state (#52) and the orphan-enumeration + edge-reversal work (#51), which merged
after v0.16.0 had already been cut and so waited for this release.

- **The `unverified` claim state (#52, squash `b2cc479`).** Closes the last
  product gap found by running step 3: the claims heuristic never fired on a
  ref whose prose asserted no state, so a memory reading `PR #1: <url>` under a
  "Deliverables" list produced zero claims and read as in-flight to a human
  forever.

  **The fix the corpus ruled out.** The obvious move — treat a state-less ref
  as `open` — was measured first and rejected. Over 1161 memories, 225 ref
  *mentions* (185 distinct claim rows) are named with no asserted state against
  223 real claims, and they overwhelmingly narrate finished work: *"Fixed in
  PR #873"*, *"PR #121 deployed successfully"*. Defaulting them to open would
  more than double the backlog with history, which is precisely the failure
  `claims.py` already refuses in its own docstring: a missed claim is silent,
  a wrong one teaches the reader to ignore claims entirely.

  So a state-less ref gets a third state, `unverified`, asserting only *"this
  memory names a ref and never says what became of it"*. It is excluded from
  `claims.open`, from `open_actionable`, from `claims.sample`, and from
  contradiction detection, and is read through `memory_search(claims=
  "unverified")`. A browsable index, not a queue.

  **Two sub-calls.** `resolve_claims="all"` stays open-only — sweeping an
  unverified ref under "all" would record that the caller verified something
  they never looked at; naming the ref explicitly still resolves it, a path
  that already worked unchanged. And `unverified` stays out of `sample`,
  because listing it beside open claims would present history as work.

  **No DDL.** `memory_claims.state` is plain TEXT with no CHECK constraint, so
  migration 009 is a pure `claim_rederive` pass — the mirror image of 007,
  which only ever removed claims where this only ever adds them, making
  `_prune` a no-op. Verified against a copy of the live brain: `open` 0 → 0,
  `resolved` 188 → 188, 43 existing resolutions preserved, 185 unverified rows
  gained. 575 tests passing (+14). Ruff + black clean. Tool surface stays 18.

- **Orphan enumeration + edge reversal (#51, squash `e689200`).** Merged
  2026-08-14, one release behind the work: it landed after v0.16.0 was cut, so
  it ships here. Recorded as in flight for three sessions after the fact, which
  is the doc-lag this entry closes. Both halves closed gaps found by *running*
  the 3A sweep below, not by a test.

  - **Orphan enumeration.** Third instance of the invisible-backlog pattern,
    after the `related_to` mix (fixed by `memory_edges`, #49) and the claims
    backlog (#47). `memory_stats.graph` reported an orphan count and nothing
    could name a single one, so working the backlog meant raw SQL against the
    live brain. New `graph.orphan_sample` (confidence → access count → recency,
    namespace-stamped, raised by the existing `review_limit`) plus
    `memory_search(orphans=True)` for the same set with full bodies. One shared
    `graph_stats.orphan_filter()` predicate behind both, on the `claim_filter()`
    precedent.

    **Design note:** deprecated orphans sink to the bottom of the sample rather
    than being filtered out. That deliberately avoids the `open` vs
    `open_actionable` two-number problem the claims work needed — one
    population serves the count and the list, so no gap needs explaining.

  - **Edge reversal.** `memory_unrelate(reverse=True)` swaps an edge's
    endpoints on the existing row, preserving id / `created_at` / metadata like
    a retype, and combines with `new_relation_type` in one write. The 3A sweep
    hit ~11 edges that were correctly connected but backwards, several also
    mistyped; each cost a delete plus a re-`memory_relate`, which discards the
    provenance the repair path exists to protect.

  - **Two forced splits.** Both target files crossed 300 lines as a direct
    result: `relations.py` (351) → `relation_repair.py` (repair ops, mixed into
    `RelationManager`), and `handlers/relations.py` (332) →
    `handlers/relation_ops.py` (batch parse + per-edge dispatch). Conceptual
    seams, not arbitrary cuts; public API unchanged, tool surface stays at 18.

  561 tests passing (+29: 13 reverse cases in `test_edge_repair.py`, 7 sample
  cases in `test_graph_stats.py`, and a new `tests/test_orphan_enumeration.py`
  mirroring `test_claim_enumeration.py`). Ruff + black clean. No schema change,
  no migration, every new parameter defaults off.

  **Feeds 3B** under *Blocked / Pending*: the whole argument for building this
  before the content read was that orphan enumeration is how 3B gets
  prioritized.

- **Memory cleanup 3A: the `crow` structure pass — COMPLETE (2026-08-13).**
  Recorded here two sessions late; the work touched only the memory store, not
  this repo, which is exactly why it kept missing the doc pass.

  All 394 `crow` `related_to` edges were read and judged individually across
  nine rounds. `high_signal_ratio` **0.304 → 0.832**; `related_to` 394 → 80;
  edges 566 → 475; `over_spread_cap` 95 → 49. It was the first real use of
  `memory_unrelate`, on the exact edge it was built for.

  **Orphans rose 38 → 44 and were deliberately not papered over** — deleting a
  pure-topic-adjacency edge is the honest outcome even when it strands a
  memory, and inventing a replacement edge to keep the metric flat would be the
  precise failure the relation-discipline pass exists to prevent. That is the
  backlog the orphan enumeration above now makes workable.

  **Standing decision amended at round 1:** per-edge deletion of pure topic
  adjacency is approved. The no-bulk-prune decision under *Blocked / Pending*
  stands unchanged — it forbids criteria-driven sweeps, not judged deletions.

## Shipped in v0.16.0 (2026-08-13)

Released to PyPI on tag `v0.16.0`. Companion site update rides in
gingugu.com#3 (tool grid 16 -> 18, plus an `[edge_repair]` feature line),
merged after this release so the site never advertises a tool the published
package does not carry.

- **Edge repair: `memory_unrelate` + `memory_edges` (#49, squash `7b4f367`)** —
  closes the gap that blocked the 3A structure pass. The relation surface was
  create-only: nothing removed or relabelled an edge, so a wrong one was
  permanent for the life of both memories, and since spreading activation
  visits at most 3 neighbours per seed without weighting by type, it kept
  competing for a slot against a right one forever. Precision demanded, errors
  unfixable, cost paid on every recall. Two instances hit in two days while
  writing edges by the very guidance that demands the precision.

  - `memory_unrelate` — retype in place (UPDATE, so id / `created_at` /
    metadata survive) or delete. Retyping onto an existing type collapses the
    pair and reports `merged`, not `retyped`. Batches of up to 100 reviewed
    ops, validated whole before any write; `dry_run` previews.
  - `memory_edges` — the discovery half. `memory_stats.graph` reported *that* a
    graph was mostly `related_to` and nothing could say *which* edges those
    were, so repair meant hand-written SQL against the live brain. Same shape
    as the claims gap (#47): a metric with no enumeration behind it.
  - `relations.py` gains `retype_relation`, `delete_edges`, `list_edges`. The
    long-dead `delete_relation` (tested since it was written, never called by
    anything) finally has a caller.
  - `handlers/relations.py` was carrying `memory_consolidate`; it moved to a new
    `handlers/consolidate.py` to keep both under the 300-line limit. No
    tool-surface change from the split — same tool, same name.
  - **Deliberately not built:** a criteria-driven bulk retype. The point of
    retyping is that each edge deserves a different type based on what it
    records; a blanket relabel would manufacture directional claims that were
    never true, and a false `caused_by` retrieves worse than an honest
    `related_to`. Batching saves round-trips, not judgment.
  - `edges` is typed `list[dict]`, not a JSON string: FastMCP pre-parses
    JSON-looking strings before pydantic validation, so a `str`-annotated
    param can never receive a JSON array.

- **Comparison content retired from the public surface (#48, squash
  `23e254e`)** — the README's `How It Compares` section and its
  TOC entry are gone, and the matching `cat comparison.txt` block came out of
  gingugu.com in the same pass (with its now-orphaned `.cmp-note` CSS).

  The section had already shed its capability matrix on 2026-07-07; what remained
  was a fair, hedged paragraph naming four other projects. Fairness was never
  the problem. Naming them at all made the page partly about them, and it
  committed the docs to tracking someone else's roadmap to stay accurate.
  Positioning is now stated in absolute terms only.

  Docs-only, no `src/` change. Two things left deliberately in place: the
  CHANGELOG's historical entries about the old matrix (shipped history is a
  record, not marketing copy), and the FAQ entry on editor built-ins (it exists
  to explain what `gingugu init` gives you, not to rank a competitor).

- **Claims enumeration (#47, squash `5b0a304`)** — closes a product gap
  found by dogfooding, not by a test: `memory_stats.claims.sample` reported a
  count of open claims and then listed only the _contradicted_ subset, so the
  2026-08-13 cleanup sweep could see "15 open" and had to query SQLite by hand
  to learn which fifteen. A count without an enumeration is a dead end wearing
  a metric's clothes.

  - `claims.sample` now enumerates every open claim, contradicted first, each
    row tagged `contradicted`. `review_limit` raises the cap (max 100) as before.
  - New `claims.open_actionable` — open claims excluding those on deprecated
    memories, which is what `sample` lists. Without it, `open` vs `len(sample)`
    reads as missing rows.
  - New `memory_search(claims="open"|"contradicted")` — the backlog with full
    bodies, composing with `query`, `type`, `namespace`, `tags`, `sort_by`.
  - New `claim_queries.py` holds the read side (backlog query + the shared
    `claim_filter()` predicate). One definition serving the stats block and the
    search filter; also returns `claim_sync.py` (314 lines) under the limit.
  - **Deliberately unchanged:** contradiction detection stays namespace-scoped.
    Bare refs key off the namespace's default repo, so cross-namespace matching
    would pair two different repos' `PR #12`. A real cross-namespace
    contradiction (api-gateway vs metrics-engine, seen during the sweep) stays
    invisible — accepted: a missed one is silent, a fabricated one teaches the
    reader to ignore the metric.

  499 tests passing (13 new in `tests/test_claim_enumeration.py`), ruff + black
  clean.

## Shipped in v0.15.0 (2026-08-13)

Landed on `main` as #45 (squash `b52a095`), released to PyPI on tag `v0.15.0`.
Companion site update shipped as gingugu.com#2 (mobile boot-log fix + content
drift refresh - the site had been advertising a `decay engine` retired in
v0.2.0).

- **Pinned tier + relation-graph metrics.**
  Answers an external review of gingugu that was triaged against the live store
  on 2026-08-13; 4 of its 5 claims held.

  - **Pinned memories** (schema v8, `memories.pinned` + partial index). Ranking
    answers "what is most relevant to this task?" and cannot answer "what must
    never be missing?" — so a governing rule competed for a context slot against
    topical trivia on the same axis. `memory_update(pinned=True)` removes a
    memory from that contest. Pins are **additive to `limit`** (a tier that
    truncates under contention recreates the failure it fixes); bounded by
    `PINNED_HARD_CAP = 20` per namespace, enforced at the write path.
  - **`graph` block in `memory_stats`** (new `graph_stats.py`). Edge count,
    degree, type mix, orphans, and memories stranded past `SPREAD_PER_SEED`.
    Read-only aggregates, no schema change.
  - **Dormancy lifecycle tests.** The 90-day threshold means the wake path had
    never run in production; `tests/test_dormancy_lifecycle.py` forces the
    clock and verifies it end-to-end. **Result: it works** — unproven, not
    broken. Also pins the load-bearing behaviour that a `memory_context` load
    refreshes the dormancy clock, so routinely surfaced memories never go
    dormant and dormancy only ever reaches the tail.
  - **README:** leads with the shipped session protocol, publishes the measured
    retrieval numbers (MRR 0.828 / recall@1 0.611 / recall@5 0.983), and adds an
    **Upgrading** section including the multi-surface install drift gotcha.

  486 tests passing, ruff + black clean.

  **Feeds the two open watch items below.** The `graph` block now measures the
  `related_to` dominance that the blind-spreading-activation item is about:
  measured 2026-08-13 on the live brain, `high_signal_ratio` is **0.392**
  globally (954 of 1,570 edges are `related_to`), **124 orphans** (10.8%), and
  **339 memories carry more edges than `SPREAD_PER_SEED` will ever visit**. That
  last number is the size of the prize for type-weighting the sort.

## Blocked / Pending

- **Retrieval ranking: superseded RESUME notes can outrank current ones —
  WATCH ITEM, do not build, do not bench yet.** The freshness term is inert at
  the timescale resume notes turn over: with `MEMORY_DECAY_LAMBDA = 0.01/day`
  the half-life is ~69 days, so the weighted freshness swing across a whole
  week is **0.0044** against a 0.45 relevance term. The scorer cannot separate
  "written yesterday" from "written last week".

  Observed once, in a session transcript, then **not reproducible** — the
  captured queries were display-truncated and re-running them ranked the
  current note first. An earlier diagnosis blaming `access_count` was wrong and
  has been corrected: it is log-saturated and weighted 0.10, worth at most
  0.078, against an observed 0.278 gap.

  Deliberately parked. `age` (below) does not change ranking, but it makes a
  ranking mistake _visible_ — which is the precondition for benching one
  honestly. Tuning λ against a failure that cannot be replayed is the exact
  error the 2026-07-31 measured-and-rejected result exists to prevent.
  Re-open on a replayable case; capture the verbatim query, the ranked list
  with scores and ages, and the ids. If picked up: bench demoting the targets
  of a `supersedes` relation _before_ touching λ, which is global and would
  flatten `pattern`/`preference` memories that should stay flat.

- **Roll the new startup contract out to installed repos.** The template fix
  below only reaches a repo when `gingugu init --force` runs there. Seven repos
  carry the hook; two other repos are also still on a pre-v0.11.1
  `stop.py`.

- ~~**Spreading activation is blind to `relation_type`.**~~ **BUILT, shipped in
  v0.18.0** (2026-08-27, 13th sail). `dampened_neighbour_ids` now
  weights by `models.RELATION_WEIGHT` within a confidence tier. The
  no-bulk-prune decision stands and was never revisited: the sort fix made the
  `related_to` edges stop winning slots, so nothing needed deleting.

  **The gate recorded here was not satisfiable and had to be built first.** It
  said to run the fixture floor plus a real-brain pass and compare to the hybrid
  baselines. But `bench/runner.py` calls `search()` directly — its own docstring
  said "no spreading activation" — and `dampened_neighbour_ids` is reachable
  only from `handlers/helpers.py`. Both arms would have printed identical
  numbers and read as a pass. `bench --spread` and a `relations` block in the
  fixture dataset close that hole. **Lesson for the next ranking item on this
  list: before running a gate a previous session wrote, confirm the harness
  actually executes the function being changed.** A gate is not
  self-validating.

- **`gingugu ui --host` exposes an unauthenticated full-DB export.** Found
  2026-08-03. **Fixed on `feature/ui-api` (unreleased):** `--host` refuses a
  non-loopback address, every request needs a loopback `Host`, and `/api/export`
  is local-only and slated for removal.

- **Memory cleanup 3B: content read of the untouched namespaces.** The last
  item in the cleanup arc, and the only one not started. ~540 memories across
  12 namespaces were verified green **by instrument** during steps 1 and 2 and
  never actually read; 3A read every `crow` edge but only memory *titles*, so
  crow's bodies are unread too. Best leads: `oncall-notes` (59 memories,
  worst connectivity in the store, and runbook detail rots silently) and
  `base-images` (both memories still `inferred`). Prioritize with the new
  orphan enumeration — that was the argument for building it first.

- **Over the 300-line rule:** `storage.py` (495), `database.py` (485),
  `handlers/helpers.py` (393). `relations.py` (223) and
  `handlers/relations.py` (224) are off this list as of the orphan/reverse
  work, split into `relation_repair.py` (158) and `handlers/relation_ops.py`
  (125) — splits the feature forced, along seams it wanted anyway. `search.py`
  is now 267 and off this list (the
  engine/`search_common`/`search_filters` split); `claim_sync.py` is 254 and
  off it too, split by the claims-enumeration work into a write path
  (`claim_sync.py`) and a read path (`claim_queries.py`, 125) — a split the
  feature wanted anyway, since both consumers needed the same predicate.

  The pinned-tier work added to three of these rather than fixing them:
  `database.py` +31 (migration 008 and its rationale), `storage.py` +21
  (`count_pinned`, the `pinned` update path), `handlers/helpers.py` +38
  (`_check_pin_budget`, extracted from `handlers/memory.py` specifically to keep
  _that_ file under 300). Splitting them is a separate refactor and was
  deliberately not bundled into a feature change — same call as the
  relation-discipline pass.

  `handlers/helpers.py` went 339 → 355 in the relation-discipline pass: the
  rationale comment on `_RELATION_MIN_SCORE` explains _why_ a similarity-only
  edge is a net loss, which is precisely the knowledge whose absence caused the
  original defect. Splitting the module is a separate refactor and was
  deliberately not bundled into a guidance change. Note the count was already
  stale here (recorded 327, actually 339 at that time).

## Shipped in v0.14.0 (2026-08-13)

Landed on `main` as #39 and #42. PRs #40 and #41 were merged into their
parent branches rather than `main` - see the recovery note at the end of this
section.

- **Relation discipline: quality over volume** (branch `docs/relate-discipline`).
  Reverses every guidance surface that drove relation-writing toward edge count.
  Ranks directional types first (`supersedes`, `contradicts`, `caused_by`,
  `parent_of`/`child_of`); demotes `related_to` to an explicit fallback.

  Touches the `memory_relate` tool description, the `suggested_relations`
  framing on `memory_store`/`memory_update`, `AGENTS.md`, `CLAUDE.md`, this
  repo's `.claude/` copies, and the three `gingugu init` templates. 13 new tests
  in `tests/test_relate_discipline.py` (mutation-verified: they fail when the
  volume vocabulary is reintroduced). No storage, schema, scoring, or response
  shape change.

  **Evidence:** measured on the live 909-memory brain, 69% of 1369 edges were
  `related_to` — a type hybrid search already derives for free. The old
  `AGENTS.md` literally said "most common — use liberally" and "build edges
  aggressively", with a rule of thumb measured in edge count.

  **First step of a 4-item sequence** (order deliberate — eliminate before
  batching, so the batch API gets designed against honest usage numbers):
  1. ← _this_ — stop writing low-value edges
  2. batch `memory_relate` (array of edges, one transaction, return counts not
     echoes; prior art: `portability.py` bulk insert + `relations_imported`)
  3. type-weighted spreading activation (see Blocked / Pending — needs bench
     evidence)
  4. `memory_store` accepts `relations` inline; then a compound session-end tool

- **`gingugu init` now manages the user-level rules file** (branch
  `feature/init-global`, stacked on `docs/relate-discipline`). New
  `bootstrap/global_rules.py` installs and refreshes the memory protocol inside a
  marked block in `~/.claude/CLAUDE.md`.

  **Why:** bootstrap previously only ever wrote under a target _repo_, so the
  user-level file — loaded in **every** session, including directories with no
  project protocol installed — was hand-maintained with no tooling behind it.
  That is exactly why it drifted: it was still saying "build edges aggressively"
  after the repo templates had moved on. Raised as a parking-lot item during the
  relation-discipline work and built the same session.

  **Design, deliberately not a whole-file write.** `init_rules_file` overwrites
  gated on `--force`, which is fine for a file `init` created and owns. The
  user-level file is hand-authored and carries identity/workflow rules unrelated
  to memory, so it gets a marked-section merge instead:
  - missing file → create
  - existing prose, no markers → **append below it**, every prior byte preserved
  - managed block present → replace **only between the markers** (prose before
    and after survives); byte-identical result is a no-op
  - unmanaged memory protocol present → **write nothing**, warn, and explain how
    to opt in (wrap it in the markers). **No flag overrides this**
  - `.bak` only on the refresh path, since appending risks nothing

  **`--force` is deliberately not forwarded to the global step, and this was
  learned the hard way mid-session.** A real `uv run --directory ~/GIT/gingugu
  gingugu init --force` aimed at a repo's hooks appended a duplicate protocol to
  a hand-authored `~/.claude/CLAUDE.md` — the exact outcome the guard existed to
  prevent, delivered by one flag authorizing two decisions of very different
  size. `merge_block` now takes no `force` parameter at all, so the bypass is
  unreachable rather than merely discouraged; a test asserts passing one raises
  `TypeError`, and an end-to-end test asserts `init --force` overwrites repo
  files while leaving a hand-written global file byte-identical.

  **Same run exposed a second footgun:** `--path` defaults to the process's cwd,
  and `uv run --directory X` _moves_ that cwd, so the command bootstrapped the
  gingugu repo instead of the directory it was typed in — `--force`-overwriting
  this repo's own customized hooks (recovered from git). `init` now prints the
  resolved `target` as its first output line. Also fixed: `theme._style_line`
  had no prefix match for the new `appended`/`refreshed` statuses, so they
  rendered without an `[ OK ]` marker.

  **No `--global` flag.** The step is part of the Claude Code bootstrap, like the
  hooks and the `settings.json` merge; making it opt-in would imply the protocol
  is optional. Non-Claude `--client` paths never touch it (their user-level rules
  location is not something this tool should guess at).

  **Hazard closed:** an autouse `sandboxed_global_rules` fixture in
  `tests/conftest.py` redirects the path for the whole suite. Without it every
  test calling `bootstrap.main()` would append to the home directory of whoever
  ran `pytest`. Verified: the real file's checksum is unchanged after a full run.

  19 tests in `tests/test_global_rules.py`.

- **Bootstrap safety fixes found by that same accident** (same branch, separate
  commit). Both are pre-existing bugs in shipped code, not new-feature fallout:

  1. **`--force` destroyed a customized hook with no backup.**
     `_TEMPLATE_SIGNATURE` was the bare word `gingugu`, which every
     gingugu-aware hook contains (the MCP tool names are `mcp__gingugu__*`), so
     `_write_file` classified a heavily customized local `stop.py` as ours and
     overwrote it without a `.bak`. Only a clean git tree saved this repo. Every
     shipped file now carries a `gingugu-init:managed-file` marker.
  2. **The foreign-flag warning was a false positive.** `foreign_flags`
     compared a wired command against a hardcoded list of our template's flags,
     so this repo — whose own `stop.py` genuinely declares `--chat`/`--notify` —
     was told its wiring "was written for a different script". It now reads
     `add_argument` declarations from the script on disk (`declared_flags`),
     falling back to the hardcoded set only when unreadable. It still fires on
     genuinely orphaned flags, which matters because `parse_known_args` means
     those are silently ignored at runtime rather than erroring.

- **The shipped protocol template was enriched from a real hand-tuned global
  file** (user's explicit go-ahead). Added: the credential vault
  (`credential_list` before ever asking for a secret), `memory_forget` for wrong
  information, namespace creation when a repo has none, and a concrete list of
  save triggers instead of a bare "save often". Machine-specific names and
  examples deliberately not carried over.

  446 tests pass, ruff + black clean.

- **`age` reports maintenance, and the freshness anchor stops discarding edits**
  (branch `fix/age-freshness-anchor`, stacked on `feature/init-global`). Found
  by soak-testing the three commits above and watching the session-start payload:
  a memory substantially rewritten ~20 minutes earlier surfaced as
  `"age": "7 weeks ago"`.

  Three nested defects, shipped together because #1 alone would make `age`
  _look_ right while ranking stayed wrong:

  1. **Display.** `age` came off raw `created_at`, ignoring
     `decay.reference_timestamp` — the anchor the scorer, the spread-neighbour
     sort and staleness all already used. `age` was the only consumer that
     disagreed with the other three. Now anchored, and elaborated to
     `"7 weeks ago (updated just now)"` where the two differ (~4 tokens, only on
     maintained memories — "durable AND current" beats either half alone).
  2. **Ranking.** `reference_timestamp` was documented as
     `COALESCE(last_confirmed, updated_at, created_at)`, and COALESCE takes the
     first non-null, not the max. A content edit made after the last
     confirmation was discarded. Now a `MAX` in Python and in both SQL call
     sites (`relations.py`, `stats.py`); only `last_confirmed` needs a null
     guard, the other two columns are `NOT NULL`.
  3. **Root cause.** `storage.update` bumped `last_confirmed` only when
     `confidence=VERIFIED` was passed explicitly, so ordinary content
     maintenance never registered as a confirmation. Now a title/content change
     confirms, reusing the "did the matching surface move?" test already in the
     module. Retypes, tag edits and metadata writes deliberately do not.

  **Accepted caveat, surfaced before building:** confirming on rewrite also
  suppresses `review_hints` and `suggests_deprecation`, so a one-word typo fix
  resets the staleness clock. Correct when you genuinely restated the claim,
  not free.

  **Bench gate cleared** (#2 and #3 touch ranking, per
  `.ai/standards/01-code-and-testing.md`): fixture floor 1.000 MRR, and a real-
  brain A/B on the same DB — before vs after — came back **identical on every
  metric and every per-question score**, tokens −0.2%. Note the stored
  `bench/local/*.json` baselines are no longer valid reference points on their
  own: the live brain has grown ~9 days since they were captured, which alone
  moves recall@5 and token counts. A/B on one DB is the only honest comparison.

  456 tests pass (10 new), ruff + black clean.

- **Recovery: #40 and #41 never reached `main`.** The three PRs were a stack,
  merged bottom-up but without retargeting the children to `main` first, so
  only #39 landed there. `main` was left missing 29 files / +1199 lines. A
  plain merge produced four phantom conflicts - artifacts of #39 being
  *squash*-merged, so identical content carried different SHAs. Rebasing
  `--onto origin/main` past the squashed commit resolved it with zero
  conflicts and a byte-identical tree, landed as #42.

  **Rule for the next stack:** merging bottom-up is necessary but not
  sufficient - retarget each child to `main` (`gh pr edit <child> --base
  main`) *before* merging its parent, and verify with `git log --oneline
  origin/main..origin/<branch>` before deleting anything. "Merged" says
  nothing about *which* branch it merged into.

## Shipped in v0.13.0 (2026-08-04)

- **`age` derived into every memory payload** — `decay.relative_age()` returns
  a human-readable interval (`"2 days ago"`) computed at serialization from
  `created_at`, wired into both `_memory_summary` and `_compact_summary`.

  The session protocol mandates `compact=true` at session start, and compact
  drops all timestamps by design — so at the one moment temporal context
  matters most, reading the RESUME memory, the agent could not tell last
  night's note from June's. Raw ISO timestamps already ship in full mode and
  still get misread, because the arithmetic is done unreliably or skipped;
  deriving the interval removes it. ~4 tokens per memory.

  **Never persisted.** Same lifecycle as `score` and
  `credentials.expiry_status`. A stored `"6 days ago"` rots the moment the
  world moves — the bug class `memory_claims` and `review_hints` exist to
  catch. Two tests pin the contract: the same instant must read `"1 day ago"`
  then `"1 week ago"` as `now` advances, and `age` must never appear in a
  `memory_export` payload.

  Placed in `decay.py`, not `helpers.py`, because the latter is already 327
  lines and over the rule.

  Verified live after an MCP restart: the first compact context load carried
  `age` on every memory and immediately flagged one titled "PR #12 open" as
  three weeks old. It also disambiguated two same-day RESUME notes whose titles
  mislead — "3rd sail" (10 hours) is _newer_ than "end of day" (21 hours).

- **Startup contract no longer asks the agent to infer the workspace** — the
  contract said "Append any other workspace repos to the list", but a
  SessionStart hook receives exactly one directory. Verified against 57 logged
  payloads: the key set is `cwd`, `hook_event_name`, `session_id`, `source`,
  `transcript_path`. No workspace roster exists in it.

  The agent reached for the only workspace-shaped list in its context,
  "Additional working directories" — a permission allowlist — and loaded five
  namespaces at startup instead of two. Two of those paths were subdirectories
  of one repo, one was `~/.claude`, one was `/tmp`.

  Now states a floor and a rule: `crow` + the `cwd` repo always, other
  namespaces only on demand. A config file or env var listing sibling
  namespaces was considered and **rejected** — a hand-maintained list is the
  same guess written somewhere worse.

## Shipped in v0.12.0 (2026-08-01)

- **Compact write-time hints (PR #35, merged `a8439e4`)** — a payload
  bug, found by reading a `/sink-the-ship` transcript. `memory_store`'s
  `similar_memories` / `suggested_relations` and `memory_update`'s
  `suggested_relations` returned each candidate's **full body**, so one store
  could attach six complete memories to its response. Measured on the live
  821-memory corpus (median body 1,891 chars): ~11,300 characters, ~2,800
  tokens, charged to the caller on every write — routinely more than the
  memory being saved, and never asked for.

  `_compact_summary` already existed for `compact` reads; both hint paths in
  `handlers/helpers.py` simply called `_memory_summary` instead. Hints are now
  always compact, with no flag to inflate them — a hint is a pointer, and
  `memory_recall` fetches the body when a candidate matters. ~89% smaller. The
  `memory` object in the same response still returns in full; only the
  unsolicited extras were trimmed.

  398 tests (+5), ruff + black clean. The new tests were verified to bite by
  reverting the two call sites (4 of 5 fail). Relation-hint coverage is unit
  level with mocked scores, matching `test_suggest_relations.py` — real hybrid
  scores aren't deterministic enough to pin a positive hit at the tool surface.

- **CI hang guards + offline test suite (PR #36, merged `a8e1bea`)** — found
  when one matrix cell (ubuntu-latest / 3.12) sat in `Pytest` for 10+ minutes
  on PR #35 while the other eight finished in 25s–1m23s. Same code, same
  command; 3.12 passed on macOS and Windows, so it was never version-specific.

  Root cause: `embeddings_enabled` defaults to **True** and the fastembed
  backend lazy-loads an ~80MB ONNX model from HuggingFace on first encode
  (`embeddings.py:117-120`), with **no timeout at any layer** — not the
  download, not the pytest step, not the job. `tests/conftest.py` said nothing
  about embeddings, so ~35 test files were doing a live network fetch on a cold
  CI cache. One stalled fetch would have run to GitHub's 6-hour default.

  Three guards, defence in depth:
  1. `offline_embeddings` autouse fixture in `conftest.py`, sibling to the
     existing `fake_keyring`. No test _wanted_ the real model — `test_embeddings`
     says real loads aren't exercised, `test_true_hybrid` injects its own
     deterministic embedder, and four files had already been patching this env
     var one at a time. Now it's the default.
  2. `timeout = 60` via `pytest-timeout` (new dev dep, 2.4.0 verified on PyPI) —
     a hung test fails as a test. Proven to abort a real hang.
  3. `timeout-minutes: 15` on the CI job as the outer guard.

  Suite: 393 pass in **2.53s, down from 6.58s** — the real model was being
  loaded and cost 60% of runtime while nothing asserted on it.

## Shipped in earlier releases

- **Hook arg robustness + `default_repo` actually applying (v0.11.1)** — three
  shipped defects.

  1. **`Stop` hook crashed on foreign flags.** `parse_args()` makes argparse
     `sys.exit(2)` on anything unrecognized. That is a `SystemExit`, a
     `BaseException`, so the script's own `except Exception` never caught it —
     the try/except looked like protection and was not. Claude Code reads the
     non-zero exit as a blocked stop, so every session in an affected repo
     broke. Repos whose `settings.json` was written by other tooling append
     their own flags to the `Stop` hook routinely. Fixed with
     `parse_known_args()`, in the shipped template **and** this repo's own
     `.claude/hooks/stop.py`. Reproduced at exit code 2 before the fix.
  2. **`init` called incompatible wiring "already wired".** `_has_command`
     matched the bare filename `stop.py`, so a command pointing at another
     tool's same-named script counted as configured. Now inspects the flags in
     that command against the ones our script accepts and warns instead.
  3. **`init --force` silently clobbered a foreign `stop.py`.** Now backs it up
     to `stop.py.bak` and warns that the `settings.json` command may also need
     updating.

  Plus the 0.11.0 miss: **`default_repo` was inert.** Setting it changed the
  column and nothing else, and no supported path existed to apply it —
  `claim_rederive` was migration-side only, and `storage.update` re-syncs
  claims only when the prose actually changed. `memory_namespaces` update now
  re-derives that namespace's claims when the value changes, preserving
  resolution. `claim_rederive.rederive_claims` gained a `namespace_id` filter.

  393 tests, ruff + black clean.

- **Claim-extraction precision (v0.11.0)** —
  two defects that shipped in v0.10.0, both found by dogfooding and both
  measured against the live 785-memory corpus before a line was written.

  1. **Refs inside `[[wiki-links]]` were read as assertions.** A link to a
     memory titled `PR #10 open: …` is a citation, not a claim. 11 wrong
     claims, **8 of them in `api-gateway`** — a namespace whose default
     repo was perfectly correct, so the existing namespace-containment
     guarantee never covered this one. Worst case: a memory titled
     `RESOLVED: internal gateway crashloop` asserting `#155 open`.
     All 11 drops were hand-checked against their source text; none were
     legitimate. When a claim's only state evidence sits inside a link, the
     linked memory already holds that claim, correctly keyed.
  2. **Every namespace was assumed to be a repo.** Bare refs in `crow` keyed to
     `crow#N`, a repo that cannot exist — 20 claims, all inert (contradiction
     detection is namespace-scoped, so they could only collide with each
     other). Fixed with `namespaces.default_repo`: unset falls back to the
     namespace name, a slug overrides, `""` means "not a repo".
     The `path` column was evaluated and **rejected** as a discriminator: 13 of
     17 namespaces have it NULL, including `gingugu` itself.

  **Migration 007** adds the column, seeds `crow`/`default`, and re-derives all
  claims. It goes through the new `claim_rederive.py` rather than
  `claim_sync.sync_claims` **because the latter drops `resolved_*` by design** —
  correct when prose changed, catastrophic here, where the prose is untouched
  and discarding resolutions would destroy unrecoverable manual reconciliation.
  **Rehearsed on a WAL-correct copy of the live brain**: 158 → 130 claims in
  ~200ms, 786 memories intact, re-run prunes 0. The single resolution lost is
  `crow#32`, a phantom row being deleted outright.
  386 tests, ruff + black clean.

  **Post-upgrade note:** namespaces that are not repos need declaring by hand —
  `bspeagle` still carries 2 mis-keyed claims because migration 007 seeds only
  gingugu's own conventions (`crow`, `default`), not user namespaces.

---

## Archive: the pre-v0.13.0 status document

Everything below this line is the earlier status document, kept for its record
of releases up to v0.12.0 and the reasoning behind them. **It is history, not
state.** Its "In Progress" and "Next Up" entries were current in July 2026 and
have not been maintained since - read the live board above for what is actually
open. Preserved verbatim rather than pruned, because several entries carry
measurements and blast-radius notes that are not recorded anywhere else.

### Shipped / Working

- **Reconciliation backlog cleared (2026-07-30)** — the 10 claims that
  materialized when migration 006 ran against the live brain were resolved with
  `memory_update(resolve_claims=…)`, prose byte-identical: `api-gateway`
  #151/#166/#168, `gingugu` #11/#12(×2)/#13/#16/#20, `gingugu.com#1`. Open
  claims 30 → 20, contradicted 12 → 2. Every PR was verified merged with `gh`
  first — and three were nearly resolved against the **wrong repo**, since
  `example-org/platform-infra` also has merged PRs
  #151/#166/#168 for entirely different work. The namespace name is not the
  repo slug; check the PR title matches the memory.

- **Migration 006: claims-backfill repair (2026-07-30)** — the v0.10.0 backfill
  could never reach the dogfooding brain. Migration 005 originally only created
  `memory_claims`; the backfill landed a few commits later (6285739), but the
  live DB had already been stamped v5 on 2026-07-29 by the unmerged feature
  branch running against it. `migrate()` selects pending work with
  `current < target`, so 005 was permanently unreachable there and the table
  stayed empty — verified on the live file: `user_version` 5, 0 claim rows,
  776 memories. Migration 006 re-runs the backfill; it adds no schema.
  **Blast radius was one machine**: PyPI 0.10.0 shipped _with_ the backfill, so
  every real v4 → v5 upgrade populated correctly. This was self-inflicted by
  dogfooding branch code against the real brain.
  **Verified by rehearsal on a copy of the live DB**: 0 → 151 claims in 190ms
  (30 open / 121 resolved / 12 contradicted), re-run 0.0ms, 777 memories intact
  — matching the 30 / 118 / 12 predicted from copies before release.
  **Design note:** unconditional, not guarded on an empty table. A stranded DB
  that has since stored one memory with a ref is no longer empty, and an
  emptiness guard would skip it for good. Idempotence comes from
  `INSERT OR IGNORE` against `UNIQUE (memory_id, kind, ref)`, which also
  preserves any `resolved_*` state the user had already reconciled.
  **Standard written** into `.ai/standards/02-database.md`: a shipped migration
  can never be fixed in place, and dev instances must never point at a live DB.

- **State claims + write-time contradiction detection (v0.10.0, 2026-07-30)** —
  the structural answer to memories going stale. A memory that said "PR #10 open"
  was correct when written, so its prose is history; claims are extracted into
  `memory_claims` (schema v5) and resolution is recorded beside them instead.
  `memory_store`/`memory_update` return `contradicted_memories` at write time;
  `memory_stats` carries a `claims` backlog; `memory_update(resolve_claims=…)`
  reconciles with the body left byte-identical. No new MCP tool — the loop reuses
  the v0.8.0 fetch-by-ids sweep.
  **Origin:** the user rejected a plan to hand-edit 16 memories with
  `=== STATUS ===` banners as "a manual half ass workaround to make the header
  look a certain way." He was right — the corpus had 160 distinct banner styles
  across 37 memories precisely because the primitive was missing.
  **Measured before building:** an extractor prototype was scored against the
  live 764-memory corpus first. 10 of the stale PR claims already had their
  resolution sitting in the brain, written later and never linked — one pair on
  the same day. Live backlog: 30 open / 118 resolved / 12 contradicted.
  **Method note:** four bugs were caught by tests or re-measurement rather than
  shipped — a quote scanner that aligned on the wrong parity (matching the
  `", "` separators between quoted items), `"NOT merged yet"` reading as
  _resolved_ and inverting the claim, `shipped`/`superseded` being too ambiguous
  to sit in the resolved vocabulary, and a best-effort `try/except` that
  swallowed a total extraction outage into a log warning after a refactor.

- **Review-hint precision pass (v0.10.0, 2026-07-30)** — the detector fired
  on prose that merely contained the trigger words. Measured against the live
  751-memory corpus: precision 0.65 → 0.79. `waiting-on` now requires a named
  agent; no signal fires inside quotes or backticks; date signals defer to a
  `last_confirmed` that postdates them; deprecated memories are skipped on the
  read surfaces (they always were in `memory_stats` — the surfaces disagreed).
  `memory_update` gained a `type` param, which unblocks retyping a misfiled
  memory — the remedy agreed 2026-07-20 and impossible until now.
  **Method note:** the first benchmark counted deprecated memories and
  overstated the backlog by ~46%; a dated-snapshot exemption looked attractive
  until scoring showed it destroyed 17 true positives to remove 7 false ones,
  and was dropped. Score candidate rules against the corpus before building.

- **v0.9.1 (2026-07-29)** — hotfix: the 0.9.0 wheel shipped _without_ the bundled
  Memory Explorer, so `gingugu ui` was broken for PyPI installs. Plain `uv build`
  builds the wheel from the sdist, and `ui/dist` is gitignored so it never enters
  the sdist — the freshly-compiled UI was dropped even though CI had just run
  `npm run build`. `release.yml` now runs `uv build --sdist` and `uv build --wheel`
  separately so the wheel is built from the working tree. Verified by reproduction:
  plain `uv build` → 0 `_ui_dist` files in the wheel, `uv build --wheel` → 4.

- **`gingugu ui` (v0.9.0, PR #28)** — one command launches the Memory Explorer.
  Prod mode serves the built React bundle + a live `/api/export` on one port (no
  Node); the bundle ships in the wheel, added by a hatch build hook
  (`hatch_build.py`) only when `ui/dist` exists so CI builds without it. `--dev`
  runs the API backend + Vite hot reload. Also shipped: `pre_tool_use.py` rm-guard
  narrowed to block only catastrophic targets, not every `rm -rf <dir>`.

- **v0.7.0 on PyPI** (2026-07-18) — released via Trusted Publishing (OIDC) on
  tag; GitHub Release auto-cut from CHANGELOG. Latest: benchmark toolset,
  true hybrid retrieval (independent BM25 + semantic pools, RRF-fused),
  hub-dampened relation traversal.
- **Two-layer memory** — `crow` (global identity) + per-project namespaces, live.
- **Never-forget model** — dormancy + spreading activation replaced time-based
  decay; nothing is auto-forgotten.
- **Hybrid retrieval** — BM25 (FTS5) + semantic ranking on `memory_recall`.
- **suggested_relations + similar_memories** — non-blocking hints on
  `memory_store` / `memory_update` (link vs merge candidates), compact payload.
- **Credential vault** — OS-keychain backed; `credential_*` tools.
- **Memory Explorer UI** — React/Vite graph + dashboard under `ui/`.
- **Cross-platform** — platformdirs DB path; CI green on ubuntu/macos/windows × 3.11–3.13.
- **`gingugu init` bootstrap** — one command installs the Claude Code hook kit
  (SessionStart contract auto-inject + Stop save-discipline + `/sink-the-ship`),
  non-destructive `.claude/settings.json` merge; `--client` writes a rules file
  for Windsurf/Cursor/Cline. Closes the "our install beats the shipped install" gap.

### In Progress (as of July 2026 - superseded, see the live board above)

- **Known retrieval gap (not yet addressed):** a memory at BM25 rank 1 AND
  semantic rank 1 can lose the composite top spots to high-`access_count`
  neighbours because RRF rank compression flattens relevance deltas
  (~0.7%/rank) below the access weight's reach (~3%). Reproduced empirically
  2026-07-20. Any fix goes through `bench/` first (benchmark-before-tuning).
- **Design-law reconciliation pending:** Phase 5.5 Stage 3's "local LLM
  judge" for conflict detection needs reconciling with the design law
  (truth status hard-calculated, never LLM-derived) — advisory-only
  proposing may comply, needs a call before Stage 3 is built.
- **Parked until data argues for it:** any temporal/entity graph work
  (2026-07-18 decision — benchmark-before-graph).
- **v0.4.0 released** (2026-07-07): serve, promote Stage 1, multi-namespace
  context + compact, review hints, suggest mode, save hook, timeline chart
  fix. Remaining: dogfood the new context loading after client restart; the
  `.claude/hooks/session_start.py` startup contract + global agent rules now
  reference the single multi-namespace `memory_context` call.
- **Networked brain (Phase 5 reframe → "The Crow's Nest").** Done: transport
  keystone (`gingugu serve`) and the promotion bridge **Stage 1**
  (`gingugu promote`, merged in PR #11). Next: **Stage 2** consolidation
  (merge near-dupes into one canonical memory with a `contributors[]` list),
  then **Stage 3** conflict detection (`contradicts` edges via a small local
  LLM judge / Ollama), then **Stage 4** wiring the source to the real local
  brain. See `docs/roadmap.md` and the architecture memory in the `gingugu`
  namespace.

### Blocked / Pending (July 2026)

- _None tracked._

### Known Issues (July 2026)

- _None tracked._

### Recently Completed (releases to v0.12.0)

- **2026-07-20** - **v0.8.1: CLI front door.** `gingugu` now answers
  `-h`/`--help`/`help` (usage) and `-V`/`--version`/`version` (version), and an
  unknown subcommand errors to stderr with exit `2` instead of silently booting
  the stdio server and blocking on stdin. Bare `gingugu` and the
  `serve`/`promote`/`init` subcommands are unchanged. `tests/test_cli.py` (11
  cases) covers every dispatch path. No MCP tool-surface change.
- **2026-07-20** - **v0.8.0 released; review-sweep workflow merged (PR #25).**
  `memory_search` gained `ids` (precise fetch-by-ID: requested order,
  deprecated included, `missing` reported), `memory_stats` gained
  `review_limit` (enumerate all flagged memories, max 100), and gated review
  hints skip timeless types (`pattern`/`preference`) - eliminated the
  observed false positives on a real corpus. Sweep flow:
  `memory_stats(review_limit=100)` -> `memory_search(ids=...)` ->
  `memory_update`/`memory_forget`. 300 tests; benchmarked code-vs-code on a
  frozen corpus: zero retrieval delta.

- **2026-07-18** - **Phase 5.75 "The Sextant" complete** (PRs #22, #23 +
  hub-dampening PR). Retrieval quality is now a measured number: (1)
  dev-only `bench/` golden-set benchmark toolset (Recall@K, MRR, precision,
  token cost; deterministic, no LLM-as-judge; synthetic CI fixture +
  read-only real-brain mode with gitignored `bench/local/` golden sets);
  (2) recorded real-brain baseline — recall@5 = 1.000 on all 30 questions
  in both modes, rank-1 identified as the target (hybrid MRR 0.811 /
  recall@1 0.578); (3) true hybrid retrieval — independent BM25 + semantic
  pools, RRF over the union, entrants gated by a benchmark-tuned 0.55
  cosine floor (≤ limit/2), BM25 candidates never displaced: MRR → 0.828,
  recall@1 → 0.611, recall@10 held 1.000 (accepted trade: one multi
  question's secondary hit at rank 6–10); (4) hub-dampened relation
  traversal — `include_related` extras + spreading activation share one
  budgeted neighbourhood (≤3/seed by confidence → low degree → recency,
  ≤10 total): mean extras 18.9 → 9.9, extra payload ~9.4k → ~4.8k tokens.
  `search.py` split into engine + `search_common` + `search_filters`.
- **2026-07-08** - Multi-namespace `memory_recall`/`memory_search`: `namespace`
  accepts a CSV list, searched in one ranked SQL pass (`limit` = total cap,
  unlike context's per-namespace limit); multi responses carry `namespaces[]`;
  recall/search results now stamp each memory's home namespace like context.
  Comma-hint errors on single-namespace tools + `memory_store` junk-namespace
  guard. Root cause: observed an agent generalize context's CSV form to recall
  and hit `namespace 'a,b' not found`. Same PR: `compact` mode on
  recall/search (context's 0.4.0 payload diet; related extras compacted too) -
  fixes broad recalls blowing MCP clients' tool-result token caps (Claude
  Code was dumping 80k+-char recall results to files). 14 new tests, 269 total.
- **2026-07-07** - Feedback arc peer-reviewed and MERGED (PRs #12, #15, #14;
  main @ 47ea06e). 8-finder/6-verifier review confirmed 21 findings; all
  fixed in 1e05867 (staleness regex hardening, empty-namespace guard,
  suggest-gate tightening, modal-dim embedding filter, stats prefilter,
  hook state-root + write-tool set, threshold 0.85 → 0.9). 237 tests.
  Real-brain PROJ-54 dupe pair consolidated (backup taken first).
- **2026-07-07** - Save discipline + dupe surfacing (PR C of the feedback
  arc): `memory_consolidate` suggest mode (read-only pairwise-embedding
  near-dupe scan, title-only fallback, 1000-memory cap) and a
  `--check-memory-saves` flag on the `.claude` kit Stop hook (blocks a stop
  once per session when ≥15 tool calls but zero gingugu writes - guards the
  lost-session failure mode). 8 new tests, 228 total.
- **2026-07-07** - Staleness review hints (PR B of the feedback arc): new
  `staleness.py` detector for point-in-time content (open-PR references,
  waiting-on phrasing, unmerged branches - gated on 14 days unconfirmed;
  expired/as-of dates fire immediately). Advisory `review_hints` on
  `memory_context` results + `review` block in `memory_stats`. Never mutates.
  14 new tests, 220 total.
- **2026-07-07** - Context efficiency (PR A of the feedback arc):
  `memory_context` accepts a comma-separated namespace list and de-dupes
  across loads (cross-namespace patterns previously repeated per namespace);
  new `compact` mode returns title + ~200-char excerpt; context loads now
  refresh the dormancy clock only instead of bumping `access_count` (closes
  the rich-get-richer ranking loop). 5 new tests, 206 total.
- **2026-07-07** - PR #11 merged: promotion bridge Stage 1 + metadata-over-HTTP
  dict coercion fix.
- **2026-06-29** — Promotion bridge **Stage 1** (`gingugu promote`,
  `src/gingugu/promote.py`): MCP client that reads a source brain, applies the
  locked exclusion-based filter (verified, minus episodic/personal tags, minus
  secret-content), stamps provenance, and stores into a central brain
  idempotently. Also fixed a real latent bug — `metadata` on
  `memory_store`/`memory_update` now accepts a dict (HTTP transports deliver
  JSON objects as dicts; the `str`-only param had made remote metadata
  unusable). 16 new tests, 201 total. Verified live across two instances.
  Branch `feature/promote-bridge`.
- **2026-06-29** — `gingugu serve` streamable-HTTP transport with Bearer-token
  auth and a `/healthz` probe; self-persisting token at `<db-dir>/serve_token`;
  `MEMORY_CREDENTIALS_ENABLED` flag to run an instance without the credential
  vault. New `serve.py` module; 9 tests (`tests/test_serve.py`), 185 total.
  Verified live (auth gating + full MCP handshake + client store/recall against
  a central instance over the wire). Branch `feature/serve-transport`.
- **2026-06-29** — Reconciled `docs/roadmap.md` with shipped reality (Phase 4 →
  Phase 5 complete / Phase 6 in flight; 112 → 176 test count; embeddings + RRF
  marked shipped).
- **2026-06-29** — Positive-path unit tests for `_suggest_relations`
  (`tests/test_suggest_relations.py`): mocked search scores pin threshold,
  self/exclude-id, already-related, and limit behavior.
- **2026-06-29** — README "Memory Explorer UI" section clarified: explicit
  Terminal 1 / Terminal 2 labels + Node.js 18+ prerequisite.
- **2026-06-29** — `handlers/memory.py` split (PR #7): read tools
  (`memory_recall`, `memory_context`) moved to new `handlers/recall.py`;
  `memory.py` keeps the write side. `memory.py` 327→203, `recall.py` 152.
  Shared helper imports repointed from `.memory` to `.helpers`.
- **2026-06-26** — Claude Code onboarding kit merged (PR #6); history scrubbed
  of work-repo references + Claude co-author lines (gingugu is public/personal).
- **2026-06-25** — Claude Code config + AI knowledge base added (this kit):
  generic `.claude/hooks/`, `settings.json`, `/creating-pr` (GitHub) +
  `/sink-the-ship` commands, `CLAUDE.md`, `AGENTS.md`, populated `.ai/`, and
  `.gitignore` additions (`logs/`, `.claude/data/`, hook `__pycache__`).
- **2026-06-24** — v0.3.8: `suggested_relations` hint on `memory_store` /
  `memory_update`; 2 contract tests; released to PyPI.

### Next Up (as of July 2026 - superseded, see the live board above)

- **Promotion bridge Stage 2-4** - consolidation with `contributors[]`,
  conflict detection, wiring to the real local brain (Stage 1 shipped, PR #11).
- Repo-ingestion agent to cold-seed central with org breadth.
- Data-ownership decision before hosting work-repo knowledge (personal vs
  company AWS, or scrubbed/synthetic seed).
- Phase 6 backlog (hybrid RRF retrieval, structured provenance) — see `docs/roadmap.md`.
