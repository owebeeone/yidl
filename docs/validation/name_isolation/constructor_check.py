"""Prove that no accepted field name can break a package's constructor.

Run from this directory, with Lean installed and the package importable:

    python constructor_check.py undoable
    python constructor_check.py undoable --write
    python constructor_check.py undoable --sweep

Three things are checked. The committed Lean file must match the package's
templates (``--write`` updates it). Lean must accept it. And the model must
agree with generated Python about which names collide, for names that do and
names that do not. ``--sweep`` tries every template identifier and builtin as
a field name instead of only the constructor's own. No generated code is run.
"""

from __future__ import annotations

import ast
import functools
import itertools
import os
import subprocess
import sys
import tempfile
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path

os.environ.setdefault("YIDL_UNDOABLE_CACHE", "off")

from constructor_model import (  # noqa: E402
    Constructor,
    Name,
    Own,
    Refusals,
    Supplied,
    lean_data,
    lean_refusals,
    lean_source,
    read_constructor,
)
from constructor_observation import Field, Meaning, Observation, Occurrences, Text, observe, occurrences  # noqa: E402
from derive import Derivation  # noqa: E402
from packages import FieldDeclaration, UndoablePackage  # noqa: E402

HERE = Path(__file__).parent
GENERAL = HERE / "lean" / "ConstructorNames.lean"
GENERATED: Mapping[str, Path] = {"undoable": Path("lean/UndoableConstructor.lean")}
NAMESPACES: Mapping[str, str] = {"undoable": "Undoable"}
FIELD_NAME = "FieldName"


# -- Lean --------------------------------------------------------------------


@dataclass(frozen=True)
class LeanResult:
    ok: bool
    output: str


@functools.cache
def _library() -> tempfile.TemporaryDirectory[str]:
    """Compile the general model once per process."""

    folder = tempfile.TemporaryDirectory(prefix="constructor-names-")
    compiled = Path(folder.name) / "ConstructorNames.olean"
    result = subprocess.run(
        ["lean", "-DwarningAsError=true", "-o", str(compiled), str(GENERAL)], text=True, capture_output=True, check=False
    )
    if result.returncode != 0:
        raise RuntimeError(f"Lean rejects the general model:\n{result.stdout}{result.stderr}")
    return folder


def lean_accepts(source: str, *, general: str | None = "ConstructorNames", files: Mapping[str, str] | None = None) -> LeanResult:
    """Run Lean on ``source``. With ``general=None`` it stands alone."""

    environment = dict(os.environ)
    if general is not None:
        environment["LEAN_PATH"] = _library().name
    with tempfile.TemporaryDirectory(prefix="constructor-check-") as folder:
        (Path(folder) / "Check.lean").write_text(source, encoding="utf-8")
        for name, text in (files or {}).items():
            (Path(folder) / name).write_text(text, encoding="utf-8")
        result = subprocess.run(
            ["lean", "-DwarningAsError=true", "Check.lean"],
            cwd=folder,
            env=environment,
            text=True,
            capture_output=True,
            check=False,
        )
    return LeanResult(result.returncode == 0, result.stdout + result.stderr)


def uncovered_names(namespace: str, constructor: Constructor, refusals: Refusals) -> tuple[str, ...]:
    """Ask Lean which names can break the constructor and are not refused."""

    query = f"#eval IO.println (String.intercalate \" \" (uncovered {namespace}.template {namespace}.refusals))\n"
    source = lean_data(namespace, constructor) + "\n" + lean_refusals(refusals) + f"\nend {namespace}\n" + query
    result = lean_accepts(source)
    if not result.ok:
        raise RuntimeError(result.output)
    return tuple(sorted(set(result.output.split())))


@dataclass(frozen=True)
class Case:
    """One selection of pieces with one choice of names."""

    insertions: tuple[tuple[int, int], ...]
    names: tuple[str, ...]


_QUERY = """
def describe : Occ → String
  | .own text => "own:" ++ text
  | .field index => "field:" ++ toString index

def number (text : String) : Nat := text.toNat!

def answer (line : String) : String :=
  match line.splitOn "|" with
  | [chosen, given] =>
    let names := (given.splitOn ",").toArray
    let ins : List Insertion := (chosen.splitOn ",").filterMap fun item =>
      match item.splitOn ":" with
      | [piece, field] => (template.pieces[number piece]?).map (·, number field)
      | _ => none
    let σ := fun index => names.getD index "<no such field>"
    let pairs := (shared template ins σ).map fun e => describe e.1 ++ "=" ++ describe e.2
    let gone := (replaced template ins σ).map toString
    ",".intercalate pairs ++ "|" ++ ",".intercalate (duplicates template ins σ) ++ "|" ++ ",".intercalate gone
  | _ => "unreadable case"

#eval show IO Unit from do
  for line in ← IO.FS.lines "cases.txt" do
    IO.println (answer line)
"""


def _meaning(text: str) -> Meaning:
    role, _, value = text.partition(":")
    return Field(int(value)) if role == "field" else Text(value)


def _items(text: str) -> list[str]:
    return [item for item in text.split(",") if item]


