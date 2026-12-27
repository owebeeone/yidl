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
    TARGETS,
    Case,
    compare_with_generated,
    constructor_of,
    lean_accepts,
    missing_refusals,
    model_answers,
)
from constructor_model import (
    BuiltRole,
    Constructor,
    FieldRole,
    Inner,
    Own,
    Piece,
    Refusals,
    UnsupportedConstructor,
    lean_data,
    lean_source,
    read_constructor,
    read_refusals,
)
from constructor_observation import Built, Field, Given, Observation, Text, observe
from constructor_trace import recorded
from derive import Derivation, _resource_source
from templates import read_template

HERE = Path(__file__).parent
needs_lean = pytest.mark.skipif(shutil.which("lean") is None, reason="Lean is not installed")

PARAMETER = Piece(("Param",), params=(FieldRole(),), takes=("owner_slot",))
ASSIGNMENT = Piece(("Store",), reads=(Own("node"), FieldRole()), slots=("label",))
LOCAL = Piece(("Local",), locals=(Own("value"), FieldRole()), reads=(BuiltRole(), Own("value")))
HOST = Piece(
    ("Host",),
    params=(Own("self"), Own("manager")),
    locals=(Own("node"),),
    reads=(Own("self"), Own("manager"), Own("node"), BuiltRole()),
    inner=(Inner(("item",), ("item", "outside")),),
)
SMALL = Constructor(HOST, (PARAMETER, ASSIGNMENT, LOCAL), ("_default",))
COVERING = Refusals(
    ("item", "label", "manager", "node", "outside", "owner_slot", "self", "value"), ("value__astichi_scoped_",)
)


def _package(name: str) -> object:
    pytest.importorskip({"undoable": "yidl_undoable", "lifecycle": "yidl_lifecycle"}[name])
    from packages import PACKAGES

    return PACKAGES[name]()


@pytest.fixture(scope="module")
def package() -> object:
    return _package("undoable")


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
    fewer = Refusals(tuple(name for name in COVERING.names if name != dropped), COVERING.prefixes)
    assert not lean_accepts(lean_source("Small", SMALL, fewer)).ok
    assert missing_refusals(SMALL, fewer) == Refusals((dropped,))


@needs_lean
def test_a_name_the_assembler_may_number_must_be_refused_by_its_start() -> None:
    fewer = Refusals(COVERING.names)
    assert not lean_accepts(lean_source("Small", SMALL, fewer)).ok
    assert missing_refusals(SMALL, fewer) == Refusals((), COVERING.prefixes)


@needs_lean
def test_a_template_name_that_ends_like_a_built_one_is_rejected() -> None:
    host = dataclasses.replace(HOST, reads=(*HOST.reads, Own("the_default")))
    clashing = dataclasses.replace(SMALL, host=host)
    covering = COVERING | Refusals(("the_default",))
    assert not missing_refusals(clashing, covering)
    result = lean_accepts(lean_source("Small", clashing, covering))
    assert not result.ok and "endingClashes" in result.output


@needs_lean
def test_a_package_that_refuses_too_little_gets_a_file_that_says_so() -> None:
    fewer = Refusals(("self",))
    missing = missing_refusals(SMALL, fewer)
    text = lean_source("Small", SMALL, fewer, missing)
    assert "theorem missing_is_accepted" in text
    assert lean_accepts(text).ok
    # Claiming that a refused name is accepted is false, and Lean says so.
    assert not lean_accepts(lean_source("Small", SMALL, fewer, missing | Refusals(("self",)))).ok


@needs_lean
def test_a_comprehension_variable_matters_only_if_a_piece_binds_the_field_itself() -> None:
    without = dataclasses.replace(SMALL, pieces=(PARAMETER, ASSIGNMENT))
    fewer = Refusals(tuple(name for name in COVERING.names if name not in ("item", "value")))
    assert not missing_refusals(without, fewer)
    assert missing_refusals(SMALL, fewer).names == ("item", "value")


@needs_lean
def test_a_prefix_refuses_only_names_that_start_with_it() -> None:
    host = Piece(("Host",), params=(Own("self"),), locals=(Own("_u_node"), Own("x_u_")))
    piece = Piece(("Param",), params=(FieldRole(),))
    assert missing_refusals(Constructor(host, (piece,)), Refusals(("self",), ("_u_",))) == Refusals(("x_u_",))


GENERAL = (HERE / "lean" / "ConstructorNames.lean").read_text(encoding="utf-8")
STATEMENT = GENERAL[GENERAL.index("theorem isolated (t : Template)") :].partition(" := by")[0]


