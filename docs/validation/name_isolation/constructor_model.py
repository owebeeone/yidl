"""Turn a package's constructor template into data for the Lean model.

The scopes come from ``derive.py``. This module picks out the constructor,
checks that the model in ``lean/ConstructorNames.lean`` can describe it, and
writes the result as a Lean file. A constructor the model cannot describe is
an error, never an approximation.
"""

from __future__ import annotations

import ast
from abc import ABC, abstractmethod
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass, replace

from derive import Derivation, Use
from templates import PARAMETERS, TOP, Region, RegionKey

CONSTRUCTOR = "def __init__"
MARK = "__astichi_scoped_"
"""What the assembler puts between a repeated local name and its number."""


class UnsupportedConstructor(Exception):
    """The template or refusal rule has a form the model does not describe."""


class Name(ABC):
    """A name as a piece writes it."""

    @abstractmethod
    def lean(self) -> str:
        """Return the Lean term."""


@dataclass(frozen=True)
class Own(Name):
    """The template's own spelling."""

    text: str

    def lean(self) -> str:
        return f".own {_string(self.text)}"


@dataclass(frozen=True)
class FieldRole(Name):
    """A field's name. A piece may be given the names of several fields."""

    role: int = 0

    def lean(self) -> str:
        return f".field {self.role}"


@dataclass(frozen=True)
class BuiltRole(Name):
    """A name the package builds from the class's or a field's name."""

    role: int = 0

    def lean(self) -> str:
        return f".built {self.role}"


@dataclass(frozen=True)
class Inner:
    """A comprehension inside a piece."""

    binds: tuple[str, ...]
    reads: tuple[str, ...]

    def lean(self) -> str:
        return f"⟨{_strings(self.binds)}, {_strings(self.reads)}⟩"


@dataclass(frozen=True)
class Piece:
    """Code inserted into the constructor, with the contributions that have this form."""

    labels: tuple[str, ...]
    params: tuple[Name, ...] = ()
    locals: tuple[Name, ...] = ()
    reads: tuple[Name, ...] = ()
    inner: tuple[Inner, ...] = ()
    slots: tuple[str, ...] = ()
    """Value slots that would replace a given name with a value."""
    takes: tuple[str, ...] = ()
    """Identifier slots that would replace a given name with another name."""

    def names(self) -> tuple[Name, ...]:
        return (*self.params, *self.locals, *self.reads)

    def field_role_bound(self) -> int | None:
        """Return a role whose field name this piece binds, if it binds one."""

        return next((name.role for name in (*self.params, *self.locals) if isinstance(name, FieldRole)), None)

    def is_empty(self) -> bool:
        return not (self.names() or self.inner)

    def own_names(self) -> set[str]:
        found = {name.text for name in self.names() if isinstance(name, Own)}
        return found.union(*(set(item.binds) | set(item.reads) for item in self.inner), self.slots, self.takes)


@dataclass(frozen=True)
class Roles:
    """Which plan property each numbered role of a contribution's piece carries."""

    fields: tuple[str, ...]
    built: tuple[str, ...]


@dataclass(frozen=True)
class Constructor:
    host: Piece
    pieces: tuple[Piece, ...]
    endings: tuple[str, ...] = ()
    roles: tuple[tuple[str, Roles], ...] = ()
    """By contribution, for recording what a generated class was given."""

    def all_pieces(self) -> tuple[Piece, ...]:
        """Return the host, then the others in the order the Lean file numbers them."""

        return (self.host, *self.pieces)

    def own_names(self) -> set[str]:
        """Return every name the constructor's templates spell, slots included."""

        return set().union(*(piece.own_names() for piece in self.all_pieces()))

    def numbered_names(self) -> set[str]:
        """Return an example of each name the assembler may make for itself."""

        return {f"{name.text}{MARK}1" for piece in self.pieces for name in piece.locals if isinstance(name, Own)}


@dataclass(frozen=True)
class Refusals:
    """The names and prefixes a package refuses as field names."""

    names: tuple[str, ...] = ()
    prefixes: tuple[str, ...] = ()

    def covers(self, name: str) -> bool:
        return name in self.names or name.startswith(self.prefixes)

    def __or__(self, other: Refusals) -> Refusals:
        return Refusals(tuple(sorted({*self.names, *other.names})), tuple(sorted({*self.prefixes, *other.prefixes})))

    def __bool__(self) -> bool:
        return bool(self.names or self.prefixes)


