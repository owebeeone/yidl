"""Link the two generated reset bodies to the reusable slot theorem."""

from __future__ import annotations

import ast
from pathlib import Path
from types import ModuleType

from yidl.concept_parser import compile_yidl_files
from yidl.generation.data_def_sys import emit_concept_runtime_source
from yidl.lean import emit_lean

HERE = Path(__file__).parent


def translate(tree: ast.Module) -> str:
    """Accept a plain synchronous function with only supported slot clears."""
    # Compare the enclosing function too. A decorator or another top-level
    # statement could change the meaning of an otherwise identical body.
    shell = ast.parse("def rollback(state): pass")
    if len(tree.body) != 1 or not isinstance(fn := tree.body[0], ast.FunctionDef):
        raise ValueError("unsupported rollback module")
    expected = shell.body[0]
    assert isinstance(expected, ast.FunctionDef)
    expected.body = fn.body
    if ast.dump(tree) != ast.dump(shell):
        raise ValueError("unsupported rollback signature")
    result = "s"
    for stmt in fn.body:
        match stmt:
            case ast.Assign(
                targets=[ast.Attribute(value=ast.Name(id="state"), attr=slot)],
                value=ast.Constant(value=None),
            ) if slot in ("working", "staged"):
                result = f"({{ {result} with {slot} := none }})"
            case _:
                raise ValueError(f"unsupported rollback operation: {ast.unparse(stmt)}")
    return result


def generate_rollback(source: str) -> str:
    sources = {
        "Rollback.yidl": source,
        "SlotRules.yidl": (HERE / "SlotRules.yidl").read_text(),
    }
    concept = compile_yidl_files(sources, "Rollback.yidl").concepts["Rollback"]
    runtime = emit_concept_runtime_source(
        concept.plan.build_data_definition(),
        resources=concept.resources,
        assembly_plan=concept,
    )
    module = ModuleType("generated_rollback")
    exec(runtime, module.__dict__)

    def branch(audit: bool) -> str:
        builder = module.new_builder()
        builder.add(module.FieldsCollection, module.Field(field_id=0, is_audit=audit))
        return translate(module.build_Reset(builder.freeze()).to_executable_ast())

    return (
        emit_lean(concept)
        + "\n-- Generated from single-field rollback functions with field ID zero.\n"
        + "def assembledReset (audit : Bool) (s : Slots) : Slots :=\n"
        + f"  if audit then {branch(True)}\n  else {branch(False)}\n\n"
        + concept.proofs.render("CheckAssembly")
        + "\n"
    )


if __name__ == "__main__":
    source = (HERE / "Rollback.yidl").read_text()
    (HERE / "RollbackAssembly.lean").write_text(generate_rollback(source))
