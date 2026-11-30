"""Terraform -> the Lambda code it deploys, and ``.tftest.hcl`` -> the module it tests.

**Lambda.** A function's ``.tf`` file leans on the Python file its ``handler``
names (``module``, not certain: a convention, not an import), so blast on that
code - or on anything it imports - reaches the Terraform that ships it. Never the
reverse: a change to ``variables.tf`` changes no Python. The code is found by:

- ``filename = data.archive_file.N.output_path`` with ``N``'s ``source_dir``
  (``handler = "app.main.handler"`` -> ``<dir>/app/main.py``) or ``source_file``;
- terraform-aws-modules/lambda's ``source_path`` (a directory, or a ``.py`` file);
- a package named only by its zip (``s3_key``, ``key``, ``filename``,
  ``local_existing_package``): ``event_router.zip`` -> the one file in the repo
  ending ``event_router/handler.py``, resolved after every language has landed,
  and dropped (unresolved) when none or several match.

Paths are relative to the ``.tf`` file's directory, ``${path.module}`` and
``${path.root}`` included; a path built from anything else is not followed. A
``runtime`` that is not Python follows nothing.

**Tests** (developer.hashicorp.com/terraform/language/tests): ``.tftest.hcl``
files in a module's directory or its ``tests/`` subdirectory test that module, so
each is a test node leaning on the module's package. Test files are not members
of any module and never make ``tests/`` a package.
"""

from __future__ import annotations

import subprocess

from gingugu.xray import lang
from gingugu.xray.extract import EXTRACTOR_VERSION, extract
from gingugu.xray.lang.terraform import ADAPTER
from tests.xray_lang_fixtures import edge, edges, node, run_adapter


def run(sources: dict[str, str]):
    return run_adapter(ADAPTER, sources, {})


ARCHIVE_DIR = """\
data "archive_file" "router" {
  type        = "zip"
  source_dir  = "${path.module}/../../src/router"
  output_path = "${path.module}/router.zip"
}
resource "aws_lambda_function" "router" {
  function_name = "router"
  filename      = data.archive_file.router.output_path
  handler       = "app.main.lambda_handler"
  runtime       = "python3.12"
}
"""


def test_archive_source_dir_and_handler_name_the_python_file():
    res = run({"infra/tf/lambda.tf": ARCHIVE_DIR})
    e = edge(res, "infra/tf/lambda.tf", "src/router/app/main.py")
    assert e.kind == "module" and e.certain is False


def test_the_archive_may_be_declared_in_another_file_of_the_module():
    lam, arc = ARCHIVE_DIR.split("resource", 1)
    res = run({"tf/archive.tf": lam.replace("../../", "../"), "tf/lambda.tf": "resource" + arc})
    assert ("tf/lambda.tf", "src/router/app/main.py") in edges(res)


def test_archive_source_file_is_the_code():
    text = (
        'data "archive_file" "f" {\n  source_file = "${path.module}/fn/handler.py"\n}\n'
        'resource "aws_lambda_function" "f" {\n'
        "  filename = data.archive_file.f.output_path\n"
        '  handler  = "handler.lambda_handler"\n}\n'
    )
    assert ("tf/main.tf", "tf/fn/handler.py") in edges(run({"tf/main.tf": text}))


def test_lambda_module_source_path_directory_or_file():
    text = (
        'module "a" {\n  source = "terraform-aws-modules/lambda/aws"\n'
        '  handler = "index.handler"\n  source_path = "../src/a"\n}\n'
        'module "b" {\n  source = "terraform-aws-modules/lambda/aws"\n'
        '  handler = "b.handler"\n  source_path = "${path.module}/../src/b.py"\n}\n'
    )
    got = edges(run({"tf/main.tf": text}))
    assert ("tf/main.tf", "src/a/index.py") in got
    assert ("tf/main.tf", "src/b.py") in got


S3_MODULE = """\
module "lambda_router" {
  source         = "git::https://github.com/acme/aws-terraform-module-lambda.git?ref=abc"
  handler        = "handler.lambda_handler"
  create_package = false
  s3_existing_package = {
    bucket = data.aws_s3_bucket.artifacts.id
    key    = "realtime/lambdas/${var.git_sha}/event_router.zip"
  }
}
"""


def test_a_zip_name_alone_is_a_suffix_target_for_extract_to_resolve():
    assert ("infra/lambda-router.tf", "**/event_router/handler.py") in edges(
        run({"infra/lambda-router.tf": S3_MODULE})
    )


def test_s3_key_on_the_resource_too():
    text = (
        'resource "aws_lambda_function" "x" {\n  s3_bucket = "b"\n'
        '  s3_key = "builds/normalizer.zip"\n  handler = "handler.lambda_handler"\n}\n'
    )
    assert ("t.tf", "**/normalizer/handler.py") in edges(run({"t.tf": text}))


