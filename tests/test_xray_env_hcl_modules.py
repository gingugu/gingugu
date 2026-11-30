"""The HCL env reader, past the provider's own ``environment`` block.

Measured on a real Terraform repo (six Lambdas, every name a false "never set
here"): the functions are built by a wrapper module, so the names are set in a
module input, ``environment_variables = merge(local.lambda_common_env, {...})``,
and the common ones in a ``locals`` map in another file. Two rules cover it:

- A block opens on any key whose name contains ``env`` (``environment``,
  ``environment_variables`` - terraform-aws-modules/lambda's input -
  ``lambda_common_env``), with or without ``merge(`` before its first bracket.
- Parentheses nest like braces inside a block, so ``merge(`` spanning lines
  keeps every map it wraps inside the block.

Only UPPER_CASE keys are names, so a map named for env that holds anything else
records nothing. Names and lines only, never a value.
"""

from __future__ import annotations

from gingugu.xray import env_hcl, env_map

ROUTER = """\
module "lambda_router" {
  source  = "git::https://github.com/acme/aws-terraform-module-lambda.git?ref=abc"
  handler = "handler.lambda_handler"
  environment_variables = merge(local.lambda_common_env, {
    EVENT_QUEUE_URL         = aws_sqs_queue.events.url
    ATHENA_WORKGROUP        = module.athena.workgroup
    ROUTER_METRIC_NAMESPACE = "Realtime/Router"
  })
  timeout = 30
  NOT_ENV = "outside the block"
}
"""

LOCALS = """\
locals {
  name_prefix = "rt"
  lambda_common_env = { LOG_LEVEL = "INFO", ENVIRONMENT = local.env, AWS_PARTITION = local.p }
  tags = { Owner = "x", TEAM_NAME = "y" }
}
"""


def names(text: str) -> list[str]:
    return [n for n, _ in env_hcl.sets(text)]


def test_a_module_environment_variables_input_wrapped_in_merge():
    assert env_hcl.sets(ROUTER) == [
        ("EVENT_QUEUE_URL", 5),
        ("ATHENA_WORKGROUP", 6),
        ("ROUTER_METRIC_NAMESPACE", 7),
    ]


def test_a_locals_map_named_for_env_sets_its_keys_and_other_maps_do_not():
    assert names(LOCALS) == ["LOG_LEVEL", "ENVIRONMENT", "AWS_PARTITION"]


def test_merge_spanning_lines_keeps_every_wrapped_map_inside():
    text = (
        'resource "aws_lambda_function" "f" {\n'
        "  environment {\n"
        "    variables = merge(\n"
        "      local.common,\n"
        '      { A_ONE = "1" },\n'
        "      var.extra != null ? { A_TWO = var.extra } : {},\n"
        "    )\n"
        "  }\n"
        "  AFTER_BLOCK = 1\n"
        "}\n"
    )
    assert names(text) == ["A_ONE", "A_TWO"]


def test_env_merge_on_one_line_with_the_brace_later():
    text = 'module "m" {\n  container_env = merge(local.base, { B_ONE = "x" })\n  B_TWO = 1\n}\n'
    assert names(text) == ["B_ONE"]


def test_a_reference_to_an_env_map_opens_nothing():
    text = 'module "m" {\n  environment_variables = local.lambda_common_env\n  C_ONE = 1\n}\n'
    assert names(text) == []


def test_an_env_named_key_with_a_scalar_value_opens_nothing():
    text = 'variable "environment" {\n  type = string\n}\nD_ONE = 1\n'
    assert names(text) == []


def test_a_parenthesis_in_a_string_never_opens_or_closes():
    text = (
        'module "m" {\n  environment_variables = {\n'
        '    E_ONE = "a)b"\n    E_TWO = "c(d"\n  }\n  E_THREE = 1\n}\n'
    )
    assert names(text) == ["E_ONE", "E_TWO"]


def test_a_long_env_named_identifier_scans_quickly():
    import time

    text = "  " + "env" * 50_000 + " = {\n" + ("x" * 100 + "\n") * 1000
    start = time.perf_counter()
    env_hcl.sets(text)
    assert time.perf_counter() - start < 1.0


def test_the_env_map_retires_entries_cached_by_the_old_rules():
    assert env_map._spec().version >= 1
