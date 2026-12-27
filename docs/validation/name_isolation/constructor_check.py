"""Prove that no accepted field name can break a package's constructor.

Run from this directory, with Lean installed and the package importable:

    python constructor_check.py undoable
    python constructor_check.py lifecycle
    python constructor_check.py undoable --write
    python constructor_check.py undoable --sweep

Three things are checked. The committed Lean file must match the package's
templates (``--write`` updates it). Lean must find that the package refuses
every name that can break its constructor. And the model must predict every
name that breaks generated Python. ``--sweep`` tries every template identifier
and builtin as a field name instead of only the constructor's own.
``--shard 0/4`` compares a quarter of the names, to run the parts side by side.
No generated code is run.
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
    BuiltRole,
    Constructor,
    FieldRole,
    Name,
    Own,
    Refusals,
    lean_data,
    lean_refusals,
    lean_source,
    read_constructor,
)
from constructor_observation import (  # noqa: E402
    Built,
    CannotObserve,
    Field,
    Given,
    Meaning,
    Observation,
    Occurrences,
    Text,
    numbers_used,
    observe,
    occurrences,
)
from constructor_trace import Applied, recorded  # noqa: E402
from derive import Derivation  # noqa: E402
from packages import PACKAGES, ConstructorShape, Package  # noqa: E402

HERE = Path(__file__).parent
GENERAL = HERE / "lean" / "ConstructorNames.lean"


@dataclass(frozen=True)
class Target:
    """Where a package's Lean file is, and the namespace it uses."""

    path: Path
    namespace: str


