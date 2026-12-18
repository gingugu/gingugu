# X-ray fix round, 2026-12-18 - design, red tests, units, held-out validation

Source: the 2026-12-18 retest of X-ray on gingugu (main `a01e4e0`, 0.65.0) found four
open classes. Root-causing them found seven mechanisms (A-G). Every one has a
failing test on this branch; nothing here is implemented yet.

## Root causes

| | Mechanism | Where | Symptom on gingugu |
|---|---|---|---|
| A | A factory entry starts at the factory; its work is in the closure it returns, and nothing links them | `symbols_walk.walk` records calls only (symbols_walk.py:151-238) | `/token/derive`, `/token/release`, `/hook/*` reach 0 |
| B | A def used as a value (callback, dict/list element, returned) makes no edge | same | `GET /ui/api/{rest:path}` (`run_sync(dispatch, ...)`) reaches 0; `ui/api.py` main reaches 0 (`ThreadingHTTPServer(addr, Handler)`) |
| C | A call to a parameter never binds to what call sites pass | `symbols._Linker._call` form "n" (symbols.py:116-133) | `_endpoint.handle` calls `run(...)`; the six `hook_routes` sites pass `_run_*` |
| D | Re-exports are not followed | `symbols_mro.Hierarchy.member` (symbols_mro.py:70-71), `symbols._Linker._bound` (symbols.py:80-84) | `board.inbox(...)` (re-exported at board.py:226) dropped; the board MCP resource reaches 0 |
| E | `unused` decides "tests only" before anything else; "maybe external" is a name rule | `unused_tool._label` (unused_tool.py:140-149) | `BoardBus.subscribe` "tests only", though `MCPServer(subscriptions=bus)` (server.py:93) calls it |
| F | Every parameter form is `*`, one segment | `links/model.py:149-199`, `route_join._Index` / `join_index._seg_eq` | `/ui/api/memory/<id>` "served nowhere" under `GET /ui/api/{rest:path}` |
| G | An expected path in a test assertion is read as a call | `links/mentions_net.scan_net` (every literal) | tests/test_webui_modes.py:232 |

Also measured on the fixture: **TS** `app.get('/a', asyncHandler(runA))` and
`app.get('/x', makeX(s))` make **no entry at all** (`ts_surface_walk._handlers` takes no
call argument), and **Go** `http.HandleFunc("/x", derive("s"))` makes none either
(`go_surface_walk._wrapped` finds no handler-shaped first argument).

True zeros, not bugs: `webui.Handler.do_OPTIONS`, `.claude/hooks/session_start.py`.

Seen on the held-out corpus but out of scope here: ORM work (SQLModel/SQLAlchemy
`session.add/exec`, Django `objects`) is no sink, so the FastAPI template's routes reach
nothing (28 of 29 entries). That is a catalogue gap, recorded for a later round.

Doc drift found by X-ray: `.ai/memory.md` lines 61 and 74 say `serve` re-checks against
`TokenStore.grant_named`; `serve.py:_parent_still_covers` uses `TokenStore.scoped()`
(since `c211df8`). Fix the doc in the docs unit; the code is right.

## Design

### Records (walks; `EXTRACTOR_VERSION` 12 -> 13)

Python (`symbols_walk`), TS (`ts_symbols_walk`), Go (`go_symbols_walk`) each add:

- `refs`: `[scope, form, x, y, line, ctx, site, pos, kw]` - a name (form `n`), `x.y` on a
  bare name (`a`) or `self.y`/`this.y` (`s`, `x` the class) in a value position, never
  as a call's callee. `ctx`: `arg` (an argument, or inside a dict/object/list/tuple/set
  literal that is one), `elem` (in such a literal elsewhere), `ret` (a return value, or
  an arrow body), `assign` (right side of an assignment or annotated assignment).
  `site`: index into this file's `calls` of the call it is an argument of, else -1;
  `pos`: positional index (-1 for a keyword); `kw`: keyword name or "". Capped per file
  (`MAX_REFS`, 5,000); past it, refs are dropped and `other` counts them.
- `params`: `[qual, [names...]]` - positional parameters in order (Python: posonly,
  args, then kwonly; `self`/`cls` included), so the linker can map a site's `pos`/`kw`.
