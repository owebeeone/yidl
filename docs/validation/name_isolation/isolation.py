"""Check that supplied names do not change what a generated module's own names mean.

The check compares two generated modules. One was generated with the names
under test. The other was generated from the same input with every supplied
name replaced by a name used nowhere else. The supplied names are isolated
when the two modules have the same shape, differ in text only where a
supplied name appears, and bind every identifier the same way.

A class body is followed in the order it runs: a name it binds later is
still looked up as a global before that point. Other scopes are static.

Nothing here runs the generated code. See ``README.md`` for what a pass
does and does not show.
"""

from __future__ import annotations

import ast
import re
from abc import ABC, abstractmethod
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field

OUTSIDE = "<outside the module>"


class Violation(ABC):
    """One way the module generated with the real names fails to match."""

    @abstractmethod
    def describe(self) -> str:
        """Return one line a package author can act on."""


@dataclass(frozen=True)
class ShapeDiffers(Violation):
    """The two modules do not have the same syntax tree shape."""

    path: str
    real: str
    fresh: str

    def describe(self) -> str:
        return f"different code: `{self.real}` where a fresh name gives `{self.fresh}`"


@dataclass(frozen=True)
class TextDiffers(Violation):
    """A piece of text differs and the renaming does not explain it."""

    path: str
    real: str
    fresh: str

    def describe(self) -> str:
        return f"unexpected text: `{self.real}` where a fresh name gives `{self.fresh}`"


@dataclass(frozen=True)
class BindingDiffers(Violation):
    """Identifiers that are separate with fresh names share one binding."""

    scope: str
    name: str
    parts: tuple[str, ...]

    def describe(self) -> str:
        joined = "; ".join(self.parts)
        return f"`{self.name}` in {self.scope} is one variable, but with a fresh name it is {len(self.parts)}: {joined}"


@dataclass(frozen=True)
class LookupMoves(Violation):
    """An identifier is looked up in a different scope than with fresh names."""

    name: str
    real_scope: str
    fresh_scope: str

    def describe(self) -> str:
        return f"`{self.name}` is looked up in {self.real_scope}, but with a fresh name in {self.fresh_scope}"


@dataclass(frozen=True)
class GenerationDiffers(Violation):
    """Generation or compilation fails for the real names only."""

    stage: str
    message: str

    def describe(self) -> str:
        return f"{self.stage} fails for this name only: {self.message}"


@dataclass
class _Scope:
    path: str
    label: str
    parent: _Scope | None
    is_class: bool = False
    is_comprehension: bool = False
    bound: set[str] = field(default_factory=set)
    declared_global: set[str] = field(default_factory=set)
    declared_nonlocal: set[str] = field(default_factory=set)
    uses: list[tuple[str, str, bool]] = field(default_factory=list)

    def bind(self, path: str, name: str) -> None:
        self.bound.add(name)
        self.uses.append((path, name, True))

    def read(self, path: str, name: str) -> None:
        self.uses.append((path, name, False))

    def function_owner(self) -> _Scope:
        """Return the scope a walrus target inside a comprehension binds in."""
        scope = self
        while scope.is_comprehension and scope.parent is not None:
            scope = scope.parent
        return scope


@dataclass(frozen=True)
class Resolved:
    """Where one identifier occurrence gets its binding."""

    scope_path: str
    scope_label: str
    name: str


_COMPREHENSIONS = (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)
_FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)


