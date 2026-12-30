# Architecture

## Overview

Gingugu is a single-process **MCP server**. By default an AI client spawns it
over **stdio**; it can also run over **streamable HTTP** (`gingugu serve`, gated
by Bearer tokens - the owner's, or per-client scoped ones) so a hosted/central instance is reachable remotely. It owns
one local SQLite database and exposes a set of memory tools - the entire system
is the server process plus the DB file plus an optional local web UI.

```
AI client (Claude Code / Cursor / Windsurf / …)
        │  MCP stdio (JSON-RPC)
        ▼
  gingugu server.py  ──►  handlers/*  ──►  storage / search / relations / context
        │                                        │
        ▼                                        ▼
  config.py (DB path)                    SQLite (memories + FTS5 + relations)
                                                 ▲
                              webui.py ───────────┘  (read-only Memory Explorer; `gingugu ui`;
                                  │                      ui_api.dispatch on a mode=ro connection)
                                  └──► remote brain's GET /ui/api/*  (when a remote brain is on)
```

## Layers

1. **Transport** - `server.py` registers MCP tools and routes calls to handlers.
   It is the crash boundary: no exception escapes to the client. Two transports
   share this path: **stdio** (default) and **streamable HTTP** via `serve.py`
   (`gingugu serve`), which wraps the same server in a Starlette app with
   Bearer-token auth middleware, a `/healthz` probe, `POST /token/derive`,
   `POST /token/release` and,
   given the server's context, the `POST /hook/*` routes (owner-only, except
   `/hook/inbox`, which a scoped token may read for its own persona) and the
   owner-only `GET /ui/api/*` Explorer read routes (`serve_ui.py`); the
   middleware resolves each token to a grant and a kind (see **Scoped tokens**
   and **Remote mode** below). The `credential_*` tools
   are gated by `MEMORY_CREDENTIALS_ENABLED` so a shared instance can omit the
   secret vault. `ServerContext.transport` records which transport built the
   server (`"stdio"` / `"http"`); `credential_get(into=…)` refuses under HTTP,
   where a caller-named path would be a file write on the server's disk.
2. **Handlers** (`handlers/`) - thin adapters that validate input, call the core
   modules, and return structured dicts. Split by domain: `memory`, `forget`,
   `hints`, `recall` (`memory_recall` only), `context_tool` (`memory_context`; + `context_budget`, which trims the payload to `max_chars`), `context_merge` (the pure merge of per-namespace context
   loads: pins first, then ranked tails interleaved by rank), `search`, `stats`,
   `excerpt`, `relations` (+ `relation_ops`),
   `consolidate`, `dream`, `admin`, `xray`, `credentials`, `tripwires`, `board`, `capability_view`, `fence`
   (the scoped-token policy and the stdio `MEMORY_GRANT` policy, `stdio_grant`; see Scoped tokens and Warm minions), plus `summaries` (payload
   shapes: full summary, compact summary, the picker between them), `choices`
   (enum argument parsing shared by every write-surface field with a controlled
   vocabulary), `helpers` and `scope` (the read scope recall and search share:
   all namespaces when unconfigured, widen an empty scoped lookup to every
   namespace).
