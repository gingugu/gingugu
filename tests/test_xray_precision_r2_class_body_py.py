"""Precision round 2, D2 follow-up (main-thread spec from the per-unit blind check).

Starting a class view at its view methods lost what the class BODY does. A DRF ViewSet
or Django view with no own handler methods is served by inherited actions that read the
class attributes: ``queryset = Model.objects.all()`` (and ``serializer_class``) ARE the
data access. Blind check rows (paperless-ngx, all graded "the sink is real"):
``/workflow_actions/{pk}/`` (documents/views.py:5440 ``WorkflowAction.objects.all()``),
``/processed_mail/`` (paperless_mail/views.py:218), ``/mail_rules/{pk}/`` (:249),
``/saved_views/`` (documents/views.py:2976 ``select_related``).

Rule: a class entry starts at its view methods AND its own class-body scope. Guards: a
helper method's sink is still not on any path; a view method still reaches its own sink.
"""

from __future__ import annotations

import pytest

from tests.test_xray_precision_r2_class_view_py import _reach, env  # noqa: F401

ALL = "django.db.models.Manager.all"
FILTER = "django.db.models.Manager.filter"

FILES = {
    "docs/__init__.py": "",
    "site/__init__.py": "",
    "docs/models.py": "from django.db import models\nclass Rule(models.Model):\n    pass\n",
    "docs/views.py": (
        "from rest_framework.viewsets import ModelViewSet\n"
        "from rest_framework.generics import GenericAPIView\n"
        "from docs.models import Rule\n"
        "class RuleViewSet(ModelViewSet):\n"
        "    queryset = Rule.objects.all()\n"
        "    def helper(self):\n"
        "        return Rule.objects.filter(x=1)\n"
        "class RuleView(GenericAPIView):\n"
        "    queryset = Rule.objects.all()\n"
        "    def get(self, request):\n"
        "        return Rule.objects.filter(y=2)\n"
    ),
    "site/urls.py": (
        "from django.urls import path\n"
        "from rest_framework.routers import DefaultRouter\n"
        "from docs.views import RuleViewSet, RuleView\n"
        "router = DefaultRouter()\n"
        "router.register(r'rules', RuleViewSet)\n"
        "urlpatterns = [path('one/', RuleView.as_view())]\n"
    ),
}


def _sinks(rows) -> set[str]:
    return {s for s, _, _ in rows}


@pytest.mark.usefixtures("env")
def test_a_viewset_with_only_a_class_body_queryset_reaches_it(tmp_path):
    r = _reach(tmp_path, FILES)
    lists = [k for k in r if k and k.rstrip("/").endswith("rules")]
    assert lists, r.keys()
    for k in lists:
        assert ALL in _sinks(r[k]), (k, r[k])


@pytest.mark.usefixtures("env")
def test_guard_a_helper_method_is_still_off_the_path(tmp_path):
    r = _reach(tmp_path, FILES)
    for k, rows in r.items():
        if k and "rules" in k:
            assert FILTER not in _sinks(rows), (k, rows)


@pytest.mark.usefixtures("env")
def test_an_as_view_class_reaches_its_body_and_its_view_method(tmp_path):
    r = _reach(tmp_path, FILES)
    (k,) = [k for k in r if k and k.rstrip("/").endswith("one")]
    assert {ALL, FILTER} <= _sinks(r[k]), r[k]
