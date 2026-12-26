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
from dataclasses import dataclass

from derive import Derivation, Use
from templates import PARAMETERS, TOP

CONSTRUCTOR = "def __init__"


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
class Supplied(Name):
    """The field name the piece was given."""

    def lean(self) -> str:
        return ".supplied"


@dataclass(frozen=True)
class Host:
    """The part of the constructor every generated class has."""

    params: tuple[str, ...]
    locals: tuple[str, ...]
    reads: tuple[str, ...]
    slots: tuple[str, ...]


@dataclass(frozen=True)
class Piece:
    """Code inserted for one field, with the templates that have this form."""

    resources: tuple[str, ...]
    params: tuple[Name, ...]
    locals: tuple[Name, ...]
    reads: tuple[Name, ...]
    slots: tuple[str, ...]

    def binds_supplied(self) -> bool:
        return Supplied() in (*self.params, *self.locals)


@dataclass(frozen=True)
class Constructor:
    host: Host
    pieces: tuple[Piece, ...]

    def own_names(self) -> set[str]:
        """Return every name the constructor's templates spell, value slots included."""

        found = {*self.host.params, *self.host.locals, *self.host.reads, *self.host.slots}
        for piece in self.pieces:
            found.update(name.text for name in (*piece.params, *piece.locals, *piece.reads) if isinstance(name, Own))
            found.update(piece.slots)
        return found


@dataclass(frozen=True)
class Refusals:
    """The names and prefixes a package refuses as field names."""

    names: tuple[str, ...]
    prefixes: tuple[str, ...]

    def covers(self, name: str) -> bool:
        return name in self.names or name.startswith(self.prefixes)


# -- reading the template ----------------------------------------------------


def _ordered(names: Iterable[str]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(names))


def _names(uses: Iterable[Name]) -> tuple[Name, ...]:
    return tuple(dict.fromkeys(uses))


def _piece(derivation: Derivation, use: Use, prop: str, parameter_hole: bool) -> Piece | None:
    piece = derivation.pieces[use.resource]
    label = use.resource
    if len(piece.regions) > 1:
        raise UnsupportedConstructor(f"{label} opens a nested scope")
    region = piece.regions[TOP]
    if region.holes or region.comprehension_names:
        raise UnsupportedConstructor(f"{label} has a hole or a comprehension")
    foreign = {bound for _, bound in use.idents} - {prop}
    if foreign:
        raise UnsupportedConstructor(f"{label} receives another supplied name: {', '.join(sorted(foreign))}")
    parameters: list[Name] = []
    for parameter in piece.parameters or ():
        if parameter.default_slots:
            raise UnsupportedConstructor(f"{label} reads a supplied name in a default")
        # Other default names are read in the class body, not in this function.
        parameters.append(Supplied() if parameter.is_slot else Own(parameter.name))
    if parameters and not parameter_hole:
        raise UnsupportedConstructor(f"{label} adds parameters outside a parameter hole")
    local = _names(
        [Own(item.name) for item in region.names if item.binds] + [Supplied() for slot in region.slots if slot.binds]
    )
    reads = _names(
        [Own(item.name) for item in region.names if not item.binds]
        + [Supplied() for slot in region.slots if not slot.binds]
    )
    slots = tuple(sorted(piece.value_slots - use.values_first)) if Supplied() in reads else ()
    if not (parameters or local or reads):
        return None
    if Supplied() not in (*parameters, *local, *reads):
        raise UnsupportedConstructor(f"{label} is inserted without a supplied name")
    return Piece((label,), _names(parameters), local, reads, slots)


def read_constructor(derivation: Derivation, prop: str) -> Constructor:
    """Return the constructor's data, with ``prop`` as the supplied field name."""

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
    if region.children:
        raise UnsupportedConstructor("the constructor opens a nested scope")
    if region.comprehension_names or region.slots:
        raise UnsupportedConstructor("the constructor has a comprehension or a supplied name of its own")

    holes = {hole.name for hole in region.holes}
    if region.param_hole is not None:
        holes.add(region.param_hole)
    merged: dict[Piece, list[str]] = {}
    above = {resource}
    for use in derivation.uses:
        targets = {hole for host, hole in use.hosts if host == resource and hole in holes}
        if use.resource == resource:
            above |= derivation._host_chain(use)
        if not targets:
            continue
        piece = _piece(derivation, use, prop, region.param_hole in targets)
        if piece is not None:
            form = Piece((), piece.params, piece.locals, piece.reads, piece.slots)
            merged.setdefault(form, []).extend(piece.resources)
    host = Host(
        params=_ordered(item.name for item in region.names if item.binds and item.index == PARAMETERS),
        locals=_ordered(item.name for item in region.names if item.binds and item.index != PARAMETERS),
        reads=_ordered(item.name for item in region.names if not item.binds),
        slots=tuple(sorted(slot for name in above for slot in derivation.pieces[name].value_slots)),
    )
    pieces = [
        Piece(tuple(sorted(set(resources))), form.params, form.locals, form.reads, form.slots)
        for form, resources in merged.items()
    ]
    return Constructor(host, tuple(sorted(pieces, key=lambda piece: piece.resources)))


