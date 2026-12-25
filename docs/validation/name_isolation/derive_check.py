"""Derive a package's exclusion sets from its templates and test them.

Run from this directory, with the package importable:

    python derive_check.py undoable
    python derive_check.py lifecycle state lifecycle_field_names
    python derive_check.py undoable --sweep

The exclusion set comes from the templates alone. Each name in it, and any
extra name given, is then put through the one-assembly check in ``check.py``
to see whether the derived set and the generated code agree. ``--sweep`` puts
every template identifier and builtin through that check as well, so a name
the derivation missed would show.
"""

from __future__ import annotations

import ast
import keyword
import os
import re
import sys
from collections.abc import Mapping
from dataclasses import dataclass, field

os.environ.setdefault("YIDL_UNDOABLE_CACHE", "off")

from check import FRESH, check_class_name, check_name, check_shapes  # noqa: E402
from derive import Derivation, Reason, derive  # noqa: E402
from packages import COMPANION, PACKAGES, FieldDeclaration, Package  # noqa: E402


@dataclass
class Provenance:
    """How the package's properties relate to a field's declared name."""

    unchanged: set[str] = field(default_factory=set)
    patterns: dict[str, set[str]] = field(default_factory=dict)


def provenance(package: Package, plan: object) -> Provenance:
    """Declare a field with a name used nowhere else and see where the name goes."""

    storage = {prop.storage_name: prop.name for prop in plan.properties.values()}
    found = Provenance()
    for kind in package.kinds:
        declared = (FieldDeclaration(FRESH, kind), FieldDeclaration(COMPANION, package.neutral_kind))
        for fact in package.field_facts(declared):
            if FRESH not in fact.values():
                continue
            for key, value in fact.items():
                if key not in storage or not isinstance(value, str):
                    continue
                if value == FRESH:
                    found.unchanged.add(storage[key])
                elif FRESH in value:
                    found.patterns.setdefault(storage[key], set()).add(value)
    return found


def _source_names(pattern: str, exclusions: Mapping[str, set[Reason]]) -> dict[str, str]:
    """Return field names whose derived identifier would equal an excluded name."""

    prefix, _, suffix = pattern.partition(FRESH)
    shape = re.compile(re.escape(prefix) + "(.+)" + re.escape(suffix))
    found: dict[str, str] = {}
    for name in exclusions:
        matched = shape.fullmatch(name)
        if matched and matched.group(1).isidentifier() and not keyword.iskeyword(matched.group(1)):
            found[matched.group(1)] = name
    return found


def _reasons(reasons: set[Reason]) -> str:
    texts = sorted(reason.describe() for reason in reasons)
    more = f" (and {len(texts) - 1} more)" if len(texts) > 1 else ""
    return texts[0] + more


def _report(title: str, names: list[str], exclusions: Mapping[str, set[Reason]]) -> None:
    print(f"\n{title}: {len(names)}")
    for name in names:
        print(f"    {name}: {_reasons(exclusions[name])}" if name in exclusions else f"    {name}")


def main(arguments: list[str]) -> int:
    sweep = "--sweep" in arguments
    arguments = [item for item in arguments if item != "--sweep"]
    if not arguments or arguments[0] not in PACKAGES:
        print(f"usage: derive_check.py {{{'|'.join(PACKAGES)}}} [--sweep] [NAME ...]", file=sys.stderr)
        return 2
    package = PACKAGES[arguments[0]]()
    plan = package.plan()
    derivation: Derivation = derive(plan)
    print(f"{len(derivation.pieces)} templates, {len(derivation.uses)} uses")
    for problem in (*derivation.unreadable, *derivation.unresolved):
        print(f"    not analysed: {problem}")

    source = provenance(package, plan)
    supplied = set(derivation.properties())
    direct = sorted(source.unchanged & supplied)
    print(f"properties that carry a field name unchanged into an identifier: {', '.join(direct) or 'none'}")
    for prop in sorted(set(source.patterns) & supplied):
        shapes = ", ".join(sorted(pattern.replace(FRESH, "<name>") for pattern in source.patterns[prop]))
        print(f"properties built from a field name: {prop} as {shapes}")
    exclusions: dict[str, set[Reason]] = {}
    for prop in direct:
        for name, reasons in derivation.exclusions(prop).items():
            exclusions.setdefault(name, set()).update(reasons)
        print(f"    {prop}: {len(derivation.placements(prop))} placements")

    derived: dict[str, str] = {}
    for prop in sorted(set(source.patterns) & supplied):
        own = derivation.exclusions(prop)
        for pattern in sorted(source.patterns[prop]):
            for field_name, target in _source_names(pattern, own).items():
                derived[field_name] = f"{prop} would be {target}, which is {_reasons(own[target])}"
    others = sorted(supplied - set(direct) - set(source.patterns) - {package.class_property})

    names = set(exclusions) | set(derived) | set(arguments[1:])
    if sweep:
        names |= package.candidate_names()
    baselines: dict[tuple[object, ...], ast.Module] = {}
    flagged: dict[str, str] = {}
    refused: list[str] = []
    clean: list[str] = []
    shaped: dict[str, str] = {}
    for name in sorted(names):
        if not name.isidentifier() or keyword.iskeyword(name):
            continue
        report = check_name(name, package, baselines)
        if report.findings:
            flagged[name] = sorted(report.findings)[0]
        elif report.refusals:
            refused.append(name)
        else:
            clean.append(name)

    predicted = set(exclusions) | set(derived)
    for name in [item for item in clean if item in predicted]:
        further = check_shapes(name, package, baselines)
        if further.findings:
            text, labels = sorted(further.findings.items())[0]
            shaped[name] = f"in {sorted(labels)[0]}: {text}"
            clean.remove(name)
    _report("exclusion set for a field name", sorted(exclusions), exclusions)
    if derived:
        print(f"\nfield names whose derived identifier meets a template name: {len(derived)}")
        for name, text in sorted(derived.items()):
            print(f"    {name}: {text}")
    _report("of those, refused by the package", [name for name in refused if name in predicted], {})
    _report("of those, flagged by the one-assembly check", [name for name in flagged if name in predicted], {})
    print(f"\nof those, flagged only in a class shape the sweep does not declare: {len(shaped)}")
    for name, text in sorted(shaped.items()):
        print(f"    {name}: {text}")
    _report("of those, not flagged in any class tried", [name for name in clean if name in predicted], exclusions)
    missed = [name for name in flagged if name not in predicted]
    print(f"\nflagged by the one-assembly check but outside the derived set: {len(missed)}")
    for name in missed:
        print(f"    {name}: {flagged[name]}")
    print(f"\n{len(names)} names put through the one-assembly check" + (" (full sweep)" if sweep else ""))
    class_exclusions = derivation.exclusions(package.class_property)
    class_found: dict[str, list[str]] = {"flagged": [], "refused": [], "clean": []}
    for name in sorted(class_exclusions):
        if not name.isidentifier() or keyword.iskeyword(name):
            continue
        report = check_class_name(name, package, baselines)
        class_found["flagged" if report.findings else "refused" if report.refusals else "clean"].append(name)
    _report("exclusion set for the class name", sorted(class_exclusions), class_exclusions)
    _report("of those, refused by the package", class_found["refused"], {})
    _report("of those, flagged on a class with a field of every kind", class_found["flagged"], {})
    _report("of those, not flagged on that class", class_found["clean"], class_exclusions)
    if others:
        print(f"\nother supplied identifiers, not judged here: {', '.join(others)}")
    return 1 if missed else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
