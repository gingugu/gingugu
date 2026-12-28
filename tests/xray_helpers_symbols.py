"""Helpers (a symbols repo) that the X-ray integration tests share.
The tests of X-ray itself live in the gingugu-xray repository."""

SYM = {
    "pkg/__init__.py": "",
    "pkg/core.py": (
        "def f():\n"  # 1
        "    return 1\n"  # 2
        "\n"  # 3
        "class Store:\n"  # 4
        "    def save(self):\n"  # 5
        "        return f()\n"  # 6
        "\n"  # 7
        "def unused():\n"  # 8
        "    pass\n"  # 9
    ),
    "pkg/svc.py": (
        "from pkg.core import f, Store\n\n"
        "def serve():\n    return f()\n\n"
        "def keep(s: Store):\n    s.save()\n"
    ),
    "pkg/cli.py": "from pkg import svc\n\ndef main():\n    svc.serve()\n",
    "pkg/lone.py": "def a():\n    return b()\n\ndef b():\n    return 1\n",
    "tests/test_svc.py": "from pkg import svc\n\ndef test_serve():\n    svc.serve()\n",
}
