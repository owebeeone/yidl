# Lifecycle bindings and factory traversal

These are two checks in YIDL's validation suite. They consume the sibling
Lifecycle and Astichi checkouts read-only. They change no production API.
A fresh capture tests the link to the checkouts. Lean can check the saved
modules without Python or those repositories.

## Binding

An audit field belongs to the audit transaction. Suppose the class assigns
index zero to the default transaction and one to audit. A correct setter
must check one. Two independent mistakes could make it check zero.

| Fault injected in [the runtime example](observe.py) | Result with only the default transaction open |
|---|---|
| Neither | The setter rejects equal and changed values. A later edit inside audit commits. |
| The contribution uses the wrong transaction expression | An audit edit reaches the working value. |
| The builder puts zero in the audit row's `TxIndex`, with the original contribution unchanged | The same unauthorized pending edit is possible. |

The last two are deliberately broken examples. Both leave the committed
audit value unchanged during the test. Both equality and identity policies
exercise all three cases.

### What is checked

1. [The capture](binding_capture.py) compiles Lifecycle's YIDL files and reads
   the module and class productions. It projects 41 routes with 86 choices
   including defaults. It checks the roots, class context, owner tests,
   supported collection filters and relative application order. It expands
   matchers in stable descending weighted condition order. A missing route,
   duplicate, unknown condition shape or unexpected writer to an audited
   hole can stop capture. Other known contributors to shared holes are
   listed separately and remain outside the projection.
2. [The requirements](binding_contracts.py) describe the expected choices,
   templates, identifiers, external ports, target holes, paths, indexes
   and ordering properties independently of the compiled concept.
   [The emitter](binding_plan.py) turns each side into a Lean function.
   The same renderer is used on both sides and is trusted. The comparison
   deliberately requires definitional equality, so an equivalent rewrite
   may also require review.
3. [The Lean library](BindingPlan.yidl) supplies the dispatch semantics and
   [the generated file](BindingPlan.lean) checks each route by name.
   `allClasses` lifts the equalities to arbitrary lists of class and field
   records with a common role resolver. `foreignOwner` excludes rows owned
   by a different class on owner-filtered routes. A route with no matching
   choice and no fallback produces no contribution. This proves agreement
   with the contract even in that case. It cannot establish that two
   identical omissions were intended.
4. [The input checker](binding_inputs.py) compares the relevant Python AST
   from the three compiled transaction fact builders against an independent
   schema. This includes class ownership, key normalization, first-seen
   indexing, owner-qualified lookups, and slot and helper names. The later
   transient working-default argument builder is outside this check.
   Lean models a per-class table beginning with the default and assigns a
   fresh key the previous table length. `assignedKey` proves that the index
   assigned at any point still selects that key after every later insertion.
   `defaultIndex` keeps zero reserved. `noCollision` distinguishes different
   keys in a single table. `managedGroup` links the selected setter port to
   the final key **assuming the row carries the index computed at that step**.
   The AST comparison is evidence for this assumption, not a Lean proof of
   Python dictionary semantics.

The route set covers the contributions used by the 39 [policy
configurations](PolicyFamilies.md). It also includes competing branches.
A checked route to a mapped binding, for instance, says nothing about the
correctness of that binding's callback. Other routes, runtime name lookup,
ordering of competing inserts, input harvesting, Astichi lowering and the
execution of generated Python remain outside the universal result. The
[tests](test_binding_plan.py) change single roles and choices, remove a
route, corrupt index builders and recompile a temporary copy of Lifecycle
with a setter wired to field order. The independent contract stays fixed.

## Factory traversal

The [rank check](FactoryChecks.yidl) asks whether an order, once supplied,
respects dependencies. The [traversal proof](Traversal.lean) asks whether
the algorithm actually produces such an order and diagnoses cycles.

[The adapter](traversal.py) gets the actual operation from the compiled
system and passes its Astichi composable to the open-fragment observer.
It also emits YIDL's runtime and checks the complete inserted function,
including the context binding, against that composable. A mismatch stops
the live check. The [saved input](TraversalBody.txt) is the complete
emitted operation body. Offline replay compiles it back into an Astichi
fragment. Run the live check to include insertion and resource selection.

