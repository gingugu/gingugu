"""Helpers (an env var repo) that the X-ray integration tests share.
The tests of X-ray itself live in the gingugu-xray repository."""

FILES = {
    "app/settings.py": (
        "import os\n"
        'DB = os.environ["DB_URL"]\n'
        'DEBUG = os.getenv("APP_DEBUG", "0")\n'
        'MODE = os.environ.get("RUN_MODE")\n'
        "name = os.getenv(dynamic)\n"
    ),
    "web/client.ts": (
        "const k = process.env.API_KEY;\n"
        'const h = process.env["API_HOST"];\n'
        "const v = import.meta.env.VITE_FLAG;\n"
    ),
    "cmd/main.go": (
        "package main\n"
        'import "os"\n'
        'func main() { _ = os.Getenv("GO_PORT"); _, _ = os.LookupEnv("GO_HOST") }\n'
    ),
    "docker-compose.yml": (
        "services:\n"
        "  web:\n"
        "    image: x\n"
        "    environment:\n"
        "      - DB_URL=postgres://u:pw@db/x\n"
        "      - UNUSED_SET=1\n"
        "  worker:\n"
        "    environment:\n"
        "      RUN_MODE: worker\n"
    ),
    "k8s/deploy.yaml": (
        "spec:\n"
        "  containers:\n"
        "    - name: app\n"
        "      env:\n"
        "        - name: API_HOST\n"
        "          value: h\n"
        "      image: y\n"
    ),
    ".github/workflows/ci.yml": (
        "jobs:\n"
        "  t:\n"
        "    env:\n"
        '      APP_DEBUG: "1"\n'
        "    steps:\n"
        "      - run: echo hi\n"
    ),
    "Dockerfile": "FROM x\nENV GO_PORT=8080\nARG BUILD_REV\n",
    ".env.example": "API_KEY=changeme\n# COMMENTED=1\nexport VITE_FLAG=1\n",
    ".env": "SECRET_ONLY_IN_DOTENV=hunter2\n",
    ".env.production": "PROD_ONLY=topsecret\n",
    "scripts/run.sh": 'export SCRIPT_SET=1\necho "${SCRIPT_READ:-x}"\n',
    "tests/test_settings.py": 'def t(monkeypatch):\n    monkeypatch.setenv("RUN_MODE", "t")\n',
}
