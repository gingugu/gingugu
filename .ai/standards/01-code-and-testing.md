# Standards: Code & Testing

## Code

- **Python `>=3.11`**, PEP 8, type hints required on all public functions.
- **`ruff` + `black`** clean before every commit (`uv run ruff check . && uv run black .`).
- **300-line file limit** per module — split early into helpers/submodules. One
  responsibility per file.
- **Simplicity over cleverness** — no premature abstraction.
- **In a mixin, declare what you BORROW under `TYPE_CHECKING`.** Only what the
  mixin *provides* gets a runtime body. A stub written to document a dependency
  (`def _commit(self): raise NotImplementedError`) sits ahead of the real base
  in the MRO and shadows the implementation it was describing - which is how
  `DerivedTables` briefly broke every write path in `MemoryStore`. Bare
  attribute annotations are already safe, but keeping both inside one
  `if TYPE_CHECKING:` block beats remembering which is which. If you cannot say
  whether a member is borrowed or provided, the mixin boundary is wrong.
- **A new subpackage must be proven to ship.** Adding a directory under
  `src/gingugu/` is invisible to the test suite: tests import from the source
  tree, so a packaging miss passes everything and breaks only for pip users.
  Build and look: `uv build --wheel -o <tmp>` then `unzip -l <tmp>/*.whl`.
  hatchling recurses `packages = ["src/gingugu"]`, so the answer is normally
  yes; "normally yes" is not a measurement.
- **Pin dependencies** in `pyproject.toml`; verify against official docs (MCP
  spec, SQLite FTS5, `mcp` SDK) before adding or upgrading.
