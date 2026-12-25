"""Checks of the structural comparison on small hand-written modules.

Run from the repository root:

    uv run --with pytest pytest docs/validation/name_isolation -q
"""

from __future__ import annotations

import ast
from dataclasses import dataclass

import pytest

from isolation import (
    OUTSIDE,
    BindingDiffers,
    GenerationDiffers,
    LookupMoves,
    ShapeDiffers,
    TextDiffers,
    compare,
    resolve,
)

FRESH = "zq_fresh"


@dataclass(frozen=True)
class Template:
    """A module text with ``NAME`` where the supplied identifier goes."""

    label: str
    text: str
    colliding: str
    violation: type

    def module(self, name: str) -> ast.Module:
        return ast.parse(self.text.replace("NAME", name))


CONSTRUCTOR = """
def init(self, *, NAME):
    state = self.start()
    state.inputs["NAME"] = NAME
    return state
"""

CLASS_BODY = """
def build(base, *, schema):
    class Model(base):
        tag = schema
        @property
        def NAME(self):
            return 1
        @property
        def second(self):
            return 2
    return Model
"""

NESTED_READ = """
def build(schema):
    class Model:
        def describe(self):
            return schema
        def NAME(self):
            return 1
    return Model
"""

BUILTIN_IN_FUNCTION = """
def init(self, *, NAME):
    made = object.__new__(type(self))
    made.value = NAME
    return made
"""

TEMPLATES = (
    Template("argument meets the function's own local", CONSTRUCTOR, "state", BindingDiffers),
    Template("argument repeats another argument", CONSTRUCTOR, "self", BindingDiffers),
    Template("property hides a function's name the class body reads", CLASS_BODY, "schema", LookupMoves),
    Template("property hides the builtin for a later property", CLASS_BODY, "property", BindingDiffers),
    Template("argument hides a builtin the function reads", BUILTIN_IN_FUNCTION, "object", BindingDiffers),
)


@pytest.mark.parametrize("template", TEMPLATES, ids=lambda item: item.label)
def test_colliding_name_is_reported(template: Template) -> None:
    found = compare(template.module(template.colliding), template.module(FRESH), {template.colliding: FRESH})
    assert any(isinstance(item, template.violation) for item in found), found
    assert all(item.describe() for item in found)


@pytest.mark.parametrize("template", TEMPLATES, ids=lambda item: item.label)
def test_unrelated_name_passes(template: Template) -> None:
    assert compare(template.module("amount"), template.module(FRESH), {"amount": FRESH}) == []


EARLY_BUILTIN_READ = """
class Model:
    names = frozenset(("a", "b"))
    def NAME(self):
        return 1
"""

LATE_BUILTIN_READ = """
class Model:
    def NAME(self):
        return 1
    names = frozenset(("a", "b"))
"""


def test_builtin_read_before_the_supplied_definition_passes() -> None:
    template = Template("early read", EARLY_BUILTIN_READ, "frozenset", BindingDiffers)
    assert compare(template.module("frozenset"), template.module(FRESH), {"frozenset": FRESH}) == []


def test_builtin_read_after_the_supplied_definition_is_reported() -> None:
    template = Template("late read", LATE_BUILTIN_READ, "frozenset", BindingDiffers)
    found = compare(template.module("frozenset"), template.module(FRESH), {"frozenset": FRESH})
    assert any(isinstance(item, BindingDiffers) for item in found), found


def test_last_property_named_property_passes() -> None:
    text = "class Model:\n    @property\n    def first(self):\n        return 1\n    @property\n    def NAME(self):\n        return 2\n"
    assert compare(ast.parse(text.replace("NAME", "property")), ast.parse(text.replace("NAME", FRESH)), {"property": FRESH}) == []


def test_class_level_name_does_not_capture_a_read_in_a_method() -> None:
    template = Template("method read", NESTED_READ, "schema", BindingDiffers)
    assert compare(template.module("schema"), template.module(FRESH), {"schema": FRESH}) == []


def test_renamed_supplied_name_is_reported_as_text() -> None:
    real = ast.parse("class Model:\n    def fact__astichi_scoped_1(self):\n        return 1\n")
    fresh = ast.parse(f"class Model:\n    def {FRESH}(self):\n        return 1\n")
    found = compare(real, fresh, {"fact": FRESH})
    assert [type(item) for item in found] == [TextDiffers]


