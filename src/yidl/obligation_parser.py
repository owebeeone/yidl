"""Lower YIDL proof syntax after resolving the effective concept's collections."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from textwrap import dedent

from lark import Tree

from yidl.capsule.recorded_builder import (
    CollectionHandle,
    ComputedCollectionHandle,
    PropertyHandle,
)
from yidl.obligations import (
    Apply,
    Argument,
    Call,
    Constant,
    Emit,
    Equality,
    Fact,
    LeanProduction,
    Literal,
    Obligation,
    Offer,
    ProofPlan,
    Rule,
    Theorem,
)


def _name(tree: Tree) -> str:
    return ".".join(map(str, tree.children))


def _obligation(
    tree: Tree,
    location: str,
    collections: Mapping[str, CollectionHandle | ComputedCollectionHandle],
    visible: Callable[[object], tuple[str, ...]],
    literal: Callable[[Tree], object],
) -> Obligation:
    name, scope, *tail = tree.children
    alias, ref = scope.children
    collection = _name(ref)
    if collection not in collections:
        raise ValueError(f"{location}: unknown collection {collection}")
    rows = collections[collection]
    fields = visible(rows)
    while isinstance(rows, ComputedCollectionHandle):
        rows = rows.source
    if not isinstance(rows.identity, PropertyHandle):
        raise ValueError(f"{location}: {collection} needs one identity property")

    def argument(node: Tree, *, condition: bool = False) -> Argument:
        if node.data in ("literal_expr", "none", "true", "false"):
            return Literal(literal(node))
        if node.data != "qname":
            raise ValueError(f"{location}: expected a literal or name")
        path = _name(node)
        if len(node.children) == 2 and node.children[0] == alias:
            path = str(node.children[1])
        elif len(node.children) > 1:
            raise ValueError(f"{location}: unknown binding {path}")
        elif not condition:
            return Constant(path)
        if path not in fields:
            raise ValueError(f"{location}: unknown fact {collection}.{path}")
        return Fact(path)

    def call(node: Tree) -> Call:
        head, *args = node.children
        return Call(_name(head), tuple(argument(a) for a in args if a is not None))

    subject, *requirements = tail[-1].children
    conditions = []
    if len(tail) == 2:
        for term in tail[0].find_data("condition_term"):
            left, right = term.children
            conditions.append(
                Equality(
                    argument(left, condition=True), argument(right, condition=True)
                )
            )
        if not conditions:
            raise ValueError(f"{location}: unsupported filter")
    return Obligation(
        str(name),
        collection,
        rows.identity.name,
        call(subject),
        tuple(call(req.children[0]) for req in requirements),
        tuple(conditions),
        location,
    )


def compile_proofs(
    members: tuple[Tree, ...],
    bases: Iterable[ProofPlan],
    path: str,
    collections: Mapping[str, CollectionHandle | ComputedCollectionHandle],
    visible: Callable[[object], tuple[str, ...]],
    literal: Callable[[Tree], object],
    snippet: Callable[[Tree], str],
) -> ProofPlan:
    obligations: dict[str, Obligation] = {}
    productions: dict[str, LeanProduction] = {}
    offers: list[Offer] = []
    for base in bases:
        for existing, items in (
            (obligations, base.obligations),
            (productions, base.productions),
        ):
            for key, item in items.items():
                if existing.setdefault(key, item) is not item:
                    raise ValueError(f"{path}: ambiguous inherited proof name {key!r}")
        for proof in base.offers:
            if not any(proof is seen for seen in offers):
                offers.append(proof)

    for member in members:
        if member.data not in (
            "obligation_decl",
            "lean_production_decl",
            "contribution_decl",
        ):
            continue
        location = f"{path}:{member.meta.line}"
        name = str(member.children[0])
        if member.data == "obligation_decl":
            if name in obligations:
                raise ValueError(f"{location}: duplicate obligation {name!r}")
            obligations[name] = _obligation(
                member, location, collections, visible, literal
            )
        elif member.data == "lean_production_decl":
            if name in productions:
                raise ValueError(f"{location}: duplicate Lean production {name!r}")
            steps = tuple(
                (
                    Apply(str(step.children[0]))
                    if step.data == "lean_apply"
                    else Emit(dedent(snippet(step.children[0])))
                )
                for step in member.children[1:]
            )
            productions[name] = LeanProduction(name, steps, location)
        else:
            for offer in member.find_data("prove_decl"):
                target, source = offer.children
                goal, key = map(_name, target.children)
                body = source.children[0]
                rule = (
                    Rule(_name(body))
                    if body.data == "qname"
                    else Theorem(*map(_name, body.children))
                )
                offers.append(Offer(name, goal, key, rule, f"{path}:{offer.meta.line}"))
    result = ProofPlan(obligations, tuple(offers), productions)
    result.ordered()
    result.render(*productions)
    return result
