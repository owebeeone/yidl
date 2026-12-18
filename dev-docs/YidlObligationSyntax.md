# Proposed YIDL syntax for proof obligations

**Discussion draft** · [Requirements](YidlObligationRequirements.md) ·
[Current grammar](../src/yidl/concept_grammar.lark)

This document records the original proposal. See [Lean productions in YIDL](YidlLeanProductions.md)
for the implemented syntax, reusable proof libraries and current limitations.

The proposed language adds `obligation` to a concept and `prove` to a
contribution. The concept states what every applicable construction owes.
A contribution names the evidence it can offer. The verifier checks that
evidence against the assembled subject. The Python author keeps using
`managed(...)` exactly as today.

## The current Lifecycle example

The fixture `tests/data/gold_src/yidl_transactional_completion_failures.py`
in the `yidl-lifecycle` repository declares an `audit` field alongside fields
in the default group. This smaller example uses the same public API. It runs
on current Lifecycle without any proposed syntax.

```python
from yidl_lifecycle.lifecycle import lifecycle, managed
from yidl_lifecycle.transaction_yidl import DEFAULT_TRANSACTION, TransactionManager


@lifecycle
class Entry:
    count: int = managed(default=0)
    audit: int = managed("audit", default=0)


manager = TransactionManager(tx_keys=("audit",))
entry = Entry(transaction_manager=manager)


def expect_rejection(value):
    try:
        entry.audit = value
    except RuntimeError:
        pass
    else:
        raise AssertionError("audit assignment escaped the guard")
    assert entry.current.audit == entry.audit == 0


expect_rejection(7)
with manager.begin(DEFAULT_TRANSACTION):
    entry.count = 1
    expect_rejection(0)
    expect_rejection(7)

with manager.begin("audit"):
    entry.audit = 7
    assert entry.audit == 7
    assert entry.current.audit == 0

assert entry.current.audit == 7
```

The explicit `DEFAULT_TRANSACTION` matters. A bare `manager.begin()` selects
all configured groups and would accidentally enable `audit`. The assertions
observe public values. The proof below additionally requires preservation of
the actual working slot, including whether a pending value exists.

### 1. Declare the obligation where fields are defined

In Lifecycle's `src/yidl_lifecycle/yidl/lifecycle_managed.yidl`, inside
`concept LifecycleManaged extends core.LifecycleCore`, keep the existing
collection and insert the obligation immediately after it.

```yidl
    computed collection ManagedFields: LifecycleFieldSpec from Fields where FieldKind == "managed"

    obligation RejectInactiveWrite(field: ManagedFields) {
        subject DefaultSetter(field.FieldId)
        require RejectsWithoutTransaction(
            field.FieldOwner, field.TxKeyKey, RuntimeError
        )
        require ReachesEditWhenAuthorised(field.FieldOwner, field.TxKeyKey)
    }
```

`subject` requires a unique default-facade setter for this field in the
generated class. Both `require` clauses must hold. The first forbids entry
while the declared group is inactive. The second rules out an implementation
that always raises. It permits a legitimate rejection by Lifecycle's candidate
or transaction-identity checks, and a later return by the comparison logic.

The obligation is instantiated from `ManagedFields`. This collection retains
the declared owner and transaction key before `BuildTransactionFacts` assigns
numeric indices. Lifecycle's contract library interprets an omitted key as
`DEFAULT_TRANSACTION`. It must obtain that meaning from the declaration
independently of the generated key table.

### 2. Offer the proof from the existing contribution

In the same file, the only addition to this contribution is the last line
inside its body.

```yidl
    contribution ManagedDefaultFacadeProperty = ManagedDefaultProperty {
        as ManagedDefaultFacadeProperty
        index FieldOrder
        order FieldOrder

        target default_facade_properties {
            build /ClassDef
        }

        ident property_getter_name = FieldName
        ident property_setter_target_name = FieldName
        ident property_setter_name = FieldName
        external current_slot = CurrentSlotName
        external working_slot = WorkingSlotName
        external tx_index = TxIndex

        prove RejectInactiveWrite[FieldId] using GuardedSetter
    }
```

`FieldId` is available on the production's `IndexedTransactionalFields`
record. It joins the offer to the declaration. `FieldOrder` still determines
assembly placement. The verifier must also resolve the actual class, facade,
property name and slot bindings against the original field. Reusing an
identifier alone cannot certify another field's setter.

No changes are needed to the *example's* Python template or selection logic.
Today the `properties_managed_default` phase of `CoreClassProduction`
applies the property contributions and then the comparison contributions.
The comparison may fall back to equality or be replaced with an identity
comparison through `compare_guard`. The proof offer is recorded when the
contribution is selected. It is checked against the result **after** all
applicable insertions and overrides.