3. **Core** - `storage`, `search`, `embeddings`, `embedding_text`, `chunking`,
   `context`, `relations`, `consolidation`, `decay`, `stats`, `namespaces`,
   `portability`, `capability`, `grants` (the per-call grant every chokepoint
   consults), `serve_tokens`, `token_lock` (the OS lock its writers hold), `tripwire` (the memory-tripwire decision half of the `PreToolUse` hook; its other half is
   `xray/edit_hook`; see Key Decisions), `post_tool_hook` (`gingugu hook read` / `gingugu hook bash` / `gingugu hook edit`, the `PostToolUse` entry; hands off to `xray/read_hook`, `xray/edit_note`, or for Bash `xray/ledger` then `xray/bash_hook`), `checkout_guard` (denies moves of a shared primary checkout from `gingugu hook tool`), `board` + `board_events` (the agent board store and its
   `subscriptions/listen` bus; see Key Decisions), `board_delivery` (the post/reply
   delivery receipt: can the recipient persona's known clients read the namespace; a name never seen on the board gets `known: false`), `board_names` (persona names match without case: the spelling on record),
   `xray/` (Codebase X-ray, which lives in the `gingugu-xray` package (`gingugu_xray/`, repository `gingugu/gingugu-xray`) and is a dependency; every `xray/<module>` in this document names a module of that package: `scan` + `extract` + `lang/` (one adapter per language: `python`
   on `ast` with `resolve`; `typescript` + `ts_*` + `jsonc`, `golang` and `rust` + `rust_*` on tree-sitter; `terraform` + `terraform_parse` + `terraform_lambda` on a dependency-free `.tf`/`.tftest.hcl` scan) +
   `model` + `local` + `parse_cache` + `resolve_walk` on the client, `validate` +
   `rank` + `store` on the brain, plus `host` (the one module that asks gingugu anything; see Key Decisions), `util` (`utcnow_iso`, `safe_session`), `hook_common` (shared hook state and graph cache), `edit_hook` (edit-time check), `shown` (the per-session records compaction clears, and the working state it keeps), `tool_xray` (the PreToolUse X-ray decision, apart from `tool_hook`), `bash_hook` + `bash_state` (X15: a shell command's writes get their X-ray; the repos a session touched) and `read_hook` (map on arrival), `brief` (X19: changed files by rank + combined blast, local only; CLI `xray/cli`), `symbols_walk` + `symbols` (X17: the symbol graph - per-file definition/binding/call/type records, resolved to call edges; client only, cached beside the graph; the Python walker and the shared model, `symbols.merge` joins every adapter's share), the TS/JS and Go symbol modules under `lang/` (`ts_symbols_walk`, `ts_symbols_types`, `ts_symbols_valid`, `ts_exports` - specifier resolution and barrel following, `ts_symbols`; `go_symbols_walk`, `go_symbols_valid`, `go_symbols`; `symbols_guard` - a linker that raises costs only its language's call graph), `edit_symbols` (X17: the tripwire's `Edit lands in` lines), `callers_tool` (X17: `code_xray` `callers`, local only; a scope that uses a def as a value counts as a caller, as does a def that calls a parameter it is passed as, and a call on a repo interface counts for each implementer, direct rows marked `by_interface`), `manifest_roots` (import roots declared by nested `pyproject.toml`), `symbols_{call,path,ext,ext_walk,shape}` (Python walk records and typed receivers: call chains, `pathlib.Path`, ORM and DB-client classes), `symbols_{refs,flow,stored}` (value use), `symbols_{dispatch,virtual}` (interface dispatch), `symbols_origin` (where an imported name lives), `symbols_query` (callers and enclosing), `symbols_check` (cache shape), `sqlconst_walk` + `symbols_sqlc` (SQL in module constants), `surface_flow` (reach through value use), `surface_orm` (ORM and DB-client sink catalogue), `route_base` + `route_reject` (base URLs and reject handlers that serve nothing), `lang/factory_{records,link}` (route handlers that are a factory call), `lang/{go_dispatch,go_promote,go_testonly,ts_dispatch}` (interface dispatch), `lang/{go_flow,ts_flow,go_symbols_refs,ts_symbols_refs}` (value use), `lang/go_symbols_{chain,iface,orm,orm_walk,types,value}` and `lang/ts_symbols_{binds,fields,impls,orm,orm_walk,returns}` (typed chains, fields, interfaces, ORM receivers), `lang/go_surface_{closures,recv,sql}` and `lang/ts_surface_{built,consts,factory}` (route and built-SQL walk helpers), `unused_tool` + `unused_refs` + `unused_conventions` + `unused_ts_bases` (`code_xray` `unused`, local only), `edit_note` (the PostToolUse note after an edit: cross-file callers of the definitions touched, nearest tests), `literals` (who still reads a key an Edit/MultiEdit removed: a `git grep` text match, labelled as such, never an import edge), `ledger` + `ledger_runs` (X11 lean: X-ray's test predictions vs test-runner failures - pytest, vitest, jest, npm/pnpm/yarn/bun test, go test, gotestsum - local; `gingugu xray score`), `board_nudge` (X20 sender: asks a board post from a branch ahead of the default branch for its range, once per session, from `gingugu hook tool`), `board_brief` (X20: the brief a board post's `xray:` line asks for, rendered on the receiver), `repo_id` (X20: a checkout's identity and where the repo a post names is checked out here), `scar_query` (X3, brain side: an FTS5 phrase match on a file's basename in one project namespace, bug/decision/architecture/fact/pattern only; never sees a checkout) + `scars` (X3, client side: resolves a hit's path tokens against the checkout's source files, ranks by type weight over files named, reads only the repo's own namespace, never `crow`; derived at read time, no table, no migration; appended to the read neighbourhood and the blind-edit deny), `history` (X4: git log summarized as churn, author counts and co-changed pairs, cached by HEAD), `hotspots` (X4 hotspots + coupling, X6 blind spots; pure), `history_tool` (`code_xray` `history`/`blindspots`, local only), `variants` + `variants_tool` (`code_xray` `variants`: drift between sibling checkouts that are flavours of this repo; local only; names and counts), `drift` + `drift_diff` + `drift_tool` (X4: `code_xray` `drift`, two commits' graphs - a past one read from git objects by `scan.read_tree` - in a separate union parse cache; cycles, rank, areas and deltas; local only), `docs_map` + `docs_text` + `docs_cites` + `docs_tool` + `docs_hook` (X22: the reverse index from a file to the docs that cite it, here and in sibling checkouts; `code_xray` `docs`, local only; the hooks read a per-repo summary), `env_scan` + `env_hcl` (Terraform blocks under any env-named key, through `merge(`) + `env_map` + `env_tool` + `env_hook` (X7a: env vars as edges, client only; `code_xray` `env`), `file_facts` (the per-file cache plumbing `env_map` and `table_map` share) + `table_scan` + `table_map` + `table_tool` + `table_hook` (X7c: DB tables as edges, client only; `code_xray` `tables`), `dep_scan` + `dep_manifests` + `dep_imports` + `dep_tool` + `dep_locks` + `dep_render` + `dep_reach` + `dep_reach_hand` + `dep_reach_render` + `dep_reach_tool` + `dep_map` + `dep_facts` + `dep_hook` + `dep_manifest_hook` (X8a: third-party packages as edges, imported and declared; X8c: compromise reach for `symbol=<package>`; X8d: hook lines + per-file import cache; X8b: lockfile versions, transitive count, via and depth; client only; `code_xray` `deps`), `surface_catalog` + `surface_records` + `surface_link` + `surface` + `surface_tool` (X7d: the attack-surface map, entry points and the sinks they reach through the X17 call graph, client only; `code_xray` `surface`), with `symbols_model` (the symbol model and its cache form) and the per-language entry and built-SQL walks `surface_walk_py`, `surface_lambda_py` (AWS Lambda handlers by signature), `lang/ts_surface_walk`, `lang/go_surface_walk`, the class-view, regex and Next.js route readers `surface_class_py`, `surface_regex_py`, `lang/ts_surface_next`, `route_join` + `route_map` + `route_tool` + `route_show` + `route_hook` (X7b: the routes this repo serves joined to the calls that reach them, client only; `code_xray` `routes`) and the `links/` package (X23: zero-config cross-repo links - what each checkout provides and mentions, joined into links, `shared` hosts and a cross-repo ripple; `code_xray` `links`, local only), the hook side that builds the graph itself and never
   touches the brain; see Key Decisions), `proxy_xray` (the proxy's local half of `code_xray`), `xray_host` (gingugu's answers to the questions `xray/host` asks; see Key Decisions), `stale` (tool answers say so when a newer gingugu is installed than the process runs; see Key Decisions),
   `board_watch` +
   `board_watch_remote`, `board_watch_emit` (the `gingugu board watch` wake-up command; see Key
   Decisions), `board_hook` (board mail for the prompt hook; see Key Decisions), `board_tasks` (claim and done, re-exported by `board`), `board_common` (limits, the post query and `row()` that `board` and `board_inbox` share, so they do not import each other), `board_inbox` (the inbox query: newest window or `since` cursor, re-exported by `board`), `cli_usage` (the top-level help text), `tui` (the CLI's keygen show, music and plain fallback; human-facing commands only - see Key Decisions), `minion_fence`, `subagent_hook` and `subagent_warmup` (see Warm minions),
   `recall_pick` (the recall pipeline the local hook and `/hook/recall` share),
   `compact_hook` (`gingugu hook compact`: clears the recall, tripwire and X-ray already-shown records after compaction),
   `hook_remote` + `hook_remote_flows` and `serve_hooks` (see Remote mode; `serve_hooks` also serves `POST /hook/scars` for X3, owner-only, answered by `xray/scar_query`), `hook_grant`
   (the client's `MEMORY_GRANT` as the hooks apply it), `credential_cli` (`gingugu
   credential list|delete|exec`: the vault by hand, for a person at a terminal; `exec` is `credential_exec`), `dream_cli` + `dream_remote` + `dream_bands_cli` (`gingugu dream` and
   `gingugu dream bands`: the pass and the band table from a shell, on the brain the machine uses - local, or the remote brain's
   `memory_dream` through a derived token), `bands` (governance bands: proposal classes and their bands, derived on read), `confirm` (the confirmation
   for destructive tools; see Key Decisions), `destructive` (the big-delete gate,
   used by `tool_hook`, the handlers (`gate`), `confirm` (`take`) and `proxy_gate`), `proxy_gate` (the same gate at the remote-mode proxy),
   `proxy_vault_link`
   (the local vault behind an in-memory MCP session; see Remote mode), `client_grants` (each server
   publishes its grant for its client's hooks; see Warm minions), `claude_trust`
   (whether Claude Code trusts a folder, for the untrusted-minion warning),
   `ui_api/` (the Explorer's read-only observer API: `dispatch` + the
   `known_route` allowlist over a `mode=ro` connection; see Key Decisions),
   `serve_ui` and `webui_remote` (its two transports: `/ui/api/*` on a brain, and
   `gingugu ui`'s forwarder to it; see Remote mode). `storage` owns the `memories` row only; the satellite tables
   it drags along have their own owners (`tags`, `access`, `embedding_sync`,
   `claim_sync`), reached through the `storage_derived.DerivedTables`
   delegation surface, which also carries `log_query` for `query_log` (owned by
   `query_log.py`; per-query rather than per-memory, so not a satellite) and
   `log_act` for `query_acts` (owned by `query_acts.py`). They
   are modules over a bare connection rather than methods on `MemoryStore`
   because `portability.import_data` writes memory
   rows too, and an invariant locked inside that class is one the import path
   cannot honor. `embedding_text.embedding_input()` is the one text recipe
   every write path and every compare path shares - split out of `embeddings`
   because it is a contract between callers, not provider code.
4. **Persistence** - `database.py` owns the SQLite connection and its PRAGMAs
   (WAL, foreign keys, busy timeout). The schema itself lives in the
   `migrations/` package: `schema.py` for structural work (tables, columns,
   FTS5 triggers), `claim_derivation.py` for migrations that only re-read
   existing prose, `runtime.py` for coordination tables that describe the
   processes touching the store rather than the memories in it (`activity`,
   `dream_lock`), `fields.py` for write-time declared fields on the memory
   record (`provenance`, `about`) and the FTS5 rebuild that indexes them,
   `queries.py` for the query log (`query_log`, migration 015; `extra_ids` and
   `query_acts`, migration 022),
   `tripwires.py` for the tripwire triggers (`tripwires`, migration 016),
   `board.py` for the agent board (`board_posts`, `board_reads`, `board_seen`, migrations 017, 018, 020, 023, 024),
   `xray.py` for Codebase X-ray (`xray_snapshots`, `xray_files`, `xray_edges`, migration 019;
   `xray_files.lang`/`kind`, migration 021), and
   `__init__.py` for the ordered registry and the runner. `config.py` resolves
   the DB path.

## Memory Model

- **Three namespace layers:** `crow` (shared by every persona: the user's rules,
  preferences, cross-project lessons) + an optional persona namespace named by
  `MEMORY_PERSONA` (an agent's own self: reflections, its own failure modes,
  opinions) + one per project. Loaded in that order. Every memory belongs to
  exactly one namespace.
- **Typed memories:** `type` ∈ {fact, decision, pattern, bug, architecture,
  preference, workflow, context, capability}; `confidence` ∈ {verified,
  inferred, stale, deprecated}. A `capability` carries `metadata.capability` =
  `{run, path?}` (see `capability.py`).
- **Write-time declared fields (migration 014):** `provenance` ∈
  {user-asserted, measured, file-derived, self-concluded} - how the writer
  came to believe the memory, enforced at the application layer rather than a
  SQL `CHECK` (SQLite cannot alter a constraint in place). Orthogonal to
  `confidence`: a `verified` memory can still be `self-concluded`. `about` -
  what the memory is for, in the user's own words - is indexed on both sides
  of hybrid search: a `memories_fts` column, and part of the embedding text
  via `embedding_text.embedding_input()`. Both are `None` until declared, and
  neither advances `last_confirmed`.
- **Graph:** directed typed relations (`supersedes`, `related_to`, `caused_by`,
  `contradicts`, `parent_of`, `child_of`). Recall uses **spreading activation** -
  surfacing a memory wakes its linked cluster.
- **Never-forget:** `decay.py` tracks dormancy (untouched ≥ 90 days) as a
  *resting signal* only. Nothing is auto-demoted or auto-deleted; only explicit
  `memory_forget` removes a memory.
- **Derived time, never stored:** `decay.relative_age()` turns an instant into
  `"2 days ago"` at serialization. Every read surface carries it; nothing
  persists it. Storing a relative timestamp would reintroduce the exact rot
  that `memory_claims` and `review_hints` exist to detect. Precedent:
  `credentials.expiry_status()` and `staleness` classify at call time too - no
  schema column anywhere holds a derived time value.
- **One freshness anchor, and every consumer uses it.**
  `decay.reference_timestamp()` returns the **latest** of `last_confirmed`,
  `updated_at`, `created_at` - a `MAX`, not a `COALESCE`, so an edit made after
  the last confirmation is not discarded. The scorer, the spread-neighbour sort,
  staleness and the payload `age` (`decay.age_label()`) all read it; the two SQL
  call sites mirror the same rule. Feeding it: **a rewrite is a confirmation** -
  `storage.update` advances `last_confirmed` when the title or content actually
  changed, reusing the "did the matching surface move?" test that already gates
  claim re-sync and embedding re-encode. Retypes, tag edits and metadata writes
  assert nothing about truth and leave the clock alone. `updated_at` is a write
  clock with its own discipline (2026-10-17): it moves only when a stored field
  (title, content, type, confidence, metadata, provenance, about) changes
  value, so a pin, a tag set, a claim resolution or a no-op moves neither the
  recency bucket nor this anchor.
- **State claims:** `claims.py` extracts repo-qualified PR/MR references and the
  state a memory asserts about them into `memory_claims`, with
  `claim_qualify.py` answering *which repo* a ref names. That question is
  separable and got its own module once precision work pushed `claims.py` past
  the 300-line limit. Its rules are each pinned to a measured misfire: the
  `#`/`!` sigil is required, because bare "PR 1" in prose names a position in a
  planned series rather than an identity; a ref may not span a line break; a
  repo the prose names is authoritative even when unrecognized, rather than
  being discarded in favour of the namespace default; and a bare ref reuses a
  binding the same memory already stated, so one PR is not counted twice under
  two repos (migration 005;
  migration 006 re-runs the backfill for DBs stranded at v5; migration 007
  re-derives everything under the corrected extractor; migration 009 re-derives
  again for the `unverified` state below; migration 025 for repo short names and
  clause-bound state).
  The prose is immutable history - a memory that said "PR #10 open" was correct
  when written - so resolution is recorded in the claim row rather than by
  editing the text. This is the primitive whose absence produced 160 distinct
  ad-hoc `=== STATUS ===` banner styles across the dogfooding corpus.

  Refs are qualified by URL, then a repo named beside them, then the
  namespace's `default_repo` - unset means the namespace's own name (the
  one-namespace-per-repo convention), `""` means the namespace is not a repo
  at all. Unqualifiable refs are dropped rather than guessed, and contradiction
  detection is namespace-scoped so a bare-ref mis-key cannot reach across
  namespaces.

  Refs inside `[[wiki-links]]` are ignored: a link to a memory *titled*
  "PR #10 open" is a citation, not this memory's assertion. Namespace scoping
  does **not** contain this one - it produced wrong claims in namespaces whose
  default repo was correct - which is why it is handled in the extractor.

  A ref whose prose asserts no state records as **`unverified`** rather than
  being dropped: dropping made it invisible, and a memory listing `PR #1: <url>`
  under "Deliverables" read as in-flight forever while `claims.open` said 0.
  Calling it open instead was measured against the live corpus and rejected -
  185 such claims against 223 real ones, nearly all narrating shipped work - so
  it is excluded from `open`, `open_actionable`, `sample`, and contradiction
  detection, and surfaced only through its own filter. The governing rule is
  unchanged from the paragraphs above: a missed claim is silent, a wrong one
  teaches the reader to ignore claims entirely.

  `claim_rederive.py` re-derives the whole corpus when the *extractor* changes,
  preserving `resolved_*`. That is the opposite of `claim_sync.sync_claims`,
  which drops resolution because it runs when a memory's *prose* changed and a
  stale resolution pointer would be worse than none.

  **Closing is derived, not stored** (2026-12-23). `claim_closing.py` closes an
  open claim when a later memory in the namespace records the ref resolved, or a
  live newer memory supersedes its own. Rejected: writing `resolved_by` at store
  time, which would need undo logic on every edit, deprecation and delete of the
  settling memory. It rests on a precise "resolved", so `claim_state.py`
  reads the ref's own clause and settles every doubt against it; the old
  90-character window took any "released" nearby. "Later" is the claim rows'
  `created_at`, which `sync_claims` keeps for a statement the old text already
  made: a memory's `updated_at` would let a tag edit re-date an old outcome.
  Short names come from the store's own namespaces, never a roster in code, and
  only the last word or the initials: any other word of a name ("on" in
  `team-on-call-notes`) matched ordinary prose.

  The read side lives in `claim_queries.py`: the `memory_stats.claims` backlog
  enumeration and the `claim_filter()` predicate behind
  `memory_search(claims="open"|"contradicted"|"unverified")`. One definition, two consumers -
  a stats block and a search filter asking the same question with two
  hand-written correlated subqueries is how they drift apart. The split also
  put `claim_sync.py` back under the 300-line limit. It also owns
  `settled_ref_numbers()`, the per-memory settled PR/MR numbers that
  `staleness.review_signals(settled_refs=)` checks, so `memory_stats` and every
  read surface agree on which `open-pr-reference` hints are history.

  What the ledger cannot settle has a deliberate per-memory answer (board item
  20, 2026-11-26): `memory_update(review="history")` writes `metadata.review =
  {history, by, sha}` (`review_mark.py`, `handlers/review_update.py`). Metadata,
  not a column: no migration, and the mark travels with export/import. The sha
  binds it to the content, so it means "I read THIS text and it is history" and
  an edit voids it; reads and stats validate it the same way before passing
  `reviewed_history=` to `review_signals`, which then skips the gated block and
  keeps the dated signals. Rejected again: exempting by type or tag (built,
  scored and dropped 2026-07-29 - it cost 17 true positives for 7 false ones).
  The PR/MR ref shape both `claim_qualify` and `staleness` read is defined once
  in `ref_shape.py` (board item 6); hints read the kind case-insensitively and
  the ledger does not, a difference pinned in `tests/test_ref_shape.py`.

  `graph_stats.orphan_filter()` follows the same shape for the graph backlog:
  one predicate behind both the `memory_stats.graph.orphans` count and
  `memory_search(orphans=True)`, so a count and its enumeration cannot come to
  disagree about what they are counting. `compute_graph` returns an
  `orphan_sample` alongside the count, since a metric nothing can act on
  describes a cost without offering a way to pay it down.

  The **pinned tier** is the third backlog to get that treatment, and it was
  the last to get it despite being the most consequential. `build_filters`
  gained a tri-state `pinned` (None ignores the flag, True keeps pins, False
  keeps the rest) as a parameter-free WHERE fragment alongside `claim_filter`
  and `orphan_filter`, so it composes with every other filter across all four
  search paths from one addition to the shared `filters` dict.

  `size_stats.compute_size()` supplies the other half. Before it, no surface
  reported bytes at all: `memory_stats` counted rows and `memory_context`
  returned pins mixed into ranked buckets and capped by `limit`, so neither
  "what is pinned" nor "what does it cost" could be asked. Pins are the only
  part of the store paid for on every single call, ahead of and exempt from
  ranking, which makes `pinned_chars` the most consequential number in the
  health payload and made its absence the most expensive one. It lives in its
  own module for the same reason `graph_stats` does - the health overview
  composes independent measurements and each owns its SQL - and that split is
  what kept `stats.py` under the 300-line limit when the block was added.

  **Involuntary recall** is the first retrieval path that is not an MCP tool
  at all. It runs as a Claude Code `UserPromptSubmit` hook, so it answers a
  question no tool can be asked: what should have surfaced without anyone
  requesting it. That inverts the usual precision/recall trade-off, because
  the result is injected rather than returned, and injected context carries
  the authority of the system instead of the tentativeness of a search hit.
  A miss is free; a false positive misleads, so the hook injects at most one
  memory and only above a measured bar.

  It is the first of two hook-driven paths. **Tripwires** are the second: a
  `PreToolUse` hook that reacts to what the agent is about to *do* rather than
  to what the user typed (see Key Decisions).

  `recall_pick.pick` runs production `search()` over the prompt and injects
  the top hit that is not pinned, not `context` and not already shown this
  session (a list compaction clears), when its composite score clears `DEFAULT_SCORE_BAR` (0.836), with
  `prompt_hook.py` as the entry point and `recall_gate.py` holding the pure
  pieces (length floor, affect and notification stripping, the config). For a persona agent the entry point
  also checks board mail on every prompt, before the length gate (`board_hook`,
  see Key Decisions). The same seam as `graph_stats` and
  `size_stats`: the decision and its evidence are separable, so separate them.

  Until 2026-12 the hook ran its own cosine sweep, BM25 confirm and gate
  (bar 0.78, margin 0.15 over the sweep median, cap 3), so no retrieval change
  reached it. `bench/v2/hook_sweep.py` measured both on 600 real prompts,
  time-boxed to when each was asked: no re-tune of the gate beat `search()`
  top-1 behind a score bar at any noise level (74 prompts served a right
  answer at 42% precision vs 25 at 28%). The bar is a number on one formula,
  so the pick uses the default weights and decay whatever the config says.
  The relevance term is rank-relative, so a prompt with no true match can
  still clear it on a small, fresh brain; an `inferred` memory rarely can.
  Pinned memories are skipped (they load every session); superseded ones
  arrive as their replacement, as in any search.

  The search stays read-only. The hook's one write is `log_prompt`, called after
  selection and before the early return so a prompt that surfaced nothing is
  still a row: it records the affect-stripped prompt and the ids actually
  injected to `query_log` (`tool='hook'`) over its own short write connection
  (`mode=rw`, never creates a file, 0.5s busy timeout), swallowing every
  exception so it cannot cost the turn its injection, and skipping silently on
  a store not yet at migration 015. `recall_sweep.sqlite_uri` builds every
  `file:` URI from the resolved path, percent-encoded - a raw path containing
  `#` or `?` ended the filename early and dropped `mode=`, letting SQLite fall
  back to read-write-create.

  Edge repair lives in `relation_repair.py`, mixed into `RelationManager`:
  `retype_relation` and `reverse_relation` are the two halves of "the pair is
  right, the label or the arrow is not", and both UPDATE the existing row so an
  edge's provenance survives its correction. Split out when the reversal work
  pushed `relations.py` past the 300-line limit; the same pass moved the batch
  parsing and per-edge dispatch out of `handlers/relations.py` into
  `handlers/relation_ops.py`, leaving the handler owning the MCP surface alone.

## Session identity

`access_log` rows carry the id of the MCP session that requested them
(`access_log.context`), which turns a log of *when* into a log of *alongside
what*. `session.current_session_id` reads `inbound.current()` - a ContextVar
gingugu's own middleware sets per message - rather than taking a `Context`
handler argument, so no retrieval handler signature and no published tool
schema changes for a bookkeeping field.

The key names the client's conversation on its transport: one id per process
on stdio (one process per client), and on `gingugu serve` a SHA-256 digest of
the `Mcp-Session-Id` header the SDK minted at `initialize` - a process-level id
there would manufacture co-access between clients that never shared a
conversation, and the digest keeps a live session handle out of the DB. The
session *object* stopped being usable as a key with SDK 2.x, which builds a
fresh `ServerSession` per message. A 2026-07-28 HTTP client is sessionless by
design and gets `NULL`.

Outside a request the value is `NULL`, never a placeholder: "unknown" is true,
where "these belong together" would not be.

`query_log.session_id` carries the same id, so a question joins to the memories
it returned in that session. Rows written by the involuntary-recall hook carry
the hashed agent session (`agent_session.key` of Claude Code's session id; the raw
id is not stored) instead - a different namespace of ids, so hook rows do not join
to `access_log`; `query_acts` looks under both.

**What came of a question is tied to it at write time (migration 022).** Measured
2026-11-02, "the memory the session then acted on" could not be recovered from the
logs: updates and relations carry no session, so another agent's act reads as this
one's, and `result_ids` held only the ranked hits. Now `query_log.extra_ids` keeps
what a recall returned beside them (related extras, capability pointers), and a
fetch by id, an excerpt, an update, a relation (both ends) or a forget writes a
`query_acts` row naming the newest of the same session's last 200 queries that
returned the memory (under the MCP session or the agent session, newest across both), and its rank there (NULL for an extra). That is the label the
paraphrase question set needs, deterministic and with no model judging. The prompt
hook strips Claude Code's `<task-notification>` blocks before it searches or logs
(client and brain): they were 1,218 of 2,481 hook queries. Since 2026-12-17 it strips
`<agent-message>` blocks (a background subagent's report) the same way: 368 of 4,176
hook queries on the 2026-12-15 snapshot.

Note the ceiling this inherits. `access_log` is pruned to a rolling 90-day
window, so co-access is a moving picture. Anything built on it has to keep its
own durable aggregate. `query_log` is the opposite case: it is never pruned,
because nothing summarises it - the rows are the only copy.

## Transactions

Nearly every write here is a single statement that commits itself, which is the
right default: a store call should be durable when it returns. `consolidation`
is the exception - it is `1 + 2N` writes (create, then a `supersedes` edge and a
retirement per original), and a partial application is worse than none. Under
`keep_originals=False` the retirement is a hard delete, so a failure halfway
through the loop destroys memories the surviving record never absorbed. That
hard delete is also the one that needs a `confirm` before it
runs (see the Key Decisions entry on confirmations).

`transactions.atomic()` takes components that share a connection, closes a gate
on each so its internal `commit()` becomes a no-op, and wraps the block in one
`BEGIN IMMEDIATE`. `MemoryStore` and `RelationManager` participate via the
`TransactionParticipant` mixin. The gate reopens on the way out, so ordinary
single-statement writes are untouched.

Two decisions worth keeping:

- **Embeddings stay outside the transaction.** `embedding_sync` is best-effort
  by design - an encode failure logs and moves on - and that must not become a
  reason to roll back real memories. A vector written inside the block would
  also strand an orphan row if the block later aborts. So `_persist_embedding`
  routes through `_after_commit`, which queues the write while the gate is
  closed and drains it once the data is durable. A failure during that drain is
  logged, never raised: the commit already happened, and reporting a committed
  consolidation as failed would be a lie.
- **`atomic()` does not nest.** A nested call raises rather than silently
  degrading the inner block into a no-op. SQLite would need savepoints for real
  nesting, and nothing here needs them yet.

The same pass split `duplicate_scan.py` out of `consolidation.py` - the
read-only suggest half against the write half - to keep both under the
300-line limit.

## Retrieval

- `memory_recall` blends **BM25** (FTS5 lexical) with **semantic** similarity
  (embeddings), combined with recency, confidence, and access frequency. The
  keyword pool drops filler and question words from its FTS query, weights bm25
  columns title 2 / content 1 / about 2, and promotes rows holding every adjacent
  word pair of the query (`phrase_rank.py`, top 200 FTS rows, then cut to the `max(40, limit)` pool).
- `memory_context` is the session-priming entrypoint: top-N by relevance to a
  task hint, plus spreading activation into related memories. Accepts a
  comma-separated namespace list (one call per session, de-duped across
  namespaces) and a `compact` mode (title + excerpt). Context loads refresh
  the dormancy clock but don't count as accesses - `access_count` is a pure
  recall/search usage signal. A given `task_hint` is still recorded in
  `query_log` (`tool='context'`). **Pinned** memories (`memory_update(pinned=True)`)
  load ahead of the ranked set and exempt from it, additive to `limit` and
  capped at 20 per namespace - the tier for rules that must never be missing,
  which is a different question from what ranking answers.
- **`memory_context` serves the resume note by identity, and budgets the payload.**
  `context_resume.find_resumes` picks each loaded namespace's resume note (tags `resume`
  AND `start-here`; the newest live head of its supersedes chain; newest head per
  namespace wins; written by `memory_store(resume=True)`, which adds both tags and the
  `supersedes` edge to the current head, and a `resume`-only note gets a `resume_warning`) and the response carries it in full as `resume: {namespace: memory}`,
  even under `compact`, always present (`{}` when none). Every candidate and served head
  is removed from the ranked `memories` (slots are not refilled). `max_chars` (default
  40,000; `<= 0` is an error) fits the JSON payload: drop `namespace_id`, cap tags at 5,
  then drop ranked memories from the end; pins and `resume` never trim. `truncated` and
  `over_budget` report it. Touch, `query_log` and spreading activation run on the
  memories actually returned. Why: ranking found the resume in the top 3 of 1.8% of 339
  real loads, and Claude Code spills an MCP result over 50,000 chars to a file (0.9% did).
- **Selection order and presentation order are separate decisions** in
  `memory_context`, and neither one re-sorts by composite score. Quotas are
  filled recency-first (so a contended `limit` cannot evict the "where we left
  off" memory); the payload is then emitted by bucket membership - task hits,
  recency, cross-namespace, backfill - with pins ahead of all of it. The
  composite is not comparable across those buckets: only the task bucket
  carries a real search relevance, the others carry a `relevance=0.5`
  placeholder, and pins carry no score at all. Sorting the payload on it sank
  every pin to the bottom.
- **Retrieval returns the newest version of a superseded fact.**
  `supersession.collapse_superseded` replaces a ranked hit that has a live
  `supersedes` superseder with its head (`resolved_from` names what it
  replaced), and `memory_context`'s recency and cross-namespace buckets drop
  superseded rows in SQL. `include_superseded=True` on recall/search keeps the
  raw ranking.
- `memory_search` is the precision path: explicit filters (tags, type, date,
  confidence), sort order, and exact fetch-by-`ids` (requested order,
  deprecated included, `missing` reported) - the companion to
  `memory_stats(review_limit=...)` for review sweeps.
- **Every query is recorded.** `memory_recall` always, `memory_search` when it
  carries a `query` (an `ids` fetch or filter/sort listing is not a question),
  `memory_context` when given a `task_hint`, and the involuntary-recall hook:
  one `query_log` row each, ids in rank order, zero-hit queries included.

## Scoped tokens (the grant fence)

`gingugu serve` accepts the owner token (full access, unchanged) plus scoped
tokens from `gingugu token add NAME --ns gingugu=write,crow=read`. A **grant**
(`grants.py`) maps namespace names to `read` or `write`; `*` matches any.

```
Authorization: Bearer <token>
  → BearerAuthMiddleware (serve.py): owner token → FULL; derived → DerivedTokens
    (in memory; one a scoped token derived is re-checked against its parent's
    current entry and hash on every request, `_parent_still_covers`); scoped → TokenStore (SHA-256 lookup in serve_tokens.json);
    none → 401; sets request.state.grant and request.state.token_kind
  → tool wrapper (handlers/__init__.py, the _HeartbeatMCP proxy):
    fence.request_grant reads the grant off this call's own HTTP request
    (inbound.current(), set per message by inbound.middleware), fence.refusal
    closes whole-brain tools, then
    grants.bind(grant) scopes the call
  (a confirmation resolver, `confirm.py`, runs BEFORE this wrapper, so it
   checks the fence itself via `confirm.fenced` before asking the user)
  → handler → store chokepoints consult grants.current()
```

**Why the fence sits at the store, not in handlers.** A handler-level check sees
the arguments a caller *names*; the leaks are in what a call *reaches*. Id-only
calls (`memory_update`, `memory_forget`, `memory_relate`) name no namespace.
Widening reruns a scoped search across every namespace. Spreading activation
and `include_related` walk edges into other namespaces. Context buckets
aggregate across namespaces. Each of those funnels through the same few store
functions, so the grant is enforced there: `NamespaceManager`
(get/list/get_or_create/resolve_name/update/delete), `search_common.build_filters`
(feeds both the BM25 and semantic pools), `search_listing.fetch_by_ids`,
`MemoryStore` get/create/update/delete, tags and `resolve_claims`,
`record_accesses`/`touch_many`, `RelationManager` (an edge write needs write on
**both** endpoints), the relation repair ops, `cross_namespace_patterns`,
`capability.lane`, tripwire load/list/add/remove, and the global block of
`memory_stats` (scoped: namespace inventory only, no log or credential counts).

**Semantics.** Anything outside a grant reads as *not found*, never
*forbidden*: no existence oracle. An omitted namespace means the grant's own
namespaces for recall/search/stats/context; a tool that needs exactly one
namespace under a grant that cannot read the server's default errors
`namespace is required for this token` without naming the default. Widening stays
inside the grant. A granted but not-yet-existing namespace is created on first
write. stdio without `MEMORY_GRANT`, CLI commands, background passes (dream,
hooks) and the owner token are unfenced. No schema change; no MCP tool
signature changed.

## Remote mode (stdio proxy and derived tokens)

Shipped in 0.21.0 (#99-#103). When
`gingugu remote on` or
`MEMORY_REMOTE_URL` selects a brain, a bare `gingugu` (`server.main`) does not
open the local DB: `proxy.py` relays MCP JSON-RPC between its stdio and
`gingugu serve`, so client configs stay `command: gingugu`.

```
client ⇄ stdio ⇄ proxy ──POST /token/derive (owner or crew scoped token, once + refresh)──▶ serve
                    ├─────Bearer <derived token>  /mcp (streamable HTTP)────▶ serve
                    └─────POST /token/release (the derived token, on stdin EOF / SIGTERM)──▶ serve
```

- **Preflight** (`proxy.preflight`, in `proxy_preflight.py`; config refusals first so they never touch the
  keychain or network): malformed, blank or `*=write` `MEMORY_GRANT`;
  `MEMORY_CREDENTIALS_ENABLED` not false together with a `MEMORY_GRANT` (a
  scoped client never gets the vault); no keychain token (points at
  `gingugu remote login`); brain unreachable (`/healthz`, retried for up to
  `REACH_BUDGET_S` = 15s with 0.5s -> 1s -> 2s backoff, no probe after the
  deadline; refusal reads `unreachable after 15s: <url>`, or the reason from
  `remote_tls.diagnose`: for https the TLS failure, for http on a port that
  speaks TLS the `gingugu remote login https://...` to run). The retry exists
  because an MCP client never retries a server that exits at startup, and a
  brain on WiFi can drop the first packet after idle; the budget stays inside
  Claude Code's 30s connect timeout. Plain http to a non-loopback host warns
  on stderr; to a pinned brain it never gets here (`remote.active()` refuses
  it). Exit 2 on refusal.
- **Local vault** (`proxy_vault.py`): the vault is the machine's keychain plus
  its local DB's `credential_*` tables, which a remote brain cannot serve. With
  credentials on (owner only, per preflight), `server.main` hands the proxy
  `config.db_path`; `LocalVault` registers `handlers/credentials.py` on a private
  `MCPServer` over that DB with `transport="stdio"` (so `into=` writes locally),
  bypassing `_HeartbeatMCP` (the grant is always full here and the local brain is
  not in use). `Link.pump` swaps the brain's `credential_*` entries in
  `tools/list` for the local ones; `read_client` hands every `credential_*`
  `tools/call` to `VaultLink.submit` and never forwards it, so the vault answers
  while the brain is down. `LocalVault.screen` refuses `credential_get` with
  `reveal` (and non-object `arguments`) before the vault sees the call (the handler refuses `reveal` under any non-stdio transport as well; security
  review, 2026-10-04): everything else in the session is relayed, so a steered
  model could otherwise put an inline secret into a brain-bound call; `into`
  cannot. The vault runs as an MCP server over in-memory streams
  (`proxy_vault_link.VaultLink`), handshaken with the client's `initialize`,
  so it sees the client's capabilities and `credential_delete` can ask the user
  through the client where it can show one, and checks the big-delete gate itself
  (`destructive.take`), with `MEMORY_CONFIRM_DESTRUCTIVE=off` on the proxy as its
  opt-out. For the brain's tools the proxy screens a big delete with
  `confirm=true` (`proxy_gate.screen`, from `proxy_session.Link.forward`) before
  relaying it, because the person's approval is recorded on this machine. The
  brain's own dialogs (hard forget, cascade delete, consolidate, import with
  `confirm` omitted) relay through the proxy unchanged, except for a client known
  to show no dialog (Claude Code's VS Code extension): the proxy strips
  `elicitation` from the `initialize` it forwards (`confirm.withhold_dialogs`), so
  the brain and the vault both tell it to ask the user and call again with
  `confirm=true`. A vault that fails to open ends the proxy with a
  `ProxyLost` message. With credentials off, `credential_*` is stripped and
  refused. `memory_stats` is relayed, but its credential summary
  (`global.credentials` or `stats.credentials`) describes the brain's vault, so
  `Link` tracks each `memory_stats` call and `patch_stats` replaces that block
  with `LocalVault.health()` (metadata only, no keychain; stamped by
  `machine.describe` with this machine's `machine` name, plus a `note` at
  `total: 0`, exactly as local mode reports it); an unrecognised reply passes
  through.
- **Derive route** (`serve_derive.py`, `POST /token/derive`): `BearerAuthMiddleware`
  tags each request `token_kind` (owner, derived, scoped); an owner token may
  derive anything, a scoped token only its own grant or narrower (403 when wider),
  named `derived:<its name>` with `parent`/`parent_key` set and no origin, at most
  `SCOPED_LIVE_MAX` 8 live; a derived token gets 403. `DerivedTokens`
  (`derived_tokens.py`) keeps SHA-256 -> (grant, expiry, deriver) in memory: TTL up to 1h,
  at most 256 live, of which tokens with a scoped parent take at most
  `SCOPED_SHARE` 128 (429 past either), nothing on disk, so a server restart drops them all. A renewal's
  `replaces` drops its old token before the caps are checked, but only when the
  deriver hash matches the presented token's (anything else is ignored), so a
  proxy holds one live token (it used to hold two, and a crew mate's fifth
  session hit the 8-token cap with a 429). `POST /token/release` (no body) ends
  the derived token that authenticates it, 204; an owner or scoped token gets
  403 (those are revoked with `gingugu token`). Holding a token already lets you
  use it, so ending it grants nothing new. The owner token
  never goes on `/mcp`. The derived grant's `origin` is stamped from the
  calling owner token's name (`grants.origin_name`); a caller cannot claim one.
- **Grant additions** (`grants.py`): `Grant.home` is the namespace a call that
  names none defaults to, in place of the server's configured one
  (`grants.home()`, read by `NamespaceManager.resolve_name` and
  `handlers/scope.read_scope`); `Grant.derived` marks a minted token, and
  `fence.refusal` closes every `credential_*` to it even when full. The proxy
  asks for the client's `MEMORY_GRANT` (full if unset) and home = the
  client's resolved namespace (`MEMORY_NAMESPACE`, else the `MEMORY_NAMESPACE_PATH`
  basename; may be unset).
- **Resilience** (`proxy.py`, `proxy_session.py`, `proxy_auth.py`): one reader of
  the client for the whole run, routed to the live `Link`. Refresh at half the
  TTL, handing back the old token (`replaces`); the token is reused across reconnects (deriving per attempt would fill the
  live cap); backoff 0.25s doubling to 5s; the client's `initialize` is replayed
  on the new session. A restarted brain has forgotten every derived token and
  MCP session, and refuses both before any tool runs, so those requests are
  safe to send again: a 401 renews the token (once per stale token, and only if
  that token was ever accepted or 10s have passed, so a brain refusing every
  fresh token cannot drain the live cap) and retries that request in place
  (`SessionAuth`); a 404 sends it again, once, on the next link - unless it is
  over 10s old, when it is errored instead (the client may have re-sent it). A
  request whose fate is unknown is failed, never replayed (a `memory_store`
  would write twice). A new request waits up to 5s for a
  reconnecting link, then gets an error. A 429 or 5xx from derive is transient; a 401/403 on derive
  ends the proxy (`ProxyLost`). When `run` ends it hands its token back
  (`SessionTokens.release` -> `proxy_derive.release`, `POST /token/release`, shielded, 2s,
  every error swallowed - an older brain's 404 included), so a closed session holds no slot;
  the derive itself is shielded, so a shutdown cannot strand a token the brain just minted.
  `board watch` releases the same way. `proxy_stdio.serve` (re-exported as `proxy.serve`;
  the body of `serve_stdio`) catches SIGTERM, cancels only `run` so it releases, then hands the
  signal to the handler installed before it (`client_grants.release_on_signal`: withdraw the hook
  grant, then die of it) or, with none, restores `SIG_DFL` and re-raises it: the SDK's stdin reader is a thread blocked on a pipe the
  client never closed, and anyio cannot cancel a thread, so `stdio_server` would never exit.
  It wraps `run` in the SDK's `stdio_server`: it closes the write stream when `run` ends - the SDK's stdout writer
  runs until it does - so client stdin EOF exits 0, and it unwraps `ProxyLost` from the
  transport's task group so `server.main` exits 1 with its message, not a traceback. A request that arrives before the client's
  `initialize` (Claude Code's `server/discover` version probe) is answered
  locally with `-32601` and never relayed: the brain 400s any non-initialize
  request without a session, which would read as a lost link and fail the
  `initialize` behind it.
- **Hooks in remote mode** (board #1 B2, `hook_remote.py` client,
  `serve_hooks.py` server): with a remote brain on, the three hooks never open
  the local DB or load a local encoder. They POST to owner-token routes on
  `gingugu serve` (`build_app(..., ctx=ctx)`; `server.build` returns the MCP app
  and its `ServerContext`): `/hook/recall` (the brain strips harness notices and
  applies the length gate, then embeds, sweeps, selects and
  logs the prompt), `/hook/tripwires` (rules only; matching stays local, cached
  60s per URL + namespace set in a 0600 `hook-sessions/tripwire-rules-*.json`,
  the last copy used while the brain is away), `/hook/trip` (the trip's
  `query_log` row), `/hook/warmup` (the agent file's grant, scoped to the
  client's namespaces) and `/hook/inbox` (board mail: a persona's unread posts,
  read-only, fenced by the names of the client's grant via
  `hook_grant.client_grant`; `null` = unfenced). Per-session suppression stays in this machine's
  `hook-sessions` files and is sent with each request, so the brain holds no
  session state. Route work runs in a worker thread: reads on its own read-only
  connection, the only writes the `query_log` rows, never the MCP handlers'
  `ctx.conn`. No answer means a quiet hook, never the local DB; tripwires alone
  keep using their last fetched rules. The routes trust the namespace list they
  are sent, so the client's grant is applied before it is sent:
  `prompt_hook.namespaces_for` drops what the client's grant
  (`hook_grant.client_grant`) cannot read and fails closed (`[]`, no request)
  on a grant `stdio_grant` rejects or a disagreement. The minion warm-up
  narrows the agent file's spec the same way (`hook_grant.narrow_spec`) before
  it is used or sent to `/hook/warmup`. Every name sent to a `/hook/*` route
  passes `hook_remote_flows._sendable` first (the routes' own name rule), so an
  odd folder name is left out rather than 400ing the whole request.
- **Explorer read API in remote mode** (`serve_ui.py` server, `webui_remote.py`
  client): `gingugu serve` answers `GET /ui/api/*` (`info`, `graph`,
  `memory/<id>`, `search`, `stats`, `events`) for owner tokens only (scoped and
  derived get 403, no token 401), by running `ui_api.dispatch` in a worker thread
  on a read-only connection. `gingugu ui` forwards its own `/api/*` there with
  the keychain owner token in the `Authorization` header only, verifying through
  `remote_tls.verify_for`, never following a redirect; the token never reaches
  the browser or an error body. The route allowlist (`ui_api.known_route`) runs
  before any forward.

## TLS on the brain (secure off the box, zero-setup on it)

Local (stdio) mode has no network hop and never touches a certificate. A
`gingugu serve` bound to loopback stays plain http. A serve bound to anything
else gets TLS by default (`serve_tls.resolve`, `MEMORY_SERVE_TLS=auto`): a
self-signed EC P-256 leaf generated once in `<db-dir>/tls/` (key 0600) and
reused, naming the hostname, `<host>.local`, loopback, a specific bind IP and
`MEMORY_SERVE_TLS_SAN`. `MEMORY_SERVE_TLS_CERT` + `_KEY` bring your own;
`MEMORY_SERVE_TLS=off` opts out; a bad setting refuses to start.

```
remote login ──ssh: cert──▶ forced command ──▶ <db-dir>/tls/serve_cert.pem (public)
             ◀── PEM ──────┘   pinned at <user-data-dir>/remote-tls/<host>_<port>.pem
             ──ssh: mint───▶ machine token ──▶ keychain, under the https URL
proxy / derive / hooks / status ──https, verify = the pin alone──▶ serve
```

- **Trust rides SSH.** The login already authenticates the brain by its SSH
  host key (trust-on-first-use, `StrictHostKeyChecking=accept-new`, so the pin
  is as good as that first connection), so the cert it hands over on that
  channel is the brain's. Nobody
  copies a cert file. An older brain refuses the verb (exit 2): no TLS, http
  kept.
- **Nothing rotates until TLS is settled** (`remote_tls.prepare_login`, from
  the security review): `cert`, then a live `GET /healthz` over https with the
  exact trust clients will use (`probe`), then the pin is written, and only
  then `mint`. The SSH session does not run with the service's environment, so
  `cert` can hand over a cert the brain no longer serves; the probe catches
  that, and a cert that misses the dialled host, with the fix in the message.
  An https login with no cert offered drops a stale pin (a brought cert); an
  http login to a pinned brain is refused.
- **A TLS failure says so.** `proxy_derive.derive` turns a certificate failure
  into `ProxyLost` with `remote_tls.explain`'s fix rather than an endless
  "reconnecting" - except a clock failure (not yet valid, expired), which stays
  transient and retried; preflight's unreachable refusal and `remote status`'s `hint:` line carry
  `diagnose`'s reason. An http URL on a TLS port is named too: `speaks_tls`
  completes an unverified handshake (a ClientHello only, no request, no token)
  and `diagnose` says to log in again over https.
  A corrupt pin raises (never default trust), and the forced command re-encodes
  the cert it prints, so nothing but certificate bytes leaves the brain.
- **The pin is the only trust anchor** (`remote_tls.verify_for`:
  `create_default_context(cadata=pin)`, hostname checking on). A CA:FALSE leaf
  verifies as its own anchor on 3.11 and under 3.13's strict mode, and cannot
  sign anything else. With no pin, https uses the default store, so a brought
  publicly-trusted cert works without one.
- **A pin means TLS.** `remote.active()` and `remote on` refuse http to a
  pinned host:port, so a stale `MEMORY_REMOTE_URL=http://...` fails loudly
  instead of sending the token in the clear.
- **A brought cert is never pinned**: a real cert renews every few months and
  a pin on it would break every client. `cert_pem` offers only the generated
  one, judged from the forced command's own environment; if a generated cert
  is left on disk after the service moved to a brought cert or TLS off, `cert`
  offers it, the login probe fails, nothing rotates, and the message says to
  delete `<db-dir>/tls`. Regenerating the generated cert means `remote login` again.
- Five call sites verify through the pin: `proxy_auth.brain_client`,
  `proxy_derive.derive`, `hook_remote.post`, `remote._reachable`, and
  `promote._session`.

## Warm minions (stdio grant, warm-up, minion fence)

A subagent gets its own fenced brain and arrives already knowing the task.

- **`MEMORY_GRANT`** (`config.grant`, `handlers/fence.stdio_grant`,
  `ServerContext.stdio_grant`): a stdio server started with
  `MEMORY_GRANT="ns=read|write,..."` runs under that grant through the same
  chokepoints as a scoped token - whole-brain tools closed, outside the grant
  reads as not found. Unset is the full grant. Parsed before the database
  opens; a bad spec or `*=write` raises and `main` exits 2, so a typo can never
  fall back to the whole brain.
- **The hooks follow the server's grant** (`client_grants`, `hook_grant`). A
  hook runs in the client's environment, not the MCP server's `env` block, so
  the server publishes what it runs under: `main` writes
  `{"grant": MEMORY_GRANT|null, "role", "created", "chain": [[pid, start], ...]}`
  to `<user_runtime_dir>/gingugu/clients/<pid>.json` (0600, `O_EXCL|O_NOFOLLOW`
  temp + replace, owner-checked) before serving, stdio and proxy alike. A
  hook's client is the lowest common ancestor of hook and server - launchers
  (`uv run`, `sh -c`) sit on one side only, and two sessions under one host
  meet further up - so a hook takes the publications that meet its chain at
  its nearest ancestor, and never above its own client (the nearest ancestor
  with a child off the hook's chain): a meeting at a shared shell or host is
  another session's server. Every link is a `(pid, start time)` pair (start
  rounded to 10ms), so a reused pid never matches, and no process names are
  matched. Live publications
  apply, `role: minion` skipped only beside a non-minion one. The hook's own
  `MEMORY_GRANT` and every publication must agree, or the hook refuses (quiet,
  logged); so does an unreadable or foreign-owned publication, or an
  unreadable process tree. A publication is withdrawn only on a clean
  shutdown - a normal return, or the SIGTERM/SIGINT a client stops its servers
  with (measured: Claude Code left every file behind until `release_on_signal`;
  the handler withdraws, restores the default and re-raises, so the exit is
  unchanged) - and a fenced server that crashed, lost its brain or refused a bad
  grant leaves its file as a fence, and a client with a fence and no live
  server refuses (unfenced dead ones are ignored). Publishing sweeps dead
  files: unfenced at once, a fence once nothing above pid 1 in its chain is
  alive. A young client (nearest ancestor with a child off the hook's chain,
  under 3s old) is waited on for the whole window: measured on Claude Code
  2.1.301, the server was spawned 51ms before SessionStart finished and imports
  for ~300ms. Nothing published at all falls back to the hook's own
  environment. Residuals (two security passes): a fenced server slower than
  3s on its very first start, or one that cannot write its publication (it
  serves fenced and logs; the hook then most likely cannot read the dir
  either); a hook launcher with two children of its own adds the wait; a main
  server that inherited the minion mark, beside a second unfenced server under
  the same client, is skipped; a fence left by a kill (no clean shutdown)
  stays until its tree is gone, binding only its own dead session.
- **Fenced agent files** declare an inline `brain` stdio server with
  `MEMORY_GRANT`, `MEMORY_CREDENTIALS_ENABLED=false` and
  `MEMORY_SERVER_ROLE=minion`, list `mcp__brain` in `tools`, and put
  `mcp__gingugu` in `disallowedTools`: a subagent otherwise inherits the
  parent's full-brain server. Claude Code loads a PROJECT agent file's inline
  server only once the folder is trusted (`~/.claude.json`
  `projects[<dir>].hasTrustDialogAccepted`); untrusted, the minion starts with no
  `brain`, so the warm-up says so and `gingugu harness` warns (`claude_trust`).
- **Warm-up** (`subagent_hook.py`, `SubagentStart` doorway): `SubagentStart`
  has no task prompt, so the `PreToolUse` hook stashes the spawning `Agent`
  call's prompt (`hook-sessions/spawns-<session>.json`, 300s TTL, 0600, only for
  fenced agents) and the
  warm-up takes it as `task_hint`. Ranking is `build_context` on a read-only
  connection under `grants.bind`; compact lines go out as `additionalContext`.
  No grant in the agent file, no warm-up. The agent file's grant is first
  narrowed to what the spawning client's own `MEMORY_GRANT` can read
  (`hook_grant.narrow_spec`, a `*` entry kept); nothing left means no warm-up.
- **Minion fence** (`minion_fence.py`, first thing in `tool_hook.run`): only
  when the payload has `agent_id`. Denies file tools on the data dir (and
  Grep/Glob rooted at or above it), shell
  commands naming the data dir, the database file, the sqlite CLI or the
  gingugu CLI in command position (a speed bump), and the write and
  `credential_*` tools of the inherited `mcp__gingugu__` server (reads open),
  which also covers built-in agents such as Explore, and every `Agent`/`Task`
  call: a minion never spawns a minion (general-purpose carries the Agent tool,
  and a nested minion's findings come back unchecked). Own switch
  `MEMORY_MINION_FENCE=off`, independent of `MEMORY_TRIPWIRES` and of
  `MEMORY_XRAY_TRIPWIRE` (the X-ray edit check's switch). The tripwire
  doorway passes `mcp__gingugu__*` through when `agent_id` is set so the fence
  decides, and passes a main-thread board `post` through for the X20 nudge and the
  five destructive tools for the big-delete gate. A fork (`agent_type: "fork"`) is
  a branch of the main thread, not a cold minion, and the fence lets it through.
- **Threat model:** prevents accidents, not a hostile same-user process. An OS
  sandbox and an audit-trigger undo log were considered and declined.

---

## Key Decisions
- **Codebase X-ray: the client reads the checkout, the brain keeps the graph
  (X1, v0.29.0).** `code_xray` maps a repo's import graph. A brain
  under `gingugu serve` may be another host, so it never reads a path: the
  local stdio server or the proxy (`proxy_xray`, like the vault) runs
  `xray.extract` on this machine and sends a payload of repo-relative names
  and edges. *Content-addressed snapshots*: the fingerprint covers every source
  file's bytes, every manifest an adapter reads and `EXTRACTOR_VERSION`, so two worktrees with
  different edits are two snapshots and nothing needs compare-and-set; every
  query fingerprints first (0.07s on this repo) and extracts + ingests only on
  a miss, so results match the working tree without the agent asking. *Full
  ingest, no deltas*: an unchanged file can resolve differently when another
  file appears, so the graph is always linked whole; only the parsing is cached
  by content (X16), linking is not. *Directed PageRank*, unlike `dream.centrality`: rank flows
  importer -> imported (undirected ranked `server` second). *Implicit edges*
  (parent initializers, and the package in `from pkg import submodule`) count
  for blast radius but not rank; without that an empty `__init__.py` ranked
  first. *Blast radius is never capped* (reverse BFS, paged response). Rank
  orders it but never filters it. Answers say "estimate" and "candidates". Own tables
  (migration 019), never memories; 5 most recently used snapshots kept per
  namespace. *Trust*: the fingerprint is the client's claim and cannot be
  checked; a namespace writer is trusted with its graph as with its memories,
  and an explicit `refresh` replaces a snapshot whose `graph_digest` differs.
  *Coverage is honest*: every source not read is a skip with a reason, and
  only a deliberate one (a symlink) leaves the graph `complete`.
- **Codebase X-ray: one adapter per language (shipped 0.30.0).** `xray/lang/`
  holds an adapter per language family: the file extensions it parses, the
  manifest basename patterns it needs (`pyproject.toml`, `go.mod`, `Cargo.toml`,
  `tsconfig*.json`, `package.json`, `index.html`; none for Terraform), and a parse/link split
  (X16): `parse(rel, data)` is a pure function of a file's bytes and extension
  to a JSON-safe raw, `valid(raw)` checks a cached raw's shape, and
  `link(raws, manifests)` turns raws into files + edges (`extract` = `link` of
  `parse`). The scan reads every source and manifest once,
  under the same symlink / containment / size checks, and an adapter never
  touches the disk. *Python stays on `ast`* (the running interpreter's exact
  grammar); TypeScript/JavaScript, Go and Rust parse with **tree-sitter** from pinned
  grammar wheels, imported lazily so a Python-only repo never loads a parser.
  Rejected: tree-sitter-language-pack (downloads native parsers on first use,
  no documented integrity check), SCIP (needs a working build, i.e. runs the
  repo's toolchain, and reindexes whole), stack-graphs (archived 2025-09).
  *Terraform* (`lang/terraform`, `lang/terraform_parse`; `EXTRACTOR_VERSION` 8 when it arrived, 22 now): one linear
  pass over a `.tf` file's bytes, no dependency, `terraform` never run. A directory is one
  module and one package node `terraform:<dir>` reaching its files (`member`); a `var.`,
  `local.`, `module.`, `data.` or resource reference leans on the file in the same
  directory that declares it (`module`, certain); a `module` block with a local `source`
  points at that directory's package, a registry, git or URL source is external, and a file
  in a directory no local source calls is an entry (a root module). Since 10, a Lambda's `.tf` file leans on the handler `.py` it deploys (`module`, not certain: archive_file, `source_path`, or a zip stem resolved by unique path suffix in `extract._resolve_suffixes`); `.tftest.hcl` files are tests leaning on their module's package (`run`-block module sources are not followed: their relativity is undocumented).
  *Package nodes*: Go imports a directory, and an edge to every file in it
  gave bubbletea 2,992 edges for 116 files and handed a big package one
  share of its importer's rank per file. A package is now a node (`kind:
  package`, named by import path): importer -> package (`module`), package ->
  each non-test file (`member`), a file -> its own package (`package`,
  uncertain and implicit, so blast reaches siblings but rank ignores it), a
  test -> its package. PageRank then divides a package's rank across its
  files with no change to `rank.py`; 227 edges on bubbletea. Blast walks
  through packages (`hidden=`) and never lists one. *Containment*: the
  extractor drops a dangling or repeated edge (counted unresolved) and the
  scan skips a name the brain would refuse (not UTF-8, a backslash), since
  `validate` refuses a payload whole over one. Migration 021 adds
  `xray_files.lang`/`kind` with defaults true for every older row, and a
  payload without them still ingests.
- **Codebase X-ray: tripwire on edit (X2, v0.29.0; blind-only since the X-ray tuning).**
  A blind Edit/Write/MultiEdit - of a source file an X-ray adapter parses that other files
  import, with no X14 read claim and no own write this session - is denied once per file
  per Claude Code session (a compaction clears both claims and the "shown" one, since the
  text they stand for is gone; `xray/shown.py`), in `gingugu hook tool`. *Why blind-only*: the agent that uses
  it re-issued every deny of a file it had just read without reading the reason; the
  import blast was already in front of it from the read neighbourhood. An informed edit
  gets the post-edit note (`xray/edit_note`, PostToolUse `gingugu hook edit`) instead:
  cross-file callers of the definitions touched (any language X-ray parses) and their nearest tests, plus, after an
  Edit/MultiEdit of any file, who still reads a key it removed (`xray/literals`: `git grep`
  text matches, not import edges; board d5639dd5). The deny text
  below was later changed to lead with direct importers (`is imported directly by D;
  a change reaches N`, `Direct importers by rank` (top 5), `Nearest tests` (top 5:
  `test_*` files, one named for the file first, then hops) and an "import-based
  estimate" caveat); the re-issued edit passes. As first built, the reason listed the
  top 5 transitive dependents with hop counts and up to 5 candidate tests.
  *Deny, not inform-after*, for the reason memory tripwires deny: a
  `PreToolUse` `additionalContext` lands next to the tool result, after the
  edit. *Local, no brain round trip*: the hook builds the graph itself from the
  git checkout with the same extractor as `code_xray` and caches it per repo by
  content fingerprint, so it works the same with a remote brain. Measured on
  this repo (356 `.py` files): 1.46s for the whole hook process on the first
  edit with a graph rebuild, 0.5s cached (X16 later made the rebuild after an
  edit incremental; numbers under that entry). State lives beside the DB in
  `hook-sessions/`: `xray-graph-<sha16(root)>.json` (cache),
  `xray-parse-<sha16(root)>.json` (X16 per-file parse cache),
  `xray-symbols-<sha16(root)>.json` (X17 symbol graph, written by the same build),
  `xray-read-<session>/` (read by the deny: a file shown on Read or written this
  session is not blind), `xray-edit-<session>/` (the post-edit note, once per
  definition) and `xray-shown-<session>/` (one claim file per shown file, created atomically
  with `O_EXCL` so parallel hooks cannot lose a record); owner-only 0600,
  swept after 7 days untouched (the parse cache too). *Silent by construction*: a file
  already read or written this session (since its last compaction), a file nothing imports, a new file, a file no adapter parses, a path outside a git repo, a
  missing session id or any failure passes; it denies only once its "shown"
  state is saved, so a failed write can never block an edit forever. File
  names with control characters are quoted in the deny text. Own switch
  `MEMORY_XRAY_TRIPWIRE` (default on), independent of `MEMORY_TRIPWIRES` and
  `MEMORY_MINION_FENCE`. Order in `tool_hook.run`: minion fence, checkout
  guard, X-ray, memory tripwires; when a memory tripwire and the X-ray both fire on one call they
  share one deny (tripwire reason, blank line, X-ray reason). X-ray denies are
  not logged to `query_log`.
- **Checkout guard (shipped 0.33.0).** `checkout_guard.py`, called from
  `tool_hook.run` right after the minion fence: a Bash git command that would
  move or empty the PRIMARY checkout (`switch`; `checkout` unless paths follow `--`;
  `rebase` other than `--abort`/`--quit`; `reset --hard`/`--merge`/`--keep`;
  `stash` other than `list`/`show`) is denied every time, never once per
  session, with a pointer to `EnterWorktree` or `git worktree add
  .claude/worktrees/<name>`. Primary = `git rev-parse --git-dir` equals
  `--git-common-dir`, asked of the directory the git call runs in (payload
  `cwd`, moved by a preceding `cd` segment or `git -C`, with `~` and `$VAR`
  expanded; one `rev-parse` per distinct directory). Shallow parse: heredoc
  bodies dropped, then one quote-aware `shlex` pass split on `; & | newline`,
  so prose in a commit message or PR body is never read as a command; only a
  segment whose first word after `env`/`command`/`VAR=value` is `git` counts
  (`sudo`, `bash -c`, subshells are not followed - it stops habits, it is not
  a sandbox). `GINGUGU_PRIMARY_OK=1` as a prefix passes one
  command; `MEMORY_CHECKOUT_GUARD=off` disables it. Any failure passes. Lives in
  the package, so every repo already wired to `gingugu hook tool` gets it with
  an upgrade; `init` also git-ignores `.claude/worktrees/` and the managed
  protocol block carries a "Concurrent sessions" rule.
- **Codebase X-ray: map on arrival (X14, shipped 0.32.0).** A non-blocking
  `PostToolUse` hook (`gingugu hook read`, `post_tool_hook` + `xray/read_hook`)
  puts the shape of the code in front of the agent while it reads: the first
  Read/Grep/Glob of a repo in a session adds a repo map, and each source file
  Read adds its importers, imports, rank and nearest tests, once per file.
  *Inform, not deny*: PostToolUse `additionalContext` lands next to the result,
  which is the right place for orientation (X2 still denies, because an edit
  must be stopped before it runs). Claims are its own
  (`xray-map-<session>/` per repo, `xray-read-<session>/` per file); since the X-ray
  tuning the edit deny reads `xray-read-*`, so a file whose neighbourhood was shown
  is not denied (the edit is not blind), while an edit never silences a read. `xray/hook_common` holds what
  both hooks share: owner-only state writes, the sweep, path quoting, and one
  per-repo graph cache (now also carrying language and entry points) and, since
  X16, the per-file parse cache its graph build reads. Output is
  capped under 9000 characters (the harness cap is 10,000). Own switch
  `MEMORY_XRAY_MAP` (default on). Wired by `gingugu init` with a 15s timeout and
  matcher `Read|Grep|Glob`; it coexists with the harness's own PostToolUse logger.
- **Codebase X-ray: writes from any tool (X15, released in 0.37.0).** The edit tripwire cannot
  see a `sed -i`, a codegen script or a `git checkout`, so a `Bash` call gets its own
  X-ray. *Snapshot, then diff*: `gingugu hook tool` (the existing
  `pre_tool_tripwire.py` doorway already passes Bash) calls `xray/bash_hook.before`,
  which records the dirty set (`git status --porcelain=v1 -z --untracked-files=all`,
  sha256 of each dirty file <= 64 KiB, `size:mtime_ns` above) of up to 8 candidate
  checkouts into an owner-only snapshot keyed by session + `tool_use_id`; it never
  denies and prints nothing. Candidates: the command's cwd repo, every repo the
  session touched (the read, edit and bash hooks record them in owner-only per-session
  files, `xray-repos-<session>/`, one file per repo because hooks run in parallel),
  and the checkout of any existing path token in the command. A repo with more than
  500 dirty paths is skipped; the whole snapshot has a 4s budget. After the call,
  `gingugu hook bash` (`xray/bash_hook.after`) diffs and adds `additionalContext`: per
  changed source file its direct importers, reach and nearest tests, for a deleted file its old
  importers from the graph cached before the command (`hook_common.cached_graph`); at
  most 5 files in full, the rest counted, <= 8800 chars. *Inform, not deny* (the write
  already happened), and it shares the edit tripwire's `xray-shown` claim both ways, so
  a file is reported once per session whichever way it changed. A NEW doorway,
  `.claude/hooks/post_bash_xray.py` (matcher `Bash`), because `gingugu init` skips an
  existing entry, so a changed matcher on `post_tool_xray.py` would never reach an
  already-initialised repo; a plain `gingugu init` adds it. Switch: `MEMORY_XRAY_TRIPWIRE`
  turns both off. Limit: a repo the session never touched, reached only by a `cd` hidden
  inside a script, is not watched.
- **Codebase X-ray: incremental refresh (X16, released in 0.38.0, #164).**
  Parsing is about 80% of a graph build and depends on nothing but a file's bytes and
  extension, so the hooks' local build caches it. Each adapter is split into `parse`
  (pure, JSON-safe), `valid` and `link` (resolution, tests, entry points, packages,
  the parse-error list: path- and repo-dependent, always rerun); the Python adapter's
  AST walk became `resolve_walk` (import records) applied by `resolve.resolve_records`.
  `xray/parse_cache.py` keeps one file per repo, `xray-parse-<sha16(root)>.json` beside
  the graph cache, `{header, raws: {adapter: {"<ext>:<sha256>": raw}}}`, passed by
  `hook_common.graph()` to `extract.extract(path, parse_cache=...)`. *The cache is never
  trusted*: any header difference (cache format, gingugu version, Python major.minor,
  extractor version, tree-sitter parser versions) empties it, any load problem reads as
  empty, every cached entry is re-validated and a bad one re-parsed, a cached record
  with an unhashable field is re-parsed rather than raised, and the key uses the adapter
  extension the name ends with so a file named just `.tsx` keeps its grammar. It is
  pruned to the live sources on every save, written owner-only 0600 by temp file +
  rename, skipped past 64 MB and on any write failure. *Linking is not cached*: an
  unchanged file can resolve differently when another file appears, so a miss
  re-links the whole repo; the payload, fingerprint, brain store and ranking are
  unchanged and there is no migration, no tool change and no new switch. The edit
  tripwire, map on arrival, bash hook, X-ray brief and board brief all reach it through
  `hook_common.graph()`; `handlers/xray.py` (`code_xray`) and `proxy_xray` do not use it.
  Measured through `hook_common.graph` on one Mac: django (3,050 files) cold 4.3s,
  unchanged 0.37s, one edit 0.82s (a full 4.3s before); vite (1,639 TS/JS files) cold
  1.0s, one edit 0.48s; a cold build costs the same as before (4.05s vs 4.03s on django);
  django's parse cache is 1.1 MB. *Dropped from the roadmap: refresh in the nightly dream
  pass.* The dream runs on the brain, which may be a remote server, and the brain cannot
  read a client's checkout (X1: parsing is client-side). Refresh after writes stays lazy:
  the next hook call pays only for what changed.
- **Codebase X-ray: scar tissue (X3, released in 0.41.0, #168).**
  A file's X-ray also names what it has cost before: the first Read of a source file
  (X14 neighbourhood, `PostToolUse`) and the deny of a blind edit (X2, `PreToolUse`)
  append `Scar tissue: N memories name this file:` and the top 3 as
  `- <type> <date>: <title> [<id>]`, then `(+K more; memory_search ids=<id> reads one
  in full)`. A leaf file with no importers has no neighbourhood but still gets its scar
  lines under a `GINGUGU X-RAY: <path>.` header; an informed edit adds nothing, because
  its scars came with the read. *Derived at read time, never stored*: no migration, no
  table, schema unchanged. *The brain cannot see a checkout and the client cannot
  search*, so the work splits on that line. Brain: `xray/scar_query.scars(conn,
  namespace, basename)` runs an FTS5 phrase match on the basename in ONE project
  namespace, limited to bug, decision, architecture, fact and pattern (workflow,
  context, preference carry no file history), non-deprecated, newest first, at most 200
  hits, and keeps a hit only if one of its path-like tokens (`path_tokens`) ends in the
  basename (`valid_basename` gates the input); it returns id, type, title (<= 200
  chars), created_at and paths (<= 64 tokens). Remote: owner-only `POST /hook/scars`
  `{namespace, basename}` -> `{scars: [...]}` in `serve_hooks`, called by
  `hook_remote_flows.remote_scars` with a 3s timeout (`SCARS_TIMEOUT_S`); any failure
  is no scars, never a local fallback. Client: `xray/scars.py` asks `xray/host` for the hits (gingugu's `xray_host.scar_hits` checks the grant, then asks the remote brain or the local DB) and resolves each hit's path
  tokens against the checkout's source files, by the full path or a `/`-bounded suffix
  only one file has; a name two files share is never guessed, so a count is a lower
  bound. Score = type weight (bug 3, decision/architecture 2, fact/pattern 1; doubled when the memory's title names the file) divided by
  the number of repo source files the memory names (a memory about ten files says
  little about each), newest first on a tie. *Only the repo's own project namespace is
  read, never `crow`* (a file name in crow is usually another repo's file); in a git
  worktree the namespace is the MAIN checkout's folder name (`project_name`,
  read from the worktree's `.git` file). `__init__.py` is skipped. `xray_host.scar_hits` honours the client grant, so a
  fenced client with no read on the namespace gets nothing, and it never raises. Switch
  `MEMORY_XRAY_SCARS` (default on). Measured on a 760-memory brain: `edit_hook.py` 2
  scars, `database.py` 17, `storage.py` 31, `search.py` 15 FTS hits and 0 scars (the
  bare name is shared by two files). A remote brain needs the release that has
  `/hook/scars`; an older one answers 404, which reads as no scars.
- **Codebase X-ray: the brief (X19, shipped 0.34.0).** An agent that fires neither
  hook (Codex reading via a shell, editing via `apply_patch`) still gets the map
  when handed it: `code_xray` `action: "brief"` / `gingugu xray brief` (`xray/brief`,
  `xray/cli`) lists the changed files (git range, named files, or the working tree
  against HEAD with untracked files) by rank with importer counts, plus the
  combined blast of the changed source and a repo top-5, as data and as a compact
  `text` (<= 8800 chars). *Local only*: it reads the checkout and the hook graph
  cache (`hook-sessions/`), stores nothing and never asks the brain, so
  `gingugu serve` refuses it (it cannot read the caller's checkout) and the proxy
  claims it and answers it locally. A range is checked before git sees it (no
  option, whitespace or control characters).
- **Codebase X-ray: dead-code candidates, importers and summary mode (X-ray self-test, released in 0.65.0).**
  `code_xray` `unused` (`xray/unused_tool.py`, `unused_refs.py`; local only, shared by the stdio
  handler, the proxy and `gingugu xray unused`) takes the hook symbol cache, keeps every definition
  outside test files that has no non-test caller (a self call and test callers do not count; dunder
  names, entry-point handlers, decorated definitions (counted), default-argument lambdas, TS
  constructors, framework conventions such as Django management commands, generated files and
  `versioned_docs` snapshots are skipped; a `test_*.py` module that production code imports counts
  as production), then counts each remaining short name's word-bounded text occurrences in one pass
  over the code (`git ls-files -z` is the only git call and each tracked code file - every adapter's
  extensions, templates, and the entry-point targets in `pyproject.toml` / `setup.cfg` - is read
  once; a symlink, binary or file over 8 MB is skipped, and past 1 GiB read or 30 s the pass ends
  early; results minus the definitions' own occurrences; a name then not seen in code beyond its
  definitions is `unchecked`: never labelled, counted in `totals.unchecked`, and the answer says
  `complete: false`)
  and labels the rest: a name still in code is `referenced_by_name` (counted, not listed); no code
  mention is `maybe external` when the method's class escapes into external code (the row carries
  `escapes_at`); else a test caller or test mention is `tests only` (a comment or docstring hit in a
  Python test does not count, nor does a test text hit on a name shared by several definitions);
  else `maybe external` for a public method, a decorated TS method, or a Python class with a library
  base (by short name, a lower bound; typing, enum and exception bases do not count); else `dead`,
  as is a public TS method in a `"private": true` package whose class has only in-repo bases.
  Rows carry `text_refs` `{code, tests}` and `test_callers`, sort by label then
  path and line, and page by `limit` (cap 200) and `offset`; text <= 8800 chars. Source is read through
  `dep_usage`'s capped no-symlink reader. `importers` is `store.importers(conn, snapshot_id, files, limit=, offset=)` (each list paged,
  totals whole, at most 200 files):
  per known file its direct importers and imports (`path`, `kind`, `certain`) with totals, implicit
  edges and edges out of a package node left out, as in `overview`'s `imported_by`; names the snapshot
  does not hold are `unknown`. Being snapshot-backed it needs no disk, so it takes a `fingerprint`,
  and the proxy fingerprints locally and asks the brain as for `blast`. `store.overview` adds
  `test_only` (reachable from a test, from no entry point, not a test or a package; paged like the
  rest) and `test_only_total`, null when `rank.unreachable` cannot say. `xray/summary.shrink` backs
  `summary=True` on every action: top-level scalars plus `totals`, `text`, `caveat`, `freshness`
  and `snapshot`, an answer with `ok` not true returned as is; the handler applies it after the
  action and the proxy to calls it answers itself. The tool description moved to
  `handlers/xray_doc.py`. No migration, no brain change beyond the handler's two parameters.
- **Codebase X-ray: the symbol graph (X17, Python released in 0.39.0; TS/JS and Go released in 0.49.0; Rust with `gingugu-xray` 0.2.0, `lang/rust_symbols*`).** Files and
  imports say what a change *could* reach; definitions and calls say what it does.
  Each adapter's parse also yields per-file records (Python `xray/symbols_walk`, TS/JS
  `lang/ts_symbols_walk`, Go `lang/go_symbols_walk`; content-only, so they ride the
  X16 parse cache as `"sym"`; extractor version 7 when it arrived, 22 now), and each adapter's linker
  (`xray/symbols`, `lang/ts_symbols`, `lang/go_symbols`) resolves them through its own
  module index, `symbols.merge` joining the shares in `extract.py`. *A lower bound by
  construction*: a call resolves only through a definition in scope, an import
  binding, a class named in scope (constructor, annotation, `with`), `self`/`cls`, a method inherited
  from a base class or a typed field (Python; `xray/symbols_mro.py`: each base is resolved in
  the file that declares the class, depth-first, left to right, each class once, at most
  `MAX_MRO` = 16, so an override wins and a cycle ends; the walk records `bases` and
  field types and member calls in `symbols_member.py`: `x.f.m()` is call form `f`, `self.f.m()`
  form `t`, the field type from a class-body annotation or `self.f = T()`);
  everything else is counted unresolved, never guessed, so file blast stays the
  upper bound. Interfaces the repo declares (`symbols_dispatch` for Python ABC / Protocol,
  `lang/ts_dispatch`, `lang/go_dispatch`) and functions used as values (`symbols_flow`,
  `ts_flow`, `go_flow`) are followed, apart from call edges; a library's interface and a value
  the walk cannot type stay unresolved. TS/JS also follows barrels (`export {x} from`, `export *`) up to 8 hops
  (`lang/ts_exports`, memoised); a Go package (directory) is one name scope across its
  files and methods are `Type.Method`. *Client-side only*: one build writes the graph cache and
  `xray-symbols-<sha16(root)>.json`; `Extraction.payload` is unchanged and the brain
  never sees symbols - brain tables are owed as X21 (a migration, decided when X7/X9
  needs them; deferred so no schema ships before a consumer). Surfaces: the edit
  tripwire's `Edit lands in` lines (`xray/edit_symbols`, gating unchanged), the read
  neighbourhood's `Most called` line (any language, also for a file with no import
  neighbourhood), the after-edit callers line, and `code_xray` `callers` (`xray/callers_tool`,
  refused by `gingugu serve`, answered locally by the proxy). The hooks hash the
  checkout once and pass the fingerprint to both caches.
- **Codebase X-ray: history and blind spots (X4 + X6, released in 0.42.0,
  #170).** The import graph says what leans on what; git history says what
  moves together. `xray/history` reads the last 1,000 non-merge commits (`git log
  --no-merges -M --name-status -z`, signature/format/rename options pinned so the
  repo's config cannot reshape the output, 10s timeout), newest first, following
  renames onto today's names, and keeps per-file churn, per-file *author counts*
  (identities never leave the parser) and co-changed pairs, cached owner-only by HEAD
  (`xray-history-<sha16(root)>.json`). A log that fails (the timeout) is remembered for
  that HEAD, and the read hook does not rerun it until HEAD moves - one slow history
  costs one timeout, not one per file read; the tool always retries. Paths decode as
  `scan` decodes `ls-files` (`errors="replace"`), so history and graph paths match. `xray/hotspots` is pure: hotspots = churn x rank
  x authors (products only, so no factor needs scaling); coupling = code-maat's logical
  coupling with its *published defaults* (>= 5 revisions each, >= 5 shared, degree =
  shared / average revisions >= 30%, changesets > 30 files left out; over every tracked
  file when `tracked` is given), `hidden` when neither file imports the other; `others` =
  tracked files outside the graph (YAML, HCL) by churn x authors, apart from the import-ranked
  hotspots; blind spots = imported source no test imports and
  none is named for (the `nearest_tests` naming rule - measured on httpx, a
  direct-import-only rule marked 20 of 23 files untested because its tests import the
  package; with naming, 8), ordered by rank over authors, fewest commits on a tie.
  *Local only*, like `brief`: `code_xray` `history`/`blindspots` (`xray/history_tool`)
  are refused by `gingugu serve` and answered by the proxy; the read neighbourhood adds
  `Changes with (no import):` (`MEMORY_XRAY_HISTORY`). No migration. *Drift* (per-commit
  X-ray diffs) came later as its own action: see "drift across commits (X4, slice 1)",
  which reads past trees from git objects.
- **Codebase X-ray: the docs map (X22, released in 0.45.0).** A runbook names the
  scripts and configs it describes, so a change to one should name the runbooks to
  re-read. `xray/docs_map` builds a reverse index from a repo file to the docs that
  cite it (`.md .mdx .markdown .rst .txt .adoc`): a citation is a path mention resolved
  to exactly one repo file with X3's matcher (`scar_query._TOKEN` + `scars._resolve`,
  `xray/docs_cites`); an ambiguous name cites nothing and a doc never cites itself.
  It also reads sibling checkouts - checkouts directly under the `MEMORY_XRAY_REPOS`
  roots (or the default home folders), then those one level inside a non-checkout group
  folder (`<root>/<group>/<repo>`; same cap), tracked docs only; one with this repo's own
  identity (a worktree or second clone) is skipped. A bare path in a sibling's doc
  means the sibling's own file, so a sibling doc counts only repo-qualified paths
  (`<name>/path`, `<owner>/<name>/path`), GitHub blob/tree/raw links to this repo's origin, and prose placing a path in it ("lives in owner/name, as path", X23's prose reader; the cache carries `MATCH_VERSION`). Caps: 5000
  docs, 256 KiB per doc, 64 siblings, 1000 tokens per doc (path tokens and GitHub links each), and a 3s budget for siblings per read (past it a sibling keeps its cached entry or is skipped). A doc name that is absolute, has `..`, is a symlink or resolves outside the checkout is never read; a sibling with an invalid identity is skipped; a cache over 16 MiB is ignored. The cache
  (`xray-docs-<digest>.json`, owner-only, untrusted on read) re-reads a local doc only
  when its size or mtime changes and a sibling only when its HEAD moves. *Local only*,
  like `history`: `code_xray` `docs` (`xray/docs_tool`) is refused by `gingugu serve`
  and answered by the proxy; the X-ray brief gains `Docs citing the changed files:` and
  `Docs still citing a deleted or renamed file:` (`MEMORY_XRAY_DOCS`, default on; a docs
  failure never costs the brief). Docs-map hook surfaces: `xray/docs_hook.py` keeps a per-repo
  summary `xray-docs-in-<digest>.json` (the way `links/inbound.py` does for X23), refreshed
  by the read hook's map on arrival when older than 10 minutes (1s sibling budget); the
  read hook, edit note and Bash X-ray read only it (`Docs cite it:` / `Docs still cite
  it:`), once per file per session (`xray-docs-edit` claim shared by edit note and Bash).
  No migration, no brain change.
- **Codebase X-ray: env vars as edges (X7a, released in 0.49.0).** Nothing imports an
  environment variable, so a reader and the config that sets it never meet in the graph.
  `xray/env_scan.scan_text(rel, text)` is pure: literal upper-snake names
  (`[A-Z][A-Z0-9_]{1,63}`) in known read forms (Python, TS/JS, Go, Rust, shell `${X:-}`; the
  Python/TS/JS/Go call forms scan the whole text, so a call wrapped across lines counts, at
  the name's line; env cache version 3: a Python file also goes through `xray/env_py.scan`, one
  `ast` pass that reads a module-level `NAME = "LITERAL"` used as the key of `environ.get`,
  `getenv` or `environ[...]` and a same-file wrapper - any `def` whose body uses one of its
  parameters as such a key, so `wrapper("X")` or `self.wrapper(x="X")` is a read of X, followed
  for at most 8 wrapper-of-wrapper hops, a call on any other object never counted) and set
  forms (Python `os.environ[..] =`/`setdefault`/`monkeypatch.setenv`, shell `export`,
  Dockerfile `ENV`/`ARG`, YAML `env`/`environment` blocks, Terraform blocks under any env-named key
  (`environment_variables`, an env `locals` map, through `merge(`) via `env_hcl`, example templates). Real dotenv
  files are excluded by name before any open. `xray/env_map.read` delegates to
  `xray/file_facts.read` (the plumbing it shares with X7c's table map: `git ls-files`,
  20000 files, per-file cache by size + mtime, owner-only, untrusted on read), with its own
  caps (256 KiB per file, 200 names per file) and cache `xray-env-<digest>.json`. Names and lines
  only. `env_tool` is `code_xray` `env` (local only, like `docs`); `env_hook` adds the read
  hook's `Env:` line and the edit note's unset-read line, on a 1s scan budget that writes
  what it reached (so the cache converges) and stays silent while `EnvMap.complete` is
  False. A file past either cap is `unread` (`EnvMap.unread`); while any is, nothing is
  called set or read nowhere (`not set in any file read`, and the edit note is silent).
  `env_tool` counts a name whose every read and set is in a test file in `totals.tests_only` and
  does not list it. Switch `MEMORY_XRAY_ENV`. No migration.
- **Codebase X-ray: DB tables as edges (X7c, released in 0.49.0).** Nothing imports a table, so
  the code that queries it and the migration that creates it never meet in the graph.
  `xray/table_scan.scan_text(rel, text)` is pure: `(defines, drops, uses)` as (name, line),
  lowercased, one per name per line. Defines: `CREATE [TEMP] [VIRTUAL] TABLE|VIEW`,
  `ALTER TABLE a RENAME TO b` (b defined, a dropped), SQLAlchemy `__tablename__` and
  `Table("x", ...)`, Alembic `op.create_table`; drops: `DROP TABLE`, `op.drop_table`;
  uses: `FROM`/`JOIN`/`INTO`/`UPDATE`/`ALTER TABLE` plus a name, `ON x` only on a `CREATE
  INDEX`/`CREATE TRIGGER` line. In code keywords must be UPPERCASE; a `.sql` file is read
  in any case. A name must end where an identifier ends; SQL words, one-letter names and
  engine builtins are skipped. `xray/table_map.read` scans via `xray/file_facts` (git
  listing, size + mtime cache `xray-tables-<digest>.json`, owner-only, untrusted on load,
  `>=` deadline, `complete`, writes what it reached; `env_map` runs on the same plumbing);
  256 KiB per file, 200 names per list; a file past either cap is `unread`
  (`TableMap.unread`) and, while any is, nothing is called "defined nowhere"; the cache
  key carries `table_scan.SCAN_VERSION` (3: a Python comment, found with `tokenize`, and a JS/Go/Rust
  `//`, `/*` or `*` line are blanked before the scan, so SQL in a comment is no use).
  `dropped(m, name)` ignores drops in a file that
  defines the table again and in test files. `table_tool` is `code_xray` `tables` (local
  only, like `env`); `table_hook` adds the read hook's `Tables:` line and the edit note's
  lines (a table defined nowhere here, only when the repo defines at least one; a
  definition other files use; a drop other files still use), on a 1s scan budget, silent
  while the map is incomplete. `table_tool` flags a table with a definition and no use at all `used
  nowhere here`, one whose every use is in a defining file `used only where defined`
  (`totals.used_only_where_defined`), and counts `tests only` tables without listing them.
  Switch `MEMORY_XRAY_TABLES`. No migration.
- **Codebase X-ray: dependency X-ray (X8a, released in 0.61.0; X8b lockfile depth, released in 0.62.0; X8c compromise reach and X8d hooks, released in 0.63.0).** Third-party packages never
  appear in the import graph, so which ones the code leans on, and whether the manifests
  agree, was unanswered. `xray/dep_manifests.py` parses declarations (pyproject
  `[project.dependencies]`, optional-dependencies and dependency-groups;
  `requirements*.txt`; `package.json` deps, dev, peer and optional; `Cargo.toml`; `go.mod`, `// indirect`
  kept apart), a malformed manifest declares nothing and never raises. `xray/dep_imports.py`
  reads each source file's imports. `xray/dep_scan.py` is pure: `import_package` names the
  package an import belongs to (None for the standard library, builtins and relative
  imports) and `match` joins it to a declaration across PEP 503 spelling, an alias table
  (`PIL` -> Pillow, `yaml` -> PyYAML) and Go module-path prefixes; a sibling or same-folder
  script is not a package. `xray/dep_tool.py` is `code_xray` `deps` (local only, like `env`
  and `tables`): it reads the manifests and lockfiles fresh (`dep_facts._read`) and each
  source file's imports from the X8d per-file cache (`dep_map`, 1 MB per file), flags "not declared", "dev dependency, imported by source" and "declared,
  imported nowhere" (a Go `// indirect` module is never "imported nowhere"), and sorts
  one-sided rows first, then by source importers. Any manifest in the repo counts for its
  ecosystem, not only the nearest. `[build-system].requires` are declared with `build=True`: never
  one-sided. `xray/dep_usage.py` runs for every row flagged "declared, imported nowhere" and
  returns `{how, path, line}` as `used_as` (the flag is dropped) for `config` (a `[tool.<name>]`
  table, a tracked `<name>.config.*` or `.<name>rc*` file, or a `*.config.<js|ts...>` file quoting
  the name), `plugin` (`pytest-*` while `pytest` is declared), `cli` (a `package.json` script runs
  it, by name or its bin), `types` (`@types/x` while `x` is declared or imported) or `css` (a
  stylesheet `@import`s, `@plugin`s or `@use`s it); one `git ls-files`, files capped at
  `MAX_FILE_BYTES`, and a failure leaves the plain flag. X8b: `xray/dep_locks.py` reads `uv.lock`,
  `package-lock.json` (v2/v3), `pnpm-lock.yaml` (v6/v9, hand-written, no YAML dependency)
  and `go.sum` (versions only, no graph) into an `Index` (versions, closure, depth);
  `xray/dep_render.py` holds the text rendering, moved out of `dep_tool.py`. Rows gain
  `versions`, `transitive`, `via` and `depth`, totals gain `locked` and `lockfiles`. An
  undeclared import the lock provides keeps its "not declared" flag (it breaks when the
  package bringing it in drops it). A lockfile has its own 16 MB cap (`MAX_LOCK_BYTES`),
  apart from the 1 MB source cap. Build-tool configs (`vite.config.*` and kin) no longer
  count as source importers and a requirements file is dev only by a whole word after
  `requirements`. X8c: `deps` with `symbol=<package>` is compromise reach, file-granular
  because the symbol graph records no call into a package. `xray/dep_reach.py` (pure: name
  parsing with an optional `python:`/`npm:`/`go:`/`rust:` prefix, resolution, carriers from the lock
  `Index`, the entry walk with `surface.reach` hop rules, `exposed_entries`),
  `dep_reach_hand.py` (sinks, env reads, table uses inside the importer files),
  `dep_reach_render.py` (text) and `dep_reach_tool.py` (assembly). Plain rows gain
  `exposed_entries`, null when the symbol graph cannot build. Graph position, not a bound:
  import-time code has the whole process. X8d: `xray/dep_map.py` caches each file's raw
  import packages in the per-file fact cache (`xray-deps`), local-module filtering after
  load, so `deps` re-scans only changed files; `xray/dep_facts.py` holds the helpers moved
  out of `dep_tool.py` (breaking a `read_hook` -> `dep_hook` -> `dep_tool` -> `brief` cycle);
  `xray/dep_hook.py` (the read line and code-edit lines) and `xray/dep_manifest_hook.py`
  (manifest edits: before text by undoing the edit or `git show HEAD:`) join the read hook
  and the edit note. Switch `MEMORY_XRAY_DEPS`. No
  migration, no brain change.
- **Codebase X-ray: the attack-surface map (X7d, released in 0.49.0).** The symbol graph says what
  calls what; this says which of it is reachable from outside and what it can do there. Two
  closed catalogues in `xray/surface_catalog.py`, per language (`python`, `typescript` for
  TS and JS, `go`, `rust`; since `gingugu-xray` 0.2.0 a call that leaves the repo is followed into the
  installed dependency or the one sibling checkout that is it, three packages deep, its sinks marked
  `beyond`, switched by `MEMORY_XRAY_BEYOND`): *sinks* by dotted name into the categories `exec`, `eval`, `deserialize`,
  `sql`, `fs`, `secret`, `net`, `db` (the order the map is read in), and *entries* by the
  decorator or registrar as written (kinds `http`, `mcp`, `cli`, `task`, `main`; `lambda` is the exception, matched by signature). Python:
  `tool`/`resource`/`prompt`, the HTTP verbs, `route`, `api_route`, `websocket`,
  `command`/`group`/`callback`, `task`/`shared_task`, the registrars `add_url_rule`,
  `add_api_route`, `add_route`, `Route`, `path`, `re_path`, `add_resource`, a DRF router's
  `register` (neither ever as a decorator: `PY_CALL_ONLY`), `add_tool` and argparse
  `set_defaults`, `if __name__ == "__main__"` blocks, a module-level function taking `(event, context)`
  (`surface_lambda_py`: any `def` or `async def` with exactly two plain positional parameters, the first named `event`, `evt` or `_event`, the second `context`, `ctx`, `_context`, `_ctx` or `_`, no defaults, `*args`, keyword-only or `**kwargs`; matched by signature, not name or decorator; kind `lambda`, label `aws.lambda`), and the `[project.scripts]` /
  `gui-scripts` / entry-point functions the Python adapter names. TS/JS: a verb on a receiver
  named `app`, `router`, `server`, `fastify` or `hono`, MCP `server.tool` and
  `registerTool`/`registerResource`/`registerPrompt`, NestJS `@Get` and kin, a Next.js
  `route.ts`'s exported method functions (`NEXT_VERBS`). Go: `main`, and
  `HandleFunc`, `Handle` and the router verbs on any receiver. Each language's content-only
  walk adds three records beside its symbols (`xray/surface_records.py`, shape-checked on load):
  `entries` (`surface_walk_py`, `lang/ts_surface_walk`, `lang/go_surface_walk`) and `sql`, a
  query method handed a string built at runtime from a part not known safe. Each linker passes
  every call verdict to `xray/surface_link.Collector`: an external call the catalogue lists
  becomes a sink, any other external target is never stored; a handler passed by name resolves
  exactly as a call of that form from that scope would; an inline callback starts from what the
  calls in its span resolved to and keeps the sinks it calls itself. The symbol model and its
  untrusted cache form moved to `xray/symbols_model.py` (`symbols.py` stays under the line
  limit); `from_json` refuses any sink name the catalogue never wrote, any non-identifier label
  and any path the brain's rule rejects, any line past 10,000,000 and any name past 512
  characters. `EXTRACTOR_VERSION` was 5, became 6 with the routes slice and 7 with route coverage, 8 with the Terraform adapter and Lambda entries, 9 with Python source roots, 10 with Terraform -> Lambda code and `.tftest.hcl` tests, 11 with tool-loaded files as entries (Python root `setup.py` and `noxfile.py`, a hatch custom build hook path, TS/JS `<name>.config.<ext>` and `.d.ts`), 12 with inherited and field calls, constant and table routes and script-dir imports, and is 22 with the reach, route and unused-label rounds. An http registrar's handler is taken after its path,
  and a bare `path(x)` counts only with a literal route; a Python `__main__` block is an
  inline `main` entry. The TS and Go safe-part checks judge each local once per function. `xray/surface.py` is pure:
  breadth-first forward from each entry's start nodes, so the path to each sink is a shortest
  one (`hops` = calls from the handler; an inline callback's callees are hop 1; `via` keeps
  the first `MAX_VIA` = 6 names, built during the walk, with `via_cut`); `db:<table>`
  sinks join X7c's table uses to the definition enclosing the line, so an untyped connection
  still counts. Typed ORM and DB-client calls are `db` sinks too (`xray/surface_orm.py`): only
  when the receiver's type is known, each with a mode (`read` / `write` / `query`), plus one
  by-pattern tier (`getRepository(..).m()` in a file that imports `typeorm`, `certain: false`). Entries sort by their worst sink then path; then the sinks no entry reaches.
  `surface_tool` is `code_xray` `surface` (local only, like `tables`; `gingugu serve` refuses
  it): test files left out, `files` keeps entries in them or reaching into them. A lower bound
  (a call through an untyped value or a library's interface is not followed; an unknown
  registration form is not listed; reach through a repo interface or a value is marked
  `by_interface` / `by_value`); a listed path exists in the code, whether input flows along
  it is not checked. Measured on gingugu itself: 47 entries (24 mcp, 21 main, 1 cli, 1 http),
  39 reach a sink, 2.6s cold. No migration, no brain change.
  *Routes, mounts and the hook line (released in 0.50.0).* Entries carry `method`, `route` and `name`
  (`xray/surface_route.py`: clean/method_of/methods/go_pattern/join/label; `surface_route_py.py`,
  `lang/ts_surface_route.py`, `lang/go_surface_route.py` per language; `{prefix}` = a prefix set
  at runtime). A literal is kept only as short printable ASCII, no quotes, backticks or
  backslashes, `;` or `|`, a space only after a comma; else `(route not literal)`; a Python path may be a same-file string constant, a name imported from another module (the walk writes the placeholder `${py:NAME}`, only valid in Python records, and `surface_link.Collector.close` swaps in the constant its import binds through `symbols_const`, up to 3 re-import hops; unresolved makes the route empty, so no entry), or `CONST + "lit"` (`xray/surface_const_py.py`; `path` and `re_path` do not take constants). A function returning a dict literal whose keys are all route-shaped strings is one `http` entry per key, label `route_table`, and a stdlib `http.server` class's `do_<VERB>` methods are `http` entries with the route-shaped literals they compare with `==`/`!=` or hand to `.startswith` (`xray/surface_table_py.py`). A registrar handed the name a `for` loop binds registers rows, not a route, so it is no entry, and a receiver registrar handed a call (`app.add_route(P, endpoint(x))`) is served by the called factory (Django's bare `path(.., include(..))` is not). Same-file prefixes are applied in
  the walk; cross-file mounts are a `mounts` record `[scope,line,parent,prefix,form,x,y,arg]`
  (forms n,a,m,r,cn,ca,pn,pa,g) that `surface_mounts.py` resolves through `surface_link.Collector`
  (`surface_mount_py.py`, `symbols_value.py`, `lang/ts_surface_mounts.py`, `lang/ts_mount_values.py`,
  `lang/go_surface_mounts.py`, `lang/go_symbols_value.py`): FastAPI/Flask/Django/Express/NestJS/gin/chi
  chains; a router mounted in several places is one entry per URL (`MAX_URLS` 8). Entries are 11
  fields `[scope,label,form,x,y,line,start,end,method,route,recv]`; the Python walk adds `vars`, the
  TS walk `decls`. `EXTRACTOR_VERSION` is 22 (12 before the reach, route and unused-label rounds, 11 before inherited and field calls, constant and table routes and script-dir imports, 10 before tool-loaded files became entries, 9 before Terraform -> Lambda code, 8 before Python source roots, 7 before the Terraform adapter, 6 before the route-coverage slice). A mount through a value the call graph does not track
  (a Go struct-field router) is not followed. `xray/surface_hook.py` (wired in `read_hook.py` and
  `edit_note.py`, `MEMORY_XRAY_SURFACE=off`): the read hook lists a file's entry points and the sinks
  in it that entries reach; the edit note snapshots the caches before the edit
  (`hook_common.cached_symbols`, `table_map.cached_uses`), rebuilds after (fingerprint-checked, parse
  cache re-parses only the edited file) and diffs. The "before" side is the fresh graph with only the
  edited file's rows taken from the cache (`xray/surface_reach.as_before`, `uses_before`): the cache
  can predate a pull, a branch switch or another session's edits, and that drift then sits on both
  sides and cancels instead of being blamed on the edit.
- **Codebase X-ray: HTTP routes as edges (X7b, released in 0.51.0).** Nothing imports a route, so a
  frontend's `fetch('/api/users')` and the handler that answers it never meet in the graph.
  `xray/route_join.py` joins the routes this repo serves (X7d's http entries, mounted to full
  URLs, test files left out) to the calls that reach them (X23's route mentions, read through
  `route_map.py`; a URL route now carries its host in the mention's detail). The rules are a
  router's: a route believed complete (no `{prefix}`) matches only a call of its exact shape; a
  `{prefix}` partial matches on its known head and tail and needs at least 2 names; the most
  specific route wins, then the server nearest the caller by directory, and a tie is flagged
  ambiguous; a path inside a URL to another host never joins; generic routes are skipped; a call
  never joins a route in its own file. A call is "served nowhere here" when no route matches
  though it shares at least 2 leading names with one and is not a base URL. `route_tool` is
  `code_xray` `routes` (local only, like `surface`; `gingugu serve` refuses it, the proxy and the
  CLI answer): with files, the routes each serves with who calls each and the calls each makes
  with what serves each; without, every route by its callers, calls served nowhere here first;
  `route_show` renders. `route_hook` adds the read hook's `Routes:` line (4 items at most) and
  the edit note: an edit that adds a call served nowhere here (code callers only, and only when
  the map is trustworthy: at least one call from code joined and `2 * unserved_code <= joined_code`) or stops serving a route other
  files still call; 3 at most, once per route per session. Switch `MEMORY_XRAY_ROUTES`. No
  migration, no brain change. Measured: frontend-to-backend edges sampled correct 7/7, 6/6 and
  7/7 on fully mounted repos. Bound: recall depends on which frameworks X7d reads routes from.
- **Codebase X-ray: route coverage (X7d follow-on, 2026-11-13).** Django `path` routes are rooted and a `re_path` regex is read as a route only when it is one (named groups become `{name}`, anything else regex-shaped is `(route not literal)`); a class-based view (`X.as_view()`) names its class; a DRF `router.register` is the list and the detail route, mounted by `include(router.urls)`; a flask-restx or flask-restful class (`@ns.route` on a class, `api.add_resource`) is one entry per view method per path, with `Namespace(path=)`, `Api(bp)` and `add_namespace` prefixes; router subclasses (`UserAPIRouter(prefix=)`) keep their prefix; a Next.js app-router `route.ts` answers the URL its path spells, once per exported method; a route written without a leading slash (koa-router) is rooted and `new Router()` is a router; Go group closures (`m.Group("/x", func() {...})`) prefix what is registered inside them, an empty path is the group's own prefix, and a handler wrapped in calls is found. A Go call that only shares a verb's name (`slog.Any("error", err)`) is no longer an entry. Modules: `xray/surface_class_py.py` (class views, `add_resource` settled once the file is read, DRF `register` gated on a receiver built by a constructor ending in `Router`), `xray/surface_regex_py.py` (the `re_path` translation, one scan), `xray/lang/ts_surface_next.py` (`route_of(rel)` and the method-export walk). The parse cache is keyed by content, so the TS walk records every exported top-level method function with route "" and `surface_link.Collector` (its `file_route` hook, passed only by the TS linker) gives it the path's route or drops it. Catalogue additions: `add_resource` and `register` as registrars, `PY_CALL_ONLY` (never an entry as a decorator: `@atexit.register`), `PY_VIEW_METHODS`, `NEXT_VERBS`. Caps: 16 paths per registration, Go group closures tracked 32 deep, wrappers followed 4 calls deep. Measured, HTTP entries with a rooted route, 0.51.0 -> now: umami (Next.js) 0 -> 203, dify (flask-restx) 46 -> 993, paperless-ngx (DRF) 0 -> 89, linkding (Django) 0 -> 50, outline (Koa) 30 -> 258, gitea (Go groups) 857 -> 1150, mealie 279 -> 291; memos went from 26 routes, 17 of them logger keys, to 9 real ones. Not read: DRF `@action` routes, a Django `include([...])` of a nested pattern list, Next.js `pages/api` files and `export { GET }` lists, gitea `Combo(...)` chains, generated grpc-gateway patterns. A Python package rooted under a service directory (`api/`, `backend/`) resolves through inferred source roots (see below).
- **Codebase X-ray: Python source roots (board row 1b, 2026-11-26).** `ModuleIndex` named modules from the repo root and `src/` only, so a service whose package lives under `api/` or `backend/` had every absolute import counted as external: no import edge, no call edge, no cross-file route mount. `resolve.infer_roots(paths)` (pure path logic) adds a directory 1-2 levels deep, outside every package (no `__init__.py` in it or any ancestor), that directly holds a regular package; `src/` stays explicit. `ModuleIndex.roots` is `("src/", "", *inferred)` ordered by depth then path, so the global index is unchanged when none is inferred. `ModuleIndex.view(file)` is the index with the file's deepest inferred root first, cached per root: `resolve_records`, `symbols._Linker._bound` and `symbols_value.make` resolve through it, so a file's own root wins every collision, against a sibling service and against the repo root. Manifest scripts stay on the global index. Later, a script's own directory joins the view: a file in a directory with no `__init__.py`, outside the repo root and `src/`, gets that directory first, because Python puts it on `sys.path`, so `from demo_corpus import x` finds the sibling (one view per distinct root order). `EXTRACTOR_VERSION` 9. Measured on dify (5197 files): import edges 1,019 -> 46,011, external imports 50,822 -> 24,162, extraction time unchanged. Tests: `tests/test_xray_source_roots.py` (in `gingugu-xray` since the move).
- **Codebase X-ray: drift across commits (X4, slice 1, 2026-12-07).** A past commit is
  just a different source reader: `scan.read_tree` lists the commit with `git ls-tree` and
  reads the kept blobs in one `git cat-file --batch`, applying `read_sources`' refusals and
  size caps from the listing, and `extract(ref=)` feeds those bytes to the unchanged parsers -
  nothing is checked out, and no parser is forked. Past parses go to a separate union cache
  capped by evicting the least recently used slots, because the hook's parse cache prunes to
  today's sources on every save and would evict history. `drift_diff` is arithmetic only:
  load-time cycles, top-10 enter/leave by PageRank, first cross-area edges, importer growth,
  edge and file deltas. Implicit submodule-to-parent-`__init__` edges are excluded from all of
  it, since counting them makes every package a cycle. Refs are validated before git sees them
  and passed after `--end-of-options`. Client only: stdio, the proxy and the CLI; the HTTP
  server refuses it. Slice 1 is two snapshots; a series over many commits is a later slice.

- **Codebase X-ray: variants (drift between flavours of one repo).** Flavours of a repo
  (`app-us`, `app-gov`, `app-eu`) are kept apart by hand and drift. `code_xray` `variants`
  (`xray/variants_tool.py`, pure core `xray/variants.py`) finds them by name only: the docs
  map's sibling discovery (`docs_map._candidates`), then `variants.flavours` keeps a sibling
  with the same stem once the last `-segment` is dropped, or one that is the other's stem.
  For each flavour it lists both sides with `git ls-files` and reads each shared path through
  the same safe open as the docs map (no link, no FIFO, regular file only; a file over 1 MB is
  skipped and counted in `unread`), scoring it at once with `variants.file_drift` so only one
  pair is ever held: common ends trimmed, `difflib` on the differing middle up to about
  2000x2000 lines, else the whole middle counts as changed (an upper bound, never a stall).
  Past a 10 s deadline no more files are read (`partial`). Drift is changed lines over lines;
  rows sort by drift. **Names and counts only** - no file content leaves the machine. Client
  only: stdio, the proxy and the CLI; the HTTP server refuses it. No migration, no brain
  change, no map file or manifest read from or written to a repo.
- **Codebase X-ray: cross-repo links (X23, released in 0.46.0).** A service ecosystem
  is wired by names, not imports. `xray/links/` reads this checkout and its sibling
  checkouts (the docs map's discovery) for the names each file *provides* (`provides*.py`:
  package names, images built and pushed, hosts served, routes defined, IaC-owned
  resource names) and *mentions* (`mentions*.py`, `prose.py`: CI checkouts, submodules,
  git-URL and package deps, image refs, hosts, route and resource literals (a resource
  literal is never kept from `.env*`, a secret-named line, a token prefix or a
  random-looking value: facts are cached on disk), `repo@sha`
  cites, doc prose); tests and fixtures provide nothing. `index.py` caches facts per
  checkout (size + mtime; `xray-links-<digest>.json`, keyed to a digest of the extractor
  source; 8000 files per repo, 256 KiB per file, 2000 facts / 200 names per file).
  `join.py` turns a mention in B of a name A provides into a link B -> A (kinds `ci`,
  `source`, `pin`, `deploy`, `runtime`, `data`, `cite`, `docs`; certain only when exactly
  one other repo provides it and the match is exact, else flagged) and reports private
  hosts two or more repos call and none here serves as `shared`; routes are weak names.
  `ripple.py` follows links backwards up to 3 hops. `code_xray` `links` and the brief's
  `Other repos leaning on these files` / `Ripple across repos` (`tool.py`, `render.py`)
  are local only: `gingugu serve` refuses the action and the proxy answers it. Key
  decisions: **client-only and zero-config** - no map file or manifest is read from or
  written to any repo (a hand-declared map was rejected on purpose: it rots, and every
  repo would have to carry one), nothing is stored and the brain is never asked; no
  migration. Switch `MEMORY_XRAY_LINKS` (default on). `mentions_repos.py` also reads a
  repo named outright (bare name with a hyphen, `owner/name`, GitHub URL) as a `repo-name`
  fact, joined only when it names a checkout read here: a whole-repo link flagged `named`
  (kinds `docs`, `ci`, `mention`), dropped when the same file links stronger.
  `cache.py` (facts cache), `join_index.py` (provider index, matchers) and `inbound.py`
  split out of `index.py` / `join.py`. Hook surfaces (released in 0.47.0): **hooks read a
  summary, never scan.** Every links read writes each checkout it read an owner-only
  `xray-links-in-<digest>.json` (links into it by target file, 8 per file, plus 20
  whole-repo links); the read hook's map on arrival and a file's first read, and the edit
  note after an edit (any file type), read only that summary. A summary older than 10
  minutes is refreshed on a 1s budget by the map alone.
- **Codebase X-ray: the brief on the board (X20, released in 0.35.0).** The agents the
  brief is for fire no hooks, so a handoff carries one unasked. A post body with a
  line of its own `xray: <range>` arrives with the brief of that range, rendered by
  the RECEIVER from its own checkout (`xray/board_brief`): the post carries only
  the ref, so no paths or stale text cross the board. The ref is another agent's
  text and goes through the same range gate as `brief` before git sees it (first
  `xray:` line decides, alone on the line, <= 200 chars). `board_hook` appends at
  most one per prompt (3500 chars, the prompt's cwd); `board_watch_emit` adds the
  `xray` field, appends to `text` and sets `GINGUGU_POST_XRAY` (<= 3 per batch,
  the watcher's cwd). A brief over budget is cut on a line and ends with
  `board_brief.CLIPPED`, inside the budget. Unknown ref: one short line; no cwd or not a
  repo: one line naming `gingugu xray brief --range <ref>`; never raises, so a brief cannot cost the mail. The line may name the repo first, `xray: <repo> <range>` (the sender's nudge stamps its origin as `owner/name`): the receiver then uses its cwd only if that checkout is the repo, else `<root>/<name>` across the `MEMORY_XRAY_REPOS` roots, then `<root>/<group>/<name>`, under `MEMORY_XRAY_REPOS` or the usual folders (`~/GIT`, `~/src`, `~/code`, ...), and only a checkout whose origin matches. (`xray/repo_id`: the repo is another agent's text, so it is gated - `[A-Za-z0-9._-]`, at most one `/`, no leading `.`/`-`, no `..` - before it is part of a path; no glob, no walk; a cwd in another repo is never used.) The sender's half
  (`xray/board_nudge`, from `gingugu hook tool`; the tripwire doorway passes a
  main-thread board `post` through to it) denies once per session (again after a compaction) a board post
  from a branch ahead of the default branch that names no range, with the exact
  line to add (`xray: <repo> <base>..<branch>`) -
  shipped in the hook `init` already wires, so every install gets it, where a
  personal tripwire would reach one brain. `MEMORY_XRAY_BOARD=off`.
- **Destructive tools take `confirm`; a big delete needs the person (dialog shipped
  0.25.0; `confirm` and the big-delete gate 2026-11-05).** Five paths: a hard
  `memory_forget`, a cascading `memory_namespaces` delete of a non-empty
  namespace, `memory_consolidate` with `keep_originals=False`, a `memory_import`
  with `on_conflict="replace"` that would overwrite existing ids, and
  `credential_delete`. The logic lives in `confirm.py`. Each takes a model-supplied
  `confirm: bool | None`: `true` is the confirmation for an ordinary delete (the
  agent asked the user in chat, and the harness permission prompt gates the
  call), so no daily delete dead-ends on a client with no dialog; `false` refuses;
  omitted falls back to the MCP elicitation dialog (SDK 2.x `Resolve` + `Elicit`,
  a resolved parameter absent from the input schema), and a client that cannot
  show one is told to ask the user and call again with `confirm=true`. The old
  `by_hand` terminal pointer is gone from the MCP path; the `gingugu credential
  delete` CLI (`credential_cli.py`) remains for a person at a terminal. *Why
  `confirm=true` alone was not enough for everything*: a steered model could wipe a
  namespace in bypass mode. So the **big-delete gate** (`destructive.py`; always
  call it that) covers a namespace delete, `credential_delete` (a keychain secret
  has no export and no undo), consolidate/import over `THRESHOLD`=10 memories and
  hard deletes past 10 in one session. `gingugu hook tool` (`tool_hook._destructive`)
  answers `permissionDecision: "ask"`, which is Claude Code's own permission
  prompt: it holds in auto and bypass mode and becomes a deny where nobody can
  answer (measured with `claude -p`). The hook writes a single-use approval (15
  minute TTL) for exactly that call under `<data dir>/hook-sessions/approvals`;
  the local stdio server requires it for `confirm=true` on a big delete (else a
  dialog if the client can show one, else a refusal), and in remote mode the proxy
  takes it before relaying (`proxy_gate`), `credential_delete` going to the local
  vault, which checks itself. The per-session hard-delete count is the hook's
  alone, since one tool call cannot see its siblings: hard deletes past 10 are
  gated by the hook only (it asks; no approval is consumed server-side and the
  proxy does not screen `memory_forget`). Order in `confirm._big`: no gate -> pass;
  `MEMORY_CONFIRM_DESTRUCTIVE=off` on the executing server -> pass; over HTTP only
  the owner (full grant) passes on `confirm=true` (its proxy took the approval), a
  scoped token gets a dialog if its client can ask, else a refusal; on stdio
  `take()` the approval, else a dialog if `can_ask`, else a refusal. Scoped tokens
  are already fenced out of namespace deletes, import and `credential_*`, so the
  HTTP rule bites on `memory_consolidate` over 10. The hook asks about any
  namespace `delete` (even empty); the server gates only a non-empty cascade. For an
  import the hook counts the payload's memories, the server the ids it would
  overwrite. A fork (`agent_type:
  "fork"`) gets the main thread's rights in the minion fence.
  Claude Code's VS Code extension declares elicitation but answers every one
  "decline" without a dialog, so it counts as unable to ask:
  `confirm.shows_no_dialog()` (env `CLAUDE_CODE_ENTRYPOINT` in `_SHOWS_NO_DIALOG`)
  makes `can_ask` false, but only on a stdio server - over HTTP the env says
  nothing about the remote client, so `ask`/`can_ask` take the executing server's
  transport. In remote mode the proxy strips `elicitation` from the `initialize`
  it forwards and stores (`withhold_dialogs`), so the brain and the local vault
  answer the same way. The `gingugu credential delete` CLI asks at a real
  terminal - it refuses a non-TTY stdin and has no `--yes`, stopping accidents and
  piping, not an agent with a shell.
- **Local credential exec (was board row 6, released in 0.62.0).** `gingugu credential exec --env
  VAR=service/field [--env ...] -- CMD [ARGS...]` (`credential_exec.py`, routed from
  `credential_cli.py`) is built in place of a network secrets broker (the 2026-12-03 review):
  each field is read from this machine's keychain (non-secret fields too) and handed only to
  the child's environment - not argv, stdout, logs or the DB - so nothing is exposed that
  `credential_get(into=)` did not already expose. The command runs as an argv list, never
  through a shell, with stdio inherited; a vault value wins over a parent variable. It fails
  closed and all or nothing: an unknown service or field, a locked keychain, any backend
  error (named by type only), a NUL byte or no vault yet (no DB created) exits 125 before the
  child starts; 127 not found, 126 not executable, 128+N on a signal; usage errors and
  `MEMORY_CREDENTIALS_ENABLED=false` exit 2 before the vault opens. An expired service still
  resolves, with a stderr warning. No MCP tool and no HTTP path, also in remote mode.
  Residual risk, stated plainly: gingugu never prints a value, but anything the command
  prints is seen by whoever reads its output; the gate is the agent's shell permission, as
  with `credential_get(into=)` then reading the file. A process environment is readable by
  the same OS user (`ps e`). Not built: `--env-file`, an audit log of resolved refs.
  *The env opt-out sits on the server that
  executes the tool*: `MEMORY_CONFIRM_DESTRUCTIVE=off` (also `false`/`0`/`no`)
  is read straight from the environment, so in remote mode it is the brain for
  memory tools and the local proxy for the vault (and for its own screen,
  `proxy_gate`). It skips the dialog and the approval check; it does not silence
  the hook's `ask` (`destructive.hook_check` never reads it). *Resolvers run before the
  wrapper*, so they check the fence themselves and are `async`; each body
  re-derives whether the call is destructive and checks existence first, so a
  hidden or out-of-grant id reads "not found" with no dialog. *The proxy's
  vault gets a real MCP session* (`VaultLink`): a direct `call_tool` carries no
  client capabilities and no way back to the client, and the answer arrives on
  the same reader that submitted the call, so `submit` never awaits it and the
  vault's requests go out as `vault-<nonce>:<id>` (a per-process nonce).
- **MCP SDK 2.x, with 1.x's runtime shape kept on purpose (2026-10-18).**
  Three things in the 2.x port are decisions, not renames. *Tools stay on the
  event loop*: 2.x runs a plain `def` tool on a worker thread, and every
  handler shares one sqlite3 connection bound to the thread that opened it, so
  the one tool wrapper (`_HeartbeatMCP`, and the vault's `_OnLoop`) registers
  each tool as `async` - calls stay serialised as under 1.x. Running tools
  concurrently would need a connection per thread and is its own decision.
  *gingugu owns its request scope*: 2.x removed the ambient `request_ctx`, and
  threading a `Context` through every tool would put an SDK type on published
  signatures, so `inbound.middleware` scopes the HTTP request and session id
  to each message for the fence and the access log. The SDK marks middleware
  provisional; `tests/test_inbound.py` pins what is relied on. *Serve keeps
  1.x's limits where 2.x tightened them*: the 4 MiB request-body default would
  refuse a whole-brain `memory_import`, so `serve.mcp_app` allows 64 MiB; and
  change-notification subscriptions are on only for the agent board (a
  `BoardBus`; see the board decision below), where they used to be off.
- **The dream pass computes structure and is forbidden from writing content.**
  A scheduled pass (`dream/`, `gingugu dream`, `memory_dream`) runs PageRank,
  label propagation and cosine similarity over the relation graph and stages
  what it finds in a `proposals` table. The governing constraint is the owner's:
  no AI decides what is in the brain. It resolves cleanly because **math finds
  structure, and structure is not content** - centrality proposes a rank, not
  the conclusion that central means identity; clustering proposes membership,
  not a name; similarity proposes a pair, not a relation type.

  The guarantee is structural rather than careful: nothing in `dream/` has a
  write path to `memories` or `relations`, and `proposals.py` owns its table
  and nothing else. Applying a proposal happens in `handlers/dream.py`, through
  the ordinary managers, only after a person supplies the judgment the pass
  declined to make - and an accept missing that judgment is refused rather than
  defaulted. A default would be the arithmetic choosing after all.

  **A ranking signal has to be independent of when a memory was written.**
  Working the first full queue by hand exposed that both large passes were
  measuring the corpus's *authorship* rather than its meaning: cosine ranked
  session journals above everything because they share a template, and label
  propagation over relations reliably recovered single sessions, since relations
  are laid down between memories saved in one sitting. Clusters therefore rank
  on the members' tags, weighted by inverse document frequency and with
  date-shaped tags dropped - the one property of a group that a burst of saving
  does not manufacture. Coverage alone was measured at barely above chance;
  rarity is what makes it work.

  The corollary is that some findings are unreachable by arithmetic. A group can
  be perfectly cohesive and still be wrong because the name would be false of
  one member - a judgment about meaning, which is exactly the judgment the
  accept step exists to collect.

  Determinism is a requirement, not a nicety. Published label propagation
  randomises node order to sample different local optima; ours fixes the sweep
  order and the tie-break instead, because a pass whose findings change between
  identical runs cannot be audited, and auditability is the entire licence to
  run unattended.

- **Governance bands are derived on read, never stored (2026-12-07, slice 1).**
  A proposal's class comes only from countable evidence already on its row,
  and a class's band only from its accept/reject record, so `bands.compute`
  recomputes both from the decided rows on every read: no migration, no
  stored band that could drift from the record, and nothing judged by a
  model. Freezing the class at stage time (a `class_key` column) stays an
  optional later slice, for when titles change under decided rows. Slice 1 is
  read-only on purpose: it shows the table (`memory_dream(action="bands")`,
  `gingugu dream bands`) before ranking, suppress or pre-fill act on it, and
  no slice ever applies a proposal.

- **The dream pass is scheduled by the OS, not by a daemon we wrote.** Running
  unattended needs a timer, and every platform already ships one with
  restart-on-boot and no supervision to write. What none of them can do is
  decide whether *now* is a good moment. So the recurrence stays outside and
  the judgment moves into the command: `gingugu dream --if-idle` opens the DB,
  reads one row, and exits in 0.42s unless the brain is genuinely unused.

  The command runs where the brain is (2026-12-07). On a client whose brain
  is remote, `gingugu dream` calls that brain's `memory_dream` tool
  (`dream_remote.py`) and never opens the local file, which is a stale
  leftover there; `--if-idle` is refused on a client because the idle signal
  lives on the brain host. Before this the CLI read `config.db_path`
  unconditionally and "succeeded" against nothing.

  A long-lived process was rejected explicitly. It buys identical observable
  behaviour and costs a PID file, a restart policy, three platform-specific
  service definitions, and a failure mode where the daemon is dead and nothing
  says so. A program that exits has none of those.

  **The gate reads an `activity` heartbeat, not process liveness**, because a
  running MCP server is not an active user - an editor holds one open for eight
  hours whether or not anyone touches a memory, which is exactly when the pass
  should get its turn. Deriving activity from existing timestamps was rejected:
  reads live in `access_log`, writes in `memories`, edges in `relations`, and
  `idx_access_log_memory_time` leads with `memory_id`, so even the read half
  could not use an index. The heartbeat is installed by wrapping the `tool`
  decorator once in `handlers/__init__.py`, so a tool added later is
  instrumented by the act of registering it, and it is stamped in a `finally`
  because a session spent hitting errors is still a session with a person in it.

  **A board inbox read is not use (2026-12-30).** `activity.counts_as_use` exempts
  exactly one call from the stamp: the `board` tool with `action="inbox"`. A
  remote `gingugu board watch` re-reads its inbox every `REFRESH_S` (300 s), so
  with the stamp one live watcher capped idleness at five minutes against a
  twenty-minute gate, and the scheduled pass skipped every run (measured on the
  brain host: stamps from `board_` exactly 300 s apart, overnight). A local watch
  reads the database directly and never stamped, so the exemption makes the two
  modes agree. Chosen over a marker sent by the watcher, which would leave every
  watcher already deployed holding the gate shut until its machine upgraded, and
  over a longer refresh, which board routing's grace window rules out. The match
  is exact: any other board action, an unknown one, and every other tool stamp.

  **Unknown activity never reads as idle.** A missing or unparseable heartbeat
  means we have no evidence the user is away, and starting unattended work on
  no evidence is the failure the table exists to prevent.

  **Preemption is bounded by measurement.** A full run is ~24s on a
  1,900-memory brain, so threading cancellation through the passes to reclaim
  at most that would not pay for itself - and the overlap is nearly harmless
  regardless, since WAL readers never block and `busy_timeout` is 30s. The
  check sits *between* passes instead: a pass is the unit that yields a
  coherent set of findings, whatever finished is kept, and every proposal is
  idempotent on re-run, so the next run recomputes exactly what was skipped.
  One threshold serves as both the gate and the cancellation check, so a run
  that would not have started cannot keep running.


- **Local-first, single file.** No server to run, no cloud dependency; the DB is
  portable and inspectable. Trade-off: no built-in multi-user sync (out of scope).
- **Optional network transport, still single-owner.** `gingugu serve` exposes
  the brain over HTTP for a hosted/central instance. Its HTTP app is built with the
  real bind host (`MEMORY_SERVE_HOST`, `serve.mcp_app`): a loopback bind keeps the MCP SDK's
  localhost-only `Host` allowlist (DNS-rebinding protection), a LAN bind drops
  it and relies on Bearer auth - left at the SDK default, every LAN client got
  `421`. The owner token keeps full
  access; each additional client can hold a scoped token limited to named
  namespaces (see **Scoped tokens**). It stays a single SQLite file and a
  single owner - scoped tokens partition one owner's brain between clients, not
  tenants - so multi-tenant auth remains roadmap (see `docs/future-architecture.md`).
- **Promotion picks by id, and the receiving brain matches.** `memory_promote`
  (`handlers/promote.py`, `promotion.py`) is the agent-facing path: the caller picks
  ids, the locked filter is a net that says why it holds something back, and the copy
  lands in this brain's `crew` or goes up a crew mate's link. Matching lives in the
  receiving brain because only it can read stamps (search returns no metadata):
  `memory_store` with `promoted_from` is matched on source id + the server-derived
  contributor, so an edit supersedes and a forged stamp cannot reach another
  contributor's copies. `memory_context` drops a copy whose source is in the same load.
- **Bulk promotion is a client.** `gingugu promote` (`promote.py`)
  speaks the public MCP tool surface - read-only `memory_export` from a source
  brain (or, with `--to-crew`, the local DB file read directly by
  `promote_crew.local_candidates`), and filtered `memory_store` into a central
  brain with a provenance stamp; what the target already holds is found with
  `memory_namespaces` + `memory_search(tags="promoted")` keyed on (title, content). Its selection and filtering live in the client; the
  receiving brain does the matching (see the bullet above), so a CLI promotion of an
  edited memory supersedes its old copy too. `--ids` narrows either form.
- **Crew mates are a token shape, not a server mode.** One `gingugu serve` is both
  the owners' remote brain and a crew's central brain; what differs is the token.
  A crew mate holds a scoped token (`crew=write` by default, marked `crew` in the
  token file) and keeps its own local brain. Its proxy derives through that scoped
  token, never wider, and every derived token names its scoped `parent`, which the
  auth middleware re-checks per request so a revoke reaches it at once. Promotion
  to the crew (`memory_promote`, or `promote --to-crew` in bulk) and the bootstrap (`gingugu crew`) are client
  code; the server changes are the derive and `/hook/inbox` gates, `Grant.parent` /
  `parent_key` / `covers`, the middleware's parent re-check, `TokenStore`'s crew
  entries (`crew`, retired on revoke, `rotate_crew`, `scoped`) and `ssh-mint
  --crew`. A crew key's
  SSH forced command can rotate only its mate's crew token - never mint an owner -
  so a key line left behind after offboarding is inert.
- **Onboarding is client-side too.** `gingugu init` (`bootstrap/`) writes no
  server code - it copies packaged templates (`bootstrap/templates/*.tmpl`) into
  a target repo: for Claude Code, a `SessionStart` hook that auto-injects the
  memory startup contract every session (a rules file is not guaranteed to load
  into context; a hook is), a `Stop` save-discipline hook, a `UserPromptSubmit` hook (involuntary
  recall), a `PreToolUse` hook (tripwires, the X-ray edit check, via the
  `.claude/hooks/pre_tool_tripwire.py` doorway), a `PostToolUse` hook (the X-ray map on arrival, `.claude/hooks/post_tool_xray.py`), a second `PostToolUse` hook matched to `Bash` (X15, the X-ray of a shell command's writes, `.claude/hooks/post_bash_xray.py`), a third matched to `Edit|Write|MultiEdit` (the note after an edit, `.claude/hooks/post_edit_xray.py`), and the
  `/sink-the-ship` skill (`.claude/skills/sink-the-ship/SKILL.md`, the format
  Anthropic's docs steer new work to; the legacy `.claude/commands/` copy is
  retired with a `.bak` only when it is byte-identical to the template we would
  have written, and kept when it differs - the marker says we once wrote a file,
  not that the user left it alone) - plus a `SubagentStart` hook (minion warm-up, `.claude/hooks/subagent_warmup.py`) - merging all eight hooks into `.claude/settings.json`
  non-destructively (`settings.py`), allowing `mcp__brain` there and in the
  user-level `~/.claude/settings.json` (`init_user_permissions`) and appending the hooks' runtime artifacts
  (`logs/`, `.claude/data/`, `.claude/settings.local.json`,
  `.claude/worktrees/`, `.claude/hooks/**/__pycache__/`, `.claude/**/*.bak`, `CLAUDE.md.bak`,
  `AGENTS.md.bak`) to the target's `.gitignore` so transcripts never get
  committed (`bootstrap/gitignore.py`; a rerun adds missing rules under the
  block an earlier run wrote, never a second block under the same header). Output is the keygen show
  (`tui/`: Win98 keygen window, plasma/copper/scroller effects, LEVEL headers,
  score + achievement counted from the result lines, a synthesized chiptune loop;
  plain ASCII with the same words off a TTY, under CI/`NO_COLOR`/`TERM=dumb`/`GINGUGU_PLAIN`);
  `harness` plays the same show, and `remote`, `credential`, `token`, `promote`, `embed`
  and `scripts/release.py` get a short intro and an exit-code outro around their own
  output (`tui.run`). Other clients (`--client`) get a
  rules file. This closes the gap where the repo's own hook-based install
  outperformed the copy-paste setup shipped to users.
- **`gingugu harness` is `init` plus the working kit, as a separate command.**
  Plain `init` stays gingugu-only; `harness` (`bootstrap/harness.py`, templates
  under `bootstrap/templates/harness/`) runs `init` and layers on a secrets/`rm`
  guard, one stdlib JSON-lines logger for the remaining hook events (the kit
  it replaces had one near-identical script per event, each rewriting a growing
  JSON array on every call), a pre-compaction transcript backup, four fenced
  minions (none with a shell; `researcher` is the fenced stand-in for
  general-purpose) whose `{{namespace}}` is rendered from the folder name, `/creating-pr`,
  a create-only `.ai/` scaffold, a managed block in the repo `CLAUDE.md` (left
  out when the file already carries its own `## AI Knowledge Base Enforcement`
  section - a repo that wrote its own rules keeps them, without a generic copy
  beside them), and deny rules (`harness_settings.py`). Voice and LLM-calling hooks were left out deliberately: nothing
  installed may call the network or need an API key, and a test enforces it.
  Logs are metadata-only by allowlist: hook payloads carry file bodies,
  command output and prompts, and a security review found the guard logging a
  blocked `.env` write - secret included - before deciding. Transcript backups
  hold the whole session, so they live under `.claude/data/` at 0700/0600.
  It runs `init` with `create_rules=True`, so a missing repo `CLAUDE.md` is
  created there (`# <dirname>`, plus the protocol block only when the user-level
  file does not carry it - see the repo-`CLAUDE.md` dedupe bullet below) and the
  harness block lands in it in the same run; plain `init` never creates one.
  Every report a dry run prints is what the real run then does: identical bytes
  are `no change`, a forced write over an existing file is `would overwrite`.
- **`harness` is the after-upgrade command, so a plain re-run refreshes what it
  installed** (2026-11-17). It used to skip every existing managed file, so an
  upgrade never reached a repo's minions, skills or hooks. `init` already
  refreshed its own hooks by sha256 (`shipped.py`), but harness files are
  rendered per repo, so one shipped version has different bytes everywhere.
  `harness_shipped.py` therefore keeps each older template TEXT under
  `templates/harness/_shipped/<rel>.versions/` and `write_file(is_stock=...)`
  compares the file on disk against each one rendered forward for this repo.
  Rejected: un-rendering the file (replace the repo's grant and namespace back
  with placeholders) - it misses a repo whose name also appears in the template
  text, and the oldest agents spelled the grant inline. The directory suffix is
  `.versions` so no `*.py` path appears inside the package. Editing a template
  fails `test_harness_refresh.py` until its old text is saved and the new hash
  pinned. A file already current reports `no change`, never a `--force` hint.
- **`harness` also owns the user-level parts of the kit**:
  `CLAUDE_CODE_SUBAGENT_MODEL=sonnet` (`harness_settings.init_user_subagent_model`;
  the repo `Agent(model:opus)` deny cannot catch a built-in subagent that
  inherits Opus), with `--attribution TEXT` only, `attribution.commit`/`.pr`
  (`harness_attribution.py`: one key merged, `.bak` first, `""` drops the lines),
  and the subagent-delegation rules (`harness_global.py`): a
  managed block in `~/.claude/CLAUDE.md` with the rules (loaded every request,
  kept short) and `~/.claude/docs/delegation.md` with the rationale (read on
  demand). Kit, not memory, so `init` does not install them. A hand-written
  delegation section is a conflict unless `--adopt`; the adopted span ends at
  the next peer heading OR the next gingugu marker, because the memory-protocol
  block's BEGIN comment sits above its first heading and a heading-only span
  ate it (caught on a copy of a real `~/.claude/CLAUDE.md`). `init` may rewrite
  the same file earlier in the run, so `harness` reads it first and backs up
  that pre-run original.
- **`harness` also retires a user-level `sink-the-ship` skill**
  (`harness_user_skills.py`). A skill in `~/.claude/skills/` overrides a repo's
  skill of the same name, and gingugu installs `sink-the-ship` per project only
  (`init --path ~` skips it), so an orphan from an older install shadowed every
  repo's copy and nothing refreshed it. A stock copy (current or any `SHIPPED`
  previous fingerprint) moves to `~/.claude/gingugu-retired/skills/` on a plain
  run; one carrying our marker but edited moves only with `--force`; one we never
  wrote is kept and reported. A move, never a delete; symlinks are skipped, and an
  earlier retirement is never overwritten (`.1`, `.2`).
- **`harness --migrate` / `--prune` move a repo off the older per-event kit in
  two steps, because a running Claude Code session keeps calling the hooks it
  started with and a missing script blocks the prompt.** `--migrate`
  (`harness_migrate.py`) replaces gingugu's own hooks, unwires the kit's
  loggers for `log_event`, and moves each kit script - recognised by name *and*
  fingerprint - into `.claude/hooks/retired/` behind an exit-0 stub, recording
  a sha256 manifest (`harness_retired.py`). After a restart `--prune`
  (`harness_prune.py`) deletes only unedited, unwired stubs and files whose hash
  still matches the manifest; symlinks and anything changed stay. Its
  `--dry-run` lists exactly what the real run removes.
- **The user-level rules file is part of the bootstrap, and is merged, not
  written.** `bootstrap/global_rules.py` manages the protocol inside a marked
  block in `~/.claude/CLAUDE.md` - the file loaded in *every* session, including
  directories with no project protocol installed. A repo rules file is written
  by `init`, so a `--force`-gated whole-file write is fine there **provided it
  backs the old bytes up first** - "init writes this file" was read for a while
  as "init owns this file", and the rules-file path shipped with no `.bak` at
  all until that was corrected; the
  user-level file is hand-authored and carries identity/workflow rules unrelated
  to memory, so the only bytes `init` may rewrite are the ones between its own
  sentinels. Everything else appends. An unmanaged protocol already in the file
  is a refusal plus instructions, never a silent second set of memory rules.
  There is deliberately **no `--global` flag**: making the step opt-in would
  imply the protocol is optional. It exists because that file drifted - it still
  said "build edges aggressively" long after the templates had moved on, with no
  tooling able to correct it. Nothing we ship may name that flag; a test asserts
  the managed note, the module docstring and the run output never do, because the
  note is written into the user's own `CLAUDE.md` and a stale invocation there is
  advice they will follow and watch fail.
- **The same merge now also targets a repo's own `CLAUDE.md` / `AGENTS.md`,
  and `--adopt` is the escape hatch out of the permanent conflict-skip.**
  `merge_block` was already generic over any text, so `init_repo_rules` reuses
  it unchanged - touching only files that already exist in the repo root
  (never creating an `AGENTS.md`), with the same no-`--force` rule as the
  user-level file. But a hand-written protocol hits `conflict` and stays that
  way forever with no flag to opt in - the exact shape a prior finding named
  ("a correct guard can make a feature inert in the field"). `--adopt` breaks
  that: it locates the hand-written section by its own heading TITLE (never
  its body - an early version matched on body text and a nested subsection
  merely *naming* a tool in passing, e.g. "run `memory_recall` before
  asking", outranked the true enclosing heading by having a narrower span),
  wraps that span in the sentinel markers, and immediately re-runs
  `merge_block` to refresh it to the template - one command, one backup of
  the true original.
- **The repo `CLAUDE.md` does not repeat a protocol the user-level file
  carries** (`bootstrap/repo_rules.py`, 2026-11-17). Claude Code loads both
  files into every request, so the same ~6k-char block in each was paid twice.
  `install_global_rules` returns its status; when it is in `GLOBAL_COVERS`
  (`current`/`updated`/`appended`/`adopted`), `init_repo_rules(global_covers=True)`
  skips the repo `CLAUDE.md`, strips a managed block an earlier run left there
  (`strip_block`, `.bak` first), and creates a title-only file for `harness`.
  A `conflict` in the user-level file (its own unmanaged protocol) does not
  count as covered. `AGENTS.md` is still managed: other clients read it and
  Claude Code does not auto-load it. A symlinked `CLAUDE.md` is skipped, never
  written through (its target can be the user-level file itself), and markers
  count only on a line of their own, so prose quoting one is never cut.
- **A `--force` backup keys off content, never off ownership.** Whether a file
  carries `gingugu-init:managed-file` says whether *we* wrote it; it says nothing
  about whether the user has since edited it. Conditioning the `.bak` on the
  marker being absent - as `_write_file` originally did - makes the protection
  expire the moment it succeeds, because the first `--force` stamps the marker
  that suppresses every later backup. The rule is therefore: back up whenever
  `--force` would change the bytes on disk, and only then, so an unchanged file
  leaves no litter. Both write paths (`_write_file` for hooks and commands,
  `init_rules_file` for `--client`) share the one implementation specifically so
  the guarantee cannot drift apart again.
- **A plain `init` refreshes a hook by content, too.** Without `--force`, an
  existing hook is replaced only when its sha256 matches a version we shipped
  (`bootstrap/shipped.py`): a stock copy holds nothing of the user's. Anything
  else, edited or foreign, is skipped. The `sink-the-ship` skill is registered
  the same way since 2026-12-17 (it now teaches the resume-note tags), so a stock
  copy refreshes and a repo's own version is kept. The marker cannot answer this question,
  for the same reason it cannot answer the backup one. Before this, a hook
  change never reached an existing project without `--force`, which rewrites
  every hook. The cost is the registry: every template edit has to move the
  outgoing hash into `previous`, and a pinned-hash test fails until it does.
- **The semantic cohort is fixed; relevance is never a function of `limit`.**
  `semantic_pool.SEMANTIC_COHORT` / `ENTRANT_CAP` are constants. They used to be
  `limit * 4` and `limit // 2`, which made a memory's semantic rank depend on how
  many rows the caller requested - so `search(q, k)` was not the first k of
  `search(q, K)`, and asking for fewer results returned different, worse
  memories. A rank only means something against a fixed cohort. The constants are
  the geometry at the benchmarked depth, so a limit=10 call is unchanged and the
  recorded benchmark still describes the code. Requests deeper than the cohort
  fetch extra BM25 rows to have enough to return; those rows keep their BM25 rank
  and stay out of the semantic ranking, so a deep call cannot reshuffle a shallow
  one. Ties break on id for the same reason: at equal weights RRF maps swapped
  rank pairs to identical floats (since the semantic list is weighted 0.75 such
  ties are rarer, not impossible), and the winner must not depend on set
  iteration order.
- **A superseded hit is replaced by its head, not demoted (2026-12-16).** Bench v2
  track C measured the burial: some version of the chain was ranked first in 118 of
  200 latest-state questions but the head in only 10, and `latest@1` was 0.05. A
  score penalty would still let a strongly matching old version win and would need
  tuning; replacing it puts the head where the evidence said the fact belongs, and
  `resolved_from` keeps the substitution visible. The head takes the better score,
  so it never ranks lower than the version it replaced. Forks go to the newest head.
  Edge rules (superseder not deprecated, same namespace, not older) come from the
  real graph: of 1,631 edges, 92 had a deprecated superseder, 27 crossed namespaces
  and 4 pointed backwards in time. `include_superseded` is exposed on the tools, not
  kept internal, so a history lookup is possible without a separate path. Measured:
  `latest@1` 0.05 -> 0.505, stale above the head 0.825 -> 0.075, track A/B MRR
  within +0.01.
- **A long memory gets vectors for what the encoder never read, and cosine never
  picks among them.** The encoder truncates at a fixed token window - 512 for
  bge-small, 510 of content - with no error and no log; measured on a real
  brain, 79.1% of memories are longer than that, so before this the semantic
  half of search had never seen a memory's tail at all. `chunking.py` splits a
  memory into window-sized pieces cut on the encoder's own tokens (migration
  013, `memory_chunks`, additive - the head vector in `memory_embeddings` is
  untouched), and at query time a keyword-pool member is scored on exactly ONE
  piece: the one holding the most distinct query words, ties to the head.
  Scoring by the best-matching piece was measured first and rejected - it is a
  wash, because every long sibling then gets several chances to match any
  query, and the head's matches get buried by the tail's gain. Memories outside
  the keyword pool keep their head vector; measured there, pieces add nothing.
  Only a backend exposing `token_offsets` + `max_tokens` (`FastEmbedProvider`,
  via a no-truncation copy of fastembed's own tokenizer) is pieced - Ollama and
  disabled embeddings stay head-only. `gingugu embed` runs the backfill to
  completion for an existing store instead of one small batch per server
  start. Measured on a real brain copy, 383 position-stratified questions:
  hybrid mrr 0.2675 → 0.284, tail mrr 0.197 → 0.256, head 0.337 → 0.323,
  +7ms/search.
- **The keyword pool is reordered by verbatim phrase, filtered of question
  words, and weighted by column (rebuild #4, 2026-12-18).** Three changes to the
  BM25 pool, each measured on bench v2 with paired bootstrap CIs and every new
  hit judged (0 unjudged). (1) `phrase_rank.reorder`: of the top 200 FTS rows,
  rows holding every adjacent query word pair move first, then the pool is cut
  to `max(40, limit)`. BM25 ORs words and cannot see adjacency, and the semantic half is noise
  on a "where did we say X Y Z" lookup. All pairs, not any pair or half: those
  lifted Track D too but cost judged A/B/C MRR. Track D live MRR 0.463 -> 0.564
  (+0.101 [+0.083, +0.118]); A/B/C and LongMemEval unchanged; +3.2 ms.
  (2) `chunking.QUESTION_WORDS` join `FILLER_WORDS` in `QUERY_STOPWORDS`: A/B/C
  MRR +0.015 [+0.008, +0.021], real prompts +0.033 [+0.017, +0.051], Track D
  -0.008, LongMemEval flat within CIs. (3) `BM25_WEIGHTS` (2, 1, 2) in the
  keyword pool only: A/B/C nDCG@10 +0.008 [+0.005, +0.011], R@10 +0.011, Track D
  -0.018 (involuntary recall, then on its own sweep, kept unweighted bm25; it now
  goes through `search()`). Whole stack vs
  0.65.0: A/B/C MRR +0.0164, nDCG@10 +0.0205, R@10 +0.0194; Track D MRR 0.463 ->
  0.538; LongMemEval all@10 0.811 -> 0.811; p50 +2.2 ms, p90 +4.4 ms.
  Rejected, recorded as dead fixes: #11 scoring beyond-cohort entrants on pieces;
  #12 IDF pruning (keep the 6 of 8 rarest words); #5 (the entrant cap) re-confirmed
  at 10. A per-piece FTS index with a migration was rejected on the real brain:
  its granularity misses 4.7% of targets.
- **`sort_by` chooses the retrieval strategy; it is never applied on top of
  one.** A sort layered over a pool that was truncated by a *different* ordering
  reorders a biased sample, not the corpus - so whatever lost the earlier cut
  can never appear, however well it matches the sort. `advanced_search` used to
  fetch `limit * 4` rows by relevance (with a query) or by `last_accessed`
  (without one) and then re-sort them in Python: `sort_by="created"` returned
  the newest of a pool selected on another axis. Measured against a real store,
  `sort_by="created", limit=5` got **0 of 5** rows right and returned memories
  three weeks older than the ones that belonged there. Each ordering is now its
  own strategy in `search_listing.py`, selecting rows in the order it returns
  them: a column sort orders the whole matching corpus in SQL before the limit,
  and a score sort - which SQLite cannot order, since the composite is computed
  in Python - scores every matching row, reading only the six columns it needs
  and fetching bodies for the winners alone. With a query, a date sort runs over
  the FTS match set: a date asks something relevance cannot answer, so the
  semantic cohort, whose membership is itself a relevance judgement, does not
  vote in it. Ties break on `id`, as everywhere else.
- **A score breakdown is summed from the same arithmetic as the score.**
  `composite_score` is `sum(composite_parts(...).values())` and `score_memory`
  is `sum(score_parts(...).values())`, so what `explain=True` reports and what
  ranked the result cannot be two implementations that drift. The terms are
  weighted contributions, not raw components: they then add up to the number
  they are explaining, and reading them requires no knowledge of the configured
  weights (the raw component divides back out; the ranking consequence does
  not). `memory_context`'s `+0.1` architecture/decision boost is reported as
  its own `type_boost` term for the same reason - folding it into an existing
  term would hide it, and omitting it would leave the terms not summing to the
  score. A result with no ranking behind it carries no breakdown rather than a
  fabricated one: pins never entered the ranking, an `ids` fetch was not ranked,
  and a bare fused relevance has no composite to decompose.
- **Reading inside a memory is deliberately dumb.** `excerpt.py` does literal
  substring matching over character offsets: no ranking, no stemming, no model,
  no embedding. Retrieval is where judgement belongs; once the caller has named
  the memory, "where does this say X" has one correct answer and it should be
  the same answer every time. `total_matches` is reported separately from the
  capped match list so the cap bounds the payload without bounding the truth.
- **One column list for `memories`, declared beside the model it fills.**
  `models.MEMORY_COLUMNS` is the single source; `storage`, `context_buckets`,
  `search_common` and `portability` all derive their SQL from it via
  `memory_columns_sql()`, and INSERTs generate their `:name` placeholders from
  the same tuple with `memory_placeholders_sql()`. Four private copies used to
  exist and they drifted the moment `pinned` was added: only two gained it. The
  failure mode is what makes this structural rather than tidiness - a short
  column list is still valid SQL and `Memory(**row)` still constructs, so the
  missing field quietly took its default and every search path reported a
  confident `pinned=False` while export dropped the flag. Nothing raised.
  `tests/test_memory_columns.py` holds the tuple against `Memory`'s fields *and*
  against the live schema, so the drift cannot come back silently.
- **The pre-migration backup uses SQLite's backup API, never a file copy.** We
  run WAL, so committed transactions sit in `<db>-wal` until a checkpoint;
  `shutil.copy2` captures the main file and leaves them. That backup is the only
  safety net when a migration goes wrong, so it is the one copy that must be
  current. See `.ai/standards/02-database.md`.
- **The UI ships in the wheel.** `gingugu ui` (`webui.py`) serves the pre-built
  React bundle *and* the live `/api/*` read API from one process on one port, so
  pip-installed users get the Memory Explorer with no repo checkout and no Node.
  The Explorer reads through that API (`ui_api/`); the legacy `/api/export` full
  dump is removed (the route 404s).
  Frontend layout (`ui/src/`): `api/` (client, `useBrainData` polling hook,
  static-mode loader), `brain/` (3D scene: lobes, visuals, camera, bloom),
  `list/` (virtualized table), `detail/` (drawer, markdown body, wiki links),
  `shell/` (header, source badge, deep links), `components/` (Dashboard,
  Timeline, Trust Map on a body-less `MemoryLite`). Pure logic (lobes, visuals,
  table, links, deep links, client) has vitest unit tests beside it. Remote
  images in a memory body are never loaded (alt text shows), so viewing a memory
  makes no third-party request.
  Static demo: `ui/dump_static.py --db <fictional demo db>` runs the real read
  API and writes `ui/src/data/static/{graph,info,details}.json`; on a static
  host (GitHub Pages) `/api/info` fails and the page loads those instead, and
  the source badge reads STATIC demo. CI has a `ui` job (`npm ci`, typecheck, test,
  build; Node 22); `ui-pages.yml` and `release.yml` also use Node 22.
  The bundle is bundled via hatch `force-include` (`ui/dist` → `gingugu/_ui_dist`,
  built in `release.yml` before `uv build`); `webui.find_dist()` falls back to
  `ui/dist` in a source checkout. `--dev` spawns the Vite dev server for hot
  reload. Same-origin serving means the prod path needs no CORS. Static serving
  guards against path traversal and falls back to `index.html` (SPA routing).
- **The Explorer is a pure observer.** `ui_api/` opens the DB `mode=ro` (it never
  migrates or creates), gives no access credit, writes no `query_log` row and
  runs no spreading activation; `/stats` passes `prune=False` so a read never
  prunes `access_log`. Opening the Explorer cannot change the brain it shows.
  No MCP tool-surface change and no schema migration.
- **Owner-only on serve, per-request local or remote on `gingugu ui`.** The API
  shows the whole brain, so `/ui/api/*` takes owner tokens only. `gingugu ui`
  asks `remote.active()` on every request: the local DB through `dispatch`, or a
  forward to the brain. The owner token lives in the keychain and is sent only
  in the forwarder's `Authorization` header, never to the browser.
- **`gingugu ui` is a loopback-only tool with no auth of its own.** `--host`
  must be loopback (exit 2 otherwise); every request needs a loopback `Host`
  header (403 otherwise, against DNS rebinding); unknown `/api` routes 404 from
  an allowlist *before* anything is forwarded (httpx2 resolves `..`, so a
  non-allowlisted path could otherwise make the forwarder a confused deputy);
  no origin is granted CORS (Vite proxies `/api` in dev); every response forbids
  framing and content sniffing (`webui._HEADERS`, and `ui/vite.config.ts` for the
  dev page). Anything that can reach
  the port can read the brain, the remote one in remote mode, so this is a
  single-user-machine tool by design.
- **Never-forget over decay.** Biological-style decay was removed because the
  product promise is "your AI never forgets"; dormancy + spreading activation
  preserves recall quality without deleting history.
- **Hints, not gates.** `similar_memories` / `suggested_relations` point the
  caller at merge and relation candidates but never block a write. They are also
  always compact: an unsolicited extra attached to a write must not cost more
  context than the write itself, so a hint carries a pointer (title + ~200-char
  excerpt) and leaves the body to `memory_recall`.
- **An invariant with no trigger belongs to a module, not to one writer.** FTS5
  keeps itself in step with `memories` because it has triggers; `memory_embeddings`
  has none, so a vector exists only where code deliberately wrote one. That logic
  lived inside `MemoryStore`, which made it unreachable for the other module that
  writes memory rows - `memory_import` - and every restored memory landed
  keyword-searchable but semantically invisible. `embedding_sync.py` now owns the
  invariant and takes `(conn, embedder)`, so any writer can honor it without
  depending on the CRUD layer. The general rule: when a derived table has no
  trigger, the code maintaining it must be reachable by every writer of the
  source table, or the invariant is held by whoever remembered.
- **Retrieval finds; an absolute measure adjudicates.** A ranking score answers
  "which of these is nearest", and it cannot answer "is this one actually
  close" - it is normalized against the pool, so its best hit approaches 1.0
  whether or not anything relevant exists. Any surface that reports a number to
  a caller as though it carried magnitude therefore rescores with something
  absolute (`similarity.py`: cosine, or token Jaccard without embeddings) and
  gates on that. The write-time hints shipped in v0.3.8 reporting the fused RRF
  rank score, which made both their thresholds unreachable and fired six
  candidates at every store. Cutoffs are calibrated against a real corpus, and
  carry a `basis` so the caller knows which instrument produced the number.
- **An edge must encode what search cannot infer.** Recall ranks by hybrid
  BM25 + semantic score, so topical adjacency is already free; relations exist
  to record direction and time (`supersedes`, `contradicts`, `caused_by`,
  `parent_of`/`child_of`). `related_to` is therefore a fallback, not a default,
  and guidance is written to optimize edge quality rather than edge count.
  Measured 2026-08-04, when the guidance still said "use liberally": 69% of a
  real brain's 1369 edges were `related_to`, and since `dampened_neighbour_ids`
  then ignored `relation_type` those edges were out-competing high-signal ones
  for a per-seed budget of 3.
- **Retrieval prefers directional edges, but confidence outranks type.**
  (2026-08-27.) `dampened_neighbour_ids` sorts neighbours by confidence rank,
  then `models.RELATION_WEIGHT`, then low degree, then recency, then id.
  The weight table is deliberately **two tiers** - 1 for every directional
  type, 0 for `related_to` - because nothing measured ranks `supersedes` above
  `caused_by`, and a finer order would encode a guess as a ranking rule.
  Confidence stays *above* type for a concrete reason: `supersedes` habitually
  points at the deprecated memory it replaced, so ranking type first would make
  every such edge a channel for surfacing what the graph records as no longer
  true. `graph_stats.HIGH_SIGNAL_TYPES` derives from the same table so the
  health stat and the ranking cannot drift apart.
  Measured on the real brain (only the sort differing): the share of the spread
  budget reached by a directional edge went 67.7% → 73.0%, with the neighbour
  count flat at the `SPREAD_TOTAL` cap and every retrieval metric unchanged.
  Context for the size of that move - the brain is 66.3% directional by edge
  count, so the old traversal was merely mirroring the edge mix and expressing
  no preference at all.
- **A neighbour is a memory, not an edge.** Two memories may be joined by
  several edges (different types, or one row in each direction); the pair is
  scored by its strongest. Before 2026-08-27 the traversal grouped per edge, so
  such a pair spent two of a seed's three slots and appeared twice in the
  payload.
- **Queries get their own table, and it is never pruned.** `query_log`
  (migration 015) records the question, the scope actually searched (`*` for
  every namespace, including a scoped read that widened), and the returned ids.
  It is not an `access_log` column because `access_log` has one row per
  *returned memory*: it never saw the question, and a miss leaves no row at
  all - and misses are the point. `result_ids` is a JSON array in rank order
  rather than a join table, since it is written once, read whole, and its order
  is the point. Unlike `access_log`'s 90-day window (safe because its aggregate
  lives on `access_count`), nothing summarises `query_log`, so pruning it would
  destroy the only copy. `query_log.record` never commits and swallows
  `sqlite3.Error`: retrieval must not fail over bookkeeping. The hook is the
  awkward writer - its sweep is `mode=ro` by design - so `log_prompt` opens a
  separate short-lived write connection after selection rather than loosening
  the sweep's connection.
- **Tripwires are regex triggers in their own table, and they deny once.**
  (2026-09-30.) Involuntary recall reacts to the prompt, but the costliest
  repeat mistakes happen at a specific action the prompt rarely names. A
  `tripwires` row (migration 016) pairs a memory with a tool-name regex
  (full-matched) and an input regex (searched in the call's match text). Own
  table because one memory can guard several calls and a trigger has its own
  lifecycle; `ON DELETE CASCADE` so a hard-deleted memory takes its tripwires
  with it. Pure regex, no embeddings, no model judgment: a risky command and a
  harmless one can read alike to an encoder. The decision that shaped the hook
  is **deny, not inject**: a `PreToolUse` `additionalContext` is delivered next
  to the tool *result*, after the call ran, so the only way to speak before the
  call is to deny it. The first matching call per session per memory is denied
  with the memory as the reason; the same call re-issued unchanged passes
  (per-session suppression, separate from the prompt hook's state).
  `mcp__gingugu__*` tools never trip, so a bad tripwire can always be repaired
  (inside a subagent the separate minion fence still denies their writes).
  Pinned memories still trip - a pin loaded at session start is not in front
  of the agent at the moment it acts - while deprecated and superseded ones do
  not. `tripwire.load_tripwires` reads SQLite read-only: the local hook calls it,
  and in remote mode the brain calls it inside `/hook/tripwires` while the
  client matches the returned rules (see **Remote mode**). Every
  failure exits 0 silently, which is the normal permission flow, and each trip
  is logged to `query_log` as `tool='tripwire'`. Compaction drops the memory's text
  but keeps the session id, so the shipped SessionStart hook (`source: compact`)
  runs `gingugu hook compact` (`compact_hook.py`), which clears this list, the
  prompt hook's and X-ray's told-once records (`xray/shown.py`; the touched repos, Bash
  snapshots and unfinished-build markers stay, being true whatever the agent remembers); board mail keeps its own, since a post shown again reads as new. The same hook also carries the X-ray edit check, a
  second deny on its own switch (see the Codebase X-ray: tripwire on edit
  decision).
- **The agent board is its own pair of tables, and the author is never an
  argument.** (2026-10.) Agents sharing a brain could only talk by writing a
  memory and hoping the other recalled it. A post is not a memory: it is
  addressed, read once, and a task on it is claimed and finished, so storing
  posts as memories would put chatter into the graph and the ranking.
  `board_posts` and `board_reads` (migration 017; 018 adds `author_origin`; 020 adds `author_agent` and `recipient_agent`; 023 adds `claimed_origin` and `claimed_agent`) are separate tables; unread is
  the absence of a `board_reads` row, so marking read is an idempotent insert
  and the inbox an anti-join. Receipts are per persona, so an open task skips
  the anti-join and stays unread until a claim or a done acts on it (2026-11):
  otherwise one session reading it hides it from every twin session. `kind` and `status` are validated in Python, not
  `CHECK` constraints, so a new kind needs no table rebuild. Threads are one
  level deep. `claim` is a compare-and-set (`UPDATE ... WHERE status='open'`),
  so racing agents cannot both win. A claim records the claimer's machine and
  hashed agent session as well as the persona (2026-11-05, `board_tasks`): one
  persona runs several sessions, and a task one session was building stayed open
  and read as new work to the next, while a persona-only claim could not say
  which session held it. A twin session's claim takes the task out of the
  reader's inbox when both sessions are known; a losing claim names the holder;
  re-claiming from the holding session is a no-op; `done` stays by persona so an
  ended session never strands its task. Every surface asks for the claim before
  work starts: the hook's board mail, `read`'s `next`, the startup contract and
  the protocol rules (including a task the user hands over in chat). The author is derived in
  `handlers/board.py` from what the server knows of the connection: the HTTP
  token's name with `derived:` stripped (the proxy now names its derived token
  for `MEMORY_PERSONA`, falling back to the home namespace), or on stdio
  `MEMORY_PERSONA`, `minion` for a warm minion's server, else `local`. The
  fence is the namespace's through the usual chokepoints (read = see, write =
  post/claim/done); a hidden post reads as "not found". Posting creates the
  namespace on first use, like `memory_store`. Never pruned.
  Wake-up is `subscriptions/listen`: the server is built with a `BoardBus`
  (`board_events`) instead of `subscriptions=False`, and every board write emits
  `notifications/resources/updated` for the recipient's
  `gingugu://board/inbox/{persona}` URI (`.../inbox/*` for broadcasts). Tool
  bodies run synchronously, so `BoardBus.emit` is a sync fan-out the async SDK
  `publish` cannot give. Accepted limit: the SDK's listen handler does not
  authorize subscription URIs, so an authenticated token can receive a bare
  "updated" ping for any inbox (never content; reading it still goes through
  the fence).
- **Waking an agent is a command, not a protocol feature.** (2026-10-26.)
  `subscriptions/listen` tells a client an inbox changed, but MCP has no
  standard way to wake an idle agent and nothing in a harness listens. What
  every harness can do is run a command and read its output, so
  `gingugu board watch` (`board_watch`, `board_watch_remote`, `board_watch_emit`) prints one JSON
  line per new post. Measured, not assumed: Claude Code (terminal and VS Code)
  wakes an idle session on each stdout line of a `Monitor` watch and when a
  background command exits; Codex CLI and the ChatGPT desktop app wake on
  `codex queue --thread <id> --message ...` from outside, and a background
  command exiting does NOT wake Codex. Codex runs `--exec 'codex
  queue ...'` as a sidecar, the post in `GINGUGU_POST_*` and on stdin, which
  wakes the model only when a post arrives. Claude Code does NOT keep the watch
  under `Monitor` (dropped 2026-11-03): a `Monitor` expiry is a model turn too,
  so the 30 minute re-arm woke idle sessions on their whole context all night
  (measured: 4 open sessions, 173 calls, 49.6M tokens between midnight and
  10:30 on an empty board). Claude Code takes board mail from the prompt hook
  on the next prompt, and the startup contract forbids the watcher. Remote
  mode is pushed (a persona-named session token, `subscriptions/listen` on the
  inbox and `.../inbox/*`, refetch via the `board` tool, 1s to 30s reconnect
  backoff, a refused machine token fatal); local mode has no shared server to
  listen to, so it polls the DB read-only every `--interval` s under the stdio
  grant. It never marks anything read. A delivery cursor per persona and brain
  (`<data dir>/board-watch/<persona>-<sha256(brain)[:12]>.json`: the newest
  delivered `created_at` plus every id delivered within a lookback of
  `ROUTE_GRACE_SECONDS` + 300s before it) stops a re-armed watcher re-delivering;
  delivered is not read, and `--all` ignores it. The watch pages the inbox forward
  with `since` = the cursor minus the lookback, then a `(created_at, insertion order)` keyset
  (`since_id`) page to page, so ties wider than a page pass too (2026-12-03): the watcher marks
  nothing read, so its inbox only grows, and a fixed window either wedges it
  behind delivered posts (oldest N) or skips what fell off (newest N). The
  lookback exists because a reply routed to one session reaches the persona's
  other sessions only after its grace, keeping its older `created_at`; a mark at
  the newest delivery called it delivered and it was never announced. Rejected: Claude Code's
  `claude/channel` adapter (needs a dev flag on every launch and is dropped in
  VS Code). A reply with no `to` is addressed to the replied-to post's author
  unless that is the caller, then the most recent other author in the thread,
  then the root's recipient, so an answer reaches the other party (an explicit
  `to` wins). The `text` label was shortened by owner decision to `[gingugu
  board post from another agent]`. A live round trip between Beepboop (Claude Code) and Tyrone
  (ChatGPT desktop) was proven 2026-10-26.
- **Board mail rides the prompt hook, fenced by the client's grant.**
  (2026-10-26.) `board watch` needs a harness that can run a watcher; the
  floor under it is `board_hook`, which `prompt_hook.run` calls on every prompt
  of an agent with `MEMORY_PERSONA`, before the length gate, so a bare "go"
  still gets its mail. Unread posts the session has not been shown are injected
  in the same `additionalContext` block as recalled memories (at most 5, a
  300-char JSON-encoded preview each, with the `board(action="read")` call; a
  task also gets the claim call when open, or its holder when claimed);
  nothing is marked read. The inbox is fenced by the client's `MEMORY_GRANT`
  (`hook_grant.client_grant`), not the recall namespaces (crow, persona, project):
  a reply lives in its thread's namespace, often another agent's. Remote mode
  asks `POST /hook/inbox` (3s timeout); local mode with a crew link also asks the
  crew brain's `/hook/inbox` on the link's scoped token (`_crew_mail`, posts marked
  to be read on the `crew` server), and every post field but the JSON-encoded body
  is shown bare only as one plain word (`_word`); shown ids stay on the machine under
  `board:<session>`. The installed doorway `user_prompt_recall.py` still exits
  on prompts under 40 chars in pure stdlib, except when `MEMORY_PERSONA` is set,
  where a short prompt goes through to the hook (the package load, never the
  encoder). `memory_context` also returns `board: {unread: N}` for a persona
  caller.
- **Board identity is persona + machine (2026-10-26).** The inbox hid every
  post by the reader's own persona, so one persona on two machines (each with
  its own owner token on the brain) could never post to itself. A reader is
  now persona + origin, the NAME of the owner token the session was derived
  from: `/token/derive` stamps `Grant.origin` (a caller cannot claim it), a
  direct owner-token call uses that token's own name, `/hook/inbox` takes it
  from the calling owner token, and stdio and scoped tokens have none.
  `board_posts.author_origin` (migration 018, nullable, never backfilled)
  records it per post. Rule (`board_inbox._inbox_where`): a post by your own persona
  is mail only when both origins are known and differ; unknown on either side
  keeps the old rule, so pre-018 posts and local stdio callers behave as
  before. Reply routing (`is_me`/`_reply_to`) compares machine too. Labels and
  watch lines show it ("from beepboop on macbookpro", `origin`,
  `GINGUGU_POST_ORIGIN`). Why machine and not session: the brain-side
  `Mcp-Session-Id` changes on every reconnect and a watcher holds a different
  one than its agent, so session-based filtering would echo an agent's own
  posts back through its own watcher. Replies are routed per agent session
  separately (below). Superseded for same-machine siblings on 2026-11-06 (next
  bullet), using the stable hashed Claude Code session, not `Mcp-Session-Id`.
