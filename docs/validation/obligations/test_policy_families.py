"""Exercise family proofs against materialized contributions before class assembly."""

from __future__ import annotations

from pathlib import Path
import subprocess

import pytest

HERE = Path(__file__).parent


def verify(directory: Path, source: str) -> subprocess.CompletedProcess[str]:
    path = directory / "PolicyFamilies.lean"
    path.write_text(source)
    return subprocess.run(
        ["lean", "-DwarningAsError=true", path.name],
        cwd=directory,
        text=True,
        capture_output=True,
    )


def test_portable_family_theorems(tmp_path: Path) -> None:
    from policy_families import generate

    output = generate()
    assert output == (HERE / "PolicyFamilies.lean").read_text()
    checked = verify(tmp_path, output)
    assert checked.returncode == 0, checked.stdout + checked.stderr
    for name in (
        "groupIsolation",
        "oneVisit",
        "transactionAccess",
        "success",
        "plainStorage",
        "immutable",
        "lazyPolicy",
        "override",
        "hiddenSeed",
        "conversionRoundTrip",
        "optionalNone",
        "sharedDefault",
        "releasePrefix",
    ):
        assert name in checked.stdout
    assert "sorryAx" not in checked.stdout
    assert checked.stdout.count(".verify_") == 10


def test_missing_policy_cannot_pass() -> None:
    from policy_families import generate

    contracts = (HERE / "FamilyObligations.yidl").read_text()
    offer = "prove TransactionalOwner[FieldId] using Policies"
    assert contracts.count(offer) == 1
    with pytest.raises(ValueError, match="missing proof offer for TransactionalOwner"):
        generate(contracts=contracts.replace(offer, ""))


@pytest.mark.parametrize(
    "before,after",
    [
        ("state._y_cell_value = value", "state._y_cell_working = value"),
        ("self._y_cell_working = VOID", "self._y_cell_current = VOID"),
        ("if cell is _HAS_DEFAULT_FACTORY:", "if cell is not _HAS_DEFAULT_FACTORY:"),
        ("value.accepted()", "pass"),
        ("state._y_cell_working = next_value", "state._y_cell_current = next_value"),
        ("freeze(self._y_cell_working)", "thaw(self._y_cell_working)"),
    ],
)
def test_fault_in_a_policy_breaks_its_law(
    tmp_path: Path, before: str, after: str
) -> None:
    from policy_families import generate

    evidence = (HERE / "PolicyBodies.txt").read_text()
    assert before in evidence
    checked = verify(tmp_path, generate(evidence.replace(before, after)))
    assert checked.returncode != 0
    assert "error:" in checked.stdout
    assert "unknown identifier" not in checked.stdout.lower()
    assert "unexpected token" not in checked.stdout.lower()


def test_constant_index_cannot_be_promoted_to_a_parameter() -> None:
    from policy_families import generate

    evidence = (HERE / "PolicyBodies.txt").read_text()
    wrong = evidence.replace(
        "_y_require_active_transaction(1)", "_y_require_active_transaction(0)"
    )
    assert wrong != evidence
    with pytest.raises(ValueError, match="transaction index"):
        generate(wrong)