def model_answers(namespace: str, constructor: Constructor, cases: tuple[Case, ...]) -> tuple[Observation, ...]:
    """Let Lean evaluate the proved definitions on each case."""

    lines = [f"{','.join(f'{piece}:{field}' for piece, field in case.insertions)}|{','.join(case.names)}" for case in cases]
    source = lean_data(namespace, constructor) + _QUERY + f"\nend {namespace}\n"
    result = lean_accepts(source, files={"cases.txt": "\n".join(lines)})
    answers = result.output.splitlines()
    if not result.ok or len(answers) != len(cases):
        raise RuntimeError(f"Lean did not answer every case:\n{result.output[:2000]}")
    found: list[Observation] = []
    for answer in answers:
        pairs, repeated, gone = answer.split("|")
        shared = {tuple(_meaning(side) for side in pair.split("=")) for pair in _items(pairs)}
        found.append(Observation(frozenset(shared), frozenset(_items(repeated)), frozenset(map(int, _items(gone)))))  # type: ignore[arg-type]
    return tuple(found)


# -- the comparison ----------------------------------------------------------


@dataclass(frozen=True)
class Disagreement:
    names: tuple[str, ...]
    shape: str
    reason: str


@dataclass(frozen=True)
class Generated:
    """What the constructor of one generated class does with its names."""

    observation: Observation


@dataclass(frozen=True)
class Stopped:
    """The assembler would not generate the class with these names."""

    error: str


@dataclass(frozen=True)
class Comparison:
    """Every class falls under exactly one of the four counts."""

    disagreements: tuple[Disagreement, ...]
    collisions: int
    clean: int
    stopped: int

    @property
    def classes(self) -> int:
        return len(self.disagreements) + self.collisions + self.clean + self.stopped


@dataclass(frozen=True)
class ClassShape:
    """The kinds of a class's fields, which of them are under test, and its options."""

    kinds: tuple[str, ...]
    tested: tuple[int, ...]
    options: Mapping[str, bool]

    def describe(self) -> str:
        chosen = [name for name, value in self.options.items() if value]
        return f"{'+'.join(self.kinds)}, testing {self.tested}, {'+'.join(chosen) or 'no options'}"


def _fresh(count: int) -> tuple[str, ...]:
    return tuple(f"zq_{index}_name" for index in range(count))


def _single_shapes(package: UndoablePackage) -> Iterable[ClassShape]:
    every = tuple(package.kinds)
    for options in package.option_sets:
        for index, kind in enumerate(every):
            yield ClassShape((kind, package.neutral_kind), (0,), options)
            yield ClassShape((package.neutral_kind, kind), (1,), options)
            yield ClassShape(every, (index,), options)


def _role(names: Iterable[Name], field: int) -> set[Meaning]:
    return {Text(name.text) if isinstance(name, Own) else Field(field) for name in names}


def _select(constructor: Constructor, seen: Occurrences, count: int) -> tuple[tuple[tuple[int, int], ...], str | None]:
    """Find the pieces a class used, and check that they account for all its names."""

    chosen: list[tuple[int, int]] = []
    params = set(_role(map(Own, constructor.host.params), 0))
    local = set(_role(map(Own, constructor.host.locals), 0))
    reads = set(_role(map(Own, constructor.host.reads), 0))
    for field in range(count):
        for index, piece in enumerate(constructor.pieces):
            wanted = ((piece.params, seen.params), (piece.locals, seen.locals), (piece.reads, seen.reads))
            if all(Supplied() not in names or Field(field) in present for names, present in wanted):
                chosen.append((index, field))
                params |= _role(piece.params, field)
                local |= _role(piece.locals, field)
                reads |= _role(piece.reads, field)
    for label, model, present in (("parameters", params, seen.params), ("locals", local, seen.locals), ("reads", reads, seen.reads)):
        if model != present:
            extra = sorted(item.key() for item in present - model)
            missing = sorted(item.key() for item in model - present)
            return tuple(chosen), f"{label} differ: only in the code {extra}, only in the model {missing}"
    return tuple(chosen), None


def _difference(model: Observation, outcome: Generated | Stopped) -> str | None:
    if isinstance(outcome, Stopped):
        # Astichi's Python engine reports some collisions itself.
        return f"generation failed, but the model has no collision: {outcome.error}" if model.is_clean() else None
    code = outcome.observation
    if model.replaced != code.replaced:
        return f"replaced names: model {sorted(model.replaced)}, code {sorted(code.replaced)}"
    if code.duplicates or model.duplicates:
        # Python stops at the first repeated parameter, so it names only one.
        if code.duplicates and code.duplicates <= model.duplicates:
            return None
        return f"repeated parameters: model {sorted(model.duplicates)}, code {sorted(code.duplicates)}"
    if model.shared != code.shared:
        def text(pairs: frozenset[tuple[Meaning, Meaning]]) -> list[str]:
            return sorted(f"{one.key()}={other.key()}" for one, other in pairs)

        return f"shared names: model {text(model.shared)}, code {text(code.shared)}"
    return None


