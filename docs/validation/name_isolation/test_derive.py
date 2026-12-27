"""The template derivation on small hand-written plans, one rule at a time."""

from __future__ import annotations

from dataclasses import dataclass
from textwrap import dedent

from derive import (
    BoundInScope,
    BoundOnLookupPath,
    Derivation,
    HostValueSlot,
    IdentifierSlot,
    ReadInScope,
    Reason,
    RenamedAtHole,
    ValueSlot,
    derive,
)
from templates import TOP, read_template


@dataclass(frozen=True)
class Value:
    name: str


@dataclass(frozen=True)
class Binding:
    kind: str
    name: str
    value: Value


@dataclass(frozen=True)
class Segment:
    name: str


@dataclass(frozen=True)
class Path:
    segments: tuple[Segment, ...]


@dataclass(frozen=True)
class TargetPath:
    path: Path


@dataclass(frozen=True)
class Target:
    name: str
    paths: tuple[TargetPath, ...]


@dataclass(frozen=True)
class Contribution:
    name: str
    source_name: str
    build_name: str
    target: Target
    bindings: tuple[Binding, ...]
    source_kind: str = "resource"


@dataclass(frozen=True)
class Root:
    build_name: str
    resource_name: str
    bindings: tuple[Binding, ...] = ()


@dataclass(frozen=True)
class Production:
    name: str
    root: Root


@dataclass(frozen=True)
class Template:
    source: str
    keep_names: tuple[str, ...] = ()


@dataclass(frozen=True)
class Plan:
    resources: dict[str, Template]
    contributions: dict[str, Contribution]
    composable_productions: dict[str, Production]


def ident(slot: str, prop: str = "FieldName") -> Binding:
    return Binding("ident", slot, Value(prop))


def external(slot: str, prop: str = "FieldName") -> Binding:
    return Binding("external", slot, Value(prop))


def into(hole: str, resource: str, *bindings: Binding, host: str = "Root") -> Contribution:
    target = Target(hole, (TargetPath(Path((Segment(host),))),))
    return Contribution(resource, resource, resource, target, tuple(bindings))


def plan(root: str, contributions: list[Contribution], **templates: str) -> Derivation:
    resources = {"Host": Template(dedent(root))}
    resources.update({name: Template(dedent(source)) for name, source in templates.items()})
    return derive(
        Plan(
            resources=resources,
            contributions={item.name: item for item in contributions},
            composable_productions={"Module": Production("Module", Root("Root", "Host"))},
        )
    )


def reasons(derivation: Derivation, name: str) -> set[type[Reason]]:
    return {type(reason) for reason in derivation.exclusions("FieldName").get(name, set())}


PARAMETER = """
    def astichi_params(*, name__astichi_arg__):
        pass
"""
ACCESSOR = """
    @property
    def getter__astichi_arg__(self):
        return self.read(astichi_bind_external(label))
    @target__astichi_arg__.setter
    def setter__astichi_arg__(self, value):
        self.write(astichi_bind_external(label), value)
"""
ACCESSOR_IDENTS = (ident("getter"), ident("target"), ident("setter"))


def test_supplied_parameter_must_avoid_the_function_s_parameters_and_locals() -> None:
    found = plan(
        """
        def init(self, params__astichi_param_hole__):
            state = self.start()
        """,
        [into("params", "Param", ident("name"))],
        Param=PARAMETER,
    )
    assert reasons(found, "self") == {BoundInScope}
    assert reasons(found, "state") == {BoundInScope}
    assert reasons(found, "init") == set()


def test_supplied_parameter_must_avoid_parameters_other_templates_contribute() -> None:
    found = plan(
        """
        def init(self, params__astichi_param_hole__):
            pass
        """,
        [into("params", "Param", ident("name")), into("params", "Manager")],
        Param=PARAMETER,
        Manager="def astichi_params(*, manager=None):\n    pass\n",
    )
    assert reasons(found, "manager") == {BoundInScope}


def test_supplied_parameter_must_avoid_names_a_nested_class_s_methods_read() -> None:
    found = plan(
        """
        def build(params__astichi_param_hole__):
            class Model:
                helper = 1
                def run(self):
                    return helper + other
        """,
        [into("params", "Param", ident("name"))],
        Param=PARAMETER,
    )
    assert reasons(found, "helper") == {ReadInScope}
    assert reasons(found, "other") == {ReadInScope}
    assert reasons(found, "self") == set()