- TS and Go only, `factories`: `[scope, label, form, x, y, line, method, route, recv]` -
  a route registration whose handler argument is a call with nothing handler-shaped
  inside (see TS/Go below). The existing `entries` record is unchanged.

Validators (`symbols_walk.valid`, `ts_symbols_valid`, `go_symbols_valid`) accept the new
keys with the same rigour as `calls`; a cache from version 12 is rebuilt.

### Linker (`symbols.link`, `ts_symbols.link`, `go_symbols.link`) and `Symbols`

`symbols_model.Symbols` gains, all carried by `to_json`/`from_json`/`merge`:

- `refs: dict[Key, int]` - value-use edges, scope -> the def a ref resolves to (resolved
  like a call of the same form; a variable typed to a class resolves to that class).
  Non-defs and externals make none.
- `flows: dict[(fn_path, fn_qual, param), list[(site_path, site_qual, site_line, val_path, val_qual)]]`
  - at a call site of `fn`, a ref that resolves to a repo def is bound to `param`.
- `pcalls: dict[(fn_path, fn_qual, param), list[(path, qual)]]` - the defs (`fn` or nested
  in it, lambdas included as their enclosing def) that call `param` (a call form `n`
  whose `x` is a parameter of an enclosing def, nearest first, not shadowed by a local).
- `escapes: dict[(path, class_qual), (site_path, site_line)]` - a class whose value, an
  instance of it (a typed variable, a constructor call), or a literal containing one, is
  an argument of an **external** call; the first such site.
- Class escape edges in `refs`: an escaping class -> every method it defines (the
  library instantiates it and calls them).
- **D, re-exports**: in `_bound` (from-import) and `Hierarchy.member` (module attr),
  when `attr` is not a def of module `M`, follow `M`'s from-import of `attr` (aliases
  too) to its definition, at most `MAX_REEXPORT` = 4 modules, cycle-safe; a local def
  wins; `import *` is not followed; `import X` in `M` makes `M.X` the module.
- TS/Go **factories**: promoted to an `Entry` (handler = the factory) only when `x`/`y`
  resolves to a repo def; dropped otherwise. When `_wrapped` (Go) / the new TS unwrap
  finds a handler inside wrappers, the outermost wrapper that resolves to a repo def is
  added to the entry's `nodes`.

`edges` stay calls only. `callers` (symbols.callers) adds context-free flow callers: for
every `flows` value `V` bound to `(fn, p)`, each def in `pcalls[(fn, p)]` is a direct
caller of `V`. `unused`'s live callers count `refs` sources too.

### Reach (`surface.reach`)

One level of context, the walk state being `(node, ctx)`:

- entry seeding: an entry whose start node is a def `F` with `flows` at a site in
  `(entry.path, entry.line)` starts at `(F, that site)`; otherwise `(node, None)`;
- a call edge `n -> F`: `ctx = n` (every site in `n` calling `F`);
- a refs edge `n -> V`: `V` nested in the current context's def keeps `ctx`; any other
  keeps none (`None`);
- at a node in `pcalls[(F, p)]` whose context is a site or caller of `F`: the values bound
  there; with `ctx` None: every value bound to `(F, p)` anywhere (the union).

`Reach` gains `by_value: bool = False`, true when the path used a refs edge or a
binding. Tool rows carry `"by_value": True` only when true; text adds `", by value"`
after the hop count. Caveat adds: "A path marked 'by value' goes through a function or
class used as a value - a callback, a returned closure, a bound parameter, a class a
library instantiates: it can run, not that it must."

### `unused` (E)

`_label`: `maybe external` with `escapes_at` when the row is a public method of a class
in `Symbols.escapes` (public: Python no leading `_`; Go exported; TS not `#x`/`private`)
- before the tests-only check. Then the old order. The name-only fallback stays (pinned
in tests/test_xray_unused.py). Caveat: "'maybe external' ... or a class handed to a
library (escapes_at says where)".

**Open question for the main thread:** the name-only fallback (a public method with no
reference at all is "maybe external") is what makes linkding report 116 maybe-external
rows. With escape evidence, it could become "dead" unless the class escapes or has a
foreign base. That reverses a pinned decision; decide on held-out precision of the
`maybe_external` class.

