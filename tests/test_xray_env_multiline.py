"""X7a: a read or set whose name is on a later line than the call.

Vesper, 0.57.0: BTFR_SNAPSHOT_STALE_THRESHOLD_DAYS reported "read by nowhere",
while src/lambdas/drift_detector/handler.py:112-114 read it as

    raw_x = os.environ.get(
        "BTFR_SNAPSHOT_STALE_THRESHOLD_DAYS", str(_DEFAULT)
    )

Black wraps exactly that shape once the line runs long. The name's own line is
the one reported.
"""

from __future__ import annotations

from gingugu.xray.env_scan import scan_text

VESPER = (
    "import os\n"
    "\n"
    "def threshold():\n"
    "    raw_x = os.environ.get(\n"
    '        "BTFR_SNAPSHOT_STALE_THRESHOLD_DAYS", str(_DEFAULT)\n'
    "    )\n"
    "    return int(raw_x)\n"
)


def test_a_get_with_the_name_on_the_next_line_is_a_read():
    reads, _ = scan_text("handler.py", VESPER)
    assert reads == [("BTFR_SNAPSHOT_STALE_THRESHOLD_DAYS", 5)]


def test_every_python_form_wraps():
    text = (
        "os.getenv(\n  'A_ONE'\n)\n"
        "os.environ[\n  'A_TWO'\n]\n"
        "monkeypatch.setenv(\n    'A_SET', 'x'\n)\n"
        "os.environ.setdefault(\n  'A_DEF', 'x')\n"
    )
    reads, sets = scan_text("t.py", text)
    assert reads == [("A_ONE", 2), ("A_TWO", 5)]
    assert sets == [("A_SET", 8), ("A_DEF", 11)]


def test_one_line_reads_are_not_counted_twice_and_stay_in_line_order():
    text = 'a = os.getenv("ONE_LINE")\nb = os.environ.get(\n  "WRAPPED"\n)\nc = os.getenv("LAST")\n'
    reads, _ = scan_text("x.py", text)
    assert reads == [("ONE_LINE", 1), ("WRAPPED", 3), ("LAST", 5)]


def test_js_and_go_wrap_too():
    assert scan_text("a.ts", "process.env[\n  'JS_NAME'\n]\n")[0] == [("JS_NAME", 2)]
    assert scan_text("a.go", 'os.Getenv(\n\t"GO_NAME",\n)\n')[0] == [("GO_NAME", 2)]


def test_an_assignment_after_a_wrapped_subscript_is_still_a_set():
    reads, sets = scan_text("x.py", "os.environ[\n  'SET_ME'\n] = 'v'\n")
    assert (reads, sets) == ([], [("SET_ME", 2)])