def test_supplied_parameter_must_avoid_names_the_function_reads_from_outside() -> None:
    found = plan(
        """
        def init(self, params__astichi_param_hole__):
            made = object.__new__(Thing)
            return lambda: weakref.ref(made)
        """,
        [into("params", "Param", ident("name"))],
        Param=PARAMETER,
    )
    assert reasons(found, "object") == {ReadInScope}
    assert reasons(found, "Thing") == {ReadInScope}
    assert reasons(found, "weakref") == {ReadInScope}
    assert reasons(found, "ref") == set()


def test_class_level_name_hides_an_enclosing_function_s_name_wherever_it_is_read() -> None:
    found = plan(
        """
        def build(base, *, schema):
            class Model(base):
                kept = schema
                astichi_hole(properties)
        """,
        [into("properties", "Accessor", *ACCESSOR_IDENTS, external("label"))],
        Accessor=ACCESSOR,
    )
    assert reasons(found, "schema") == {ReadInScope}
    assert reasons(found, "kept") == {BoundInScope}
    assert reasons(found, "base") == set()
    assert reasons(found, "build") == set()


def test_class_level_name_hides_a_builtin_only_for_reads_that_run_later() -> None:
    found = plan(
        """
        class Model:
            first = enumerate(())
            astichi_hole(properties)
            last = frozenset(())
        """,
        [into("properties", "Accessor", *ACCESSOR_IDENTS, external("label"))],
        Accessor=ACCESSOR,
    )
    assert reasons(found, "enumerate") == set()
    assert reasons(found, "frozenset") == {ReadInScope}
    assert reasons(found, "property") == {ReadInScope}


def test_class_level_name_is_not_seen_by_the_class_s_methods() -> None:
    found = plan(
        """
        class Model:
            astichi_hole(properties)
            def describe(self, detail):
                return repr(detail)
        """,
        [into("properties", "Accessor", *ACCESSOR_IDENTS, external("label"))],
        Accessor=ACCESSOR,
    )
    assert reasons(found, "describe") == {BoundInScope}
    for name in ("repr", "detail", "self", "value"):
        assert reasons(found, name) == set()


def test_parameter_default_is_read_in_the_class_body_where_the_function_is_defined() -> None:
    source = """
        class Model:
            astichi_hole(early)
            def init(self, params__astichi_param_hole__):
                pass
            astichi_hole(late)
    """
    default = """
        def astichi_params(*, name__astichi_arg__=_UNSET):
            pass
    """
    value = "name__astichi_arg__ = 1\n"
    early = plan(source, [into("params", "Param", ident("name", "Other")), into("early", "ClassValue", ident("name"))], Param=default, ClassValue=value)
    late = plan(source, [into("params", "Param", ident("name", "Other")), into("late", "ClassValue", ident("name"))], Param=default, ClassValue=value)
    assert reasons(early, "_UNSET") == {ReadInScope}
    assert reasons(late, "_UNSET") == set()


def test_comprehension_variable_counts_as_bound_where_the_assembler_inserts() -> None:
    found = plan(
        """
        def build(source):
            class Model:
                notes = {fact: weight for fact in source}
                astichi_hole(properties)
        """,
        [into("properties", "Accessor", *ACCESSOR_IDENTS, external("label"))],
        Accessor=ACCESSOR,
    )
    assert reasons(found, "fact") == {RenamedAtHole}
    # The first iterable runs in the class body; the rest of the comprehension does not.
    assert reasons(found, "source") == {ReadInScope}
    assert reasons(found, "weight") == set()


def test_value_slot_filled_after_the_supplied_name_replaces_it() -> None:
    host = """
        class Model:
            astichi_hole(properties)
            astichi_hole(values)
    """
    after = plan(host, [into("properties", "Accessor", *ACCESSOR_IDENTS, external("label"))], Accessor=ACCESSOR)
    before = plan(host, [into("properties", "Accessor", external("label"), *ACCESSOR_IDENTS)], Accessor=ACCESSOR)
    binds_only = plan(
        host,
        [into("values", "ClassValue", ident("name"), external("label"))],
        ClassValue="name__astichi_arg__ = astichi_bind_external(label)\n",
    )
    assert reasons(after, "label") == {ValueSlot}
    assert reasons(before, "label") == set()
    assert reasons(binds_only, "label") == set()


def test_value_slot_of_an_enclosing_template_is_excluded() -> None:
    found = plan(
        """
        class Model:
            names = frozenset(astichi_bind_external(field_names))
            astichi_hole(properties)
        """,
        [into("properties", "Accessor", *ACCESSOR_IDENTS, external("label"))],
        Accessor=ACCESSOR,
    )
    assert reasons(found, "field_names") == {HostValueSlot}


