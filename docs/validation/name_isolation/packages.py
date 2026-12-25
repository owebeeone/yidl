"""Adapters that ask a YIDL package for its generated module without running it."""

from __future__ import annotations

import ast
import builtins
import importlib
import keyword
import re
from abc import ABC, abstractmethod
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path


class Refused(Exception):
    """The package rejected the declaration before generating anything."""


@dataclass(frozen=True)
class FieldDeclaration:
    """One field of the class a package is asked to generate."""

    name: str
    kind: str


def _marker(make: Callable[..., object]) -> object:
    for options in ({"default": 1}, {"default_factory": int}, {}):
        try:
            return make(**options)
        except Exception:  # noqa: BLE001 - each marker accepts a different subset
            continue
    raise ValueError(f"no simple declaration works for {make}")


def _template_identifiers(root: Path) -> set[str]:
    names: set[str] = set()
    for path in sorted(root.rglob("*.yidl")):
        text = path.read_text(encoding="utf-8")
        bodies = re.findall(r"\$\[(.*?)\]\$", text, flags=re.S) + re.findall(r"`([^`]*)`", text)
        for body in bodies:
            names.update(re.findall(r"[A-Za-z_][A-Za-z0-9_]*", body))
    return names


def _usable(names: set[str]) -> frozenset[str]:
    return frozenset(
        name
        for name in names
        if not keyword.iskeyword(name)
        and "__astichi_" not in name
        and not name.startswith(("astichi_", "__", "zq_"))
    )


class Package(ABC):
    """A YIDL package that generates one class from field declarations."""

    @property
    @abstractmethod
    def kinds(self) -> tuple[str, ...]:
        """Return the field kinds to try."""

    @property
    @abstractmethod
    def option_sets(self) -> tuple[Mapping[str, bool], ...]:
        """Return the decorator option sets to try."""

    @property
    @abstractmethod
    def neutral_kind(self) -> str:
        """Return the kind used for the companion field."""

    @abstractmethod
    def candidate_names(self) -> frozenset[str]:
        """Return the names worth trying: template identifiers and builtins."""

    @abstractmethod
    def generate(self, fields: tuple[FieldDeclaration, ...], options: Mapping[str, bool]) -> ast.Module:
        """Return the generated module, or raise ``Refused``."""

    def _declaration(self, fields: tuple[FieldDeclaration, ...], markers: object) -> type:
        body: dict[str, object] = {"__annotations__": {item.name: int for item in fields}}
        for item in fields:
            body[item.name] = _marker(getattr(markers, item.kind))
        return type("Model", (), body)

    def _candidates(self, package_file: str) -> frozenset[str]:
        names = _template_identifiers(Path(package_file).parent / "yidl")
        names.update(name for name in dir(builtins))
        return _usable(names)


class UndoablePackage(Package):
    """``yidl_undoable``, through its harvester and composable builder."""

    def __init__(self) -> None:
        import yidl_undoable

        # The package exports a function called ``undoable`` over the module's name.
        undoable = importlib.import_module("yidl_undoable.undoable")
        self._package = yidl_undoable
        self._harvest = undoable.harvest_undoable_definition
        self._build = undoable.build_composable
        self._refusal = yidl_undoable.UndoableDefinitionError

    @property
    def kinds(self) -> tuple[str, ...]:
        return ("managed", "field", "const", "lazy", "binding", "initvar", "classvar", "transient", "local_store")

    @property
    def option_sets(self) -> tuple[Mapping[str, bool], ...]:
        return ({"eq": False, "order": False}, {"eq": True, "order": True})

    @property
    def neutral_kind(self) -> str:
        return "managed"

    def candidate_names(self) -> frozenset[str]:
        return self._candidates(self._package.__file__)

    def generate(self, fields: tuple[FieldDeclaration, ...], options: Mapping[str, bool]) -> ast.Module:
        declaration = self._declaration(fields, self._package)
        try:
            schema = self._harvest(declaration, **options)
        except self._refusal as error:
            raise Refused(str(error)) from error
        return self._build(schema, generation_module=None).to_executable_ast()


class LifecyclePackage(Package):
    """``yidl_lifecycle``, through its harvester and module generator."""

    def __init__(self) -> None:
        import yidl_lifecycle

        lifecycle = importlib.import_module("yidl_lifecycle.lifecycle")
        self._package = yidl_lifecycle
        self._markers = lifecycle
        self._harvest = lifecycle.harvest_lifecycle_definition
        self._generate = lifecycle._generate_lifecycle_ast
        self._refusal = lifecycle.LifecycleDefinitionError

    @property
    def kinds(self) -> tuple[str, ...]:
        return ("managed", "field", "const", "lazy", "owned", "binding", "initvar", "classvar", "transient", "local_store")

    @property
    def option_sets(self) -> tuple[Mapping[str, bool], ...]:
        return ({},)

    @property
    def neutral_kind(self) -> str:
        return "managed"

    def candidate_names(self) -> frozenset[str]:
        return self._candidates(self._package.__file__)

    def generate(self, fields: tuple[FieldDeclaration, ...], options: Mapping[str, bool]) -> ast.Module:
        declaration = self._declaration(fields, self._markers)
        try:
            harvested = self._harvest(declaration)
        except self._refusal as error:
            raise Refused(str(error)) from error
        return self._generate(harvested)


PACKAGES: Mapping[str, Callable[[], Package]] = {
    "undoable": UndoablePackage,
    "lifecycle": LifecyclePackage,
}
