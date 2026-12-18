# Lifecycle proofs from the generated methods

[Proof library](LifecycleModels.yidl) · [Lean output](LifecycleModels.lean) ·
[Reproduction commands](README.md#reproduce-the-results)

For class-independent laws see [General Lifecycle policy proofs](PolicyFamilies.md).

The unit of verification here is **one generated class over arbitrary
modelled inputs**. For example, the hidden provider theorem covers every
result the seed factory could return and every total function used for
its two consumers. It does not quantify over every class Lifecycle could
generate. The [open setter proof](Managed.lean) addresses a different
question about a family of managed scalar setters.

## Where each side comes from

1. [Capture](capture_lifecycle.py) harvests a 15-field class covering all ten
   markers, then builds the real Lifecycle module from the same container
   used for the indexing evidence. The capture retains declarations separately
   from the three index collections. It takes selected methods from the
   executable Python AST and two binding methods from the installed source.
   [The snapshot](LifecycleInput.json) allows offline verification.
2. [The adapter](lifecycle_models.py) checks the constructor shape, receiver
   bindings and supported signatures. [The translator](lifecycle_lower.py)
   follows assignments, both arms of conditions, normal returns, errors,
   factory calls and acceptance events. It substitutes the remaining statements
   in each branch so a return or exception skips subsequent writes.
3. The YIDL library emits a vocabulary, then the adapter inserts the translated
   methods. The library's `Proofs` production applies the separate mathematical
   contracts. Lean checks the assembled file. The implementation and the
   predicates come from separate sources. A new method body can invalidate
   the claim without any change to its proof production.

Running the capture with `--check` tests for drift in both the live assembly
and the generated Lean text. Lean itself can check the saved proof without
Python. The [regression tests](test_lifecycle_models.py) deliberately change
the captured implementation while retaining the same proof library.

## What the 25 theorems establish

| Production | Checked claim | Fault injected during validation |
|---|---|---|
| Population | The five declared transactional fields resolve exactly once to the correct group and kind. A generic lemma derives per-declaration membership from population equality. | Remove the audit index. Its individual goal identifies the missing field. |
| Completion | Rollback preserves all committed values and the other group. Successful preparation stages the working values in acceptance order. Successful publication replaces the prepared values, clears overlays and leaves transient baselines intact. | Clear another group's working slot, publish a transient value or omit an acceptance callback. |
| Constructor | Required and hidden parameters have the specified signature. An override bypasses its factory. A hidden seed supplies two consumers once. The shared class value reaches the dependent factory. | Reverse the override condition or invoke the seed twice. |
| Access | Constant references reject assignment. A lazy value can be set before first read, a read caches it, and later replacement fails. Instance storage is isolated for distinct receivers. Immediate bindings survive rollback and a shared owned reference remains current. | Make a constant writable or redirect the cache, local store or binding write. |
| Transactions | Both editable facades reject writes to all five transactional fields while their group is inactive. An authorised, changed value with no pending edit reaches the correct working slot. The current facade reads committed values. Its four explicit setters reject writes. The adapter checks that the transient property has no setter. | Check the default transaction for the audit field. |
| Finalizers | The default finalizer sets the closed flag before the hook observes it. A second invocation adds no call. Explicit release preserves other holders, closes at the last holder and rejects underflow. | Swap the flag and callback, permit release at zero, or close with one holder remaining. |

A refusal by the second owned candidate is a useful boundary case. The first
acceptance remains in the event history. Rolling back restores both original
references and clears the staged and working slots. A stronger claim that
rollback undoes every callback effect would be false.

## What remains trusted

- The proof uses one class layout, two ordered group keys and the selected
  body for each method. Harvesting, class dispatch, routing a transaction
  key to a method, helper internals, hooks and Python execution remain
  assumptions. The translation is small enough to inspect, but its correctness
  has not itself been proved. The adapter rejects unknown operations in the
  translated paths, including calls with unknown effects and invalid receiver
  aliases. It deliberately excludes unrelated methods.
- Slots contain optional natural numbers. An absent slot denotes `VOID`.
  In nullable binding slots a present zero denotes Python `None`. Other values
  model scalar data or reference identities. Equality uses model equality.
  Arbitrary Python equality, conversions, mutable collections, alias mutation
  and exceptions from user factories need additional semantics.
- The activation predicate abstracts a successful guard including any token
  and owner checks. The model assumes valid binding values, stable activation
  during a method, and a deterministic response from each acceptance hook.
  It records successful callbacks. A refusal stops preparation. The default
  publication theorem starts from a successfully prepared state and the
  preparation theorem gives that state when all callbacks succeed.
- Distinct receiver IDs own distinct storage in the heap model. Reference
  cleanup records the closed flag at hook entry. The proof assumes the
  finalizer runs, the flag accessor is faithful, and callbacks do not change
  the modelled slots. It gives no timing guarantee, proof of successful
  external cleanup, or prediction of Python garbage collection.
- The ten [runtime observations](README.md#ten-field-policies) remain separate
  regression evidence. Passing those checks alone does not prove these laws.
