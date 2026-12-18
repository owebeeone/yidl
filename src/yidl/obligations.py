"""Backend-independent contracts, contribution offers and named Lean productions."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Fact:
    name: str


@dataclass(frozen=True, slots=True)
class Constant:
    name: str


@dataclass(frozen=True, slots=True)
class Literal:
    value: object


type Argument = Fact | Constant | Literal


@dataclass(frozen=True, slots=True)
class Call:
    name: str
    arguments: tuple[Argument, ...]


@dataclass(frozen=True, slots=True)
class Equality:
    left: Argument
    right: Argument


@dataclass(frozen=True, slots=True)
class Obligation:
    name: str
    collection: str
    identity: str
    subject: Call
    requirements: tuple[Call, ...]
    conditions: tuple[Equality, ...]
    location: str


@dataclass(frozen=True, slots=True)
class Rule:
    name: str


@dataclass(frozen=True, slots=True)
class Theorem:
    name: str
    key: str


@dataclass(frozen=True, slots=True)
class Offer:
    contribution: str
    obligation: str
    key: str
    source: Rule | Theorem
    location: str


@dataclass(frozen=True, slots=True)
class Emit:
    text: str


@dataclass(frozen=True, slots=True)
class Apply:
    name: str


@dataclass(frozen=True, slots=True)
class LeanProduction:
    name: str
    steps: tuple[Emit | Apply, ...]
    location: str


@dataclass(frozen=True, slots=True)
class ProofPlan:
    obligations: Mapping[str, Obligation]
    offers: tuple[Offer, ...]
    productions: Mapping[str, LeanProduction]

    def for_goal(self, name: str) -> tuple[Offer, ...]:
        return tuple(offer for offer in self.offers if offer.obligation == name)

    def _resolve(self, name: str, location: str) -> Obligation:
        if name not in self.obligations:
            raise ValueError(f"{location}: unknown obligation {name!r}")
        return self.obligations[name]

    def ordered(self) -> tuple[Obligation, ...]:
        """Validate references and sort proof dependencies without assuming a proof."""
        seen: set[tuple[str, str]] = set()
        for offer in self.offers:
            goal = self._resolve(offer.obligation, offer.location)
            key = (offer.contribution, goal.name)
            if key in seen:
                raise ValueError(
                    f"{offer.location}: duplicate offer for {goal.name} on {offer.contribution}"
                )
            seen.add(key)
            if offer.key != goal.identity:
                raise ValueError(
                    f"{offer.location}: expected {goal.name}[{goal.identity}]"
                )
        result: dict[str, Obligation] = {}
        active: set[str] = set()

        def visit(goal: Obligation) -> None:
            if goal.name in result:
                return
            if goal.name in active:
                raise ValueError(
                    f"{goal.location}: proof dependency cycle at {goal.name}"
                )
            active.add(goal.name)
            for offer in self.for_goal(goal.name):
                ref = offer.source
                if isinstance(ref, Theorem):
                    premise = self._resolve(ref.name, offer.location)
                    visit(premise)
                    if (
                        premise.collection != goal.collection
                        or ref.key != goal.identity
                        or premise.subject != goal.subject
                    ):
                        raise ValueError(
                            f"{offer.location}: incompatible subject or key for {ref.name}"
                        )
                    if not set(premise.conditions) <= set(goal.conditions) or not set(
                        goal.requirements
                    ) <= set(premise.requirements):
                        raise ValueError(
                            f"{offer.location}: {ref.name} does not entail {goal.name}"
                        )
            active.remove(goal.name)
            result[goal.name] = goal

        for goal in self.obligations.values():
            visit(goal)
        return tuple(result.values())

    def render(self, *roots: str) -> str:
        """Expand dependencies at first use, retaining authored command order."""
        done: set[str] = set()
        active: list[str] = []
        chunks: list[str] = []

        def visit(name: str) -> None:
            if name in done:
                return
            if name in active:
                raise ValueError(
                    "Lean production cycle: " + " -> ".join([*active, name])
                )
            if name not in self.productions:
                raise ValueError(f"unknown Lean production {name!r}")
            active.append(name)
            for step in self.productions[name].steps:
                if isinstance(step, Apply):
                    visit(step.name)
                else:
                    chunks.append(step.text)
            active.pop()
            done.add(name)

        for root in roots:
            visit(root)
        return "\n\n".join(chunks)
