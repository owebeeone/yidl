# Domain-name isolation

**Design draft · language and verification proposal**

Date: 25 December 2026. Status: design only. Nothing here is implemented, and
this document authorises no change to YIDL, Astichi or any package. The user
asked for it after a probe found field names that break generated classes; see
`dev-docs/FieldNameCollisionFindings.md` in the `yidl_undoable` repository.
The [plan](YidlDomainNameIsolationPlan.md) turns this into work and departs
from it in one place: the check applies to declared names, not to every
`ident` binding.

## Summary

A YIDL package takes names from the user's model, such as field names, and
writes them into generated Python as identifiers. The templates have names of
their own. Nothing keeps the two apart, so a user's name can change what a
template's name means, or the reverse.

This design states the missing guarantee as one property, shows that it
reduces to a finite check on the templates, and says what each layer would
have to supply. The property is:

> Renaming a domain name changes the generated code only where that name was
> supplied.

The existing [obligation experiment](../docs/validation/obligations/README.md)
lists name hygiene as a trusted boundary. Its 229 theorems all check while a
Lifecycle class with a field called `state` returns the wrong object. This
design moves that boundary inside the checked claim.

## Terms

- **Domain name.** A string from the input model that reaches the output as a
  Python identifier through an `ident` binding. It is a domain name because of
  where it came from, whatever its spelling.
- **Template name.** An identifier written in a template body, including a
  builtin the template reads.
- **Placement.** One place a domain name lands: the Python scope that receives
  it and the role it has there. A field name in Undoable has two placements, a
  keyword argument of `__init__` and a property in the class body.
- **Legal set.** The domain names a package accepts. Everything else is
  refused when the class is declared.
- **Exclusion set.** For one placement, the names a domain name must differ
  from for the generated code to keep its meaning.

## Evidence

On released Astichi 1.1.5 and YIDL 0.1.4, seven field names break Undoable and
five break Lifecycle. In Undoable, three return wrong data without raising.
They arise in four ways.

| Cause | Smallest form | Where it arises |
| --- | --- | --- |
| 1. A supplied parameter meets the function's own local | Host `def init(self, params…): state = self.start()` with a parameter named `state` gives `def init(self, *, state): state = self.start()` | Astichi's plain builder. No rename and no refusal. |
| 2. A supplied class-level name hides a name the class body reads | A property named `schema` or `property` in a class body that reads `schema` or `@property` | Python's class-scope rule. Astichi emits what the templates ask for. |
| 3. The supplied name is the one renamed | An accessor named `fact` beside a comprehension over `fact` becomes `fact__astichi_scoped_1` | Astichi's assembly scope, which YIDL uses. The plain builder with `arg_names` does not rename it. |
| 4. A value slot replaces a supplied identifier | A piece with value slot `label` and identifier `label` gives `@'label'.setter` | Applying a value binding to a piece after its identifier binding. |

How far each was traced:

- **Cause 1** was reproduced with Astichi's plain builder alone.
- **Cause 2** was reproduced in plain Python.
- **Cause 3** was not reproduced outside Undoable. Instrumenting Astichi's
  Python engine at `cecabbc` during Undoable's generation shows the rename
  comes from `_apply_lower_block_operations`. That function renames any
  binding of an inserted piece that matches a name already available at the
  hole, and steps aside when the piece keeps the name. A name supplied through
  `ident` is not treated as kept. It also counts a comprehension's loop
  variable as available in the enclosing scope, which Python 3 does not.
- **Cause 4** was reproduced with Astichi alone: `bind_identifier` then `bind`
  on one piece gives `@'label'.setter`, and the reverse order gives correct
  code. `apply_external_bindings` replaces every load of a name spelled like
  the value slot. Where Undoable's assembly applies the two was not traced;
  it does not go through `AssemblyScope._build_with_adapter`, which flushes
  identifiers before values.

Astichi at `cecabbc` behaves the same for six of the seven names. For
`field_name` it now refuses the constructor line with a clear message, and
still emits `@'label'.setter` in the smallest form.

## The property

Let `G` be a concept's generation function, from an input model to a Python
module. Let `ρ` be a one-to-one renaming of domain names that maps legal names
to legal names. Let `ρ̂` be the same renaming applied to a module at exactly
the positions a domain name was supplied to: identifiers from `ident`
bindings and values from `external` bindings that carry the same name.

**Name independence:** for every valid input `m` and every such `ρ`,

```text
G(ρ(m)) = ρ̂(G(m))
```

and the two modules have the same binding structure: each identifier resolves
to the corresponding binding in both.

The second clause is the one that fails today. `G(ρ(m)) = ρ̂(G(m))` holds
textually for `state`: the parameter is spelled as supplied. What changes is
which binding the template's own `state` refers to.

