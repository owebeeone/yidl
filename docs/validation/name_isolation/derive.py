"""Derive, from a concept's templates, the names a supplied identifier must avoid.

The input is a compiled YIDL assembly plan: its templates, which template is
inserted into which hole, and which template positions receive an identifier
from a property of the input model. No class is generated and Astichi is not
run. The result holds for every class the concept can generate, under the
model of composition stated in the README.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field

from templates import PARAMETERS, TOP, Piece, Region, RegionKey, read_template

ScopeId = tuple[str, RegionKey]


class Reason(ABC):
    """Why a name is in an exclusion set."""

    @abstractmethod
    def describe(self) -> str:
        """Return one line a reader can check against the templates."""


@dataclass(frozen=True)
class BoundInScope(Reason):
    scope: str
    template: str

    def describe(self) -> str:
        return f"bound in {self.scope} by {self.template}"


@dataclass(frozen=True)
class ReadInScope(Reason):
    scope: str
    template: str

    def describe(self) -> str:
        return f"read in {self.scope} by {self.template} and bound outside it"


@dataclass(frozen=True)
class RenamedAtHole(Reason):
    scope: str
    template: str

    def describe(self) -> str:
        return f"a comprehension variable in {self.scope} ({self.template}), which the assembler counts as bound there"


@dataclass(frozen=True)
class ValueSlot(Reason):
    template: str

    def describe(self) -> str:
        return f"a value slot of {self.template}, filled after the supplied name it also reads"


@dataclass(frozen=True)
class HostValueSlot(Reason):
    template: str

    def describe(self) -> str:
        return f"a value slot of {self.template}, which the supplied name is inserted into"


@dataclass(frozen=True)
class IdentifierSlot(Reason):
    template: str

    def describe(self) -> str:
        return f"an identifier slot of {self.template}, filled after the supplied name is in place"


@dataclass(frozen=True)
class BoundOnLookupPath(Reason):
    scope: str
    template: str

    def describe(self) -> str:
        return f"bound in {self.scope} by {self.template}, between a read of the supplied name and its binding"


@dataclass(frozen=True)
class Use:
    """One way a template enters an assembly, with the bindings it gets there."""

    label: str
    resource: str
    hosts: tuple[tuple[str, str], ...]
    idents: tuple[tuple[str, str], ...]
    values_first: frozenset[str] = frozenset()
    """Value slots bound before any identifier, so while no supplied name is in place."""

    def property_of(self, slot: str) -> str | None:
        for name, prop in self.idents:
            if name == slot:
                return prop
        return None


@dataclass(frozen=True)
class Placement:
    """One place a property's value lands as an identifier."""

    prop: str
    use: str
    slot: str
    scope: str
    binds: bool


@dataclass(frozen=True)
class Occurrence:
    name: str
    index: int
    template: str


@dataclass
class Content:
    """Everything that ends up in one Python scope, across templates."""

    binds: list[Occurrence] = field(default_factory=list)
    reads: list[Occurrence] = field(default_factory=list)
    comprehension_names: list[Occurrence] = field(default_factory=list)
    bound_properties: set[str] = field(default_factory=set)
    children: list[ScopeId] = field(default_factory=list)

    def bound_names(self) -> set[str]:
        return {item.name for item in self.binds}


def _value_name(value: object) -> str | None:
    name = getattr(value, "name", None)
    return name if isinstance(name, str) else None


def _resource_source(value: object) -> tuple[str, tuple[str, ...]] | None:
    template = getattr(value, "template", value)
    source = getattr(template, "source", None)
    if not isinstance(source, str):
        return None
    return source, tuple(getattr(template, "keep_names", ()))