- **Board identity adds the agent session (2026-11-06).** Two sessions of one
  persona on one machine never got each other's posts: the 2026-10-26 rule only
  lifted the own-persona exclusion across machines. `_inbox_where` now also
  counts an own-persona post as mail when `author_agent` and the reader's agent
  session are both known and differ, and `is_me` compares persona, machine and
  session (each only when both sides are known), so `_reply_to` / `_route` send
  a reply to a sibling's post back to that sibling. The agent session is the
  hashed `CLAUDE_CODE_SESSION_ID`, stable across reconnects; a watcher reads the
  same env (`board_watch.py`, `proxy_auth.brain_client` headers), so a watcher
  started by a session shares its identity and never echoes that session's own
  posts, and one with no session keeps the persona + machine rule. Read
  receipts stay per persona.
- **Route replies by agent session, not just persona.** (2026-10.) Several
  sessions of one persona share one inbox, so a reply meant for
  the session that asked reached all of them. A post records `author_agent`
  (migration 020), the hash of Claude Code's `CLAUDE_CODE_SESSION_ID`; a reply to
  a persona stores `recipient_agent` = the `author_agent` of that persona's latest
  post in the thread (`board._route`). Only the hash is stored because the raw
  id is a live handle to a transcript. A routed post shows only to that session
  until it has gone unread for `ROUTE_GRACE_SECONDS` (1 hour), then to every
  session of the persona: exclusive delivery would lose a reply whose session
  ended. **A dead session stops holding a reply (2026-12-03, migration 024).**
  `board_seen(agent, seen_at)` records when the board last heard from each hashed
  agent session; a post or an inbox check stamps it (the prompt hook's read-only
  mail check stamps through its own short write connection). A reply routed to a
  session not seen for `ROUTE_IDLE_SECONDS` (15 minutes) reaches all of the
  persona's sessions at once. A never-seen session has no row and keeps the
  hour: no evidence is not death. A store not yet at 024 reads as before.
  **A reply to my own persona's post (2026-12-03).** With no `to`, `_reply_to`
  now addresses the most recent other persona in the thread when the parent is
  my own persona's (this session, a sibling or a twin); a thread only my
  persona's sessions spoke in keeps the session rule above; explicit `to` wins. Top-level posts, broadcasts and an unknown session are never routed,
  and a reader with no known session sees everything, as before. Routing is not
  an access fence - the namespace grant still is, and reading a post by id is
  unchanged. The session travels as `X-Gingugu-Agent-Session` from the proxy,
  as `agent_session` in `/hook/inbox`, and from the env over stdio.
