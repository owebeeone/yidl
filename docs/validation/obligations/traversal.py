"""Project Lifecycle's real Astichi operation into a standalone YIDL proof candidate."""

from __future__ import annotations
import argparse
import ast
from pathlib import Path

from generate import Fragment
from binding_capture import lifecycle
from yidl.concept_parser import compile_yidl_files
from yidl.generation.data_def_sys import emit_concept_runtime_source

HERE = Path(__file__).resolve().parent
PROOF = HERE / "Traversal.lean"
BODY = HERE / "TraversalBody.txt"


def validate_runtime(fragment: Fragment, source: str) -> None:
    """Check insertion into the actual operation wrapper, including the context binding."""
    functions = [
        n
        for n in ast.parse(source).body
        if isinstance(n, ast.FunctionDef)
        and n.name == "run_build_default_factory_facts"
    ]
    if len(functions) != 1:
        raise ValueError("missing or ambiguous runtime operation")
    expected = ast.parse(
        "def run_build_default_factory_facts(builder):\n"
        "    ctx = DDSOperationContext(builder, 'BuildDefaultFactoryFacts', ordered_inputs={})"
    ).body[0]
    expected.body.extend(fragment.piece.tree.body)
    if ast.dump(expected) != ast.dump(functions[0]):
        raise ValueError(
            "runtime operation differs from the inspected Astichi composable"
        )


def capture() -> Fragment:
    cc = lifecycle()
    system = cc.plan.build_data_definition()
    operations = [o for o in system.operations if o.name == "BuildDefaultFactoryFacts"]
    if (
        len(operations) != 1
        or operations[0].resource is not cc.resources["BuildDefaultFactoryFactsBody"]
    ):
        raise ValueError("wrong default factory operation resource")
    fragment = Fragment.inspect("Traversal", operations[0].resource.to_generator())
    runtime = emit_concept_runtime_source(
        system, resources=cc.resources, assembly_plan=cc
    )
    validate_runtime(fragment, runtime)
    return fragment


def require(nodes, *statements: str) -> None:
    if [ast.unparse(node) for node in nodes] != list(statements):
        raise ValueError(f"unsupported factory operation near {statements[0]}")


def traversal_slice(fragment: Fragment) -> str:
    """Check Lifecycle's obligations at the boundary of Astichi's generic walk."""
    records = fragment.records
    if records is None or len(records.sorts) != 2 or len(records.remaining) != 1:
        raise ValueError("unsupported factory record inputs")
    if records.walk is None:
        raise ValueError(records.limitation or "missing traversal")
    loop = records.remaining[0]
    if (
        not isinstance(loop, ast.For)
        or loop.orelse
        or ast.unparse(loop.target) != "lifecycle_class"
        or ast.unparse(loop.iter) != "classes"
    ):
        raise ValueError("expected a per-class traversal")
    walk = records.walk
    fn = walk.function
    if fn.name != "visit" or ast.unparse(fn.args) != "field_id, path":
        raise ValueError("unsupported callback inputs")
    i = loop.body.index(fn)
    if i < 5:
        raise ValueError("incomplete traversal setup")
    rows = loop.body[i - 5 : i + 4]
    diagnostics = [
        n
        for n in loop.body[: i - 5]
        if isinstance(n, ast.FunctionDef) and n.name == "add_diagnostic"
    ]
    if len(diagnostics) != 1 or not any(
        ast.unparse(n) == "diagnostic_count += 1" for n in diagnostics[0].body
    ):
        raise ValueError("missing diagnostic increment")
    require(
        rows[:5],
        "field_order = {field.field_id: field.field_order for field in class_fields}",
        "visiting = set()",
        "visited = set()",
        "ordered_field_ids = []",
        "cycle_found = False",
    )
    require(
        rows[6:],
        "for field in factory_fields:\n    visit(field.field_id, [field.field_id])\n    if cycle_found:\n        break",
        "if diagnostic_count:\n    continue",
        "eval_order_by_id = {field_id: eval_order for eval_order, field_id in enumerate(ordered_field_ids)}",
    )
    require(
        walk.callback,
        "cycle = path[path.index(field_id):]",
        "names = ' -> '.join((by_id[item].field_name for item in cycle))",
        "add_diagnostic(by_id[field_id], 'cycle', f'{lifecycle_class.class_name}: default_factory dependency cycle: {names}')",
    )
    if (
        ast.unparse(walk.adjacency)
        != "sorted(graph.get(field_id, ()), key=lambda item: field_order[item])"
    ):
        raise ValueError("unsupported provider enumeration")
    return ast.unparse(ast.Module(body=rows, type_ignores=[])) + "\n"


def generate(source: Fragment | str) -> str:
    # Offline replay recompiles the emitted composable. Both paths use Astichi Lean.
    fragment = (
        Fragment.compile("Traversal", source) if isinstance(source, str) else source
    )
    traversal_slice(fragment)
    path = HERE / "Traversal.yidl"
    lib = (
        compile_yidl_files({path.name: path.read_text()}, path.name)
        .concepts[path.stem]
        .proofs
    )
    return (
        "\n\n".join(
            [
                lib.render("Vocabulary").strip(),
                fragment.records.lean(),
                lib.render("Invariants", "Obligations").strip(),
            ]
        )
        + "\n"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    fragment = capture()
    code = generate(fragment)
    for file, content in ((BODY, fragment.source), (PROOF, code)):
        if args.check:
            if file.read_text() != content:
                raise SystemExit(
                    f"{file.name} differs from the Lifecycle composable or proofs"
                )
        else:
            file.write_text(content)
    print("Checked operation insertion and generated Astichi Lean projection")
