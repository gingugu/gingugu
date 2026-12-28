"""Helpers (a dependency reach repo) that the X-ray integration tests share.
The tests of X-ray itself live in the gingugu-xray repository."""

from tests.xray_helpers_deps import UV_LOCK

CLIENT = (
    "import os\n"  # 1
    "import subprocess\n"  # 2
    "import requests\n"  # 3
    "\n"  # 4
    'TOKEN = os.environ["API_TOKEN"]\n'  # 5
    "\n"  # 6
    "def fetch(url):\n"  # 7
    '    subprocess.run(["true"])\n'  # 8
    '    return requests.get(url, headers={"t": TOKEN})\n'  # 9
    "\n"  # 10
    "def save(db):\n"  # 11
    '    db.execute("INSERT INTO users VALUES (1)")\n'  # 12
    "\n"  # 13
    "@app.get('/health')\n"  # 14
    "def health():\n"  # 15
    '    return "ok"\n'  # 16
)

FILES = {
    "pyproject.toml": ('[project]\nname = "app"\ndependencies = ["requests>=2", "typer"]\n'),
    "uv.lock": UV_LOCK,
    "app/__init__.py": "",
    "app/client.py": CLIENT,
    "app/server.py": (
        "from app.client import fetch\n"  # 1
        "from app.store import Store\n"  # 2
        "\n"  # 3
        "@app.get('/pull')\n"  # 4
        "def pull(url):\n"  # 5
        "    return fetch(url)\n"  # 6
        "\n"  # 7
        "@app.get('/items')\n"  # 8
        "def items(db):\n"  # 9
        "    return Store(db).all()\n"  # 10
    ),
    "app/store.py": (
        "class Store:\n"
        "    def __init__(self, db):\n"
        "        self.db = db\n"
        "    def all(self):\n"
        "        return self.db.execute('SELECT * FROM users')\n"
    ),
    "app/cli.py": "import typer\n\ndef main():\n    return typer.Typer()\n",
    "db/schema.sql": "CREATE TABLE users (id INTEGER);\n",
    "tests/test_client.py": "import requests\n\ndef test_x():\n    assert requests\n",
}