Astichi Lean generates the two sorted record reads, the scan and the
visitor including membership tests, recursive target and finish order.
YIDL checks the surrounding driver, adjacency expression and shape of
the diagnostic callback. [The proof productions](Traversal.yidl) supply
the expected input collections, ordering keys and correctness arguments.
The validation adapter no longer generates a second visitor from raw
resource text. Use the sibling Astichi checkout with its record projection.
The standalone executable AST path showed a lambda binding discrepancy.
The checked YIDL runtime uses the emitted operation, which retained the
binding in this case.

For one class, take all factory IDs as roots. An edge goes from a consumer
to a provider. Each provider must be in the root list. Natural numbers
represent distinct IDs, and each adjacency list is already in visit order.
The proof admits arbitrary root and provider orders, repeated references,
disconnected graphs, self-loops and the empty graph.

| Lean result | Guarantee |
|---|---|
| `inputOrder` | The class and field inputs are permutations of their respective collections, in nondecreasing class and field order. |
| `fromRecords` | The model yields one traversal result per ordered class, subject to an explicit resolver giving a closed graph per class. |
| `traversalCorrect` | The model never exhausts its recursion budget. A reported vertex belongs to a nonempty path back to itself. |
| `rejectsIffCycle` | The traversal reports a cycle exactly when one exists among these vertices. |
| `acceptsIffAcyclic` | Every acyclic input yields a schedule. |
| `orderedOnce` | The schedule contains exactly the input IDs without duplicates. Every provider appears strictly before its consumer. |

The active stack contains distinct ancestors. Recursing into a new vertex
therefore consumes one of finitely many available positions. Encountering
a finished provider can reuse its result. Encountering an active ancestor
closes a path. The model stores completed IDs in reverse order, then
reverses once on success. Python can append more IDs while unwinding a
cycle. The diagnostic prevents that partial order from being published,
so the model discards it at the first cycle.

[The differential test](test_traversal.py) executes the checked Python
slice and the Lean implementation on every directed graph of size zero
through three, with self-edges allowed. The 531 graphs each run with
forward and reversed roots. All 1,062 comparisons must agree on the exact
schedule or first repeated vertex. This finite test exercises the translation.
The Lean theorem is unbounded in graph size. Two sort-key changes and
four visitor mutations break the proof. Six unsupported changes stop
translation. A separate check rejects a mismatched runtime insertion.

The full operation remains partially modelled. The resolver is a parameter
of the theorem, so the result assumes complete edge discovery,
valid IDs and metadata, a working diagnostic sink and no unrelated prior
diagnostic. Record reads assume pure, nonnegative integer ordering keys.
The proof does not verify signature inspection, the text or full path
of a reported error, Python recursion limits, memory availability, or
execution of arbitrary user factories. No production defect was found in
these checks.

## Reproduce

Use the [validation environment](README.md#reproduce-the-results) from
the YIDL repository root. The live capture commands compare fresh results
with the saved files without replacing them.

```sh
D=docs/validation/obligations
py=.venv/bin/python
export ASTICHI_LOWER_ENGINE=python PYTHONPATH=src:../astichi/src
"$py" "$D/policy_families.py" --check
"$py" "$D/binding_plan.py" --check
"$py" "$D/traversal.py" --check
"$py" -m pytest -q "$D/test_binding_plan.py" "$D/test_traversal.py"
../yidl-lifecycle/.venv/bin/python -B "$D/observe.py"
../yidl-lifecycle/.venv/bin/python -B "$D/observe_factories.py"
lean -DwarningAsError=true "$D/BindingPlan.lean"
lean -DwarningAsError=true "$D/Traversal.lean"
```

Omit `--check` to regenerate the candidates. Review the source changes and
run Lean separately. The portable binding test reads only the frozen
compiled route definitions from the saved module and rebuilds the
requirements from source. A current checkout is necessary to detect drift
in the real production plan or input builders.
