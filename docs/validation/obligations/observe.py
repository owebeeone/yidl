"""Optional differential check with actual YIDL assembly and Lifecycle shared state."""

from __future__ import annotations

import os
from types import ModuleType
from typing import Any

from challenge import wrong_group
from generate import HERE
from production import parse
from yidl.generation.data_def_sys import emit_concept_runtime_source

os.environ["YIDL_LIFECYCLE_CACHE"] = "off"
from yidl_lifecycle.lifecycle import lifecycle, managed
from yidl_lifecycle.transaction_yidl import DEFAULT_TRANSACTION, TransactionManager


@lifecycle
class Example:
    count: int = managed(default=0)
    audit: int = managed("audit", default=0)


def assemble(source: str, state: Any, policy: str, *, wrong_row: bool = False) -> Any:
    concept = parse(source)
    module = ModuleType("generated")
    runtime = emit_concept_runtime_source(
        concept.plan.build_data_definition(),
        resources=concept.resources,
        assembly_plan=concept,
    )
    exec(runtime, module.__dict__)
    builder = module.new_builder()
    for order, (name, key) in enumerate(
        (("count", DEFAULT_TRANSACTION), ("audit", "audit"))
    ):
        row = dict(
            field_id=name,
            field_name=name,
            field_owner="Entry",
            field_order=order,
            tx_key_key=key,
            compare=policy,
        )
        builder.add(
            module.FieldsCollection,
            module.LifecycleFieldSpec(**row, field_kind="managed"),
        )
        builder.add(
            module.IndexedTransactionalFieldsCollection,
            module.IndexedTransactionalField(
                **row,
                tx_index=0 if wrong_row else state.__yidl_tx_index_to_key__.index(key),
                current_slot_name=f"_y_{name}_current",
                working_slot_name=f"_y_{name}_working",
            ),
        )
    piece = module.build_ManagedClass(builder.freeze())
    namespace = {"VOID": Example.audit.fget.__globals__["VOID"]}
    exec(compile(piece.to_executable_ast(), "Managed.yidl", "exec"), namespace)
    view = namespace["Entry"]()
    view._y_state = state
    return view


def observe(source: str, policy: str, *, faulty: bool, wrong_row: bool = False) -> None:
    manager = TransactionManager(tx_keys=("audit",))
    obj = Example(transaction_manager=manager)
    view = assemble(source, obj._y_state, policy, wrong_row=wrong_row)
    with manager.begin(DEFAULT_TRANSACTION):
        for value in (0, 7):
            try:
                view.audit = value
            except RuntimeError:
                assert not faulty
            else:
                assert faulty
            assert obj.current.audit == 0
            assert obj.audit == (value if faulty else 0)
    if not faulty:
        with manager.begin("audit"):
            view.audit = 7
            assert obj.current.audit == 0 and obj.audit == 7
        assert obj.current.audit == 7


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run without optimisation to keep assertions enabled")
    source = (HERE / "Managed.yidl").read_text()
    for policy in ("equality", "identity"):
        observe(source, policy, faulty=False)
        observe(wrong_group(source), policy, faulty=True)
        observe(source, policy, faulty=True, wrong_row=True)
        print(
            f"{policy}: guard passed, wrong port and wrong input row each reproduced the bypass"
        )
