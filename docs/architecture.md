# 🏗️ Architecture — Gingugu

## Overview

Gingugu is the brain your coding agents share: a **Python MCP server** using **SQLite + FTS5** for persistent, structured, searchable memory, with code understanding, guardrails and agent coordination built on it. It works with any MCP client — Windsurf, Claude Code, Claude Desktop, Cursor, Cline, and friends.

Two transports ship. **stdio** is the default (`gingugu`): the client spawns the
server as a child process, and the brain stays entirely on one machine.
**Streamable HTTP** (`gingugu serve`) puts the same tool surface behind a
Bearer-token-authenticated endpoint with a `/healthz` probe, for a single brain
shared across machines or clients. The owner token has full access; each extra
client can hold a scoped token limited to named namespaces (see
[Scoped Tokens](#scoped-tokens)). The transport is the only thing that differs;
tools, storage and ranking are identical on both.

A third path is the **stdio proxy**: when a remote brain is selected
(`gingugu remote on`, or `MEMORY_REMOTE_URL`), a bare `gingugu` does not open the
local DB. It relays the client's stdio to `gingugu serve` over streamable HTTP,
so every client config stays `command: gingugu`. The proxy sends the machine's
owner token (a crew mate's proxy: its scoped token) only to `POST /token/derive`, which trades it for a short-lived **derived
token** carrying the client's `MEMORY_GRANT`, home namespace and an origin (the owner
token's name, stamped server-side); the proxy uses
that on `/mcp` and refreshes it, and never falls back to the local DB.
The Claude Code hooks follow the same switch: with a remote brain on, prompt
recall, tripwires and minion warm-up stop reading the local DB and ask the brain
over owner-token `POST /hook/*` routes (a crew mate's scoped token may read only `/hook/inbox`, its own mail), keeping per-session suppression on
the machine (see **Hooks in remote mode** in `.ai/specs/dataflow.md`).
`gingugu ui` (the Memory Explorer) follows the same switch: it is a read-only
observer that answers from the local DB, or with a remote brain on forwards to
the brain's owner-only `GET /ui/api/*` (see **Explorer read path** in
`.ai/specs/dataflow.md`). It binds loopback only and credits no recall.
The proxy also serves this machine's credential vault locally, so a
`credential_delete` is checked on this machine by the vault itself. A big delete
(see **Destructive calls** below) is checked by the proxy before the call is
relayed to the brain, because the person's approval is recorded here, beside the
hook, where the brain cannot see it. The brain's own dialogs (a hard forget with
`confirm` omitted, say) relay through unchanged - except for a client known to show
no dialog (Claude Code's VS Code extension), whose `initialize` the proxy forwards
without `elicitation`, so the brain tells it to ask and call again with
`confirm=true` rather than relaying a question nobody sees.

---

## System Design

```mermaid
graph LR
    subgraph MCP Client
        A[AI Assistant<br/>Windsurf · Claude Code · Cursor · …]
    end

    subgraph Proxy Mode
        X[Stdio Proxy<br/>gingugu with a remote brain]
    end

    subgraph MCP Server Process
        B[Server Layer<br/>stdio · streamable HTTP]
        V[POST /token/derive · release<br/>derived tokens]
        U[POST /hook/*<br/>recall · tripwires · trip · warmup · inbox · scars]
        UI[GET /ui/api/*<br/>Explorer reads, owner token only]
        C[Tool Handlers]
        D[Search Engine]
        E[Decay Engine]
        F[Context Engine]
        G[Consolidation Engine]
        L[Dream Pass<br/>PageRank · clusters · orphans]
        K[Credential Vault]
    end

    subgraph Claude Code Hooks
        CH[SessionStart, after compaction<br/>gingugu hook compact<br/>clears the already-shown lists]
        PH[UserPromptSubmit<br/>gingugu hook prompt]
        Y[PreToolUse<br/>gingugu hook tool<br/>tripwires · X-ray · minion fence · checkout guard · big-delete gate]
        PO[PostToolUse<br/>gingugu hook read · hook bash · hook edit<br/>X-ray map on arrival · shell writes · after an edit]
        Z[SubagentStart<br/>gingugu hook subagent]
    end

    subgraph Memory Explorer
        EX[gingugu ui<br/>loopback only · read-only]
    end

    subgraph Subagent
        M[Minion]
        N[Fenced stdio server<br/>MEMORY_GRANT]
    end

    subgraph OS Scheduler
        S[cron · launchd · Task Scheduler<br/>gingugu dream --if-idle]
    end

    subgraph Remote client CLI
        DC[gingugu dream<br/>on a machine with a remote brain]
    end

    subgraph Storage
        H[(SQLite DB)]
        I[FTS5 Index]
        P[(proposals<br/>queue)]
        Q[(activity<br/>heartbeat)]
        R[(dream_lock)]
        T[(query_log · query_acts<br/>questions asked, what came of them)]
        W[(tripwires<br/>action triggers)]
        BP[(board_posts · board_reads<br/>agent board)]
        XR[(xray_snapshots · files · edges<br/>codebase X-ray)]
        XG[(hook-sessions/<br/>X-ray graph + symbol caches)]
    end

    subgraph OS Secrets
        J[OS Keychain<br/>via keyring]
    end

    A <-->|MCP Protocol| B
    A <-->|stdio, remote brain selected| X
    X -->|owner token, once| V
    X <-->|MCP over HTTP, derived token| B
    X -->|credential_* on this machine,<br/>in-memory MCP session| K
    B --> C
    C --> D
    C --> E
    C --> F
    C --> G
    C --> L
    C --> K
    C -.->|confirmation dialog:<br/>destructive calls, confirm omitted| A
    D --> H
    D --> I
    E --> H
    F --> H
    G --> H
    L -->|reads only| H
    L -->|writes only| P
    K --> H
    K --> J
    C -->|stamps every tool call but a board inbox read| Q
    C -->|records each query, and each fetch · update · relate · forget| T
    C -->|add · list · remove · test| W
    C -->|post · inbox · read · claim · done| BP
    C -->|ingest · refresh · blast · overview| XR
    C -->|brief · callers · history · blindspots · docs · links · env · tables · deps · routes · surface · variants · drift, stdio only: nothing stored| XG
    X -->|brief · callers · history · blindspots · docs · links · env · tables · deps · routes · surface · variants · drift, answered on this machine| XG
    A -->|each pending tool call| Y
    Y -->|reads matches| W
    Y -->|logs each trip| T
    Y -->|local: X-ray edit check| XG
    A -->|each Read · Grep · Glob| PO
    PO -->|local: map and neighbourhood| XG
    A -->|spawns| M
    Y -->|stashes a fenced agent's task prompt| Z
    Z -->|read-only, under the grant| H
    Z -->|warm-up context| M
    M <-->|MCP| N
    N -->|grant-scoped| H
    M -->|each tool call: fence first| Y
    A -->|each prompt| PH
    PH -->|local: read-only search| H
    PH -->|remote brain: recall| U
    Y -->|remote brain: rules, trips| U
    Y -->|remote brain: scar tissue| U
    PO -->|remote brain: scar tissue| U
    Z -->|remote brain: warm-up| U
    U -->|reads read-only| H
    U -->|logs hook prompts and trips| T
    EX -->|local: read-only| H
    EX -->|remote brain: owner token| UI
    UI -->|reads read-only| H
    S -->|run only if idle| Q
    S -->|one runner at a time| R
    S --> L
    DC -->|owner token, once; released at exit| V
    DC <-->|MCP over HTTP, derived token: memory_dream| B
```

The scheduler edge is the whole of the "runs while nobody is there" design:
there is no daemon in the server process. The OS timer supplies recurrence, the
`activity` heartbeat supplies the judgment about whether now is the moment, and
`dream_lock` keeps a scheduled run from colliding with a hand-run. Note the
direction of the two dotted concerns - the handlers only ever *write* the
heartbeat, and the scheduler only ever *reads* it. The scheduler belongs on the
machine that holds the brain: on a client whose brain is remote, `gingugu dream`
never touches a local file and instead calls the brain's `memory_dream` over
HTTP with a derived token (the `DC` edges), and it refuses `--if-idle`.

The `PreToolUse` path is the other client-side entry: Claude Code runs
`gingugu hook tool` before every tool call, it reads `tripwires` and, on a
match, denies the call once with the memory as the reason and logs the trip to
`query_log`. It also denies a blind edit of a source file (Python, TypeScript/JavaScript,
Go, Rust, Terraform) that other files import - one this session never read or wrote since its last compaction - once, with its direct
importers, reach and nearest tests (the X-ray), plus the scar tissue for that file
(the repo's bug, decision and architecture memories that name it): the graph
is built locally from the checkout and never touches the brain (only the scar lookup can,
over `POST /hook/scars` in remote mode), the deny is not
logged, and when a tripwire fires on the same call the two share one deny. It
also runs the checkout guard, which denies every time a git command that would
move or empty a repo's shared primary checkout, and the big-delete gate, which answers
`ask` for a big delete so Claude Code shows its own permission prompt (see
**Destructive calls**). Order: minion fence, checkout guard, big-delete gate, X-ray. It
never touches the MCP server process.

`PostToolUse` is a fourth: `gingugu hook read` runs after every `Read`, `Grep`
or `Glob` and adds context next to the result, never a block. The first such call
in a repo per session brings a map (file count, languages, import edges, tests,
the most-imported files, entry points), and each source file read brings its
neighbourhood (rank, importers, nearest tests, imports, and in any language the most-called
definitions), once per file per session, followed by that file's scar tissue (`Scar
tissue: N memories name this file:` and the top three; derived at read time from the
repo's own project namespace, never stored; switch `MEMORY_XRAY_SCARS`), after a
`Changes with (no import):` line naming up to three files it changes with in git history
though neither imports the other (X4; switch `MEMORY_XRAY_HISTORY`). `gingugu hook edit` runs after every `Edit`,
`Write` or `MultiEdit` (doorway `post_edit_xray.py`): after an edit of a source file (any language X-ray parses) it
names the cross-file callers of the definitions the new text landed in and the tests
nearest them, once per definition per session, from the cached symbol graph. After an
`Edit` or `MultiEdit` of any file it also lists who still reads a key the edit removed
(`xray/literals.py`): a quoted literal, or an unquoted Python keyword argument or TS/JS
object key, found with one `git grep` per key (1s timeout) and labelled `Text matches,
not import edges`; five are named, more than 40 files gives a count, and unquoted keys
are read everywhere but non-test code. At most three keys per edit, each once per session
per repo. Each such note records its test predictions in a local ledger, and the Bash `PostToolUse`
path records the failed test files of every test run it recognises (pytest, vitest, jest, `npm`/`pnpm`/`yarn`/`bun test`, `go test`, `gotestsum`); `gingugu xray score` says
how the predictions fared. It uses the same locally built graph cache as the edit
check and never touches the MCP server process (the brain is asked only for scar tissue, in remote mode), and `MEMORY_XRAY_MAP=off`
turns off the map and neighbourhood; the note after an edit and the test ledger
follow `MEMORY_XRAY_TRIPWIRE`.

A second `PostToolUse` doorway, matched to `Bash`, runs `gingugu hook bash` (the same
entry module): the X-ray of a shell command's writes (X15, below). It is a separate
doorway because `gingugu init` skips an entry that already exists, so a widened
matcher would never reach a repo that is already initialised. A third, matched to
`Edit|Write|MultiEdit`, runs `gingugu hook edit` (the note after an edit) for the same
reason.

`SubagentStart` is the third: `gingugu hook subagent` warms a minion whose agent
file declares `MEMORY_GRANT`. The spawning `Agent` call's prompt is stashed by
the `PreToolUse` hook (`hook-sessions/spawns-<session>.json`, 300s TTL) and used
as the task hint; ranking runs on a read-only connection under the grant, first
narrowed to what the spawning client's grant can read. All four hooks apply
that client grant to the namespaces they look up. The grant is what the
client's own gingugu servers published (`client_grants.py`: each server writes
its grant and ancestor chain before serving; a hook takes the publications
meeting it at its nearest ancestor, never above its client), and the hook's own
`MEMORY_GRANT`, if set, must agree - any disagreement keeps the hooks quiet. A
fenced server's publication outlives a crash, so a fenced client with no live
server keeps quiet hooks too. Inside
a subagent (`agent_id` present) the `PreToolUse` hook also applies the minion
fence (`minion_fence.py`): no file or shell access to the brain's data
directory, no writes through the inherited full-brain server, and no `Agent` or
`Task` call - a minion never spawns a minion. A minion's own stdio server is fenced by
`MEMORY_GRANT` through the same store chokepoints as a scoped serve token.

---

## Data Model

### Core Tables

#### `namespaces`
```sql
CREATE TABLE namespaces (
    id          TEXT PRIMARY KEY,  -- UUID
    name        TEXT NOT NULL UNIQUE,
    path        TEXT,              -- filesystem path (e.g., repo root)
    description TEXT,
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);
```

#### `memories`
```sql
CREATE TABLE memories (
    id              TEXT PRIMARY KEY,  -- UUID
    namespace_id    TEXT NOT NULL REFERENCES namespaces(id),
    type            TEXT NOT NULL,     -- fact|decision|pattern|bug|architecture|preference|workflow|context|capability
    title           TEXT NOT NULL,
    content         TEXT NOT NULL,
    confidence      TEXT NOT NULL DEFAULT 'inferred',  -- verified|inferred|stale|deprecated
    source          TEXT,             -- where this came from
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL,
    last_accessed   TEXT NOT NULL,
    last_confirmed  TEXT,
    access_count    INTEGER DEFAULT 0,
    metadata        TEXT,             -- JSON blob for flexible extra data
    pinned          INTEGER NOT NULL DEFAULT 0,  -- always load in memory_context, exempt from ranking
    provenance      TEXT,             -- user-asserted|measured|file-derived|self-concluded; NULL if never declared
    about           TEXT              -- what the memory is for, in the user's words; NULL if never declared
);

-- Partial index: only ever indexes the handful of pinned rows, so the
-- context-load lookup stays cheap regardless of table size.
CREATE INDEX idx_memories_pinned ON memories(namespace_id, pinned) WHERE pinned = 1;
```

#### `memories_fts` (FTS5 Virtual Table)
```sql
CREATE VIRTUAL TABLE memories_fts USING fts5(
    title,
    content,
    about,
    content=memories,
    content_rowid=rowid,
    tokenize='porter unicode61'
);

-- Required sync triggers (FTS5 contentless-delete pattern)
CREATE TRIGGER memories_ai AFTER INSERT ON memories BEGIN
    INSERT INTO memories_fts(rowid, title, content, about)
    VALUES (new.rowid, new.title, new.content, new.about);
END;

CREATE TRIGGER memories_ad AFTER DELETE ON memories BEGIN
    INSERT INTO memories_fts(memories_fts, rowid, title, content, about)
    VALUES ('delete', old.rowid, old.title, old.content, old.about);
END;

CREATE TRIGGER memories_au AFTER UPDATE ON memories BEGIN
    INSERT INTO memories_fts(memories_fts, rowid, title, content, about)
    VALUES ('delete', old.rowid, old.title, old.content, old.about);
    INSERT INTO memories_fts(rowid, title, content, about)
    VALUES (new.rowid, new.title, new.content, new.about);
END;
```

**`rowid` vs. `id` — read this before writing joins.** `memories.id` is a
`TEXT` UUID, so SQLite maintains a *separate* implicit integer `rowid`. The FTS5
external-content table is bound to that `rowid` (`content_rowid=rowid`), and the
triggers above sync on `new.rowid` / `old.rowid`. Consequences:

- **All FTS joins must be on `rowid`**, never `id`:
  `JOIN memories m ON m.rowid = memories_fts.rowid`.
- **Never run `VACUUM` while FTS is live without a follow-up
  `INSERT INTO memories_fts(memories_fts) VALUES('rebuild')`** — `VACUUM` can
  renumber rowids and desync the index.
- External code/relations reference memories by the stable `id` UUID; only the
  FTS layer uses `rowid`. Keep that boundary inside `search.py`.

#### `tags`
```sql
CREATE TABLE tags (
    id   TEXT PRIMARY KEY,
    name TEXT NOT NULL UNIQUE  -- normalized: lowercase, trimmed, internal whitespace collapsed to single '-'
);
```

**Normalization rule:** tag names are normalized before insert/lookup via
`re.sub(r"\s+", "-", name.strip().lower())`. Callers may pass `"Python Async"`,
storage will see `"python-async"`. This prevents fragmentation across casing
and whitespace variants.

#### `memory_tags`
```sql
CREATE TABLE memory_tags (
    memory_id TEXT NOT NULL REFERENCES memories(id) ON DELETE CASCADE,
    tag_id    TEXT NOT NULL REFERENCES tags(id) ON DELETE CASCADE,
    PRIMARY KEY (memory_id, tag_id)
);
```

#### `relations`
```sql
CREATE TABLE relations (
    id              TEXT PRIMARY KEY,
    source_id       TEXT NOT NULL REFERENCES memories(id) ON DELETE CASCADE,
    target_id       TEXT NOT NULL REFERENCES memories(id) ON DELETE CASCADE,
    relation_type   TEXT NOT NULL,  -- supersedes|related_to|caused_by|contradicts|parent_of|child_of
    created_at      TEXT NOT NULL,
    metadata        TEXT            -- JSON
);
```

#### `access_log`
```sql
CREATE TABLE access_log (
    id          TEXT PRIMARY KEY,
    memory_id   TEXT NOT NULL REFERENCES memories(id) ON DELETE CASCADE,
    accessed_at TEXT NOT NULL,
    context     TEXT  -- MCP session id; NULL when no session is in flight
);

CREATE INDEX idx_access_log_memory_time ON access_log(memory_id, accessed_at);
```

**`context` is the co-access grouping key.** Every row written by one
`record_accesses` call carries the id of the MCP session that asked, so the log
can answer "which memories are retrieved *together*" and not just "when was
this read". The identity names the client's conversation on its transport
(`inbound.py`): one id per process on stdio, which runs one client per
process, and a digest of the `Mcp-Session-Id` header on `gingugu serve`, so a
process-level id there would not manufacture co-access between clients that
never shared a conversation. A sessionless (2026-07-28) HTTP client gets `NULL`.

It is `NULL` whenever no session is in flight - tests, CLI paths, background
maintenance. That is deliberate: a shared placeholder would group unrelated
rows into one enormous false session, and "unknown" is true where "these belong
together" would not be.

**Retention:** `access_log` is pruned to a rolling 90-day window opportunistically
on **both** `memory_stats` calls and write operations (`memory_store` /
`memory_update`), guarded by a cheap throttle (skip if pruned within the last
hour) so it can't grow unbounded when `memory_stats` is rarely called. Aggregate
counts are denormalized onto `memories.access_count`, so trimming the log is
non-destructive to ranking. `query_log` (below) is the opposite: it is never
pruned.

#### `query_log`
```sql
CREATE TABLE query_log (
    id          TEXT PRIMARY KEY,
    session_id  TEXT,           -- MCP session id (hashed agent session for hook rows); NULL if unknown
    tool        TEXT NOT NULL,  -- recall | search | context | hook | tripwire
    query       TEXT NOT NULL,  -- stripped, capped at MAX_QUERY_CHARS (2000)
    namespaces  TEXT NOT NULL,  -- comma-separated scope searched, or '*' for every namespace
    result_ids  TEXT NOT NULL,  -- JSON array of memory ids, rank order, de-duplicated
    created_at  TEXT NOT NULL,
    extra_ids   TEXT NOT NULL DEFAULT '[]'  -- returned beside the ranked hits (022)
);

CREATE INDEX idx_query_log_created ON query_log(created_at);
CREATE INDEX idx_query_log_session ON query_log(session_id, created_at);  -- 022
```

One row per query (migration 015). `access_log` has one row per *returned
memory*, so it never sees the question and a query that returned nothing leaves
no trace; `query_log` records both, and those misses are the point. It is its
own table for that reason. `result_ids` is a JSON array rather than a join
table because it is written once, read whole, and its order is the point.

Written by `memory_recall` (always), `memory_search` (only with a `query`),
`memory_context` (only with a `task_hint`) and the involuntary-recall hook
(`tool='hook'`, which carries the hashed agent session, so hook rows do not join
to `access_log`; `query_acts` looks under both) and the tripwire hook (`tool='tripwire'`: the matched text and the
tripped memory ids; misses are not logged). `namespaces` is `*` for an unscoped read and for a scoped read
that widened. Blank queries are not logged. Logging is best-effort: it never
commits on its own and swallows `sqlite3.Error`, so retrieval never fails over
bookkeeping.

**Retention:** never pruned. `access_log` can be trimmed because its aggregate
lives on `memories.access_count`; nothing summarises `query_log`, so its rows
are the only copy.

`extra_ids` (migration 022) holds what `memory_recall` returned beside its ranked
hits - related extras and capability pointers - never repeating a ranked hit; it is
written only when non-empty, so a store not yet at 022 still logs everything else.
The prompt hook strips Claude Code's `<task-notification>` and `<agent-message>` blocks
before it searches or logs (client and brain), so a finished background command or a
subagent's report is not a prompt.

#### `query_acts`
```sql
CREATE TABLE query_acts (
    id          TEXT PRIMARY KEY,
    session_id  TEXT,           -- MCP session id; NULL if unknown
    act         TEXT NOT NULL,  -- fetch | excerpt | update | relate | forget
    memory_id   TEXT NOT NULL,  -- no foreign key: a hard delete keeps its acts
    query_id    TEXT,           -- the query_log row that surfaced it, or NULL
    rank        INTEGER,        -- its 1-based rank there; NULL if it was an extra
    created_at  TEXT NOT NULL
);

CREATE INDEX idx_query_acts_query ON query_acts(query_id);
CREATE INDEX idx_query_acts_created ON query_acts(created_at);
```

What a session did with what a query returned (migration 022): the label the
paraphrase question set needs, tied to its query when the act happens because it
cannot be recovered afterwards (updates and relations carry no session). Written by
`memory_search` with `ids` (`fetch`), `memory_excerpt`, `memory_update`,
`memory_relate` (both ends, single or batch) and `memory_forget`, one row per
distinct memory. `query_id` is the newest of the session's last 200 queries whose
ranked hits (`rank` set) or extras (`rank` NULL) held the memory; an act no query
surfaced is still a row, and so is one with no session (no lookup, both NULL). Best-effort like `query_log`: never commits on its own,
swallows `sqlite3.Error`. Never pruned.

#### `tripwires`
```sql
CREATE TABLE tripwires (
    id            TEXT PRIMARY KEY,
    memory_id     TEXT NOT NULL REFERENCES memories(id) ON DELETE CASCADE,
    tool_pattern  TEXT NOT NULL,  -- regex, FULL-matched against the tool name
    input_pattern TEXT NOT NULL,  -- regex, SEARCHED in the call's match text
    created_at    TEXT NOT NULL
);

CREATE INDEX idx_tripwires_memory ON tripwires(memory_id);
```

One row per trigger (migration 016). Its own table because one memory can guard
several calls and a trigger has its own lifecycle; `ON DELETE CASCADE` means a
hard-deleted memory takes its tripwires with it. `memories` and `memories_fts`
are untouched. Patterns are capped at 500 characters.

The match text is what `input_pattern` is searched in: the command for `Bash`,
`file_path` for `Edit` / `Write` / `Read`, `notebook_path` for `NotebookEdit`,
and the input as sorted JSON for any other tool. Matching is pure regex - no
embeddings, no model judgment - because a risky command and a harmless one can
read alike to an encoder. Deprecated and superseded memories are skipped; pinned
ones are not, since a pin loaded at session start is not in front of the agent
at the moment it acts.

Read by the `PreToolUse` hook (`gingugu hook tool`), which denies the first
matching call per session per memory and logs the trip to `query_log`
(`tool='tripwire'`). Per-session suppression lives beside the DB in
`hook-sessions/tripwires-<session_id>.json`, not in SQLite, and is cleared after a
compaction (`gingugu hook compact`). The X-ray edit
check keeps four more entries there: `xray-graph-<sha16(root)>.json` (the import
graph, cached per repo by fingerprint, shared with the map-on-arrival hook),
`xray-parse-<sha16(root)>.json` (each file's parse, cached by content so a rebuild
after an edit re-parses only what changed), `xray-symbols-<sha16(root)>.json` (the
symbol graph for every language, written by the same build) and `xray-shown-<session>/`
(one claim file per file already shown this session). The map hook adds three
more directories: `xray-map-<session>/` (the repo map, once per session),
`xray-read-<session>/` (one claim per file whose neighbourhood was shown) and
`xray-build-<session>/` (a marker so a graph build that never finished is not
retried that session); the note after an edit adds `xray-edit-<session>/` (one claim
per definition noted). Other X-ray notes keep claim directories of the same shape. All
owner-only, swept after 7 days; a compaction clears the session's told-once ones and
keeps its working state (`xray-build`, `xray-repos`, `xray-bash`). The test ledger,
`xray-ledger.jsonl`, sits one level up, beside `hook-sessions/`, so the sweep never
takes it; it rotates to `.1` past 5 MB instead.

#### `board_posts` / `board_reads`
```sql
CREATE TABLE board_posts (
    id              TEXT PRIMARY KEY,
    namespace_id    TEXT NOT NULL REFERENCES namespaces(id) ON DELETE CASCADE,
    parent_id       TEXT REFERENCES board_posts(id) ON DELETE CASCADE,
    author          TEXT NOT NULL,  -- derived server-side, never an argument
    author_session  TEXT,
    author_origin   TEXT,           -- migration 018: owner-token name (the machine); NULL = unknown
    author_agent    TEXT,           -- migration 020: hashed agent session of the author; NULL = unknown
    recipient_agent TEXT,           -- migration 020: agent session a reply is routed to; NULL = not routed
    recipient       TEXT NOT NULL,  -- a persona name, or '*' for everyone
    kind            TEXT NOT NULL,  -- message | task
    status          TEXT NOT NULL,  -- open | claimed | done
    claimed_by      TEXT,
    claimed_origin  TEXT,           -- migration 023: the claimer's machine; NULL = unknown
    claimed_agent   TEXT,           -- migration 023: hashed agent session of the claimer; NULL = unknown
    body            TEXT NOT NULL,
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL
);

CREATE INDEX idx_board_posts_inbox ON board_posts(namespace_id, recipient, status);
CREATE INDEX idx_board_posts_parent ON board_posts(parent_id);

CREATE TABLE board_reads (
    post_id  TEXT NOT NULL REFERENCES board_posts(id) ON DELETE CASCADE,
    reader   TEXT NOT NULL,
    read_at  TEXT NOT NULL,
    PRIMARY KEY (post_id, reader)
);
```

The agent board (migration 017; 018 adds `author_origin`, the machine a post was
written on, nullable and never backfilled; 020 adds `author_agent`, the hashed
agent session that wrote it, and `recipient_agent`, the session a reply is routed
to, both nullable and never backfilled; 023 adds `claimed_origin` and
`claimed_agent`, the machine and hashed agent session that claimed a task, nullable
and never backfilled; 024 adds `board_seen`, below): posts agents leave for each other. Its own
tables because a post is addressed, read once, and (for a task) claimed, and
storing posts as memories would put chatter into the graph and the ranking.
`ON DELETE CASCADE` on both foreign keys: a board lives and dies with its
namespace, and deleting a post takes its thread. `kind` and `status` are plain
`TEXT` validated in Python, not `CHECK` constraints, so a new kind needs no
table rebuild. Unread is the absence of a `board_reads` row, so marking read is
an idempotent insert and the inbox is an anti-join. The one exception is an open
task: it stays unread until a claim or a done acts on it, because a read receipt
is per persona and one session's read would otherwise hide the task from every
other session of that persona. Threads are one level deep.
Never pruned: a finished task leaves the inbox by status, not by delete.
`memories` and `memories_fts` are untouched.

Only a hash of the agent session is stored (`sha256(CLAUDE_CODE_SESSION_ID)[:32]`,
`agent_session.py`): the raw id is a handle to a live transcript.

A reader is persona + machine + session. Its own persona's post is mail when it
comes from a twin (both `author_origin` and the reader's machine known and
different) or a sibling session on the same machine (both `author_agent` and the
reader's session known and different); the session that wrote a post never gets
it, and an unknown machine or session on either side keeps the persona as the
identity (`board.is_me`, `board_inbox._inbox_where`).

A reply with no `to` whose parent is the reader's own persona's post is addressed
to the most recent other persona in the thread; a thread only that persona's
sessions spoke in keeps the session rule, and an explicit `to` wins.

```sql
CREATE TABLE board_seen (
    agent    TEXT PRIMARY KEY,   -- hashed agent session
    seen_at  TEXT NOT NULL       -- last post or inbox check
);
```

`board_seen` (migration 024) is when the board last heard from each agent session.
A reply routed to one session stays hidden from the persona's other sessions until
that session has been quiet for `ROUTE_IDLE_SECONDS` (900), or for the 1h
`ROUTE_GRACE_SECONDS` when it was never seen; then it reaches all of them. A store
not yet at 024 uses the grace alone.

#### `xray_snapshots` / `xray_files` / `xray_edges`
Codebase X-ray import graphs (migration 019, `migrations/xray.py`). A snapshot
is keyed `UNIQUE(namespace_id, fingerprint)` - a content fingerprint over every
source file's bytes, every manifest an adapter reads (`pyproject.toml`,
`go.mod`, `Cargo.toml`, `tsconfig*.json`, `package.json`, `index.html`), skips and the
extractor version - and
cascades from its namespace; it carries `graph_digest`, the commit it was
captured at, counts, coverage JSON (`parse_errors`, `skipped`) and
`last_used_at` (the 5 most recently used per namespace are kept). Files carry
`is_test`, `is_entry`, `lang`, `kind` (`file`, or `package` for a Go package
or Terraform module directory node; migration 021) and the directed PageRank computed at ingest. Edges carry
`kind` (module, conditional, lazy, type_checking, package, member), `certain`
and `implicit`, and
both ends are foreign keys into the snapshot's files. Outside `memories` and
its FTS triggers.

#### `memory_chunks`
```sql
CREATE TABLE memory_chunks (
    memory_id  TEXT NOT NULL REFERENCES memories(id) ON DELETE CASCADE,
    chunk      INTEGER NOT NULL,
    start_char INTEGER NOT NULL,
    end_char   INTEGER NOT NULL,
    model      TEXT NOT NULL,
    dim        INTEGER NOT NULL,
    embedding  BLOB,
    created_at TEXT NOT NULL,
    PRIMARY KEY (memory_id, chunk)
);
```

Additive (migration 013): a store with no rows here searches exactly as it did
before pieces existed. An encoder reads a fixed token window - 512 for the
default bge-small - and silently truncates the rest; measured on a real brain,
79.1% of memories are longer than that. Chunk 0 is the head: its vector is the
one `memory_embeddings` already holds, so its row here carries only the span
and a NULL `embedding`, doubling as the marker that a memory has been pieced at
all. Every chunk past it gets its own vector, cut on the encoder's own tokens
via a no-truncation copy of its tokenizer (`FastEmbedProvider.token_offsets`)
so a piece's span never overflows the window it exists to fit. `start_char`/
`end_char` are offsets into `embedding_input(title, content, about)`, so a
piece's text is re-derived rather than stored twice. Every reader passes the
same `about` the memory was stored with, or a piece slices the wrong words.
Only a backend exposing token offsets is pieced; Ollama and disabled
embeddings stay head-only.

#### `activity` and `dream_lock`
```sql
CREATE TABLE activity (
    id             INTEGER PRIMARY KEY CHECK (id = 1),
    last_active_at TEXT NOT NULL,
    source         TEXT   -- the tool that stamped it; diagnostics only
);

CREATE TABLE dream_lock (
    id          INTEGER PRIMARY KEY CHECK (id = 1),
    holder      TEXT NOT NULL,   -- host:pid:uuid - identifies the LEASE
    acquired_at TEXT NOT NULL,
    expires_at  TEXT NOT NULL
);
```

These describe the *processes touching the store*, not the memories in it. They
carry no knowledge, are not exported, and a store that lost them would lose
nothing a person put there - which is why their migration lives in
`migrations/runtime.py` rather than beside the content schema.

**`activity` is the heartbeat**, stamped on every MCP tool call but a board inbox read, and it exists
because a running server is not an active user: an editor holds the process
open for hours whether or not anyone touches a memory. Deriving the same signal
from existing tables does not work - reads land in `access_log`, writes in
`memories`, edges in `relations`, and `idx_access_log_memory_time` leads with
`memory_id`, so even a bare `MAX(accessed_at)` cannot use an index.

It is **seeded** at migration time. An empty heartbeat table and a genuinely
idle store look identical to a reader, and the safe reading of "I have never
seen activity" is not "start unattended work now".

**`dream_lock` serializes the pass.** A row rather than a lockfile: identical
behaviour on macOS, Linux and Windows, and recoverable through an expiry
instead of reasoning about orphaned file handles. Acquisition runs inside
`BEGIN IMMEDIATE`, so two processes racing for it cannot both read "free".

Both tables are pinned to a single row by `CHECK (id = 1)`. That makes the
heartbeat an `UPDATE` on a known row - the cheapest write SQLite offers, paid
on nearly every tool call - and makes the lock impossible to hold twice however badly
a caller misuses it.

---

## Scoring & Memory Lifecycle

Every memory gets a composite **score** in roughly `[0, 1+]` blending lexical
relevance with temporal and trust signals.

**Lifecycle philosophy — a robot brain never forgets.** Time alone never
destroys trust or retrievability. A memory left untouched goes *dormant*
(resting), not *stale* (rotting). Three rules follow from this:

1. **Freshness has a floor** (`0.35`) — it never decays to zero, so a 5-year-old
   verified fact stays retrievable.
2. **Confidence (trust) is the dominant standalone signal** — recency is a
   gentle tiebreaker, not an eraser.
3. **Dormancy is reported, never auto-applied** — nothing ever auto-demotes a
   memory's confidence. Memories are only ever deprecated/deleted by explicit
   `memory_forget`.

### Step 1 — Hybrid relevance (BM25 ⊕ semantic, RRF-fused)

Two candidate pools are pulled **independently** for a query:

- **Lexical:** FTS5 BM25, top `max(40, limit)` candidates. The query's words are
  OR-ed as quoted literals, minus filler and question words
  (`chunking.QUERY_STOPWORDS`, kept only when nothing else is left), so "what did
  we say about X" or "how many X" searches for X rather than matching every
  memory on its prose. BM25 weights the columns title 2, content 1, about 2 (this
  pool only; involuntary recall goes through this search, so it gets them too). The top 200 FTS rows
  are read before the pool is cut, and a row holding every adjacent word pair of
  the query verbatim moves ahead of the rest (BM25 order kept inside each group;
  `phrase_rank.py`), so "where did we say X Y Z" finds the memory that says it.
- **Semantic:** cosine similarity over stored embeddings for the same
  filtered corpus. The top 40 BM25 candidates (a fixed cohort, so a rank means
  the same thing whatever `limit` is) keep a semantic rank (never displaced);
  rows past 40 keep their BM25 rank only. Up to 5 additional memories with
  **no** BM25 match join when their similarity clears a `0.55` floor — so a
  memory matching the query's *meaning* surfaces even when it shares no
  keywords with it, while weak lookalikes can't crowd out keyword matches.
  Both knobs are tuned against the retrieval benchmark (`bench/`).

Measured on bench v2 (log-mined, judged, 1,386 paired queries; 95% CIs) against
0.65.0: phrase promotion lifts the verbatim-phrase track's MRR 0.463 -> 0.564
(+0.101 [+0.083, +0.118]) with the judged tracks and LongMemEval unchanged;
question words as filler add +0.015 MRR on the judged tracks and +0.033 on real
prompts; the column weights add +0.008 nDCG@10. The stack together: MRR +0.016,
nDCG@10 +0.021, R@10 +0.019, with +2.2 ms median and +4.4 ms p90 per search.

A BM25-pool member longer than the encoder's fixed token window is scored on
one piece from `memory_chunks` (see *`memory_chunks`* above) rather than its
head vector alone: the piece holding the most distinct query words, ties to
the head. Cosine never picks the piece - scoring by the best-matching one was
measured and rejected, since every long sibling then gets several chances to
match and the head's score pays for the tail's gain. A memory outside the
BM25 pool keeps its head vector regardless. Real brain copy, 383
position-stratified questions: hybrid mrr 0.2675 → 0.284, tail mrr 0.197 →
0.256, +7ms/search.

The two rankings are fused with **Reciprocal Rank Fusion** (`k = 10`, the
semantic list weighted `0.75` against the keyword list's `1.0`) over their union
and normalized to `[0, 1]` — rank 1 in both pools maps to `1.0`. It used to be
the RRF paper's `k = 60` at equal weights; there rank 1 and rank 10 differed by
about 13% in relevance, so freshness, access and confidence decided much of the
order. Both constants were chosen on bench v2 (see the CHANGELOG for the numbers).
Rank-based fusion avoids the score-compression problem of normalizing raw
BM25 values. Without embeddings, relevance falls back to rank-based BM25
alone.

For non-search retrieval (e.g. `memory_context`), `relevance` defaults to
`0.5` so freshness/confidence drive ordering.

### Step 2 — Compute the composite

```
score = w_r·relevance + w_f·freshness + w_a·access + w_c·confidence
```

Each read surface can return those four terms alongside the blended number.
`memory_recall`, `memory_search` and `memory_context` take `explain=True` and
add a `score_breakdown` per hit: the **weighted** contributions, so they sum to
`score` and a caller can see which signal produced a result without knowing the
configured weights. `memory_context` adds a `type_boost` term wherever the
architecture/decision boost applied.

The score is summed from the breakdown rather than computed beside it
(`composite_score` = `sum(composite_parts(...))`), so the two cannot drift. A
result with no composite behind it carries no breakdown: pinned memories never
entered the ranking, an `ids` fetch was not ranked, and a bare fused relevance
has nothing to decompose.

Default weights (sum to 1.0, tunable via env):

| Weight | Default | Env var |
|--------|---------|---------|
| `w_r` (relevance)   | 0.45 | `MEMORY_W_RELEVANCE` |
| `w_f` (freshness)   | 0.10 | `MEMORY_W_FRESHNESS` |
| `w_a` (access)      | 0.10 | `MEMORY_W_ACCESS` |
| `w_c` (confidence)  | 0.35 | `MEMORY_W_CONFIDENCE` |

Confidence carries more weight than freshness by design: *what we trust*
matters more than *what we touched recently*. Dormant-but-verified beats
fresh-but-unverified.

**Normalization:** weights are user-overridable and not guaranteed to sum to
1.0. The config loader **normalizes at load** — each effective weight is
`w_i / Σw` — so a user setting `MEMORY_W_RELEVANCE=0.9` alone still yields a
composite score in the documented range instead of drifting above `1.0`. If
`Σw == 0` (all weights zeroed), the loader falls back to the defaults above and
logs a warning.

### Step 3 — Component formulas

| Component | Formula | Range | Notes |
|-----------|---------|-------|-------|
| `relevance`  | RRF-fused hybrid rank, or `0.5` if no query | `[0, 1]` | See Step 1 |
| `freshness`  | `floor + (1-floor)·exp(-λ × days_since_confirmed)` | `[0.35, 1]` | floor `0.35`; λ in **days⁻¹**, default `0.01` |
| `access`     | `min(1.0, log(access_count + 1) / log(50))` | `[0, 1]` | Saturates at ~50 accesses |
| `confidence` | `verified=1.0, inferred=0.7, stale=0.3, deprecated=0.0` | `[0, 1]` | Hard floor at 0 |

**Freshness floor:** `freshness` asymptotes to `FRESHNESS_FLOOR` (0.35), never
zero. Dormancy lowers a memory's recency contribution slightly but can never
push it out of reach — the never-forget guarantee in the scoring math. The
`stale` confidence value is legacy (no longer auto-assigned); existing `stale`
memories keep working.

**`days_since_confirmed` source (null-safe):** `last_confirmed` is nullable —
a freshly stored memory has never been confirmed. The reference timestamp is
always resolved as the **latest** of `last_confirmed`, `updated_at` and
`created_at`, so a brand-new memory scores `freshness ≈ 1.0` (zero days
elapsed) rather than crashing on `NULL` math. `created_at` is `NOT NULL`,
guaranteeing a value.

This anchor is a `MAX`, not a `COALESCE`. A `COALESCE` returns the first
non-null, so a content edit made *after* the last confirmation was discarded
and the memory got scored, spread-sorted and staleness-checked off the older
instant. The same rule applies in SQL (`relations.py`, `stats.py`), where only
`last_confirmed` needs a null guard because the other two columns are
`NOT NULL`.

**A rewrite is a confirmation.** `memory_update` advances `last_confirmed`
whenever `title` or `content` actually changed — someone re-read the claim and
restated it. Tag-only, retype-only, confidence-only and metadata-only edits
assert nothing about truth and leave the clock alone (the same "did the
matching surface move?" test that gates relation hints). Without this, routine
content maintenance never registered and the freshness signal silently rotted.
Accepted trade: a one-word typo fix also resets the staleness clock,
suppressing `review_hints` and `suggests_deprecation` for that memory.

**Confidence ordering** (used by the `confidence` "minimum level" filter on
`memory_recall` / `memory_search`): `verified > inferred > stale > deprecated`.
Passing `confidence=inferred` returns `verified` and `inferred` memories and
excludes `stale` / `deprecated`. The enum is stored as a string but compared
via this fixed rank.

Additive (not multiplicative) so one weak factor can't zero out the score —
except `confidence=deprecated` which the query filters out before scoring.

### Why additive over multiplicative

Multiplying BM25 (negative) by `confidence_weight` flips ranking direction
silently. Multiplying a perfect-recent match by `0.7` (inferred) ranks it
below a mediocre verified match — usually wrong. Additive blending with
normalized components is predictable, tunable, and survives missing factors
(set their weight to 0).

### Lifecycle Rules

| Condition | Action |
|-----------|--------|
| Not accessed in 90 days | Reported as **dormant** (`stats.dormant_count`) — a resting signal, never a confidence change |
| Not confirmed in 180 days | Suggest deprecation (advisory only) |
| Marked `deprecated` | Excluded from search results (unless explicitly requested) |
| Confidence = `verified` + recent access | Boosted to top of results |

> The old "flag as stale after 90 days" auto-demotion was **removed** — it
> contradicted the never-forget model. `memory_stats(flag_stale=…)` is now a
> deprecated, ignored no-op kept for backward compatibility.

### Spreading Activation

Recall is associative. When `memory_recall` or `memory_context` surfaces a set
of memories, each result's **relation neighbours** (1 hop, both directions) are
*reactivated*: their `last_accessed` is refreshed so they leave the dormant
set, **without** incrementing `access_count` or writing an `access_log` row
(a reactivation is not a direct access). This is how a dormant memory wakes when
a *different* memory sparks it — the cluster lights up together. Implemented in
`MemoryStore.touch_many()` and the `_spread_activation` handler helper;
best-effort, so a failure never breaks a read. Tag-based spreading is a planned
follow-up.

**Which neighbours.** A seed's whole cluster is not surfaced — one
highly-connected memory would otherwise drag its entire neighbourhood into
every recall. `RelationManager.dampened_neighbour_ids` picks at most
`SPREAD_PER_SEED` (3) per seed and `SPREAD_TOTAL` (10) overall, filling in seed
order so the best-ranked seeds' clusters win. Candidates are grouped per
**neighbour**, not per edge — two memories may be joined by several edges, and
the pair is scored by its strongest — then ranked by:

1. **confidence rank** (desc)
2. **relation weight** — every directional type outranks the `related_to`
   fallback (`models.RELATION_WEIGHT`)
3. **low relation degree** — a focused memory carries more specific signal than
   a generic hub
4. **recency**, then **id** for full determinism

Confidence sits above relation weight on purpose: `supersedes` habitually
points at the deprecated memory it replaced, so ranking type first would turn
every such edge into a channel for surfacing exactly what the graph records as
no longer true. The weight table is two tiers rather than six because nothing
measured ranks `supersedes` above `caused_by`.

The same dampened set is what surfaces as `via_relation` extras when
`include_related=True`, so the payload and the reactivation never disagree.

### Review Hints

Never-forget means nothing is auto-demoted - but a **point-in-time** memory
("PR #947 open, waiting on Joe"; "key expires 2026-06-29") goes silently wrong
the moment the world moves on. `staleness.py` detects such content and nudges
the *reader* to reconcile it; the server never mutates anything.

Two signal classes (all regex-based, case-insensitive):

- **Gated** - in-flight phrasing that only fires once the memory hasn't been
  confirmed for `REVIEW_HINT_AFTER_DAYS` (14): `open-pr-reference` (a PR/MR
  number near open/waiting/pending/unmerged wording, either order),
  `waiting-on` (waiting on/for, awaiting, blocked on/by), `unmerged-branch`.
  Gated signals never fire on the timeless types (`pattern`, `preference`) -
  a pattern saying "apps blocked on disk I/O" is reference material, not a
  status note.
- **Ungated** - the content names its own clock: `expired-date`
  (`expires <YYYY-MM-DD>` in the past), `stale-as-of-date`
  (`as of <YYYY-MM-DD>` older than the gate window). These apply on every
  type, but are suppressed when `last_confirmed` postdates the named date -
  a reconfirmation after the fact means the outcome is already in the body.

Six filters keep the detector off ordinary prose and settled history. They exist because the
signals are text patterns, and the same words occur in writing that describes
a mechanism rather than asserting a status:

- **Nothing counts inside quotes or backticks.** A memory citing
  `"expire 2026-06-29"` is describing the phrase, not claiming the state.
  Only `"` and `` ` `` delimit - a bare `'` is far more often a possessive
  ("Smith's") or a contraction ("PR'd") than a quote. A match that
  crosses a quote mark (`open ... ("PR #154`) is half citation and counts as
  quoted too.
- **Nothing counts inside a `[[wiki-link]]`.** A link cites another memory by
  its title; "see [[PR #155 OPEN: ...]]" asserts nothing about #155 here. The
  spans are blanked with `claims._blank_wikilinks`, the extractor's own rule.
- **A PR/MR reference needs its sigil** (`#` or `!`) on the same line, as in
  claim extraction since #65: "PR 1" is a plan ordinal, "kind pr 140" a column
  count, and a "PR" ending one line does not bind to a "#5" opening the next.
- **`waiting-on` additionally requires a named agent** in the same sentence
  (at most 60 characters on): a person, a PR/MR reference, a ticket key, or a
  named artifact (key, sign-off, approval). "waiting for EOF" and "waiting for
  the init container image pull" name none of these. The window stops at a
  sentence end or a blank line, so the next sentence's opening word ("...a
  tool. Had I...") is never read as a name; honorifics (`Mr.`, `Dr.`) and a
  single hard-wrap newline do not end it. The other gated signals carry their
  own subject - a PR number, a branch - so they need only the quoting filter.
- **A PR the claims ledger has settled does not flag.** `open-pr-reference`
  (and `unmerged-branch`, when the branch is named with its PR) stays quiet when every PR/MR in the match is settled in that memory's
  `memory_claims` rows (the prose says resolved, or the claim is closed, by hand
  or by itself),
  and a settled PR is not a named agent for `waiting-on`. Without this, "PR
  #47 open" is accurate history that re-flagged every 14 days forever: a write
  only advances the clock. A ref the ledger does not hold still flags.
  `claim_queries.settled_ref_numbers()` feeds both `memory_stats` and every
  read surface, so they agree.
- **Deprecated memories are skipped on every surface.** A deprecation *is*
  the reconciliation, so re-flagging it asks for work already done.
- **A reviewed-as-history mark silences gated signals (0.56.0).** Two classes
  have no ledger answer: a wait narrated with its outcome ("awaiting the
  captain's merge. (It merged 2026-07-07.)"), and refs a persona namespace with
  no default repo cannot record. `memory_update(review="history")` writes
  `metadata.review = {history: <date>, by: <author>, sha: <content hash>}`
  (`review_mark.py`; the author is the board's `author_for`). The hash binds it
  to the content it was set on: a content edit voids it, and a hand-written
  block without a matching hash is not a mark. Gated signals only - an expired
  or as-of date still fires. Reads show `reviewed: {as, on, by}`, the `review`
  block counts `reviewed_as_history`, and `review=""` clears it. A deliberate
  per-memory decision, never inferred from type or tags.

The cost of these filters is real and bounded: a wait on an unnamed lowercase
noun ("waiting on the vendor") no longer fires. Measured against a live
751-memory corpus the trade moved precision from 0.65 to 0.79.

Surfaced in two places: each `memory_context` result in `memories` may carry
`review_hints: [...]` (the `resume` entry does not), and `memory_stats` returns a `review` block
(`review_suggested` count + a sample of entries, 5 by default, plus
`reviewed_as_history`, the memories a reviewer marked) for a
namespace-wide audit. For a full reconciliation sweep, raise the sample cap
with `memory_stats(review_limit=…)` and pull the flagged bodies with
`memory_search(ids=…)`. The expected reaction is `memory_update` (reconfirm
or correct) or `memory_forget` - the caller's judgment, never the server's.

### State Claims

Review hints are a heuristic over prose. **State claims** are the structural
version, and they answer a different question: not "does this look stale?" but
"has this specific assertion been resolved?"

A memory saying "PR #10 is open" makes a *claim*. It was true when written, so
the prose is honest history and must never be edited to track the world moving
on. `claims.py` extracts the claim into `memory_claims` (migration 005) where
`state` records what the memory **asserts** and never changes; resolution lands
in `resolved_state` / `resolved_by` / `resolved_at` beside it.

That separation is the point. Without it, the only way to record "PR #10 has
since merged" was to rewrite the memory or bolt on a `=== STATUS ===` banner -
and the dogfooding corpus grew **160 distinct banner styles across 37 memories**
because the primitive was missing.

Three things the extractor has to get right, all measured against a live corpus
before the code was written:

- **Refs are not globally unique.** `gingugu#12` and `platform-infra#12`
  are different objects, and memories routinely cite another repo's PRs.
  Qualification is URL, then a repo named beside the ref (in full, or by a short
  name: the last word of a known repo's name or its capital initials, when only
  one known repo answers to it, or the namespace's own repo is among those that do), then the namespace's `default_repo`. Unqualifiable refs are dropped rather than guessed. That
  namespace default is load-bearing: in-text qualification alone yields 26
  claims and **zero** usable contradictions, versus 145 and 10 with it - people
  write "PR #20" in their own repo's namespace. Contradiction detection is
  namespace-scoped so a bare-ref mis-key cannot leak across namespaces.

  But not every namespace is a repo. An identity or notes namespace would key
  a bare ref to `crow#32`, a repo that cannot exist - 20 such claims in the
  reference corpus. `memory_namespaces(default_repo="")` declares a namespace
  non-repo so its bare refs are dropped; `crow` and `default` are seeded that
  way by migration 007.
- **A citation is not an assertion.** `[[PR #10 open: the promotion bridge]]`
  is a link to a memory *named* that, not this memory's claim about PR #10 -
  and titles are exactly where "PR #N open" phrasing lives, so any memory
  linking to a claim-bearing memory inherited its claim. Measured: 11 wrong
  claims, **8 of them in a namespace whose default repo was correct**, so
  namespace scoping never contained this one. Wiki-link spans are blanked
  before extraction, length-preservingly so no other ref's state window
  shifts. Nothing is lost - when a claim's only state evidence sits inside a
  link, the linked memory already holds that claim, correctly keyed.
- **State is not a clean binary.** "merge HELD" holds both words; "doc shipped
  PR #168" means *created* while "PR #65 SHIPPED" means *merged*. `shipped` and
  `superseded` are therefore excluded from the resolved vocabulary, and negation
  lookbehinds stop "NOT merged yet" from reading as resolved - which would
  invert the claim, the worst available failure. Nothing counts inside quotes or
  backticks: a memory citing `"PR #30 open"` is describing the phrase. A state
  word counts only inside the ref's own clause, and one after the ref beats one
  before it: "PR #5 open; widget v0.1.45 RELEASED" says open. "closed" and
  "released" count only beside the ref, "deleted" never, and "not been merged" is
  open (`claim_state.py`).

**A claim closes itself.** An open claim reads as closed once a later memory in
its namespace records the ref resolved, or a newer live memory supersedes the
one making it. `claim_closing.py` holds that rule as one SQL condition, and it is
evaluated on read, never written: correct, deprecate or delete the memory that
settled a claim and the claim is open again. "Later" compares when each
text first said so (the claim rows' `created_at`, which an unrelated edit does
not move), so "PR #10 open again"
written after "PR #10 closed" stays open and is listed as `contradicted`.
Measured on a 6,354-memory brain, 284 of 340 open claims had been closed by hand,
and the brain already held the answer for 211 of them.

**The write-time hook.** `memory_store` / `memory_update` return
`contradicted_memories` when the write resolves a ref another memory still calls
open. `closed: true` on an entry means that claim now reads as closed and needs no
follow-up; `false` means this outcome is the older statement. A claim another
memory had already closed is not listed. The key is omitted
rather than empty when there is nothing to report, so the hint stays cheap to
ignore. Extraction is best-effort throughout: a failure logs and is swallowed,
never breaking a write.

**The reconciliation loop:**

```text
memory_stats(review_limit=100)     -> claims { open, open_actionable, self_closed, resolved,
                                               unverified, contradicted, sample[] }
memory_search(claims="open")       -> the backlog with full bodies
memory_search(claims="unverified") -> refs named but never resolved in prose
memory_update(resolve_claims="…")  -> resolution recorded, PROSE UNTOUCHED
```

`claims.sample` enumerates the backlog, contradicted entries first, each tagged
`contradicted` so priority survives the trip. Two counts, deliberately: `open`
is every unresolved claim, `open_actionable` excludes those on deprecated
memories - which is the set `sample` lists. Reporting only the first invites a
caller to compare it against `len(sample)` and conclude rows went missing.

The sample deliberately did **not** enumerate at first: it listed the
contradicted subset alone, on the reasoning that a contradiction is the only
*machine-answerable* entry (those now close themselves). The result was
unusable - a namespace could report five open claims and offer no way to learn
which five, so a real sweep had to query SQLite by hand. A count without an
enumeration is a dead end wearing a metric's clothes.

A ref whose prose asserts no state records as `unverified` rather than being
dropped. Dropping made it invisible: a memory listing `PR #1:` beside its own
URL under "Deliverables" read as in-flight to a human forever while
`claims.open` said 0. Calling it open instead was measured against the live
corpus and rejected - 185 such claims against 223 real ones, nearly all
narrating work that had already shipped - so it is excluded from `open`,
`open_actionable`, `sample`, and contradiction detection, and read through its
own filter. Same rule as everywhere else here: a missed claim is silent, a
wrong one teaches the reader to ignore claims entirely. `resolve_claims="all"`
stays open-only for that reason; naming the ref explicitly still resolves it.

`memory_search(claims="open"|"contradicted"|"unverified")` is the same predicate
as a search filter, composing with query, type, namespace, and tags. Both consumers share
one correlated subquery in `claim_queries.py`; two hand-written copies is how
they drift. Contradiction remains scoped **within** a namespace, for the same
reason bare refs are: `PR #12` keys off the namespace's default repo, so
matching across namespaces would pair two different repos' PR #12. A missed
contradiction is silent; a fabricated one teaches the reader to ignore the
metric.

---

## MCP Tools Specification

### `memory_store`
Store a new memory with full metadata.

**Parameters:**
- `content` (required) — the knowledge to remember
- `title` (required) — short descriptive title
- `type` (required) — fact|decision|pattern|bug|architecture|preference|workflow|context|capability
- `namespace` (optional) — auto-detected from workspace if not provided
- `tags` (optional) — comma-separated concept tags
- `confidence` (optional) — defaults to `inferred`
- `source` (optional) — where this knowledge came from
- `metadata` (optional) — JSON string of additional data. The
  `capability` key is reserved: a `type="capability"` memory requires
  `{"capability": {"run": "...", "path": "..."}}` (`run` required, `path`
  optional), and no other type may carry it. Reads report
  `capability: {run, path, exists}`, with `exists` checked on disk at read time
  (relative paths against the namespace's repo path; `null` when unknown or
  under `gingugu serve`)
- `provenance` (optional) - how the writer came to believe this:
  `user-asserted`, `measured`, `file-derived`, or `self-concluded`. Enforced at
  the application layer, not a SQL constraint - any other value is rejected.
  Orthogonal to `confidence`: a `verified` memory can still be
  `self-concluded`, and surfacing that in every payload (including compact
  ones) is the point - a stored opinion arrives visibly contestable instead of
  reading as settled fact. Omitted from the payload when unset
- `about` (optional) - what the memory is for, in the user's own words for the
  thing rather than the words of what was done. Indexed on both sides of
  hybrid search: a `memories_fts` column, and part of the text the embedder
  reads, so a query using the user's word for a workstream reaches memories
  whose title and content never use it
- `dedupe_check` (optional, default `true`) — also return `similar_memories`,
  a non-blocking hint of up to 3 near-duplicates (score ≥ 0.5) in the same
  namespace; disable for bulk imports
- `relation_check` (optional, default `true`) — also return
  `suggested_relations`, a non-blocking hint of up to 3 memories with moderate
  topical overlap (score ≥ 0.3) that aren't already related, worth examining for
  a directional relationship; disable for bulk imports
- `resume` (optional, default `false`) - store the namespace's session-end
  resume note: adds the `resume` and `start-here` tags and relates the new note
  `supersedes` the current resume (found before the insert). The response's
  `resume` is `{"supersedes": <id>|null}`. Without it, a note tagged `resume`
  but not `start-here` gets a `resume_warning`: `memory_context` will not serve it

**Hint bands.** `similar_memories` flags merge candidates (high overlap).
`suggested_relations` surfaces memories worth *examining* for a relationship
(moderate overlap, with already-related and already-similar memories filtered
out). The two lists are always disjoint — a high-overlap match goes to
`similar_memories`.

`suggested_relations` is not a list of edges to create. Overlap is how a
candidate is found; what justifies an edge is something search cannot infer —
whether this memory `supersedes`, `contradicts`, was `caused_by`, or belongs
under one of them. See [`memory_relate`](#memory_relate) for why a
similarity-only edge is a net loss.

**Hint payloads are always compact** — each entry is `id`, `type`, `title`,
`confidence`, `tags`, `age`, `score`, and a ~200-char `summary`, never full
`content`.
There is no flag to inflate them. Hints are extras the caller did not ask for,
attached to a write; a store could otherwise return six complete memories and
cost more context than the memory being saved. Fetch a candidate's body with
`memory_recall` when it warrants one. The `memory` object in the same response
is *not* compacted — that is the payload the caller asked for.

### `memory_recall`
Search and retrieve memories ranked by relevance × freshness. Every call is
recorded in `query_log`, including one that returns nothing.

**Parameters:**
- `query` (required) — natural language search query
- `namespace` (optional) — a single name **or a comma-separated list**
  (e.g. `"crow,my-project"`) searched in one ranked pass. Unlike
  `memory_context`, `limit` caps the **total** merged result list, not each
  namespace. A multi-namespace response carries `namespaces` (the resolved
  list) instead of the historical `namespace` key; every returned memory is
  stamped with its home `namespace` name either way. Any explicit unknown
  namespace is an error naming the missing one(s) (reads never create
  namespaces). When omitted, the configured namespace is used, or every
  namespace when none is configured. A scoped recall that finds nothing
  reruns once across every namespace and reports `widened_from` plus
  `scope: "all"` - see [Namespace Auto-Detection](#namespace-auto-detection).
- `type` (optional) — filter by memory type
- `confidence` (optional) — minimum confidence level (rank order: `verified > inferred > stale > deprecated`; see *Confidence ordering* above)
- `limit` (optional) — max results (default 10)
- `include_deprecated` (optional) — also return deprecated memories (stale
  ones are always included; the minimum-confidence filter excludes them)
- `include_superseded` (optional, default `false`) — return superseded
  versions as ranked. By default each superseded hit is replaced by its newest
  live head, which takes the old slot (and score, when higher) and lists the
  replaced ids in `resolved_from` - see [Superseded hits](#superseded-hits)
- `include_related` (optional) — also surface memories directly linked to the
  top hits via relations
- `compact` (optional, default `false`) - same lightweight payload as
  `memory_context`'s compact mode: full `content` replaced by a ~200-char
  `summary` excerpt, bookkeeping fields dropped, `include_related` extras
  compacted too. Use for broad exploratory queries that would otherwise
  exceed MCP clients' tool-result token budgets; compact recalls still
  credit access.

#### Superseded hits

A `supersedes` edge records that one memory replaced another, but each version
is still ranked on its own text, and the old one usually has more of it and
more reads. Left alone, the version a caller should not act on wins. After
ranking, `supersession.collapse_superseded` follows each hit's `supersedes`
edges to its live head and puts the head in the hit's place:

- an edge counts only when the superseder is not deprecated, is in the same
  namespace, and is not older than the memory it replaces (misdirected edges
  exist in real data);
- a fork (two live replacements) resolves to the newest head;
- a head that was not ranked takes the best replaced version's score and
  breakdown; a head already in the list drops the versions it replaced and
  moves up to their best score when that is higher than its own;
- `resolved_from` lists the replaced ids in rank order;
- a head that fails the call's filters (type, tags, dates, confidence,
  namespace) is not substituted, and the old version stays.

The same applies to `memory_search` with a `query` and to `memory_context`'s
task bucket. `include_superseded=true` turns it off.

**`capabilities`.** Unless `type` is passed, a second pass scores every
`capability` memory in the same scope against the query by cosine and returns
up to 2 that clear 0.68 and are not already in `memories`, each as a compact
entry with `similarity`, `capability` and `namespace`. Absent when nothing
clears the floor or embeddings are off. A pointer to an existing tool would
otherwise compete in the main ranking with the procedure notes it replaces.
Lane entries are not credited as accesses.

### `memory_context`
Auto-surface relevant memories for the current workspace. Called on session start.
A `task_hint`, when given, is recorded in `query_log` (`tool='context'`).

**Parameters:**
- `namespace` (optional) - a single name **or a comma-separated list**
  (e.g. `"crow,my-project"`). Auto-resolved from config when omitted. Created
  if absent (session start in a fresh workspace bootstraps its namespace).
  A multi-namespace call loads every namespace in one shot and
  **de-duplicates across them** - a memory that surfaces in more than one
  load (typically via the cross-namespace pattern bucket) keeps its
  highest-scoring instance. The response carries `namespaces` (the resolved
  list) and `duplicates_removed`; a single-namespace call keeps the
  historical `namespace` key. Every returned memory is stamped with its home
  `namespace` name.
- `task_hint` (optional) — brief description of current task for better relevance
- `limit` (optional) - max memories to surface **per namespace** (defaults to
  `MEMORY_AUTO_CONTEXT_LIMIT`, which defaults to 10)
- `compact` (optional, default `false`) - return a lightweight payload:
  full `content` is replaced by a whitespace-normalized ~200-char `summary`
  excerpt and bookkeeping fields (raw timestamps, `access_count`) are dropped.
  Pull the full body with `memory_recall` when a memory matters.
- `max_chars` (optional, default 40,000; `<= 0` is a structured error) - budget
  for the JSON payload. Claude Code saves an MCP text result over 50,000
  characters to a file, so an oversized load defeats its purpose. When over, the
  payload drops `namespace_id` from each memory, caps tags at 5, then drops ranked
  memories from the end. Pins and `resume` are never trimmed. `truncated`
  (`dropped`, `fields`, `tags_capped_at`) reports what was cut, and `over_budget`
  (`max_chars`, `pinned_chars`, `resume_chars`) appears when pins plus the resume
  note alone exceed it. Touch, `query_log` and spreading activation run on the
  memories actually returned.

**`resume`.** The response always carries `resume: {namespace: memory}` - the full
resume note for each loaded namespace that has one, even under `compact`, `{}` when
none. A resume note carries both tags `resume` and `start-here`; if it has been
superseded, the newest live head of its chain is served (the head need not keep the
tags), and the newest head per namespace wins. Every resume candidate and served head
is removed from the ranked `memories`, without refilling the slot. The write side is
`memory_store(resume=True)`, which adds both tags and the `supersedes` edge itself:
left to the writer, a sink note tagged `resume` alone was never served. Ranking could not
find it: on 339 real session starts it was in the top 3 of 1.8% of loads (median
position 38), and payloads reached 58.3K characters (0.9% past 50K); with `resume` and
`max_chars` it was delivered 276/276 and the largest payload was 39,981.

Every returned memory carries `age` — a human-readable interval such as
`"2 days ago"`, derived at serialization time. It survives `compact` mode
deliberately: the session protocol mandates `compact=true` at session start, so
dropping every temporal signal left the agent unable to tell last night's
RESUME memory from June's. **The string is never persisted** — a stored
`"6 days ago"` would be wrong the moment the world moved on, which is the rot
`memory_claims` and `review_hints` exist to catch.

When the memory has been maintained since it was written, `age` reports both
halves: `"7 weeks ago (updated just now)"`. The leading interval is how long
the memory has existed; the parenthetical is the freshness anchor — the same
instant the scorer, the spread-neighbour sort and staleness use, so the payload
no longer disagrees with the ranking. The parenthetical costs ~4 tokens and
appears **only** where the two differ, which is exactly where the distinction
carries information: "durable AND current" is a stronger signal than either
half. Without it, a RESUME note rewritten minutes ago read as weeks stale —
defeating the one job `age` exists to do.

Each returned memory may carry `review_hints` - advisory signals that its
content describes point-in-time state that may have gone stale (see *Review
Hints* under Scoring & Memory Lifecycle).

**Access semantics:** a context load is a *protocol-driven read*, not real
usage signal. Surfaced memories get their dormancy clock refreshed
(`last_accessed`, via `MemoryStore.touch_many()`) but **`access_count` is not
incremented and no `access_log` row is written** - those are reserved for
`memory_recall`/`memory_search` hits. This keeps mandatory session-start loads
from inflating the access component of the composite score (a rich-get-richer
feedback loop where whatever already ranks high gets auto-loaded, bumped, and
ranks higher still). The `task_hint` is the one thing a context load does
record - a question is not an access - and it goes to `query_log`, which does
not feed ranking.

When the caller is a persona (not a no-persona stdio caller, `unknown`, or a
warm `minion`), the payload also carries `board: {"unread": N}`, the size of
its board inbox.

**Pinned memories load first, unconditionally.** A pin
(`memory_update(pinned=True)`) removes a memory from the ranking contest
entirely: ranking answers *"what is most relevant to this task?"* and cannot
answer *"what must never be missing?"*. Pins are **additive to `limit`** rather
than a share of it, so a caller may receive more than `limit` memories — a
tier that truncates under contention would recreate the failure it exists to
fix. The bound is `PINNED_HARD_CAP` (20) per namespace instead, enforced at the
write path. Deprecated memories are never loaded as pins: *"no longer true"*
outranks *"never let me miss this"*. Pinned memories are excluded from the
ranked buckets **in SQL**, not filtered afterwards — `LIMIT` applies first, so
post-filtering would leave fewer ranked candidates than the quota calls for.

**Retrieval strategy:** the remaining slots draw from three intent buckets, each
ranked by its *own* native signal and given a **guaranteed quota** of the `limit`
slots. This replaces the older "union, then one global composite sort" design,
which let the relevance/access-dominated composite score evict freshly-stored
memories — the "where we left off" signal — at session start.

1. **Task-relevant (if `task_hint` provided)** — FTS5 search scoped to
   `namespace`, ranked by composite score. Quota `ceil(limit × 0.5)`.
2. **Recently written in this namespace** - memories ordered by
   `updated_at DESC` (pure write recency), excluding `deprecated` and
   superseded memories (an old version edited after it was replaced would
   otherwise top the bucket). Quota
   `ceil(limit × 0.3)`. Ordered by a *write* timestamp, not `last_accessed`,
   so a freshly-stored memory nobody has read yet still surfaces - which is
   the whole reason this bucket exists. `last_accessed` remains the signal
   for dormancy and access counting.
3. **Cross-namespace high-confidence patterns** — `type IN ('pattern',
   'preference')` with `confidence='verified'`, ranked by `access_count`,
   excluding superseded memories (the old version holds the access history).
   Quota 3. Lets a pattern learned in repo A surface in repo B.

Quotas are filled **recency-first**, then task relevance, then cross-namespace
(which yields first when slots are contended), so a never-accessed memory
created in the previous session always survives the cut. A memory appearing in
more than one bucket keeps its highest score. Any slots left after the
guaranteed quotas are **backfilled** from the combined pool by composite score.

Final cap at `limit`, presented in composite order with pins prepended ahead of
it. Boost weights for types `architecture` and `decision` by +0.1 to score
(they're disproportionately useful for session start). Pins carry no score by
design — they never entered the ranking — so they are prepended rather than
sorted in, which would sink a scoreless memory to the bottom.

### `memory_update`
Update an existing memory's content, type, confidence, or metadata.

**Parameters:**
- `memory_id` (required) — UUID of memory to update
- `content` (optional) — new content
- `title` (optional) — new title
- `type` (optional) — retype the memory (same values as `memory_store`). The
  right fix for a misfiled memory: durable reference material saved as
  `workflow` picks up point-in-time review hints, because `pattern` and
  `preference` are the types exempt from them. Retyping does not re-embed —
  the vector derives from title + about + content
- `resolve_claims` (optional) — comma-separated refs (e.g. `gingugu#10`), or
  `all`, to mark this memory's open state claims resolved **without editing its
  prose**. A dated record that said "PR #10 open" was accurate when written, so
  the body is left byte-identical and only the claim's resolution is recorded.
  Returns `resolved_claims` listing what actually changed. Use `content`
  instead only when a memory asserts something that was never true
- `confidence` (optional) — new confidence level
- `metadata` (optional) — updated metadata JSON
- `provenance` (optional) - declare how the claim was reached (same values as
  `memory_store`); `""` clears it. Does not advance `last_confirmed` -
  declaring provenance is not re-checking the claim
- `about` (optional) - declare or change what the memory is for (same
  semantics as `memory_store`); `""` clears it. Changing it re-embeds the
  memory and re-indexes it in `memories_fts`, and does not advance
  `last_confirmed`
- `tags` (optional) — comma-separated; replaces the full tag set when provided
- `relation_check` (optional, default `true`) — when `title` or `content` was
  provided, also return `suggested_relations` (same semantics as
  `memory_store`); tag-only or confidence-only updates skip the check because
  the matching surface didn't change
- `pinned` (optional) — mark this memory as always loaded by `memory_context`
  for its namespace, exempt from ranking (see *`memory_context`* above). `false`
  unpins. Capped at `PINNED_HARD_CAP` (20) per namespace: a **new** pin past the
  cap is refused with an error directing you to unpin rather than raising it,
  while re-pinning an already-pinned memory stays idempotent so a full tier
  never makes its own members unwritable. Pinning does **not** advance
  `last_confirmed` — it is a retrieval-priority decision, not a claim that the
  content is still true, and treating it as one would suppress review hints on
  exactly the memories where staleness costs most
- `review` (optional) — `"history"` records a reviewed-as-history mark in
  `metadata.review` (date, author, content hash): the memory's gated review
  hints stop until its content changes, while dated signals still fire (see
  *Review hints*). Bound to the final content of this call. `""` clears it; any
  other value is refused before anything is written. Does not advance
  `last_confirmed`

### `memory_promote`
Promote hand-picked memories, by id, into the crew commons: the `crew`
namespace every agent on the crew loads at session start. The agent picks;
the filter is a net, not the judge.

**Parameters:**
- `ids` (required) - comma-separated memory ids
- `dry_run` (optional, default `false`) - report `would_promote`, write nothing

**Where the copy lands** depends on what this brain is. On a brain that holds
`crew` (the owner's brain, the Pi) it is a copy inside the one database. On a
crew mate's local brain, linked by `gingugu crew join`, it goes up the crew
link on the link's scoped token, as a `memory_store` that carries a
`promoted_from` stamp. Anywhere else it is an error, and no `crew` namespace is
invented.

**The net** holds back, with a `reason` under `held`: anything not
`verified`; episodic, personal or secret tags, or a tag naming the caller;
secret-shaped text (title, content or `about`); anything already in `crew`; and
the caller's own persona namespace. Ids that do not resolve come back under
`missing`. A narrowed stdio server (`MEMORY_GRANT`, a minion's) is refused the
push outright: it would ride the crew link's own token, past its fence. The
minion fence also counts the inherited `memory_promote` as a write.

**Matching lives in the receiving brain**, because only it can read the stamps
(search never returns `metadata`). Any `memory_store` whose metadata carries
`promoted_from.id` is matched against the live copies with the same source id
*and* the same contributor, and the contributor is whoever the receiving server
says is calling (the persona on stdio, the token's name over HTTP), never what
the stamp claims. So a mate cannot supersede another's promotion by forging a
stamp. An identical copy is `unchanged`; a changed one is `updated`: the new
copy `supersedes` the old, which is deprecated. An edit replaces; it never
piles up. The older `gingugu promote` CLI gets the same matching, since it
also writes through `memory_store`.

**Context de-duplication.** A copy has a new id, so `memory_context` also drops
a crew copy whose source is in the same load: an owner loading `crow` and
`crew` reads a lesson once, from its source. A mate, whose load never holds the
source, keeps the copy.

### `memory_relate`
Create a relationship between two memories, one at a time or as a batch.

**Parameters:**
- `source_id` / `target_id` / `relation_type` - the single-edge form (required
  together unless `edges` is given): UUIDs of the two memories, and
  supersedes|contradicts|caused_by|parent_of|child_of|related_to
- `edges` (optional) - the batch form: an array of up to `MAX_BATCH_EDGES`
  (100) objects, each with `source_id`, `target_id`, and `relation_type` (all
  required per op - a batch op has no default type). Mutually exclusive with
  the single-edge fields; passing neither form is an error.

**Batch is all-or-nothing**, same principle as [`memory_unrelate`](#memory_unrelate)'s
batch: every op is validated in full (both memories exist, the type is real,
no self-edge, `edges[i]` names the offending op) before anything is written,
and the whole set is then applied inside one transaction - a write failure on
op *k* rolls back every op before it too, since a half-applied relation set is
the graph state hardest to notice and hardest to repair. Relate is idempotent
on `(source_id, target_id, relation_type)`, so each result reports `created`
or `exists` per edge instead of claiming a no-op was a write. Response:
`{"ok": true, "processed": n, "outcomes": {"created": x, "exists": y},
"results": [{"source_id", "target_id", "relation_type", "outcome"}, ...]}`
(`outcomes` only lists non-zero keys). The single-edge response is unchanged:
`{"ok": true, "relation": {"source_id", "target_id", "relation_type"}}`.

**An edge must encode what search cannot infer.** Recall already ranks by hybrid
BM25 + semantic similarity, so "these two memories are about the same topic" is
knowledge the index derives for free. What only a relation can record is
direction and time: which memory *replaced* which, what *caused* what, what
*contradicts* what, what *contains* what. Prefer `supersedes`, `contradicts`,
`caused_by`, `parent_of`/`child_of`; treat `related_to` as a fallback for a real
connection none of those describe, never as shorthand for "similar".

**Quality beats volume.** [Spreading activation](#spreading-activation) surfaces
at most `SPREAD_PER_SEED` (3) neighbours per seed memory and **weights by
relation type**, so a `related_to` edge forfeits its slot to a directional one
rather than taking it. A vague edge is therefore not merely low-value; on any
memory carrying more than three edges it is likely never to fire at all. And
precise edges still compete with each other for those three slots, so a handful
of them retrieves better than a dense mesh of vague ones. Measured on a real
909-memory brain in August 2026, while the guidance still called `related_to`
the common case and the traversal was still type-blind: 69% of 1369 edges were
`related_to`, crowding out the 31% that carried real signal.

**Wrong edges are repairable** — see [`memory_unrelate`](#memory_unrelate).

### `memory_edges`
Enumerate graph edges. Read-only; nothing is written and no access is credited.

**Parameters:**
- `namespace` (optional) — matches an edge when **either** endpoint lives
  there, mirroring `memory_stats.graph`. Relations legitimately cross
  namespaces and a source-only filter would hide half of them. Unknown
  namespaces are an error (reads never create).
- `relation_type` (optional) — one of the six types; `related_to` is the usual
  repair target
- `memory_id` (optional) — every edge touching one memory, either direction
- `limit` / `offset` (optional) — default 50 / 0

Each row carries `source_id`/`target_id`, both titles, both namespaces, the
relation type, `created_at`, and `source_degree`/`target_degree`. Degree is
what decides reachability: [spreading activation](#spreading-activation) visits
at most `SPREAD_PER_SEED` neighbours, so edges on a high-degree memory may never
fire however well labelled. It ranks candidates by confidence then relation
type, so the edges dropped there are `related_to` first — which is what makes a
high-degree, mostly-`related_to` memory the best target for a repair sweep.

`memory_stats.graph` reports *that* a graph is mostly `related_to`; this reports
*which* edges those are, which is the difference between a metric and a work
queue. Ordering is stable (source title, target title, type) so a paged sweep
sees each edge once — though repairing as you page changes what matches, so
restart at `offset=0` when filtering on a type you are actively retyping away
from.

### `memory_unrelate`
Repair the graph: retype a mislabelled edge, turn a backwards one around, or
remove one that should not exist. The counterpart to
[`memory_relate`](#memory_relate).

**Parameters:**
- `source_id` / `target_id` — the edge's endpoints (required unless `edges`)
- `relation_type` (optional) — which edge to act on; omitted on a delete, every
  type between the pair goes
- `new_relation_type` (optional) — present = retype, absent = delete. Requires
  `relation_type`.
- `reverse` (optional) — swap the edge's endpoints. Requires `relation_type`,
  and combines with `new_relation_type` to reverse and retype in one write.
- `edges` (optional) — batch: an array of up to `MAX_BATCH_EDGES` (100) objects
  with those same fields. Mutually exclusive with the single-edge parameters.
- `dry_run` (optional) — preview only; nothing is written

**Retype is an in-place UPDATE**, so the row's id, `created_at` and metadata
survive. The usual repair is "right connection, wrong label", and the graph
should keep an honest record of when the link was first drawn. If an edge of
the new type already joins the pair the two collapse into one, reported as
`merged` rather than `retyped` — the edge count really does drop by one, and
nothing is fabricated to keep the arithmetic tidy.

**Reversal is the sibling repair** — the pair is right, the arrow points the
wrong way. `A caused_by B` recorded for `B caused_by A` is a false claim about
causality, not an untidy one, and the directional types this graph asks for are
exactly the ones that can be written backwards. It swaps the endpoints on the
same row, with the same provenance guarantee as a retype, and combines with one
because an edge recorded backwards is frequently mislabelled as well. Note that
reversing `parent_of`/`child_of` is the same operation as flipping between the
two types: do one or the other, not both. An existing edge in the target
direction absorbs this one and reports `merged`.

**Deletion is not the bulk prune** the relation guidance warns against: the
caller names each edge, exactly as `memory_forget` names a memory. Memories are
never touched, only edges.

**A batch is reviewed decisions submitted together, not a criteria-driven
sweep.** There is deliberately no "retype every `related_to` in this namespace"
option: the point of retyping is that each edge deserves a different type based
on what it actually records, so a blanket relabel would manufacture directional
claims that were never true — and a false `caused_by` retrieves worse than an
honest `related_to`. Batching saves round-trips, not judgment. The whole batch
is validated before anything is written, so a malformed op fails the call rather
than leaving the graph half-repaired.

Outcomes are reported per edge (`retyped`, `reversed`, `merged`, `deleted`,
`not_found`, `unchanged`, or the `would_*` forms under `dry_run`) plus an
`outcomes` tally.
Find the edges to repair with [`memory_edges`](#memory_edges).

### `memory_dream`
Deterministic consolidation over the relation graph. The pass computes
structure and stages it for review; it never writes to memories.

The whole design turns on one line: **math finds structure, and structure is
not content.** Three published algorithms do the work - PageRank for
centrality, label propagation for communities, cosine similarity for orphan
reconnection - and each stops exactly where meaning begins. Every proposal
carries the numbers that produced it, because a finding a reader cannot
recheck is an opinion, and an opinion is what this pass is forbidden to have.

**Parameters:**
- `action` - `run` | `list` | `accept` | `reject` | `stats` | `bands` (default `list`)
- `namespace` (optional) - scope a run or a listing. An edge counts toward a
  namespace's structure only when both its endpoints are inside it, so a
  namespace's ranks cannot be inflated by how much another one leans on it.
- `proposal_id` - required by `accept` and `reject`
- `relation_type` - required to accept an `edge` proposal
- `tag` - required to accept a `cluster` proposal
- `kind` / `status` / `limit` - filters for `list`

**The three kinds, and what each leaves to you:**

| Kind | The pass proposes | You supply |
|---|---|---|
| `edge` | two memories measure as close and nothing links them | the relation type - a score cannot tell whether one supersedes, caused or contains the other |
| `cluster` | a set of memories that link to each other more than to anything outside | the name; prose is judgment |
| `core` | a memory the graph ranks as load-bearing | whether structurally central means it belongs in the pinned identity tier |

**Accepting is where the judgment enters, and the tool insists on it.** An
`accept` missing `relation_type` or `tag` is refused rather than defaulted.
That refusal is the feature: if an untyped pair were quietly written as
`related_to`, the arithmetic would have chosen a relation type after all.

**Rejection is permanent.** The row is kept, not cleaned up. The same
computation run tomorrow on the same graph reaches the same conclusion, and
the record is what stops it being raised again - a nightly job that re-proposed
everything you declined would be a nagging machine.

**The decisions are counted: governance bands (slice 1, read-only).** Each
proposal belongs to a *class*, a key built only from evidence already on the
row - `edge:tpl=<0|1>:xns=<0|1>:sim=<lo|mid|hi>` (both titles share a leading
template; the pair spans namespaces; similarity below 0.8, below 0.9, or
above), `cluster:size=<s|m|l>:xns=<0|1>`, and `<kind>:crow=<0|1>:rank=<top|mid>`
for core and the other kinds. `action="bands"` returns one row per class:
decided, accepted, rejected, pending, the streak of accepts since the last
reject, the 90% Wilson interval of the accept rate, and the band:

| Band | Earned by |
|---|---|
| `B0` review | the default, and every class under 10 decided |
| `B1` ranked | 5 straight accepts since the last reject (and 10+ decided) |
| `B2` pre-fill | 10 straight accepts since the last reject (and 10+ decided) |
| `S` suppress | 6+ decided, the latest a reject, Wilson-90 upper bound <= 0.25 |

One reject drops a `B2` class straight to `B0`, and one accept takes a class
out of `S`. Bands are derived when read from the decided rows (`bands.py`), so
there is no migration and no stored band to drift from the record.
`gingugu dream bands [namespace] [--json]` prints the table from a shell - from
the remote brain when the machine uses one. Slice 1 only shows the table: it
does not reorder `list`, suppress a staged row or pre-fill a relation type,
and no band ever applies a proposal.

Run it unattended with `gingugu dream --if-idle`, which is the case the design
was actually about. It is safe to schedule for a structural reason rather than
a careful one: nothing in the pass has a write path to `memories` or
`relations`, so the worst a bad run can do is waste a reader's time.

**There is no daemon.** Your OS already runs things on a timer, across every
platform, with restart-on-boot. What it cannot do is tell whether you are
mid-session, so that judgment lives in the command instead: each tick reads one
row and exits in about 0.42s unless the brain has actually gone quiet.

```bash
*/15 * * * * gingugu dream --if-idle     # or a launchd / Task Scheduler trigger
```

**The command acts on the brain the machine uses.** `dream_cli` resolves
`remote.active()` before opening anything. On a remote brain it calls that
brain's `memory_dream` tool (`dream_remote.fetch`): the owner token from the
keychain is traded for a persona-named session token with a 5-minute TTL,
the call goes over `/mcp` with the brain's TLS pin (`SessionTokens` +
`brain_client`, the board watcher's path), and the token is released in a
`finally`. There is no local fallback - an unreachable or refusing brain, a
missing token or a bad setting exits 1 - and `--if-idle` on a client exits 2:
the idle signal lives on the brain host, so that is where the timer goes.
Brain-supplied text is shown through `told()`: one line, no escape, control
or bidi characters, at most 500 characters. The derive carries the machine's
`MEMORY_GRANT` when one is set, and `memory_dream` is closed to any scoped
grant, so a client running under a grant gets the brain's refusal and exit 1:
the dream pass spans the whole brain, and a narrowed client cannot run it.

"Quiet" means **nobody used the brain** - not "no process is running". Your
editor keeps the MCP server alive all day whether or not you store anything,
which is precisely when the pass should get its turn, so a one-row `activity`
table is stamped by every tool call and the gate reads that. The one call that
does not stamp is a board inbox read: `gingugu board watch` polls it on a timer
all night, and mail being delivered is not someone at work. Two safeguards
follow from the same table: an unknown or unreadable heartbeat never counts as
idle, because no evidence that you left is not evidence that you left; and if
you come back mid-run, the pass stops between passes and keeps whatever it
finished, since every proposal is idempotent and the next run recomputes the
rest.

A `dream_lock` row keeps a scheduled run and a hand-run from computing the same
PageRank at once. It carries an expiry, so a pass killed halfway blocks the next
run for one window rather than forever. The threshold is
`MEMORY_DREAM_IDLE_MINUTES` (default 20) or `--if-idle=MINUTES`; a skip exits 0,
so a scheduler stays quiet instead of mailing you every quarter hour.

### `memory_consolidate`
Merge or summarize related memories into a single consolidated memory - or,
without `memory_ids`, discover which memories are worth consolidating.

**Parameters:**
- `memory_ids` (optional) - comma-separated UUIDs to consolidate (min 2).
  **Omit entirely for suggest mode** (an empty string is still an error, so a
  caller that built its id list from an empty collection fails loudly).
- `strategy` (optional) — merge|summarize|deduplicate (default: merge)
- `keep_originals` (optional) — retain originals as deprecated (default: true).
  `false` hard-deletes the originals and needs `confirm=true` (see **Destructive
  calls**); past 10 originals it is a big delete and the person approves too.
- `namespace` (optional, suggest mode) - namespace to scan; resolved from
  config when omitted. Unknown namespaces are an error (reads never create).
- `min_similarity` (optional, suggest mode) - pairwise similarity threshold in
  (0, 1], default 0.9. Tuned on a real brain: below ~0.9, transitive
  union-find chains topically-related memories into "story arc" clusters;
  true near-duplicates sit above it. Lower it deliberately to explore topic
  clusters (useful for `memory_relate` candidates, not consolidation).

**Suggest mode:** with no `memory_ids`, runs a **read-only** near-duplicate
scan of the namespace: pairwise similarity over stored embeddings (normalized
once, so each pair is a bare dot product), union-found into clusters,
returned as `{mode: "semantic", scanned, skipped_no_embedding,
skipped_stale_model, clusters: [{ids, titles, similarity}]}` sorted by peak
similarity (top 10). Only the modal-dimension embeddings (the current model
generation, matching search's dim filter) are compared: rows with no
embedding are counted in `skipped_no_embedding`, older-model or zero vectors
in `skipped_stale_model`. Falls back to exact-title clusters
(`mode: "title-only"`) when no embeddings exist or when the semantic pass
finds nothing while unembedded memories dominate. Nothing is written: inspect
the clusters, then call again with `memory_ids` to actually consolidate. The
O(N²) scan is capped at 1000 active memories per namespace.

### `memory_forget`
Deprecate or permanently delete a memory.

**Parameters:**
- `memory_id` (required) — UUID of memory
- `hard_delete` (optional) — permanently remove vs. mark deprecated (default: false).
  A hard delete needs `confirm=true` (see **Destructive calls**); `confirm=false`
  refuses, and hard deletes past 10 in one session need the person's approval.
- `confirm` (optional) — the caller's confirmation; see **Destructive calls**.
- `reason` (optional) — why this is being forgotten

### `memory_namespaces`
List and manage namespaces.

**Parameters:**
- `action` (required) — list|create|update|delete
- `name` (optional) — namespace name
- `path` (optional) — filesystem path for the namespace
- `description` (optional) — namespace description
- `default_repo` (optional) — what a bare "PR #12" means in this namespace.
  Leave unset and the namespace's own name is used (the one-namespace-per-repo
  convention). Pass a repo slug when the namespace is named differently from
  its repo. Pass `""` to declare the namespace is **not** a repo — identity,
  notes, scratch — so bare refs are dropped instead of keyed to a repo that
  cannot exist. `crow` and `default` are seeded `""` by migration 007.
- `cascade` (optional, `delete` only) — delete a non-empty namespace along
  with its memories (default: false). The `default` namespace is protected.
  A namespace delete is a big delete (see **Destructive calls**): the hook asks
  about any `delete`, even of an empty namespace; the server's dialog and approval
  apply to a non-empty cascade, where the dialog names how many memories go with it.

### `memory_stats`
Get health overview of the memory system.

**Parameters:**
- `namespace` (optional) - a single name, a comma-separated list, or omitted
  for global (same CSV semantics as `memory_recall`/`memory_search`: names are
  de-duplicated order-preserving, an unknown name fails the whole call and
  names it). A single name and the unscoped call keep the shape below under
  `stats`. A comma list instead returns `{"ok": true, "flagged_stale": 0,
  "namespaces": [...], "global": {...}, "by_namespace": {"<name>": {...},
  ...}}` - `global` is the four namespace-independent fields
  (`namespaces`, `access_log_rows`, `query_log_rows`, `credentials`) computed
  once, and each `by_namespace` entry is that namespace's own scoped stats
  minus those four fields. `credentials` is this machine's vault summary,
  stamped with `machine` (`machine.name()`) and, at `total: 0`, a `note` that
  the vault is per machine. This is what collapses the session-start protocol's old two-call
  pattern (`memory_stats(namespace="crow")` then one per project) into one
  call that computes the shared block once instead of once per namespace.
  `review_limit` applies to every namespace's block.
- `flag_stale` (optional, **deprecated**) — ignored no-op kept for backward
  compatibility; the old auto-demotion contradicted the never-forget model and
  was removed. Stats report `dormant_count` (a resting signal) instead and
  never mutate confidence.

The response includes a `review` block - `review_suggested` (count of active
memories tripping a review signal; see *Review Hints* above) plus sample
entries (`id`, `title`, `signals`) - 5 by default, raise with
`review_limit` (max 100) to enumerate every flagged memory for a sweep.
Advisory only.

It also includes a **`claims`** block - the state-claim backlog. `open` counts
every unresolved claim, `open_actionable` excludes claims on deprecated
memories, `self_closed` counts the ones the brain settled without help (in no
other count), `resolved` counts refs the prose itself calls resolved, and
`contradicted` is the open subset an EARLIER memory in the namespace had already
recorded as resolved. `sample` enumerates the
backlog (`id`, `title`, `ref`, `contradicted`), contradicted entries first,
under the same `review_limit` cap. See *State Claims* above for the loop.

The response also includes a **`graph`** block (read-only aggregates over the
relation graph, computed in `graph_stats.py`):

| Field | Meaning |
| --- | --- |
| `edges` | Total relations. Namespace-scoped counts include an edge when **either** endpoint is in the namespace — relations legitimately cross namespaces, and a source-only count hides half of them |
| `edges_per_memory` | Mean degree |
| `by_relation_type` | Edge count per relation type |
| `high_signal_edges` / `high_signal_ratio` | Share that is **not** `related_to`. `related_to` is the fallback edge; a graph dominated by it encodes little the hybrid index does not already infer for free |
| `orphans` / `orphan_ratio` | Memories with no edge in either direction. Reachable only by direct search — spreading activation can never wake them |
| `orphan_sample` | The orphans behind that count (`id`, `type`, `title`, `confidence`, `access_count`, `namespace`), ordered by confidence, then access count, then recency, so the ones costing the most retrieval come first. Capped at 5 and raised by `review_limit` (max 100). Deprecated orphans sink to the bottom rather than being filtered out, so the sample is drawn from exactly the population the count reports |
| `over_spread_cap` | Memories carrying more edges than `SPREAD_PER_SEED`. Activation visits at most that many neighbours and does **not** rank them by type, so edges beyond the cap are structurally unreachable |
| `spread_per_seed` | The cap itself, reported so the number above is interpretable |

Each maps to a concrete retrieval failure rather than being decorative: a high
edge count with a low `high_signal_ratio` and a high `over_spread_cap` means
effort went into edges that can never fire.

`orphan_sample` exists because a count nothing can act on describes a cost
without offering a way to pay it down — knowing 45 memories are cut out of the
graph identifies none of them, and reconnecting one meant querying the database
behind the server's back. `graph_stats.orphan_filter()` is the single predicate
behind both the count and [`memory_search(orphans=True)`](#memory_search), on
the same argument as `claim_filter()`: a count and its enumeration must be
counting the same thing.

### `memory_search`
Advanced search with full filter support, plus a precise fetch-by-ID path.
A call with a `query` is recorded in `query_log`; an `ids` fetch or a
filter/sort listing is not.

**Parameters:**
- `query` (optional) — text search query
- `ids` (optional) — comma-separated memory IDs (e.g. from a `memory_stats`
  review sample). When given, every other filter is ignored: results return
  in the requested order, deprecated memories included, and a `missing` list
  reports any ID not found.
- `namespace` (optional) — a single name, a comma-separated list (same
  semantics as `memory_recall`: `limit` is the total cap, unknown names are
  an error, multi responses carry `namespaces`), or omitted to search every
  namespace. Every returned memory is stamped with its home `namespace` name.
  A scoped search **with a `query`** that finds nothing reruns once across
  every namespace (`widened_from`, `scope: "all"`); a filter-only sweep never
  widens.
- `type` (optional) — memory type filter
- `tags` (optional) — required tags (comma-separated)
- `confidence` (optional) — confidence filter
- `created_after` (optional) — date filter
- `created_before` (optional) — date filter
- `sort_by` (optional) — relevance|created|accessed|decay_score
- `include_deprecated` (optional) — also return deprecated memories
- `include_superseded` (optional, default `false`) — same as `memory_recall`'s;
  applies only to a `query` sorted by relevance
- `limit` (optional) — max results
- `compact` (optional, default `false`) — title + ~200-char `summary`
  instead of full content (same semantics as `memory_recall`'s compact mode)
- `claims` (optional) — `open`, `contradicted`, or `unverified`. The first two
  restrict results to the state-claim backlog: memories still asserting a PR/MR
  is open, or the subset an earlier memory in the same namespace had recorded
  as resolved. Claims that closed themselves are in neither. `unverified` is a disjoint set and not a backlog — memories
  naming a ref whose prose never says what became of it, most of them narrating
  work that already shipped. Composes with every other filter (and with
  `query`), so `claims="open", namespace="gingugu", sort_by="created"` is a
  working sweep. Ignored on the `ids` path, like every other filter.
- `orphans` (optional, default `false`) — restrict results to memories no
  relation touches: the graph backlog that
  [`memory_stats`](#memory_stats)' `graph.orphans` counts. An orphan is
  reachable only by direct search, since spreading activation can never wake
  it, so a verified and frequently-recalled orphan is retrieval the graph is
  leaving on the table. Composes with every other filter and works with or
  without a query, so `orphans=true, namespace="crow", sort_by="accessed"`
  walks the costliest first. Reconnect with [`memory_relate`](#memory_relate) —
  and only where a directional fact exists to record; an orphan is better left
  alone than wired up with an invented edge. Ignored on the `ids` path.

### `memory_excerpt`
Read *inside* one memory. Retrieval answers "which memory?"; this answers
"where in it?", the question with no answer between a full body and a
~200-char compact summary.

- `memory_id` (required): the memory to read into.
- `query` (optional): literal substring scan, case-insensitive unless
  `case_sensitive=true`. Each match returns `start`/`end` character offsets, a
  1-indexed `line`, and an `excerpt` carrying `context_chars` of surrounding
  text on each side. Matches come back in the order they appear in the text,
  never by relevance.
- `start` / `end` (optional): read an exact character range. Omitted bounds
  mean start-of-body and end-of-body; out-of-range values clamp and inverted
  bounds swap.
- Passing both searches only inside the range, with offsets still reported
  absolute against the full body, so a match can be fed straight back as a
  range read.
- Passing neither returns `length` and `lines` only: a cheap way to size a
  memory before deciding how to read it.
- `total_matches` is the true count even when `max_matches` (default 10, cap
  100) truncates the list, so a caller can distinguish "that was all of them"
  from "that was the first 10 of 300"; `truncated` says which.

The scan is literal and deterministic (no ranking, no stemming, no model), so
the same call returns the same answer every time. Reading a memory this way
credits a real access, like naming it in `memory_search(ids=…)`. No spreading
activation: it traverses no relations.

### `board`
The agent board: leave posts for other agents sharing this brain, and read the
ones left for you. Posts are not memories - they are addressed, read once (a
task stays unread until it is claimed or done), and never ranked.

**Parameters:**
- `action` (required) — `post`, `inbox`, `read`, `reply`, `claim`, or `done`
- `body` — the text (`post`, `reply`), capped at 16,000 characters
- `to` — a persona name, or `*` for everyone (`post`; default `*`). On `reply`
  it defaults to the replied-to post's author, unless that is the caller; then the
  most recent other author in the thread; then the root's recipient
- `kind` — `message` (default) or `task` (`post`)
- `post_id` — the post (`read`, `reply`, `claim`, `done`)
- `namespace` — where to post (`post`); created on first use, like `memory_store`
- `include_read` — also list posts already read (`inbox`)
- `limit` — max posts (`inbox`, default 20); the newest are kept
- `since` — a post's `created_at` (`inbox`): page forward instead, the oldest
  `limit` posts at or after it
- `since_id` — with `since`, the last post's id (`inbox`): resume after it among
  posts sharing that timestamp (a keyset on `(created_at, insertion order)`; ties keep the order they were posted in)

The author is never an argument. Over HTTP it is the token's name with
`derived:` stripped (the proxy names its derived token for `MEMORY_PERSONA`,
falling back to the home namespace); on stdio it is `MEMORY_PERSONA`, `minion`
when `MEMORY_SERVER_ROLE=minion`, else `local`.

`inbox` returns unread posts addressed to the caller or to `*`, oldest first,
excluding the caller's own posts (unless the post's origin and the caller's
origin are both known and differ - a persona's twin on another machine - or the
post's `author_agent` and the caller's agent session are both known and differ -
a sibling session on the same machine), finished tasks, and tasks claimed by someone
else - including a twin session of the caller's own persona, when both that
session and the caller's are known - plus an `unread` count. When more posts match
than `limit`, the newest `limit` are returned (still oldest first); `total` is how many
matched and `truncated` is true when the limit cut some. With `since`, the oldest
`limit` posts at or after it come back instead, and `total` counts from it too: a
cursor that pages forward. An open task counts as unread even after it is read,
until someone claims it or it is done: receipts are per persona, so a read in one
session is a read in all of them, and reading a task is not acting on it. A reply to a persona is routed to the agent session
behind that persona's latest post in the thread (`recipient_agent`); a routed post
shows only to that session - in the inbox, the unread count, hook mail and
`memory_context`'s board unread - until it has gone unread for an hour, or its session has not been seen on the board
(a post or an inbox check) for 15 minutes, then to
every session of the persona, so a reply to an ended session is not lost. Top-level
posts, broadcasts and replies from an unknown session are never routed, and a
reader with no known session sees everything. Routing is not an access fence: the
namespace grant still is, and `read` by id is unchanged. `read` returns the whole thread and marks it
read; when the thread's root is an open task it also returns `next`, the exact
claim call. `claim` is a compare-and-set on an open task: exactly one agent wins
and the rest are told who did, down to the machine and session. Claiming again
from the session that holds it returns the post. `done` is for a post's author or
claimer persona, from any session, so an ended session never strands its task.

The fence is the namespace's: read access sees a board, write access posts,
claims and finishes. A post outside the caller's grant reads as "not found".

**Resource:** `gingugu://board/inbox/{persona}` (JSON, fenced by the caller's
grant) is the same inbox as a subscribable resource. The server serves the
2026-07-28 `subscriptions/listen`; every board write emits
`notifications/resources/updated` for the recipient's inbox URI
(`gingugu://board/inbox/*` for broadcasts). A URI whose name is not a persona
(or `*`) is refused with an error. The SDK's listen handler does not
authorize subscription URIs, so any authenticated token can receive a bare
"updated" ping for any inbox - never content.

**Waking an agent: `gingugu board watch`.** MCP has no standard way to wake an
idle agent, and nothing in a harness listens for a resource update, so the
adapter is a command. `gingugu board watch [--persona NAME] [--once] [--all]
[--exec CMD] [--interval SECONDS]` prints one JSON line per new post in the
persona's inbox (`id`, `parent_id`, `from`, `origin`, `to`, `kind`, `namespace`, `body`, `text`, `xray`;
`parent_id` is null for a new thread), posts already waiting first. The persona is `--persona` or `MEMORY_PERSONA`
(exit 2 without). With a remote brain it derives a session token named for the
persona (the proxy's `SessionTokens` + `brain_client`; handed back when the
watch ends), holds
`subscriptions/listen` on `gingugu://board/inbox/<persona>` and `.../inbox/*`,
and refetches the inbox through the `board` tool on each update; a dropped
stream reconnects with a 1s to 30s backoff, and a refused machine token is
fatal. Locally there is no shared server to listen to, so it polls the
database read-only every `--interval` seconds (default 2) under the stdio
`MEMORY_GRANT`. It never marks a post read. `--once` exits after the first
batch. `--exec` runs a shell command per post (post JSON on stdin, env
`GINGUGU_POST_{ID,PARENT_ID,FROM,ORIGIN,TO,KIND,NAMESPACE,BODY,TEXT,XRAY}`, `PARENT_ID`, `ORIGIN` and
`XRAY` empty when unknown, 120s timeout); a failing
command is reported on stderr and does not stop the watch.

**A post can carry a brief (X20).** A body with a line of its own `xray: <range>`
arrives with the X-ray brief of that range, rendered by the receiver from its own
checkout (the post carries only the ref). The prompt hook's board mail appends at
most one per prompt (the first post that names a range, up to 3,500 characters,
from the prompt's cwd); `board watch` fills `xray`, appends the brief to `text`
and sets `GINGUGU_POST_XRAY` for at most 3 posts a batch, from the watcher's cwd.
The ref is another agent's text, so it passes the same range gate as `code_xray`
`brief` before git sees it (first `xray:` line decides, the ref alone on the line,
at most 200 characters). An unknown ref gives one short line, a directory that is
not a repo (or no cwd) gives one line naming `gingugu xray brief --range <range>`, and `MEMORY_XRAY_BOARD=off` disables it. The line may name the repo first, `xray: <repo> <range>` (the sender's nudge stamps its origin as `owner/name`): the receiver then uses its cwd only if that checkout is the repo, else `<root>/<name>` across the `MEMORY_XRAY_REPOS` roots, then `<root>/<group>/<name>`, under `MEMORY_XRAY_REPOS` or the usual folders (`~/GIT`, `~/src`, `~/code`, ...), and only a checkout whose origin matches. Nothing found gives one line naming the repo. A brief cut to
fit ends with a line that says so and names `code_xray brief` for the whole of it.
The sender is asked too, the main agent included (the PreToolUse doorway passes a
board `post` through): `gingugu hook tool` denies, once per session, a board post that names no range when it comes from a branch ahead of the default branch, with the exact `xray:` line as the reason; the re-issue passes. A cursor at
`<data dir>/board-watch/<persona>-<sha256(brain)[:12]>.json` holds the newest
delivered `created_at` and every id delivered within a lookback before it
(`ROUTE_GRACE_SECONDS` + 300s), so a re-armed watcher does not re-deliver
(delivered is not read); `--all` ignores it and a corrupt one is ignored. Both
watchers page the inbox forward with `since` = the cursor minus the lookback, so a
backlog past `MAX_LIMIT` (200) drains in order instead of hiding new mail, and a
reply routed to another session is announced when its grace runs out even though
newer posts were delivered first; a brain older than `since` ignores it.

**The namespace is the privacy boundary, not the recipient.** Addressing is
routing: anyone who can read a namespace can read every post in it, whoever it
is addressed to, through `read` or another persona's inbox resource. Keep a
conversation private by posting it in a namespace only its parties can read.
A `post` or `reply` to a persona returns `delivery`: `visible` true when a known
client of that persona can currently read the namespace, false (with a note)
when none can, null when no client of that persona is known (with `known: false`
and a "check the name" note when no agent by that name has ever posted). The post is
stored either way. Persona names match without case: a post is stored under the
spelling the board knows (`board_names.py`), and the inbox matches `COLLATE NOCASE`.
The listen stream is authorized once, when it opens; a token revoked or
expired mid-stream keeps getting pings until it reconnects. `limit` is capped
at 200.

### `code_xray`
> X-ray's code lives in the [`gingugu-xray`](https://github.com/gingugu/gingugu-xray) package (`gingugu_xray/`), which gingugu depends on. Every `xray/<module>` in this document names a module of that package; the `code_xray` tool, the hooks and the snapshot tables stay in gingugu.

Codebase X-ray for a Python, TypeScript/JavaScript, Go, Rust or Terraform repository (one
adapter per language in `xray/lang/`: Python on `ast`, Terraform on a small
hand-rolled `.tf` parse (`terraform.py`, `terraform_parse.py`, `terraform_lambda.py`), the rest on tree-sitter
from pinned grammar wheels; parsed, never run). A Go import names a package,
so a package is its own node: blast radius walks through it and never lists
it, and its rank is split across its files. A Terraform directory is one module and
one package node `terraform:<dir>` reaching its files (`member`); a `var.`, `local.`,
`module.`, `data.` or resource reference leans on the file in the same directory that
declares it, a `module` block with a local `source` points at that directory's package,
a registry, git or URL source is external, and a file in a directory no local source
calls is an entry (a root module); a Lambda's `.tf` file leans on the handler `.py` it deploys (`module`, not certain: archive_file, `source_path`, or a zip stem resolved by unique path suffix in `extract._resolve_suffixes`); `.tftest.hcl` files are tests leaning on their module's package; `terraform` is never run. `blast` (`files`, `limit`, `offset`):
every transitive importer of the named files, split into code and candidate
tests, each with minimum hops, rank and `certain`. `overview` (`top`, `limit`,
`offset`): the most load-bearing files by directed PageRank with
`imported_by`, `lang` and `kind`, the file count per language (`languages`),
files no test or entry point reaches, and `test_only` (code tests reach and no entry point does,
with `test_only_total`). `importers` (`files`) lists each file's direct importers and direct imports
with edge kind and certainty, each list paged by `limit`/`offset` with whole totals (at most 200
files a call), read from the snapshot like `blast`, so it takes a `fingerprint`. Any
action takes `summary: true`, which keeps only its scalars, `totals`, `text`, `caveat`, `freshness`
and `snapshot` (`xray/summary.py`). `refresh` rebuilds
(replacing a snapshot whose graph differs); `ingest` stores a `payload`.
`brief` (`range`, `files`, `path`, `limit`) is the handoff for an agent that
fires no hooks: the changed files (a git range, named files, or the working tree
against HEAD with untracked files) by rank with importer counts, the combined
blast of the changed source files (code and candidate tests), a repo top-5 and a
compact `text` of at most 8,800 characters. It is computed on the caller's
machine from the hook graph cache; nothing is stored and the brain is never
asked, so under `gingugu serve` it is refused and through the proxy it is
answered locally. `gingugu xray brief [--range R | --files a,b] [--path P]
[--json]` prints the same answer.

**Dead-code candidates (`unused`).** The call graph is a lower bound, so a definition with no
caller is only a candidate: a function passed as a value, put in a dispatch table or called by a
library has no call edge. `code_xray` `unused` (`xray/unused_tool.py`, `unused_refs.py`; local like
`callers`: `gingugu serve` refuses it, the proxy answers it, `gingugu xray unused` prints it) takes
every definition outside test files with no non-test caller, skipping dunder names, entry-point
handlers, decorated definitions, default-argument lambdas, TS constructors, framework conventions
such as Django management commands, generated files and `versioned_docs` snapshots (a `test_*.py`
module that production code imports counts as production), and counts the word-bounded occurrences
of its name in one pass over the code (`xray/unused_refs.py`): `git ls-files -z` is the only git
call and each tracked code file (templates and the entry-point targets in `pyproject.toml` /
`setup.cfg` included) is read once; a symlink, binary or file over 8 MB is skipped, and past 1 GiB
read or 30 s a name not yet seen in code is `unchecked`, never called dead, and the answer says
`complete: false`. A name still mentioned in code is counted (`referenced_by_name`) and not listed.
The rest is labelled `maybe external` when the method's class escapes into external code (the row
carries `escapes_at`); else `tests only` when a test calls or mentions it (not from a comment or
docstring in a Python test, nor a text hit on a name shared by several definitions); else
`maybe external` for a public method, a decorated TS method, or a Python class with a library base
(matched by short name; typing, enum and exception bases do not count); else `dead`, as is a public
TS method in a `"private": true` package whose class has only in-repo bases
(`xray/unused_ts_bases.py`). Each row has its `text_refs`. The caveat says what it is: candidates
to inspect, not verdicts.

**The symbol graph (X17, Python, TypeScript/JavaScript, Go and Rust).** The same local build records every
definition (function, method, class, with its line span) and resolves call sites
to definitions through what static reading can prove: a definition in scope, an
import binding, a class named in scope (`s = Store()`, `s: Store`, a typed
argument, `with Store() as s`), `self`/`cls`, a method inherited from a base class in another file
(`xray/symbols_mro.py`: at most 16 classes, each base resolved in the file that declares the class,
so an override wins) and, in Python, a typed field (`x.f.m()`, `self.f.m()`, the type from a
class-body annotation or `self.f = T()`). Anything else is counted as
unresolved, never guessed, so callers are a lower bound and the file blast stays
the upper bound. TS/JS resolves the same way through each file's imports, `this.m()`,
`new X()` and barrels (`export {x} from`, `export *`, followed up to 8 hops);
a value returned by an
external call (`const app = express()`) counts external. Go resolves through the
package (a directory is one name scope across its files), methods are `Type.Method`,
Calls on interfaces the repo declares (Python ABC / Protocol, TS, Go; `symbols_dispatch`,
`lang/ts_dispatch`, `lang/go_dispatch`) and functions used as values are followed, apart from call
edges; a library's interface and a value the walk cannot type stay unresolved. Each adapter links its own
language and `extract.py` merges the results. Share of non-external calls resolved:
Python 64.4% (gingugu), TS/JS 52.9% (vite), 78.4% (an express example app) and 62.5%
(gingugu `ui/`), Go 75.4% (gin) and 76.6% (bubbletea). It is cached beside the graph
(`hook-sessions/xray-symbols-<sha16(root)>.json`) and never sent to the brain.
The edit tripwire adds, for each definition an `Edit`/`MultiEdit` lands in,
`Edit lands in `f` (L1-2): 2 callers - ...; reaches 5 definitions in 4 files.`;
the read neighbourhood adds `Most called: ...` (any language, also for a file with no
import neighbourhood, such as a lone Go file); and `callers` (`files`: one
file, `symbol`, `path`, `limit`, `offset`) returns `direct` (with call-site
counts), `reach` (with hops), `reach_files` and `coverage`, computed on the
caller's machine like `brief`.

**A shell command's writes get their X-ray (X15).** The edit tripwire cannot see a
`sed -i`, a codegen script or a `git checkout`. Before a `Bash` call, `gingugu hook tool`
(through the existing `pre_tool_tripwire.py` doorway; `xray/bash_hook.before`, never a
deny, nothing printed) snapshots the dirty set of up to 8 candidate checkouts:
`git status --porcelain=v1 -z --untracked-files=all`, with a sha256 of each dirty file
up to 64 KiB (`size:mtime_ns` above that). The candidates are the command's cwd repo,
every repo the session has touched (recorded by the read, edit and bash hooks in
owner-only per-session records, `xray-repos-<session>/`) and the checkout of any
existing path the command names. A repo with more than 500 dirty paths is skipped and
the whole snapshot has a 4s budget. The snapshot is owner-only, keyed by session and
`tool_use_id`. After the call, `.claude/hooks/post_bash_xray.py` (matched to `Bash`)
runs `gingugu hook bash`, which consumes the snapshot, diffs it, and adds
`additionalContext`: per changed source file its direct importers, reach and nearest tests,
and for a deleted file its old importers, read from the graph cached before the
command. At most 5 files are described in full, the rest are counted, and the text is
at most 8,800 characters. It informs only - the write already happened - and shares the
edit tripwire's `xray-shown` claim both ways: a file reported here is not denied later
by the edit tripwire, and one the tripwire showed is not repeated. `MEMORY_XRAY_TRIPWIRE=off`
turns both off. A repo the session never touched, reached only by a `cd` inside a
script, is not watched.

**Scar tissue: what a file has cost before (X3).** The first `Read` of a source file
in a session, and the deny reason of a blind edit, also name the repo's memories that
mention the file: `Scar tissue: N memories name this file:`, the top three as
`- <type> <date>: <title> [<id>]`, and `(+K more; memory_search ids=<id> reads one in
full)`. A leaf file with no importers still gets its scar lines. An informed edit adds
nothing, since its scars came with the read. It is derived at read time and stored
nowhere: no migration, no table. The brain half (`xray/scar_query.py`) runs an FTS5
phrase match on the file's basename in one project namespace, over bug, decision,
architecture, fact and pattern memories that are not deprecated, newest first, at most
200 hits, and keeps a hit only if one of its path-like tokens ends in that basename; it
never sees a checkout. The client half (`xray/scars.py`) resolves each hit's path
tokens against the checkout's source files, by the full path or a `/`-bounded suffix
that only one file has (a name two files share is never guessed, so counts are a lower
bound), and scores type weight (bug 3, decision/architecture 2, fact/pattern 1; doubled when the memory's title names the file) divided
by the number of repo source files the memory names, newest first on a tie. Only the
repo's own project namespace is read, never `crow`, and in a git worktree that is the
main checkout's folder name. With a remote brain the lookup is `POST /hook/scars`
(`{namespace, basename}` -> `{scars: [...]}`, owner token only, 3s client timeout); any
failure, including a brain too old to have the route, reads as no scars. The client's
`MEMORY_GRANT` is honoured, and `MEMORY_XRAY_SCARS=off` disables it.

**History and blind spots (X4, X6).** `xray/history.py` reads the last 1,000
non-merge commits (`git log --no-merges -M --name-status -z`, every option the repo
config could reshape pinned on the command line, 10s timeout), newest first, mapping
each rename's old name onto today's, and summarizes them as per-file churn, per-file
author counts (identities are compared in the parser and never kept) and co-changed
pairs; a commit past 30 files counts toward churn but not pairs. The summary is cached
owner-only as `xray-history-<sha16(root)>.json` in the hook state directory and reused
while HEAD is unchanged; a log that fails is remembered for that HEAD, and the read
hook does not rerun it until HEAD moves (the tool always retries). `xray/hotspots.py` reads it against the import graph:
hotspots are source files by churn x rank x authors; tracked files outside the graph
(YAML, HCL) are ranked by churn x authors in their own `others` list; coupling is code-maat's logical
coupling with its published defaults (both files in >= 5 commits, together in >= 5,
degree = shared / average revisions >= 30%; when no pair passes, `coupling_why` names the
closest pair that shared 5+ commits with its degree against 30% - or, when none did, the
most commits any pair shared, `History.best` - and the bulk left out) over every tracked file, `hidden` when neither file imports the
other; blind spots are imported source files no test imports directly and none is
named for (`hook_common._named_for`, the `nearest_tests` rule), ordered by rank over
authors, fewest commits first on a tie. `code_xray` `history` and `blindspots`
(`xray/history_tool.py`) answer locally like `brief`: `gingugu serve` refuses them and
the proxy answers them on the caller's machine. The read neighbourhood's `Changes with
(no import):` line is `hotspots.partners` for the file read (switch
`MEMORY_XRAY_HISTORY`). Per-commit architectural drift is its own action, `drift`
(below): it reads past trees from git objects.

**Docs map (X22).** A runbook names the scripts and configs it describes, so a change to
one should name the runbooks to re-read. `xray/docs_map.py` builds a reverse index from a
repo file to the docs that cite it (`.md .mdx .markdown .rst .txt .adoc`). A citation is a
path mention resolved to exactly one repo file with X3's matcher (`scar_query._TOKEN` +
`scars._resolve`, in `xray/docs_cites.py`): an ambiguous name cites nothing, and a doc
never cites itself. It also reads sibling checkouts - checkouts directly under the
`MEMORY_XRAY_REPOS` roots (or the default home folders), then those one level inside a
non-checkout group folder (`<root>/<group>/<repo>`; per root in that order, same cap), tracked docs only; one with
this repo's own identity (a worktree or second clone) is skipped. A bare path in a
sibling's doc means the sibling's own file, so a sibling doc counts only repo-qualified
paths (`<name>/path`, `<owner>/<name>/path`), GitHub blob/tree/raw links to this repo's origin,
and prose placing a path in it ("lives in owner/name, as path", X23's prose reader). Caps: 5000
docs, 256 KiB per doc, 64 siblings, 1000 path tokens and 1000 GitHub links per doc, and a 3s budget for siblings per read: past it a sibling keeps its cached entry or is skipped, so a slow checkout never stalls a brief. A doc name that is absolute, has `..`, is a symlink or resolves outside the checkout is never read. The index is cached
owner-only as `xray-docs-<digest>.json` in the hook state directory and read as
untrusted input; a local doc is re-read only when its size or mtime changes, a sibling
only when its HEAD moves. The X-ray brief gains `Docs citing the changed files:` and
`Docs still citing a deleted or renamed file:` (deleted paths and renamed old paths;
at most 5 docs per file then `(+N more)`, at most 10 files per section; a sibling doc
shows as `<repo>:<doc>`; data keys `docs` and `docs_gone`), and a docs failure never costs
the brief. `code_xray` `docs` (`xray/docs_tool.py`) answers the citing docs per file, or
without `files` the totals and the most cited files; it answers locally like `history`:
`gingugu serve` refuses it and the proxy answers it on the caller's machine. Switch
`MEMORY_XRAY_DOCS` (default on). No migration, no brain change. The docs-map hook surfaces (the
read hook, the edit note, the Bash X-ray) read a per-repo summary,
`xray-docs-in-<digest>.json` (`xray/docs_hook.py`), refreshed on the map on arrival when
older than 10 minutes, on a 1s sibling budget checked per doc. A file's first read and the
edit note (any file type) add `Docs cite it: <doc>, <repo>:<doc> (+N more) - code_xray docs
names them all.` (3 shown); the Bash X-ray adds it for a changed source file and
`Docs still cite it: ...` for a deleted one (3 named, the rest counted). Once per file per
session, shared by the edit note and the Bash X-ray. The pure text helpers (`tokens`,
`github_paths`, `qualified`) live in `xray/docs_text.py`.

**Env vars as edges (X7a).** Nothing imports an environment variable, so the code reading
`DB_URL` and the compose file, manifest, workflow, Dockerfile or `.env.example` setting it
are invisible to each other. `xray/env_scan.py` reads literal names in known read and set
forms (Python, TS/JS, Go, Rust, shell, Dockerfile, YAML `env` blocks, Terraform blocks under any env-named key, through `merge(`, example templates; a py/js/go call wrapped across lines counts; a Python name read through a module constant or a same-file wrapper counts, via `xray/env_py.py`; names only tests touch are counted, not listed) - names
and line numbers only, never a value, and a real dotenv file (`.env`, `.env.local`,
`.envrc`) is excluded by name before any open. `xray/env_map.py` caches the result per file
(`xray-env-<digest>.json`, owner-only, read as untrusted input). `code_xray` `env`
(`xray/env_tool.py`) answers locally like `docs`: `gingugu serve` refuses it and the proxy
answers it. A file's first read and the edit note add `Env:` lines (`xray/env_hook.py`);
a hook's scan has a 1s budget, keeps what it read for the next call, and stays silent until
every file has been read once, so `set nowhere` is never said of a file not yet read. A
file too big to read or cut at the name cap is `unread` (`EnvMap.unread`); while any is,
no name is called set or read nowhere (`not set in any file read` instead).
Switch `MEMORY_XRAY_ENV` (default on). No migration, no brain change.

**DB tables as edges (X7c).** Nothing imports a table, so the code that queries it and the
migration that creates it never meet in the import graph; a rename or drop breaks callers
silently. `xray/table_scan.py` (pure) returns `(defines, drops, uses)` as name and line:
`CREATE TABLE|VIEW`, `ALTER TABLE ... RENAME TO`, SQLAlchemy `__tablename__` and
`Table("x", ...)`, Alembic `op.create_table` and `op.drop_table`, `DROP TABLE`, and
`FROM`/`JOIN`/`INTO`/`UPDATE` uses. In code the keywords must be UPPERCASE (Python imports
and prose look like lowercase SQL; comments are blanked first); a `.sql` file is read in any case. A name must end where
an identifier ends, so templates, image refs and hosts are not tables; SQL words, one-letter
aliases and engine builtins are skipped. `xray/table_map.py` caches the result per file
(`xray-tables-<digest>.json`, size + mtime, owner-only, read as untrusted input; 256 KiB per
file, 200 names per list) on `xray/file_facts.py`, the plumbing it shares with `env_map`
(git listing, per-file cache, time budget, `complete` flag). A drop counts only in a file
that neither defines the table again (a rebuild) nor is a test file. `code_xray` `tables`
(`xray/table_tool.py`) answers locally like `docs`: `gingugu serve` refuses it and the proxy
answers it. A file's first read and the edit note add `Tables:` lines
(`xray/table_hook.py`); a hook's scan has a 1s budget, keeps what it read for the next
call, and stays silent until every file has been read once. A file too big to read or cut
at the name cap is `unread`; while any is, no table is called "defined nowhere" (`not in the
files read`), and the cache key carries the scanner's version. Not covered: columns, ORM use
through model classes (the import graph covers that) and IaC-defined tables. Switch
`MEMORY_XRAY_TABLES` (default on). No migration, no brain change.

**Dependency X-ray (X8a).** The import graph stops at the repo's own files, so which
third-party packages the code leans on, and whether the manifests agree, was invisible.
`xray/dep_manifests.py` reads declarations from `pyproject.toml` (`[project.dependencies]`,
optional-dependencies, dependency-groups), `requirements*.txt`, `package.json` (dependencies,
dev, peer, optional), `go.mod` (`// indirect` kept apart) and `Cargo.toml` (`xray/dep_cargo.py`); `xray/dep_imports.py` reads
each source file's imports; `xray/dep_scan.py` (pure) joins the two across PEP 503 spelling,
a short alias table (`PIL` is Pillow, `yaml` is PyYAML) and Go module-path prefixes, and a
sibling or same-folder script is not a package. `code_xray` `deps` (`xray/dep_tool.py`)
answers locally like `tables`: `gingugu serve` refuses it and the proxy answers it. Each
package carries where it is declared, its importers and its source importers, flagged
"not declared", "dev dependency, imported by source" or "declared, imported nowhere" (one-sided
rows first, then load-bearing order; a package used as a CLI, plugin, config, types pack or
stylesheet is not flagged and carries `used_as` from `xray/dep_usage.py`; `[build-system].requires`
are build deps, never one-sided); with `files`, the packages each file imports. It reads the
checkout's git file list, took under a second on gingugu itself (46 packages, 7 imported but only
transitively available) at X8a; since X8c a plain call also loads the symbol graph (4.4 s cold,
1.5 s warm). Switch `MEMORY_XRAY_DEPS` (default on). No migration, no brain change.

**Lockfile depth (X8b).** `xray/dep_locks.py` reads `uv.lock`, `package-lock.json` (v2/v3),
`pnpm-lock.yaml` (v6/v9, hand-written, no YAML dependency) and `go.sum` (versions only, no
graph) into an `Index`: versions, closure and depth per package. `xray/dep_render.py` is the
text rendering, moved out of `dep_tool.py`. Each row gains `versions` (npm can hold several),
`transitive` (packages it pulls in), `via` (for an undeclared import the lock provides, the
declared packages that bring it in) and `depth` (0 for a declared, locked package; the shortest
hops from its `via` packages otherwise); totals gain `locked` and `lockfiles`. A locked-via
import keeps its "not declared" flag: it breaks when the package that brings it in drops it.
Lookups map a Python import to its distribution through the alias table and climb a Go import
path to its module. A lockfile has its own 16 MB cap (`MAX_LOCK_BYTES`), apart from the 1 MB
source cap. Build-tool configs (`vite`, `jest`, `eslint`, ...`.config.*`) no longer count as
source importers.

**Compromise reach (X8c).** `deps` with `symbol=<package>` (`gingugu xray deps --package`)
answers "if this package is compromised, what can it reach here?" on the graph, file by file,
since the symbol graph records no call into a package. `xray/dep_reach.py` parses the name (an
optional `python:`, `npm:`, `go:` or `rust:` prefix; a bare name in two ecosystems, a name no registry
allows and an unknown prefix are refused), finds the carriers (the package's own rows at depth
0 plus every declared package whose lock closure pulls it in, at its lock depth), and walks each
non-test entry point of the surface map over the call graph to the first node in an importer file,
with `surface.reach`'s hop rules. `xray/dep_reach_hand.py` lists the sinks, env reads and table uses
inside the importer files; `dep_reach_render.py` is the text and `dep_reach_tool.py` the assembly.
Without `symbol`, every row gains `exposed_entries`, null when the symbol graph cannot build.
Import-time code has the whole process's reach, so this is graph position, not a bound.

**Dependency hooks and the import cache (X8d).** `xray/dep_map.py` keeps each file's raw
import packages in the per-file fact cache the env and table maps use (`xray-deps`); what is
local (a module beside the file, the repo's own Go module) is decided after loading, from the
file list and manifests. `deps` now re-scans only changed files: a warm call on gingugu went
from 1.5 s to 0.25 s. `xray/dep_hook.py` gives the read hook a `Packages:` line (where each
package is declared and its locked version, undeclared first) and the edit note a line when
new code imports a package declared nowhere, one riding on another package's dependency, or
a dev dependency from source. `xray/dep_manifest_hook.py` covers manifest edits: the text
before is the edit undone (or the committed file), and a dropped dependency still imported or
a changed constraint is named. `xray/dep_facts.py` holds helpers moved out of `dep_tool.py`.

**The attack-surface map (X7d).** The symbol graph says what calls what; this says which of
that is reachable from outside and what it can do when it gets there. An *entry* is where
outside input arrives: an MCP tool, resource or prompt, an HTTP route (a decorator or a
registrar such as `add_url_rule`), a CLI command (including argparse `set_defaults` and the
functions named in `pyproject.toml` `[project.scripts]`), a Celery task, a Python
`if __name__ == "__main__"` block, a Go or Rust `main`, a Lambda or `module` block Terraform deploys, an AWS Lambda handler, any module-level function taking `(event, context)` (matched by signature, not a decorator or registrar; kind `lambda`), a NestJS `@Get`, an Express-style
`app.get(...)`, an MCP `server.tool(...)` or `registerTool(...)`. A *sink* is a call that
does something an attacker wants done. Both come from closed per-language catalogues
(`xray/surface_catalog.py`): the walks record only names the catalogue lists, and
`xray/symbols_model.py` refuses to load a cache holding any other name, so nothing external
outside the catalogue is stored or shown. Each language's linker (`xray/symbols.py`,
`lang/ts_symbols.py`, `lang/go_symbols.py`, `lang/rust_symbols.py`) hands every call verdict to
`xray/surface_link.py`: an external call the catalogue lists becomes a sink, a handler
passed by name resolves exactly as a call of that shape would, and an inline callback starts
from the calls inside its line span. Categories, most dangerous first: `exec`, `eval`,
`deserialize`, `sql`, `fs`, `secret`, `net`, `db`. `sql.built` is a query assembled at
runtime (an f-string, `+` chain or template literal) from a part not known safe, handed to a
query method; a literal, an UPPER_CASE constant, a `?` placeholder list or a local whose
assignments are all safe does not count. `db:<table>` joins X7c's table uses to the
definition enclosing each line, so a query on an untyped connection still counts. Typed ORM and
DB-client calls are `db` sinks too (`xray/surface_orm.py`): only when the receiver's type is known,
each with a mode (`read` / `write` / `query`), plus one by-pattern tier (`getRepository(..).m()` in a
file that imports `typeorm`, marked `certain: false`).
`xray/surface.py` (pure) walks the call edges forward from each entry, breadth first, so the
path kept to every sink is a shortest one; a hop is one call from the handler (an inline
callback's callees are hop 1), and a path shows its first 6 names, marked when cut. An http
registrar's handler is the argument after its path. Entries are listed with the sinks they reach, then the sinks
no entry reaches; test files are left out; with `files`, only entries in them or reaching
into them. `code_xray` `surface` (`xray/surface_tool.py`) answers locally like `tables`:
`gingugu serve` refuses it and the proxy answers it. It is a lower bound (a call through an
untyped value or a library's interface is not followed, an entry registered in a form the catalogue
does not know is not listed), and a listed path says the code can reach the sink, not that
outside input flows along it. The symbol cache (`xray-symbols-<digest>.json`) now carries
sinks and entries too, and `EXTRACTOR_VERSION` 5 (6 since the routes slice, 7 since the route-coverage slice, 8 since the Terraform adapter, 9 since Python source roots, 10 since Terraform -> Lambda code, 11 since tool-loaded files became entries, 12 since inherited and field calls, constant and table routes and script-dir imports, 22 with the reach, route and unused-label rounds) retires every older parse (29 with `gingugu-xray` 0.2.0). Python, TS/JS,
Go and Rust. No migration, no brain change. A call that leaves the repo is followed into the dependency (`xray/surface_beyond.py`, `xray/beyond/`): the copy the repo has installed (virtualenv, `node_modules`, Go module cache or `vendor/`, Cargo's registry or vendor directory, `.terraform/modules`), else the one sibling checkout that is that project, up to three packages deep, in every language; source only, nothing imported or run. Sinks reached there are marked `beyond`, calls not followed are counted, and `MEMORY_XRAY_BEYOND` (`off`, or `names` to follow without printing another package's name, version or path) switches it. Terraform Lambdas and `module` blocks are entries too.

*Routes, mounts and the hook line.* Each entry carries `method`, `route` and `name`
(`xray/surface_route.py` and a per-language route module; `{prefix}` stands for a prefix set at
runtime). Same-file prefixes (FastAPI `APIRouter`, Flask `Blueprint`, NestJS `@Controller`, gin/echo
`Group`, chi `Route`/`Group`) and cross-file mounts (`xray/surface_mounts.py`: `include_router`,
`register_blueprint`, Django `include`, Express `app.use`, routers passed into functions, NestJS
`setGlobalPrefix`, chi `Mount`, package-level Go routers) are applied, one entry per URL (at most
8). A mount through a value the call graph does not track (a Go struct-field router) is not
followed. `EXTRACTOR_VERSION` is 22 (22: the reach, route and unused-label rounds; 12: class bases, typed fields and member calls in the call graph, Python route constants, route tables and `http.server` handlers, a script's own directory as an import root; 11: `setup.py`, `noxfile.py`, a hatch custom build hook, `<name>.config.<ext>` and `.d.ts` files are entries; 10: Terraform -> Lambda code and `.tftest.hcl` tests). Route coverage: Django `path` routes are rooted and a `re_path` regex is read as a route only when it is one (named groups become `{name}`, anything else regex-shaped is `(route not literal)`); a class-based view (`X.as_view()`) names its class; a DRF `router.register` is the list and the detail route, mounted by `include(router.urls)`; a flask-restx or flask-restful class (`@ns.route` on a class, `api.add_resource`) is one entry per view method per path, with `Namespace(path=)`, `Api(bp)` and `add_namespace` prefixes; router subclasses (`UserAPIRouter(prefix=)`) keep their prefix; a Next.js app-router `route.ts` answers the URL its path spells, once per exported method; a route written without a leading slash (koa-router) is rooted and `new Router()` is a router; Go group closures (`m.Group("/x", func() {...})`) prefix what is registered inside them, an empty path is the group's own prefix, and a handler wrapped in calls is found. A Go call that only shares a verb's name (`slog.Any("error", err)`) is no longer an entry. Not read: DRF `@action` routes, a Django `include([...])` of a nested pattern list, Next.js `pages/api` files and `export { GET }` lists, gitea `Combo(...)` chains, generated grpc-gateway patterns. A Python package rooted under a service directory (`api/`, `backend/`) resolves through an inferred source root: `resolve.infer_roots` takes a directory 1-2 levels deep, outside every package, that directly holds a regular package, and `ModuleIndex.view(file)` resolves a file against its own root first, so `api/core` and `worker/core` each resolve at home (0.56.0). `xray/surface_hook.py` puts the map in the hooks: the read hook
lists a file's entry points and the sinks in it that entries reach, and the edit note diffs the
surface across the edit (a fingerprint-checked rebuild after it against that rebuild with only the edited file's rows from the caches, `surface_reach.as_before`, so drift since the cache cancels) to say
what the edit makes reachable, adds, or sits on. `MEMORY_XRAY_SURFACE=off` silences both. `MEMORY_XRAY_TABLES=off` drops the
`db` sinks only.

**HTTP routes as edges (X7b).** Nothing imports a route, so a frontend's `fetch('/api/users')`
and the handler that answers it never meet in the import graph. `xray/route_join.py` joins the
routes this repo serves (X7d's http entries, mounted to full URLs, test files left out) to the
calls that reach them (X23's route mentions, read through `xray/route_map.py`; a URL route
carries its host in the mention's detail). The join follows a router's rules: a route
believed complete matches only a call of its exact shape; a `{prefix}` partial matches on its
known head and tail and needs at least 2 names; the most specific route wins, then the server
nearest the caller by directory, and a tie is flagged ambiguous; a path inside a URL to another
host never joins; generic routes are skipped; a call never joins a route in its own file. A
catch-all route claims only what no fixed route matches; its edge is `catch_all`, never exact, and
listed in `catch_all_only`. A call is "served nowhere here" when no route answers it though it shares at least 2 leading
names with one and is not a base URL. `code_xray` `routes` (`xray/route_tool.py`, rendered by
`route_show.py`) answers locally like `surface`: `gingugu serve` refuses it and the proxy
answers it. With files it lists the routes each serves with who calls each, and the calls each
makes with what serves each; without, every route by its callers, the calls served nowhere here
first. `xray/route_hook.py` puts the map in the hooks: the read hook adds a `Routes:` line (4
items at most), and the edit note says when an edit adds a call served nowhere here (code
callers only, and only when the map is trustworthy: at least one call from code joined, and joined calls from code at least twice the
unserved ones) or stops serving a route other files still call (3 at most, once per route per
session). `MEMORY_XRAY_ROUTES=off` silences it. Recall depends on which frameworks X7d reads
routes from. No migration, no brain change.

**Drift (X4, slice 1).** `code_xray` `drift` (`xray/drift_tool.py`; `range`, `path`, `limit`
up to 100) says what a change did to the architecture. `A..B` compares merge-base(A, B) with
B; a single ref compares it with the working tree. Each ref is checked before git sees it (no
leading `-`, no whitespace or control character, at most 200 characters), then resolved with
`rev-parse --verify --end-of-options` and peeled to a commit; from there only the commit id
travels. A past commit is read straight from git objects by `scan.read_tree`: one `git ls-tree
-r -z -l` listing, the same refusals and size caps as `read_sources` applied from that listing,
then one `git cat-file --batch` for the files kept, each git call under a timeout - nothing is
checked out. `extract(ref=)` feeds those bytes to the unchanged parsers. Past parses go to a
separate union cache (`<data dir>/hook-sessions/xray-drift-parse-<repo digest>.json`, least
recently used slots evicted past the parse cache's size cap), so the hook's own cache, which
prunes to today's sources, is never touched. `drift_diff` is pure arithmetic over the two
graphs: load-time cycles by Tarjan SCC (lazy and `TYPE_CHECKING` imports excluded, and the
implicit submodule-to-parent-`__init__` edges, which would make every package a cycle), new /
broken / grown cycles, files entering or leaving the top 10 by PageRank, the first edges between
areas (top two path segments), importer growth, and edge and file deltas. Lists are paged by
`limit`; `totals` keeps the full counts. Local only, like `history`: the HTTP server refuses it
and the proxy answers it.

**Variants.** Flavours of one repo (`app-us`, `app-gov`, `app-eu`) drift apart by hand.
`code_xray` `variants` (`xray/variants_tool.py`, pure core `xray/variants.py`; `path`, `files`,
`limit` up to 100) answers locally like `history`: the HTTP server refuses it and the proxy
answers it. Sibling checkouts come from the docs map's discovery; `variants.flavours` keeps those
with the same stem once the last `-segment` is dropped (or one is the other's stem). Per flavour,
both sides are listed with `git ls-files` and each shared path is read through the safe open (no
link, no FIFO, regular files only; over 1 MB it is skipped and counted as `unread`) and scored at
once: common ends trimmed, `difflib` on the differing middle up to about 2000x2000 lines, else the
middle counts as changed. Past a 10 s deadline no more files are read (`partial`). Drift is changed
lines over lines; rows sort by drift, with the files that differ most and those only one side has.
Only names and counts leave the machine. No migration, no brain change.

**Cross-repo links (X23).** A service ecosystem is wired by names, not imports. The
`xray/links/` package reads this checkout and its sibling checkouts (the docs map's
discovery) for two sets of names per file: what the repo *provides* (published package
names, images it builds and pushes, hostnames it serves, routes it defines, IaC-owned
resource names; `provides*.py`) and what it *mentions* (CI checkouts, submodules, git-URL
and package dependencies, image refs, hosts, route literals, resource-shaped literals
(never from `.env*` files, secret-named lines, token prefixes or random-looking values),
`repo@sha path` cites, doc prose; `mentions*.py`, `prose.py`). Nothing is declared in any
repo; tests and fixtures provide nothing. `index.py` caches the facts per checkout by file
size and mtime (`xray-links-<digest>.json`, keyed to a digest of the extractor source;
8000 files per repo, 256 KiB per file; past the time budget a repo keeps its cache and
reports the files it did not read). `join.py` matches a mention in B of a name A provides
into a link B -> A (kind `ci`, `source`, `pin`, `deploy`, `runtime`, `data`, `cite`,
`docs`; certain or flagged) and reports private hosts two or more repos call and none
here serves as `shared`; routes are weak names, certain only beside a host the provider
serves. `ripple.py` follows links backwards up to 3 hops across repos. `tool.py` answers
`code_xray` `links` (20s read budget; `files`: the links into those files through their
importers, plus whole-repo links, plus the ripple) and feeds the X-ray brief's `Other
repos leaning on these files` / `Ripple across repos` (3s budget, never costs the brief;
data key `links`); `render.py` writes the text. Local like `docs`: `gingugu serve` refuses
it, the proxy answers it on the caller's machine. Switch `MEMORY_XRAY_LINKS` (default
on). No migration, no brain change.

A sibling repo named outright is a mention too (`mentions_repos.py`): a bare repo-shaped
name (a hyphen is required; an underscore name only in docs), `owner/name`, or a GitHub URL
(a `releases/download/<tag>/` asset is a `pin` on that tag; a line with an ArgoCD `repoURL`
is a `deploy`). The `repo-name` fact joins only when it names a checkout read here and
becomes a whole-repo link of the file's kind (`docs` in a doc, `ci` in a CI file, else
`mention`) flagged `named`; it gives way to any stronger link from the same file, and a file
yields one per target repo. Prose citations read through markdown emphasis, and double-backtick
code spans in comments and docstrings count as literals. `index.py` reads siblings on 8
threads, checks each directory on a file's way once (`lstat`) and `cache.py` validates rows
with plain type checks; `join_index.py` buckets globbed resource names by a 3-character
literal end. The `links` action's 20s budget makes a first answer on a machine with dozens
of checkouts partial; the cache fills on later reads.

*Hooks.* Every links read leaves each checkout it read an owner-only summary,
`xray-links-in-<digest>.json` (`inbound.py`): links into that repo by target file (8 per
file) plus up to 20 whole-repo links. The hooks only read that summary, never scan siblings.
The read hook's map on arrival adds `Other repos lean on this one: N links from K
checkouts here (...)`, refreshing a summary older than 10 minutes on a 1s read budget (past
it, siblings come from their cache); a file's first read adds `Other repos lean on it:
<repo> <file>:<line> (<kind>), ...` (3 shown). The edit note names them once per file per
session for any file type, config and IaC included (header `GINGUGU X-RAY after edit:` when
it is the only line). `MEMORY_XRAY_LINKS=off` silences every line.

The snapshot is the checkout at `path` (default: the working directory),
fingerprinted on every call and re-extracted when its content changed
(`freshness: current`); a `fingerprint` names one exactly (`exact`); with
neither, the namespace's latest (`unknown`). Extraction runs on the client -
the local stdio server, or the proxy (`proxy_xray`), which asks the brain by
fingerprint and ingests on a miss. Under `gingugu serve` a path is refused.
Answers are import-based estimates and carry a `caveat`.

The `PreToolUse` hook runs the same blast radius on a blind edit of an
imported source file (see `memory_tripwire` below for the hook); it builds its
own graph locally and does not call this tool. That local build reuses a per-file
parse cache, so after an edit only the changed files are parsed again; the
`code_xray` tool path does not use the cache.

### `memory_tripwire`
Bind a memory to a tool call so it is put in front of the agent at the moment
it acts, not only at session start. For the memories that must not be missed.

**Parameters:**
- `action` (required) — `add`, `list`, `remove`, or `test`
- `memory_id` — the memory to guard (`add`; optional filter for `list`)
- `tool` — regex FULL-matched against the tool name (`add`, `test`); `Bash`
  does not catch `BashOutput`
- `pattern` — regex SEARCHED in the call's input (`add`)
- `tripwire_id` — the row to delete (`remove`)
- `input` — the tool input as a JSON object (`test`)
- `namespace` — comma-separated scope for `list` and `test` (`test` defaults
  to the active namespace plus `crow`)

`test` is a dry run of the real matching: it never denies and never logs. Use it
to check a pattern before relying on it. Errors are structured, never raised.

At run time the `PreToolUse` hook denies the first matching call per session
per memory, with the memory's title and summary as the reason and "re-issue
unchanged to pass"; the re-issued call passes. After a compaction it can deny once
more, since the memory's text is gone. `mcp__gingugu__*` tools never
trip, so a bad tripwire can always be repaired. Inside a subagent the same hook
runs the minion fence first, which does deny the write tools of the inherited
`mcp__gingugu__*` server (see warm minions). `MEMORY_TRIPWIRES=off` disables
memory tripwires only; the X-ray edit check has its own switch,
`MEMORY_XRAY_TRIPWIRE` (default on; it also gates the X-ray of a Bash command's writes, the note after an edit and the test ledger), the X-ray map on arrival (the `PostToolUse` hook, `gingugu hook read`) has
`MEMORY_XRAY_MAP` (default on), the brief on the board has `MEMORY_XRAY_BOARD` (default on), the minion fence has
`MEMORY_MINION_FENCE`, and the checkout guard has `MEMORY_CHECKOUT_GUARD`.

**The checkout guard** runs in the same `PreToolUse` hook, right after the
minion fence. Several sessions often share one repo's primary checkout, and a
branch switch there carries every other session's uncommitted edits onto the
new branch. So a Bash call whose git command would move or empty the primary
checkout (`switch`, `checkout` unless paths follow `--`, `rebase` other than `--abort`/`--quit`,
`reset --hard`/`--merge`/`--keep`, `stash` other than `list`/`show`) is denied
every time, with a pointer to a worktree. Primary means `git rev-parse
--git-dir` equals `--git-common-dir`; a linked worktree is never guarded. A
`cd` earlier in the command and `git -C` decide which checkout that is. A
`GINGUGU_PRIMARY_OK=1` prefix lets one command through.

**Destructive calls need a confirmation, and a big one needs the person.** A hard
`memory_forget`, a cascading `memory_namespaces` delete, `memory_consolidate` with
`keep_originals=False`, a `memory_import` with `on_conflict="replace"` that
would overwrite existing ids, and `credential_delete` each take a `confirm`
argument. `confirm=true` is the confirmation for an ordinary delete: the agent
asks the user in chat and passes it, so no terminal or dialog is needed.
`confirm=false` refuses. Omitted, the call falls back to a confirmation dialog
through the client (MCP elicitation) where the client can show one, and goes
ahead only on accept with the box ticked; the dialog's answer is a hidden
parameter absent from the tool's input schema. A client that cannot show a
dialog gets a structured `ok: false` telling the agent to ask the user and call
again with `confirm=true`. Claude Code's VS Code extension declares elicitation
but answers every one "decline" without showing a dialog, so a stdio server
treats it as unable to ask (`CLAUDE_CODE_ENTRYPOINT=claude-vscode`; the variable
is ignored over HTTP, where it says nothing about the remote client). In remote
mode the proxy strips `elicitation` from the `initialize` it forwards to the
brain and replays to the local vault, so both answer the same way.

**The big-delete gate.** `confirm=true` alone is the model's say-so, so a big
delete also needs the person: a namespace delete, `credential_delete`, a
consolidation or replace-import over 10 memories, and the hard deletes past 10 in
one session. gingugu's PreToolUse hook (`gingugu hook tool`) answers
`permissionDecision: "ask"`, so Claude Code shows its own permission prompt. That
holds in auto and bypass mode, and becomes a deny where nobody can answer
(`claude -p`). The hook leaves a single-use approval (15 minute TTL) under
`<data dir>/hook-sessions/approvals`, keyed to that exact call. A local stdio
server requires it before acting on `confirm=true` on a big delete (else a dialog
if the client can show one, else a refusal: "is a big delete and needs the user's
own approval"). In remote mode the proxy takes the approval before relaying to
the brain; `credential_delete` goes to the local vault, which checks it itself.
Over HTTP only the owner (full grant) passes on `confirm=true`, since its proxy
took the approval; a scoped token gets a dialog if its client can ask, else the
refusal. Two asymmetries: the hook asks about any namespace `delete` while the
server checks only a non-empty cascade, and for an import the hook counts the
payload's memories while the server counts the ids it would overwrite. Hard
deletes past 10 in a session are gated by the hook alone: no approval is consumed
server-side and the proxy does not screen `memory_forget`.
`MEMORY_CONFIRM_DESTRUCTIVE=off` (also `false`/`0`/`no`, case-insensitive; anything
else keeps confirmations on) is read by the server that executes the tool (in
remote mode the brain for memory tools, the local proxy for the credential vault,
and the proxy again for its own screen) and skips the dialog and the server-side
approval check, for automation. It does not silence the hook's `ask`. The
`gingugu credential delete` CLI remains for deleting by hand.

**Forks.** A fork (`agent_type: "fork"`) inherits the whole conversation, so the
minion fence gives it the main thread's rights.

### `memory_export`
Export memories to a portable JSON payload (backup/transfer). Credentials are
intentionally excluded — their secrets live in the OS keychain.

**Parameters:**
- `namespace` (optional) — scope to one namespace, or export everything
- `include_deprecated` (optional) — include deprecated memories (default true)

### `memory_import`
Import a payload produced by `memory_export`. Namespaces are matched by
*name* (created if missing); tags and relations are restored. Enum values
(`type`, `confidence`, `relation_type`) are validated before any insert.

**Parameters:**
- `data` (required) — the export payload
- `on_conflict` (optional) — `skip` (default) or `replace` for memories
  sharing an id. A `replace` that would overwrite existing ids needs
  `confirm=true` (see **Destructive calls**), and the person's approval past 10
  memories; with `confirm` omitted the dialog names how many.

---

## Credential Vault

A **global, secure credential store** for third-party API secrets (Jira, AWS,
GitHub, Datadog, GitLab, etc.). Credentials are organized as **service bundles**
— each service holds a set of named fields, some secret, some plain.

**Key properties:**
- **Fully isolated** from the memory system — no decay, no FTS indexing, no
  auto-context surfacing. Credentials never appear in `memory_recall`,
  `memory_context`, or `memory_search` results.
- **Global scope** — all credentials are available across every namespace.
- **OS-native secret storage** — secret field values live in the **OS
  keychain** (macOS Keychain, Windows Credential Locker, Linux Secret
  Service — via Python's `keyring` library), not in SQLite. SQLite only
  stores metadata and non-secret field values.
- **Expiry awareness** — optional `expires_at` per service, surfaced in
  `credential_list` and `memory_stats`.

### Credential Tables

#### `credential_services`
```sql
CREATE TABLE credential_services (
    id           TEXT PRIMARY KEY,  -- UUID
    service_name TEXT NOT NULL UNIQUE,  -- e.g., 'jira', 'github', 'aws-prod'
    description  TEXT,
    created_at   TEXT NOT NULL,
    updated_at   TEXT NOT NULL,
    expires_at   TEXT              -- ISO-8601 expiry date (nullable)
);
```

#### `credential_fields`
```sql
CREATE TABLE credential_fields (
    id           TEXT PRIMARY KEY,  -- UUID
    service_id   TEXT NOT NULL REFERENCES credential_services(id) ON DELETE CASCADE,
    field_name   TEXT NOT NULL,     -- e.g., 'api_token', 'base_url', 'username'
    is_secret    INTEGER NOT NULL DEFAULT 1,  -- 1 = value in Keychain, 0 = value in plain_value
    plain_value  TEXT,              -- only populated when is_secret = 0
    created_at   TEXT NOT NULL,
    updated_at   TEXT NOT NULL,
    UNIQUE(service_id, field_name)
);
```

### Secret Storage via Keychain

Secret field values are stored in the OS keychain, **never** in SQLite.

- **Keychain service name:** `gingugu`
- **Keychain account key:** `{service_name}/{field_name}` (e.g., `jira/api_token`)
- **Library:** [`keyring`](https://pypi.org/project/keyring/) — abstracts
  macOS Keychain, Linux Secret Service, and Windows Credential Locker.

```python
import keyring

# Store
keyring.set_password("gingugu", "jira/api_token", "sk-abc123...")

# Retrieve
value = keyring.get_password("gingugu", "jira/api_token")

# Delete
keyring.delete_password("gingugu", "jira/api_token")
```

### Why `is_secret` matters

A Jira bundle might contain `base_url` (not secret), `username` (gray area),
and `api_token` (definitely secret). Storing URLs in Keychain is wasteful and
makes `credential_list` useless — you can't see what services you have without
hitting Keychain. With `is_secret`:

- **`credential_list`** shows service names + non-secret fields (URLs,
  usernames) without touching Keychain.
- **`credential_get`** returns the bundle with secret values **redacted**. To use
  a secret, `into` writes one field to a 0600 file; `reveal` returns values
  inline as a deliberate, visible act.
- **Default: `is_secret=true`** for safety. Fields are assumed secret unless
  explicitly marked otherwise.

### Credential MCP Tools

#### `credential_store`
Create or update a service bundle.

**Parameters:**
- `service_name` (required) — identifier (e.g., `jira`, `aws-prod`, `github`)
- `description` (optional) — human-readable description
- `fields` (required) — JSON object:
  ```json
  {
    "base_url": { "value": "https://myorg.atlassian.net", "is_secret": false },
    "username": { "value": "jdoe@example.com", "is_secret": false },
    "api_token": { "value": "sk-abc123..." }
  }
  ```
  `is_secret` defaults to `true` if omitted.
- `expires_at` (optional) — ISO-8601 date string for credential expiry

**Behavior on update:** if the service already exists, fields are upserted.
Existing fields not in the new payload are untouched. To remove a field, use
`credential_delete` with `field_name`.

#### `credential_get`
Retrieve a service bundle. Secret values never enter the response unless asked
for by name: a tool response lands in the transcript and in any client-side tool
log, where no later discipline can take it back.

**Parameters:**
- `service_name` (required) — which service to retrieve
- `fields` (optional) — comma-separated field names to return (default: all)
- `into` (optional) - absolute path (`~` expanded). Writes exactly one secret
  field, named in `fields`, to that file with mode `0600`: raw value, no
  trailing newline, so `$(cat path)` works. Refused for a relative path, a
  missing parent directory, a directory, a symlink, a non-secret field, a locked
  keychain or an empty keychain entry - every refusal before a byte is written.
  The open uses `O_NOFOLLOW`, and an existing file is truncated and tightened to
  `0600`. **Refused under `gingugu serve`**, where the path would name the
  server's disk: useless to a remote caller, and an arbitrary file write for
  anyone holding the token.
- `reveal` (optional, default `false`) - return secret values inline. **Refused
  under `gingugu serve`**, the owner token included: the error names `gingugu serve`.
  Cannot be
  combined with `into`.

**Returns:** service metadata + the requested fields. A secret field is
`{"is_secret": true, "redacted": true}` by default, which does not read the
keychain at all. With `into`: `service_name`, `field`, `written` (the path),
`bytes` and `mode` - never the value.

#### `credential_list`
List all services with metadata and non-secret field values. **Does not hit
Keychain** — safe and fast for overview.

**Parameters:**
- `check_expiry` (optional, default: `true`) — flag each service as `active`,
  `expiring_soon` (within 14 days), or `expired`

#### `credential_delete`
Remove a service bundle or a specific field. Cleans up Keychain entries.

**Parameters:**
- `service_name` (required) — which service
- `field_name` (optional) — delete a single field instead of the whole service
- `confirm` (optional, default omitted) — `true` is the agent's confirmation,
  `false` refuses outright, omitted asks via a dialog where the client can show
  one. A credential delete is always a big delete (a keychain secret has no export
  and no undo): it also needs the person's approval through the big-delete gate
  (see **Destructive calls**), which the local vault checks itself, also in
  remote mode. `gingugu credential delete NAME [--field F]` remains for deleting
  by hand at a terminal (asks for the service name typed back; see `gingugu
  credential list` to find names; secret values are never printed).

**Local credential exec.** `gingugu credential exec --env VAR=service/field [--env ...] --
CMD [ARGS...]` (`credential_exec.py`, routed from `credential_cli.py`) resolves each field
from this machine's OS keychain and passes the values only to the child's environment, never
argv, stdout, logs or the DB. The command runs as an argv list, never through a shell; stdio
is inherited; a vault value wins over a parent variable. All or nothing: an unknown service
or field, a locked keychain, any backend error (named by type only), a NUL byte in a value, or
no vault yet (no DB is created) exits 125 before the child starts; 127 not found, 126 not
executable, 128+N for a signal, else the child's code; usage errors and a vault turned off exit
2 before the vault is opened. An expired service still resolves, with a stderr warning. No MCP
tool and no HTTP path: it is local only, also in remote mode. Built in place of a network
secrets broker. Caveat: gingugu never prints a value, but anything the command itself prints is seen by whoever reads its output (an agent transcript, for one); the gate there is the agent's shell permission, the same as `credential_get(into=)` followed by reading the file. A value in a process environment is also readable by the same OS user (`ps e`).

### Expiry Behavior

- `credential_list` with `check_expiry=true` computes status per service:
  - **`active`** — no `expires_at` set, or expiry is >14 days away
  - **`expiring_soon`** — expiry within 14 days
  - **`expired`** — past the `expires_at` date
- `memory_stats` includes a **credential health summary**: total count,
  expired count, expiring-soon count, and `machine` - the machine whose vault
  it counts (`machine.name()`, the sanitised short hostname, also the default
  `remote login` token name). The vault is per machine, so at `total: 0` the
  block carries a `note` saying nothing is vaulted on this machine - expected,
  not data loss. Remote mode reports the local vault the same way.
- Expired credentials **still return values** — the system warns, it doesn't
  block. Rotation is the user's responsibility.

---

## Namespace Auto-Detection

MCP stdio doesn't expose the client's workspace path through the protocol.
Resolution order (first hit wins):

1. **Explicit `namespace` parameter** on the tool call
2. **A derived token's home** (`grants.home()`), when the call arrives over HTTP
   on a token from `POST /token/derive`; the proxy sets it from its own resolved namespace
3. **`MEMORY_NAMESPACE` env var** set in the MCP server's `env` block (per-workspace `mcp_config.json`)
4. **`MEMORY_NAMESPACE_PATH` env var** — filesystem path; namespace name derived from `basename`
5. **Fallback to `default`** namespace, with a warning logged

Step 5 applies to **writes** only. The lookup reads resolve differently, since
an unconfigured server has no current project to scope a read to:

- `memory_recall` with no `namespace` on an unconfigured server searches
  **every** namespace (`scope: "all"`), never `default`.
- A scoped lookup - explicit names, or the configured namespace - that finds
  nothing reruns once across every namespace with the same filters, and
  reports `widened_from` (the names it missed in) plus `scope: "all"`. This
  covers `memory_recall` always and `memory_search` only when it has a
  `query`: an empty filter-only sweep is a real "none here" and never widens.
- `memory_context` loads exactly what it is told and never widens.

**Recommended setup:** your MCP client's server entry sets
`MEMORY_NAMESPACE` to the repo name (per-workspace where the client supports
it). See README for an example.

---

## Scoped Tokens

`gingugu serve` accepts three kinds of Bearer token. The **owner token**
(`MEMORY_SERVE_TOKEN`, the persisted `<db-dir>/serve_token`, or a per-machine
owner entry in the token store) has full access. **Derived tokens** are
short-lived, memory-only tokens minted at `POST /token/derive` for the stdio
proxy, carrying a grant and a home namespace: an owner token derives anything; a
scoped token (a crew mate's, marked `crew` in the token file) only its own grant or
narrower, and the server re-checks that parent on every request, so revoking,
rotating or narrowing it ends what it derived. A renewing proxy names the token
it is done with (`replaces`) and the server drops it, so each proxy holds one.
A proxy that ends (stdin EOF or SIGTERM) and an ended `board watch` hand their
token back at `POST /token/release`, which a derived token calls on itself, so a
closed session holds none.
**Scoped tokens** give
one client a slice of the brain:

```bash
gingugu token add laptop-2 --ns gingugu=write,crow=read   # printed once
gingugu token list
gingugu token revoke laptop-2                              # effective on the next request
```

A grant maps namespace names to `read` or `write`; `*` matches any namespace
(`*=read,scratch=write`). Only SHA-256 hashes are stored, in
`<db-dir>/serve_tokens.json` (0600, atomic replace). Every command that changes
the file holds an OS lock on `serve_tokens.json.lock` while it reads, changes and
replaces it, so two commands at once take turns.

The auth middleware attaches the resolved grant to the request, the tool wrapper
binds it for the call, and the store enforces it at its chokepoints (namespace
lookup, search filters, id fetches, memory writes, relation reads/writes,
tripwires, stats) rather than in handlers, so id-only calls, widening, spreading
activation and cross-namespace context buckets cannot step outside it. Anything
outside a grant reads as **not found**, never forbidden. An omitted namespace
means the grant's namespaces; a tool needing one namespace under a grant that
cannot read the server's default errors `namespace is required for this token`.
A granted namespace that does not exist yet is created on first write. An edge
write needs `write` on both endpoints.

Whole-brain tools are closed to scoped tokens: `memory_export`, `memory_import`,
`memory_dream`, every `credential_*` tool, and every `memory_namespaces` action
except `list`. stdio without `MEMORY_GRANT`, CLI commands, background passes
(dream) and the owner token are unfenced; a stdio server started with
`MEMORY_GRANT` is fenced the same way as a scoped token, and the client's hooks
are fenced by the grant its servers publish (see the hooks section).

---

## TLS

`gingugu serve` is secure by default off the box and zero-setup on it. Local
(stdio) mode never touches a certificate, and a loopback bind stays plain http.
On any other bind the server serves https with a self-signed certificate it
generates once in `<db-dir>/tls/` (`MEMORY_SERVE_TLS=auto`, the default), or
the owner's own (`MEMORY_SERVE_TLS_CERT` + `MEMORY_SERVE_TLS_KEY`), or plain
http when told (`MEMORY_SERVE_TLS=off`).

```mermaid
sequenceDiagram
    participant M as Machine (gingugu remote login)
    participant F as Forced command (ssh-mint)
    participant S as gingugu serve
    M->>F: ssh ... cert
    F-->>M: generated cert (PEM, public)
    M->>S: GET /healthz over https, trusting that cert alone
    Note over M: only if it passes: pin at remote-tls/HOST_PORT.pem, URL to https
    M->>F: ssh ... mint NAME
    F-->>M: machine token (keychain, under the https URL)
    M->>S: https, verified against the pin alone
```

The SSH channel the login already trusts is what vouches for the certificate.
Every remote client (the proxy, its token trade, the hooks, `remote status`)
verifies the brain against the pin, and plain http to a pinned brain is
refused (by `remote on` too). Nothing is rotated until the live check passes,
so a stale certificate or one that misses the host costs a retry, never a
machine locked out. A brought certificate is never pinned; give `login` its https URL.

---

## Schema Migrations

Hand-rolled, keyed off `PRAGMA user_version`. No Alembic, no external tooling
— overkill for a single-file DB.

```python
# database.py
MIGRATIONS = [
    # (target_version, sql_or_callable)
    (1, _migration_001_initial_schema),
    (2, _migration_002_add_some_column),
]

def migrate(conn):
    current = conn.execute("PRAGMA user_version").fetchone()[0]
    for target, fn in MIGRATIONS:
        if current < target:
            fn(conn)
            conn.execute(f"PRAGMA user_version = {target}")
            conn.commit()
```

**Rules:**
- Migrations are **additive by default** — adding columns/tables/indexes is fine
- **Destructive migrations** (drop column, change type) require explicit user approval and a pre-migration backup of the DB file to `memories.db.bak-before-vN`
- WAL mode (`PRAGMA journal_mode=WAL`) is enabled on every connection open
- Foreign keys enforced (`PRAGMA foreign_keys=ON`)

---

## Module Structure

Grouped by concern rather than alphabetically. Modules split where they crossed
the 300-line limit keep their sibling beside them, since the split line is
usually the interesting part.

```
src/gingugu/
├── __init__.py             # Package init + version
│
│   # ── Entry points ──────────────────────────────────────────────
├── server.py               # MCP server; stdio / serve / token / remote / promote / crew / init / harness / ui / dream / board watch / embed / xray / hook dispatch, plus the remote-proxy branch of bare `gingugu`
├── serve.py                # gingugu serve: streamable HTTP + Bearer auth + /healthz + POST /token/derive and /token/release + TLS; build_app
├── serve_tls.py            # serve's TLS: auto (https off loopback) / on / off, generated self-signed leaf or your own
├── serve_tokens.py         # Serve tokens: hashed store, scoped + per-machine owner tokens
├── token_lock.py           # One writer at a time for serve_tokens.json: an OS lock on a sibling .lock file
├── serve_derive.py         # POST /token/derive: owner or scoped token -> short-lived derived token (scoped: no wider); POST /token/release: a derived token ends itself
├── serve_hooks.py          # POST /hook/recall|tripwires|trip|warmup|inbox|scars: the brain's side of remote-mode hooks
├── derived_tokens.py       # Derived tokens: in-memory, hashed, TTL-bound; never on disk
├── proxy.py                # Remote mode: stdio <-> streamable-HTTP relay, reconnect, refresh, release on exit
├── proxy_stdio.py          # proxy.serve / serve_stdio: run over real stdio; SIGTERM releases the token, then re-raises
├── proxy_auth.py           # Proxy's /mcp auth: per-request token, renew + retry once on 401
├── proxy_preflight.py      # Remote mode's startup gate: refuse before relaying a byte
├── proxy_derive.py         # Proxy's POST /token/derive call (renewals send replaces: one live token per proxy) and best-effort POST /token/release
├── proxy_session.py        # Proxy building blocks: messages, one live link
├── proxy_vault.py          # Remote mode: the machine's credential vault, screened (reveal refused) and exposed as a server
├── proxy_vault_link.py     # Remote mode: runs that vault behind an in-memory MCP session so it can ask the user
├── xray_host.py            # Gingugu's answers to X-ray's host questions (xray/host.py): state dir, version, namespace, scars, grants
├── proxy_xray.py           # Remote mode: code_xray reads the checkout here, asks the brain by fingerprint
├── xray/                   # (not in this repo: the gingugu-xray package, gingugu_xray/) Codebase X-ray: host (the one door to gingugu), util, scan, extract, model, lang/ (python + resolve on ast; typescript, ts_*, jsonc, golang, go_symbols*, rust, rust_* on tree-sitter; terraform, terraform_parse, terraform_lambda for `.tf`/`.tftest.hcl`), local (client); validate, rank, store (brain); hook_common (shared hook state + graph cache), edit_hook (PreToolUse X-ray), shown (the per-session records a compaction clears), tool_xray (the PreToolUse X-ray decision, kept apart from tool_hook), bash_hook + bash_state (X15: a shell command's dirty-set snapshot and diff; the repos a session touched), read_hook (PostToolUse map on arrival), brief (changed files + combined blast), drift + drift_diff + drift_tool (X4: two commits' graphs from git objects via scan.read_tree, union parse cache, cycle/rank/area/delta math, local only), board_nudge (X20 sender: the first board post of a session from a branch ahead of the default branch, naming no range, is denied once with the exact `xray:` line), board_brief (X20: the brief a board post's `xray: <range>` line asks for, rendered on the receiver), repo_id (X20: a checkout's identity, and the local checkout an `xray: <repo> <range>` line names), resolve_walk + parse_cache (X16: content-only import records, the per-file parse cache), symbols_walk + symbols + symbols_mro + symbols_member + symbols_const + symbols_model (X17: the symbol graph - Python walker, linker and the shared model with its cache form, `merge` joins every adapter's share; client only), the TS/JS, Go and Rust symbol modules in lang/ (ts_symbols_walk, ts_symbols_types, ts_symbols_valid, ts_exports, ts_symbols; go_symbols_walk, go_symbols_valid, go_symbols; symbols_guard contains a linker's failure), edit_symbols (X17: the tripwire's `Edit lands in` lines), callers_tool (X17: `code_xray` `callers`, local only), unused_tool + unused_refs + unused_conventions + unused_ts_bases (`code_xray` `unused`, local only), manifest_roots (import roots declared by nested pyproject.toml), symbols_{call,path,ext,ext_walk,shape} (Python walk records and typed receivers: call chains, pathlib.Path, ORM and DB-client classes), symbols_{refs,flow,stored} (value use), symbols_{dispatch,virtual} (interface dispatch), symbols_origin (where an imported name lives), symbols_query (callers and enclosing), symbols_check (cache shape), sqlconst_walk + symbols_sqlc (SQL in module constants), surface_flow (reach through value use), surface_orm (ORM and DB-client sink catalogue), route_base + route_reject (base URLs and reject handlers that serve nothing), lang/factory_{records,link} (route handlers that are a factory call), lang/{go_dispatch,go_promote,go_testonly,ts_dispatch} (interface dispatch), lang/{go_flow,ts_flow,go_symbols_refs,ts_symbols_refs} (value use), lang/go_symbols_{chain,iface,orm,orm_walk,types,value} and lang/ts_symbols_{binds,fields,impls,orm,orm_walk,returns} (typed chains, fields, interfaces, ORM receivers), lang/go_surface_{closures,recv,sql} and lang/ts_surface_{built,consts,factory} (route and built-SQL walk helpers), summary (`summary=True` on any action), edit_note (the note after an edit), literals (who still reads a key an edit removed: `git grep` text matches, not import edges), ledger + ledger_runs (X11 lean: test predictions vs test-runner failures - pytest, vitest, jest, npm/pnpm/yarn/bun test, go test, gotestsum), scar_query (X3, brain side: an FTS5 phrase match on a file's basename in one project namespace), scars (X3, client side: resolves and ranks those hits against the checkout), history (X4: git log summarized as churn, author counts and co-changed pairs, cached by HEAD), hotspots (X4 hotspots + coupling, X6 blind spots, pure), history_tool (`code_xray` `history` / `blindspots`, local only), variants + variants_tool (`code_xray` `variants`: drift between flavour checkouts, local only), docs_map + docs_text + docs_cites + docs_tool + docs_hook (X22: which docs cite a file, here and in sibling checkouts; `code_xray` `docs`, local only), env_scan + env_py + env_hcl + env_map + env_tool + env_hook (X7a: env vars as edges, env_hcl reading Terraform blocks under any env-named key; `code_xray` `env`, local only), file_facts (the per-file fact cache env_map and table_map share), table_scan + table_map + table_tool + table_hook (X7c: DB tables as edges; `code_xray` `tables`, local only), dep_usage + dep_scan + dep_manifests + dep_imports + dep_locks + dep_render + dep_tool + dep_reach + dep_reach_hand + dep_reach_render + dep_reach_tool + dep_map + dep_facts + dep_hook + dep_manifest_hook (X8a-X8d: third-party packages, their lockfile depth, compromise reach and hook lines; `code_xray` `deps`, local only), surface_catalog + surface_records + surface_link + surface + surface_tool (X7d: the attack-surface map - entry points and the sinks they reach through the call graph; `code_xray` `surface`, local only) with surface_walk_py + surface_lambda_py (AWS Lambda handlers) + surface_const_py + surface_table_py (Python route constants; route tables, `http.server` handlers) and lang/ts_surface_walk + lang/go_surface_walk (the per-language entry and built-SQL walks), surface_route + surface_route_py + surface_class_py + surface_regex_py + lang/ts_surface_route + lang/ts_surface_next + lang/go_surface_route (each entry's method and route), surface_mounts + surface_mount_py + symbols_value + lang/ts_surface_mounts + lang/ts_mount_values + lang/go_surface_mounts + lang/go_symbols_value (routes across files: mount prefix chains), surface_hook (the `Surface:` read-hook lines and the edit note's before/after reach diff), surface_reach (the edit note's before graph), route_join + route_map + route_tool + route_show + route_hook (X7b: HTTP routes as edges - the served routes joined to the calls that reach them; `code_xray` `routes`, the `Routes:` read-hook line and the edit note, local only), links/ (X23: model + provides* + mentions* (incl. mentions_repos: a repo named outright; mentions_tf: git Terraform module sources as pins) + prose read a checkout into provided and mentioned names; index reads checkouts (8 threads) and cache holds the per-checkout facts; join + join_index (provider index and matchers) + ripple turn them into links, `shared` hosts and the cross-repo ripple; render + tool answer `code_xray` `links` and the brief's section, local only; inbound writes and reads the per-repo summaries the read hook and edit note use)
├── xray/cli.py             # (in gingugu-xray) `gingugu xray brief` (--range / --files / --path / --json), `gingugu xray drift` (--range / --path / --limit / --json), `gingugu xray history` (--files / --path / --limit / --json), `gingugu xray blindspots` (--path / --limit / --json), `gingugu xray docs` (--files / --path / --limit / --json), `gingugu xray links` (--files / --path / --limit / --json / --warm), `gingugu xray env` (--files / --path / --limit / --json), `gingugu xray tables` (--files / --path / --limit / --json), `gingugu xray deps` (--files / --package / --path / --limit / --json), `gingugu xray surface` (--files / --path / --limit / --json), `gingugu xray routes` (--files / --path / --limit / --json), `gingugu xray variants` (--files / --path / --limit / --json), `gingugu xray unused` (--files / --path / --limit / --json) and `gingugu xray score` (--json)
├── token_cli.py            # `gingugu token` CLI, incl. the `ssh-mint` forced command
├── remote.py               # `gingugu remote`: local (default) or a remote brain, per machine
├── remote_args.py          # usage text + argparse for `gingugu remote`, mint ssh argv
├── remote_tls.py           # Client TLS: pins, verify_for, downgrade refusal, login's live check, diagnose/speaks_tls
├── credential_cli.py       # `gingugu credential list|delete|exec`: the vault by hand, at a terminal; `exec` routes to credential_exec.py
├── credential_exec.py      # `gingugu credential exec --env VAR=service/field -- CMD`: vault fields into a child's environment only
├── showable.py             # clean(): strips ESC sequences, C0/C1, zero-width and bidi from untrusted text before a terminal shows it
├── confirm.py              # Destructive tools take `confirm`; omitted, a dialog (MCP elicitation) where the client can show one; MEMORY_CONFIRM_DESTRUCTIVE opt-out
├── destructive.py          # The big-delete gate: what counts as big, the hook's single-use approvals, the per-session hard-delete count
├── proxy_gate.py           # Remote mode: takes a big delete's approval at the proxy before the call is relayed to the brain
├── grants.py               # Per-namespace read/write grants plus a home namespace (derived tokens), bound per tool call
├── serve_ui.py             # GET /ui/api/*: the Explorer read API on a brain, owner tokens only
├── webui_remote.py         # gingugu ui in remote mode: forwards /api/* to the brain's /ui/api/* (token in the header only), loopback checks
├── webui.py                # gingugu ui: serves the built Memory Explorer bundle + /api/*, loopback-only, local DB or remote brain per request
├── ui_api/                 # The Explorer's read-only observer API (no access credit, no query_log, no spreading)
│   ├── __init__.py         # dispatch() + known_route allowlist
│   ├── env.py              # UiEnv, ApiError
│   ├── db.py               # open_readonly: mode=ro, never migrates or creates
│   ├── graph.py            # /info, /graph: light nodes, relations, tag edges
│   ├── tag_edges.py        # IDF-weighted shared-tag edges (top-k per node, max_df 200)
│   ├── detail.py           # /memory/<id>: body, tags, relations, claims (a self-closed one shows `closed`), tripwires, access history
│   ├── lens.py             # /search (score breakdown) + /stats (prune=False)
│   └── events.py           # /events: access_log + query_log feed, cursor + replay
├── promote.py              # gingugu promote: local "gold" -> a central brain
├── promotion.py            # the net with reasons, the stamp, and receive: match on source id + contributor, supersede an edit
├── promote_cli.py          # the promote CLI: URL to URL, or --to-crew; --ids picks
├── promote_crew.py         # promote --to-crew: this machine's brain file -> its crew
├── crew.py                 # the crew link (crew.json / MEMORY_CREW_URL), https or loopback only
├── crew_cli.py             # gingugu crew add|remove|list (brain) join|leave|status (mate)
├── config.py               # Config + cross-platform DB path (platformdirs)
│
│   # ── Onboarding (client-side; not part of the server) ──────────
├── bootstrap/
│   ├── __init__.py         # gingugu init: hooks + the /sink-the-ship skill
│   ├── _files.py           # Write primitives; never destroy user bytes without a copy
│   ├── gitignore.py        # init's .gitignore rules, joined to an earlier run's block
│   ├── global_rules.py     # The managed protocol block in ~/.claude/CLAUDE.md
│   ├── repo_rules.py       # ...and in a repo's AGENTS.md (CLAUDE.md only when the global lacks it)
│   ├── harness.py          # gingugu harness: init + guard, logging, minions, .ai/, CLAUDE.md block
│   ├── harness_migrate.py  # harness --migrate: unwire + retire an older per-event hook kit
│   ├── harness_prune.py    # harness --prune: delete only what the manifest proves it moved
│   ├── harness_retired.py  # Kit file names, sha256 manifest, symlink checks
│   ├── harness_settings.py # Harness hooks + deny rules, merged additively; user-level subagent model
│   ├── harness_attribution.py # harness --attribution: commit/PR signature in user settings
│   ├── harness_shipped.py  # Older harness template texts: refresh a stock copy, keep an edited one
│   ├── harness_global.py   # User-level delegation block in ~/.claude/CLAUDE.md + docs/delegation.md
│   ├── harness_user_skills.py # Moves a stale ~/.claude/skills/sink-the-ship aside (it overrides the repo's)
│   ├── harness_claude_md.py # The harness block in a repo's CLAUDE.md
│   ├── settings.py         # Non-destructive .claude/settings.json merge
│   ├── shipped.py          # sha256 of every shipped hook + skill template; a stock old copy is refreshed
│   └── templates/harness/  # Hooks, minions, skill, .ai/ scaffold, CLAUDE.md block
│
│   # ── CLI face (human-facing commands only; machine paths never import it) ──
├── tui/
│   ├── __init__.py         # report() for init/harness, run() wrapper, banner, version line
│   ├── caps.py             # Capability ladder: truecolor/256/16/plain, unicode, width, motion
│   ├── paint.py            # RGB quantized to the terminal; gradients; CGA + amber palette
│   ├── art.py              # Block logo, Win98 keygen window chrome, Unicode/ASCII glyph sets
│   ├── fx.py               # Plasma, copper rasterbars, sine scroller, progress bar (pure f(t))
│   ├── stage.py            # Draws frames in place; any key / Ctrl-C skips; cursor restored
│   ├── keys.py             # Non-blocking keypress (cbreak / msvcrt), terminal always restored
│   ├── keygen.py           # The report: tags, LEVELs, score, achievement, finale, fake serial
│   ├── synth.py            # "C0R3 D3PTH": the original 8-bar chiptune loop, stdlib WAV synth
│   ├── audio.py            # Plays the loop via /usr/bin/afplay or paplay/aplay (absolute PATH only)/winsound; killed on exit
│   ├── signals.py          # SIGTERM/SIGHUP while a show is live: restore the terminal, stop the music, re-deliver
│   └── party.py            # gingugu party: the cracktro on demand
│
│   # ── Storage ───────────────────────────────────────────────────
├── database.py             # The connection alone: WAL, foreign keys, busy timeout
├── migrations/
│   ├── __init__.py         # Ordered registry, LATEST_SCHEMA_VERSION, migrate()
│   ├── schema.py           # Structural migrations: tables, indexes, FTS5 triggers
│   ├── claim_derivation.py # Row migrations + claim backfill
│   ├── runtime.py          # Coordination tables: activity, dream_lock
│   ├── fields.py           # Write-time declared fields: provenance, about; FTS5 rebuild
│   ├── queries.py          # The query log: query_log (migration 015); extra_ids + query_acts (022)
│   ├── tripwires.py        # Tripwire triggers: tripwires (migration 016)
│   ├── board.py            # The agent board: board_posts, board_reads (migration 017; 018 adds author_origin; 020 adds author_agent, recipient_agent; 023 adds claimed_origin, claimed_agent; 024 adds board_seen)
│   └── xray.py             # Codebase X-ray: xray_snapshots, xray_files, xray_edges (019); xray_files.lang/kind (021)
├── models.py               # Data models + MEMORY_COLUMNS, the one column list
├── storage.py              # CRUD for the memories row and its transaction boundary
├── storage_derived.py      # The four satellite tables a memory drags along, plus the query log and query acts
├── query_log.py            # record(): one row per query; best-effort, never pruned
├── query_acts.py           # record(): an act on a memory, tied to the query (MCP or agent session) that surfaced it
├── tags.py                 # tags / memory_tags
├── access.py               # access_log; record (a real hit) vs touch (reactivation)
├── transactions.py         # atomic(): one BEGIN IMMEDIATE across components
├── portability.py          # Namespace export / import; vectors recomputed, never carried
│
│   # ── Retrieval ─────────────────────────────────────────────────
├── search.py               # Hybrid engine: BM25 pool, RRF fusion, composite re-rank
├── phrase_rank.py          # Verbatim-phrase promotion over the top 200 FTS rows
├── semantic_pool.py        # The cosine cohort; fixed constants, not sized by limit
├── search_common.py        # Shared SQL columns + WHERE-fragment builders
├── supersession.py         # Superseded hit -> live head; superseded_clause for SQL buckets
├── search_filters.py       # advanced_search: picks the strategy sort_by asks for
├── search_listing.py       # Ordered retrieval: by column, score, match set, or id
├── embeddings.py           # Vector generation; providers and the encoders themselves
├── vector_scan.py          # cosine_many: one float64 numpy pass over many stored vectors
├── embedding_text.py       # The one embedding_input() recipe every caller shares
├── embedding_sync.py       # Keeps memory_embeddings in step with memories
├── chunking.py             # Pieces: vectors for a memory's tail, past the encoder's window
├── embed_cli.py            # gingugu embed: runs the embedding backfill to completion
├── similarity.py           # Absolute payload-vs-memory similarity for write-time hints
├── decay.py                # Composite scoring, freshness anchor, dormancy, age labels
├── excerpt.py              # Reading inside one memory: offsets + literal matches
├── context.py              # memory_context: pinned tier + quota'd intent buckets
├── context_buckets.py      # Where those buckets' rows come from, one fetcher per intent
├── context_resume.py       # Which memory is a namespace's resume note (resume+start-here, chain head)
│
│   # ── Graph ─────────────────────────────────────────────────────
├── relations.py            # Typed edges + hub-dampened 1-hop traversal
├── relation_repair.py      # Edge repair: retype, reverse, delete
├── consolidation.py        # merge / summarize / deduplicate, inside one transaction
├── duplicate_scan.py       # The read-only suggest half; nothing here writes
│
│   # ── Dream pass (deterministic, offline) ───────────────────────
├── dream/
│   ├── __init__.py         # The pass itself
│   ├── graph.py            # Loads the undirected relation graph once per run
│   ├── centrality.py       # PageRank: a computed answer to "what is core"
│   ├── clusters.py         # Label propagation, deliberately not Louvain
│   └── orphans.py          # Reconnection candidates for memories no edge touches
├── proposals.py            # The pass's queue; owns that table and nothing else
├── bands.py                # Governance bands: proposal classes + bands, derived on read
├── dream_bands_cli.py      # gingugu dream bands [namespace] [--json]
├── dream_cli.py            # gingugu dream [--if-idle]; resolves the brain first
├── dream_remote.py         # fetch(): memory_dream on a remote brain, token released
├── dream_schedule.py       # guarded_run(): the idle gate + the lock
├── dream_lock.py           # Single-instance lock; a row, not a lockfile
├── activity.py             # Heartbeat: when the brain was last USED, not last alive
│
│   # ── Involuntary recall (UserPromptSubmit) + tripwires (PreToolUse) ──
├── recall_gate.py          # Pure half: length floor, affect stripping, GateConfig, DEFAULT_SCORE_BAR; select() is the old gate (bench only)
├── recall_sweep.py         # connect_readonly(), sqlite_uri(); the old gate's cosine sweep + BM25 lexical matches (bench only)
├── project_name.py         # project_name(cwd): the repo root's folder, or a git worktree's main checkout (read from its .git file)
├── compact_hook.py         # gingugu hook compact: after compaction, clears what this session was already shown
├── prompt_hook.py          # gingugu hook prompt: the entry point; board mail on every prompt, then recall; log_prompt() is its one write
├── hook_grant.py           # the client's grant (its servers' publications + MEMORY_GRANT) applied to hook namespaces and warm-up
├── client_grants.py        # each server publishes its grant + ancestor chain; hooks read the ones meeting them
├── claude_trust.py         # whether Claude Code trusts a folder (untrusted-minion warning)
├── recall_pick.py          # pick(): search() top-1 behind the score bar, shared by the local hook and /hook/recall
├── hook_remote.py          # hooks' transport to a remote brain: the keychain token for its URL, None on any failure
├── hook_remote_flows.py    # remote recall / warm-up / scars (X3) / tripwire rules (60s cache) / trip report; _sendable name filter
├── tripwire.py             # Tripwire matching (pure regex) + load_tripwires, the remote-brain seam
├── board.py                # The agent board store: post / thread (inbox re-exported from board_inbox, claim / done from board_tasks)
├── board_common.py         # BROADCAST, MAX_LIMIT, ROUTE_GRACE_SECONDS, ROUTE_IDLE_SECONDS, the post SELECT and row(): shared by board and board_inbox
├── board_inbox.py          # inbox (newest window, or forward from a `since` cursor) / count / unread_count
├── board_tasks.py          # claim (compare-and-set; records the claimer's machine + session) / done / holder / claim_nudge
├── board_events.py         # BoardBus: the subscriptions/listen bus with a synchronous emit
├── board_watch.py          # gingugu board watch: a JSON line per new inbox post (--once / --exec / --all), local polling, delivery cursor
├── board_watch_remote.py   # the remote watch: persona-named session token, subscriptions/listen, 1s-30s reconnect backoff
├── board_watch_emit.py     # the line (labelled as from another agent; carries the X20 brief), the delivery cursor, --exec hardening
├── board_delivery.py       # board post/reply delivery receipt: can the recipient persona's known clients read it
├── board_names.py          # persona names match without case: the spelling the board knows
├── board_hook.py           # board mail for the prompt hook: unread posts, grant-fenced, per-session shown ids, local (plus the crew brain's, with a crew link) or POST /hook/inbox; fields shown bare only as plain words; a task gets its claim call or holder; appends an X20 brief
├── cli_usage.py            # the top-level `gingugu --help` text (USAGE)
├── post_tool_hook.py       # gingugu hook read / hook bash / hook edit: PostToolUse entry point (X-ray map on arrival: repo map + a Read file's neighbourhood; X15: what a shell command's writes reach, plus test-runner outcomes for the test ledger; the note after an edit); informs, never blocks
├── tool_hook.py            # gingugu hook tool: PreToolUse entry point (tripwires, X-ray edit check and board nudge, minion fence, checkout guard); deny once, re-issue passes
├── checkout_guard.py       # Deny, every time, a git command that moves or empties a shared primary checkout; points at a worktree
├── minion_fence.py         # Inside a subagent: deny data-dir access, CLI, inherited-server writes, spawns
├── subagent_hook.py        # gingugu hook subagent: SubagentStart warm-up; stash/take of the spawn prompt
├── subagent_warmup.py      # warmup(): the grant-bound ranking, shared with /hook/warmup
├── capability.py           # Capability pointers: block validation, exists check, the recall lane
│
│   # ── Claims (checkable state assertions) ───────────────────────
├── claims.py               # Extracts repo-qualified PR/MR refs from prose
├── claim_state.py          # What a ref's own clause says became of it
├── claim_qualify.py        # Decides which repo a bare ref names
├── ref_shape.py            # The PR/MR ref shape claims and review hints both build from
├── claim_sync.py           # Write path: persistence, contradiction, resolution
├── claim_closing.py        # When an open claim is closed: by hand, or by what the brain holds
├── claim_queries.py        # Read path: backlog enumeration, shared filter, settled refs
├── claim_rederive.py       # Re-derivation that preserves resolution state
│
│   # ── Stats + misc ──────────────────────────────────────────────
├── stats.py                # Counts, confidence, dormancy, review sweep; global block
├── machine.py              # This machine's name; the vault summary that says whose vault it counts
├── hygiene_stats.py        # Ghost namespaces, duplicate titles
├── graph_stats.py          # Relation-graph health: edges, degree, orphans, spread cap
├── size_stats.py           # The character cost the counts do not show
├── staleness.py            # Advisory review hints for point-in-time memories
├── review_mark.py          # Reviewed-as-history mark: content-bound metadata.review
├── namespaces.py           # Namespace CRUD; a default_repo change re-derives claims
├── credentials.py          # OS-keychain credential vault
├── secret_file.py          # 0600 file write for credential_get(into=…)
├── inbound.py              # Per-message request + session scope (MCP middleware)
├── stale.py                # Middleware: a tool answer says so when a newer gingugu is installed than the process runs
├── agent_session.py        # Which agent session is speaking: hashed CLAUDE_CODE_SESSION_ID, X-Gingugu-Agent-Session, for routing board replies
├── session.py              # Per-session id for access_log's co-access key
│
│   # ── MCP tool handlers (split to honor the 300-line limit) ─────
└── handlers/
    ├── __init__.py         # Handler registry / dispatch table
    ├── memory.py           # memory_store; a stamped store routes to promote.store_promoted
    ├── update.py           # memory_update
    ├── resume_store.py     # memory_store(resume=True): both tags + supersedes; half-tag warning
    ├── promote.py          # memory_promote: pick, net, copy here or push up the crew link
    ├── forget.py           # memory_forget; a hard delete takes `confirm`
    ├── hints.py            # Write-time similar + relation hints; memory_update's follow-ups
    ├── review_update.py    # memory_update(review=) -> the metadata the mark implies
    ├── recall.py           # memory_recall
    ├── context_tool.py     # memory_context: loads, merge, resume field, budget
    ├── context_budget.py   # fit_payload: trims a context payload to max_chars
    ├── capability_view.py  # Stamps capability {run, path, exists} onto reads + the lane entries
    ├── context_merge.py    # Pure merge of per-namespace context loads: pins, then ranked tails; drops a crew copy whose source is loaded
    ├── search.py           # search
    ├── stats.py            # memory_stats (single or multi-namespace)
    ├── scope.py            # Read scope + widen-on-empty for recall / search
    ├── excerpt.py          # excerpt
    ├── relations.py        # relate / unrelate / edges
    ├── relation_ops.py     # Batch parsing for relate and unrelate
    ├── consolidate.py      # consolidate; keep_originals=False takes `confirm`
    ├── dream.py            # dream
    ├── fence.py            # Grant policy: request grant (HTTP token or stdio MEMORY_GRANT) + whole-brain tool refusal
    ├── credentials.py      # credential_store / get / list / delete (delete takes `confirm`; always a big delete)
    ├── tripwires.py        # memory_tripwire: add / list / remove / test
    ├── board.py            # board tool + gingugu://board/inbox/{persona} resource; derives the author
    ├── xray.py             # code_xray tool: snapshot selection, blast, overview, refresh, ingest, brief, callers, history, blindspots, docs, links, env, tables, deps, routes, surface, variants, drift
    ├── admin.py            # namespaces, export, import (cascade delete and overwriting import take `confirm`)
    ├── summaries.py        # Payload shapes: full summary, compact summary, the picker
    ├── choices.py          # Enum argument parsing, shared error wording
    └── helpers.py          # Shared response shaping
```

Dev-only tooling lives at the repo root and never ships in the wheel: `bench/`
(the golden-set retrieval benchmark, plus `bench/v2/`: LLM-graded tracks mined from a frozen brain,
a judge-free unique-phrase probe track, a LongMemEval adapter and `context_payload.py`, which replays real `memory_context` calls and reports payload size and resume delivery), `scripts/` (`release.py`, `fleet.py`, `cli_demo.py` (plays every
CLI effect and the loop), and `live_rig.py`, which runs this checkout's hook doorway, hook and server live in a
throwaway Claude Code project on a scratch brain) and `ui/` (the Memory Explorer source,
whose built bundle is what `webui.py` serves).

---

## Design Principles

1. **Local-first** — no network calls, no cloud, no API keys
2. **Zero-config** — works out of the box with sensible defaults
3. **Fast** — SQLite + FTS5 handles millions of rows on commodity hardware
4. **Portable** — single DB file, easy to backup/move/sync
5. **Extensible** — can bolt on embeddings, vector search, or LLM-powered consolidation later
6. **Trustworthy** — confidence tracking means you know what's solid vs. what's fuzzy
7. **Secure** — credentials stored in OS-native keychain, never in plaintext SQLite

---

## Future Enhancements (v2+)

- **LLM-powered consolidation** — use the AI itself to summarize memory clusters
- **Rules integration** — auto-generate rules files (`.windsurfrules`, `.cursorrules`, `AGENTS.md`) from learned patterns
- **Multi-agent support** — shared memory across different AI tools