TARGETS: Mapping[str, Target] = {
    "undoable": Target(Path("lean/UndoableConstructor.lean"), "Undoable"),
    "lifecycle": Target(Path("lean/LifecycleConstructor.lean"), "Lifecycle"),
}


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
    source = Path(folder.name) / "ConstructorNames.lean"
    source.write_text(GENERAL.read_text(encoding="utf-8"), encoding="utf-8")
    result = subprocess.run(
        ["lean", "-DwarningAsError=true", "-o", str(compiled), source.name],
        cwd=folder.name,
        text=True,
        capture_output=True,
        check=False,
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


def missing_refusals(constructor: Constructor, refusals: Refusals) -> Refusals:
    """Ask Lean which names and starts of names can break the constructor and are not refused."""

    query = """
#eval IO.println (String.intercalate " " (uncovered Asked.template Asked.refusals))
#eval IO.println (String.intercalate " " (uncoveredStarts Asked.template Asked.refusals))
"""
    rule = lean_refusals("refusals", "What the package refuses.", refusals)
    result = lean_accepts(lean_data("Asked", constructor) + "\n" + rule + "\nend Asked\n" + query)
    lines = result.output.split("\n")
    if not result.ok or len(lines) < 2:
        raise RuntimeError(result.output)
    names, starts = (tuple(sorted(set(line.split()))) for line in lines[:2])
    return Refusals(names, starts)


@dataclass(frozen=True)
class Used:
    """One piece a class uses, by its place among the constructor's, with what it was given."""

    piece: int
    fields: tuple[int, ...]
    built: tuple[int, ...]
    copy: int | None = None

    def query(self) -> str:
        given = (".".join(map(str, items)) for items in (self.fields, self.built))
        return ":".join((str(self.piece), *given, "" if self.copy is None else str(self.copy)))


@dataclass(frozen=True)
class Case:
    """One generated class as the model sees it."""

    used: tuple[Used, ...]
    given: Given

    def query(self) -> str:
        return "|".join((",".join(one.query() for one in self.used), ",".join(self.given.fields), ",".join(self.given.built)))


_QUERY = """
def describe : Occ → String
  | .own text _ => "own:" ++ text
  | .field index => "field:" ++ toString index
  | .built index => "built:" ++ toString index

def numbers (text : String) : List Nat := (text.splitOn ".").filterMap (·.toNat?)

def insertion (text : String) : Option Insertion :=
  match text.splitOn ":" with
  | [piece, fields, built, copy] => do
    let index ← piece.toNat?
    let found ← template.all[index]?
    some ⟨found, fun role => (numbers fields).getD role 0, fun role => (numbers built).getD role 0, copy.toNat?⟩
  | _ => none

def answer (line : String) : String :=
  match line.splitOn "|" with
  | [used, fields, built] =>
    match (used.splitOn ",").mapM insertion with
    | none => "unreadable case"
    | some ins =>
      let fields := (fields.splitOn ",").toArray
      let built := (built.splitOn ",").toArray
      let σ : Spelling := ⟨fun i => fields.getD i "<no such field>", fun i => built.getD i "<no such name>"⟩
      let pairs := (shared ins σ).map fun e => describe e.1 ++ "=" ++ describe e.2
      "|".intercalate ([pairs, duplicates ins σ, (replaced ins σ).map describe, (renamed ins σ).map describe,
        (retargeted ins σ).map describe].map
        fun part => ",".intercalate part.eraseDups)
  | _ => "unreadable case"

#eval show IO Unit from do
  for line in ← IO.FS.lines "cases.txt" do
    IO.println (answer line)
"""


def _meaning(text: str) -> Meaning:
    role, _, value = text.partition(":")
    match role:
        case "field":
            return Field(int(value))
        case "built":
            return Built(int(value))
    return Text(value)


def _items(text: str) -> list[str]:
    return [item for item in text.split(",") if item]


def model_answers(constructor: Constructor, cases: tuple[Case, ...]) -> tuple[Observation, ...]:
    """Let Lean evaluate the proved definitions on each case."""

    source = lean_data("Asked", constructor) + _QUERY + "\nend Asked\n"
    result = lean_accepts(source, files={"cases.txt": "\n".join(case.query() for case in cases)})
    answers = result.output.splitlines()
    if not result.ok or len(answers) != len(cases) or "unreadable case" in answers:
        raise RuntimeError(f"Lean did not answer every case:\n{result.output[:2000]}")
    found: list[Observation] = []
    for line in answers:
        pairs, repeated, gone, moved, taken = line.split("|")
        sides = (pair.split("=") for pair in _items(pairs))
        found.append(
            Observation(
                frozenset((_meaning(one), _meaning(other)) for one, other in sides),
                frozenset(_items(repeated)),
                frozenset(map(_meaning, _items(gone))),
                frozenset(map(_meaning, _items(moved))),
                frozenset(map(_meaning, _items(taken))),
            )
        )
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
    """Every class falls under exactly one of these counts."""

    disagreements: tuple[Disagreement, ...] = ()
    exact: int = 0
    """The code goes wrong in just the ways the model says."""
    partial: int = 0
    """The code goes wrong, and the model says so along with more that does not happen."""
    clean: int = 0
    repaired: int = 0
    """The model has a collision that this assembler avoided, for one by renaming its own names."""
    stopped: int = 0
    elsewhere: int = 0
    """Generation failed for a field the constructor never names, so another part of the class is at fault."""
    other_templates: int = 0
    """The names under test made the package choose other templates, so there is nothing to compare."""
    confirmed: frozenset[str] = frozenset()
    """Tested names that broke some class."""

    @property
    def collisions(self) -> int:
        return self.exact + self.partial

    @property
    def classes(self) -> int:
        judged = len(self.disagreements) + self.collisions + self.clean + self.repaired + self.stopped
        return judged + self.elsewhere + self.other_templates


@dataclass(frozen=True)
class _Baseline:
    """A class with fresh names: its code, what it was given, and the pieces it used."""

    module: ast.Module
    labels: tuple[str, ...]
    given: Given
    used: tuple[Used, ...]
    problem: str | None
    """How the constructor's identifiers differ from those of the pieces used, if they do."""

    def names_field(self, index: int) -> bool:
        """Return whether the constructor is given this field's name at all."""

        return any(index in one.fields for one in self.used)


class _Classes:
    """Generate classes and record what the assembler was asked to do."""

    def __init__(self, package: Package, constructor: Constructor) -> None:
        self._package = package
        self._constructor = constructor
        self._roles = dict(constructor.roles)
        self._place = {label: index for index, piece in enumerate(constructor.all_pieces()) for label in piece.labels}
        derivation = Derivation(package.plan())
        self._slots = {use.label: dict(use.idents) for use in derivation.uses}

    def generate(self, shape: ConstructorShape, names: tuple[str, ...]) -> tuple[ast.Module, tuple[Applied, ...]]:
        with recorded() as applied:
            module = self._package.generate_constructor(shape, names)
        return module, tuple(item for item in applied if item.label in self._place)

    def _values(self, item: Applied) -> dict[str, str]:
        return {self._slots[item.label][slot]: value for slot, value in item.identifiers.items()}

    def _built_names(self, applied: tuple[Applied, ...]) -> tuple[str, ...]:
        found = [self._values(item)[prop] for item in applied for prop in self._roles[item.label].built]
        return tuple(dict.fromkeys(found))

    def baseline(self, shape: ConstructorShape) -> _Baseline:
        names = tuple(f"zq_{index}_name" for index in range(len(shape.fields)))
        module, applied = self.generate(shape, names)
        built = self._built_names(applied)
        pieces = self._constructor.all_pieces()
        endings = self._package.supplied_names.built_endings
        own = frozenset(name.text for piece in pieces for name in piece.locals if isinstance(name, Own))
        numbers = iter(numbers_used(module, own))
        used: list[Used] = []
        seen: set[str] = set()
        for item in applied:
            roles, values, place = self._roles[item.label], self._values(item), self._place[item.label]
            for prop in roles.built:
                if not values[prop].endswith(endings[prop]):
                    raise RuntimeError(f"{prop} is {values[prop]!r}, which does not end in {endings[prop]!r}")
            repeated = {name.text for name in pieces[place].locals if isinstance(name, Own)}
            number = next(numbers, None) if repeated & seen and place else None
            seen |= repeated
            used.append(
                Used(
                    place,
                    tuple(names.index(values[prop]) for prop in roles.fields),
                    tuple(built.index(values[prop]) for prop in roles.built),
                    number,
                )
            )
        given = Given(names, built)
        problem = self._unaccounted(occurrences(module, given), tuple(used))
        return _Baseline(module, tuple(item.label for item in applied), given, tuple(used), problem)

    def _unaccounted(self, seen: Occurrences, used: tuple[Used, ...]) -> str | None:
        """Check that the pieces used explain every identifier of the constructor, and no more."""

        def meanings(names: Iterable[Name], one: Used) -> set[Meaning]:
            found: set[Meaning] = set()
            for name in names:
                match name:
                    case Own(text):
                        found.add(Text(text))
                    case FieldRole(role):
                        found.add(Field(one.fields[role]))
                    case BuiltRole(role):
                        found.add(Built(one.built[role]))
            return found

        pieces = [(self._constructor.all_pieces()[one.piece], one) for one in used]
        inner = [item for piece, _ in pieces for item in piece.inner]
        expected = Occurrences(
            frozenset().union(*(meanings(piece.params, one) for piece, one in pieces)),
            frozenset().union(*(meanings(piece.locals, one) for piece, one in pieces)),
            frozenset().union(
                *(meanings(piece.reads, one) for piece, one in pieces),
                *({Text(name) for name in set(item.reads) - set(item.binds)} for item in inner),
            ),
            frozenset(Text(name) for item in inner for name in item.binds),
        )
        for label in ("params", "locals", "reads", "held"):
            model, code = getattr(expected, label), getattr(seen, label)
            if model != code:
                extra, absent = (sorted(item.key() for item in part) for part in (code - model, model - code))
                return f"{label} differ: only in the code {extra}, only in the model {absent}"
        return None

    def tested(self, shape: ConstructorShape, names: tuple[str, ...]) -> tuple[ast.Module, tuple[str, ...], Given]:
        module, applied = self.generate(shape, names)
        return module, tuple(item.label for item in applied), Given(names, self._built_names(applied))


def _difference(model: Observation, code: Observation) -> str | None:
    """Return what the code does wrong that the model does not say."""

    if model.duplicates or code.duplicates:
        # Python stops at the first repeated parameter, so it names only one. A parameter
        # replaced by another name may repeat that name, or no longer repeat its own.
        if not (model.retargeted or code.duplicates and code.duplicates <= model.duplicates):
            return f"repeated parameters: model {sorted(model.duplicates)}, code {sorted(code.duplicates)}"
        return None
    # A name replaced by another is shared with whatever has that other name.
    joined = {pair for pair in code.shared - model.shared if not model.retargeted & set(pair)}
    parts = {
        "shared": [f"{one.key()}={other.key()}" for one, other in joined],
        "replaced": [item.key() for item in code.replaced - model.replaced - model.retargeted],
        "renamed": [item.key() for item in code.renamed - model.renamed - model.involved()],
    }
    found = [f"{label} {', '.join(sorted(items))}" for label, items in parts.items() if items]
    return f"only in the code: {'; '.join(found)}" if found else None


Answer = Callable[[Constructor, tuple[Case, ...]], tuple[Observation, ...]]


def constructor_of(package: Package) -> tuple[Constructor, Refusals]:
    return read_constructor(Derivation(package.plan()), package.supplied_names), package.field_refusals()


def names_to_try(constructor: Constructor) -> tuple[str, ...]:
    """Return an ordinary name and every name the model says can do harm."""

    built = {f"Model{ending}" for ending in constructor.endings} | {f"_Model{ending}" for ending in constructor.endings}
    return ("alpha", *sorted(constructor.own_names() | constructor.numbered_names() | built))


def _trials(package: Package, own: set[str], names: tuple[str, ...]) -> list[tuple[ConstructorShape, tuple[str, ...]]]:
    found: list[tuple[ConstructorShape, tuple[str, ...]]] = []
    for shape in package.constructor_shapes():
        if len(shape.tested) == 1:
            found += [(shape, (name,)) for name in names]
        else:
            found += [(shape, pair) for pair in itertools.permutations(sorted(own & set(names)), len(shape.tested))]
    return found


def compare_with_generated(
    package: Package,
    names: tuple[str, ...],
    *,
    constructor: Constructor | None = None,
    answer: Answer = model_answers,
) -> Comparison:
    """Generate classes with ``names`` as field names and compare each with the model."""

    if constructor is None:
        constructor, _ = constructor_of(package)
    classes = _Classes(package, constructor)
    baselines: dict[str, _Baseline] = {}
    trialled: list[tuple[Case, tuple[str, ...], str, Generated | Stopped]] = []
    disagreements: list[Disagreement] = []
    other_templates = elsewhere = 0
    for shape, tested in _trials(package, constructor.own_names(), names):
        if shape.label not in baselines:
            baselines[shape.label] = classes.baseline(shape)
        fresh = baselines[shape.label]
        if fresh.problem is not None:
            disagreements.append(Disagreement(tested, shape.label, fresh.problem))
            continue
        renaming = dict(zip(shape.tested, tested, strict=True))
        real_names = tuple(renaming.get(index, name) for index, name in enumerate(fresh.given.fields))
        given = Given(real_names, _respelled(fresh.given, real_names))
        outcome: Generated | Stopped
        try:
            real, labels, given = classes.tested(shape, real_names)
        except Exception as error:  # noqa: BLE001 - judged below, against what the model says
            if not any(fresh.names_field(index) for index in shape.tested):
                elsewhere += 1
                continue
            outcome = Stopped(f"{type(error).__name__}: {error}")
        else:
            if labels != fresh.labels:
                other_templates += 1
                continue
            try:
                outcome = Generated(observe(real, fresh.module, fresh.given, given))
            except CannotObserve as error:
                disagreements.append(Disagreement(tested, shape.label, str(error)))
                continue
        trialled.append((Case(fresh.used, given), tested, shape.label, outcome))

    unique = tuple(dict.fromkeys(case for case, *_ in trialled))
    model = dict(zip(unique, answer(constructor, unique), strict=True)) if unique else {}
    counts = dict.fromkeys(("exact", "partial", "clean", "repaired", "stopped"), 0)
    confirmed: set[str] = set()
    for case, tested, label, outcome in trialled:
        expected = model[case]
        if isinstance(outcome, Stopped):
            # Astichi's Python engine reports some collisions itself.
            if expected.is_clean():
                reason = f"generation failed, but the model has no collision: {outcome.error}"
                disagreements.append(Disagreement(tested, label, reason))
            else:
                counts["stopped"] += 1
                confirmed.update(tested)
            continue
        code = outcome.observation
        reason = _difference(expected, code)
        if reason is not None:
            disagreements.append(Disagreement(tested, label, reason))
        elif code.is_clean():
            counts["clean" if expected.is_clean() else "repaired"] += 1
        else:
            same = code.duplicates or (code.shared, code.replaced) == (expected.shared, expected.replaced)
            counts["exact" if same else "partial"] += 1
            confirmed.update(tested)
    return Comparison(
        tuple(disagreements),
        **counts,
        elsewhere=elsewhere,
        other_templates=other_templates,
        confirmed=frozenset(confirmed),
    )


def _respelled(fresh: Given, names: tuple[str, ...]) -> tuple[str, ...]:
    """Return the built names a class would have had, when it could not be generated."""

    found = list(fresh.built)
    for old, new in zip(fresh.fields, names, strict=True):
        found = [item.replace(old, new) for item in found]
    return tuple(found)


# -- command line ------------------------------------------------------------


USAGE = f"usage: constructor_check.py {{{'|'.join(TARGETS)}}} [--write] [--sweep] [--shard INDEX/COUNT]"


def _shard(arguments: list[str]) -> tuple[int, int]:
    """Take ``--shard`` out of the arguments."""

    if "--shard" not in arguments:
        return 0, 1
    place = arguments.index("--shard")
    index, count = (int(item) for item in arguments[place + 1].split("/"))
    del arguments[place : place + 2]
    if not 0 <= index < count:
        raise ValueError(f"no shard {index} of {count}")
    return index, count


def main(arguments: list[str]) -> int:
    arguments = list(arguments)
    try:
        index, count = _shard(arguments)
    except (IndexError, ValueError):
        print(USAGE, file=sys.stderr)
        return 2
    options = {item for item in arguments if item.startswith("--")}
    chosen = [item for item in arguments if not item.startswith("--")]
    if len(chosen) != 1 or chosen[0] not in TARGETS or options - {"--write", "--sweep"}:
        print(USAGE, file=sys.stderr)
        return 2
    package, target = PACKAGES[chosen[0]](), TARGETS[chosen[0]]
    constructor, refusals = constructor_of(package)
    missing = missing_refusals(constructor, refusals)
    text = lean_source(target.namespace, constructor, refusals, missing)
    path = HERE / target.path
    failed = False

    if "--write" in options:
        path.write_text(text, encoding="utf-8")
        print(f"wrote {target.path}")
    elif not path.exists() or path.read_text(encoding="utf-8") != text:
        failed = True
        print(f"{target.path} does not match the templates; use --write if they are the intended ones")
    else:
        print(f"{target.path} matches the templates")

    result = lean_accepts(text)
    if not result.ok:
        print(f"Lean rejects it:\n{result.output}")
        return 1
    if missing:
        failed = True
        print(f"accepted names that can break the constructor: {', '.join(missing.names) or 'none'}")
        if missing.prefixes:
            print(f"and any that start with: {', '.join(missing.prefixes)}")
        print("Lean accepts the proof for a package that also refused those")
    else:
        print("Lean accepts it: no accepted field name can break the constructor")

    names = set(names_to_try(constructor))
    if "--sweep" in options:
        names |= package.candidate_names()
    part = tuple(sorted(names))[index::count]
    comparison = compare_with_generated(package, part)
    print(
        f"{len(part)} names in {comparison.classes} generated classes: "
        f"{comparison.exact} go wrong just as the model says, "
        f"{comparison.partial} in some of the ways it says, {comparison.clean} do not and should not, "
        f"{comparison.repaired} should but the assembler avoided it, "
        f"{comparison.stopped} stopped with an error where the model has a collision, "
        f"{comparison.elsewhere} stopped although the constructor never names the field, "
        f"{comparison.other_templates} used other templates"
    )
    harmful = constructor.own_names() | constructor.numbered_names()
    unconfirmed = sorted((harmful & set(part)) - comparison.confirmed)
    print(f"names the model excludes that broke no class: {', '.join(unconfirmed) or 'none'}")
    if comparison.disagreements:
        failed = True
        print(f"the generated code goes wrong in a way the model does not say in {len(comparison.disagreements)} classes")
        grouped: dict[tuple[tuple[str, ...], str], list[str]] = {}
        for item in comparison.disagreements:
            grouped.setdefault((item.names, item.reason), []).append(item.shape)
        for (tested, reason), shapes in grouped.items():
            print(f"    {', '.join(tested)}: {reason} [{len(shapes)} classes, such as {shapes[0]}]")
    else:
        print("the model predicts everything that goes wrong in the generated code")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
