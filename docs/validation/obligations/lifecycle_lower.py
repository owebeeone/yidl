"""Translate selected straight-line Lifecycle methods and branch continuations."""

from __future__ import annotations

import ast
from dataclasses import dataclass
import json
import re
from typing import NoReturn


def unsupported(node: ast.AST) -> NoReturn:
    raise ValueError(
        f"unsupported operation at line {getattr(node, 'lineno', '?')}: {ast.unparse(node)}"
    )


def literal(text: str) -> str:
    if not re.fullmatch(r"[a-zA-Z0-9_.]+", text):
        raise ValueError(f"unsupported model name {text!r}")
    return json.dumps(text)


def slot(node: ast.expr) -> str:
    if isinstance(node, ast.Attribute) and ast.unparse(node.value) in (
        "self",
        "state",
        "self._y_state",
    ):
        if re.fullmatch(r"_y_[a-z]+_(current|staged|working|value)", node.attr):
            return node.attr[3:]
    unsupported(node)


def value(node: ast.expr) -> str:
    match node:
        case ast.Constant(value=None):
            return "(some 0)"
        case ast.Call(func=ast.Name(id=op), args=[arg], keywords=[]) if op in (
            "freeze",
            "thaw",
        ):
            return f"(some (_p.{op} ({value(arg)})))"
        case ast.IfExp(test=condition, body=yes, orelse=no):
            return f"(if {test(condition)} then {value(yes)} else {value(no)})"
        case ast.Name(id="VOID"):
            return "none"
        case ast.Name(id=name) if name.startswith("_Example_") and name.endswith(
            "_default"
        ):
            return f"(some (_p.defaults {literal(name[9:-8])}))"
        case ast.Name(id=name):
            return f"_v_{name}"
        case ast.Attribute(value=ast.Name(id="self"), attr="shared"):
            return "sharedValue _p"
        case ast.Attribute():
            return "s." + slot(node)
        case ast.Call(
            func=ast.Name(id="_y_validate_binding_value"),
            args=[ast.Constant(value=str()), arg],
            keywords=[],
        ):
            return value(arg)
    unsupported(node)


def test(node: ast.expr) -> str:
    match node:
        case ast.Compare(left=left, ops=[op], comparators=[right]):
            if isinstance(op, ast.Eq):
                return f"{value(left)} = {value(right)}"
            if not isinstance(op, (ast.Is, ast.IsNot)):
                unsupported(node)
            if isinstance(right, ast.Name) and right.id in (
                "VOID",
                "_HAS_DEFAULT_FACTORY",
            ):
                rhs = "none"
            elif isinstance(right, ast.Constant) and right.value is None:
                rhs = "some 0"
                if (
                    isinstance(left, ast.Call)
                    and ast.unparse(left)
                    == "state._y_transaction_manager.active_transaction_for(tx_key)"
                ):
                    return "_p.active _v_tx_key = " + (
                        "false" if isinstance(op, ast.Is) else "true"
                    )
            else:
                unsupported(node)
            return f"{value(left)} {'=' if isinstance(op,ast.Is) else '≠'} {rhs}"
    unsupported(node)


def transaction_index(actual: int, parameter: int | None) -> str:
    if type(actual) is not int:
        raise ValueError("invalid transaction index")
    if parameter is None:
        return str(actual)
    if actual != parameter:
        raise ValueError(
            f"unexpected transaction index {actual} for binding {parameter}"
        )
    return "_group"


def expression(node: ast.expr, parameter: int | None) -> tuple[str, str | None]:
    """Keep factory invocations visible even if their result is discarded."""
    match node:
        case ast.Call(func=ast.Name(id=name), args=[], keywords=kw) if name.endswith(
            "_default_factory"
        ):
            args = {k.arg: value(k.value) for k in kw}
            if name == "_Example_derived_default_factory" and list(args) == [
                "seed",
                "shared",
            ]:
                return (
                    f"some (_p.derive ({args['seed']}) ({args['shared']}))",
                    "derived",
                )
            if name == "_Example_hidden_default_factory" and list(args) == ["seed"]:
                return f"some (_p.hide ({args['seed']}))", "hidden"
            if not kw and name in (
                "_Example_seed_default_factory",
                "_Example_cached_default_factory",
            ):
                return f"some _p.{name.split('_')[2]}", name.split("_")[2]
            unsupported(node)
        case ast.Subscript(
            value=ast.Attribute(
                value=ast.Name(id="state"), attr="__yidl_tx_index_to_key__"
            ),
            slice=ast.Constant(value=int(i)),
        ):
            return transaction_index(i, parameter), None
    return value(node), None