- **Token and dollar cost is a TIEBREAKER, never an objective.** Among designs
  equal on functionality and performance, take the cheaper one. A design that
  is cheaper *and* better is free money - take it. A design that is cheaper but
  worse on any axis (accuracy, retrieval quality, comprehension, portability,
  correctness) is rejected, and is not presented as a trade-off worth weighing.
  Cost gets no vote on what the thing does or how well it does it; it only
  breaks ties.

  The surfaces where this pays are the ones charged on *every* session
  unconditionally: the pinned tier (loaded ahead of ranking), `compact`
  payloads at session start (the protocol mandates them), and write-time hints
  (unasked-for extras on every write - already compacted for this reason in
  #35).

  Worked example of taking it: authoring a memory's short summary rather than
  head-truncating it is more signal *and* fewer tokens, sacrificing nothing.
  Worked example of refusing it: storing memory content in a denser or bespoke
  encoding would buy tokens by paying in comprehension accuracy and
  cross-model portability, so it stays plain English.

## Error handling — the server must never crash

- Every MCP tool handler wraps its body in try/except and returns a structured
  result: `{"ok": true, ...}` or `{"ok": false, "error": "..."}`.
- No exception escapes `server.py` to the client. A crash takes down the user's
  entire memory layer.
- Telemetry, logging, and dedupe/relation hint computation are **non-fatal** —
  a failure there must not fail the underlying operation.

## Testing

- **`pytest` + `pytest-asyncio`** — MCP handlers are async.
- **No PR without tests** for the changed surface.
- **Output a program reads stays byte-identical.** Hooks, the stdio server, the
  proxy and JSON modes never import `gingugu.tui`, and a change near them carries a
  byte-identity test (see `tests/test_tui_machine_paths.py`: a static import check plus
  the hook entry points under a pty on a colour and a plain terminal).
- **The suite is offline and bounded.** Autouse fixtures in
  `tests/conftest.py` enforce it, among them `fake_keyring` keeps tests off the OS
  keychain, `offline_embeddings` keeps them off the network (the fastembed
  backend otherwise downloads an ~80MB model on a cold cache, untimed). A test
  needing a real external dependency must opt in explicitly. `timeout = 60`
  (pytest-timeout) makes a hung test fail as a test rather than as a stalled
  CI job, and CI carries `timeout-minutes: 10` as the outer guard.
- **CI stays fast.** The suite runs in parallel (`pytest -n auto`, pytest-xdist),
  so every test must be independent of the others: its own `tmp_path`, ports
  from `free_port()`, no shared files. Keep tests cheap - a subprocess, git
  call or network round trip per test adds up fastest on Windows. A CI cell
  nearing its timeout means the tests got slow; fix them, don't raise the cap.
  CI runs `-n logical` (with psutil, `-n auto` counts physical cores and gave
  a 4-vCPU runner 2 workers). The Windows cell runs in two shards by test file
  (`tests/sharding.py`, `GINGUGU_TEST_SHARD=1/2`): that runner varies about 2x
  between runs of one commit, so a whole-suite cell had no margin under the
  cap. A new slow OS cell gets a shard before it gets a bigger cap.
  A production per-call timeout that silently drops output (the literal-consumer
  `git grep`, `literals.GIT_TIMEOUT_S` = 1 s) is lifted for the suite by the autouse
  `_patient_literal_grep` in `tests/conftest.py`, so a loaded runner cannot turn a
  behaviour test into a timing test; the budget itself keeps its own wall-clock test.
- **The suite never sees the developer's own machine state.** Autouse fixtures
  sandbox `~/.claude/settings.json`, the global `CLAUDE.md`, `MEMORY_PERSONA`
  and the remote-brain setting (`remote.settings_path` plus
  `MEMORY_REMOTE_URL`), and the client-grant lookups (`client_grants._root`,
  the process-tree `ancestors`, and `claude_trust.config_path` for
  `~/.claude.json`) - unsandboxed, every hook test would read the grant the
  developer's live Claude Code session published, and a freshly started CI
  runner would make each hook wait out the startup window. CI has none of that state, so a missing sandbox stays
  green there and only fails on a configured laptop. A test wanting any of it
  sets its own.
- **Frontend tests (`ui/`).** `vitest` unit tests at `ui/src/**/*.test.ts` for
  pure logic (layout, visuals, table sorting, link parsing, deep links, the API
  client). `cd ui && npm test` and `npm run typecheck` stay green whenever `ui/`
  changes; CI's `ui` job runs `npm ci`, typecheck, test and build on Node 22.
  Unit tests cannot see a 3D scene, so a visual change is verified by rendering
  it (a headless Chrome screenshot) and looking at the result.
- **A hook feature is tested through the installed doorway.** The doorway
  scripts (`bootstrap/templates/*.py.tmpl`) filter before `gingugu hook ...`
  ever runs - the PreToolUse one drops the main thread's own `mcp__gingugu__`
  calls (all but a board post and the five destructive tools) - so a test that calls `tool_hook.run` directly can stay green while the
  feature never fires. Twice now (X20's board nudge, the big-delete gate). Add a
  case to the `doorways` fixture in `tests/test_minion_wiring.py`, then watch it
  live with `scripts/live_rig.py` (interactive, or `--headless PROMPT`).
- **Editing a hook template moves its old hash.** `tests/test_bootstrap_refresh.py`
  pins each `bootstrap/templates/*.py.tmpl` sha256 in `bootstrap/shipped.py`. When
  you change a template, move the old `current` into `previous` and pin the new
  one; that is what lets plain `gingugu init` refresh the old stock copies.
- **Editing a managed harness template keeps its old text.**
  `tests/test_harness_refresh.py` pins each managed `templates/harness/` template
  (and `docs/delegation.md`) in `bootstrap/harness_shipped.py`. When you change
  one, save the outgoing text as `templates/harness/_shipped/<rel>.versions/<sha12>.tmpl`
  and pin the new hash - harness files are rendered per repo, so a hash alone
  cannot recognise an old copy, and a plain `gingugu harness` refresh needs the text.
- **The suite is hermetic against the runner's agent identity.** The autouse
  `conftest.no_persona` clears `MEMORY_PERSONA`, `MEMORY_CREW` and
  `MEMORY_CREW_URL`, which Claude Code's settings `env` exports into every shell;
  a test that needs one sets it with `monkeypatch`.
- **Unit tests** for storage, search, relations, context, decay, consolidation.
- **Integration tests** for end-to-end MCP flows (store → recall → context;
  store → relate → recall include_related).
- Run `uv run pytest -n auto` green before opening a PR.
- CI matrix: ubuntu × Python 3.11–3.13 and windows × 3.11. Linux and Windows
  claims must be backed by green CI, not just local.
- **macOS runs locally, before every push:** `uv run --python 3.13 pytest -n auto`
  on an Apple Silicon Mac, green, and the PR body says so. CI has no macOS cell
  while GitHub is short of arm64 macOS runners (actions/runner-images#15291);
  the cell goes back into `ci.yml` when that issue is closed as resolved, and
  this bullet goes with it.
- **A test asserting current behavior is not evidence the behavior is right.**
  `test_reforce_over_our_own_file_makes_no_backup` asserted that `--force` wrote
  no backup over our own managed file, and stayed green across every release in
  which that behavior was destroying users' local edits. The suite was pinning
  the defect, so a passing run said nothing about that path. When a test named
  after a *mechanism* ("no backup is written") turns red, ask what the user
  needed before assuming the change broke it - and when a bug is fixed, invert
  the test that encoded it rather than deleting it, so the record shows the
  behavior was chosen and then rejected.
- **A filter's test must assert on the set the filter produces, not on what
  survives everything downstream.** The first version of the involuntary-recall
  exclusion tests asked whether a pinned or superseded memory appeared in the
  *injected* output. Both stayed green with the exclusions deleted from the SQL,
  because the score gates happened to reject those rows anyway. Re-pointed at
  the sweep's candidate set - the thing the `WHERE` clause actually promises -
  both turn red the moment the clause goes. Pair the negative assertion with a
  positive one (`target in swept`) so a query broken into returning nothing
  cannot pass as a working filter.
- **Prove a guard is load-bearing by removing it.** `git stash push <file>`, or
  a scripted edit-run-restore, and confirm the test fails without the code it
  covers. Two mechanisms in this repo were verified that way and one test was
  found to be vacuous by exactly this check; a test that passes before *and*
  after is documentation, not coverage.
- **Real-model tests are marked `bench_embeddings`,** excluded from the matrix
  (`-m "not bench_embeddings"`) and run once in their own CI job with a cached
  model. That job is the only sanctioned exception to `offline_embeddings`. Use
  it when a test must prove that the *pipeline* works and not merely that the
  arithmetic does: hand-scored candidates cannot catch broken SQL, an inverted
  cosine, or a filter that stopped applying. Keep the fixture corpus synthetic
  and in-repo - a real brain and a real prompt log belong in the gitignored
  `bench/local/` and `logs/`, never in a public repository.
- **Ranking/scoring changes ship with benchmark evidence:** run
  `uv run python -m bench` (fixture floor) and a real-brain run against the
  recorded baseline (see `docs/roadmap.md` Phase 5.75). Grading is
  deterministic math only — never LLM-as-judge (design law, 2026-07-18).
- **Know what the bench cannot see, and say so.** The default fixture run
  reports `retrieval: bm25-only`, so it is structurally blind to any change in
  the semantic cohort, the entry threshold, or the fusion of the two - a green
  fixture run is evidence about BM25 and about nothing else (pass
  `--embeddings` for a hybrid pass). Real defects have lived in that blind
  spot. When a change lands in one, measure it directly against a copy of a
  real brain and report that, rather than quoting a benchmark that never
  exercised the code.
- **A corpus with no instance of the shape is blind to it, and growing the
  corpus does not help (2026-09-20).** The fixture reached 34 memories and 20
  questions, and was still structurally incapable of seeing the top board item:
  every question was a single-answer topical lookup and the corpus held no
  template family at all. It had near-miss distractors sharing *vocabulary*,
  which is a different instrument from siblings sharing *scaffolding*. A fix
  built against it would have gone green whether or not it worked. The earlier
  diagnosis, "an 8-query fixture cannot see this", was right about the blindness
  and wrong about the cause: it was never about question COUNT. **Before
  trusting a benchmark to grade a defect, confirm the corpus contains an
  instance of that defect - and if it does not, adding one is step one of the
  work.** The corollary is that the new case must FAIL on the unfixed code, and
  be pinned that way: `xfail(strict=True)` is the shape, because it fails the
  suite the moment the fix lands and forces someone to come update it.
- **Control the confounds in a labelled cohort, and pin the control.** The first
  draft of that same template family made the older members longer, which is
  what real ones do. BM25 length normalization then decided every query on its
  own, and the probe "passed" while measuring nothing but document length.
  Equalizing length turned it into a real instrument, and
  `test_handoff_family_members_are_equal_length` exists so a later well-meaning
  edit cannot quietly reintroduce the confound. A fixture is measuring
  apparatus: the variable under test must be the only one that moves.
- **A fixture clean enough to isolate a variable can be too clean to predict
  anything (2026-09-20).** That same length-equalized cohort then rated a
  retrieval change at mrr 1.0000, recall@1 0.9318 and zero regressions. On the
  real brain the same change **halved recall@1**. Equalizing length removed the
  confound *and* removed the condition that makes the real corpus hard. A
  fixture can therefore prove a defect EXISTS while being worthless for sizing a
  fix - keep the two jobs separate, and never let a green fixture stand in for a
  real-brain measurement on a ranking change.
- **Count what one question is worth before believing a delta (2026-09-20).**
  `bench/local/brain-v1.json` has 30 binary questions, so one question is 0.033
  and a "+0.050 recall@1" result is one and a half questions. Two separate
  ranking changes looked like clear improvements on it and were killed by a
  finer instrument; one of them was a *strict Pareto improvement* there and cut
  recall@1 in half on 135 questions. Treat a delta smaller than a few questions
  as noise, and read non-monotonic sweep rows as the harness reporting its own
  error bar.
- **Generate labels instead of judging them when the property is checkable
  (2026-09-20).** Hand-labelling is what capped that set at 30. `bench/probes.py`
  gets 126 questions at higher trust by choosing a property a `SELECT` can
  prove: a phrase occurring in exactly one memory of a namespace has exactly one
  correct answer. Nobody adjudicates, every candidate is re-verified against the
  corpus before it is emitted, and `tests/test_probes.py` asserts that property
  holds for every generated question - because a large set of confident guesses
  is worse than a small set of honest ones. When a labelling task is blocking a
  measurement, look first for a label that can be verified rather than decided.
- **A verifiable label can still be an unanswerable one - check the label
  against what the code under test is ALLOWED to return (2026-09-21).** That
  same generator drew targets with no confidence filter, so 11 of its 135
  questions named a `deprecated` memory as the correct answer. Every label was
  provably correct and 11 of them were unwinnable: `search()` filters
  `confidence != 'deprecated'` by default, so those questions scored zero at
  every cutoff no matter how good retrieval got, and they understated the whole
  set by a flat 8.1% (recall@1 0.2074 where the answerable figure is 0.2143).
  Label correctness and label reachability are two different properties, and the
  generated-label trick above only buys the first. **Ask what the engine is
  designed to withhold, and do not make those rows the answer.** The fix has a
  trap of its own worth copying: deprecated rows had to stay in the *sibling*
  scan even while leaving the *target* pool, because a phrase shared with a
  deprecated memory is still not unique - excluding them from the evidence would
  have manufactured wrong labels, which is the worse defect. Exclude a row from
  being the answer, never from being evidence.
- **A generated question also chooses WHERE it looks - check that against what
  the engine can see (2026-09-27).** The same generator took the first unique
  phrase in each memory, so every question asked about an opening. The embedder
  truncates at 512 tokens and 79.1% of the real brain is longer, so the whole
  set lived inside the one region the semantic side can read: 0 of 126 phrases
  sat past the window. Probed from the tail, the same 126 targets lost 38% of
  their mrr (0.3353 -> 0.2078). A selection rule that is deterministic and "neutral" still samples one
  part of the input, and a defect that lives in the unsampled part is invisible
  however many questions are generated. **Stratify generated questions by every
  axis the code under test treats unevenly - position, length, age - and report
  each stratum, not only the mean.**
- **"Score it by its best part" is a multiple-comparisons trap (2026-09-27).**
  Splitting long memories into pieces and scoring each memory by its
  best-matching piece looked like the obvious fix for a truncated encoder, and it
  measured net zero: every long memory got several chances to match any query,
  so lucky pieces buried the short, correct matches and the head lost exactly
  what the tail gained. Choosing the piece by a signal the score does not
  measure (which piece holds the query's words), so every candidate gets ONE
  shot, turned the same vectors into the first net gain on that item. **When a
  candidate's score becomes a max over N samples, candidates with more samples
  win for having more samples. Pick the sample by an independent signal, or
  correct for N.**
- **The same blind spot covers types, not just behaviour - second confirmed
  instance (2026-09-02).** Because `offline_embeddings` is autouse, no test had
  ever called `embeddings.cosine` with real encoder output. fastembed returns a
  Python list of `numpy.float32`, so `cosine` had been returning a `float32`
  while declaring `-> float`, and `handlers/hints.py` had been emitting
  `"similarity": "1.0"` as a **string** on every real-embeddings hint. It
  surfaced only when a new caller wrote the value through `json.dumps`, which
  refuses that type; the MCP serializer had been quietly stringifying it for
  weeks. **A serializer that coerces instead of raising turns a type defect
  into a data defect.** When a numeric field crosses a serializer, assert its
  `type` somewhere and not only its value - and when a fixture disables a
  dependency wholesale, the dependency's *return types* are unexercised too.
- **Confirm the harness executes the changed function before quoting a
  delta.** A gate recorded by a past session is not self-validating. The
  type-weighted spreading activation item (2026-08-27) carried an explicit
  instruction to bench against `bench/local/brain-v1.json` and compare to the
  hybrid baselines - but `run_benchmark` calls `search()`, and the changed
  function was reachable only from `handlers/helpers.py`. Both arms would have
  printed identical numbers and read as a clean pass. Trace the call path
  first; if the harness cannot reach the code, extending it is part of the
  work, not scope creep around it. `bench --spread` exists for exactly this
  path, and the fixture dataset carries a `relations` block so the CI floor
  exercises it at all.
- **A metric must not read the knob the change turns.** In that same item, the
  first A/B simulated "before" by zeroing `RELATION_WEIGHT` while the new
  metric derived "high signal" from that same table - producing a flawless
  0.0% -> 73.0% that was pure artifact. Define the measurement against
  something the intervention cannot touch (there: `RelationType` itself). An
  implausibly clean delta is a reason to audit the instrument, not to
  celebrate. Honest figure once fixed: 67.7% -> 73.0%.
- **Stamp each A/B arm with proof of which code ran.** Swapping a file between
  runs can land inside Python's one-second `.pyc` mtime granularity, and if the
  two variants are the same size the stale bytecode is silently reused - the
  file on disk and the running process disagree. Clear `__pycache__` between
  arms and print the loaded value from inside the process as the run's first
  line.
- **Probing a live brain: assert the sandbox, never just print it.** Every
  config variable in this repo is `MEMORY_*`, not `GINGUGU_*` - the rename left
  the env surface behind. `os.environ.get` on a name that does not exist returns
  `None` and falls through to the real database, so a wrong prefix and no
  prefix at all are indistinguishable at runtime. A one-off script that meant to
  read a scratch copy therefore ran against the live store, and it had printed
  the path it was using one line above the number being read.

  Printing is not checking. Assert:

  ```python
  cfg = load_config()
  assert str(cfg.db_path) == str(expected), f"NOT SANDBOXED: {cfg.db_path}"
  ```

  Cheaper still for a read-only look: `sqlite3 "file:$DB?mode=ro"` against a
  `.backup` copy, which cannot write to the original whatever the config says.
  Reach for `load_config()` only when the code path itself is what is under
  test, and assert the path first.
- **Reintroduce the defect to prove the test is a guard.** A test written to
  prevent a recurrence is not finished until it has been seen to fail against
  the old behaviour. Twice this has caught a test that proved nothing: a
  limit-invariance suite passed against the broken code because its corpus was
  smaller than the pool being truncated, so no truncation ever occurred. Revert
  the fix, watch it go red, restore it. Cheap, and the alternative is a green
  suite that guards nothing - which is exactly how the `--force` backup defect
  survived several releases.
- **A test that legitimately passes against the old code is a characterization
  test - label it.** Some tests in a fix's suite pin behaviour the fix
  introduces rather than a defect it removes, and those cannot go red on the old
  code. That is fine, but it must be written down in the test itself, otherwise
  the next reader counts it among the guards and the suite looks stronger than
  it is. Say which ones bite and which ones describe.
- **An access boundary is gated by a canary and a mutation sweep.** Scoped
  serve tokens set the pattern (`tests/test_scoped_canary.py`): seed a hidden
  namespace with a marker string, make it the worst case (here, also the
  server's configured default), drive every tool at it, and require that the
  marker, its ids and its name never appear in any response and that its rows
  are byte-identical afterwards - a write or a touch that never surfaced still
  fails. Then disable each chokepoint in turn and watch the suite go red. A
  layer that is defence in depth behind another is invisible end to end, so it
  gets its own unit test (`tests/test_grants.py`), or the sweep reports it as
  unguarded. A new tool or a new raw query over `memories`, `relations` or
  `namespaces` joins the canary's call list in the same PR.

## Docs in lockstep

- Update `CHANGELOG.md` (`[Unreleased]`) for every user-visible change.
- Keep `README.md` and `docs/architecture.md` mermaids in sync with the tool surface.
- Update `.ai/` per the enforcement table before every commit/PR.
