# Lean productions in YIDL

**Design and implementation plan · local implementation**

This phase adds author-defined Lean productions to the existing YIDL project.
The primary use case is a library author defining a predicate and a proof rule
once, then applying them across contributions without modifying the compiler.

- [Requirements](YidlObligationRequirements.md) describe the intended guarantees.
- [Lifecycle syntax proposal](YidlObligationSyntax.md) gives the original use case.
- [Running examples and proof boundaries](../docs/validation/obligations/README.md)
  describe the supported subset and runtime evidence.

## Author a library

A file may export a concept containing only Lean productions. Each `emit`
introduces Lean commands. Each `apply` expands a named dependency at first
use. The compiler rejects cycles and missing dependencies. Definitions shared
by several productions appear once. Keep imports in a shared first production
when emitting a standalone module. Assembly verification supplies `import Std`.

```yidl
export concept Library

concept Library {
    production Values -> lean {
        emit $[
            def twice (n : Nat) := n + n
        ]$
    }

    production Laws -> lean {
        apply Values
        emit $[
            theorem twiceZero : twice 0 = 0 := rfl
        ]$
    }
}
```

For a file named `Library.yidl`, run these commands in an environment containing
this checkout of YIDL and Lean 4.

```sh
python -m yidl.lean Library.yidl --concept Library --production Laws -o Laws.lean
lean -DwarningAsError=true Laws.lean
```

The standalone route emits authored commands. Use normal Lean functions,
binders and namespaces for parameters and scope. No textual placeholder
replacement, inference of Python semantics or automatic proof search over
arbitrary programs is implied.

## Apply a proof production

[SlotRules.yidl](../docs/validation/obligations/SlotRules.yidl) defines
`SlotSemantics` and `RestoreSlots`. The latter applies the former and supplies
two lemmas. [Rollback.yidl](../docs/validation/obligations/Rollback.yidl)
imports that library, extends its concept and declares two obligations.

```yidl
obligation Restore(field: Fields) {
    subject Change(field.FieldId)
    require PreservesCurrent()
    require ClearsPending()
}

obligation ClearAudit(field: Fields) where IsAudit == True {
    subject Change(field.FieldId)
    require ClearsPending()
}
```

Each of the two alternative reset contributions offers
`prove Restore[FieldId] using RestoreSlots`. Only the audit contribution adds
`prove ClearAudit[FieldId] using Restore[FieldId]`. This projects one conjunct
of the previously established, more general theorem. It cannot silently use
a weaker result to satisfy a stronger claim.

### Contract between the library and compiler

| Source construct | Generated Lean meaning |
|---|---|
| `obligation O(x: D)` | A theorem `verify_O` universally quantifies a `D.Row` under `D.Valid row`. The library defines both. |
| `x.P` | A projection `D.P row`. YIDL validates that the source record has the property. |
| `where P == v and Q == w` | A premise on input facts, independent of matcher selection. |
| `subject S(x.P)` | A model value `S row (D.P row)`. The subject owns the connection to the implementation. |
| `require R(x.Q)` | The proposition `R subject (D.Q row)`. Multiple clauses form a conjunction. Unqualified argument names denote Lean constants. |
| `prove O[Key] using L` | Expand production `L` and apply the lemma `L.R row valid` for each required predicate. Lean checks the goal and any remaining premises. |
| `prove O[Key] using B[Key]` | Reuse only the same subject, collection and identity. B's conditions must be a subset of O's, and its conclusions must include every requested conclusion. |

Use one record identity property, inherited through a computed view.
The current emitter supports closed root productions and single-row matcher
edges. A domain adapter can explicitly supply an indexed-to-declared row
projection. Its correctness is a trusted premise. The emitter follows rule
specificity, weight and stable priority. Each alternative includes the
negation of earlier matches. The default is available only when all rules
miss. The generated theorem requires **exactly one** applicable proof offer
for every eligible row. No offers, extra offers or missing branches block
verification. The rule that supplies an offer and the other rules that could
have been selected must all be considered.

## Implementation plan and status