def test_identifier_slot_filled_after_the_supplied_name_replaces_it() -> None:
    host = """
        class Model:
            astichi_hole(properties)
    """
    found = plan(host, [into("properties", "Accessor", *ACCESSOR_IDENTS, external("label"))], Accessor=ACCESSOR)
    assert reasons(found, "getter") == set()
    assert reasons(found, "target") == reasons(found, "setter") == set()
    mixed = (ident("target", "Other"), ident("getter"), ident("setter", "Other"))
    found = plan(host, [into("properties", "Accessor", *mixed, external("label"))], Accessor=ACCESSOR)
    assert reasons(found, "setter") == {IdentifierSlot}
    assert reasons(found, "target") == set()


def test_identifier_slot_of_an_enclosing_template_is_excluded() -> None:
    found = plan(
        """
        class Model:
            astichi_hole(methods)
        """,
        [
            into("methods", "Method", ident("method_name", "Other")),
            into("body", "Store", ident("source"), host="Method"),
        ],
        Method="def method_name__astichi_arg__(self):\n    astichi_hole(body)\n",
        Store="self.total = source__astichi_arg__\n",
    )
    assert reasons(found, "method_name") == {IdentifierSlot}
    assert reasons(found, "source") == set()


def test_read_of_the_supplied_name_must_not_meet_a_nearer_template_binding() -> None:
    found = plan(
        """
        def init(self, params__astichi_param_hole__):
            astichi_hole(body)
        """,
        [into("params", "Param", ident("name")), into("body", "Check", ident("subject"))],
        Param=PARAMETER,
        Check="""
            def check(limit):
                total = limit + astichi_pass(subject__astichi_arg__, outer_bind=True)
                return total
        """,
    )
    assert reasons(found, "limit") == {BoundOnLookupPath}
    assert reasons(found, "total") == {BoundOnLookupPath}
    assert BoundOnLookupPath not in reasons(found, "self")


def test_template_inserted_through_another_lands_in_the_outer_scope() -> None:
    found = plan(
        """
        class Model:
            marker = 1
            astichi_hole(sections)
        """,
        [
            into("sections", "Section"),
            into("entries", "Accessor", *ACCESSOR_IDENTS, external("label"), host="Section"),
        ],
        Section="heading = 2\nastichi_hole(entries)\n",
        Accessor=ACCESSOR,
    )
    assert reasons(found, "marker") == {BoundInScope}
    assert reasons(found, "heading") == {BoundInScope}
    assert [item.scope for item in found.placements("FieldName") if item.binds][0] == "Host > class Model"


def test_target_without_a_matching_hole_is_reported() -> None:
    found = plan("astichi_hole(body)\n", [into("missing", "Accessor", *ACCESSOR_IDENTS)], Accessor=ACCESSOR)
    assert len(found.unresolved) == 1 and "missing" in found.unresolved[0]
    assert found.exclusions("FieldName") == {}


def test_reader_recognises_hole_forms_and_outer_reads() -> None:
    piece = read_template(
        "Piece",
        dedent(
            """
            with astichi_hole(block) as astichi_fallback:
                pass
            call(*astichi_hole(items), **astichi_hole(options))
            if first:
                pass
            elif astichi_elif(branches):
                pass
            result = astichi_pass(outer, outer_bind=True).astichi_ref(external=slot)
            """
        ),
    )
    top = piece.regions[()]
    assert [hole.name for hole in top.holes] == ["block", "items", "options", "branches"]
    assert piece.value_slots == {"slot"}
    assert {use.name for use in top.names if not use.binds} == {"call", "first", "outer"}
    assert {use.name for use in top.names if use.binds} == {"result"}


def test_reader_merges_an_elif_template_into_its_host_and_reads_imports() -> None:
    piece = read_template(
        "Branch",
        dedent(
            """
            def astichi_elif():
                astichi_import(index)
                if index == astichi_bind_external(wanted):
                    return handle(index)
            """
        ),
    )
    assert list(piece.regions) == [()]
    assert {use.name for use in piece.regions[()].names} == {"index", "handle"}
    assert piece.value_slots == {"wanted"}


def test_reader_sees_an_assignment_through_an_outer_read_as_a_write() -> None:
    piece = read_template(
        "Piece",
        "astichi_pass(total, outer_bind=True)._ = 1\n"
        "astichi_pass(name__astichi_arg__, outer_bind=True).astichi_v = 2\n"
        "astichi_pass(state, outer_bind=True).astichi_ref(external=slot)._ = 3\n"
        "astichi_pass(node, outer_bind=True)._.label = 4\n",
    )
    region = piece.regions[TOP]
    assert {(item.name, item.binds) for item in region.names} == {("total", True), ("state", False), ("node", False)}
    assert {(item.slot, item.binds) for item in region.slots} == {("name", True)}
