"""Helpers (a routes repo) that the X-ray integration tests share.
The tests of X-ray itself live in the gingugu-xray repository."""

FILES = {
    "backend/__init__.py": "",
    "backend/app.py": (
        "from fastapi import FastAPI\n"  # 1
        "app = FastAPI()\n"  # 2
        "\n"  # 3
        "@app.get('/api/users/{user_id}')\n"  # 4
        "def user(user_id): ...\n"  # 5
        "\n"  # 6
        "@app.post('/api/users')\n"  # 7
        "def make(): ...\n"  # 8
        "\n"  # 9
        "@app.get('/api/users')\n"  # 10
        "def users(): ...\n"  # 11
    ),
    "web/src/api.ts": (
        "export const one = (id) => fetch(`/api/users/${id}`)\n"  # 1
        "export const all = () => fetch('/api/users')\n"  # 2
        "export const gone = (id) => fetch(`/api/users/${id}/avatar`)\n"  # 3
        "export const gh = 'https://github.com/api/users/7'\n"  # 4
    ),
    "tests/test_app.py": (
        "@app.get('/api/fake')\n"  # 1: a test's route serves nothing
        "def fake(): ...\n"  # 2
        "def test_users(client):\n"  # 3
        "    client.get('/api/users')\n"  # 4
    ),
}