| Step | Result | Remaining boundary |
|---|---|---|
| 1. Extend the existing concept grammar and lower contracts to data | [Grammar](../src/yidl/concept_grammar.lark), [parser](../src/yidl/obligation_parser.py) and [proof plan](../src/yidl/obligations.py) retain declarations, evidence and provenance separately. | Composite keys, arbitrary predicates in filters and parameterised text macros are outside this phase. |
| 2. Compose library productions and theorem dependencies | Imports through concept inheritance, first-use ordering, duplicate and cycle checks, and compatible theorem reuse are implemented. | Reuse checks structural inclusion. It does not search for general logical implications. |
| 3. Generate independent Lean candidates | [Emitter](../src/yidl/lean.py) writes the requested production or every mandatory claim of the selected assembly. Generation never runs Lean. | Lean resolves the authored mathematical identifiers, signature compatibility and proof terms. There is no automated four-outcome verifier yet. |
| 4. Exercise two routes | The managed guard uses the Astichi model. A separate rollback library uses two matcher alternatives and a narrower theorem that reuses the broader result. Coverage tests remove and duplicate offers. | A [separate check](../docs/validation/obligations/check_rollback.py) links both assembled example bodies to the rollback model. It assumes simple slot writes and a faithful translator. |
| 5. Extend coverage to Lifecycle | Executable examples cover factory dependencies, field lifetimes and recorded observations for all ten policies. | The observations establish specific runs. A general proof of the harvester, arbitrary callbacks or Python execution remains open. |

## Lifecycle models and remaining work

The [general policy proofs](../docs/validation/obligations/PolicyFamilies.md)
cover ten obligations, arbitrary field IDs, modelled group routing and
schedules of arbitrary length. They reuse 39 materialized configurations.
The [binding and traversal checks](../docs/validation/obligations/BindingAndTraversal.md)
compare 41 real production routes against independent requirements and
verify the translated factory traversal over arbitrary finite closed graphs.
The Python adapters, input harvesting and execution of the plan remain
trusted. The checks live in validation and leave production APIs unchanged.

The [Lifecycle validation example](../docs/validation/obligations/LifecycleModels.md)
now exercises each of the five planned areas. Its input is the selected AST
of a real 15-field class. [The library](../docs/validation/obligations/LifecycleModels.yidl)
contains 25 theorems. Runtime observations remain a separate regression check.

| Area | Implemented evidence | Further generalisation |
|---|---|---|
| Completion | Both groups' rollback and publication bodies, default preparation, transient reset and isolation of the other group's slots. | Prove dispatch and token handling across arbitrary group tables and hooks. |
| Initialization | Constructor signature, supplied and absent branches, hidden provider call count, shared defaults and lazy initialization. | Vary declarations and dependency graphs independently, including partial factories and failures. |
| Access | Storage for distinct receiver IDs, read-only references, lazy assignment and active and inactive setter paths. | Verify descriptor dispatch, conversion and alias behaviour for richer collections. |
| Ownership | Immediate and transactional references, a later refusal after acceptance, callback order, shared holders and underflow. | Specify any additional guarantees for external effects and callbacks explicitly. |
| Coverage | Three index collections checked for the fixture, plus symbolic selection and binding checks for 41 routes across arbitrary input rows. | Cover the other routes, dynamic resolution, shared holes and correspondence from declarations through executable Python. |

A useful measure of reuse is the amount of proof code that changes when
adding a new implementation of an existing contract. The mutation tests
hold every contract fixed while changing the implementation.

## Trust and diagnostics

A successful generator exit means that it produced a candidate. Run Lean
separately, inspect the goal, validity assumptions and `#print axioms` output,
and treat unchecked premises as outstanding. A failed proof attempt alone
does not refute the claim. Only run trusted Lean sources. Author-supplied
commands can contain axioms, tactics and executable metaprograms.

The compiler can check selection and assemble a proof over a library model.
It cannot guarantee that a handwritten model describes the Python template.
In particular, an empty validity domain or a predicate that always holds can
make an unhelpful theorem easy to prove. Include positive examples, negative
mutations and independent domain coverage checks. The field trace experiment
checks the expected population separately to catch a missing observation.
