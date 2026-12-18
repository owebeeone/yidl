"""Generate Lean goals from proof plans. Only Lean can validate the result."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING

from yidl.generation.assembly_plan import (
    AndConditionSpec,
    AssemblyConditionSpec,
    AssemblyValueRef,
    EqConditionSpec,
    InlineApplySpec,
    LiteralValueRef,
    ValueRef,
)
from yidl.obligations import (
    Argument,
    Call,
    Constant,
    Fact,
    Obligation,
    Offer,
    ProofPlan,
    Rule,
    Theorem,
)

if TYPE_CHECKING:
    from yidl.concept_parser import YidlCompiledConcept


def _literal(value: object) -> str:
    if isinstance(value, str):
        return (
            '"'
            + "".join(
                (
                    f"\\x{ord(ch):02x}"
                    if ord(ch) < 32
                    else "\\" + ch if ch in '"\\' else ch
                )
                for ch in value
            )
            + '"'
        )
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if value is None:
        return "none"
    raise ValueError(f"unsupported Lean literal {value!r}")


def _argument(arg: Argument, domain: str) -> str:
    if isinstance(arg, Fact):
        return f"({domain}.{arg.name} row)"
    if isinstance(arg, Constant):
        return arg.name
    return _literal(arg.value)


def _call(call: Call, domain: str, first: str) -> str:
    return " ".join(
        [call.name, first, *(_argument(arg, domain) for arg in call.arguments)]
    )


def _condition(condition: AssemblyConditionSpec, domain: str) -> str:
    def expr(val: AssemblyValueRef) -> str:
        if isinstance(val, ValueRef):
            return _argument(Fact(val.name), domain)
        if isinstance(val, LiteralValueRef):
            return _literal(val.value)
        raise ValueError("unsupported matcher expression for Lean")

    if isinstance(condition, EqConditionSpec):
        return f"({expr(condition.left)} = {expr(condition.right)})"
    if isinstance(condition, AndConditionSpec):
        return (
            "(" + " ∧ ".join(_condition(item, domain) for item in condition.items) + ")"
        )
    raise ValueError("unsupported matcher condition for Lean")


@dataclass(frozen=True)
class _Case:
    offer: Offer
    selected: str


def _cases(
    concept: YidlCompiledConcept,
    assembly: str,
    goal: Obligation,
    projections: Mapping[str, str],
) -> list[_Case]:
    """Symbolically follow the single-row matcher selection used by YIDL."""
    from yidl.generation.assembly_runtime import _condition_score

    prod = concept.composable_productions[concept.assemblies[assembly].production_name]
    if prod.inputs:
        raise ValueError("expected an assembly with a closed root")
    offers = {offer.contribution: offer for offer in concept.proofs.for_goal(goal.name)}
    cases = []
    for step in prod.applies:
        edge = (
            step.edge
            if isinstance(step, InlineApplySpec)
            else concept.assembly_edges[step.edge_name]
        )
        matcher = concept.contribution_matchers[edge.matcher_name]
        rules = sorted(
            matcher.rules,
            key=lambda rule: _condition_score(rule.condition) * rule.weight,
            reverse=True,
        )
        options = [(rule.contribution_name, rule.condition) for rule in rules]
        if matcher.default_contribution_name is not None:
            options.append((matcher.default_contribution_name, None))
        if not any(name in offers for name, _ in options):
            continue
        if len(edge.from_inputs) != 1 or edge.context_inputs:
            raise ValueError(f"{edge.name}: unsupported multi-row proof edge")
        collection = edge.from_inputs[0].collection_name
        domain = goal.collection
        if collection != domain and projections.get(collection) != domain:
            raise ValueError(
                f"{edge.name}: no declared row projection for {collection} to {domain}"
            )
        previous = (
            [] if edge.condition is None else [_condition(edge.condition, domain)]
        )
        for name, condition in options:
            selected = list(previous)
            if condition is not None:
                predicate = _condition(condition, domain)
                selected.append(predicate)
                previous.append(f"¬ {predicate}")
            if name in offers:
                if concept.contributions[name].diagnostic:
                    raise ValueError(f"diagnostic {name} cannot supply a proof")
                cases.append(_Case(offers[name], " ∧ ".join(selected) or "True"))
    unused = set(offers) - {case.offer.contribution for case in cases}
    if unused:
        raise ValueError(f"{goal.name}: unreachable proof offers on {sorted(unused)}")
    return cases


def _all(terms: Sequence[str]) -> str:
    return " ∧ ".join(f"({term})" for term in terms) or "True"


def _projection(index: int, size: int) -> str:
    return ".2" * index + (".1" if index < size - 1 else "")


def _candidate(
    plan: ProofPlan, goal: Obligation, case: _Case, indent: str
) -> list[str]:
    source = case.offer.source
    result = []
    if isinstance(source, Theorem):
        prior = plan.obligations[source.name]
        result.append(
            indent + f"have previous := (verify_{prior.name} row valid (by grind)).2"
        )
        terms = [
            "previous"
            + _projection(prior.requirements.index(req), len(prior.requirements))
            for req in goal.requirements
        ]
    else:
        terms = [
            f"by apply {source.name}.{req.name} row valid <;> grind"
            for req in goal.requirements
        ]
    term = terms[0] if len(terms) == 1 else "⟨" + ", ".join(terms) + "⟩"
    result.append(indent + "exact " + term)
    return result


def _theorem(plan: ProofPlan, goal: Obligation, cases: list[_Case]) -> str:
    domain = goal.collection
    applies = _all(
        [
            f"{_argument(test.left,domain)} = {_argument(test.right,domain)}"
            for test in goal.conditions
        ]
    )
    subject = _call(goal.subject, domain, "row")
    claim = _all([_call(req, domain, f"({subject})") for req in goal.requirements])
    # Each disjunct selects one provider and excludes the remaining occurrences.
    exclusive = [
        _all(
            [
                other.selected if j == i else f"¬ ({other.selected})"
                for j, other in enumerate(cases)
            ]
        )
        for i in range(len(cases))
    ]
    coverage = " ∨ ".join(f"({term})" for term in exclusive)
    lines = [
        f"-- {domain} obligation {goal.name}, declared on line {goal.location.rsplit(':', 1)[-1]}.",
        *[
            f"-- {case.offer.contribution} offers {case.offer.source.name} when {case.selected}."
            for case in cases
        ],
        f"theorem verify_{goal.name} (row : {domain}.Row)",
        f"    (valid : {domain}.Valid row) (_applies : {applies}) :",
        f"    ({coverage}) ∧",
        f"    ({claim}) := by",
        f"  have coverage : {coverage} := by grind",
        "  refine ⟨coverage, ?_⟩",
    ]
    if len(cases) > 1:
        lines.append(
            "  rcases coverage with "
            + " | ".join(f"selected{i}" for i in range(len(cases)))
        )
    for case in cases:
        body = _candidate(plan, goal, case, "    " if len(cases) > 1 else "  ")
        if len(cases) > 1:
            body[0] = "  · " + body[0].lstrip()
        lines.extend(body)
    lines.append(f"#print axioms verify_{goal.name}")
    return "\n".join(lines)


def emit_lean(
    concept: YidlCompiledConcept,
    *,
    assembly: str | None = None,
    prelude: str = "import Std",
    projections: Mapping[str, str] | None = None,
) -> str:
    """Emit every mandatory theorem. Additional row projections are trusted model inputs."""
    plan = concept.proofs
    goals = plan.ordered()
    if not goals:
        raise ValueError("no obligations declared")
    for goal in goals:
        if not plan.for_goal(goal.name):
            raise ValueError(f"{goal.location}: missing proof offer for {goal.name}")
    if assembly is None:
        if len(concept.assemblies) != 1:
            raise ValueError("select one assembly for Lean verification")
        assembly = next(iter(concept.assemblies))
    if assembly not in concept.assemblies:
        raise ValueError(f"unknown assembly {assembly}")
    roots = [o.source.name for o in plan.offers if isinstance(o.source, Rule)]
    parts = [prelude, plan.render(*roots)]
    for goal in goals:
        cases = _cases(concept, assembly, goal, projections or {})
        if not cases:
            raise ValueError(f"{goal.name}: no applicable proof provider")
        parts.append(_theorem(plan, goal, cases))
    return "\n\n".join(parts) + "\n"


def main() -> None:
    """Generate a candidate without executing user-supplied Lean code."""
    import argparse
    from pathlib import Path
    from yidl.concept_parser import compile_yidl_files

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", type=Path)
    parser.add_argument(
        "--source",
        action="append",
        default=[],
        type=Path,
        help="additional imported .yidl file",
    )
    parser.add_argument("--concept", required=True)
    parser.add_argument("--assembly")
    parser.add_argument("--production", help="emit a named Lean production alone")
    parser.add_argument("-o", "--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.output.suffix != ".lean":
            raise ValueError("expected .lean output")
        paths = [args.spec, *args.source]
        if any(path.suffix != ".yidl" for path in paths):
            raise ValueError("expected .yidl inputs")
        sources = {path.absolute().as_posix(): path.read_text() for path in paths}
        module = compile_yidl_files(sources, args.spec.absolute().as_posix())
        if args.concept not in module.concepts:
            raise ValueError(f"unknown concept {args.concept}")
        concept = module.concepts[args.concept]
        if args.production:
            if args.assembly:
                raise ValueError("select either a production or an assembly")
            result = concept.proofs.render(args.production) + "\n"
        else:
            result = emit_lean(concept, assembly=args.assembly)
        args.output.write_text(result)
    except (KeyError, OSError, ValueError, SyntaxError) as exc:
        parser.error(str(exc))
    print(f"Wrote {args.output.name}. Check the candidate separately with Lean.")


if __name__ == "__main__":
    main()