def test_identifier_replaced_by_a_value_is_reported_as_shape() -> None:
    real = ast.parse("class Model:\n    @'label'.setter\n    def label(self, value):\n        pass\n")
    fresh = ast.parse(f"class Model:\n    @{FRESH}.setter\n    def {FRESH}(self, value):\n        pass\n")
    found = compare(real, fresh, {"label": FRESH})
    assert any(isinstance(item, ShapeDiffers) for item in found), found


def test_supplied_name_inside_a_string_is_explained_by_the_renaming() -> None:
    real = ast.parse("message = 'Model.amount: unresolved'\n")
    fresh = ast.parse(f"message = 'Model.{FRESH}: unresolved'\n")
    assert compare(real, fresh, {"amount": FRESH}) == []


def test_identifier_derived_from_the_supplied_name_is_explained() -> None:
    real = ast.parse("class Model:\n    __slots__ = ('_y_amount_current',)\n    _y_amount_current = 1\n")
    fresh = ast.parse(f"class Model:\n    __slots__ = ('_y_{FRESH}_current',)\n    _y_{FRESH}_current = 1\n")
    assert compare(real, fresh, {"amount": FRESH}) == []


def test_supplied_name_that_matches_a_derived_identifier_is_reported() -> None:
    text = "class Model:\n    _y_amount_current = 1\n    def NAME(self):\n        return 2\n"
    real = ast.parse(text.replace("NAME", "_y_amount_current"))
    found = compare(real, ast.parse(text.replace("NAME", FRESH)), {"_y_amount_current": FRESH})
    assert any(isinstance(item, BindingDiffers) for item in found), found


def test_repeated_argument_also_fails_to_compile() -> None:
    real = ast.parse("def init(self): pass")
    real.body[0].args.args.append(ast.arg(arg="self"))
    fresh = ast.parse(f"def init(self, {FRESH}): pass")
    found = compare(real, fresh, {"self": FRESH})
    assert any(isinstance(item, GenerationDiffers) for item in found), found


@dataclass(frozen=True)
class Lookup:
    """One name in a module and every scope expected to bind a use of it."""

    label: str
    text: str
    name: str
    scope_labels: tuple[str, ...]


CLASS_C = "the body of class `C`"

LOOKUPS = (
    Lookup("class body sees its own names", "class C:\n    a = 1\n    b = a\n", "a", (CLASS_C,)),
    Lookup("class body read before the binding is a global lookup", "class C:\n    b = a\n    a = 1\n", "a", (CLASS_C, OUTSIDE)),
    Lookup(
        "class body read before the binding skips the enclosing function",
        "def f(a):\n    class C:\n        b = a\n        a = 1\n",
        "a",
        ("function `f`", "the body of class `f.C`", OUTSIDE),
    ),
    Lookup(
        "method skips the class body",
        "class C:\n    a = 1\n    def m(self):\n        return a\n",
        "a",
        (CLASS_C, OUTSIDE),
    ),
    Lookup(
        "comprehension body skips the class body",
        "class C:\n    a = 1\n    b = [a for _ in range(3)]\n",
        "a",
        (CLASS_C, OUTSIDE),
    ),
    Lookup(
        "first comprehension source is read in the enclosing scope",
        "class C:\n    a = [1]\n    b = [item for item in a]\n",
        "a",
        (CLASS_C,),
    ),
    Lookup("unbound name is outside", "def f():\n    return len\n", "len", (OUTSIDE,)),
    Lookup(
        "global declaration",
        "total = 0\ndef f():\n    global total\n    total = 1\n",
        "total",
        ("the module",),
    ),
    Lookup(
        "nonlocal declaration",
        "def f():\n    count = 0\n    def g():\n        nonlocal count\n        count = 1\n",
        "count",
        ("function `f`",),
    ),
    Lookup(
        "walrus in a comprehension binds in the function",
        "def f(xs):\n    [last := x for x in xs]\n    return last\n",
        "last",
        ("function `f`",),
    ),
)


@pytest.mark.parametrize("lookup", LOOKUPS, ids=lambda item: item.label)
def test_uses_of_the_name_resolve_to_the_expected_scopes(lookup: Lookup) -> None:
    found = {item.scope_label for item in resolve(ast.parse(lookup.text)).values() if item.name == lookup.name}
    assert found == set(lookup.scope_labels)
