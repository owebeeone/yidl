"""Record observable behaviour on real Lifecycle objects, without expected answers."""

from __future__ import annotations

import inspect
import os
from typing import Callable

from generate import HERE
from open_fragments import quote
from yidl.concept_parser import compile_yidl_files
from yidl.lean import emit_lean

os.environ["YIDL_LIFECYCLE_CACHE"] = "off"
from yidl_lifecycle.bindings import BindingBase
from yidl_lifecycle.lifecycle import (
    binding,
    classvar,
    const,
    field,
    initvar,
    lazy,
    lifecycle,
    local_store,
    managed,
    owned,
    transient,
)
from yidl_lifecycle.transaction_yidl import DEFAULT_TRANSACTION, TransactionManager


def rejects(action: Callable[[], object], error: type[Exception]) -> int:
    try:
        action()
    except error:
        return 1
    return 0


def observations() -> dict[str, list[int]]:
    calls: list[int] = []
    seeds: list[int] = []
    delayed: list[int] = []

    def seed() -> int:
        seeds.append(1)
        return 5

    def create() -> int:
        calls.append(1)
        return 13

    def late() -> int:
        delayed.append(1)
        return 12

    @lifecycle
    class Required:
        entry: int = field()
        private: int = field(init=False, default_factory=lambda entry: entry + 1)

    @lifecycle
    class Example:
        plain: int = field(default=1)
        generated: int = field(default_factory=create)
        hidden: int = field(init=False, default=4)
        constant: int = const(default=2)
        cached: int = lazy(default_factory=late)
        value: int = managed(default=1)
        scratch: int = transient(default=4)
        resource: BindingBase | None = owned(default=None)
        link: BindingBase | None = binding(default=None)
        local: int = local_store(default=7)
        source: int = initvar(init=False, default_factory=seed)
        shared: int = classvar(default=10)
        derived: int = field(default_factory=lambda source, shared: source + shared)
        twice: int = field(default_factory=lambda source: 2 * source)

    manager = TransactionManager()
    proposal = BindingBase()
    obj = Example(transaction_manager=manager)
    signature = inspect.signature(Example).parameters
    trace = dict(
        field=[
            obj.plain,
            obj.generated,
            obj.hidden,
            len(calls),
            int("hidden" in signature),
        ],
        const=[
            obj.constant,
            rejects(lambda: setattr(obj, "constant", 3), AttributeError),
        ],
        lazy=[
            len(delayed),
            obj.cached,
            obj.cached,
            len(delayed),
            rejects(lambda: setattr(obj, "cached", 42), AttributeError),
        ],
        managed=[rejects(lambda: setattr(obj, "value", 2), RuntimeError)],
        transient=[obj.scratch],
        owned=[rejects(lambda: setattr(obj, "resource", proposal), RuntimeError)],
        binding=[int(obj.link is None)],
        local_store=[int("local" in signature), obj.local],
        initvar=[
            int("source" in signature),
            len(seeds),
            obj.derived,
            obj.twice,
            rejects(lambda: Example(source=9), TypeError),
        ],
        classvar=[int("shared" in signature), Example.shared, obj.shared, obj.derived],
    )
    manager.begin(DEFAULT_TRANSACTION)
    obj.plain = 20
    obj.local = 9
    obj.link = proposal
    obj.resource = proposal
    obj.scratch = 8
    obj.value = 2
    trace["managed"].extend([obj.current.value, obj.value])
    trace["const"].append(rejects(lambda: setattr(obj, "constant", 3), AttributeError))
    trace["transient"].append(obj.scratch)
    manager.rollback(DEFAULT_TRANSACTION)
    trace["managed"].append(obj.value)
    trace["field"].append(obj.plain)
    trace["const"].append(obj.constant)
    trace["binding"].append(int(obj.link is proposal))
    trace["owned"].append(int(obj.resource is None))
    trace["transient"].append(obj.scratch)
    trace["local_store"].append(obj.local)
    with manager.begin(DEFAULT_TRANSACTION):
        obj.value = 3
        obj.scratch = 6
        obj.resource = proposal
    trace["managed"].append(obj.current.value)
    trace["owned"].extend(
        [int(obj.current.resource is proposal), int(proposal.is_accepted)]
    )
    trace["transient"].append(obj.scratch)
    other = Example(generated=99)
    trace["field"].extend([other.generated, len(calls)])
    trace["local_store"].append(other.local)
    case = Required(6)
    trace["field"].extend([rejects(Required, TypeError), case.entry, case.private])
    return trace


if __name__ == "__main__":
    rows = ",\n  ".join(
        f"({quote(key)}, {values})" for key, values in observations().items()
    )
    prelude = (
        "import Std\n\ndef observed : List (String × List Nat) := [\n  " + rows + "]\n"
    )
    (HERE / "Observations.lean").write_text(prelude)
    path = HERE / "FieldPolicies.yidl"
    concept = compile_yidl_files({path.name: path.read_text()}, path.name).concepts[
        "FieldPolicies"
    ]
    (HERE / "FieldPolicies.lean").write_text(emit_lean(concept, prelude=prelude))
