"""Adapters that ask a YIDL package for its generated module without running it."""

from __future__ import annotations

import ast
import builtins
import dataclasses
import importlib
import inspect
import keyword
import re
import warnings
from abc import ABC, abstractmethod
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from unittest import mock

from constructor_model import Refusals, SuppliedNames, read_refusals
from templates import ARG_SUFFIX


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


def _reads(*parameters: str) -> Callable[..., object]:
    """Return a function whose parameters have the given names."""

    namespace: dict[str, object] = {}
    exec(f"def read({', '.join(parameters)}):\n    return 0", namespace)  # noqa: S102 - the names are the test input
    return namespace["read"]  # type: ignore[return-value]


@dataclass(frozen=True)
class ConstructorField:
    """One field of a class whose constructor is examined."""

    kind: str
    options: Mapping[str, object] = dataclasses.field(default_factory=dict)
    factory_reads: tuple[int | str, ...] | None = None
    """Parameters of its default factory: another field by position, or a name. None for no factory."""
    is_mapping: bool = False


@dataclass(frozen=True)
class ConstructorShape:
    """A class whose constructor is examined, and which of its fields' names to vary."""

    label: str
    fields: tuple[ConstructorField, ...]
    tested: tuple[int, ...]
    options: Mapping[str, bool] = dataclasses.field(default_factory=dict)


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
            found = re.findall(r"[A-Za-z_][A-Za-z0-9_]*", body)
            names.update(name.removesuffix(ARG_SUFFIX) for name in found)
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

    @abstractmethod
    def field_refusals(self) -> Refusals:
        """Return the rule the package applies to field names, read from its source."""

    @property
    @abstractmethod
    def supplied_names(self) -> SuppliedNames:
        """Return which plan properties carry a field's name, and how the built names end."""

    @abstractmethod
    def constructor_shapes(self) -> tuple[ConstructorShape, ...]:
        """Return classes that between them use every template of the constructor."""

    @abstractmethod
    def generate_constructor(self, shape: ConstructorShape, names: tuple[str, ...]) -> ast.Module:
        """Generate a class with these field names, including ones the package refuses."""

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
        return read_refusals(inspect.getsource(self._harvester), vars(self._harvester))

    @property
    def supplied_names(self) -> SuppliedNames:
        return SuppliedNames(frozenset({"FieldName"}), {})

    def constructor_shapes(self) -> tuple[ConstructorShape, ...]:
        found: list[ConstructorShape] = []
        neutral = ConstructorField(self.neutral_kind)
        every = tuple(ConstructorField(kind) for kind in self.kinds)
        for options in self.option_sets:
            chosen = "+".join(name for name, value in options.items() if value) or "no options"
            for index, kind in enumerate(self.kinds):
                one = ConstructorField(kind)
                found.append(ConstructorShape(f"{kind} then {neutral.kind}, {chosen}", (one, neutral), (0,), options))
                found.append(ConstructorShape(f"{neutral.kind} then {kind}, {chosen}", (neutral, one), (1,), options))
                found.append(ConstructorShape(f"every kind, testing {kind}, {chosen}", every, (index,), options))
            pair = (neutral, ConstructorField("const"))
            found.append(ConstructorShape(f"both of {neutral.kind} and const, {chosen}", pair, (0, 1), options))
        return tuple(found)

    def generate_constructor(self, shape: ConstructorShape, names: tuple[str, ...]) -> ast.Module:
        placeholders = tuple(f"zq_{index}_name" for index in range(len(names)))
        fields = tuple(FieldDeclaration(name, item.kind) for name, item in zip(placeholders, shape.fields, strict=True))
        return self.generate_unrefused(fields, shape.options, dict(zip(placeholders, names, strict=True)))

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
        self._harvester = importlib.import_module("yidl_lifecycle.lifecycle_harvester")
        self._marker_rules = importlib.import_module("yidl_lifecycle.lifecycle_markers")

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
        try:
            harvested = self._harvest(self._declaration(fields, self._markers))
        except self._refusal as error:
            raise Refused(str(error)) from error
        return tuple(harvested.field_facts)

    def field_refusals(self) -> Refusals:
        # What it refuses because of the class's name, or only for some fields, is left out.
        found = Refusals()
        for module in (self._harvester, self._marker_rules):
            found |= read_refusals(
                inspect.getsource(module),
                vars(module),
                ("field name collides", "generated lifecycle helper", "field name uses a reserved"),
            )
        return found

    @property
    def supplied_names(self) -> SuppliedNames:
        return SuppliedNames(
            frozenset({"FieldName", "EvalFieldName", "ProviderName"}),
            {
                "DefaultValueParamName": "_default",
                "EvalDefaultFactoryParamName": "_default_factory",
                "StateClassName": "_State",
                "TxKeysParamName": "_tx_keys",
            },
        )

    def constructor_shapes(self) -> tuple[ConstructorShape, ...]:
        neutral = ConstructorField("managed", {"default": 1})
        settings: dict[str, tuple[Mapping[str, object], tuple[int | str, ...] | None]] = {
            "required": ({}, None),
            "with a default": ({"default": 1}, None),
            "with a default, not a parameter": ({"default": 1, "init": False}, None),
            "with a factory": ({}, ()),
            "with a factory, not a parameter": ({"init": False}, ()),
        }
        stored = ("managed", "field", "const", "static", "owned", "binding", "initvar", "transient")
        variants: dict[str, ConstructorField] = {
            "classvar": ConstructorField("classvar", {"default": 1}),
            "local_store": ConstructorField("local_store"),
            "local_store with a default": ConstructorField("local_store", {"default": 1}),
        }
        for kind in stored:
            for label, (options, reads) in settings.items():
                variants[f"{kind} {label}"] = ConstructorField(kind, options, reads)
                if kind in ("owned", "binding"):
                    variants[f"mapping {kind} {label}"] = ConstructorField(kind, options, reads, is_mapping=True)
        # A required parameter cannot follow one with a default, so the companion comes second.
        found = [ConstructorShape(f"{label}, then managed", (one, neutral), (0,)) for label, one in variants.items()]
        # The companion's own assembler-numbered local, and a second user of the same template.
        binding = ConstructorField("binding", {"default": 1})
        found += [
            ConstructorShape(f"{label}, then two bindings", (one, binding, binding), (0,))
            for label, one in variants.items()
        ]
        # The tested field's name is read again by another field's factory.
        for kind in stored:
            for label in ("with a factory", "with a factory, not a parameter"):
                options, _ = settings[label]
                reader = ConstructorField(kind, {**options, "allow_self_factory": True}, (0, "self", "cls"))
                for source, one in variants.items():
                    if source.startswith("initvar"):
                        shape = f"{source}, then read by {kind} {label}"
                        found.append(ConstructorShape(shape, (one, reader), (0,)))
                stored_source = variants["field with a default"]
                found.append(ConstructorShape(f"field read by {kind} {label}", (stored_source, reader), (0,)))
        kept = ConstructorField("transient", {"default": 1, "working_default_factory": (0,)})
        found.append(ConstructorShape("initvar kept for a working factory", (variants["initvar required"], kept), (0,)))
        return tuple(shape for shape in found if self._accepts(shape))

    def _accepts(self, shape: ConstructorShape) -> bool:
        """Drop combinations the package itself does not allow, such as a static factory reading an initvar."""

        try:
            self.generate_constructor(shape, tuple(f"zq_{index}_name" for index in range(len(shape.fields))))
        except Exception:  # noqa: BLE001 - refused at harvest or by an assembly diagnostic
            return False
        return True

    def generate_constructor(self, shape: ConstructorShape, names: tuple[str, ...]) -> ast.Module:
        def factory(reads: tuple[int | str, ...]) -> Callable[..., object]:
            return _reads(*dict.fromkeys(names[item] if isinstance(item, int) else item for item in reads))

        annotations: dict[str, object] = {}
        values: dict[str, object] = {}
        for name, item in zip(names, shape.fields, strict=True):
            options = dict(item.options)
            if item.factory_reads is not None:
                options["default_factory"] = factory(item.factory_reads)
            if isinstance(working := options.get("working_default_factory"), tuple):
                options["working_default_factory"] = factory(working)
            annotations[name] = dict[str, int] if item.is_mapping else int
            values[name] = getattr(self._marker_rules, item.kind)(**options)
        subject = type("Model", (), {"__annotations__": annotations, **values})

        def allow(*_: object, **__: object) -> None:
            return None

        with (
            mock.patch.object(self._harvester, "_reject_generated_name_collisions", allow),
            mock.patch.object(self._harvester, "_reject_reserved_class_body_names", allow),
            mock.patch.object(self._marker_rules, "_validate_name", allow),
            warnings.catch_warnings(),
        ):
            warnings.simplefilter("ignore")
            return self._generate(self._harvest(subject))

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
