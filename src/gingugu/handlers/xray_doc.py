"""The ``code_xray`` tool description: what the agent reads to pick an action."""

DOC = """X-ray a repository's import graph (Python, TypeScript/JavaScript, Go, Rust,
Terraform): what a change reaches, and what the code leans on. Use before editing a file to see its
dependents and the tests to run.

Actions: "blast" (files: the files you are changing, comma-separated or a list;
returns every transitive importer, split into code and candidate tests, with hop
count and rank, paged by limit/offset), "overview" (top: the most load-bearing
files by directed PageRank, plus files no test or entry point reaches), "refresh"
(rebuild now, replacing a stored snapshot whose graph differs), "ingest" (payload:
a client-extracted graph; ``replace`` as refresh does), "brief" (a handoff: the changed
files by rank plus their combined blast, for ``range`` such as main..HEAD, the named
files, or the working tree; computed locally, nothing stored), "callers" (files: one
Python, TS/JS, Go or Rust file; symbol: a function, class or ``Class.method`` in it;
returns its direct callers and everything that reaches it by call, a lower bound;
computed locally),
"history" (from git log: hotspots by churn x rank x authors, and files that change
together, flagged ``hidden`` when neither imports the other; files: focus the pairs
on those files; computed locally), "blindspots" (imported source no test imports
or is named for, ordered by reach over the number of authors; computed locally),
"drift" (range: ``A..B`` compares merge-base(A, B) with B, a single ref compares it
with the working tree; what the change did to the architecture - new, broken and
grown load-time import cycles, files entering or leaving the top ranks, first
dependencies between areas, and edge, file and importer deltas; computed
locally from git objects, nothing checked out),
"docs" (files: which docs cite each file, in this repo and in sibling checkouts on
this machine, to re-read after a change; no files: the most cited files; computed
locally), "links" (the other checkouts on this machine that lean on this repo and
what it leans on, inferred from names the code already uses - hosts, routes,
images, packages, tables, CI checkouts, ``repo@sha`` cites, doc prose - each with
the file and line that shows it, certain or flagged why not; files: who outside
leans on those files, through their importers, and the ripple across repos;
computed locally), "env" (files: the env vars each file reads, with where each is
set, and the ones it sets, with who reads them; no files: every name, the ones read
but never set here or set but never read here first; computed locally), "tables"
(files: the DB tables each file uses and where each is defined or dropped, and the
ones it defines or drops with who else uses them; no files: every table, the ones
used but defined nowhere here or dropped but still used first; computed locally),
"deps" (files: the third-party packages each file imports and where each is declared;
no files: every package, the ones imported but declared nowhere, dev dependencies
that source imports, and declared-but-never-imported first; with symbol=<package>
(optionally python:/npm:/go:/rust: prefixed; not with files): what that package reaches if
compromised - its carriers, importing files, the entry points that reach them and the
sinks, env reads and tables inside; computed locally),
"routes" (files: the HTTP routes each file serves with who in this repo calls each,
and the calls it makes with what serves each; no files: every route by its callers,
calls served nowhere here first; computed locally),
"surface" (the attack-surface map: every entry point - route, MCP tool, CLI
command, task, AWS Lambda handler, Go main - with the sinks it reaches through the
call graph, command execution, eval, deserialisation, built SQL, file writes, secrets,
network, DB tables, most dangerous first with the shortest path, then the sinks
no entry reaches; a call into a dependency is followed into its installed copy
or sibling checkout and its sinks marked beyond; files: only entries in them or
reaching into them; computed locally), "variants" (the sibling checkouts that
are flavours of this one - same
name minus the last -segment - and how far each has drifted: changed lines over
lines across the files both track, the files that differ most, and the files only
one side tracks; files: restrict the comparison; computed locally),
"importers" (files: each file's direct importers and direct imports with kind and certainty,
from the snapshot like blast; names the snapshot lacks are listed as unknown), "unused"
(definitions outside tests that nothing calls and no code mentions by name, labelled dead,
tests only or maybe external, candidates to inspect not verdicts; files: only definitions
in them; computed locally).

``path`` is any directory in the git checkout (default: the working directory).
The snapshot is rebuilt automatically when the checkout's source content changed,
so results match the working tree (``freshness: current``); a ``fingerprint``
names one snapshot exactly (``exact``); with neither, the latest (``unknown``).
``namespace`` scopes it like a memory.
``summary=True`` keeps only an answer's scalars, totals, text, caveat, freshness and snapshot.
Results are import-based estimates; see ``caveat`` in each answer."""
