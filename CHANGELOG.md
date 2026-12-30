# Changelog

All notable changes to Gingugu will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

---

## [Unreleased]

---

## [0.71.2] - 2026-12-30

### Fixed

- **The scheduled dream pass runs while agents watch the board.** A remote
  `gingugu board watch` re-reads its inbox every five minutes, and each read
  counted as someone using the brain, so `gingugu dream --if-idle` (20 minutes
  idle by default) skipped every run on a brain with a watcher connected. A
  board inbox read no longer stamps the activity heartbeat; every other tool
  call still does, posting to the board included. The fix is on the brain: once
  the brain host is upgraded, watchers on other machines need no change.

---

## [0.71.1] - 2026-12-30

### Fixed

- **Codebase X-ray keeps the call graph of JavaScript whose values are defined
  in terms of each other** (`a = b.m(); b = a.n()`, common in bundled code).
  Such a file used to cost its whole package the call graph, so `surface`,
  `callers` and `unused` saw nothing in it. Comes with `gingugu-xray` 0.2.1,
  now the minimum (`gingugu-xray>=0.2.1,<0.3`). The X-ray graph cache rebuilds
  once after the upgrade.

---

## [0.71.0] - 2026-12-29

### Added

- **Codebase X-ray reads Rust.** `code_xray` and every X-ray hook line cover
  Rust wherever they cover Go: the import and call graph, `surface` (axum,
  actix-web and rocket routes; command, file, network and database sinks),
  `deps` (`Cargo.toml`, `Cargo.lock`), `env`, `tables`, `unused`, `routes`,
  `links`, and `cargo test` runs in the test ledger. Comes with
  `gingugu-xray` 0.2.0.
- **The attack-surface map follows a call out of the repo.** A handler that
  hands its work to a dependency used to look like a handler that reaches
  nothing. `code_xray` `surface` now follows the call into the dependency, up to
  three packages deep, in Python, Go, Rust, TypeScript/JavaScript and Terraform:
  the copy the repo has installed (its virtualenv, `node_modules`, Go's module
  cache or `vendor/`, Cargo's registry, `.terraform/modules`), else the one
  sibling checkout that is that project. Source only: nothing is imported or
  run. A sink reached there is marked `beyond`, and calls that could not be
  followed are counted. `MEMORY_XRAY_BEYOND=off` keeps the map inside the repo;
  `=names` follows without printing another package's name, version or path.
  The first map of a repo with many dependencies can take tens of seconds;
  later ones are cached.
- **Terraform is in the attack-surface map.** A Lambda Terraform deploys is an
  entry point starting at the handler it names, and a `module` block reaches
  what its source deploys.

### Changed

- **`gingugu-xray` 0.2.x is required** (`gingugu-xray>=0.2,<0.3`). The X-ray
  graph cache rebuilds once after the upgrade.

### Security

- **X-ray's git calls run no command a checkout's own config names.** Filters,
  hooks, fetch helpers and diff drivers set in an analysed repo's `.git/config`
  are off for every git call X-ray makes, and a checkout whose config redirects
  its working tree is refused. Comes with `gingugu-xray` 0.2.0.

- **Token changes take turns.** `gingugu token`, `gingugu crew` and an SSH mint
  each read the token file, change it and replace it. They now hold an OS lock
  (`<db-dir>/serve_tokens.json.lock`) while they do, so a revoke that lands in
  the middle of a rotation always sticks. A command that cannot get the lock
  within 10 seconds says so and changes nothing.
- **The Memory Explorer cannot be framed.** Every response from `gingugu ui`
  (and the page Vite serves under `--dev`) forbids framing and content
  sniffing; the server's own responses carry
  `X-Frame-Options: DENY`, `Content-Security-Policy: frame-ancestors 'none'`,
  `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer` and
  `Cross-Origin-Resource-Policy: same-origin`.
- **CI and release actions are pinned to commit hashes**, with Dependabot
  proposing updates, so a moved tag cannot change what builds a release.

---

## [0.70.1] - 2026-12-28

### Changed

- **Gingugu is described as what it is: the brain your coding agents share.**
  The README, package description and `gingugu --help` now open with "The brain
  your coding agents share. One brain. Every agent. Every session." and organise
  the product around five pillars (Memory, Understanding, Experience, Governance,
  Coordination) and six named parts (Brain, X-ray, Dream, Guard, Crew, Explorer).
  Wording only: no tool, command, package or behaviour changes.

---

## [0.70.0] - 2026-12-27

### Changed

- **Codebase X-ray lives in its own package, `gingugu-xray`.** Installing or
  upgrading gingugu installs it, and nothing changes in how you use it: the
  `code_xray` tool, `gingugu xray`, the hooks and the snapshots in the gingugu
  database all work as before. The code and its history moved to
  [gingugu/gingugu-xray](https://github.com/gingugu/gingugu-xray), where X-ray
  can also run without gingugu as the `gingugu-xray` command (no scar tissue and
  no snapshots there, since both need a brain). The tree-sitter grammars now
  arrive through that package. No migration.

---

## [0.69.0] - 2026-12-27

### Fixed

- **A session started in a subfolder loads its repo's memory.** The project namespace came
  from the folder the session started in, so `myrepo/ui` asked for a namespace called `ui`.
  It is now the repo root's folder name from anywhere inside the repo. A dotfiles repo in
  the home directory names only home itself. If you kept memories under a subfolder's name
  on purpose, name that namespace explicitly to reach them.
- **Memories shown before compaction can surface again.** The prompt hook shows a memory
  once per session and a tripwire stops a call once per session. Compaction dropped the text
  but kept the "already shown" lists, so both stayed quiet about something the agent could
  no longer see. The SessionStart hook now clears them after compaction, through
  `gingugu hook compact`. Run `gingugu init` in each repo to refresh the hook.
- **X-ray speaks again after compaction.** It says each thing once per session, and its
  records outlived compaction too, so an edit of a file read before one passed as if the
  file were still in view. The same `gingugu hook compact` now clears them: an edit of an
  imported file not read since is stopped once more, and the repo map, file neighbourhoods,
  edit notes and the board post's range reminder can return.

### X-ray: a surface map and unused labels you can act on

Judged on eleven public repos X-ray was never tuned on (dify, langflow, Flowise,
gitea, memos, outline, umami, mealie, paperless-ngx, linkding, the FastAPI template),
by blind reviewers reading each claim against the source, 20 claims per class: six
of eleven claim classes now reach precision >= 0.90 with a Wilson lower bound >=
0.70 - "tests only" 0.95, a route call -> route edge 0.95, catch-all edges 1.00, an
entry's first path 0.95, interface paths 0.95, typed ORM first calls 1.00.

- **Paths say "may reach".** A static call graph never evaluates a branch, so every
  surface path is a route the code can take; the map says so ("N may reach a sink;
  branch conditions are not evaluated"). An entry with no path now reads "no path to a
  sink found (reach may be incomplete)" instead of claiming it reaches nothing.
- **Reach follows the code that runs.** Closures returned by factories, callbacks and
  bound parameters (credited to the callee that calls them, not the code that hands
  them over), values stored on `self` and called later, default-argument lambdas,
  re-exports, deeper typed chains (`service().repo.store.save()`), sessions held on
  `self`, `C().m()`, Django/DRF class views (their methods and class body), Protocol,
  ABC, TS and Go interface dispatch (implementers matched by parameter names and
  types; test doubles never), TS class-field arrows, typed ORM sinks (SQLAlchemy,
  SQLModel, Django, Prisma, Sequelize, TypeORM, knex, database/sql, GORM, sqlx, xorm),
  file reads. A function only
  compared against (`method in [a, b]`) is no longer walked into.
- **`callers` sees more than direct calls.** A function used as a value counts its user
  as a caller, and a call on a repo interface counts for each implementer (marked
  `by_interface`).
- **Routes join what serves them.** Paths built from constants and f-strings,
  class-decorated resources, mounts made through a helper, TS `const`/`static` paths
  and `use(path, handler)`, router prefixes through package re-exports; a call is no
  longer joined to another app's declaration, a catch-all no longer swallows calls to
  real routes, and JSON/YAML config is not counted as a code caller.
- **Unused labels.** Go templates (`.tmpl`), Django management commands, framework
  hooks (decorated TS methods, typing/enum/exception bases) and docs snapshots are
  understood; a test's docstring is not a use; a duplicate copy of a module no longer
  hides the dead one; a public TS method in a private app with only in-repo bases is
  dead. `unused` on langflow runs within 9% of its earlier time; dify's is 38% faster.

Symbol caches re-extract once (`EXTRACTOR_VERSION` 22).

---

## [0.68.0] - 2026-12-23

### Added

- **Open claims close themselves.** A memory saying "PR #10 open" stops counting as
  open once a later memory in the namespace records #10 merged or closed, or a newer
  memory supersedes it. Closing is worked out on read and never written, so
  correcting, deprecating or deleting the memory that settled a claim reopens it.
  `memory_stats` reports them as `claims.self_closed`, each `contradicted_memories`
  entry says whether it is now `closed`, review hints go quiet for them, and the Memory
  Explorer shows them as closed. `contradicted` now means the case that needs a person:
  the ref was recorded resolved BEFORE this memory said open.

### Fixed

- **A repo's short name qualifies a PR ref.** "sidecar PR #103" was filed under the
  writing namespace's repo. The last word of a known repo's name (`acme-copilot-sidecar`)
  or, for longer names, its capital initials now name it, when only one known repo
  answers to them or the namespace's own repo does.
- **A claim's state is read from the ref's own clause.** In "PR #5 open; v0.1.45
  RELEASED" the second word no longer marks #5 resolved, and "has not been merged" reads
  as open.

### Changed

- **Schema 25** re-reads the stored claims of every live memory under the rules above. A
  closure recorded with `resolve_claims` follows its claim to the corrected repo.
- `resolve_claims="all"` skips claims that already closed themselves.

---

## [0.67.0] - 2026-12-23

### Added

- **`memory_store(resume=True)` writes the resume note for you.** `memory_context`
  serves a namespace's resume note only when it carries both `resume` and
  `start-here`, and a sink note tagged `resume` alone was silently passed over for
  an older one. With `resume=True` the server adds both tags and relates the new
  note `supersedes` the current resume; the response's `resume` names the note it
  replaced. The `/sink-the-ship` skill now says to use it (a stock copy refreshes
  on `gingugu init`).
- **A half-tagged resume note is flagged on write.** A memory stored with `resume`
  but not `start-here` gets a `resume_warning` saying `memory_context` will not
  serve it, and how to fix it.

### Fixed

- **`gingugu harness` retires a stale user-level `sink-the-ship` skill.** A skill in
  `~/.claude/skills/` overrides a repo's skill of the same name, and gingugu installs
  `sink-the-ship` per project only, so a copy left there by an older install made every
  repo run its old text, and nothing refreshed it. The harness's user-level step now
  moves such a copy into `~/.claude/gingugu-retired/skills/` (a move, never a delete):
  a stock copy of any shipped version on a plain run, one carrying our marker but edited
  only with `--force`; a skill that was never gingugu's is reported and left alone.
- **`harness --force` keeps the session-start note about the `resume` field.** The
  rules template now carries the sentence the repo's `AGENTS.md` already had, so
  regenerating the managed block no longer drops it.

### Changed

- `memory_update` moved from `handlers/memory.py` to `handlers/update.py`. No
  behaviour change.

---

## [0.66.0] - 2026-12-20

### Changed

- **Search finds a phrase you remember.** "Where did we say nightly ledger
  reconciliation job" ranked a memory holding those words scattered the same as
  one holding the phrase. The keyword pool now reads its top 200 matches and moves
  the ones that contain every adjacent word pair of the query to the front, keeping
  BM25 order otherwise. Phrase lookups: MRR 0.463 -> 0.564 (+0.101, 95% CI
  [+0.083, +0.118]); the other benchmark tracks and LongMemEval are unchanged; +3 ms
  per search.
- **Question words no longer match everything.** "how", "many", "when", "you",
  "they" and their kin are dropped from the keyword query like "the" and "of"
  already were. Benchmark questions: MRR +0.015 [+0.008, +0.021]; real prompts
  +0.033 [+0.017, +0.051].
- **Titles and `about` lines count double in keyword matching.** BM25 weights title
  2, content 1, about 2 in the search pool: nDCG@10 +0.008 [+0.005, +0.011], recall@10
  +0.011.
- **The prompt hook now recalls through search().** Involuntary recall ran its own
  cosine sweep and gate, so none of the search improvements reached it. It now asks
  `search()` and injects the top hit it may inject (not pinned, not a `context`
  memory, not already shown this session) when the hit's score is at least 0.836.
  On 600 real prompts, each graded against only the memories that existed when it
  was asked: a right answer on 74 prompts instead of 25, 42% of injections right
  instead of 28%, at 6.5 irrelevant injections per 100 prompts instead of 5.3. At
  most one memory per prompt. `MEMORY_RECALL_HOOK_SCORE_BAR` overrides the cutoff;
  `MEMORY_RECALL_HOOK_BAR`, `_MARGIN` and `_LEXICAL` no longer affect the live
  hook. A remote client sends the cutoff only when overridden, so an older brain
  keeps answering.
  `bench/v2/hook_sweep.py` and `bench/v2/hook_gate.py` (dev only) reproduce the
  measurement.

Together, against 0.65.0 on 1,386 paired queries: MRR +0.016, nDCG@10 +0.021,
recall@10 +0.019; median search +2.2 ms, p90 +4.4 ms.

---

## [0.65.0] - 2026-12-17

### Changed

- **Search is about 5x faster.** The semantic side scored every stored memory with a
  Python loop, one cosine at a time: 81% of each search's time, growing with the size
  of the brain. It is now one vectorized pass. On a 6,354-memory brain (2,122 real
  queries): median 135 -> 26 ms, p90 246 -> 39 ms, p99 336 -> 136 ms. The prompt hook's
  recall sweep uses the same pass: 104 -> 39 ms over 2,028 memories. Results are the
  same: 2,121 of 2,122 top-10s identical; the one change is a near-tie the old code
  settled with float32 rounding (the query vector arrives as float32), where the new
  pass computes in float64. **numpy is now a declared dependency** (it always came in
  through fastembed).

- **Search ignores filler words in the query.** The keyword search OR-ed every word, so
  "what did we say about the ledger" matched nearly every memory on "what", "did",
  "we", "say", "about" and "the", and a wordy note could outrank the one about the
  ledger. Filler words (the same list used to pick which part of a long memory to
  embed-score) are now dropped unless nothing else is left. Measured on a frozen real
  brain, on top of the fusion change below: real user prompts nDCG@10 0.378 -> 0.397 and
  recall@10 0.460 -> 0.488 (+0.036 / +0.057 in the paired A/B, 95% CIs above zero);
  keyword-style agent queries unchanged; LongMemEval M recall_all@10 0.798 -> 0.811;
  exact-phrase lookup MRR 0.352 -> 0.463.

- **Search fusion: RRF k=10 (was 60), semantic list weighted 0.75 (was 1.0).** At k=60
  rank 1 and rank 10 differed by about 13% in relevance, so freshness, access and
  confidence decided much of the order and a clear first-place match was routinely
  out-ranked. Measured on a frozen real brain (bench v2, paired 95% CIs):
  - real agent queries, prompts and latest-state questions (1,400, LLM-judged): MRR
    0.540 -> 0.593, nDCG@10 0.480 -> 0.508, recall@10 0.532 -> 0.551; the newest
    version ranked first in 63% of latest-state questions, up from 50.5%;
  - LongMemEval M: recall_all@5 0.698 -> 0.721;
  - exact-phrase lookup (bench track D): MRR 0.287 -> 0.352.

  Affects `memory_recall`, relevance-sorted `memory_search`, and `memory_context`'s
  task bucket. The involuntary-recall hook gates on raw similarity, not this score,
  so its thresholds are unchanged.

- **`/sink-the-ship` ends with one resume note** tagged `resume,start-here,session-end`
  that supersedes the previous one, which is what `memory_context` serves in `resume`.
  A plain `gingugu init` now refreshes a stock copy of the skill, as it does for hooks;
  a skill you edited is kept.

### Added

- **`code_xray` `unused`: definitions nothing calls.** Lists definitions outside tests that
  have no non-test caller and no mention by name in tracked code (one batched `git grep`),
  labelled `dead`, `tests only` or `maybe external` (a public method a library or protocol
  may call, or a class that subclasses a library class, such as a hatch build hook), each
  with the code and test text references found. Names mentioned in code are counted
  (`referenced_by_name`), as are decorated definitions (`decorated`), and not listed.
  Candidates to inspect, not verdicts: the call graph is a lower bound. The `git grep` is
  streamed and capped; on a repo that passes the cap, names it could not check are
  `unchecked` (never called dead) and the answer says `complete: false`. Takes `files`,
  `path`, `limit` (up to 200) and `offset`; `gingugu xray unused`; local only.
- **`code_xray` `importers`.** For each file in `files`, its direct importers and direct
  imports with the edge kind and whether it is certain, read from the snapshot like `blast`
  (so it works with a `fingerprint` and with a remote brain), each list paged by `limit` /
  `offset` with whole totals. Names the snapshot lacks are listed as `unknown`.
- **`summary` on every `code_xray` action.** `summary=true` keeps only an answer's scalars,
  `totals`, `text`, `caveat`, `freshness` and `snapshot`; a full `surface` answer was 125 KB.
  An error answer is returned unchanged.
- **`code_xray` `overview` lists `test_only`** (with `test_only_total`): code that tests reach
  and no entry point does, apart from the files nothing reaches at all.
- **X-ray self-test (dev-only, `bench/xray/`, not shipped in the wheel).** `uv run python -m
  bench.xray [--out FILE] [--compare FILE] [--rescore]` runs every `code_xray` answer on a
  checkout, records counts, flagged names and response sizes, and scores them against hand-
  verified facts about this repo (`bench/xray/key.json`, 21 checks). `--compare` diffs two
  runs. The baseline run at d53f76d (1 of 20) is committed under `bench/xray/runs/`; with
  every X-ray change in this release it scores 21 of 21.
- **`memory_context` serves the resume note by identity.** The response has a new
  `resume` field: `{namespace: full memory}` for each loaded namespace that has a resume
  note (tagged both `resume` and `start-here`; if it has been superseded, the newest live
  head of its chain). It is served in full even under `compact`, is always present (`{}`
  when none), and the resume notes are removed from the ranked `memories`, so an older
  one can no longer take a slot. Ranking could not find it: across 339 real session
  starts it was in the top 3 of 1.8% of loads (median position 38). Now it is delivered
  276 of 276 times with no older resume note in the ranked list.
- **`memory_context` takes `max_chars` (default 40,000).** Claude Code saves any MCP text
  result over 50,000 characters to a file, and real loads reached 58.3K (0.9% spilled).
  Over budget, the payload sheds `namespace_id` from each memory, then caps tags at 5,
  then drops ranked memories from the end; pins and `resume` are never trimmed.
  `truncated` reports what was cut, and `over_budget` appears when pins plus resume alone
  exceed the budget. `max_chars <= 0` is a structured error. Replayed on the same 339
  loads: max 39,981 chars, no spills.
- **Benchmark track D (dev-only, `bench/v2/probes.py`, not shipped in the wheel).** Asks
  for a phrase that occurs in exactly one memory, so the right answer is proven by a
  corpus scan: no judge, no cost. Scored per phrase position (head, middle, tail of the
  memory) across every probe the snapshot yields whose target is still current: a
  superseded target is served as its newest version, so its probe would score the right
  answer as a miss.

### Fixed

- **`code_xray` stays bounded on hostile repos.** Found by a security review of this
  release's X-ray work: a script directory's import view is now an overlay of its own
  files (3,000 plain directories took 65 s, now well under one); manifest declaration
  lines are found in one pass (20,000 `package.json` dependencies took 17 s); config and
  stylesheet usage checks read and index each file once; same-named env wrappers are
  capped; and a declared or imported package name must look like one (at most 214
  characters of `[A-Za-z0-9._@/+~!-]`) before it is shown, so a manifest key of prose
  never reaches the agent's context.

- **`code_xray` call graph and routes read more of what Python code does.** Found by running
  X-ray on this repo (`bench/xray`: 15 of 20 hand-verified facts right, up from 9).
  - Imports: a script in a directory with no `__init__.py` (not the repo root or `src/`)
    imports its siblings first, as Python does, so `from demo_corpus import x` is an edge.
  - Calls: `self.m()` resolves to a method inherited from a base class in another file
    (up to 16 classes deep, cycle-safe), and `x.f.m()` / `self.f.m()` resolve through a field
    whose type is a class-body annotation or `self.f = T()`. An untyped field stays unresolved.
  - Routes: a Python route path may be a string constant in the same file or imported from
    another module, `CONST + "/literal"`, or a key of a route-table dict a function returns.
    A `for` loop that registers a table's rows is no longer an entry. A receiver registrar
    handed a factory call (`app.add_route(PATH, endpoint(store))`) is served through the factory.
    A stdlib `http.server` handler's `do_GET` and kin are http entries, with the routes they
    compare against (`==`, `.startswith`).
  - The extractor version is now 12, so X-ray caches rebuild once.
- **`code_xray` stops reporting things as unused that are used.** Found by running X-ray on
  this repo (`bench/xray`: 1 of 20 hand-verified facts right before, 9 after this change).
  - `env`: a Python env var read through a module constant (`KEY = "X"; environ.get(KEY)`) or
    a same-file wrapper function (`_env("X")`, `self._env("X")`) is a read. Names only test
    files touch are counted (`totals.tests_only`) and not listed.
  - `tables`: SQL in a Python, JS or Go comment is no longer a table use. A table defined and
    used only in its own file is flagged `used only where defined` (`used nowhere here` now
    means no use at all; `totals.used_only_where_defined`). Test-fixture tables are counted,
    not listed.
  - `deps`: `[build-system].requires` entries are build dependencies and never flagged. A
    declared package nothing imports but the repo uses as a CLI (`package.json` scripts), a
    pytest plugin, a `[tool.x]` or `x.config.*` config, an `@types/x` pack or a stylesheet
    `@import` is no longer "imported nowhere"; the row carries `used_as` with the file and line.
  - Entry points: a file a tool loads, not an import, is an entry and no longer reads as
    unreachable: TS/JS `<name>.config.<js|cjs|mjs|ts|cts|mts>` and `.d.ts`; Python `setup.py`,
    `noxfile.py` at the root and the hatch custom build hook named in `pyproject.toml`.
  - The extractor version is now 11, so X-ray caches rebuild once.
- **The prompt hook no longer recalls on a subagent's report.** Claude Code delivers a
  background subagent's final report as a prompt wrapped in `<agent-message>`; the hook
  now strips it like a `<task-notification>`, on the client and on the brain, so a
  report alone searches and logs nothing. On a real brain these were 368 of 4,176 hook
  queries, each a recall on model output and a `query_log` row the benchmark mines.

---

## [0.64.0] - 2026-12-17

### Added

- **`include_superseded` on `memory_recall` and `memory_search`** (default `false`):
  `true` returns the raw ranking with every version, for history lookups.
- **Retrieval benchmark v2 (dev-only, `bench/v2/`, not shipped in the wheel).** The v1
  golden sets saturated, so v2 grades rankings instead of checking one target. Questions
  are mined from a frozen brain's own query and prompt logs (tracks A and B) and from its
  `supersedes` chains (track C, "what is the current state of X"). Each retriever's top 20
  is pooled and graded 0-2 by a Claude judge, a 10% sample is re-graded by a second model
  for agreement, and scoring reports MRR, nDCG@10, R@1/R@10, `latest@1` and
  `stale_above_head`. Grades are cached, so a rerun pays only for new candidates. Track E
  runs the hybrid retriever over the public LongMemEval benchmark (S or M), with an
  optional embedding cache. First baseline on a 6,354-memory brain: hybrid MRR 0.468, and
  `latest@1` 0.05 for every retriever: the newest version of a fact was almost never
  ranked first. On LongMemEval M the hybrid retriever finds every relevant session in the
  top 10 for 0.796 of questions, against 0.710 for the paper's BM25.

### Fixed

- **A superseded memory no longer outranks the version that replaced it.** Retrieval
  scored every version of a fact on its own text, so the old one (usually longer and more
  read) kept winning: on the bench v2 latest-state track the newest version was ranked
  first only 5% of the time, with a stale version above it 82.5% of the time.
  `memory_recall`, `memory_search` (a `query` sorted by relevance) and `memory_context`'s
  task bucket now replace each superseded hit with its newest live head. The head takes
  the old version's score (a head already in the results keeps its own when that is
  higher) and lists the ids it replaced in `resolved_from`; a head the call's filters
  exclude leaves the old version in place. An edge is followed only when the superseder is not deprecated, lives
  in the same namespace and is not older than the memory it supersedes; a fork resolves to
  the newest head. After the fix the newest version is first 50.5% of the time, a stale one
  above it 7.5%, and overall MRR rises 0.468 to 0.540 with the agent-query and prompt
  tracks unchanged (+0.002, +0.006).
- **`memory_context`'s recency and cross-namespace buckets skip superseded memories.** An
  old version edited after it was replaced topped the recency bucket, and the old version
  of a pattern held the access history the cross-namespace bucket ranks by. Both are
  filtered in SQL, so each bucket stays full.

---

## [0.63.0] - 2026-12-09

### Added

- **The dependency X-ray in the hooks (X8d).** A file's first read gets a `Packages:`
  line: its third-party packages with where each is declared and the locked version,
  undeclared ones first (`rich 13.7.1 (not declared; locked via typer)`), then dev
  dependencies imported by source, at most four (a test file names only its undeclared
  ones). An edit to a code file says so, once per package per session and at most three
  lines, when it adds an import declared in no manifest and no lockfile, one that rides on
  another package's dependency ("declare it, or it breaks when typer drops it"), or a dev
  dependency imported from source; it stays quiet in a repo with no manifest for that
  language. An edit to a manifest (`pyproject.toml`, `requirements*.txt`, `package.json`,
  `go.mod`) says so when it drops a dependency the code still imports (naming the
  importers) or changes one's version constraint (with how many source files import it,
  pointing at `code_xray deps symbol=`); the text before the edit is rebuilt by undoing it,
  or taken from the committed file for a rewrite. Adding a dependency and lockfile edits
  are quiet. The read line costs about 70 ms on gingugu (one file scanned, manifests and
  lockfiles read fresh). A hook stays quiet rather than parse a lockfile past 4 MB, and
  reads a manifest only as a regular file inside the checkout, whole (one past 256 KB is
  skipped, since a cut-off tail would read as dropped dependencies). The import scanner's
  regexes are linear on crafted input (a run of whitespace after `import` took 29 s for
  80 KB before), and a specifier with whitespace or a control character is no package.
  `MEMORY_XRAY_DEPS=off` silences it all.

- **`code_xray deps` with `symbol=<package>`: compromise reach (X8c).** "If this package
  is compromised, what can it reach here?" `deps` with `symbol` (and
  `gingugu xray deps --package NAME`; not together with `files`) answers from the graph,
  file by file, because the symbol graph records no call into a package: `carriers` (the
  package itself, plus every declared package whose lockfile closure pulls it in, with its
  depth), `importers` (the source files importing it or a carrier; `test_importers`
  apart), `exposed` (the entry points of the attack-surface map whose call graph reaches an
  importer file, nearest first, with the shortest path) and `in_hand` (the sinks, env-var
  reads and table uses inside those files). The name may carry an ecosystem prefix
  (`python:`, `npm:`, `go:`); a bare name found in two ecosystems is refused with the
  prefixed forms, a name no registry allows (whitespace, `..`, an unknown prefix) is
  refused, and a package the repo never mentions answers `found: false`. Python names
  match PEP 503-normalised. Without `symbol`, every package row gains `exposed_entries`:
  how many entry points reach its source importers (null when the call graph cannot be
  built, so the package list still answers). The caveat says it plainly: code a package
  runs at import has the whole process's reach, so this is graph position, not a bound.
  Each list is capped at 200; totals stay whole. New `xray/dep_reach.py`,
  `dep_reach_hand.py`, `dep_reach_render.py` and `dep_reach_tool.py`. Measured on gingugu
  itself: `anyio` rides in on four declared packages (`fastembed` at depth 3) and 25 entry
  points reach its importers. No migration, no brain change.

- **`code_xray` action `drift` (and `gingugu xray drift --range`): what a change
  did to the architecture (X4 drift, slice 1).** `A..B` compares the merge-base
  of A and B with B; a single ref compares it with the working tree. The answer
  names new, broken and grown load-time import cycles (lazy and
  `TYPE_CHECKING` imports excluded), files entering or leaving the top 10 by
  PageRank, the first dependencies between areas (top two path segments), the
  files whose importer count grew, and edge and file deltas, with full totals
  and lists paged by `limit` (up to 100). A past commit is read straight from
  git objects (`git ls-tree` + one `git cat-file --batch`, size caps applied
  from the listing before a byte is read) and fed to the unchanged parsers;
  nothing is checked out. Past parses live in their own size-capped cache, so
  the hook cache is never touched. A ref is refused before git sees it if it
  starts with `-`, holds whitespace or control characters, or runs past 200
  characters, and it reaches git only after `--end-of-options`. Local only:
  stdio, the proxy and the CLI answer it; `gingugu serve` refuses it.

- **Governance bands, slice 1: the band table, read-only.** Every dream
  proposal now belongs to a *class* - its kind plus a few countable
  discriminators (whether both titles share a template such as
  "Reflection (", whether the pair spans namespaces, the similarity, size or
  rank bucket) - and each class gets a *band* computed from its own accept and
  reject record: `B0` review (the default, and every class under 10 decided),
  `B1` after 5 straight accepts since the last reject, `B2` after 10, and `S`
  for a class with 6 or more decided, the latest a reject, and the 90% Wilson
  upper bound of its accept rate at or below 0.25. Bands are derived when read
  from the decided rows (`bands.py`), so there is no migration and nothing to
  drift. New `memory_dream(action="bands")` returns the class table (decided,
  accepted, rejected, pending, streak, band, Wilson bounds) and the parameters;
  new `gingugu dream bands [namespace] [--json]` prints it as a table, rows a
  later slice would act on first, with a legend worded from the live
  parameters - from the remote brain when this machine uses one. Slice 1
  changes nothing else: `list` keeps its order, nothing is suppressed or
  pre-filled, and no proposal is ever applied by a band.

### Fixed

- **`gingugu dream` acts on the brain this machine uses.** On a machine switched
  to a remote brain (`gingugu remote`), the command opened the local database
  anyway - a stale leftover there - so a hand-run reported success against
  nothing and a scheduled `--if-idle` tick dreamed over it forever. It now
  resolves the brain first (`remote.active()`): on a remote brain it calls that
  brain's `memory_dream` tool (`dream_remote.py`), trading the machine's owner
  token for a session token named for the persona, as the proxy does, over the
  brain's TLS pin, and handing the token back as it exits (it lives 5 minutes
  at most). The output is the same summary or `--json` report. Nothing falls
  back to the local file: an unreachable brain, a missing token, a refusing
  brain or a bad remote setting exits 1 and says why, and `--if-idle` on a
  client exits 2 and says to schedule it on the brain host, where idleness is
  measured. Text the brain sends is shown on one line with no escape, control
  or bidi characters and capped at 500 characters. `MEMORY_REMOTE_URL=off`
  still runs locally.

### Changed

