"""Record which contributions YIDL applies while it assembles one class.

This wraps three functions of YIDL's assembly runtime while a class is being
generated, and restores them afterwards. YIDL itself is not changed.
"""

from __future__ import annotations

import importlib
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from unittest import mock


@dataclass(frozen=True)
class Applied:
    """One use of a contribution, with the identifiers it was given by slot."""

    label: str
    identifiers: dict[str, str] = field(default_factory=dict)


@contextmanager
def recorded() -> Iterator[list[Applied]]:
    """Yield a list that fills with every contribution applied inside the block."""

    runtime = importlib.import_module("yidl.generation.assembly_runtime")
    found: list[Applied] = []
    open_uses: list[Applied] = []

    @contextmanager
    def using(label: str) -> Iterator[None]:
        use = Applied(label)
        found.append(use)
        open_uses.append(use)
        try:
            yield
        finally:
            open_uses.pop()

    run, apply, bind = runtime._run_production, runtime._apply_contribution, runtime._binding_requests

    def run_production(concept: object, production: object, *rest: object, **named: object) -> object:
        with using(f"root of {production.name}"):  # type: ignore[attr-defined]
            return run(concept, production, *rest, **named)

    def apply_contribution(concept: object, contribution: object, *rest: object, **named: object) -> object:
        with using(contribution.name):  # type: ignore[attr-defined]
            return apply(concept, contribution, *rest, **named)

    def binding_requests(bindings: tuple[object, ...], stack: object, **named: object) -> object:
        for binding in bindings:
            if binding.kind == "ident":  # type: ignore[attr-defined]
                value = runtime.evaluate_identifier(binding.value, stack)  # type: ignore[attr-defined]
                open_uses[-1].identifiers[binding.name] = value  # type: ignore[attr-defined]
        return bind(bindings, stack, **named)

    with (
        mock.patch.object(runtime, "_run_production", run_production),
        mock.patch.object(runtime, "_apply_contribution", apply_contribution),
        mock.patch.object(runtime, "_binding_requests", binding_requests),
    ):
        yield found