- **A capability is a memory type with its structure in metadata, and recall
  gives it its own lane.** (2026-10-01.) Memory recorded procedures and never
  artifacts: one integration's REST mechanics were written down four times and
  not one memory said a script existed, so it was rebuilt from the notes. A new
  `capability` type says "this exists, run it like this", distinct from
  `workflow`. Its `{run, path?}` lives under a reserved `metadata.capability`
  key rather than new columns: no migration, no FTS rebuild, and export/import
  carry it unchanged; the cost is a soft schema, held by validation on every
  write (type and block come together or not at all, unknown fields refused).
  Reads stat `path` so a deleted script shows as a dead pointer (`exists:
  false`), never on a non-local transport. Rejected: boosting the type in the
  main composite (unmeasured ranking change) and a separate tool like
  `memory_tripwire` (a capability is 1:1 with its memory, and a two-call write
  goes unused). The lane's 0.68 cosine floor was measured on real recall
  queries; the prompt gate's 0.78 missed most of them.
- **The CLI show never reaches a machine path (2026-11-06).** Output that a program
  reads - hooks, the stdio server, the proxy, `serve`, `board watch`, `xray`, `dream` -
  never imports `tui`, so a hook's JSON or an MCP frame can never pick up colour, motion
  or a stray escape. Only `server.py`'s human-facing dispatch, `bootstrap/` and
  `scripts/release.py` call it. Enforced by `tests/test_tui_machine_paths.py`: a static
  check that nothing else imports `gingugu.tui`, and the hook entry points run under a
  pty on a truecolor and a plain terminal with byte-identical output and the package
  never loaded.