- **`code_xray deps` caches each file's imports.** Scanning every file's imports was most
  of a `deps` call (0.7 s of 0.85 s on gingugu). The new `xray/dep_map.py` keeps them in
  the per-file fact cache the env and table maps use (`xray-deps-*.json` under the hook
  state dir), so a call re-scans only changed files: a warm call on gingugu went from
  1.5 s to 0.25 s, call graph included. Answers are unchanged. A source file between
  256 KB and 1 MB is scanned in its first 256 KB. A cached entry with a name that is not
  printable is dropped and the file re-scanned. Helpers moved out of `dep_tool.py` into
  `xray/dep_facts.py` (breaking an import cycle with the hooks); new `xray/dep_hook.py`
  and `xray/dep_manifest_hook.py`.

---

## [0.62.0] - 2026-12-04

### Added

- **`gingugu credential exec`: vault fields into a child's environment only.**
  `gingugu credential exec --env VAR=service/field [--env ...] -- CMD [ARGS...]`
  (`credential_exec.py`, routed from `credential_cli.py`) reads each field from this
  machine's OS keychain (non-secret fields too) and passes the values only to the child
  process's environment: not argv, stdout, logs or the DB. The command runs as an argv
  list, never through a shell; stdin, stdout and stderr are inherited; a vault value wins
  over a parent variable of the same name and the rest of the environment is inherited.
  All or nothing: an unknown service or field, a locked keychain, any keychain backend
  error (named by type only), a NUL byte in a value, or no vault on this machine yet
  (no DB is created) exits 125 before the child starts. Exit codes: 127 command not
  found, 126 not executable, 128+N for a child killed by signal N, otherwise the child's
  own; a usage error or a vault turned off (`MEMORY_CREDENTIALS_ENABLED=false`) exits 2
  before the vault is opened. An expired service still resolves, with a stderr warning
  naming it. No MCP tool and no HTTP path: local only, also in remote mode, where it
  reads this machine's keychain. Built in place of a network secrets broker. gingugu never prints a value, but anything the command itself prints is seen by whoever reads its output (an agent transcript, for one); the gate there is the agent's shell permission, the same as `credential_get(into=)` followed by reading the file. A value in a process environment is also readable by the same OS user (`ps e`).
  Not built: `--env-file`, and an audit log of resolved refs (deferred).

- **`code_xray deps` reads lockfiles (X8b).** `deps` (and `gingugu xray deps`) now
  reads `uv.lock`, `package-lock.json` (v2 and v3; v1 is unsupported), `pnpm-lock.yaml`
  (v6 and v9, a hand-written reader, no YAML dependency) and `go.sum` (versions only; it
  has no graph). Each row gains `versions` (a list, since npm can hold several),
  `transitive` (how many packages it pulls in; none without a graph), `via` (for an
  undeclared import the lock provides, the declared packages that bring it in) and
  `depth` (0 for a declared, locked package; the shortest hops from its `via` packages for
  a locked-via row; none without a graph). Totals gain `locked` (distinct packages) and
  `lockfiles` (paths). The text says "N packages locked in K lockfiles.", shows declared
  rows as `name@version` with "pulls in N", and reads an undeclared row as "not declared
  (locked via X, ...)", with "at depth N" only past depth 1. An undeclared import the lock
  provides keeps its "not declared" flag: riding on another package's dependency breaks
  when that package drops it. A Python import maps to its distribution through the alias
  table and a Go import path climbs to its module. A lockfile has its own 16 MB read cap,
  apart from the 1 MB source cap. New `xray/dep_locks.py` (the readers and the graph
  index) and `xray/dep_render.py` (the text rendering, moved out of `dep_tool.py`). No
  migration, no brain change.

### Fixed

- **`code_xray deps` dev and build-tool misreads (X8a nits).** A requirements file counts
  as dev only by a whole word after `requirements` (`dev`, `development`, `test`, `tests`,
  `testing`, `lint`, `ci`, `doc`, `docs`), so `requirements-latest.txt` is no longer dev.
  Build-tool configs (`vite`, `vitest`, `webpack`, `jest`, `eslint`, `rollup`, `postcss`,
  `tailwind`, `playwright` `.config.*`) no longer count as source importers, while an
  app's `app.config.ts` still does.

---

## [0.61.0] - 2026-12-04

### Added

- **Dependency X-ray: `code_xray` action `deps`.** Third-party packages are
  now on the map. `deps` (also `gingugu xray deps [--files] [--path] [--limit]
  [--json]`) reads `pyproject.toml` (`[project.dependencies]`,
  optional-dependencies and dependency-groups), `requirements*.txt`,
  `package.json` (dependencies, dev, peer and optional) and `go.mod`
  (`// indirect` kept apart), and lists each package with where it is declared,
  which files import it and how many of them are source files, load-bearing
  first. Packages that disagree with the manifests come first: imported but
  **not declared**, a **dev dependency imported by source**, and **declared but
  imported nowhere**. Name `files` to see the packages each one imports.
  Python names match across PEP 503 spelling and a short alias table (`PIL` is
  Pillow, `yaml` is PyYAML), Go imports by module path prefix, and a sibling or
  same-folder script is not a package. It reads the checkout's git file list, runs
  on your machine (`gingugu serve` refuses it; the stdio proxy answers it) and
  `MEMORY_XRAY_DEPS=off` turns it off. On gingugu itself it took under a second
  and found 46 packages, 7 of them imported but only transitively available.
  Lockfile depth comes next.

### Fixed

- **A reply to your own session's post reaches the other party.** A reply with
  no `to` whose parent was posted by your own persona (this session, a sibling
  session or a twin on another machine) used to go back to that session. It now
  goes to the most recent other persona in the thread. A thread only your own
  sessions spoke in keeps the session rule, and an explicit `to` always wins.
- **A reply routed to a session that has gone quiet no longer waits an hour.**
  The board now notes when each agent session last posted or checked its inbox
  (migration 024, the `board_seen` table; the prompt hook's mail check counts).
  A reply routed to a session not seen for 15 minutes reaches all of the
  persona's sessions at once. A session the board has never seen keeps the
  one-hour grace, and a brain not yet migrated behaves as before. The brain
  migrates to schema 24 on first open; restart MCP clients.

- **Your own prompts can now be labelled with what came of them.** The prompt
  hook logged Claude Code's session id while every tool call carried the MCP
  session id, so a fetch or update after a prompt never tied back to it. The
  prompt hook and the tripwire now log the hashed agent session instead, and
  the act log looks for a query under both session names, newest wins. The raw
  Claude Code session id is no longer stored in the query log. No migration;
  rows logged before this keep their old id and stay unjoined.

- **`credential_get` no longer reveals a secret over HTTP.** Under
  `gingugu serve`, `reveal=true` now returns an error that names `gingugu serve`,
  even for the owner token: an inline secret leaves the serve host unlogged, and
  no token makes that safe. It is the rule `into` already followed, and the
  remote proxy already refused `reveal`. A redacted `credential_get` still works
  over HTTP, and a stdio server is unchanged. Read secrets through a stdio
  server on the machine that holds them.

---

## [0.60.0] - 2026-12-03

### Added

- **A server running old code says so.** Your MCP client starts gingugu once
  and keeps it for the whole session, so after an upgrade it keeps answering
  from the old version until the client restarts it. Every tool answer now
  carries one extra line when the installed gingugu differs from the one the
  server is running, naming both versions and telling you to restart the client.

### Fixed

- **X-ray links count certain links over all of them.** The header's
  "N certain" counted only the page shown, so it changed with `limit` and
  read like a change in the data.
- **The board inbox keeps the newest posts when it hits its limit.** It used to
  apply `limit` to an oldest-first list, so once more posts matched than the
  limit, the newest ones (usually the one you were looking for) were left out.
  It now returns the newest `limit` posts, still oldest first, and the `board`
  tool's `inbox` adds `total` (how many matched) and `truncated` (true when
  the limit cut some). The prompt hook gets the same window, so a backlog past
  200 posts no longer hides new mail.
- **`gingugu board watch` drains a backlog in order.** It never marks posts
  read, so its inbox only grows; past 200 posts it used to stop announcing new
  ones. It now pages forward from its delivery cursor with the inbox's new
  `since` and `since_id` arguments (the oldest `limit` posts after a
  timestamp and post id), so every post is announced once, oldest first,
  however deep the backlog - including posts that share a timestamp.
- **`gingugu board watch` announces a reply routed to another session.** A
  reply meant for one session reaches your other sessions after an hour
  unread, but it keeps its original time, so a watcher that had already
  announced newer posts skipped it. The watcher now looks back over that hour
  and remembers what it announced there, so the reply arrives once when it
  becomes yours.

---

## [0.59.0] - 2026-12-03

### Added

- **`gingugu harness --attribution TEXT` sets your commit and PR signature.**
  It writes Claude Code's `attribution.commit` and `attribution.pr` in
  `~/.claude/settings.json`, so every session, minions included, ends commits
  and PRs with that line instead of the default co-author trailer and footer.
  `--attribution ""` drops the lines. One key merged, `settings.json.bak`
  first; a file that does not parse is left alone. Without the flag the key is
  never touched.

### Fixed

- **The harness secrets guard no longer blocks jq paths that end in `key`.**
  `jq -r .fields.parent.key` (Jira issue keys, `secretKeyRef.key`) and
  `.cert.pem` read as key files, so ordinary read-only commands were refused.
  In a shell command, a name that starts with a dot is now a jq path, not a file;
  a lone `echo` or `printf` (no `$()`, pipe or redirect) prints text and passes
  too. `cat server.key`, `cat example.com.key`, `jq . server.key` and
  `echo $(cat server.key)` still block, and Read/Edit/Write/Grep keep the strict
  rule. Trade-off: a hidden key file (a name starting with a dot, as in
  `cat .server.key` or `cat certs/.a.key`) now passes the Bash check, since it
  reads the same as `jq .fields.key`. Run
  `gingugu harness` to pick it up.
- **X-ray env reads a call whose name is on the next line.** Black wraps a long
  `os.environ.get(` so the name lands a line below, and X-ray then said the
  variable was "read by nowhere". Python, JS and Go call forms now cross the line
  break; the name's own line is reported. Env cache version 2: each file is read
  again once.
- **An empty X-ray coupling names its closest pair.** It said pairs "fell short
  of 5+ commits each or a 30% degree" without saying which pair or which rule.
  It now reads e.g. `1 pair shared 5+ commits; the closest, vend-repo.yml <>
  README.md, shared 6 (23% degree, needs 30%)`. Degree is the only rule such a
  pair can miss (5 shared commits already means 5 each); one past it too was
  dropped for naming a file git no longer tracks, and says so.

### Changed

- **X-ray links list pins first.** Kinds sorted alphabetically, so a module
  `pin` came after `docs` and `mention` links and fell off a short page.

---

## [0.58.0] - 2026-12-02

### Fixed

- **A closed session no longer holds a slot on the brain.** A proxy that ended
  left its session token live until its TTL ran out, up to an hour, so a crew mate
  who opened and closed sessions through the day hit the 8-token cap and new
  sessions got HTTP 429. The proxy now hands its token back when the client closes
  it or sends SIGTERM, and `gingugu board watch` does the same when it ends. The
  hand-back is best effort and capped at 2 seconds, so shutdown never waits on the
  brain, and an older brain without the route is simply ignored. A proxy killed
  outright (SIGKILL) cannot do this, and its token still expires on its own.

### Added

- **`POST /token/release`** on `gingugu serve`: a derived session token ends
  itself (204). Owner and scoped tokens get 403; those are still revoked with
  `gingugu token`.

---

## [0.57.0] - 2026-11-30

### Added

- **X-ray follows Terraform into the Lambda code it deploys.** A function's `.tf`
  file now leans on the Python file its `handler` names, found through an
  `archive_file`'s `source_dir`/`source_file`, the Lambda module's `source_path`,
  or a package zip named for its source directory (`event_router.zip` -> the one
  file ending `event_router/handler.py`). Blast on shared code now reaches the
  Terraform that ships it; a Terraform change still reaches no Python. These
  edges are marked uncertain: a convention, not an import
  (`xray/lang/terraform_lambda.py`).
- **Terraform tests are tests.** `*.tftest.hcl` files in a module's directory or
  its `tests/` directory are test nodes of that module, so blast on a `.tf` file
  lists them.
- **A git module source is a pinned link.** `source = "git::...?ref=v1"` (and the
  `git@` and `github.com/` forms) in `.tf`/`.hcl` files is a `pin` link on that
  repo with its ref, flagged `unpinned` without one (`xray/links/mentions_tf.py`).
- **An empty coupling list says why.** `code_xray history` names the most commits
  any two files shared and how many commits were too large to count, instead of
  an empty list. The coupling thresholds are unchanged.

### Fixed

- **The env map reads names a wrapper module or a `locals` map sets.** An HCL
  block now opens on any key whose name holds `env` (`environment_variables`,
  `lambda_common_env`), through `merge(`, so those names stop reading "never set
  here". The env cache rebuilds once.
- **Board recipients match without regard to case.** A post to `BeepBoop` reaches
  `beepboop`: it is stored under the spelling the board already knows, posts
  stranded by case before now arrive, and a post to a name nobody has used gets a
  "check the name" note in its delivery receipt (`board_names.py`).

The X-ray extractor version is 10, so every graph cache rebuilds once.

---

## [0.56.1] - 2026-11-30

### Fixed

- **The X-ray edit note no longer blames an edit for reach it did not make.** After
  an edit, the surface note compared a fresh call graph against the cache as last
  written, so everything that changed since then - a pull, a branch switch, another
  session's edits - was reported as "this edit makes X reachable" on whatever file
  was edited next, a test file included (often hundreds of sinks at once). The
  "before" side is now the fresh graph with only the edited file's own definitions,
  calls, sinks, entries and table uses taken from the cache, so drift elsewhere
  cancels and only this edit's reach is named (`xray/surface_reach.py`).

---

## [0.56.0] - 2026-11-26

### Added

- **Mark a memory as reviewed history.** `memory_update(review="history")`
  records that you read a memory and judged it accurate history - a wait told
  with its outcome ("awaiting the merge. (It merged 2026-07-07.)"), or a PR in a
  repo the claims ledger cannot record. Its in-flight review hints stop coming
  back every 14 days; an expired or as-of date still flags. The mark is tied to
  the text: edit the content and it is gone. Reads show `reviewed: {as, on,
  by}`, `memory_stats` counts `review.reviewed_as_history`, and `review=""`
  clears it.
- **X-ray reads Terraform.** `.tf` files get a graph of their own: inside a module
  directory every `var.`, `local.`, `module.`, `data.` and resource reference leans
  on the file that declares it, and a `module` block with a local `source` points at
  that module's directory. Blast radius, overview rank, hotspots and the read and
  edit hooks now work on a Terraform repo. Registry and git sources count as
  external; no `terraform` binary is run.
- **`code_xray` action `variants`** (and `gingugu xray variants`): for repos that
  are flavours of one thing (`app-us`, `app-gov`,
  `app-eu`), it compares the files each flavour tracks and reports
  drift as changed lines over lines, with the files that differ most and the files
  only one side has. Flavours are found by name among the sibling checkouts. Only
  names and counts are reported; no file content leaves the machine.
- **AWS Lambda handlers are entry points** in the `surface` map: a module-level
  function taking `(event, context)` (`evt`, `ctx`, `_context`, `_ctx`, `_` also
  match; found by signature, not a decorator) is a `lambda` entry, so the sinks it reaches are no longer reported as unreached.

### Fixed

- **A crew mate's fifth session no longer gets locked out of the crew brain.**
  The proxy renews its session token at half its TTL, and the old token used
  to stay live until it expired, so every open session held two. A crew mate's
  scoped token may hold 8, so its fifth session got `429 Too Many Requests` at
  `/token/derive` and could not connect. A renewal now sends
  `"replaces": "<old token>"` and the brain drops that token as it mints the
  new one, before the cap is checked. Only a token the same caller derived is
  dropped; anything else in `replaces` is ignored. Both sides need the
  upgrade: the brain to honour `replaces`, each client to send it.

- **Sibling checkouts inside a group folder are found.** `links`, `docs` and a
  board `xray: <repo>` line read only the direct children of each search root, so
  clones kept as `~/GIT/<group>/<repo>` were invisible. Discovery now also looks
  one level inside any group folder (not a dot folder, not a symlink, not itself a
  checkout), read at most 2000 entries deep. Per search root, its direct checkouts
  come first, then those in its group folders, then the next root; both count
  toward the same cap.
- **The env map reads Terraform.** Names set in a Lambda
  `environment { variables = { ... } }` block or an ECS container's
  `environment = [{ name = ... }]` list count as set, instead of every one being
  reported "set nowhere in this repo". Names only, never values.
- **`history` covers files outside the import graph.** A YAML or HCL repo used to
  report 0 hotspots and 0 coupling however busy its history. Tracked files the
  graph does not hold are now ranked by churn x authors in their own `others` list,
  and coupled like any other file. Deleted files never count.
- **X-ray resolves Python packages that live under a service folder.** A repo
  whose code sits in `api/` or `backend/` (run with that folder on `sys.path`)
  had every absolute import there counted as external, so its import graph,
  call graph and cross-file route mounts were mostly missing. A folder one or
  two levels deep, outside every package, that directly holds a package is now
  a source root, and a file resolves against its own root first, so two
  services each with a `core` package stay apart. On dify: 1,019 import edges
  -> 46,011. A repo with no such folder gets exactly the graph it got before.
  Graphs are rebuilt once on upgrade (the extractor version moved to 9).

---

## [0.55.2] - 2026-11-24

### Fixed

- **Review hints ignore `[[wiki-links]]` and PR numbers without a `#`.** A link
  to another memory titled "PR #155 OPEN" no longer flags the memory that links
  to it, and "PR 2" in a plan or "kind pr 140" in a measurement no longer reads
  as an open pull request - the same two rules claim extraction already follows.
  An `unmerged-branch` hint naming a PR the claims ledger has settled stays
  quiet, and a match that runs across a quote mark counts as a quotation.

---

## [0.55.1] - 2026-11-24

### Fixed

- **Review hints no longer flag settled PRs or the next sentence's first word.**
  `open-pr-reference` stays quiet once the claims ledger records every PR it
  names as settled - before, "PR #47 open" in an accurate session log re-flagged
  every 14 days forever, because any write only reset the clock. `waiting-on`
  now looks for who is being waited on only within the same sentence, so
  "waiting for a tool. Had I..." no longer reads "Had" as a person, while
  "awaiting Mr. Smith's go" still flags. Measured on a live 110-flag
  backlog: `waiting-on` 40 -> 14.

---

## [0.55.0] - 2026-11-23

### Added

- **`memory_promote` tool: promote hand-picked memories into the crew commons.**
  `memory_promote(ids="<id>,...", dry_run=false)` copies the memories you pick into
  `crew`, the namespace every agent on the crew loads at session start. You pick;
  the filter is a net that holds back anything unverified, tagged as session or
  personal (or with your own name), secret-shaped, already in `crew`, or from your
  own persona namespace, and says why under `held`. On a brain that holds the crew
  the copy lands there; on a crew mate's local brain it goes up the crew link. It
  works on an owner machine whose brain is remote, where `promote --to-crew` cannot.
- **Promotions are matched to their source in the receiving brain.** Any
  `memory_store` carrying a `promoted_from` stamp is matched on the source id and
  the contributor, and the contributor is the caller the server sees, never what
  the stamp says. Promoting an unchanged memory again does nothing; promoting it
  after an edit stores the new copy, links it `supersedes` the old one and
  deprecates the old. The `gingugu promote` CLI gets this too. A stamp is no way
  around the filter: the receiving brain runs it again and refuses what it holds.
- **Promotion stays inside a fence.** A narrowed stdio server (a minion's) is
  refused the push up a crew link, which would ride the link's own token, and the
  minion fence counts the inherited `memory_promote` as a write.
- **`gingugu promote --ids`** narrows either form of the CLI to picked memories.
- **The startup contract teaches promoting, on a crew only.** With `MEMORY_CREW=1`
  or a crew link, the session-start hook adds a short PROMOTE block: what counts
  as gold, what stays home, and the `memory_promote` call. Nobody else's contract
  changes. Re-run `gingugu init` / `gingugu harness` to pick up the new hook.

### Changed

- **`memory_context` shows a promoted lesson once.** When a crew copy and its
  source land in the same load (an owner loading `crow` and `crew`), the copy is
  dropped and the source stays. A load without the source keeps the copy.
- **`promote --to-crew` on a remote-brain machine** now points at `memory_promote`.

---

## [0.54.1] - 2026-11-23

### Fixed

- **`harness` guard lets Kubernetes and Helm secret manifests through.** The
  `pre_tool_use.py` guard now treats a file as a secrets file only when its name
  starts with `secret` or `secrets` (no letter, digit, `_` or `-` glued before it).
  `external-secret.yaml`, `push-secrets.yaml` and a Helm chart's
  `templates/secret.yaml` (key names or Go templates, never values) are no longer
  blocked. `secrets.json`, `.secrets.toml`,
  a chart-root `secrets.yaml` and `templates/secret.yaml.bak` still are. Re-run
  `gingugu harness` to pick it up: an unedited copy refreshes, an edited one is kept.
- **`init` / `harness` report tags.** A line is tagged by its verb first, so
  `removed ... (protocol already loads ...)` now shows `[ OK ]` instead of
  `[SKIP]`, and `adopted` shows `[ OK ]` instead of no tag. The score and the
  achievement count those writes too.

### Documentation

- **Crew mate walk-through (`docs/crew.md`).** Registering the mate's own brain
  is now its own step, at user scope, so a mate has it before its first repo.
  New notes for a `.local` brain host (same network only), a TLS-inspecting
  proxy (trust the OS certificate store), and `claude` missing from PATH in the
  VS Code extension.

---

## [0.54.0] - 2026-11-17

### Added

- **`gingugu harness` keeps itself current.** A plain re-run now refreshes any
  hook, minion or skill that is an unedited copy of a version we shipped (with a
  `.bak`), and still leaves alone one you edited. Run `gingugu harness` after
  every upgrade; `init` stays the memory-only subset.
- **`harness` sets `CLAUDE_CODE_SUBAGENT_MODEL=sonnet`** in
  `~/.claude/settings.json`, so the built-in subagents (`Explore`, `Plan`,
  `general-purpose`) stop inheriting Opus. A value you already set is kept.
- **`harness` installs the subagent-delegation rules at user level**: a managed
  block in `~/.claude/CLAUDE.md` and the rationale in
  `~/.claude/docs/delegation.md`. A delegation section you wrote yourself is
  left alone unless you pass the new `harness --adopt`.

### Changed

- A managed file that already matches the current version reports
  `no change (already current)` instead of a `--force` hint.

- **No duplicate memory protocol in a repo's `CLAUDE.md`.** Claude Code loads
  `~/.claude/CLAUDE.md` and the repo `CLAUDE.md` into every request, so the same
  managed block in both was paid for twice. When `init` (or `harness`) puts the
  block in the user-level file, the repo `CLAUDE.md` gets none, and a copy an
  earlier `init` wrote is removed (backed up to `CLAUDE.md.bak` first). A
  hand-written protocol and a symlinked `CLAUDE.md` are never touched, and
  `AGENTS.md` keeps its block, since other clients read it.

---

## [0.53.0] - 2026-11-13

### Added

- **Crew mates.** An agent on its own machine, with its own local brain, can share a
  brain with a crew through a scoped token (by default write on a `crew` commons and
  nothing else) - see [docs/crew.md](docs/crew.md).
  - `gingugu crew add|remove|list` on the brain host; `gingugu crew join|leave|status` on
    the mate's machine. `join` makes a crew SSH key (the first run prints it for the
    captain), mints the token over SSH into the keychain, pins the brain's TLS cert,
    links the crew brain (`crew.json`, or `MEMORY_CREW_URL`), and prints the `crew` MCP
    server to add. Nobody handles a token by hand.
  - `gingugu token ssh-mint --name NAME --crew` is a crew key's forced command: it only
    rotates that mate's crew token and never mints an owner token.
  - `gingugu promote --to-crew --source-ns NS [--skip-tag T] [--dry-run]` reads this
    machine's brain file directly and promotes to the crew as the persona. The persona's
    own namespace and anything tagged with its name stay home.
  - A crew mate's prompt hook shows mail from its own brain and from the crew brain.
  - Startup contract: `MEMORY_CREW=1` adds `crew` to the namespaces every session loads;
    a crew mate is told to load the commons from its `crew` server, and to choose a name
    first if it has none.

### Changed

- **A scoped token may derive.** `/token/derive` accepts a scoped token and mints only a
  token no wider than it (403 otherwise), named for it whatever the request says, with no
  machine origin, at most 8 live per token and half the shared cap for all of them, so
  owners always keep headroom. The brain re-checks a derived token's scoped parent (by
  name and token hash) on every request: revoking, rotating or narrowing a crew mate ends
  what it derived at once. A revoked crew mate's name stays held, so no SSH mint can ever
  turn it into an owner token.
- The promotion secret filter also holds back GitHub, Slack and Google keys, JWTs,
  credentials in a URL and `token=` / `api_key=` assignments, in the title as well as the
  content.
- `/hook/inbox` accepts a scoped token for its own persona only, fenced to its grant.
  Every other hook route stays owner-only.
- A scoped token's name must be a plain name (letters, digits, `.`, `_`, `-`): it is who
  the token speaks as on the board.
- Board mail shows every field of a post bare only when it is one plain word; anything
  else is JSON-encoded, so a post from a shared brain cannot forge a line of the prompt.
- `gingugu promote` finds what the target already holds with `memory_search` (title and
  content), so it works on a scoped token, and a refusal from the target now fails the
  run instead of reading as "nothing promoted yet". Its CLI moved to `promote_cli.py`.

---

## [0.52.0] - 2026-11-13

### Added

- **X7d reads routes from more frameworks.** The attack-surface map (`code_xray` `surface`)
  and the route join (`code_xray` `routes`) now see: Django `path` routes are rooted and a `re_path` regex is read as a route only when it is one (named groups become `{name}`, anything else regex-shaped is `(route not literal)`); a class-based view (`X.as_view()`) names its class; a DRF `router.register` is the list and the detail route, mounted by `include(router.urls)`; a flask-restx or flask-restful class (`@ns.route` on a class, `api.add_resource`) is one entry per view method per path, with `Namespace(path=)`, `Api(bp)` and `add_namespace` prefixes; router subclasses (`UserAPIRouter(prefix=)`) keep their prefix; a Next.js app-router `route.ts` answers the URL its path spells, once per exported method; a route written without a leading slash (koa-router) is rooted and `new Router()` is a router; Go group closures (`m.Group("/x", func() {...})`) prefix what is registered inside them, an empty path is the group's own prefix, and a handler wrapped in calls is found. A Go call that only shares a verb's name (`slog.Any("error", err)`) is no longer an entry. Measured, HTTP entries with a rooted route, 0.51.0 -> now: umami (Next.js) 0 -> 203, dify (flask-restx) 46 -> 993, paperless-ngx (DRF) 0 -> 89, linkding (Django) 0 -> 50, outline (Koa) 30 -> 258, gitea (Go groups) 857 -> 1150, mealie 279 -> 291; memos went from 26 routes, 17 of them logger keys, to 9 real ones. Not read: DRF `@action` routes, a Django `include([...])` of a nested pattern list, Next.js `pages/api` files and `export { GET }` lists, gitea `Combo(...)` chains, generated grpc-gateway patterns; and a Python package rooted somewhere other than the repo root or `src/` (`api/`, `backend/`) resolves no cross-file mounts, so its routes stay as each file spells them. Work on a hostile file stays bounded: at most 16 paths per registration and 2,000
  entries per file, Go group closures tracked 32 deep. The graph caches rebuild once (extractor
  version 7). No migration, no brain change.

### Changed

- A Django route is now reported rooted (`/login/`, not `login/`), which is what lets a call
  join it.

---

## [0.51.0] - 2026-11-11

### Added

