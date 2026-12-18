"""Emit Lean functions for the captured selectors and the independent contract."""

from __future__ import annotations
import argparse
import json
from pathlib import Path

from yidl.concept_parser import compile_yidl_files
from binding_capture import extract, lifecycle
from binding_contracts import ORDER, Route, Tests, Wire, requirements

HERE = Path(__file__).resolve().parent
PROOF = HERE / "BindingPlan.lean"


def literal(item: str | bool) -> str:
    return json.dumps(item, ensure_ascii=False)


def render_wire(w: Wire) -> str:
    def ports(entries: dict[str, str]) -> str:
        return (
            "["
            + ", ".join(
                f"({literal(k)}, {literal(v)})" for k, v in sorted(entries.items())
            )
            + "]"
        )

    path = (
        "["
        + ", ".join(f"({literal(n)}, {json.dumps(index)})" for n, index in w.path)
        + "]"
    )
    return (
        "⟨"
        + ", ".join(
            (
                literal(w.name),
                literal(w.template),
                literal(w.hole),
                ports(w.identifiers),
                ports(w.externals),
                literal(w.build),
                json.dumps(w.index),
                literal(w.order),
                path,
            )
        )
        + "⟩"
    )


def guard(checks: Tests) -> str:
    return " ∧ ".join(
        f'f.{"flag" if isinstance(v,bool) else "text"} {literal(k)} = {literal(v)}'
        for k, v in checks
    )


def render(r: Route) -> str:
    owner = "none" if r.owner is None else "some " + literal(r.owner)
    lines = []
    if r.filter:
        lines.append(f"if ¬ ({guard(r.filter)}) then none else")
    for conditions, w in r.cases:
        value = "some " + render_wire(w)
        if not conditions:
            lines.append(value)
            break
        lines.append(f"if {guard(conditions)} then {value} else")
    else:
        lines.append("none")
    binder = "f" if r.filter or any(t for t, _ in r.cases) else "_"
    return (
        f"⟨{literal(r.collection)}, {owner}, fun {binder} =>\n    "
        + "\n    ".join(lines)
        + "⟩"
    )


def capture() -> dict[str, str]:
    return {k: render(r) for k, r in extract(lifecycle()).items()}


def saved() -> dict[str, str]:
    # Reuse just the frozen input section of the portable file, never the obligations.
    data = {}
    for block in PROOF.read_text().split("\n\n"):
        if block.startswith("def compiled_"):
            key, code = block.removeprefix("def compiled_").split(" : Route :=\n  ", 1)
            if key in data:
                raise ValueError(f"duplicate {key}")
            data[key] = code
    return data


def generate(compiled: dict[str, str] | None = None) -> str:
    if compiled is None:
        compiled = saved()
    contracts = requirements()
    if compiled.keys() != contracts.keys() or set(ORDER) != contracts.keys():
        raise ValueError(
            f"wrong routes {compiled.keys()^contracts.keys()} {set(ORDER)^contracts.keys()}"
        )
    p = HERE / "BindingPlan.yidl"
    library = (
        compile_yidl_files({p.name: p.read_text()}, p.name).concepts[p.stem].proofs
    )
    parts = [library.render("Vocabulary")]
    for k, v in compiled.items():
        parts.append(f"def compiled_{k} : Route :=\n  {v}")
    for k in ORDER:
        parts.extend(
            [
                f"def required_{k} : Route :=\n  {render(contracts[k])}",
                f"theorem check_{k} : compiled_{k} = required_{k} := by rfl",
            ]
        )
    for label, keys in (("compiled", compiled), ("required", ORDER)):
        terms = ",\n  ".join(f"{label}_{k}" for k in keys)
        parts.append(f"def {label} : List Route := [\n  {terms}]")
    parts.append(
        "theorem planEq : compiled = required := by\n  unfold compiled required\n  rw ["
        + ",\n      ".join(f"check_{k}" for k in ORDER)
        + "]"
    )
    parts.append(library.render("Laws"))
    return "\n\n".join(part.strip() for part in parts) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    compiled = capture()
    output = generate(compiled)
    if args.check:
        if output != PROOF.read_text():
            raise SystemExit("Lifecycle bindings or obligations changed")
    else:
        PROOF.write_text(output)
    print(f"{len(compiled)} Lifecycle routes")