@needs_lean
@pytest.mark.parametrize("premise", ("known", "distinct", "legal"))
def test_the_general_theorem_needs_each_premise(premise: str) -> None:
    start = STATEMENT.index(f"    ({premise} :")
    following = [STATEMENT.find(end, start) for end in ("\n    (", " :\n    Isolated")]
    end = min(place for place in following if place > start)
    weaker = STATEMENT[:start] + STATEMENT[end:].removeprefix("\n")
    assert premise + " :" not in weaker
    assert not lean_accepts(GENERAL.replace(STATEMENT, weaker), general=None).ok


@dataclasses.dataclass(frozen=True)
class Rule:
    """One rule behind the refusals: how to leave it out, and a name that then breaks a class."""

    applied: str
    left_out: str
    name: str


RULES = {
    "names of the template's own": Rule("  t.all.flatMap Piece.texts\n", "  ([] : List String)\n", "node"),
    "names an inner scope reads": Rule(
        "(p.params ++ p.locals ++ p.allReads).filterMap", "(p.params ++ p.locals ++ p.reads).filterMap", "outside"
    ),
    "value slots": Rule("(t.all.filter (·.reads.any Name.isField)).flatMap (·.slots)", "[]", "label"),
    "identifier slots": Rule("(t.all.filter (·.names.any Name.isField)).flatMap (·.takes)", "[]", "owner_slot"),
    "comprehension variables": Rule("if t.bindsField then t.all.flatMap Piece.held else []", "[]", "item"),
    "names the assembler numbers": Rule(
        "t.pieces.flatMap fun p => (p.locals.filterMap Name.text?).map (· ++ mark)",
        "t.pieces.flatMap fun _ => []",
        "value__astichi_scoped_1",
    ),
}


def _is_accepted_and_breaks(definitions: str, name: str) -> str:
    """Return a Lean file claiming that the rules accept ``name`` and that it breaks a class of ``SMALL``."""

    data = lean_data("Small", SMALL).replace("import ConstructorNames\n", "")
    return f"""{definitions}
end ConstructorNames
{data}
def used (p : Piece) (copy : Option Nat := none) : Insertion := ⟨p, fun _ => 0, fun _ => 0, copy⟩
def ins : List Insertion := [used host, used piece0, used piece1, used piece2 (some 1)]
def names : Spelling := ⟨fun _ => "{name}", fun _ => "_Model_x_default"⟩

theorem accepted : (excluded template).contains "{name}" = false ∧
    (starts template).all (fun start => !start.toList.isPrefixOf "{name}".toList) = true := by decide +kernel

theorem broken : ¬ (shared ins names = [] ∧ replaced ins names = [] ∧
    renamed ins names = [] ∧ retargeted ins names = []) := by decide +kernel
end Small
"""


@needs_lean
@pytest.mark.parametrize("rule", RULES.values(), ids=tuple(RULES))
def test_without_each_rule_a_name_that_breaks_a_class_would_be_accepted(rule: Rule) -> None:
    definitions = GENERAL[: GENERAL.index("private theorem at_own")]
    assert definitions.count(rule.applied) == 1
    without = definitions.replace(rule.applied, rule.left_out)
    result = lean_accepts(_is_accepted_and_breaks(without, rule.name), general=None)
    assert result.ok, result.output
    kept = lean_accepts(_is_accepted_and_breaks(definitions, rule.name), general=None)
    assert not kept.ok and kept.output.count("error") == 1, kept.output


@needs_lean
def test_the_general_model_uses_only_standard_axioms() -> None:
    query = "import ConstructorNames\nopen ConstructorNames\n" + "".join(
        f"#print axioms {name}\n" for name in ("isolated", "tight", "tight_starts", "isolated_iff", "isolated_of_covered")
    )
    result = lean_accepts(query)
    assert result.ok
    assert "sorryAx" not in result.output
    for line in result.output.splitlines():
        used = {item.strip() for item in line.partition("[")[2].rstrip("]").split(",")}
        assert used <= {"propext", "Quot.sound", "Classical.choice"}


# -- reading the template ----------------------------------------------------


def test_undoable_constructor_is_read_from_its_templates(package: object, derivation: Derivation) -> None:
    constructor = read_constructor(derivation, package.supplied_names)  # type: ignore[attr-defined]
    assert constructor.host.params == (Own("self"), Own("transaction_manager"))
    assert constructor.host.locals == (Own("_u_node"),)
    resources = {use.label: use.resource for use in derivation.uses}
    assert {resources[label] for piece in constructor.pieces for label in piece.labels} == {
        "InitValue",
        "OptionalParam",
        "RequiredParam",
    }