Answer = Callable[[str, Constructor, tuple[Case, ...]], tuple[Observation, ...]]


def constructor_of(package: UndoablePackage) -> tuple[Constructor, Refusals]:
    return read_constructor(Derivation(package.plan()), FIELD_NAME), package.field_refusals()


def compare_with_generated(
    package: UndoablePackage,
    names: tuple[str, ...],
    *,
    constructor: Constructor | None = None,
    answer: Answer = model_answers,
) -> Comparison:
    """Generate classes with ``names`` as field names and compare each with the model."""

    if constructor is None:
        constructor, _ = constructor_of(package)
    trials: list[tuple[ClassShape, tuple[str, ...]]] = []
    for shape in _single_shapes(package):
        trials += [(shape, (name,)) for name in names]
    pair_kinds = (package.neutral_kind, "const")
    for options in package.option_sets:
        shape = ClassShape(pair_kinds, (0, 1), options)
        trials += [(shape, pair) for pair in itertools.permutations(sorted(constructor.own_names() & set(names)), 2)]

    baselines: dict[str, tuple[ast.Module, tuple[tuple[int, int], ...], str | None]] = {}
    trialled: list[tuple[Case, str, Generated | Stopped]] = []
    disagreements: list[Disagreement] = []
    for shape, tested in trials:
        label, fresh_names = shape.describe(), _fresh(len(shape.kinds))
        fields = tuple(FieldDeclaration(*pair) for pair in zip(fresh_names, shape.kinds, strict=True))
        if label not in baselines:
            module = package.generate_unrefused(fields, shape.options, {})
            baselines[label] = (module, *_select(constructor, occurrences(module, fresh_names), len(fields)))
        fresh, chosen, problem = baselines[label]
        renaming = {fresh_names[index]: name for index, name in zip(shape.tested, tested, strict=True)}
        real_names = tuple(renaming.get(name, name) for name in fresh_names)
        if problem is not None:
            disagreements.append(Disagreement(real_names, label, problem))
            continue
        outcome: Generated | Stopped
        try:
            real = package.generate_unrefused(fields, shape.options, renaming)
        except Exception as error:  # noqa: BLE001 - judged below, against what the model says
            outcome = Stopped(f"{type(error).__name__}: {error}")
        else:
            outcome = Generated(observe(real, fresh, fresh_names))
        trialled.append((Case(chosen, real_names), label, outcome))

    unique = tuple(dict.fromkeys(case for case, _, _ in trialled))
    model = dict(zip(unique, answer(NAMESPACES["undoable"], constructor, unique), strict=True)) if unique else {}
    collisions = clean = stopped = 0
    for case, label, outcome in trialled:
        reason = _difference(model[case], outcome)
        if reason is not None:
            disagreements.append(Disagreement(case.names, label, reason))
        elif isinstance(outcome, Stopped):
            stopped += 1
        elif outcome.observation.is_clean():
            clean += 1
        else:
            collisions += 1
    return Comparison(tuple(disagreements), collisions, clean, stopped)


# -- command line ------------------------------------------------------------


def main(arguments: list[str]) -> int:
    options = {item for item in arguments if item.startswith("--")}
    chosen = [item for item in arguments if not item.startswith("--")]
    if chosen != ["undoable"] or options - {"--write", "--sweep"}:
        print("usage: constructor_check.py undoable [--write] [--sweep]", file=sys.stderr)
        return 2
    package = UndoablePackage()
    constructor, refusals = constructor_of(package)
    namespace, target = NAMESPACES["undoable"], HERE / GENERATED["undoable"]
    text = lean_source(namespace, constructor, refusals)
    failed = False

    if "--write" in options:
        target.write_text(text, encoding="utf-8")
        print(f"wrote {GENERATED['undoable']}")
    elif not target.exists() or target.read_text(encoding="utf-8") != text:
        failed = True
        print(f"{GENERATED['undoable']} does not match the templates; use --write if they are the intended ones")
    else:
        print(f"{GENERATED['undoable']} matches the templates")

    result = lean_accepts(text)
    if result.ok:
        print("Lean accepts it: no accepted field name can break the constructor")
    else:
        failed = True
        left = uncovered_names(namespace, constructor, refusals)
        print(f"Lean rejects it. Accepted names that can break the constructor: {', '.join(left) or 'none'}")
        if not left:
            print(result.output)

    names = {"alpha", *constructor.own_names()}
    if "--sweep" in options:
        names |= package.candidate_names()
    comparison = compare_with_generated(package, tuple(sorted(names)))
    print(
        f"{len(names)} names in {comparison.classes} generated classes: "
        f"{comparison.collisions} collide, {comparison.clean} do not, "
        f"{comparison.stopped} stopped with an error where the model has a collision"
    )
    if comparison.disagreements:
        failed = True
        print(f"the model disagrees with the generated code in {len(comparison.disagreements)} classes")
        for item in comparison.disagreements[:10]:
            print(f"    {', '.join(item.names)} [{item.shape}]: {item.reason}")
    else:
        print("the model agrees with the generated code in every one")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