class _Collector:
    """Record every identifier occurrence with the scope it appears in."""

    def __init__(self) -> None:
        self.module = _Scope("", "the module", None)
        self.scopes: list[_Scope] = [self.module]

    def _child(self, parent: _Scope, path: str, label: str, **flags: bool) -> _Scope:
        scope = _Scope(path, label, parent, **flags)
        self.scopes.append(scope)
        return scope

    def _each(self, nodes: list[ast.AST | None], path: str, scope: _Scope) -> None:
        for index, node in enumerate(nodes):
            if node is not None:
                self.visit(node, f"{path}[{index}]", scope)

    def _arguments(self, args: ast.arguments, path: str, outer: _Scope, inner: _Scope) -> None:
        self._each(list(args.defaults), f"{path}.defaults", outer)
        self._each(list(args.kw_defaults), f"{path}.kw_defaults", outer)
        groups = (("posonlyargs", args.posonlyargs), ("args", args.args), ("kwonlyargs", args.kwonlyargs))
        for group, members in groups:
            for index, member in enumerate(members):
                self._argument(member, f"{path}.{group}[{index}]", outer, inner)
        for group, single in (("vararg", args.vararg), ("kwarg", args.kwarg)):
            if single is not None:
                self._argument(single, f"{path}.{group}", outer, inner)

    def _argument(self, node: ast.arg, path: str, outer: _Scope, inner: _Scope) -> None:
        inner.bind(f"{path}.arg", node.arg)
        if node.annotation is not None:
            self.visit(node.annotation, f"{path}.annotation", outer)

    def _function(self, node: ast.FunctionDef | ast.AsyncFunctionDef, path: str, scope: _Scope) -> None:
        self._each(list(node.decorator_list), f"{path}.decorator_list", scope)
        if node.returns is not None:
            self.visit(node.returns, f"{path}.returns", scope)
        inner = self._child(scope, path, f"function `{_qualified(scope, node.name)}`")
        self._arguments(node.args, f"{path}.args", scope, inner)
        self._each(list(node.body), f"{path}.body", inner)
        scope.bind(f"{path}.name", node.name)

    def _class(self, node: ast.ClassDef, path: str, scope: _Scope) -> None:
        self._each(list(node.decorator_list), f"{path}.decorator_list", scope)
        self._each(list(node.bases), f"{path}.bases", scope)
        self._each(list(node.keywords), f"{path}.keywords", scope)
        inner = self._child(scope, path, f"the body of class `{_qualified(scope, node.name)}`", is_class=True)
        self._each(list(node.body), f"{path}.body", inner)
        scope.bind(f"{path}.name", node.name)

    def _comprehension(self, node: ast.expr, path: str, scope: _Scope) -> None:
        inner = self._child(scope, path, f"a comprehension in {scope.label}", is_comprehension=True)
        generators: list[ast.comprehension] = node.generators  # type: ignore[attr-defined]
        for index, generator in enumerate(generators):
            base = f"{path}.generators[{index}]"
            self.visit(generator.iter, f"{base}.iter", scope if index == 0 else inner)
            self.visit(generator.target, f"{base}.target", inner)
            self._each(list(generator.ifs), f"{base}.ifs", inner)
        for name in ("elt", "key", "value"):
            part = getattr(node, name, None)
            if part is not None:
                self.visit(part, f"{path}.{name}", inner)

    def visit(self, node: ast.AST, path: str, scope: _Scope) -> None:
        if isinstance(node, _FUNCTIONS):
            self._function(node, path, scope)
        elif isinstance(node, ast.ClassDef):
            self._class(node, path, scope)
        elif isinstance(node, ast.Lambda):
            inner = self._child(scope, path, f"a lambda in {scope.label}")
            self._arguments(node.args, f"{path}.args", scope, inner)
            self.visit(node.body, f"{path}.body", inner)
        elif isinstance(node, _COMPREHENSIONS):
            self._comprehension(node, path, scope)
        elif isinstance(node, ast.Name):
            if isinstance(node.ctx, ast.Load):
                scope.read(f"{path}.id", node.id)
            else:
                scope.bind(f"{path}.id", node.id)
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            # Python evaluates the value before it binds the targets.
            if node.value is not None:
                self.visit(node.value, f"{path}.value", scope)
            if isinstance(node, ast.Assign):
                self._each(list(node.targets), f"{path}.targets", scope)
            else:
                self.visit(node.annotation, f"{path}.annotation", scope)
                self.visit(node.target, f"{path}.target", scope)
        elif isinstance(node, ast.NamedExpr):
            scope.function_owner().bind(f"{path}.target.id", node.target.id)
            self.visit(node.value, f"{path}.value", scope)
        elif isinstance(node, ast.Global):
            scope.declared_global.update(node.names)
        elif isinstance(node, ast.Nonlocal):
            scope.declared_nonlocal.update(node.names)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            for index, alias in enumerate(node.names):
                bound = alias.asname or alias.name.split(".")[0]
                if bound != "*":
                    scope.bind(f"{path}.names[{index}]", bound)
        else:
            for owner in (ast.ExceptHandler, ast.MatchAs, ast.MatchStar):
                if isinstance(node, owner) and node.name is not None:
                    scope.bind(f"{path}.name", node.name)
            if isinstance(node, ast.MatchMapping) and node.rest is not None:
                scope.bind(f"{path}.rest", node.rest)
            for name, value in ast.iter_fields(node):
                if isinstance(value, list):
                    self._each([item for item in value if isinstance(item, ast.AST)], f"{path}.{name}", scope)
                elif isinstance(value, ast.AST):
                    self.visit(value, f"{path}.{name}", scope)


def _qualified(scope: _Scope, name: str) -> str:
    match = re.search(r"`([^`]+)`", scope.label)
    return f"{match.group(1)}.{name}" if match and scope.parent is not None else name


def _owner(scope: _Scope, name: str, module: _Scope, bound_yet: bool) -> _Scope | None:
    if name in scope.declared_global:
        return module
    if name in scope.bound and name not in scope.declared_nonlocal:
        if not scope.is_class or bound_yet:
            return scope
        # A class body that binds the name later looks it up as a global here.
        # It does not see an enclosing function's variable of that name.
        return module if name in module.bound else None
    outer = scope.parent
    while outer is not None:
        visible = not outer.is_class and name in outer.bound and name not in outer.declared_global
        if visible:
            return outer
        outer = outer.parent
    return None