@dataclass(frozen=True)
class SuppliedNames:
    """What a package puts in the names it supplies to its templates."""

    field_properties: frozenset[str]
    """Plan properties that carry a field's name unchanged."""
    built_endings: Mapping[str, str]
    """Plan properties that carry a built name, with how it always ends."""


# -- reading the template ----------------------------------------------------


def _once(items: Iterable[Name]) -> tuple[Name, ...]:
    return tuple(dict.fromkeys(items))


class _Reader:
    """Read the pieces of one constructor."""

    def __init__(self, derivation: Derivation, supplied: SuppliedNames) -> None:
        self._derivation = derivation
        self._supplied = supplied
        self.endings: set[str] = set()
        self.roles: dict[str, Roles] = {}

    def _name_for(self, use: Use, slot: str, fields: list[str], built: list[str]) -> Name:
        prop = use.property_of(slot)
        if prop in self._supplied.field_properties:
            assert prop is not None
            if prop not in fields:
                fields.append(prop)
            return FieldRole(fields.index(prop))
        if prop in self._supplied.built_endings:
            assert prop is not None
            self.endings.add(self._supplied.built_endings[prop])
            if prop not in built:
                built.append(prop)
            return BuiltRole(built.index(prop))
        raise UnsupportedConstructor(f"{use.resource} is given a name of unknown origin: {slot} from {prop}")

    def _inner(self, resource: str, region: Region) -> tuple[Inner, ...]:
        found: list[Inner] = []
        for key in region.children:
            child = self._derivation.pieces[resource].regions[key]
            if not child.is_comprehension or child.children or child.slots or child.holes:
                raise UnsupportedConstructor(f"{resource} opens a nested scope the model does not describe")
            binds = dict.fromkeys(item.name for item in child.names if item.binds)
            reads = dict.fromkeys(item.name for item in child.names if not item.binds)
            found.append(Inner(tuple(binds), tuple(reads)))
        return tuple(found)

    def piece(self, use: Use, key: RegionKey, holds_parameters: bool) -> Piece:
        """Read one region of the template ``use`` inserts, as code of the constructor."""

        source = self._derivation.pieces[use.resource]
        region = source.regions[key]
        fields: list[str] = []
        built: list[str] = []

        def name(slot: str) -> Name:
            return self._name_for(use, slot, fields, built)

        params = [Own(item.name) for item in region.names if item.binds and item.index == PARAMETERS]
        # Defaults are read where the function is defined, not in its own scope.
        contributed = source.parameters or ()
        if contributed and not holds_parameters:
            raise UnsupportedConstructor(f"{use.resource} adds parameters outside a parameter hole")
        inserted = [name(item.name) if item.is_slot else Own(item.name) for item in contributed]
        own_locals = [Own(item.name) for item in region.names if item.binds and item.index != PARAMETERS]
        given_locals = [name(item.slot) for item in region.slots if item.binds]
        own_reads = [Own(item.name) for item in region.names if not item.binds]
        given_reads = [name(item.slot) for item in region.slots if not item.binds]
        slots: set[str] = set()
        takes: set[str] = set()
        above = self._derivation._host_chain(use)
        if given_reads:
            slots |= source.value_slots - use.values_first
            slots.update(*(self._derivation.pieces[host].value_slots for host in above))
        if fields or built:
            takes |= self._derivation.slots_filled_after(use, {slot for slot, _ in use.idents if use.property_of(slot) in fields})
            takes.update(*(self._derivation.identifier_slots(host) for host in above))
        self.roles[use.label] = Roles(tuple(fields), tuple(built))
        return Piece(
            (use.label,),
            _once([*params, *inserted]),
            _once([*own_locals, *given_locals]),
            _once([*own_reads, *given_reads]),
            self._inner(use.resource, region),
            tuple(sorted(slots)),
            tuple(sorted(takes)),
        )


def _function_holes(region: Region) -> set[str]:
    return {hole.name for hole in region.holes} | ({region.param_hole} if region.param_hole is not None else set())


