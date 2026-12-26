"""The Lean model of a generated constructor: its data, its proof and its controls.

Tests that need Lean skip when it is not installed. Tests that need the
package skip when ``yidl_undoable`` is not importable.
"""

from __future__ import annotations

import ast
import dataclasses
import shutil
from pathlib import Path

import pytest

from constructor_check import (
    GENERATED,
    compare_with_generated,
    constructor_of,
    lean_accepts,
    model_answers,
    uncovered_names,
)
from constructor_model import (
    Constructor,
    Host,
    Own,
    Piece,
    Refusals,
    Supplied,
    UnsupportedConstructor,
    lean_source,
    read_constructor,
    read_refusals,
)
from constructor_observation import Field, Observation, Text, observe
from derive import Derivation, _resource_source
from templates import read_template

HERE = Path(__file__).parent
needs_lean = pytest.mark.skipif(shutil.which("lean") is None, reason="Lean is not installed")

PARAMETER = Piece(("Param",), (Supplied(),), (), (), ())
ASSIGNMENT = Piece(("Store",), (), (), (Own("node"), Supplied()), ("label",))
SMALL = Constructor(Host(("self", "manager"), ("node",), ("self", "manager", "node"), ()), (PARAMETER, ASSIGNMENT))
COVERING = Refusals(("label", "manager", "node", "self"), ())


@pytest.fixture(scope="module")
def package() -> object:
    pytest.importorskip("yidl_undoable")
    from packages import UndoablePackage

    return UndoablePackage()


@pytest.fixture(scope="module")
def derivation(package: object) -> Derivation:
    return Derivation(package.plan())  # type: ignore[attr-defined]


# -- the proof ---------------------------------------------------------------


@needs_lean
def test_lean_accepts_a_constructor_whose_refusals_cover_it() -> None:
    assert lean_accepts(lean_source("Small", SMALL, COVERING)).ok


@needs_lean
@pytest.mark.parametrize("dropped", COVERING.names)
def test_lean_rejects_a_missing_refusal_and_names_it(dropped: str) -> None:
    fewer = Refusals(tuple(name for name in COVERING.names if name != dropped), ())
    result = lean_accepts(lean_source("Small", SMALL, fewer))
    assert not result.ok
    assert "refusals_cover" in result.output or "false" in result.output
    assert uncovered_names("Small", SMALL, fewer) == (dropped,)


@needs_lean
def test_a_prefix_refuses_only_names_that_start_with_it() -> None:
    host = Host(("self",), ("_u_node", "x_u_"), (), ())
    assert uncovered_names("Small", Constructor(host, (PARAMETER,)), Refusals(("self",), ("_u_",))) == ("x_u_",)


@needs_lean
@pytest.mark.parametrize(
    "premise",
    [
        "    (distinct : ∀ e ∈ ins, ∀ f ∈ ins, σ e.2 = σ f.2 → e.2 = f.2)\n    (legal",
        "    (known : ∀ e ∈ ins, e.1 ∈ t.pieces)\n    (distinct : ∀ e ∈ ins, ∀ f ∈ ins, σ e.2 = σ f.2 → e.2 = f.2)\n    (legal",
    ],
    ids=("different names", "known pieces"),
)
def test_the_general_theorem_needs_each_premise(premise: str) -> None:
    source = (HERE / "lean" / "ConstructorNames.lean").read_text(encoding="utf-8")
    kept = premise.split("\n")[1:-1]
    changed = source.replace(premise, "".join(f"{line}\n" for line in kept) + "    (legal")
    assert changed != source
    assert not lean_accepts(changed, general=None).ok


@needs_lean
def test_the_general_model_uses_only_standard_axioms() -> None:
    query = "import ConstructorNames\nopen ConstructorNames\n" + "".join(
        f"#print axioms {name}\n" for name in ("isolated", "tight", "isolated_iff", "isolated_of_covered")
    )
    result = lean_accepts(query)
    assert result.ok
    assert "sorryAx" not in result.output
    for line in result.output.splitlines():
        used = {item.strip() for item in line.partition("[")[2].rstrip("]").split(",")}
        assert used <= {"propext", "Quot.sound", "Classical.choice"}


