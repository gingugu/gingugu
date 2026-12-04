# gingugu

> A local MCP server that gives AI coding assistants persistent, structured, searchable long-term memory. One SQLite file, no cloud, no telemetry.

---

## What This Repo Does

- Exposes a **Model Context Protocol (MCP)** server — **stdio** by default, or
  **streamable HTTP** via `gingugu serve` (Bearer-token auth: the owner token has full
  access; per-client scoped tokens carry per-namespace read/write grants) for a
  hosted/central instance — that any MCP client (Claude Code, Claude Desktop, Cursor, Windsurf,
  Cline, …) can use as long-term memory.
- Stores memories in a single local **SQLite** database (FTS5 full-text +
  semantic embeddings) at the platform data dir — never inside the repo.
- Organizes memory in **three layers**: a shared `crow` namespace (the user's
  rules, preferences, cross-project lessons), an optional persona namespace
  named by `MEMORY_PERSONA` (an agent's own self), and one project namespace per
  repo. Loaded in that order.
- Models memory as a **graph** — memories link via typed relations, and recall
  uses spreading activation to wake related context.
- **Never forgets**: dormancy is a resting signal, not deletion. Only explicit
  `memory_forget` removes anything.
- Ships a **Memory Explorer** web UI (`ui/`) for browsing the graph and stats,
  backed by a read-only observer API (`ui_api/`) that serves either the local DB
  (`gingugu ui`) or a remote brain (`/ui/api/*` on `gingugu serve`, owner tokens only).
  Views: 3D brain (namespace lobes), virtualized list, detail drawer, Dashboard,
  Timeline, Trust Map; deep links `?view=<tab>&m=<id>`.

**Not** a cloud service. No backend servers, no API keys, no accounts.

---

## Tech Stack

- **Python** `>=3.11`; CI: lint once; tests in parallel (`-n logical`) on ubuntu × 3.11/3.12/3.13, macos × 3.13, windows × 3.11 in two shards (`tests/sharding.py`)
- **MCP** Python SDK 2.x (`mcp>=2.3,<3`, `MCPServer`); **stdio** (default) + **streamable HTTP**
  (`gingugu serve`, via `starlette` + `uvicorn`); **httpx2** (the SDK only takes httpx2
  clients and auth) + **anyio** for the remote-mode proxy and the hooks; **psutil** for
  the hooks to find their client's servers
- **SQLite + FTS5** (WAL mode); semantic embeddings for hybrid retrieval
- **tree-sitter** (`tree-sitter` + the `-javascript`, `-typescript`, `-go` grammar wheels,
  core deps, pinned in `uv.lock`) for Codebase X-ray's non-Python adapters; Python uses `ast`
- **platformdirs** for the cross-platform DB path
- **uv**-managed; `ruff` + `black`; `pytest` + `pytest-asyncio` + `pytest-timeout`
  (suite is offline and bounded — see `.ai/standards/01-code-and-testing.md`)
- **UI:** React + Vite + Tailwind (`ui/`) with `react-force-graph-3d` + `three` (3D brain, bloom), `@tanstack/react-virtual`, `react-markdown` + `remark-gfm`, `recharts`; `vitest` unit tests (`cd ui && npm test`, `npm run typecheck`); Node 22 in CI. Served by `gingugu ui` (`webui.py`, loopback-only, local DB or remote brain per request), built bundle ships in the wheel; `ui/api.py` is a thin dev shim. The public GitHub Pages demo is static JSON from `ui/dump_static.py --db <fictional demo db>`
- Released to **PyPI** via Trusted Publishing (OIDC) on git tag

---

## Module Map (`src/gingugu/`)

| Module | Responsibility |
|---|---|
| `server.py` | MCP server entrypoint; `gingugu` (stdio, or the remote-proxy path when a remote brain is on) / `serve` / `token` / `remote` / `promote` (`promote_cli.main`) / `crew` (`crew_cli.main`, outside `tui`) / `init` / `harness` / `ui` / `dream` / `board watch` / `embed` / `xray` / `party` (alias `iddqd`, the cracktro) / `hook` (`prompt` | `tool` | `subagent` | `read`) dispatch; `--help` prints `tui.banner()` + `USAGE` and `--version` `tui.version_line`; `promote` / `token` / `credential` / `remote` / `embed` run inside `tui.run` (`_show`); the `USAGE` text moved out to `cli_usage.py`; tool registration; `main` publishes the server's grant for the client's hooks before serving, stdio and proxy (`_publish_grant`); `build` makes one `BoardBus`, serves it as `MCPServer(subscriptions=bus)` (it was `subscriptions=False`) and sets `ctx.bus`; must never crash |
| `serve.py` | `gingugu serve`: streamable-HTTP transport + `/healthz`. `BearerAuthMiddleware` resolves the `Authorization` header to a grant - the owner token (`MEMORY_SERVE_TOKEN` or the persisted `serve_token`) is `FULL`, a scoped token resolves through `TokenStore` - and attaches it as `request.state.grant`; no match is a 401. `_identify` also returns the token kind (`request.state.token_kind`: owner, derived, scoped); derived tokens resolve through `DerivedTokens`. `build_app` assembles the app: MCP at `/mcp`, `POST /token/derive`, `POST /token/release`, the hook routes and `GET /ui/api/*` (`serve_ui.py`) when given the server's `ctx` (`server.build` returns `(mcp, ctx)`; `build_server` wraps it), the middleware. `serve()` hands `serve_tls.resolve`'s cert + key to uvicorn and logs what a client needs (`_log_tls`) |
| `serve_tls.py` | TLS for `gingugu serve`: `MEMORY_SERVE_TLS` auto (default) / on / off, anything else raises. auto = plain http on loopback (`is_loopback`), else a self-signed EC P-256 leaf (CA:FALSE, `generate`) at `<db-dir>/tls/serve_{cert,key}.pem`, key via `write_private` (0600), generated once and reused, both regenerated if either is missing. `MEMORY_SERVE_TLS_CERT` + `_KEY` bring your own (both or neither, must exist). `cert_pem` is what the SSH `cert` verb prints: the generated cert only, never a brought one, never generates, ignores the bind host. `fingerprint`: SHA-256 colon hex |
| `serve_derive.py` | `POST /token/release` (`release_endpoint`, no body): a derived token ends itself, 204; owner/scoped 403. `POST /token/derive`: trades an owner token for a derived persona token. Body (all optional): `grant` spec, `home`, `ttl` (default and max 3600), `name`, `replaces` (the token a renewal is done with: dropped before the caps are checked, only if the same presented token derived it - `DerivedTokens` keeps each entry's deriver hash - else ignored; non-string is 400). The derived grant's `origin` is stamped from the calling owner token's name via `grants.origin_name` (never from the body; extra keys are ignored). An owner token may derive anything; a scoped token (a crew mate's) only its own grant or narrower (`Grant.covers`, wider is 403), named `derived:<its name>` whatever the body says, `parent` = its name, no origin, at most `SCOPED_LIVE_MAX` 8 live; a derived token gets 403; names are `[A-Za-z0-9][A-Za-z0-9._-]{0,63}`; a scoped grant must be able to read its `home`; 400 on bad input, 429 at the live-token cap. Reply `{token, expires_in}`, `Cache-Control: no-store` |
| `serve_hooks.py` | Remote-mode hook routes, all `POST`, owner token only (403 otherwise) - except `/hook/inbox`, which a scoped token may call for its own persona only (`_scoped_inbox`: namespaces cut to its grant, no origin): `/hook/recall` `{prompt, session_id, namespaces, suppressed, config?}` -> `{context, ids}` (the brain's embedder, `recall_pick.pick`, a `query_log` row), `/hook/tripwires` `{namespaces}` -> rule dicts, `/hook/trip` -> a `tool='tripwire'` row, `/hook/warmup` `{spec, task_hint, agent_type, namespaces}` -> `{context}`, `/hook/inbox` `{persona, namespaces (names, or null = unfenced), shown}` -> `{posts}` (read-only board mail; `_endpoint(with_origin=True)` takes the reader's origin from the calling owner token's name, never the body), `/hook/scars` `{namespace, basename}` -> `{scars: [...]}` (X3: `xray.scar_query.scars` on the read-only connection; the client resolves and ranks). Each route is a `(parse, run)` pair: validation on the event loop (400, at most 16 names, 1000 ids, per-field length caps), work in `anyio.to_thread`: reads on its own read-only connection, the only writes the `query_log` rows (`log_prompt`, `_log_trip`, short best-effort connections), never `ctx.conn`; 500 on an internal failure. Keeps no session state |
| `derived_tokens.py` | `DerivedTokens`: in-memory map of SHA-256 -> (`Grant`, expiry, deriver hash). `mint(..., by=, replaces=)` drops `replaces` only when `by` (the presented token's hash) derived it; caps are checked as if it were gone, and the drop lands only once the new token is minted. `MAX_TTL`/`DEFAULT_TTL` 3600, `MAX_LIVE` 256 (`OverflowError` past it); tokens with a `parent` (derived by a scoped token) at most `SCOPED_SHARE` (half) together and `per_parent` each, so owners keep headroom. `release(token)` drops one now rather than at its TTL. Lookup compares every entry in constant time. Never on disk, so a server restart drops them all; a scoped parent's revoke or narrowing ends its derived tokens because `serve` re-checks `Grant.parent` against `TokenStore.grant_named` on every request |
| `proxy_stdio.py` | `serve` (re-exported as `proxy.serve`) and `serve_stdio`, split from `proxy.py`: `run` over the SDK's `stdio_server`. Catches SIGTERM (POSIX only), cancels only `run` so it releases its token, then hands the signal to the handler installed before it (`client_grants.release_on_signal`, which withdraws the hook grant and dies of it) or, with none, restores `SIG_DFL` and re-raises: the SDK's stdin reader is a thread blocked on the open pipe that anyio cannot cancel |
| `proxy.py` | Remote mode: a bare `gingugu` relays stdio <-> streamable HTTP to the brain and never opens the local DB. `run`'s `finally` releases the session token (`SessionTokens.release`). `preflight` (in `proxy_preflight.py`, re-exported) refuses to start (malformed, blank or `*=write` `MEMORY_GRANT`, `MEMORY_GRANT` with credentials on, no keychain token, unreachable after a 15s retry budget; warns on plain http to a non-loopback host). `_Session` runs one reader of the client plus a connect loop: refreshes the token at half the TTL, backs off 0.25s -> 5s, replays the client's `initialize` itself (the forwarded `initialize` goes through `confirm.withhold_dialogs`, so a client known to show no dialog is not forwarded as able to elicit). Requests the last link had refused unrun (`_Session.replay`) are re-sent once on the next if under `_REPLAY_MAX_AGE` (10s) old, else errored (the client may have re-sent it itself); a new request waits up to `_HOLD_SECONDS` (5s) for a reconnecting link before it is refused. `credential_*` on `tools/call` is handed to the local vault's own session through `VaultLink.submit` (credentials on; it never awaits the vault's answer, since the person's reply arrives on the same client reader) or refused, never relayed; `read_client` first checks `VaultLink.claims` and routes the client's answer to one of the vault's questions back through `answer`. A request before the client's `initialize` (Claude Code's `server/discover` probe) gets `-32601` locally, never relayed. `serve`/`serve_stdio` live in `proxy_stdio.py` (re-exported here) |
| `proxy_derive.py` | `derive()`, split from `proxy_session.py`: the only place the proxy sends the owner token (the remote-mode hooks also send it, to `/hook/*`); `SessionTokens` passes `replaces=` its current token so a renewal holds one live token, not two; verifies through `remote_tls.verify_for`; 401/403, a corrupt pin, or a certificate failure (named by `remote_tls.explain`) -> `ProxyLost`; 5xx/429/network, or a clock failure (`is_clock`: not yet valid / expired) -> `DeriveTransient`. `release(url, token)`: best-effort `POST /token/release` with the session token, `RELEASE_TIMEOUT` 2s, every error swallowed (an older brain's 404 included) |
| `proxy_session.py` | Building blocks for `proxy.py`: `ProxyLost`/`DeriveTransient`, `Link` (one live connection: tracks in-flight requests, strips the brain's `credential_*` from `tools/list` and appends the local vault's, patches the local vault's summary into `memory_stats` replies, a request answered `-32600` with one of `_SESSION_TERMINATED_TEXT` (the SDK client's 404 stand-in `"Session terminated"`, or a brain's session-404 body - `"Session not found"` and two transport texts, identical in SDK 1.30 and 2.3, relayed verbatim by the 2.x client) - unknown session, the brain never ran it; any other `-32600` is an ordinary error and is relayed moves to `refused` and the link drains the rest of its in-flight replies for up to `_DRAIN_SECONDS` before raising `SessionTerminated`; `fail_pending` errors requests of unknown fate and never replays them), `replay_handshake`, `fatal_in` |
| `proxy_auth.py` | `SessionTokens` (the live session token: reused across reconnects, `renew(stale)` derives once however many requests saw a 401, and only if the token was ever accepted or `_RENEW_GAP` 10s passed - a brain refusing every fresh token cannot drain the live-token cap; `derive`, `renew` and a stale `current` share one lock and each sends `replaces=` the live token, so concurrent renewals derive once; the derive is shielded so a cancel cannot strand a minted token; `release()` hands the token back, shielded and bounded) and `SessionAuth` (httpx2 `Auth` for `/mcp`: token per request, renew + retry once on a 401; a 401 is pre-dispatch, so the retry never writes twice), and `brain_client` (the proxy's `/mcp` httpx2 client, verifying through `remote_tls.verify_for`), and `derive_name` (the name the derived token carries: `MEMORY_PERSONA`, else the home namespace; the brain reads it as the board's author) |
| `proxy_preflight.py` | `ProxyRefused` and `preflight` (remote mode's startup gate), split out of `proxy.py` for size; `proxy` re-exports both. `_await_brain` probes `/healthz` for up to `REACH_BUDGET_S` (15s), backing off 0.5s -> 2s (`MAX_BACKOFF_S`), and starts no probe after the deadline - an MCP client never retries a server that exits at startup. A brain that stays unreachable is refused with `remote_tls.diagnose`'s reason when it has one: for https a 2s probe names a TLS failure, for http a TLS handshake on the same port (`speaks_tls`) says to log in again over https. `_monotonic`/`_sleep` are test seams |
| `proxy_vault.py` | `LocalVault`: the machine's credential vault served by the proxy in remote mode - `handlers/credentials.py` on a private `MCPServer` over the local DB (`transport="stdio"`, so `into` writes locally; registered through `_OnLoop` so each tool runs on the event loop, since SDK 2.x runs a plain `def` tool on a worker thread and the sqlite3 connection is thread-bound); `screen(req_id, params)` refuses `credential_get` `reveal` and non-object `arguments` before the vault sees the call; the `server` property exposes the low-level server that `VaultLink` runs over in-memory streams; `health()` + `patch_stats` give `memory_stats` this machine's credential summary; `open_vault` turns an open failure into `ProxyLost` |
| `proxy_vault_link.py` | `VaultLink`: runs the `LocalVault`'s server behind an in-memory MCP session (`create_client_server_memory_streams`), handshaken with the client's `initialize` (as `proxy.py` forwards it, possibly with elicitation withheld) so the vault sees the client's capabilities and can elicit. `submit` hands a `tools/call` over without awaiting it; the vault's pump forwards replies to the client as they are and renames the vault's own requests `vault-<nonce>:<id>` (a per-process nonce) (brain and vault both number their first request 1); `claims(msg)`/`answer(item)` recognise the client's answer to one of those and restore the vault's id. A dead or not-yet-initialized vault answers with a structured error |
| `showable.py` | `clean(text)`: the one sanitizer for untrusted text shown in a terminal - removes every ESC sequence (CSI, OSC, DCS/SOS/PM/APC, two-byte) and turns C0, DEL, C1, zero-width and bidi characters into spaces. `confirm.shown` and `tui.report` (subject, every result line, the serial's input) use it |
| `confirm.py` | Destructive-tool confirmation. `ask(ctx, message, transport, confirmed=None, gate=None)` is the resolver half (`transport` is the executing server's): the caller's `confirm` argument decides first (`true` -> `BY_CALLER`, no dialog; `false` -> `CALLER_SAID_NO`), and only `None` reaches a dialog: `Elicit(Confirm)`, or a plain marker (`NOT_NEEDED`, `OPTED_OUT`, `CANNOT_ASK`, `FENCED`, `UNAPPROVED`). With `gate` set (a big delete, from `destructive.gate`) `confirm=true` also needs `destructive.take`'s approval on stdio, else a dialog, else `UNAPPROVED`. `refusal(answer, what)` is the body half: None only on accept with `confirm` true, `BY_CALLER` or opted out, else the reason; `CANNOT_ASK` tells the caller to ask the user and call again with `confirm=true` (no terminal hint any more). Decline, cancel (a headless client's answer) and `confirm=false` refuse. `shows_no_dialog()` is true when `CLAUDE_CODE_ENTRYPOINT` is in `_SHOWS_NO_DIALOG` (`claude-vscode`: it declares elicitation but answers every one "decline" unseen), and `can_ask` is then false on stdio (over HTTP the env says nothing about a remote client); `withhold_dialogs` strips `elicitation` from the `initialize` the proxy forwards; an unrecognised answer refuses too (fails closed). `MEMORY_CONFIRM_DESTRUCTIVE` (`off`/`false`/`0`/`no`, case-insensitive; anything else keeps it on) is read straight from the environment by `opted_out`, not `config.py`. Resolvers run before the tool wrapper, so they call `fenced` themselves and are `async` (a plain `def` resolver runs on a worker thread where the sqlite connection is unusable) |
| `destructive.py` | The big-delete gate. `classify(tool, args)` says what a call would destroy when it is big: a namespace delete, `credential_delete`, a `memory_consolidate` (`keep_originals=False`) or `memory_import` (`on_conflict="replace"`) over `THRESHOLD` (10) memories. `hook_check`/`hook_output` are the PreToolUse side (called from `tool_hook._destructive`): they also count hard `memory_forget`s per session (`hook-sessions/hard-deletes-<session>.json`; past 10 is big), answer `permissionDecision: "ask"` so Claude Code's own prompt shows in any permission mode (a deny where nobody can answer), and `approve` a single-use approval for that exact call (`<data dir>/hook-sessions/approvals/<hash>`, `TTL` 15 minutes). `take` consumes it (`unlink` decides who owns it); `gate` builds what a resolver hands `confirm.ask`. Never raises out of the hook |
| `proxy_gate.py` | Remote mode: `screen(msg)`, called from `proxy_session` `Link.forward`, refuses a `tools/call` with `confirm=true` that is a big delete (`destructive.classify`) without the approval (`destructive.take`) before it is relayed, since the brain over HTTP takes `confirm=true` at its word. Skipped for `MEMORY_CONFIRM_DESTRUCTIVE=off` and for a replayed message; never raises. `credential_delete` goes to the local vault, which checks itself |
| `serve_tokens.py` | Serve token store. Scoped tokens (per-namespace grant) and named owner tokens (`add_owner`, one full-access token per machine, `replace=True` rotates). `TokenStore` keeps only SHA-256 hashes in `<db-dir>/serve_tokens.json` (0600, atomic replace); the plaintext is printed once. Re-reads the file when it changes on disk, so a revoke lands on the next request with no restart; an unreadable file resolves to no grant (fails closed); `owner` counts only when literally `true`. Scoped names must match `_NAME_RE` (the board author). `add(..., crew=True)` marks a crew mate's token; `rotate_crew` rotates only such a token (never an owner); `grant_named` reads a scoped token's current grant |
| `token_cli.py` | The `gingugu token add NAME --ns a=write,b=read \| --owner` / `list` / `revoke NAME` / `ssh-mint` CLI. `ssh-mint` is an `authorized_keys` forced command: it accepts only `mint NAME` in `SSH_ORIGINAL_COMMAND` and prints only the rotated machine token, or exactly `cert`, which prints `serve_tls.cert_pem` (nothing when there is none) for any key, bound or not, and rotates nothing. `ssh-mint --name N --crew` (a crew key's forced command) rotates only N's crew token and never mints an owner |
| `credential_cli.py` | The `gingugu credential list` / `delete NAME [--field F]` CLI: this machine's vault by hand (also in remote mode), the by-hand path (a client with no dialog is told to ask the user and call `credential_delete` again with `confirm=true`). `list` never prints a secret value; names print via `confirm.shown` (control/bidi stripped). `delete` refuses a non-TTY stdin (exit 2) before prompting, needs the service name typed back, has no `--yes`; a keychain error is a message (exit 1), not a traceback. Stops accidents and piping, not an agent with a shell |
| `tui/` | The CLI's face, for human-facing commands only (init, harness, remote, credential, token, promote, embed, help, version, party, `scripts/release.py`). `caps.detect` picks truecolor -> 256 -> 16 -> plain (plain on non-TTY, `NO_COLOR`, `TERM=dumb`, `GINGUGU_PLAIN`, Windows without VT; ASCII glyphs on a non-UTF-8 stream or `GINGUGU_ASCII`; no motion under `CI`/`GINGUGU_NO_ANIM`; `GINGUGU_COLORS` forces a level). `report()` plays the keygen window, progress bar, line-by-line reveal and achievement footer for `init`/`harness`; `run(command, fn)` wraps the others with an intro and an exit-code outro and returns `fn`'s code. `stage.Stage` redraws frames in place (cut to width, skipped if taller than the screen), any key or Ctrl-C skips the rest, cursor + keyboard always restored. `synth` renders the original 8-bar loop deterministically (fixed LCG noise) to `<user cache dir>/c0r3-d3pth-<hash>.wav` (`GINGUGU_CACHE_DIR` overrides the dir); `audio.Music` plays it (afplay / paplay / aplay / winsound) in its own session and kills it on `stop()` or `atexit`; on whenever the show animates, muted by `GINGUGU_QUIET`. Hooks, stdio server, proxy, `serve`, `board watch`, `xray`, `dream` never import it (`tests/test_tui_machine_paths.py`) `tui/signals.py`: while a `Stage` or `Music` is live (POSIX, main thread), SIGTERM/SIGHUP restore the terminal, stop the music and re-deliver the signal. Players are `/usr/bin/afplay` on macOS and paplay/aplay found over absolute PATH entries only; the cached WAV is trusted only as a regular, non-symlink file whose RIFF size matches, written via `mkstemp` 0600 + `os.replace`, fingerprinted with `synth.py`'s source |
| `remote.py` | (parsing and the mint ssh argv, `ssh_argv`, in `remote_args.py`) `gingugu remote login/on/off/status`: which brain a machine talks to. Local by default (no setting); machine setting `<user-data-dir>/remote.json` (0600, never in a repo); `MEMORY_REMOTE_URL` overrides per client (`off` = local). `normalize_url` refuses a URL with userinfo (never echoed). `server.main()` consults `remote.active()` and hands a remote target to `proxy.py`. `login` mints the machine token over SSH (`-F /dev/null`, restricted per-machine key `~/.ssh/gingugu_mint`) into the OS keychain (service `gingugu-remote`), after `remote_tls.prepare_login` has settled TLS (cert over SSH, live check, pin written - a failure rotates nothing): the URL becomes https, the token is filed under it, and a machine setting on the same brain over http is upgraded. `active()` and `on` refuse http to a pinned host:port (`remote_tls.refuse_downgrade`). `_reachable` verifies through the pin; `status` adds a `hint:` line from `remote_tls.diagnose` when unreachable. A bad URL or setting raises - never a silent local fallback |
| `remote_tls.py` | The client half of TLS: pins at `<user-data-dir>/remote-tls/<host>_<port>.pem` (0600, atomic; beside `remote.settings_path()`, so the conftest sandbox covers it), `load_pin` (a corrupt pin raises, never reads as none), `verify_for(url)` (https + pin: `create_default_context(cadata=pin)`, the pin alone; else `True`), `refuse_downgrade` (loads the pin whatever the scheme), `https_of`, `fetch_cert` (exit 2 = an older brain without the verb = no TLS), `prepare_login` (cert -> live `probe` with the exact trust -> pin written or a stale one cleared, all before the mint), `tls_failure` / `explain` / `diagnose` (a cert failure named with its fix; for http, `speaks_tls` - an unverified handshake that sends no request and no token - turns a TLS-only port into "log in over https"), `is_clock` (verify codes 9/10: retried, "check the clock"). `parse_cert` lives in `serve_tls` (exactly one PEM CERTIFICATE, nothing around it, re-encoded) |
| `grants.py` | `Grant` (namespace name -> `read` or `write`, `*` matches any), `FULL`, the `bind`/`current` contextvar, `AccessDenied`, and the store-side helpers (`scope_clause`, `readable_memories`, `require_memory_write`). `current()` is None on stdio without `MEMORY_GRANT`, CLI, background passes, and the owner token - those run unfenced; a stdio server started with `MEMORY_GRANT` binds its grant like a scoped token. Out-of-grant reads as not found, never forbidden. `Grant.origin` (derived tokens only, stamped by `/token/derive`; `origin_name` accepts only a plain name `[A-Za-z0-9][A-Za-z0-9._-]{0,63}` and treats `full`, the shared serve token's grant name, as no origin; stdio and scoped tokens have none). `Grant.home` (derived tokens only) is the namespace a call that names none defaults to, via `grants.home()` (a separate contextvar, so a full grant still carries it); `NamespaceManager.resolve_name` and `handlers/scope.read_scope` prefer it over the server's configured namespace. `Grant.derived` marks a token minted at `/token/derive` |
| `handlers/fence.py` | Tool-level half of the fence: `request_grant` reads the grant off the HTTP request the call arrived on, via `inbound.current()` (stdio = the process grant from `stdio_grant(MEMORY_GRANT)`, `FULL` when unset; HTTP with no grant = refused), `refusal` closes whole-brain tools to any scoped grant, HTTP or stdio (`memory_export`, `memory_import`, `memory_dream`, every `credential_*`, every `memory_namespaces` action except `list`). A derived grant is refused every `credential_*` even when full |
| `webui.py` | `gingugu ui`: serves the built Memory Explorer bundle + the `/api/*` read API on one port (prod, no Node), or spawns the Vite dev server (`--dev`); assets ship in the wheel at `gingugu/_ui_dist`. `--host` must be loopback (exit 2 otherwise), every request needs a loopback `Host` (403), no CORS. Each request asks `remote.active()`: local DB via `ui_api.dispatch`, or `webui_remote.forward`. Unknown `/api` routes 404 before any forward; every body is stamped `mode`, `/api/info` also `brain` and `persona` (the viewer's `MEMORY_PERSONA`). The legacy `/api/export` route is removed (404) |
| `webui_remote.py` | `gingugu ui` against a remote brain: forwards `/api/*` to `/ui/api/*` with the keychain owner token in the `Authorization` header only, pinned TLS via `remote_tls.verify_for`, never follows redirects, errors carry exception class names only. Also `is_loopback`, `host_header_is_loopback`, and the lazy `local_embedder` |
| `serve_ui.py` | `GET /ui/api/{rest:path}` on `gingugu serve`: owner tokens only (scoped or derived 403, none 401), runs `ui_api.dispatch` in a worker thread. Wired by `serve.build_app` when given `ctx` |
| `ui_api/` | The Explorer's read API: one `dispatch(path, params, env)` returning `(status, body)` and never raising, plus the `known_route` allowlist. Read-only connection (`db.py` `open_readonly`, `mode=ro`, never migrates or creates); no access credit, no `query_log` row, no spreading activation. `env.py` (`UiEnv`, `ApiError`), `graph.py` (`/info` and `/graph`, both carrying `graph_version` so the client refetches `/graph` only on change: light nodes without bodies, relations, IDF tag edges), `tag_edges.py` (sum of shared-tag IDF `ln(N/df)`, top-k per node union, `max_df` 200, date tags opt-in via `dates=1`), `detail.py` (`/memory/<id>`: body, tags, relations in/out, claims, tripwires, access history), `lens.py` (`/search` via `search.search()` with the score breakdown; `/stats` with `prune=False`), `events.py` (`/events`: `access_log` + `query_log` merged, cursor `after`, replay `from`/`to`; a page never splits a same-timestamp batch) |
| `promote.py` | `gingugu promote`: MCP client that promotes local "gold" to a central brain (filter + provenance + idempotent store) — not part of the server. Its MCP client verifies through `remote_tls.verify_for`, so a pinned brain is reached through its pin. `push` finds what the target holds with `memory_search` by (title, content) - a scoped token may not export and search shows no metadata - and any refusal raises. `is_promotable(m, skip_tags)` |
| `promote_cli.py` | The `gingugu promote` CLI: URL-to-URL (tokens from env), or `--to-crew --source-ns NS [--skip-tag T] [--dry-run]`; `--ids` narrows either form (`promote.picked`); on a remote-brain machine `--to-crew` points at `memory_promote` |
| `promotion.py` | The in-brain half of promotion: `hold_reason` (the locked filter with its reason spoken; scans title, content and `about`), `stamp`, `source_of`, and `receive` - land one promoted memory, matched on `promoted_from.id` + contributor among live copies: `unchanged` / `promoted` / `updated` (new copy `supersedes` the old, old deprecated), inside one `atomic()` |
| `promote_crew.py` | `promote --to-crew`: reads this machine's brain file read-only (`local_candidates`), refuses the persona namespace, holds back the persona's name and `--skip-tag`s, pushes to the crew link into `crew` as the persona |
| `crew.py` | The crew link: `crew.json` beside `remote.json` (or `MEMORY_CREW_URL`, `off` unlinks), https or loopback only; token in the keychain under the brain URL (where `remote` keeps them). `NAMESPACE = "crew"` |
| `crew_cli.py` | `gingugu crew`: brain side `add` (crew token, `crew=write` default, + the authorized_keys line for a `gingugu-mint-crew` wrapper) / `remove` / `list`; mate side `join` (crew SSH key, first run prints it and exits 3; then `remote._login` + `crew.link` + prints the `crew` MCP server and env) / `leave` / `status` |
| `bootstrap/` | `gingugu init`: writes packaged hook/skill/rules templates into a target repo (Claude Code hooks + the `/sink-the-ship` skill at `.claude/skills/sink-the-ship/SKILL.md` + non-destructive settings merge, or a `--client` rules file). Retires a legacy `.claude/commands/sink-the-ship.md` only when it is byte-identical to a shipped template - an edited one is kept and reported - not part of the server |
| `bootstrap/harness.py` | `gingugu harness`: runs `init`, then installs the harness from `bootstrap/templates/harness/` (guard + `log_event` + `pre_compact` hooks, four fenced minions - `repo-scout`, `security-reviewer`, `ai-docs-auditor`, `researcher`, none with Bash - with `{{namespace}}` rendered from the folder name, `/creating-pr`, create-only `.ai/` scaffold, a managed `GINGUGU HARNESS` block in the repo `CLAUDE.md` - left out when the file has no block but already has its own `## AI Knowledge Base Enforcement` section - deny rules). A missing `CLAUDE.md` is created by `init` (`create_rules=True`). Dispatches `--migrate` / `--prune`; `--adopt` goes to init and the delegation block. Also runs the user-level steps (`init_user_subagent_model`, `install_delegation`, and `init_user_attribution` only with `--attribution`), and a plain re-run refreshes stock copies (`harness_shipped`). Refuses the home directory and invalid namespace names. Warns when Claude Code has not trusted the repo (`claude_trust`) |
| `bootstrap/harness_migrate.py` | `gingugu harness --migrate`: unwires the legacy per-event hook kit (name + fingerprint, exact basename - not `settings._matching_commands`' substring), resets gingugu's own hook commands to canonical, retires kit scripts and known `utils/` files to `.claude/hooks/retired/` behind exit-0 stubs, hashed into a manifest. Hooks this run replaces with ours (`harness._HOOKS`) do not hold `utils/` back, so `--dry-run` reports the move the real run makes |
| `bootstrap/harness_prune.py` | `gingugu harness --prune`: deletes unedited, unwired stubs (checks project, local and user settings) and manifest files whose hash still matches; empty dirs only; leaves a manifest-less `retired/` alone. A stub the run removes (or, in `--dry-run`, would remove) no longer protects its original, so the dry run lists what the real run deletes |
| `bootstrap/harness_retired.py` | What `--migrate` puts in `.claude/hooks/retired/` and how `--prune` trusts it: `LEGACY_SCRIPTS` / `KIT_UTILS` names, the sha256 `MANIFEST`, `read_manifest` (drops entries that are not kit files), `no_symlink_between`. Shared by migrate and prune |
| `bootstrap/harness_attribution.py` | `init_user_attribution(text)`: `harness --attribution TEXT` sets `attribution.commit`/`.pr` in the user-level settings (`""` clears), one key merged, `.bak` first, unparseable / non-object left alone, ASCII escapes (gingugu's own readers use the platform encoding); never run without the flag. |
| `bootstrap/harness_settings.py` | Harness settings wiring, merged additively (plus `init_user_subagent_model`: `CLAUDE_CODE_SUBAGENT_MODEL=sonnet` in the user-level settings `env`, a user value kept): `log_event` on every logged event, `HARNESS_DENY` rules, plus the command parsing (`script_tokens`, `project_hook`, `hook_entries`) migrate and prune use to tell a project's own hook script from anything else |
| `bootstrap/harness_shipped.py` | Every older managed harness template TEXT (`templates/harness/_shipped/<rel>.versions/<sha12>.tmpl`) + `HARNESS_PINNED`; `stock_check` renders them forward for this repo (exact, unlike un-rendering) so a plain re-run refreshes an unedited old copy and skips an edited one. Editing a template fails `test_harness_refresh.py` until the old text is saved and the new hash pinned |
| `bootstrap/harness_global.py` | User-level delegation rules: managed `GINGUGU DELEGATION` block in `~/.claude/CLAUDE.md` + `~/.claude/docs/delegation.md`. A hand-written delegation section is left alone unless `--adopt` (span ends before any gingugu marker); rewrites back up the pre-run original |
| `bootstrap/harness_claude_md.py` | The managed harness block in a repo `CLAUDE.md` (`HARNESS_BEGIN`/`END`, re-exported from `harness`) |
| `bootstrap/gitignore.py` | `GITIGNORE_ENTRIES` (re-exported by `bootstrap`) and `ensure_gitignore`: missing rules join the block an earlier `init` wrote, under its header and after our rules there, so a rerun opens no second block and a user's `!negation` under it still wins |
| `bootstrap/global_rules.py` | The merge engine (`merge_block`, `--adopt`, `_apply_protocol`) and the user-level `~/.claude/CLAUDE.md` install (`install_global_rules` returns `(lines, status)`; `GLOBAL_COVERS`). Append-only outside the markers; refreshes only its own block; refuses on an unmanaged protocol unless `--adopt` wraps it in first (heading-title match, not body) |
| `bootstrap/repo_rules.py` | The same block in a repo's own `CLAUDE.md`/`AGENTS.md` (existing files only, except `create=True` - `gingugu harness` - which creates a missing `CLAUDE.md`). With `global_covers` the repo `CLAUDE.md` gets no block (a `harness`-created one is title-only) and loses a stale managed one (`strip_block`, line-anchored markers, `.bak` first; a symlink is skipped) - Claude Code loads both files every request; `AGENTS.md` stays managed |
| `bootstrap/_files.py` | Shared `read_template` / `safe_read` helpers plus the write primitives (`write_file`, `retire_file`, `TEMPLATE_SIGNATURE`), split out so `global_rules` doesn't import the package `__init__` that imports it. The primitives sit together because they carry the one guarantee every install path shares: never destroy the user's bytes without a copy. `write_file` writes nothing over identical bytes (`no change`, even under `--force`) and a dry run over an existing file says `would overwrite` |
| `bootstrap/shipped.py` | `SHIPPED`: sha256 of the `current` and every `previous` shipped version of the 8 `.claude/hooks` templates, plus `previous_versions()`. `init` passes it to `write_file`, which refreshes an existing hook matching a previous version without `--force` (with a `.bak`) and skips anything else. A pinned-hash test (`tests/test_bootstrap_refresh.py`) fails on any template edit until the outgoing hash moves to `previous` |
| `bootstrap/settings.py` | Non-destructive `.claude/settings.json` merge. `declared_flags()` reads a hook's real `add_argument` flags off disk, so the "wired for a different script" warning reflects the installed script rather than our template's flag set |
| `config.py` | Config + cross-platform DB path (platformdirs); transport + credentials-flag settings; `serve_tls` / `serve_tls_cert` / `serve_tls_key` / `serve_tls_san` (`MEMORY_SERVE_TLS*`, read by `serve_tls`; a set-but-blank mode is kept so it is refused); `grant` (raw `MEMORY_GRANT`, set-but-blank kept so the fence can refuse it) |
| `database.py` | The SQLite connection alone: WAL, foreign keys, busy timeout. Opening one runs `migrate()`; it owns no schema |
| `migrations/` | Schema migrations keyed off `PRAGMA user_version`. `__init__` holds the ordered `MIGRATIONS` registry, `LATEST_SCHEMA_VERSION`, the WAL-aware pre-migration backup, and `migrate()` |
| `migrations/schema.py` | Structural migrations (001-004, 008): tables, columns, indexes, FTS5 triggers. Each keeps its DDL beside the function that applies it, so a table's rationale cannot drift from the table |
| `migrations/claim_derivation.py` | Row migrations (005-007, 009, 010) + `_backfill_claims`. Claims are stored rows, so improving the extractor changes nothing already on disk - every fix needs a migration that re-reads prose which never changed. Five exist for that one reason |
| `migrations/runtime.py` | Coordination migrations (012): `activity`, `dream_lock`. Split from `schema.py` on the line between *state about memories* and *state about the processes touching them* - these carry no knowledge, survive no export, and a store that lost them would lose nothing a person put there |
| `migrations/fields.py` | Migration 014: `provenance` and `about`, two write-time declared columns on `memories`. Both start NULL, no backfill - a guessed provenance would be the model-free-but-invented judgment the field exists to rule out. Rebuilds `memories_fts` (and its three sync triggers) in one transaction to index `about` alongside `title`/`content`, then runs FTS5's `rebuild` command. Re-runnable: checks `pragma_table_info` before each `ADD COLUMN` |
| `migrations/queries.py` | Migration 015: `query_log`, the questions asked of the store; migration 022: `query_log.extra_ids` and `query_acts`, what a session then did with the answers. Its own module because it is neither structure, re-derivation, coordination state, nor a declared field - and because `access_log` cannot hold it: that table has one row per *returned memory*, so it never sees the question or a miss |
| `migrations/board.py` | Migrations 017, 018, 020, 023 and 024. 017: `board_posts` (id, namespace_id cascade, parent_id cascade, author, author_session, recipient = persona or `*`, kind message\|task, status open\|claimed\|done, claimed_by, body, timestamps; indexes `idx_board_posts_inbox(namespace_id, recipient, status)`, `idx_board_posts_parent`) and `board_reads` (post_id cascade, reader, read_at; PK `(post_id, reader)`). Own tables so posts stay out of the graph and the ranking; `kind`/`status` validated in Python, not `CHECK`. Never pruned. 018 `_migration_018_author_origin`: `ALTER TABLE board_posts ADD COLUMN author_origin TEXT`, nullable, never backfilled (an old post's machine is unknown, and unknown keeps the old rule). 020 `_migration_020_agent_sessions`: nullable `board_posts.author_agent` (hash of the authoring agent session) and `recipient_agent` (the session a reply is routed to), never backfilled. 023 `_migration_023_claimer`: nullable `board_posts.claimed_origin` and `claimed_agent` (the claimer's machine and hashed agent session), never backfilled, resumable like 020. 024 `_migration_024_board_seen`: `board_seen(agent TEXT PRIMARY KEY, seen_at TEXT NOT NULL)`, the hashed agent session -> when the board last heard from it (a post or an inbox check); `CREATE TABLE IF NOT EXISTS`. Does not touch `memories` or `memories_fts` |
| `migrations/tripwires.py` | Migration 016: `tripwires`, explicit per-memory triggers (tool-name regex + input regex) for the `PreToolUse` hook. Its own table because one memory can guard several calls and a trigger has its own lifecycle; `ON DELETE CASCADE` so a hard-deleted memory takes its tripwires with it. Does not touch `memories` or `memories_fts` |
| `migrations/xray.py` | Migration 019: `xray_snapshots` (namespace cascade, `UNIQUE(namespace_id, fingerprint)`, `graph_digest`, commit, counts, coverage JSON, `last_used_at`; index on `(namespace_id, last_used_at)`), `xray_files` (PK `(snapshot_id, path)`, `is_test`, `is_entry`, `rank`), `xray_edges` (PK `(snapshot_id, src, dst)`, `kind`, `certain`, `implicit`; `(snapshot_id, src)` and `(snapshot_id, dst)` FKs into `xray_files`; index on `(snapshot_id, dst)`). Migration 021: `xray_files.lang` (default `python`) and `kind` (default `file`), resumable. Does not touch `memories` or `memories_fts` |
| `xray/` | Codebase X-ray. Client side (never run by the brain): `scan.py` (git with `core.fsmonitor=false` + `GIT_OPTIONAL_LOCKS=0`, `ls-files --cached --others --exclude-standard` over every adapter's extensions + manifest basename patterns; every file not read is a skip with a reason: symlink, outside, unreadable (incl. a non-UTF-8 or backslash name), too_large, malformed manifest), `extract.py` (orchestrator: bytes hashed and read once, `extract(path, parse_cache=None)`: with a cache each adapter runs `parse` only on bytes not seen (`valid` re-checks every cached raw), then `link` always, and the cache is written back pruned to the live sources, content fingerprint incl. `EXTRACTOR_VERSION` (10) + every manifest, each adapter's share merged (symbols via `symbols.merge`), dangling/duplicate edges dropped and counted, `payload()` with per-file `lang`/`kind` and without the local root), `model.py` (FileInfo, Edge, LangResult), `parse_cache.py` (X16: per-repo JSON parse cache `{header, raws: {adapter: {"<ext>:<sha256>": raw}}}`; any header change - format, gingugu version, Python major.minor, extractor version, tree-sitter parser versions - empties it, any load problem reads as empty, owner-only 0600 atomic temp+rename, not written past 64 MB, a write failure is skipped), `resolve_walk.py` (X16: the Python AST walk to JSON-safe import records `["i", ctx, name]` / `["f", ctx, level, module, [names]]` plus `is_main_guard`), `lang/` (adapter registry; the `Adapter` protocol is `parse(rel, data)` = what the file alone says, a function of bytes and extension, `valid(raw)`, `link(raws, manifests)` = path/repo-dependent resolution, tests, entry points, packages, parse-error list, always rerun, and `extract` = `link` of `parse`; `python.py` on `ast` with test/entry roots incl. `[project.scripts]`/`gui-scripts`/`entry-points`; `typescript.py` + `ts_parse`/`ts_paths`/`ts_config`/`ts_resolve`/`jsonc` (tree-sitter TS/TSX/JS; relative, tsconfig/jsconfig paths/baseUrl/extends, workspace packages, package.json + index.html entries); `golang.py` (tree-sitter Go; go.mod modules, package nodes, member/package edges); `terraform.py` + `terraform_parse.py` + `terraform_lambda.py` (`.tf` and `.tftest.hcl`, no dependency: package node `terraform:<dir>`, member edges, same-dir reference edges, local module `source` -> package, remote = external, root modules = entries; a Lambda's `.tf` file leans on the handler `.py` it deploys (`module`, not certain: archive_file, `source_path`, or a zip stem resolved by unique path suffix in `extract._resolve_suffixes`); `.tftest.hcl` files are tests leaning on their module's package)), `resolve.py` (`resolve_records` applies the walk's records to the module index, `file_edges` = walk + records, `KIND_RANK` orders edge kinds; Python module index over repo root + `src/` + inferred source roots (`infer_roots`: a directory 1-2 levels deep, outside every package, that directly holds a regular package; `ModuleIndex.view(file)` puts the file's own root first, so `api/core` and `worker/core` each resolve at home), PEP 420, certain vs candidate edges, `implicit` parent initializers, kinds module/conditional/lazy/type_checking, one real occurrence per pair), `local.py` (root, file list, repo-relative seeds), `hook_common.py` (shared hook state: session claim dirs, the graph cache `xray-graph-<sha16(root)>.json` and, beside it, the X16 parse cache `xray-parse-<sha16(root)>.json` that `graph()` passes to `extract.extract`, path resolution; `cached_graph` = the cache as last written, fingerprint unchecked, i.e. the graph before a command changed the tree), `edit_hook.py` (hook side of the edit-time tripwire: uses the shared graph cache; only its X3 scar lines ask the brain; `_dependents` renders the lines naming what imports a file and is shared with the Bash X-ray; records the touched repo), `tool_xray.py` (`reason`: the PreToolUse X-ray decision pulled out of `tool_hook` - board nudge, edit check, or the silent Bash snapshot), `bash_state.py` (X15 bookkeeping: `remember`/`touched` = the repos a session touched, one owner-only record per repo in `xray-repos-<session>/`, max 8; `dirty` = `git status --porcelain=v1 -z --untracked-files=all` as `{path: [status, hash]}`, sha256 for files <= 64 KiB else `size:mtime_ns`, None above 500 dirty paths), `bash_hook.py` (X15: `before` snapshots the dirty set of up to 8 candidate checkouts - the command's cwd repo, every repo the session touched, the checkout of any existing path token - into an owner-only file keyed by session + tool_use_id, 4s budget, never denies; `after` diffs it and reports per changed source file its direct importers, reach and nearest tests, for a deleted file its old importers from the cached graph, <= 5 files in full, <= 8800 chars, shares the `xray-shown` claim with the edit tripwire; switch `MEMORY_XRAY_TRIPWIRE`), `read_hook.py` (PostToolUse map on arrival, X14; records the touched repo: repo map on a session's first Read/Grep/Glob, file neighbourhood on each source Read; claims `xray-map-*`/`xray-read-*`, `xray-build-*` marker; `MEMORY_XRAY_MAP`), `brief.py` (X19; `answer(..., *, session_id=)` runs `changes()` before `hook_common.graph()` so a range git rejects never costs a build, and every brief git call runs under `GIT_TIMEOUT_S` 10 via `scan.git(timeout=)`: the changed files (git range, named files, or working tree vs HEAD incl. untracked) by rank with importer counts, the combined blast of the changed source, repo top-5, compact `text` <= 8800 chars; reads the hook graph cache, stores nothing, never asks the brain), `board_nudge.py` (X20 sender half: `is_post` + `check`, called from `tool_hook._xray`; the first board `post` of a session with no `xray:` line, from a branch ahead of the default branch - origin/HEAD, else main, else master, 3s per git call - is denied once with the exact line; claim `xray-board-nudge-<session>`), `board_brief.py` (X20: `ref_in` finds the range a board post names (a line of its own `xray: <range>`, the first decides, ref <= 200 chars, gated by `brief._check_range`), `attach(body, cwd, max_chars, session_id=None)` - the session reaches `graph()` so a build the hook timeout killed is not retried; it renders `brief.answer` from the receiver's cwd, or for `xray: <repo> <range>` from `repo_id.find`'s checkout (none found = one line naming the repo; the suggested command carries the range only when shell-safe, else `<range>`); unknown ref = one short line, no cwd / not a repo = one line naming `gingugu xray brief --range`, never raises; `MEMORY_XRAY_BOARD`; `parse` also takes `xray: <repo> <range>`), `repo_id.py` (X20 part 2: `valid` gates the repo token, `normalize` reduces a remote to lowercased `owner/name`, `of` = origin else folder name, `matches`, `roots` = `MEMORY_XRAY_REPOS` or the default home folders, `entries` = up to `MAX_SCAN` (2000) entries of a folder, `is_checkout`, `groups` = the non-dot, non-symlink folders that are not checkouts, `find` = a matching cwd checkout else `<root>/<name>` across all roots, then `<root>/<group>/<name>`, origin-verified). Brain side: `rank.py` (directed PageRank skipping implicit edges; blast = reverse BFS, min hops, certain only via certain chains, paged, `hidden` package nodes walked but not listed; unreachable from roots), `validate.py` (payload as data: plain relative paths, optional `lang` (short name) / `kind` (`file`|`package`, a package never a test or entry), no duplicates, edges between listed files, 50k-file / 500k-edge CPU caps, `graph_digest`), `store.py` (atomic idempotent ingest; `replace` swaps a snapshot whose graph differs; complete = no parse errors and no non-deliberate skips; KEEP=5 by last use; fenced find/blast/overview, unreachable paged). Symbol graph (X17, Python + TS/JS + Go, client only, extractor version 7 when it arrived, 9 now): `symbols_walk.py` (the Python walker: per-file records from the AST: defs `[qual, kind, line, end]` with the span from the first decorator, binds `["i", local, dotted]` / `["f", local, level, module, name]`, calls `[caller, form n/a/s, x, y, line]`, types `[scope, var, form, x, y]`, plus an `other` count; content-only, rides each adapter's raw as `"sym"` in the parse cache, `valid` strict), `symbols.py` (the Python `link`, `merge` joins every adapter's `Symbols`; resolves through scoped defs (class bodies skipped), import bindings, classes named in scope and `self`/`cls`, counting resolved / external / unresolved, never guessing; `callers` reverse BFS with hops, `enclosing` innermost defs for a line span), `symbols_model.py` (the `Symbols` model with its `sinks` and `entries`, and the untrusted `to_json`/`from_json` cache form: only catalogue sink names, identifier labels and the brain's path rule are taken; X7d), `edit_symbols.py` (the tripwire's `Edit lands in` lines from each `old_string`'s first occurrence), `callers_tool.py` (`code_xray` `callers` answer, shared by handler and proxy); TS/JS in `lang/`: `ts_symbols_walk.py` (walker; `this.m()`, `new X()` is a call, qualified names may contain `$`), `ts_symbols_types.py` (type/value refs), `ts_symbols_valid.py` (cache shape check), `ts_exports.py` (specifier resolution + barrel following - `export {x} from`, `export *` - up to 8 hops, memoised), `ts_symbols.py` (linker); Go in `lang/`: `go_symbols_walk.py` (methods are `Type.Method`), `go_symbols_valid.py`, `go_symbols.py` (linker; a package, i.e. a directory, is one name scope across files); `lang/symbols_guard.py` wraps every linker, so one that raises is logged and costs only that language's call graph; `extract.py` catches any other adapter exception per language (logged, files kept as unparsed nodes). Calls are a lower bound in every language (TS interface-typed params and callbacks, Go interface and function values stay unresolved, counted); `hook_common.symbols(root, state_dir, session_id, fingerprint)` reads `xray-symbols-<sha16(root)>.json`, written by the same build as the graph cache. Never in `Extraction.payload`. Tuned for the agent: `edit_note.py` (the PostToolUse note after an Edit/MultiEdit of a source file in any language: cross-file callers of the definitions the new text landed in and their nearest tests, from `hook_common.cached_symbols` - no fingerprint check, no rebuild; claims `xray-read` for the file so the blind-edit deny stands down, and `xray-edit-<session>` once per definition), `literals.py` (board d5639dd5: who still reads a KEY an Edit/MultiEdit removed - a quoted literal, or an unquoted Python kwarg / TS-JS object key; one `git grep -n -I -F --untracked` per key, 1s timeout, word-bounded; unquoted keys searched everywhere but non-test code; named `Text matches, not import edges`, 5 named, over `TOO_COMMON`=40 files a count; max 3 keys per edit, claims `xray-literal` once per key per session and repo; called from `edit_note.check`, for any file type), `ledger.py` (X11 lean: `<data dir>/xray-ledger.jsonl`, 0600, rotate to `.1` past 5 MB, hashed session/repo ids; `predict` rows by kind `calls`/`imports`, `observe` test outcomes from Bash `tool_response`, `score`/`render`; a failed path matches a predicted one when equal or one ends with the other on a `/` boundary) + `ledger_runs.py` (which runner ran and its failed test files: pytest, vitest, jest, npm/pnpm/yarn/bun `test`, `go test`, `gotestsum`; ANSI stripped; go plain and `-json` keep the failing package import path + test-file basename only; absolute and `..` paths, Go `_/<dir>` packages and paths over 512 chars are never kept), `hook_common.importers` / `nearest_tests(tests, seed)` (test files via `lang.is_test(path)`, per language; a test named for the changed file ranks first in every language - `test_x.py`, `x_test.py`, `x_test.go`, `x.test.ts`, `x.spec.tsx`; then hops, path) / `named`. Scar tissue (X3, released in 0.41.0; derived at read time, no migration): brain side `scar_query.py` (`scars(conn, namespace, basename)`, `path_tokens`, `valid_basename`: an FTS5 phrase match on the basename in ONE project namespace, types bug/decision/architecture/fact/pattern only, non-deprecated, newest first, at most 200 hits; keeps a hit only if one of its path-like tokens ends in the basename; returns id/type/title (<= 200 chars)/created_at/paths (<= 64 tokens); never sees a checkout), client side `scars.py` (resolves each hit's path tokens against the checkout's source files - the full path, or a `/`-bounded suffix only one file has, a name two files share is never guessed (a lower bound); score = type weight (bug 3, decision/architecture 2, fact/pattern 1; doubled when the memory's title names the file) / the number of repo source files the memory names, newest first on a tie; reads only the repo's own project namespace, never crow; in a git worktree the namespace is the MAIN checkout's folder name via `project_name` (the worktree's `.git` file); skips `__init__.py`; honours `MEMORY_GRANT`; never raises; remote mode asks `hook_remote_flows.remote_scars`, `SCARS_TIMEOUT_S` 3s, any failure = no scars, never a local fallback). Rendered as `Scar tissue: N memories name this file:`, the top 3 as `- <type> <date>: <title> [<id>]` and `(+K more; memory_search ids=<id> reads one in full)`, appended by `read_hook.py` (first Read; a leaf file with no importers still gets its lines under a `GINGUGU X-RAY: <path>.` header) and by the blind-edit deny in `edit_hook.py`; an informed edit adds nothing. `MEMORY_XRAY_SCARS` (default on; off/0/false disables). `history.py` (X4: `git log --no-merges -M --name-status -z -n 1000`, options pinned against repo config, 10s timeout; parsed as a sequence so a path holding the header byte stays a path; renames followed newest-first; churn, author COUNTS only, pairs shared >= 5, changesets > 30 files skipped for pairs; cached owner-only `xray-history-<sha16(root)>.json` by HEAD; a failed log writes `xray-history-failed-<sha16(root)>` holding HEAD, and the read hook (`retry=False`) does not rerun git until HEAD moves, while the tool always retries), `hotspots.py` (pure: hotspots churn x rank x authors, `others` = tracked files outside the graph by churn x authors; code-maat coupling over every tracked file >= 5 revs, >= 5 shared, degree >= 30%, `hidden` = no direct import either way; `tested` = a direct test importer or a test named for it; blind spots = imported untested source by rank / authors), `history_tool.py` (`code_xray` `history`/`blindspots` and the CLI; local only), `variants.py` + `variants_tool.py` (`code_xray` `variants` and the CLI: drift between sibling checkouts that are flavours of this repo, names and counts only; local only); `read_hook.py` adds `Changes with (no import):` (`MEMORY_XRAY_HISTORY`). Docs map (X22, client only, no migration): `docs_map.py` (the reverse index file -> the docs citing it; doc extensions `.md .mdx .markdown .rst .txt .adoc`; reads this repo's docs plus the tracked docs of sibling checkouts - checkouts directly under the `MEMORY_XRAY_REPOS` roots or the default home folders, then one level inside a non-checkout group folder, at most 64, one with this repo's own identity (a worktree or second clone) skipped; caps 5000 docs, 256 KiB per doc, 1000 tokens per doc; owner-only `xray-docs-<digest>.json` in the hook-sessions dir, read as untrusted, local docs re-read only on a size or mtime change, a sibling only when its HEAD moves; `MEMORY_XRAY_DOCS`, default on), `docs_cites.py` (`citing` / `citing_gone` / `cited`: a citation is a path mention resolved to exactly one repo file with X3's matcher (`scar_query._TOKEN` + `scars._resolve`), an ambiguous name cites nothing, a doc never cites itself; a sibling doc counts only repo-qualified `<name>/path` or `<owner>/<name>/path`, GitHub blob/tree/raw links to this repo's origin, and prose placing a path in it (X23's `links/prose.py`); `MATCH_VERSION` in the cache re-reads siblings when the matcher changes), `docs_text.py` (the pure text side split from `docs_map`: `tokens`, `github_paths`, `qualified`, `MAX_TOKENS`; re-exported by `docs_map`), `docs_tool.py` (`code_xray` `docs` and the CLI; local only), `env_scan.py` + `env_hcl.py` (Terraform blocks under any env-named key - `environment`, `environment_variables`, an env `locals` map - through `merge(`) + `env_map.py` + `env_tool.py` + `env_hook.py` (X7a env vars as edges: names and lines only, real dotenv files never opened, per-file cache `xray-env-<digest>.json`; `code_xray` `env`, the read hook's `Env:` line, the edit note's unset-read line; `MEMORY_XRAY_ENV`; 0.49.0), `file_facts.py` (the per-file cache plumbing `env_map` and `table_map` share: git listing, size + mtime cache, untrusted load, time budget with a `>=` deadline, `complete` flag, writes what it reached) + `table_scan.py` + `table_map.py` + `table_tool.py` + `table_hook.py` (X7c DB tables as edges: `(defines, drops, uses)` as name and line, UPPERCASE keywords in code files, a `.sql` file in any case; per-file cache `xray-tables-<digest>.json`, 256 KiB per file, 200 names per list; `dropped()` ignores a drop in a file that defines the table again and in test files; `code_xray` `tables`, the read hook's `Tables:` line, the edit note's table lines; `MEMORY_XRAY_TABLES`; 0.49.0), `surface_catalog.py` + `surface_records.py` + `surface_link.py` + `surface.py` + `surface_tool.py` (X7d, the attack-surface map, 0.49.0; routes, mounts and the hook line 0.50.0: `surface_catalog` the closed per-language catalogues - sinks by dotted name into `exec`/`eval`/`deserialize`/`sql`/`fs`/`secret`/`net`/`db`, entries by decorator or registrar into `http`/`mcp`/`cli`/`task`/`main`, plus `lambda`, found by signature in `surface_lambda_py`, not by decorator; `surface_records` the `entries`, `sql` and `mounts` walk records and their shape check; `surface_link.Collector` turns each linker call verdict into a sink or an entry, an external target outside the catalogue is never stored; `surface` pure breadth-first reach from each entry with shortest path and hops, `db:<table>` sinks from X7c uses joined to the enclosing definition; `surface_tool` is `code_xray` `surface`, local only, test files left out; the walks are `surface_walk_py`, `surface_lambda_py` (AWS Lambda handlers), `lang/ts_surface_walk`, `lang/go_surface_walk`; routes: `surface_route` (method/route/clean/join/label, `{prefix}`) with `surface_route_py`, `lang/ts_surface_route`, `lang/go_surface_route`, plus `surface_class_py` (class views, DRF `register`, flask-restx resources), `surface_regex_py` (`re_path`) and `lang/ts_surface_next` (Next.js `route.ts` files); cross-file mounts: `surface_mounts` (prefix chains, `Index`, at most 8 URLs per route) fed by `surface_link.Collector.finish`, with `surface_mount_py` + `symbols_value`, `lang/ts_surface_mounts` + `lang/ts_mount_values`, `lang/go_surface_mounts` + `lang/go_symbols_value`; the hook line: `surface_hook` (read hook `Surface:` lines, edit-note before/after reach diff; the before side is `surface_reach.as_before` + `uses_before`: the fresh graph with only the edited file's rows from `hook_common.cached_symbols` + `table_map.cached_uses`, so drift since the cache cancels, `MEMORY_XRAY_SURFACE=off`)), `route_join.py` + `route_map.py` + `route_tool.py` + `route_show.py` + `route_hook.py` (X7b HTTP routes as edges, released in 0.51.0: `route_join` joins the served routes (X7d entries, mounted to full URLs, test files left out) to the calls that reach them (X23 route mentions; a URL route carries its host in the mention's detail) by router rules - a complete route matches only its exact shape, a `{prefix}` partial matches on known head + tail and needs >= 2 names, the most specific wins, then the server nearest the caller by directory, a tie is flagged ambiguous, a foreign host never joins, generic routes are skipped, a call never joins a route in its own file; "served nowhere here" = no match but >= 2 leading names shared with a route and not a base URL; `route_map` the checkout map, `route_tool` is `code_xray` `routes` + the CLI, local only, `route_show` the rendering, `route_hook` the read hook's `Routes:` line (4 items) and the edit note (an added call served nowhere here, code callers only and only when at least one call from code joined and `2 * unserved_code <= joined_code`, or a route no longer served that other files still call; 3 at most, once per route per session); `MEMORY_XRAY_ROUTES=off`), `docs_hook.py` (the hook surfaces: owner-only per-repo summary `xray-docs-in-<digest>.json`, <= 8 docs per file, 2000 files, refreshed by the read hook's map on arrival when older than 10 minutes with a 1s sibling budget via `docs_map.read(budget_s=)`; the read hook, edit note and Bash X-ray read only it - `Docs cite it:` / `Docs still cite it:`, 3 shown, once per file per session, `xray-docs-edit` claim shared by edit note and Bash; read as untrusted, names made inert); `links/` (X23, released in 0.46.0, hook lines in 0.47.0; zero-config cross-repo links: `model.py` fact shapes, `provides*.py` what a repo provides - packages, images, hosts, routes, IaC resource names, `mentions*.py` + `prose.py` what it mentions - CI checkouts, submodules, git-URL and package deps (git Terraform module sources too, `mentions_tf.py`), image refs, hosts, route and resource literals (never from `.env*`, secret-named lines, token prefixes or random-looking values: names are cached), `repo@sha` cites, doc prose; `mentions_repos.py` a repo named outright (bare name, `owner/name`, GitHub URL; kind `repo-name`, link kind `mention`, flag `named`); `index.py` reads checkouts (8 threads), `cache.py` the per-checkout cache `xray-links-<digest>.json` by size + mtime, keyed to an extractor-source digest, 8000 files per repo, 256 KiB per file; `join.py` links + `shared` hosts, `join_index.py` the provider index and matchers; `inbound.py` the per-repo summary `xray-links-in-<digest>.json` the hooks read; `ripple.py` up to 3 hops; `tool.py` `code_xray` `links` + CLI, 20s budget, and the brief section, 3s budget; `render.py`; `MEMORY_XRAY_LINKS`, default on; local only); `brief.py` adds the sections `Docs citing the changed files:` and `Docs still citing a deleted or renamed file:` (D paths and R old paths; <= 5 docs per file then `(+N more)`, <= 10 files per section then `(+N more files; code_xray docs names them all)`, a sibling doc as `<repo>:<doc>`; data keys `docs` / `docs_gone`; a docs failure never costs the brief). |
| `handlers/xray.py` | `code_xray` tool: `blast`/`overview`/`refresh`/`ingest`/`brief`/`callers`/`history`/`blindspots`/`docs`/`links`/`env`/`tables`/`surface`/`routes`/`variants` (`brief` takes `range`/`files`/`path`; `callers` takes one file in `files`, a qualified `symbol`, `path`, `limit`/`offset`; `history`/`blindspots` take `path`, `limit`, and `history` an optional `files` focus (`xray/history_tool.py`); `docs` takes `path`, `limit` and `files` (the citing docs per file; without, totals plus the most cited files; `xray/docs_tool.py`); `links` takes `path`, `limit` and `files` (the sibling checkouts that lean on this repo and what it leans on; with `files`, who leans on them and the ripple across repos; `xray/links/tool.py`, X23); `env` takes `path`, `limit` (up to 200) and `files` (each file's env reads with where set and sets with who reads; without, every name, one-sided first; `xray/env_tool.py`, X7a); `tables` takes `path`, `limit` (up to 200) and `files` (each file's defines with who else uses each, drops with who still uses each and uses with where defined or dropped; without, every table with counts, one-sided first, `tests only` last; `xray/table_tool.py`, X7c); `surface` takes `path`, `limit` (up to 200) and `files` (every entry point with the sinks it reaches, most dangerous first, then the sinks no entry reaches; with `files`, entries in them or reaching into them; `xray/surface_tool.py`, X7d); `routes` takes `path`, `limit` (up to 200) and `files` (the routes each file serves with who calls each, and the calls it makes with what serves each; without, every route by its callers, calls served nowhere here first; `xray/route_tool.py`, X7b); `variants` takes `path`, `files` and `limit` (up to 100; `xray/variants_tool.py`); all eleven are answered whole on the caller's machine and refused under `gingugu serve`). Snapshot = `fingerprint` if given (`freshness: exact`); on stdio the checkout at `path` (default cwd) is fingerprinted and ingested on a miss; otherwise the namespace's latest with `freshness: unknown`. Under `gingugu serve` it never reads a path; a miss returns `missing_snapshot` |
| `proxy_xray.py` | `XrayRelay.take`: the proxy claims `code_xray` calls that need the disk (and every `brief`, `callers`, `history`, `blindspots`, `docs`, `links`, `env`, `tables`, `surface`, `routes` and `variants`, answered locally in a thread without asking the brain), fingerprints/extracts locally in a thread, asks the brain by fingerprint over its own short MCP session, ingests on a miss and asks again, relabelling `exact` as `current`. Files outside the checkout are refused before anything is sent. Never blocks the client reader; `notifications/cancelled` cancels a claimed call, which is then never answered |
| `agent_session.py` | Which agent session is speaking. `key(raw)` is `sha256(raw)[:32]` for a raw id matching `[A-Za-z0-9._-]{1,128}`, else None (the raw id is never stored); `local_raw` reads `CLAUDE_CODE_SESSION_ID`; `current` is the hashed session of the request in flight (the `X-Gingugu-Agent-Session` header when there is a request, else the env); `headers` is what the proxy adds to every request. No session means no routing |
| `board.py` | The agent board store (the inbox query below lives in `board_inbox.py` since 2026-12-03, re-exported; `BROADCAST`, `MAX_LIMIT`, `ROUTE_GRACE_SECONDS`, `ROUTE_IDLE_SECONDS`, `_SELECT` and `_row` live in `board_common.py` and are re-exported here). A reply with no `to` whose parent is my own persona's post goes to the most recent other persona in the thread (`_reply_to`); a thread only my persona's sessions spoke in keeps the session rule; explicit `to` wins. `post` also stamps the author's session in `board_seen`. `post` (stores `author_origin` and `author_agent`; a reply to a persona sets `recipient_agent` via `_route`: the `author_agent` of that persona's latest post in the thread, None for a broadcast, a top-level post or an unknown session; validates kind, body <= `MAX_BODY` 16,000, recipient = persona regex or `*`, stored under the spelling the board knows (`board_names.known_persona`; the inbox matches `COLLATE NOCASE`); a reply joins its parent's thread, namespace and, with no `to`, is addressed by `_reply_to`: the parent's author unless that is the caller (`is_me` compares persona and, each when both sides are known, origin and agent session, so a reply to your twin's or your sibling session's post goes to your persona, routed back to that session), then the most recent other author in the thread, then the root's recipient; threads are one level deep; needs write on the namespace), `inbox` (unread via anti-join on `board_reads`, except an open task, which stays unread until claimed or done because receipts are per persona; addressed to the reader or `*`; not the reader's own posts unless both the post's origin and the reader's origin are known and differ (a twin machine) or both the post's `author_agent` and the reader's session are known and differ (a sibling session on the same machine) - `_inbox_where`; the session that wrote a post never gets it; not done; open, or claimed by the reader - and not by a twin session of the reader's persona when both `claimed_agent` and the reader's session are known; oldest first; scoped by the grant; a routed post (`recipient_agent` set) shows only to that session until `created_at` is older than `ROUTE_GRACE_SECONDS` (3600), then to every session of the persona, or at once when that session has no `board_seen` row newer than `ROUTE_IDLE_SECONDS` (900) - a never-seen session keeps the grace, and a store before 024 uses the grace alone; a reader with no known session sees all), `unread_count`, `thread` (root + replies, marks all read, `INSERT OR IGNORE`), `claim` / `done` / `holder` / `claim_nudge` re-exported from `board_tasks`. A post outside the grant raises `BoardError` "not found", the same as a missing one. `inbox_uri`/`touched_uris` name the resources a write makes stale |
| `board_tasks.py` | Board tasks. `claim(conn, post_id, who, *, origin, agent)` (compare-and-set `UPDATE ... WHERE status='open'`, tasks only, needs write; records `claimed_by`, `claimed_origin`, `claimed_agent`; re-claim by the holding session - same persona and same known agent - returns the post; a losing claim raises "already claimed by `holder()`"), `done` (author or claimer persona only, from any session, so an ended session never strands a task), `holder(post)` ("beepboop on mac-a (session <first `SESSION_CHARS` 8 of the hash>)"), `claim_nudge(post_id)` (the line the prompt hook and `board` `read` give an open task) |
| `board_common.py` | What `board` and `board_inbox` share: `BROADCAST`, `MAX_LIMIT`, `ROUTE_GRACE_SECONDS` (3600), `ROUTE_IDLE_SECONDS` (900), the post `SELECT` and `row()`. Exists to break the `board.py` <-> `board_inbox.py` import cycle |
| `board_inbox.py` | The inbox query, split out of `board.py` (re-exported). `stamp(conn, agent)` upserts `board_seen` (best-effort; commits only a transaction it opened; `inbox` stamps the reader's session, and `_has_seen` skips the idle rule on a store before 024). `inbox(conn, reader, *, include_read, limit, origin, agent, since)`: without `since` the newest `limit` posts (`ORDER BY created_at DESC, rowid DESC LIMIT`, reversed), with it the oldest `limit` at or after `since` (`since_id`: strictly after that post among ties - a keyset on `(created_at, rowid)`, the post's rowid looked up by id (unknown id = start of the timestamp), so ties keep insertion order; Windows' coarse clock makes ties real) - either way oldest first. `count` (same filter, no limit; the tool's `total`/`truncated`), `unread_count` wraps it. `since` exists for `board watch`, whose cursor must neither skip nor stall on a backlog past `MAX_LIMIT`. |
| `board_delivery.py` | The post/reply delivery receipt: `recipient_grants` reads every live derived token named `derived:<persona>` plus same-named scoped tokens (owner tokens skipped); `receipt` answers `visible` true / false (with a note) / null (no known client; plus `known: false` and a "check the name" note when no agent by that name ever posted), never inferring "cannot read" from absence. Broadcasts get none |
| `board_events.py` | `BoardBus`: the in-process `SubscriptionBus` for `subscriptions/listen`, plus a synchronous `emit` (tool bodies run sync and cannot await the SDK's async `publish`); one raising listener never starves the rest. One instance per server: `server.build` passes it as `MCPServer(subscriptions=bus)` and `ctx.bus` |
| `board_watch.py` | `gingugu board watch [--persona NAME] [--once] [--all] [--exec CMD] [--interval SECONDS]`: one JSON line per new inbox post (`id`, `parent_id`, `from`, `origin`, `to`, `kind`, `namespace`, `body`, `text`, `xray`), posts already waiting first. Persona = `--persona` or `MEMORY_PERSONA`, required (exit 2 without; bad args and `--interval <= 0` also exit 2). `Emitter` prints each post once and runs `--exec` per post (post JSON on stdin, `GINGUGU_POST_*` env incl. `PARENT_ID` (empty for a new thread) and `ORIGIN` (empty when unknown) and `XRAY` (empty without a brief), 120s timeout; a failure goes to stderr and never stops the watch). `Cursor` (see `board_watch_emit.py`: newest delivery + ids seen within the routed-reply grace lookback) in `<data dir>/board-watch/<persona>-<sha256(brain)[:12]>.json` keeps a re-armed watch from re-delivering; `watch_local` pages with `drain` from the cursor's `since()` (delivered != read); `--all` ignores it, a corrupt file is ignored, writes are atomic and best-effort. `watch_local` polls the DB read-only (`recall_sweep.connect_readonly`) every `--interval` s (default 2) under the stdio `MEMORY_GRANT`; a remote brain goes to `board_watch_remote`. Never marks anything read. `--once` exits after the first batch (a "board wait"). Why a command: MCP has no standard way to wake an idle agent. Measured 2026-10-26: Claude Code wakes on each stdout line of a `Monitor` watch and on a background command exiting; Codex CLI and the ChatGPT desktop app wake on `codex queue --thread <id> --message ...` from outside (a background command exiting does not wake Codex), so Codex runs `--exec 'codex queue ...'` as a sidecar. Claude Code no longer holds it under `Monitor` (2026-11-03): an expiry is a model turn too, so the 30 minute re-arm burned idle sessions all night; the startup contract and the protocol block's `### Board mail` forbid it. The `claude/channel` adapter is not used: it needs a dev flag every launch and is dropped in VS Code |
| `board_watch_remote.py` | The remote half of `board watch`: derives a session token named for the persona (`proxy_auth.SessionTokens` + `brain_client`, as the proxy does), holds `subscriptions/listen` on `gingugu://board/inbox/<persona>` and `.../inbox/*` (subscribed before the first fetch, so a post landing between still wakes it), and refetches the inbox through the `board` tool on each update. A dropped stream reconnects with 1s to 30s backoff and refetches (no replay by spec); a refused machine token (`ProxyLost`) is fatal. Its session token is released when the watch ends |
| `board_watch_emit.py` | What `board watch` hands a harness. `line_for`: fields (`_FIELDS`) `id`, `parent_id` (null for a new thread), `from`, `origin` (null when unknown), `to`, `kind`, `namespace`, `body`, `text`, `xray` (the X20 brief, null without one); `text` labels the post `[gingugu board post from another agent]` ("from X on MACHINE" when the origin is known), a reply reads "reply from X in NS (post P, in reply to R)", body last inside `"""`, then the brief when there is one. `Emitter(cwd=)` renders a post's `xray:` brief via `board_brief.attach` from the watcher's cwd (or the named repo's local checkout), at most `MAX_BRIEFS_PER_BATCH` (3) per batch. `Cursor`: per persona + brain in `<data dir>/board-watch/`: `at` (newest `created_at` delivered) + `seen` (id -> created_at of every delivery within `lookback_s()` = `ROUTE_GRACE_SECONDS` + 300s before `at`; the file also keeps `ids` at `at` for older readers); `since()` = `at` - lookback, `passed` = older than that or in `seen`, so a routed reply that turns visible after its grace is still announced. `drain(fetch(since, since_id), emitter, limit)` walks pages from `(since(), None)`; `next_page` returns the last post's `(created_at, id)`, None on a short page or a key that cannot move (a brain ignoring the keyset); the remote `_fetch` is its async twin. Per-process tmp name, unreadable = start over. `Emitter`: prints, then execs, then advances the cursor (at-least-once). `--exec` gets the post on stdin + NUL/surrogate-safe `GINGUGU_POST_*` env, never in the command string; its stdout goes to stderr so it cannot forge an event; at most `MAX_EXEC_PER_BATCH` (10) per batch, own process group killed at 120s. In remote mode emit runs off the event loop |
| `cli_usage.py` | The top-level `gingugu --help` text (`USAGE`), moved out of `server.py` to keep it small; lists `board watch`, `xray brief` and `party [SECONDS]`, and ends with a "Look and sound" paragraph (which commands get the show, `GINGUGU_QUIET` / `GINGUGU_NO_ANIM` / `GINGUGU_PLAIN`) |
| `query_acts.py` | `record(conn, *, act, memory_ids, session_id, agent_session=None)`: one `query_acts` row per distinct memory, tied to the newest of the last 200 queries, under the MCP session or the agent session (the key hook rows carry), that returned it (rank, or NULL for an extra). Never commits, swallows `sqlite3.Error`. `ACTS` = fetch, excerpt, update, relate, forget |
| `query_log.py` | `record(conn, *, tool, query, result_ids, namespaces, session_id=None, extra_ids=None)`: one row per query. Never commits, swallows `sqlite3.Error` (logs a warning) so retrieval never fails over bookkeeping. Blank queries are skipped; text is stripped and capped at `MAX_QUERY_CHARS` (2000). Never pruned |
| `models.py` | Memory / namespace / relation data models. Also owns `Provenance` (the `provenance` vocabulary: user-asserted/measured/file-derived/self-concluded, enforced at the application layer, never a SQL `CHECK`) and `MEMORY_COLUMNS` - the one declared `memories` column list - plus `memory_columns_sql()` / `memory_placeholders_sql()`. Every module that reads or inserts a memory row derives its SQL from these; private copies drifted and silently dropped `pinned`. Field normalizers live here too: `normalize_tag`, `normalize_metadata` |
| `storage.py` | CRUD for the `memories` row itself, and the transaction boundary around it. Owns nothing else |
| `storage_derived.py` | `DerivedTables`, the delegation surface for the four satellite tables a memory drags along (tags, access log, embeddings, claims), plus `log_query` for the query log and `log_act` for `query_acts` (which hangs off a question, not a memory row; it stamps the MCP session id, also passes the agent session via `agent_session.current()` so an act can find a hook prompt, and commits). Mixed into `MemoryStore` ahead of `TransactionParticipant`, so it declares what it borrows under `TYPE_CHECKING` only - a real stub would sit earlier in the MRO and shadow the `_commit` it means to call |
| `tags.py` | The `tags` / `memory_tags` tables. Split from `storage.py` because `memory_import` writes tag rows too and had grown a byte-identical private copy of `get_or_create` |
| `access.py` | The `access_log` table and the two ways to touch a memory: `record` (a real access, bumps `access_count`) vs `touch` (reactivation only, refreshes the dormancy clock). Conflating them lets a well-connected memory inflate its own ranking |
| `search.py` | True hybrid engine: BM25 pool, RRF fusion, composite re-rank. Ties break on id, never on iteration order |
| `semantic_pool.py` | The cosine ranking cohort, split out when `search.py` crossed 300 lines. `SEMANTIC_COHORT` / `ENTRANT_CAP` are FIXED constants: sizing them by `limit` made a memory's relevance depend on how many rows the caller asked for |
| `search_common.py` | Shared SQL columns + WHERE-fragment builders |
| `search_filters.py` | `advanced_search`: picks the retrieval strategy `sort_by` asks for - the hybrid engine, or one of the ordered listings |
| `search_listing.py` | The ordered-retrieval strategies: by column, by composite score, by FTS match set, by exact id. Each selects rows in the order it returns them; none re-sorts a pool truncated on another axis |
| `embeddings.py` | Semantic vector generation: providers and the encoders themselves. No longer owns the text recipe - see `embedding_text.py` |
| `embedding_text.py` | `embedding_input(title, content, about=None)` - the one text recipe the write path and any compare path must share. `about` sits between title and content, inside the encoder's window; without it the text is byte-identical to before the field existed, so no stored vector or piece span went stale |
| `embedding_sync.py` | Keeps `memory_embeddings` in step with `memories`. Extracted from `storage.py` because the invariant belongs to whoever writes a memory row, and `MemoryStore` is not the only one - `memory_import` writes them too. There are NO triggers for embeddings; a vector exists only where code deliberately wrote one. Also calls `chunking.persist_pieces` on every write, so pieces stay in step with the head vector |
| `chunking.py` | Pieces: vectors for a memory's tail, past the encoder's fixed token window (measured: 79.1% of a real brain is longer than bge-small's 512-token window). Splits on the encoder's own tokens into overlapping windows; piece 0 is the head, whose vector already lives in `memory_embeddings`, so its row here carries only the span and marks the memory as pieced. `cohort_vectors()` scores a keyword-pool member on exactly ONE piece - the one holding the most distinct query words, ties to the head - never the best-matching one; cosine never chooses. Entrants outside the pool keep their head vector. Only a backend exposing `token_offsets` + `max_tokens` gets pieced; Ollama and disabled embeddings stay head-only |
| `embed_cli.py` | `gingugu embed`: runs the embedding backfill (vectors and pieces) to completion in one run, instead of one small batch per server start - the tool for giving an existing brain its pieces after upgrading. Safe to interrupt and re-run; every batch commits |
| `similarity.py` | ABSOLUTE payload-vs-memory similarity for the write-time hints: cosine, or token Jaccard without embeddings. Cutoffs are calibrated against a real corpus, never inherited from a ranking score |
| `context.py` | Session priming (`memory_context`): the pinned tier + three quota'd intent buckets, plus spreading activation. Decides how buckets are scored, quota'd and presented |
| `context_buckets.py` | Where those buckets' rows come from: one SQL fetcher per intent (recency, pins, cross-namespace), each ordered by its own native signal. Split from `context.py` when it crossed 300 lines; the seam is "where rows come from" vs "how they are combined" |
| `excerpt.py` | Reading *inside* one memory: `clamp_range`, `find_matches`, `line_of`. Literal substring scanning and character offsets - no ranking, no stemming, no model, same answer every time |
| `relations.py` | Typed graph edges + hub-dampened 1-hop traversal (`dampened_neighbour_ids`: per-neighbour, ranked confidence ▸ `RELATION_WEIGHT` ▸ low degree ▸ recency ▸ id) and enumeration (`list_edges`) |
| `relation_repair.py` | Edge repair mixed into `RelationManager`: `retype_relation`, `reverse_relation`, `delete_relation`, `delete_edges`. Every op is an UPDATE/DELETE on the existing row, so id / `created_at` / metadata survive a correction |
| `consolidation.py` | merge / summarize / deduplicate clusters. The whole `1 + 2N` write runs inside `transactions.atomic()`, so a consolidation applies whole or not at all |
| `duplicate_scan.py` | The read-only *suggest* half: pairwise-cosine near-duplicate clusters, with an exact-title fallback when a namespace has no embeddings. Nothing here writes |
| `proposals.py` | The dream pass's queue. Owns the `proposals` table and touches nothing else - that boundary is what lets the pass run unattended. A decided proposal is kept, never cleaned up: the rejection is what stops tomorrow's identical computation raising it again, and what the governance-bands board item will count as precedent |
| `dream/` | Deterministic consolidation. `graph.py` loads the undirected relation graph once per run (an edge counts only when BOTH endpoints are in scope, so a namespace's ranks cannot be inflated from outside it), plus each node's tags and their corpus frequency - tags are the one signal about a memory independent of *when* it was written, and edges are not, since relations get laid down between memories saved in one sitting; `__init__.py` runs the passes and stages findings, skipping a pass that raises rather than losing the others |
| `dream/centrality.py` | PageRank over the graph - a computed answer to "what is core", where degree would only count neighbours. Skips what is already pinned: the finding is the memory the graph ranks alongside the tier that nobody nominated |
| `dream/clusters.py` | Label propagation, deliberately not Louvain - Louvain's resolution parameter is a preference about coarseness dressed as a setting. Sweep order and tie-break are fixed so a run is reproducible, which published propagation deliberately is not. Ranked by `tag_score` (coverage x IDF over the members' existing tags, date-shaped ones excluded), because density does not discriminate - every community clearing the floor scores exactly 1.0. A group whose strongest tag is already on every member is not staged at all: accepting it could apply nothing. Measured at AUC 0.750 against 15 hand-decided clusters, against ~0.500 for the arbitrary order it replaces |
| `dream/orphans.py` | Reconnection candidates for memories no edge touches. Two stages matching `handlers/hints.py`: retrieval narrows, then `similarity.payload_similarity` rescores absolutely against the same calibrated `RELATION_MIN_SIMILARITY` floor. Proposes the pair; never the relation type |
| `xray_cli.py` | `gingugu xray brief [--range R \| --files a,b] [--path P] [--json]`: the X-ray brief from a shell (same answer as `code_xray` `brief`, via `xray.brief.answer`); `gingugu xray history` / `blindspots` / `docs` / `links` / `env` / `tables` / `routes` / `surface` / `variants` (`--files`, `--path`, `--limit`, `--json`; the same answers as those `code_xray` actions); `gingugu xray score [--json]`: the test ledger's score (`xray.ledger.score`/`render`). Exit 0 ok, 1 on any failure (message, never a traceback), 2 on bad usage |
| `dream_cli.py` | `gingugu dream`: the pass from a shell or a scheduler. `--if-idle[=MINUTES]` is the form to schedule - it exits 0 without running when the brain is in use, so a skip is a success and a cron job stays silent |
| `dream_schedule.py` | `guarded_run()` - the whole scheduling policy, shared by the CLI and `memory_dream`. Idle gate (scheduled runs only; a hand-run is deliberate by definition) plus the lock (always). The same threshold serves as the gate and the between-pass cancellation check, so the two cannot drift apart. The embedder arrives as a factory, called only after both guards pass: on a 15-minute timer the common outcome is a skip, and a skip must not load a model to discard it |
| `activity.py` | The heartbeat: when the brain was last *used*. One row, stamped by the server on every tool call, because a running MCP server is not an active user - an editor holds it open all day untouched. Unknown never reads as idle: no evidence of absence is not evidence of absence, and that asymmetry is the point |
| `dream_lock.py` | Single-instance lock for the pass. A DB row rather than a lockfile - identical on every OS, and recoverable via an expiry rather than by reasoning about orphaned file handles. Acquired under `BEGIN IMMEDIATE`; the token identifies the *lease*, not the process, so two leases from the same long-lived server cannot steal from each other |
| `inbound.py` | The request scope SDK 2.x no longer provides (1.x had `request_ctx`): `middleware`, passed as `MCPServer(middleware=[...])`, sets a ContextVar `Inbound(request, session_id)` for each message and resets it after, even on a raise; `current()` reads it (None outside a message). Session id: one per process on stdio, a SHA-256 digest of the `Mcp-Session-Id` header on legacy streamable HTTP (2.x builds a fresh `ServerSession` per message, so the object no longer names a conversation), None on a sessionless 2026-07-28 HTTP client. The SDK marks middleware provisional; `tests/test_inbound.py` pins the contract |
| `stale.py` | `RUNNING` (= `__version__` as loaded) vs `installed_version()` (`importlib.invalidate_caches()` + `metadata.version("gingugu")`, None when unreadable), checked at most every `CHECK_EVERY_S` (60). `notice()` -> text or None, never raises. `middleware` (second in `server.build_server`'s chain) appends `{"type":"text"}` to a `tools/call` result dict's `content`; `stamp(CallToolResult)` for the proxy's local `code_xray` answers. |
| `session.py` | `current_session_id()` - the access log's session id, read from `inbound.current()` so no handler signature or tool schema changes. `None` outside a request, and that `None` is stored verbatim |
| `transactions.py` | `atomic()` - one `BEGIN IMMEDIATE` across components sharing a connection, with each participant's own `commit()` gated off for the duration. Embedding writes are queued to `_after_commit` instead of joining the transaction: they are best-effort by design, and a vector written for a row the block later rolls back is an orphan |
| `decay.py` | Composite scoring, the `reference_timestamp()` freshness anchor (MAX, not COALESCE), dormancy as a resting signal (never auto-forgets), and `relative_age()`/`age_label()`, the derived-at-read `age` string. `composite_score`/`score_memory` are summed from `composite_parts`/`score_parts`, so the `explain` breakdown and the score it explains are the same arithmetic |
| `stats.py` | Health stats (counts, confidence, dormancy, hygiene, review sweep). `compute_stats` / `compute_global_stats` take `prune=True`; the Explorer passes `prune=False` so a read never prunes `access_log`. The `credentials` block goes through `machine.describe` |
| `machine.py` | `name()`: this machine's name, the sanitised short hostname (also `remote login`'s default token name, hence the board's default origin). `describe(health)`: the vault summary plus `machine`, and a `note` at `total: 0` that the vault is per machine - used by `stats.py` and `proxy_vault.LocalVault.health` so both modes say it the same way |
| `graph_stats.py` | Relation-graph health: edges, degree, type mix, orphans, and edges stranded past `SPREAD_PER_SEED`. Also `orphan_sample` (the orphans behind the count, costliest first) and the shared `orphan_filter()` predicate behind `memory_search(orphans=True)` |
| `size_stats.py` | Character cost the counts do not show: `total_chars`, `mean_chars`, `pinned_chars`, `largest_pinned_chars`. `pinned_chars` is the only recurring context cost in the store, since pins load at every session start exempt from ranking; `largest_pinned_chars` is the skew check, because a tier dominated by one entry is not fixed by adding better ones |
| `hygiene_stats.py` | Store hygiene for `memory_stats`: ghost namespaces (global calls only) and duplicate-title clusters. Split out of `stats.py`, whose `compute_global_stats` (inventory, `access_log_rows`, `query_log_rows`, `credentials`) is computed once per call so a multi-namespace `memory_stats` does not repeat it (`prune=False` skips the `access_log` prune, for the Explorer) |
| `recall_gate.py` | Involuntary recall, decision half: pure arithmetic over scored candidates. `strip_notifications` drops Claude Code `<task-notification>` blocks first (client `prompt_hook._recall` and brain `serve_hooks._run_recall`, which also applies the length gate). Length floor, affect stripping, absolute bar, **margin vs the sweep median** (the gate that stops the cap from doing the threshold's job), lexical requirement, cap, per-session suppression. No I/O, so it is unit-testable without a brain |
| `recall_sweep.py` | Involuntary recall, I/O half: read-only (`mode=ro`) cosine sweep + BM25 `lexical_matches`. Also `sqlite_uri(db_path, mode)`, the one place a `file:` URI is built (resolved path, percent-encoded, so a `#` or `?` in a path cannot end the filename early and drop `mode=`). Excludes deprecated, **pinned** (already loaded unconditionally at session start) and **superseded** (replaced knowledge arriving as current) in SQL |
| `project_name.py` | `project_name(cwd)`: the project namespace a directory names - its folder, or for a linked git worktree (its `.git` a file `gitdir: <main>/.git/worktrees/<n>`) the main checkout's folder; read, never git spawned; a submodule keeps its own name; any surprise = the folder. Mirrored in the stdlib SessionStart template (`_project`) |
| `prompt_hook.py` | `gingugu hook prompt`: the `UserPromptSubmit` entry point. `namespaces_for(cwd)` = `crow`, then `persona()` (`MEMORY_PERSONA`, validated `[A-Za-z0-9][A-Za-z0-9._-]{0,63}`, malformed ignored), then `project_name(cwd)` (the cwd folder, or a worktree's main checkout), deduped, then narrowed to what the client's `MEMORY_GRANT` can read (`hook_grant.client_grant`; a grant that cannot be honoured gives `[]` and the hook exits quiet). `run` checks board mail on every prompt, before the length gate, when `MEMORY_PERSONA` is set (`board_hook.mail`), then `_recall` (the gate + sweep path); mail and memories go out in one `additionalContext` block, `systemMessage` "gingugu: N memories surfaced, M board posts"; a recall exception no longer silences the mail. Orchestrates gate + sweep, writes `hookSpecificOutput.additionalContext`, keeps suppression state beside the DB. The sweep stays read-only; its one write is `log_prompt`, which records the prompt and the ids injected to `query_log` (`tool='hook'`) over its own short best-effort connection, even when nothing surfaced. In remote mode (`hook_remote.target()`) it never opens the local DB or encoder: `hook_remote_flows.remote_recall` sends the prompt, namespaces, local suppression and gate config, and only the suppression file is written here. Exits 0 on every path |
| `recall_pick.py` | `pick()`: encode, sweep, lexical confirm, `select`, `log_prompt` - the involuntary-recall pipeline shared by the local hook and `/hook/recall`, so one prompt picks the same memories wherever the brain lives |
| `board_hook.py` | Board mail for the prompt hook. `render` (at most `MAX_SHOWN` 5 posts, `PREVIEW` 300 chars, JSON-encoded preview, header says the posts are from other agents, each with its `board(action="read", post_id=...)` call, a task also with `_task_line`: the claim nudge when open, "claimed by `holder()`" when claimed, "and N more"), `readable_names` (client `MEMORY_GRANT` via `hook_grant.client_grant`; None = unfenced), `unread_local` (read-only, grant-bound inbox query; takes the reader's `origin`; first stamps the session in `board_seen` through `_stamp`, its own short write connection, best-effort), labels read "from X on MACHINE" when the post's origin is known, `mail(db_path, session_id, cwd)` (local, or remote via `POST /hook/inbox`; in local mode also the crew brain's inbox through the crew link, `_crew_mail`, posts marked to be read on the `crew` server; every field but the JSON-encoded body is shown bare only as one plain word (`_word`); appends one X20 brief per prompt, `BRIEF_CHARS` 3500, for the first shown post naming a range; per-session shown ids under key `board:<session>` in the hook-sessions dir; never raises). Fenced by the client's grant, not the recall namespaces (a reply lives in its thread's namespace, often another agent's). Nothing is marked read |
| `hook_remote.py` | The hooks' transport: `target()` (`remote.active()`), `post(target, path, body, timeout)` with the keychain token filed under the target's URL as Bearer (a machine's owner token, or a crew link's scoped token), verifying through `remote_tls.verify_for`; `None` on any failure (no token, network, non-200, non-object). Timeouts under the hook limits: recall 10s, tripwires 5s, trip 2s, warm-up 15s, scars 3s (`SCARS_TIMEOUT_S`); the board inbox's 3s (`INBOX_TIMEOUT_S`) lives in `board_hook` |
| `hook_remote_flows.py` | One function per round trip: `remote_recall`, `remote_warmup`, `remote_scars` (X3: `POST /hook/scars`, `SCARS_TIMEOUT_S` 3s, any failure = no scars), `remote_rules` (60s cache per URL + namespace set at `hook-sessions/tripwire-rules-<sha>.json`, 0600, stale copy while the brain is away), `report_trip`. Every namespace list sent passes `_sendable` (the routes' name rule, `^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$`), so a folder like `My Repo` is left out instead of 400ing the request. Validates reply shapes; never opens the local DB |
| `capability.py` | Capability pointers: `check` (a memory is `capability` exactly when `metadata.capability` holds a valid `{run, path?}`; unknown fields refused), `describe` (read shape; `exists` stats the path at read time, relative paths against the namespace repo path, `null` when unresolvable or on a non-local transport), `lane` (capability-only cosine pass for `memory_recall`, floor `LANE_BAR` 0.68 measured on real recall queries, best 2). No migration: the structure lives in metadata |
| `tripwire.py` | Tripwires, decision half: `match_text` (Bash -> command; Edit/Write/Read -> `file_path`; NotebookEdit -> `notebook_path`; else sorted-JSON input), full-match of `tool_pattern` on the tool name, search of `input_pattern` in the text. One hit per memory, at most `MAX_TRIPPED` (3), patterns capped at 500 chars. `load_tripwires` skips deprecated and superseded memories, **not pinned ones**, and reads SQLite read-only; locally the hook calls it, remotely the brain calls it inside `/hook/tripwires` and the client matches the returned rules |
| `minion_fence.py` | The minion fence, called first in `tool_hook.run` and only when the payload carries `agent_id` (inside a subagent). Denies file tools (Read/Edit/Write/NotebookEdit/Grep/Glob) on the brain data dir (holds: the path is a parameter); denies shell commands naming the data dir, the database file, the sqlite CLI, or the `gingugu` CLI in command position (speed bump only); denies the WRITE tools of the inherited `mcp__gingugu__` server and every `credential_*` (reads stay open); denies `Agent`/`Task` (a minion never spawns a minion - general-purpose carries the Agent tool; holds: the tool name is a parameter). A fork (`agent_type` `fork`, `FORK`) inherits the whole conversation, so it is let through with the main thread's rights. Own switch `MEMORY_MINION_FENCE=off`, independent of `MEMORY_TRIPWIRES` |
| `hook_grant.py` | The client's grant as the hooks apply it: what the client's gingugu servers published (`client_grants`), which the hook's own `MEMORY_GRANT`, if set, must agree with. `client_grant()`: None when nothing is published and `MEMORY_GRANT` is unset (unfenced); `ValueError` (hooks quiet, logged) on a grant `stdio_grant` rejects, a disagreement, an unreadable publication or process tree, or a fenced client with no live server. `narrow_spec(spec)`: a minion agent file's grant cut to what the client can read (`*` kept, since the warm-up confines it to the already-narrowed namespace list); None means no warm-up |
| `client_grants.py` | Each server publishes its grant for its client's hooks: `publish(spec)` writes `<user_runtime_dir>/gingugu/clients/<pid>.json` (`grant`, `role`, `created`, `chain` of `(pid, start)` links; 0600, `O_EXCL|O_NOFOLLOW`, owner-checked; sweeps dead files), `release`/`release_on_signal` withdraw it on a clean stop (return, SIGTERM, SIGINT) - a crash leaves a fence. `client_publications()`: the publications meeting the hook at its nearest ancestor, never above its client (`find_client`); a client under `STARTUP_WINDOW_S` (3s) is waited on; `role: minion` skipped only beside a non-minion one. Uses `psutil` |
| `claude_trust.py` | Whether Claude Code trusts a folder (`~/.claude.json` `projects[<dir>].hasTrustDialogAccepted`, a parent counts). `untrusted_note` feeds the warm-up note and the `gingugu harness` warning: an untrusted repo's agent-file `brain` servers do not load. Advisory only |
| `subagent_hook.py` | `gingugu hook subagent`: the `SubagentStart` warm-up. `SubagentStart` carries no task, so `tool_hook` `stash`es the spawning `Agent` call's prompt (`hook-sessions/spawns-<session>.json`, 300s TTL) and this takes it as `task_hint`. Reads the agent file's `MEMORY_GRANT`, ranks `build_context`-style on a read-only connection under `grants.bind`, injects compact lines as `additionalContext`. No grant in the agent file = no warm-up. A project agent file in a folder Claude Code has not trusted gets a note that its `brain` will not load (`claude_trust`). The agent file's spec is first narrowed to what the client's own `MEMORY_GRANT` can read (`hook_grant.narrow_spec`); nothing left, or a client grant that cannot be honoured, = no warm-up. In remote mode the ranking runs on the brain (`/hook/warmup`). Exits 0 on every path |
| `subagent_warmup.py` | `warmup()` (re-exported by `subagent_hook`): the read-only, grant-bound ranking. `scope` (namespace names) limits a wildcard read; locally it is `namespaces_for(cwd)`, remotely the client sends it |
| `post_tool_hook.py` | `gingugu hook read` / `gingugu hook bash` / `gingugu hook edit`: the `PostToolUse` entry point for X14 (map on arrival), X15 (a shell command's writes) and the note after an edit. Calls `xray/read_hook.check` for Read/Grep/Glob, `xray/edit_note.check` for Edit/Write/MultiEdit (doorway `post_edit_xray.py`, matcher `Edit\|Write\|MultiEdit`), and for Bash `xray/ledger.observe` (test-runner failures into the test ledger, always) then `xray/bash_hook.after` (gated by `MEMORY_XRAY_TRIPWIRE` inside) and prints `hookSpecificOutput.additionalContext`; never blocks, never raises. The Bash doorway is `post_bash_xray.py`, a separate script because `gingugu init` skips an existing entry, so a widened matcher would never reach an initialised repo; wired with matcher `Bash`. Doorway `post_tool_xray.py` (stdlib pre-filter), wired by `gingugu init` with matcher `Read\|Grep\|Glob`. Switch `MEMORY_XRAY_MAP`. The shared helpers and graph cache live in `xray/hook_common.py` (used by `edit_hook` too) |
| `tool_hook.py` | `gingugu hook tool`: `run` also asks the person about a big delete (`_destructive` -> `destructive.hook_output`, answering `permissionDecision: "ask"`, after the minion fence and checkout guard); `run` hands the X-ray decision to `xray/tool_xray.reason`, which also routes a board `post` to `xray/board_nudge.check` (X20 sender nudge) ahead of the edit-tool gate and, for `Bash`, runs the X15 snapshot (`xray/bash_hook.before`: silent, never denies, rides the existing `pre_tool_tripwire.py` doorway), and `_emit_xray`'s `systemMessage` names which ("asked a board post for its range" / "stopped an edit"). The `PreToolUse` entry point. A `PreToolUse` `additionalContext` lands next to the tool *result*, so the only way to speak before the call is to deny it: the first match per session per memory is denied with title + summary + "re-issue unchanged to pass", and the re-issue passes (state in `hook-sessions/tripwires-<session_id>.json`). `mcp__gingugu__*` never trips. Inside a subagent the minion fence runs first (and may deny those tools' writes); a main-thread `Agent` spawn for a fenced agent has its prompt stashed for the warm-up. Rules load for `namespaces_for(cwd)`, so a client `MEMORY_GRANT` narrows them; an empty list exits 0 before any network or DB work. `MEMORY_TRIPWIRES=off` disables memory tripwires only; every failure exits 0. After the fence it runs the checkout guard (`checkout_guard.py`, own switch `MEMORY_CHECKOUT_GUARD`; denies every time, never once), then the X-ray edit check (`xray/edit_hook.py`, own switch `MEMORY_XRAY_TRIPWIRE`): a blind Edit/Write/MultiEdit (an imported source file in any X-ray language that this session never read or wrote) is denied once with its direct importers, reach and nearest tests, and when a memory tripwire also fires they share ONE deny; state in `hook-sessions/xray-graph-<sha16(root)>.json`, `xray-parse-<sha16(root)>.json` (X16), `xray-symbols-<sha16(root)>.json` (X17) and `xray-shown-<session>/` (one atomic claim per file); it skips a file with an `xray-read-<session>/` claim (shown on Read, or written by `edit_note`), and the post-edit note claims `xray-edit-<session>/` once per definition; X-ray denies are not logged. Each trip is logged to `query_log` (`tool='tripwire'`) |
| `checkout_guard.py` | Called by `tool_hook.run` right after the minion fence: denies, every time, a Bash git command that would move or empty a PRIMARY checkout (`switch`, `checkout` unless paths follow `--`, `rebase` but `--abort`/`--quit`, `reset --hard/--merge/--keep`, `stash` but `list`/`show`; also behind `env`/`command`/`VAR=`; `cd`/`-C` targets expand `~` and `$VAR`) and points at a worktree. Linked worktrees pass. `GINGUGU_PRIMARY_OK=1` prefix passes one command; switch `MEMORY_CHECKOUT_GUARD` |
| `staleness.py` | Advisory review hints for point-in-time memories (`reviewed_history=` skips the gated signals) |
| `review_mark.py` | The reviewed-as-history mark in `metadata.review`: `content_sha`, `history_mark` (valid only when its sha matches the content), set/clear; `handlers/review_update.py` turns `memory_update(review=)` into metadata |
| `ref_shape.py` | The PR/MR ref shape (`KINDS`, `SIGIL`, `REF`) both `claim_qualify` and `staleness` build from (board item 6) |
| `claims.py` | Extracts checkable state claims (repo-qualified PR/MR refs) from prose; ignores refs inside `[[wiki-links]]` |
| `claim_qualify.py` | Decides **which repo** a ref names: URL, then a repo the prose names next to it, then a binding stated elsewhere in the same memory, then the namespace default. Requires the `#`/`!` sigil so plan ordinals ("PR 1") are not refs |
| `claim_sync.py` | Claim **write** path: persistence, contradiction lookup, resolution, and the storage bridge; resolves a namespace's default repo |
| `claim_queries.py` | Claim **read** path: the `claims.sample` backlog enumeration and the shared `claim_filter()` predicate behind `memory_search(claims=…)`, and `settled_ref_numbers()` - the per-memory settled PR/MR numbers review hints check against |
| `claim_rederive.py` | Claim re-derivation that **preserves** resolution state, whole-corpus or scoped to one `namespace_id` (`claim_sync.sync_claims` drops resolution by design) |
| `namespaces.py` | Namespace CRUD; a `default_repo` change re-derives that namespace's claims (best-effort) so the declaration is not inert |
| `credentials.py` | OS-keychain credential vault. `get` redacts secret values unless `reveal` (the handler refuses `reveal` and `into` when `ctx.transport` is not stdio); `write_secret` hands one secret to a file |
| `secret_file.py` | Safe owner-only file write for `credential_get(into=…)`: absolute path, no symlink/dir, parent must exist; `O_NOFOLLOW`, mode 0600 |
| `portability.py` | Export / import a namespace. `import_data` takes an `embedder` and embeds what it writes; vectors are recomputed, never carried in the payload (they are model-specific and derived) |
| `handlers/` | MCP tool handlers: `memory.py` (store/update; a store whose metadata carries `promoted_from` routes to `promote.store_promoted`), `promote.py` (`memory_promote`, async: pick by id, run the net, copy into this brain's `crew` or push up the crew link on stdio; a fenced stdio server is refused the push; `store_promoted` overwrites the contributor with `author_for` and re-runs the net server-side), `forget.py` (`memory_forget`; a hard delete takes `confirm` - see `confirm.py`, `destructive.py`), `hints.py` (write-time similar/relation hints), `recall.py` (recall/context), `search.py`, `stats.py` (`memory_stats`: single, unscoped, or a comma list returning `global` once plus `by_namespace`), `scope.py` (read scope for recall/search: all namespaces when unconfigured, widen an empty scoped lookup to every namespace), `excerpt.py` (`memory_excerpt`: one memory, never ranked), `relations.py` (relate/edges/unrelate) with `relation_ops.py` (batch parsing + per-edge dispatch for both; the relate batch is all-or-nothing inside one `atomic()`), `consolidate.py` (`keep_originals=False` takes `confirm`), `dream.py` (run/read/decide the proposal queue; an accept that would need a judgment the pass declined to make is REFUSED, not defaulted, and `reverse=True` writes an edge object-to-subject since the orphan pass's subject order is an artifact of retrieval rather than a claim about direction), `admin.py` (a namespace cascade delete and an overwriting import take `confirm`), `credentials.py` (`credential_delete` takes `confirm` and is always a big delete), `tripwires.py` (`memory_tripwire`: add/list/remove/test; `test` is a dry run that never denies and never logs), `board.py` (the `board` tool and the `gingugu://board/inbox/{persona}` resource; `author_for` derives the author, `_emit` pushes resource-updated events), `capability_view.py` (stamps `capability: {run, path, exists}` onto every read and builds recall's `capabilities` lane entries), `fence.py` (see its own row), `summaries.py` (payload shapes: full summary, compact summary, the picker between them), `choices.py` (enum argument parsing shared across store/update: one error format naming the field, the bad value, and the vocabulary), `helpers.py`, `context_merge.py` (`merge_namespace_context`: pure merge of per-namespace context loads - pins first, then ranked tails interleaved by rank; `drop_promoted_copies` drops a copy whose source is in the same load). The `_HeartbeatMCP` wrapper awaits an awaitable result inside `grants.bind` (async tools) |

Dev-only tooling at the repo root (never shipped in the wheel): **`bench/`** —
golden-set retrieval benchmark (Recall@K, MRR, precision, token cost;
deterministic, no LLM-as-judge). Committed synthetic fixture for CI regression;
real-brain golden sets + baseline reports live in gitignored `bench/local/`.
Run: `uv run python -m bench [--db <real-brain.db>]`.

**`scripts/`** — `release.py` (cut a release, inside the `tui.run` show), `fleet.py`
(roll it out to every machine), `cli_demo.py` (plays every CLI effect and the loop with a
canned sample: `--party N`, `--ladder`, `--capture FILE`) and `live_rig.py` (a throwaway Claude Code project that runs this
checkout's doorway, hook and server on a scratch brain: `--headless PROMPT`,
`--mode`, `--credentials`; for watching a hook change work live).

`bench/probes.py` generates a labelled probe set from a real brain
(`--generate-probes <out>`), for measuring retrieval against **template
families** - groups of memories sharing a title shape, which a long-lived store
accumulates naturally. Labels are verified rather than judged: each question
asks for a phrase occurring in exactly one memory of its namespace, proven
against the corpus at generation time, which is what lets the set be far larger
than a hand-labelled one without losing trust. Each target is probed at up to
three positions - head, middle, tail - and `kind` names which, because the
embedder truncates at 512 tokens and a set asking only about openings cannot see
that. The fixture's `age_days` field
backdates a row so a graded-age cohort can be expressed; backdating is
deliberately a bench-layer concern and never a parameter on `MemoryStore.create`.
Generated sets hold real memory content and stay in `bench/local/`.

---

## MCP Tool Surface

- **Memory:** `memory_store`, `memory_update`, `memory_forget`, `memory_recall`,
  `memory_search`, `memory_context`, `memory_excerpt`, `memory_stats`
  (the three read surfaces take `explain=True` for a per-hit `score_breakdown`;
  `memory_excerpt` searches or slices inside one memory by character offset)
- **Promotion:** `memory_promote` (hand-picked ids into the `crew` commons; `dry_run`; `held` with reasons; re-promote after an edit supersedes)
- **Graph:** `memory_relate`, `memory_edges` (enumerate, read-only),
  `memory_unrelate` (retype / reverse / remove, single or batch, `dry_run`)
- **Tripwires:** `memory_tripwire` (`add` / `list` / `remove` / `test`) - explicit
  triggers that stop a matching tool call once, with the memory as the reason.
  The `PreToolUse` hook (`gingugu hook tool`) reads them; `test` is a dry run
- **Codebase X-ray:** `code_xray` (`blast` / `overview` / `refresh` / `ingest` / `brief` / `callers` / `history` / `blindspots` / `docs` / `links` / `env` / `tables` / `routes` / `surface` / `variants`) -
  a repo's import graph (Python, TypeScript/JavaScript, Go, Terraform; one adapter per
  language in `xray/lang/`, package nodes for Go and Terraform): transitive importers with hops and candidate
  tests, directed-PageRank ranking, dead-file candidates. Read on the client,
  stored on the brain by content fingerprint (migration 019). The
  `PreToolUse` hook also denies a blind edit (an imported source file this session
  never read or wrote) once with its direct importers and nearest tests
  (`MEMORY_XRAY_TRIPWIRE`); after an Edit/MultiEdit of a source file in any language a `PostToolUse`
  note (`gingugu hook edit`, doorway `post_edit_xray.py`, `xray/edit_note.py`) names
  the cross-file callers of the definitions touched and their nearest tests (and, for any
  file type, the outside repos leaning on it, X23, once per file per session, and, after an
  Edit/MultiEdit, who still reads a key it removed as text matches, `xray/literals.py`), and
  records its predictions in a local test ledger (`xray/ledger.py`,
  `<data dir>/xray-ledger.jsonl`) scored against test-runner failures (pytest, vitest, jest, npm/pnpm/yarn/bun test, go test, gotestsum) by
  `gingugu xray score`; a `PostToolUse` hook
  adds the repo map and each Read file's neighbourhood (`MEMORY_XRAY_MAP`, X14), and after a
  Bash call what the source files it wrote reach (X15, released in 0.37.0; `gingugu hook bash`, own
  doorway `post_bash_xray.py`, switch `MEMORY_XRAY_TRIPWIRE`); `brief`
  (X19, shipped 0.34.0; CLI `gingugu xray brief [--range R | --files a,b] [--path P] [--json]`,
  `xray_cli.py`) hands an agent that fires no hooks the changed files by rank and their
  combined blast, computed locally from the same graph cache; a board post with a
  line of its own `xray: <range>` arrives with that brief, rendered by the receiver
  (X20, released in 0.35.0; `MEMORY_XRAY_BOARD`). X16 incremental refresh (released in
  0.38.0): the hooks' local graph build caches each file's parse by content
  (`xray-parse-<sha16(root)>.json`), so a rebuild after an edit re-parses only the
  changed bytes; linking always reruns, the `code_xray` tool path is unchanged. X17 symbol
  graph (Python released in 0.39.0, TS/JS and Go released in 0.49.0): the same build records definitions and resolved call
  edges, client-side only; the edit tripwire names the definitions an edit lands in and
  their callers, the read neighbourhood a file's most-called definitions, and `callers`
  one symbol's callers and reach - a lower bound. Brain tables for it are owed (X21).
  Scar tissue (X3, released in 0.41.0): the read neighbourhood and
  the blind-edit deny also name the repo's memories that mention the file (top 3 by type
  weight, doubled when the title names the file, over files named; `xray/scars.py` client, `xray/scar_query.py` brain, remote
  `POST /hook/scars`; derived at read time, no migration; `MEMORY_XRAY_SCARS`).
  History + blind spots (X4 + X6, released in 0.42.0): `history`
  reads the last 1,000 non-merge commits (`xray/history.py`, renames followed, author
  counts only, cached by HEAD as `xray-history-<sha16(root)>.json`) and returns hotspots
  (churn x rank x authors) and code-maat logical coupling (>= 5 revs each, >= 5 shared,
  degree >= 30%, changesets > 30 files skipped), `hidden` when neither file imports the
  other; tracked files outside the graph (YAML, HCL) are ranked by churn x authors in `others` and coupled like any other file; `blindspots` lists imported source no test imports or is named for, by rank over
  authors (`xray/hotspots.py`, pure). `variants` (`xray/variants.py`, `variants_tool.py`) compares the files tracked by sibling checkouts that are flavours of this repo (found by name) and reports drift as changed lines over lines, plus the files that differ most and those only one side has; names and counts only. The read neighbourhood adds `Changes with (no
  import):` (`MEMORY_XRAY_HISTORY`). `docs` (X22) is a reverse index from a file to the docs that cite it,
  here and in sibling checkouts (`xray/docs_map.py`, `MEMORY_XRAY_DOCS`); `env` (X7a, 0.49.0) lists the files that read an env var and the config that sets it
  (`xray/env_map.py`, `MEMORY_XRAY_ENV`); `tables` (X7c, 0.49.0) lists the files that define, drop and use a DB table
  (`xray/table_map.py`, `MEMORY_XRAY_TABLES`); `surface` (X7d, 0.49.0; routes, mounts and hook line 0.50.0) lists every entry point (MCP tool, HTTP route, CLI command incl. `[project.scripts]` functions, task, Python `__main__` block, Go `main`, AWS Lambda handler) with the sinks it reaches through the call graph, most dangerous first, each path capped at 6 names and marked when cut, from closed per-language catalogues (`xray/surface.py`); entries carry `method`/`route`/`name` (`xray/surface_route.py`, `surface_route_py.py`, `surface_class_py.py`, `surface_regex_py.py`, `lang/ts_surface_next.py`; `{prefix}` = runtime prefix) and cross-file mounts are folded in (`surface_mounts.py`, `surface_mount_py.py`, `symbols_value.py`, Collector in `surface_link.py`; TS `lang/ts_surface_route.py`, `ts_surface_mounts.py`, `ts_mount_values.py`; Go `lang/go_surface_route.py`, `go_surface_mounts.py`, `go_symbols_value.py`; one entry per URL, max 8; a Go struct-field router is not followed); `xray/surface_hook.py` is the hook side (read hook `Surface: entry points here` / `Surface: sinks here reached from entry points`, 3 shown + `+N more`; edit note before/after diff: a fingerprint-checked rebuild vs `surface_reach.as_before` (that rebuild with only the edited file's rows from `hook_common.cached_symbols` + `table_map.cached_uses`, so drift since the cache cancels); once per fact per session; `MEMORY_XRAY_SURFACE=off`); `EXTRACTOR_VERSION` 10 (8 since the Terraform adapter, 9 since Python source roots, 10 since Terraform -> Lambda code and `.tftest.hcl`); `routes` (X7b, 0.51.0) joins the routes this repo serves (X7d entries, mounted, tests left out) to the calls that reach them (X23 route mentions, a URL route carrying its host): `xray/route_join.py` (router rules: complete route = exact shape, `{prefix}` partial = known head + tail, >= 2 names; most specific wins, then nearest server, ties flagged ambiguous; foreign host never joins; same file never), `route_map.py`, `route_tool.py`, `route_show.py`; `xray/route_hook.py` is the hook side (read hook `Routes:` line, 4 items; edit note for an added call served nowhere here or a route no longer served that other files still call, 3 at most, once per route per session; `MEMORY_XRAY_ROUTES=off`); `links` (X23) is the same
  kind of local answer for cross-repo wiring: which sibling checkouts lean on this repo by names it
  provides (hosts, routes, images, packages, IaC resources, CI checkouts, cites; `xray/links/`,
  `MEMORY_XRAY_LINKS`; the read hook and edit note name outside dependents from a per-repo summary, 0.47.0); the read hook, edit note and Bash X-ray also name the docs citing a file from X22's own per-repo summary (`xray/docs_hook.py`, 0.49.0); the brief gains `Other repos leaning on these files`, `Ripple across
  repos`, `Docs citing
  the changed files:` and `Docs still citing a deleted or renamed file:`. Client only, no migration. Per-commit drift not built (not the flavour drift `variants` reports).
  Multi-language + migration 021 (shipped 0.30.0).
- **Board:** `board` (`post` / `inbox` / `read` / `reply` / `claim` / `done`) -
  posts agents leave each other; the author is derived server-side (HTTP token
  name minus `derived:`, stdio `MEMORY_PERSONA`, `minion`, else `local`), never an
  argument. `post`/`reply` to a persona return a `delivery` receipt (`visible`
  true / false / null). A `reply` with no `to` goes to the replied-to post's author (else the
  latest other author, else the root's recipient). `memory_context` returns
  `board: {unread: N}` for a persona caller, and the prompt hook injects unread
  mail on every prompt. Resource template `gingugu://board/inbox/{persona}`; every write
  emits `notifications/resources/updated` over `subscriptions/listen`. CLI
  `gingugu board watch` prints a line per new inbox post (the wake-up adapter)
- **Lifecycle:** `memory_consolidate`, `memory_export`, `memory_import`,
  `memory_namespaces`
- **Destructive calls need a confirmation; a big one needs the person.** A hard
  `memory_forget`, a cascading `memory_namespaces` delete of a non-empty namespace,
  `memory_consolidate` with `keep_originals=False`, a `memory_import` with
  `on_conflict="replace"` that would overwrite existing ids, and `credential_delete`
  each take `confirm: bool | None`. `true` is the confirmation for an ordinary
  delete (the agent asked the user in chat), with no dialog; `false` refuses;
  omitted, a client that can show a dialog asks (MCP elicitation), and one that
  cannot is told to ask the user and call again with `confirm=true`. Claude Code's
  VS Code extension declares elicitation but answers every one "decline" without a
  dialog, so it counts as unable to ask (`confirm.shows_no_dialog`, from
  `CLAUDE_CODE_ENTRYPOINT`; the remote proxy withholds elicitation from the
  `initialize` it forwards). The old terminal hint is gone from the MCP path
  (`gingugu credential delete` stays as a CLI). **Big-delete gate**
  (`destructive.py`): a namespace delete, `credential_delete`, consolidate/import
  over 10 memories and hard deletes past 10 in one session also need the person:
  the PreToolUse hook answers `ask` (Claude Code's own prompt, any mode, a deny
  where nobody can answer) and leaves a single-use 15 minute approval that the
  local server - or, in remote mode, the proxy (`proxy_gate.py`) - requires for
  `confirm=true`. Without it: a dialog if the client can ask, else a refusal; over
  HTTP only the owner's `confirm=true` stands (its proxy checked), a scoped token
  gets a dialog or a refusal. Asymmetries: the hook asks about any namespace
  `delete` while the server gates only a non-empty cascade; for an import the hook
  counts the payload's memories, the server the ids it would overwrite. Hard
  deletes past 10 are gated by the hook alone (no approval consumed server-side;
  the proxy does not screen `memory_forget`).
  `MEMORY_CONFIRM_DESTRUCTIVE=off` is read by the server that executes the tool
  (in remote mode the brain for memory tools, the local proxy for the vault and
  for its own screen) and skips the dialog and the approval check, for
  automation; it does not silence the hook's `ask`
- **Consolidation (dream pass):** `memory_dream` (`run` / `list` / `accept` /
  `reject` / `stats`) - deterministic structure-finding over the relation
  graph, staged to a proposal queue. Also `gingugu dream --if-idle` for a
  scheduler - no daemon: the OS timer handles recurrence, the command decides
  whether now is the moment, gated on an `activity` heartbeat and serialized by
  a `dream_lock` row. Nothing in it writes to `memories` or `relations`;
  accepting is where a person supplies the judgment the arithmetic stopped
  short of
- **Credentials:** `credential_list`, `credential_get`, `credential_store`, `credential_delete`;
  CLI `gingugu credential list|delete NAME [--field F]` for the same vault by hand
  - `credential_get` redacts secrets by default; `into=<abs path>` writes one to
  a 0600 file (stdio only, refused under `serve`), `reveal=true` returns it
  inline (stdio only too: refused under `serve`, the owner token included). `credential_delete` is always a big delete (its `confirm` argument is
  optional, default omitted; `confirm=true` plus the person's approval through the
  big-delete gate; `confirm=false` refuses outright; the CLI stays for deleting by
  hand). Gated by
  `MEMORY_CREDENTIALS_ENABLED` (default true); a shared/central
  instance runs with it `false` to omit the vault.

- **Warm minions (v0.20.0):** `MEMORY_GRANT="ns=read|write,..."` fences a
  stdio server exactly like a scoped serve token (`handlers/fence.stdio_grant`,
  `ServerContext.stdio_grant`); unset = full grant; a bad spec or `*=write`
  exits 2. Fenced agent files in `.claude/agents/*.md` declare an inline
  `brain` stdio server (`MEMORY_NAMESPACE`, `MEMORY_GRANT`,
  `MEMORY_CREDENTIALS_ENABLED=false`, `MEMORY_SERVER_ROLE=minion`), `tools: ... mcp__brain`, and
  `disallowedTools: Agent, mcp__gingugu` (subagents otherwise inherit the
  parent's full-brain server). `gingugu hook subagent` warms them; the minion
  fence (`MEMORY_MINION_FENCE=off` to disable) covers the rest. Hooks wired by
  `gingugu init` are now six: SessionStart, Stop, UserPromptSubmit,
  PreToolUse, PostToolUse, SubagentStart.

Query text is recorded in `query_log`: every `memory_recall`, a `memory_search`
that carries a `query` (an `ids` fetch or a filter/sort listing is not logged),
and a `memory_context` given a `task_hint` (`tool='context'`; context still
does not bump `access_count` or write `access_log`). The involuntary-recall hook
logs its prompts too (`tool='hook'`, under the hashed agent session, not the raw Claude Code id), and each tripwire trip is logged as `tool='tripwire'`.
`memory_stats` reports `query_log_rows`.

`memory_store` / `memory_update` return non-blocking `similar_memories` (merge
candidates) and `suggested_relations` hints. The latter are candidates to
**examine for a directional relationship**, not links to create: similarity is
how they are found, never the reason to wire them. Both are found by hybrid
retrieval and then gated on an **absolute** similarity (`similarity.py`: cosine
over embeddings, or token Jaccard without them), reported as `similarity` +
`basis`. A retrieval score could not do this job: it ranks within a pool, so its
best hit approaches 1.0 for any payload. An empty list is the common case.
Both are **always compact** — title + a ~200-char `summary`, never full bodies,
regardless of any caller flag. They are unsolicited extras on a write, so they
stay cheap; `memory_recall` fetches the body when a candidate matters.

`memory_update` accepts `type`, so a misfiled memory can be retyped instead of
reworded — retyping to `pattern`/`preference` is the sanctioned way to clear a
gated review-hint false positive, and it does not re-embed (the vector derives
from title + about + content).

**Write-time declared fields.** `memory_store` / `memory_update` also take
`provenance` (how the writer came to believe the memory - `user-asserted`,
`measured`, `file-derived`, `self-concluded`; enforced at the application
layer, rejecting anything else) and `about` (what the memory is for, in the
user's own words for the thing rather than the words of what was done).
Neither advances `last_confirmed`. `about` is indexed on both sides of hybrid
search - an FTS5 column and part of the embedding text - so a query using the
user's word for a workstream reaches memories whose title/content never use
it; changing it re-embeds the memory. Both are omitted from a payload when
unset; `provenance` is surfaced even in compact payloads, so a self-concluded
claim arrives visibly contestable.

**State claims and the reconciliation loop.** `memory_store` / `memory_update`
also return `contradicted_memories` when the write resolves a ref another
memory still calls open — omitted, not empty, when there is nothing to report.
`memory_stats` carries a `claims` block (`open` / `open_actionable` /
`resolved` / `unverified` / `contradicted` plus a `review_limit`-capped `sample`
that **enumerates** the backlog, contradicted first, each row tagged). Reconcile with
`memory_update(resolve_claims="<ref>"|"all")`, which records the resolution and
leaves the body **byte-identical** — a dated log that said "PR #10 open" was
correct when written, so `content` is only for claims that were never true.
The loop: stats → `memory_search(claims="open")` (or `ids=…`) → `resolve_claims`.
`open` counts every unresolved claim; `open_actionable` excludes those on
deprecated memories and is what `sample` lists, so the two numbers explain any
gap between the count and the rows.

---

## Storage Model

- One SQLite file (default `~/.local/share/gingugu/memories.db`, platform-aware).
- `memories` table + FTS5 virtual table kept in sync by triggers.
- Each memory: `type` (fact/decision/pattern/bug/architecture/preference/workflow/context/capability),
  `confidence` (verified/inferred/stale/deprecated), namespace, tags, timestamps,
  access count, content/title.
- Relations table: directed typed edges (`supersedes`, `related_to`, `caused_by`,
  `contradicts`, `parent_of`, `child_of`).
- `memory_claims` table (migration 005): one row per repo-qualified state claim a
  memory makes (`kind`, `ref` like `gingugu#10`, `state`). `state` is what the
  memory ASSERTS and is never rewritten; resolution lives in `resolved_state` /
  `resolved_by` / `resolved_at` beside it, so a claim can go stale without the
  prose being edited. Derived from text, so re-synced on any title/content change.
  Refs inside `[[wiki-links]]` are ignored — a citation is not an assertion.
  `state` is `open`, `resolved`, or `unverified` (migration 009): a ref the prose
  names without ever saying what became of it. `unverified` is excluded from
  `open`, `open_actionable`, `sample`, and contradiction detection — measured on
  1161 memories, 185 such claims exist against 223 real ones and nearly all
  narrate finished work, so counting them as open would bury the backlog in
  history. Read them with `memory_search(claims="unverified")`.
- `namespaces.default_repo` (migration 007): what a bare "PR #12" means in a
  namespace. Unset falls back to the namespace's own name (the
  one-namespace-per-repo convention, load-bearing: 145 claims vs 26 without it);
  a slug overrides it; `""` declares the namespace is not a repo at all, so bare
  refs are dropped rather than mis-keyed. `crow` and `default` are seeded `""`.
- `memory_chunks` table (migration 013): pieces of a memory past the encoder's
  fixed token window - vectors for the tail an encoder silently truncates away.
  Purely additive; `memory_embeddings` (the head vector) is untouched. Chunk 0
  carries the span but no vector (NULL), doubling as the marker that a memory
  has been pieced. PK `(memory_id, chunk)`, `ON DELETE CASCADE`; spans are char
  offsets into `embedding_input(title, content, about)`, so a piece's text is
  re-derived rather than stored twice - every reader passes the same `about`
  the memory was stored with. See `chunking.py`.
- `memories.provenance` / `memories.about` (migration 014): two write-time
  declared TEXT columns, NULL on every row that predates them, no backfill.
  `provenance` is a controlled vocabulary (`models.Provenance`) enforced by
  the application layer rather than a `CHECK` constraint - SQLite cannot alter
  a constraint in place, so a vocabulary change would otherwise mean rebuilding
  `memories` and every trigger on it. `source` is untouched and stays a
  different axis: measured on a real brain it holds 1061 distinct values
  across 1233 rows and mostly records the occasion a memory was written.
  `about` joins the FTS5 index (`memories_fts` gains a third column, all three
  sync triggers rebuilt, then an FTS `rebuild`) and the embedding text. See
  `migrations/fields.py`.
- `query_log` table (migration 015): one row per query - `id`, `session_id`,
  `tool` (`recall` / `search` / `context` / `hook`), `query`, `namespaces`
  (comma-separated scope actually searched, or `*` for every namespace,
  including a scoped read that widened), `result_ids` (JSON array in rank
  order, de-duplicated), `created_at`; indexed on `created_at`. A zero-hit
  query is still a row - those misses are the point. Own table rather than an
  `access_log` column because `access_log` has one row per returned memory.
  `result_ids` is JSON, not a join table: written once, read whole, and its
  order is the point. **Never pruned**: `access_log` keeps a 90-day window
  because its aggregate lives on `access_count`, but nothing summarises
  `query_log`, so the rows are the only copy. See `migrations/queries.py`,
  `query_log.py`. Migration 022 adds `extra_ids` (JSON, default `[]`: what a recall
  returned beside its ranked hits - related extras, capability pointers; written only
  when non-empty, so a pre-022 store still logs) and `idx_query_log_session`.
- `query_acts` table (migration 022): `id`, `session_id`, `act` (fetch | excerpt |
  update | relate | forget), `memory_id` (no FK: a hard delete keeps its acts),
  `query_id` (the newest of the session's last 200 `query_log` rows whose hits or
  extras held the memory, else NULL), `rank` (1-based in the ranked hits; NULL for an
  extra), `created_at`; indexed on `query_id` and `created_at`. Written by
  `memory_search ids`, `memory_excerpt`, `memory_update`, `memory_relate` (both ends,
  single or batch) and `memory_forget` via `store.log_act` (`query_acts.py`):
  best-effort, never commits, never pruned. The paraphrase question set's labels,
  tied to their query at write time because updates and relations carry no session.
  With no session there is no lookup: the row is kept with `session_id` and
  `query_id` NULL.
- `tripwires` table (migration 016): `id`, `memory_id` (`REFERENCES
  memories(id) ON DELETE CASCADE`), `tool_pattern` (regex, full-matched against
  the tool name), `input_pattern` (regex, searched in the call's match text),
  `created_at`; indexed on `memory_id`. Own table because one memory can guard
  several calls. See `migrations/tripwires.py`, `tripwire.py`.
- `board_posts` / `board_reads` / `board_seen` tables (migration 017; `board_seen` is 024): `board_posts` has `id`,
  `namespace_id` (cascade), `parent_id` (self-FK, cascade), `author`,
  `author_session`, `author_origin` (migration 018, nullable: the owner-token name of the machine; NULL = unknown), `author_agent` and `recipient_agent` (migration 020, nullable: hashed agent session of the author, and of the session a reply is routed to), `recipient` (persona or `*`), `kind` (message|task), `status`
  (open|claimed|done), `claimed_by`, `claimed_origin` and `claimed_agent` (migration
  023, nullable: the claimer's machine and hashed agent session), `body`, timestamps;
  `board_reads` is one row
  per `(post_id, reader)`; `board_seen` (migration 024) is `agent` (hashed agent session, PK) -> `seen_at`, stamped by a post or an inbox check and read by the routing idle rule; so unread is the absence of a row (an open task is
  unread regardless, until claimed or done; a task claimed by a twin session of the
  reader's persona leaves the reader's inbox when both sessions are known). Never pruned. See
  `migrations/board.py`, `board.py`.
- `xray_snapshots` / `xray_files` / `xray_edges` (migration 019): Codebase X-ray
  import graphs, outside `memories` and its FTS triggers. A snapshot is keyed
  `UNIQUE(namespace_id, fingerprint)` (content-addressed: every source file's bytes,
  every adapter manifest, extractor version), cascades from its namespace, and carries
  `graph_digest`, commit, counts, coverage (`parse_errors`, `unresolved`, `dynamic`,
  `external`, `skipped` = `[{path, reason}]`) and `last_used_at`; files carry `is_test`, `is_entry`, `lang`, `kind` (`file` | `package`,
  migration 021) and the directed PageRank computed at ingest; edges carry `kind`, `certain`, `implicit`, and both ends are foreign keys into the snapshot's files.
  The 5 most recently used snapshots per namespace are kept. See
  `migrations/xray.py`, `xray/store.py`. Scar tissue (X3) stores nothing: it is an FTS5
  query over `memories` at read time (`xray/scar_query.py`); X4/X6 are client caches.
- Schema versioned via `PRAGMA user_version` (**currently 24**); migrations
  additive by default. Migration 006 adds no schema — it re-runs the claims
  backfill to repair DBs that reached v5 from pre-fix code and so can never
  run 005 again. Migration 007 adds `default_repo` and re-derives every claim
  under the corrected extractor, **preserving resolution state**. Migration 008
  adds `memories.pinned` (+ a partial index on the pinned rows only): memories
  that always load in `memory_context`, exempt from ranking. Defaults to 0, so
  an existing store changes no behaviour until something is explicitly pinned.
  Migration 009 adds no schema either (`state` was always unconstrained TEXT) —
  it re-derives every claim so state-less refs record as `unverified`, again
  preserving resolution. The mirror of 007: that one only removed claims, this
  one only adds them. Migration 011 adds the `proposals` queue the dream pass
  stages to; its unique index uses `COALESCE(object_id, '')` because SQLite
  treats NULLs as distinct, so a plain index would let the same single-memory
  proposal re-insert on every run forever. Migration 012 adds `activity` and
  `dream_lock` - runtime coordination rather than content, which is why they
  live in `migrations/runtime.py`. Both are pinned to one row by
  `CHECK (id = 1)`: it makes the heartbeat the cheapest write SQLite has, and
  the lock unable to be held twice however badly a caller misuses it.
  `activity` is **seeded** at migration time, because an empty heartbeat table
  and a genuinely idle store are indistinguishable to a reader, and the safe
  reading of "I have never seen activity" is not "start work now". Migration 013
  adds `memory_chunks`: a store with no rows there searches exactly as it did
  before pieces existed. Migration 014 adds `provenance` and `about`, plus the
  FTS5 rebuild that indexes `about`. Re-runnable (checks `pragma_table_info`
  before each `ADD COLUMN`); measured on a copy of a 2716-memory real brain,
  ran in 0.30s with every row, every FTS hit, and every `source` value
  preserved. Migration 015 adds `query_log` (`migrations/queries.py`), purely
  additive: a store with no rows there behaves exactly as before. Migration 016
  adds `tripwires` (`migrations/tripwires.py`), likewise additive: no rows, no
  change in behaviour. Migration 022 adds `query_log.extra_ids` and `query_acts`,
  likewise additive. Migration 017 adds `board_posts` and `board_reads`
  (`migrations/board.py`), additive too: empty tables, no change in behaviour.
  Migration 018 adds the nullable `board_posts.author_origin`, never backfilled:
  old posts keep the old inbox rule. Migration 019 adds the X-ray tables
  (`migrations/xray.py`), additive: empty tables, no change in behaviour.
  Migration 020 adds the nullable `board_posts.author_agent` and
  `recipient_agent`, never backfilled: old posts are unrouted. Migration 021
  adds `xray_files.lang` and `kind` with defaults (`python`, `file`) that are
  true for every older row; nothing is backfilled. Migration 023 adds the nullable
  `board_posts.claimed_origin` and `claimed_agent`, never backfilled: an old claim
  keeps the persona-only rule. Migration 024 adds `board_seen` (hashed agent
  session -> last seen, stamped by a post or an inbox check), a new table, nothing backfilled.

---

## Release State

- Current version: **0.60.0** (PyPI, 2026-12-03). Minor: the board inbox keeps the newest posts (`total`/`truncated`) and pages forward on a `since`/`since_id` keyset; `board watch` drains backlogs in order and announces routed replies after their grace (#223); a long-lived server says in every tool answer when a newer gingugu is installed (`stale.py`), and X-ray links count certain links over all links (#224). No migration; restart MCP clients.
- 0.59.0 (PyPI, 2026-12-03). Minor: `gingugu harness --attribution TEXT` sets Claude Code's commit/PR signature (#222); the secrets guard lets jq paths ending in `key`/`pem` through in Bash (#220); X-ray names the closest coupling pair, reads env calls wrapped across lines (env cache v2), lists pins first (#221). No migration; re-run `gingugu harness` for the guard.
- 0.58.0 (PyPI, 2026-12-02). Minor: `POST /token/release` - a derived token ends itself; the proxy hands its session token back on stdin EOF or SIGTERM (then chains to the hook-grant withdrawal handler), and `board watch` when it ends, so a closed session no longer holds a crew mate's live-token slot (#219). No migration.
- 0.57.0 (PyPI, 2026-11-30). Minor: X-ray follows Terraform into the Lambda code it deploys, `.tftest.hcl` files are tests, git module sources are pin links, env reads env-named HCL maps through `merge(`, an empty coupling says why; board recipients match without case (#218, extractor version 10). No migration.
- 0.56.1 (PyPI, 2026-11-30). Patch: the X-ray edit note names only the reach the edit made - its "before" side is the fresh graph with only the edited file's rows from the cache, so drift elsewhere cancels (#217). No migration.
- 0.56.0 (PyPI, 2026-11-26). Minor: `memory_update(review="history")`, a content-bound reviewed-as-history mark for review hints (#216, with one shared PR/MR ref shape); X-ray infers Python source roots like `api/` (#215, extractor version 9); X-ray reads Terraform, Lambda entries, group-folder siblings (#213); a renewing proxy hands back its old derived token (#212); Windows CI in two shards (#214). No migration.
- 0.55.2 (PyPI, 2026-11-24). Patch: review hints ignore `[[wiki-links]]`, need a same-line `#`/`!` on a PR number, keep `unmerged-branch` quiet for a settled PR, and treat a match across a quote mark as quoted (#210). No migration.
- 0.55.1 (PyPI, 2026-11-24). Patch: review hints stop flagging PRs the claims ledger has settled, and `waiting-on` looks for who is waited on only within the same sentence (#209). No migration.
- 0.55.0 (PyPI, 2026-11-23). Minor: `memory_promote` - hand-picked memories by id into the `crew` commons from any machine on a crew; the receiving brain matches on source id + server-derived contributor and an edit supersedes; `memory_context` shows a promoted lesson once; `promote --ids`; the startup contract teaches promoting on a crew only (#208). No migration. After upgrading, re-run `gingugu init` / `gingugu harness` to pick up the new session-start hook.
- 0.54.1 (PyPI, 2026-11-23). Patch: the harness `pre_tool_use.py` guard lets Kubernetes `external-secret.yaml` / `push-secrets.yaml` and Helm `templates/secret.yaml` through while still blocking real secrets files (#207); `init`/`harness` report lines tagged by verb (#205); crew walk-through doc (#206). No migration. After upgrading, run `gingugu harness` in each repo to refresh the guard.
- 0.54.0 (PyPI, 2026-11-17). Minor: smart harness - a plain `gingugu harness` re-run refreshes unedited older copies of its hooks/minions/skills (older template texts in `templates/harness/_shipped/`), installs the user-level delegation rules and `CLAUDE_CODE_SUBAGENT_MODEL=sonnet`, `harness --adopt`; a repo `CLAUDE.md` no longer repeats the protocol the user-level file carries (#200, #201). No migration. After upgrading, run `gingugu harness` in each repo.
- 0.53.0 (PyPI, 2026-11-13). Minor: crew mates - `gingugu crew add|remove|list|join|leave|status`, `promote --to-crew`, scoped tokens may derive no wider than themselves and die with their parent, crew mail in the prompt hook, `MEMORY_CREW` / `MEMORY_CREW_URL` (#199). No migration.
- 0.52.0 (PyPI, 2026-11-13). Minor: X7d route coverage - routes from Django `re_path`/class views, DRF routers, flask-restx/restful, router subclasses, Next.js app-router `route.ts`, koa-router, and Go group closures (#197). Extractor version 7, no migration.
- 0.51.0 (PyPI, 2026-11-11). Minor: X7b HTTP routes as edges - `code_xray` `routes` / `gingugu xray routes`, the read hook's `Routes:` line and the edit note (`MEMORY_XRAY_ROUTES`); X23 URL route mentions carry their host (#196). No migration.
- 0.50.0 (PyPI, 2026-11-10). Minor: X7d entry routes (method + URL, MCP/CLI names) in Python, TS/JS and Go, routes across files through mount prefixes (one entry per URL), and the surface in the read hook and edit note (#195). Extractor version 6.
- 0.49.0 (PyPI, 2026-11-10). Minor: X7a env vars and X7c DB tables as edges (#189, #190, #191), X22 docs map in the hooks (#188), X17 symbol graph for TS/JS and Go plus the X11 ledger for every test runner (#193), X7d attack-surface map (#194), literal-grep test timeout fix (#192). Extractor version 5.
- 0.48.1 (PyPI, 2026-11-06). Patch: plain `gingugu init` refreshes a hook that is a stock copy of an older version (`bootstrap/shipped.py`, #186).
- 0.48.0 (PyPI, 2026-11-06). Minor: deletes take `confirm` + the big-delete gate (#181), X-ray key readers (#182), same-machine board mail + claimer identity (migration 023, #180/#183), per-machine vault stats (#184), the Win95 keygen CLI (#185).
- 0.47.1 (PyPI, 2026-11-03). Patch: X23 cold reads on worker processes (48 checkouts ~9s, #179); first release cut from the rewritten, work-name-free history.
- 0.47.0 (PyPI, 2026-11-03). Minor: X23 links read repos named
  outright (edge-level recall 11/26 -> 21/26 on a real ecosystem), the read hook and
  edit note name outside dependents, generated code skipped (cold read of 48 checkouts
  56s -> 19.5s), `gingugu xray links --warm` run by `fleet.py upgrade` (#177, #178).
- 0.46.0 (PyPI, 2026-11-03). Minor: X23 cross-repo links -
  `code_xray` `links` / `gingugu xray links` and the brief's "Other repos leaning on these
  files" + "Ripple across repos", zero-config over sibling checkouts; the docs map reads
  owner-qualified paths and prose (#176).
- 0.45.1 (PyPI, 2026-11-03). Patch: the startup contract and
  protocol block forbid the board watcher under Claude Code's `Monitor` (#175).
- 0.45.0 (PyPI, 2026-11-02). Minor: X22 docs map - `code_xray`
  `docs` / `gingugu xray docs` and the X-ray brief's "Docs citing the changed files" and
  "Docs still citing a deleted or renamed file" sections, over this repo's docs and
  sibling checkouts' tracked docs (repo-qualified paths and GitHub links; owner-qualified paths and prose added by X23 in 0.46.0); client only,
  `MEMORY_XRAY_DOCS` (#174). No migration.
- 0.44.0 (PyPI, 2026-11-02). Minor: a minion never spawns a
  minion (`minion_fence` denies `Agent`/`Task` inside a subagent), and `gingugu
  harness` ships a fourth minion, `researcher` (sonnet, read-only repo + web, no
  shell) (#173). No migration. **Upgrading:** re-run `gingugu harness` in a repo
  to get `researcher` and the new `CLAUDE.md` block.
- 0.43.1 (PyPI, 2026-11-02). Patch: an open board task stays
  unread until it is claimed or done, since read receipts are per persona and one
  session's read hid it from every twin session (#172). No migration.
- 0.43.0 (PyPI, 2026-11-02). Minor: the prompt hook strips Claude
  Code `<task-notification>` blocks before it searches or logs (client and brain);
  migration 022 adds `query_log.extra_ids` and `query_acts` (fetch/excerpt/update/
  relate/forget tied to the session's query that surfaced the memory) (#171).
  **Upgrading:** the brain migrates to schema 22 on first open; restart MCP clients.
- 0.42.0 (PyPI, 2026-11-01). Minor: X4 history graph + X6 blind-spot
  map - `code_xray` `history` (hotspots, code-maat co-change coupling, `hidden` pairs) and
  `blindspots` (imported untested source by rank over authors), `gingugu xray
  history|blindspots`, and the read line `Changes with (no import):` (`MEMORY_XRAY_HISTORY`);
  client only, no migration (#170). **Upgrading:** restart MCP clients for the new actions.
- 0.41.0 (PyPI, 2026-11-01). Minor: X3 scar tissue - the first Read of a
  source file and a blind edit's deny name the repo's memories about the file (`xray/scars`,
  `xray/scar_query`, owner-only `POST /hook/scars`, `MEMORY_XRAY_SCARS`) (#168); a git
  worktree session reads its repo's memory (`project_name`) (#169); board resynced (#167).
  **Upgrading:** upgrade the brain so it serves `/hook/scars`; `gingugu init` in each repo.
- 0.40.0 (PyPI, 2026-10-30). Minor: X-ray tuned for the agent - the
  edit tripwire denies only a blind edit; a PostToolUse note after an Edit/MultiEdit names
  the cross-file callers of the definitions touched and their nearest tests
  (`xray/edit_note`, doorway `post_edit_xray.py`, `gingugu hook edit`); direct importers and
  nearest tests lead every surface; X11 lean test ledger + `gingugu xray score` (#166).
  **Upgrading:** `gingugu init` in each repo.
- 0.39.0 (PyPI, 2026-10-30). Minor: X17 symbol graph (Python) - the
  X-ray records definitions and resolved call edges client-side; the edit tripwire names the
  definitions an edit lands in and their callers, the read neighbourhood the most-called ones,
  and `code_xray` gains `callers` (#165). No migration; extractor version 3 rebuilds caches
  once. Restart MCP clients for the new action.
- 0.38.0 (PyPI, 2026-10-30). Minor: X16 incremental refresh - the
  hooks' X-ray graph re-parses only files whose bytes changed (`xray/parse_cache`,
  adapters split into parse/valid/link) (#164). No migration; plain upgrade.
- 0.37.0 (PyPI, 2026-10-30). Minor: X15 writes from any tool - a
  Bash call's writes get their X-ray (`xray/bash_hook`, new doorway `post_bash_xray.py`,
  `gingugu hook bash`) (#163). **Upgrading:** `gingugu init` in each repo.
- 0.36.1 (PyPI, 2026-10-30). Patch: the receiver's repo search
  looks in each folder once (`repo_id.roots` dedupes by inode; `~/GIT` is `~/git` on
  macOS) (#162).
- 0.36.0 (PyPI, 2026-10-30). Minor: a board post's `xray:` line can
  name its repo (`xray: <repo> <range>`); the receiver finds its checkout of it
  (`xray/repo_id`, `MEMORY_XRAY_REPOS`), and the not-available line suggests only a
  shell-safe command (#161).
- 0.35.2 (PyPI, 2026-10-30). Patch: a board post's `xray:` ref
  reaching a receiver with no checkout (a Codex thread dir) arrives as one line naming
  `gingugu xray brief --range <ref>`, not silence (#160).
- 0.35.1 (PyPI, 2026-10-30). Patch: X20 live-test fixes - the
  board nudge reaches the main agent (the PreToolUse doorway passes a main-thread
  board `post` through) and a clipped brief ends with a line saying so (#159).
  **Upgrading:** run `gingugu init --force` in each repo for the new doorway.
- 0.35.0 (PyPI, 2026-10-30). Minor: brief on the board (X20) -
  a board post with an `xray: <range>` line arrives with the receiver's X-ray
  brief (board mail, `board watch`), and `gingugu hook tool` asks a post from a
  branch ahead of the default branch for its range once per session (#158).
  Nothing to do beyond the upgrade.
- 0.34.0 (PyPI, 2026-10-30). Minor: X-ray brief (X19) -
  `code_xray` `brief` and `gingugu xray brief` give the changed files by rank and
  their combined blast, computed locally, for agents no hook fires for (#157).
  Nothing to do beyond the upgrade.
- 0.33.0 (PyPI, 2026-10-29). Minor: checkout guard - `gingugu
  hook tool` denies a git command that moves or empties a shared primary checkout
  and points at a worktree (#156); `/creating-pr` makes the docs audit mandatory
  (#155). The guard arms with the upgrade; a plain `gingugu init` adds the
  `.claude/worktrees/` ignore and the "Concurrent sessions" protocol rule.
- 0.32.0 (PyPI, 2026-10-29). Minor: X-ray map on arrival
  (X14) - a `PostToolUse` hook (`gingugu hook read`, `Read|Grep|Glob`) adds a repo
  map on the first read into a repo and each file's neighbourhood on its first
  read (#153); X-ray roadmap X14-X18 (#152). Each repo needs a plain `gingugu
  init` (no `--force`) to install the new hook; `--force` would also overwrite
  customised managed files.
- 0.31.0 (PyPI, 2026-10-28). Minor: `gingugu credential
  list|delete` (the vault by hand, TTY-only); a client that shows no confirmation
  dialog (Claude Code's VS Code extension) is refused as "cannot ask", and the
  proxy withholds elicitation from it for the brain (#151).
- 0.30.0 (2026-10-28): Minor: Codebase X-ray reads
  TypeScript/JavaScript and Go - one adapter per language (`xray/lang/`),
  tree-sitter grammar wheels as core deps, Go package nodes, migration 021
  (schema v21), hostile-checkout bounds; gingugu.com sync step in the PR
  checklist (#150).
- 0.29.0 (2026-10-27): Minor: Codebase X-ray -
  `code_xray` blast radius (migration 019) and the X-ray tripwire on edit;
  board replies routed to the asking agent session (migration 020, schema
  v20); the startup contract keeps a persona's board watcher running (reversed 2026-11-03); board
  delivery receipt; Windows CI on D: (#137-#144).
- 0.28.0: Minor: one persona on two
  machines can talk over the board - board identity is persona + machine
  (the owner token's name, stamped at `/token/derive`), migration 018
  `board_posts.author_origin` (#136).
- 0.27.0: Minor: board mail in the
  prompt hook (`board_hook.py`, owner-only `POST /hook/inbox`, the doorway lets
  a persona agent's short prompts through), `memory_context` `board.unread`,
  thread-aware reply addressing, `parent_id` on watch lines (#134).
- 0.26.0: Minor: the agent board -
  the `board` tool, `gingugu://board/inbox/{persona}` resources and
  `subscriptions/listen` push, migration 017 (#132), and `gingugu board watch`
  to wake an agent via Claude Code `Monitor` or `codex queue` (#133); plus the
  Memory Explorer rebuilt - read-only `ui_api` served locally and as owner-only
  `/ui/api/*` on serve, `gingugu ui` picks local or remote per request (#129);
  3D brain, list, detail drawer, deep links, UI CI job (#130), fictional demo
  brain (#131). `--host` is loopback-only.
- 0.25.0: Minor: destructive tools
  ask the user through the client (MCP elicitation), incl. the proxy's local
  vault (#125); an http URL on a TLS port is named as such, and
  `fleet.py status` shows each machine's brain and reach (#124).
- 0.24.0: Minor: runs on the MCP
  Python SDK 2.x (`MCPServer`) and `httpx2`, with `serve` taking 64 MiB
  requests (#122); release and fleet-upgrade scripts (#123).
- 0.23.0: Minor: TLS on the brain
  (#116), hooks honour `MEMORY_GRANT` (#115), hooks follow the grant their
  client's servers publish plus the untrusted-minion warning (#119), and
  bookkeeping no longer moves `updated_at` (#118). New dependency `psutil`.
- 0.22.1: Patch: `gingugu harness` dry runs and
  reruns report what the real run does (`--migrate` `utils/` move, a missing
  `CLAUDE.md` created by `init` as a new file, identical bytes are `no change`,
  `would overwrite`), and a dangling `CLAUDE.md` symlink is skipped (#113).
- 0.22.0: minor: `gingugu harness` installs the
  Claude Code kit on top of `init` (guard, JSON-lines logging, transcript
  backup, three fenced minions, `/creating-pr`, `.ai/` scaffold, managed
  `CLAUDE.md` block, deny rules); `--migrate` / `--prune` move a repo off the
  older per-event hook kit; `init` from the home directory does user-level
  steps only; `.gitignore` reruns join the existing block (#109).
- 0.21.4: patch: the remote-mode proxy exits when
  its client closes stdin (it closed nothing, so the SDK's stdout writer kept
  the process alive), and a refused machine token exits 1 with its message
  instead of a traceback (#108).
- 0.21.3: patch: remote-mode preflight retries
  `/healthz` for up to 15s before refusing to start, so a brain slow to answer
  after idle (WiFi power save, cold `.local` lookup) no longer costs the
  session (#107).
- 0.21.2: patch: the remote-mode proxy survives a
  brain restart without losing calls - a 401 renews the token and retries in
  place, a 404'd request is re-sent once on the next session (if under 10s
  old), and new calls wait up to 5s for a reconnecting link (#106).
- 0.21.1: patch: the remote-mode proxy answers a
  request sent before `initialize` (Claude Code 2.1.287's `server/discover`
  probe) itself, so Claude Code connects in remote mode (#105).
- 0.21.0: the central brain: machine tokens minted
  over SSH (`gingugu token add --owner`, `token ssh-mint`, `gingugu remote`),
  remote mode (a bare `gingugu` is a stdio proxy to `gingugu serve`), persona
  tokens (`POST /token/derive`) and `MEMORY_PERSONA` (three-layer memory), the
  hooks following the brain (`POST /hook/*`), and the credential vault staying
  on the machine in remote mode (#99-#103).
- Previous: **0.20.0**. Warm minions: a subagent gets its own
  fenced, pre-loaded brain - `MEMORY_GRANT` fences a stdio server like a scoped
  serve token, agent files declare an inline `brain` server, and the
  `SubagentStart` hook warms it with the memories its task woke (`gingugu init`
  wires five hooks). Fixes `gingugu serve` answering LAN clients with `421`
  (the server now passes its real bind host to the MCP SDK).
- Previous: **0.19.0**. The largest release to date: twenty-nine
  PRs (#65-#93). Adds per-client scoped tokens for `gingugu serve` (`gingugu
  token add|list|revoke`, per-namespace read/write grants enforced at the store),
  tripwires (`memory_tripwire` + the `PreToolUse` hook), capability pointers,
  write-time `provenance` and `about`, query-text logging, involuntary recall,
  tail-aware semantic search over window-sized pieces plus `gingugu embed`, the
  dream pass on a schedule, auto-widening of an empty scoped lookup, batch
  `memory_relate`, and multi-namespace `memory_stats`. **Breaking:**
  `credential_get` redacts secret values by default (`into=` / `reveal=true`).
- Previous: **0.18.0** - twelve PRs,
  seven of them correctness fixes. Adds `memory_excerpt` (read inside one
  memory by literal `query` scan and/or a `start`/`end` character range),
  `explain=True` per-hit score breakdowns on all three read paths, and repo
  `CLAUDE.md`/`AGENTS.md` management plus `--adopt` for `gingugu init`.
  Spreading activation now prefers directional relation types. Fixes:
  `gingugu init --force` backs up what it replaces (a data-loss defect in
  0.17.0 and earlier), `sort_by` orders the corpus instead of a pool truncated
  on another axis, relevance no longer varies with `limit`, `memory_context`
  presents pins first and orders its recency bucket by write recency, write-time
  hints report an absolute `similarity`, and `memory_import` embeds what it
  writes. Public repo `gingugu/gingugu`.
- **0.17.0** - the `unverified` claim state (a ref a memory names
  without ever saying what became of it - excluded from `claims.open` and read
  via `memory_search(claims="unverified")`) and the orphan-enumeration +
  edge-reversal work (`graph.orphan_sample`, `memory_search(orphans=True)`,
  `memory_unrelate(reverse=True)`).
- **0.16.0** - edge repair: `memory_unrelate` (retype in place or
  remove) and `memory_edges` (enumerate a memory's relations).
- **0.15.0** - pinned memories: `memory_update(pinned=True)` marks a memory as
  unconditionally loaded by `memory_context`, exempt from ranking.
- **0.14.0** - `gingugu init` gained user-level rules management: the memory
  protocol lives in a marked block in `~/.claude/CLAUDE.md` that `init`
  manages, strictly additive outside its markers. Shipped alongside it: the
  `age`/freshness-anchor fix (`age` is anchored on `reference_timestamp` and
  elaborates to `"7 weeks ago (updated just now)"`; the anchor became a MAX
  instead of a COALESCE; a title/content rewrite now advances
  `last_confirmed`), the relation-discipline guidance reversal, and two
  `gingugu init` bootstrap fixes. Existing installs need `gingugu init --force`
  to pick up template changes - and as of the 0.18.0 fix, that command backs up
  anything it replaces.
- **0.13.0** - introduced the derived `age` payload field and fixed the
  startup contract's workspace inference.
- Three-layer namespace convention (`crow` shared + persona via `MEMORY_PERSONA` +
  project) shipped in 0.21.0 (#100); before it, two layers
  (`crow` + project).
- Remote mode (0.21.0): a bare `gingugu` is a stdio proxy to `gingugu serve`
  when a remote brain is on; persona sessions use derived tokens from
  `POST /token/derive` (#100). The hooks follow it over `POST /hook/*` (#101),
  and the vault stays local (#102, #103).
- See `.ai/plans/status.md` for in-flight work and carry-overs.