# -- reading the refusal rule ------------------------------------------------


def _is_field_refusal(node: ast.If) -> bool:
    return any(
        isinstance(item, ast.Constant) and isinstance(item.value, str) and "reserved field name" in item.value
        for statement in node.body
        if isinstance(statement, ast.Raise)
        for item in ast.walk(statement)
    )


def read_refusals(source: str, namespace: Mapping[str, object]) -> Refusals:
    """Read ``if name in SET or name.startswith((...)): raise ... reserved field name``."""

    found = [node for node in ast.walk(ast.parse(source)) if isinstance(node, ast.If) and _is_field_refusal(node)]
    if len(found) != 1:
        raise UnsupportedConstructor(f"expected one field refusal, found {len(found)}")
    match found[0].test:
        case ast.BoolOp(
            op=ast.Or(),
            values=[
                ast.Compare(left=ast.Name(id=tested), ops=[ast.In()], comparators=[ast.Name(id=taken)]),
                ast.Call(
                    func=ast.Attribute(value=ast.Name(id=also), attr="startswith"),
                    args=[ast.Tuple(elts=starts)],
                    keywords=[],
                ),
            ],
        ) if tested == also and all(isinstance(item, ast.Constant) and isinstance(item.value, str) for item in starts):
            names = namespace[taken]
            assert isinstance(names, Collection)
            return Refusals(tuple(sorted(names)), tuple(item.value for item in starts))  # type: ignore[attr-defined]
    raise UnsupportedConstructor(f"unknown form of field refusal: {ast.unparse(found[0].test)}")


# -- writing Lean ------------------------------------------------------------


def _string(text: str) -> str:
    if not text.isidentifier():
        raise UnsupportedConstructor(f"not an identifier: {text!r}")
    return f'"{text}"'


def _strings(items: Iterable[str]) -> str:
    return f"[{', '.join(_string(item) for item in items)}]"


def _terms(items: Iterable[Name]) -> str:
    return f"[{', '.join(item.lean() for item in items)}]"


def lean_data(namespace: str, constructor: Constructor) -> str:
    """Return the template as Lean definitions, without any claim about it."""

    host = constructor.host
    lines = [
        "import ConstructorNames",
        "open ConstructorNames",
        "",
        f"namespace {namespace}",
        "",
        "def host : Host where",
        f"  params := {_strings(host.params)}",
        f"  locals := {_strings(host.locals)}",
        f"  reads := {_strings(host.reads)}",
        f"  slots := {_strings(host.slots)}",
        "",
    ]
    for index, piece in enumerate(constructor.pieces):
        lines += [
            f"/-- From {', '.join(piece.resources)}. -/",
            f"def piece{index} : Piece where",
            f"  params := {_terms(piece.params)}",
            f"  locals := {_terms(piece.locals)}",
            f"  reads := {_terms(piece.reads)}",
            f"  slots := {_strings(piece.slots)}",
            "",
        ]
    names = ", ".join(f"piece{index}" for index in range(len(constructor.pieces)))
    lines += [f"def template : Template := ⟨host, [{names}]⟩", ""]
    return "\n".join(lines)


def lean_refusals(refusals: Refusals) -> str:
    return "\n".join(
        [
            "/-- What the package refuses as a field name. -/",
            "def refusals : Refusals where",
            f"  names := {_strings(refusals.names)}",
            f"  prefixes := {_strings(refusals.prefixes)}",
            "",
        ]
    )


def lean_source(namespace: str, constructor: Constructor, refusals: Refusals) -> str:
    """Return the package's Lean file: its data, then the theorems applied to it."""

    binder = next((index for index, piece in enumerate(constructor.pieces) if piece.binds_supplied()), None)
    if binder is None:
        raise UnsupportedConstructor("no piece binds the supplied name")
    claims = f"""/-- Every name that can break the constructor is refused. -/
theorem refusals_cover : uncovered template refusals = [] := by decide +kernel

/-- No accepted field name can change what the constructor means. -/
theorem constructor_isolated (ins : List Insertion) (σ : Nat → String)
    (known : ∀ e ∈ ins, e.1 ∈ template.pieces)
    (distinct : ∀ e ∈ ins, ∀ f ∈ ins, σ e.2 = σ f.2 → e.2 = f.2)
    (accepted : ∀ e ∈ ins, refusals.covers (σ e.2) = false) :
    Isolated template ins σ :=
  isolated_of_covered template refusals refusals_cover ins σ known distinct accepted

/-- Each name on the computed list breaks some class with one field. -/
theorem exclusions_needed (x : String) (hx : x ∈ excluded template) :
    ∃ ins : List Insertion, (∀ e ∈ ins, e.1 ∈ template.pieces ∧ e.2 = 0) ∧
      ¬ Isolated template ins fun _ => x :=
  tight template piece{binder} (by simp [template]) (by simp [piece{binder}]) x hx

end {namespace}

#print axioms {namespace}.constructor_isolated
#print axioms {namespace}.exclusions_needed
"""
    header = "-- Generated by constructor_check.py from the package's templates. Do not edit.\n"
    return header + lean_data(namespace, constructor) + "\n" + lean_refusals(refusals) + "\n" + claims
