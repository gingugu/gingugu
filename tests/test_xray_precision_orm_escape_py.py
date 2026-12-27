"""Precision round, cause (a) rule 4: SQLAlchemy statement and mapper builders do not
escape a class (fixtures and rules 1-3: test_xray_precision_escape_py).

``select(ApiToken)`` (dify service_api_authorization.py:57-60) and
``orm.relationship(IngredientFoodModel)`` (mealie shopping_list.py:78) hand a model
class to SQLAlchemy, which reads its mapping and never instantiates it or calls its
methods. Today both count as escapes, so the class node gains an edge to every method
(``authorize > ApiToken > ApiToken.generate_api_key``;
``get_repositories > ShoppingListItem > IngredientFoodModel > IngredientFoodModel.__init__``).
Rule: a class handed to ``select``/``insert``/``update``/``delete``/``relationship``/
``aliased`` does not escape - for reach or for ``unused``.
"""

from __future__ import annotations

from tests.test_xray_precision_escape_py import DIFY, EXECUTE, _reach, _sym, _through

# --- rule 4: SQLAlchemy statement and mapper builders do not escape a class ----------


def test_a_class_in_select_does_not_escape():
    sym = _sym(DIFY)
    assert ("app/models.py", "ApiToken") not in sym.escapes
    assert ("app/models.py", "App") not in sym.escapes


def test_authorize_does_not_reach_methods_of_the_model_it_selects():
    r = _reach(DIFY)
    assert not _through(r["/auth"], "ApiToken.generate_api_key"), r["/auth"]


def test_guard_authorize_still_reaches_its_own_execute():
    r = _reach(DIFY)
    assert (EXECUTE, ("auth", "authorize")) in r["/auth"]


MEALIE = {
    "app/__init__.py": "",
    "app/models.py": (
        "from sqlalchemy import orm\n"
        "from sqlalchemy.orm import Session\n"
        "class Household:\n    pass\n"
        "class IngredientFoodModel:\n"
        "    def __init__(self, session: Session, name):\n"
        "        self.households = session.query(Household).all()\n"
        "class ShoppingListItem:\n"
        "    food = orm.relationship(IngredientFoodModel, uselist=False)\n"
    ),
    "app/repos.py": (
        "from app.models import ShoppingListItem\n"
        "class Repo:\n"
        "    def __init__(self, session, model):\n"
        "        self.session, self.model = session, model\n"
        "def get_repositories(session):\n"
        "    return Repo(session, ShoppingListItem)\n"
    ),
    "app/api.py": (
        "from fastapi import FastAPI\n"
        "from app.models import IngredientFoodModel\n"
        "from app.repos import get_repositories\n"
        "app = FastAPI()\n"
        "@app.get('/about')\n"
        "def about():\n"
        "    return get_repositories(None)\n"
        "@app.post('/foods')\n"
        "def create_food(session, name):\n"
        "    return IngredientFoodModel(session, name)\n"
    ),
}


def test_a_relationship_declaration_does_not_escape_the_related_class():
    sym = _sym(MEALIE)
    assert ("app/models.py", "IngredientFoodModel") not in sym.escapes


def test_an_entry_does_not_reach_the_init_of_a_relationship_target():
    r = _reach(MEALIE)
    assert not _through(r["/about"], "IngredientFoodModel.__init__"), r["/about"]


def test_guard_constructing_the_model_still_reaches_its_init():
    r = _reach(MEALIE)
    assert any("IngredientFoodModel.__init__" in via for _, via in r["/foods"]), r["/foods"]
