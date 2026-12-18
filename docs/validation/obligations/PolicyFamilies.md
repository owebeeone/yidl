# General Lifecycle policy proofs

[Ten YIDL obligations](FamilyObligations.yidl) · [Proof productions](PolicyFamilies.yidl) ·
[Materialized bodies](PolicyBodies.txt) · [Checked Lean module](PolicyFamilies.lean)

These proofs remove the 15-field example from the hypotheses. They start
with individual Lifecycle contributions, give each one a field's storage
and a group parameter, and prove how the resulting functions compose over
lists of arbitrary length. The result is conditional on the selected
contributions, their wiring and the model of the runtime.

## What is quantified

| Claim | Range of the theorem | Important premise |
|---|---|---|
| Field access | Arbitrary ID, group, heap, proposed scalar and activation function | Storage is indexed by field identity. Each method addresses its own cell. |
| Transaction order and isolation | Any finite list of field entries in any order, including empty lists | IDs are unique for the single-visit and isolation laws. The schedule operates on one cell at a time. |
| Publication | Any mix of managed, owned and transient cells in the chosen group | Staging starts clear and every acceptance succeeds. The separate refusal laws cover the failure boundary. |
| Owned callbacks | Any list of non-null reference IDs, including repeated identities, and any position of the first refusal | The acceptance oracle is deterministic per reference. The trace records successful calls. |
| Providers | Any schedule with unique IDs, a chosen provider anywhere in the list and an arbitrary function of the state available at that point | The caller supplies the schedule. [Factory ordering](FactoryChecks.yidl) checks dependencies separately. |
| Conversion | Arbitrary modelled conversion functions and values | An unchanged read can be published losslessly if freezing reverses thawing on that input. The optional empty case needs no inverse premise. |

The file contains **ten generated obligation theorems**, ten supporting
applications of the proof library and 28 laws. The count is a breakdown
of the evidence, not a count of independent user requirements.

## Read one proof end to end

1. In [FamilyObligations.yidl](FamilyObligations.yidl), `TransactionalOwner`
   selects fields of kind `owned`. `RejectAndRestore` requires rejection
   outside the owning transaction and preservation of committed storage on
   rollback. The named `prove` offer supplies a proof rule.
2. [policy_families.py](policy_families.py) compiles the sibling Lifecycle
   sources and uses the contribution's actual binding expressions to
   materialize its Astichi template with distinct role names. The adapter
   fills the default-factory argument holes and separately composes the
   mutable lazy setter. The [saved bodies](PolicyBodies.txt) can be inspected
   without compiling a class.
3. [lifecycle_lower.py](lifecycle_lower.py) translates the selected bodies
   into functions over a single cell. For each contribution bound to a
   transaction index, two separate materializations must translate to the
   same function after abstracting the index. Each guard and table lookup
   must use the supplied index. A constant index fails this check. This
   consistency check cannot prove how Astichi handles every future binding.
4. In [PolicyFamilies.yidl](PolicyFamilies.yidl), `transactionAccess` and
   `rollback` prove the properties of these functions. The policy library
   applies those results to the requested field in an arbitrary heap.
   YIDL generates `verify_TransactionalOwner` and the other nine goals.
   Each quantifies over all rows of its kind. No recorded runtime values
   enter these proofs.
5. `oneVisit` proves by induction that the effect at a scheduled ID is its
   own action applied to the original cell. `outside` covers unscheduled
   IDs. `groupIsolation`, `classRollback` and `classPublish` use these
   laws to reason about other fields and groups. `releasePrefix` shows
   which successful callbacks precede a refusal even though the affected
   references can roll back.

## How to reproduce

Use the [environment described here](README.md#reproduce-the-results) from
the YIDL repository root. The first command checks the live contributions
against the snapshots without writing them. Remove `--check` to regenerate,
review the changes and rerun Lean.

```sh
export ASTICHI_LOWER_ENGINE=python PYTHONPATH=src:../astichi/src
D=docs/validation/obligations
.venv/bin/python "$D/policy_families.py" --check
lean -DwarningAsError=true "$D/PolicyFamilies.lean"
.venv/bin/python -m pytest -q "$D/test_policy_families.py"
```

The [negative controls](test_policy_families.py) change only the materialized
implementation or its evidence. They misdirect writes, erase a committed slot,
reverse the constructor override branch, skip an acceptance and interchange
conversion functions. They also remove a proof offer and force a constant
transaction index. All must prevent a successful verification. These are
intentional faults.

## Limits of the claim

This is a family proof for 39 selected contribution configurations. The
[separate class check](LifecycleModels.md) compares a real, complete class
assembly's selected methods with independent expectations. The family
proof uses a reporting assembly to attach obligations to rows. It does
not verify that every real matcher, indexed collection, resolved slot name
and dispatch path always selects exactly these bodies. The generic matcher
coverage check applies to the assembly submitted to it.

The [binding check](BindingAndTraversal.md#binding) separately reads 41
routes in the real compiled plan. It covers the contribution names behind
all 39 configurations, including the inserted mutable setter. Selecting
a route establishes which implementation receives which roles. For other
implementation variants, such as mapped ownership, body semantics still
need their own evidence.

The translator, role normalization, guard and binding helpers, descriptor
dispatch and executable Python remain trusted. Values represent data or
identities. The model distinguishes Python `None` from `VOID` and does not
simulate arbitrary object equality, callback side effects, collection
aliasing, mapped bindings, garbage-collection timing, or exceptions inside
arbitrary factories. A new implementation shape needs its own translation
and evidence. The saved examples and family proofs complement one another.
