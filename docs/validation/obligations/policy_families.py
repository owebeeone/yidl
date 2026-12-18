"""Materialize Lifecycle contributions with symbolic slot roles and check the resulting laws."""

from __future__ import annotations

import argparse
import ast
from pathlib import Path

import astichi
from yidl.concept_parser import YidlCompiledConcept, compile_yidl_files
from yidl.generation.assembly_plan import ValueRef
from yidl.lean import emit_lean

from lifecycle_lower import Body, unsupported
from lifecycle_models import check_receiver, method

HERE = Path(__file__).resolve().parent
LIFECYCLE = HERE.parents[3] / "yidl-lifecycle" / "src" / "yidl_lifecycle" / "yidl"

PROPERTIES = (
    "PlainFieldProperty",
    "LocalStoreProperty",
    "BindingFieldProperty",
    "ConstFieldProperty",
    "StaticDefaultFactoryFieldProperty",
    "StaticDefaultFieldProperty",
    "StaticUnsetFieldProperty",
    "ManagedDefaultFacadeProperty",
    "ManagedWorkingFacadeProperty",
    "ManagedThawWorkingFacadeProperty",
    "ManagedOptionalThawWorkingFacadeProperty",
    "ManagedCurrentFacadeProperty",
    "OwnedDefaultFacadeProperty",
    "OwnedWorkingFacadeProperty",
    "OwnedCurrentFacadeProperty",
    "TransientDefaultFacadeProperty",
    "TransientWorkingFacadeProperty",
    "TransientCurrentPropertyContribution",
)
COMPLETION = (
    "ManagedPlainPrepareCommit",
    "ManagedFreezePrepareCommit",
    "ManagedOptionalFreezePrepareCommit",
    "ManagedApplyPreparedCommit",
    "ManagedRollback",
    "OwnedPrepareCommit",
    "OwnedApplyPreparedCommit",
    "OwnedRollback",
    "TransientApplyPreparedCommit",
    "TransientRollback",
)
PROVIDERS = (
    "InitVarDefaultFactoryEvalInitContribution",
    "InitVarDefaultFactoryEvalNoInitContribution",
    "InitVarLocalDefault",
    "ClassVarDefault",
)
INITIAL = (
    "StoredDefaultFactoryEvalInitContribution",
    "StoredDefaultFactoryEvalNoInitContribution",
    "LocalStoreDefaultInitAssignment",
    "LocalStoreNoneInitAssignment",
    "PlainInitAssignment",
    "PlainDefaultAssignment",
    *PROVIDERS,
)
POLICIES = (*PROPERTIES, *COMPLETION, *INITIAL, "MutableLazy")


def materialize(concept: YidlCompiledConcept, policy: str, group: int) -> str:
    bindings = dict(
        FieldName="cell",
        ValueSlotName="_y_cell_value",
        WorkingSlotName="_y_cell_working",
        CurrentSlotName="_y_cell_current",
        StagedSlotName="_y_cell_staged",
        TxIndex=group,
        ThawParamName="thaw",
        FreezeParamName="freeze",
        DefaultValueParamName="fallback",
        DefaultFactoryParamName="_Example_cached_default_factory",
        EvalFieldName="cell",
        EvalStateSlotName="_y_cell_value",
        EvalDefaultFactoryParamName="_Example_seed_default_factory",
    )

    def piece(name: str) -> astichi.Composable:
        spec = concept.contributions[name]
        result = concept.resources[spec.source_name].to_generator()
        for entry in spec.bindings:
            if (
                entry.kind not in ("ident", "external")
                or not isinstance(entry.value, ValueRef)
                or entry.value.name not in bindings
            ):
                raise ValueError(f"{name}: unsupported binding for {entry.name}")
        for kind in ("ident", "external"):
            params = {
                b.name: bindings[b.value.name]
                for b in spec.bindings
                if b.kind == kind and isinstance(b.value, ValueRef)
            }
            if params:
                result = (
                    result.bind_identifier(params)
                    if kind == "ident"
                    else result.bind(params)
                )
        return result

    if policy == "MutableLazy":
        base, hole, child = (
            "StaticDefaultFieldProperty",
            "lazy_setter_body",
            "MutableLazySetter",
        )
    elif policy == "StaticDefaultFactoryFieldProperty":
        base, hole, child = (
            policy,
            "static_default_factory_args",
            "StaticDefaultFactoryEmptyArgContribution",
        )
    elif policy.endswith(
        ("FactoryEvalInitContribution", "FactoryEvalNoInitContribution")
    ):
        base, hole, child = (
            policy,
            "default_factory_args",
            "DefaultFactoryEmptyArgContribution",
        )
    else:
        return ast.unparse(piece(policy).materialize().to_executable_ast())
    root = piece(base)
    builder = astichi.build()
    builder.add("root", root)
    builder.add("fill", piece(child))
    port = root.describe().single_hole_named(hole)
    builder.target(port.with_root_instance("root")).add("fill", order=0)
    return ast.unparse(builder.to_executable_ast())