@dataclass(frozen=True)
class Body:
    """Inline the remaining statements in both arms, preserving early exits."""

    statements: list[ast.stmt]
    group: int | None = None

    def lean(self, indent: str = "  ") -> str:
        lines: list[str] = []

        def emit(line: str) -> None:
            lines.append(indent + line)

        for i, stmt in enumerate(self.statements):
            tail = self.statements[i + 1 :]
            match stmt:
                case ast.Pass():
                    continue
                case ast.Assign(
                    targets=[ast.Name(id="state")],
                    value=ast.Attribute(value=ast.Name(id="self"), attr="_y_state"),
                ):
                    continue
                case ast.Assign(targets=[dest], value=src):
                    rhs, call = expression(src, self.group)
                    if call:
                        emit(f'let s := {{ s with calls := s.calls ++ ["{call}"] }}')
                    if isinstance(dest, ast.Name) and dest.id not in (
                        "state",
                        "self",
                        "VOID",
                    ):
                        emit(f"let _v_{dest.id} := {rhs}")
                    else:
                        emit(f"let s := {{ s with {slot(dest)} := {rhs} }}")
                case ast.If(test=ast.Constant(value=False), orelse=[]):
                    continue
                case ast.If(test=cond, body=yes, orelse=no):
                    emit(f"if {test(cond)} then")
                    lines.append(Body(yes + tail, self.group).lean(indent + "  "))
                    emit("else")
                    lines.append(Body(no + tail, self.group).lean(indent + "  "))
                    break
                case ast.Expr(
                    value=ast.Call(
                        func=ast.Attribute(value=ast.Name(id="state"), attr=method),
                        args=[ast.Constant(value=int(index))],
                        keywords=[],
                    )
                ) if method in (
                    "_y_require_active_transaction",
                    "_y_ensure_working_transaction",
                ):
                    emit(
                        f'if _p.active {transaction_index(index, self.group)} = false then ⟨s, none, some "RuntimeError"⟩ else'
                    )
                    indent += "  "
                case ast.Expr(
                    value=ast.Call(
                        func=ast.Attribute(value=obj, attr="accepted"),
                        args=[],
                        keywords=[],
                    )
                ):
                    emit(f"let ref := ({value(obj)}).getD 0")
                    emit(
                        'if _p.accepts ref = false then ⟨s, none, some "refused"⟩ else'
                    )
                    indent += "  "
                    emit("let s := { s with accepted := s.accepted ++ [ref] }")
                case ast.Return(value=returned):
                    emit(f"⟨s, {value(returned) if returned else 'none'}, none⟩")
                    break
                case ast.Delete(targets=[ast.Name(id="value")]) if len(
                    tail
                ) == 1 and isinstance(tail[0], ast.Raise):
                    continue
                case ast.Raise(
                    exc=ast.Call(
                        func=ast.Name(id="AttributeError"), args=[message], keywords=[]
                    ),
                    cause=None,
                ):
                    if any(
                        isinstance(child, (ast.Call, ast.Name, ast.Attribute))
                        for child in ast.walk(message)
                    ):
                        unsupported(stmt)
                    emit('⟨s, none, some "AttributeError"⟩')
                    break
                case _:
                    unsupported(stmt)
        else:
            emit("⟨s, none, none⟩")
        return "\n".join(lines)


def binding(source: str, method: str, name: str) -> str:
    """Record the closed flag at each cleanup attempt. Callback internals are opaque."""
    body = ast.parse(source).body
    if (
        len(body) != 1
        or not isinstance(fn := body[0], ast.FunctionDef)
        or fn.name != method
        or fn.decorator_list
        or ast.unparse(fn.args) != "self"
    ):
        raise ValueError("unsupported binding method")

    def branch(stmts: list[ast.stmt], indent: str) -> str:
        if not stmts:
            return indent + "b"
        stmt, *tail = stmts
        if isinstance(stmt, ast.If):
            condition = ast.unparse(stmt.test)
            if condition == "not self.is_closed":
                predicate = "b.closed = false"
            elif condition == "self._closed":
                predicate = "b.closed = true"
            elif re.fullmatch(r"self\._ref_count (<=|<|==) [01]", condition):
                predicate = (
                    condition.replace("self._ref_count", "b.holders")
                    .replace("==", "=")
                    .replace("<=", "≤")
                )
            else:
                unsupported(stmt)
            yes = branch(stmt.body + tail, indent + "  ")
            no = branch(stmt.orelse + tail, indent + "  ")
            return f"{indent}if {predicate} then\n{yes}\n{indent}else\n{no}"
        match stmt:
            case ast.Raise(
                exc=ast.Call(
                    func=ast.Name(id="AssertionError"),
                    args=[ast.Constant(value=str())],
                    keywords=[],
                ),
                cause=None,
            ):
                return indent + "{ b with rejected := true }"
            case ast.Assign(
                targets=[ast.Attribute(value=ast.Name(id="self"), attr="_closed")],
                value=ast.Constant(value=True),
            ):
                change = "closed := true"
            case ast.AugAssign(
                target=ast.Attribute(value=ast.Name(id="self"), attr="_ref_count"),
                op=ast.Sub(),
                value=ast.Constant(value=1),
            ):
                change = "holders := b.holders - 1"
            case ast.Expr(
                value=ast.Call(
                    func=ast.Attribute(value=ast.Name(id="self"), attr="_close"),
                    args=[],
                    keywords=[],
                )
            ):
                change = "observed := b.observed ++ [b.closed]"
            case ast.Pass():
                return branch(tail, indent)
            case _:
                unsupported(stmt)
        return indent + "let b := { b with " + change + " }\n" + branch(tail, indent)

    return f"def {name} (b : Reference) : Reference :=\n" + branch(fn.body, "  ")
