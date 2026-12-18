"""Adversarial tests of real selections without changing the contract."""

import subprocess
from pathlib import Path

import pytest

HERE = Path(__file__).parent


def verify(tmp_path: Path, code: str) -> subprocess.CompletedProcess[str]:
    result = tmp_path / "Proof.lean"
    result.write_text(code)
    return subprocess.run(
        ["lean", "-DwarningAsError=true", result.name],
        cwd=tmp_path,
        capture_output=True,
        text=True,
    )


def test_all_binding_contracts(tmp_path: Path) -> None:
    from binding_plan import generate

    code = generate()
    assert code == (HERE / "BindingPlan.lean").read_text()
    result = verify(tmp_path, code)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "allClasses" in result.stdout and "foreignOwner" in result.stdout
    assert "assignedKey" in result.stdout and "noCollision" in result.stdout
    assert "managedGroup" in result.stdout
    assert "sorryAx" not in result.stdout


@pytest.mark.parametrize(
    "edge,old,new",
    [
        ("managed_default_properties", "TxIndex", "FieldOrder"),
        ("owned_rollback", "WorkingSlotName", "CurrentSlotName"),
        ("managed_working_properties", "HasOptionalNone", "HasFreeze"),
        ("managed_rollback", "rollback_fields_body", "prepare_commit_fields_body"),
        ("plain_properties", "FieldOwner", "FieldName"),
        ("managed_prepare_commit", "TxIndex", "FieldOrder"),
        (
            "managed_current_properties",
            "ManagedCurrentProperty",
            "ManagedWorkingProperty",
        ),
        ("default_factory_args", "ConsumerEvalOrder", "ConsumerFieldOrder"),
        ("lazy_setters", "Mutable", "HasDefault"),
    ],
)
def test_changed_source_rejected(tmp_path: Path, edge: str, old: str, new: str) -> None:
    from binding_plan import generate, saved

    compiled = saved()
    assert old in compiled[edge]
    compiled[edge] = compiled[edge].replace(old, new)
    result = verify(tmp_path, generate(compiled))
    assert result.returncode != 0
    assert "error:" in result.stdout and "rfl" in result.stdout
    assert "unknown identifier" not in result.stdout.lower()


def test_missing_route_is_not_vacuous() -> None:
    from binding_plan import generate, saved

    compiled = saved()
    del compiled["managed_default_properties"]
    with pytest.raises(ValueError, match="managed_default_properties"):
        generate(compiled)


@pytest.mark.parametrize(
    "resource,old,new",
    [
        ("BuildTransactionFactsBody", "seen[tx_key] = len(seen)", "seen[tx_key] = 0"),
        ("BuildTransactionFactsBody", "tx_index = seen[tx_key]", "tx_index = 0"),
        (
            "BuildOwnedFactsBody",
            "(field.field_owner, tx_key)",
            "(field.field_name, tx_key)",
        ),
        (
            "BuildTransientFactsBody",
            "working_slot_name=field.working_slot_name",
            "working_slot_name=field.current_slot_name",
        ),
    ],
)
def test_bad_index_input(resource: str, old: str, new: str) -> None:
    from binding_capture import LIFECYCLE, lifecycle
    from binding_inputs import check_inputs

    if not LIFECYCLE.is_dir():
        pytest.skip("optional Lifecycle reference checkout")
    source = lifecycle().resources[resource].source
    assert old in source
    with pytest.raises(ValueError):
        check_inputs(resource, source.replace(old, new, 1))


def test_live_binding_mutation(tmp_path: Path) -> None:
    from binding_capture import LIFECYCLE, extract, lifecycle
    from binding_plan import generate, render, saved
    from policy_families import POLICIES

    if not LIFECYCLE.is_dir():
        pytest.skip("optional Lifecycle reference checkout")
    actual = extract(lifecycle())
    assert {k: render(v) for k, v in actual.items()} == saved()
    covered = {w.name for route in actual.values() for _, w in route.cases}
    assert (set(POLICIES) - {"MutableLazy"}) | {"MutableLazySetter"} <= covered
    for p in LIFECYCLE.glob("*.yidl"):
        source = p.read_text()
        if p.name == "lifecycle_managed.yidl":
            source = source.replace(
                "external tx_index = TxIndex", "external tx_index = FieldOrder", 1
            )
        (tmp_path / p.name).write_text(source)
    wrong = extract(lifecycle(tmp_path))
    assert [k for k in actual if actual[k] != wrong[k]] == [
        "managed_default_properties"
    ]
    result = verify(tmp_path, generate({k: render(v) for k, v in wrong.items()}))
    assert (
        result.returncode != 0
        and "compiled_managed_default_properties" in result.stdout
    )
