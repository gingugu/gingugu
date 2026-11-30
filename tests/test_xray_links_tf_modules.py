"""X23: a Terraform module sourced from git is a pin on that repo, at its ``ref``.

``module "x" { source = "git::https://github.com/acme/mod.git?ref=v1.2.0" }``
leans on what ``acme/mod`` ships, exactly as a ``git+https://...@ref`` line in
``requirements.txt`` does, so it is the same fact: ``REPO_DEP`` keyed
``owner/name`` with the ``ref`` as its detail (``pin`` in a link, ``unpinned``
when there is no ref). Forms Terraform accepts (developer.hashicorp.com
modules/sources, go-getter README): ``git::https://``, ``git::ssh://``,
scp-style ``git@host:owner/name``, the ``github.com/owner/name`` shorthand, a
``//subdir`` and query parameters beside ``ref`` (``depth``). A registry or
local source is not a repo pin. Read from ``.tf`` and ``.hcl`` (Terragrunt's
``terraform { source = ... }``) files.
"""

from __future__ import annotations

import pytest

from gingugu.xray.links import mentions
from gingugu.xray.links.model import REPO_DEP


def pins(text: str, path: str = "main.tf") -> set[tuple[str, str]]:
    return {(f.key, f.detail) for f in mentions.extract({path: text}) if f.kind == REPO_DEP}


def module(source: str) -> str:
    return f'module "x" {{\n  source = "{source}"\n  name   = "y"\n}}\n'


@pytest.mark.parametrize(
    "source, want",
    [
        ("git::https://github.com/acme/vending.git?ref=v1.2.0", ("acme/vending", "v1.2.0")),
        (
            "git::https://github.com/acme/vending.git?ref=51d462976d84fdea54b47d80dcabbf680badcdb8",
            ("acme/vending", "51d462976d84fdea54b47d80dcabbf680badcdb8"),
        ),
        ("git::ssh://git@github.com/acme/vending.git?ref=main", ("acme/vending", "main")),
        ("git@github.com:acme/vending.git?ref=v2", ("acme/vending", "v2")),
        ("github.com/acme/vending?ref=v3", ("acme/vending", "v3")),
        ("git::https://github.com/acme/vending.git//modules/vpc?ref=v4", ("acme/vending", "v4")),
        ("git::https://github.com/acme/vending.git?depth=1&ref=v6", ("acme/vending", "v6")),
        ("git::https://gitlab.example.com/grp/vending.git?ref=v7", ("grp/vending", "v7")),
    ],
)
def test_a_git_module_source_is_a_pin_at_its_ref(source, want):
    assert pins(module(source)) == {want}


def test_no_ref_is_a_pin_with_no_detail():
    assert pins(module("git::https://github.com/acme/vending.git")) == {("acme/vending", "")}


@pytest.mark.parametrize(
    "source",
    [
        "./modules/vpc",
        "../shared",
        "terraform-aws-modules/vpc/aws",
        "app.terraform.io/acme/vpc/aws",
        "s3::https://s3.amazonaws.com/bucket/vpc.zip",
        "https://example.com/vpc-module.zip",
        "git::https://github.com/${var.org}/vending.git?ref=v1",
    ],
)
def test_local_registry_archive_and_templated_sources_are_not_pins(source):
    assert pins(module(source)) == set()


def test_the_line_is_the_source_line():
    facts = [f for f in mentions.extract({"main.tf": module(
        "git::https://github.com/acme/vending.git?ref=v1"
    )}) if f.kind == REPO_DEP]  # fmt: skip
    assert [f.line for f in facts] == [2]


def test_terragrunt_hcl_sources_count_too():
    text = 'terraform {\n  source = "git::git@github.com:acme/vending.git//vpc?ref=v9"\n}\n'
    assert pins(text, "live/prod/terragrunt.hcl") == {("acme/vending", "v9")}


def test_a_commented_source_is_not_a_pin():
    text = '# source = "git::https://github.com/acme/old.git?ref=v0"\n' + module(
        "git::https://github.com/acme/vending.git?ref=v1"
    )
    assert pins(text) == {("acme/vending", "v1")}


def test_source_in_other_file_types_is_not_read_as_a_module():
    assert pins(module("git::https://github.com/acme/vending.git?ref=v1"), "notes.py") == set()