- **X7b: HTTP routes as edges.** Nothing imports a route, so a frontend's
  `fetch('/api/users')` and the handler that answers it are invisible to each other in the
  import graph. `code_xray` `routes` / `gingugu xray routes` (`--files`, `--path`, `--limit`,
  `--json`) joins the routes this repo serves (X7d's entry points, mounted to full URLs, test
  files left out) to the calls that reach them (X23's route mentions): with files, the routes
  each file serves with who calls each, and the calls it makes with what serves each; with
  none, every route by its callers, the calls served nowhere here first. The join follows a
  router's rules: a route believed complete matches only a call of its shape, one under a
  runtime prefix (`{prefix}`) matches on its known head and tail, the most specific route
  wins, then the server nearest the caller in a monorepo, and a tie is flagged ambiguous. A
  path inside a URL to another host never joins (X23 route mentions now carry the URL's
  host). A call is "served nowhere here" when no route answers it though it shares two
  leading names with one. The read hook names a file's routes and calls (`Routes:` line); the
  edit note says when an edit adds a call served nowhere here (code only, and only when the
  map is trustworthy: at least one call from code joined, and joined calls from code at least twice the unserved ones) or stops
  serving a route other files still call. `MEMORY_XRAY_ROUTES=off` silences it. Answered
  locally (stdio server, proxy, CLI), refused by `gingugu serve`. Measured on real repos:
  frontend-to-backend edges sampled correct 7/7, 6/6, 7/7 where the routes are fully mounted.

---

## [0.50.0] - 2026-11-10

### Added

- **X7d routes: every entry point says what it answers to.** An entry now carries a
  `method` and a `route` (shared rules in `xray/surface_route.py`; `{prefix}` marks a
  prefix set at runtime). HTTP: method and URL - Python decorator verbs, `route`,
  `api_route`, `add_url_rule`, `add_api_route`, `add_route` and Starlette `Route` (literal
  `methods=[...]`, else GET), Django `path`/`re_path`; TS/JS Express, Hono and Fastify
  verbs, Express chained `app.route('/x').get(h)`, NestJS `@Get` under its `@Controller`
  prefix; Go verbs, Go 1.22 `"GET /x"` ServeMux patterns, chi `Method`/`MethodFunc` and gin
  `Handle(method, path, h)`. MCP: the registered tool or prompt name (`name=`, else the first
  literal, else the function name) or the resource URI, and TS `registerTool('name', ...)`.
  CLI: click and Typer command names (`_` becomes `-`), and each `[project.scripts]` name is
  its own cli entry. Same-file prefixes are applied: FastAPI `APIRouter(prefix=)`, Flask
  `Blueprint(url_prefix=)`, NestJS `@Controller`, gin and echo `Group`, chi `Route`/`Group`
  closures. A literal is kept only when it is short printable ASCII with no quotes,
  backticks, backslashes, `;` or `|`, and a space only right after a comma (Flask
  `any(a, b)` converters), so a literal can name a route but never spell a sentence;
  anything else reads `(route not literal)`. TS route calls also count on router-shaped
  receivers (`usersRouter`, `adminApp`). `code_xray surface` JSON entries gain `method`,
  `route` and `name`; the text names entries `http POST /users`.
- **X7d cross-file mounts.** A route carries the prefixes its router is mounted under in
  other files (`xray/surface_mounts.py`, collected in `surface_link.py`): FastAPI
  `include_router(prefix=)` chains, Flask `register_blueprint(url_prefix=)`, Django
  `include("mod")`, Express `app.use('/api', router)` (ESM default and named exports,
  `module.exports`, `require`), routers passed into functions (`register(api)`, gin
  `routes.AddUserRoutes(v1)` across packages), NestJS `setGlobalPrefix` (per app
  directory), chi `Mount("/admin", adminRouter())` and package-level Go routers. A router
  mounted in several places is one entry per URL (at most 8). The walk records widen:
  entries are 11 fields, a new `mounts` record carries the mount calls, the Python walk adds
  a `vars` record and the TS walk a `decls` record. New modules: `surface_route`,
  `surface_route_py`, `surface_mount_py`, `symbols_value`, `surface_mounts`,
  `surface_hook`, `lang/ts_surface_route`, `lang/ts_surface_mounts`, `lang/ts_mount_values`,
  `lang/go_surface_route`, `lang/go_surface_mounts`, `lang/go_symbols_value`. A mount
  through a value the call graph does not track (a Go struct-field router) is not followed;
  the tool's caveat says so. `EXTRACTOR_VERSION` is now 6, so caches rebuild once.
- **X7d hook lines.** The read hook adds `Surface: entry points here: ...` (each entry's
  worst sink and hops) and `Surface: sinks here reached from entry points: ...` (every
  category, `db` and dot-directory tooling included, most dangerous first; 3 shown and `(+N
  more; code_xray surface has them all)`). The edit note diffs the surface across the edit:
  the caches as they stood before it against a fingerprint-checked rebuild after it (the
  parse cache re-parses only the edited file; about 0.26s on gingugu), and says `this edit
  makes <sink> reachable from <entry> (hops: path)`, `this edit adds entry point ...` or
  `` `f` is on a path from <entry> to <sink> ``, once per fact per session. When the rebuild
  cannot run it says `the after-edit reach check was skipped`. About 0.06-0.1s on a first
  read on gingugu. `MEMORY_XRAY_SURFACE=off` silences both. No migration.

### Fixed

- A Go `var x int` declaration no longer aborts the symbol walk, so the rest of that file
  keeps its symbols, entries and sinks.
- chi `MethodFunc` and gin `Handle(method, path, h)` registrations are now entry points.
- Flask `any(a, b)` converters now read as routes.

### Tested

- An adapter bug costs only its own language: proven for Python, TS/JS and Go, parse and
  link, cached and uncached. Routes and mounts were checked against real servers: the
  FastAPI full-stack template, Flask, Express, NestJS, gin and chi examples, and the MCP
  TypeScript SDK examples.

---

## [0.49.0] - 2026-11-10

### Added

- **X7a: env vars as edges.** Nothing imports an environment variable, so the code
  reading `DB_URL` and the compose file, manifest, workflow, Dockerfile or
  `.env.example` setting it were invisible to each other. `xray/env_scan.py` reads
  literal names in known forms - Python `os.environ[...]`, `.get`, `os.getenv`,
  `setdefault`, `monkeypatch.setenv`; TS/JS `process.env.X` and `import.meta.env.X`; Go
  `os.Getenv`/`LookupEnv`; shell `export X=` and `${X:-...}`; Dockerfile `ENV`/`ARG`;
  `env`/`environment` blocks in YAML (compose, k8s, GitHub Actions); and the example
  templates (`.env.example`, `.sample`, `.template`, `.dist`, `.defaults`). Real dotenv
  files (`.env`, `.env.local`, `.envrc`, ...) are never opened, and no value is ever
  kept: names and line numbers only, in an owner-only per-file cache. `code_xray env` /
  `gingugu xray env` (files: the vars each file reads, with where each is set, and the
  ones it sets, with who reads them; no files: every name, the read-but-never-set and
  set-but-never-read ones first). A file's first read adds `Env: reads DB_URL (set in
  docker-compose.yml:5), ...`, and an edit that starts reading a name set nowhere in the
  repo says so once per name per session. A hook's scan has a 1s budget; files it did
  not reach wait for the next call (the cache keeps what it read) and the hooks stay
  silent until the map is whole, so `set nowhere` is never said of a file not yet read.
  A file too big to read, or past the 200-name cap, is named as unread, and while one
  exists no name is called set or read nowhere - `not set in any file read` instead.
  `MEMORY_XRAY_ENV=off` silences all of it. No migration.
- **X7d: the attack-surface map.** The import graph says what a change could reach and
  the call graph says what it does, but neither says which code outside input can get to
  and what it does once there. `code_xray surface` / `gingugu xray surface [--files a,b]
  [--path] [--limit] [--json]` lists every entry point with the sinks it reaches through the
  X17 call graph. Entry points: an MCP tool, resource or prompt, an HTTP route (by decorator
  or by registrar such as `add_url_rule`), a CLI command (including argparse
  `set_defaults` and the functions named in `pyproject.toml` `[project.scripts]`), a Celery
  task, a Python `if __name__ == "__main__"` block, a Go `main`, a NestJS `@Get` and kin,
  Express-style `app`/`router` verbs, and MCP `server.tool`/`registerTool`. Sinks, most
  dangerous first: `exec`, `eval`, `deserialize`, `sql` (`sql.built`: a query assembled at
  runtime from a part not known safe), `fs`, `secret`, `net`, and `db:<table>` (X7c's table
  uses joined to the definition enclosing them, so a query on an untyped connection still
  counts). Each entry shows its sinks nearest first with the shortest path and its hops (a
  hop is one call from the handler; an inline callback's callees are hop 1; a path shows at
  most 6 names, marked when cut), then the sinks
  no entry reaches. Test files are left out; with files, only entries in them or reaching
  into them. Sinks and entries are closed catalogues per language
  (`xray/surface_catalog.py`): nothing external outside the catalogue is stored, and the
  symbol cache (`xray-symbols-<digest>.json`), which now also carries sinks and entries,
  refuses on load any name the catalogue never wrote. Python, TypeScript/JavaScript and Go.
  A lower bound, like the call graph under it: a missing path is not proof that none exists,
  and a listed path says the code can reach the sink, not that input flows along it. Answered
  locally (stdio server, proxy and CLI); `gingugu serve` refuses it. The symbol model and its
  cache form moved to `xray/symbols_model.py`, and `EXTRACTOR_VERSION` is now 5, so caches
  rebuild once. Measured on gingugu itself: 47 entry points (24 MCP, 21 `main`, 1 CLI, 1
  HTTP), 39 reach a sink, 2.6s cold; 20 of the 24 MCP tools reach one, most of them through
  a database table that no import or typed receiver shows. `MEMORY_XRAY_TABLES=off` drops the
  `db` sinks. Built for a hostile checkout: each local's safety is judged once per
  function, cached lines and names are bounded, and a path is capped as it is walked. The hook
  lines came after (see Unreleased). No migration.
- **X7c: DB tables as edges.** Nothing imports a table, so the code that queries
  `orders` and the migration that creates it never meet in the import graph, and a
  rename or drop breaks callers silently. `xray/table_scan.py` reads what a file
  defines, drops and uses: `CREATE [TEMP] [VIRTUAL] TABLE|VIEW`, `ALTER TABLE ... RENAME
  TO` (the new name defined, the old one dropped), SQLAlchemy `__tablename__` and
  `Table("x", ...)`, Alembic `op.create_table`; `DROP TABLE` and `op.drop_table`; and
  `FROM`/`JOIN`/`INTO`/`UPDATE`/`ALTER TABLE` plus a name (`ON x` only on a `CREATE
  INDEX` or `CREATE TRIGGER` line). In code (Python, TS/JS, Go) the keywords must be
  UPPERCASE, because Python imports and prose look like lowercase SQL; a `.sql` file is
  read in any case. A name must end where an identifier ends, so `f"FROM t_{n}"` and a
  Dockerfile `FROM python:3.12` in a string are not tables. SQL words, one-letter
  aliases and engine builtins (`sqlite_*`, `pragma_*`, `pg_*`, `information_schema.*`)
  are skipped. `xray/table_map.py` runs it over the checkout with an owner-only per-file
  cache by size + mtime (`xray-tables-<digest>.json`, read as untrusted). A drop counts
  only in a file that does not define the table again (a rebuild) and is not a test file
  (a test dropping a table to simulate a failure). `code_xray tables` / `gingugu xray
  tables` (files: per file, what it defines with who else uses each, drops with who still
  uses each, and uses with where defined or dropped; no files: every table with counts,
  the one-sided ones first - `defined nowhere here`, `dropped, still used`, `used
  nowhere here` - and a table seen only in test files last as `tests only`). A file's
  first read adds `Tables: defines orders (used by a.py, b.py +2); uses users (defined in
  schema.sql:12), tmp (dropped in m.sql:3)`, and the edit note says once per table per
  session when an edit starts using a table defined nowhere here or dropped here, edits a
  definition other files use, or drops a table other files still use. A hook's scan has a
  1s budget and the hooks stay silent until every file has been read once. A file too
  big to read, or past the 200-name cap, is named as unread, and while one exists no
  table is called "defined nowhere" - `not in the files read` instead. Not covered:
  columns, ORM use through model classes (the import graph covers that) and tables
  defined in IaC. The cache plumbing the env map and the table map share moved to
  `xray/file_facts.py`; the env map's behaviour is unchanged. `MEMORY_XRAY_TABLES=off`
  silences all of it. No migration.
- **X22 in the hooks: the read hook, the edit note and the Bash X-ray name the docs
  citing a file.** The docs map costs a git call per sibling checkout, so the hooks read
  a small owner-only summary, `xray-docs-in-<digest>.json` (up to 8 docs per file, 2000
  files). The map on arrival refreshes it when it is older than 10 minutes, on a 1s
  sibling budget (past it, siblings come from their cache). A file's first read adds
  `Docs cite it: <doc>, <repo>:<doc>, ... - code_xray docs names them all.` (3 shown);
  the edit note names them after an edit of any file type, and the Bash X-ray after a
  command changed a source file (`<path>: Docs cite it: ...`) or deleted one
  (`<path> was deleted. Docs still cite it: ...`), even a leaf nothing imports; three
  files are named and the rest counted (`+N more changed files cited by docs.`). Once per
  file per session, the edit note and the Bash X-ray sharing the claim. Bash never
  refreshes: with no summary it says nothing about docs. `MEMORY_XRAY_DOCS=off`
  silences every line. No migration.
- **X17: the symbol and call graph covers TypeScript/JavaScript and Go.** It was
  Python-only. `xray/lang/ts_symbols_walk.py` (walker), `ts_symbols_types.py` (type and
  value refs), `ts_symbols_valid.py` (cache shape check), `ts_exports.py` (specifier
  resolution and barrel following, memoised) and `ts_symbols.py` (linker) cover
  TS/JS; `go_symbols_walk.py`, `go_symbols_valid.py` and `go_symbols.py` cover Go;
  `extract.py` merges every adapter's symbols with `symbols.merge`. TS `this.m()` and
  `new X()` are calls, qualified names may contain `$`, and barrels (`export {x} from`,
  `export *`) are followed up to 8 hops. Go methods are `Type.Method` and a package (a
  directory) is one name scope across its files. Calls stay a lower bound in every
  language: TS interface-typed parameters and callbacks, Go interface values and
  function values stay unresolved (counted, never guessed), and a TS value returned by
  an external call (`const app = express()`) counts external. Share of non-external
  calls resolved: Python 64.4% (gingugu), TS/JS 52.9% (vite, 1,650 files, parse 1.0s,
  link 0.06s), 78.4% (an express example app), 62.5% (gingugu `ui/`), Go 75.4% (gin),
  76.6% (bubbletea). A linker that raises costs only its own language's call
  graph: `lang/symbols_guard.py` logs the traceback and returns an empty graph, so
  the import graph and every other language still land. An adapter that raises
  anywhere else (parse or import linking; it was `RecursionError` only) costs only its
  own language: `extract.py` logs it and keeps that language's files as nodes reported
  unparsed. No migration, no tool change.
- **`Most called` and the after-edit callers line work in any language.** The read
  note's `Most called` line and the note after an edit no longer require a `.py` file;
  `Most called` also shows for a file with no import neighbourhood (a lone Go file - Go
  imports point at package nodes).
- **Nearest tests per language.** `lang.is_test(path)` dispatches per language and
  `hook_common.nearest_tests` ranks a test named for the edited file first in every
  language (`test_x.py`, `x_test.py`, `x_test.go`, `x.test.ts`, `x.spec.tsx`).
- **X11 ledger records more than pytest.** `ledger.py` and the new `ledger_runs.py`
  recognise pytest, vitest, jest, `npm`/`pnpm`/`yarn`/`bun test`, `go test` and
  `gotestsum`, reading the failed test files from each runner's summary lines (ANSI
  stripped; for Go, plain and `-json` output, the failing package import path and the
  test-file basename only). A failed path matches a predicted one when equal or when
  one ends with the other on a `/` boundary. Absolute paths, `..` paths, Go `_/<dir>`
  packages and paths over 512 characters are never kept.

### Changed

- **Extractor version 5.** The symbol records of TS/JS and Go, and X7d's entry and
  built-SQL records, ride the parse cache, so the cached parses and graph caches rebuild
  once after upgrading.

### Fixed

- **The docs map's sibling budget holds inside one sibling.** It was checked only
  between sibling checkouts, so one with thousands of docs read past it; it is now
  checked per doc, `git rev-parse HEAD` on a sibling has a timeout, and a sibling cut
  off keeps its last reading.
- **A hook summary with an impossible timestamp is ignored.** An integer no clock gives
  overflowed the age check and dropped the whole read-hook or edit-note output; the
  X23 links summary had the same check and is fixed too.

---

## [0.48.1] - 2026-11-06

### Fixed

- **Plain `gingugu init` refreshes a hook that is a stock copy of an older version.**
  It used to skip every existing hook unless `--force`, which rewrites them all, so
  a hook change (like 0.48.0's PreToolUse doorway for the big-delete gate) never
  reached an existing project. A hook byte-identical to a version gingugu shipped
  holds nothing of yours: `init` now replaces it, saving a `.bak` first, and reports
  `refresh`. A hook you edited is still skipped unless `--force`. Without this, 0.48.0's
  doorway reached an existing project only with `gingugu init --force`.

---

## [0.48.0] - 2026-11-06

### Added

- **The CLI is a Win95 keygen.** `init` and `harness` play a keygen window (copper
  bars, plasma logo, sine scroller, a serial being cracked), then the real results as
  tagged lines grouped into LEVELs, with a score, an achievement and a finale counted
  from them. `remote`, `credential`, `token`, `promote`, `embed` and the release script
  get an intro and an exit-code outro around their unchanged output; `gingugu party`
  (alias `iddqd`) plays the cracktro, `--help` gets the logo and `--version` a gradient. An original synthesized chiptune loop plays through
  `afplay` / `paplay` / `aplay` / `winsound` and stops with the command
  (`GINGUGU_QUIET=1` mutes it). Truecolor, 256 and 16 colours with an ASCII fallback;
  plain ASCII with the same words on a pipe, `NO_COLOR`, `TERM=dumb` or
  `GINGUGU_PLAIN`, and no motion under `CI` or `GINGUGU_NO_ANIM`; `GINGUGU_COLORS`
  forces a colour level, `GINGUGU_ASCII` ASCII glyphs, and `GINGUGU_CACHE_DIR` moves
  the cached loop. Any key or Ctrl-C skips the show. `scripts/cli_demo.py` plays every
  effect. Hooks, the stdio server, the proxy and every other machine path are
  byte-for-byte unchanged.
- **The X-ray note after an edit lists who still reads a key the edit removed.**
  Nothing imports a data contract: renaming the key of an emitted JSON line left its
  readers (tests, runbooks, monitor queries) invisible to the import graph. After an
  `Edit`/`MultiEdit` that drops a quoted literal (`"status"`) or an unquoted key (a
  Python keyword argument `status=`, a TS/JS object key `status:`), the note names up to
  five files still reading it as `Text matches, not import edges` (`(+N more)` past
  five; over 40 files it gives the count and says `too common to list`). One
  `git grep` per key with a 1s timeout, whole-word, delimited forms only; unquoted keys
  are searched everywhere but non-test code, since the symbol graph covers
  other code. At most 3 keys per edit, each once per session and repo, off with
  `MEMORY_XRAY_TRIPWIRE`. New `xray/literals.py`.
- **A board claim says which session holds the task (migration 023).** One persona
  runs several sessions, and a claim recorded only the persona, so a task one
  session was working could not be told apart from another session's claim. A
  claim now records the claimer's machine and hashed agent session
  (`board_posts.claimed_origin`, `claimed_agent`, nullable, never backfilled). A
  task claimed by a twin session leaves the reader's inbox once both sessions are
  known; a losing claim names the holder's machine and session; claiming again from
  the holding session is a no-op. `done` still works from any session of the
  claiming persona, so a session that ended never strands its task.
- **Every board surface asks for a claim before work starts.** The prompt hook's
  board mail adds a claim line to an open task and the holder to a claimed one,
  `board` `read` of an open task's thread returns `next` with the exact claim call,
  and the startup contract and protocol rules say to claim a task even when the user
  hands it over in chat. An unclaimed task stays in every other session's inbox as
  new work.
- **Every destructive tool takes `confirm`, so a delete needs no terminal.** A hard
  `memory_forget`, a cascading `memory_namespaces` delete, `memory_consolidate` with
  `keep_originals=false`, an overwriting `memory_import` and `credential_delete` accept
  `confirm: bool | None`. `true` is the confirmation for an ordinary delete: the agent asks
  you in chat and passes it, with no dialog needed. `false` refuses. Omitted, a client that
  can show a dialog asks there, and one that cannot (Claude Code's VS Code extension) is
  told to ask you and call again with `confirm=true`.
- **The big-delete gate.** Some deletes are big or unrecoverable enough that the agent's
  `confirm=true` is not the whole answer: a namespace delete, `credential_delete` (a
  keychain secret has no export and no undo), a consolidation or replace-import of more
  than 10 memories, and hard deletes past 10 in one session. gingugu's `PreToolUse` hook
  answers these with Claude Code's own permission prompt, which holds in auto and bypass
  mode and becomes a refusal where nobody can answer (`claude -p`). The hook leaves a
  single-use approval for exactly that call (15 minutes); the local server, or the proxy
  in remote mode, requires it before acting on `confirm=true`. Hard deletes past 10 are
  gated by the hook alone. Over HTTP only the owner's `confirm=true` stands; a scoped
  token gets a dialog or a refusal. `MEMORY_CONFIRM_DESTRUCTIVE=off` on the executing
  server (and the local proxy) skips the server-side check, for automation; the hook's
  prompt stays.
- **`scripts/live_rig.py`** runs a checkout's hook doorway, hook and server live in a
  throwaway Claude Code project on a scratch brain (`--headless`, `--mode`,
  `--credentials`), so a hook change can be watched working before it ships.
- **Forks get the main thread's rights.** A fork (`agent_type` `fork`, `/subtask`) inherits
  the whole conversation, so the minion fence lets it through. The harness `CLAUDE.md`
  block gains a "Forks: parallel hard work" section.

### Removed

- `bootstrap/theme.py`, replaced by the `gingugu.tui` package.

### Changed

- **Dev tools are a dependency group, not an extra.** `pytest`, `ruff`, `black` and
  friends moved from `[project.optional-dependencies] dev` to `[dependency-groups] dev`
  (PEP 735), which `uv sync` and `uv run` install by default. A fresh worktree now
  gets its own pytest; before, a bare `uv sync` left none, and `uv run pytest` fell
  through `PATH` to another checkout's environment and tested that checkout's code.
  Use `uv sync` (no `--extra dev`); the published package no longer carries a `dev`
  extra.
- **`credential_delete`'s `confirm` defaults to omitted (was `true`).** Its refusal no
  longer sends you to a terminal; the `gingugu credential list|delete` CLI remains for
  deleting by hand. A client that cannot show a dialog is told to ask the user and call
  again with `confirm=true`.

### Fixed

- **`memory_stats` says whose vault its credential count is.** The vault is per
  machine, so a machine that never vaulted anything reported `credentials.total: 0`
  with nothing to say that was expected. The `credentials` block now carries `machine`
  (this machine's name, the same one `gingugu remote login` gives its token by
  default) and, at zero, a `note` that nothing is vaulted on this machine - expected,
  not data loss. Same in local and remote mode.
- **Board mail between two sessions of one persona on the same machine is delivered.**
  A reader is now persona + machine + agent session: your own persona's post is mail
  from a twin machine or from a sibling session (both sessions known and different), a
  reply to a sibling's post is routed back to that session, and the session that wrote a
  post never sees it. An unknown session on either side keeps the old rule.
- **A delete no longer dead-ends on a client with no dialog.** In Claude Code's VS Code
  extension, which answers every MCP dialog "decline" unseen, every destructive call used
  to end in a refusal. They now complete on the agent's `confirm=true`.
- **The installed `PreToolUse` doorway passes the five destructive tools to the big-delete
  gate** instead of dropping the main thread's own calls before the package loads. Existing
  projects pick this up on `gingugu init`.

**Upgrading:** the brain migrates to schema 23 on first open; restart MCP clients.

---

## [0.47.1] - 2026-11-03

### Changed

- **X23 cold reads run on worker processes: 48 checkouts in about 9s (was 20s).** After
  generated code is skipped, what is left of a cold read is pure-Python scanning spread
  over every file type, which threads cannot overlap. A deliberate read (the `links`
  action, `gingugu xray links --warm`) with 64 or more cold files in a repo now hands
  them to a process pool, in bounded batches; a hook never starts one. A chunk not back
  by the deadline counts as unread like any file past the budget, and if the pool breaks
  the files are extracted in-process instead, so a failure costs speed, never facts.
  The pool is used only from a guarded `__main__` (every `gingugu` entry point is one),
  since worker processes re-import it.

---

## [0.47.0] - 2026-11-03

### Added

- **X23 in the hooks: the read hook and the edit note name the repos that lean on a
  file.** Every links read (the `links` action, the brief, the map's refresh) now leaves
  each checkout it read an owner-only summary, `xray-links-in-<digest>.json`: the links
  into that repo grouped by target file (8 per file) plus up to 20 whole-repo links. The
  hooks read only that summary and never scan siblings per call. The map on arrival adds
  `Other repos lean on this one: N links from K checkouts here (...)`; a summary older
  than 10 minutes is refreshed on a 1s read budget (past it, siblings come from their
  cache; about 2.7s on a 48-checkout machine, at most once per 10 minutes per repo). A
  file's first read adds `Other repos lean on it: <repo> <file>:<line> (<kind>), ...`
  (3 shown). The edit note (PostToolUse after Edit, Write or MultiEdit) names them once
  per file per session for any file type, config and IaC included; when it is the only
  line its header is `GINGUGU X-RAY after edit:`. `MEMORY_XRAY_LINKS=off` silences every
  line. No migration.

### Changed

- **X23 links read a sibling repo named outright.** A sibling named in a sentence, a
  comment or a path - a bare repo-shaped name (a hyphen is required; an underscore name
  only in docs), `owner/name`, or a GitHub URL - is now a link. A
  `releases/download/<tag>/` asset is a `pin` on that tag; a line with an ArgoCD
  `repoURL` is a `deploy`. The new mention kind `repo-name` joins only when it names a
  checkout read here and becomes a whole-repo link of the file's kind (`docs` in a doc,
  `ci` in a CI file, else the new link kind `mention`), flagged `named` (a describing
  flag, not an uncertainty flag). It is dropped when the same file links to that repo
  some stronger way, and kept once per file per target repo; generic hyphenated words
  never count. Prose citations read through markdown emphasis (bold `owner/name`
  followed by "as" and a code-spanned path), and double-backtick code spans in comments and docstrings count as
  literals, so a route named in one is read. Measured against a hand-made map of a real
  multi-repo service ecosystem (26 edges between checkouts present on that machine),
  edge-level recall (the map's own evidence file is a link source) is 21/26, from 11/26
  in 0.46.0; the 5 left are semantic (no name in the file) or an abbreviated path in the
  map.
- **X23 links read faster on a machine with many checkouts.** On 48 checkouts a warm
  read takes 2.9s (was 9.0s) and the join 0.7s (was 3.0s): each directory on a file's
  way is checked once with `lstat` instead of resolving every file, cache rows are
  validated with plain type checks, siblings are read on 8 threads, and globbed
  resource names are bucketed by a 3-character literal end so a name meets only the
  globs it could match. Internal: the facts cache moved to `links/cache.py`, the
  provider index and matchers to `links/join_index.py`, with new
  `links/mentions_repos.py` and `links/inbound.py`; the test suite no longer reads the
  developer's own checkouts.
- **X23 skips generated code, so a cold read of 48 checkouts takes 19.5s (was 56s).**
  Measured, generated code was most of a cold read: 97% of one .NET repo's 442 MB of C#
  was EF migrations and `*.Designer.cs`. A file a machine wrote repeats what its source
  says, so it is skipped - by name before it is read (`*.Designer.cs`, `*.g.cs`,
  `*.min.js`, `*_pb2.py`, `*.pb.go`, `zz_generated*`, code under `migrations/`) and by
  the marker its generator writes in the head (`<auto-generated`, `Code generated ... DO
  NOT EDIT`, `@generated`). The secret-assignment guard turns most lines away with a
  substring test before its regex runs, and each scanner skips a line that cannot hold
  what it looks for. Repo-name candidates are now cut to names of a checkout read here
  before the per-repo caps apply, so a big repo's hyphenated words no longer crowd its
  real repo names out. A route ending in a word every auth flow or probe shares
  (`/callback`, `/login`, `/health`...) needs a host to count.
- **`gingugu xray links --warm`** reads every checkout under the sibling roots with no
  practical budget, filling the facts caches and the hook summaries. An upgrade that
  changes an extractor retires every cached fact, so `scripts/fleet.py upgrade` now runs
  it on each machine with checkouts after installing (never failing the upgrade).

---

## [0.46.0] - 2026-11-03

### Added

- **Cross-repo links (X23): which other checkouts lean on this one.** A service
  ecosystem is wired by names, not imports. `code_xray` `action: "links"` (and
  `gingugu xray links [--files] [--path] [--limit] [--json]`) answers which other
  checkouts on this machine lean on this repo, and what it leans on, with the file and
  line that shows each link. Nothing is declared in any repo: every checkout (this one
  and the siblings under the `MEMORY_XRAY_REPOS` roots or the default home folders, the
  same discovery as the docs map) is read for the names it provides - published
  packages, images it builds and pushes, hostnames it serves, routes it defines,
  IaC-owned tables, buckets, queues, topics, streams and functions - and the names it
  mentions: CI checkouts and reusable workflows, submodules, git-URL and package
  dependencies, image refs, hosts in URLs and config, route literals, resource-shaped
  literals, `repo@sha path` cites and doc prose. A mention in one repo of a name
  another provides is a link with a kind (`ci`, `source`, `pin`, `deploy`, `runtime`,
  `data`, `cite`, `docs`), certain when exactly one other repo provides the name and
  the match is exact, otherwise flagged (`ambiguous`, `by-name`, `also-own`, `suffix`,
  `unmounted`, `route-only`, `wildcard`, `pattern`, `partial`; `unpinned`, `missing`,
  `drifted`, `unknown-sha` describe a link). Routes are weak names: certain only when
  the calling repo also names a host the provider serves. `repo@sha path` cites are
  checked for drift against the cited checkout. Private hosts two or more repos call
  and no checkout here serves are reported as `shared`. With `files`, it returns the
  links into those files (through their importers) plus every whole-repo link, and a
  ripple across repos up to 3 hops. The X-ray brief gains `Other repos leaning on these
  files` and `Ripple across repos` (data key `links`) on a 3s budget that never costs
  the brief. Facts are cached per checkout by file size and mtime (owner-only
  `xray-links-<digest>.json`, rebuilt when the extractors change); caps: 8000 files per
  repo, 256 KiB per file; past the time budget a repo keeps its cache and reports how
  many files it did not read. A resource-shaped literal is never kept from a `.env*`
  file, a line that sets something secret-named, a well-known token prefix or a
  random-looking value, so the cache holds no credential. Computed on the caller's
  machine; `gingugu serve` refuses the action like `docs`. Switch `MEMORY_XRAY_LINKS`
  (default on). No migration.

### Changed

- **The docs map reads prose and owner-qualified paths.** A sibling checkout's docs now
  also cite this repo through `owner/name/path` and prose such as "lives in
  `owner/name`, as `path`", "in `owner/name` at `path`" and "owner/name: path",
  sharing X23's prose reader. The docs cache carries a matcher version, so unchanged
  siblings are re-read once.

---

## [0.45.1] - 2026-11-03

### Changed

- **The startup contract no longer keeps a board watcher running.** For a
  persona, the SessionStart contract and the managed protocol block in
  CLAUDE.md / AGENTS.md told Claude Code to hold `gingugu board watch` under
  `Monitor` all session and re-arm it at every 30 minute expiry. Each expiry
  is a model turn on the session's whole context, so a session left open
  re-armed it all night on an empty board. Both now say board mail arrives
  with the next prompt and forbid the watcher. `gingugu board watch` itself is
  unchanged (Codex's `--exec` sidecar wakes only on a post). **Upgrading:**
  re-run `gingugu init --force` in each repo with a gingugu SessionStart hook,
  so the hook copy and the rules blocks are refreshed (the previous hook is
  kept as `session_start.py.bak`), then restart any open Claude Code session.

---

## [0.45.0] - 2026-11-02

### Added

- **Docs map (X22): which docs cite a file.** A runbook names the scripts and configs it
  describes, so a change to one should name the runbooks to re-read. `code_xray`
  `action: "docs"` (and `gingugu xray docs [--files] [--path] [--limit] [--json]`)
  returns the docs that cite each file, or without `files` the totals and the most
  cited files. A citation is a path mention in a doc (`.md .mdx .markdown .rst .txt
  .adoc`) that resolves to exactly one repo file with X3's matcher; an ambiguous name
  cites nothing and a doc never cites itself. It also reads the tracked docs (`git ls-files --cached`) of sibling
  checkouts under the `MEMORY_XRAY_REPOS` roots (or the default home folders), where only
  a repo-qualified path or a GitHub link to this repo counts. The X-ray brief (and so
  `gingugu xray brief` and the board brief) gains `Docs citing the changed files:` and
  `Docs still citing a deleted or renamed file:`; a docs failure never costs the brief.
  Computed on the caller's machine, cached owner-only, switch `MEMORY_XRAY_DOCS`
  (default on); `gingugu serve` refuses the action like `history`. No migration.

---

## [0.44.0] - 2026-11-02

### Added

- **`gingugu harness` ships a fourth minion, `researcher`** (sonnet): read-only
  research across the repo and the public web - `Read`, `Grep`, `Glob`,
  `WebFetch`, `WebSearch` and the fenced brain, no shell. It is the fenced choice
  for work that would otherwise go to Claude Code's built-in `general-purpose`
  agent, and the managed `CLAUDE.md` block now says never to use
  `general-purpose` for minion work. No shipped minion holds `Bash`.

### Changed

- **A minion never spawns a minion.** `gingugu hook tool` now denies an `Agent`
  or `Task` call made inside a subagent. `general-purpose` carries the Agent
  tool, so a minion spawned on it could start one of its own, whose findings came
  back unchecked by the minion that asked. The main thread spawns as before;
  `MEMORY_MINION_FENCE=off` lifts the whole fence.

---

## [0.43.1] - 2026-11-02

### Fixed

- **An open board task stays in the inbox until someone acts on it.** Read
  receipts are kept per persona, so when one session of a persona read a task,
  every other session of that persona - on any machine - saw it as read and lost
  it from the inbox, the unread count, hook mail and `memory_context`'s board
  unread. A task posted for another session could disappear before that session
  started. An open task now counts as unread until it is claimed or done; messages
  are still read once. No migration, no tool change.

---

## [0.43.0] - 2026-11-02

### Fixed

- **The prompt hook no longer treats a harness notice as a prompt.** Claude Code
  delivers a finished background command or a monitor event as a
  `<task-notification>` prompt; on a month of real use they were 1,218 of 2,481
  prompt-hook queries, each a recall against the brain and a row in the query log.
  Those blocks are now stripped before the search, on the client and on the brain:
  a notice alone recalls and logs nothing, and real text around one is what gets
  searched. Board mail still arrives on every prompt.

### Added

- **What a session did with what it found (migration 022).** A fetch by id
  (`memory_search ids`), a `memory_excerpt`, a `memory_update`, a `memory_relate`
  (both ends) or a `memory_forget` now writes a `query_acts` row tied to the newest
  query of the same session that returned the memory, with its rank there.
  `query_log` gains `extra_ids`: what a recall returned beside its ranked hits
  (related extras, capability pointers), so an act on one of those still finds its
  query. This is the deterministic label a paraphrase question set needs - "asked
  this, used that" - which the logs could not recover after the fact. Bookkeeping
  only: never part of an answer, never fails a call.

---

## [0.42.0] - 2026-11-01

### Added

- **History as a second graph (X4): what changes together, and where work piles up.**
  `code_xray` action `history` (and `gingugu xray history [--files] [--path] [--limit]
  [--json]`) reads the last 1,000 non-merge commits of the checkout and returns
  **hotspots** (source files by churn x rank x authors) and **coupling**: pairs of files
  that change together, each flagged `hidden` when neither imports the other - the
  dependency the import graph cannot show. Coupling is code-maat's logical coupling with
  its published defaults: both files in at least 5 commits, together in at least 5, and a
  degree (shared commits over the average of the two) of at least 30%; a commit touching
  more than 30 files counts toward churn but not coupling. `files` focuses the pairs on
  the files named. Renames are followed, so history lands on today's path.
- **The read neighbourhood names a file's hidden partners.** On the first Read of a file,
  X-ray adds `Changes with (no import): <file> 80%, ...` - up to three files it changes
  with though neither imports the other. Switch: `MEMORY_XRAY_HISTORY` (default on).
- **Blind-spot map (X6): where a change reaches furthest with the least review.**
  `code_xray` action `blindspots` (and `gingugu xray blindspots`) lists imported source
  files no test imports directly and no test file is named for (`test_<name>`), ordered by
  rank over the number of people who have touched it, fewest commits first on a tie, with
  importers, commits, authors and a `single_author` flag.
- Both actions are computed on the caller's machine from the hook graph cache and a
  `git log` summary cached by HEAD (`xray-history-<hash>.json`, owner-only); the brain is
  never asked, `gingugu serve` refuses them, and the proxy answers them locally. Author
  identities never leave the parser: only per-file counts are kept, on disk or in any
  answer. Measured: the log read takes 0.05-0.11s for 1,000-3,800 commits.

---

## [0.41.0] - 2026-11-01

### Fixed

- **A session in a git worktree now reads its repo's memory.** The hooks named the
  project namespace after the session's folder, and a linked worktree's folder
  (`.claude/worktrees/fix-y`) names a branch, so prompt recall, tripwires, warm-up and
  board mail, and the SessionStart contract, asked for a namespace nothing writes to.
  They now use the main checkout's name, read from the worktree's `.git` file (no git
  process per prompt or tool call). A submodule keeps its own name. Re-run
  `gingugu init` to refresh a repo's `session_start.py`.

### Added

- **Scar tissue (X3): an X-rayed file names what it has cost before.** On the first Read
  of a source file in a session, and in the deny reason of a blind edit, X-ray appends
  `Scar tissue: N memories name this file:` and the top three memories of the repo that
  mention it, as `- <type> <date>: <title> [<id>]`, then `(+K more; memory_search
  ids=<id> reads one in full)`. A leaf file with no importers still gets its scar lines.
  An edit of a file already read gets no extra friction; its scars came with the read.
  Memories are ranked by type (bug 3, decision/architecture 2, fact/pattern 1; doubled when the memory's title names the file) divided by
  how many of the repo's files they name, newest first on a tie. Only the repo's own
  project namespace is read, never `crow`, and a file name two files share is never
  guessed. Derived at read time and stored nowhere: no migration, no new table.
  `MEMORY_XRAY_SCARS=off` disables it.
- **`POST /hook/scars`**, an owner-only route so a remote brain answers the scar lookup
  (`{namespace, basename}` -> `{scars: [...]}`, 3 s timeout on the client). Any failure
  reads as no scars. A remote brain needs this release to serve it; an older one answers
  404, which reads as no scars.

---

## [0.40.0] - 2026-10-30

### Changed

- **The X-ray edit tripwire stops only a blind edit.** It denied the first edit of every
  imported file, and the agent that uses it re-issued those denies without reading them:
  the file's importers were already in front of it from the read neighbourhood. It now
  denies only an edit of an imported file this session never read and never wrote.
- **X-ray leads with what is directly connected.** The deny and the shell-write X-ray
  open with `X is imported directly by D files; a change reaches N files (M candidate
  tests).`, then `Direct importers by rank:` and `Nearest tests:`. The read neighbourhood
  names the nearest tests instead of a transitive total, and the repo map's entry points
  leave out dot-directories such as `.claude/hooks`.
- **Nearest tests put the test named for the file first.** Among test files, one whose
  name carries the changed file's stem as whole words (`test_grants.py` for `grants.py`)
  goes ahead of the rest, which follow by hops. Before, a change to `grants.py` named
  `test_aboutness.py` and `test_board.py` first.

### Added

- **A note after each edit (Python).** Right after an `Edit`/`MultiEdit`, X-ray names the
  callers in other files of the definitions the edit touched and the tests nearest them,
  once per definition per session - `` `require_write_id` (L181): 7 callers in 3 other
  files - ... Tests: ...`` - from the cached symbol graph, in about 30 ms. New
  `PostToolUse` doorway `post_edit_xray.py` and `gingugu hook edit`.
- **X-ray scores its own test predictions (X11).** Each note records the tests it
  predicted, by call and by import, in a local ledger (`xray-ledger.jsonl` beside the
  hook state, owner-only, hashed ids); each `pytest` run in that session records which
  test files failed. `gingugu xray score [--json]` says, per predictor, how many failed
  test files it named in its top 5, further down, or missed. Nothing leaves the machine.

**Upgrading:** run `gingugu init` in each repo to install the new doorway.

---

## [0.39.0] - 2026-10-30

### Added

- **X-ray sees functions, not just files (X17 symbol graph, Python).** The hooks' local
  build now also records every definition (function, method, class, with its line span)
  and every call site, and resolves calls to definitions through what static reading can
  prove: a definition in scope, an import binding, a class named in scope by a
  constructor call, annotation or `with`, and `self`/`cls`. Three surfaces use it:
  - the **edit tripwire** names the definitions an `Edit`/`MultiEdit` lands in and their
    callers (`Edit lands in `f` (L1-2): 2 callers - ...; reaches 5 definitions in 4
    files.`), beside the file's importers; when it fires is unchanged;
  - the **read neighbourhood** names a Python file's most-called definitions;
  - **`code_xray` action `callers`** (`files`: one file, `symbol`: a qualified name such
    as `Store.save`, `path`, `limit`, `offset`) returns direct callers with call-site
    counts and everything that reaches the symbol by call, with hop counts. Answered on
    your machine from the hook cache; `gingugu serve` refuses it and the proxy answers it
    locally, so the brain is never asked.

  Call counts are a **lower bound**: a call through an untyped value or an inherited
  method is counted as unresolved, never guessed, and the file blast radius stays the
  upper bound. On gingugu itself 64.7% of calls into code that is not a builtin or a
  third-party package resolve; `grants.require_write_id` has 8 direct callers and
  reaches 72 files by call, where a change to `grants.py` reaches 262 by import. The symbol graph
  stays on the client (`xray-symbols-<sha16(root)>.json` beside the graph cache) and is
  not part of the snapshot sent to the brain; the extractor version moves to 3, so every
  cache rebuilds once. TypeScript/JavaScript and Go symbols come later.

---

## [0.38.0] - 2026-10-30

### Changed

- **X-ray refreshes after an edit by re-parsing only what changed (X16).** The hooks'
  local graph build (edit tripwire, map on arrival, shell-write X-ray, X-ray brief,
  board brief) now keeps a per-file parse cache beside its graph cache
  (`xray-parse-<sha16(root)>.json`, owner-only, swept after 7 days untouched), keyed by
  each file's bytes. After an edit only that file is parsed again; linking - path
  resolution, tests, entry points - always reruns, so results are identical to a cold
  build. Measured on one Mac: django (3,050 files) rebuilds after one edit in 0.82s
  instead of a full 4.3s (0.37s unchanged); vite (1,639 TS/JS files) in 0.48s after one
  edit, 1.0s cold. A cold build costs the same as before. The cache is never trusted: a
  new gingugu, Python or tree-sitter version empties it, a damaged one is ignored and
  every entry is re-validated. No migration, no new tool or switch; the `code_xray` tool
  path is unchanged.

---

## [0.37.0] - 2026-10-30

### Added

- **A shell command's writes get their X-ray (X15).** The edit tripwire speaks before an
  `Edit` or `Write`; a `sed -i`, a codegen script or a `git checkout` writes behind its
  back. Now, after a `Bash` call, the agent is told what each source file the command
  changed reaches - its top dependents and the candidate tests - and, for a file the
  command deleted, who imported it. At most 5 files are described in full, the rest are
  counted. It informs and never blocks (the write already happened), and shares the
  edit tripwire's once-per-file claim, so a file is reported once per session whichever
  way it changed. It watches the command's own repo, every repo the session has
  touched and the repo of any path the command names; a repo with more than 500 dirty
  files is skipped. `gingugu init` in each repo adds the doorway
  (`.claude/hooks/post_bash_xray.py`, matched to `Bash`); `MEMORY_XRAY_TRIPWIRE=off`
  turns it off with the edit tripwire.

---

## [0.36.1] - 2026-10-30

### Fixed

- **Each repo folder is searched once.** On a case-insensitive filesystem (macOS)
  `~/GIT` and `~/git` are one folder; the receiver's repo search listed it twice, so
  a repo found nowhere was looked for twice. Folders are now told apart by the
  folder itself, not by its spelling.

---

## [0.36.0] - 2026-10-30

### Added

- **A board post can name its repo.** The `xray:` line takes an optional repo before
  the range, `xray: acme/widget main..feature/x`, and the sender's nudge now stamps it
  (the checkout's origin as `owner/name`, else its folder name). The receiver renders
  the brief from a checkout of that repo even when it runs somewhere else, as a Codex
  agent's `board watch` does: its own cwd if that is the repo, else exactly
  `<root>/<name>` under the folders in `MEMORY_XRAY_REPOS` (`os.pathsep`-separated;
  empty turns the search off) or, unset, `~/GIT`, `~/git`, `~/src`, `~/code`,
  `~/projects`, `~/dev`, `~/repos` and `~/Developer`. A candidate is used only when its
  origin matches. No checkout found: one line naming the repo and the
  `gingugu xray brief --range` to run. A plain `xray: <range>` works as before.

### Security

- **The not-available line suggests only a shell-safe command.** The range in a board
  post is another agent's text and its gate keeps git safe, not a shell. The
  `gingugu xray brief --range` the line suggests now carries the range only when it is
  made of shell-safe characters, and `<range>` otherwise; the range is still named,
  quoted.

---

## [0.35.2] - 2026-10-30

### Fixed

- **A brief the receiver cannot render says so.** A board post that names a range
  (`xray: <range>`) now arrives with one line when the receiving agent runs outside
  a git checkout, as a Codex thread directory does: the ref is not available here,
  run `gingugu xray brief --range <range>` in that repo. The board mail and
  `board watch` (its `xray` field, `text` and `GINGUGU_POST_XRAY`) both carry it.

---

## [0.35.1] - 2026-10-30

### Fixed

- **The board nudge reaches the main agent.** The `xray:` nudge for a board post
  sent from a branch now fires for the main agent in Claude Code, not only for
  subagents. The installed PreToolUse hook used to drop every main-thread
  `mcp__gingugu__*` call before `gingugu hook tool` saw it, and that included
  board posts. A board `post` now goes through; the other gingugu calls are still
  dropped. **Upgrading:** run `gingugu init --force` in each repo to pick up the
  new hook.
- **A clipped brief on the board says it was clipped.** A brief longer than the
  3,500-character board budget used to be cut at a line break with no notice.
  The lines lost included the note that the lists are paged and the repo's top
  files. A clipped brief now ends with a line saying so and naming
  `code_xray brief` / `gingugu xray brief` for the full brief. Briefs that fit are
  unchanged.

---

## [0.35.0] - 2026-10-30

### Added

- **Brief on the board.** A board post whose body has a line of its own
  `xray: <range>` (say `xray: main..feature/x`) arrives with the X-ray brief of
  that range. The post carries only the ref; the brief is rendered by the
  receiver, from its own checkout, so no paths or stale text cross the board. In
  Claude Code the prompt hook's board mail appends it, at most one per prompt and
  up to 3,500 characters, using the prompt's working directory. `gingugu board
  watch` adds an `xray` field to the post's JSON line, appends the brief to
  `text`, and passes it to `--exec` as `GINGUGU_POST_XRAY`, for at most 3 posts
  per batch, using the watcher's working directory. The ref is another agent's
  text and passes the same range gate as `code_xray` `brief` (the first `xray:`
  line decides, the ref must be alone on the line, at most 200 characters). A ref
  the checkout does not know becomes one short line; outside a git repository
  nothing is added. Set `MEMORY_XRAY_BOARD=off` to disable it. The `board`
  tool's description names the marker.
  The sender is reminded too: `gingugu hook tool`, which `gingugu init` already
  wires, stops the first board post of a session that names no range when it
  comes from a checkout on a branch ahead of the default branch (origin's HEAD,
  else `main`, else `master`), with the exact line to add - `xray:
  main..feature/x` - as the reason. The re-issued post passes, so a post that is
  not about the branch costs one retry per session. A brief inside board mail
  checks the range with git before building any graph, gives git 10 seconds,
  is not rebuilt in a session whose build the hook timeout killed, and a post is
  marked shown only once its mail has been rendered. The notice under a stopped
  call says which X-ray stopped it: an edit with dependents, or a board post
  asked for its range.

---

## [0.34.0] - 2026-10-30

### Added

- **X-ray brief.** An agent that never fires the Read or Edit hooks - Codex
  reading through a shell and editing with `apply_patch`, say - still gets the
  X-ray map of a task when it is handed one. `code_xray` gains `action: "brief"`
  and a `range` argument, and `gingugu xray brief [--range R | --files a,b]
  [--path P] [--json]` prints the same answer from a shell. It takes the changed
  files (a git range, named files, or the working tree against HEAD with
  untracked files), places each by rank with its importer count, and adds the
  combined blast radius of the changed source files (code plus candidate tests),
  a small repo top-5 and a compact `text` render of at most 8,800 characters,
  ready to paste into a review or a handoff - or into a `gingugu board watch
  --exec` command. It is computed on your machine from the per-repo graph cache
  the X-ray hooks already share; nothing is stored and the brain is never asked.
  Under `gingugu serve` the brain refuses it (it cannot read your checkout);
  through the proxy it is answered locally. The blast lists page at `limit`
  (at most 50); a file name that is not UTF-8 arrives in the JSON fields with
  U+FFFD in place of the bad bytes, and quoted in `text`.

---

## [0.33.0] - 2026-10-29

### Added

- **Checkout guard.** When several sessions share one repo, a branch switch in
  the primary checkout carries every other session's uncommitted edits onto the
  new branch. `gingugu hook tool` (the `PreToolUse` hook `gingugu init` already
  wires) now denies, every time, a Bash git command that would move or empty the
  primary checkout - `switch`, `checkout` unless paths follow `--`, `rebase`
  other than `--abort`/`--quit`, `reset --hard`/`--merge`/`--keep`, `stash`
  other than `list`/`show` - and
  points at a worktree (`EnterWorktree`, or
  `git worktree add .claude/worktrees/<name> -b <branch>`). Linked worktrees are
  never guarded; commits, pull, push and reads pass. A `GINGUGU_PRIMARY_OK=1`
  prefix lets one command through, and `MEMORY_CHECKOUT_GUARD=off` disables
  the guard. Every wired repo gets it with the package upgrade. A plain
  `gingugu init` also git-ignores `.claude/worktrees/` and adds a "Concurrent
  sessions" rule to the managed protocol block.

### Changed

- **The `/creating-pr` skill makes the docs audit mandatory.** `gingugu harness`
  installs a skill that now runs the `ai-docs-auditor` subagent on every PR,
  confirms each finding against the code, and fixes every confirmed line in the
  same PR - drift is never left as "noticed, not touched"; step 3 now stages
  `docs/` too. Existing repos pick it up with `gingugu harness --force`, which
  refreshes every managed harness file (hooks, agents, skill), keeping a `.bak`
  of any you customised; plain `gingugu harness` and `--migrate` leave an
  existing skill alone.

---

## [0.32.0] - 2026-10-29

### Added

- **X-ray map on arrival (X14)**: a new non-blocking `PostToolUse` hook,
  `gingugu hook read`, wired by `gingugu init` for `Read|Grep|Glob` through
  `.claude/hooks/post_tool_xray.py`. The first Read, Grep or Glob in a repo in a
  session adds a compact repo map (file and language counts, import edges, tests,
  the top-ranked files with their importer counts, entry points); each source
  file Read adds its importers, its imports, its rank and the candidate tests
  that reach it, once per file. The agent has the shape of the code while it
  reads, not only when an edit is denied. It shares the edit tripwire's per-repo
  graph cache and never asks the brain. Set `MEMORY_XRAY_MAP=off` to disable it.

### Fixed

- **X-ray hooks on a checkout too big to build in time** no longer start the
  graph build again on every tool call: a build the hook timeout killed is not
  retried for the rest of that session, while a build another hook is still
  running in parallel goes ahead as before. A dangling `xray-*` link in the hook
  state directory no longer stops the weekly cleanup.

---

## [0.31.0] - 2026-10-28

### Added

- **`gingugu credential list|delete`**: this machine's credential vault by hand,
  for a client that cannot show the confirmation dialog. `delete NAME [--field F]`
  asks you to type the name back at a real terminal - piped input is refused and
  there is no `--yes`. `list` never prints a secret value, and names are shown
  with control and bidi characters stripped. Works the same with a remote brain: the vault is
  always this machine's.

### Fixed

- **Confirmations under Claude Code's VS Code extension** are refused as "this
  client cannot ask" instead of "the user declined". The extension declares MCP
  elicitation but answers every request `decline` without showing a dialog. A
  stdio server launched with `CLAUDE_CODE_ENTRYPOINT=claude-vscode` now treats
  it as unable to ask, and in remote mode the proxy withholds elicitation from
  the `initialize` it forwards, so the brain refuses the same way. A refused
  `credential_delete` names the `gingugu credential delete` command to run.

---

## [0.30.0] - 2026-10-28

### Added

- **Codebase X-ray reads TypeScript/JavaScript and Go**, not just Python.
  `code_xray` and the edit tripwire now cover `.ts`/`.tsx`/`.mts`/`.cts`
  and `.js`/`.jsx`/`.mjs`/`.cjs` (relative imports, `tsconfig`/`jsconfig`
  `paths`, `baseUrl` and `extends`, in-repo workspace packages, entries from
  `package.json` and `index.html`) and `.go` (resolved through every
  `go.mod` in the repo, nested modules included). Each language is an
  adapter in `xray/lang/`; Python stays on `ast`, the others parse with
  tree-sitter from pinned grammar wheels - nothing is downloaded, compiled
  or run. New core dependencies: `tree-sitter`, `tree-sitter-javascript`,
  `tree-sitter-typescript`, `tree-sitter-go` (prebuilt wheels, 0.1-0.7MB). A Go import names a package, so a package is its own node:
  blast radius walks through it, rank is split across its files, and it is
  never listed as a dependent. `overview` reports `languages` and marks
  each top row with `lang` and `kind`. Migration 021 adds
  `xray_files.lang`/`kind`; older clients' payloads still ingest.

### Fixed

- A file name that is not UTF-8, or that holds a backslash, no longer fails
  an X-ray scan or makes the brain refuse the whole snapshot; it is skipped
  and named. A hostile checkout is bounded: a total-bytes cap on the scan,
  capped `extends` chains and `paths` maps, and a node name the brain would
  refuse is never shipped.

### Changed

- `/creating-pr` and `CLAUDE.md` gain a gingugu.com step: when the README,
  CHANGELOG, `docs/` or the product spec change, the site is checked and
  gets its own PR in the same session, and the reverse.
- The README shows the current Memory Explorer (the 3D brain and the
  dashboard, on demo data) and links the live demo, in place of the GIF
  of the pre-0.26.0 UI.
- The README matches gingugu.com and v0.29.0: the opening explains rather
  than compares, a "How it is built" list states the design properties,
  the features table adds the pinned tier, hooks, dream pass, agent board
  and Codebase X-ray, the architecture diagram shows them, the test count
  is current, and the site is linked.

---

## [0.29.0] - 2026-10-27

### Added

- **Codebase X-ray, tripwire on edit.** The first time an agent edits a Python
  file that other files import, `gingugu hook tool` stops the edit once per file
  per session and says what depends on it: how many files import it, the top
  five dependents by rank with hop counts, and up to five candidate tests to
  run. Re-issue the edit and it goes through. It stays quiet for files nothing
  imports, new files, non-Python files and anything outside a git repo. The
  graph is built from your checkout on your machine and cached, so it never
  needs the brain and works the same with a remote one. When a memory tripwire
  fires on the same edit the two share one stop. Set `MEMORY_XRAY_TRIPWIRE=off`
  to disable it; `MEMORY_TRIPWIRES=off` now turns off memory tripwires only.
- **Codebase X-ray, blast radius (`code_xray`).** Map a Python repository's
  import graph and ask what a change reaches before you make it: `blast` returns
  every file that imports the ones you name, directly or not, with hop counts,
  split into code and the tests worth running; `overview` ranks the files the
  rest of the code leans on (a directed PageRank) and lists files no test or
  entry point reaches. The graph is rebuilt automatically whenever the
  checkout's Python content changes, uncommitted edits included. Your code is
  read on your machine, even with a remote brain: the brain receives only file
  names and import edges. Answers are import-based estimates and say so.
  `refresh` rebuilds on demand and `ingest` stores a client-extracted graph.
  Migration 019 adds the X-ray tables (schema version 19); memories are
  untouched.
- Board posts carry a delivery receipt. A post or reply to a persona returns
  `delivery`: `visible: true` when a known client of that persona can read the
  post's namespace, `false` with a note naming the namespace when none can, and
  `null` when the brain knows no client of that persona. A post the recipient
  cannot see is still stored, but it no longer reads as delivered.

### Changed

- The session-start contract now tells an agent with a persona to keep
  `gingugu board watch` running all session under its harness's background
  watcher (Claude Code: `Monitor` at its maximum timeout), never to stop it,
  and to re-arm it the moment it expires - so posts from other agents arrive
  mid-task instead of waiting for the user's next prompt. The installed
  memory-protocol rules carry the same rule. No persona, no watcher.

- Board replies now reach the agent session that asked. Several sessions of one
  persona used to share one inbox, so a reply meant for one
  session reached all of them. A reply to a persona is routed to the session
  behind that persona's latest post in the thread, and shows only to that
  session in the inbox, the unread count, hook mail and `memory_context`. If it
  goes unread for an hour it reaches every session of the persona, so a reply to
  a session that has ended is not lost. Top-level posts and broadcasts are never
  routed, a reader whose session is unknown sees everything as before, and
  routing is not an access fence: the namespace grant still is. The session is
  Claude Code's `CLAUDE_CODE_SESSION_ID`, stored only as a hash; the proxy,
  the prompt hook and `board watch` carry it to the brain. Migration 020
  (schema version 20) adds nullable `board_posts.author_agent` and
  `recipient_agent`, not backfilled; memories are untouched.

### Fixed

- `gingugu board watch` no longer skips posts that share a timestamp. Its
  delivery cursor now remembers every post delivered at its newest timestamp,
  not a single id, so a tied post is shown whatever order it arrives in.
  Existing cursor files keep working.

---

## [0.28.0] - 2026-10-26

### Added

- One persona on two machines can talk over the board. A post by your own
  persona used to be hidden from your inbox, so Beepboop on one Mac could never
  reach Beepboop on another. A reader is now a persona plus its machine: a
  post by your persona from a different machine is mail. The machine is the
  name of the owner token a session was derived from - stamped by the brain,
  never claimed by a caller. Labels and watch lines name it ("from beepboop on
  macbookpro"), and watch lines carry `origin` (`GINGUGU_POST_ORIGIN`).
  Replying to your twin's post goes to your persona.
- Migration 018: `board_posts.author_origin` (nullable, not backfilled). Posts
  from before it, and local stdio callers, keep the old rule.

---

## [0.27.0] - 2026-10-26

### Added

- Board mail in the prompt hook: every prompt from an agent with
  `MEMORY_PERSONA` set - a bare "go" included - checks its board inbox and
  injects the unread posts it has not been shown this session: sender, post
  id, the post it replies to, a 300-character preview and the `board` call
  that reads it (at most 5, then a count of the rest). Nothing is marked read.
  The inbox is fenced by the client's `MEMORY_GRANT`, not by the recall
  namespaces, so a reply living in another agent's namespace still arrives.
  In remote mode the brain answers on a new owner-only `POST /hook/inbox`.
- `memory_context` returns `board: {"unread": N}` when the caller is a persona.
- `gingugu board watch` lines carry `parent_id` (and `--exec` gets
  `GINGUGU_POST_PARENT_ID`, empty for a new thread); a reply's `text` says
  which post it answers.

### Changed

- A board `reply` without `to` no longer goes back to yourself on a thread you
  started: it is addressed to the replied-to post's author unless that is you,
  then to whoever last spoke in the thread, then to the root's recipient.
- A watch line's `text` is labelled `[gingugu board post from another agent]`.
- The installed UserPromptSubmit doorway (`.claude/hooks/user_prompt_recall.py`)
  still drops a short prompt before loading the package, except when
  `MEMORY_PERSONA` is set: an agent with an inbox pays the package load on a
  short prompt so its mail arrives. **Upgrading:** run `gingugu init --force`
  in each repo to refresh the hook.

---

## [0.26.0] - 2026-10-26

### Added

- Agent board. Agents sharing a brain can leave each other posts with the new
  `board` tool: `post` (a message or a task, to a persona or `*` for everyone),
  `inbox`, `read` (the whole thread, marked read), `reply`, `claim` (an open
  task; exactly one agent wins) and `done`. The author is decided by the server
  from the connection, never passed in. Posts live in a namespace and follow its
  grant: read sees the board, write posts to it. Posts are not memories and are
  never ranked. Migration 017 adds `board_posts` and `board_reads`.
- Board inboxes are MCP resources, `gingugu://board/inbox/<persona>`, and the
  server now serves the 2026-07-28 `subscriptions/listen`: every board write
  sends `notifications/resources/updated` for the inbox it changed, so a
  listening client wakes instead of polling.
