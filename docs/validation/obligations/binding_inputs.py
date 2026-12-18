"""Check the input projection used by the binding proofs against a restricted AST schema.

This is a trusted structural check on the builders. The Lean table lemmas separately
establish what first-seen indexing guarantees, for lists of any length.
"""

from __future__ import annotations

import ast
from textwrap import indent


def key_row(*, initial: bool) -> str:
    helpers = {}
    for action in (
        "commit_order_key",
        "requires_validation",
        "validate_commit",
        "before_commit",
        "after_commit",
        "after_rollback",
        "prepare_commit_fields",
        "apply_prepared_commit_fields",
        "rollback_fields",
    ):
        index = "0" if initial else "{seen[tx_key]}"
        suffix = "_fields" if action.endswith("_fields") else ""
        stem = action.removesuffix("_fields")
        label = f"_{stem}_tx_{index}{suffix}"
        helpers[action + "_function_name"] = ("" if initial else "f") + repr(label)
    key = "DEFAULT_TRANSACTION" if initial else "tx_key"
    value = "0" if initial else "seen[tx_key]"
    order = "0" if initial else "field.field_order"
    return write(
        "TxKey",
        dict(
            tx_owner="lifecycle_class.class_id",
            tx_key_key=key,
            tx_index=value,
            tx_key_order=order,
            **helpers,
        ),
    )


def write(record: str, params: dict[str, str]) -> str:
    bindings = ", ".join(f"{k}={v}" for k, v in params.items())
    return (
        f"ctx.write({record}sCollection, {record}({bindings}), policy=RejectDuplicate)"
    )


def projection(record: str, extra: str, index: str = "tx_index") -> str:
    args = {
        k: "field." + k for k in "field_id field_owner field_name field_order".split()
    }
    args.update({k: "field." + k for k in extra.split()})
    args["tx_key_key"] = "tx_key"
    if record.startswith("Indexed"):
        args.update(
            tx_index=index,
            current_slot_name="field.current_slot_name",
            working_slot_name="field.working_slot_name",
        )
        if record == "IndexedTransientField":
            args.update(
                has_working_default_factory="field.has_working_default_factory",
                working_default_factory_param_name="field.working_default_factory_param_name",
            )
        else:
            args["staged_slot_name"] = "field.staged_slot_name"
        if record == "IndexedTransactionalField":
            args.update(
                {
                    k: "field." + k
                    for k in "has_freeze freeze_param_name has_thaw thaw_param_name has_optional_none".split()
                }
            )
    return write(record, args)


def schema(resource: str) -> str:
    start = "from yidl_lifecycle.transaction_yidl import DEFAULT_TRANSACTION\n"
    normalize = """tx_key = field.tx_key_key
if tx_key is None:
    tx_key = DEFAULT_TRANSACTION"""
    table = "tx_keys = {(tx_key.tx_owner, tx_key.tx_key_key): tx_key.tx_index for tx_key in ctx.records(TxKeysCollection)}"
    lookup = "tx_keys[(field.field_owner, tx_key)]"
    if resource == "BuildTransactionFactsBody":
        return (
            start
            + f"""classes = sorted(ctx.records(ClassesCollection), key=lambda item: item.class_order)
fields = sorted(ctx.records(FieldsCollection), key=lambda item: item.field_order)
for lifecycle_class in classes:
    seen = {{DEFAULT_TRANSACTION: 0}}
    {key_row(initial=True)}
    for field in fields:
        if field.field_owner != lifecycle_class.class_id:
            continue
        if field.field_kind not in {{"managed", "owned", "transient"}}:
            continue
{indent(normalize,"        ")}
        if tx_key not in seen:
            seen[tx_key] = len(seen)
            {key_row(initial=False)}
        tx_index = seen[tx_key]
        {projection("TransactionalField","compare")}
        if field.field_kind != "managed":
            continue
        {projection("IndexedTransactionalField","compare")}
"""
        )
    if resource == "BuildOwnedFactsBody":
        return start + f"""{table}
for field in ctx.records(FieldsCollection):
    if field.field_kind != "owned":
        continue
{indent(normalize,"    ")}
    {projection("IndexedOwnedField","binding_shape compare",lookup)}
"""
    if resource == "BuildTransientFactsBody":
        return start + f"""fields = list(ctx.records(FieldsCollection))
by_owner_name = {{(field.field_owner, field.field_name): field for field in fields}}
{table}
for field in fields:
    if field.field_kind != "transient":
        continue
{indent(normalize,"    ")}
    tx_index = {lookup}
    {projection("IndexedTransientField","")}
"""
    raise ValueError(resource)


def check_inputs(resource: str, source: str) -> None:
    tree = ast.parse(source)
    if resource == "BuildTransientFactsBody" and isinstance(tree.body[-1], ast.For):
        # The later working-default factory argument builder is a separate projection.
        loop = tree.body[-1]
        for stmt in loop.body[5:]:
            if any(
                isinstance(n, ast.Name)
                and n.id in {"IndexedTransientFieldsCollection", "TxKeysCollection"}
                for n in ast.walk(stmt)
            ):
                raise ValueError("extra index operation")
        loop.body = loop.body[:5]
    expected = ast.parse(schema(resource))
    if ast.dump(tree) != ast.dump(expected):
        raise ValueError(
            f"{resource}: unrecognized transaction indexing or slot projection"
        )