@needs_lean
@pytest.mark.parametrize("name", TARGETS)
def test_the_committed_lean_file_matches_the_templates(name: str) -> None:
    package, target = _package(name), TARGETS[name]
    constructor, refusals = constructor_of(package)
    text = lean_source(target.namespace, constructor, refusals, missing_refusals(constructor, refusals))
    assert text == (HERE / target.path).read_text(encoding="utf-8"), (
        f"run `python constructor_check.py {name} --write` against the intended package"
    )
    assert lean_accepts(text).ok


def test_a_name_of_unknown_origin_is_reported(package: object, derivation: Derivation) -> None:
    supplied = dataclasses.replace(package.supplied_names, field_properties=frozenset())  # type: ignore[attr-defined]
    with pytest.raises(UnsupportedConstructor, match="unknown origin"):
        read_constructor(derivation, supplied)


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
    constructor = read_constructor(changed, package.supplied_names)  # type: ignore[attr-defined]
    refusals = package.field_refusals()  # type: ignore[attr-defined]
    assert missing_refusals(constructor, refusals) == Refusals(("total",))
    assert not lean_accepts(lean_source("Undoable", constructor, refusals)).ok


def test_a_nested_scope_is_reported_as_outside_the_model(package: object) -> None:
    start = "_u_node = self._u_start(transaction_manager)"
    changed = _with_host_source(package, start, f"{start}; again = lambda: self")
    with pytest.raises(UnsupportedConstructor, match="nested scope"):
        read_constructor(changed, package.supplied_names)  # type: ignore[attr-defined]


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


def test_only_the_named_refusals_are_read_and_a_narrower_one_is_not_counted() -> None:
    source = '''
def harvest(name):
    if name in TAKEN:
        raise ValueError(f"{name}: collides with a helper")
    if name.startswith("_y_") or (name.startswith("__") and name.endswith("__")):
        raise ValueError(f"{name}: reserved prefix")
    if name in OTHER:
        raise ValueError(f"{name}: something else")
'''
    names = {"TAKEN": {"commit"}, "OTHER": {"unrelated"}}
    assert read_refusals(source, names, ("collides with", "reserved prefix")) == Refusals(("commit",), ("_y_",))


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


def _observe(real: str, name: str, fresh: str, parameters: str = "self, *, manager, {}") -> Observation:
    """Observe one constructor, where ``{}`` stands for the tested field's name in the fresh version."""

    before = _module(fresh.format("zq_0"), parameters.format("zq_0"))
    return observe(_module(real, parameters.format(name)), before, Given(("zq_0",), ("_M_d",)), Given((name,), ("_M_d",)))


BODY = "node = start(); node['a'] = {}"


def test_separate_names_are_observed_as_separate() -> None:
    assert _observe(BODY.format("alpha"), "alpha", BODY).is_clean()


def test_a_parameter_and_a_local_of_one_name_are_observed_as_shared() -> None:
    node, field = Text("node"), Field(0)
    assert _observe(BODY.format("node"), "node", BODY).shared == {(node, field), (field, node)}


def test_a_name_read_from_outside_is_observed_as_captured() -> None:
    assert _observe(BODY.format("start"), "start", BODY).shared == {(Text("start"), Field(0))}


def test_a_built_name_read_from_outside_is_observed_as_captured() -> None:
    fresh = "node = _M_d; node['a'] = {}"
    assert _observe(fresh.format("_M_d"), "_M_d", fresh).shared == {(Built(0), Field(0))}


def test_a_name_an_inner_scope_reads_from_outside_is_observed_as_captured() -> None:
    fresh = "node = [item for item in things if item != limit]; node['a'] = {}"
    assert _observe(fresh.format("limit"), "limit", fresh).shared == {(Text("limit"), Field(0))}
    # Python keeps the comprehension's own variable apart.
    assert _observe(fresh.format("item"), "item", fresh).is_clean()


def test_a_name_renamed_in_one_place_only_is_observed_as_renamed() -> None:
    fresh = "node = start({0}); {0} = node"
    real = "node = start(item); item__astichi_scoped_1 = node"
    assert _observe(real, "item", fresh).renamed == {Field(0)}


def test_a_local_renamed_everywhere_is_observed_as_separate() -> None:
    fresh = "{0} = start(); node = {0}"
    real = "item__astichi_scoped_1 = start(); node = item__astichi_scoped_1"
    assert _observe(real, "item", fresh, "self, *, manager").is_clean()


def test_a_parameter_that_loses_its_name_is_observed_as_renamed() -> None:
    before = _module(BODY.format("zq_0"), "self, *, zq_0")
    after = _module(BODY.format("other"), "self, *, other")
    assert observe(after, before, Given(("zq_0",)), Given(("item",))).renamed == {Field(0)}


