"""Observe which names a generated constructor joins, using Python's own scoping.

The same class is generated twice, with fresh field names and with the names
under test. The fresh version says what each identifier is meant to refer to.
``symtable`` says which names the tested version makes local. Two identifiers
that were separate and now share a variable, or shared one and no longer do,
are what this module reports.
"""

from __future__ import annotations

import ast
import copy
import re
import symtable
from abc import ABC, abstractmethod
from collections.abc import Iterator
from dataclasses import dataclass

from constructor_model import MARK

_NUMBERED = re.compile(re.escape(MARK) + r"(\d+)$")


class Meaning(ABC):
    """What an identifier is meant to refer to."""

    @abstractmethod
    def key(self) -> str:
        """Return the form the Lean query prints."""


@dataclass(frozen=True)
class Text(Meaning):
    """A name the template spells itself."""

    text: str

    def key(self) -> str:
        return f"own:{self.text}"


@dataclass(frozen=True)
class Field(Meaning):
    """The name of the field with this number."""

    index: int

    def key(self) -> str:
        return f"field:{self.index}"


@dataclass(frozen=True)
class Built(Meaning):
    """The built name with this number."""

    index: int

    def key(self) -> str:
        return f"built:{self.index}"


@dataclass(frozen=True)
class Observation:
    """What went wrong. All of it is empty when the names are isolated.

    ``retargeted`` is only ever predicted. In code it shows as the other kinds.
    """

    shared: frozenset[tuple[Meaning, Meaning]] = frozenset()
    duplicates: frozenset[str] = frozenset()
    replaced: frozenset[Meaning] = frozenset()
    renamed: frozenset[Meaning] = frozenset()
    retargeted: frozenset[Meaning] = frozenset()

    def is_clean(self) -> bool:
        return not (self.shared or self.duplicates or self.replaced or self.renamed or self.retargeted)

    def involved(self) -> frozenset[Meaning]:
        """Return everything whose meaning is affected."""

        return self.replaced | self.renamed | self.retargeted | {item for pair in self.shared for item in pair}


@dataclass(frozen=True)
class Given:
    """The names a class was given, as they are spelled in one version of it."""

    fields: tuple[str, ...]
    built: tuple[str, ...] = ()

    def meaning(self, spelled: str) -> Meaning:
        if spelled in self.fields:
            return Field(self.fields.index(spelled))
        if spelled in self.built:
            return Built(self.built.index(spelled))
        return Text(_NUMBERED.sub("", spelled))

    def spelling(self, meaning: Meaning) -> str | None:
        match meaning:
            case Field(index):
                return self.fields[index]
            case Built(index):
                return self.built[index]
        return None


class CannotObserve(Exception):
    """The generated code has a form this observer does not follow."""


_COMPREHENSIONS = (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)
_NESTED = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)


def constructor(module: ast.Module) -> ast.FunctionDef:
    found = [node for node in ast.walk(module) if isinstance(node, ast.FunctionDef) and node.name == "__init__"]
    if len(found) != 1:
        raise CannotObserve(f"expected one constructor, found {len(found)}")
    return found[0]


def numbers_used(module: ast.Module, own_locals: frozenset[str]) -> tuple[int, ...]:
    """Return the numbers the assembler gave to later copies of these names."""

    found: set[int] = set()
    for node in ast.walk(constructor(module)):
        if isinstance(node, ast.Name) and (match := _NUMBERED.search(node.id)):
            if node.id[: match.start()] in own_locals:
                found.add(int(match.group(1)))
    return tuple(sorted(found))


def _parameters(function: ast.FunctionDef) -> list[ast.arg]:
    args = function.args
    single = [item for item in (args.vararg, args.kwarg) if item is not None]
    return [*args.posonlyargs, *args.args, *args.kwonlyargs, *single]


@dataclass(frozen=True)
class _Scope:
    """A comprehension: its position in the constructor, and what it binds."""

    number: int
    binds: frozenset[str]


@dataclass(frozen=True)
class _Place:
    """The same position in both versions, with the comprehensions around it."""

    real: ast.expr
    fresh: ast.Name
    real_scopes: tuple[_Scope, ...]
    fresh_scopes: tuple[_Scope, ...]


def _targets(node: ast.AST) -> frozenset[str]:
    generators: list[ast.comprehension] = node.generators  # type: ignore[attr-defined]
    return frozenset(
        item.id for one in generators for item in ast.walk(one.target) if isinstance(item, ast.Name)
    )


class _Pairing:
    """Walk both constructors together."""

    def __init__(self) -> None:
        self._count = 0

    def places(
        self, real: object, fresh: object, inside: tuple[_Scope, ...] = (), fresh_inside: tuple[_Scope, ...] = ()
    ) -> Iterator[_Place]:
        if isinstance(fresh, ast.Name) and isinstance(real, (ast.Name, ast.Constant)):
            yield _Place(real, fresh, inside, fresh_inside)
        elif isinstance(fresh, _NESTED):
            raise CannotObserve(f"nested scope in the constructor: {type(fresh).__name__}")
        elif isinstance(fresh, _COMPREHENSIONS) and type(fresh) is type(real):
            yield from self._comprehension(real, fresh, inside, fresh_inside)
        elif isinstance(fresh, ast.AST) and type(fresh) is type(real):
            for name, value in ast.iter_fields(fresh):
                yield from self.places(getattr(real, name), value, inside, fresh_inside)
        elif isinstance(fresh, list) and isinstance(real, list) and len(fresh) == len(real):
            for left, right in zip(real, fresh):
                yield from self.places(left, right, inside, fresh_inside)
        elif isinstance(fresh, (ast.AST, list)):
            raise CannotObserve("the two constructors have different shapes")

    def _comprehension(
        self, real: ast.AST, fresh: ast.AST, inside: tuple[_Scope, ...], fresh_inside: tuple[_Scope, ...]
    ) -> Iterator[_Place]:
        first, fresh_first = real.generators[0], fresh.generators[0]  # type: ignore[attr-defined]
        # Python evaluates the first iterable outside the comprehension.
        yield from self.places(first.iter, fresh_first.iter, inside, fresh_inside)
        self._count += 1
        scope = (*inside, _Scope(self._count, _targets(real)))
        fresh_scope = (*fresh_inside, _Scope(self._count, _targets(fresh)))
        for name, value in ast.iter_fields(fresh):
            if name != "generators":
                yield from self.places(getattr(real, name), value, scope, fresh_scope)
        pairs = zip(real.generators, fresh.generators, strict=True)  # type: ignore[attr-defined]
        for position, (left, right) in enumerate(pairs):
            yield from self.places(left.target, right.target, scope, fresh_scope)
            yield from self.places(left.ifs, right.ifs, scope, fresh_scope)
            if position:
                yield from self.places(left.iter, right.iter, scope, fresh_scope)


