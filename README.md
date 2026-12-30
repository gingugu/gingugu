<p align="center">
  <img src="https://raw.githubusercontent.com/gingugu/gingugu/main/docs/logo.svg" alt="Gingugu logo" width="160">
</p>

# Gingugu

**The brain your coding agents share.**

One brain. Every agent. Every session.

Gingugu runs locally. Deterministic rules, not an LLM, decide how memories
rank. It is an open-source MCP server and one SQLite file on your machine,
holding what your agents know, what they understand about the code, what past
work taught them, the rules they work under, and the messages they leave each
other — across sessions, repos, and projects. No cloud, no API keys, no
telemetry.

🌐 **[gingugu.com](https://gingugu.com)** — the tour, with live demos of
spreading activation and the Codebase X-ray.

[![Python](https://img.shields.io/badge/python-3.11+-blue.svg)](https://python.org)
[![MCP](https://img.shields.io/badge/protocol-MCP-green.svg)](https://modelcontextprotocol.io)
[![SQLite](https://img.shields.io/badge/storage-SQLite-orange.svg)](https://sqlite.org)
[![License](https://img.shields.io/badge/license-MIT-purple.svg)](https://github.com/gingugu/gingugu/blob/main/LICENSE)
[![Glama](https://glama.ai/mcp/servers/gingugu/gingugu/badges/score.svg)](https://glama.ai/mcp/servers/gingugu/gingugu)

<p align="center">
  <img src="https://raw.githubusercontent.com/gingugu/gingugu/main/docs/screenshots/explorer-brain.jpg" alt="Memory Explorer: the 3D brain, one lobe per namespace" width="800">
</p>
<p align="center">
  <img src="https://raw.githubusercontent.com/gingugu/gingugu/main/docs/screenshots/explorer-dashboard.jpg" alt="Memory Explorer: the dashboard" width="800">
</p>
<p align="center"><em>The Memory Explorer on demo data. <a href="https://gingugu.github.io/gingugu/">Try the live demo</a>.</em></p>

---

## 📋 Table of Contents

- [Why Gingugu](#why-gingugu)
- [FAQ](#faq)
- [Features](#features)
- [Architecture](#architecture)
- [Setup](#setup)
  - [Configure Your MCP Client](#configure-your-mcp-client)
  - [Configure Your AI Agent](#configure-your-ai-agent)
- [Memory Explorer UI](#memory-explorer-ui)
- [Configuration](#configuration)
- [Usage](#usage)
- [Development](#development)
- [Troubleshooting](#troubleshooting)

---

## Why Gingugu

Every session with an AI assistant starts from zero. The decisions you made
yesterday, the bug you fixed last week, the reason the auth code is shaped the
way it is — gone. You explain it again, or the agent guesses.

Gingugu is the **brain your agents share**, reached over MCP and brought to
them by hooks. Memory is where it starts, and it is one of five things the
brain does:

| Pillar | What it covers | In Gingugu |
|--------|----------------|------------|
| **Memory** | What an agent knows | Typed memories in namespaces, linked by typed relations; hybrid search; the right ones surfaced at session start, on a prompt, or before a tool call |
| **Understanding** | What it understands about the code | Codebase X-ray: the import graph, what a change reaches, who calls a function, which files change together |
| **Experience** | What past work taught it | Scar tissue (the bugs and decisions that name a file arrive when it is read), memories that supersede older ones, state claims that close themselves, a dream pass that proposes links, tags and pins for you to accept or reject |
| **Governance** | How it behaves | A session-start contract, tripwires that halt a tool call a memory warns about until the agent has seen the warning, a stop hook that checks real work got written down, confirmed deletes, scoped tokens, a vault that keeps secrets out of the context |
| **Coordination** | How agents work together | The agent board, a central brain every machine can share, crew mates with a commons of their own, warm minions for subagents |

The same product, by the names its parts go by:

| Part | What it is |
|------|------------|
| **Brain** | The memory engine: storage, the relation graph, search, scoring, context (`memory_*` tools) |
| **X-ray** | Static code understanding (`code_xray`, from the bundled [`gingugu-xray`](https://github.com/gingugu/gingugu-xray) package) |
| **Dream** | The dream pass over the relation graph (`memory_dream`): it proposes links, tags and pins; you accept or reject |
| **Guard** | The hooks and gates that govern behaviour: session contract, tripwires, stop hook, confirmed deletes, and the credential vault |
| **Crew** | Agents working together: the board, `gingugu serve`, `gingugu crew`, `gingugu promote` |
| **Explorer** | The read-only Memory Explorer UI (`gingugu ui`) |

The tools work in any MCP client. The hooks (session contract, involuntary
recall, tripwires, stop hook, X-ray on read and edit) are wired for Claude
Code; Windsurf, Cursor and Cline get the memory protocol as a rules file.

Memory comes in three layers, loaded in this order: **crow**, shared across
every project (your rules, preferences, lessons); an optional **persona**, one
agent's own reflections; and a **project** namespace per repo (decisions, bug
history, deploy quirks).

### How it is built

The design calls behind it, each a property of the code:

- **One file, your machine.** Memories, the full-text index and the embeddings
  live in one SQLite file. Embeddings run locally (fastembed, or your own
  Ollama). A shared brain is optional: `gingugu serve` behind your own scoped
  tokens.
- **No AI decides what is true.** Ranking is arithmetic you can read, with a
  per-hit score breakdown on request. The dream pass is PageRank and label
  propagation, and it only proposes — you accept or reject.
- **Dormant, never deleted.** Untouched memories rest; recall wakes them.
  Nothing is removed on its own: it takes an explicit call you confirm — a hard
  forget, a merge that drops the originals, a namespace delete, or an import
  that overwrites.
- **Memory comes to the agent.** Hooks do the remembering: a session-start
  contract, involuntary recall, tripwires, and a stop hook that checks real
  work got written down.
- **It knows when it might be stale.** State claims ("PR #10 open") are
  tracked apart from the prose, point-in-time notes get review hints, and a
  newer memory that records the outcome closes the older claims by itself.
- **Works where you work.** Any MCP client; `gingugu init` wires Claude Code,
  Windsurf, Cursor, and Cline. Subagents get a fenced, pre-loaded slice of the
  brain.
- **Secrets stay out of the context.** The vault is your OS keychain, and
  `credential_get` can write a secret into a 0600 file and hand the agent only
  the path.

### The protocol ships with it

Storage is the easy half. A memory server that an agent never writes to is an
empty database, and an agent left to its own judgement will save almost
nothing worth keeping — the failure mode isn't retrieval, it's discipline.

So Gingugu ships the discipline too. `gingugu init` wires a repo in one
command and installs a **SessionStart hook** that injects the memory protocol
at the top of every session: load these namespaces, check memory before asking
a question already answered, save at the moment of observation rather than
batching to the end, build a relation only when it records something search
cannot infer. There is no rules file to paste and nothing to remember to do —
the harness runs it whether or not the agent feels like it. A **stop hook**
then checks that a session with real work in it actually wrote something down.
Three more hooks bring memory to you: **involuntary recall** surfaces what your
prompt woke, **tripwires** stop a tool call that a memory says must not be
missed, before it runs, and **warm minions** hand a subagent a fenced,
pre-loaded brain of its own. Agents sharing a brain can also leave each other
posts on the **agent board** (`board`), which is not memory: addressed, read
once (a task stays up until it is claimed or done), never ranked. Claude Code gets a post with your next prompt; `gingugu board watch` wakes an idle Codex agent when one arrives.
**Codebase X-ray** (`code_xray`, from the bundled [`gingugu-xray`](https://github.com/gingugu/gingugu-xray) package) maps a repository's import graph - Python,
TypeScript/JavaScript, Go, Rust and Terraform (a Lambda's `.tf` file leans on the handler code it deploys,
and `.tftest.hcl` files are its tests): before an edit, an agent asks what the change
reaches and which tests to run, and which files the rest of the code leans on. It reads your checkout on your machine, even when the
brain is remote, and rebuilds itself whenever the code changes. The tool hook also
tells the agent what an edit reached: right after an edit of a source file (Python, TypeScript/JavaScript, Go, Rust or Terraform) it names the
callers in other files of the functions the edit touched and the tests nearest them, and
after an edit that removes a key (`"status"`, a keyword argument, an object key) it lists
the files that still read it, as text matches rather than import edges, and
it stops an edit only when it is blind - a file other files import that the agent never
read this session. After a shell command it says what the source files it wrote reach,
and a
read hook brings a map on arrival: the first read into a repo adds an overview of
it, and each file read adds that file's neighbourhood (who imports it, what it
imports). For an agent that never fires those hooks, `gingugu xray brief` (or
`code_xray` with `action: "brief"`) hands it the same map of a task: the changed
files by rank and what they reach. A board post that names a range (a line of
its own, `xray: main..feature/x`) arrives with that brief, rendered on the
receiving machine from its own checkout. The line can name the repo first
(`xray: acme/widget main..feature/x`), so a receiver running somewhere else finds
its checkout of it; with none, it gets one line naming the
`gingugu xray brief --range` to run in the repo. The same hooks add **scar tissue**: when
an agent first reads a source file, or is stopped before a blind edit of one, the
memories of the repo that name that file (the bugs, decisions and architecture notes it
has cost before) arrive with it, top three by weight. In a Python, TypeScript/JavaScript, Go or Rust repo the X-ray also sees
functions, not just files: the edit tripwire names the definitions an edit lands in
and who calls them, a file read names its most-called definitions, and `code_xray`
with `action: "callers"` lists one function's callers and everything that reaches it
by call. A function handed around as a value counts its user as a caller, and a call on a repo interface
counts for each implementer (marked `by_interface`). Call counts are a lower bound - a call it cannot prove is counted, never
guessed. A method inherited from a base class in another file, and a call through a field whose
type the code states (`self.store.save()` with `store: Store`), are followed. The X-ray also reads the repo's git history as a second graph: `code_xray`
with `action: "history"` (or `gingugu xray history`) names the hotspots - load-bearing
files that keep changing - and the files that change together, flagging the pairs where
neither imports the other, the dependency no import line shows. Tracked files outside the import graph (YAML, HCL) are ranked by churn x authors in their own `others` list and coupled like any other file. A file read names its
top three such partners. `action: "blindspots"` (or `gingugu xray blindspots`) lists the
imported files no test imports or is named for, by reach over the number of people who
have touched them: where a change would go furthest with the least review.
`action: "docs"` (or `gingugu xray docs`) turns a runbook's path mentions into a map: which
docs cite a file, in this repo and in the sibling checkouts beside it, so a change names the
runbooks worth re-reading. A path counts only when it resolves to exactly one file; the brief
adds the docs that cite the changed files, and the docs still citing a deleted or renamed one.
`action: "links"` (or `gingugu xray links`) finds the wiring no import shows: which other checkouts on
this machine lean on this repo, and what it leans on, by the hosts, routes, images, packages, tables,
CI checkouts, git-sourced Terraform modules and `repo@sha` cites the code already names. Nothing is declared in any repo. Each link
carries the file and line that shows it, and is certain only when exactly one other repo provides the
name; anything looser is kept and flagged. With files it adds who outside leans on them and the ripple
across repos, and the brief gains `Other repos leaning on these files`. A repo named outright (a
hyphenated name, `owner/name`, or a GitHub URL) counts as a whole-repo link flagged `named`, and the
read hook and edit note name the outside files leaning on the file you are touching. Generated code
(EF migrations, designer files, protobuf and the like) is skipped, and `gingugu xray links --warm`
fills every checkout's cache up front.
`action: "env"` (or `gingugu xray env`) does the same inside one repo for environment variables:
the files that read `DB_URL` and the compose file, manifest, workflow, Dockerfile, Terraform `environment` block or env-named map or example
template that sets it, with the names read but set nowhere here, or set but read nowhere, first.
Names and line numbers only; a real dotenv file is never opened. A Python name read through a
module constant or a same-file wrapper counts; names only tests touch are counted, not listed.
`action: "tables"` (or `gingugu xray tables`) does the same for database tables: nothing imports
`orders`, so it lists the files that query a table and the migration, schema file or model that
defines it, with the tables defined nowhere here, dropped but still used, or used nowhere first.
Columns and ORM use through model classes are out of scope (the import graph covers the latter).
SQL in a Python, JS, Go or Rust comment is ignored, a table used only in the file that defines it is flagged `used only
where defined`, and test-fixture tables are counted, not listed.
`action: "deps"` (or `gingugu xray deps`) puts third-party packages on the map: it reads
`pyproject.toml`, `requirements*.txt`, `package.json`, `go.mod` and `Cargo.toml`, and lists each package with where
it is declared and which files import it, load-bearing first, with the packages imported but not
declared, dev dependencies that source imports, and packages declared but imported nowhere on top.
A package used without an import (a `package.json` script, a pytest plugin, a `[tool.x]` or
`x.config.*` config, an `@types/x` pack, a stylesheet `@import`) is not flagged and shows `used_as`;
`[build-system].requires` are build dependencies, never flagged.
With `files`, the packages each file imports. It also reads the lockfiles (`uv.lock`,
`package-lock.json`, `pnpm-lock.yaml`, `go.sum`): each package gets its locked versions and how many
packages it pulls in, and an undeclared import the lock provides names the packages that bring it in
and how deep. With `symbol` set to a package (`gingugu xray deps --package requests`) it answers
"if this package is compromised, what can it reach here?": the declared packages that carry it in,
the files importing any of them, the entry points whose call graph reaches those files (nearest
first, with the path), and the sinks, env vars and tables inside them. Without `symbol`, each
package also counts the entry points that reach its importers. Code a package runs at import has
the whole process's reach, so this is where it sits on the graph, not a limit on what it can do.
The hooks use it too: a file's first read lists its packages (undeclared ones first), an edit that
adds an import declared nowhere, one riding on another package's dependency or a dev dependency
used by source says so, and an edit to a manifest that drops a dependency the code still imports
or changes a version constraint names who imports it. Each file's imports are cached, so a
repeat `deps` call re-scans only what changed.
`action: "surface"` (or `gingugu xray surface`) is the attack-surface map: every entry point (an
MCP tool, an HTTP route, a CLI command, a queued task, a script's `main`, an AWS Lambda handler) with the dangerous calls
it may reach through the call graph - command execution, code evaluation, deserialisation, SQL built
at runtime, file writes, secrets, network calls and database tables - most dangerous and nearest
first, each with the shortest path (branch conditions are not evaluated, and an entry with none reads `no path to a sink found (reach may be incomplete)`), then the sinks no entry reaches. Python, TypeScript/JavaScript,
Go and Rust, and the Lambdas and modules Terraform deploys; test files left out; `files` narrows it to the entries in them or reaching into them. The
call graph is a lower bound and a listed path says the code can get there, not that outside input
does. Entries are named by what they answer to (`http POST /users`, an MCP tool name, a CLI command), including router prefixes mounted in other files. A Python route may be a string constant (same file or imported), a constant plus a literal, or a key of a route-table dict a function returns; a stdlib `http.server` `do_GET` handler is an entry. A file's first read adds a `Surface:` line, and an edit says when it makes a sink reachable from an entry point; `MEMORY_XRAY_SURFACE=off` silences both. Sinks come from a fixed list per language, and nothing else is stored. A call that leaves the repo is followed into the dependency, up to three packages deep: the copy the repo has installed (its virtualenv, `node_modules`, Go's module cache or `vendor/`, Cargo's registry, `.terraform/modules`), else the one sibling checkout that is that project. Source only, nothing is imported or run; a sink reached there is marked `beyond`, calls that could not be followed are counted, `MEMORY_XRAY_BEYOND=off` keeps the map inside the repo and `=names` follows without printing another package's name, version or path.
`action: "unused"` (or `gingugu xray unused`) lists definitions outside tests that nothing calls and no
code mentions by name, each labelled `dead`, `tests only` or `maybe external` (a public or decorated
method a library may call, a method of a class handed to external code, or a class subclassing a
library class) with the text references found; names mentioned in code and decorated definitions are
counted, not listed. A public TS method in a private package whose class has only in-repo bases is
`dead`; TS constructors, framework conventions, generated files and docs snapshots are skipped, and a
test's comments are not a use. The call graph is a lower bound, so these are candidates to inspect,
not verdicts. On a repo whose code passes the text scan's size or time limit, the names it
could not check are `unchecked` (never called dead) and the answer says `complete: false`.
`action: "importers"` gives a file's direct importers and direct imports from the snapshot, paged by
`limit`/`offset`, and `overview` also lists `test_only`: code that tests reach and no entry
point does. Any action takes `summary: true` to return only its scalars, totals, text, caveat,
freshness and snapshot.
`action: "variants"` (or `gingugu xray variants`) compares the files tracked by sibling checkouts that are flavours of this repo (`app-us`, `app-gov`, `app-eu`), found by name, and reports drift as changed lines over lines, with the files that differ most and the files only one side has. Only names and counts are reported; no file content leaves the machine.

`action: "drift"` with a `range` (or `gingugu xray drift --range main..HEAD`) says what a change did to the architecture: new, broken and grown import cycles, files entering or leaving the top ranks, the first dependency between two areas, and which files gained importers. `A..B` compares the merge-base with B; a single ref compares it with your working tree. Past commits are read from git objects, never checked out, and the answer is computed on your machine.
`action: "routes"` (or `gingugu xray routes`) joins the routes this repo serves to the calls that
reach them: nothing imports a route, so a frontend's `fetch('/api/users')` and the handler that
answers it never meet in the import graph. It lists the routes each file serves with who calls
each, and the calls each file makes with what serves each, and without `files` every route by its
callers with the calls served nowhere here first. The join follows a router's rules (a complete
route matches only its exact shape, the most specific route wins, then the server nearest the
caller), and a path inside a URL to another host never joins. A file's first read adds a `Routes:`
line (which also marks a call served nowhere here when the map is trustworthy), and an edit says when it adds a call served nowhere here or stops serving a route other files
still call; `MEMORY_XRAY_ROUTES=off` silences both. How many routes it finds depends on which
frameworks the surface map reads routes from: FastAPI, Starlette, Flask (blueprints, flask-restx
and flask-restful resources), Django (`path`, `re_path`, class-based views, DRF routers),
Express, Koa, Fastify, Hono, NestJS, Next.js app-router `route.ts` files, and Go's `net/http`,
gin, echo and chi
(groups and group closures included), and Rust's axum, actix-web and rocket.

That is the part that makes the memory worth having, and it is in the box.

### Retrieval quality

Hybrid retrieval (BM25 over FTS5 + local embeddings, fused with Reciprocal
Rank Fusion) measured with the in-repo [`bench/`](https://github.com/gingugu/gingugu/blob/main/bench)
toolset — **MRR 0.828, recall@1 0.611, recall@5 0.983**.

Measured over 30 labeled questions against a real working brain (~1,100
memories), not a public benchmark suite, so read it as a regression baseline
for this workload rather than a cross-product comparison. That 30-question set
is the earlier benchmark: bench v2 (log-mined and judged, about 1,400 questions)
is the current one, and `docs/architecture.md` carries its numbers. The runner is
deterministic and committed, so you can point it at your own store and get
your own numbers: `python -m bench --help`.

The benchmark can also **build its own labeled question set** from your store
(`python -m bench --db <store> --generate-probes <out>`), by picking questions
whose answer is provable rather than hand-judged: a phrase that occurs in
exactly one memory has exactly one correct answer. That gives you a golden set
sized to your own brain without labeling anything by hand, and it stays local.

Where this goes long-term — federated, org-wide agent memory — lives in
[docs/enterprise-vision.md](https://github.com/gingugu/gingugu/blob/main/docs/enterprise-vision.md).

---

## FAQ

<details>
<summary><strong>Why not just use Claude Projects / Cursor @memories / Windsurf Memories?</strong></summary>

Those are great if you live in one tool. The moment you switch between
Claude Code in the morning and Cursor in the afternoon, the memory is gone.
Gingugu's memory follows you across every MCP client, lives on your machine,
and is programmable (24 tools, structured types, relationships, confidence
levels). The built-ins are convenience features. Gingugu is infrastructure.

</details>

<details>
<summary><strong>Why SQLite + FTS5 instead of a vector database?</strong></summary>

Both, actually. **We do hybrid retrieval out of the box:** BM25 over FTS5 +
local semantic embeddings, fused with Reciprocal Rank Fusion. No vector DB
server required.

Why this stack:
1. **No deployment.** One SQLite file holds memories, FTS5 index, *and*
   embeddings. No Postgres, no Pinecone, no Chroma server.
2. **Two embedding backends — pick one:**
   - **fastembed** (default) — ONNX-based, no PyTorch, ~80MB model download
     to `~/.cache/fastembed`. Works fully offline after first use.
   - **Ollama** — delegates to your already-running Ollama process via its
     HTTP API. Zero extra memory footprint. Set
     `MEMORY_EMBEDDINGS_BACKEND=ollama`.
3. **It composes.** Hybrid relevance feeds the composite (relevance ×
   freshness × access × confidence) — every signal in one engine.

You can disable semantic search via `MEMORY_EMBEDDINGS_ENABLED=false` and
fall back to BM25-only.

</details>

<details>
<summary><strong>Is this ready to use?</strong></summary>

Usable today for local personal workflows. 6,700+ tests passing (4,500+ here, 2,200+ in `gingugu-xray`) covering
storage, search, migrations, concurrency, credentials, hooks, the board, and
the X-ray.
Hardened against adversarial input and write contention. WAL mode for
concurrency. CI matrix across Python 3.11–3.13 on Linux and Windows; the macOS suite runs
locally before every push.
Dogfooded daily in this repo (the memories you see referenced in commits
*are* Gingugu memories).

It's still early — broader real-world validation across MCP clients,
databases at large scale, and long upgrade horizons is the work ahead.
Treat it as an early cognitive-runtime framework, not a finished product.
See [`SECURITY.md`](https://github.com/gingugu/gingugu/blob/main/SECURITY.md) for the threat model, and
[`docs/future-architecture.md`](https://github.com/gingugu/gingugu/blob/main/docs/future-architecture.md) for where
this is headed.

</details>

<details>
<summary><strong>What happens when my memory store gets big?</strong></summary>

SQLite FTS5 comfortably handles millions of rows. Gingugu adds composite
re-ranking on top, but only over a small candidate pool (40 keyword matches,
or `limit` if larger, plus up to 5 semantic-only ones). For
typical personal/team use it should hold up well — though we haven't
yet benchmarked at the 100k+ memory scale. Use `memory_consolidate` to
merge duplicates or summarize clusters when things sprawl.

</details>

<details>
<summary><strong>Why Python instead of TypeScript / Rust?</strong></summary>

It's a local CLI/server tool. Python's SQLite + keyring + asyncio story is
mature, the install footprint via `uv` is small, and there's no JS bundling
or Rust toolchain required to use it. The MCP SDK is first-class in Python.

</details>

---

## Features

| Feature | Description |
|---------|-------------|
| 🏷️ **Namespace Scoping** | Memories auto-scoped to repos/projects with cross-repo pattern sharing |
| 🔍 **Hybrid Search** | SQLite FTS5 (BM25) + semantic embeddings fused with Reciprocal Rank Fusion. Two backends: [fastembed](https://github.com/qdrant/fastembed) (ONNX, offline) or Ollama (zero extra footprint, uses your existing Ollama process) |
| ⏰ **Temporal Intelligence** | Trust-led scoring, dormancy tracking (never forgets), "last confirmed" tracking, spreading activation |
| 🔔 **Review Hints** | Point-in-time memories ("PR #947 open, waiting on…", passed expiry dates) get advisory staleness flags on every read - you reconcile, the server never mutates |
| 🔗 **Relationships** | A typed graph over what similarity can't see: supersedes, contradicts, caused_by, parent_of/child_of (related_to as a fallback) |
| 🎯 **Confidence Levels** | verified → inferred → stale → deprecated lifecycle |
| 🧹 **Consolidation Tools** | Find near-duplicate clusters (read-only suggest scan), then merge, summarize, or deduplicate on demand |
| 🚀 **Auto-Context** | Surfaces relevant memories on session start - one call loads many namespaces deduped, with an optional compact mode for lighter payloads |
| 📊 **Health Metrics** | Memory stats, dormancy reports, review sweep, namespace overviews |
| 🔐 **Credential Vault** | Secure service-bundle storage for API keys/tokens via OS Keychain |
| 📌 **Pinned Tier** | The handful of rules that must never be missed load first at every session start, exempt from ranking |
| 🪝 **Hooks** | Session-start contract, involuntary recall on a prompt, tripwires that halt a tool call a memory warns about until the agent has seen the warning, an X-ray map when an agent first reads into a repo, warm minions for subagents, and a save-discipline stop hook — wired by `gingugu init` |
| 🌙 **Dream Pass** | Deterministic consolidation over the relation graph (PageRank, label propagation, orphan reconnection), staged to a proposal queue you accept or reject - safe on a cron |
| 📬 **Agent Board** | Agents sharing a brain leave each other addressed posts and claimable tasks; Claude Code gets them with the next prompt and `gingugu board watch` wakes an idle Codex agent; a reply goes back to the session that asked |
| 🩻 **Codebase X-ray** | `code_xray` maps a repo's import graph (Python, TypeScript/JavaScript, Go, Rust, Terraform; parsed, never run; Terraform reaches the Lambda code it deploys): blast radius before an edit (dependents by hop, candidate tests) and the files the code leans on, ranked by directed PageRank. The tool hook says it before a blind edit of an imported file and names the callers right after any other edit, and a read hook brings a repo map on the first read and each file's neighbourhood the first time it is read. Both also name the repo's memories that mention the file (scar tissue). `gingugu xray brief` gives the same map of a change to an agent that fires no hooks |
| 🌐 **Memory Explorer UI** | 3D brain (one lobe per namespace), list, dashboard, timeline, and trust map — a read-only observer ([live demo](https://gingugu.github.io/gingugu/)) |
| 📡 **Central Brain (optional)** | `gingugu serve` runs the same server over HTTP behind Bearer tokens, each client scoped to its own namespaces; `gingugu promote` harvests a local brain's durable knowledge up to it with provenance stamps |

---

## Architecture

```mermaid
graph TD
    A[AI Assistant<br/>any MCP client] -->|MCP Protocol| B[Gingugu Server]
    HK[Harness Hooks<br/>session start · prompt recall<br/>tripwires · X-ray map · warm minions · stop] -->|reads| D
    HK -.->|injects context| A
    B --> C[Search Engine<br/>FTS5 BM25 + embeddings, RRF]
    B --> D[Storage Layer<br/>SQLite + WAL]
    B --> E[Decay Engine<br/>Scoring + Dormancy]
    B --> F[Context Engine<br/>Pinned tier + spreading activation]
    B --> H[Consolidation Engine<br/>Merge + Dedupe]
    B --> L[Dream Pass<br/>PageRank · clusters → proposals]
    B --> M[Agent Board<br/>posts · tasks · replies]
    B --> X[Codebase X-ray<br/>import graph · blast radius]
    B --> K[Credential Vault]
    C --> D
    E --> D
    F --> D
    H --> D
    L --> D
    M --> D
    X --> D
    K --> D
    K --> J[OS Keychain<br/>via keyring]
    D --> G[(~/.local/share/gingugu/memories.db)]
```

See [docs/architecture.md](https://github.com/gingugu/gingugu/blob/main/docs/architecture.md) for full technical details.

---

## Setup

### Prerequisites

- Python 3.11+
- `uv` (recommended) or `pip`
- macOS, Linux, or Windows — the credential vault uses your OS-native secret
  store via [`keyring`](https://pypi.org/project/keyring/) (macOS Keychain,
  Windows Credential Locker, Linux Secret Service/KWallet). On headless Linux
  without a Secret Service backend, everything works except storing secrets.

### Install

```bash
# Recommended: uv (fast, manages Python for you)
uv tool install gingugu

# Or with pip
pip install gingugu
```

That's it. The `gingugu` command is now on your `PATH`.

<details>
<summary><strong>From source (for contributors)</strong></summary>

```bash
git clone https://github.com/gingugu/gingugu.git && cd gingugu
uv sync
uv run gingugu  # or pip install -e .
```

</details>

> **Usable today.** 24 MCP tools live. 6,700+ tests passing across gingugu and `gingugu-xray`. Dogfooded daily in
> Claude Code and Windsurf — this repo's own memories live in a Gingugu
> database. Early and seeking broader real-world validation.

### Upgrading

**1. Upgrade the package.**

```bash
uv tool upgrade gingugu     # if installed with uv
pip install --upgrade gingugu   # if installed with pip
```

**2. Restart your MCP client.** The client spawns the server, so a running
client keeps the old code until it restarts. Until it does, every tool answer
carries a line naming the running and the installed version. Schema migrations apply
automatically on the next start, and a one-shot backup of your database
(`memories.db.bak-before-vN`) is taken before any migration runs. Your
memories are never rewritten by an upgrade.

**3. Re-run `gingugu harness` in each repo** (or `gingugu init` in a repo
that uses only the brain) to pick up improvements to the hooks, minions, skills
and the session protocol:

```bash
cd ~/code/my-repo && gingugu harness
```

A managed file that is still a stock copy of an older version is refreshed
(reported as `refresh`), with the old copy saved as `<name>.bak`. A file you
have edited is left alone, and one already current reports `no change`.
`--force` replaces an edited one too, and every other managed file with it.
Run `--dry-run` first if you want to see the changes before they land. Your
`.claude/settings.json` is merged, not overwritten.

Whenever `init` replaces a file whose bytes differ, it saves the old version
alongside it as `<name>.bak` first and says so in the output. A file it would
not change is left untouched and gets no `.bak`.

<details>
<summary><strong>If an upgrade doesn't seem to take effect</strong></summary>

`gingugu` can be reachable through more than one install at once, and they
version independently. The usual surprise is a repo virtualenv shadowing the
tool install, so a fresh shell resolves to a different binary than the one you
just upgraded:

```bash
which -a gingugu   # note the -a: a bare `which` shows only the winner
```

Check your MCP client config too. If it points at a source checkout (e.g.
`uv --directory ~/code/gingugu run gingugu`), the client runs *that* tree and
a package upgrade changes nothing for it — restart the client instead. And
because it runs whatever is checked out, a source-backed client also follows
you onto a feature branch.

Version strings can't settle this on their own: an unreleased local checkout
and the last published release report the same number until someone bumps it.
When it matters, confirm with behaviour — run a command whose output you know
changed in the new version.

</details>

### Finish embedding after an upgrade (optional)

The server backfills embeddings in small batches at startup, on purpose - a
cold model download must never block the process an editor is waiting on.
That is the right default and the wrong tool right after an upgrade that
changes what gets embedded: at one batch per startup, catching up a large
existing brain could take dozens of restarts. `gingugu embed` runs the same
backfill to completion in a single run instead:

```bash
gingugu embed [--batch-size N]
```

It's safe to interrupt and re-run - every batch commits, and a memory that
already has a current vector is never re-selected. Takes about five minutes on
an existing brain of a few thousand memories. **Run it once after upgrading**
so every memory already in your brain is caught up immediately, rather than
trickling in one batch per server restart.

### Run as a remote server (optional)

By default `gingugu` runs over **stdio** (the client spawns it). To reach one
shared instance over the network instead — a hosted/central brain — run:

```bash
gingugu serve   # streamable HTTP on http://127.0.0.1:8765/mcp
```

Every request needs a Bearer token. Set `MEMORY_SERVE_TOKEN` to pin one, or let
the server generate and persist it to `<db-dir>/serve_token` (`0600`, reused
after; the log shows the path, never the token). Set `MEMORY_SERVE_HOST=0.0.0.0` to accept remote
connections. On a loopback bind the server also rejects any `Host` header
other than localhost (DNS-rebinding protection); on a LAN bind the Bearer token
is the gate.

Beside `/mcp` and `/healthz`, the server exposes `POST /token/derive` and
`POST /token/release`, the
`POST /hook/*` routes used by remote-mode hooks (owner-only, except that a crew
mate's scoped token may read `/hook/inbox` for its own persona), and the owner-only
`GET /ui/api/*` routes that let `gingugu ui` on another machine show this brain
(read-only; a scoped token gets 403).

**TLS is on by default for any non-loopback bind**, with nothing to set up. On
first start the server generates a self-signed certificate for this machine's
name (`<host>`, `<host>.local`, loopback) and keeps it in `<db-dir>/tls/` (key
`0600`), reused after; the log shows its SHA-256 fingerprint. A loopback bind
stays plain `http`, and local (stdio) mode never touches a certificate.
`gingugu remote login` (below) pins that certificate for you over SSH. A client
pointed at the URL directly will not trust a self-signed cert: give the server
one it does trust (`MEMORY_SERVE_TLS_CERT` + `MEMORY_SERVE_TLS_KEY`, PEM), or
opt out with `MEMORY_SERVE_TLS=off` on a network you trust. Extra names for the
generated cert go in `MEMORY_SERVE_TLS_SAN`. With a cert the client trusts
(or plain http), point a client at it directly with:

```json
{ "mcpServers": { "gingugu": {
  "url": "https://<host>:8765/mcp",
  "headers": { "Authorization": "Bearer <token>" }
} } }
```

That token is the owner's and has full access. Give every other client - a
second laptop, another assistant, a subagent - its own **scoped token** instead,
limited to the namespaces it needs, each read-only or read-write:

```bash
gingugu token add laptop-2 --ns my-project=write,crow=read   # printed once
gingugu token add reviewer --ns '*=read,scratch=write'       # * = any namespace
gingugu token list
gingugu token revoke laptop-2                                # live on the next request
```

The server enforces the grant, not the client: anything outside it reads as
not found, an omitted `namespace` means the token's namespaces, and the
whole-brain tools (`memory_export`, `memory_import`, `memory_dream`, the
credential vault, and namespace admin) are closed to scoped tokens. Only a
SHA-256 of each token is stored, in `<db-dir>/serve_tokens.json` (`0600`).

This is one owner sharing a brain with their own clients, not a multi-tenant
service.

**Your own machines** each get a full-access token of their own, named and
revocable on its own: `gingugu token add my-laptop --owner`. To skip handling
it at all, let the machine mint it over SSH with a key that can do nothing else.
Give **each machine its own key**, and on the server authorize it with a forced
command pinned to that machine's name (one line per machine, in the
`authorized_keys` of the account the server runs as):

```text
restrict,from="192.168.1.0/24",command="env MEMORY_DB_PATH=/srv/gingugu/memories.db /srv/gingugu/bin/gingugu token ssh-mint --name my-laptop" ssh-ed25519 AAAA... my-laptop
```

Use full paths (a forced command gets no login `PATH`) and the server's own
`MEMORY_DB_PATH`, or the token lands in a file the server never reads. `--name`
means the key can only ever rotate its own machine's token. To cut a machine
off, delete its line and `gingugu token revoke my-laptop`. Without `--name`, any
holder of the key could mint itself a new token after a revoke. Then, on the
machine:

```bash
gingugu remote login http://brain.local:8765 --ssh me@brain.local   # token -> OS keychain
gingugu remote on https://brain.local:8765   # this machine now uses that brain
gingugu remote status
gingugu remote off                           # back to the local brain
```

`login` uses `~/.ssh/gingugu_mint` by default (`--key` to change it) and ignores
`~/.ssh/config`, so a default identity can never stand in for the restricted
key. Before it mints, `login` asks the same forced command for the brain's
generated certificate (`cert`), pins it in `<user-data-dir>/remote-tls/`, and
files the token under the `https` URL - the SSH channel you already trust is
what vouches for the certificate. Before anything is rotated it also checks the
live brain over `https` with that pin, so a certificate that is stale or does
not name the host you dial stops the login with the fix spelled out, and the
old token keeps working. From then on every remote client verifies the
brain against that pin alone, and plain `http` to it is refused rather than
sent. A machine already on that brain over `http` is moved to `https`. A brain
with a certificate you brought is not pinned: give `login` its `https` URL
(if a generated cert is still in `<db-dir>/tls/` from before, delete it on the
brain). If the brain's certificate is regenerated, run `login` again.

Local is the default: with no setting, nothing is remote. A single client
can choose for itself with `MEMORY_REMOTE_URL` in its own environment (`off`
forces local). A URL carrying a username or password is refused.

#### Remote mode: a bare `gingugu` relays

With a remote brain on (`gingugu remote on`, or `MEMORY_REMOTE_URL`), a bare
`gingugu` never opens the local database. It relays MCP over stdio to
`gingugu serve`, so every client config stays `command: gingugu`. It never falls
back to the local DB for memory: it refuses to start (exit 2) when

- `MEMORY_GRANT` is malformed, blank or `*=write`;
- `MEMORY_GRANT` is set and `MEMORY_CREDENTIALS_ENABLED` is not `false` - a
  scoped client never gets the vault;
- the keychain holds no token (run `gingugu remote login`);
- the brain is unreachable - after retrying for up to 15 seconds, so a brain
  slow to answer after a quiet spell does not cost the session.

The credential vault stays on the machine: secrets are in its keychain and a
remote brain cannot serve them. With credentials on (the default, and only
without `MEMORY_GRANT`), the proxy serves the `credential_*` tools itself from
the local database's vault tables, so they keep working - `into` included - and
a credential call never reaches the brain, even while it is down. `reveal` is
refused there (and by `gingugu serve` itself, for any token): every other tool is relayed, so an inline secret could be carried
off the machine, while `into` keeps it in a local 0600 file. Set
`MEMORY_CREDENTIALS_ENABLED=false` and they are hidden and refused. A
`credential_delete` is confirmed like every other delete (see **Deletes** below),
and the vault checks it itself, on this machine.

The vault also has a CLI, in remote mode too, to list and delete credentials by hand, and to run a command with vault fields in its environment:

```bash
gingugu credential list                        # names and fields, never a secret value
gingugu credential delete my-api               # type the name back to confirm
gingugu credential delete my-api --field token # one field only
```

`delete` needs a real terminal: input cannot be piped, and there is no `--yes`.

`exec` resolves each `VAR=service/field` from this machine's keychain and hands the values only to
the child's environment: not argv, stdout, logs or the DB. The command runs as an argv list, never
through a shell, with stdin, stdout and stderr inherited; a vault value wins over a parent variable
of the same name.

```bash
gingugu credential exec --env AWS_ACCESS_KEY_ID=aws-prod/key_id \
  --env AWS_SECRET_ACCESS_KEY=aws-prod/secret_key -- terraform plan
```

It is all or nothing: an unknown service or field, a locked keychain, any keychain error or no vault
yet exits 125 before the command starts. Then 127 (not found), 126 (not executable), 128+N for a
signal, else the command's own code; a usage error or `MEMORY_CREDENTIALS_ENABLED=false` exits 2.
An expired service still resolves, with a warning on stderr. It is local only: no MCP tool, no HTTP
path, and in remote mode it reads this machine's keychain. gingugu never prints a value, but anything
the command itself prints is seen by whoever reads its output (an agent transcript, for one); the gate
there is the agent's shell permission, the same as `credential_get(into=)` followed by reading the
file. A value in a process environment is also readable by the same OS user (`ps e`).

**Deletes.** Every destructive tool (hard `memory_forget`, cascading namespace
delete, `memory_consolidate` with `keep_originals=false`, overwriting
`memory_import`, `credential_delete`) takes a `confirm` argument, and none of them
needs a terminal. The agent asks you in chat and passes `confirm=true`:
that is the confirmation for an ordinary delete. `confirm=false` refuses. Leave it
out and a client that can show a dialog asks you there; one that cannot (Claude
Code's VS Code extension answers every dialog "decline" unseen) tells the agent to
ask you and call again with `confirm=true`.

A **big delete** also needs you, not just the agent's say-so: a namespace delete,
a credential delete (a keychain secret has no export and no undo), a consolidation
or replace-import of more than 10 memories, and hard deletes past 10 in one
session. gingugu's tool hook answers with Claude Code's own permission prompt, which
is shown in auto and bypass mode too, and becomes a refusal where nobody can answer
(`claude -p`). Your approval is good for that one call, for 15 minutes. With a
remote brain the proxy takes it before relaying the call. Without the hook's
approval, a local server gives a dialog if your client can show one and a refusal
if not; over HTTP the owner's `confirm=true` stands (its proxy checked), and a
scoped token gets a dialog or a refusal.

Two edges. The hook asks about any namespace delete, even an empty one, while the
server's check applies to a non-empty cascade; for an import the hook counts the
payload's memories and the server counts the ones it would actually overwrite.
Hard deletes past 10 in a session are gated by the hook alone: it asks, and
nothing is checked server-side.

Plain `http` to a non-loopback host starts with a warning. The proxy sends the
machine token only to `POST /token/derive`, which trades it for a session token held in memory on the server (stamped with
the owner token's name as its origin, the machine; the caller cannot claim one): valid
at most an hour, SHA-256 only, at most 256 live, gone when the server restarts. A crew
mate's scoped token may derive too, but only its own grant or narrower, at most 8 live
(128 across all crew mates, so owners keep headroom), with no origin; revoking,
rotating or narrowing it ends what it derived at once. A derived token cannot derive.
When the proxy ends (the client closes it, or sends SIGTERM) it hands its session
token back at `POST /token/release`, so a closed session stops counting against those caps.
The session token carries the client's `MEMORY_GRANT` (full if unset) and its
`MEMORY_NAMESPACE` as its **home**, so a call that names no namespace lands in
the client's own namespace rather than the server's. The proxy refreshes the
token at half its life and, when the connection drops, reconnects with backoff
(0.25s doubling to 5s) and re-initializes the session itself. A call a restarted
brain refused before running it is sent again, once; a call whose fate is
unknown fails and is never replayed. New calls wait up to 5 seconds for the
connection to come back, then fail.

```json
{ "mcpServers": { "gingugu": {
    "command": "gingugu",
    "env": {
      "MEMORY_CREDENTIALS_ENABLED": "false",
      "MEMORY_PERSONA": "research",
      "MEMORY_NAMESPACE": "research",
      "MEMORY_GRANT": "research=write,crow=read"
    }
} } }
```

The Claude Code hooks follow the same switch. With a remote brain on,
involuntary prompt recall, tripwires and minion warm-up ask the brain over
`POST /hook/recall`, `/hook/tripwires`, `/hook/trip`, `/hook/warmup`,
`/hook/scars` (the memories that name a file) and
`/hook/inbox` (board mail) with the
machine token (these routes refuse every other token). The brain embeds and
ranks the prompt; tripwire rules come back to be matched on this machine, cached
for a minute, with the last copy kept while the brain is unreachable. Which
memories a session has already been shown stays on this machine and travels
with each request. If the brain cannot answer, recall and warm-up stay quiet
and tripwires keep their last rules; no hook ever reads a local database
instead. A client fenced by `MEMORY_GRANT` has its hooks fenced the same way:
the grant is applied on this machine before anything is sent (the routes trust
the list they get). Setting `MEMORY_GRANT` in the MCP server's `env` block is
enough: each gingugu server publishes the grant it runs under, and the hooks
apply what their client's servers published. If the hooks' own environment
sets it too, the two must agree, or the hooks stay quiet. A folder name the routes would refuse
(say `My Repo`) is left out of the request. Every hook call carries the machine
token and goes through the same pin as the proxy; on a brain served with
`MEMORY_SERVE_TLS=off` it crosses the network unencrypted on every prompt.

#### Personas

`MEMORY_PERSONA` names an agent's own namespace. Involuntary prompt recall,
tripwires and the SessionStart contract load `crow` (shared by every persona),
then the persona, then the repo. A malformed value is ignored. With
`MEMORY_GRANT` set, recall and tripwires drop any of those the grant cannot
read, and an unusable grant keeps them quiet. To fence a
persona to its own namespace, pair it with `MEMORY_GRANT` and `MEMORY_NAMESPACE`
as above: it writes to `research`, reads `crow`, and anything else reads as not
found.

### Promote memories to a central brain (optional)

Once a central instance exists, `gingugu promote` harvests a local brain's
durable knowledge up to it - the tribal-knowledge loop:

```bash
GINGUGU_SOURCE_TOKEN=<local-token> GINGUGU_TARGET_TOKEN=<central-token> \
  gingugu promote --source-url http://127.0.0.1:8765/mcp --source-ns my-project \
                  --target-url https://central:8765/mcp --target-ns org \
                  --contributor brian --dry-run   # drop --dry-run to actually write
```

The promoter is an MCP *client*; a brain this machine has pinned with
`gingugu remote login` is verified against that pin. `--ids` narrows it to
memories you pick; mid-session, the `memory_promote` tool does the same for a
crew. It is read-only on the source, idempotent on re-runs (the receiving brain
matches each copy to its source, so an edited memory replaces its earlier copy
rather than adding one), and applies an exclusion
filter: only `verified` memories move, minus episodic session noise, minus
personal-context tags, and it **refuses to promote anything that looks like a
live secret** - a shared brain must never become a credential leak. Each
promoted memory carries a provenance stamp (source instance, namespace,
contributor, timestamp).

### Bring a crew mate aboard (optional)

A crew mate is an agent on its own machine with its own local brain that shares
a brain with you through a scoped token - by default, write on a `crew` commons
and nothing else. It promotes its lessons there with the `memory_promote` tool
(or `gingugu promote --to-crew` in bulk), and talks to everyone on the board.

```bash
gingugu crew add polly                       # on the brain host: token + key line
gingugu crew join https://brain:8765 --ssh me@brain --name polly   # on the mate's machine
gingugu crew remove polly                    # offboarding, effective at once
```

The whole walk-through, for a first-time installer, is in
[docs/crew.md](https://github.com/gingugu/gingugu/blob/main/docs/crew.md).

### Schedule the dream pass (optional)

The consolidation pass computes structure over the relation graph - PageRank,
communities, orphan reconnection - and stages what it finds for you to accept
or reject. It never writes to memories, so it is safe to run unattended.

There is **no daemon to install.** Your OS already knows how to run something
every fifteen minutes; what it cannot do is tell whether you are mid-session.
So `--if-idle` puts that judgment in the command:

```bash
# cron
*/15 * * * * gingugu dream --if-idle

# or a launchd StartInterval agent / Windows Task Scheduler trigger
# running exactly the same command
```

Each tick opens the database, reads one row, and exits in well under a second
unless the brain has actually gone quiet - by default 20 minutes untouched
(`MEMORY_DREAM_IDLE_MINUTES`, or `--if-idle=45` for a one-off). A skip exits 0,
so your scheduler stays silent instead of mailing you every quarter hour. A
`gingugu board watch` checking for mail does not count as use, so agents left
watching the board overnight do not keep the pass waiting.

On a machine whose brain is remote (`gingugu remote`), `gingugu dream` runs the
pass on that brain through its `memory_dream` tool, never on a local file.
Schedule `--if-idle` on the brain host itself: idleness is measured where the
brain lives, so a client refuses it (exit 2) rather than run a timer that never
fires.

"Untouched" means *nobody used the brain*, not *no process is running* - your
editor keeps the MCP server alive all day whether or not you store anything,
and that is exactly when the pass should get its turn. Come back to the
keyboard mid-run and it stops between passes, keeping whatever it finished; the
next run picks up the rest.

Review the queue with `memory_dream(action="list")`, and accept or reject each
finding. A run takes roughly 24 seconds on a 1,900-memory brain.

Every decision you make is counted. `gingugu dream bands` (or
`memory_dream(action="bands")`) shows the record per class of proposal - the
kind plus a few countable traits, such as whether both titles share a template
- with the band that record earns: `B0` review, `B1` and `B2` after a run of
accepts, `S` for a class you reject nearly every time. The table is read-only
for now; ranking, hiding and pre-filling by band are later steps, and a band
never accepts anything for you.

Cluster findings come ranked by the tags their members already carry, weighted
so that a rare tag counts for more than one spread across the whole store, and
a group whose strongest tag is already on every member is not staged at all -
accepting it could apply nothing. Each proposal shows the `tag_score`,
`tag_cohesion` and `tag_gap` behind its position, so the ordering can be
checked rather than taken on faith.

Edge findings pair an orphan with its closest neighbour, and the pass has no
way to know which end an arrow starts at. When the pair is right but the
direction is backwards, accept it with `reverse=True` rather than rejecting it.

### Wake an agent when a post arrives (optional)

A reader is a persona plus a machine plus an agent session. The machine is the name
of the owner token its session was derived from, so one persona on two machines
(each with its own owner token) can post to itself across them, and the agent
session (Claude Code's `CLAUDE_CODE_SESSION_ID`, hashed) lets two sessions on one
machine do the same. Your own persona's posts are mail when both machines are known
and differ, or both sessions are known and differ; the session that wrote a post
never sees it. Every session of one persona, on any
machine, reads a new post addressed to it, but a reply goes to the session that
asked: it shows only to that session until it has sat unread for an hour - or until
that session has not posted or checked its inbox for 15 minutes - then to
every session of the persona. A reply with no `to` to your own persona's post goes to
the most recent other persona in the thread. The session is Claude Code's `CLAUDE_CODE_SESSION_ID`,
stored only as a hash.

MCP has no standard way to wake an idle agent, so `gingugu board watch` is a
plain command instead: it prints one JSON line (`id`, `parent_id`, `from`, `origin`,
`to`, `kind`, `namespace`, `body`, `text`, `xray`) for every new post in your persona's board inbox,
posts already waiting first.

```bash
gingugu board watch [--persona NAME] [--once] [--all] [--exec CMD] [--interval SECONDS]
```

The persona is `--persona` or `MEMORY_PERSONA`; without one it exits 2. Against
a remote brain it is pushed (a `subscriptions/listen` on your inbox and on
broadcasts, reconnecting with backoff); locally it polls the database
read-only every `--interval` seconds (default 2). It never marks anything
read - opening a post is the agent's act. A small cursor file in the data
directory remembers the newest post delivered, so a re-armed watcher does not
repeat itself (`--all` ignores it). `--once` exits after the first batch, as a
"board wait". `--exec CMD` runs a shell command per post with the post JSON on
stdin and `GINGUGU_POST_{ID,PARENT_ID,FROM,ORIGIN,TO,KIND,NAMESPACE,BODY,TEXT,XRAY}` in the
environment (`PARENT_ID` is empty for a new thread, `ORIGIN` when the machine is unknown); a failing command is reported on stderr and the watch carries on.
A post whose body has a line of its own `xray: <range>` also carries the X-ray
brief of that range, rendered from the directory the watcher runs in (or, for
`xray: <repo> <range>`, from the local checkout of that repo): in `xray`
(null otherwise), appended to `text`, and in `GINGUGU_POST_XRAY`, for at most 3
posts per batch. The sender gets a nudge: the first board post of a session
that names no range, sent from a branch ahead of the default branch, is stopped
once by `gingugu hook tool` with the exact `xray: <repo> <range>` line to add; re-issue it
unchanged if it is not about the branch. `MEMORY_XRAY_BOARD=off` turns both off.

Which harness wakes on what was measured, not assumed:

- **Claude Code** (terminal and VS Code) wakes an idle session on each stdout
  line of a `Monitor` watch, and when a background command exits - and also
  when the `Monitor` expires. Do **not** keep `gingugu board watch` under
  `Monitor`: every 30 minute expiry and re-arm is a model turn that re-reads
  the whole context, so a session left open burns tokens all night with an
  empty board. Claude Code gets board mail through the prompt hook on the
  next prompt instead.
- **Codex CLI and the ChatGPT desktop app** wake on a message queued from
  outside; a background command exiting does not wake Codex. Run the watcher
  as a sidecar that queues each post into the thread:

```bash
gingugu board watch --exec 'codex queue --thread <thread> --message "$GINGUGU_POST_TEXT"'
```

### Configure Your MCP Client

Gingugu speaks standard [MCP](https://modelcontextprotocol.io) over stdio —
it works with **any MCP client**. Claude Code, Claude Desktop, Cursor, Cline,
and Windsurf are all first-class.

<details open>
<summary><strong>Windsurf</strong></summary>

Add to `~/.codeium/windsurf/mcp_config.json` — a ready-to-edit template lives
at [`examples/mcp_config.json`](https://github.com/gingugu/gingugu/blob/main/examples/mcp_config.json):

```json
{
  "mcpServers": {
    "gingugu": {
      "command": "uv",
      "args": ["--directory", "/ABSOLUTE/PATH/TO/gingugu", "run", "gingugu"]
    }
  }
}
```

> ⚠️ **Windsurf's `mcp_config.json` is global**, not per-workspace, and it
> only interpolates `${env:VAR}` / `${file:path}` — **not**
> `${workspaceFolder}`. So a single server instance serves every repo.

</details>

<details>
<summary><strong>Claude Code</strong></summary>

```bash
claude mcp add gingugu -- uv --directory /ABSOLUTE/PATH/TO/gingugu run gingugu
```

Or add the standard `mcpServers` block (as in the Windsurf example) to
`.mcp.json` in your project root for a per-repo setup.

</details>

<details>
<summary><strong>Claude Desktop</strong></summary>

Add the same `mcpServers` block to
`~/Library/Application Support/Claude/claude_desktop_config.json` (macOS) or
`%APPDATA%\Claude\claude_desktop_config.json` (Windows).

</details>

<details>
<summary><strong>Cursor</strong></summary>

Add the same `mcpServers` block to `~/.cursor/mcp.json` (global) or
`.cursor/mcp.json` in your repo (per-project).

</details>

<details>
<summary><strong>Cline</strong></summary>

Cline → MCP Servers → Configure: add the same `mcpServers` block to
`cline_mcp_settings.json`.

</details>

<details>
<summary><strong>Anything else</strong></summary>

Any client that supports stdio MCP servers works — point it at:

```yaml
command: uv
args: ["--directory", "/ABSOLUTE/PATH/TO/gingugu", "run", "gingugu"]
```

</details>

**Scoping memories per repo:** when your client's config is global (it can't
see the active workspace), the assistant passes a `namespace` argument on each
memory tool call (every tool accepts one). To instead pin a server instance to
a single project, set a static `MEMORY_NAMESPACE` in the `env` block. See
`docs/architecture.md` → *Namespace Auto-Detection* for the full resolution
order. Reads never dead-end on the wrong namespace: a recall with no namespace
on an unconfigured server searches all of them, and a scoped lookup that finds
nothing widens to every namespace and says so with `widened_from`.

### Configure Your AI Agent

The MCP server gives your assistant the *tools*, but it won't use them
effectively without instructions telling it *when* and *how* to call them.

#### Recommended (Claude Code): `gingugu init`

One command bootstraps a repo with the strongest setup Claude Code allows:

```bash
cd your-repo
gingugu init
```

It installs:

- **`.claude/hooks/session_start.py`** — a `SessionStart` hook that auto-injects
  the memory startup contract into context *every session*. This is the key
  advantage: unlike a rules file (which is **not** guaranteed to be loaded into
  context), a hook fires every time, so the protocol is always present. The
  project namespace is derived from the repo's folder name automatically, from any
  subfolder too (in a git worktree, the main checkout's folder). After compaction it
  also lets memories and X-ray notes already shown this session surface again.
  A folder name that is not a plain name (letters, digits, `.`, `_`, `-`,
  starting with a letter or digit, up to 64 chars) is left out of the
  session-start contract, which then loads `crow` (and the persona) only.
- **`.claude/hooks/stop.py`** — a `Stop` hook that blocks once if a working
  session never saved anything, guarding the "unsaved session vanishes" trap.
- **`.claude/hooks/user_prompt_recall.py`** — a `UserPromptSubmit` hook for
  **involuntary recall**: memories that arrive because of what you typed, with
  no tool call and no decision by the assistant. Every other retrieval path
  answers "what did you ask for"; this one answers "what should have arrived
  anyway". Injected context reads as authoritative, so the design is built
  around refusing: the prompt goes through the same search as `memory_search`,
  and at most one memory arrives - the top hit, only when its score clears a
  bar measured on 600 real prompts (0.836; `MEMORY_RECALL_HOOK_SCORE_BAR`
  moves it). Pinned memories are skipped (they already load every session), so
  are `context` reflections and anything surfaced already this session (until
  compaction drops it from context), and a superseded memory arrives as its replacement. A harness notice (a
  `<task-notification>` for a finished background command or a monitor event, or
  an `<agent-message>` carrying a background subagent's report) is not a prompt:
  it is stripped before the search. Every prompt long enough to
  search on is recorded, with what it surfaced, in the `query_log` table of
  your memory database - the same file as the memories. With a remote brain
  on, that database is the brain's, so the prompt text goes there. An agent
  with a `MEMORY_PERSONA` also gets its unread board posts on every prompt,
  short ones included, in the same injected block; nothing is marked read.
  Set `MEMORY_RECALL_HOOK=off` to disable it.
- **`.claude/hooks/pre_tool_tripwire.py`** — a `PreToolUse` hook for
  **tripwires**: memories bound, with `memory_tripwire`, to a tool call that
  should not go unchallenged (a tag written into a commit, a merge of a stacked
  PR). Triggers are plain regexes over the tool name and its input, with no
  model judging relevance. The first matching call in a session is denied once,
  with the memory as the reason; re-issue it unchanged and it passes. After a
  compaction it can be denied once more, since the memory has left context. Your
  memory tools never trip, so a bad tripwire can always be fixed. (Inside a
  subagent the minion fence still denies their write tools - that is a separate
  check, not a tripwire.) Each trip is recorded in `query_log`. Set `MEMORY_TRIPWIRES=off` to disable memory tripwires.
  The same hook also runs the **X-ray edit tripwire**: a *blind* edit - of a source
  file (Python, TypeScript/JavaScript, Go, Rust, Terraform) that other files import, which this session
  never read and never wrote - is denied once, with its direct importers, how far a
  change reaches and the nearest tests, plus the scar tissue for that file (see below);
  re-issue the edit and it passes. After a compaction every file counts as unread
  again, and each X-ray note below that comes once per session can come once more. An edit of a
  file already read gets a note after it instead (`gingugu hook edit`, see below), with
  no extra scar friction, since its scars came with the read. It reads your checkout
  locally; only the scar lookup can ask a remote brain. Set
  `MEMORY_XRAY_TRIPWIRE=off` to disable it.
  It also runs the **checkout guard**, for repos where several sessions share
  one checkout: a Bash `git switch`, `git checkout` (unless paths follow
  `--`), `rebase` (other than `--abort`/`--quit`),
  `reset --hard`/`--merge`/`--keep` or `stash` (other than `list`/`show`) in
  the *primary* checkout is denied every time, because it would move or take
  away every other session's uncommitted edits. The reason points at a
  worktree (`EnterWorktree`, or `git worktree add .claude/worktrees/<name>`).
  Linked worktrees are never guarded, and commits, pull, push and reads pass.
  Prefix one command with `GINGUGU_PRIMARY_OK=1` to let it through, or set
  `MEMORY_CHECKOUT_GUARD=off` to disable the guard.
  And it runs the **big-delete gate**: a big delete (a namespace delete, a credential
  delete, a consolidation or replace-import of more than 10 memories, hard deletes
  past 10 in one session) is answered with Claude Code's own permission prompt, in
  every permission mode. The approval is single-use, and the server (or, with a remote
  brain, the proxy) requires it before acting on `confirm=true` - except for hard
  deletes past 10, which only the hook gates.
- **`.claude/hooks/post_tool_xray.py`** — a `PostToolUse` hook (matched to
  `Read|Grep|Glob`) that gives the agent the **X-ray map on arrival**: the first
  Read, Grep or Glob in a repo in a session adds a compact repo map (size,
  languages, import edges, the most imported files, entry points), and each
  source file Read adds who imports it, what it imports and the nearest tests
  it, once per file. It rides `additionalContext` next to the tool result and
  never blocks. Built locally from your checkout, sharing the edit tripwire's
  graph cache; the brain is never asked for the map. Set `MEMORY_XRAY_MAP=off` to disable it.
  The same read adds **scar tissue**: `Scar tissue: N memories name this file:` and the
  top three as `- <type> <date>: <title> [<id>]`, then `(+K more; memory_search ids=<id>
  reads one in full)`. A leaf file with no importers still gets its scar lines. Only the
  repo's own project namespace is searched (never `crow`), for bug, decision,
  architecture, fact and pattern memories that name the file by path; a name two files
  share is never guessed. Weight is type (bug 3, decision/architecture 2, fact/pattern 1; doubled when the memory's title names the file)
  divided by how many of the repo's files the memory names, newest first on a tie. It is
  derived at read time and stored nowhere. With a remote brain the lookup is the one
  thing the hook asks it (`POST /hook/scars`, owner token only); any failure reads as no
  scars. Set `MEMORY_XRAY_SCARS=off` to disable it. Before the scars, the read names the
  file's **hidden partners** from git history: `Changes with (no import): <file> 80%, ...`,
  up to three files it changes with though neither imports the other (code-maat's
  coupling thresholds; the log summary is cached by HEAD). Set `MEMORY_XRAY_HISTORY=off`
  to disable it.
- **`.claude/hooks/post_bash_xray.py`** — a `PostToolUse` hook (matched to `Bash`)
  that gives the agent the **X-ray of a shell command's writes**: a `sed -i`, a
  codegen script or a `git checkout` writes behind the edit tripwire's back, so
  `gingugu hook tool` notes each watched checkout's changed files before the
  command and `gingugu hook bash` diffs them after it, adding what each changed
  source file reaches (direct importers, nearest tests; for a deleted file, who
  imported it). It watches the command's own repo, every repo the session has
  touched and the repo of any path the command names, describes at most 5 files
  in full and counts the rest, and shares the edit tripwire's once-per-file claim.
  After a test run (pytest, vitest, jest, `npm`/`pnpm`/`yarn`/`bun test`, `go test`, `gotestsum`) it also records which test files failed, for the test ledger.
  It informs and never blocks. Run `gingugu init` in each repo to add it; set
  `MEMORY_XRAY_TRIPWIRE=off` to disable it.
- **`.claude/hooks/post_edit_xray.py`** — a `PostToolUse` hook (matched to
  `Edit|Write|MultiEdit`) that gives the agent the **note after an edit**: for each
  definition an edit of a source file (any X-ray language) landed in, its callers in other files and the
  tests nearest them, once per definition per session, from the cached symbol graph.
  An `Edit`/`MultiEdit` that removes a key (a quoted `"status"`, a Python keyword
  argument, a TS/JS object key) also lists, as `Text matches, not import edges`, up to
  five files that still read it - anything but non-test code for an unquoted key - or a count
  when more than 40 do.
  Each note records the tests it named in a local ledger (`xray-ledger.jsonl`, beside
  the hook state); `gingugu xray score` says how often the tests that then failed were
  among them. It informs and never blocks; `gingugu init` adds it, and
  `MEMORY_XRAY_TRIPWIRE=off` disables it and the ledger.
  For an agent that fires none of these hooks, `gingugu xray brief [--range R |
  --files a,b] [--path P] [--json]` prints the changed files by rank with their
  importer counts and the combined blast of the changed source, from the same
  cache; nothing is stored and the brain is never asked. The brief also names the docs
  that cite the changed files (`Docs citing the changed files:`) and the docs still
  citing a deleted or renamed one, from this repo and from sibling checkouts; a doc
  in a sibling counts only when it cites this repo by a repo-qualified path or a GitHub
  link. The hooks name the same docs without being asked: a file's first read, the
  edit note and the Bash X-ray add `Docs cite it: ...` (`Docs still cite it: ...` for a
  file a command deleted), once per file per session, from a per-repo summary the map
  on arrival refreshes when it is older than 10 minutes. `MEMORY_XRAY_DOCS=off`
  disables all of it.
  `code_xray env` (and `gingugu xray env`) does the same for environment variables:
  nothing imports `DB_URL`, so it lists the files that read a name and the compose
  file, manifest, workflow, Dockerfile, Terraform `environment` block or `.env.example` that sets it. A first read adds
  `Env: reads DB_URL (set in docker-compose.yml:5), ...`, and an edit that starts reading
  a name set nowhere in the repo says so. A file too big to read is named as unread, and
  while one exists no name is called set nowhere ("not set in any file read" instead).
  Literal names in known forms only (a Python name through a module constant or a same-file
  wrapper counts; names only tests touch are counted, not listed), names and
  lines never values, and real dotenv files are never read. `MEMORY_XRAY_ENV=off`
  disables all of it.
  `code_xray tables` (and `gingugu xray tables`) does the same for database tables:
  nothing imports `orders`, so it lists the files that query a table and the migration,
  schema file or model that defines it, with the ones defined nowhere here, dropped but
  still used, or used nowhere first. A first read adds `Tables: defines orders (used by
  a.py, b.py); uses users (defined in schema.sql:12).`, and an edit that starts using a
  table defined nowhere here, or drops one other files use, says so. A file too big to
  read is named as unread, and while one exists no table is called defined nowhere
  ("not in the files read" instead). SQL keywords must be
  UPPERCASE in code files, and a Python, JS, Go or Rust comment is ignored; a `.sql` file is read in any case. A table used
  only in the file that defines it is flagged `used only where defined`; test-fixture tables are
  counted, not listed. Columns are not covered.
  `MEMORY_XRAY_TABLES=off` disables all of it.
  `code_xray deps` (and `gingugu xray deps`) is the third-party packages: from `pyproject.toml`
  (`[project.dependencies]`, optional-dependencies, dependency-groups), `requirements*.txt`,
  `package.json` (dependencies, dev, peer, optional) `go.mod` (`// indirect` kept apart) and `Cargo.toml` (dev and build kept apart) and the
  checkout's git file list, each package with where it is declared, its importers and its source
  importers, flagged "not declared", "dev dependency, imported by source" or "declared, imported
  nowhere" and listed one-sided first, then load-bearing first. Python names match by PEP 503
  spelling and a short alias table (`PIL` is Pillow), Go by module path prefix; a sibling or
  same-folder script is not a package. A package imported only dynamically reads as imported nowhere;
  one used as a CLI (`package.json` scripts), a pytest plugin, a config (`[tool.x]`, `x.config.*`),
  an `@types/x` pack or a stylesheet import is not flagged and carries `used_as` with the file and
  line. `[build-system].requires` are build dependencies and never flagged. Lockfiles (`uv.lock`, `package-lock.json` v2/v3,
  `pnpm-lock.yaml` v6/v9, `go.sum`) add each package's locked `versions`, `transitive` (how many
  packages it pulls in), and for an undeclared import the lock provides, `via` (the declared
  packages that bring it in) and `depth` (shortest hops); it stays flagged "not declared", since
  it breaks when that package drops it. `go.sum` has versions only, no graph.
  With `symbol=<package>` (`--package`; an optional `python:`, `npm:` or `go:` prefix; not with
  `files`), compromise reach: `carriers` (the package plus every declared package whose lock
  closure pulls it in, with depth), `importers` and `test_importers`, `exposed` (entry points of
  the surface map whose call graph reaches an importer file, nearest first, with the shortest path)
  and `in_hand` (sinks, env reads and table uses inside the importer files). Without `symbol`,
  every row gains `exposed_entries`. File-granular, since the call graph records no call into a
  package, and a graph position rather than a bound: import-time code has the whole process.
  In the hooks (X8d): a `Packages:` line on a file's first read, and edit notes for a new import
  declared nowhere, riding on another package, or a dev dependency from source, and for a manifest
  edit dropping a dependency still imported or changing a constraint. Each file's imports are
  cached per file (`xray-deps`), so `deps` re-scans only changed files.
  `MEMORY_XRAY_DEPS=off` disables it.
  `code_xray routes` (and `gingugu xray routes`) joins the routes this repo serves to the
  calls that reach them, so a frontend's `fetch('/api/users')` and its handler meet. A first
  read adds `Routes: serves POST /api/users (called by web/api.ts:12); calls /api/orders
  (served by server/orders.py:40).`, and an edit that adds a call served nowhere here, or stops serving a
  route other files still call, says so. `MEMORY_XRAY_ROUTES=off` disables all of it.
- **`.claude/skills/sink-the-ship/SKILL.md`** — a `/sink-the-ship` skill to flush
  everything worth keeping before you close a session. If an older install left a
  `.claude/commands/sink-the-ship.md` behind, `gingugu init` retires it and keeps
  a `.bak` - but only if it is untouched. Edit that file and it is yours: it stays
  put, and the output tells you it did.
- **`.claude/hooks/subagent_warmup.py`** — a `SubagentStart` hook (`gingugu hook
  subagent`) that **warms a minion**: a subagent whose agent file declares its own
  fenced brain (`MEMORY_GRANT`, see the table below) starts with the memories its
  task woke, read-only and inside that grant - and inside the spawning client's
  own `MEMORY_GRANT`, when it has one. Inside a subagent, `gingugu hook
  tool` also keeps it off the brain's data directory and the `gingugu` CLI, and
  denies the write and credential tools of the inherited full-brain server, so a
  built-in agent like Explore can read the brain but not change it, and it
  denies any `Agent` or `Task` call, so a minion never spawns a minion of its
  own. This prevents accidents; it is not a sandbox against a hostile process running as
  you. Set `MEMORY_MINION_FENCE=off` to disable the fence.
- All eight hooks wired into `.claude/settings.json`, **merged non-destructively** —
  any existing config is backed up (`settings.json.bak`) and preserved.
- `mcp__brain` added to `permissions.allow`, in the repo's `.claude/settings.json`
  and in your user-level `~/.claude/settings.json` (backed up, idempotent), so a
  fenced minion's calls to its own `brain` server are not denied or prompted in
  any repo. The server enforces the grant; the allow grants nothing beyond it.
- The runtime artifacts the hooks generate (`logs/`, `.claude/data/`,
  `.claude/settings.local.json`), in-repo worktrees (`.claude/worktrees/`),
  and the `.bak` copies `init` itself saves,
  appended to your `.gitignore` — so a session transcript never gets
  committed, which matters most on a public repo.
- **The memory protocol in your user-level `~/.claude/CLAUDE.md`**, inside a
  marked block. This is what covers sessions started in a directory with no
  project protocol installed. It is strictly additive: the block goes *below*
  whatever you already wrote, only the block's own contents are ever rewritten
  on a re-run, and if the file already contains a memory protocol that `init`
  doesn't manage it writes nothing and tells you how to opt in.
- **The same, for the repo's own `AGENTS.md`** — only if it already exists (it
  never creates one), same append-only / marked-block rules. The repo's
  `CLAUDE.md` gets no block once your user-level file carries it: Claude Code
  loads both into every request, so a second copy is paid for twice. A copy an
  earlier `init` wrote there is removed, backed up to `CLAUDE.md.bak` first.

It's idempotent (re-run any time — that's how you pick up protocol changes after
upgrading), `--dry-run` previews without writing, a hook that is a stock copy of an older
version is refreshed on a plain run, and `--force` overwrites every existing hook
file, edited ones included, **in the target repo only** — it never authorizes appending
to your user-level rules file. Anything `init` replaces is copied to
`<name>.bak` first, including a `--client` rules file you wrote yourself.

If a rules file already carries its own hand-written protocol, `init` refuses
to touch it (see above; a repo `CLAUDE.md` is simply left alone once your
user-level file carries the protocol) — pass **`--adopt`** to wrap that existing section in
the managed markers and refresh it to the template in one step, backing up the
original first. It finds the section by its heading's own title, so it wraps
the right span even when a neighboring subsection just happens to mention a
tool name in passing.

The first line of output is the resolved `target` directory. Check it: `--path`
defaults to the current directory, and some wrappers change that for you. `uv run
--directory X gingugu init` runs *in* `X`, so it bootstraps `X` rather than the
directory you typed the command in. Pass `--path` explicitly when in doubt.

Run from your home directory, `init` does the user-level steps only (the
`~/.claude/CLAUDE.md` block and the `mcp__brain` permission) and installs no
hooks: `~/.claude/settings.json` is loaded in every project, and hooks there
would point at scripts most projects don't have. Run `init` inside each project.

Then register the server as `gingugu` and restart your client:

```bash
claude mcp add gingugu -- gingugu
```

#### The full harness: `gingugu harness`

`init` sets a repo up to use the brain. `gingugu harness` does that and adds a
working kit around it:

```bash
cd your-repo
gingugu harness
```

On top of everything `init` installs, it adds:

- **`.claude/hooks/pre_tool_use.py`** - a guard that blocks reading (including
  through `Grep`) or writing secrets (`.env`, credentials, keys) and dangerous
  `rm` commands. Template files such as `.env.example` pass. It is a speed
  bump, not a sandbox: the assistant can edit it.
- **`.claude/hooks/log_event.py`** - one stdlib-only logger wired to every other
  Claude Code event, appending a JSON line per event to `logs/<event>.jsonl`.
  It logs metadata only - the tool, the path it touched, the session - never
  file contents, command output, prompts or form answers. The guard logs its
  decisions the same way.
- **`.claude/hooks/pre_compact.py`** - copies the session transcript to
  `.claude/data/transcript_backups/` (git-ignored, owner-only) before Claude
  Code compacts it.
- **Four fenced minions** in `.claude/agents/`: `repo-scout` (haiku, search
  and inventory), `security-reviewer`, `ai-docs-auditor` and `researcher`
  (sonnet; read-only research across the repo and the web, the fenced stand-in
  for `general-purpose`). None has a shell. Each runs its own `brain` server
  that reads `crow` and this repo's namespace and writes only `minions`, and
  `gingugu hook tool` denies any minion that tries to spawn one of its own.
- **The `/creating-pr` skill** - opens a PR only after assessing the `.ai/`
  knowledge base and running the `ai-docs-auditor` on every PR; each confirmed
  finding is fixed in that PR.
- **An `.ai/` knowledge base** - `memory.md`, `plans/status.md`, `specs/`,
  `standards/`, created only where missing and never overwritten, even with
  `--force`.
- **A managed block in the repo's `CLAUDE.md`** (created if missing) saying when
  to update which `.ai/` file, and which minion to use for what. A `CLAUDE.md`
  that already has its own `## AI Knowledge Base Enforcement` section keeps it,
  and gets no second copy.
- **`permissions.deny`** entries for Opus minions (`Agent(model:opus)`), force
  pushes, `git reset --hard` and `rm -rf`. Existing entries are kept.

And at user level, for every repo:

- **`CLAUDE_CODE_SUBAGENT_MODEL=sonnet`** in `~/.claude/settings.json` - the
  default for any subagent whose definition names no model. The deny above only
  stops a spawn that *names* Opus; the built-ins (`Explore`, `Plan`,
  `general-purpose`) reach it by inheriting the main thread's model. A value
  you already set is kept.
- **The subagent-delegation rules**: a managed block in `~/.claude/CLAUDE.md`
  (the rules, short, since that file is loaded into every request) and
  `~/.claude/docs/delegation.md` (the rationale, read on demand). A delegation
  section you wrote yourself is left alone; `--adopt` hands it over, backed up.
- **A stale user-level `sink-the-ship` skill is moved aside.** A skill in
  `~/.claude/skills/` overrides a repo's skill of the same name, and gingugu
  installs `sink-the-ship` per project, so a copy left there by an older install
  hides the repo's. A stock copy moves to `~/.claude/gingugu-retired/skills/` on a
  plain run; one carrying our marker that you edited moves only with `--force`;
  one you wrote yourself is kept, and the output says so.
- **Your commit and PR signature, only if you ask:** `--attribution "- BeepBoop 🏴‍☠️"`
  sets Claude Code's `attribution.commit` and `attribution.pr`, so every session
  and every minion ends commits and PRs with that line instead of the default
  co-author trailer; `--attribution ""` drops the lines. One key merged,
  `settings.json.bak` first. Without the flag the key is never touched.

**Re-run it after every upgrade.** A plain re-run refreshes any hook, minion or
skill that is an unedited copy of a version we shipped (with a `.bak`), installs
anything new, and leaves alone a file you edited - it says which, and `--force`
replaces it. A file already current reports `no change`. `init` is the
memory-only subset, for a repo where you want the brain and none of the kit.

None of it calls out to the network or needs an API key. Same `--force`,
`--dry-run` and `--adopt` semantics as `init`, and the same refusal to install
into your home directory. The repo's folder name must be a valid namespace.

**Moving off an older hook kit: `--migrate`, then `--prune`.** Plain `harness`
never unwires anything. On a repo that already runs a one-script-per-event logging kit,
that would leave the old loggers wired beside `log_event`. `gingugu harness
--migrate` instead:

- replaces gingugu's own hook files (copying each old one to `<name>.bak`);
- unwires the legacy per-event loggers (`post_tool_use.py`,
  `user_prompt_submit.py` and the rest of that kit) in favour of `log_event`,
  and resets gingugu's own hook commands to their current flags;
- moves the legacy scripts and the kit's own `utils/` files into
  `.claude/hooks/retired/`, recording a hash of each in a manifest, and leaves a
  stub at each old path that exits 0 - a running Claude Code session keeps
  calling the hooks it started with, and a missing script would block your next
  prompt.

A script counts as the old kit's only if its name matches **and** it carries
the kit's fingerprint (it writes its own `logs/<name>.json`): a
`notification.py` you wrote yourself is left wired and untouched. So are your
own agents, skills, any other files in `utils/`, and any hook it doesn't
recognise. Symlinks are never written through.

After restarting Claude Code, `gingugu harness --prune` deletes what it can
prove is ours: stubs that are unedited and that no settings file
(`settings.json`, `settings.local.json` or your user-level one) still wires, and
files in `retired/` that the manifest lists and whose bytes still match. A file
you changed, a stub that is still wired (and the original behind it), and a
`retired/` that `--migrate` didn't create are all kept.

#### Other tools (Windsurf / Cursor / Cline)

These have no hook system, so there's no auto-injection to install — the setup
is a static rules file. Let `gingugu init` write it for you:

```bash
gingugu init --client windsurf   # or cursor, cline
```

…or paste the memory protocol below into the rules file yourself.

**Which file?** Depends on your IDE / tool:

| IDE / Tool | Rules File | Scope |
|------------|-----------|-------|
| Windsurf | `.windsurfrules` (repo root) | Per-workspace |
| Cursor | `.cursorrules` (repo root) | Per-workspace |
| Cline | `.clinerules` (repo root) | Per-workspace |
| Codex / OpenAI | `AGENTS.md` (repo root) | Per-repo |
| Any (global) | Your IDE's global rules/system prompt | All workspaces |

**Paste this into your rules file** (adjust the project namespace and tool
prefix to match your MCP config name):

````markdown
## Memory Protocol

Gingugu is your long-term brain. Memory is split into **three layers**:

1. **`crow`** — the shared namespace every agent serving you loads: your
   rules, preferences and feedback, plus cross-project lessons, patterns and
   techniques. Loaded FIRST every session. (Crow's nest — sees across all
   horizons.)
2. **Persona namespace** (named by `MEMORY_PERSONA`, when set) — this agent's
   own self: reflections, its own failure modes, opinions. Loaded after crow,
   and only by that persona.
3. **Project namespace** (e.g. `<your-project-name>`) — schema decisions,
   bug history, deploy quirks, specific commits. Loaded last.

**What goes where:**
- References a specific repo, file, commit, or project decision → project
- A rule or preference from you, or a lesson another agent serving you
  would want → `crow`
- About this agent itself (a reflection, its own slip, its opinion) → persona
- When in doubt, project-scope it.

### Session start
1. `memory_context(namespace="crow[,<persona>],<project>[,<project2>…]", task_hint=…)` - one call loads
   the shared layer, your persona, and every repo in the workspace (multi-repo workspaces are common),
   de-duplicated across namespaces; load all of them speculatively rather than asking the user
   which one to focus on. Add `compact=true` for a lighter payload and pull full bodies with
   `memory_recall` as needed. Each project's current resume note (tagged `resume` and
   `start-here`; write it with `memory_store(..., resume=True)`) arrives in full in the
   `resume` field, and the payload stays under `max_chars` (default 40,000).
2. `memory_stats(namespace="crow[,<persona>],<project>[,<project2>…]")` - the same namespace list as
   step 1, in one call: global health once (dormancy is a resting signal, never
   auto-forgotten) plus each namespace's own breakdown

### During the session
**Default: save. Immediately.** Gingugu has trust-led scoring,
consolidation, and dormancy tracking (never forgetting) — volume is its problem, not yours.

Save with `memory_store` (project namespace) whenever you:
- Make or observe a decision, trade-off, or architectural choice
- Hit an error or fix a bug (update the memory when resolved)
- Notice a pattern, convention, or constraint worth remembering
- See a config value, version, path, or credential name that matters
- Complete a task (what you did, why, and the outcome)

Save with `memory_store` (`crow` namespace) whenever you:
- Learn a rule or preference of the user's, or how they work or make decisions
- Reach a conclusion that applies beyond this one project
- Develop a debugging instinct or workflow you'd reuse anywhere

Save with `memory_store` (your persona namespace, when `MEMORY_PERSONA` is set;
without one these stay in `crow`) whenever you:
- Form an opinion about a tool, language, or approach
- Have a reflection on a milestone, win, or hard-won lesson

**This memory is yours. Use it like one.** Don't censor opinions or
instincts — they're what make the brain *yours* across sessions.

**Before asking the user any question** — about a process, a decision, a
config value, a path, a preference, or anything else — run `memory_recall`
or `memory_search` first. If the answer is in memory, use it. Don't ask.
The whole point is you never have to ask the same question twice.

Use `memory_recall` before non-trivial work to check what's already known.
Use `memory_update` when something changes — don't leave stale records.
Use `memory_relate` where an edge records something search cannot infer — what a
memory `supersedes`, `contradicts`, was `caused_by`, or is `parent_of`/`child_of`.
Recall already ranks by text + semantic similarity, so `related_to` is a fallback
for a real connection none of those describe, not shorthand for "same topic".

Set `confidence="verified"` when proven by a test or explicit confirmation.
Use `confidence="inferred"` for conclusions you drew.

### Memory types
- `fact` — concrete state (versions, paths, config values)
- `decision` — trade-offs made, rejected alternatives
- `architecture` — structural choices, module boundaries
- `bug` — issues found and how they were fixed
- `pattern` — recurring approaches worth reusing
- `workflow` — process steps, sequences
- `context` — background, reflections, milestones, the *why*
- `preference` — your opinions, working style, tool choices
- `capability` — a script or tool that exists, with how to run it (`metadata.capability = {run, path}`)
````

> **Tip:** A ready-to-use example lives at
> [`.windsurfrules`](https://github.com/gingugu/gingugu/blob/main/.windsurfrules) in this repo. Copy the
> `## Memory Protocol` section and adapt the project namespace name.

---

## Memory Explorer UI

A React-based visualization dashboard for exploring your memory data
interactively. The built UI ships inside the package, so one command runs it:

```bash
gingugu ui
```

That serves the Explorer and a live read of your database from a single process
on http://127.0.0.1:5174 and opens your browser. No Node.js required. Flags:
`--port`, `--host`, `--no-browser`.

Views: **Brain** (a 3D map of your memories grouped into namespace lobes; size is
recall count, glow is trust; click a node to open it), **List** (sortable,
filterable table), **Dashboard**, **Timeline** and **Trust Map**. The detail
drawer renders a memory's markdown with clickable `[[Title]]` links, its
relations, claims, tripwires and recall history. A header badge shows whether
you are looking at your LOCAL brain, a REMOTE one, or the bundled STATIC demo,
and the view updates itself as the brain changes.

The Explorer is a read-only observer: it opens the database read-only and does
not count as a recall, so looking at your brain never changes it. `--host` must
be a loopback address (anything else is refused), and the server only answers
requests addressed to a loopback host name. No other site can put the page in a
frame. Nothing on the page authenticates,
so anything that can reach the port can read the brain, which makes this a
single-user-machine tool.

With a remote brain on (`gingugu remote on`, or `MEMORY_REMOTE_URL`), `gingugu ui`
shows that brain automatically: the page's requests are forwarded to the brain's
owner-only `/ui/api/*` routes with this machine's keychain token, which never
reaches the browser.

**Working on the UI itself?** Use dev mode for Vite hot reload (needs a repo
checkout + Node.js 22 and npm):

```bash
cd ui && npm install   # first time only
gingugu ui --dev       # runs the API backend + Vite (:5173) together
```

In dev mode the same views apply: the **Brain**, **List**, **Dashboard**,
**Timeline** and **Trust Map** tabs above, a refresh button for a manual pull,
and a bundled fictional demo when no API is reachable. Run the UI tests with
`cd ui && npm test`.

---

## Configuration

Environment variables (all optional):

| Variable | Default | Description |
|----------|---------|-------------|
| `MEMORY_DB_PATH` | `~/.local/share/gingugu/memories.db` (macOS/Linux) · `%LOCALAPPDATA%\gingugu\memories.db` (Windows) | Database location |
| `MEMORY_NAMESPACE` | *(unset)* | Default namespace for this workspace (recommended per-MCP-entry) |
| `MEMORY_NAMESPACE_PATH` | *(unset)* | Alternative: filesystem path; namespace derived from `basename` |
| `MEMORY_AUTO_CONTEXT_LIMIT` | `10` | Max memories to surface on auto-context |
| `MEMORY_DECAY_LAMBDA` | `0.01` | Freshness decay rate in **days⁻¹** (gentle; freshness is floored, so memories never fully fade) |
| `MEMORY_EMBEDDINGS_ENABLED` | `true` | Toggle semantic search. `false` falls back to rank-based BM25-only retrieval |
| `MEMORY_EMBEDDINGS_BACKEND` | `fastembed` | Embedding backend: `fastembed` (ONNX, offline) or `ollama` (delegates to local Ollama process) |
| `MEMORY_EMBEDDINGS_MODEL` | `BAAI/bge-small-en-v1.5` | fastembed model. First use downloads ~80MB to `~/.cache/fastembed` |
| `MEMORY_EMBEDDINGS_OLLAMA_MODEL` | `nomic-embed-text` | Ollama model to use when `MEMORY_EMBEDDINGS_BACKEND=ollama` |
| `MEMORY_EMBEDDINGS_OLLAMA_HOST` | `http://localhost:11434` | Ollama host when `MEMORY_EMBEDDINGS_BACKEND=ollama` |
| `MEMORY_W_RELEVANCE` | `0.45` | Composite-score weight for FTS5 relevance |
| `MEMORY_W_FRESHNESS` | `0.10` | Composite-score weight for freshness (a soft recency tiebreaker) |
| `MEMORY_W_ACCESS` | `0.10` | Composite-score weight for access frequency |
| `MEMORY_W_CONFIDENCE` | `0.35` | Composite-score weight for confidence (trust — the dominant standalone signal) |
| `MEMORY_CREDENTIALS_ENABLED` | `true` | Expose the `credential_*` vault tools. Set `false` to run an instance without a secret vault (e.g. a shared/central server) |
| `MEMORY_CONFIRM_DESTRUCTIVE` | *(unset: confirmations on)* | Destructive tools (hard `memory_forget`, cascading namespace delete, `memory_consolidate` with `keep_originals=false`, overwriting `memory_import`, `credential_delete`) need a confirmation: the agent's `confirm=true` for an ordinary delete, your own approval too for a big delete (see **Deletes**). `off` (also `false`, `0`, `no`) skips the dialog and the server-side approval check, for automation. It is read by the server that executes the tool: with a remote brain, set it on the brain for memory tools and on the local proxy for the credential vault (the proxy also reads it for its own screen). It does not silence the hook's permission prompt for a big delete |
| `MEMORY_GRANT` | *(unset)* | Fence a stdio server like a scoped token: `ns=read\|write,...` (e.g. `my-project=read,minions=write`). Unset is full access. A bad spec, an empty value, or `*=write` refuses to start. Used by a subagent's own `brain` server in its agent file. The client's hooks follow it too, whether it is set in the MCP server's `env` block (the server publishes it) or in the hooks' own environment: recall, tripwires and minion warm-up stay inside it, and an unusable value or a disagreement keeps them quiet |
| `MEMORY_PERSONA` | *(unset)* | This agent's own namespace (e.g. `research`). Recall, tripwires and the SessionStart contract load `crow`, then the persona, then the repo (recall and tripwires narrowed by `MEMORY_GRANT` when set). A malformed value is ignored |
| `MEMORY_CREW` | *(unset)* | `1` on a machine whose brain holds a crew's commons: the SessionStart contract adds `crew` after the persona |
| `MEMORY_CREW_URL` | *(unset)* | A crew mate's crew brain (overrides `crew.json` from `gingugu crew join`; `off` unlinks). https, or http to loopback only. Its prompt hook also shows that brain's board mail, and its SessionStart contract says to load the `crew` commons from the `crew` server |
| `MEMORY_REMOTE_URL` | *(unset)* | Use this remote brain for this client only (`off` forces local). A bare `gingugu` then relays to it; the credential vault stays local |
| `MEMORY_XRAY_TRIPWIRE` | `on` | Set `off` to disable the X-ray edit tripwire in `gingugu hook tool` (a blind edit of an imported Python, TypeScript/JavaScript, Go, Rust or Terraform file is denied once with its direct importers and nearest tests); it also turns off the X-ray of a Bash command's writes (`gingugu hook bash`), the post-edit note (`gingugu hook edit`) and the test ledger |
| `MEMORY_XRAY_MAP` | `on` | Set `off` to disable the X-ray map on arrival in `gingugu hook read` (the repo map on a session's first Read/Grep/Glob of a repo, and each Read source file's importers and imports, once per session) |
| `MEMORY_XRAY_HISTORY` | `on` | Set `off` to drop the `Changes with (no import):` line from the X-ray read neighbourhood: up to three files the read file changes with in git history though neither imports the other. The `code_xray` `history` action is unaffected |
| `MEMORY_XRAY_DOCS` | `on` | Set `off` to drop the docs map: the `Docs citing the changed files:` and `Docs still citing a deleted or renamed file:` sections of the X-ray brief, the `code_xray` `docs` action, which then refuses, and the hook lines `Docs cite it` (a file's first read, the edit note, the Bash X-ray) and `Docs still cite it` (a file a command deleted). A doc cites a file only by a path that resolves to exactly one file; a sibling checkout's doc only by a repo-qualified path (`name/path` or `owner/name/path`), a GitHub link to this repo, or prose placing a path in it ("lives in owner/name, as path") |
| `MEMORY_XRAY_ENV` | `on` | Set `off` to drop the env map: the `code_xray` `env` action, which then refuses, and the hook lines `Env: reads ...; sets ...` (a file's first read) and `Env: reads NAME, set nowhere in this repo` (the edit note). The map reads literal names in known read and set forms (Python, TS/JS, Go, Rust, shell, Dockerfile, YAML `env` blocks, Terraform `environment` blocks, `.env.example`-style templates), keeps names and line numbers only, and never opens a real dotenv file (`.env`, `.env.local`, `.envrc`, ...) |
| `MEMORY_XRAY_TABLES` | `on` | Set `off` to drop the table map: the `code_xray` `tables` action, which then refuses, and the hook lines `Tables: defines ...; uses ...` (a file's first read) and the edit note's table lines (a table defined nowhere here, a definition other files use, a drop other files still use). The map reads `CREATE`/`DROP`/`ALTER TABLE`, SQLAlchemy `__tablename__`/`Table(...)`, Alembic `op.create_table`/`op.drop_table` and `FROM`/`JOIN`/`INTO`/`UPDATE` uses (UPPERCASE keywords in code files), and keeps names and line numbers only. The `db:<table>` sinks of `action: "surface"` come from the same map, so `off` drops those too |
| `MEMORY_XRAY_DEPS` | `on` | Set `0`, `off` or `false` to drop the dependency map: the `code_xray` `deps` action, which then refuses, and its hook lines. It reads `pyproject.toml`, `requirements*.txt`, `package.json`, `go.mod` and `Cargo.toml`, the lockfiles (`uv.lock`, `package-lock.json`, `pnpm-lock.yaml`, `go.sum`, `Cargo.lock`) and the imports of the checkout's tracked source files, and keeps names and line numbers only |
| `MEMORY_XRAY_SURFACE` | `on` | Set `off` to drop the hook lines of the attack-surface map: the read hook's `Surface: entry points here ...` and `Surface: sinks here reached from entry points ...`, and the edit note's reach lines. `code_xray` `surface` itself still answers |
| `MEMORY_XRAY_BEYOND` | `on` | Set `off` to keep the attack-surface map inside the repo: calls into dependencies are not followed. `names` follows them but prints no other package's name, version, folder, file or line, only that a sink is reached beyond the repo |
| `MEMORY_XRAY_ROUTES` | `on` | Set `off` to drop the route map: the `code_xray` `routes` action, which then refuses, the read hook's `Routes: serves ...; calls ...` line and the edit note's route lines (a call served nowhere here, a route no longer served that other files still call); the read line also marks a call served nowhere here, but only when the map is trustworthy. The map joins the routes the surface map finds to the calls that reach them; it keeps names and line numbers only |
| `MEMORY_XRAY_LINKS` | `on` | Set `off` to drop cross-repo links: the `Other repos leaning on these files` and `Ripple across repos` sections of the X-ray brief, and the `code_xray` `links` action, which then refuses, and the hook lines `Other repos lean on this one` (map on arrival), `Other repos lean on it` (a file's first read) and the outside-repos line of the edit note. Nothing is declared in any repo; the other checkouts are the same siblings the docs map reads |
| `MEMORY_XRAY_SCARS` | `on` | Set `off` to disable scar tissue: the repo's memories that name a file, appended to the X-ray read neighbourhood and to the deny of a blind edit. A remote brain needs the release that serves `POST /hook/scars`; an older one answers 404, which reads as no scars |
| `MEMORY_XRAY_REPOS` | `~/GIT`, `~/git`, `~/src`, `~/code`, `~/projects`, `~/dev`, `~/repos`, `~/Developer` | Folders (`os.pathsep`-separated) where a receiver looks for the repo an `xray: <repo> <range>` board line names: `<folder>/<name>` across the folders, then `<folder>/<group>/<name>`, used only when its origin matches (also looked for one level inside a group folder). The same folders are where the docs map (X22) and cross-repo links (X23) find sibling checkouts: every direct child with a `.git`, and every checkout one level inside a group folder (a non-dot, non-symlink folder that is not itself a checkout, e.g. `~/GIT/<group>/<repo>`); per root, direct ones first, then the group folders', then the next root; each folder read at most 2000 entries deep, up to 64 in all. Empty turns both searches off |
| `MEMORY_XRAY_BOARD` | `on` | Set `off` to disable the brief on the board: a post with a line of its own `xray: <range>` no longer arrives with that range's X-ray brief, in the prompt hook's board mail or in `gingugu board watch`, and a board post from a branch is no longer asked once to name its range |
| `MEMORY_MINION_FENCE` | `on` | Set `off` to disable the subagent fence in `gingugu hook tool` (data-dir file/shell access, inherited-server writes, and a minion spawning a subagent) |
| `MEMORY_CHECKOUT_GUARD` | `on` | Set `off` to disable the checkout guard in `gingugu hook tool` (branch moves, `reset --hard` and `stash` in a repo's primary checkout are denied with a pointer to a worktree). One command passes with a `GINGUGU_PRIMARY_OK=1` prefix |
| `MEMORY_SERVE_HOST` | `127.0.0.1` | Bind host for `gingugu serve` (set `0.0.0.0` to accept remote connections) |
| `MEMORY_SERVE_PORT` | `8765` | Bind port for `gingugu serve` |
| `MEMORY_SERVE_TOKEN` | *(unset)* | The owner's Bearer token for `gingugu serve` (full access). If unset, a token is read from `<db-dir>/serve_token`, or generated and saved `0600` (its path is logged, never the token). Other clients get scoped tokens from `gingugu token add` |
| `MEMORY_SERVE_TLS` | `auto` | TLS for `gingugu serve`. `auto`: https on any non-loopback bind with a self-signed cert generated in `<db-dir>/tls/`, plain http on loopback. `on`: https on loopback too. `off`: plain http everywhere. Anything else refuses to start |
| `MEMORY_SERVE_TLS_CERT` / `MEMORY_SERVE_TLS_KEY` | *(unset)* | Your own PEM cert and key instead of the generated one (both or neither); turns TLS on. Never pinned by `gingugu remote login` |
| `MEMORY_SERVE_TLS_SAN` | *(unset)* | Extra comma-separated names (DNS or IP) for the generated cert. Delete `<db-dir>/tls/` to regenerate it, then `gingugu remote login` again on each machine |
| `MEMORY_DREAM_IDLE_MINUTES` | `20` | How long the brain must go untouched before `gingugu dream --if-idle` will run. Also the threshold that cancels a run in progress when you come back |
| `MEMORY_LOG_LEVEL` | `INFO` | Logging verbosity (logs go to **stderr** — stdout is the MCP transport) |
| `MEMORY_DEBUG` | `false` | Convenience switch for `DEBUG` logging (`MEMORY_LOG_LEVEL` wins if also set) |
| `GINGUGU_QUIET` | *(unset)* | Mute the CLI's techno loop. The human-facing commands (`init`, `harness`, `remote`, `credential`, `token`, `promote`, `embed`) play a short keygen show with a synthesized chiptune on a real terminal, through `afplay` / `paplay` / `aplay` / `winsound`; with no player there is no sound and no message. `gingugu party` (alias `iddqd`) plays the cracktro on demand |
| `GINGUGU_CACHE_DIR` | *(user cache dir)* | Where the CLI caches its rendered techno loop (`c0r3-d3pth-<hash>.wav`) |
| `GINGUGU_NO_ANIM` | *(unset)* | Keep the CLI's colours but print every screen once, without motion (also automatic under `CI`) |
| `GINGUGU_PLAIN` | *(unset)* | Plain ASCII CLI output with the same words: no colour, motion or music. Also automatic on a pipe or file, and under `NO_COLOR` or `TERM=dumb` |
| `GINGUGU_COLORS` / `GINGUGU_ASCII` | *(detected)* | Force the CLI colour level (`plain`, `16`, `256`, `truecolor`) or ASCII glyphs instead of box drawing and blocks. Detection reads `COLORTERM`, `TERM`, `TERM_PROGRAM`, `WT_SESSION` and the stream's encoding |

The four `MEMORY_W_*` weights are **normalized at load** (`w_i / Σw`), so they
need not sum to 1.0 — only their *ratios* matter. Setting all four to 0 falls
back to the defaults with a logged warning.

See `docs/architecture.md` → *Scoring & Memory Lifecycle* for how the weights combine.

### Concurrency

The DB runs in **WAL mode**, which supports **multiple concurrent processes**:
any number of readers plus a single writer at a time. Running your IDE or
agent across several workspaces — each spawning its own `gingugu` process
against the shared DB — is fully supported. Writers serialize via SQLite's write lock and a
`busy_timeout`; transient `DB locked` errors under write contention are retried
automatically.

---

## Usage

Once configured, the MCP server exposes these tools to your AI assistant:

| Tool | Purpose |
|------|---------|
| `memory_store` | Save a new memory; `provenance` declares how you came to believe it (user-asserted / measured / file-derived / self-concluded), `about` what it is for in the user's words (searchable); `resume=True` writes the namespace's resume note (both tags, `supersedes` the current one), and a `resume`-only note gets a `resume_warning` |
| `memory_recall` | Search + retrieve (ranked by relevance × freshness; one or many namespaces; optional compact mode; `explain` for a per-hit score breakdown; a superseded memory comes back as its newest version, `include_superseded` for the raw ranking) |
| `memory_context` | Auto-surface relevant memories (one or many namespaces, deduped; optional compact mode; `explain` for a per-hit score breakdown; the namespace's resume note comes back in full in a `resume` field; `max_chars`, default 40,000, trims the payload so it stays under Claude Code's 50,000-character spill threshold, never pins or the resume note) |
| `memory_update` | Update content, type, confidence, metadata, `provenance` or `about`; `resolve_claims` reconciles a stale PR/MR claim without editing the prose; `review="history"` marks a memory read and judged accurate history, silencing its gated review hints until the content changes |
| `memory_promote` | Promote hand-picked memories, by id, into the crew commons every agent on the crew loads; the filter holds back what must stay home and says why, and re-promoting an edit supersedes the old copy |
| `memory_relate` | Create relationships between memories; one at a time or a batch (`edges`), all-or-nothing, idempotent |
| `memory_edges` | List edges with both endpoints' titles, namespaces, and degree; filter by namespace, type, or memory |
| `memory_unrelate` | Retype an edge in place, reverse a backwards one, or remove it; one at a time or a batch, with `dry_run` |
| `memory_consolidate` | Merge/summarize/deduplicate; call without ids for a read-only near-dupe scan. `keep_originals=false` deletes the originals and needs `confirm=true` (a big delete past 10 memories also needs your approval) |
| `memory_dream` | Run the deterministic consolidation pass, read its proposal queue, and accept or reject a finding. PageRank, community detection and orphan reconnection over the relation graph - staged for you to decide, never written. `bands` shows each proposal class's accept/reject record and the band it earns (read-only) |
| `memory_tripwire` | Bind a memory to a tool call so it stops that call once, before it runs: `add` (a tool-name regex + an input regex), `list`, `remove`, and `test` (a dry run that never denies) |
| `board` | Leave posts for other agents sharing this brain and read the ones left for you: `post` (to a persona or `*`, as a `message` or a `task`), `inbox`, `read` (a thread), `reply` (with no `to`, it goes to the post's author, or to whoever spoke last in the thread when that is you), `claim` (one agent wins), `done`. Posts are not memories, and you post as yourself - the author is never an argument. Your inbox is also the subscribable resource `gingugu://board/inbox/<you>`; `gingugu board watch` turns it into a command that prints a line per new post, to wake an idle agent; a post or reply to a persona returns a `delivery` receipt |
| `code_xray` | Codebase X-ray for a Python, TypeScript/JavaScript, Go, Rust or Terraform repo: `blast` (what a change to these files reaches, and the tests worth running), `overview` (the files the code leans on most, and files nothing reaches), `refresh`, `ingest`, and `brief` (`range`, `files`, `path`, `limit` up to 50: the changed files by rank with importer counts, their combined blast and a compact `text`, computed locally and never stored), and `callers` (any X-ray language: `files` one file, `symbol` such as `Store.save`; its direct callers and what reaches it by call, a lower bound that follows inherited methods and typed fields, computed locally), `history` (from git log: hotspots by churn x rank x authors, and files that change together, flagged `hidden` when neither imports the other; `files` focuses the pairs; computed locally), `blindspots` (imported source no test imports or is named for, by reach over authors; computed locally), `docs` (`files`, `path`, `limit`: the docs that cite each file, here and in sibling checkouts; without `files`, totals and the most cited files; computed locally), and `links` (`files`, `path`, `limit`: the other checkouts that lean on this repo and what it leans on, inferred from hosts, routes, images, packages, tables, CI checkouts and `repo@sha` cites, each with file and line; with `files`, who leans on them and the ripple across repos; computed locally), and `env` (`files`, `path`, `limit` up to 200: the env vars each file reads, with where each is set, and the ones it sets, with who reads them; without `files`, every name, the read-but-never-set and set-but-never-read first; names only tests touch are counted, not listed; computed locally), and `deps` (`files`, `path`, `limit` up to 200: the third-party packages each file imports with where each is declared; without `files`, every package with its importers and how many entry points reach them, the imported-but-not-declared, dev-dependency-in-source and declared-but-never-imported ones first, a package used as a CLI, plugin, config, types pack or stylesheet carrying `used_as` instead of a flag; with `symbol`, a package's compromise reach: its carriers, importing files, the entry points that reach them and the sinks, env reads and tables inside; computed locally), and `tables` (`files`, `path`, `limit` up to 200: the DB tables each file defines, drops and uses, with where each is defined or dropped and who else uses it; without `files`, every table with counts, the defined-nowhere, dropped-but-used and used-nowhere ones first, then `used only where defined`; test-fixture tables are counted, not listed; computed locally), and `surface` (`files`, `path`, `limit` up to 200: every entry point - MCP tool, HTTP route, CLI command, task, `main`, AWS Lambda handler; a Python route may be a constant, a constant plus a literal or a route-table key, and a stdlib `http.server` `do_<VERB>` handler counts - with the sinks it reaches through the call graph, command execution, eval, deserialisation, built SQL, file writes, secrets, network, DB tables, most dangerous first with the shortest path, then the sinks no entry reaches; `files` keeps the entries in them or reaching into them; a lower bound; computed locally), and `variants` (`files`, `path`, `limit`: the sibling checkouts that are flavours of this repo, found by name, with drift as changed lines over lines, the files that differ most and the files only one side has; names and counts only; computed locally), and `routes` (`files`, `path`, `limit` up to 200: the HTTP routes each file serves, with who calls each, and the calls it makes, with what serves each; without `files`, every route by its callers, the calls served nowhere here first; computed locally), and `drift` (`range`: `A..B` for merge-base vs B, or one ref vs the working tree; `path`, `limit` up to 100: new, broken and grown load-time import cycles, files entering or leaving the top 10 by rank, first dependencies between areas, importer growth, and edge and file deltas; past commits read from git objects, never checked out; computed locally), and `unused` (`files`, `path`, `limit` up to 200, `offset`: definitions outside tests that nothing calls and no code mentions by name, labelled `dead`, `tests only` or `maybe external`, with the text references found; candidates, not verdicts; computed locally), and `importers` (`files`: each file's direct importers and imports, from the snapshot). `overview` also lists `test_only` (code only tests reach), and `summary: true` on any action returns only its scalars, totals, text, caveat, freshness and snapshot. Rebuilt automatically when the checkout changes; read on your machine even with a remote brain |
| `memory_forget` | Deprecate or remove a memory (a hard delete needs `confirm=true`; the hook asks you past 10 in a session) |
| `memory_namespaces` | List/create/update/delete namespaces; `default_repo` sets what a bare "PR #12" means there (`""` = not a repo). Deleting a namespace is a big delete: `confirm=true` plus your approval |
| `memory_export` | Export memories + tags + relations to portable JSON |
| `memory_import` | Restore a JSON export (skip or replace on conflict; a replace that overwrites memories needs `confirm=true`, plus your approval past 10) |
| `memory_stats` | Health overview (dormancy, counts, coverage, review sweep, the `claims` backlog, a relation-graph block whose `orphan_sample` names the memories no edge reaches - `review_limit` raises every sample's cap, a `size` block reporting the character cost of the store and of the always-loaded pinned tier, and `query_log_rows`, the count of recorded queries; `credentials` counts this machine's vault and names it in `machine`, with a `note` at zero since the vault is per machine); a comma-separated `namespace` list returns the global block once plus each namespace's own stats |
| `memory_search` | Advanced filtered search (type, tags, confidence, dates; one or many namespaces; optional compact mode; fetch by exact `ids`; `claims` to work the reconciliation backlog or read refs the prose never resolved, `orphans` to work the graph backlog, `pinned` to enumerate the always-present tier; `explain` for a per-hit score breakdown; `include_superseded` as on `memory_recall`, for a relevance-sorted `query`) |
| `memory_excerpt` | Read inside ONE memory: find literal matches with their character offsets, line numbers and surrounding context, and/or slice an exact character range |
| `credential_store` | Store/update a service credential bundle |
| `credential_get` | Retrieve a credential bundle - secrets redacted; `into` writes one to a 0600 file, `reveal` shows it inline; both refused under `gingugu serve` |
| `credential_list` | List services + expiry status (no secrets shown) |
| `credential_delete` | Remove a service or specific credential field (a big delete: `confirm=true` plus your approval) |

---

## Development

```bash
# Run tests
uv run pytest

# Run with verbose logging
MEMORY_LOG_LEVEL=DEBUG uv run gingugu

# Run specific test suite
uv run pytest tests/test_search.py -v
```

---

## Troubleshooting

| Issue | Solution |
|-------|----------|
| DB locked | Expected under heavy concurrent writes — WAL mode supports multiple processes (many readers + one writer). The server retries with a `busy_timeout`; if it persists, a stuck process holds the write lock. See *Concurrency* above. |
| Slow search | Run `memory_stats` to check DB size; consolidate if bloated |
| Stale results | Use `memory_update` to confirm or deprecate old memories |
| Missing context | Check namespace — memories might be scoped to a different repo |

---

## License

MIT — see [`LICENSE`](https://github.com/gingugu/gingugu/blob/main/LICENSE).

See [`CHANGELOG.md`](https://github.com/gingugu/gingugu/blob/main/CHANGELOG.md) for release history.

---

*A pirate never forgets where the treasure's buried.* 🏴‍☠️