### Routes (F, G)

- `links.model.REST = "**"`: a last-segment rest parameter (`{x:path}`, `<path:x>`, `*`,
  `*name`, `{*name}`, `(.*)`, `:x*`, `:x(.*)`, `{x...}`, `[...x]`, `[[...x]]`); elsewhere
  `*`. Matches zero or more segments; not a name for `concrete`; `/**` is generic.
- `join_index._seg_eq` and `route_join._Index`/`_matches`: complete routes ending in REST
  indexed by their fixed prefix; candidates ranked after every fixed-length match
  (`_names` counts REST as less specific). Partial routes ending in REST match the tail's
  fixed part after the head, then anything. A call's `**` is read as `*`.
- Go ServeMux subtree: in `go_surface_route.entry_route`, for package-level
  `http.Handle`/`http.HandleFunc` and receivers assigned from `http.NewServeMux()`, a
  pattern ending in `/` (not `/` itself) becomes `<pattern>{rest...}`.
- G: `mentions_net` skips a route literal in a test file (`lang.is_test`/`model.is_test`)
  when it is an operand of `==`, `!=`, `in` (possibly inside `[`/`(`, f/b/r prefixed) or
  the expected argument of `assertEqual`/`toEqual`/`toBe`/`toStrictEqual`. Needs
  `literals()` to report each literal's start offset (a new `literal_spans`, keeping
  `literals` as is).

## Red tests (this branch)

| File | Tests | Covers |
|---|---|---|
| tests/test_xray_value_flow_py.py | 11 (9 red, 2 guards) | A, B, C, class value, by_value, version |
| tests/test_xray_reexport.py | 7 (4 red, 3 guards) | D |
| tests/test_xray_unused_escape.py | 5 (4 red, 1 guard) | E, Python/TS/Go |
| tests/test_xray_value_flow_ts_go.py | 5 red | A/B/C + factories + wrappers, TS and Go |
| tests/test_xray_routes_rest.py | 9 (7 red, 2 guards) | F, Go subtree, G |
| bench/xray checks V1-V5, U5, R3 | 7 red (21 old pass) | the same on gingugu itself |

A guard passes today and must still pass after: it pins what the fix must not do
(invent reach, link non-defs, follow `import *`, count comparisons outside tests...).

## Implementation units (Sonnet minions, worktrees, zero test edits)

1. **U1 re-exports (D)** - symbols.py, symbols_mro.py. Tests: test_xray_reexport.py.
   Independent; start now.
2. **U2 routes (F, G)** - links/model.py, links/join_index.py, route_join.py,
   lang/go_surface_route.py, links/mentions_net.py. Tests: test_xray_routes_rest.py,
   check R3. Independent; start now.
3. **U3 Python records + linker (A/B/C core)** - symbols_walk.py (+ a new
   `symbols_refs.py` if over 300 lines), symbols.py linker, symbols_model.py fields and
   JSON, extract.EXTRACTOR_VERSION. Tests: test_xray_value_flow_py.py callers/edges
   parts, test_xray_symbols*.py stay green. After U1 (both edit symbols.py) or rebased
   on it.
4. **U4 reach with context (C) + by_value** - surface.py (+ `surface_flow.py`),
   surface_tool.py rows/text/caveat. Tests: test_xray_value_flow_py.py (all), checks
   V1-V5. After U3.
5. **U5 TS + Go records, factories, unwrap, linkers** - ts_symbols_walk.py,
   ts_surface_walk.py, ts_symbols.py, go_symbols_walk.py, go_surface_walk.py,
   go_symbols.py. Tests: test_xray_value_flow_ts_go.py. After U3 (shares the Symbols
   shape), parallel with U4.
6. **U6 unused escape (E)** - linkers' `escapes` (Python in U3's linker file, TS/Go in
   U5's) consumed by unused_tool.py. Tests: test_xray_unused_escape.py, check U5. After
   U3 and U5.
7. **U7 docs + caveats** - .ai/memory.md (grant_named drift + module rows),
   .ai/specs/01-architecture.md, docs/, CHANGELOG, README tool text. Last.

