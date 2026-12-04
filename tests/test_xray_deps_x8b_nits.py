"""X8b: two X8a nits.

A requirements file is dev by a whole word in its name, never a substring
("requirements-latest.txt" is not a test file, "requirements-docker.txt" not
docs). A build tool's own config file (``vite.config.ts``) is not source, so it
does not make a dev dependency load-bearing; an app's ``app.config.ts`` is source.
"""

from __future__ import annotations

import pytest

from gingugu.xray import dep_scan, dep_tool


def _dev(filename: str) -> bool:
    (d,) = dep_scan.declared({filename: b"requests>=2\n"})
    return d.dev


@pytest.mark.parametrize(
    "filename",
    [
        "requirements-dev.txt",
        "requirements_dev.txt",
        "requirements-development.txt",
        "requirements-test.txt",
        "requirements_tests.txt",
        "requirements-testing.txt",
        "requirements-lint.txt",
        "requirements-ci.txt",
        "requirements-docs.txt",
        "requirements.dev.txt",
        "requirements-dev-py311.txt",
    ],
)
def test_a_dev_word_in_the_name_makes_requirements_dev(filename):
    assert _dev(filename) is True


@pytest.mark.parametrize(
    "filename",
    [
        "requirements.txt",
        "requirements-latest.txt",  # "test" inside a word
        "requirements-docker.txt",  # "doc" inside a word
        "requirements-prod.txt",
        "requirements-contest.txt",
        "requirements-devices.txt",  # "dev" inside a word
    ],
)
def test_a_substring_does_not_make_requirements_dev(filename):
    assert _dev(filename) is False


@pytest.mark.parametrize(
    "path",
    [
        "vite.config.ts",
        "ui/vite.config.mts",
        "ui/vitest.config.ts",
        "web/webpack.config.js",
        "jest.config.cjs",
        "eslint.config.mjs",
        "rollup.config.js",
        "postcss.config.cjs",
        "tailwind.config.ts",
        "playwright.config.ts",
        "tests/test_app.py",
        "ui/src/App.test.ts",
    ],
)
def test_tests_and_build_tool_configs_are_not_source(path):
    assert dep_tool.is_source(path) is False


@pytest.mark.parametrize(
    "path",
    ["src/app.ts", "ui/src/app.config.ts", "app/config.py", "src/vite.ts", "next.ts"],
)
def test_app_code_is_source(path):
    assert dep_tool.is_source(path) is True
