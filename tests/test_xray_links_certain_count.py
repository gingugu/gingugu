"""The links header counts certain links over ALL links, not over the page shown.

Field report (Vesper, 0.59.0): "25 links, 3 certain" at limit=3 and "15 certain" at
limit=15 for the same repo - the count followed the page size, so it read as a
change in the data when only the limit had moved.
"""

from __future__ import annotations

from types import SimpleNamespace

from gingugu.xray.links import render, tool
from gingugu.xray.links.model import Link


def _links() -> list[Link]:
    out = [Link("me", f"a{i}.tf", 1, "dep", None, "module", "k") for i in range(5)]
    out += [Link("me", f"b{i}.tf", 1, "dep", None, "url", "k", certain=False) for i in range(3)]
    out += [Link("up", f"c{i}.py", 1, "me", None, "import", "k") for i in range(4)]
    out += [Link("up", "d.py", 1, "me", None, "url", "k", certain=False)]
    return out


def _build(limit: int) -> dict:
    eco = SimpleNamespace(me="me", repos=["me", "dep", "up"], partial={}, unscanned=[])
    res = SimpleNamespace(links=_links(), shared=[])
    return tool.build(eco, res, None, limit, drift_s=0)


def test_the_certain_count_is_over_every_link_whatever_the_page():
    for limit in (2, 20):
        data = _build(limit)
        assert data["this_leans_on_total"] == 8
        assert data["this_leans_on_certain"] == 5
        assert data["leaning_on_this_total"] == 5
        assert data["leaning_on_this_certain"] == 4
        text = render.text(data)
        assert "This repo leans on (8 links, 5 certain):" in text
        assert "leaning on this repo (5 links, 4 certain):" in text


def test_data_without_a_certain_total_still_renders_from_the_rows():
    data = _build(20)
    del data["this_leans_on_certain"], data["leaning_on_this_certain"]
    assert "This repo leans on (8 links, 5 certain):" in render.text(data)
