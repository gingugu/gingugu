# X-ray TS/Go round (2026-12-18)

Round 1 (`.ai/plans/xray-fix-round-2026-12-18.md`) fixed the Python held-out repos
(dify zero-reach 1875 -> 224) but left TS/Go nearly blind: Flowise 177/180,
umami 205/216, memos 217/220 entries reach nothing. Base: `feature/xray-fix-round`
@ faefc11 (extractor 15). Specs: `feature/xray-tsgo-specs`.

## Census (zero-reach entries, what the code they DO reach does)

`scratchpad/tsgo_census.py`: for each zero-reach entry, walk its reach and scan the
reached definitions for DB-access shapes (test files skipped).

| repo@sha | zero / entries | dominant shape in reached code |
|---|---|---|
| umami@71b7be5424 | 209/216 | `prisma.client.<model>.<op>` through a repo wrapper: 204 |
| Flowise@9291856d1e | 177/180 | handler unresolved (default-export object member): 129; `this.f.m()`: 47; TypeORM runner/repository chains: 35/36 |
| memos@ffa686698b | 217/220 | 206 reach no DB code at all: every hop is an interface (gateway -> service, Store -> Driver) |
| outline@5d92dc3a40 | 92/285 | 65 no DB shape; `this.scope(...).findOne` on Sequelize models |
| gitea@c74f35064b | 1072/1213 | xorm via `db.GetEngine(ctx)` (an Engine interface no repo type implements): 886; repo-interface fields: 338 |

Routes (after-run): langflow joins 1,582 of 1,792 calls to its 404 catch-all
`/api/{_path:path}`; 1,352 of those are calls to real routes that lost their
prefix (1,111 `/api/v1`, 236 `/api/v2`, 5 `/api`); 230 match nothing. gitea 277
catch-all joins, dify 31.

**Hypothesis killed:** TS `export *` barrels already resolve (umami
`updateTeamUser` has its real callers through `src/queries/prisma/index.ts`).

## Causes, by file

| # | Cause | Where | Red tests |
|---|---|---|---|
| C2 | `this.f.m()` through a typed class property | walk records it as a `chains` "t" (lang/ts_symbols_orm_walk.py:56-57) and the property type (`field_types`, :71-93), but `ts_symbols.py` reads chains against the ORM catalogue only; `this.f = new T()` in a method records no type | tests/test_xray_ts_fields.py (4 red, 1 guard) |
| C3 | a client returned by a call, chained | unit 7 types receivers from annotations/ctors/fields/params only; no RETURNS catalogue; repo object property holding a client; Sequelize `scope()` | tests/test_xray_chained_returns.py (7 red, 1 guard) |
| C4 | interface dispatch | go_symbols.py:15 "an interface method ... stay unresolved"; TS `implements`/abstract and Python ABC/Protocol the same | tests/test_xray_interface_dispatch.py (6 red) |
| C5 | members of a default-exported object literal | `export default { createTool }` + `import x from` + `x.createTool` resolve to nothing (CommonJS `module.exports = {..}` already works) | tests/test_xray_ts_default_export.py (2 red, 2 guards) |
| C6 | a router imported through a package re-export loses its mount prefixes | `symbols_value._imported_name` (symbols_value.py:26-39) stops at the `__init__`; unit 1's `_export` is used for calls only | tests/test_xray_mount_reexport.py (2 red, 1 TS guard) |
| C7 | catch-all joins hide missing routes (round-1 regression) | `join_index._seg_eq` REST branch + `route_join` mark every REST match `exact` and remove the call from `unserved` | tests/test_xray_routes_catchall.py (4 red) |

## Design

- **C2.** Resolve `chains` "t" (`this.f.m()`) and "f" (`x.f.m()`, `x` typed) against
  repo classes: `C.f`'s type from a property declaration, a constructor parameter
  property, or `this.f = new T()` in any method of `C` (a new `types` record on the
  class). Two different types: unresolved. Inherited methods via the existing MRO.
- **C3.** `surface_orm.RETURNS`: external method/property -> returned class
  (`typeorm.DataSource.createQueryRunner` -> `typeorm.QueryRunner`,
  `typeorm.QueryRunner.manager` -> `typeorm.EntityManager`,
  `DataSource/EntityManager.getRepository` -> `typeorm.Repository`,
  `database/sql.DB.BeginTx|Begin` -> `Tx`, `.Conn` -> `Conn`,
  `DB/Tx/Conn.PrepareContext|Prepare` -> `Stmt`, `sqlalchemy.orm.sessionmaker()` ->
  `Session` (also via a module variable), `sqlalchemy.Engine.connect|begin` ->
  `Connection`; Sequelize `scope|unscoped|schema` -> the model itself). A value
  made by such a call, assigned or chained inline, is typed by it; so is a repo
  function's declared return type, and a repo object's property whose value is a
  catalogued client (`export default { client }`). Typed only; unit 7 guards stay.