def read_constructor(derivation: Derivation, supplied: SuppliedNames) -> Constructor:
    """Return the constructor's data, following insertions into inserted templates."""

    found = [
        (resource, key)
        for resource, piece in derivation.pieces.items()
        for key, region in piece.regions.items()
        if region.is_function and region.label == CONSTRUCTOR
    ]
    if len(found) != 1:
        raise UnsupportedConstructor(f"expected one constructor, found {len(found)}")
    resource, key = found[0]
    region = derivation.pieces[resource].regions[key]
    host_uses = [use for use in derivation.uses if use.resource == resource]
    if len(host_uses) != 1:
        raise UnsupportedConstructor(f"{resource} enters the assembly in {len(host_uses)} ways")

    reader = _Reader(derivation, supplied)
    host = reader.piece(host_uses[0], key, holds_parameters=True)
    places = {(resource, hole) for hole in _function_holes(region)}
    merged: dict[Piece, list[str]] = {}
    seen: set[str] = set()
    changed = True
    while changed:
        changed = False
        for use in derivation.uses:
            targets = places & set(use.hosts)
            if not targets or use.label in seen:
                continue
            seen.add(use.label)
            changed = True
            piece = reader.piece(use, TOP, (resource, region.param_hole) in targets)
            places |= {(use.resource, hole) for hole in _function_holes(derivation.pieces[use.resource].regions[TOP])}
            if not piece.is_empty():
                merged.setdefault(replace(piece, labels=()), []).extend(piece.labels)
    pieces = [replace(form, labels=tuple(sorted(labels))) for form, labels in merged.items()]
    return Constructor(
        host,
        tuple(sorted(pieces, key=lambda piece: piece.labels)),
        tuple(sorted(reader.endings)),
        tuple(sorted(reader.roles.items())),
    )


# -- reading the refusal rule ------------------------------------------------


def _raises(node: ast.If, messages: tuple[str, ...]) -> bool:
    texts = [
        item.value
        for statement in node.body
        if isinstance(statement, ast.Raise)
        for item in ast.walk(statement)
        if isinstance(item, ast.Constant) and isinstance(item.value, str)
    ]
    return any(message in text for message in messages for text in texts)


def _strings_in(node: ast.expr) -> tuple[str, ...] | None:
    items = node.elts if isinstance(node, ast.Tuple) else [node]
    found = [item.value for item in items if isinstance(item, ast.Constant) and isinstance(item.value, str)]
    return tuple(found) if len(found) == len(items) else None


def _read_test(test: ast.expr, namespace: Mapping[str, object]) -> Refusals:
    match test:
        case ast.BoolOp(op=ast.Or(), values=values):
            found = Refusals()
            for value in values:
                found |= _read_test(value, namespace)
            return found
        case ast.BoolOp(op=ast.And()):
            # Refuses less than any one part says. Leaving it out can only make the proof harder.
            return Refusals()
        case ast.Compare(left=ast.Name(), ops=[ast.In()], comparators=[ast.Name(id=taken)]):
            names = namespace[taken]
            assert isinstance(names, Collection)
            return Refusals(tuple(sorted(str(name) for name in names)))
        case ast.Call(func=ast.Attribute(value=ast.Name(), attr="startswith"), args=[starts], keywords=[]):
            prefixes = _strings_in(starts)
            if prefixes is not None:
                return Refusals((), tuple(sorted(prefixes)))
    raise UnsupportedConstructor(f"unknown form of field refusal: {ast.unparse(test)}")


def read_refusals(
    source: str, namespace: Mapping[str, object], messages: tuple[str, ...] = ("reserved field name",)
) -> Refusals:
    """Read each ``if <test of a name>: raise ...`` whose error says one of ``messages``."""

    rules = [node for node in ast.walk(ast.parse(source)) if isinstance(node, ast.If) and _raises(node, messages)]
    if not rules:
        raise UnsupportedConstructor("found no field refusal")
    found = Refusals()
    for rule in rules:
        found |= _read_test(rule.test, namespace)
    return found


# -- writing Lean ------------------------------------------------------------


def _string(text: str) -> str:
    if not text.isidentifier():
        raise UnsupportedConstructor(f"not an identifier: {text!r}")
    return f'"{text}"'


def _strings(items: Iterable[str]) -> str:
    return f"[{', '.join(_string(item) for item in items)}]"


def _terms(items: Iterable[Name | Inner]) -> str:
    return f"[{', '.join(item.lean() for item in items)}]"


