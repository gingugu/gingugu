"""Links sort strongest kind first: a pin before a ci checkout, docs and mentions.

Vesper, 0.57.0: in `this_leans_on` the module pins sorted after docs and mention
links (the kind sorted alphabetically), so a 15-row page showed 2 of the pins.
"""

from __future__ import annotations

from gingugu.xray.links import model, tool


def _link(kind: str, certain: bool = True) -> model.Link:
    return model.Link("me", "x.tf", 1, "them", None, kind, "k", certain=certain)


def test_a_pin_outranks_every_other_kind():
    kinds = ["mention", "docs", "cite", "ci", "pin", "deploy"]
    ranked = sorted((_link(k) for k in kinds), key=tool._rank)
    assert [lk.kind for lk in ranked] == ["pin", "ci", "deploy", "cite", "docs", "mention"]


def test_certainty_still_comes_before_kind():
    ranked = sorted([_link("pin", certain=False), _link("mention")], key=tool._rank)
    assert [lk.kind for lk in ranked] == ["mention", "pin"]


def test_every_link_kind_has_a_rank():
    assert set(tool.KIND_ORDER) == set(model.LINK_KINDS)