- **C4.** `Symbols.virtual: dict[Key, int]` (caller -> implementer, kept apart from
  `edges`) and `Symbols.capped: list[(path, caller, method, n)]`. Walk records
  interface declarations (Go method names; TS `interface`/`abstract class` +
  `implements`/`extends` clauses; Python ABC/Protocol bodies). Go matches by method
  set (name, on `T` or `*T`), TS by declared implementation, Python by subclass or
  (Protocol) by defining every method. `MAX_IMPLEMENTERS = 16`. `surface_flow.walk`
  follows virtual edges like refs; `Reach.by_interface`; tool row
  `"by_interface": true` only when true; text ", by interface". Caveat: "an
  interface with no repo implementer (a library's) is not followed". Cost bar: no
  more than +10% link time on gitea (146 repo interfaces, 4,282 methods) and memos
  (98, 3,114); index methods by name so matching is linear.
- **C5.** A default export that is an object literal registers each property as a
  named alias of the module (shorthand, or `{ f: g }` with `g` a def/import in
  scope). Non-name values are not guessed.
- **C6.** `_imported_name` follows the re-export chain through unit 1's `_export`
  (cap 4, cycle-safe, local def wins).
- **C7.** `Edge.catch_all` (REST provider) is never `exact`; a fixed route wins;
  `route_join.catch_all_only(edges)`; the routes tool adds `totals.catch_all_only`,
  a `catch_all_only` list beside `unserved`, "only via catch-all" in the text, and
  `"catch_all": true` on such edge rows. R3 (bench) reports the count.
- **EXTRACTOR_VERSION.** Every unit that changes walk records bumps it by one and
  moves the two pins in tests/test_xray_symbols_wiring.py (the only test edit allowed).

## Targets (after-run vs faefc11, test files skipped)

| repo | zero-reach now | target | from |
|---|---|---|---|
| umami | 205 | <= 20 | C3 Prisma wrapper (204) |
| Flowise | 177 | <= 40; unresolved handlers <= 10 | C5 (129) + C2 (47) + C3 TypeORM (71) |
| memos | 217 | <= 80 | C4 (gateway + Store/Driver hops) |
| outline | 92 | <= 70 | C3 Sequelize scope; Bull `schedule()` stays (no queue sink) |
| gitea | 785 | <= 680 | C4 repo-interface fields (338); xorm Engine (886) stays deferred |
| langflow routes | 1,582 catch-all joins | catch_all_only <= 250, >= 1,300 of those calls join a fixed route | C6 + C7 |

Precision: blind sample with the new classes `by_interface`, `orm_first`,
`catch_all_edge` (bench/xray/heldout_sample.py), same bar (>= 15 decided, >= 0.90,
Wilson LB >= 0.70, no class -0.05). Timing: no action > 20% slower per repo, on a
quiet machine.

## Units (Sonnet minions, zero test edits)

Parallel now: **T1** (C6 mount re-exports, Python) | **T2** (C7 catch-all) | **T3**
(C5 TS default-export objects) | **T5-go** (C3 Go returns) | **T5-py** (C3 Python
sessionmaker/connect).
Then: **T4** (C2 TS fields; after T3, same `ts_symbols.py`) -> **T5-ts** (C3 TS
returns, Prisma wrapper, Sequelize scope; needs T4's field types).
Then: **T6** (C4 CHA, all three languages + surface label; after T4 so TS receivers
are typed). Last: **T7** docs/caveats (go_symbols/ts_symbols docstrings, surface
caveat, `.ai/`), held-out after-run, blind sample.

## T8 (2026-12-18, after the round-2 after-run): declared package roots

**Miss:** langflow catch_all_only stayed 1,582 after C6 (T1). T2 is fine: the routes
tool lists all 1,582 as "only via catch-all", every row `catch_all: true`, none
`exact`. The mount records are right too. The break is one layer down: imports.
langflow's real package is `src/backend/base/langflow/` (its own pyproject:
`packages = ["langflow"]`); a shim `src/backend/langflow/` (only `version/`) is the
root pyproject's. `infer_roots` takes roots 1-2 levels deep only (resolve.py:41), so
it found `src/backend/` and never `src/backend/base/`: `ModuleIndex` knew
`langflow.version` and nothing else, and every `from langflow.api... import`
(router mounts included) resolved to nothing. The fixture with the real layout
reproduces langflow's output exactly (`GET /users/whoami`).

**Reach:** in the held-out corpus, declared roots invisible today (depth >= 3, or a
`src/` layout under a nested pyproject): langflow 38 (1,768 .py files: base, ~30
bundles, lfx), dify 40 provider plugins (109 files).

**Design:** `resolve.manifest_roots(manifests, paths)`: for each nested
`pyproject.toml` dir `D` not inside a package: `D/` if it holds a regular package,
`D/src/` if that does, plus build-config dirs (hatch `packages` entries' parents,
setuptools `packages.find.where` / `package-dir[""]`, poetry `packages[].from`;
`tomllib`, malformed -> `skipped`). The Python adapter passes them to
`ModuleIndex(paths, extra_roots=...)` after the inferred roots (order unchanged
for existing repos). **Cost:** `ModuleIndex.view` builds one full index per root
(roots x paths each); at ~40 roots that is ~roots^2 x paths. Build each root's
name map once and make a view an ordered chain over them. Bar: extract on
langflow and dify no more than +10% wall time; a test pins one `_name` pass per
(root, path), not per view.

**Tests:** tests/test_xray_manifest_roots.py (3 red, 1 guard). **Target:** langflow
catch_all_only <= 250 with >= 1,300 of the 1,582 joining fixed routes; no other
repo's served-route count drops.
