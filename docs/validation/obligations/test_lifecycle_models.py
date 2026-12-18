"""Prove contracts over actual Lifecycle assembly and corrupt its inputs."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess

import pytest

HERE = Path(__file__).parent


def run_lean(path: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["lean", "-DwarningAsError=true", path.name],
        cwd=path.parent,
        text=True,
        capture_output=True,
    )


def test_lifecycle_library(tmp_path: Path) -> None:
    from lifecycle_models import render

    evidence = json.loads((HERE / "LifecycleInput.json").read_text())
    artifact = tmp_path / "LifecycleModels.lean"
    artifact.write_text(render(evidence))
    assert artifact.read_bytes() == (HERE / artifact.name).read_bytes()
    result = run_lean(artifact)
    assert result.returncode == 0, result.stdout + result.stderr
    for name in (
        "rollbackDefault",
        "commitDefault",
        "laterRefusal",
        "overrideFactory",
        "lazyTwice",
        "instanceIsolation",
        "coverage",
        "noWriteWhenInactive",
        "closeOrder",
        "releaseShared",
        "lastRelease",
        "underflow",
    ):
        assert name in result.stdout
    assert "sorryAx" not in result.stdout


@pytest.mark.parametrize(
    "before,after",
    [
        ("self._y_value_working = VOID", "self._y_audit_working = VOID"),
        (
            "self._y_scratch_working = VOID",
            "self._y_scratch_current = self._y_scratch_working",
        ),
        (
            "if derived is _HAS_DEFAULT_FACTORY:",
            "if derived is not _HAS_DEFAULT_FACTORY:",
        ),
        (
            "hidden = _Example_hidden_default_factory(seed=seed)",
            "seed = _Example_seed_default_factory()\n        hidden = _Example_hidden_default_factory(seed=seed)",
        ),
        ("state._y_cached_value = value", "state._y_local_value = value"),
        (
            "self._y_state._y_local_value = value",
            "self._y_state._y_simple_value = value",
        ),
        ("value.accepted()", "pass"),
        (
            "del value\n        raise AttributeError(f\"const field {'locked'!r} is read-only\")",
            "self._y_state._y_locked_value = value",
        ),
        (
            "state._y_require_active_transaction(1)",
            "state._y_require_active_transaction(0)",
        ),
        (
            "self._y_state._y_link_value = _y_validate_binding_value",
            "self._y_state._y_first_working = _y_validate_binding_value",
        ),
    ],
)
def test_implementation_fault_invalidates_evidence(
    tmp_path: Path, before: str, after: str
) -> None:
    from lifecycle_models import render

    evidence = json.loads((HERE / "LifecycleInput.json").read_text())
    original = evidence["methods"]
    evidence["methods"] = original.replace(before, after)
    assert original != evidence["methods"]
    artifact = tmp_path / "Defect.lean"
    artifact.write_text(render(evidence))
    result = run_lean(artifact)
    assert result.returncode != 0 and "error:" in result.stdout
    assert "unknown identifier" not in result.stdout.lower()
    assert "unexpected token" not in result.stdout.lower()


def test_missing_index_names_lost_field(tmp_path: Path) -> None:
    from lifecycle_models import render

    evidence = json.loads((HERE / "LifecycleInput.json").read_text())
    evidence["indexed"] = [r for r in evidence["indexed"] if r[0] != "Example.audit"]
    artifact = tmp_path / "Missing.lean"
    artifact.write_text(render(evidence))
    result = run_lean(artifact)
    assert result.returncode != 0 and "Example.audit" in result.stdout


def test_unmodelled_effect_is_unsupported() -> None:
    from lifecycle_models import render

    evidence = json.loads((HERE / "LifecycleInput.json").read_text())
    evidence["methods"] = evidence["methods"].replace(
        "value.accepted()", "value.external()"
    )
    with pytest.raises(ValueError, match="unsupported.*external"):
        render(evidence)


@pytest.mark.parametrize(
    "before,after",
    [
        ("self._y_state._y_local_value = value", "self._y_local_value = value"),
        ("state = self._y_state", "pass"),
        ("self._y_state._y_locked_value", "self._y_state._y_locked_value()"),
    ],
)
def test_cannot_substitute_a_receiver(before: str, after: str) -> None:
    from lifecycle_models import render

    evidence = json.loads((HERE / "LifecycleInput.json").read_text())
    evidence["methods"] = evidence["methods"].replace(before, after)
    with pytest.raises(ValueError, match="unsupported"):
        render(evidence)


@pytest.mark.parametrize(
    "method,before,after",
    [
        (
            "finalize",
            "self._closed = True\n        self._close()",
            "self._close()\n        self._closed = True",
        ),
        ("release", "self._ref_count <= 0", "self._ref_count < 0"),
        ("release", "self._ref_count == 0", "self._ref_count == 1"),
    ],
)
def test_callback_lifetime_mutations(
    tmp_path: Path, method: str, before: str, after: str
) -> None:
    from lifecycle_models import render

    evidence = json.loads((HERE / "LifecycleInput.json").read_text())
    assert before in evidence[method]
    evidence[method] = evidence[method].replace(before, after)
    artifact = tmp_path / "WrongLifetime.lean"
    artifact.write_text(render(evidence))
    result = run_lean(artifact)
    assert result.returncode != 0 and "rfl" in result.stdout
