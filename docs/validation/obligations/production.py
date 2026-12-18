"""Resolve a checked, single-class slice of a real YIDL composable production."""

from __future__ import annotations

import ast
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from yidl.capsule.recorded_builder import PropertyEqualsHandle, RecordedManyCardinality
from yidl.concept_parser import (
    YidlCompiledConcept,
    compile_yidl_files,
    parse_yidl_source,
)
from yidl.obligations import Call, Fact
from yidl.generation.assembly_plan import (
    ContributionMatcherSpec,
    ContributionSpec,
    EqConditionSpec,
    InlineApplySpec,
    LiteralValueRef,
    PathSegmentSpec,
    ValueRef,
)
from yidl.generation.data_def_sys import AstichiTemplateValue

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def require(ok: bool, detail: str) -> None:
    if not ok:
        raise ValueError(detail)


def single[T](values: Iterable[T], what: str) -> T:
    items = list(values)
    require(len(items) == 1, f"expected one {what}, found {len(items)}")
    return items[0]


def parse(source: str) -> YidlCompiledConcept:
    tree = parse_yidl_source("Input.yidl", source)
    single(tree.find_data("concept_decl"), "standalone concept")
    require(
        not list(tree.find_data("import_decl")), "imports outside the supported slice"
    )
    supported = {
        "property_decl",
        "record_decl",
        "collection_decl",
        "computed_collection_decl",
        "resource_decl",
        "matcher_decl",
        "contribution_decl",
        "composable_production_decl",
        "assembly_decl",
        "obligation_decl",
        "lean_production_decl",
    }
    for member in tree.find_data("concept_member"):
        require(
            member.children[0].data in supported,
            f"unsupported declaration at line {member.meta.line}",
        )
    module = compile_yidl_files({"Input.yidl": source}, "Input.yidl")
    return single(module.concepts.values(), "compiled concept")


def template(c: YidlCompiledConcept, name: str, *, keep_void: bool = False) -> str:
    value = c.resources[name]
    require(
        isinstance(value, AstichiTemplateValue)
        and value.edge_arg_names is None
        and value.edge_keep_names is None
        and value.edge_bind is None,
        f"unsupported template {name}",
    )
    if keep_void:
        require("VOID" in value.template.keep_names, "setter must retain VOID")
        return "astichi_keep(VOID)\n" + value.template.source
    return value.template.source


def matchers(c: YidlCompiledConcept) -> tuple[str, str, list[ContributionMatcherSpec]]:
    assembly = single(c.assemblies.values(), "assembly")
    prod = c.composable_productions[assembly.production_name]
    require(
        len(c.composable_productions) == 1
        and not prod.inputs
        and not prod.root.bindings,
        "expected one closed class production",
    )
    shell = ast.parse(template(c, prod.root.resource_name))
    require(
        ast.dump(shell)
        == ast.dump(
            ast.parse("class Entry:\n    astichi_hole(default_facade_properties)")
        ),
        "unsupported class shell or additional class effects",
    )
    result = []
    for apply in prod.applies:
        require(isinstance(apply, InlineApplySpec), "unsupported production edge")
        edge = apply.edge
        matcher = c.contribution_matchers[edge.matcher_name]
        require(
            not edge.context_inputs
            and edge.condition is None
            and len(edge.from_inputs) == len(matcher.inputs) == 1
            and edge.from_inputs[0].collection_name
            == matcher.inputs[0].collection_name
            == "IndexedTransactionalFields",
            f"unsupported production input or filter on {edge.name}",
        )
        result.append(matcher)
    require(
        len(result) in (1, 2)
        and result[0].default_contribution_name is not None
        and not result[0].rules,
        "production must select one unconditional setter for every indexed field",
    )
    return prod.name, prod.root.build_name, result


def check_target(
    spec: ContributionSpec, hole: str, expected: tuple[PathSegmentSpec, ...]
) -> None:
    target = spec.target
    require(
        target is not None
        and target.name == hole
        and spec.source_kind == "resource"
        and not spec.diagnostic
        and spec.index == spec.order == ValueRef("FieldOrder"),
        f"unsupported target or ordering on {spec.name}",
    )
    path = single(target.paths, f"build target of {spec.name}")
    require(
        path.kind == "build" and path.path.segments == expected,
        f"wrong production path for {spec.name}",
    )


