"""Check the DFS theorem, its Lifecycle source binding and sensitivity to real mutations."""

from pathlib import Path
import subprocess
from textwrap import indent
from types import SimpleNamespace

import pytest


def check(tmp_path: Path, code: str) -> subprocess.CompletedProcess[str]:
    path = tmp_path / "Traversal.lean"
    path.write_text(code)
    return subprocess.run(
        ["lean", "-DwarningAsError=true", path.name],
        cwd=tmp_path,
        text=True,
        capture_output=True,
    )


def test_proof(tmp_path: Path) -> None:
    from traversal import BODY, PROOF, generate

    code = generate(BODY.read_text())
    assert code == PROOF.read_text()
    result = check(tmp_path, code)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "sorryAx" not in result.stdout
    for theorem in (
        "inputOrder",
        "fromRecords",
        "traversalCorrect",
        "rejectsIffCycle",
        "acceptsIffAcyclic",
        "orderedOnce",
    ):
        assert theorem in result.stdout


@pytest.mark.parametrize(
    "old,new",
    [
        ("item.class_order", "item.field_order"),
        ("item.field_order", "item.class_order"),
        ("if field_id in visiting:", "if field_id in visited:"),
        ("or field_id in visited:", "or field_id in visiting:"),
        ("ordered_field_ids.append(field_id)", "ordered_field_ids.insert(0, field_id)"),
        (
            "visit(provider_id, [*path, provider_id])",
            "visit(field_id, [*path, provider_id])",
        ),
    ],
)
def test_faults_in_program_break_proof(tmp_path: Path, old: str, new: str) -> None:
    from traversal import BODY, generate

    body = BODY.read_text()
    assert old in body
    result = check(tmp_path, generate(body.replace(old, new)))
    assert result.returncode != 0
    assert "error:" in result.stdout
    assert "unknown identifier" not in result.stdout.lower()
    assert "unexpected token" not in result.stdout.lower()


@pytest.mark.parametrize(
    "old,new",
    [
        ("visiting.remove(field_id)", "visited.clear()"),
        ("cycle_found = True", "cycle_found = False"),
        ("if diagnostic_count:", "if False:"),
        ("visited.add(field_id)", ""),
        (
            "for field in factory_fields:\n        visit(",
            "for field in factory_fields[1:]:\n        visit(",
        ),
        (
            "visiting.add(field_id)",
            "visiting.add(field_id)\n        ordered_field_ids.append(field_id)",
        ),
    ],
)
def test_unknown_transitions_fail_closed(old: str, new: str) -> None:
    from traversal import BODY, generate

    body = BODY.read_text()
    assert old in body
    with pytest.raises(ValueError):
        generate(body.replace(old, new))


def test_fresh_traversal() -> None:
    from traversal import capture, BODY, PROOF, generate
    from binding_capture import LIFECYCLE

    if not LIFECYCLE.is_dir():
        pytest.skip("optional Lifecycle reference checkout")
    fragment = capture()
    assert fragment.source == BODY.read_text()
    assert fragment.records.walk is not None
    assert fragment.records.lean() in fragment.lean()
    assert fragment.records.lean() in PROOF.read_text()
    assert generate(fragment) == PROOF.read_text()


def test_changed_runtime_must_fail() -> None:
    from traversal import BODY, validate_runtime
    from open_fragments import Fragment

    fragment = Fragment.compile("Traversal", BODY.read_text())
    with pytest.raises(ValueError, match="runtime"):
        validate_runtime(
            fragment,
            "def run_build_default_factory_facts(builder):\n    ctx = None\n    pass",
        )


def test_python_and_lean_all_small_graphs(tmp_path: Path) -> None:
    """Match exact order or first back-edge target with both forward and reverse roots."""
    from traversal import BODY, generate, traversal_slice

    from open_fragments import Fragment

    piece = Fragment.compile("Traversal", BODY.read_text())
    code = generate(piece)  # validates the supported syntax before execution
    source = traversal_slice(piece)
    wrapper = (
        """def run(class_fields, factory_fields, graph):
    by_id = {f.field_id:f for f in class_fields}
    diagnostic_count = 0
    def add_diagnostic(field, suffix, message):
        nonlocal diagnostic_count, repeated
        diagnostic_count += 1
        repeated = field.field_id
    repeated = None
    for lifecycle_class in [SimpleNamespace(class_name='Example')]:
"""
        + indent(source, "        ")
        + """
        return str(list(eval_order_by_id))
    assert diagnostic_count == 1
    return f"cycle {repeated}"
"""
    )
    namespace = {"SimpleNamespace": SimpleNamespace}
    exec(wrapper, namespace)
    code += r"""
open Traversal in
#eval show IO Unit from do
  for n in List.range 4 do
    let nodes := List.range n
    for mask in List.range (2 ^ (n*n)) do
      let g : Graph := fun x => nodes.filter (fun y => mask.testBit (x*n+y))
      for roots in [nodes, nodes.reverse] do
        match traverse g roots with
        | .ok order => IO.println s!"result {order}"
        | .error (some u) => IO.println s!"result cycle {u}"
        | .error none => IO.println "result exhausted"
"""
    result = check(tmp_path, code)
    assert result.returncode == 0, result.stdout + result.stderr
    actual = iter(
        line.removeprefix("result ")
        for line in result.stdout.splitlines()
        if line.startswith("result ")
    )
    for n in range(4):
        fields = [
            SimpleNamespace(field_id=i, field_order=i, field_name=f"f{i}")
            for i in range(n)
        ]
        for mask in range(1 << (n * n)):
            graph = {
                x: {y for y in range(n) if mask & (1 << (x * n + y))} for x in range(n)
            }
            for roots in (fields, fields[::-1]):
                assert next(actual, None) == namespace["run"](fields, roots, graph), (
                    n,
                    mask,
                    roots,
                )
    assert next(actual, None) is None
