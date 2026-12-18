"""Generate Lean interpretations from the captured single-class Lifecycle assembly."""

from __future__ import annotations

import ast
from pathlib import Path
from typing import TypedDict

from yidl.concept_parser import compile_yidl_files

from lifecycle_lower import Body, binding, literal, unsupported, value

HERE = Path(__file__).parent


class Evidence(TypedDict):
    keys: list[str]
    declarations: list[tuple[str, str, str | None]]
    indexed: list[tuple[str, str, int]]
    methods: str
    finalize: str
    release: str


def check_receiver(cls: str, fn: ast.FunctionDef) -> None:
    """Only the state object itself, or a known alias, can address a slot."""
    direct = cls == "Example_State"
    has_alias = not direct and (
        fn.name == "__init__" or ast.unparse(fn.body[0]) == "state = self._y_state"
    )
    for stmt in fn.body:
        for node in ast.walk(stmt):
            if isinstance(node, ast.Name) and node.id == "state":
                if not has_alias or (
                    isinstance(node.ctx, ast.Store) and stmt is not fn.body[0]
                ):
                    unsupported(stmt)
            if isinstance(node, ast.Attribute) and node.attr.startswith("_y_"):
                receiver = ast.unparse(node.value)
                if direct and receiver != "self":
                    unsupported(node)
                if not direct and receiver == "self" and node.attr != "_y_state":
                    unsupported(node)


def coverage(data: Evidence) -> str:
    keys = ", ".join(map(literal, data["keys"]))
    fields = [
        f"({literal(n)}, {literal(k)}, {literal(group) if group is not None else 'none'})"
        for n, k, group in sorted(data["declarations"])
    ]
    indexed = [
        f"({literal(n)}, {literal(k)}, {idx})"
        for n, k, idx in sorted(data["indexed"])
        if type(idx) is int and idx >= 0
    ]
    if len(indexed) != len(data["indexed"]):
        raise ValueError("unsupported transaction index")
    rows = [
        f"def keys : List String := [{keys}]",
        "def fields : List (String × String × Option String) := [\n  "
        + ",\n  ".join(fields)
        + "]",
        "def indexed : List (String × String × Nat) := [\n  "
        + ",\n  ".join(indexed)
        + "]",
    ]
    for name, kind, group in data["declarations"]:
        if group is not None:
            rows.append(
                f"example : ({literal(name)}, {literal(kind)}, some {literal(group)}) ∈ resolve keys indexed := by decide"
            )
    return "\n".join(rows)


def constructor(fn: ast.FunctionDef) -> str:
    args = fn.args
    if (
        args.vararg
        or args.kwarg
        or args.posonlyargs
        or [a.arg for a in args.kwonlyargs] != ["transaction_manager"]
    ):
        unsupported(fn)
    names = [arg.arg for arg in args.args]
    if names[:2] != ["self", "required"] or len(args.defaults) != len(names) - 2:
        unsupported(fn)
    lines = [
        "def construct (_p : Inputs) : Result :=",
        "  let s : Store := {}",
        "  let _v_required := some _p.required",
    ]
    for name, default in zip(names[2:], args.defaults, strict=True):
        arg = f"(_p.supplied {literal(name)})"
        if ast.unparse(default) != "_HAS_DEFAULT_FACTORY":
            arg = f"({arg}.orElse fun _ => {value(default)})"
        lines.append(f"  let _v_{name} := {arg}")
    # Verify the allocation/manager scaffolding before projecting it away.
    setup = """state = object.__new__(Example_State)
object.__setattr__(self, '_y_state', state)
object.__setattr__(self, '_y_current_facade', None)
object.__setattr__(self, '_y_working_facade', None)
state._y_transaction_manager = transaction_manager or TransactionManager(tx_keys=tuple((group for group in _Example_tx_keys if group != DEFAULT_TRANSACTION)))
state._y_default_ref = weakref.ref(self)
state._y_current_ref = None
state._y_working_ref = None"""
    start = len(setup.splitlines())
    if (
        ast.unparse(fn.body[:start]) != setup
        or ast.unparse(fn.body[-1])
        != "state._y_working_tx_ids = [None for _group in _Example_tx_keys]"
    ):
        raise ValueError("unsupported constructor bookkeeping")
    formals = ", ".join(map(literal, names[1:]))
    return f"def parameters : List String := [{formals}]\n" + "\n".join(
        lines + [Body(fn.body[start:-1]).lean()]
    )


def method(cls: str, fn: ast.FunctionDef) -> tuple[str, str]:
    prefix = {
        "Example_State": "state",
        "Example_FacadeBase": "base",
        "Example": "general",
        "Example_Current": "current",
        "Example_Working": "working",
    }[cls]
    decorators = [ast.unparse(d) for d in fn.decorator_list]
    args = ast.unparse(fn.args)
    if prefix == "state" and not decorators and args == "self":
        return prefix + fn.name, ""
    if decorators == ["property"] and args == "self":
        return f"{prefix}_read_{fn.name}", ""
    if decorators == [fn.name + ".setter"] and args == "self, value":
        return f"{prefix}_write_{fn.name}", " (_v_value : Option Nat)"
    unsupported(fn)


def implementations(source: str) -> str:
    results: dict[str, str] = {}
    for cls in ast.parse(source).body:
        if not isinstance(cls, ast.ClassDef) or cls.decorator_list:
            unsupported(cls)
        for node in cls.body:
            if (
                isinstance(node, ast.Assign)
                and cls.name == "Example_FacadeBase"
                and [ast.unparse(t) for t in node.targets] == ["shared"]
            ):
                name = "sharedValue"
                code = (
                    f"def sharedValue (_p : Inputs) : Option Nat := {value(node.value)}"
                )
            elif isinstance(node, ast.FunctionDef):
                check_receiver(cls.name, node)
                if (
                    cls.name == "Example"
                    and node.name == "__init__"
                    and not node.decorator_list
                ):
                    name = "construct"
                    code = constructor(node)
                else:
                    name, extra = method(cls.name, node)
                    code = (
                        f"def {name} (_p : Inputs) (s : Store){extra} : Result :=\n"
                        + Body(node.body).lean()
                    )
            else:
                unsupported(node)
            if name in results:
                raise ValueError(f"duplicate method {name}")
            results[name] = code
    # The current transient property intentionally has no setter.
    if "current_write_scratch" in results:
        raise ValueError("unexpected current transient setter")
    return "\n\n".join(results.values())


def render(data: Evidence) -> str:
    path = HERE / "LifecycleModels.yidl"
    library = (
        compile_yidl_files({path.name: path.read_text()}, path.name)
        .concepts["LifecycleModels"]
        .proofs
    )
    return (
        "\n\n".join(
            [
                library.render("Vocabulary"),
                coverage(data),
                implementations(data["methods"]),
                binding(data["finalize"], "__del__", "finalizeBinding"),
                binding(data["release"], "dec_ref", "releaseBinding"),
                library.render("Proofs"),
            ]
        )
        + "\n"
    )
