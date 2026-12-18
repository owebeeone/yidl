# YIDL proof obligations

**Requirements draft · language proposal**

A YIDL author should be able to say “every managed field rejects writes
outside its own transaction” once, beside the definition of a managed field.
A production author should be able to apply a reusable proof to show how a
particular construction meets that requirement. If the production disappears,
the requirement must still be there.

The [syntax proposal and Lifecycle example](YidlObligationSyntax.md) show what
the author writes and what the verifier would have to establish. The local
YIDL compiler now records proof plans and emits Lean candidates. Astichi and
Lifecycle remain unchanged. See the [implemented subset](YidlLeanProductions.md)
and the [evidence for each example](../docs/validation/obligations/README.md).

## What the author gets

An **obligation** is a proposition that needs evidence. A **proof rule**
is a reusable way to construct that evidence, often with premises of its own.
A **checked theorem** can then serve as evidence in another proof. An author
must be able to declare, discharge and reuse a contract without repeating its
mathematics in each production.

Consider a field declared in group `audit`. The declared group gives the
expected behaviour. The setter supplied by a production gives the behaviour
to examine. The proof must connect them even if the production uses numeric
indices, introduces more holes, or picks a different comparison strategy.

## Requirements

| ID | Required capability | Acceptance check |
|---|---|---|
| O1 | Declare a named obligation on a concept. Quantify over the declared inputs for which it applies, identify the subject that must exist and state one or more required properties. | Two managed fields in different groups create distinct instances. A plain field creates none. Report the population considered, including an empty domain. |
| O2 | Determine applicability, expected identity and expected values independently of the implementation's matcher, generated indices and emitted contributions. | Remove an indexed field or suppress the setter production. Its declared obligation still exists and cannot pass. |
| O3 | Let a contribution offer a proof rule for a specific obligation instance. Check the final subject assembled by the production, including later extensions. | A proof offered for an earlier fragment cannot certify a replaced setter. Wrong field, facade or class identity fails even when transaction keys happen to match. |
| O4 | Support reusable proofs. Instantiate a rule with actual bindings and holes, or apply an already checked theorem to a compatible goal. Track prerequisites explicitly. | Reuse a checked result for an equivalent goal. Reject circular justification, a different subject and an unmet premise. A declaration alone supplies no evidence. |
| O5 | Compose evidence with the semantics of the actual fragments. Carry open assumptions through nested insertions, ordering, fallbacks, name resolution and external binding. | Replace equality with identity or insert a nested comparison after the guard. Reuse the guard theorem if its premises hold. Recheck any affected premise on every change. |
| O6 | Preserve inherited requirements. An extension may offer different evidence and add requirements. It must account for all inherited instances in the effective concept. | A derived concept that drops an inherited setter or changes its group cannot silently lose the parent contract. Report ambiguous inherited names. |
| O7 | Expose the scope, assumptions and status of every required claim, together with its source and the assembly evidence. | Trace a wrong group from the declaration to the selected production, contribution, actual binding and failed premise. An unsupported field remains visible in the report. |
| O8 | Keep ordinary YIDL generation usable without a proof backend. Requesting verification must yield explicit results or a diagnostic, including when Lean is unavailable. | Existing sources retain their generated behaviour. Running without verification produces no claim of success. A requested mandatory check cannot pass by skipping the backend. |
| O9 | Generate a portable Lean artifact from a YIDL production and its obligations, without a concrete decorated class. State the valid input domain and quantify over the family. | Take the generated file to an independent Lean installation with the stated dependencies. Check it without invoking YIDL. A misbound contribution must invalidate the proof even when the contract is unchanged. |
| O10 | Allow authors to define, share and apply named Lean productions in YIDL files without editing the compiler for each new policy. | Import a library from another file. Use a shared definition once across two proofs, detect dependency cycles and check both results in Lean. |
| O11 | Specify the relevant obligations for each Lifecycle field policy and distinguish universal model proofs from finite examples. | Check all ten field markers against independently specified outcomes. Deleting a required example or changing an observed value must invalidate the evidence. |

## What a pass means

For **one assembly**, enumerate the applicable declarations before selecting
the implementing contributions. For each instance, resolve the required
subject in the finished assembly. Check the theorem for all modelled inputs
and states under the documented assumptions. Missing proof offers, ambiguous
subjects and unresolved premises prevent a pass. Report separate results for
each required property, even when one rule supplies several proofs.

For **a production family**, the desired statement quantifies over every
valid input to the concept and every reachable construction. A reusable
open-fragment theorem can cover infinitely many continuations. YIDL must
still show that the selection rules, bindings and every reachable extension
satisfy its premises. A case split with an uncovered branch must identify the
remaining condition. Running a collection of example assemblies supplies
evidence only for those assemblies.

For **executable Python**, name the correspondence evidence and trusted
assumptions connecting the checked model to the emitted code and runtime
helpers. Keep model results and Python observations separate. A proof of an
abstract guard cannot establish the semantics of arbitrary Python callbacks.
The first proposed target is the model of an assembled synchronous scalar
setter, with the family claim recorded separately.

### Verification results

| Result | Evidence required |
|---|---|
| Proven | Lean checked the stated proposition at the requested scope, with the declared assumptions and all required links accounted for. |
| Disproven | A checked counterexample or proof of negation refutes that proposition. |
| Unproven | A goal or premise is open, evidence is missing, or a proof attempt did not finish. |
| Unsupported | Some required operation, binding, control effect or correspondence has no adequate interpretation. |

Only **proven** satisfies a mandatory check at its stated scope. Report
malformed declarations and invalid references as source errors. Distinguish a
backend failure from a refutation. Report any hypotheses, trust in helpers,
unverified links, proof holes and axioms. A missing proof or an assumption
that simply restates the goal cannot discharge it.

## First acceptance case

The [worked example](YidlObligationSyntax.md#the-current-lifecycle-example)
uses Lifecycle's default facade. In a valid initialized object, an assignment
when the field's own group is inactive must raise `RuntimeError` before the edit
body runs, preserving the field's current and working values. Test both an
equal and a changed value while an unrelated transaction is active. Lookup
may cache an internal group manager.

Require a second property to exclude unconditional rejection. When the owner
is active and all other guard checks pass, control must reach the edit body.
An equal-value comparison may then return early. A successful update, commit,
rollback, conversion or mutation through an alias needs its own contract.

The preceding requirements draw on the Astichi repository's
`dev-docs/proposals/AstichiLeanRequirements.md` and its open-fragment
experiment. The proposed grammar, proof library interface and example names
are design choices for discussion. Lifecycle owns the transaction policy.
YIDL owns the generic obligation mechanism. Astichi supplies composition
evidence and Lean checks the proposed proof terms.