### 3. Apply the rule to the assembled setter

For the two-field example the observed index table is
`(DEFAULT_TRANSACTION, "audit")`. These positions are specific to this
assembly. The contract is unchanged if the table is reordered consistently.

| Evidence for `Entry.audit` | Source | Check |
|---|---|---|
| Expected group `"audit"` | Original field on `Entry` | Resolve the declared group in its owning class. |
| Actual guard index `1` | Bound `tx_index` in `ManagedDefaultProperty` | The emitted table for this class must map that index to `"audit"`. |
| Actual edit body | Astichi's composed fragment, including the selected comparison | Establish that the guard executes before the edit body, resolves the intended helper and propagates failure. |
| Reusable proof | Proposed `GuardedSetter` rule | Apply the open guard theorem with the checked group binding and the composed continuation. Check both required conclusions. |

In the Astichi experiment, `Open.substitute` in
`dev-docs/experiments/astichi-lean/Open.lean` takes a continuation and a
premise `c.key i = owner`. It yields protection for the guarded block.
`Open.enter` establishes entry to that continuation on the authorised path.
Here `owner` denotes the expected group in the model. The class owner
determines which table to use. Encoding Python keys in the model must
preserve the relevant key distinctions.

The proposed adapter must provide the actual composed term and establish
the premises. It cannot assume the group equality or reconstruct a correct
setter from the obligation. Lifecycle's `_y_require_active_transaction` in
`lifecycle_core.yidl` also checks candidate writes and stale transaction IDs.
The scalar model abstracts these helper details. State their assumptions or
verify them separately. An active group on its own does not guarantee that
the write is authorised.

The first property requires `RuntimeError`, unchanged current and working
slots, and no entry into the edit body. Caching the group manager is allowed.
The second requires reaching the edit body when authorised. The later
`_y_ensure_working_transaction` call, update and publication have additional
correctness conditions. An incorrect **second** index alone may leave both
guard properties intact. Checking both indices for consistency or proving
the successful update is a separate claim.

### 4. Cover the other public write path

A claim about the default setter alone leaves `entry.working.audit = value`
uncovered. To require the same policy on the working facade, declare a second
subject inside `LifecycleManaged`.

```yidl
    obligation GuardWorkingWrite(field: ManagedFields) {
        subject WorkingSetter(field.FieldId)
        require RejectsWithoutTransaction(
            field.FieldOwner, field.TxKeyKey, RuntimeError
        )
        require ReachesEditWhenAuthorised(field.FieldOwner, field.TxKeyKey)
    }
```

Add the following line inside each of `ManagedWorkingFacadeProperty`,
`ManagedThawWorkingFacadeProperty` and
`ManagedOptionalThawWorkingFacadeProperty`.

```yidl
        prove GuardWorkingWrite[FieldId] using GuardedSetter
```

The plain variant binds `tx_index`. The two thaw variants bind
`working_tx_index`. Each selected variant must justify its own binding and
continuation. Report any unmodelled semantics needed by the rule as
**unsupported**. The existing experiment covers the scalar default setter.
These additional offers illustrate the coverage required for a broader claim.

The current facade always rejects transactional field assignment with
`AttributeError`, even in a transaction. It needs a read-only contract of
its own. In-place mutation of a returned collection, initialization, rollback
and commit are outside these setter contracts.

## Language reference

This is the original Lark extension sketch. The local compiler incorporates
these declarations directly in `src/yidl/concept_grammar.lark`.
The starter syntax uses one collection with a single identity property.
Existing `matcher_input`, `where_clause`, `qname` and `literal_expr`
supply the underlying syntax. The optional filter selects declarations.
A runtime condition such as an inactive transaction belongs in a predicate.

```lark
%extend concept_member: obligation_decl
%extend contribution_member: prove_decl

obligation_decl: "obligation" CNAME "(" matcher_input ")" where_clause? obligation_body
obligation_body: "{" "subject" contract_call requirement+ "}"
requirement: "require" contract_call
contract_call: qname "(" [contract_arg ("," contract_arg)*] ")"
?contract_arg: qname | literal_expr
prove_decl: "prove" obligation_ref "using" proof_source
obligation_ref: qname "[" qname "]"
proof_source: qname | obligation_ref
```

### Binding and checking rules

1. **Declare.** Resolve the input collection in the effective concept.
   Index each instance by assembly and class context, qualified obligation
   name and declared record identity. For a filtered collection retain the
   source identity. Reject ambiguous or absent identity information. The
   optional `where` can read declaration facts only.
