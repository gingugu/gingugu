# 🗺️ Treasure Map — Gingugu Roadmap

> *X marks the spot, but the journey's where the plunder lives.*

---

## Current Status: **Phase 5.75 (The Sextant) Complete — Phase 5.5 Stages 2-4 Next** ⛵

> Shipped and public: **v0.15.0 on PyPI**, **18 MCP
> tools** live, **532 tests passing** (ruff + black clean), CI green on
> Linux and Windows (macOS runs locally before every push). Phases 1-4 (storage, intelligence,
> relations, integration) are done and battle-tested. Phase 5 landed the big
> upgrades: local semantic embeddings (fastembed ONNX + Ollama backend), RRF
> hybrid ranking, the never-forget dormancy + spreading-activation reframe,
> the Memory Explorer UI, and the dogfooding-feedback arc (multi-namespace
> auto-context + compact mode, review hints, suggest-mode dupe scanning,
> save-discipline hook). Phase 5.5 is turning gingugu into a **networked
> brain**: `gingugu serve` (streamable HTTP + Bearer auth) and promotion
> Stage 1 (`gingugu promote`) are live. Phase 5.75 made retrieval quality a
> **measured number**: golden-set benchmark toolset (`bench/`), a recorded
> real-brain baseline, true hybrid retrieval (independent BM25 + semantic
> pools, RRF-fused), and hub-dampened relation traversal. The repo
> **dogfoods itself**.

---

## Phase 1: Foundation (The Hull) 🚢

Build the core storage engine and basic MCP server skeleton.

| Task | Status | Notes |
|------|--------|-------|
| Project scaffolding (`pyproject.toml`, structure) | ✅ | uv-managed, hatchling build, `[project.scripts] gingugu = "gingugu.server:main"`; `handlers/` is a package |
| `.gitignore`, `LICENSE`, `CHANGELOG.md` | ✅ | Repo hygiene — done in Phase 0.1 patch |
| Config loader (env vars from README) | ✅ | `config.py`: all `MEMORY_*` vars; weights normalized (`w_i / Σw`) with defaults fallback |
| Logging setup (stderr only — stdout is MCP transport) | ✅ | `config.setup_logging` → stderr, `force=True` |
| SQLite database module + migrations | ✅ | `database.py`: FTS5 + sync triggers, `PRAGMA user_version`, idempotent `migrate()` |
| WAL mode + foreign keys on connect | ✅ | `journal_mode=WAL`, `foreign_keys=ON`, `busy_timeout=5000` |
| Pydantic data models | ✅ | `models.py`: Memory, Namespace, `StrEnum` types + confidence rank (Relation/Tag deferred to Phase 3) |
| Storage layer (CRUD) | ✅ | `storage.py`: create/get/update/delete + access logging |
| Namespace management | ✅ | `namespaces.py`: get_or_create, list, resolve (auto-detect) |
| MCP server skeleton | ✅ | `server.py`: `MCPServer` (MCP SDK 2.x) over stdio, DI via `ServerContext` |
| Basic `memory_store` tool | ✅ | Verified end-to-end via `call_tool` |
| Basic `memory_recall` tool | ✅ | FTS5/BM25 → normalized relevance score |
| Unit tests for storage | ✅ | 18 tests across database/storage/search (pytest) |
| GitHub Actions CI (ruff + black + pytest) | ✅ | `.github/workflows/ci.yml` — matrix py3.11–3.13 |

**Milestone:** Can store and retrieve memories via MCP protocol.

---

## Phase 2: Intelligence (The Compass) 🧭

Add search ranking, decay scoring, and auto-context.