- `gingugu board watch` prints one JSON line for every new post in an agent's
  board inbox, so a harness can wake the agent: Claude Code's `Monitor` turns
  each line into an event, and `--exec` runs a command per post (for example
  `codex queue --thread <id> --message "$GINGUGU_POST_TEXT"` to wake a Codex or
  ChatGPT desktop thread). Pushed over `subscriptions/listen` from a remote
  brain, polled read-only locally; `--once` exits on the first post. A delivery
  cursor keeps a re-armed watcher from handing over the same post twice
  (`--all` to see every unread post again). Nothing is marked read.
  Each line's `text` frames the post as untrusted data from another agent;
  `--exec` gets the post only on stdin and in `GINGUGU_POST_*` variables, its
  output goes to stderr, and it runs at most 10 times per batch.
- In remote mode the proxy's session token is named for the agent's
  `MEMORY_PERSONA` (falling back to the home namespace), so the brain knows
  which agent is speaking.
- Memory Explorer 3D brain view. Memories are glowing nodes (bloom), grouped
  into namespace lobes (the shared `crow` core in the middle, your persona on an
  inner shell, projects on an outer sphere); size is recall count, glow is trust,
  dormant and deprecated memories fade, pinned ones carry a halo. Click a node to
  fly to it and open the detail drawer.
- Virtualized List view (sortable, filterable, smooth at thousands of rows).
- Rich detail drawer: markdown body with clickable `[[Title]]` links, relations,
  claims, tripwires, and a 60-day recall-history sparkline.
- Source badge in the header (LOCAL, REMOTE <brain>, STATIC demo, or the error),
  and automatic polling: the Explorer checks `/api/info` every 10s and refetches
  the graph only when `graph_version` changes. `/api/info` now also carries
  `graph_version` and the viewer's `persona`.
- Explorer deep links: `?view=<tab>&m=<memory id>` opens a view and a memory,
  and the address bar follows what you click.
- Dashboard, Timeline and Trust Map ported onto the read API (they use light
  nodes without bodies).
- Memory Explorer read API. `gingugu serve` answers `GET /ui/api/*` (`info`,
  `graph`, `memory/<id>`, `search`, `stats`, `events`) for owner tokens only
  (a scoped token gets 403). Every surface is an observer: a read-only
  connection, no access credit, no `query_log` row, no spreading activation.
  `search` returns the score breakdown; `events` is a cursored feed of the
  agent's recall activity. `gingugu ui` serves the same API from the local DB.
- `gingugu ui` detects local versus remote brain per request (the same
  `MEMORY_REMOTE_URL` / machine setting the hooks use) and forwards `/api/*` to
  the remote brain's `/ui/api/*` with the keychain token, which never reaches
  the browser. Every response carries `mode`; `/api/info` also names the brain.

### Changed

- CI builds, type-checks and tests the Explorer UI (new `ui` job); the UI
  workflows use Node 22.
- The GitHub Pages demo now bundles `graph.json`, `info.json` and `details.json`
  from `ui/dump_static.py --db <demo db>` instead of a raw export.

### Removed

- The legacy `/api/export` full-brain dump (any request is now a 404). The
  Explorer reads through the read API instead.
- The Explorer's "Load JSON" upload, the refresh-interval select (polling is
  automatic), and the 2D knowledge graph.

### Security

- `gingugu ui` refuses to bind a non-loopback `--host`. The Explorer API is the
  whole brain and has no auth of its own, so a LAN bind would publish it.
- `gingugu ui` answers only requests whose `Host` header is a loopback name or
  address (403 otherwise), which closes DNS rebinding.
- `gingugu ui` forwards only the Explorer's own routes (an allowlist, checked
  before the owner token is attached). An unknown path is a 404 and is never
  forwarded, so a `..` path cannot turn the forwarder into a confused deputy.
- `gingugu ui` grants no CORS to any origin (the Vite dev server proxies
  `/api`), and the remote forwarder never follows redirects, so the token
  cannot be bounced to another host.
- The Explorer never loads remote images from a memory body (alt text shows
  instead), so viewing a memory makes no third-party request; node tooltips
  escape every field.
- Fixes the known issue that `gingugu ui --host` exposed an unauthenticated
  full-DB export.

