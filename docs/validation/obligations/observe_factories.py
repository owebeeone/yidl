"""Pass harvested declaration facts and the independently produced schedule to Lean."""

from __future__ import annotations
import os
from pathlib import Path
import subprocess
import tempfile

from generate import HERE
from open_fragments import quote
from yidl.concept_parser import compile_yidl_files
from yidl.generation.assembly_runtime import AssemblyDiagnosticError

os.environ["YIDL_LIFECYCLE_CACHE"] = "off"
from yidl_lifecycle.lifecycle import (
    _build_lifecycle_container,
    _generated_lifecycle_base_module,
    harvest_lifecycle_definition,
    managed,
    initvar,
)


class Valid:
    volume: int = managed(default_factory=lambda height: height * 2)
    height: int = managed(default_factory=lambda area, cls: area // 2)
    area: int = initvar()


class Unknown:
    volume: int = managed(default_factory=lambda absent: absent)


class Cycle:
    height: int = managed(default_factory=lambda volume: volume)
    volume: int = managed(default_factory=lambda height: height)


def facts(cls: type, expected: str | None) -> str:
    harvested = harvest_lifecycle_definition(cls)
    rows = []
    factories = set()
    for field in harvested.field_facts:
        name = field["field_name"]
        args = "none"
        if field["has_default_factory"]:
            factories.add(name)
            args = (
                "some ["
                + ",".join(map(quote, field["default_factory_param_names"]))
                + "]"
            )
        flags = [
            field["init"],
            field["has_default"],
            field["field_kind"] == "initvar",
            field["field_kind"] == "static",
            field["allow_self_factory"],
        ]
        rows.append(
            f"⟨{quote(name)}, {args}, "
            + ", ".join(str(value).lower() for value in flags)
            + "⟩"
        )
    try:
        container = _build_lifecycle_container(
            _generated_lifecycle_base_module(), harvested
        )
    except AssemblyDiagnosticError as error:
        if expected is None or expected not in str(error):
            raise
        order = []
        print(str(error))
    else:
        if expected is not None:
            raise AssertionError(f"expected {expected}")
        steps = sorted(
            container.DefaultFactoryEvaluationSteps.sequence(),
            key=lambda step: step.eval_order,
        )
        order = [step.eval_field_name for step in steps]
        if (
            set(order) != factories
            or len(order) != len(factories)
            or [s.eval_order for s in steps] != list(range(len(order)))
        ):
            raise AssertionError("not a total factory schedule")
        print("Factory order", order)
    names = ", ".join(map(quote, order))
    result = "true" if expected is None else "false"
    return f'example : Factory.checked [{", ".join(rows)}] (fun s => ([{names}] : List String).idxOf s) = {result} := by decide\n'


if __name__ == "__main__":
    path = HERE / "FactoryChecks.yidl"
    plan = (
        compile_yidl_files({path.name: path.read_text()}, path.name)
        .concepts["FactoryChecks"]
        .proofs
    )
    code = plan.render("Names", "Ordering") + "\n"
    for cls, expected in [
        (Valid, None),
        (Unknown, "unknown name"),
        (Cycle, "dependency cycle"),
    ]:
        code += facts(cls, expected)
    with tempfile.TemporaryDirectory() as directory:
        test = Path(directory) / "Observed.lean"
        test.write_text(code)
        subprocess.run(
            ["lean", "-DwarningAsError=true", test.name], cwd=directory, check=True
        )
    print("Lean agreed with all three Lifecycle examples.")