| Task | Status | Notes |
|------|--------|-------|
| FTS5 full-text search with BM25 | ✅ | `search.py`: candidate pool re-ranked by composite |
| Scoring algorithm | ✅ | `decay.py`: additive relevance×freshness×access×confidence; freshness floored (never-forget), confidence-led weights |
| Dormancy detection (never-forget model) | ✅ | `is_dormant`/`suggests_deprecation` surfaced in stats as `dormant_count` — a resting signal, never a confidence change. Old auto-flagging (`stats.flag_stale`) **removed**; `memory_stats(flag_stale=…)` is a deprecated no-op |
| Spreading activation | ✅ | Recall reactivates relation neighbours (`MemoryStore.touch_many`) — a dormant memory wakes when a related one sparks it |
| `memory_context` tool | ✅ | `context.py`: 3-bucket union + type boosts |
| `memory_search` tool (advanced filters) | ✅ | type/confidence/date/sort_by (tags land in Phase 3) |
| `memory_stats` tool | ✅ | `stats.py`: counts, dormancy, namespaces, cred health |
| Access logging | ✅ | Phase 1 + opportunistic pruning (throttled) |
| Unit tests for search + decay | ✅ | `test_decay.py`, `test_context.py`, `test_stats.py`, search ranking |
| **Credential Vault** | | |
| `credential_services` + `credential_fields` tables | ✅ | Migration v2, isolated from memory tables |
| `keyring` integration for OS-native secret storage | ✅ | macOS Keychain via `keyring` (spike-verified) |
| `credential_store` tool | ✅ | Bundle upsert, secret fields → keychain |
| `credential_get` tool | ✅ | Retrieve bundle; secrets redacted by default, `into` writes one to a 0600 file, `reveal` opt-in |
| `credential_list` tool | ✅ | Non-secret fields + expiry status, no keychain hit |
| `credential_delete` tool | ✅ | Service/field removal + keychain cleanup; `confirm=true` from the agent plus the person's approval (the big-delete gate: Claude Code's permission prompt, any mode), `confirm=false` refuses; omitted, a client that can show a dialog asks; `gingugu credential delete` is the by-hand CLI |
| Expiry tracking in `credential_list` + `memory_stats` | ✅ | active / expiring_soon / expired |
| Unit tests for credential CRUD + keyring | ✅ | `test_credentials.py` with in-memory keyring backend |

**Milestone:** Intelligent retrieval — relevant memories surface automatically with proper ranking. Universal credential vault operational across all workspaces.

---

## Phase 3: Relationships (The Crew) 🏴‍☠️

Memory linking, tagging, and consolidation.

| Task | Status | Notes |
|------|--------|-------|
| Tag system (CRUD + query) | ✅ | `storage.py` set/add/get/load_tags, normalized; tag filter in `search.py` (all-required) |
| `memory_relate` tool | ✅ | `relations.py` RelationManager; 6 relation types, idempotent edges |
| `memory_edges` + `memory_unrelate` tools | ✅ | v0.16.0: enumerate the graph, then retype in place or remove; single or batched reviewed ops, `dry_run` |
| Relationship traversal in search | ✅ | `memory_recall(include_related=True)` appends linked memories (flagged `via_relation`) |
| `memory_consolidate` tool | ✅ | `consolidation.py`: merge / summarize / deduplicate + `keep_originals` |
| `memory_update` tool | ✅ | content/title/confidence/metadata/tags |
| `memory_forget` tool | ✅ | deprecate (default) or `hard_delete` |
| Cross-namespace pattern sharing | ✅ | Delivered in Phase 2 via `memory_context` bucket 3 (verified patterns) |
| Unit tests for relations + consolidation | ✅ | `test_tags.py`, `test_relations.py`, `test_consolidation.py` |

**Milestone:** Memories form a knowledge graph, not just a flat list. — **Done.**

---

## Phase 4: Integration (Setting Sail) ⛵

Polish, configure Windsurf, and make it the default brain.