# -- reading the template ----------------------------------------------------


def test_undoable_constructor_is_read_from_its_templates(derivation: Derivation) -> None:
    constructor = read_constructor(derivation, "FieldName")
    assert constructor.host.params == ("self", "transaction_manager")
    assert constructor.host.locals == ("_u_node",)
    assert {resource for piece in constructor.pieces for resource in piece.resources} == {
        "InitValue",
        "OptionalParam",
        "RequiredParam",
    }


@needs_lean
def test_the_committed_lean_file_matches_the_templates(package: object) -> None:
    constructor, refusals = constructor_of(package)
    text = lean_source("Undoable", constructor, refusals)
    assert text == (HERE / GENERATED["undoable"]).read_text(encoding="utf-8"), (
        "run `python constructor_check.py undoable --write` against the intended yidl_undoable"
    )
    assert lean_accepts(text).ok


def _with_host_source(package: object, before: str, after: str) -> Derivation:
    plan = package.plan()  # type: ignore[attr-defined]
    changed = Derivation(plan)
    source, keep = _resource_source(plan.resources["ClassBundle"])  # type: ignore[misc]
    assert before in source
    changed.pieces["ClassBundle"] = read_template("ClassBundle", source.replace(before, after), keep)
    return changed


@needs_lean
def test_a_new_local_in_the_template_must_be_refused(package: object) -> None:
    start = "_u_node = self._u_start(transaction_manager)"
    changed = _with_host_source(package, start, f"{start}; total = 0")
    constructor = read_constructor(changed, "FieldName")
    refusals = package.field_refusals()  # type: ignore[attr-defined]
    assert uncovered_names("Undoable", constructor, refusals) == ("total",)
    assert not lean_accepts(lean_source("Undoable", constructor, refusals)).ok


def test_a_nested_scope_is_reported_as_outside_the_model(package: object) -> None:
    start = "_u_node = self._u_start(transaction_manager)"
    changed = _with_host_source(package, start, f"{start}; again = lambda: self")
    with pytest.raises(UnsupportedConstructor, match="nested scope"):
        read_constructor(changed, "FieldName")


# -- the package's refusals --------------------------------------------------


def test_refusal_rule_is_read_from_the_harvester_source() -> None:
    source = '''
def harvest(name):
    if name in TAKEN or name.startswith(("_u_", "_y_")):
        raise ValueError(f"{name}: reserved field name")
'''
    assert read_refusals(source, {"TAKEN": {"self", "now"}}) == Refusals(("now", "self"), ("_u_", "_y_"))


def test_a_refusal_rule_of_another_form_is_not_guessed() -> None:
    source = '''
def harvest(name):
    if name in TAKEN or name.endswith("_"):
        raise ValueError(f"{name}: reserved field name")
'''
    with pytest.raises(UnsupportedConstructor, match="refusal"):
        read_refusals(source, {"TAKEN": {"self"}})


def test_refusal_rule_agrees_with_what_the_package_does(package: object) -> None:
    from packages import FieldDeclaration, Refused

    rule = package.field_refusals()  # type: ignore[attr-defined]
    constructor, _ = constructor_of(package)
    names = sorted(package.candidate_names() | set(rule.names) | constructor.own_names())  # type: ignore[attr-defined]
    differing = []
    for name in names:
        if name == "__slots__":  # Python rejects the class before the package sees it.
            continue
        try:
            package.field_facts((FieldDeclaration(name, "managed"),))  # type: ignore[attr-defined]
            refused = False
        except Refused:
            refused = True
        if refused != rule.covers(name):
            differing.append(name)
    assert differing == []


# -- what the generated code does --------------------------------------------


def _module(body: str, parameters: str) -> ast.Module:
    return ast.parse(f"class Model:\n    def __init__({parameters}):\n        {body}\n")


FRESH = _module("node = start(); node['a'] = zq_0", "self, *, manager, zq_0")


def test_separate_names_are_observed_as_separate() -> None:
    real = _module("node = start(); node['a'] = alpha", "self, *, manager, alpha")
    assert observe(real, FRESH, ("zq_0",)) == Observation(frozenset(), frozenset(), frozenset())


