"""End-to-end verification and changes that must invalidate the evidence."""

from pathlib import Path
import subprocess
import sys

import pytest

HERE = Path(__file__).parent
SPEC = HERE / "Managed.yidl"


def generate(
    tmp_path: Path, source: str
) -> tuple[Path, subprocess.CompletedProcess[str]]:
    spec = tmp_path / "Input.yidl"
    spec.write_text(source)
    artifact = tmp_path / "Proof.lean"
    result = subprocess.run(
        [sys.executable, str(HERE / "generate.py"), str(spec), "-o", str(artifact)],
        cwd=tmp_path,
        text=True,
        capture_output=True,
    )
    return artifact, result


def check(artifact: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["lean", "-DwarningAsError=true", artifact.name],
        cwd=artifact.parent,
        text=True,
        capture_output=True,
    )


def test_standalone_production_proof(tmp_path: Path) -> None:
    artifact, result = generate(tmp_path, SPEC.read_text())
    assert result.returncode == 0, result.stderr
    assert artifact.read_bytes() == (HERE / "Managed.lean").read_bytes()
    (tmp_path / "Input.yidl").unlink()
    verified = check(artifact)
    assert verified.returncode == 0, verified.stdout + verified.stderr
    assert "RejectInactiveWrite" in verified.stdout
    assert "sorryAx" not in verified.stdout


@pytest.mark.parametrize(
    "before, after",
    [
        ("external tx_index = TxIndex", "external tx_index = 0"),
        (
            "state._y_require_active_transaction(astichi_bind_external(tx_index))",
            "pass",
        ),
        (
            "state._y_require_active_transaction(astichi_bind_external(tx_index))",
            'raise RuntimeError("always")',
        ),
    ],
)
def test_lean_rejects_invalid_production(
    tmp_path: Path, before: str, after: str
) -> None:
    source = SPEC.read_text()
    assert source.count(before) == 1
    artifact, result = generate(tmp_path, source.replace(before, after))
    assert result.returncode == 0, result.stderr
    verified = check(artifact)
    assert verified.returncode != 0
    assert "type mismatch" in verified.stdout.lower()


@pytest.mark.parametrize(
    "before, after, diagnostic",
    [
        ("prove RejectInactiveWrite[FieldId] using GuardedSetter", "", "proof offer"),
        (
            "[FieldId] using GuardedSetter",
            "[FieldOrder] using GuardedSetter",
            "FieldId",
        ),
        ("property TxIndex: int", "property TxIndex: str", "TxIndex"),
        ('where FieldKind == "managed"', 'where FieldKind == "owned"', "population"),
        ("subject DefaultSetter", "subject WorkingSetter", "subject"),
        ("field.TxKeyKey", "field.TxIndex", "TxIndex"),
        (
            "external working_slot = WorkingSlotName",
            "external working_slot = CurrentSlotName",
            "working_slot",
        ),
        (
            "apply managed_default_properties using ManagedDefaultFacadePropertyContributions",
            "",
            "production",
        ),
        ("if current == next_value:", "if (yield current):", "unsupported"),
    ],
)
def test_unsupported_is_not_a_pass(
    tmp_path: Path, before: str, after: str, diagnostic: str
) -> None:
    source = SPEC.read_text()
    assert before in source
    artifact, result = generate(tmp_path, source.replace(before, after))
    assert result.returncode != 0 and not artifact.exists()
    assert diagnostic.lower() in result.stderr.lower(), result.stderr


def test_checked_negative_witness(tmp_path: Path) -> None:
    from challenge import wrong_group, witness

    artifact = tmp_path / "Challenge.lean"
    artifact.write_text(witness(wrong_group(SPEC.read_text())))
    assert artifact.read_bytes() == (HERE / "WrongGroup.lean").read_bytes()
    verified = check(artifact)
    assert verified.returncode == 0, verified.stdout + verified.stderr
    assert "Yidl.wrongGroup" in verified.stdout and "sorryAx" not in verified.stdout