def _piece_lines(name: str, piece: Piece) -> list[str]:
    return [
        f"/-- From {', '.join(piece.labels)}. -/",
        f"def {name} : Piece where",
        f"  params := {_terms(piece.params)}",
        f"  locals := {_terms(piece.locals)}",
        f"  reads := {_terms(piece.reads)}",
        f"  inner := {_terms(piece.inner)}",
        f"  slots := {_strings(piece.slots)}",
        f"  takes := {_strings(piece.takes)}",
        "",
    ]


def lean_data(namespace: str, constructor: Constructor) -> str:
    """Return the template as Lean definitions, without any claim about it."""

    lines = ["import ConstructorNames", "open ConstructorNames", "", f"namespace {namespace}", ""]
    lines += _piece_lines("host", constructor.host)
    for index, piece in enumerate(constructor.pieces):
        lines += _piece_lines(f"piece{index}", piece)
    names = ", ".join(f"piece{index}" for index in range(len(constructor.pieces)))
    lines += [f"def template : Template := ⟨host, [{names}], {_strings(constructor.endings)}⟩", ""]
    return "\n".join(lines)


def lean_refusals(name: str, comment: str, refusals: Refusals) -> str:
    return "\n".join(
        [
            f"/-- {comment} -/",
            f"def {name} : Refusals where",
            f"  names := {_strings(refusals.names)}",
            f"  prefixes := {_strings(refusals.prefixes)}",
            "",
        ]
    )


def lean_source(namespace: str, constructor: Constructor, refusals: Refusals, missing: Refusals = Refusals()) -> str:
    """Return the package's Lean file: its data, then the theorems applied to it.

    ``missing`` is what the package should also refuse. When it is not empty,
    the file says so as a theorem, and proves isolation for a package that did.
    """

    roles = ((index, piece.field_role_bound()) for index, piece in enumerate(constructor.pieces))
    binder = next(((index, role) for index, role in roles if role is not None), None)
    if binder is None:
        raise UnsupportedConstructor("no piece binds a field's name")
    index, role = binder
    parts = [
        "-- Generated by constructor_check.py from the package's templates. Do not edit.",
        lean_data(namespace, constructor),
        lean_refusals("refusals", "What the package refuses as a field name.", refusals),
    ]
    rule = "refusals"
    if missing:
        rule = "needed"
        parts += [
            lean_refusals("missing", "What it accepts although it can break the constructor.", missing),
            f"""theorem missing_is_accepted :
    missing.names.all (fun name => (uncovered template refusals).contains name) = true ∧
      missing.prefixes.all (fun start => (uncoveredStarts template refusals).contains start) = true := by
  decide +kernel
""",
            lean_refusals("needed", "What it would have to refuse.", refusals | missing),
        ]
    parts.append(f"""/-- Every name that can break the constructor is refused. -/
theorem names_covered : uncovered template {rule} = [] := by decide +kernel

theorem starts_covered : uncoveredStarts template {rule} = [] := by decide +kernel

/-- No name the package builds can be one the template uses. -/
theorem endings_clear : endingClashes template = [] := by decide +kernel

/-- No accepted field name can change what the constructor means. -/
theorem constructor_isolated (ins : List Insertion) (σ : Spelling)
    (known : ∀ e ∈ ins, Known template e)
    (distinct : ∀ a ∈ reads ins ++ bound ins, ∀ b ∈ reads ins ++ bound ins,
      a.given → b.given → spell σ a = spell σ b → a = b)
    (accepted : ∀ i, .field i ∈ reads ins ++ bound ins → {rule}.covers (σ.field i) = false)
    (built : ∀ i, .built i ∈ reads ins ++ bound ins →
      (∃ ending ∈ template.endings, ending.toList <:+ (σ.built i).toList) ∧
        Unmarked template (σ.built i)) :
    Isolated ins σ :=
  isolated_of_covered template {rule} names_covered starts_covered endings_clear
    ins σ known distinct accepted built

/-- Each name on the computed list breaks some class with one field. -/
theorem exclusions_needed (x : String) (hx : x ∈ excluded template) : ∃ ins σ, Breaks template x ins σ :=
  tight template piece{index} (by simp [template]) {role} (by simp [piece{index}]) x hx

end {namespace}

#print axioms {namespace}.constructor_isolated
#print axioms {namespace}.exclusions_needed
""")
    return "\n".join(parts)
