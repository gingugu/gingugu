"""X7a, self-test E1/E2: env reads through a constant or a same-file helper, and
names only tests touch.

Found on gingugu itself (bench/xray): ``config.py`` reads through ``_env_bool("X")``
and ``confirm.py`` through ``ENV = "X"; os.environ.get(ENV)``, and both came back
"never read here". A Python file gets an AST pass on top of the regexes:

- a module-level ``NAME = "LITERAL"`` makes ``environ.get(NAME)``, ``getenv(NAME)``,
  ``environ[NAME]`` (and the set forms) a read (set) of LITERAL, at the line of NAME;
- a function of the same file whose body reads ``environ.get(p)``/``getenv(p)``/
  ``environ[p]`` with one of its own parameters ``p`` is a wrapper: a bare call
  ``wrapper("LITERAL", ...)`` or ``self.wrapper(...)``/``cls.wrapper(...)`` with that
  argument (positional or by keyword) is a read of LITERAL; a wrapper calling a
  wrapper with its own parameter is a wrapper too;
- an attribute call ``x.wrapper(...)`` on anything else is NOT a read (``d.get("X")``
  on a dict must never count), and a file that does not parse adds nothing.

A name whose every read and set is in test files is a fixture, not a finding: the
no-files answer leaves it out of ``names`` and counts it in ``totals.tests_only``.
"""

from __future__ import annotations

import pytest

from gingugu.xray import env_scan, env_tool
from tests.test_xray_edit_hook import _repo


def _reads(text: str, rel: str = "pkg/cfg.py"):
    return env_scan.scan_text(rel, text)[0]


def test_a_constant_name_is_read_through_environ_get_and_getenv():
    text = (
        "import os\n"
        'ENV = "MEMORY_CONFIRM_DESTRUCTIVE"\n'
        "OTHER = 'GINGUGU_TEST_SHARD'\n"
        "def off():\n"
        '    return os.environ.get(ENV, "")\n'
        "def shard():\n"
        "    return os.getenv(OTHER)\n"
    )
    assert ("MEMORY_CONFIRM_DESTRUCTIVE", 5) in _reads(text)
    assert ("GINGUGU_TEST_SHARD", 7) in _reads(text)


def test_a_constant_name_is_set_through_the_set_forms():
    text = 'import os\nK = "APP_MODE"\nos.environ[K] = "x"\nos.environ.setdefault(K, "y")\n'
    sets = env_scan.scan_text("a.py", text)[1]
    assert ("APP_MODE", 3) in sets and ("APP_MODE", 4) in sets
    assert ("APP_MODE", 3) not in _reads(text, "a.py")


def test_a_same_file_wrapper_call_is_a_read_of_its_literal():
    text = (
        "import os\n"
        "def _env_bool(name: str, default: bool = False) -> bool:\n"
        "    raw = os.environ.get(name)\n"
        "    return raw == '1'\n"
        "def _env_float(name, default):\n"
        "    return float(os.environ[name])\n"
        "def _env_int(key, default):\n"
        "    return int(os.getenv(key) or default)\n"
        "A = _env_bool('MEMORY_EMBEDDINGS_ENABLED', default=True)\n"
        "B = _env_float(\n    'MEMORY_RECALL_HOOK_BAR', 0.5\n)\n"
        "C = _env_int(key='MEMORY_AUTO_CONTEXT_LIMIT', default=10)\n"
    )
    reads = _reads(text)
    assert ("MEMORY_EMBEDDINGS_ENABLED", 9) in reads
    assert ("MEMORY_RECALL_HOOK_BAR", 11) in reads
    assert ("MEMORY_AUTO_CONTEXT_LIMIT", 13) in reads


def test_a_wrapper_of_a_wrapper_and_a_method_wrapper_count():
    text = (
        "import os\n"
        "def _raw(n):\n    return os.environ.get(n)\n"
        "def _flag(n):\n    return _raw(n) == '1'\n"
        "class Cfg:\n"
        "    def _get(self, n):\n        return os.getenv(n)\n"
        "    def load(self):\n        return self._get('CFG_PATH')\n"
        "X = _flag('FEATURE_ON')\n"
    )
    reads = _reads(text)
    assert ("FEATURE_ON", 11) in reads
    assert ("CFG_PATH", 10) in reads


def test_an_attribute_call_on_another_object_is_never_a_read():
    text = (
        "import os\n"
        "def get(name):\n    return os.environ.get(name)\n"
        "d = {}\n"
        "x = d.get('NOT_AN_ENV')\n"
        "y = other.get('ALSO_NOT')\n"
    )
    names = {n for n, _ in _reads(text)}
    assert "NOT_AN_ENV" not in names and "ALSO_NOT" not in names


def test_a_lowercase_or_computed_argument_is_ignored_and_bad_syntax_adds_nothing():
    ok = "import os\ndef g(n):\n    return os.getenv(n)\ng('lower')\ng(PREFIX + 'X')\n"
    assert _reads(ok) == []
    assert _reads("def (:\n  os.environ.get('LITERAL_STILL')\n") == [("LITERAL_STILL", 2)]


def test_a_name_read_twice_on_one_line_is_listed_once():
    text = 'import os\nK = "DUP_NAME"\nv = os.environ.get(K) or os.environ.get("DUP_NAME")\n'
    assert _reads(text).count(("DUP_NAME", 3)) == 1


FIXTURE_FILES = {
    "app/settings.py": 'import os\nDB = os.environ["DB_URL"]\n',
    "deploy/compose.yml": "services:\n  app:\n    environment:\n      DB_URL: x\n",
    "tests/test_settings.py": (
        "def test_x(monkeypatch):\n"
        '    monkeypatch.setenv("KRAKEN_TOKEN", "t")\n'
        '    monkeypatch.setenv("DB_URL", "sqlite://")\n'
        "    import os\n"
        '    assert os.environ.get("NEVER_SET_ANYWHERE") is None\n'
    ),
}


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_path / "x.db"))
    monkeypatch.delenv("MEMORY_XRAY_ENV", raising=False)


def test_names_only_tests_touch_are_counted_not_listed(tmp_path, env):
    repo = _repo(tmp_path, FIXTURE_FILES)
    out = env_tool.answer(str(repo))
    names = {r["name"]: r for r in out["names"]}
    assert "KRAKEN_TOKEN" not in names and "NEVER_SET_ANYWHERE" not in names
    assert names["DB_URL"]["flag"] is None  # set in compose, read in source
    assert out["totals"]["tests_only"] == 2
    assert "2 names only tests touch" in out["text"]


def test_a_named_test_file_still_reports_its_own_names(tmp_path, env):
    repo = _repo(tmp_path, FIXTURE_FILES)
    out = env_tool.answer(str(repo), "tests/test_settings.py")
    f = out["files"][0]
    assert {s["name"] for s in f["sets"]} == {"KRAKEN_TOKEN", "DB_URL"}


def test_a_long_wrapper_chain_stops_at_the_depth_cap():
    from gingugu.xray import env_py

    # Defined callers-first, each pass learns one hop: the worst case for the fixpoint.
    chain = ["import os"] + [f"def w{i}(n):\n    return w{i - 1}(n)" for i in range(39, 0, -1)]
    chain += ["def w0(n):\n    return os.getenv(n)"]
    chain += ["A = w3('NEAR_NAME')", "B = w39('FAR_NAME')"]
    reads = {n for n, _ in env_py.scan("\n".join(chain) + "\n")[0]}
    assert "NEAR_NAME" in reads and "FAR_NAME" not in reads