class _WithoutComprehensions(ast.NodeTransformer):
    def visit(self, node: ast.AST) -> ast.AST:
        if isinstance(node, _COMPREHENSIONS):
            return self.visit(node.generators[0].iter)
        return self.generic_visit(node)


def _local_names(module: ast.Module) -> frozenset[str]:
    function = _WithoutComprehensions().visit(copy.deepcopy(constructor(module)))
    function.decorator_list, function.returns = [], None
    source = ast.unparse(ast.Module([function], []))
    tables = symtable.symtable(source, "<generated>", "exec").get_children()
    found = [table for table in tables if table.get_type() == "function" and table.get_name() == "__init__"]
    if len(found) != 1:
        raise CannotObserve(f"symtable reports {len(found)} constructors")
    return frozenset(item.get_name() for item in found[0].get_symbols() if item.is_local() or item.is_parameter())


@dataclass(frozen=True)
class _Variable:
    """What one identifier resolves to. ``scope`` is 0 for the constructor, None outside it."""

    name: str
    scope: int | None


def _resolve(name: str, scopes: tuple[_Scope, ...], local: frozenset[str]) -> _Variable:
    for scope in reversed(scopes):
        if name in scope.binds:
            return _Variable(name, scope.number)
    return _Variable(name, 0 if name in local else None)


@dataclass(frozen=True)
class _Seen:
    meant: _Variable
    actual: _Variable
    meaning: Meaning
    binds: bool


@dataclass(frozen=True)
class Occurrences:
    """The identifiers of one constructor by role."""

    params: frozenset[Meaning]
    locals: frozenset[Meaning]
    reads: frozenset[Meaning]
    held: frozenset[Meaning]
    """Names its comprehensions bind."""


def occurrences(module: ast.Module, given: Given) -> Occurrences:
    """Return what the constructor's identifiers refer to, with names read inside comprehensions counted as its own."""

    function = constructor(module)
    stored: set[Meaning] = set()
    read: set[Meaning] = set()
    held: set[Meaning] = set()
    for place in _Pairing().places(function.body, function.body):
        meaning = given.meaning(place.fresh.id)
        if any(place.fresh.id in scope.binds for scope in place.fresh_scopes):
            held.add(meaning)
        elif isinstance(place.fresh.ctx, ast.Load):
            read.add(meaning)
        else:
            stored.add(meaning)
    params = frozenset(given.meaning(item.arg) for item in _parameters(function))
    return Occurrences(params, frozenset(stored), frozenset(read), frozenset(held))


def observe(real: ast.Module, fresh: ast.Module, fresh_given: Given, real_given: Given) -> Observation:
    """Compare the constructor of ``real`` with what ``fresh`` says it should mean."""

    real_function, fresh_function = constructor(real), constructor(fresh)
    places = list(_Pairing().places(real_function.body, fresh_function.body))
    replaced = frozenset(fresh_given.meaning(place.fresh.id) for place in places if isinstance(place.real, ast.Constant))
    try:
        local = _local_names(real)
    except SyntaxError as error:
        repeated = re.search(r"duplicate (?:argument|parameter) '([^']+)'", error.msg)
        if repeated is None:
            raise
        return Observation(duplicates=frozenset({repeated.group(1)}), replaced=replaced)
    fresh_local = _local_names(fresh)

    seen: list[_Seen] = []
    renamed: set[Meaning] = set()
    for left, right in zip(_parameters(real_function), _parameters(fresh_function), strict=True):
        meaning = fresh_given.meaning(right.arg)
        seen.append(_Seen(_Variable(right.arg, 0), _Variable(left.arg, 0), meaning, True))
        if left.arg != (real_given.spelling(meaning) or right.arg):
            renamed.add(meaning)
    for place in places:
        if isinstance(place.real, ast.Name):
            meant = _resolve(place.fresh.id, place.fresh_scopes, fresh_local)
            actual = _resolve(place.real.id, place.real_scopes, local)
            binds = not isinstance(place.real.ctx, ast.Load)
            seen.append(_Seen(meant, actual, fresh_given.meaning(place.fresh.id), binds))

    variables: dict[_Variable, set[_Variable]] = {}
    for item in seen:
        variables.setdefault(item.meant, set()).add(item.actual)
    renamed |= {item.meaning for item in seen if len(variables[item.meant]) > 1}
    shared = frozenset(
        (one.meaning, other.meaning)
        for one in seen
        for other in seen
        if other.binds and one.actual == other.actual and one.actual.scope is not None and one.meant != other.meant
    )
    return Observation(shared, frozenset(), replaced, frozenset(renamed))
