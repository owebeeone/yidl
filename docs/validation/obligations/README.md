# Checking YIDL proof obligations with Lean

The [language design](../../../dev-docs/YidlLeanProductions.md) explains how
to author and reuse Lean productions. The examples below answer different
questions. Each generated Lean file can be checked on its own with Lean
4.37.0 and its standard library.

| Question | Input and checked artifact | Scope of the answer |
|---|---|---|
| Can the same obligations be stated without a concrete class? | [Family obligations](FamilyObligations.yidl) + [proof library](PolicyFamilies.yidl) → [PolicyFamilies.lean](PolicyFamilies.lean) | Ten general obligations and composition laws over arbitrary modelled inputs and schedules. See [conditions and limits](PolicyFamilies.md). |
| Does the setter check its own transaction before editing? | [Managed.yidl](Managed.yidl) → [Managed.lean](Managed.lean) | Family theorem over the translated open Astichi setter, under the indexed-row and helper assumptions below. |
| Does a different transaction suffice? | [challenge.py](challenge.py) → [WrongGroup.lean](WrongGroup.lean) | Checked counterexample for an intentionally miswired setter. The generated Python reproduces the bypass. |
| Can a narrower obligation reuse a theorem that covers both matcher cases? | [SlotRules.yidl](SlotRules.yidl) + [Rollback.yidl](Rollback.yidl) → [Rollback.lean](Rollback.lean) | Every row of a handwritten transition model. Both matcher alternatives must supply evidence. |
| Do the generated reset functions implement the model? | [check_rollback.py](check_rollback.py) → [RollbackAssembly.lean](RollbackAssembly.lean) | Both audit flags and every initial slot value for the two single-field assemblies translated from the emitted Python AST. |
| Can valid factory inputs form a cycle? | [FactoryChecks.yidl](FactoryChecks.yidl) → [FactoryChecks.lean](FactoryChecks.lean) | No nonempty path returns to its start if the rank and declaration checker accepts. |
| Does the factory traversal find every cycle and only genuine cycles? | [Traversal.yidl](Traversal.yidl) + [Lifecycle body](TraversalBody.txt) → [Traversal.lean](Traversal.lean) | [Traversal proof](BindingAndTraversal.md#factory-traversal) for all finite, closed factory graphs, including exact coverage and provider order on success. |
| Does the selected code get the right inputs? | [Compiled routes](binding_capture.py) + [role requirements](binding_contracts.py) → [BindingPlan.lean](BindingPlan.lean) | [Binding proof](BindingAndTraversal.md#binding) for 41 routes, with separate checks on three index builders. |
| What survives rollback, publication or release? | [FieldLifetime.yidl](FieldLifetime.yidl) → [FieldLifetime.lean](FieldLifetime.lean) | Laws for abstract slots, references and explicit release events. |
| Do real objects exhibit the ten expected policies? | [FieldPolicies.yidl](FieldPolicies.yidl) + [observations](Observations.lean) → [FieldPolicies.lean](FieldPolicies.lean) | Ten finite observations with a separate check that the entire expected population is present. |
| Do the generated methods satisfy their contracts across different inputs? | [LifecycleModels.yidl](LifecycleModels.yidl) + [captured assembly](LifecycleInput.json) → [LifecycleModels.lean](LifecycleModels.lean) | 25 theorems about a 15-field class with two transaction groups and the selected binding methods. [Scope and mutation tests](LifecycleModels.md) describe the assumptions. |

## Reproduce the results

From this directory, check the saved artifacts with Lean on the shell path.
The counterexample file must pass because its theorem asserts the defect.

```sh
for file in *.lean; do
    lean -DwarningAsError=true "$file" || exit 1
done
```

To regenerate, start at the YIDL repository root. Use a trusted checkout,
Python 3.12 with YIDL's dependencies and pytest, the sibling Astichi checkout
with its open-fragment experiment and the sibling Lifecycle environment.
Lean commands and Python examples can execute user code. Generation and Lean
checking are separate steps. Only check fresh output from successful commands.

```sh
export ASTICHI_LOWER_ENGINE=python PYTHONPATH=src:../astichi/src
D=docs/validation/obligations
py=.venv/bin/python
"$py" "$D/generate.py" "$D/Managed.yidl" -o "$D/Managed.lean"
"$py" "$D/challenge.py"
"$py" -m yidl.lean "$D/Rollback.yidl" --source "$D/SlotRules.yidl" \
    --concept Rollback -o "$D/Rollback.lean"
"$py" "$D/check_rollback.py"
"$py" "$D/policy_families.py" --check
"$py" "$D/binding_plan.py" --check
"$py" "$D/traversal.py" --check
"$py" -m yidl.lean "$D/FactoryChecks.yidl" --concept FactoryChecks \
    --production Examples -o "$D/FactoryChecks.lean"
"$py" -m yidl.lean "$D/FieldLifetime.yidl" --concept FieldLifetime \
    --production Checks -o "$D/FieldLifetime.lean"

lc=../yidl-lifecycle/.venv/bin/python
"$lc" -B "$D/observe.py"
"$lc" -B "$D/observe_factories.py"
"$lc" -B "$D/observe_fields.py"
"$lc" -B "$D/capture_lifecycle.py" --check
"$py" -m pytest -q "$D" tests/generation/test_obligations.py
```

The field observation script rewrites `Observations.lean` and
`FieldPolicies.lean`. Expectations stay in the YIDL source. The tests also
run on saved observations without a live Lifecycle installation. They check
artifact reproducibility, proof reuse, unsupported shapes and negative cases.
The capture command separately checks the saved methods against the live
builder. Omit `--check` to refresh the assembly and its Lean candidate, then
review the changes and check the resulting file with Lean.
For a separate module replay, compile a copy of each file in a temporary
directory with `lean -DwarningAsError=true -o Managed.olean Managed.lean`
and run `LEAN_PATH=. leanchecker -v Managed`, substituting each module name.
Inspect the printed axiom dependencies of the theorems as well.

## Ten field policies

[observe_fields.py](observe_fields.py) constructs real Lifecycle objects and
records the following entries in order. Flags use 1 for true and 0 for false.
A rejection flag checks the specified exception class. Each row has its own
YIDL obligation. The shared proof rule compares it with an independently
written expected vector. The names and their order must also match, so a
missing field cannot make its obligation vacuously true.

| Marker | Observable contract in this example | Trace columns in order |
|---|---|---|
| `field` | A supplied value bypasses its factory. Required and hidden inputs follow their initialization policy. Plain edits survive rollback. | Default, factory result, hidden default, calls, hidden in signature, value after rollback, explicit override, total calls, missing input raises TypeError, supplied input, hidden derived value |
| `const` | Replacement raises AttributeError with and without an active transaction. This says nothing about in-place mutation. | Initial value, rejection outside, rejection inside, final value |
| `lazy` | The first read calls the factory once, subsequent reads reuse the result, and replacement raises AttributeError. | Initial calls, first read, second read, final calls, rejection |
| `managed` | Inactive writes raise RuntimeError. Rollback discards the pending edit and commit publishes its replacement. | Rejection, current during edit, working during edit, after rollback, after commit |
| `transient` | Both outcomes discard the temporary assignment. | Baseline, working value, after rollback, after commit |
| `owned` | Replacement needs a transaction, rollback restores the original reference and a successful commit accepts the new one. | RuntimeError outside, original restored, committed identity matches, accepted flag |
| `binding` | An immediate reference replacement survives rollback. | Initially empty, same replacement after rollback |
| `local_store` | Storage belongs to the instance and survives rollback. | In signature, initial value, after rollback, fresh instance value |
| `initvar` | A hidden factory supplies two dependants once and refuses an explicit constructor argument. | In signature, calls, first derived value, second derived value, explicit input raises TypeError |
| `classvar` | A shared value is visible to class, instance and dependent factory. | In signature, class read, instance read, derived value |

Removing the `binding` row fails the population theorem. Changing the derived
`classvar` value from 15 to 42 fails the value check. These are deliberate
mutations of the observations. The result for this table is comparable to
a regression test. Lean cannot infer general behaviour from these samples.
The [method-level proofs](LifecycleModels.md) use a separate input obtained
before any example executes.

## Reuse, factory dependencies and lifetimes

`Restore` requires both preservation of the committed value and clearing of
working and staged slots. `ClearAudit` reuses the second conjunct on audit
rows. Omitting a proof offer for a reachable branch or duplicating the reset
edge breaks coverage. A default offer cannot excuse a missing audit offer.
`SlotRules` supplies the semantics by hand. The generic theorem alone
cannot detect a change in the Python reset template.

The additional [assembly check](check_rollback.py) compiles the same YIDL
source, builds one field with ID zero for each audit flag, and reads the
executable AST after Astichi has filled the reset hole. The translator accepts
a plain rollback function with sequential assignments of `None` to the
working or staged slots. It translates each assignment in order. The
`CheckAssembly` production proves that both translations agree with
`resetSlots` for every initial slot state, then applies `verify_Restore` to
the translated bodies. Dropping the second assignment in either branch
breaks the equivalence proof. A call to an unknown helper stops translation.

This assumes ordinary slot assignment and a faithful translator. The two
ASTs come from the example production, which is smaller than Lifecycle's
complete rollback machinery. The check does not cover arbitrary descriptors,
callbacks, additional fields, or different generated bodies for other IDs.

The factory model requires an eligible provider for each ordinary parameter,
even when the provider occurs later in the declaration. It allows `cls` and
opted-in `self` for construction. `current` and `working` are unavailable
here. An `initvar(init=False)` requires a default or a factory. Strictly
increasing ranks on factory dependencies rule out cycles of any length.
[observe_factories.py](observe_factories.py) supplies real harvested facts
and checks the schedule for a forward reference. The provider `height`
precedes `volume`. Lifecycle and Lean also reject an unknown parameter and a
mutual dependency. The [traversal proof](BindingAndTraversal.md#factory-traversal)
covers the algorithm that constructs an order from the graph. Recovering the
full graph from arbitrary Python signatures remains an assumption.

The lifetime model treats values as scalar identities. Clearing an overlay
does not undo mutations through aliases. A later failure can leave an earlier
owned candidate accepted even though its original reference remains current.
The explicit release model rejects underflow, preserves other holders and
makes finalization idempotent. A finalizer event assumes the runtime calls
it. It establishes neither the timing of garbage collection nor the success
of an external cleanup hook.

## Managed guard and wrong-group witness

[observe.py](observe.py) executes the generated builder with two indexed
fields and the shared state of a real Lifecycle instance. It tests both
comparison policies. In separate fault injections the script changes the
port and then supplies a bad input row with the original port. See the
[binding example](BindingAndTraversal.md#binding). The proof in
`Managed.lean` needs no concrete class.

For any finite ordered list of managed scalar fields in one class, any ordered
group table containing their groups, any active-group function and any
comparison continuation, the model produces the declared list of field IDs.
For each field, any proposed natural value and any initial model state, it
establishes both parts of the obligation.

- An inactive owning group causes `RuntimeError`, unchanged current and working
  values for that field, and no entry into the edit body. A group lookup may
  update internal bookkeeping.
- An authorised guard reaches the edit body with the post-lookup state.
  The comparison can still return early. There is no claim of successful
  assignment, publication, rollback or collection isolation.

The class projection uses the default setter, comparison template, matchers
and contributions from Lifecycle's `lifecycle_managed.yidl` at `e247dc9`.
The example adds annotations, a minimal class shell and a single-class phase
over indexed fields. It omits unrelated phases and the multi-class filter.

1. [production.py](production.py) uses the YIDL compiler to obtain the proof
   plan and the assembly plan from the same file. The managed adapter checks
   the field schemas, targets, proof offer and actual bindings. It supports
   one subject and the two stated predicates. The reusable proof definitions
   live in the `TransactionFacts` and `GuardedSetter` productions.
2. [generate.py](generate.py) passes the selected setter template to Astichi's
   open-fragment adapter. The generated `model_stage0` still takes an index
   and an optional block. The comparison matcher chooses between the fallback
   and an insertion based on the field's `Compare` fact at generation time.
   The transaction check happens when the setter executes.
3. The identity template is checked for its supported lexical shape. Python
   identity is outside the natural-number semantics. The theorem quantifies
   over **every** model block for the insertion. It can establish the guard
   independently of the result of an identity test.
4. The model gives each valid indexed row the position of its declared group
   in the class's key table. Lean proves lookup at that position yields the
   declared group. The real contribution supplies the index expression.
   Replacing `TxIndex` with `0` leaves the declared group unchanged and
   breaks the proof of `wired`.
5. [challenge.py](challenge.py) makes that substitution in memory. With only
   group zero active, the field owned by group one returns normally on an
   equal assignment and accepts a pending seven on a changed assignment.
   Lean proves these observations and the negation of inactive rejection.
   The Python comparison reproduced both effects. This defect was introduced
   solely for the experiment.

## What remains trusted

The mathematical input represents one well-formed indexed row per managed
declaration in field order, preserving distinct IDs, names, slots and owning
class. The transaction table uses canonical group IDs. The Python operation
that builds these rows and the runtime helper checks are outside the proof.
The activation model abstracts the other authorisation checks. Proving
coverage of model rows does not prove that the real harvester emitted them.

The YIDL-to-model translation, fragment translation, name hygiene, descriptor
dispatch and Python execution remain trusted boundaries. The generated Lean
file can be checked independently, but Lean cannot attest to the fidelity of
those translations from the file alone. The managed adapter accepts a
single class and a restricted matcher shape. It rejects unsupported nested
productions and working-facade variants. The rollback example exercises
inheritance and theorem references separately.