def test_a_repeated_parameter_is_observed_as_rejected_by_python() -> None:
    before = _module(BODY.format("zq_0"), "self, *, manager, zq_0")
    after = _module(BODY.format("other"), "self, *, manager, other")
    function = after.body[0].body[0]  # type: ignore[attr-defined]
    function.args.kwonlyargs[1].arg = "self"
    function.body[1].value.id = "self"
    assert observe(after, before, Given(("zq_0",)), Given(("self",))).duplicates == {"self"}


def test_a_name_replaced_by_text_is_observed_as_replaced() -> None:
    assert _observe(BODY.format("'label'"), "label", BODY).replaced == {Field(0)}


# -- the comparison ----------------------------------------------------------


@needs_lean
def test_model_and_generated_constructor_agree_on_colliding_and_ordinary_names(package: object) -> None:
    result = compare_with_generated(package, ("alpha", *sorted(constructor_of(package)[0].own_names())))
    assert result.disagreements == ()
    assert result.collisions + result.stopped > 0 and result.clean > 0


@pytest.fixture(scope="module")
def lifecycle() -> object:
    """Lifecycle with one class for each template of its constructor, instead of every combination."""

    package = _package("lifecycle")
    constructor, _ = constructor_of(package)
    left = {label for label, _ in constructor.roles}
    chosen = []
    for shape in package.constructor_shapes():  # type: ignore[attr-defined]
        with recorded() as applied:
            package.generate_constructor(shape, tuple(f"zq_{index}_name" for index in range(len(shape.fields))))  # type: ignore[attr-defined]
        if new := left & {item.label for item in applied}:
            left -= new
            chosen.append(shape)
    assert left == set(), "every template of the constructor must be used by some class"
    package.constructor_shapes = lambda: tuple(chosen)  # type: ignore[attr-defined]
    return package


@needs_lean
def test_model_predicts_what_goes_wrong_in_a_constructor_with_inner_scopes_and_nested_pieces(lifecycle: object) -> None:
    result = compare_with_generated(lifecycle, ("alpha", "state", "value", "field_name", "group", "state_class_ref"))
    assert result.disagreements == ()
    assert result.collisions > 0 and result.clean > 0


@needs_lean
def test_a_model_that_never_reports_a_collision_is_caught(package: object) -> None:
    def silent(constructor: Constructor, cases: tuple[Case, ...]) -> tuple[Observation, ...]:
        return tuple(Observation() for _ in model_answers(constructor, cases))

    harmful = {"self", "_u_node", "_u_field_name"}
    result = compare_with_generated(package, ("alpha", *sorted(harmful)), answer=silent)
    assert {name for item in result.disagreements for name in item.names} == harmful


@needs_lean
@pytest.mark.parametrize("name, explained", (("self", True), ("alpha", False)))
def test_failed_generation_agrees_only_where_the_model_predicts_a_collision(
    package: object, monkeypatch: pytest.MonkeyPatch, name: str, explained: bool
) -> None:
    generate = package.generate_constructor  # type: ignore[attr-defined]

    def stops(shape: object, names: tuple[str, ...]) -> ast.Module:
        if name in names:
            raise ValueError("the assembler refused this name")
        return generate(shape, names)

    monkeypatch.setattr(package, "generate_constructor", stops)
    result = compare_with_generated(package, (name,))
    assert result.stopped + result.elsewhere + len(result.disagreements) == result.classes
    # A field kind that adds nothing to the constructor cannot collide there.
    assert (result.stopped > 0) is explained
    if not explained:
        assert all("generation failed" in item.reason for item in result.disagreements)


@needs_lean
def test_a_piece_missing_from_the_data_is_caught(package: object) -> None:
    constructor, _ = constructor_of(package)
    fewer = dataclasses.replace(constructor, pieces=tuple(p for p in constructor.pieces if "InitAssignment" not in p.labels))
    assert len(fewer.pieces) == len(constructor.pieces) - 1
    result = compare_with_generated(package, ("alpha",), constructor=fewer)
    assert any("only in the code" in item.reason for item in result.disagreements)


def test_supplying_a_name_past_the_refusals_generates_the_same_code(package: object) -> None:
    from packages import FieldDeclaration

    fields = (FieldDeclaration("alpha", "managed"), FieldDeclaration("beta", "const"))
    for options in package.option_sets:  # type: ignore[attr-defined]
        ordinary = package.generate(fields, options)  # type: ignore[attr-defined]
        supplied = package.generate_unrefused(  # type: ignore[attr-defined]
            (FieldDeclaration("zq_0", "managed"), FieldDeclaration("zq_1", "const")), options, {"zq_0": "alpha", "zq_1": "beta"}
        )
        assert ast.dump(ordinary) == ast.dump(supplied)
