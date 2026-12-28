"""Helpers (lock file samples) that the X-ray integration tests share.
The tests of X-ray itself live in the gingugu-xray repository."""

UV_LOCK = """version = 1
requires-python = ">=3.11"

[[package]]
name = "app"
version = "0.1.0"
source = { editable = "." }
dependencies = [
    { name = "requests" },
    { name = "typer" },
]

[[package]]
name = "requests"
version = "2.32.3"
source = { registry = "https://pypi.org/simple" }
dependencies = [
    { name = "certifi" },
    { name = "idna" },
    { name = "urllib3" },
]

[[package]]
name = "typer"
version = "0.12.5"
source = { registry = "https://pypi.org/simple" }
dependencies = [
    { name = "click" },
    { name = "rich" },
]

[package.optional-dependencies]
all = [
    { name = "shellingham" },
]

[[package]]
name = "rich"
version = "13.7.1"
source = { registry = "https://pypi.org/simple" }
dependencies = [
    { name = "markdown-it-py" },
    { name = "pygments" },
]

[[package]]
name = "markdown-it-py"
version = "3.0.0"
source = { registry = "https://pypi.org/simple" }
dependencies = [
    { name = "mdurl" },
]
"""

UV_LEAVES = ["certifi", "idna", "urllib3", "click", "shellingham", "pygments", "mdurl"]
UV_LOCK += "".join(
    f'\n[[package]]\nname = "{n}"\nversion = "1.0.0"\nsource = {{ registry = "x" }}\n'
    for n in UV_LEAVES
)

PACKAGE_LOCK = {
    "name": "ui",
    "lockfileVersion": 3,
    "packages": {
        "": {"name": "ui", "dependencies": {"react": "^18"}, "devDependencies": {"vite": "^5"}},
        "packages/shared": {"name": "@ui/shared", "version": "0.0.1"},
        "node_modules/@ui/shared": {"resolved": "packages/shared", "link": True},
        "node_modules/react": {
            "version": "18.2.0",
            "dependencies": {"loose-envify": "^1.1.0", "scheduler": "^0.23.0"},
        },
        "node_modules/loose-envify": {"version": "1.4.0", "dependencies": {"js-tokens": "^4"}},
        "node_modules/js-tokens": {"version": "4.0.0"},
        "node_modules/scheduler": {
            "version": "0.23.0",
            "dependencies": {"loose-envify": "^1.1.0"},
        },
        "node_modules/vite": {
            "version": "5.0.0",
            "dev": True,
            "dependencies": {"esbuild": "^0.19"},
            "optionalDependencies": {"fsevents": "~2.3"},
        },
        "node_modules/vite/node_modules/js-tokens": {"version": "3.0.2"},
        "node_modules/esbuild": {"version": "0.19.0", "dev": True},
        "node_modules/@babel/core": {"version": "7.23.0"},
    },
}

GO_SUM = """github.com/gin-gonic/gin v1.9.1 h1:4idEAncQnU5cB7BeOkPtxjfCSye0AAm1R0RVIqJ+Jmg=
github.com/gin-gonic/gin v1.9.1/go.mod h1:hPrL7YrpYKXt5YId3A/Tnip5kqbEAP+KLuI3SUcPTeU=
github.com/google/uuid v1.6.0 h1:NIvaJDMOsjHA8n1jAhLSgzrAzy1Hgr+hNrb57e+94F0=
github.com/google/uuid v1.6.0/go.mod h1:TIyPZe4MgqvfeYDBFedMoGGpEw/LqOeaOT+nhxU+yHo=
github.com/old/thing v0.1.0/go.mod h1:zzz=
github.com/legacy/lib v2.0.0+incompatible h1:yyy=
"""
