"""Sweep a YIDL package for field names that change what its generated code means.

Run from this directory, with the package importable:

    python check.py undoable
    python check.py lifecycle state schema

With no names, every identifier in the package's templates and every Python
builtin is tried. Each name is declared as one field of a two-field class, for
every field kind, in both positions. Nothing generated is executed.
"""

from __future__ import annotations

import ast
import os
import sys
from collections.abc import Mapping
from dataclasses import dataclass, field

os.environ.setdefault("YIDL_UNDOABLE_CACHE", "off")

from isolation import GenerationDiffers, Violation, compare  # noqa: E402
from packages import COMPANION, PACKAGES, FieldDeclaration, Package, Refused  # noqa: E402

FRESH = "zq_fresh"
FRESH_CLASS = "ZqFresh"


@dataclass
class NameReport:
    """Everything found for one candidate name."""

    name: str
    findings: dict[str, set[str]] = field(default_factory=dict)
    refusals: dict[str, set[str]] = field(default_factory=dict)

    def add(self, kind: str, violations: list[Violation]) -> None:
        for violation in violations:
            self.findings.setdefault(violation.describe(), set()).add(kind)


def _fields(name: str, kind: str, package: Package, name_first: bool) -> tuple[FieldDeclaration, ...]:
    subject = FieldDeclaration(name, kind)
    companion = FieldDeclaration(COMPANION, package.neutral_kind)
    return (subject, companion) if name_first else (companion, subject)


def check_name(name: str, package: Package, baselines: dict[tuple[object, ...], ast.Module]) -> NameReport:
    report = NameReport(name)
    for kind in package.kinds:
        for name_first in (True, False):
            for index, options in enumerate(package.option_sets):
                key = (kind, name_first, index)
                if key not in baselines:
                    baselines[key] = package.generate(_fields(FRESH, kind, package, name_first), options)
                try:
                    real = package.generate(_fields(name, kind, package, name_first), options)
                except Refused as refusal:
                    report.refusals.setdefault(str(refusal), set()).add(kind)
                    continue
                except Exception as error:  # noqa: BLE001 - any failure for this name only is a finding
                    report.add(kind, [GenerationDiffers("generation", f"{type(error).__name__}: {error}")])
                    continue
                report.add(kind, compare(real, baselines[key], {name: FRESH}))
    return report


def check_shapes(name: str, package: Package, baselines: dict[tuple[object, ...], ast.Module]) -> NameReport:
    """Check one name in the further class shapes the package adapter lists."""

    report = NameReport(name)
    for shape in package.shapes():
        key = ("shape", shape.label)
        if key not in baselines:
            baselines[key] = package.generate_shape(shape, FRESH)
        try:
            real = package.generate_shape(shape, name)
        except Refused as refusal:
            report.refusals.setdefault(str(refusal), set()).add(shape.label)
            continue
        except Exception as error:  # noqa: BLE001 - any failure for this name only is a finding
            report.add(shape.label, [GenerationDiffers("generation", f"{type(error).__name__}: {error}")])
            continue
        report.add(shape.label, compare(real, baselines[key], {name: FRESH}))
    return report


def check_class_name(name: str, package: Package, baselines: dict[tuple[object, ...], ast.Module]) -> NameReport:
    """Check one name as the declared class's name, on a class with a field of every kind."""

    report = NameReport(name)
    fields = tuple(FieldDeclaration(f"zq_{kind}", kind) for kind in package.kinds)
    for index, options in enumerate(package.option_sets):
        key = ("class", index)
        if key not in baselines:
            baselines[key] = package.generate(fields, options, FRESH_CLASS)
        try:
            real = package.generate(fields, options, name)
        except Refused as refusal:
            report.refusals.setdefault(str(refusal), set()).add("class")
            continue
        except Exception as error:  # noqa: BLE001 - any failure for this name only is a finding
            report.add("class", [GenerationDiffers("generation", f"{type(error).__name__}: {error}")])
            continue
        report.add("class", compare(real, baselines[key], {name: FRESH_CLASS}))
    return report


def _kinds(found: set[str], package: Package) -> str:
    return "every kind" if found == set(package.kinds) else ", ".join(sorted(found))


def main(arguments: list[str]) -> int:
    if not arguments or arguments[0] not in PACKAGES:
        print(f"usage: check.py {{{'|'.join(PACKAGES)}}} [NAME ...]", file=sys.stderr)
        return 2
    package = PACKAGES[arguments[0]]()
    names = sorted(arguments[1:] or package.candidate_names())
    baselines: dict[tuple[object, ...], ast.Module] = {}
    flagged: list[str] = []
    refused: list[str] = []
    clean = 0
    for name in names:
        report = check_name(name, package, baselines)
        if report.findings:
            flagged.append(name)
            print(f"FLAGGED {name}")
            for text, kinds in sorted(report.findings.items()):
                print(f"    [{_kinds(kinds, package)}] {text}")
        elif report.refusals:
            refused.append(name)
            reason: Mapping[str, set[str]] = report.refusals
            print(f"REFUSED {name}: {sorted(reason)[0]}")
        else:
            clean += 1
    print()
    print(f"{len(names)} names tried: {len(flagged)} flagged, {len(refused)} refused by the package, {clean} clean")
    print("flagged:", ", ".join(flagged) or "none")
    return 1 if flagged else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