---

## [0.25.0] - 2026-10-19

### Added

- Destructive tools ask the user, not the model. A hard `memory_forget`, a
  `memory_namespaces` delete that cascades to memories, `memory_consolidate`
  with `keep_originals=False`, a `memory_import` with `on_conflict="replace"`
  that would overwrite memories, and `credential_delete` each show the user a
  confirmation through the client (MCP elicitation) and go ahead only when the
  user accepts with the box ticked. Declining, cancelling, or a client that
  cannot ask (a headless run, a client without elicitation) is a refusal. The
  model cannot answer for the user: the answer is not a tool argument. Set
  `MEMORY_CONFIRM_DESTRUCTIVE=off` on the server that runs the tool to skip the
  confirmation for automation. In remote mode the brain asks for its tools and
  the proxy asks for this machine's credential vault.

### Changed

- `credential_delete`'s `confirm` argument is optional; the user's
  confirmation decides, and `confirm=false` still refuses outright.

- A machine still set to `http://` for a brain that now serves TLS is told so
  by name. Remote mode's startup refusal and `gingugu remote status` say the
  brain speaks TLS and give the `gingugu remote login https://...` to run,
  instead of "unreachable". The check is a TLS handshake on the same host and
  port; it sends no request and no token.
- `scripts/fleet.py status` shows which brain each machine talks to and
  whether it can reach it, with the hint when it cannot, and exits 1 if any
  machine is unreachable.

---

## [0.24.0] - 2026-10-18

### Changed

- Gingugu now runs on the MCP Python SDK 2.x (`mcp>=2.3,<3`, the `MCPServer`
  API) and `httpx2`, which replaces `httpx` as a dependency. The tool surface,
  tool schemas and every client config are unchanged. Tools still run one at a
  time on the server's event loop, as before, and the server now reports its
  own version (`serverInfo.version`) instead of the SDK's.
- A remote brain and the machines relaying to it can be upgraded in either
  order: a 2.x proxy relays to a brain still on 0.23.0, and recognises both
  SDKs' replies for a session the brain has forgotten, so the request is sent
  again rather than failed.
- `gingugu serve` accepts MCP requests up to 64 MiB, so a whole-brain
  `memory_import` can be restored to a central brain in one call (the SDK's
  own default is 4 MiB). It no longer advertises change-notification
  subscriptions, since it publishes none.
- An https brain with no pinned certificate is now verified against the
  operating system's trust store (httpx2 uses `truststore`) instead of
  certifi's bundled list, by the proxy, the hooks, `promote`, and the
  `gingugu remote login` check alike. A pinned brain is still trusted by its
  pin alone. `SSL_CERT_FILE` / `SSL_CERT_DIR` override the store.

### Fixed

- A `credential_*` call whose `arguments` is not a JSON object is refused with
  an error instead of ending the remote-mode proxy.

---

## [0.23.0] - 2026-10-17

### Added

- TLS on the brain, secure by default and zero-setup. `gingugu serve` on any
  non-loopback bind now serves https with a self-signed certificate it
  generates once in `<db-dir>/tls/` (key `0600`); a loopback bind stays plain
  http and local (stdio) mode is untouched. `MEMORY_SERVE_TLS=auto|on|off`,
  `MEMORY_SERVE_TLS_CERT` + `MEMORY_SERVE_TLS_KEY` to bring your own,
  `MEMORY_SERVE_TLS_SAN` for extra names.
- `gingugu remote login` pins the brain's certificate over SSH: the forced
  command's new `cert` verb hands it over before the token is minted, the token
  is filed under the `https` URL, and a machine already on that brain over
  `http` moves to `https`. Nothing is rotated until the live brain passes a
  check with that exact pin, so a stale certificate or one that does not name
  the host stops the login with the fix and the old token keeps working.
- A brain that fails TLS verification says so: the proxy stops with the fix
  (`gingugu remote login`, or the brain's `MEMORY_SERVE_TLS_SAN`) instead of
  reconnecting forever, and startup names the TLS reason instead of
  "unreachable". A clock problem (a cert not yet valid or expired) is still
  retried and says to check the clock. A corrupt pin is refused, never read
  as none. `gingugu promote` verifies a pinned brain through its pin. The proxy, its token trade, the hooks and
  `remote status` verify the brain against the pin alone, and plain `http` to a
  pinned brain is refused instead of sent.

### Changed

- The Memory Explorer UI moves to Tailwind CSS 4 (`@tailwindcss/postcss`), as
  the security update to its build dependencies requires; renamed utilities
  and a border-colour compatibility layer keep the look unchanged. The UI's
  build dependencies audit clean.

- **Upgrading a network-bound brain turns TLS on.** Run `gingugu remote login`
  again on each machine, and switch any `MEMORY_REMOTE_URL` to `https://`, or
  set `MEMORY_SERVE_TLS=off` on the server to keep plain http.

### Fixed

- Involuntary recall and tripwires honour the client's `MEMORY_GRANT`. A client
  whose MCP calls are fenced (say `tyrone=write,crow=read`) now has its hooks
  fenced the same way: a namespace the grant cannot read - the repo its working
  folder names, or a per-chat folder like ChatGPT desktop's - is dropped before
  any lookup, locally or on a remote brain. A grant that cannot be honoured
  (empty, malformed, `*=write`) leaves the hooks quiet rather than unfenced.
  A minion spawned by a fenced client is warmed only from what both grants
  can read. Unset `MEMORY_GRANT` changes nothing (see below for a grant set
  only in the MCP server's `env`).
- With a remote brain, a working folder whose name is not a valid namespace name
  (say `My Repo`) no longer silences involuntary recall and tripwires: the brain
  refused the whole request; the name is now left out of what is sent, and crow
  and the persona still recall.
- A `MEMORY_GRANT` set only in a client's MCP server `env` block now fences
  that client's hooks too. Every gingugu server (stdio, or the remote-mode
  proxy) publishes the grant it runs under for its client's hooks; involuntary
  recall, tripwires and minion warm-up apply it. If the hook's own
  `MEMORY_GRANT`, or two of the client's servers, disagree, the hooks stay
  quiet and log why instead of picking one. A fenced server that crashes or
  refuses its grant leaves its publication behind, so the hooks stay quiet
  rather than open; a normal stop (including SIGTERM) withdraws it. Servers started from a minion's
  agent file mark themselves (`MEMORY_SERVER_ROLE: "minion"`, now in the
  harness templates) and do not fence the client's hooks. Rerun
  `gingugu harness --force` in a repo whose agent files predate this: an
  unmarked minion server disagrees with the main one, and the hooks stay quiet
  while that minion runs. New dependency: `psutil`.
- A minion whose `brain` server cannot load says why. Claude Code ignores the
  inline `mcpServers` of a project agent file until the folder is trusted, and
  the minion used to start with no memory and no explanation. The warm-up now
  tells it, and `gingugu harness` warns when it installs into an untrusted repo.
- Bookkeeping no longer counts as a fresh write. Resolving a claim, replacing
  tags or pinning a memory used to move its `updated_at`, which put an old note
  back into the next `memory_context` recency bucket and refreshed its
  freshness anchor for scoring and review hints. `updated_at` now moves only
  when one of the memory's own fields (title, content, type, confidence,
  metadata, provenance, about) changes value.

---

## [0.22.1] - 2026-10-06

### Fixed

- `gingugu harness --migrate --dry-run` reports the move of the old kit's
  `hooks/utils/` files that the real run makes. The hooks the run replaces with
  gingugu's own no longer count as still needing them.
- `gingugu harness` on a repo without a `CLAUDE.md`: the dry run and the real
  run both report it as a new file (`# <dirname>` + the protocol block), instead
  of "nothing to do" followed by "added below your existing rules". A dangling
  `CLAUDE.md` symlink is skipped, never written through.
- A forced rewrite of identical bytes reports `no change` and writes nothing, so
  a `--migrate` rerun no longer reports overwriting every hook.
- A dry run over an existing file says `would overwrite`, and its warning says
  the file "would be" backed up.

---

## [0.22.0] - 2026-10-05

### Added

- **`gingugu harness`: the full Claude Code kit, on top of `init`.** Runs `init`,
  then adds a secrets-and-`rm` guard hook, one JSON-lines logger for every other
  hook event (metadata only, never contents or prompts), an owner-only
  transcript backup under `.claude/data/` before compaction, three fenced minions
  (`repo-scout`, `security-reviewer`, `ai-docs-auditor`), the `/creating-pr`
  skill, an `.ai/` knowledge base scaffold, a managed `CLAUDE.md` block (left
  out when `CLAUDE.md` already carries its own knowledge-base section), and
  `permissions.deny` entries for Opus minions and destructive git and `rm`
  commands. Nothing it installs calls out to the network or needs an API key.
  Plain `init` is unchanged.
- **`gingugu harness --migrate` and `--prune`: move a repo off an older hook
  kit.** `--migrate` replaces gingugu's own hooks (with a `.bak`), unwires the
  legacy one-script-per-event loggers in favour of `log_event`, resets gingugu's
  hook commands to their current flags, and retires the legacy scripts into
  `.claude/hooks/retired/` behind exit-0 stubs so a running session is never
  blocked. A script counts as the old kit's only by name *and* the kit's
  fingerprint; repo-specific agents, skills, unknown hooks and symlinks are
  untouched. After a restart, `--prune` removes only what a hash manifest proves
  it moved and nothing still wires - edited files and still-wired stubs stay.
  `--prune --dry-run` lists exactly what the real run then removes.

### Fixed

- **`gingugu init` git-ignores the backups it leaves at the repo root.** A
  refreshed `CLAUDE.md` or `AGENTS.md` leaves `CLAUDE.md.bak` / `AGENTS.md.bak`
  beside it; both are now in the `.gitignore` rules `init` appends.
- **New `.gitignore` rules join `init`'s existing block.** A rerun that adds
  rules puts them under the header an earlier run wrote, instead of opening a
  second block with the same header.
- **A refreshed managed block keeps the blank line after it.** Re-running
  `init` dropped the blank line between its `CLAUDE.md` block and whatever
  followed, rewriting the file (and leaving a `.bak`) for a change nobody made.
- **`gingugu init` run from the home directory no longer wires global hooks.**
  `~/.claude/settings.json` is Claude Code's user-level settings, loaded in
  every project, so hooks wired there pointed at a project's
  `.claude/hooks/` and blocked prompts in any project without its own `init`.
  From home, `init` now refreshes the managed `CLAUDE.md` block and the
  `mcp__brain` permission only, and says to run `gingugu init` inside each
  project.

---

## [0.21.4] - 2026-10-05

### Fixed

- **The remote-mode proxy exits when its client does.** An MCP client shuts a
  stdio server down by closing its stdin. The proxy noticed, but never closed
  its own output stream, so the process lived on afterwards - holding a brain
  session - until something killed it. It now exits cleanly.
- **A refused machine token gives its clean message again.** In remote mode,
  "the brain refused the machine token - run `gingugu remote login`" came out
  buried in a traceback; it now prints alone, with exit code 1.

---

## [0.21.3] - 2026-10-04

### Fixed

- **Remote mode rides out a brain that is slow to answer at startup.** The
  proxy's startup check made one 3-second probe and refused to start on a miss,
  and an MCP client does not retry a server that exits at startup - so a brain
  on WiFi that lost the first packet after a quiet spell (radio power saving, a
  cold `.local` lookup) cost the whole session its memory. The check now keeps
  probing for up to 15 seconds with a short backoff before refusing, well
  inside Claude Code's 30-second connect timeout. A brain that answers first
  time costs no wait.

---

## [0.21.2] - 2026-10-04

### Fixed

- **A brain restart no longer costs a remote client its next calls.** A
  restarted brain has forgotten every derived token and every MCP session, so
  the first calls from a long-lived proxy came back `remote brain unavailable,
  reconnecting` - every call of a concurrent batch. The proxy now renews its
  token and retries a request the brain refused with 401, re-sends once on a
  fresh session a request it refused with 404, and holds new calls for up to
  5 seconds while it reconnects. Both refusals happen before any tool runs, so
  nothing is written twice; a call whose fate is unknown is still failed,
  never replayed, and so is a refused call more than 10 seconds old, which the
  client may already have sent again. A brain that refuses every new token
  gets at most one fresh token per 10 seconds, not one per call.

---

## [0.21.1] - 2026-10-04

### Fixed

- **Remote mode connects from Claude Code 2.1.287+.** Its `server/discover`
  probe, sent before `initialize`, was forwarded to the brain, which rejected
  it with HTTP 400; the proxy took that as a lost link and failed the
  `initialize` that followed. The proxy now answers any request before
  `initialize` itself with `-32601 Method not found`, and the client falls
  back to a plain handshake.

---

## [0.21.0] - 2026-10-04

### Added

- **Machine tokens.** `gingugu token add NAME --owner` mints a named
  full-access token for one of your own machines, revocable on its own;
  `gingugu token list` marks it `owner`. A `*=write` grant spec is still
  refused, so full access is only ever minted explicitly.
- **`gingugu token ssh-mint [--name NAME]`**, an `authorized_keys` forced
  command: a key restricted to it can mint (and rotate) one machine token by
  sending `mint NAME`, and nothing else. `--name` pins the key to one machine,
  so with one key per machine a revoke sticks. Rotation never overwrites a
  scoped token.
- **`gingugu remote`** chooses which brain a machine talks to. `login URL --ssh
  USER@HOST` mints the machine token over SSH straight into the OS keychain
  (never printed, `~/.ssh/config` ignored); `on URL` / `off` switch the machine;
  `status` shows the active brain. Local is the default with no setting at all,
  and `MEMORY_REMOTE_URL` overrides it for a single client (`off` forces local).
- **Remote mode: a bare `gingugu` is a stdio proxy.** When `gingugu remote on`
  or `MEMORY_REMOTE_URL` selects a remote brain, `gingugu` relays MCP JSON-RPC
  over stdio to `gingugu serve` (streamable HTTP) and never opens the local DB,
  so every client config stays `command: gingugu`. It refuses to start (exit 2)
  on a malformed, blank or `*=write` `MEMORY_GRANT`, on a `MEMORY_GRANT` with
  `MEMORY_CREDENTIALS_ENABLED` not `false` (a scoped client never gets the vault),
  on no keychain token (it points at `gingugu remote login`), and on an
  unreachable brain. Plain `http` to a non-loopback host warns.
- **Remote mode keeps the credential vault local.** The vault is the machine's
  keychain, which a remote brain cannot serve, so with credentials on the proxy
  serves `credential_*` itself from the local database's vault tables (`into`
  included) and swaps them for the brain's in `tools/list`. A credential call
  never reaches the brain and still answers while it is down. `credential_get`
  refuses `reveal` in remote mode (use `into`), so an inline secret cannot be
  relayed on to the brain by another tool call. With
  `MEMORY_CREDENTIALS_ENABLED=false`, `credential_*` is stripped and refused.
- **Persona session tokens.** The proxy trades the machine's owner token at
  `POST /token/derive` (owner tokens only; scoped and derived tokens get 403)
  for a short-lived derived token: in memory, TTL up to 1 hour, SHA-256 only, at
  most 256 live, dropped when the server restarts. It carries the client's
  `MEMORY_GRANT` (full if unset) and a **home** namespace (the client's
  `MEMORY_NAMESPACE`); the owner token never goes on `/mcp`. A call that names
  no namespace defaults to the token's home instead of the server's configured
  namespace. A derived token never reaches `credential_*`, even when full.
- **Proxy resilience.** The proxy refreshes its token at half the TTL, reuses it
  across reconnects, re-derives after a 401, reconnects with backoff (0.25s
  doubling to 5s) and replays the client's `initialize` itself, so a long-lived
  client never re-handshakes. Requests in flight at a loss are failed, never
  replayed; requests while the brain is down get an immediate error. A 429 from
  `/token/derive` is treated as transient. A rejected owner token ends the proxy.
- **The hooks follow the brain.** With a remote brain on, involuntary prompt
  recall, tripwires and minion warm-up stop reading the local DB and ask the
  brain instead, over four owner-token-only routes on `gingugu serve`:
  `POST /hook/recall` (the brain embeds, ranks and logs the prompt),
  `/hook/tripwires` (rules, matched locally and cached for 60 seconds, the last
  copy kept while the brain is unreachable), `/hook/trip` and `/hook/warmup`.
  Per-session suppression stays on the machine and is sent with each request,
  so the brain keeps no session state. A brain that cannot answer leaves recall
  and warm-up quiet and tripwires on their last rules; no hook falls back to
  the local database. A trip's text is cut to 2000 characters before it is sent.
- **`MEMORY_PERSONA`**, an agent's own namespace. Involuntary prompt recall,
  tripwires and the SessionStart contract load `crow`, then the persona, then the
  repo. `crow` is the layer every persona shares (the user's rules, preferences,
  cross-project lessons); a persona's self (reflections, its own failure modes,
  opinions) lives in its persona namespace. The memory protocol is now three
  layers. A malformed value is ignored.

### Changed

- The `gingugu token` CLI moved from `serve_tokens.py` to `token_cli.py`.
- `server.build()` returns the MCP app and its `ServerContext`
  (`build_server()` wraps it); `serve.build_app(..., ctx=)` mounts the hook
  routes when given the context.
- `FastEmbedProvider` serialises model loading and encodes behind one lock:
  `gingugu serve` now encodes from worker threads as well as the event loop.
- The prompt hook's per-session state file name is sanitised like the other
  hook state files.
- `BearerAuthMiddleware` resolves a header to a grant and a kind (owner, derived,
  scoped), and `gingugu serve` builds its app in `serve.build_app`.

### Fixed

- In remote mode `memory_stats` reports this machine's credential vault (count
  and expiry flags), not the brain's, matching where `credential_*` is served.
- In remote mode a malformed entry in the brain's `tools/list` is dropped
  instead of tearing down the connection and failing every request in flight.
- The test suite runs locally on a machine switched to a remote brain: the
  remote setting is sandboxed like the other per-user settings.

### Security

- A remote URL carrying a username or password is refused, and never echoed.
- The pre-tool-use hook matches dotenv files case-insensitively: `.env`,
  `.env.local` and `.env-x` are blocked, `.envrc` and `.env_local` are not, and
  neither is a name glued to a letter, digit, underscore or dot, so
  `gingugu.env` is no longer blocked and `.ENV` is.
- A hostile repo directory name is dropped from the SessionStart contract rather
  than pasted into an instruction to the model.
- The minion fence closes a Glob whose pattern starts with a single separator
  (`\Users\...`) on Windows under Python 3.13, where `os.path.isabs` no longer
  counts it as absolute although it still resolves against the current drive.

---

## [0.20.0] - 2026-10-02

### Added

- **Warm minions: a subagent gets a fenced, pre-loaded brain of its own.**
  - `MEMORY_GRANT` fences a stdio server the way a scoped serve token fences
    `gingugu serve`: `MEMORY_GRANT="my-project=read,minions=write"` runs through
    the same store chokepoints, closes the whole-brain tools, and reads anything
    outside the grant as not found. Unset means the full grant, as before. A bad
    spec, a set-but-empty value, or `*=write` makes the server refuse to start
    (exit 2) rather than fall back to the whole brain. A granted write namespace is created on first
    write, so a minion can have a scratch namespace.
  - Fenced agent files: a `.claude/agents/*.md` declares its own `brain` stdio
    server (inline `mcpServers`, with `MEMORY_GRANT` and
    `MEMORY_CREDENTIALS_ENABLED=false` in its `env`), lists `mcp__brain` in
    `tools`, and disallows the inherited `mcp__gingugu` server, which would
    otherwise hand it the parent's full brain.
  - `gingugu hook subagent`, wired by `gingugu init` as a `SubagentStart` hook
    (`.claude/hooks/subagent_warmup.py`): warms a minion before its first turn.
    `SubagentStart` carries no task, so `gingugu hook tool` stashes the spawning
    `Agent` call's prompt (300s TTL, owner-only file, stashed only for fenced
    agents) and the warm-up uses it as the task hint,
    ranks `memory_context`-style on a read-only connection under the agent
    file's grant, and injects compact lines as context. An agent file with no
    grant gets no warm-up.
  - A minion fence in `gingugu hook tool`, active only inside a subagent
    (`agent_id` in the payload): file tools on the brain's data directory, and
    `Grep`/`Glob` searches rooted at or above it, are denied; shell commands that name the data directory, the database,
    the `sqlite3` CLI or the `gingugu` CLI are denied (a speed bump, not a
    wall); and the write tools and `credential_*` tools of the inherited
    `gingugu` server are denied, so built-in agents such as Explore hold a
    read-only brain. Independent of `MEMORY_TRIPWIRES`;
    `MEMORY_MINION_FENCE=off` disables it. The fence prevents accidents; it
    does not stop a hostile process running as the same user.

### Changed

- `gingugu init` now wires five hooks (adds `SubagentStart`). The tripwire
  doorway passes `mcp__gingugu__*` through inside a subagent so the minion
  fence, not the tripwire, decides those calls.
- `gingugu init` allows `mcp__brain` in `permissions.allow`, both in the repo's
  `.claude/settings.json` and the user-level `~/.claude/settings.json` (backed
  up to `settings.json.bak`, idempotent, an unparseable file left alone), so
  fenced minions - including global ones in `~/.claude/agents/` - can call their
  own server in any repo.

### Fixed

- **`gingugu serve` answers clients on other machines.** With
  `MEMORY_SERVE_HOST=0.0.0.0`, a client that reached the server by a LAN host
  name or IP got `421 Misdirected Request`: the MCP SDK's DNS-rebinding
  protection, enabled for its `127.0.0.1` default host, only accepted
  `localhost` Host headers. The server now tells the SDK its real bind host. A
  loopback bind keeps the Host check; a LAN bind relies on the Bearer token.

---

## [0.19.0] - 2026-10-01

Twenty-nine PRs (#65-#93). The brain can now be shared safely: `gingugu serve`
gains per-client scoped tokens. Memory learns to stop an agent at the action
(tripwires), to say a tool exists (capability pointers), and to record how a
claim was reached and what it is for (provenance, aboutness). Retrieval reads
past the embedder's 512-token window, and a scoped lookup that finds nothing
widens on its own. **Breaking:** `credential_get` redacts secret values by
default.

### Added

- **Scoped serve tokens: each client of `gingugu serve` gets only the
  namespaces it needs.** `gingugu token add NAME --ns my-project=write,crow=read`
  mints a token (printed once) whose grant maps namespaces to `read` or `write`,
  with `*` for any namespace; `gingugu token list` and `gingugu token revoke`
  manage them, and a revoke takes effect on the next request without a restart.
  Only a SHA-256 of each token is stored, in `<db-dir>/serve_tokens.json`
  (`0600`). The owner token (`MEMORY_SERVE_TOKEN` or `<db-dir>/serve_token`)
  keeps full access. The grant is enforced by the server at the store, not by
  the client: anything outside it reads as not found rather than forbidden; an
  omitted `namespace` means the token's namespaces; widening, spreading
  activation, related extras, the context cross-namespace bucket, the
  capability lane, edges, tripwires and stats all stay inside it; and writing
  an edge needs write on both ends. `memory_export`, `memory_import`,
  `memory_dream`, the `credential_*` tools and every `memory_namespaces` action
  except `list` are closed to scoped tokens. stdio, the CLI and the owner token
  behave exactly as before. A grant of `*=write` is the owner token's access
  and is refused for a scoped token. No schema migration and no tool signature
  change.

- **Capability pointers: memory can say a tool exists, not just how to do the
  job by hand.** A new `capability` memory type carries
  `metadata={"capability": {"run": "...", "path": "..."}}`: `run` (how to
  invoke it) is required, `path` (where it lives) is optional. `memory_store` and
  `memory_update` validate the final state: a `capability` needs a valid block,
  the key is refused on every other type, and unknown fields are refused. Every
  read (full and compact, on every surface) shows `capability: {run, path,
  exists}`, where `exists` checks the path on disk at read time. Relative paths
  resolve against the namespace's repo path, and `exists` is `null` when that is
  unknown or under `gingugu serve`. `memory_recall` gains a `capabilities`
  section from a second, capability-only semantic pass (up to 2, cosine floor
  0.68, never repeating a main hit), so a pointer is not buried under the
  procedure notes it replaces. The involuntary-recall hook treats capabilities
  as actionable. No schema migration.

- **The memory protocol teaches the habit.** `gingugu init`'s managed rules
  block now says to store a reusable script as a `capability`, and to check a
  recall's `capabilities` before writing one.

- **Tripwires: involuntary recall at the action.** A new `memory_tripwire`
  tool (`add` / `list` / `remove` / `test`) binds a memory to a tool call with
  two regexes: one full-matched against the tool name, one searched in the
  call's input (the command for `Bash`, `file_path` for `Edit` / `Write` /
  `Read`, `notebook_path` for `NotebookEdit`, otherwise the input as sorted
  JSON). A new `PreToolUse` hook, `gingugu hook tool`, checks each pending call
  and denies the first match per session per memory, with the memory's title
  and summary as the reason; the same call re-issued unchanged passes. A deny
  is the only way to speak before a call runs, since a `PreToolUse`
  `additionalContext` lands beside the result. No embeddings and no model
  judgment. `mcp__gingugu__*` tools never trip, so a bad tripwire can always
  be repaired; pinned memories still trip. `test` is a dry run that never
  denies and never logs. Each trip is recorded in `query_log` as
  `tool='tripwire'`. Every failure exits 0 into the normal permission flow.

- **`MEMORY_TRIPWIRES=off` disables the tripwire hook.**

- **`gingugu init` wires a fourth hook.** It merges a `PreToolUse` entry into
  `.claude/settings.json` and installs `.claude/hooks/pre_tool_tripwire.py`,
  which drops `mcp__gingugu__*` in stdlib before the package is loaded.

- **Retrieval queries are recorded in a new `query_log` table** (schema
  migration 015). One row per query from `memory_recall`, a `memory_search`
  with a `query`, a `memory_context` `task_hint`, and the involuntary-recall
  hook's prompt, with the results in rank order and the namespace scope the
  query ran in (`*` for every namespace). A query that found nothing is still
  a row. Local to the same SQLite file as the memories and never pruned; it
  is the raw material for measuring recall against real phrasing.
  `memory_stats` reports `query_log_rows` alongside `access_log_rows`.

- **`memory_store` and `memory_update` take `provenance` and `about`.**
  `provenance` declares how the writer came to believe the memory -
  `user-asserted`, `measured`, `file-derived`, or `self-concluded` - enforced
  at the application layer, not a SQL constraint; any other value is
  rejected. It is orthogonal to `confidence`: a `verified` memory can still
  be `self-concluded`, and surfacing that in every payload, including
  compact ones, is the point - a stored opinion arrives visibly contestable
  instead of reading as settled fact. `about` declares what the memory is
  for, in the user's own words for the thing rather than the words of what
  was done, and is indexed on both sides of hybrid search - a new
  `memories_fts` column, and part of the embedding text, placed between
  title and content so it always sits inside the encoder's window. A memory
  with no `about` embeds byte-identically to before, so no stored vector or
  piece span goes stale. Neither field advances `last_confirmed`. On
  `memory_update`, `""` clears either field. `source` is untouched and
  stays what it always was: the occasion a memory was written.

- **Recall and search widen to every namespace when the scoped lookup finds
  nothing.** A `memory_recall`, or a `memory_search` with a `query`, that comes
  back empty in the namespaces it was scoped to reruns once across every
  namespace with the same filters. The response says so with `widened_from`
  (the namespaces it missed in) and `scope: "all"`, and every hit still carries
  its own `namespace`. A filter-only `memory_search` sweep never widens: "none
  here" is its answer. `memory_context` is unchanged.

- **`memory_stats` accepts a comma-separated `namespace` list**, same CSV
  semantics as `memory_recall`/`memory_search`: names are de-duplicated
  order-preserving and an unknown name fails the whole call and names it. The
  response returns the three namespace-independent fields (`namespaces`,
  `access_log_rows`, `credentials`) once under `global`, plus each namespace's
  own scoped stats under `by_namespace` - collapsing the session-start
  protocol's old two-call pattern (`memory_stats(namespace="crow")` then one
  per project) into a single call that computes the shared block once instead
  of once per namespace. `review_limit` applies to every namespace's block. A
  single name and the unscoped call keep their exact current shape.

- **`memory_relate` accepts a batch.** `edges` takes an array of up to
  `MAX_BATCH_EDGES` (100) objects, each with `source_id`, `target_id`, and a
  required `relation_type` (no default per op), mutually exclusive with the
  single-edge fields. The whole batch is validated before anything is written
  and applied inside one transaction, so a failure partway through rolls back
  everything already written in that call - the same all-or-nothing principle
  as `memory_unrelate`'s existing batch. Relate is idempotent on
  `(source_id, target_id, relation_type)`, so each result reports `created` or
  `exists` rather than pretending a no-op was a write. The single-edge
  response is unchanged.

- **`gingugu serve -h`/`--help` prints its usage instead of starting the
  server.** `serve()` takes no arguments, so the flag used to be silently
  matched and discarded while the HTTP server started anyway. The new usage
  text lists the real names and defaults of every environment-only knob
  (`MEMORY_SERVE_HOST`, `MEMORY_SERVE_PORT`, `MEMORY_SERVE_TOKEN`,
  `MEMORY_LOG_LEVEL`, `MEMORY_CREDENTIALS_ENABLED`), and any other argument
  after `serve` is now a hard error (exit 2) instead of being ignored.