Main thread between units: read every diff (specs pin behaviour, not cost); full suite
(`uv run pytest -n auto`); self-test `python -m bench.xray`; held-out after-run.

## Held-out baseline (main `a01e4e0`, extractor 12)

Summary committed at `bench/xray/runs/heldout-before-a01e4e0.json` (numbers and
`repo@sha` only). Entries reaching no catalogued sink, by repo:

| Repo | Entries | Reach a sink | Zero | unused dead / tests / maybe-ext | Routes served / edges / unserved |
|---|---|---|---|---|---|
| Flowise | 179 | 1 | 178 | 33 / 3 / 46 | 176 / 61 / 109 |
| dify | 1,992 | 117 | 1,875 | **error** | 1,695 / 1,234 / 185 |
| fastapi template | 29 | 1 | 28 | 7 / 1 / 6 | 9 / 11 / 0 |
| gitea | 1,212 | 342 | 870 | 159 / 77 / 78 | 1,134 / 805 / 177 |
| langflow | 699 | 37 | 662 | **error** | 454 / 258 / 0 |
| linkding | 51 | 12 | 39 | 28 / 8 / 116 | 39 / 15 / 0 |
| mealie | 309 | 25 | 284 | 52 / 41 / 86 | 288 / 253 / 9 |
| memos | 218 | 3 | 215 | 27 / 124 / 656 | 8 / 42 / 5 |
| outline | 258 | 20 | 238 | **error** | 249 / 197 / 1 |
| paperless-ngx | 130 | 11 | 119 | 3 / 443 / 186 | 88 / 53 / 0 |
| umami | 216 | 7 | 209 | 36 / 23 / 3 | 216 / 671 / 6 |
| **all** | **5,293** | **576** | **4,717 (89%)** | | |

What the baseline says beyond this round:

- **Most zero-reach on real apps is the sink catalogue, not A-G.** These apps do their
  work through ORMs and DB clients (SQLAlchemy/SQLModel sessions, the Django ORM, Prisma,
  TypeORM, Sequelize, xorm/gorm, `database/sql` methods), none of which is a sink. A-G
  will move these numbers only a little; judge this round on the `by_value`,
  `reach_first` and gingugu checks, and the zero-reach class on its precision (is a
  "reaches nothing" claim true *given the catalogue*), not on its count. An ORM/DB-client
  catalogue is the next round's biggest lever.
- **`unused` fails outright on dify, langflow and outline**: `git grep took over 60s`
  (unused_refs.py: 500 `-w -F` patterns per batch, a timeout fails the whole action;
  outline is only 2.9k files). It needs its own unit.

## Held-out validation

Corpus (shallow clones, read only, scratchpad): full-stack-fastapi-template, mealie,
Flowise, outline, paperless-ngx, umami, langflow, dify, gitea, linkding, memos - none
used to design this round. Shas are in the committed summary.

1. Before: `python -m bench.xray.heldout run --corpus C --state S --out bench/local/heldout-before.json --summary bench/xray/runs/heldout-before-a01e4e0.json` (done; summary committed).
2. After (each unit merged): the same with `-after`; `compare` the two.
3. Blind sample: `python -m bench.xray.heldout_sample sample --runs before.json after.json --per-class 20 --seed 7 --sheet bench/local/sheet.jsonl --key bench/local/key.json`.
   Rows from both runs are pooled and shuffled; no row says which run made it.
4. Verify each row against the source at that sha: `correct`, `wrong`, `unclear`, plus one
   line of why. The verifier is not the implementer (a reviewer agent or a person).
5. Score: `... score --sheet ... --key ... --bar 0 1`. **Pass bar**: every class the
   after-run makes has >= 15 decided rows, precision >= 0.90 and Wilson-95 lower bound
   >= 0.70, and no class drops more than 0.05 below the before-run. Plus: gingugu
   self-test all pass, the full suite green.
6. Classes: `zero_reach` (entry reaches no catalogued sink), `reach_first` (the first path
   shown exists), `dead`, `tests_only`, `maybe_external`, `unserved`, `route_edge`. The
   new `by_value` paths land in `reach_first`; if fewer than 15 are sampled, draw a
   dedicated `by_value` stratum.
