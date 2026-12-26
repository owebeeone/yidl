"""Observe which names a generated constructor joins, using Python's own scoping.

The same class is generated twice, with fresh field names and with the names
under test. The fresh version says what each identifier is meant to refer to.
``symtable`` says what the tested version does with it.
"""

from __future__ import annotations

import ast
import re
import symtable
from abc import ABC, abstractmethod
from collections.abc import Iterator
from dataclasses import dataclass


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
class Observation:
    """What went wrong. All three are empty when the names are isolated."""

    shared: frozenset[tuple[Meaning, Meaning]]
    duplicates: frozenset[str]
    replaced: frozenset[int]

    def is_clean(self) -> bool:
        return not (self.shared or self.duplicates or self.replaced)


@dataclass(frozen=True)
class Occurrences:
    """The identifiers of one constructor by role, from the fresh version."""

    params: frozenset[Meaning]
    locals: frozenset[Meaning]
    reads: frozenset[Meaning]


@dataclass(frozen=True)
class _Seen:
    meaning: Meaning
    spelled: str
    binds: bool


class CannotObserve(Exception):
    """The generated code has a form this observer does not follow."""


_NESTED = (
    ast.FunctionDef,
    ast.AsyncFunctionDef,
    ast.ClassDef,
    ast.Lambda,
    ast.ListComp,
    ast.SetComp,
    ast.DictComp,
    ast.GeneratorExp,
)


def constructor(module: ast.Module) -> ast.FunctionDef:
    found = [node for node in ast.walk(module) if isinstance(node, ast.FunctionDef) and node.name == "__init__"]
    if len(found) != 1:
        raise CannotObserve(f"expected one constructor, found {len(found)}")
    return found[0]


def _parameters(function: ast.FunctionDef) -> list[ast.arg]:
    args = function.args
    single = [item for item in (args.vararg, args.kwarg) if item is not None]
    return [*args.posonlyargs, *args.args, *args.kwonlyargs, *single]


def _identifiers(function: ast.FunctionDef) -> Iterator[ast.Name]:
    for statement in function.body:
        for node in ast.walk(statement):
            if isinstance(node, _NESTED):
                raise CannotObserve(f"nested scope in the constructor: {type(node).__name__}")
            if isinstance(node, ast.Name):
                yield node


def _meaning(spelled: str, fresh_names: tuple[str, ...]) -> Meaning:
    return Field(fresh_names.index(spelled)) if spelled in fresh_names else Text(spelled)


def occurrences(fresh: ast.Module, fresh_names: tuple[str, ...]) -> Occurrences:
    function = constructor(fresh)
    params = frozenset(_meaning(item.arg, fresh_names) for item in _parameters(function))
    names = list(_identifiers(function))
    stored = frozenset(_meaning(item.id, fresh_names) for item in names if not isinstance(item.ctx, ast.Load))
    read = frozenset(_meaning(item.id, fresh_names) for item in names if isinstance(item.ctx, ast.Load))
    return Occurrences(params, stored, read)


def _paired(real: object, fresh: object) -> Iterator[tuple[ast.Name, ast.expr]]:
    """Yield each identifier of the fresh body with what stands there in the real one."""

    if isinstance(fresh, ast.Name) and isinstance(real, (ast.Name, ast.Constant)):
        yield fresh, real
    elif isinstance(fresh, ast.AST) and type(fresh) is type(real):
        for name, value in ast.iter_fields(fresh):
            yield from _paired(getattr(real, name), value)
    elif isinstance(fresh, list) and isinstance(real, list) and len(fresh) == len(real):
        for left, right in zip(real, fresh):
            yield from _paired(left, right)
    elif isinstance(fresh, (ast.AST, list)):
        raise CannotObserve("the two constructors have different shapes")


def _local_names(module: ast.Module) -> set[str]:
    pending = [symtable.symtable(ast.unparse(module), "<generated>", "exec")]
    found: list[symtable.SymbolTable] = []
    while pending:
        table = pending.pop()
        pending.extend(table.get_children())
        if table.get_type() == "function" and table.get_name() == "__init__":
            found.append(table)
    if len(found) != 1:
        raise CannotObserve(f"symtable reports {len(found)} constructors")
    return {symbol.get_name() for symbol in found[0].get_symbols() if symbol.is_local() or symbol.is_parameter()}


def observe(real: ast.Module, fresh: ast.Module, fresh_names: tuple[str, ...]) -> Observation:
    """Compare the constructor of ``real`` with what ``fresh`` says it should mean."""

    real_function, fresh_function = constructor(real), constructor(fresh)
    replaced: set[int] = set()
    seen: list[_Seen] = []
    for left, right in zip(_parameters(real_function), _parameters(fresh_function), strict=True):
        seen.append(_Seen(_meaning(right.arg, fresh_names), left.arg, True))
    for fresh_name, node in _paired(real_function.body, fresh_function.body):
        meaning = _meaning(fresh_name.id, fresh_names)
        if isinstance(node, ast.Name):
            seen.append(_Seen(meaning, node.id, not isinstance(node.ctx, ast.Load)))
        elif isinstance(meaning, Field):
            replaced.add(meaning.index)
        else:
            raise CannotObserve(f"the template's own `{fresh_name.id}` became a constant")
    try:
        local = _local_names(real)
    except SyntaxError as error:
        repeated = re.search(r"duplicate (?:argument|parameter) '([^']+)'", error.msg)
        if repeated is None:
            raise
        return Observation(frozenset(), frozenset({repeated.group(1)}), frozenset(replaced))
    shared = frozenset(
        (one.meaning, other.meaning)
        for one in seen
        for other in seen
        if other.binds and one.spelled == other.spelled and one.spelled in local and one.meaning != other.meaning
    )
    return Observation(shared, frozenset(), frozenset(replaced))