def test_matcher_is_lowered_from_the_spec(tmp_path: Path) -> None:
    source = SPEC.read_text().replace(
        'Compare == "identity"', 'Compare == "by_reference"'
    )
    artifact, result = generate(tmp_path, source)
    assert result.returncode == 0, result.stderr
    assert 'field.compare == "by_reference"' in artifact.read_text()
    verified = check(artifact)
    assert verified.returncode == 0, verified.stdout + verified.stderr


def test_library_proves_rollback_and_reuses_theorem(tmp_path: Path) -> None:
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "yidl.lean",
            str(HERE / "Rollback.yidl"),
            "--source",
            str(HERE / "SlotRules.yidl"),
            "--concept",
            "Rollback",
            "-o",
            str(tmp_path / "Rollback.lean"),
        ],
        text=True,
        capture_output=True,
    )
    assert result.returncode == 0, result.stderr
    lean = tmp_path / "Rollback.lean"
    assert lean.read_bytes() == (HERE / "Rollback.lean").read_bytes()
    checked = check(lean)
    assert checked.returncode == 0, checked.stdout + checked.stderr
    assert "verify_Restore" in checked.stdout
    assert "verify_ClearAudit" in checked.stdout


def test_rollback_evidence_tracks_the_assembled_code(tmp_path: Path) -> None:
    from check_rollback import generate_rollback

    source = (HERE / "Rollback.yidl").read_text()
    artifact = tmp_path / "RollbackAssembly.lean"
    artifact.write_text(generate_rollback(source))
    assert artifact.read_bytes() == (HERE / artifact.name).read_bytes()
    checked = check(artifact)
    assert checked.returncode == 0, checked.stdout + checked.stderr
    assert "verifiedReset" in checked.stdout and "sorryAx" not in checked.stdout
    # The obligation, matcher and handwritten model stay the same. Break
    # each generated implementation separately by leaving one slot live.
    for first, second in [("staged", "working"), ("working", "staged")]:
        pair = f"state.{first} = None\n        state.{second} = None"
        assert source.count(pair) == 1
        artifact.write_text(
            generate_rollback(source.replace(pair, f"state.{first} = None"))
        )
        failed = check(artifact)
        assert failed.returncode != 0 and "rfl" in failed.stdout
    with pytest.raises(ValueError, match="unsupported"):
        generate_rollback(source.replace("state.staged = None", "state.external()"))


@pytest.mark.parametrize(
    "before,after",
    [
        (
            "        prove Restore[FieldId] using RestoreSlots\n    }\n    contribution AuditReset",
            "    }\n    contribution AuditReset",
        ),
        (
            "        prove ClearAudit[FieldId] using Restore[FieldId]",
            "        prove ClearAudit[FieldId] using Restore[FieldId]\n        prove Other[FieldId] using RestoreSlots",
        ),
    ],
)
def test_missing_or_unknown_proof_branch(
    tmp_path: Path, before: str, after: str
) -> None:
    from yidl.concept_parser import compile_yidl_files, YidlSymbolError
    from yidl.lean import emit_lean

    source = (HERE / "Rollback.yidl").read_text()
    assert before in source
    sources = {
        "Rollback.yidl": source.replace(before, after),
        "SlotRules.yidl": (HERE / "SlotRules.yidl").read_text(),
    }
    if "Other" in after:
        with pytest.raises(YidlSymbolError, match="Other"):
            compile_yidl_files(sources, "Rollback.yidl")
        return
    artifact = tmp_path / "Incomplete.lean"
    artifact.write_text(
        emit_lean(compile_yidl_files(sources, "Rollback.yidl").concepts["Rollback"])
    )
    result = check(artifact)
    assert result.returncode != 0 and "grind" in result.stdout


