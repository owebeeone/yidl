# Domain-name isolation plan

26 December 2026. Status: steps 4.1 and 4.2 (Undoable) are done. Nothing else
here is built, and this document authorises no further change to YIDL, Astichi
or any package.

This plan turns the [design](YidlDomainNameIsolation.md) into work. The
evidence behind it is in the
[validation experiments](../docs/validation/name_isolation/README.md) and in
the feasibility checks [below](#feasibility-checks).

## Goal

A name chosen by a user, such as a field or class name, must never silently
change what a generated class does. When this plan is complete:

- the names users are likely to choose work, because the templates no longer
  use them;
- any remaining unsafe name is refused, with a message saying which name and
  why;
- a template edit that makes a new name unsafe shows up in review.

## Approach

There are two remedies and the order matters.

1. **Rename the templates' own names** into a private prefix. The user's name
   then works. This is the better result for the user.
2. **Refuse the name** when the class is declared. This is the backstop for
   names that cannot be renamed away, such as `transaction_manager`, which is
   a public parameter, and `__init__`.

Refusing first would break working code. Lifecycle's own tests use a field
called `value`, which is unsafe in some classes and harmless in most.

## Boundary

| Repository | In this plan |
|---|---|
| `yidl` | Phases 1 to 3 and 6 |
| `yidl_undoable`, `yidl-lifecycle`, `yidl-dataclass` | Phases 4 and 5. Each package needs its own go-ahead |
| `astichi` | Reference only. Its behaviour is pinned by tests, not changed |
| `astichi-lean`, `yidl-resource-mgr`, `yidl-cache` | Reference only |

Releases, pushes and tags are not part of any step.

Lean stays optional. No shipped package may need Lean to install, import or
build a class. Only Phase 6 uses it, during development or in CI.

## Feasibility checks

Run on 26 December with throwaway scripts and copies of the packages. The
scripts are not kept. Steps 3.3 and 3.4 rebuild the ones the plan relies on.
Undoable and Lifecycle ran on released Astichi 1.1.5 and YIDL 0.1.4, Dataclass
on Astichi 1.1.3 and YIDL 0.1.0.

| Question | Result | Consequence |
|---|---|---|
| Can the unsafe names be computed when a concept is compiled? | Yes. For Lifecycle, the compiled concept and the generated module give the same set for the 20 supplied properties compared, of 28. It takes about 10 ms | Phase 1 can run inside YIDL |
| Does the derivation work on a package it was not written for? | Yes. All 127 Dataclass templates and 169 uses were read, with none unresolved | The code moves into YIDL without package-specific parts |
| Is one unsafe list per concept precise enough to refuse by? | No. It would refuse 66 of the 3,114 identifiers supplied across Lifecycle's passing tests | Refusal must look at the templates each class uses |
| Is judging by the templates each class uses enough? | It missed none of 631 generations that a name breaks: 324 for Undoable and 307 for Lifecycle. It refused 262 that work | Safe, but over-cautious. Phase 4 comes before Phase 5 |
| Would that refuse anything in Lifecycle's own tests? | Yes, `value` in 5 tests of a single owned or binding field | Rename `value` in the templates before turning refusal on |
| Can every supplied identifier be checked automatically? | No. Dataclass deliberately supplies `value` to refer to a template's own `value`. That gave 73 false alarms | The author must declare which properties carry users' names |
| Can class names be fixed without refusing them? | Yes. Dataclass runs its generated module with a separate result namespace, so a class called `type` or `dict` works, and a test covers it | Phase 4 tries the same in the other two packages |

Twelve of the 631 fail while the module is being built, all for the field name
`lifecycle_field_names`. The guard sees them only if it also judges the names
when a build fails. A further 82 trials, for `__slots__` and `__annotations__`,
raised `TypeError` before any assembly ran and are not counted.

## Phases

| Phase | Milestone | Depends on |
|---|---|---|
| 1. Report | One command lists a concept's unsafe names, each with its reason and template line | None |
| 2. Declare | A concept states which names are its users', and its generated module records the unsafe ones | 1 |
| 3. Refuse | Generation refuses an unsafe user name with a clear error | 2 |
| 4. Rename | Ordinary names work in all three packages | None. Uses the existing validation scripts |
| 5. Adopt | Each package declares its names and has refusal on | 3, 4, and a YIDL release |
| 6. Link to Lean | Existing theorems state name isolation as a checked premise | 2, and a decision to go ahead |

Phases 1 to 3 and Phase 4 are independent tracks. Phase 4 fixes the known
defects soonest, because it needs no YIDL change and no YIDL release.

Sizes below are lines of code and tests together. They are targets, not
limits.

### Phase 1. Report

Code goes in a new package, `src/yidl/name_isolation/`. The validation
versions are the starting point: `templates.py` (348 lines), `derive.py` (470)
and `test_derive.py` (392).

| Step | Goal | Size | Needs |
|---|---|---:|---|
| 1.1 | Read one template as scopes, names, holes and supplied positions. Record the source line of each name | 450 | None |
| 1.2 | Follow templates through holes to the scope they land in, and list what each scope binds and reads | 450 | 1.1 |
| 1.3 | Derive the unsafe names for one supplied property. Each reason records the template that receives the name, the template it meets, and the contributions that bring them together | 450 | 1.2 |
| 1.4 | Pin the Astichi behaviour the derivation copies. Small tests run Astichi itself for the rename at a hole, the value slot filled after an identifier, and the enclosing value slot | 200 | None |
| 1.5 | Add `python -m yidl.name_isolation FILE CONCEPT`, which prints the sets and marks anything it could not read as unsupported | 200 | 1.3 |

**Done when:**

- the field-name and class-name sets for Undoable and Lifecycle equal the
  validation results: 17 and 8, 47 and 33;
- an Astichi version that changes a pinned rule fails step 1.4;
- output for existing concepts is unchanged, byte for byte.

Step 1.4 matters because Astichi's workspace version already differs from the
released one for one known name. The enclosing-value-slot rule was fitted to
one observed failure and its cause was never traced. Step 1.4 must trace it.
If it is a defect in Astichi, record it as a finding.

### Phase 2. Declare

```yidl
names FieldNames from Fields.FieldName {
    refuse prefix "_y_"
    refuse "transaction_manager"
}

names DefaultParams from Fields.DefaultValueParamName
```

The first form declares a property that carries a user's name. The second
declares one the package builds from a user's name. A supplied property with
no `names` declaration is not checked, and the report lists it as undeclared
so that silence is not read as safety.

This changes the design, which made the check implicit on every identifier.
The Dataclass result above rules that out.

| Step | Goal | Size | Needs |
|---|---|---:|---|
| 2.1 | Parse `names` into a frozen spec, with source errors for an unknown collection or property | 350 | None |
| 2.2 | Compare each declaration with its derived set. Sort names into refused by the declaration and still unsafe, and add undeclared properties to the report | 300 | 1.3, 2.1 |
| 2.3 | Write the refusals and the remaining unsafe names into the generated module | 300 | 2.2 |

**Done when:**

- a concept with no `names` declaration generates exactly what it does today;
- adding a template local that receives a field name changes the recorded
  table. Undoable and Lifecycle already have checks that their committed
  generated modules match their sources, so those checks fail until someone
  regenerates and reviews the new entry.

### Phase 3. Refuse

| Step | Goal | Size | Needs |
|---|---|---:|---|
| 3.1 | Export a function from the generated module that applies the declared refusals, so a harvester can use it in place of its own list | 200 | 2.3 |
| 3.2 | Guard the assembly. Note which contributions were applied and which declared names were supplied, and raise a named error if any is unsafe among them. Judge the names before building, and again if building fails | 400 | 2.3 |
| 3.3 | Keep the agreement check. For each generated class, compare the guard with the one-assembly check | 300 | 3.2 |
| 3.4 | Measure the guard's cost on a cold build, and the refusals it causes in each package's tests | 150 | 3.2 |

The error names the user's class, the name, the template name it meets and
the template line.

**Done when:**

- step 3.3 finds no broken class that the guard accepts, over the same shapes
  as the feasibility check;
- a concept with no `names` declaration runs no guard code.

**Main risk.** The feasibility check derived the sets again for each class,
from only the contributions that class used. Step 3.2 uses a table written in
advance. The two must agree, and a name reached through several nested
templates is where they might not. If they disagree, derive at assembly time
instead. That costs 4 to 9 ms for each new combination of templates.

### Phase 4. Rename

The three packages are independent, so their steps can run at the same time.

| Step | Package | Goal | Size | Needs |
|---|---|---|---:|---|
| 4.1 (done) | Undoable | Rename template names so that 6 of the 7 ordinary field names work: `state`, `schema`, `property`, `fact`, `field_name`, `_HAS_DEFAULT_FACTORY`. Refuse `self` | 300 | None |
| 4.2 (done) | Undoable | Rename what a class name can hide, and refuse the class names that cannot be freed | 250 | 4.1 |
| 4.3 | Lifecycle | Rename template names in constructors, so that `value`, `state` and `self` work | 400 | None |
| 4.4 | Lifecycle | Rename the remaining class-body reads and value slots, and refuse what cannot be renamed | 400 | 4.3 |
| 4.5 | Lifecycle | Keep the class name out of the scope the methods read | 300 | 4.4 |
| 4.6 | Dataclass | Check the 7 ordinary field names in its derived set against generated code, and rename any that are confirmed | 250 | None |

Undoable's private prefix is `_u_` and Lifecycle's is `_y_`. Each package
already refuses field names with its own prefix. Lifecycle does not refuse a
class name with it, so step 4.5 decides that. Dataclass already uses `_y_dc_` for
most of its template names, which is why its set holds so few ordinary words.

The renames cannot remove:

- public constructor parameters such as `transaction_manager`;
- names in a class's public interface, such as Lifecycle's `commit` and
  `rollback`;
- double-underscore names that Python gives a meaning.

Those stay refused, or become refused. Lifecycle already refuses `commit` and
`rollback`, but accepts a field called `transaction_manager`, which is unsafe.
Step 4.4 adds that refusal to its harvester.

For Lifecycle's class names, try Dataclass's separate result namespace first.
Lifecycle generates the class inside a builder function, so it may not carry
over directly. The alternatives are a fixed private class name with the user's
name set afterwards, or what Undoable now does.

What was decided for Undoable:

- `self` is refused as a field name. It is the receiver of every generated
  method, and a test pins its name in the constructor signature.
- The class stays a local of the builder. The builder's parameters became
  private, so only `AttributeError`, `NotImplemented` and `isinstance` cannot be
  class names. Those are refused, with the builder's private names.
- Class names that merely start with `_u_` stay allowed, because existing tests
  use them. Only the names the builder binds, and `_u_class_...`, are refused.
- Every identifier slot and value slot has the private prefix as well. On
  Astichi's Python engine with Python 3.13 or later, a field spelled like a slot
  was given another field's value. The derived set does not predict this, so
  Lifecycle and Dataclass should rename their slots too.

**Done when**, for each package:

- `derive_check.py` lists no ordinary field name as unsafe and accepted;
- a class using each formerly broken name builds and behaves correctly;
- every changed golden has been read, and the only differences are renames;
- cached code from before the rename is not reused.

Step 4.6 comes with a caution. The Dataclass names are derived only. None has
been tried against generated code, so they are not known defects.

### Phase 5. Adopt

These steps need a YIDL release that contains Phases 1 to 3. Undoable accepts
any YIDL from 0.1.0. Lifecycle and Dataclass pin 0.1.4 exactly.

| Step | Package | Goal | Size | Needs |
|---|---|---|---:|---|
| 5.1 | Undoable | Declare its names, and take the harvester's `RESERVED` list from the declaration | 200 | Phase 3, 4.2 |
| 5.2 | Lifecycle | Declare its names, including those built from field names, and take the harvester's refusals from the declaration | 350 | Phase 3, 4.5 |
| 5.3 | Dataclass | Declare its field and class names, and leave package-chosen names undeclared with a stated reason | 200 | Phase 3, 4.6 |

Lifecycle supplies 28 properties and only two have been judged so far.
Step 5.2 classifies the rest as built from a user's name or fixed by the
package.

Dataclass's class name needs one addition to Phase 1. A module run with a
separate result namespace behaves like a class body: its methods do not see
the class name. The derivation should treat it that way. This has not been
tested. It is right if the 10 false alarms for class names such as `type` and
`dict` disappear.

**Done when**, for each package:

- its existing tests pass with the guard on;
- the refusal list appears once, in the concept.

### Phase 6. Link to Lean

Decide after Phase 2. This phase tests whether name isolation helps the
existing proofs, at small cost.

| Step | Goal | Size | Needs |
|---|---|---:|---|
| 6.1 | Emit a theorem that every name accepted by a declaration lies outside its unsafe set, with the set as a literal | 250 | 2.2 |
| 6.2 | Give the Lifecycle theorems that depend on names this theorem as a stated premise | 250 | 6.1 |

**Done when** Lean checks both, and removing one refusal from the declaration
makes the check fail.

The general claim, that a name outside the set is always safe, is not in this
plan. It needs a Lean model of Python's scoping, of class bodies and of
Astichi's identifier slots. A [separate plan](YidlNameIsolationProofPlan.md)
tries it on constructors first. The evidence for it remains the sweeps and the
agreement check in step 3.3.

## Tests that must fail first

| Change | Required result |
|---|---|
| Add a local `total` to a constructor template that receives field names | `total` appears in the recorded table |
| Leave `transaction_manager` out of a package's `refuse` list | The report lists it as still unsafe |
| Declare a Lifecycle class with one binding field called `value`, before step 4.3 | The guard refuses it |
| Declare the same class with a managed field called `value` | Accepted |
| Supply a package-chosen `value` through an undeclared property | Accepted, and the property is listed as undeclared |
| Swap the order in which a piece's value slot and identifier are bound | The unsafe set changes to match |
| Use an Astichi version that no longer renames at a hole | The pinned test fails |

## Decisions for the owner

| Decision | Recommendation |
|---|---|
| 1. Is the check opt-in through `names`, or implicit? | Opt-in. Implicit gives false alarms on correct packages |
| 2. When an unsafe name is supplied, refuse or warn? | Refuse. Three of the known cases return wrong data without an error |
| 3. May the guard refuse a class that happens to work? | Yes, once Phase 4 has removed the ordinary names |
| 4. Does YIDL read the templates itself, or does Astichi report scopes? | YIDL reads them, with step 1.4 as the safeguard. Revisit if the pinned rules change often |
| 5. Which track starts first? | Phase 4 for Undoable and Lifecycle, since it fixes live defects without a YIDL release |
| 6. Does Phase 6 go ahead? | Decide after Phase 2 |

## Limits

- The derivation judges one supplied name at a time. Two user names that
  collide with each other, or with a name built from another field, are not
  covered.
- A base class's attributes and names looked up by string are not visible in
  the templates. The package must list them under `refuse`.
- The agreement check covered field names in Undoable and Lifecycle. Class
  names and Dataclass have not been through it.
- A complete result means no unsafe name found under the modelled rules. It
  is not a proof.