def resolve(module: ast.Module) -> dict[str, Resolved]:
    """Map each identifier position to the scope that binds it."""
    collector = _Collector()
    collector._each(list(module.body), "body", collector.module)
    resolved: dict[str, Resolved] = {}
    for scope in collector.scopes:
        seen_bound: set[str] = set()
        for path, name, binds in scope.uses:
            if binds:
                seen_bound.add(name)
            owner = _owner(scope, name, collector.module, name in seen_bound)
            if owner is None:
                resolved[path] = Resolved(OUTSIDE, OUTSIDE, name)
            else:
                resolved[path] = Resolved(owner.path, owner.label, name)
    return resolved


def _restored(text: str, renaming: Mapping[str, str]) -> str:
    """Put the real names back wherever a fresh name appears in ``text``.

    A fresh name appears nowhere except where it was supplied, so this
    direction is exact. It also covers identifiers a package derives from a
    supplied name, such as ``_y_<name>_current``.
    """
    for real, fresh in renaming.items():
        text = text.replace(fresh, real)
    return text


def _snippet(node: object) -> str:
    text = ast.unparse(node) if isinstance(node, ast.AST) else repr(node)
    first = text.strip().splitlines()[0] if text.strip() else text
    return first if len(first) <= 90 else first[:87] + "..."


def _differences(real: object, fresh: object, path: str, renaming: Mapping[str, str]) -> Iterator[Violation]:
    if isinstance(real, ast.AST) and isinstance(fresh, ast.AST):
        if type(real) is not type(fresh):
            yield ShapeDiffers(path, _snippet(real), _snippet(fresh))
            return
        for name, value in ast.iter_fields(real):
            yield from _differences(value, getattr(fresh, name), f"{path}.{name}" if path else name, renaming)
    elif isinstance(real, list) and isinstance(fresh, list):
        if len(real) != len(fresh):
            yield ShapeDiffers(path, f"{len(real)} items", f"{len(fresh)} items")
            return
        for index, (left, right) in enumerate(zip(real, fresh)):
            yield from _differences(left, right, f"{path}[{index}]", renaming)
    elif isinstance(real, ast.AST) or isinstance(fresh, ast.AST) or type(real) is not type(fresh):
        yield ShapeDiffers(path, _snippet(real), _snippet(fresh))
    elif real != fresh:
        explained = isinstance(fresh, str) and _restored(fresh, renaming) == real
        if not explained:
            yield TextDiffers(path, str(real), str(fresh))


def _binding_differences(real: ast.Module, fresh: ast.Module, renaming: Mapping[str, str]) -> Iterator[Violation]:
    real_resolved = resolve(real)
    fresh_resolved = resolve(fresh)
    fresh_names = tuple(renaming.values())
    groups: dict[Resolved, set[Resolved]] = {}
    for path, real_key in real_resolved.items():
        fresh_key = fresh_resolved.get(path)
        if fresh_key is not None:
            groups.setdefault(real_key, set()).add(fresh_key)
    for real_key, fresh_keys in groups.items():
        if len(fresh_keys) < 2:
            continue
        parts = []
        for fresh_key in sorted(fresh_keys, key=lambda item: (item.name not in fresh_names, item.name, item.scope_path)):
            spelled = _restored(fresh_key.name, renaming)
            if fresh_key.name in fresh_names:
                origin = f"the supplied name `{spelled}`"
            elif spelled != fresh_key.name:
                origin = f"`{spelled}`, which the package derives from the supplied name"
            else:
                origin = f"the template's own `{spelled}`"
            parts.append(f"{origin}, bound in {_restored(fresh_key.scope_label, renaming)}")
        yield BindingDiffers(real_key.scope_label, real_key.name, tuple(parts))
    merged = {real_key for real_key, fresh_keys in groups.items() if len(fresh_keys) > 1}
    for path, real_key in real_resolved.items():
        fresh_key = fresh_resolved.get(path)
        if fresh_key is None or real_key in merged or real_key.scope_path == fresh_key.scope_path:
            continue
        yield LookupMoves(real_key.name, real_key.scope_label, _restored(fresh_key.scope_label, renaming))


def compare(real: ast.Module, fresh: ast.Module, renaming: Mapping[str, str]) -> list[Violation]:
    """Return every way ``real`` differs from ``fresh`` beyond the renaming.

    ``renaming`` maps each supplied name in ``real`` to the fresh name that
    replaced it in ``fresh``. An empty result means the supplied names are
    isolated in this one module.
    """
    violations = list(_differences(real, fresh, "", renaming))
    if any(isinstance(item, ShapeDiffers) for item in violations):
        return violations
    violations.extend(_binding_differences(real, fresh, renaming))
    for label, tree in (("real", real), ("fresh", fresh)):
        try:
            compile(ast.fix_missing_locations(tree), "<name-isolation>", "exec", dont_inherit=True)
        except SyntaxError as error:
            if label == "fresh":
                raise ValueError(f"the module generated with fresh names does not compile: {error.msg}") from error
            violations.append(GenerationDiffers("compilation", error.msg))
    return violations