class Derivation:
    """Exclusion sets for every property a plan supplies as an identifier."""

    def __init__(self, plan: object) -> None:
        self.pieces: dict[str, Piece] = {}
        self.unreadable: list[str] = []
        for name, value in plan.resources.items():
            source = _resource_source(value)
            if source is None:
                self.unreadable.append(name)
                continue
            self.pieces[name] = read_template(name, *source)
        self.unresolved: list[str] = []
        self.uses: list[Use] = list(self._uses(plan))
        self._uses_of: dict[str, list[Use]] = {}
        self._into: dict[tuple[str, str], list[Use]] = {}
        for use in self.uses:
            self._uses_of.setdefault(use.resource, []).append(use)
            for host in use.hosts:
                self._into.setdefault(host, []).append(use)
        self._contents: dict[ScopeId, Content] = {}
        self._escaping: dict[ScopeId, dict[str, str]] = {}

    # -- the plan ----------------------------------------------------------

    def _uses(self, plan: object) -> Iterator[Use]:
        productions = plan.composable_productions
        builds: dict[str, set[str]] = {}
        for production in productions.values():
            builds.setdefault(production.root.build_name, set()).add(production.root.resource_name)
        sources: dict[str, tuple[str, tuple[object, ...]]] = {}
        for name, contribution in plan.contributions.items():
            if contribution.source_kind == "production":
                root = productions[contribution.source_name].root
                sources[name] = (root.resource_name, (*root.bindings, *contribution.bindings))
            else:
                sources[name] = (contribution.source_name, tuple(contribution.bindings))
            builds.setdefault(contribution.build_name, set()).add(sources[name][0])
        contributed = {productions[item.source_name].name for item in plan.contributions.values() if item.source_kind == "production"}
        for production in productions.values():
            if production.name not in contributed:
                bindings = production.root.bindings
                yield Use(f"root of {production.name}", production.root.resource_name, (), self._idents(bindings), self._values_first(bindings))
        for name, contribution in plan.contributions.items():
            resource, bindings = sources[name]
            if contribution.target is None or resource not in self.pieces:
                continue
            hole = contribution.target.name
            hosts: set[tuple[str, str]] = set()
            for target in contribution.target.paths:
                named = [segment.name for segment in target.path.segments if segment.name]
                for host in builds.get(named[-1], ()) if named else ():
                    if host in self.pieces and self.pieces[host].hole_region(hole) is not None:
                        hosts.add((host, hole))
            if not hosts:
                self.unresolved.append(f"{name}: no template under its target path has a hole named {hole}")
                continue
            yield Use(name, resource, tuple(sorted(hosts)), self._idents(bindings), self._values_first(bindings))

    @staticmethod
    def _idents(bindings: Iterable[object]) -> tuple[tuple[str, str], ...]:
        pairs: list[tuple[str, str]] = []
        for binding in bindings:
            prop = _value_name(binding.value)
            if binding.kind == "ident" and prop is not None:
                pairs.append((binding.name, prop))
        return tuple(pairs)

    @staticmethod
    def _values_first(bindings: Iterable[object]) -> frozenset[str]:
        found: set[str] = set()
        for binding in bindings:
            if binding.kind == "ident":
                break
            found.add(binding.name)
        return frozenset(found)

    # -- scopes ------------------------------------------------------------

    def region(self, scope: ScopeId) -> Region:
        return self.pieces[scope[0]].regions[scope[1]]

    def label(self, scope: ScopeId) -> str:
        parts: list[str] = []
        key: RegionKey | None = scope[1]
        while key:
            parts.append(self.pieces[scope[0]].regions[key].label)
            key = self.pieces[scope[0]].regions[key].parent
        return " > ".join([scope[0], *reversed(parts)]) if parts else f"{scope[0]} (module level)"

    def _landings(self, resource: str, key: RegionKey, index: int, seen: frozenset[str] = frozenset()) -> set[tuple[ScopeId, int]]:
        """Return the Python scopes a position ends up in, with its statement index there."""

        region = self.pieces[resource].regions[key]
        if not region.is_top:
            return {((resource, key), index)}
        uses = self._uses_of.get(resource, [])
        hosts = {host for use in uses for host in use.hosts}
        if not hosts or resource in seen:
            return {((resource, TOP), index)}
        found: set[tuple[ScopeId, int]] = set()
        for host, hole in hosts:
            found |= self._hole_landings(host, hole, seen | {resource})
        return found

    def _hole_landings(self, host: str, hole: str, seen: frozenset[str] = frozenset()) -> set[tuple[ScopeId, int]]:
        piece = self.pieces[host]
        key = piece.hole_region(hole)
        assert key is not None
        region = piece.regions[key]
        if region.param_hole == hole:
            return {((host, key), PARAMETERS)}
        index = next(item.index for item in region.holes if item.name == hole)
        return self._landings(host, key, index, seen)

    def parents(self, scope: ScopeId) -> set[ScopeId]:
        region = self.region(scope)
        if region.parent is None:
            return set()
        return {found for found, _ in self._landings(scope[0], region.parent, 0)}

    def is_module(self, scope: ScopeId) -> bool:
        return self.region(scope).is_top

    # -- what a scope holds ------------------------------------------------

    def content(self, scope: ScopeId) -> Content:
        if scope not in self._contents:
            content = Content()
            self._contents[scope] = content
            self._gather(content, scope[0], scope[1], None, None, frozenset())
        return self._contents[scope]

    def _gather(self, content: Content, resource: str, key: RegionKey, at: int | None, use: Use | None, seen: frozenset[str]) -> None:
        piece = self.pieces[resource]
        region = piece.regions[key]
        uses = [use] if use is not None else self._uses_of.get(resource, [])

        def place(index: int) -> int:
            return index if at is None else at

        for item in region.names:
            target = content.binds if item.binds else content.reads
            target.append(Occurrence(item.name, place(item.index), resource))
        for item in region.comprehension_names:
            content.comprehension_names.append(Occurrence(item.name, place(item.index), resource))
        for slot in region.slots:
            if slot.binds:
                content.bound_properties.update(prop for prop in (one.property_of(slot.slot) for one in uses) if prop)
        for child_key in region.children:
            child = piece.regions[child_key]
            content.children.append((resource, child_key))
            if child.param_hole is not None:
                for inserted in self._into.get((resource, child.param_hole), []):
                    for parameter in self.pieces[inserted.resource].parameters or ():
                        for name in parameter.default_names:
                            content.reads.append(Occurrence(name, place(child.index), inserted.resource))
        if region.param_hole is not None:
            for inserted in self._into.get((resource, region.param_hole), []):
                for parameter in self.pieces[inserted.resource].parameters or ():
                    if not parameter.is_slot:
                        content.binds.append(Occurrence(parameter.name, PARAMETERS, inserted.resource))
                    elif (prop := inserted.property_of(parameter.name)) is not None:
                        content.bound_properties.add(prop)
        for hole in region.holes:
            for inserted in self._into.get((resource, hole.name), []):
                if inserted.resource in seen or self.pieces[inserted.resource].is_parameters:
                    continue
                self._gather(content, inserted.resource, TOP, place(hole.index), inserted, seen | {resource})

    def escaping(self, scope: ScopeId) -> dict[str, str]:
        """Return the names code in a scope, or nested in it, reads from outside it."""

        if scope not in self._escaping:
            self._escaping[scope] = {}
            content = self.content(scope)
            own = {item.name: item.template for item in content.reads}
            nested: dict[str, str] = {}
            for child in content.children:
                nested.update(self.escaping(child))
            bound = content.bound_names()
            if self.region(scope).is_class:
                found = {name: template for name, template in own.items() if name not in bound} | nested
            else:
                found = {name: template for name, template in (own | nested).items() if name not in bound}
            self._escaping[scope] = found
        return self._escaping[scope]

    def _enclosing_function_names(self, scope: ScopeId) -> set[str]:
        names: set[str] = set()
        pending, seen = list(self.parents(scope)), set()
        while pending:
            current = pending.pop()
            if current in seen:
                continue
            seen.add(current)
            if not self.is_module(current) and not self.region(current).is_class:
                names |= self.content(current).bound_names()
            pending.extend(self.parents(current))
        return names

    # -- exclusion sets ----------------------------------------------------

    def properties(self) -> list[str]:
        return sorted({prop for use in self.uses for _, prop in use.idents})

    def placements(self, prop: str) -> list[Placement]:
        return sorted({placement for placement, _, _ in self._placements(prop)}, key=lambda item: (item.scope, item.use, item.slot))

    def _placements(self, prop: str) -> Iterator[tuple[Placement, ScopeId, int]]:
        for use in self.uses:
            slots = {slot for slot, bound in use.idents if bound == prop}
            if not slots:
                continue
            piece = self.pieces[use.resource]
            for parameter in piece.parameters or ():
                if parameter.is_slot and parameter.name in slots:
                    for host, hole in use.hosts:
                        for scope, index in self._hole_landings(host, hole):
                            yield Placement(prop, use.label, parameter.name, self.label(scope), True), scope, index
                for slot in parameter.default_slots:
                    if slot in slots:
                        for host, hole in use.hosts:
                            for scope, _ in self._hole_landings(host, hole):
                                for parent in self.parents(scope):
                                    yield Placement(prop, use.label, slot, self.label(parent), False), parent, self.region(scope).index
            for key, region in piece.regions.items():
                for slot in region.slots:
                    if slot.slot not in slots:
                        continue
                    for scope, index in self._use_landings(use, key, slot.index):
                        yield Placement(prop, use.label, slot.slot, self.label(scope), slot.binds), scope, index

    def _use_landings(self, use: Use, key: RegionKey, index: int) -> set[tuple[ScopeId, int]]:
        if not self.pieces[use.resource].regions[key].is_top:
            return {((use.resource, key), index)}
        if not use.hosts:
            return {((use.resource, TOP), index)}
        found: set[tuple[ScopeId, int]] = set()
        for host, hole in use.hosts:
            found |= self._hole_landings(host, hole)
        return found

    def exclusions(self, prop: str) -> dict[str, set[Reason]]:
        """Return each name a value of ``prop`` must differ from, with the reasons."""

        found: dict[str, set[Reason]] = {}

        def add(name: str, reason: Reason) -> None:
            found.setdefault(name, set()).add(reason)

        for placement, scope, index in self._placements(prop):
            if placement.binds:
                self._binding_exclusions(scope, index, add)
            else:
                self._lookup_exclusions(prop, scope, add)
        for use in self.uses:
            slots = frozenset(slot for slot, bound in use.idents if bound == prop)
            piece = self.pieces[use.resource]
            if slots and piece.loads_slot(slots):
                for name in piece.value_slots - use.values_first:
                    add(name, ValueSlot(use.resource))
            if slots:
                for host in self._host_chain(use):
                    for name in self.pieces[host].value_slots:
                        add(name, HostValueSlot(host))
                    for name in self.identifier_slots(host):
                        add(name, IdentifierSlot(host))
                for name in self.slots_filled_after(use, slots):
                    add(name, IdentifierSlot(use.resource))
        return found

    def identifier_slots(self, resource: str) -> set[str]:
        """Return every slot of a template that receives an identifier."""

        return {slot for use in self._uses_of.get(resource, []) for slot, _ in use.idents}

    @staticmethod
    def slots_filled_after(use: Use, slots: Iterable[str]) -> set[str]:
        """Return the use's own identifier slots that are filled after the first of ``slots``."""

        order = [slot for slot, _ in use.idents]
        first = min((order.index(slot) for slot in slots), default=len(order))
        return set(order[first + 1 :]) - set(slots)

    def _host_chain(self, use: Use) -> set[str]:
        """Return every template the use is inserted into, directly or through another."""

        found: set[str] = set()
        pending = [host for host, _ in use.hosts]
        while pending:
            host = pending.pop()
            if host in found:
                continue
            found.add(host)
            pending.extend(above for one in self._uses_of.get(host, []) for above, _ in one.hosts)
        return found

    def _binding_exclusions(self, scope: ScopeId, index: int, add: Callable[[str, Reason], None]) -> None:
        content = self.content(scope)
        label = self.label(scope)
        for item in content.binds:
            add(item.name, BoundInScope(label, item.template))
        for item in content.comprehension_names:
            add(item.name, RenamedAtHole(label, item.template))
        bound = content.bound_names()
        if self.region(scope).is_class:
            hidden = self._enclosing_function_names(scope)
            for item in content.reads:
                if item.name not in bound and (item.name in hidden or item.index >= index):
                    add(item.name, ReadInScope(label, item.template))
        else:
            reads = {item.name: item.template for item in content.reads}
            for child in content.children:
                reads.update(self.escaping(child))
            for name, template in reads.items():
                if name not in bound:
                    add(name, ReadInScope(label, template))

    def _lookup_exclusions(self, prop: str, scope: ScopeId, add: Callable[[str, Reason], None]) -> None:
        """Add template names that would capture a read of the supplied name."""

        pending, seen, first = [scope], set(), True
        while pending:
            current = pending.pop()
            if current in seen:
                continue
            seen.add(current)
            content = self.content(current)
            skipped = self.region(current).is_class and not first
            first = False
            if not skipped:
                if prop in content.bound_properties:
                    continue
                for item in content.binds:
                    add(item.name, BoundOnLookupPath(self.label(current), item.template))
            pending.extend(self.parents(current))


def derive(plan: object) -> Derivation:
    """Read a compiled assembly plan."""

    return Derivation(plan)