def test_a_parameter_and_a_local_of_one_name_are_observed_as_shared() -> None:
    real = _module("node = start(); node['a'] = node", "self, *, manager, node")
    node, field = Text("node"), Field(0)
    assert observe(real, FRESH, ("zq_0",)).shared == {(node, field), (field, node)}


def test_a_name_read_from_outside_is_observed_as_captured() -> None:
    real = _module("node = start(); node['a'] = start", "self, *, manager, start")
    assert observe(real, FRESH, ("zq_0",)).shared == {(Text("start"), Field(0))}


def test_a_repeated_parameter_is_observed_as_rejected_by_python() -> None:
    real = FRESH.__class__(**dict(ast.iter_fields(_module("node = start(); node['a'] = other", "self, *, manager, other"))))
    function = real.body[0].body[0]  # type: ignore[attr-defined]
    function.args.kwonlyargs[1].arg = "self"
    function.body[1].value.id = "self"
    assert observe(real, FRESH, ("zq_0",)).duplicates == {"self"}


def test_a_name_replaced_by_text_is_observed_as_replaced() -> None:
    real = _module("node = start(); node['a'] = 'label'", "self, *, manager, label")
    assert observe(real, FRESH, ("zq_0",)).replaced == {0}


# -- the comparison ----------------------------------------------------------


@needs_lean
def test_model_and_generated_constructor_agree_on_colliding_and_ordinary_names(package: object) -> None:
    result = compare_with_generated(package, ("alpha", *sorted(constructor_of(package)[0].own_names())))
    assert result.disagreements == ()
    assert result.collisions + result.stopped > 0 and result.clean > 0


@needs_lean
def test_a_model_that_never_reports_a_collision_is_caught(package: object) -> None:
    def silent(name: str, constructor: Constructor, cases: tuple[object, ...]) -> tuple[Observation, ...]:
        nothing = Observation(frozenset(), frozenset(), frozenset())
        return tuple(nothing for _ in model_answers(name, constructor, cases))  # type: ignore[arg-type]

    result = compare_with_generated(package, ("alpha", "self", "_u_node", "_u_field_name"), answer=silent)
    assert {item.names[0] for item in result.disagreements} | {item.names[1] for item in result.disagreements} >= {
        "self",
        "_u_node",
        "_u_field_name",
    }


@needs_lean
@pytest.mark.parametrize("name, explained", (("self", True), ("alpha", False)))
def test_failed_generation_agrees_only_where_the_model_predicts_a_collision(
    package: object, monkeypatch: pytest.MonkeyPatch, name: str, explained: bool
) -> None:
    generate = package.generate_unrefused  # type: ignore[attr-defined]

    def stops(fields: object, options: object, renaming: dict[str, str]) -> ast.Module:
        if name in renaming.values():
            raise ValueError("the assembler refused this name")
        return generate(fields, options, renaming)

    monkeypatch.setattr(package, "generate_unrefused", stops)
    result = compare_with_generated(package, (name,))
    assert result.stopped + len(result.disagreements) == result.classes
    # A field kind that adds nothing to the constructor cannot collide there.
    assert (result.stopped > 0) is explained
    if not explained:
        assert all("generation failed" in item.reason for item in result.disagreements)


@needs_lean
def test_a_piece_missing_from_the_data_is_caught(package: object) -> None:
    constructor, _ = constructor_of(package)
    fewer = dataclasses.replace(constructor, pieces=tuple(p for p in constructor.pieces if "InitValue" not in p.resources))
    assert compare_with_generated(package, ("alpha",), constructor=fewer).disagreements


def test_supplying_a_name_past_the_refusals_generates_the_same_code(package: object) -> None:
    from packages import FieldDeclaration

    fields = (FieldDeclaration("alpha", "managed"), FieldDeclaration("beta", "const"))
    for options in package.option_sets:  # type: ignore[attr-defined]
        ordinary = package.generate(fields, options)  # type: ignore[attr-defined]
        supplied = package.generate_unrefused(  # type: ignore[attr-defined]
            (FieldDeclaration("zq_0", "managed"), FieldDeclaration("zq_1", "const")), options, {"zq_0": "alpha", "zq_1": "beta"}
        )
        assert ast.dump(ordinary) == ast.dump(supplied)
