"""Read the supported selection and binding fragment of the compiled Lifecycle plan."""

from __future__ import annotations

from pathlib import Path
from yidl.concept_parser import YidlCompiledConcept, compile_yidl_files
from yidl.generation.assembly_plan import (
    AndConditionSpec,
    AssemblyConditionSpec,
    AssemblyEdgeSpec,
    AssemblyValueRef,
    ContributionSpec,
    EqConditionSpec,
    InlineApplySpec,
    LiteralValueRef,
    TupleValueRef,
    ValueRef,
)
from binding_contracts import Route, Tests, Wire, requirements
from binding_inputs import check_inputs

LIFECYCLE = (
    Path(__file__).resolve().parents[4] / "yidl-lifecycle/src/yidl_lifecycle/yidl"
)


def lifecycle(directory: Path = LIFECYCLE) -> YidlCompiledConcept:
    sources = {p.name: p.read_text() for p in directory.glob("*.yidl")}
    return compile_yidl_files(sources, "lifecycle_base.yidl").concepts["LifecycleBase"]


def name(value: AssemblyValueRef | None) -> str:
    if not isinstance(value, ValueRef):
        raise ValueError(f"expected named property, got {value!r}")
    return value.name


def tests(condition: AssemblyConditionSpec) -> Tests:
    if isinstance(condition, AndConditionSpec):
        return tuple(pair for term in condition.items for pair in tests(term))
    if isinstance(condition, EqConditionSpec) and isinstance(
        condition.right, LiteralValueRef
    ):
        value = condition.right.value
        if isinstance(value, (str, bool)):
            return ((name(condition.left), value),)
    raise ValueError(f"unsupported condition {condition!r}")


def contribution(c: ContributionSpec) -> Wire:
    kind = "production" if c.name == "CoreClassDefinition" else "resource"
    if c.diagnostic or c.source_kind != kind or len(c.target.paths) != 1:
        raise ValueError(c.name)
    target = c.target.paths[0]
    if target.kind != "build" or any(s.kind != "name" for s in target.path.segments):
        raise ValueError(c.name)
    path = tuple((s.name, tuple(map(name, s.indexes))) for s in target.path.segments)
    ports: dict[str, dict[str, str]] = {"ident": {}, "external": {}}
    for b in c.bindings:
        if b.name in ports[b.kind]:
            raise ValueError(f"duplicate {b.name}")
        ports[b.kind][b.name] = name(b.value)
    index = c.index.items if isinstance(c.index, TupleValueRef) else (c.index,)
    return Wire(
        c.name,
        c.source_name,
        c.target.name,
        ports["ident"],
        ports["external"],
        c.build_name,
        tuple(map(name, index)),
        name(c.order),
        path,
    )


def route(cc: YidlCompiledConcept, edge: AssemblyEdgeSpec, module: bool) -> Route:
    context = [(a.name, a.collection_name) for a in edge.context_inputs]
    if (
        context != ([] if module else [("lifecycle_class", "Classes")])
        or len(edge.from_inputs) != 1
    ):
        raise ValueError(f"unsupported context {edge.name}")
    row = edge.from_inputs[0]
    collection = cc.collections[row.collection_name]
    owner = None
    if edge.condition is not None:
        if (
            not isinstance(edge.condition, EqConditionSpec)
            or name(edge.condition.right) != "ClassId"
        ):
            raise ValueError(f"unsupported owner predicate {edge.name}")
        owner = name(edge.condition.left)
    filters: Tests = ()
    if hasattr(collection, "source"):
        if collection.source.name != "Fields":
            raise ValueError(f"unexpected source {row.collection_name}")
        filters = tuple((c.property.name, c.value) for c in collection.conditions)
    m = cc.contribution_matchers[edge.matcher_name]
    # The runtime takes the first successful rule in stable descending score order.
    choices = [
        (tests(rule.condition), contribution(cc.contributions[rule.contribution_name]))
        for rule in sorted(
            m.rules, key=lambda r: len(tests(r.condition)) * r.weight, reverse=True
        )
    ]
    if m.default_contribution_name is not None:
        choices.append(
            ((), contribution(cc.contributions[m.default_contribution_name]))
        )
    return Route(row.collection_name, owner, tuple(choices), filters)


# Other contributions share these holes. Their bodies are outside the projection.
SHARED = {
    "function_body": {"binding_support_helpers"},
    "prepare_commit_transaction_dispatch_body": {"prepare_commit_dispatch_fallback"},
    "commit_transaction_dispatch_body": {"commit_dispatch_fallback"},
    "rollback_transaction_dispatch_body": {"rollback_dispatch_fallback"},
    "commit_transaction_helpers": {
        "validate_commit_helpers",
        "commit_order_key_helpers",
        "before_commit_helpers",
        "requires_validation_helpers",
        "after_commit_helpers",
    },
    "rollback_transaction_helpers": {"after_rollback_helpers"},
    "state_init_body": {
        stem + "_assignments"
        for stem in (
            "retained_initvar_state",
            "managed_staged_init",
            "binding_init",
            "static_init",
            "transient_working_init",
            "managed_current_init",
            "const_init",
            "owned_working_init",
            "owned_current_init",
            "transient_current_init",
            "managed_working_init",
            "owned_staged_init",
        )
    },
}


def extract(cc: YidlCompiledConcept) -> dict[str, Route]:
    for resource in (
        "BuildTransactionFactsBody",
        "BuildOwnedFactsBody",
        "BuildTransientFactsBody",
    ):
        check_inputs(resource, cc.resources[resource].source)
    expected = requirements()
    audited = {w.name: w.hole for r in expected.values() for _, w in r.cases}
    holes = set(audited.values())
    result: dict[str, Route] = {}
    if cc.assemblies["LifecycleModule"].production_name != "CoreModuleProduction":
        raise ValueError("wrong Lifecycle module")
    for prod, build, template in (
        ("CoreModuleProduction", "Root", "ModuleRoot"),
        ("CoreClassProduction", "ClassDef", "ClassBundle"),
    ):
        p = cc.composable_productions[prod]
        if (p.root.build_name, p.root.resource_name) != (build, template):
            raise ValueError(prod)
        for app in p.applies:
            edge = (
                app.edge
                if isinstance(app, InlineApplySpec)
                else cc.assembly_edges[app.edge_name]
            )
            key = edge.name.split(".")[-1]
            if key not in expected:
                matcher = cc.contribution_matchers[edge.matcher_name]
                for n in [
                    *(r.contribution_name for r in matcher.rules),
                    matcher.default_contribution_name,
                ]:
                    if n is None:
                        continue
                    hole = cc.contributions[n].target.name
                    if n in audited or (
                        hole in holes and key not in SHARED.get(hole, set())
                    ):
                        raise ValueError(f"unexpected route {key} to {hole}")
                continue
            if key in result or (key == "classes") != (build == "Root"):
                raise ValueError(f"duplicate or misplaced route {key}")
            result[key] = route(cc, edge, build == "Root")
    if result.keys() != expected.keys():
        raise ValueError(f"missing routes {expected.keys()-result.keys()}")
    return result
