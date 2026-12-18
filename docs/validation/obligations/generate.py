"""Experimental build-time YIDL -> independently checkable Lean source."""

from __future__ import annotations

import argparse
import ast
import hashlib
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
ASTICHI = ROOT.parent / "astichi"
LIBRARY = ASTICHI / "dev-docs/experiments/astichi-lean"
sys.path[:0] = [str(ROOT / "src"), str(ASTICHI / "src"), str(LIBRARY)]

from lark.exceptions import UnexpectedInput
from open_contract import Guard
from open_fragments import Assembly, Fragment, quote
from production import Production, require
from yidl.lean import emit_lean


def library() -> str:
    """Bundle the checked-in open-fragment library without local Lean imports."""
    pieces = []
    for name, dependency in (
        ("Model", "Std"),
        ("Contracts", "Model"),
        ("Open", "Contracts"),
    ):
        first, *lines = (LIBRARY / f"{name}.lean").read_text().splitlines()
        require(
            first == f"import {dependency}", f"unexpected Lean dependency in {name}"
        )
        pieces.append(
            "\n".join(line for line in lines if not line.startswith("#print axioms "))
        )
    return "import Std\n" + "\n".join(pieces)


def guard_model(plan: Production) -> tuple[str, str]:
    """Use the actual open template, before choosing a transaction or comparison."""
    root = Fragment.compile("Root", plan.setter)
    require(
        not root.issues and root.translation.authored,
        f"unsupported setter: {root.issues}",
    )
    assembly = Assembly(root)
    declarations = (
        assembly.lean() + "\n" + Guard("tx_index", "compare_guard").prove(assembly)
    )
    if plan.comparison is None:
        return declarations, "none"
    child = plan.comparison
    # Identity is richer than equality on Nat. Verify its lexical shape and
    # overapproximate its behaviour by quantifying over any comparison block.
    expected = "if astichi_pass(current, outer_bind=True) is astichi_pass(next_value, outer_bind=True):\n    return"
    require(
        ast.dump(ast.parse(child.source)) == ast.dump(ast.parse(expected)),
        "unsupported comparison body or lexical effect",
    )
    identity = Fragment.compile("Identity", child.source)
    assembly.add("Root", "compare_guard", identity)
    declarations += "\n" + identity.lean() + "\n"
    choice = f"if field.compare == {quote(child.selector)} then some inserted else none"
    return declarations, choice


def definitions(plan: Production, source: str) -> str:
    model, choice = guard_model(plan)
    index_args = (
        "(keys : List Nat) (field : Field)"
        if not plan.index.isdecimal()
        else "(_keys : List Nat) (_field : Field)"
    )
    comparison_args = (
        "(field : Field) (inserted : Block)"
        if plan.comparison
        else "(_field : Field) (_inserted : Block)"
    )
    digest = hashlib.sha256(source.encode()).hexdigest()
    return f"""-- YIDL model proof candidate. Check this file with Lean before relying on it.
-- Input SHA-256 {digest}
-- Scope: one class of managed scalars, canonical indexed rows, abstract helper semantics.
-- Class dispatch, fact harvesting and correspondence to Python remain assumptions.
{library()}

namespace Yidl
open Open
{model}

-- A class has an ordered table of group identifiers. Slot and field identities
-- are abstract. A field's declared group is independent of its contribution.
structure Field where
  id : Nat
  group : Nat
  compare : String

def context (keys : List Nat) (active : Nat → Bool) : Context :=
  ⟨fun i => keys[i]?.getD 0, active⟩

-- Lowered from the selected contribution and comparison matcher.
def txIndex {index_args} : Nat := {plan.index}

def comparison {comparison_args} : Option Block :=
  {choice}

def produce (keys : List Nat) (field : Field) (inserted : Block) : Block :=
  model_stage0 (txIndex keys field) (comparison field inserted)

def assemble (keys : List Nat) (fields : List Field) (inserted : Field → Block) :=
  fields.map fun f => (f.id, produce keys f (inserted f))

-- Derived from the declaration, not from txIndex or produce.
def rejects (p : Block) (c : Context) (f : Field) : Prop :=
  ∀ v s, c.active f.group = false → rejected f.id s (execute p c f.id v s)

def enters (p rest : Block) (c : Context) (f : Field) : Prop :=
  ∀ v s, c.active f.group = true →
    execute p c f.id v s = enterStep (execute rest c f.id v) (looked s f.group)

"""


def generate(source: str) -> str:
    plan = Production.resolve(source)
    prelude = definitions(plan, source) + """
-- Prove index resolution for any ordering of a table containing this group.
theorem indexOf_declared (keys : List Nat) (active : Nat → Bool) (g : Nat)
    (present : g ∈ keys) :
    (context keys active).key (keys.idxOf g) = g := by
  have h := List.idxOf_lt_length_of_mem present
  simp [context, List.getElem?_eq_getElem h, List.getElem_idxOf h]

-- The selected external binding must discharge this premise without assuming it.
theorem wired (keys : List Nat) (active : Nat → Bool) (f : Field)
    (present : f.group ∈ keys) :
    (context keys active).key (txIndex keys f) = f.group :=
  indexOf_declared keys active f.group present

theorem covers (keys : List Nat) (fields : List Field) (inserted : Field → Block) :
    (assemble keys fields inserted).map Prod.fst = fields.map Field.id := by
  simp [assemble, Function.comp_def]

#print axioms covers
"""
    return (
        emit_lean(
            plan.concept,
            prelude=prelude,
            projections={"IndexedTransactionalFields": "ManagedFields"},
        )
        + "end Yidl\n"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", type=Path)
    parser.add_argument("-o", "--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        require(
            args.output.suffix == ".lean" and args.spec.suffix == ".yidl",
            "expected .yidl input and .lean output",
        )
        artifact = generate(args.spec.read_text())
        args.output.write_text(artifact)
    except (ValueError, KeyError, SyntaxError, OSError, UnexpectedInput) as error:
        parser.error(f"{args.spec.name}: {error}")
    print(f"Wrote {args.output.name}. Verification requires a separate Lean check.")


if __name__ == "__main__":
    main()