| Task | Status | Notes |
|------|--------|-------|
| `memory_namespaces` tool (full CRUD) | ✅ | `handlers/admin.py` list/create/update/delete; delete guards `default` + non-empty (cascade opt-in) |
| `memory_export` / `memory_import` tools | ✅ | `portability.py`: JSON of namespaces+memories+tags+relations (excl. credentials); import remaps by namespace name, skip/replace on conflict |
| Windsurf MCP config setup | ✅ | `examples/mcp_config.json` drop-in template |
| Session-start workflow | ✅ | Removed (superseded by `.windsurfrules` memory protocol) |
| Error handling + graceful degradation | ✅ | Every handler try/excepts to a structured error; `ValueError` guards return clean messages |
| Logging + debug mode | ✅ | stderr-only logging; `MEMORY_DEBUG` convenience switch for DEBUG level |
| End-to-end integration test | ✅ | `test_integration.py`: store→recall→context→relate→search→namespaces→export→import→stats→forget over the live tool surface |
| README final polish | ✅ | Status banner, 16-tool table, config + Windsurf sections refreshed |
| First real usage test | ✅ | Caught the implicit-AND recall bug + `memory_context` tag drop + keychain degradation gap |
| Hardening round | ✅ | Concurrency (8 writers, WAL+`busy_timeout`), adversarial input, v2→v3 upgrade migration — 100 passing |
| **Switchover:** dogfood Gingugu in this repo | ✅ | `.windsurfrules` Memory Protocol + `CHANGELOG.md` updated; self-hosting live |

**Milestone:** Fully operational brain, integrated into daily workflow. — **Done: integrated, field-tested, and self-hosting.**

---

## Phase 5: Enhancements (Plunder) 💰

Future upgrades once the core is battle-tested.

| Task | Status | Notes |
|------|--------|-------|
| Local embeddings | ✅ | v0.3.0: fastembed ONNX (`BAAI/bge-small-en-v1.5`), lazy-load, `NullEmbeddingProvider` fallback; v0.3.6 added an Ollama backend (`nomic-embed-text`) |
| LLM-powered consolidation | ⬜ | AI summarizes memory clusters |
| Memory import/export advanced (selective, encrypted) | ⬜ | Builds on Phase 4 export |
| Auto-generate rules files from patterns | ⬜ | Learned preferences → rules (`.windsurfrules`, `.cursorrules`, `AGENTS.md`) |
| Ranking tuning: BM25 relevance weighting | ✅ | v0.3.0: the `normalize_bm25` compression issue (freshness/confidence outranking a more on-topic memory) fixed via RRF (Reciprocal Rank Fusion) hybrid scoring |
| Web dashboard for browsing memories | ✅ | `ui/`: 3D brain (namespace lobes, trust glow) + virtualized list + detail drawer (markdown, wiki links, relations, claims, tripwires), Dashboard, Trust Map (confidence-led, dormancy badge), full timeline view, search/filter, source badge with auto-polling and deep links, fictional static demo on GitHub Pages (3D rebuild unreleased) |
| Tag-based spreading activation | ⬜ | Extend reactivation beyond relation edges to shared-tag clusters |
| Backup/sync strategy | ⬜ | git-backed or rsync |
| Multi-workspace support | ⬜ | Multiple IDE/agent instances |
| Multi-namespace auto-context + compact mode | ✅ | v0.4.0: one `memory_context` call loads many namespaces deduped; `compact` returns title + excerpt. Context loads refresh dormancy without inflating `access_count` |
| Review hints for point-in-time memories | ✅ | v0.4.0: `staleness.py` flags open-PR/waiting-on phrasing (14-day gate) + passed expiry dates on every read surface; `memory_stats` review sweep. Advisory only |
| Suggest-mode near-dupe scanning | ✅ | v0.4.0: `memory_consolidate` without ids = read-only pairwise-embedding cluster scan (0.9 threshold, tuned on a real brain), title fallback |
| Save-discipline Stop hook (`.claude` kit) | ✅ | v0.4.0: blocks a stop once per session when real work happened but nothing was saved |
| `gingugu init` one-command bootstrap | ✅ | v0.5.0: installs the Claude Code hook kit (SessionStart contract auto-inject + Stop save-discipline + `/sink-the-ship`) with a non-destructive `.claude/settings.json` merge; `--client` writes a Windsurf/Cursor/Cline rules file. Ships the hook-based install users couldn't get from copy-paste docs |