def test_not_followed_without_a_handler_for_other_runtimes_or_templated_paths():
    no_handler = ARCHIVE_DIR.replace('  handler       = "app.main.lambda_handler"\n', "")
    node_rt = ARCHIVE_DIR.replace("python3.12", "nodejs20.x")
    templated = ARCHIVE_DIR.replace("../../src/router", "${var.src}")
    zip_templated = S3_MODULE.replace("event_router.zip", "${var.name}.zip")
    for text in (no_handler, node_rt, templated, zip_templated):
        got = edges(run({"tf/x.tf": text}))
        assert not [d for _, d in got if d.endswith(".py")], text


def test_a_path_leaving_the_repo_is_not_followed():
    text = ARCHIVE_DIR.replace("../../src/router", "../../../../outside")
    assert not [d for _, d in edges(run({"tf/x.tf": text})) if d.endswith(".py")]


def test_parse_round_trips_and_valid_rejects_a_bad_lambda_row():
    import json

    raw = ADAPTER.parse("x.tf", ARCHIVE_DIR.encode())
    assert ADAPTER.valid(json.loads(json.dumps(raw)))
    assert not ADAPTER.valid({**raw, "lambdas": [[1, 2]]})
    assert not ADAPTER.valid({**raw, "archives": "x"})


# --- terraform test ----------------------------------------------------------


MAIN = 'variable "name" {}\nresource "aws_s3_bucket" "b" {\n  bucket = var.name\n}\n'
TEST = 'run "bucket" {\n  command = plan\n  assert {\n    condition = true\n  }\n}\n'


def test_tftest_files_are_claimed_and_are_tests():
    assert ".tftest.hcl" in ADAPTER.extensions
    assert lang.for_path("mod/tests/a.tftest.hcl") is ADAPTER
    assert lang.is_test("mod/tests/a.tftest.hcl") is True
    assert lang.is_test("mod/main.tf") is False


def test_a_test_in_tests_leans_on_the_parent_module_and_is_no_member():
    res = run({"mod/main.tf": MAIN, "mod/tests/b.tftest.hcl": TEST, "mod/c.tftest.hcl": TEST})
    assert node(res, "mod/tests/b.tftest.hcl").is_test is True
    assert node(res, "mod/tests/b.tftest.hcl").is_entry is False
    assert ("mod/tests/b.tftest.hcl", "terraform:mod") in edges(res)
    assert ("mod/c.tftest.hcl", "terraform:mod") in edges(res)
    assert ("terraform:mod", "mod/c.tftest.hcl") not in edges(res)
    assert "terraform:mod/tests" not in {f.path for f in res.files}


def test_a_test_with_no_module_beside_it_leans_on_nothing():
    res = run({"lonely/tests/a.tftest.hcl": TEST})
    assert edges(res) == set()


# --- end to end: extract resolves the suffix and blast finds the tests --------


def _git_repo(tmp_path, files: dict[str, str]):
    for rel, text in files.items():
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    return tmp_path


def test_extract_resolves_a_unique_suffix_and_drops_an_ambiguous_one(tmp_path):
    repo = _git_repo(
        tmp_path,
        {
            "infra/lambda-router.tf": S3_MODULE,
            "infra/lambda-norm.tf": S3_MODULE.replace("event_router", "normalizer"),
            "src/lambdas/event_router/handler.py": "from src.shared import schemas\n",
            "src/lambdas/normalizer/handler.py": "x = 1\n",
            "old/normalizer/handler.py": "x = 2\n",
            "src/shared/schemas.py": "X = 1\n",
            "src/shared/__init__.py": "",
            "src/__init__.py": "",
        },
    )
    out = extract(repo)
    got = {(e.src, e.dst) for e in out.edges}
    assert ("infra/lambda-router.tf", "src/lambdas/event_router/handler.py") in got
    assert not [d for s, d in got if s == "infra/lambda-norm.tf" and d.endswith(".py")]
    assert not [d for _, d in got if d.startswith("**/")]
    assert EXTRACTOR_VERSION >= 10


def _blast(out, seed: str) -> dict:
    from gingugu.xray import rank

    files = {f.path: f.is_test for f in out.files}
    links = [rank.Link(e.src, e.dst, e.certain) for e in out.edges]
    hidden = {f.path for f in out.files if f.kind == "package"}
    return rank.blast([seed], files, links, {}, hidden=hidden)


def test_blast_from_shared_code_reaches_the_terraform_and_a_tf_file_finds_its_tests(tmp_path):
    repo = _git_repo(
        tmp_path,
        {
            "infra/lambda-router.tf": S3_MODULE,
            "infra/variables.tf": 'variable "git_sha" {}\n',
            "infra/tests/router.tftest.hcl": TEST,
            "src/lambdas/event_router/handler.py": "from src.shared import schemas\n",
            "src/shared/schemas.py": "X = 1\n",
            "src/shared/__init__.py": "",
            "src/__init__.py": "",
        },
    )
    out = extract(repo)
    code = {r["path"] for r in _blast(out, "src/shared/schemas.py")["code"]}
    assert "infra/lambda-router.tf" in code
    tf = _blast(out, "infra/variables.tf")
    assert {r["path"] for r in tf["tests"]} == {"infra/tests/router.tftest.hcl"}
    assert not [r for r in tf["code"] if r["path"].endswith(".py")]  # never the reverse
