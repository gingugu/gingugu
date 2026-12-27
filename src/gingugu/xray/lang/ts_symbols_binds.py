"""The TS/JS walk's binding and export records: imports, ``require`` and ``export``.

Split from ``ts_symbols_walk``: the methods of ``Binds`` fill ``self.binds`` (see the
walk's ``bind`` records) and ``self.exports`` (``export``), and ``_Records`` mixes them in.
"""

from __future__ import annotations

from .. import symbols_walk
from . import ts_parse
from .ts_symbols_types import text


def _spec(node) -> str:
    return ts_parse.string_value(node) if node is not None else ""


class Binds:
    binds: list[list]
    exports: list[list]

    @staticmethod
    def _require(value) -> str | None:
        if value is None or value.type != "call_expression":
            return None
        fn, args = value.child_by_field_name("function"), value.child_by_field_name("arguments")
        if fn is None or fn.type != "identifier" or text(fn) != "require" or args is None:
            return None
        first = next(iter(args.named_children), None)
        return _spec(first) if first is not None and first.type == "string" else None

    def _bind_require(self, name, spec: str) -> None:
        if name.type == "identifier":
            self.binds.append(["i", text(name), spec])
            return
        if name.type != "object_pattern":
            return
        for p in name.named_children:
            if p.type == "shorthand_property_identifier_pattern":
                self.binds.append(["f", text(p), spec, text(p)])
            elif p.type == "pair_pattern":
                key, val = p.child_by_field_name("key"), p.child_by_field_name("value")
                if val is not None and val.type == "identifier" and key is not None:
                    self.binds.append(["f", text(val), spec, text(key)])

    def imports(self, node) -> None:
        spec = _spec(node.child_by_field_name("source"))
        for clause in node.named_children:
            if clause.type == "import_require_clause":  # import x = require("m")
                name = next((c for c in clause.named_children if c.type == "identifier"), None)
                src = clause.child_by_field_name("source")
                if name is not None and src is not None:
                    self.binds.append(["i", text(name), _spec(src)])
            if clause.type != "import_clause":
                continue
            for part in clause.named_children:
                if part.type == "identifier":
                    self.binds.append(["f", text(part), spec, "default"])
                elif part.type == "namespace_import":
                    name = next((c for c in part.named_children if c.type == "identifier"), None)
                    if name is not None:
                        self.binds.append(["i", text(name), spec])
                elif part.type == "named_imports":
                    for s in part.named_children:
                        self._import_specifier(s, spec)

    def _import_specifier(self, node, spec: str) -> None:
        if node.type != "import_specifier":
            return
        name, alias = node.child_by_field_name("name"), node.child_by_field_name("alias")
        self.binds.append(["f", text(alias or name), spec, text(name)])

    def export(self, node) -> None:
        src = node.child_by_field_name("source")
        spec = _spec(src) if src is not None else ""
        clause = next((c for c in node.named_children if c.type == "export_clause"), None)
        if clause is not None:
            for s in clause.named_children:
                name, alias = s.child_by_field_name("name"), s.child_by_field_name("alias")
                if name is not None:
                    self.exports.append([text(alias or name), spec, text(name)])
        elif src is not None:
            if not any(c.type == "namespace_export" for c in node.children):
                self.exports.append(["*", spec, ""])
        elif any(c.type == "default" for c in node.children):
            d = node.child_by_field_name("declaration") or node.child_by_field_name("value")
            if d is not None and d.type == "object":
                self._object_members(d)
            elif d is not None:
                name = text(d) if d.type == "identifier" else text(d.child_by_field_name("name"))
                if symbols_walk.is_qual(name):
                    self.exports.append(["default", "", name])

    def _object_members(self, obj) -> None:
        """``export default {f, g: h}``: each property naming a name in scope is an export
        record ``["default.<key>", "", <name>]``; an inline value or a call is not guessed."""
        for p in obj.named_children:
            if p.type == "shorthand_property_identifier":
                key = value = text(p)
            elif p.type == "pair":
                k, v = p.child_by_field_name("key"), p.child_by_field_name("value")
                if k is None or v is None or k.type != "property_identifier":
                    continue
                if v.type != "identifier":
                    continue
                key, value = text(k), text(v)
            else:
                continue
            if symbols_walk.is_qual(key) and symbols_walk.is_qual(value) and "." not in value:
                self.exports.append([f"default.{key}", "", value])