def guard_index(spec: ContributionSpec) -> str:
    bindings = {(b.kind, b.name): b.value for b in spec.bindings}
    for name, prop in [
        ("current_slot", "CurrentSlotName"),
        ("working_slot", "WorkingSlotName"),
    ]:
        require(
            bindings.pop(("external", name), None) == ValueRef(prop),
            f"wrong {name} binding",
        )
    for name in (
        "property_getter_name",
        "property_setter_target_name",
        "property_setter_name",
    ):
        require(
            bindings.pop(("ident", name), None) == ValueRef("FieldName"),
            f"wrong {name} binding",
        )
    value = bindings.pop(("external", "tx_index"), None)
    require(
        not bindings and len(spec.bindings) == 6,
        "unexpected or duplicate setter binding",
    )
    if value == ValueRef("TxIndex"):
        return "keys.idxOf field.group"
    if (
        isinstance(value, LiteralValueRef)
        and type(value.value) is int
        and value.value >= 0
    ):
        # Retain wrong bindings in the candidate. Lean must reject the proof.
        return str(value.value)
    raise ValueError(f"unsupported tx_index binding on {spec.name}")


@dataclass(frozen=True)
class Comparison:
    selector: str
    source: str


@dataclass(frozen=True)
class Production:
    concept: YidlCompiledConcept
    name: str
    setter: str
    index: str
    comparison: Comparison | None

    @classmethod
    def resolve(cls, source: str) -> Production:
        c = parse(source)
        view = single(c.plan.computed_collection_definitions, "managed field view")
        require(
            view.name == "ManagedFields"
            and view.source.name == "Fields"
            and view.conditions
            == (PropertyEqualsHandle(c.properties["FieldKind"], "managed"),),
            "unsupported managed population",
        )
        common = dict(
            FieldId=str,
            FieldName=str,
            FieldOwner=str,
            FieldOrder=int,
            TxKeyKey=object,
            Compare=str,
        )
        schemas = {
            "Fields": dict(common, FieldKind=str),
            "IndexedTransactionalFields": dict(
                common, TxIndex=int, CurrentSlotName=str, WorkingSlotName=str
            ),
        }
        for name, schema in schemas.items():
            rows = c.collections[name]
            require(
                isinstance(rows.cardinality, RecordedManyCardinality)
                and rows.identity == c.properties["FieldId"],
                f"{name} must be keyed by FieldId",
            )
            props = {p.name: p.value_type for p in rows.record.properties}
            for fact, value_type in schema.items():
                require(
                    props.get(fact) is value_type,
                    f"{name}.{fact} must have type {value_type.__name__}",
                )
        name, root, choices = matchers(c)
        spec = c.contributions[choices[0].default_contribution_name]

        require(bool(c.proofs.obligations), "no setter obligation")
        for goal in c.proofs.obligations.values():
            require(
                goal.collection == "ManagedFields"
                and goal.subject == Call("DefaultSetter", (Fact("FieldId"),)),
                f"{goal.location}: unsupported setter subject",
            )
            offers = c.proofs.for_goal(goal.name)
            require(
                len(offers) == 1 and offers[0].contribution == spec.name,
                f"{goal.location}: expected one proof offer on the selected setter",
            )
        path = (PathSegmentSpec("name", root, ()),)
        check_target(spec, "default_facade_properties", path)
        comparison = None
        if len(choices) == 2:
            matcher = choices[1]
            rule = single(matcher.rules, "comparison rule")
            cond = rule.condition
            require(
                matcher.default_contribution_name is None
                and isinstance(cond, EqConditionSpec)
                and cond.left == ValueRef("Compare")
                and isinstance(cond.right, LiteralValueRef)
                and isinstance(cond.right.value, str),
                "unsupported comparison matcher",
            )
            child = c.contributions[rule.contribution_name]
            check_target(
                child,
                "compare_guard",
                path
                + (
                    PathSegmentSpec("name", spec.build_name, (ValueRef("FieldOrder"),)),
                ),
            )
            require(not child.bindings, "unsupported comparison bindings")
            comparison = Comparison(cond.right.value, template(c, child.source_name))
        return cls(
            c,
            name,
            template(c, spec.source_name, keep_void=True),
            guard_index(spec),
            comparison,
        )