def test_factory_ranking_and_cycle(tmp_path: Path) -> None:
    from yidl.concept_parser import compile_yidl_files

    source = (HERE / "FactoryChecks.yidl").read_text()
    program = compile_yidl_files({"FactoryChecks.yidl": source}, "FactoryChecks.yidl")
    artifact = tmp_path / "Factories.lean"
    artifact.write_text(
        program.concepts["FactoryChecks"].proofs.render("Examples") + "\n"
    )
    assert artifact.read_bytes() == (HERE / "FactoryChecks.lean").read_bytes()
    verified = check(artifact)
    assert verified.returncode == 0, verified.stdout + verified.stderr
    assert "noCycle" in verified.stdout


def test_reference_and_transient_models(tmp_path: Path) -> None:
    from yidl.concept_parser import compile_yidl_files

    path = HERE / "FieldLifetime.yidl"
    source = (
        compile_yidl_files({path.name: path.read_text()}, path.name)
        .concepts["FieldLifetime"]
        .proofs
    )
    artifact = tmp_path / "Lifetime.lean"
    artifact.write_text(source.render("Checks") + "\n")
    assert artifact.read_bytes() == (HERE / "FieldLifetime.lean").read_bytes()
    result = check(artifact)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "closeOnce" in result.stdout


def test_two_providers_are_not_unique(tmp_path: Path) -> None:
    from yidl.concept_parser import compile_yidl_files
    from yidl.lean import emit_lean

    source = (HERE / "Rollback.yidl").read_text()
    edge = "apply changes from field: Fields using Resets"
    source = source.replace(
        edge, edge + "\n        apply again from field: Fields using Resets"
    )
    module = compile_yidl_files(
        {
            "Rollback.yidl": source,
            "SlotRules.yidl": (HERE / "SlotRules.yidl").read_text(),
        },
        "Rollback.yidl",
    )
    artifact = tmp_path / "Duplicate.lean"
    artifact.write_text(emit_lean(module.concepts["Rollback"]))
    verified = check(artifact)
    assert verified.returncode != 0 and "grind" in verified.stdout


def test_default_matcher_is_not_proof_of_a_missing_branch(tmp_path: Path) -> None:
    from yidl.concept_parser import compile_yidl_files
    from yidl.lean import emit_lean

    source = (HERE / "Rollback.yidl").read_text()
    source = source.replace(
        "        prove Restore[FieldId] using RestoreSlots\n        prove ClearAudit",
        "        prove ClearAudit",
    )
    module = compile_yidl_files(
        {
            "Rollback.yidl": source,
            "SlotRules.yidl": (HERE / "SlotRules.yidl").read_text(),
        },
        "Rollback.yidl",
    )
    artifact = tmp_path / "Hole.lean"
    artifact.write_text(emit_lean(module.concepts["Rollback"]))
    verified = check(artifact)
    assert verified.returncode != 0 and "grind" in verified.stdout


def test_observations_cannot_skip_an_expected_field(tmp_path: Path) -> None:
    from yidl.concept_parser import compile_yidl_files
    from yidl.lean import emit_lean

    path = HERE / "FieldPolicies.yidl"
    program = compile_yidl_files({path.name: path.read_text()}, path.name).concepts[
        "FieldPolicies"
    ]
    assert len(program.proofs.obligations) == 10
    prelude = (HERE / "Observations.lean").read_text()
    complete = emit_lean(program, prelude=prelude)
    assert complete == (HERE / "FieldPolicies.lean").read_text()
    artifact = tmp_path / "FieldPolicies.lean"
    artifact.write_text(complete)
    result = check(artifact)
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stdout.count("verify_") == 10
    for altered in (
        complete.replace('  ("binding", [1, 1]),\n', "", 1),
        complete.replace(
            '("classvar", [0, 10, 10, 15])', '("classvar", [0, 10, 10, 42])', 1
        ),
    ):
        assert altered != complete
        artifact.write_text(altered)
        result = check(artifact)
        assert result.returncode != 0 and "decide" in result.stdout