- **Long memories get a vector for their tail, and a keyword match picks which
  piece search compares.** The encoder reads a fixed token window - 512 for
  the default bge-small - and truncates whatever does not fit, silently.
  Measured on a real brain, 79.1% of memories are longer than that, so the
  semantic half of hybrid search had never seen anything past a memory's
  opening.

  Every memory is now split into window-sized pieces cut on the encoder's own
  tokens, with a small overlap so a phrase spanning a boundary still lands
  whole in one piece. Piece 0 is the head, whose vector already lives in
  `memory_embeddings`, unchanged; every piece past it gets its own vector in a
  new `memory_chunks` table (schema migration 013, additive - `PRAGMA
  user_version` moves to 13). At query time a memory in the keyword pool is
  scored on exactly ONE piece - the one holding the most distinct query
  words, ties to the head - never the piece cosine likes best. Scoring by
  best match was measured first and rejected: every long sibling then gets
  several chances to match a query, and the head's matches get buried by the
  tail's gain. A memory outside the keyword pool keeps its head vector, since
  measured there pieces add nothing.

  Only a backend that exposes token offsets is pieced (`FastEmbedProvider`,
  via a no-truncation copy of fastembed's own tokenizer); Ollama and disabled
  embeddings are unaffected and keep searching on the head alone.

  Measured on a real brain copy, 383 position-stratified questions: mrr
  0.2675 -> 0.284, recall@1 0.159 -> 0.178, recall@5 0.397 -> 0.423; tail mrr
  0.197 -> 0.256, head 0.337 -> 0.323. +7ms/search.

- **`gingugu embed` finishes the backfill in one run.** The server embeds one
  small batch per startup on purpose, so a cold model download never blocks
  the process an editor is waiting on - the wrong default right after an
  upgrade that changes what gets embedded, where an existing brain would
  otherwise need one restart per batch. `gingugu embed [--batch-size N]` runs
  the same backfill to completion instead, embedding both vectors and pieces;
  about five minutes on an existing brain of a few thousand memories. Safe to
  interrupt and re-run: every batch commits, and an already-current memory is
  never re-selected.

- **The benchmark generates its own labelled probe sets
  (`bench/probes.py`, `python -m bench --generate-probes`; dev-only, not
  shipped in the package).** Hand-labelling caps a golden set at a few dozen
  questions, and a few dozen binary questions cannot resolve a ranking change:
  at 30 questions one question is worth 0.033, so any delta under a few points
  is indistinguishable from noise.

  The generator picks a property a `SELECT` can prove instead of one a human
  judges: **a phrase occurring in exactly one memory of a namespace has exactly
  one correct answer.** Nobody adjudicates, every candidate is re-verified
  against the corpus before it is emitted, and the property is asserted for
  every generated question in the test suite. Questions are drawn only from
  template families (3+ memories in a namespace sharing a title shape), which
  is the corpus structure that makes sibling memories hard to tell apart.

  Deprecated memories are excluded as answers, because search withholds them by
  default and a target it is designed never to return is an unwinnable question
  rather than a hard one. They are still scanned when proving a phrase unique,
  where they remain evidence: a phrase shared with a deprecated memory is not
  unique, and a wrong label is a worse defect than a missing question.

  On a real 2,542-memory brain this yields 126 questions - roughly 4x the
  resolution of the hand-labelled set - and it immediately separated a retrieval
  defect into a candidate-pool miss (unreachable by any re-ranking) and a
  ranking failure. Four prospective ranking changes were measured against it and
  rejected before reaching `src/`.

  Every target is probed up to three times, with a phrase from its head, middle
  and tail, and results are reported per position. The embedder reads only a
  memory's first 512 tokens, and most memories in a working brain are longer,
  so a question drawn from a memory's opening measures only the part the
  semantic side can see. The stratified set reports the tail separately, where
  it runs well below the head (mrr 0.197 against 0.337 on a real brain).

  Generated sets contain real memory content and stay in the gitignored
  `bench/local/`; only the generator is committed.

- **`FixtureMemory.age_days` backdates a fixture row**, so the committed CI
  corpus can express a graded-age cohort at all. Backdating lives in the bench
  layer rather than as a parameter on `MemoryStore.create`: a production write
  path that can stamp an arbitrary `created_at` is a way to corrupt a real
  store. The fixture gains a five-member, length-balanced template family whose
  two questions pull in opposite directions on purpose - one wants the newest
  sibling, one wants the oldest - so a fix cannot satisfy the benchmark by
  always preferring one end.

- **`memory_dream(action="accept", ..., reverse=True)` writes an edge the other
  way round.** The orphan pass always makes the orphan the proposal's subject,
  which is an artifact of how candidates are found rather than a claim about
  direction - cosine is symmetric, causation is not. A correct pair proposed
  the wrong way round previously had to be rejected and the relation written by
  hand, losing the link between the edge and the finding that produced it.
  Passing `reverse` on a cluster or core proposal is an error, not a silently
  ignored flag.

- **The dream pass learns when to run: `gingugu dream --if-idle`.** The
  consolidation pass could already run unattended; nothing arranged for it to.
  This adds the scheduling half, and deliberately without a daemon - the OS
  timer (cron, launchd, Task Scheduler) handles recurrence, and the command
  itself decides whether now is the moment. A skipped tick costs 0.42s and
  exits 0; a real run takes ~24s on a 1,900-memory brain.

  Two guards, answering different questions. A new one-row `activity` table is
  stamped by the server on every tool call, so "last active" means someone
  *used* the brain rather than a process being alive - an editor holds the
  server open all day without touching a memory, and that is exactly when the
  pass should run. A `dream_lock` row, taken under `BEGIN IMMEDIATE` and
  carrying an expiry, keeps two passes from computing the same PageRank at
  once without leaving a crashed holder blocking every future run.

  Returning to the keyboard stops a run already under way. The check sits
  between passes rather than inside them: a pass is the unit that produces a
  coherent set of findings, and whatever finished before the stop is kept,
  since staging is per-pass and every proposal is idempotent on re-run.

  The same threshold serves as both the gate and the cancellation check, so
  the two cannot drift into disagreeing. Configure it with
  `MEMORY_DREAM_IDLE_MINUTES` (default 20) or `--if-idle=MINUTES`.

- **Involuntary recall: memories that arrive without being asked for.**
  `gingugu init` now installs a `UserPromptSubmit` hook, and `gingugu hook
  prompt` decides what it surfaces. Every other retrieval path answers "what
  did you ask for"; this one answers "what should have arrived anyway", on
  every turn, with no tool call and no decision by the agent.

  Because injected context arrives wearing the authority of the system rather
  than the tentativeness of a search result, the whole design is built around
  refusing. A miss costs nothing. A false positive misleads. So a memory has
  to clear five independent gates: a length floor, an absolute cosine bar, a
  **margin above the median of its own sweep**, a BM25 match on the same
  prompt, and not having been surfaced already this session. Pinned and
  superseded memories are excluded outright - the first is already in context
  unconditionally, the second is knowledge the store has recorded as replaced.

  The margin is the part that matters. A flat threshold admitted so much that
  the 3-memory cap was doing the selecting: 207 of 224 firings hit it. Judging
  each hit against the median of its own sweep makes the test relative, so a
  prompt with nothing distinctive to say surfaces nothing however high its
  absolute scores drift. Measured on 548 real prompts, the shipped
  configuration fires on 5% of turns with a mean of 1.7 memories, and only 8
  of 28 firings reach the cap.

  Nothing about it can break a session: every failure path exits 0 in silence,
  the database is opened read-only, and roughly 44% of prompts are rejected on
  length before the encoder is ever imported. `MEMORY_RECALL_HOOK=off`
  disables it; the bar, margin, cap and floor are each env-tunable.

- **`bench/gate.py` replays a real prompt corpus through that gate.** The unit
  tests pin the arithmetic but cannot tell you whether the thresholds are the
  right ones, which is only answerable against real prompts and a real brain.
  The harness is committed; the corpus is not, and belongs somewhere already
  gitignored.

- **`memory_search(pinned=...)` can enumerate the always-present tier.** Pins
  load unconditionally at every session start, so they are the memories most
  worth auditing, and until now they were the one set the tool surface could
  not list: `memory_context` returns them mixed into ranked buckets, capped by
  `limit` and scoped per namespace. The filter is tri-state, so `True` returns
  only pins, `False` only unpinned memories, and omitting it ignores the flag.
  It composes with every other filter and works with or without a query, so
  `pinned=True` with no namespace enumerates every pin in the store.

- **`memory_stats` reports character cost in a new `size` block.** Counts are
  the metric that is easy to get, so counts were the only metric reported, and
  a store can be correct in composition while a single entry eats the budget.
  `size` carries `total_chars`, `mean_chars`, `pinned_chars` and
  `largest_pinned_chars`. `pinned_chars` is the one to watch: pins are the only
  part of the store paid for on every call regardless of relevance.
  `largest_pinned_chars` is the skew check, because a tier dominated by one
  entry is not improved by adding better ones to it.

- **The access log now records which memories were retrieved together.** Every
  `access_log` row carries the id of the MCP session that asked for it, so the
  log answers "these were read alongside each other" and not only "this was
  read at 14:02". The column existed and had never been written; the signal is
  behavioural, earned by use rather than authored. Nothing about the tool
  surface changes. The id is `NULL` when no session is in flight, deliberately:
  a shared placeholder would group unrelated reads into one false session.

- **The dream pass: deterministic consolidation that never touches the brain.**
  A new `memory_dream` tool and a `gingugu dream` command run three published
  algorithms over the relation graph and stage what they find in a new
  `proposals` table. PageRank answers "what is the graph leaning on?", label
  propagation finds the communities the edges already form, and cosine
  similarity finds the closest neighbour for a memory no edge touches.

  Every one of them stops at the same line: **math finds structure, and
  structure is not content.** Centrality proposes a rank, not the conclusion
  that central means identity. Clustering proposes membership, not a name.
  Similarity proposes a pair, not the relation type - a score says two texts
  are about the same thing and contains nothing about whether one superseded,
  caused, or contains the other.

  So accepting a proposal is where the judgment is supplied, and the tool
  insists on it: an `edge` accept without `relation_type` is refused, a
  `cluster` accept without `tag` is refused. That refusal is the point. If an
  untyped pair were quietly written as `related_to`, the arithmetic would have
  chosen a relation type after all, by default.

  Nothing in `dream/` has a write path to `memories` or `relations`, which is
  what makes the pass safe to schedule - the worst a bad run can do is waste a
  reader's time. Re-running refreshes pending scores and never resurfaces a
  decided proposal, so a nightly job cannot become a nagging machine.

  Measured on a 1,891-memory store: 2,208 edges, 192 orphans, one run staging
  48 proposals. Schema migration 011.

### Changed

- **`gingugu serve` logs where it saved a newly generated owner token, never
  the token itself.** Read it from `<db-dir>/serve_token`. Under a supervisor,
  stderr is a retained journal that other users and log shipping can reach,
  and the owner token is full access, credential vault included.

- **Schema version 16.** Adds the `tripwires` table (`memory_id` cascades on
  delete) and its `memory_id` index. Nothing existing is altered.

- **Schema version 15.** Adds the `query_log` table and its `created_at`
  index. Nothing existing is altered.

- **Schema version 14.** `memories_fts` gains a third indexed column,
  `about` (`title`, `content`, `about`), with all three sync triggers rebuilt
  to match and a full FTS `rebuild` after. The migration is re-runnable and,
  measured on a copy of a 2716-memory real brain, ran in 0.30s with every
  row, every FTS hit, and every `source` value preserved.

- **`memory_recall` with no `namespace` on an unconfigured server searches
  every namespace** instead of the `default` fallback, and reports
  `scope: "all"`. With neither `MEMORY_NAMESPACE` nor `MEMORY_NAMESPACE_PATH`
  set there is no current project to scope a read to. Writes still fall back
  to `default`.

- **BREAKING: `credential_get` redacts secret values by default.** A secret
  field now comes back as `{"is_secret": true, "redacted": true}` instead of its
  value, and a redacted get does not read the keychain at all. A tool response
  lands in the transcript and in any client-side tool log, so returning the
  value by default put every secret there on every use. Two new parameters:
  - `into` - an absolute path. Writes exactly one secret field to that file with
    mode `0600` (raw value, no trailing newline) and returns only the path, byte
    count and mode. Symlinks, directories, missing parents, relative paths,
    non-secret fields and a locked keychain are all refused before a byte is
    written. Refused under `gingugu serve`, where it would write to the
    server's disk.
  - `reveal=true` - the previous behaviour, as an explicit opt-in. Cannot be
    combined with `into`.

  Callers that read `value` from a secret field must pass `reveal=true` or move
  to `into`. The memory protocol installed by `gingugu init` now teaches `into`.
  Non-secret fields and `credential_list` are unchanged.
- **`gingugu init` now installs `sink-the-ship` as a skill, not a slash
  command.** It writes `.claude/skills/sink-the-ship/SKILL.md` in place of
  `.claude/commands/sink-the-ship.md`. Anthropic's docs describe the commands
  directory as the predecessor format and steer new work to skills, which are
  directories that can carry supporting files - and supporting files load only
  when they are actually opened, so reference material stops costing context
  until it is needed. The invocation is unchanged: it is still `/sink-the-ship`,
  because a skill takes its command name from its directory.

  Shipping the older format did not just date the install, it pinned every repo
  that ran `gingugu init` to it. A repo that converted its own copy to a skill
  got the command written back on the next run, leaving two definitions
  answering to one name.

  An existing `.claude/commands/sink-the-ship.md` is therefore **retired** on
  the next run, with a `.bak` kept, and this needs no `--force` - the duplicate
  is a correctness problem and nothing is lost by fixing it.

  Retirement requires the file to be **byte-identical** to the template we would
  have written. A copy that differs by so much as a line is yours: it is never
  deleted, and the run says so. That covers both a file we never wrote and one we
  wrote that you have since edited - the managed-file marker records only that it
  left our hands, and it sits in a comment above the part you would actually
  change. Ownership is never the test for whether bytes may be destroyed, which
  is the lesson the `--force` backup bug already taught once.

- **Cluster proposals are ranked on tag evidence instead of an arbitrary
  order.** Every community that clears the density floor scores exactly 1.0 on
  a real graph, so the previous sort left findings tied and broke the tie by
  id while the queue claimed "strongest finding first". Ranking now uses the
  one signal about a group that does not encode *when* it was written: the
  tags its members already carry, weighted by inverse document frequency.

  Coverage alone is not enough, and that is measured rather than assumed. Every
  store grows a handful of tags carried by a large share of it; those blanket
  any group drawn from that region while saying nothing about it, exactly as a
  date tag does. Scored against 15 hand-decided clusters (AUC, 0.500 = chance):
  plain coverage 0.560, coverage x IDF 0.680, plus the skip below **0.750**.

  Cluster proposals now carry `tag_score`, `tag_cohesion`, `tag_gap`,
  `dominant_tag` and `shared_tags`, so the basis for an ordering can be checked
  rather than trusted. Date-shaped and sail-ordinal tags are excluded from all
  of it.

- **A cluster whose strongest tag is already on every member is no longer
  staged.** Accepting it could apply nothing, so it spends a reviewer's
  attention to reach "no change". A logical rule rather than a tuned one, and
  the single largest improvement to the ranking.

- **The two modules still over the 300-line limit were split, each along a seam
  it already had.** Both were long because they were heavily documented, so
  cutting on the line count would have separated every migration's reasoning
  from the code it explains - the documentation was the thing worth keeping.

  `database.py` (547 lines) split on *what a migration does*: `migrations/`
  now holds the ordered registry, `LATEST_SCHEMA_VERSION`, the WAL-aware
  pre-migration backup and `migrate()`, with `migrations/schema.py` for
  structural work (tables, columns, FTS5 triggers) and
  `migrations/claim_derivation.py` for the five migrations whose whole job is
  re-reading prose that never changed. `database.py` keeps the SQLite
  connection and its PRAGMAs, and nothing else.

  `storage.py` (401 lines) split on *the memory row versus what hangs off it*.
  `MemoryStore` keeps the `memories` row and its transaction boundary; the
  satellite tables move to `tags.py` and `access.py`, reached with
  `embedding_sync` and `claim_sync` through one `DerivedTables` delegation
  surface. `normalize_metadata` joins `normalize_tag` in `models.py`.

  These are modules over a connection rather than methods for a reason that
  had already cost something: `MemoryStore` was not the only writer of memory
  rows, and because its tag helper was unreachable from outside, the import
  path had grown a byte-identical private copy of it. Both callers now share
  one function. No behavior changed, and the migration registry is identical
  in order and targets.

- Three unreachable methods removed from `MemoryStore` rather than carried
  into the split: `list_unembedded_ids`, `embed_memories` and
  `_embedding_input` had no callers anywhere in the project. The docstring on
  `backfill_embeddings` recommending `embed_memories` for bulk imports now
  points at `embedding_sync.embed_ids`, which is what a bulk importer can
  actually reach.

- Repo qualification moved from `claims.py` into a new `claim_qualify.py`,
  keeping both modules inside the 300-line limit. No behavior depends on the
  split.

### Fixed

- **The owner token `gingugu serve` generates is `0600` from the moment the
  file exists**, rather than tightened after the write, and a looser existing
  `serve_token` is tightened on start. A non-ASCII `Authorization` header is a
  `401`, not a server error.

- **`memory_recall`'s capability lane stays inside the recall's scope when that
  scope resolves to no namespaces** (for example, a configured namespace that
  has not been created yet). An empty scope now yields an empty lane rather
  than one drawn from every namespace.

- **The involuntary-recall hook opens the brain it was pointed at, and only
  that.** A database path containing `#` or `?` cut the SQLite `file:` URI
  short and dropped its `mode=ro`, so the read-only sweep created and read a
  stray empty database instead. The URI is now built with `Path.as_uri()`,
  which escapes both.

- **`gingugu init` git-ignores its own `.bak` files.** The copies it saves
  before replacing a settings file or hook are covered by
  `.claude/**/*.bak`, so they cannot be committed by accident.

- **A malformed element in `memory_unrelate`'s `edges` batch now returns a
  structured error.** A non-object element was rejected by argument validation
  before the handler ran, so the caller got a raw tool error instead of
  `ok: false` naming the bad index. `edges` is now typed as a plain list and
  each element is checked by the batch parser, the same as `memory_relate`'s
  new batch.
- **`cosine` returned a `numpy.float32` from every real-embedding call**, in
  spite of declaring `-> float`. `fastembed` hands back a Python list whose
  elements are `float32`, so the arithmetic silently changed type. `json.dumps`
  refuses such a value; the MCP serializer instead stringifies it, so the
  write-time dedupe hint had been reporting `"similarity": "1.0"` - a numeric
  field arriving as a string, which a caller comparing it to a threshold gets
  wrong quietly rather than loudly. The value was always correct; only its type
  was. Found because the whole test suite runs with embeddings off, so no test
  had ever called `cosine` with real encoder output.

- **A pinned memory no longer arrives scored on a multi-namespace context
  load.** De-duplication across namespaces keeps the highest-scoring instance
  of a memory, and a pin carries no score at all, so a `None` read as `0.0`
  lost to any scored duplicate. A memory pinned in one namespace that also
  reached a second namespace's cross-namespace bucket came back wearing that
  bucket's score. Its position was never wrong - the pin still led the payload -
  but scorelessness is how a caller knows a memory bypassed ranking, so a
  scored pin is indistinguishable from an ordinary ranked hit and its place at
  the top reads as earned rather than guaranteed. Pins now emit their own
  instance and the highest-scoring rule governs only the ranked tails.

- **`memory_consolidate` now applies whole or not at all.** A consolidation is
  `1 + 2N` database writes - create the survivor, then write a `supersedes`
  edge and retire an original for each member - and every one of them committed
  on its own. A failure partway through left some originals retired and some
  not. With `keep_originals=False`, where retirement is a hard delete, the
  memories already deleted were gone for good while the ones behind them
  survived. The whole operation now runs in a single transaction and rolls back
  intact.

- **`deduplicate` no longer loses the tag union on a failed run.** The union of
  every member's tags was folded into the survivor *after* the others were
  retired, so an interruption between the two destroyed the only copy of those
  tags. The union is now applied first.

- **Claim extraction no longer discards a repo the prose names.** When a memory
  wrote "documented in VendorOS PR #115", the extractor read that repo,
  failed to find it on a two-entry alias list, then dropped it and keyed the
  claim to the writing memory's own namespace - so the claim pointed at a repo
  where that PR does not exist, and no correct claim was recorded at all.
  Explicitly named repos are now authoritative, and every namespace in the
  store is recognized as a repo name.

- **A bare `PR #N` now reuses a repo the same memory already named.** One
  memory carried both `platform-infra#873` and a phantom
  `api-gateway#873` for the same pull request, because each mention was
  qualified in isolation. Extraction now collects the repo bindings a document
  states and consults them before falling back to the namespace.

- **`PR 1` without a `#` is no longer read as a reference.** Bare `PR <n>` in
  prose names a position in a planned series ("PR 0 - Python CI workflow"),
  not an identity. The sigil is now required. Five such ordinals accounted for
  33 spurious claim rows, and an existence check could not catch them because
  the matching PR numbers genuinely exist.

- **A reference can no longer span a line break.** A list item ending "NO PR"
  bound to the `2.` opening the next item, producing a claim that asserted the
  exact opposite of the prose.

- **A repo named *after* a ref now qualifies it.** `PR #132 (api-gateway)`
  keyed to the writing namespace, because only the text to the left of a ref
  was ever consulted. Both repos had a #132, so the wrong claim pointed at a
  real pull request - the kind of error nothing later contradicts.

Migration 010 re-derives stored claims under the corrected extractor;
resolution state survives, as with migrations 007 and 009. Measured over the
569-claim live corpus: 66 wrong rows removed, 37 re-attributed to the repo the
prose names, no claim's asserted state changed, and the unreconciled backlog
falls from 48 to 33. The eleven resolutions dropped all belonged to rows that
were never valid refs.

---

## [0.18.0] - 2026-08-28

### Added

- **`gingugu init` now manages a repo's own `CLAUDE.md` / `AGENTS.md`, and
  gained `--adopt`.** The marked-section merge that already protected
  `~/.claude/CLAUDE.md` from drift now reaches the repo's own rules files too
  — only ones that already exist, never created. A file with its own
  hand-written protocol used to hit a permanent skip with no way in; `--adopt`
  wraps that section in the managed markers and refreshes it to the template
  in one command, backing up the original first. It locates the section by
  its heading's own title, not by scanning body text, so a neighboring
  subsection that merely mentions a tool name in passing is never mistaken
  for the real one.

- **`memory_excerpt`: read inside a single memory.** Retrieval answered "which
  memory?"; nothing answered "where in it?". Between a full body and a
  ~200-char compact summary there was no middle, so asking whether a long
  memory mentions a particular decision, and where, meant pulling every byte of
  it into context.

  Two composable modes. `query` runs a literal, case-insensitive scan and
  returns each match with its character offsets, its 1-indexed line, and
  `context_chars` of surrounding text. `start`/`end` read an exact character
  range. Passing both searches only inside the range, with offsets still
  reported against the full body so a hit can be fed straight back as a range
  read. `total_matches` reports the true count even when `max_matches` caps the
  payload, so a caller can tell "that was all of them" from "that was the first
  10 of 300". Called with neither, it returns `length` and `lines` only, which
  is a cheap way to size a memory before deciding how to read it.

  The scan is literal and deterministic: no ranking, no stemming, no model.
  Matches come back in the order they appear in the text, and asking twice
  gives the same answer.

- **`explain=True` returns a per-hit score breakdown** on `memory_recall`,
  `memory_search` and `memory_context`. `score_breakdown` carries the weighted
  `relevance`/`freshness`/`access`/`confidence` terms that `score` is the sum
  of, plus `type_boost` where `memory_context`'s architecture/decision boost
  applied. A single blended float said nothing about which signal produced it,
  so "why did this rank here?" could only be answered by reading the source.

  The terms are weighted contributions rather than raw components because they
  then add up to the number they explain, and reading them needs no knowledge
  of the configured weights. `composite_score` is summed from a new
  `composite_parts` and `score_memory` from a new `score_parts`, so a breakdown
  and its score cannot drift.

  Opt-in: a diagnostic is asked for rarely and deliberately, and an always-on
  field is paid for on every hit of every read. Results with no ranking behind
  them carry no breakdown rather than an invented one - pinned memories never
  entered the ranking, an `ids` fetch was not ranked, and a bare relevance has
  no composite to decompose.

### Changed

- **Spreading activation now prefers directional relations.** Recall surfaces
  at most three neighbours per seed memory, and until now it chose them without
  looking at what kind of edge connected them — so on a memory carrying more
  edges than that budget, `related_to` links meaning only "same topic" could
  take every slot and hide the `supersedes` or `caused_by` link that actually
  said something. Neighbour selection now ranks a directional edge above the
  `related_to` fallback. Confidence still ranks first, deliberately: a
  `supersedes` edge usually points at the deprecated memory it replaced, and
  that memory should not be promoted over a live one. On a real 542-memory
  brain the share of the surfaced neighbourhood reached by a directional edge
  rose from 67.7% to 73.0%, with the same number of neighbours returned and
  every search metric unchanged.

### Fixed

- **A memory joined to a seed by two relations no longer takes two of its three
  neighbour slots, or appears twice in the payload.** Two memories can legitimately
  carry several edges — different types, or one in each direction — and each was
  being counted as a separate neighbour. Such a pair is now one candidate, scored
  by its strongest edge.

- **`memory_context`'s recency bucket now orders by write recency, not read
  recency.** That bucket exists so a freshly-stored, never-accessed memory
  survives the cut - the "where we left off" signal. It ordered by
  `last_accessed`, which is a *read* timestamp, so it actually ranked by
  familiarity: the opposite of what it is for. Anything merely looked at
  outranked anything newly written.

  It also fed itself. `memory_context` refreshes `last_accessed` on everything
  it surfaces, to keep those memories out of dormancy, so every session-start
  load promoted its own output into the next load's bucket and converged on
  what it had already shown.

  Measured on a 295-memory namespace, the old ordering returned a
  chronologically scrambled window that omitted both the newest handoff memory
  and the current planning note entirely; the new ordering returns them at
  positions 2 and 4, with only 4 of 10 rows in common.

  The bucket now orders by `updated_at`. Reads never move it, so the feedback
  loop is closed at the source rather than patched downstream. **No schema
  change:** `last_accessed` keeps its own job - dormancy and the access signal,
  both of which it was always right for. The two questions simply stop sharing
  one column. A deliberate edit does lift a memory here, which is intended.

  Ties stay unspecified, and deliberately so. A timestamp is only as fine as
  the clock that wrote it - Windows resolved `datetime.now()` to 15.6ms before
  Python 3.13 - so two memories stored in the same tick share an `updated_at`
  byte for byte. Nothing stored records *write* order to break that with:
  `rowid` is creation order and an edit never moves it, so ordering by it would
  answer "created later", the question this fix exists to stop asking. Which of
  two memories written inside one tick is newer is not knowable from the data.

- **`memory_import` now embeds the memories it writes.** Restored memories were
  reachable by keyword only. The FTS5 index has triggers and keeps itself in
  step with `memories`; `memory_embeddings` has none, so a vector exists only
  where some code path deliberately wrote one - and `memory_import` writes
  memory rows with raw SQL, never touching embeddings. Everything recovered
  from a backup was invisible to the semantic half of hybrid retrieval.

  The startup backfill was not a repair path for this. It drains one batch of
  32 per process, so a 1,423-memory restore needed **45 server restarts** to
  finish, and the "later writes will cover the rest" reasoning never applied to
  imported rows, which are never written again.

  `import_data` now accepts an `embedder` and the summary reports
  `embeddings_written`. Encoding runs after the commit, so a failing or absent
  model costs the vectors, never the restore - an import with no embedder still
  succeeds and leaves the rows eligible for the backfill.

  Vectors are recomputed on arrival rather than carried in the export payload.
  They are model-specific, so a 384-dim export restored on a host running a
  768-dim model would have to be discarded anyway, and shipping them would add
  ~1.5KB per memory to a file meant to stay portable and legible. **The export
  format is unchanged.**

- **Write-time hints now report an absolute similarity instead of a rank
  artifact.** `similar_memories` and `suggested_relations` reported the fused
  RRF relevance from the search engine. That number is a function of a
  candidate's *rank* in the retrieval pools, normalized so rank 1 in both maps
  to 1.0 - and something is always rank 1, so the top hit trended toward 1.0 for
  every payload ever written. Both gates (0.5 for merge candidates, 0.3 for
  relation candidates) sat below what that arithmetic could produce, so neither
  ever rejected anything: **every store returned three merge candidates and
  three relation candidates**, whatever was written, each needing a manual read
  to dismiss.

  Measured on a 1,423-memory store, the payload "Lunch was a tuna sandwich"
  scored 0.9262 against a corpus of software engineering notes - the identical
  score, to four decimals, that two other unrelated payloads received in a
  different namespace, because all three landed on the same rank pair. The full
  range between nonsense and a real duplicate was 0.926 to 0.984.

  Retrieval still finds the candidates; an absolute measure now adjudicates
  them. Each hit reports `similarity` (cosine over the stored embeddings, or
  token Jaccard when embeddings are unavailable) plus the `basis` it was
  measured on, and no longer carries a retrieval `score`. Cutoffs are calibrated
  against 228 known near-duplicate pairs and 7,688 random pairs: cosine 0.80 and
  Jaccard 0.15 land on the same operating point, so disabling embeddings changes
  the instrument's precision but not the meaning of the gate.

  On the same five payloads, hints emitted across five stores fell from 30 to
  10: unrelated payloads now return **empty lists**, while genuine duplicates
  are surfaced exactly as before.

  Hint payloads that consumed the `score` field must read `similarity`.

- **`memory_context` now presents memories in the order it selected them.** The
  pinned tier was served last on every call: the selection layer prepends pins
  correctly, then the handler re-sorted the merged result by composite score,
  and a pin carries no score by design - so every pin collapsed to zero and sank
  to the bottom. Measured on a real store with a two-namespace load, **0 of 8**
  pins landed in the top 8; they occupied positions 20-27 of 28. All 8 now lead
  the payload.

  The same sort also ranked buckets against each other on a number they do not
  share. Only the task bucket carries a real search relevance; the recency and
  cross-namespace buckets carry a fixed placeholder, because they have no query
  to be relevant to. The recency quota would guarantee the freshest memory a
  slot and the sort would then show it below every task hit, which is the same
  as not guaranteeing it.

  Selection order and presentation order are now separate decisions. Quotas
  still fill recency first, which is what prevents eviction when `limit` is
  contended; the payload is then emitted by bucket membership - task hits first
  (the caller asked a question), then recency, then cross-namespace, then the
  score-ordered backfill - with pins ahead of all of it. Multi-namespace calls
  no longer sort globally either: composite scores are not comparable across
  namespaces, so each namespace's pins lead and the ranked tails interleave by
  rank position.

- **`sort_by` now sorts the corpus instead of a pool picked on another axis.**
  `memory_search(sort_by="created")` returned the newest rows *of a candidate
  pool* that had already been truncated by relevance (with a query) or by
  `last_accessed` (without one). A memory that lost that earlier cut could not
  appear no matter how new it was, so a date sort could return neither the
  newest rows nor a stable answer when `limit` changed - and a miss is
  indistinguishable from an answer. Measured on a real store: asking for the 5
  newest memories in a namespace returned **0 of the 5**, with two of the rows
  three weeks older than what belonged there.

  Each ordering is now its own retrieval path, selecting rows in the order it
  returns them. A `created`/`accessed` sort orders the whole matching corpus in
  SQL before the limit; a score sort, which SQLite cannot order because the
  composite is computed in Python, scores every matching row - reading only the
  six columns it needs, then fetching bodies for the winners alone. The same
  namespace now returns 5 of 5, and `sort_by` obeys the prefix invariant:
  narrowing `limit` narrows the answer rather than changing it.

  With a query, a date sort now runs over the keyword match set. A date asks
  something relevance cannot answer, so the semantic cohort - whose membership
  is itself a relevance judgement - no longer votes in it, and those results
  carry no `score`. Relevance sorts are unchanged.

- **Asking for fewer results no longer changes which results you get.**
  `memory_recall(query, limit=3)` was not the first three of the same query at
  `limit=10`. The semantic candidate cohort was sized from `limit`, so a
  memory's semantic rank - and therefore its relevance and the final order -
  moved with the number of rows requested. Narrowing a query to be precise
  returned a different and worse answer, the opposite of what the caller
  intended. Measured across 5 queries in 2 namespaces of a real store: 8 of 10
  were unstable and 4 returned a different top result purely from the limit;
  after the fix, none are.

  The cohort and entrant cap are now fixed constants, set to the geometry the
  retrieval benchmark already measured, so a `limit=10` call returns exactly
  what it did before and every other limit now behaves the same way.

- **Equally-scored memories come back in a stable order.** Rank fusion maps a
  swapped pair of ranks to identical scores, so exact ties are common, and the
  order among tied memories was falling out of set iteration - the same query
  against the same data could return them in a different order from one run to
  the next. Ties now break on memory id.

- **Pinned memories are reported correctly and survive an export/import round
  trip.** The `memories` column list existed as four private copies, and when
  `pinned` was added only two of them gained it. Nothing failed loudly: a short
  column list is still valid SQL and the model still constructs, so the field
  quietly took its default. Every search path therefore reported a confident
  `pinned=False` for genuinely pinned memories, and `memory_export` dropped the
  flag entirely - which means restoring from a backup silently unpinned exactly
  the memories you had marked as never-lose-these. Measured on a real store: 7
  pinned memories, 0 surviving an export.

  The list is now declared once, in `models.MEMORY_COLUMNS`, and every reader
  and writer derives its SQL from it. An export written before `pinned` existed
  still imports cleanly. No migration is needed: the stored data was always
  correct, only the readers were wrong, so existing pins come back on upgrade.

- **The pre-migration backup no longer misses your most recent memories.**
  Gingugu runs SQLite in WAL mode, where committed transactions live in
  `memories.db-wal` until a checkpoint folds them into the main file. The
  automatic `<db>.bak-before-vN` snapshot was a plain file copy, so it captured
  the main file and left the newest writes behind. Under realistic conditions
  the snapshot could be missing the schema itself. It now uses SQLite's own
  backup API, which is WAL-aware and consistent while other sessions are
  writing.

- **`gingugu init --force` now backs up every file it replaces.** The backup was
  conditioned on the target *lacking* the `gingugu-init:managed-file` marker, so
  the protection expired the first time it worked: the opening `--force` wrote a
  `.bak` and stamped the marker, and every `--force` after that recognized its
  own marker and overwrote the file - local edits included - with no `.bak` and
  no warning. A file being ours says nothing about whether you have since
  customized it. The backup now fires whenever `--force` would change what is on
  disk, and an unchanged file still writes nothing, so re-running `init` does not
  litter `.bak` files.

- **Rules files for `--client windsurf|cursor|cline` are backed up too.** That
  path had no backup on any branch: `--force` wrote the protocol template
  straight over `.windsurfrules` / `.cursorrules` / `.clinerules`, which are
  hand-authored from line one and were never `init`'s to replace. Both write
  paths now share a single implementation, so the guarantee cannot drift apart
  again.

- **Removed three references to a `gingugu init --global` flag that does not
  exist** and that `init` rejects. The worst of them was written *into* your
  user-level `~/.claude/CLAUDE.md`, so the managed block told you to run a
  command that errors. The global rules step has deliberately never been
  opt-in; only the documentation claimed otherwise.

## [0.17.0] - 2026-08-14

### Added

- **The `unverified` claim state** — a memory naming a PR or MR whose prose
  never said what became of it produced *no claim at all*. `PR #1:` followed by
  its own URL under a "Deliverables" list asserted nothing the extractor could
  see, so `claims.open` read 0 while the memory read as in-flight to a human
  forever. The backlog was not merely unenumerable, as it was before `#47`; it
  was undetected.

  The obvious fix — treat a state-less ref as open — was measured against a
  real 1161-memory corpus and rejected. 225 ref mentions (185 distinct claims)
  are named with no asserted state, against 223 real claims, and they
  overwhelmingly narrate work that already shipped: *"Fixed in PR #873"*,
  *"PR #121 deployed successfully"*. Emitting those as open would more than
  double the backlog with history — the exact failure the extractor already
  refuses elsewhere, where a missed claim is silent and a wrong one teaches the
  reader to ignore claims entirely.

  Such a ref now records as `unverified`, asserting only that the memory names
  it and never says what became of it. It is excluded from `claims.open`,
  `open_actionable`, `claims.sample`, and contradiction detection, and is read
  through `memory_search(claims="unverified")` — a browsable index, not a queue.
  `claims.unverified` reports the count alongside.

  `resolve_claims="all"` deliberately still means every *open* claim: closing an
  unverified ref under "all" would record that the caller checked something they
  never looked at. Naming the ref explicitly resolves it, which is the honest
  way to say "I looked, and it merged".

  Migration 009 re-derives existing stores through `claim_rederive`, preserving
  every recorded resolution. No schema change: `state` was already unconstrained
  TEXT. Where migration 007 only ever removed claims, this one only ever adds
  them.

- **Orphan enumeration** — `memory_stats`' `graph` block reported that N
  memories had no relation touching them and nothing could name one of them. An
  orphan is reachable only by direct search, since spreading activation can
  never wake it, so the count described a real retrieval cost with no way to
  work through it; reconnecting one meant querying the database behind the
  server's back. Same shape as the claims backlog before it became enumerable.

  `graph.orphan_sample` now names them, ordered by confidence, then access
  count, then recency, so the orphans costing the most retrieval come first,
  each row carrying its namespace. The existing `review_limit` raises the cap
  (max 100), making one knob cover the review sweep, the claims backlog and the
  graph backlog alike. Deprecated orphans sink to the bottom of the sample
  rather than being filtered out, so the list is drawn from exactly the
  population the count reports and no second number is needed to explain a gap.

  `memory_search(orphans=True)` pulls the same set with full bodies, composing
  with every other filter, with or without a query. Both are backed by one
  `graph_stats.orphan_filter()` predicate: a count and its enumeration must be
  counting the same thing, and two hand-written copies of the same subquery is
  how they stop.

- **`memory_unrelate(reverse=True)`** — turn a backwards edge around. Retyping
  covered "right connection, wrong label"; this covers "right pair, wrong
  direction", which the graph's own preference for directional types makes an
  easy error to write. `A caused_by B` recorded for `B caused_by A` is a false
  claim about causality, not an untidy one.

  The endpoints are swapped on the existing row, so id, `created_at` and
  metadata survive exactly as they do for a retype. It combines with
  `new_relation_type` in a single write, because an edge recorded backwards is
  frequently mislabelled as well; reversing `parent_of`/`child_of` is the same
  operation as flipping between them, so do one or the other. Available singly
  and in a batch (`edges[].reverse`), with `dry_run` reporting `would_reverse`
  and an existing edge in the target direction absorbing this one as `merged`.

  Without it, straightening an edge cost a delete plus a `memory_relate` — two
  calls that discard the provenance the repair path exists to protect.

### Changed

- `relations.py` and `handlers/relations.py` both crossed the 300-line limit as
  a result, so each gave up a half along its natural seam: repair operations
  (retype, reverse, delete) moved to `relation_repair.py`, mixed into
  `RelationManager`, and batch parsing plus per-edge dispatch moved to
  `handlers/relation_ops.py`, leaving the handler owning the MCP surface. Public
  API unchanged in both cases; no tool-surface change.

---

## [0.16.0] - 2026-08-13

### Added

- **`memory_unrelate`** — edge repair. Retype a mislabelled relation in place,
  or remove one that should not exist. Retyping is an in-place UPDATE, so the
  edge keeps its id, `created_at` and metadata: the usual repair is "right
  connection, wrong label", and when the link was drawn stays true. Retyping
  onto a type that already joins the pair collapses the two and reports
  `merged` rather than `retyped`, because the edge count genuinely drops by
  one. Deleting without a `relation_type` removes every edge between the pair;
  memories are never touched.

  Batches of up to 100 per-edge operations submit in one call, validated whole
  before anything is written so a malformed op cannot leave the graph
  half-repaired. `dry_run` previews a sweep. There is deliberately no
  criteria-driven form: retyping exists because each edge deserves a different
  type based on what it records, and a blanket relabel would manufacture
  directional claims that were never true.

  The relation surface was create-only, so an edge written in haste was
  permanent for the life of both memories — and since spreading activation
  visits at most 3 neighbours per seed without weighting by type, every wrong
  edge kept competing for a slot against a right one. Precision was demanded,
  errors were unfixable, and the cost was paid on every future recall.

- **`memory_edges`** — read-only edge enumeration, the discovery half of the
  same job. `memory_stats.graph` could report that a graph was 70%
  `related_to`; nothing could say which edges those were, so repair meant
  querying SQLite by hand. Rows carry both endpoints' ids, titles and
  namespaces, the relation type, `created_at`, and each endpoint's degree —
  degree being what decides whether an edge can ever fire. Filters by
  namespace (either endpoint), relation type, or a single memory; paged with a
  stable order.

- **`memory_search(claims="open"|"contradicted")`** — the state-claim backlog as
  a first-class corpus. Returns full bodies of memories still asserting a PR/MR
  is open, or the subset a later memory in the same namespace already recorded
  as resolved. Composes with `query`, `type`, `namespace`, `tags`, and
  `sort_by`, so `claims="open", namespace="gingugu", sort_by="created"` is a
  working sweep in one call.

- **`memory_stats.claims.open_actionable`** — open claims excluding those on
  deprecated memories, which is exactly the set `claims.sample` lists. `open`
  still counts every unresolved claim; reporting only that number left a caller
  comparing it against `len(sample)` with no explanation for the gap.

### Changed

- **`memory_stats.claims.sample` now enumerates the whole backlog** instead of
  only its contradicted subset, ordered contradicted-first, each row tagged
  `contradicted` so the priority survives. `review_limit` raises the cap to 100
  as before.

  The original scoping was defensible — a contradiction is answerable
  immediately from what the brain already holds — and it made the block
  unusable for the one job it exists for: a namespace could report five open
  claims and offer no way to learn which five. A count without an enumeration
  is a dead end wearing a metric's clothes.

  Contradiction detection remains scoped **within** a namespace. Bare refs are
  keyed off the namespace's default repo, so matching across namespaces would
  pair two different repos' `PR #12`; a missed contradiction is silent, a
  fabricated one teaches the reader to ignore the metric.

### Removed

- **The `How It Compares` section is gone from the README**, along with its
  table-of-contents entry. The capability matrix it once held was retired in
  favour of prose in a 2026-07-07 docs pass; the prose is now retired too.
  Gingugu's docs
  describe what Gingugu is and does, in absolute terms - what one SQLite file,
  MCP-native transport, typed relations, and no-LLM-call writes buy you. They
  do not rank the project against other people's roadmaps. The same section
  came out of gingugu.com in the same pass.

### Internal

- Claim reads split from writes: the backlog query and the shared
  `claim_filter()` predicate now live in `claim_queries.py`, used by both the
  stats block and the search filter so one correlated subquery has one
  definition. Returns `claim_sync.py` to the 300-line limit.

---

## [0.15.0] - 2026-08-13

### Added

- **Pinned memories: a tier that always loads, exempt from ranking.**
  `memory_update(pinned=True)` marks a memory as unconditionally loaded by
  `memory_context` for its namespace.

  Ranking answers "what is most relevant to this task?" It cannot answer "what
  must never be missing?" Those are different questions, and every governing
  rule was competing for a context slot against topical trivia on the same
  axis — a hard-won "never do X" and a piece of packaging arcana ranked
  identically, and which one surfaced came down to the task hint.

  Pins are **additive to `limit`**, not a share of it. A tier that truncates
  under contention recreates the exact failure it exists to fix, so the blast
  radius is bounded by a per-namespace cap (20) instead: the write path refuses
  a new pin past it and tells you to unpin rather than raising it. Re-pinning
  an existing pin stays idempotent at the cap. Deprecation beats a pin — "no
  longer true" outranks "never let me miss this" — and pinning never advances
  `last_confirmed`, so it cannot silently suppress the review hints on the
  memories where staleness would hurt most.

  Schema v8 (`memories.pinned`, partial index). Existing stores gain the column
  and change no behaviour until something is explicitly pinned.

- **Relation-graph health in `memory_stats`.** A new `graph` block reports edge
  count, edges per memory, the breakdown by relation type, orphan count and
  ratio, and how many memories carry more edges than spreading activation will
  ever visit.

  The knowledge graph is the part plain search cannot replace, and nothing
  measured it — so the signals that predict retrieval failure were invisible:
  orphans reachable only by direct search, a graph dominated by the
  `related_to` fallback that encodes little the text index doesn't already
  infer, and edges stranded past the `SPREAD_PER_SEED` cap where they can never
  fire. Read-only aggregates; no schema change.

### Changed

- `memory_context` excludes this namespace's pinned memories from the ranked
  buckets in SQL rather than after the fact, so pins can't quietly consume the
  discovery slots they were already guaranteed.
- Tests assert against a derived `LATEST_SCHEMA_VERSION` instead of a hardcoded
  number, so a migration no longer breaks twenty unrelated assertions.

### Documentation

- README leads with the shipped session protocol (`gingugu init`'s SessionStart
  and save-discipline hooks), publishes the measured retrieval numbers (MRR
  0.828, recall@1 0.611, recall@5 0.983 over the in-repo `bench/` golden set),
  and adds an **Upgrading** section covering the package upgrade, the client
  restart, `gingugu init --force` to refresh repo hooks, and how to diagnose an
  upgrade that appears not to take.

### Tests

- End-to-end dormancy lifecycle coverage: a memory crossing
  `DORMANT_AFTER_DAYS` is counted dormant, an ordinary `memory_recall` wakes a
  dormant neighbour through its relation without inflating `access_count`, and
  the accounting flips back. The 90-day threshold means this path could not
  have run in production yet; it is now verified rather than assumed. Also
  pins the deliberate behaviour that a `memory_context` load refreshes the
  dormancy clock, so routinely surfaced memories never go dormant.

---

## [0.14.0] - 2026-08-13

### Added

- **`gingugu init` now manages the memory protocol in your user-level
  `~/.claude/CLAUDE.md`.** Previously `init` only ever wrote inside a target
  repo, so the one rules file loaded in _every_ session — including sessions
  started in a directory with no project protocol installed — was hand-
  maintained with no tooling behind it. It drifted exactly as you'd expect: it
  was still telling agents to "build edges aggressively" long after the shipped
  templates had moved on.

  The protocol now lives in a marked block that `init` owns. It is strictly
  additive outside those markers:

  - missing file → created
  - existing content, no markers → block **appended below it**, every prior byte
    preserved
  - managed block present → replaced **in place**; your prose before _and_ after
    it survives, and an unchanged result is a no-op
  - a memory protocol already there that `init` doesn't manage → **nothing is
    written**; it warns and explains how to opt in. **No flag overrides this** —
    `--force` authorizes overwriting the repo files `init` owns, and must not
    also authorize appending a second set of rules to a hand-authored file
  - a `.bak` is written only on the refresh path, since appending risks nothing

  `init` now also prints the **resolved target directory** as its first line.
  `--path` defaults to the process's cwd and wrappers move that out from under
  you — `uv run --directory X gingugu init` runs in `X`, so it bootstraps `X`
  rather than the directory you typed the command in. Naming the path up front
  turns a silent wrong-repo write into something you catch immediately.

  Re-running `gingugu init` after an upgrade is how you pick up protocol changes.
  There is no `--global` flag: this is part of the Claude Code bootstrap in the
  same way the hooks and the non-destructive `settings.json` merge are. Other
  `--client` targets never touch it.

### Fixed

- **`age` no longer makes a maintained memory look stale.** The field shipped in
  v0.13.0 for one job — at session start, under the `compact` mode the protocol
  mandates, let the agent tell last night's RESUME note from June's. It was
  derived from `created_at`, the one timestamp that never moves, so it was at
  its most misleading for exactly the memories that get **maintained**: RESUME
  notes, running lessons with several sightings, anything rewritten in place. A
  memory stating today's truth could read as 7 weeks stale.

  Three nested defects, fixed together:

  - **`age` is anchored on the freshness anchor**, the same instant the scorer,
    the spread-neighbour sort and staleness already use — so the payload no
    longer disagrees with the ranking. Where the anchor differs from
    `created_at`, `age` reports both halves: `"7 weeks ago (updated just now)"`.
    That parenthetical costs ~4 tokens and appears only on maintained memories,
    which is where the distinction carries information — "durable AND current"
    is a stronger signal than either half.
  - **The freshness anchor is a `MAX`, not a `COALESCE`.** It was documented as
    a null-safe fallback, but `COALESCE` returns the first non-null: a content
    edit made *after* the last confirmation was discarded outright, and the
    memory was scored, spread-sorted and staleness-checked off the older
    instant. Fixed in Python and in the two SQL call sites.
  - **A rewrite is a confirmation.** `memory_update` now advances
    `last_confirmed` when the title or content actually changed — someone
    re-read the claim and restated it. Previously the clock only moved when a
    caller explicitly passed `confidence="verified"`, so ordinary content
    maintenance never registered and the freshness signal silently rotted.
    Retypes, tag edits and metadata writes assert nothing about truth and still
    leave it alone. Trade-off worth knowing: a one-word typo fix also resets the
    staleness clock, suppressing `review_hints` and `suggests_deprecation` for
    that memory.

  Retrieval quality is unchanged: benchmarked A/B against a real 909-memory
  brain, all metrics and every per-question score identical.

- **`gingugu init --force` no longer destroys a customized hook without a
  backup.** The "is this file ours?" signature was the bare word `gingugu` —
  which every gingugu-aware hook contains, because the MCP tool names are
  `mcp__gingugu__*`. A heavily customized local `stop.py` was therefore
  classified as ours and overwritten with **no `.bak`**; only a clean git tree
  saved it. Every shipped file now carries a distinctive
  `gingugu-init:managed-file` marker, and anything lacking it is backed up first.

- **The foreign-flag warning no longer cries wolf.** It compared a wired hook
  command's flags against a hardcoded list of _our template's_ flags, so a repo
  running its own richer same-named hook — one that genuinely accepts `--chat`
  and `--notify` — was reported as "written for a different script" when the
  wiring was correct. It now reads the `add_argument` declarations from the
  script actually installed on disk, so it stays quiet when the flags are
  accepted and still fires when they are genuinely orphaned (which is the real
  hazard: `parse_known_args` means orphaned flags are silently ignored at
  runtime rather than erroring).

### Changed

- **The shipped memory-protocol template covers more of the tool surface.**
  Added the credential vault (`credential_list` first, before ever asking the
  user for a secret), `memory_forget` for wrong information, namespace creation
  when a repo has none, and a concrete list of save triggers rather than a bare
  instruction to save often.

- **Relation guidance now optimizes edge _quality_, not edge count.** Every
  guidance surface that drives relation-writing was reversed: the
  `memory_relate` tool description, the `suggested_relations` framing on
  `memory_store` / `memory_update`, and the three `gingugu init` templates
  (`rules_protocol`, `sink-the-ship`, `stop`). Directional types
  (`supersedes`, `contradicts`, `caused_by`, `parent_of`/`child_of`) are now
  ranked first and `related_to` is explicitly a fallback, never shorthand for
  "similar topic".

  Measured on a real 909-memory brain: **69% of 1369 edges were `related_to`**.
  That type encodes topical adjacency, which hybrid BM25 + semantic search
  already derives at read time — so those edges duplicated the index while
  costing a tool round trip each to write. Worse, `dampened_neighbour_ids`
  sorts by confidence, degree, and recency but **never reads
  `relation_type`**, so with a budget of 3 neighbours per seed the low-signal
  majority was out-competing the 31% of edges that carried real signal.

  The old wording caused it directly: `AGENTS.md` described `related_to` as
  "most common — use liberally" and framed the goal as building edges
  "aggressively", with a rule of thumb measured in edge _count_. No storage,
  schema, scoring, or response shape changed — this is guidance and framing
  only, plus tests that fail if the volume-first vocabulary returns.

---

## [0.13.0] - 2026-08-04

### Added

- **`age` on every memory payload.** Reads now carry a derived, human-readable
  interval — `"age": "2 days ago"` — alongside the existing fields. It ships in
  full reads, `compact` reads, and write-time hints.

  `_compact_summary` drops timestamps by design, and the session protocol
  mandates `compact=true` at session start. So at the one moment temporal
  context matters most — reading the RESUME memory — the agent could not tell
  last night's note from June's. Raw ISO timestamps already ship in full mode
  and still get misread, because the date arithmetic is done unreliably or
  skipped outright; deriving the interval removes the arithmetic. ~4 tokens
  per memory.

  **The value is never persisted.** `decay.relative_age()` computes it at
  serialization time from `created_at`, the same lifecycle as `score` and
  `credentials.expiry_status`. A stored `"6 days ago"` would be wrong the
  moment the world moved on — exactly the bug class `memory_claims` and
  `review_hints` exist to catch.

### Fixed

- **The startup contract no longer asks the agent to infer the workspace.**
  `gingugu init`'s `session_start.py` told the agent to "Append any other
  workspace repos to the list". A SessionStart hook receives exactly one
  directory — `cwd`. There is no workspace roster in the payload, so the
  contract was asking for an inference it had supplied no data for.

  The agent reached for the only workspace-shaped list available to it,
  Claude Code's "Additional working directories" — a *permission allowlist*,
  not a workspace — and loaded five namespaces at startup instead of two.

  The contract now states a floor and a rule instead of inviting a guess:
  `crow` plus the `cwd` repo always, and any other namespace only when the work
  actually reaches that repo. Multi-repo work is unaffected — namespaces load
  on demand rather than speculatively. **Existing installs need
  `gingugu init --force` to pick this up.**

---

## [0.12.0] - 2026-08-01

### Changed

- **Write-time hints are compact.** `memory_store`'s `similar_memories` and
  `suggested_relations` (and `memory_update`'s `suggested_relations`) returned
  each candidate's **full body**. A single store could attach six complete
  memories to the response — measured against the live 821-memory corpus, a
  median-sized candidate set cost ~11,300 characters (~2,800 tokens) of the
  caller's context, on every write, unasked for and often larger than the
  memory being saved.

  They now use the same compact shape as `compact` reads: title plus a
  ~200-char excerpt under `summary`, no bookkeeping fields. ~89% smaller. A
  hint is a pointer, not a payload — it carries enough to decide whether to
  merge, link, or move on, and `memory_recall` is one call away when a
  candidate warrants a closer look.

  The memory the caller just wrote is **unchanged** and still returns in full;
  only the unsolicited extras were trimmed.

---

## [0.11.1] - 2026-07-30

### Fixed

- **The `Stop` hook no longer crashes on flags it doesn't own.** It called
  `parse_args()`, so any unrecognized flag made argparse `sys.exit(2)`. That
  raises `SystemExit`, a `BaseException` — the script's own `except Exception`
  could not catch it — and Claude Code reads the non-zero exit as a blocked
  stop. A repo whose `settings.json` was written by other tooling (which
  routinely appends its own flags to the `Stop` hook) had every session break.

  Now `parse_known_args()`. Flags we don't own are ignored, which makes the
  failure *impossible* rather than merely detected, and un-breaks affected
  repos with no `settings.json` edits at all.

- **`gingugu init` no longer reports incompatible wiring as "already wired".**
  It detected an existing `Stop` hook by looking for the bare filename
  `stop.py`, so a command pointing at a *different* tool's same-named script
  counted as correctly configured. It now inspects the flags in that command
  and warns when they are ones our script does not accept, instead of claiming
  success.

- **`gingugu init --force` no longer silently clobbers a hook it didn't
  write.** A `stop.py` with no gingugu signature is backed up to `stop.py.bak`
  and the overwrite is reported with a warning pointing at the `settings.json`
  command that may also need updating.

- **`default_repo` now actually takes effect.** Setting it changed the column
  and nothing else: claims are stored rows and the default repo is only read
  at extraction time, so every already-derived ref kept its old key. There was
  no supported way to apply the declaration — no MCP tool exposes a re-derive,
  and `storage.update` only re-syncs claims when the prose actually changed,
  so the only remaining route was editing memory text, which is precisely the
  dodge the claims design exists to make unnecessary.

  `memory_namespaces(action="update", …, default_repo=…)` now re-derives that
  namespace's claims when the value changes, preserving resolution state.
  Shipped inert in 0.11.0; the upgrade note in that release did not work.

---

## [0.11.0] - 2026-07-30

### Fixed

- **Refs inside `[[wiki-links]]` no longer create claims.** A link to a memory
  titled `PR #10 open: the promotion bridge` is a *citation*, not this
  memory's assertion about PR #10 — but the extractor read the two the same
  way. Because titles are exactly where "PR #N open" phrasing lives, every
  memory linking to a claim-bearing memory inherited its claim, and the effect
  compounded as the graph got more linked.

  Measured on a 785-memory corpus: 11 wrong claims, **8 of them in a namespace
  whose default repo was perfectly correct** — so the existing
  namespace-containment guarantee never covered this. In the worst case a
  memory titled `RESOLVED: internal gateway crashloop` was asserting
  `#155 open`, purely because of what it linked to.

  Nothing is lost by dropping them: when a claim's only state evidence sits
  inside a link, the *linked* memory already holds that claim, correctly keyed.

### Added

- **`memory_namespaces` gains `default_repo`**, controlling what a bare
  "PR #12" means in a namespace:

  | `default_repo` | Behavior |
  | --- | --- |
  | unset (default) | Falls back to the namespace's own name — the one-namespace-per-repo convention. |
  | a repo slug | Uses that slug. For namespaces named differently from their repo. |
  | `""` | The namespace is **not** a repo. Bare refs are dropped instead of mis-keyed. |

  Previously every namespace was assumed to be a repo, so a bare ref in an
  identity or notes namespace keyed to a repo that cannot exist (`crow#32`).
  Measured: 20 such claims, all inert — contradiction detection is
  namespace-scoped, so they could only ever collide with each other.

  The unset default is deliberate and load-bearing: measured over 764
  memories it is the difference between 145 claims and 26.

### Changed

- **Migration 007** adds `namespaces.default_repo`, seeds `crow` and `default`
  as non-repo namespaces, and re-derives every claim under the corrected
  extractor. On the reference corpus this pruned 158 claims to 130 in ~200ms
  and added none.

  Resolution state survives. The re-derive deliberately does **not** go
  through `claim_sync.sync_claims`, which drops `resolved_*` by design because
  it runs when a memory's *prose* changed. Here the prose is untouched and only
  the extractor improved, so discarding resolutions would destroy manual
  reconciliation work that cannot be recovered.

  If you keep memories in a namespace that is not a repo, declare it after
  upgrading: `memory_namespaces(action="update", name="notes", default_repo="")`.
  A user who genuinely has a repo named `crow` restores it the same way.

---

## [0.10.1] - 2026-07-30

### Fixed

- **Databases upgraded to schema v5 by a pre-release build have their state
  claims backfilled by a new migration 006.** Migration 005 shipped in two
  forms: an early one that created `memory_claims` empty, and the released one
  that also backfills it. Migrations are selected with `current < target`, so
  any database already stamped v5 by the earlier form could never run 005
  again — it was left with an empty claims table permanently, and no reinstall
  or restart could fix it. Migration 006 re-runs the backfill. It adds no
  schema.

  This only affects databases upgraded from a pre-release build; every
  0.10.0 install from PyPI backfilled correctly on its v4 → v5 upgrade.

  The repair is idempotent (`INSERT OR IGNORE` against
  `UNIQUE (memory_id, kind, ref)`), so it is a few hundred milliseconds of
  no-ops on an already-populated database and leaves existing resolution state
  untouched. Claims are re-derived from each memory's current text, so a
  reference edited out of a memory is not resurrected.

---

## [0.10.0] - 2026-07-30

### Added

- **State claims: a memory's PR/MR references are now tracked as data, so a
  claim can go stale without its prose being edited.** A memory that said
  "PR #10 open" was correct when written; the text is history and stays put.
  New `memory_claims` table (schema v5) records what each memory *asserts*,
  with resolution stored in separate columns beside it.
  - `memory_store` / `memory_update` return **`contradicted_memories`** when a
    write resolves a ref that another memory in the same namespace still calls
    open. That is the cheapest moment to reconcile — the caller is already
    thinking about that exact PR. The key is omitted, not empty, when there is
    nothing to report.
  - `memory_stats` gains a **`claims`** block: `open`, `resolved`, and
    `contradicted` counts plus a `review_limit`-capped sample.
  - `memory_update` gains **`resolve_claims`** (comma-separated refs, or
    `"all"`), which records a resolution and leaves the memory body
    byte-identical. Use `content` only when a memory asserts something that was
    never true.
  - Refs are repo-qualified (`gingugu#10`) by URL, then by a repo named beside
    them, then by the namespace name. Unqualifiable refs are dropped rather
    than guessed, and contradiction detection is namespace-scoped.
  - No new MCP tool: the loop is `memory_stats` → `memory_search(ids=…)` →
    `memory_update(resolve_claims=…)`, reusing the existing sweep.
  - **Upgrading populates claims for memories you already have.** Migration 005
    backfills from existing text (~210ms for 735 memories) rather than creating
    an empty table, so the feature works on first restart instead of waiting
    until you happen to edit each memory.

- **`memory_update` accepts `type`.** A misfiled memory can now be retyped
  through the MCP surface. Previously the only fields exposed were title,
  content, confidence, metadata and tags, so the standard remedy for a
  wrongly-typed memory (retype it to `pattern`/`preference`, which are exempt
  from gated review hints) was impossible to perform. Retyping does not
  re-embed: the vector derives from title + content only.

### Fixed

- **Review hints no longer fire on prose that merely contains the trigger
  words.** Three changes, measured against a 751-memory corpus:
  - `waiting-on` now requires the wait to name an agent (a person, a PR/MR, a
    ticket key, or a named artifact). "blocks forever waiting for EOF" and
    "waiting for first init container image pull" describe a mechanism, not a
    status, and flagged permanently.
  - No signal fires from inside quotes or backticks. A memory *citing*
    `"expire 2026-06-29"` is describing the phrase, not claiming the state.
    Only `"` and `` ` `` delimit — a bare `'` is far more often a possessive.
  - `expired-date` and `stale-as-of-date` are suppressed when the memory was
    explicitly reconfirmed *after* the date it names. The outcome is already
    recorded in the body; re-flagging it forever asks for work already done.
- **Deprecated memories no longer carry review hints on read surfaces.**
  `memory_stats` has always excluded them, but `memory_recall`/`memory_search`
  /`memory_context` did not, so the surfaces disagreed: a memory `memory_stats`
  refused to count could still arrive stamped with a hint. A deprecation *is*
  the reconciliation.

---

## [0.9.1] - 2026-07-29

### Fixed

- **`gingugu ui` now includes the bundled UI when installed from PyPI.** The
  0.9.0 wheel was built from the sdist, which does not carry the (gitignored)
  built `ui/dist`, so the Memory Explorer assets were missing. The release now
  builds the wheel directly from source so `gingugu/_ui_dist` is bundled.

---

## [0.9.0] - 2026-07-21

### Added

- **`gingugu ui` command.** Launch the Memory Explorer web UI with one command.
  In the default (prod) mode a single process serves the pre-built React bundle
  plus a live `/api/export` read of your database on one port
  (http://127.0.0.1:5174) and opens your browser - no Node.js required, because
  the built UI now ships inside the wheel. Flags: `--host`, `--port`,
  `--no-browser`. `gingugu ui --dev` runs the API backend and the Vite dev
  server together for hot-reload UI development (repo checkout + Node required),
  replacing the old two-terminal workflow.

### Changed

- The Memory Explorer serving logic moved into the package (`gingugu.webui`) so
  it can ship in the wheel and back `gingugu ui`. `ui/api.py` remains as a thin
  shim for the `uv run python ui/api.py` dev workflow. The release build now
  compiles the UI (`npm run build`) before packaging so the wheel carries it.

---

## [0.8.1] - 2026-07-20

### Fixed

- **CLI front door.** `gingugu` now handles `-h`/`--help`/`help` (usage) and
  `-V`/`--version`/`version` (version) instead of silently falling through to
  the stdio server. An unknown subcommand prints an error plus usage to stderr
  and exits `2` rather than blocking on stdin. Bare `gingugu` still runs the
  MCP stdio server, and `serve`/`promote`/`init` keep their own `--help`.

---

## [0.8.0] - 2026-07-20

### Added

- **Fetch memories by ID.** `memory_search` accepts `ids` (comma-separated) —
  the precise-fetch path for IDs handed out elsewhere (e.g. a `memory_stats`
  review sample). Results return in the requested order, deprecated memories
  included, with a `missing` list for any ID not found.
- **Enumerable review sweeps.** `memory_stats` accepts `review_limit`
  (default 5, max 100) to raise the `review.sample` cap, so a reconciliation
  sweep can list every flagged memory instead of the top 5 — pair with
  `memory_search(ids=…)` to pull the full bodies.

### Fixed

- **Review-hint false positives on timeless types.** Gated review signals
  (`waiting-on`, `open-pr-reference`, `unmerged-branch`) no longer fire on
  `pattern`/`preference` memories, whose prose is reference material — "apps
  blocked on disk I/O" in a diagnostic pattern is not an in-flight status
  note. Ungated date signals still apply to every type.

---

## [0.7.0] - 2026-07-18

### Changed

- **Hub-dampened relation traversal.** `include_related` extras and
  spreading activation now share one budgeted neighbourhood
  (`RelationManager.dampened_neighbour_ids`): each seed contributes its 3
  most trusted, most specific neighbours (confidence rank, then low
  relation degree, then recency — fully deterministic), capped at 10
  total, so one highly-connected "hub" memory can't drag its whole
  cluster into every recall or reset its neighbourhood's dormancy clocks.
  Measured on a real brain (30-question golden set, 10 seeds each):
  mean extras 18.9 → 9.9, mean extra payload ~9.4k → ~4.8k tokens, worst
  case 29 → 10. Seed retrieval is untouched.

- **True hybrid retrieval.** `memory_recall` / `memory_search` now pull the
  BM25 (FTS5) and semantic (cosine-over-embeddings) candidate pools
  **independently** and fuse them with Reciprocal Rank Fusion over their
  union — a memory that matches the query's meaning surfaces even when it
  shares no keywords with it. BM25 candidates always keep their semantic
  rank; semantic-only entrants join above a 0.55 similarity floor (at most
  `limit/2` of them), so weak lookalikes can't crowd out keyword matches.
  Benchmarked on a real brain (30 labeled questions): MRR 0.811 → 0.828,
  recall@1 0.578 → 0.611, recall@10 1.000 held. `search.py` split into
  `search.py` (hybrid engine), `search_common.py` (shared SQL fragments),
  and `search_filters.py` (`advanced_search` + metadata listing).

### Added

- **Retrieval benchmark toolset (`bench/`, dev-only — not shipped in the
  package).** Golden-set benchmark measuring recall quality with deterministic
  metrics (Recall@K, MRR, precision@K, context-token cost) — no LLM-as-judge,
  ever. Two tiers: a committed synthetic fixture runs as a CI regression
  floor (`uv run python -m bench`), and `--db` mode scores a real brain
  (opened strictly read-only) against gitignored golden sets under
  `bench/local/`. The runner mirrors the live `memory_recall` path but never
  mutates ranking signals. Ranking/scoring changes are validated against a
  recorded baseline.

---

## [0.6.0] - 2026-07-08

### Added

- **Multi-namespace `memory_recall` and `memory_search`.** The `namespace`
  parameter now accepts a comma-separated list (e.g. `"crow,my-project"`),
  searched in one ranked pass at the SQL layer. Unlike `memory_context`
  (per-namespace limit), `limit` caps the **total** merged result list. A
  multi-namespace response carries `namespaces`; single-namespace responses
  keep their historical shape. Every memory returned by recall/search is now
  stamped with its home `namespace` name, matching `memory_context`. Closes
  the observed failure where an agent generalized the CSV form from
  `memory_context` and got `namespace 'a,b' not found`.
- **`compact` mode on `memory_recall` and `memory_search`.** Same payload diet
  `memory_context` got in 0.4.0: title + a ~200-char `summary` excerpt instead
  of full content, bookkeeping fields dropped, `include_related` extras
  compacted too. Fixes broad recalls blowing past MCP clients' tool-result
  token caps (Claude Code dumps oversized results to a file the agent must
  chunk-read back). Compact recalls still credit access — only the payload
  changes, not the semantics. Flow: compact sweep to see the landscape, then a
  targeted follow-up for the memory that matters. Compact summaries now also
  carry `namespace_id` (identity, not bookkeeping) so namespace stamping works
  uniformly across all read surfaces.
- **Comma-aware namespace errors.** Tools that take exactly one namespace
  (`memory_stats`, `memory_export`, `memory_consolidate` suggest-mode,
  `memory_namespaces update`) now explain, when handed a comma-separated
  value, that CSV lists are only supported by `memory_context`,
  `memory_recall`, and `memory_search`.
- **`memory_store` junk-namespace guard.** Storing with a comma-separated
  `namespace` now fails fast instead of silently minting a namespace literally
  named `"a,b"` and storing into it.
- **Gingugu logo in the Memory Explorer header.** The repo logo now sits to the
  left of the brain icon in the UI header (`ui/public/logo.svg`).

---

## [0.5.0] - 2026-07-07

### Added

- **`gingugu init` — bootstrap a repo so an assistant actually uses the brain.**
  A new CLI subcommand that installs the memory protocol as *tooling*, not just
  documentation. For **Claude Code** (default) it writes a `SessionStart` hook
  that auto-injects the startup contract into context every session (a rules
  file is not guaranteed to be loaded; a hook is), a `Stop` hook that enforces
  save-discipline, and the `/sink-the-ship` session-end command — then wires
  both hooks into `.claude/settings.json`, merged **non-destructively** (existing
  config is backed up to `settings.json.bak` and preserved). The project
  namespace is derived from the repo folder name. Idempotent; `--dry-run`
  previews, `--force` overwrites. For Windsurf / Cursor / Cline (no hook system),
  `--client windsurf|cursor|cline` writes the matching rules file with the
  protocol block instead. Closes the gap where the project's own install (hooks)
  was far more capable than the copy-paste setup shipped to users.
  - Also appends the runtime artifacts the hooks generate (`logs/`,
    `.claude/data/`, `.claude/settings.local.json`, hook `__pycache__/`) to the
    target repo's `.gitignore`, non-destructively — so a session transcript
    never lands in the repo, which matters most on a public one.
  - Output is themed: a 90s h@x0rZ boot-sequence (ASCII banner + `[ OK ]` log),
    which degrades to clean monochrome when piped or `NO_COLOR` is set.

---

## [0.4.0] - 2026-07-07

### Added

- **`gingugu serve` — run the memory server over the network.** A new CLI
  subcommand exposes the same MCP server over **streamable HTTP** (the current
  MCP transport, which supersedes the legacy HTTP+SSE) so a hosted/central
  instance can be reached remotely; `gingugu` with no arguments still runs over
  stdio. Access is gated by a **Bearer token** (`MEMORY_SERVE_TOKEN`): if unset,
  a token is read from `<db-dir>/serve_token`, or generated, saved `0600`, and
  printed — the server never starts open, and the token is stable across
  restarts without any external secret store. A `/healthz` endpoint is exempt
  for load-balancer probes. New env vars: `MEMORY_SERVE_HOST` (default
  `127.0.0.1`), `MEMORY_SERVE_PORT` (default `8765`), `MEMORY_SERVE_TOKEN`.
- **`MEMORY_CREDENTIALS_ENABLED` flag (default `true`).** Set `false` to run an
  instance without the four `credential_*` tools — for a shared/central server
  that should not expose a secret vault (also sidesteps the headless-keyring
  problem on serverless/Pi/Jetson hosts).
- **`gingugu promote` — promote local "gold" up to a central brain.** A new CLI
  (an MCP *client*; the server stays a pure store) reads a source instance,
  keeps only durable org-knowledge, stamps provenance, and stores it into a
  central instance — idempotently (re-runs skip already-promoted memories). The
  filter is exclusion-based, not type-gated: it keeps `verified` memories minus
  episodic/personal tags, and **refuses to promote any content that looks like a
  live secret** so a shared brain never becomes a credential leak. Tokens come
  from `GINGUGU_SOURCE_TOKEN` / `GINGUGU_TARGET_TOKEN`; `--dry-run` reports what
  would move without writing. Read-only on the source.
- **Multi-namespace `memory_context`.** The `namespace` parameter now accepts a
  comma-separated list (e.g. `"crow,my-project"`): one call loads every
  namespace and **de-duplicates memories that surface in more than one** -
  previously, loading N namespaces at session start returned the same
  high-scoring cross-namespace patterns N times. The response carries
  `namespaces` + `duplicates_removed` (single-namespace calls keep the
  historical `namespace` key), and every returned memory is stamped with its
  home `namespace` name. `limit` applies per namespace.
- **`compact` mode on `memory_context`.** `compact=true` replaces each
  memory's full `content` with a whitespace-normalized ~200-char `summary`
  excerpt and drops bookkeeping fields - a 5-10× lighter session-start payload.
  Pull the full body with `memory_recall` when a memory matters.
- **Review hints for point-in-time memories.** A memory like "PR #947 open,
  waiting on Joe" is true at write time and silently wrong once the PR merges.
  New `staleness.py` detector flags in-flight phrasing (open-PR references,
  waiting-on/blocked-on, unmerged branches) on memories not confirmed within
  14 days, plus self-dating signals that fire immediately (`expires
  <past-date>`, stale `as of <date>`). Surfaced as advisory `review_hints` on
  `memory_context` results and a namespace-wide `review` block (count +
  sample) in `memory_stats`. Purely informational - never-forget stands; the
  caller reconciles with `memory_update`/`memory_forget`.
- **Suggest mode on `memory_consolidate`.** Call it without `memory_ids` for a
  **read-only** near-duplicate scan of a namespace: pairwise embedding
  similarity over stored vectors (threshold `min_similarity`, default 0.9 -
  tuned on a real brain; lower values cluster by topic, not duplication),
  union-found into candidate clusters with ids, titles, and peak similarity.
  Only current-generation (modal-dim) embeddings are compared; stale-model
  vectors are reported in `skipped_stale_model`. Falls back to exact-title
  clusters when embeddings are absent or sparse. Nothing is written - inspect
  the clusters, then call again with `memory_ids` to consolidate. Scan is
  capped at 1000 memories per namespace (O(N²), vectors normalized once).
- **Save-discipline Stop hook (`.claude` kit).** `stop.py --check-memory-saves`
  blocks the stop **once per session** when the transcript shows substantial
  tool activity (default ≥15 calls) but zero gingugu memory writes, with a
  reminder to save before the session's knowledge is lost. Second stop always
  goes through - a nudge, not a cage. Wired into `.claude/settings.json`.

### Changed

- **Context loads no longer count as accesses.** `memory_context` refreshes
  each surfaced memory's dormancy clock (`last_accessed`) but no longer bumps
  `access_count` or writes `access_log` rows - those are reserved for
  `memory_recall` / `memory_search` hits. Mandatory session-start loads were
  inflating the access component of the composite score, a rich-get-richer
  loop where whatever already ranked high got auto-loaded, credited, and
  ranked higher still.

### Fixed

- **Memory Explorer timeline: honest activity chart.** The "Access activity"
  chart summed each memory's lifetime `access_count` at its `last_accessed`
  bucket, piling a memory's whole history into its newest bucket - with the
  new context-load semantics that read as phantom recent activity. Now
  "Recently active": each memory counted once at its last-touched date.
- **`metadata` now accepts a JSON object, not only a JSON string, on
  `memory_store` / `memory_update`.** Over HTTP transports the MCP layer
  delivers a JSON-object argument as a dict, so the `str`-only parameter
  rejected it — structured `metadata` was unusable for any remote client. The
  handlers now coerce a dict/list back to JSON text for storage.

## [0.3.8] - 2026-06-24

### Added

- **`memory_store` and `memory_update` now suggest relation candidates.** When
  storing or updating a memory, the response includes a `suggested_relations`
  list of up to 3 existing memories with moderate topical overlap that aren't
  already linked — a non-blocking nudge to call `memory_relate` and grow the
  knowledge graph. Distinct from the existing `similar_memories` hint:
  `similar_memories` flags merge candidates (high overlap, score ≥ 0.5),
  `suggested_relations` flags link candidates (moderate overlap, score ≥ 0.3,
  with already-related and already-similar memories filtered out). New
  `relation_check: bool = True` param on both tools; set `False` for bulk
  imports. `memory_update` skips the check when only tags or confidence
  changed (matching surface didn't change).

## [0.3.7] - 2026-06-16

### Fixed

- **`memory_context` no longer evicts freshly-stored memories at session
  start.** The auto-context engine built a union of three intent buckets
  (task-relevant, recently-active, cross-namespace patterns) then collapsed
  them into a single composite-score sort capped at `limit`. Because the
  composite is relevance- and confidence-dominated, a memory saved in the
  previous session (never accessed, `access_count=0`) was out-ranked by older,
  heavily-accessed memories and pushed past the cut — so "where we left off"
  context silently vanished. `build_context` now uses **guaranteed per-bucket
  quotas**: each bucket is ranked by its own native signal and reserves a share
  of the slots, filled recency-first (`ceil(limit × 0.3)`), then task relevance
  (`ceil(limit × 0.5)`), then cross-namespace (3). Remaining slots are
  backfilled by composite score. Only `context.py` changed; `memory_recall`
  and `memory_search` ranking are untouched.

## [0.3.6] - 2026-06-16

### Added

- **Ollama embedding backend.** Set `MEMORY_EMBEDDINGS_BACKEND=ollama` to
  delegate all embedding calls to a running Ollama process via its HTTP API
  instead of loading the fastembed ONNX model in-process. Zero extra memory
  footprint — Ollama uses whatever embedding model it already has loaded.
  Configure with `MEMORY_EMBEDDINGS_OLLAMA_MODEL` (default: `nomic-embed-text`)
  and `MEMORY_EMBEDDINGS_OLLAMA_HOST` (default: `http://localhost:11434`).
  Gracefully falls back to `NullEmbeddingProvider` if Ollama is unreachable at
  startup. No new dependencies — uses stdlib `urllib.request`.
- **`*.zip` added to `.gitignore`.**

## [0.3.5] - 2026-06-16

### Added

- **Near-duplicate hint on `memory_store`.** Every store now returns a
  `similar_memories` list of up to 3 existing memories in the same
  namespace whose content/title strongly overlap with the new one. The
  store always proceeds — this is a non-blocking signal so the caller can
  choose to consolidate, relate, or update instead of accumulating
  near-duplicates. Set `dedupe_check=False` for bulk imports.
- **Hygiene block on `memory_stats`.** `compute_stats` now includes a
  cheap, SQL-only `hygiene` summary surfacing the easy-to-detect cleanup
  candidates that the manual namespace-scan workflow looks for first:
  ghost namespaces (zero memories) and exact-title duplicate clusters
  within a namespace. Lets the agent decide *at session start* whether a
  deeper sweep is warranted, without auto-deleting anything.

### Fixed

- **Access Activity chart in Memory Explorer was always 0.** `memory_recall`,
  `memory_search`, and `memory_context` returned memories without ever
  crediting the access — `_record_access` was only reachable through
  `MemoryStore.get()` and every callsite passed `record_access=False`. Added
  a bulk `MemoryStore.record_accesses(ids)` primitive (one batched
  `INSERT` into `access_log`, one batched `UPDATE` that bumps
  `access_count` and refreshes `last_accessed`) and wired it into all three retrieval handlers for
  the seeds they actually return. Spreading-activation neighbours still go
  through `touch_many` (refresh dormancy clock without inflating counts),
  preserving the never-forget model.

### Changed

- **`__version__` is now read from installed package metadata.**
  `gingugu.__version__` was hardcoded to `0.1.0` and silently drifted from
  the real PyPI version. Now resolved via `importlib.metadata.version` so
  it stays in sync with `pyproject.toml` automatically and falls back to
  `0.0.0+unknown` when running from an uninstalled source tree.
- **Release workflow now auto-creates GitHub Releases.** `release.yml`
  extracts the matching `CHANGELOG.md` section for the pushed tag and
  publishes it as a GitHub Release alongside the PyPI upload, so the
  Releases page stays in sync with PyPI without a manual step.
- **Comparison matrix scannability + transparency pass.** Every cell
  in `README.md`'s "How It Compares" table now follows a consistent
  glyph + qualifier convention (`✅ / ⚙️ / ❌` plus a short note)
  instead of mixing verdicts and descriptive sentences. Dropped the
  `Temporal graph validity` row (we don't compete there - inflating
  ourselves with `partial` was dishonest). Sharpened the
  `No LLM call to store a memory` row to honestly state each product's
  default write behavior. Moved `Local visual memory inspection` up
  next to the local-first cluster where it belongs.

## [0.3.4] - 2026-06-15

### Changed

- **Comparison matrix rewritten for factual fairness.** `README.md`'s
  "How It Compares" section now uses an edition-aware 7-column matrix
  (`Gingugu | OpenMemory MCP | Mem0 OSS | Mem0 Platform | Graphiti
  (OSS) | Zep Cloud | Letta`) instead of bucketing OSS, managed,
  and MCP variants into one cell per product. OpenMemory MCP is now
  correctly marked local-first; Letta is credited for its ADE visual
  inspector; the conflated "knowledge graph built-in" row is split
  into *typed memory relations* and *auto entity / relation
  extraction* so Graphiti's actual lead on extraction is honest.
  Framing copy reset to the real Gingugu lane (one inspectable local
  memory layer for a developer using several coding agents — no cloud
  account, no agent framework, no graph DB, no LLM call to store a
  memory) rather than overstating differentiation.

## [0.3.3] - 2026-06-15

### Fixed

- **Broken relative links on PyPI.** All relative links in `README.md`
  (`LICENSE`, `SECURITY.md`, `docs/architecture.md`, `docs/enterprise-vision.md`,
  `docs/future-architecture.md`, `examples/mcp_config.json`, `.windsurfrules`,
  `CHANGELOG.md`) now point to absolute `https://github.com/gingugu/gingugu/blob/main/...`
  URLs. PyPI doesn't ship the repo's file tree alongside the rendered
  README, so relative links 404'd there. Works on GitHub and PyPI now.

## [0.3.2] - 2026-06-15

### Added

- **Pre-migration backups.** When `migrate()` is called with a known DB
  path and there are pending migrations, the live DB file is now copied
  to `<db>.bak-before-vN` (where N is the first pending target version)
  before any schema change runs. Skipped for in-memory DBs and first-time
  creation. Best-effort: if the copy fails (disk full, permissions) the
  migration still proceeds with a logged warning. Existing backups for the
  same target are never overwritten — preserves the only known-good copy
  if a previous attempt failed mid-flight. `database._backup_before_migration`.
- **Metadata JSON-object validation.** The `metadata` field is now
  validated as a JSON object on both `create` and `update`. Invalid JSON
  raises `ValueError`; non-object shapes (arrays, scalars, `null`) are
  rejected. Valid input is canonicalized via `json.dumps(..., sort_keys=True)`
  so equivalent payloads are stored identically — helps deduplication and
  prepares the column for the structured provenance fields planned in
  `docs/future-architecture.md`. `storage._normalize_metadata`.
- `SECURITY.md` documenting the threat model, vulnerability reporting,
  and the **agent-mediated credential exposure** boundary (the OS
  keychain protects credentials from disk access, not from a process
  the keychain has authorized — i.e. Gingugu itself when an agent calls
  `credential_get`). Recommends treating the vault as a developer-
  convenience feature, not a production secret store.
- `docs/future-architecture.md` — vision document for the post-v0.3
  direction: epistemic governance layer, structured provenance,
  memory-layer separation (episodic / working / semantic / procedural),
  proposal-flow writes, memory-packet recall, embedded runtime mode,
  and the convergence story with ForgeSmith (epistemic + execution
  governance).
- 13 new tests covering migration backup behavior (5) and metadata
  validation (8). Suite: **151 passing** (was 138).

### Changed

- README and gingugu.com claim sweep — *"production-ready"*,
  *"free forever"*, *"never hit a wall"*, *"nobody else hits all
  three"*, and *"actual brain"* softened to honest framing
  (*"usable today"*, *"zero ongoing cost"*, *"should hold up well"*,
  *"that mix is rare in this space"*, *"structured long-term brain"*).
  Marketing was one version ahead of the operational proof; this aligns
  the public framing with what the code can actually demonstrate.

### Audit notes (no code change)

- Reviewed the access-frequency reinforcement-loop concern raised in
  external review. Confirmed already mitigated: `decay.access_score`
  is log-scaled with saturation at 50 accesses, and `MemoryStore.touch_many`
  (spreading activation) explicitly does **not** increment `access_count` —
  it only refreshes `last_accessed`. Bounded by the `w_access=0.10` weight
  in the composite. No change shipped; documented here so the next reviewer
  knows it was considered.

## [0.3.0] - 2026-06-14

### Added

- **Hybrid search: BM25 + local semantic embeddings.** Recall now fuses
  FTS5 BM25 ranking with cosine similarity over local embeddings using
  **Reciprocal Rank Fusion (RRF)**. Embeddings live in a new
  `memory_embeddings` SQLite table (migration `v4`) — one row per memory,
  packed float32 BLOB.
- **Embedding provider via `fastembed` (PyTorch-free).** Ships ONNX
  runtime (~50MB) + `BAAI/bge-small-en-v1.5` (~80MB, 384 dims) by default.
  Total semantic-search footprint stays under ~150MB instead of the ~2GB
  PyTorch tax. Model loads lazily on first encode.
- **Startup embedding backfill.** New servers run a small backfill batch
  on launch so existing memories pick up semantic search automatically
  after upgrade. Subsequent writes embed inline.
- New env vars `MEMORY_EMBEDDINGS_ENABLED` (default `true`) and
  `MEMORY_EMBEDDINGS_MODEL` (default `BAAI/bge-small-en-v1.5`). Disabling
  the provider degrades gracefully to rank-based BM25-only.
- `EmbeddingProvider` Protocol + `NullEmbeddingProvider` /
  `FastEmbedProvider` impls (`src/gingugu/embeddings.py`) — swapping
  backends is a one-file change.
- 20 new tests covering the embeddings module, RRF fusion, hybrid search
  ordering, dim-mismatch filtering, and storage integration via a
  deterministic `FakeEmbedder`. Suite: **138 passing** (was 118).

### Changed

- **BM25 ranking compression fixed.** The composite score's `relevance`
  term now derives from **rank-based** RRF (1/(60+rank)) rather than the
  old `normalize_bm25` score (which compressed all decent matches into a
  narrow band near 1.0, letting freshness/confidence outrank clearly
  more-relevant memories). `normalize_bm25` is retained for backward
  compatibility but no longer drives search ordering.
- `MemoryStore.__init__` accepts an optional `embedder: EmbeddingProvider`.
  Defaults to `NullEmbeddingProvider` so existing call sites are unchanged.
- `search.search()`, `search.advanced_search()`, and `context.build_context()`
  accept an optional `embedder` kwarg and forward it through. All MCP
  handlers (`memory_recall`, `memory_search`, `memory_context`) pass
  `ctx.store.embedder` automatically.
- README restructured for HN/Reddit launch: install leads with `pip install
  gingugu`; phase-language status replaced with a production-ready callout;
  added "How It Compares" table (mem0, Zep, OpenMemory MCP, Letta, built-in
  tools) and an FAQ section.
- Schema bumped to `user_version = 4`.

## [0.2.0] - 2026-06-13

### Changed

- **Memory lifecycle reframed — dormancy, not decay (never-forget model).** A
  robot brain shouldn't auto-forget; time alone no longer destroys trust or
  retrievability. Concretely:
  - `freshness` now has a **floor of 0.35** (`floor + (1-floor)·exp(-λ·days)`)
    so ancient memories asymptote toward the floor instead of zero.
  - Default scoring weights rebalanced toward **trust**: confidence `0.20 → 0.35`,
    freshness `0.25 → 0.10` (relevance/access unchanged); default
    `MEMORY_DECAY_LAMBDA` `0.05 → 0.01`.
  - **Auto-staleness removed.** `stats.flag_stale` (which demoted aged memories
    to `stale` confidence) is gone; `memory_stats(flag_stale=…)` is now a
    deprecated, ignored no-op. `memory_stats` reports `dormant_count` (with a
    `stale_count` back-compat alias) — a resting signal that never mutates
    confidence.
  - The UI **Decay Heatmap** is now the **Trust Map**: color reflects
    confidence-led trust (with the freshness floor), and a separate clock badge
    marks dormant memories (90+ days untouched) instead of folding dormancy into
    the health color.

### Added

- **Spreading activation.** Recalling a memory (`memory_recall` /
  `memory_context`) now reactivates its relation neighbours (1 hop) — refreshing
  their `last_accessed` so they leave the dormant set — without inflating
  `access_count` or writing an `access_log` row. A dormant memory wakes when a
  related memory sparks it. Backed by the new `MemoryStore.touch_many()`.
- **Memory Explorer UI — Phase 5 polish**: graph hover highlighting (connected
  nodes/edges glow, the rest dim out), search + multi-faceted filter
  (text, type, namespace, confidence), zoom-to-fit, layout sliders (node size,
  link distance, repulsion), auto-refresh interval (Off/5s/30s/1m), promoted
  Timeline to a top-level tab with day/week/month granularity, and the
  **Trust Map** view that grades every memory on a confidence-led composite and
  groups them by namespace/type/confidence, flagging dormant memories at a
  glance.
- **Static-mode dump CLI** `ui/dump_static.py` — writes the live DB to
  `ui/src/data/sample.json` for one-command static refresh / GitHub Pages
  builds.
- **GitHub Pages workflow** `.github/workflows/ui-pages.yml` — auto-deploys
  the UI on every `main` push (or via `workflow_dispatch`) using `VITE_BASE`
  for repo-scoped hosting.
- **Two-layer memory convention** (`crow` + project): a global `crow`
  namespace for cross-project identity, preferences, and meta-learnings,
  loaded at session start before any project namespace. Project namespaces
  remain repo-scoped for schema decisions, bug history, and deploy quirks.
  Documented in README's *Configure Your AI Agent* section and the
  workspace `.windsurfrules` Memory Protocol (v1.2). No schema changes —
  this is a usage convention layered on the existing namespace system.
- **Cross-platform support**: Windows-aware default DB path
  (`%LOCALAPPDATA%\gingugu\memories.db` via `platformdirs`); macOS/Linux keep
  `~/.local/share/gingugu/`. Cross-platform CI matrix (Ubuntu, macOS, Windows ×
  Python 3.11–3.13).
- **Memory Explorer UI** (`ui/`): React app (Vite + TailwindCSS + TypeScript)
  for visualizing memory data. Knowledge graph (force-directed, colored by type,
  tag connections, relation edges with animated particles), dashboard (stats
  cards, type/namespace/confidence charts, tag cloud, timeline, recent memories),
  live data via Python API server that reads the SQLite DB directly through the
  portability module. Falls back to embedded sample JSON when API is offline.
- **Namespace CRUD**: `memory_namespaces` tool (list/create/update/delete) with
  delete guards for the `default` namespace and non-empty namespaces (cascade
  opt-in).
- **Export/import**: `memory_export` / `memory_import` tools for JSON
  dump/restore of namespaces, memories, tags, and relations (credentials
  excluded — secrets live in the keychain). Import re-binds by namespace *name*
  with `skip`/`replace` conflict handling; enum values validated before insert.
- **Relationship graph**: `memory_relate` tool with 6 relation types
  (supersedes, related_to, caused_by, contradicts, parent_of, child_of),
  idempotent directed edges, undirected traversal. `memory_recall` gains
  `include_related` for linked-memory traversal.
- **Consolidation**: merge / summarize / deduplicate strategies with
  `keep_originals` (deprecate + `supersedes` link, or hard delete).
- **Tag system**: tag CRUD with normalization + de-duplication; all-required tag
  filter in `memory_recall`, `memory_search`, and `memory_store`.
- **Decay scoring**: composite additive scoring (relevance × freshness × access
  × confidence) with null-safe freshness, tunable weights via env vars, and
  staleness detection (90d stale / 180d deprecation suggestion).
- **Auto-context**: `memory_context` 3-bucket retrieval (task-relevant +
  recently active + cross-namespace verified patterns) with type boosts for
  architecture and decision memories.
- **Credential Vault**: service-bundle credential store with OS-native secret
  storage via `keyring` (macOS Keychain, Windows Credential Locker, Linux
  Secret Service). 4 tools: `credential_store`, `credential_get`,
  `credential_list`, `credential_delete`. Expiry tracking, `is_secret`
  field-level flag.
- **Advanced search**: `memory_search` with type/confidence/date/tag filters
  and sort_by (relevance, created, accessed, decay_score).
- **Health metrics**: `memory_stats` with counts, staleness reports, namespace
  breakdown, credential health. Opt-in `flag_stale` for non-destructive
  staleness auto-flagging.
- **Memory lifecycle**: `memory_update` (content/title/confidence/metadata/tags),
  `memory_forget` (deprecate or hard delete).
- `MEMORY_DEBUG` env switch for DEBUG logging.
- MCP config template (`examples/mcp_config.json`).
- End-to-end integration test over the full 16-tool MCP surface.
- Hardening: concurrency tests (8 writers, WAL + `busy_timeout`), adversarial
  input tests (FTS5 injection, unicode, 5k-word content), and schema upgrade
  migration tests. **112 tests passing**.
- **16 MCP tools total.**

### Changed

- Docs are **client-agnostic**: README *Configure Your MCP Client* section with
  instructions for Windsurf, Claude Code, Claude Desktop, Cursor, Cline, and
  any generic stdio MCP client.
- Docs cover cross-platform secret storage (macOS Keychain, Windows Credential
  Locker, Linux Secret Service — all via `keyring`).
- `include_stale` renamed to `include_deprecated` on `memory_recall` /
  `memory_search` — the flag only toggles deprecated memories (stale ones are
  always included).
- `memory_update` accepts `metadata=""` to clear stored metadata.
- Runtime dependencies carry upper version bounds.
- `memory_stats` uses `CredentialVault.health` (deduplicated logic).
- `access_log` retention prunes opportunistically on both `memory_stats` calls
  and write ops (throttled to once/hour).

### Fixed

- **Natural-language recall returned nothing**: FTS5 tokens were joined with
  implicit AND, so any query word absent from the corpus zeroed results. Now
  joined with OR; BM25 ranks partial matches.
- **`memory_context` dropped tags**: handler never called `load_tags`, so
  context results came back with `tags=[]`. Fixed.
- **`memory_context` type boost applied twice**: architecture/decision boost
  was +0.2 instead of +0.1. Fixed.
- **Credential vault didn't degrade on keychain failure**: `credential_get` now
  returns metadata + non-secret fields with `value=null` and `"unavailable":
  true` when the keychain is locked/unavailable.
- **Import safety**: `memory_import` validates enum values before insert.
- **Search correctness**: `created_after`/`created_before` and minimum
  confidence filter now apply in SQL before `LIMIT`.
- **Read-only tools creating namespaces**: `memory_recall`, `memory_search`,
  and `memory_stats` no longer create namespaces as a side effect of querying.
- **Orphaned tags**: garbage-collected on retag, delete, and replace-mode import.
- **Dead config**: `MEMORY_AUTO_CONTEXT_LIMIT` was loaded but never used;
  `memory_context` now defaults to the configured value.
- Scoring formula corrected from multiplicative to additive (negative-BM25
  convention would have flipped ranking direction).

---

*This changelog will be updated on every user-visible change going forward.*
