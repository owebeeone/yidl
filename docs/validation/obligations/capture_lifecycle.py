"""Capture the selected real Lifecycle class without patching its builder."""

from __future__ import annotations

import ast
import inspect
import json
import os
from pathlib import Path
from textwrap import dedent

os.environ["YIDL_LIFECYCLE_CACHE"] = "off"

from yidl_lifecycle.lifecycle import (
    field,
    const,
    lazy,
    local_store,
    classvar,
    initvar,
    binding,
    owned,
    managed,
    transient,
    harvest_lifecycle_definition,
    _build_lifecycle_container,
    _generated_lifecycle_base_module,
)
from yidl_lifecycle.bindings import BindingBase
from yidl_lifecycle.bindings_refcount import BindingBase as Counted


class Example:
    required: int = field()
    simple: int = field(default=4)
    seed: int = initvar(init=False, default_factory=lambda: 5)
    shared: int = classvar(default=10)
    derived: int = field(default_factory=lambda seed, shared: seed + shared)
    hidden: int = field(init=False, default_factory=lambda seed: seed * 2)
    locked: int = const(default=2)
    cached: int = lazy(default_factory=lambda: 12)
    local: int = local_store(default=7)
    value: int = managed(default=1)
    audit: int = managed("audit", default=0)
    scratch: int = transient(default=4)
    link: BindingBase | None = binding(default=None)
    first: BindingBase | None = owned(default=None)
    second: BindingBase | None = owned(default=None)


def binding_method(fn: object) -> str:
    method = ast.parse(dedent(inspect.getsource(fn))).body[0]
    if not isinstance(method, ast.FunctionDef):
        raise ValueError("expected a binding method")
    if ast.get_docstring(method) is not None:
        method.body.pop(0)
    return ast.unparse(method)


def capture() -> str:
    harvested = harvest_lifecycle_definition(Example)
    generated = _generated_lifecycle_base_module()
    container = _build_lifecycle_container(generated, harvested)
    module = generated.build_LifecycleModule(container).to_executable_ast()
    declarations = [
        [row["field_id"], row["field_kind"], row["tx_key_key"]]
        for row in harvested.field_facts
    ]
    indexed = [
        [row.field_id, kind, row.tx_index]
        for kind, rows in (
            ("managed", container.IndexedTransactionalFields),
            ("transient", container.IndexedTransientFields),
            ("owned", container.IndexedOwnedFields),
        )
        for row in rows.sequence()
    ]
    classes: list[ast.stmt] = []
    names = {row["field_name"] for row in harvested.field_facts}
    for cls in ast.walk(module):
        if not isinstance(cls, ast.ClassDef):
            continue
        selected: list[ast.stmt] = []
        for member in cls.body:
            if isinstance(member, ast.FunctionDef):
                if cls.name == "Example_State":
                    if member.name.endswith("_fields"):
                        selected.append(member)
                elif member.name in names or member.name == "__init__":
                    selected.append(member)
            elif isinstance(member, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id in names for t in member.targets
            ):
                selected.append(member)
        if selected:
            cls.body = selected
            classes.append(cls)
    return (
        json.dumps(
            dict(
                declarations=declarations,
                indexed=indexed,
                keys=harvested.tx_keys,
                finalize=binding_method(BindingBase.__del__),
                release=binding_method(Counted.dec_ref),
                methods=ast.unparse(ast.Module(body=classes, type_ignores=[])),
            ),
            indent=2,
        )
        + "\n"
    )


if __name__ == "__main__":
    import argparse
    from lifecycle_models import render

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check", action="store_true", help="reject drift without rewriting snapshots"
    )
    options = parser.parse_args()
    here = Path(__file__).parent
    snapshot = capture()
    proof = render(json.loads(snapshot))
    for name, contents in (
        ("LifecycleInput.json", snapshot),
        ("LifecycleModels.lean", proof),
    ):
        if options.check:
            if (here / name).read_text() != contents:
                raise SystemExit(f"Lifecycle evidence changed in {name}")
        else:
            (here / name).write_text(contents)
