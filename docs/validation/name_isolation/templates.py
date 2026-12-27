"""Read one Astichi template as scopes, names, holes and supplied-name slots.

Nothing here runs Astichi. A template is parsed as Python and its markers are
read by name. The result says, for each Python scope the template opens and
for the template's own top level, which names it binds and reads, where other
templates may be inserted, and where a supplied identifier lands.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass, field

ARG_SUFFIX = "__astichi_arg__"
PARAM_HOLE_SUFFIX = "__astichi_param_hole__"
PARAMETERS = -1
"""Statement index given to a function's parameters: before its whole body."""

RegionKey = tuple[str, ...]
TOP: RegionKey = ()


@dataclass(frozen=True)
class NameUse:
    """A name the template itself spells, at one statement of a region."""

    name: str
    index: int
    binds: bool


@dataclass(frozen=True)
class SlotUse:
    """A position that receives a supplied identifier."""

    slot: str
    index: int
    binds: bool


@dataclass(frozen=True)
class Hole:
    """A place where other templates are inserted."""

    name: str
    index: int


@dataclass(frozen=True)
class Parameter:
    """One parameter a parameter template contributes, with what its default reads."""

    name: str
    is_slot: bool
    default_names: tuple[str, ...]
    default_slots: tuple[str, ...]


@dataclass
class Region:
    """One Python scope of a template, or the template's own top level.

    The top level is not a scope: its contents join whichever scope holds the
    hole the template is inserted into.
    """

    key: RegionKey
    parent: RegionKey | None
    label: str
    index: int = 0
    is_class: bool = False
    is_function: bool = False
    is_comprehension: bool = False
    param_hole: str | None = None
    names: list[NameUse] = field(default_factory=list)
    comprehension_names: list[NameUse] = field(default_factory=list)
    slots: list[SlotUse] = field(default_factory=list)
    holes: list[Hole] = field(default_factory=list)
    children: list[RegionKey] = field(default_factory=list)

    @property
    def is_top(self) -> bool:
        return self.parent is None


@dataclass
class Piece:
    """One template, read."""

    name: str
    regions: dict[RegionKey, Region]
    value_slots: frozenset[str]
    keep: frozenset[str]
    parameters: tuple[Parameter, ...] | None

    @property
    def is_parameters(self) -> bool:
        return self.parameters is not None

    def hole_region(self, hole: str) -> RegionKey | None:
        """Return the region a hole sits in; for a parameter hole, its function."""

        for key, region in self.regions.items():
            if region.param_hole == hole or any(item.name == hole for item in region.holes):
                return key
        return None

    def loads_slot(self, slots: frozenset[str]) -> bool:
        return any(
            use.slot in slots and not use.binds
            for region in self.regions.values()
            for use in region.slots
        )


def _marker(node: ast.AST) -> str | None:
    if isinstance(node, ast.Call):
        if isinstance(node.func, ast.Name):
            return node.func.id
        if isinstance(node.func, ast.Attribute) and node.func.attr == "astichi_ref":
            return "astichi_ref"
    return None


def _first_name(node: ast.Call) -> str | None:
    if node.args and isinstance(node.args[0], ast.Name):
        return node.args[0].id
    return None


