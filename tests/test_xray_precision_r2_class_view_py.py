"""Precision round 2, zero_reach (Python): a class handler named from another file.

5. **A class-based view's entry starts at the class, not at its view methods.** A Django
   ``path(..., View.as_view())`` / ``re_path`` or a DRF ``router.register(p, ViewSet)`` in
   urls.py names a class defined in views.py. ``surface_class_py.handler`` gives the
   class; ``surface_link.Linker.close`` (surface_link.py:123-129) resolves it to the CLASS
   node and starts reach there. A class node has no call edges to its own methods, so
   reach walks nothing and the entry "reaches no catalogued sink". (A class under a route
   decorator in its own file is expanded per view method by ``Views.decorated``; this is
   the cross-file case.)
   Row: a9c449bbba61 paperless-ngx ``/chat/`` (src/paperless/urls.py:214,
   ``ChatStreamingView.as_view()``): ``ChatStreamingView.post``
   (src/documents/views.py:2544) runs ``Document.objects.select_related(...).get(...)`` and
   ``Document.objects.filter(...)`` - catalogued ``django.db.models.Manager`` sinks.

Fix shape this pins: such an entry starts at the class's view methods (``as_view``: the
HTTP verbs of ``surface_catalog.PY_VIEW_METHODS``; ``register``: those plus the ViewSet
actions of that route - list: ``list``/``create``, detail: ``retrieve``/``update``/
``partial_update``/``destroy``) defined on the class or a repo base, never at its other
methods.

Guards: a view class with no view method reaches nothing, even when a helper method has a
sink; a helper the view method does not call is never on a path; a view method's sink
counts once.
"""

from __future__ import annotations

import pytest

from gingugu.xray import surface_tool
from tests.test_xray_edit_hook import _repo


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_path / "x.db"))


def _reach(tmp_path, files) -> dict[str, list[tuple[str, str, tuple[str, ...]]]]:
    """route -> [(sink, path:line, via)] over every entry."""
    out = surface_tool.answer(str(_repo(tmp_path, files)), None, 200)
    return {
        e["route"]: [(r["sink"], f"{r['path']}:{r['line']}", tuple(r["via"])) for r in e["reach"]]
        for e in out["entries"]
    }


FILES = {
    "docs/__init__.py": "",
    "site/__init__.py": "",
    "docs/models.py": "from django.db import models\nclass Document(models.Model):\n    pass\n",
    "docs/views.py": (
        "from rest_framework.generics import GenericAPIView\n"  # 1
        "from rest_framework.viewsets import ModelViewSet\n"
        "from docs.models import Document\n"
        "class ChatStreamingView(GenericAPIView):\n"
        "    def post(self, request, *args, **kwargs):\n"  # 5
        "        return Document.objects.get(id=request.data['id'])\n"  # 6
        "    def unused_helper(self):\n"
        "        return Document.objects.filter(x=9)\n"  # 8
        "class Base(GenericAPIView):\n"
        "    def get(self, request):\n"  # 10
        "        return Document.objects.filter(x=1)\n"  # 11
        "class Child(Base):\n"
        "    pass\n"
        "class Helpers(GenericAPIView):\n"
        "    def compute(self):\n"  # 15
        "        return Document.objects.filter(x=2)\n"  # 16
        "class DocViewSet(ModelViewSet):\n"
        "    def list(self, request):\n"  # 18
        "        return Document.objects.filter(y=1)\n"  # 19
        "    def helper(self):\n"
        "        return Document.objects.filter(y=2)\n"  # 21
        "    def retrieve(self, request, pk=None):\n"  # 22
        "        return Document.objects.get(pk=pk)\n"  # 23
    ),
    "site/urls.py": (
        "from django.urls import path, re_path\n"
        "from docs import views\n"
        "from docs.views import ChatStreamingView, Child, Helpers\n"
        "urlpatterns = [\n"
        "    re_path('^chat/', ChatStreamingView.as_view()),\n"
        "    path('mod/', views.ChatStreamingView.as_view()),\n"
        "    path('child/', Child.as_view()),\n"
        "    path('helpers/', Helpers.as_view()),\n"
        "]\n"
    ),
    "site/api.py": (
        "from rest_framework.routers import DefaultRouter\n"
        "from docs.views import DocViewSet\n"
        "router = DefaultRouter()\n"
        "router.register('docs', DocViewSet)\n"
    ),
}
GET = "django.db.models.Manager.get"
FILTER = "django.db.models.Manager.filter"


@pytest.mark.parametrize("route", ["/chat/", "/mod/"])
def test_an_as_view_entry_reaches_through_its_view_method(tmp_path, env, route):
    rows = _reach(tmp_path, FILES)[route]
    assert [(s, at) for s, at, _ in rows] == [(GET, "docs/views.py:6")]


def test_an_inherited_view_method_counts(tmp_path, env):
    rows = _reach(tmp_path, FILES)["/child/"]
    assert [(s, at) for s, at, _ in rows] == [(FILTER, "docs/views.py:11")]


@pytest.mark.parametrize(
    "route,want",
    [("/docs/", (FILTER, "docs/views.py:19")), ("/docs/{pk}/", (GET, "docs/views.py:23"))],
)
def test_a_registered_viewset_reaches_through_the_actions_of_its_route(tmp_path, env, route, want):
    """The list route serves ``list``/``create``, the detail route ``retrieve``/``update``/
    ``partial_update``/``destroy``: neither starts at the other's actions or at ``helper``."""
    rows = _reach(tmp_path, FILES)[route]
    assert [(s, at) for s, at, _ in rows] == [want]


def test_guard_a_view_class_with_no_view_method_reaches_nothing(tmp_path, env):
    assert _reach(tmp_path, FILES)["/helpers/"] == []