**Milestone:** The brain becomes genuinely smarter over time.

---

## Phase 5.5: The Crow's Nest — Networked Brain 🐦‍⬛

The hard split between per-dev **local brains** (organic capture during real
work) and a shared **central brain** (deliberate collection), joined by the
promotion loop: harvest each developer's durable knowledge before it dies in
their head. Cold-crawl breadth is the seed; promoted organic gold is the moat.

| Task | Status | Notes |
|------|--------|-------|
| `gingugu serve` - streamable HTTP + Bearer auth | ✅ | Same server over the network; self-persisting token, `/healthz`, `MEMORY_CREDENTIALS_ENABLED=false` for shared instances |
| Scoped serve tokens: `gingugu token add/list/revoke` | ✅ | Per-client Bearer tokens with per-namespace `read`/`write` grants, enforced at the store chokepoints (not-found, never forbidden); whole-brain and credential tools closed to scoped tokens; hashed at rest, revocation without restart. Owner token unchanged. v0.19.0 |
| Promotion **Stage 1**: `gingugu promote` | ✅ | MCP client (server stays a pure store). Exclusion filter (verified, minus episodic/personal tags, minus secret-looking content), provenance stamp, idempotent re-runs, read-only on source |
| Promotion **Stage 2**: consolidate near-dupes into one canonical memory with `contributors[]` | ⬜ | Dupes from multiple devs = single source of truth + independent confirmation strengthens trust |
| Promotion **Stage 3**: conflict detection → human-reviewed `contradicts` edges | ⬜ | Small local LLM judge (Ollama), never auto-overwrite |
| Promotion **Stage 4**: wire the source side to the real local brain | ⬜ | Today's flow is verified across two local serve instances |
| Repo-ingestion agent (cold-seed central with org breadth) | ⬜ | External agent speaking MCP - no repo parsing inside the server |
| Data-ownership decision before hosting real work knowledge | ⬜ | Personal vs company infra, or scrubbed/synthetic seed |

**Milestone:** Tribal knowledge survives the person who learned it.

---

## Phase 5.75: The Sextant — Measured Retrieval ⚖️

Retrieval quality is tracked as a measured number. Prompted by the
2026-07-17 temporal-knowledge-graph peer review: before any graph work is even
considered, measure where current recall stands — on real data, with
hard math. **Design law: truth status and quality scores are hard-calculated,
never LLM-derived. No LLM-as-judge, ever.**

| Task | Status | Notes |
|------|--------|-------|
| Golden-set benchmark toolset (`bench/`, dev-only, not shipped in the wheel) | ✅ | Questions → labeled relevant memory IDs; deterministic runner computing Recall@K, MRR, precision, context-token cost. Two tiers: committed synthetic fixture for CI regression + local run against the real brain (gitignored golden set under `bench/local/`) for ground truth |
| Real-brain golden set (self-labeled) | ✅ | 30 questions (7 multi-memory) labeled by the brain's owner (Beepboop) against ~623 real memories; human spot-checks a sample. Lives in gitignored `bench/local/` |
| Baseline report on current recall | ✅ | 2026-07-18, real brain: **recall@5 = 1.000 on all 30 questions** (both hybrid and BM25-only) — candidate retrieval is not the failure mode at this brain size. The gap is rank-1 precision: hybrid MRR 0.811 / recall@1 0.578 vs BM25-only MRR 0.740 / recall@1 0.467. Embeddings buy +0.07 MRR on singles but slightly hurt multi-memory ranking. Targets for RRF + hub-dampening work: MRR and recall@1, not recall@k |
| True hybrid retrieval (independent BM25 + vector candidate pools → RRF over union) | ✅ | 2026-07-18: semantic pool pulled independently over the filtered corpus; BM25 candidates never displaced; semantic-only entrants join above a benchmark-tuned 0.55 cosine floor (≤ limit/2). Real-brain result vs baseline: MRR 0.811 → **0.828**, recall@1 0.578 → **0.611**, recall@10 1.000 held; one multi-memory question's secondary hit now sits at rank 6–10 (recall@5 0.983). `search.py` split into engine + `search_common` + `search_filters` |
| Hub dampening in spreading activation | ✅ | 2026-07-18: `include_related` extras + spreading activation share one budgeted neighbourhood (`dampened_neighbour_ids`): ≤3 neighbours per seed by confidence → low degree → recency (deterministic), ≤10 total. Real-brain measurement (30 golden questions, 10 seeds each): mean extras 18.9 → 9.9, extra payload ~9.4k → ~4.8k tokens, worst case 29 → 10. Seed retrieval untouched |