class _Reader(ast.NodeVisitor):
    def __init__(self, name: str) -> None:
        self.regions: dict[RegionKey, Region] = {TOP: Region(TOP, None, name)}
        self.value_slots: set[str] = set()
        self.parameters: list[Parameter] | None = None
        self._region = self.regions[TOP]
        self._index = 0

    # -- recording ---------------------------------------------------------

    def _identifier(self, text: str, binds: bool) -> None:
        if text.endswith(PARAM_HOLE_SUFFIX):
            return
        if text.endswith(ARG_SUFFIX):
            self._region.slots.append(SlotUse(text[: -len(ARG_SUFFIX)], self._index, binds))
        elif not text.startswith("astichi_"):
            self._region.names.append(NameUse(text, self._index, binds))

    def _statement_scope(self) -> Region:
        region = self._region
        while region.is_comprehension and region.parent is not None:
            region = self.regions[region.parent]
        return region

    def _open(self, label: str, **kind: bool) -> Region:
        parent = self._region
        key = (*parent.key, f"{label}#{len(parent.children)}")
        region = Region(key, parent.key, label, index=self._index, **kind)
        parent.children.append(key)
        self.regions[key] = region
        return region

    def _body(self, region: Region, statements: list[ast.stmt]) -> None:
        outer, outer_index = self._region, self._index
        self._region = region
        for index, statement in enumerate(statements):
            self._index = index
            self.visit(statement)
        self._region, self._index = outer, outer_index

    def _inside(self, region: Region, index: int, nodes: list[ast.AST]) -> None:
        outer, outer_index = self._region, self._index
        self._region, self._index = region, index
        for node in nodes:
            self.visit(node)
        self._region, self._index = outer, outer_index

    # -- names -------------------------------------------------------------

    def visit_Name(self, node: ast.Name) -> None:
        self._identifier(node.id, isinstance(node.ctx, (ast.Store, ast.Del)))

    def visit_Attribute(self, node: ast.Attribute) -> None:
        # ``astichi_pass(name)._ = value`` assigns to the outer ``name``.
        if (
            node.attr in ("_", "astichi_v")
            and isinstance(node.ctx, (ast.Store, ast.Del))
            and isinstance(node.value, ast.Call)
            and _marker(node.value) in ("astichi_pass", "astichi_import")
            and (name := _first_name(node.value)) is not None
        ):
            self._identifier(name, True)
        else:
            self.generic_visit(node)

    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            self._identifier((alias.asname or alias.name).split(".")[0], True)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        for alias in node.names:
            self._identifier(alias.asname or alias.name, True)

    def visit_ExceptHandler(self, node: ast.ExceptHandler) -> None:
        if node.name is not None:
            self._identifier(node.name, True)
        self.generic_visit(node)

    # -- markers -----------------------------------------------------------

    def visit_Call(self, node: ast.Call) -> None:
        marker = _marker(node)
        name = _first_name(node)
        if marker in ("astichi_hole", "astichi_elif") and name is not None:
            self._region.holes.append(Hole(name, self._index))
        elif marker in ("astichi_pass", "astichi_import") and name is not None:
            self._identifier(name, False)
        elif marker == "astichi_bind_external" and name is not None:
            self.value_slots.add(name)
        elif marker == "astichi_ref":
            if isinstance(node.func, ast.Attribute):
                self.visit(node.func.value)
            for keyword in node.keywords:
                if keyword.arg == "external" and isinstance(keyword.value, ast.Name):
                    self.value_slots.add(keyword.value.id)
                else:
                    self.visit(keyword.value)
        elif marker == "astichi_pyimport":
            for keyword in node.keywords:
                if keyword.arg == "names" and isinstance(keyword.value, (ast.Tuple, ast.List)):
                    for item in keyword.value.elts:
                        if isinstance(item, ast.Name):
                            self._identifier(item.id, True)
        else:
            self.generic_visit(node)

    # -- scopes ------------------------------------------------------------

    def _parameters(self, node: ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda) -> list[ast.arg]:
        arguments = node.args
        every = [*arguments.posonlyargs, *arguments.args, *arguments.kwonlyargs]
        if arguments.vararg is not None:
            every.append(arguments.vararg)
        if arguments.kwarg is not None:
            every.append(arguments.kwarg)
        return every

    def _parameter_template(self, node: ast.FunctionDef) -> None:
        arguments = node.args
        positional = [*arguments.posonlyargs, *arguments.args]
        defaults: dict[str, ast.expr | None] = {}
        for argument, default in zip(reversed(positional), reversed(arguments.defaults)):
            defaults[argument.arg] = default
        for argument, default in zip(arguments.kwonlyargs, arguments.kw_defaults):
            defaults[argument.arg] = default
        collected: list[Parameter] = []
        for argument in self._parameters(node):
            default = defaults.get(argument.arg)
            read = [item.id for item in ast.walk(default) if isinstance(item, ast.Name)] if default else []
            collected.append(
                Parameter(
                    name=argument.arg.removesuffix(ARG_SUFFIX),
                    is_slot=argument.arg.endswith(ARG_SUFFIX),
                    default_names=tuple(item for item in read if not item.endswith(ARG_SUFFIX)),
                    default_slots=tuple(item[: -len(ARG_SUFFIX)] for item in read if item.endswith(ARG_SUFFIX)),
                )
            )
        self.parameters = collected

    def _function(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        if node.name == "astichi_params":
            self._parameter_template(node)
            return
        if node.name == "astichi_elif":
            for statement in node.body:
                self.visit(statement)
            return
        for item in (*node.decorator_list, *node.args.defaults, *node.args.kw_defaults, node.returns):
            if item is not None:
                self.visit(item)
        for argument in self._parameters(node):
            if argument.annotation is not None:
                self.visit(argument.annotation)
        self._identifier(node.name, True)
        region = self._open(f"def {node.name.removesuffix(ARG_SUFFIX)}", is_function=True)
        outer, outer_index = self._region, self._index
        self._region, self._index = region, PARAMETERS
        for argument in self._parameters(node):
            if argument.arg.endswith(PARAM_HOLE_SUFFIX):
                region.param_hole = argument.arg[: -len(PARAM_HOLE_SUFFIX)]
            else:
                self._identifier(argument.arg, True)
        self._region, self._index = outer, outer_index
        self._body(region, node.body)

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._function(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._function(node)

    def visit_Lambda(self, node: ast.Lambda) -> None:
        for item in (*node.args.defaults, *node.args.kw_defaults):
            if item is not None:
                self.visit(item)
        region = self._open("lambda", is_function=True)
        outer, outer_index = self._region, self._index
        self._region, self._index = region, PARAMETERS
        for argument in self._parameters(node):
            self._identifier(argument.arg, True)
        self._region, self._index = outer, outer_index
        self._inside(region, 0, [node.body])

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        for item in (*node.decorator_list, *node.bases, *(keyword.value for keyword in node.keywords)):
            self.visit(item)
        self._identifier(node.name, True)
        region = self._open(f"class {node.name.removesuffix(ARG_SUFFIX)}", is_class=True)
        self._body(region, node.body)

    def _comprehension(self, node: ast.AST, generators: list[ast.comprehension], results: list[ast.AST]) -> None:
        self.visit(generators[0].iter)
        owner = self._statement_scope()
        for generator in generators:
            for target in ast.walk(generator.target):
                if isinstance(target, ast.Name) and not target.id.endswith(ARG_SUFFIX):
                    owner.comprehension_names.append(NameUse(target.id, self._index, True))
        region = self._open("comprehension", is_comprehension=True)
        inner: list[ast.AST] = []
        for position, generator in enumerate(generators):
            inner.append(generator.target)
            if position:
                inner.append(generator.iter)
            inner.extend(generator.ifs)
        self._inside(region, 0, [*inner, *results])

    def visit_ListComp(self, node: ast.ListComp) -> None:
        self._comprehension(node, node.generators, [node.elt])

    def visit_SetComp(self, node: ast.SetComp) -> None:
        self._comprehension(node, node.generators, [node.elt])

    def visit_GeneratorExp(self, node: ast.GeneratorExp) -> None:
        self._comprehension(node, node.generators, [node.elt])

    def visit_DictComp(self, node: ast.DictComp) -> None:
        self._comprehension(node, node.generators, [node.key, node.value])


def read_template(name: str, source: str, keep: tuple[str, ...] = ()) -> Piece:
    """Read one template's source."""

    reader = _Reader(name)
    reader._body(reader.regions[TOP], ast.parse(source).body)
    return Piece(
        name=name,
        regions=reader.regions,
        value_slots=frozenset(reader.value_slots),
        keep=frozenset(keep),
        parameters=tuple(reader.parameters) if reader.parameters is not None else None,
    )