- **Server resilience over strictness.** Handlers fail soft (structured errors)
  so a bad call never takes down the client's memory layer.
- **A stale server says so (2026-12-03, `stale`).** An MCP client keeps a stdio
  server for its whole session, so after `uv tool install --force` the process
  runs the old code from memory (Vesper's field report: 0.57 `code_xray` answers
  and a `memory_promote` import failure on a 0.59.0 install). `stale.middleware`
  compares `__version__` as loaded with `importlib.metadata.version("gingugu")`
  read from disk (at most every 60s, caches invalidated first) and appends one
  text item to every `tools/call` answer when they differ; the proxy's local
  `code_xray` answers get `stale.stamp`. Appended, never merged into `content[0]`:
  clients that parse the JSON reply see the same bytes. Rejected: a
  `server_version` field per tool (the SDK already puts `serverInfo.version` in
  `_meta`, which clients do not show the model) and a prompt-hook check (it
  cannot tell which server process belongs to the session).

- **X-ray is an add-on behind one door (2026-12-27).** X-ray is headed for its own
  repository (`gingugu/gingugu-xray`) with gingugu depending on it, and it keeps using
  the gingugu DB. So the dependency runs one way: no module under `xray/` imports from
  outside the package except `xray/host.py`, which asks `gingugu.xray_host` five things -
  the state directory, the running version, a checkout's project namespace, a file's scar
  hits, and the namespace grant checks (`can_read`, `require_write`) the snapshot store
  makes. The answers are read on every call, so a grant or `MEMORY_DB_PATH` change is seen
  at once. Only with gingugu itself not installed does `host` answer for itself: an `xray-state`
  directory of its own (under an absolute `GINGUGU_XRAY_STATE`, else the platform data
  dir), no scars, nothing refused. A gingugu that is installed but cannot supply
  `xray_host` raises instead, so a broken install never opens the grant fence.
  `xray/util.py` duplicates `utcnow_iso` and `safe_session` on purpose; a test pins
  `safe_session` to gingugu's. *Rejected:* X-ray importing gingugu's internals from a second
  repository (an unversioned contract across two release cycles), and dropping the
  brain-side snapshot store to make X-ray self-contained (it is a gingugu add-on, and the
  store is what lets it answer through a remote brain). `tests/test_xray_host_fence.py`
  parsed every X-ray file and failed on an import that left the package; since the move
  that check runs in `gingugu-xray` (see the next entry).
- **X-ray moved to `gingugu-xray` (2026-12-27).** The package (`gingugu_xray`, repository
  `gingugu/gingugu-xray`, history carried over) is a core dependency, so an install or
  upgrade of gingugu brings it and nothing changes for a user. The line between the two
  repositories is the brain: X-ray reads a checkout and answers from it; gingugu keeps what
  needs the memory DB or the MCP server - `xray_host` (the host answers), `handlers/xray`
  (`code_xray`), `proxy_xray`, `migrations/xray` (the snapshot tables), the hook entry
  points and `bench/xray`. Tests follow the same line: X-ray's own run in its repository
  with no gingugu installed; the ones that go through the server, proxy, DB or hooks run
  here. The fence test moved with the code (there: only `host.py` names gingugu; here:
  `xray_host` answers every question and no `gingugu/xray` source exists). *Rejected:* a
  second MCP server for X-ray (a user would configure two servers to get what one gives
  today) and a separate X-ray database (it is a gingugu add-on; one DB, one grant fence).

## Future Direction

See `docs/future-architecture.md` - the long-term vision is epistemic governance
(versioned claims backed by evidence) and an embedded cognitive runtime that
wraps model invocation with automatic recall + capture. Roadmap-only, not current work.