**Milestone:** Every ranking change ships with before/after benchmark numbers.
The graph question ("would an entity graph improve recall?") is answerable
with data. — **Done: all Phase 5.75 rows complete (2026-07-18).** Baseline
recall@5 hit 1.000 on every golden question; true hybrid lifted MRR
0.811 → 0.828 and recall@1 0.578 → 0.611; hub dampening halved the
`include_related` payload.

**Explicitly parked** (per the 2026-07-17 peer review): temporal/entity
knowledge graph, assertions, `knowledge_*` tools, bi-temporal modeling. Stays
in the architecture conversation, not on the roadmap, until benchmark data
argues for it.

---

## Phase 6: Cognitive Runtime (The Captain's Chair) 🧭

> *Vision detailed in [`docs/future-architecture.md`](future-architecture.md).*

The reframe from "memory database" to "persistent cognitive runtime
for agents." Crystallized after an external architectural review on
2026-06-14. Phase 6 is multi-release work, not a single sprint.

| Task | Status | Notes |
|------|--------|-------|
| **True hybrid retrieval** (independent BM25 + vector candidates → RRF) | ↗ | Moved to Phase 5.75 |
| **Migration auto-backup** (`memories.db.bak-before-vN`) | ✅ | Shipped in v0.3.2 |
| **Access-weight reinforcement-loop fix** (log-scale or cap) | ✅ | Already in place — audited in v0.3.2 (log-scaled with saturation at 50; spreading activation does not increment access_count) |
| **Typed JSON metadata validation** | ✅ | Shipped in v0.3.2 |
| **Structured provenance** on every memory | ⬜ | `created_by`, `client`, `model`, `session_id`, `evidence[]`, `user_confirmed` |
| **Memory-layer discriminator** | ⬜ | episodic / working / semantic / procedural |
| **Proposal flow** for non-trivial claims | ⬜ | Agent proposes → governance accepts/quarantines/rejects → commit with audit trail |
| **Memory packet recall format** | ⬜ | Returns `{claims, hypotheses, procedures, warnings}`, not flat list |
| **Embedded runtime SDK** (`brain.run(model, message, ...)`) | ⬜ | Auto recall + capture around model invocation; MCP becomes one adapter |
| **Property-based + failure-injection tests** | ⬜ | Hypothesis for adversarial inputs; chaos for keyring/disk/migrations |
| **Retrieval evaluation corpus** (Recall@K, MRR) | ↗ | Moved to Phase 5.75 — the golden-set benchmark toolset |
| **Credential vault per-service policy** + interactive approval | ⬜ | Closes the agent-mediated retrieval gap documented in `SECURITY.md` |
| **Convergence with ForgeSmith** (epistemic + execution loop) | ⬜ | The bigger product story |

**Milestone:** Gingugu graduates from "MCP server for AI memory" to
"persistent cognitive runtime that agents wake up inside."

---

## Decision Log

