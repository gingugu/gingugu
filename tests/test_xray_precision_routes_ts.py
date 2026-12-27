"""Precision round, TS routes: an Express path array registers every path in it.

Flowise ``routes/feedback/index.ts``: ``router.post(['/', '/:id'], handler)``, mounted
``router.use('/feedback', feedbackRouter)`` under ``app.use('/api/v1', ...)``. Measured
on 998bae1: the array form registers nothing (a string first argument does), so
``/api/v1/feedback`` and ``/api/v1/node-icon/*`` were reported unserved though served.
(0495d03c541f, f7f577ddd916)

Rule: an HTTP verb whose first argument is an array literal registers one entry per
string-literal element (Express ``app.METHOD(path[], ...)``), at most
``surface_route_py.MAX_PATHS`` per call, in element order, each rooted, normalized
and prefixed as a single string path would be. A non-literal element is skipped.

Guards: a string first argument is unchanged; an array of only non-literals registers
nothing; an array of 10,000 literals is bounded.
"""

from __future__ import annotations

import json

from gingugu.xray.lang import typescript

A = typescript.ADAPTER


def _routes(src: str) -> list[tuple[str, str]]:
    raw = A.parse("r.ts", src.encode())
    assert A.valid(json.loads(json.dumps(raw)))
    return [(r[8], r[9]) for r in raw["sym"]["entries"]]


def _linked(files: dict[str, str]) -> list[tuple[str, str]]:
    sym = A.extract({k: v.encode() for k, v in files.items()}, {}).symbols
    return sorted((e.method, e.route) for e in sym.entries if e.kind == "http")


HEAD = "import express from 'express'\nconst router = express.Router()\n"


def test_an_array_of_paths_registers_each_path() -> None:
    src = (
        HEAD
        + "router.post(['/', '/:id'], feedback.create)\nrouter.get(['/', '/:name'], icons.get)\n"
    )
    assert _routes(src) == [("POST", "/"), ("POST", "/:id"), ("GET", "/"), ("GET", "/:name")]


def test_an_array_route_under_two_mounts_end_to_end() -> None:
    files = {
        "src/routes/feedback/index.ts": HEAD
        + "router.post(['/', '/:id'], h)\nexport default router\n",
        "src/routes/index.ts": HEAD
        + "import feedbackRouter from './feedback'\n"
        + "router.use('/feedback', feedbackRouter)\nexport default router\n",
        "src/index.ts": "import express from 'express'\nimport api from './routes'\n"
        "const app = express()\napp.use('/api/v1', api)\n",
    }
    # each element mounts exactly as the same string path does today
    assert _linked(files) == [("POST", "/api/v1/feedback/"), ("POST", "/api/v1/feedback/:id")]


def test_a_non_literal_element_is_skipped() -> None:
    assert _routes(HEAD + "router.get([BASE, '/x'], h)\n") == [("GET", "/x")]


def test_guard_a_string_path_is_unchanged() -> None:
    assert _routes(HEAD + "router.get('/one', h)\n") == [("GET", "/one")]


def test_guard_an_array_of_only_non_literals_registers_nothing() -> None:
    assert _routes(HEAD + "router.get([A, B], h)\n") == []


def test_a_huge_array_is_bounded() -> None:
    from gingugu.xray import surface_route_py

    many = ", ".join(f"'/p{i}'" for i in range(10_000))
    got = _routes(HEAD + f"router.get([{many}], h)\n")
    assert 1 <= len(got) <= surface_route_py.MAX_PATHS