2. **Specify.** Resolve the subject selector and typed predicates in the
   verification library for that concept. Pass the resolved subject implicitly
   to each predicate. All requirements form a conjunction. Reject unknown
   names, invalid arguments and subject-type mismatches. No selector,
   exception type or transaction policy is built into the generic grammar.
3. **Offer.** Resolve the bracketed key in the contribution's input scope.
   A bare name after `using` names a proof rule. Give the rule the goal, the
   selected subject's actual composition evidence and its bindings. It may
   assemble several fragment proofs. It cannot change applicability, replace
   a goal or attach evidence to a different subject.
4. **Reuse.** An indexed name after `using` refers to a previously established
   theorem in the dependency graph. Verify that its conclusion supplies the
   requested goal for the same subject and bindings under available assumptions.
   Reject cycles, self-reference and stale evidence. Resolve dependencies
   independently of source order.
5. **Check coverage.** Reconcile required instances and offers after composition.
   Report a missing subject, missing offer, unmatched key or duplicate offer
   explicitly. This draft permits one offer per instance. Multiple underlying
   lemmas can be combined by that rule. A derived concept retains base
   obligations. Replacement of an implementation requires checking the new
   evidence against those same obligations.

For example, a derived concept could name the same policy for a narrower
population of fields. This deliberately redundant example shows how an
existing proof can be applied without running the guard rule a second time.

```yidl
    obligation AuditWritePolicy(field: ManagedFields) where FieldName == "audit" {
        subject DefaultSetter(field.FieldId)
        require RejectsWithoutTransaction(
            field.FieldOwner, field.TxKeyKey, RuntimeError
        )
        require ReachesEditWhenAuthorised(field.FieldOwner, field.TxKeyKey)
    }
```

Inside a contribution selected only for those audit fields, reuse the
checked result for the same setter.

```yidl
        prove AuditWritePolicy[FieldId] using RejectInactiveWrite[FieldId]
```

This line requires an independently declared `AuditWritePolicy`. It cannot
prove a stronger claim such as successful commit, or transfer a default
setter proof to a working setter.

### Verification library proposed for Lifecycle

| Symbol | Meaning |
|---|---|
| `DefaultSetter`, `WorkingSetter` | Resolve one setter by field identity and facade in the effective class. |
| `RejectsWithoutTransaction` | Given the declared owner, key and exception type, require rejection and field preservation when that group is inactive. |
| `ReachesEditWhenAuthorised` | Given the declared owner and key, require entry after successful guard checks. |
| `RuntimeError` | The Python built-in exception type, with binding resolution checked. |
| `GuardedSetter` | Construct evidence for the two predicates from the composed setter, the transaction mapping and the reusable guard lemmas. |

These are proposed library interfaces. How libraries are packaged and made
available to the compiler remains open. A verification run must identify the
definitions used. A library cannot turn an arbitrary name into a trusted fact.

## How to challenge the proposal

| Deliberate change | Required observation |
|---|---|
| Remove the property matcher result for `audit` | The original obligation still requires a setter. Report the missing subject. |
| Bind the first guard to the default group while only that group is active | The group equality fails. Assigning the existing value can return normally, contradicting mandatory rejection. |
| Bind both checks to that wrong active group | A changed value can reach an unauthorised update. |
| Move equality return above the guard | An equal assignment can escape without raising. |
| Always raise | Rejection alone can hold. Authorised entry fails. |
| Change a comparison after the guard without changing scope or bindings | Reuse the open theorem if the continuation premises still hold. |
| Introduce a same-scope `yield` in the comparison hole | Reassess the entire function. Synchronous setter semantics cannot certify a generator. |
| Omit proof coverage for the optional thaw variant | Report the uncovered input condition for a family claim, even if every plain scalar example passes. |

These are proposed acceptance cases. Failure to apply one rule leaves a goal
open. A **disproven** result requires checked evidence of a counterexample
or negation.

## Checks performed on this draft

Using YIDL `f1ef88f` and Lifecycle `e247dc9` as source references, the original
Lark grammar plus the extension above parsed all eight Lifecycle YIDL files.
In memory, the managed-field source accepted both facade declarations and the
four corresponding proof offers. A separate parse exercised a filtered
obligation and a reference to another theorem. Removing the subject, the
obligation key or the proof source produced syntax errors.

The Python example ran against the local Lifecycle package with its compiled
code cache disabled. Direct and working-facade assignments passed the checks.
The current facade rejected assignment with `AttributeError` during an active
audit transaction. These checks exercise grammar and existing Python behaviour.
The subsequent [standalone experiment](../docs/validation/obligations/README.md)
implements the default scalar setter case and generates a portable Lean file.
The working facade and general coverage analysis remain open.