| Date | Decision | Rationale |
|------|----------|-----------|
| 2026-04-08 | Python + SQLite + FTS5 | Local-first, zero-config, fast, extensible |
| 2026-04-08 | Single DB with namespaces | Simpler than per-repo DBs, enables cross-repo patterns |
| 2026-04-08 | MCP stdio transport | Native MCP integration, no HTTP overhead |
| 2026-04-08 | Auto-context on session start | Zero-friction memory retrieval |
| 2026-04-08 | Go big from v1 | Full feature set: decay, relations, consolidation, auto-context |
| 2026-04-08 | Storage at ~/.local/share/gingugu/ | XDG standard, portable |
| 2026-04-12 | Additive scoring (not multiplicative) | Predictable, tunable, survives missing factors — see architecture.md |
| 2026-04-12 | Hand-rolled migrations via `PRAGMA user_version` | Alembic is overkill for single-file SQLite |
| 2026-04-25 | Credential vault: service bundles with `keyring` | Secrets in OS Keychain, metadata in SQLite; fully isolated from memory search/context |
| 2026-04-25 | Global-only credentials (no namespace scoping) | Creds should be universally available across all repos |
| 2026-04-25 | `is_secret` field-level flag (default true) | Lets `credential_list` show URLs/usernames without hitting Keychain |
| 2026-05-02 | Verified FTS5 + keyring spikes before building | De-risked the two external integrations; both passed against SQLite 3.50 / macOS Keychain |
| 2026-05-02 | Pin `mcp>=1.25` (resolved `1.27.2`); use FastMCP | FastMCP stdio API is stable across 1.x→2.x; `uv.lock` pins the exact build |
| 2026-10-18 | Move to MCP SDK 2.x (`mcp>=2.3,<3`, `MCPServer`, httpx2) | 1.x is maintenance-only; tools are registered `async` so they stay on the event loop with the thread-bound sqlite3 connection, and `inbound.middleware` replaces the removed `request_ctx` |
| 2026-05-02 | `StrEnum` for type/confidence, `datetime.UTC` | Cleaner than `(str, Enum)`; both stdlib 3.11+ (our floor) |
| 2026-05-02 | Handlers register via `ServerContext` DI | Avoids module-global singletons; keeps handler modules testable + under 300 lines |
| 2026-06-04 | Rebrand to **Gingugu** | Unique, memorable, available everywhere (GitHub/PyPI/NPM/.com) |
| 2026-06-04 | Drop migration shims pre-launch | Dead code for every public install |
| 2026-07-18 | **Benchmark before graph** — no temporal/entity graph work until golden-set data argues for it | Temporal-KG peer review (2026-07-17): graph-improves-recall unproven (5/10), 75% bloat risk if rushed; prove retrieval value first, then earn the complexity |
| 2026-07-18 | **Design law: truth status is hard-calculated math, never LLM-derived** | Confidence, ranking, decay, contradiction, and benchmark grading stay deterministic. No LLM-as-judge; AI assumption is not math |

---

## Risk Register

| Risk | Impact | Mitigation |
|------|--------|------------|
| DB corruption | High | WAL mode, regular backups, graceful error handling |
| Memory bloat (too many entries) | Medium | Consolidation + deduplication (never time-based forgetting — robot brains keep everything) |
| FTS5 relevance quality | Medium | BM25 tuning, fallback to exact match |
| MCP server crash kills the assistant's flow | High | Robust error handling, never panic |
| Outdated memories mislead AI | Medium | Confidence/trust system + explicit `memory_update`/`memory_forget` (time never auto-demotes) |
| Keychain access failure (locked, missing) | Medium | Graceful error: return metadata without secrets, log warning |
| Credential expiry missed | Low | `credential_list` + `memory_stats` surface expiry; user responsible for rotation |
| Concurrent multi-process writes (multiple workspaces) | Medium | WAL mode + `busy_timeout` + retry on `SQLITE_BUSY`; single-writer serialization is expected, not an error |
| Misconfigured scoring weights (don't sum to 1, or all 0) | Low | Config loader normalizes `w_i / Σw`; falls back to defaults with a warning if `Σw==0` |

---

*Next action: the central brain on the Pi - one brain, several clients, each
on its own scoped token - then warm minions on the same grant model. Gingugu is
public, self-hosting, and shipping.*
