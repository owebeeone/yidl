"""Adapters that ask a YIDL package for its generated module without running it."""

from __future__ import annotations

import ast
import builtins
import dataclasses
import importlib
import inspect
import keyword
import re
from abc import ABC, abstractmethod
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

from constructor_model import Refusals, read_refusals


class Refused(Exception):
    """The package rejected the declaration before generating anything."""


@dataclass(frozen=True)
class FieldDeclaration:
    """One field of the class a package is asked to generate."""

    name: str
    kind: str


@dataclass(frozen=True)
class Shape:
    """A class the two-field sweep never declares, with one field named as asked."""

    label: str
    declare: Callable[[str], type]


def _reads(parameter: str) -> Callable[..., object]:
    """Return a function whose only parameter has the given name."""

    namespace: dict[str, object] = {}
    exec(f"def read({parameter}):\n    return {parameter}", namespace)  # noqa: S102 - the name is the test input
    return namespace["read"]  # type: ignore[return-value]


def _marker(make: Callable[..., object]) -> object:
    for options in ({"default": 1}, {"default_factory": int}, {}):
        try:
            return make(**options)
        except Exception:  # noqa: BLE001 - each marker accepts a different subset
            continue
    raise ValueError(f"no simple declaration works for {make}")


COMPANION = "zq_companion"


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

    @property
    @abstractmethod
    def class_property(self) -> str:
        """Return the plan property that carries the declared class's name."""

    @abstractmethod
    def generate(
        self, fields: tuple[FieldDeclaration, ...], options: Mapping[str, bool], class_name: str = "Model"
    ) -> ast.Module:
        """Return the generated module, or raise ``Refused``."""

    def shapes(self) -> tuple[Shape, ...]:
        """Return further class shapes, each reaching templates the sweep does not."""

        return ()

    def generate_shape(self, shape: Shape, name: str) -> ast.Module:
        """Return the module generated for one further shape."""

        raise NotImplementedError

    @abstractmethod
    def plan(self) -> object:
        """Return the compiled assembly plan the package generates from."""

    @abstractmethod
    def field_facts(self, fields: tuple[FieldDeclaration, ...]) -> tuple[Mapping[str, object], ...]:
        """Return what the package hands its templates for each field, keyed by storage name."""

    def _declaration(self, fields: tuple[FieldDeclaration, ...], markers: object, class_name: str = "Model") -> type:
        body: dict[str, object] = {"__annotations__": {item.name: int for item in fields}}
        for item in fields:
            body[item.name] = _marker(getattr(markers, item.kind))
        return type(class_name, (), body)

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
        self._harvester = importlib.import_module("yidl_undoable.undoable_harvester")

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

    @property
    def class_property(self) -> str:
        return "ClassName"

    def generate(
        self, fields: tuple[FieldDeclaration, ...], options: Mapping[str, bool], class_name: str = "Model"
    ) -> ast.Module:
        declaration = self._declaration(fields, self._package, class_name)
        try:
            schema = self._harvest(declaration, **options)
        except self._refusal as error:
            raise Refused(str(error)) from error
        return self._build(schema, generation_module=None).to_executable_ast()

    def plan(self) -> object:
        # The module ``build_composable`` uses when it is given none.
        return importlib.import_module("yidl_undoable._generated_specialized_base").ASSEMBLY_CONCEPT

    def field_facts(self, fields: tuple[FieldDeclaration, ...]) -> tuple[Mapping[str, object], ...]:
        try:
            schema = self._harvest(self._declaration(fields, self._package), **self.option_sets[0])
        except self._refusal as error:
            raise Refused(str(error)) from error
        return tuple(schema.fields)

    def field_refusals(self) -> Refusals:
        """Return the rule the harvester applies to field names, read from its source."""

        return read_refusals(inspect.getsource(self._harvester), vars(self._harvester))

    def generate_unrefused(
        self, fields: tuple[FieldDeclaration, ...], options: Mapping[str, bool], renaming: Mapping[str, str]
    ) -> ast.Module:
        """Generate with names the harvester may refuse, by putting them in after it has run."""

        def rename(value: object) -> object:
            if isinstance(value, str):
                for placeholder, name in renaming.items():
                    value = value.replace(placeholder, name)
            return value

        schema = self._harvest(self._declaration(fields, self._package), **options)
        facts = tuple({key: rename(value) for key, value in fact.items()} for fact in schema.fields)
        return self._build(dataclasses.replace(schema, fields=facts), generation_module=None).to_executable_ast()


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

    @property
    def class_property(self) -> str:
        return "ClassName"

    def generate(
        self, fields: tuple[FieldDeclaration, ...], options: Mapping[str, bool], class_name: str = "Model"
    ) -> ast.Module:
        declaration = self._declaration(fields, self._markers, class_name)
        try:
            harvested = self._harvest(declaration)
        except self._refusal as error:
            raise Refused(str(error)) from error
        return self._generate(harvested)

    def plan(self) -> object:
        return self._markers._generated_lifecycle_base_module().ASSEMBLY_CONCEPT

    def field_facts(self, fields: tuple[FieldDeclaration, ...]) -> tuple[Mapping[str, object], ...]:
        return tuple(self._harvest(self._declaration(fields, self._markers)).field_facts)

    def shapes(self) -> tuple[Shape, ...]:
        markers = self._markers

        def model(annotations: Mapping[str, object], values: Mapping[str, object]) -> type:
            return type("Model", (), {"__annotations__": dict(annotations), **values})

        def optional_thaw(name: str) -> type:
            subject = markers.managed(default=None, thaw=lambda value: value, freeze=lambda value: value)
            return model({name: int | None, COMPANION: int}, {name: subject, COMPANION: markers.managed(default=1)})

        def retained_initvar(name: str) -> type:
            reader = markers.transient(default=1, working_default_factory=_reads(name))
            return model({name: int, COMPANION: int}, {name: markers.initvar(), COMPANION: reader})

        def local_initvar(name: str) -> type:
            subject = markers.initvar(default=1, init=False)
            return model({name: int, COMPANION: int}, {name: subject, COMPANION: markers.managed(default=1)})

        return (
            Shape("a managed field that may be None, with thaw", optional_thaw),
            Shape("an initvar read by a transient field's working factory", retained_initvar),
            Shape("an initvar with a default and no constructor parameter", local_initvar),
        )

    def generate_shape(self, shape: Shape, name: str) -> ast.Module:
        try:
            harvested = self._harvest(shape.declare(name))
        except self._refusal as error:
            raise Refused(str(error)) from error
        return self._generate(harvested)


PACKAGES: Mapping[str, Callable[[], Package]] = {
    "undoable": UndoablePackage,
    "lifecycle": LifecyclePackage,
}
