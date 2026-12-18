"""Precision round, Go routes: gitea's registration forms X-ray reads as nothing.

8 of the 19 wrong ``unserved`` rows (blind sample 2026-12-18) are gitea routes that
are served; X-ray never read the registration. Measured on 998bae1 with
``golang.ADAPTER.parse`` (each form below returns no entry, or one without its prefix):

1. **``Combo``**: ``m.Combo(path).Get(h).Post(h2)...`` (gitea ``modules/web.Router``)
   registers ``path`` once per chained verb; ``Combo("")`` is the group prefix itself.
   The entry's line is the ``Combo`` call's; methods are the chained verbs
   (``Get Post Put Patch Delete Head Options``), joined ``|`` in that order of
   appearance. Each verb's handler is its LAST argument (middleware first).
   (61a4479e6d54 ``/{userid}/edit``, 46e28342bd7b ``/user/keys``, 4f18bd4e66a3,
   577defc2ffb0, 203b03cc0c6e ``/forks``, afa54f34803d ``Combo("")``)
2. **``Methods``**: ``m.Methods("HEAD,GET", "/archive/*", mw..., h)`` registers its
   SECOND argument for every comma-separated method of its first. (86378d9cf95b)
3. **A closure held in a variable** carries the prefix of the group it is CALLED in,
   not the one it is defined in: ``addX := func() { m.Group("/scoped", func() {
   m.Post("/add", h) }) }`` called inside ``m.Group("/admin/actions", func() { addX()
   })`` is ``POST /admin/actions/scoped/add``. Called in two groups, it answers at
   both URLs. Passed by name as a group's body, ``m.Group("/actions", addX, mw)``, it
   is the same. With the router as a parameter, ``addAct := func(m *Router, ...) {...}``
   called ``addAct(m, ...)`` in a group, the parameter carries that group's prefix.
   (0137b74d6279, 90c341c13275)

A ``Methods`` whose path is not a literal is an entry with route "", as for the verbs.

Guards: a ``Combo`` with no verb chained registers nothing; a closure variable never
called keeps today's (definition-site) routes, so nothing is lost.
"""

from __future__ import annotations

import json

from gingugu.xray.lang import golang

A = golang.ADAPTER


def _routes(body: str) -> list[tuple[str, str]]:
    """(method, route) per entry of ``func setup(m *Router)`` with ``body``, sorted."""
    src = f"package x\n\nfunc setup(m *Router) {{\n{body}}}\n"
    raw = A.parse("a.go", src.encode())
    assert A.valid(json.loads(json.dumps(raw)))
    return sorted((r[8], r[9]) for r in raw["sym"]["entries"])


def _handled(body: str) -> list[tuple[str, str, str]]:
    """(method, route, handler) per entry: a Combo's verbs each keep their own handler."""
    src = f"package x\n\nfunc setup(m *Router) {{\n{body}}}\n"
    raw = A.parse("a.go", src.encode())
    assert A.valid(json.loads(json.dumps(raw)))
    return sorted((r[8], r[9], f"{r[3]}.{r[4]}" if r[4] else r[3]) for r in raw["sym"]["entries"])


# --- 1. Combo ------------------------------------------------------------------------


def test_combo_registers_its_path_for_every_chained_verb() -> None:
    body = (
        'm.Group("/user", func() {\n'
        '\tm.Group("/keys", func() {\n'
        '\t\tm.Combo("").Get(user.ListMyPublicKeys).\n'
        "\t\t\tPost(bind(api.CreateKeyOption{}), user.CreatePublicKey)\n"
        '\t\tm.Combo("/{id}").Get(user.GetPublicKey).\n'
        "\t\t\tDelete(user.DeletePublicKey)\n"
        "\t})\n"
        "})\n"
    )
    # One entry per verb, each with its own handler: a combined "GET|POST" entry with
    # the first verb's handler would show POST /user/keys reaching ListMyPublicKeys.
    assert _handled(body) == [
        ("DELETE", "/user/keys/{id}", "user.DeletePublicKey"),
        ("GET", "/user/keys", "user.ListMyPublicKeys"),
        ("GET", "/user/keys/{id}", "user.GetPublicKey"),
        ("POST", "/user/keys", "user.CreatePublicKey"),
    ]


def test_combo_under_admin_users_edit() -> None:
    body = (
        'm.Group("/-/admin/users", func() {\n'
        '\tm.Get("/{userid}", admin.ViewUser)\n'
        '\tm.Combo("/{userid}/edit").Get(admin.EditUser).Post(admin.EditUserPost)\n'
        "})\n"
    )
    got = _handled(body)
    assert ("GET", "/-/admin/users/{userid}/edit", "admin.EditUser") in got
    assert ("POST", "/-/admin/users/{userid}/edit", "admin.EditUserPost") in got
    assert not any(m == "GET|POST" for m, _, _ in got), got


def test_guard_a_combo_with_no_verb_registers_nothing() -> None:
    assert _routes('c := m.Combo("/x")\n_ = c\n') == []


# --- 2. Methods ----------------------------------------------------------------------


def test_methods_registers_its_second_argument_for_each_method() -> None:
    body = (
        'm.Group("/repos/{username}/{reponame}", func() {\n'
        '\tm.Methods("HEAD,GET", "/archive/*", reqRepoReader(unit.TypeCode), repo.GetArchive)\n'
        "})\n"
    )
    assert _routes(body) == [("HEAD|GET", "/repos/{username}/{reponame}/archive/*")]


def test_methods_with_a_path_that_is_no_literal_is_an_entry_with_no_route() -> None:
    # the verbs' rule for a name first argument (route_gaps_go), one argument later
    assert _routes('m.Methods("GET", archivePath, repo.GetArchive)\n') == [("GET", "")]


# --- 3. closures held in variables ---------------------------------------------------


def test_a_closure_variable_takes_the_prefix_of_the_group_it_is_called_in() -> None:
    body = (
        "addScoped := func() {\n"
        '\tm.Group("/scoped-workflows", func() {\n'
        '\t\tm.Post("/add", shared.ScopedWorkflowAdd)\n'
        "\t})\n"
        "}\n"
        'm.Group("/-/admin/actions", func() {\n'
        "\taddScoped()\n"
        "})\n"
        'm.Group("/org/{org}/settings/actions", func() {\n'
        "\taddScoped()\n"
        "})\n"
    )
    assert _routes(body) == [
        ("POST", "/-/admin/actions/scoped-workflows/add"),
        ("POST", "/org/{org}/settings/actions/scoped-workflows/add"),
    ]


def test_a_closure_variable_passed_by_name_as_a_group_body() -> None:
    body = (
        "addOwner := func() {\n"
        '\tm.Get("/runners", shared.Runners)\n'
        "}\n"
        'm.Group("/actions", addOwner, actions.MustEnableActions)\n'
    )
    assert _routes(body) == [("GET", "/actions/runners")]


def test_a_closure_variable_handed_the_router_takes_the_callers_group() -> None:
    body = (
        "addActions := func(m *Router, act shared.ActionsAPI) {\n"
        '\tm.Group("/actions", func() {\n'
        '\t\tm.Get("/variables", act.ListVariables)\n'
        "\t})\n"
        "}\n"
        'm.Group("/orgs/{org}", func() {\n'
        "\taddActions(m, org.NewAction())\n"
        "})\n"
    )
    assert _routes(body) == [("GET", "/orgs/{org}/actions/variables")]


def test_guard_a_closure_variable_never_called_keeps_its_own_routes() -> None:
    body = 'addX := func() {\n\tm.Post("/add", h)\n}\n_ = addX\n'
    assert _routes(body) == [("POST", "/add")]