def capture() -> str:
    sources = {p.name: p.read_text() for p in LIFECYCLE.glob("*.yidl")}
    compiled = compile_yidl_files(sources, "lifecycle_base.yidl").concepts[
        "LifecycleBase"
    ]
    blocks = []
    for name in POLICIES:
        spec = compiled.contributions[
            name if name != "MutableLazy" else "StaticDefaultFieldProperty"
        ]
        groups = (
            (0, 1)
            if any(
                isinstance(b.value, ValueRef) and b.value.name == "TxIndex"
                for b in spec.bindings
            )
            else (None,)
        )
        for group in groups:
            label = name if group is None else f"{name} {group}"
            blocks.append(f"## {label}\n" + materialize(compiled, name, group or 0))
    return "\n\n".join(blocks) + "\n"


def lower(name: str, source: str, group: int | None) -> str:
    statements = ast.parse(source).body
    head = "(_p : Inputs) (_group : Nat) (s : Store)"
    if name in PROPERTIES or name == "MutableLazy":
        result = []
        for fn in statements:
            if not isinstance(fn, ast.FunctionDef) or fn.name != "cell":
                unsupported(fn)
            check_receiver("Example", fn)
            _, extra = method("Example", fn)
            part = "write" if extra else "read"
            result.append(
                f"def {name}.{part} {head}{extra} : Result :=\n  let _v_fallback := some _p.fallback\n"
                + Body(fn.body, group).lean()
            )
        return "\n\n".join(result)
    if name in INITIAL:
        head += " (_v_cell _v_fallback : Option Nat)"
        if name in PROVIDERS:
            statements.append(ast.Return(value=ast.Name(id="cell", ctx=ast.Load())))
    else:
        fake = ast.parse("def step(self): pass").body[0]
        assert isinstance(fake, ast.FunctionDef)
        fake.body = statements
        check_receiver("Example_State", fake)
    return f"def {name} {head} : Result :=\n" + Body(statements, group).lean()


def definitions(evidence: str) -> str:
    chunks: dict[str, dict[int | None, str]] = {}
    for text in evidence.strip().removeprefix("## ").split("\n\n## "):
        title, body = text.split("\n", 1)
        name, *rest = title.split()
        group = None if not rest else int(rest[0])
        cases = chunks.setdefault(name, {})
        if group in cases or name not in POLICIES:
            raise ValueError(f"unknown or repeated contribution {title}")
        cases[group] = lower(name, body, group)
    if set(chunks) != set(POLICIES):
        raise ValueError("incomplete policy population")
    output = []
    for name, cases in chunks.items():
        if set(cases) == {None}:
            result = cases[None]
            if "_p.active " in result:
                raise ValueError(f"{name}: missing transaction index variations")
        elif set(cases) == {0, 1} and cases[0] == cases[1]:
            result = cases[0]
        else:
            raise ValueError(f"{name}: transaction index changes the translated body")
        output.append(result)
    return "\n\n".join(output)


def generate(evidence: str | None = None, *, contracts: str | None = None) -> str:
    path = HERE / "PolicyFamilies.yidl"
    entry = HERE / "FamilyObligations.yidl"
    sources = {
        path.name: path.read_text(),
        entry.name: entry.read_text() if contracts is None else contracts,
    }
    concept = compile_yidl_files(sources, entry.name).concepts["FamilyObligations"]
    if evidence is None:
        evidence = (HERE / "PolicyBodies.txt").read_text()
    prelude = concept.proofs.render("Vocabulary") + "\n\n" + definitions(evidence)
    return emit_lean(concept, prelude=prelude) + "end Families\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="compare current contributions with the stored evidence",
    )
    args = parser.parse_args()
    evidence = capture()
    for filename, data in (
        ("PolicyBodies.txt", evidence),
        ("PolicyFamilies.lean", generate(evidence)),
    ):
        path = HERE / filename
        if args.check:
            if path.read_text() != data:
                raise SystemExit(f"Regenerate and check {filename} against Lifecycle")
        else:
            path.write_text(data)