Name independence is a statement about structure. It gives independence of
behaviour only if the runtime does not also look names up. A generated class
that inherits a base with an attribute `current` breaks on a field called
`current` whatever the generated module looks like. Those names are declared,
not derived; see [Declared exclusions](#declared-exclusions).

## Reduction to a finite check

A domain name can affect binding structure only through the scope it lands
in. For one placement `p`, define the exclusion set `E(p)` as the union of:

1. **Bound there.** Template names bound in the receiving scope: parameters,
   assignments, definitions, imports.
2. **Read through there.** Template names read in the receiving scope and
   bound outside it, including builtins. For a function scope this includes
   reads in nested functions that do not rebind the name. For a class scope it
   includes only reads made directly in the class body, since nested functions
   do not see class-level names.
3. **Available at the hole.** Names the assembler treats as present where the
   piece is inserted. Today this adds comprehension variables in that scope.
4. **Value slots of the same piece.** The name of every value slot on a piece
   that also has the domain name in a load position.

Then, for a concept with placements `P` and legal set `L`:

```text
(∀ p ∈ P. L ∩ E(p) = ∅)  ⟹  name independence for every input
```

Each `E(p)` is finite and comes from the templates alone. So the statement
about every possible name becomes a check of a short list: every member of
every `E(p)` must be refused, or must lie in a reserved namespace that `L`
excludes by prefix.

The implication is the claim to be proved once, about Python scoping and
Astichi's composition rules. The premise is checked per concept.

### What the check gives for Undoable

Derived by hand from `ClassBundle` and the templates that feed it, not
computed:

| Placement | Exclusion set | Refused today |
| --- | --- | --- |
| Keyword argument of `__init__` | `self`, `transaction_manager`, `state` | `transaction_manager` |
| Property in the class body | `fact`, `schema`, `property`, `_HAS_DEFAULT_FACTORY`, and the double-underscore names the body assigns | none |
| Accessor and constructor pieces with value slot `field_name` | `field_name` | none |

The names not refused are `self`, `state`, `fact`, `schema`, `property`,
`_HAS_DEFAULT_FACTORY` and `field_name`. Those are exactly the seven the probe
found by running 110 names. No name the probe found clean is in a set above.

For Lifecycle the same derivation on its `__init__` adds `object`, because the
constructor calls `object.__new__`. The probe found that one too.

## Declared exclusions

Some collisions are not visible in the generated module:

- attributes of a base class that every generated class inherits, such as
  Undoable's `default`, `current`, `working`, `present` and `node_id`;
- names the runtime looks up by string;
- prefixes the package keeps for itself.

The package must declare these. They join the derived sets before the check.
Undoable and Lifecycle already hold such a list in their harvesters; the
proposal is to state it once, in the concept, where the check can read it.

## Proposed language surface

The proposal is one declaration and one implicit obligation. Names and
spelling are for discussion.

```yidl
concept UndoableCore {
    names FieldNames from Fields.FieldName {
        refuse prefix "_u_", "_y_", "__undoable_"
        refuse "default", "current", "working", "present", "node_id"
        refuse "transaction_manager"
    }
}
```

- `names` declares a legal set for one property of one collection.
- Every `ident` binding whose value is that property carries an implicit
  obligation: the binding's placement must satisfy `L ∩ E(p) = ∅`.
- A contribution states nothing. There is no `prove` line, because the
  evidence comes from the templates and the assembly, not from the author.

This differs from the existing obligations on purpose. Those ask a library
author for a hand-written model, and the compiler cannot tell whether the
model describes the template. Here the subject is the composition itself.

The package's harvester should take its refusal list from the same
declaration, so the list cannot drift from the templates.

## Verification

Three levels, each usable without the next.

| Level | Claim | Evidence | Needs |
| --- | --- | --- | --- |
| One assembly | This generated module has the binding structure it would have with fresh names | Generate twice, once with every domain name replaced by a name used nowhere else, and compare which binding each identifier resolves to | Astichi and Python's `symtable`. No Lean. |
| One concept | `L ∩ E(p) = ∅` for every placement on every reachable route | Compute each `E(p)` from the templates, union over the contributions that can target the scope, compare with the declaration | A scope report from Astichi. No Lean. |
| The implication | Empty intersections give name independence | A proof over a model of scoping and composition | The Astichi Lean model, extended as below |

The first two levels are built as validation experiments in
[docs/validation/name_isolation](../docs/validation/name_isolation/README.md).

The one-assembly check flags exactly the seven Undoable names and 21 Lifecycle
names, 20 of which fail on a live class.

The concept check derives each exclusion set from the compiled plan in
milliseconds. For field names it gives 17 names for Undoable and 47 for
Lifecycle. Every one is either refused by the package or changes the generated
code, and a full sweep found no colliding name outside the sets. It predicted
collisions the sweep had not reached: four Lifecycle field names in other
class shapes, and class names such as `Mapping` and `TransactionManager`.

The README records what the experiments changed in the reduction above:

- Identifiers a package derives from a supplied name count as supplied
  positions.
- A class body resolves a name by the order it runs, so a builtin read before
  the field's property is defined is not affected.
- A value slot is excluded only when it is filled after the identifier, and
  value slots of enclosing templates are excluded too. Both conditions were
  added after the first run, so agreement on those names is fitted.
- Reads of the supplied name add a fifth item to `E(p)`: template names bound
  between the read and the binding it is meant to find.

For the concept level, the Lean artifact would be small:

```text
theorem FieldNames_isolated : ∀ n, Legal n → n ∉ Excluded
```

`Excluded` is the computed list as a literal and `Legal` is generated from
the `names` declaration. The proof shows each member of `Excluded` is not
legal, one case per member. This has not been tried in Lean.

The existing theorems could then take `FieldNames_isolated` as a named
premise where they now trust name hygiene silently.

### Results

Following the [requirements](YidlObligationRequirements.md#verification-results):

- **Proven:** every exclusion set is disjoint from the legal set.
- **Disproven:** a legal name is in an exclusion set. The report names the
  placement, the template name, and the template and line it came from.
- **Unsupported:** a placement the scope report cannot describe, such as a
  domain name reaching `exec`, `getattr` with a computed string, or a marker
  the model does not cover.

A disproven result is directly useful. It is the list of names the package
must refuse or the templates must stop using.

## What each layer supplies

| Layer | Supplies | Change to existing behaviour |
| --- | --- | --- |
| YIDL | The `names` declaration, the provenance of each identifier (which `ident` binding supplied it), the union over routes, the report | New syntax. Generation is unchanged when verification is not requested. |
| Astichi | A scope report for an assembly: for each identifier-slot site, the receiving scope and the names bound, read and available there | A read-only report. No change to output. |
| Astichi Lean | The model in which the implication is proved | Its reference rules leave out parameter holes, classes and identifier slots. All three are needed here. |
| Package | Declared exclusions, and either a refusal or a template change for each derived one | Per package. |

## Removing causes at the source

The check reports collisions. These changes would remove whole causes, so
the exclusion sets shrink. Each is a separate decision for its owner.

| Cause | Change | Owner | Effect on `E(p)` |
| --- | --- | --- | --- |
| 1 | Keep template-private names in a reserved namespace | Package | Removes item 1 for those names |
| 1 | Refuse, or rename the host's local, when a parameter supplied through a hole matches it | Astichi | Removes item 1 for function locals. Needs the local's identity carried to outward reads, which is the reference rules' subject |
| 2 | No bare read of an outside name in a class body that receives domain names | Package | Removes item 2. Not fixable by renaming |
| 3 | Treat a name supplied through `ident` as kept by its piece | YIDL or Astichi | Removes item 3. Consistent with Undoable's lazy accessor, which keeps `fact` and is unaffected. Not tested directly |
| 3 | Stop counting comprehension variables as available at the hole | Astichi | Removes the false part of item 3 |
| 4 | Bind values before identifiers, or exempt identifiers that a slot supplied | Astichi | Removes item 4. The ordering is confirmed in the smallest form only |

## How to challenge the proposal

| Deliberate change | Required observation |
| --- | --- |
| Add a template local `total` to a constructor that receives field names | The concept check is disproven for `total` until it is refused or renamed |
| Rename Undoable's constructor local to `_u_state` | `state` leaves the exclusion set and the one-assembly check passes for a field called `state` |
| Remove `transaction_manager` from the refusal list | Disproven, naming the `__init__` placement |
| Add a matcher route whose accessor template reads `len` in the class body | `len` enters the exclusion set for that route's placement only |
| Supply a domain name only as an attribute, `self.<name>` | No placement and no exclusion; attribute positions are not scoped |
| Pass a domain name to `getattr` with a computed string | Unsupported, with the site |
| Declare a field with a refused name | Refused at declaration, with the declaration as the stated reason |

## Limits

- The reduction is an argument, not a proof. The hand derivation for Undoable
  matches the probe, which is evidence for it and nothing more.
- The probe covered names found in the templates and on the runtime facade.
  A collision through a name in neither would be missed by the probe, though
  not by the check.
- Over-approximating `E(p)` is safe and refuses more names than necessary.
  Under-approximating is unsound. The union over routes is the likely place
  for both.
- Name independence says nothing about a runtime that dispatches on names.
  Declared exclusions cover that only as far as the package lists them.
- Class names and other identifiers a package supplies are domain names too.
  The probe covered field names only. The concept check has since covered the
  class name; Lifecycle's other supplied identifiers are still unjudged.

## Decisions for the owner

1. Is the obligation implicit on every `ident` binding, or opt-in per concept?
2. On a disproven result, does YIDL add the name to the refusal list, or
   stop and require a template change?
3. Does Astichi report scope facts for an assembly, or does YIDL analyse the
   templates itself? This design assumes Astichi, since it owns scoping.
4. Which of the source changes above are wanted, independent of the check?
5. Is the implication worth proving in Lean, given that the per-concept check
   needs none? The case for it is that the existing theorems could then cite
   it as a premise.
