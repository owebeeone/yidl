# Name isolation: a Lean proof for one constructor

26 December 2026. Status: Phases 1 and 2 are done; see
[Phase 1's result](#phase-1-result) and [Phase 2's result](#phase-2-result).
Phase 2 leaves [one decision](#decisions-for-the-owner) open. Phase 3 is not
planned. This document authorises no change to YIDL, Astichi or any package.

The [isolation design](YidlDomainNameIsolation.md) argues that a field name
outside a computed list cannot change what a template's own names mean. That
argument is not proved. This plan proves it for constructors, and uses the
attempt to decide whether Lean is worth more work here.

## Question

Tests on Undoable put 865 names through the generator with Astichi's native
engine. The only ones that broke are names Python itself reserves. A proof would
say more: **no accepted name can break it, for
any number of fields.**

The plan has to answer two things:

1. Can that be proved about the constructor YIDL actually generates, and not
   just about a model that resembles it?
2. Does one proof serve every package, or does each package need its own?

If the answer to either is no, stop.

## What was tried first

A scratch model of Undoable's constructor was written and checked with Lean
4.37. It covers one Python function scope that receives one parameter and one
statement for each field.

| Check | Result |
|---|---|
| The general claim, for any template, any number of fields and any distinct names | Proved, with no `sorry` |
| Every name on the list is needed: each breaks some one-field class | Proved |
| Undoable's current refusals cover its constructor's list | Proved, including the `_u_` prefix rule |
| The constructor as released in 0.1.3 accepts a name that breaks it | Proved, with `state` as the example |
| Size | 86 lines, checked in a quarter of a second |
| The template data, typed by hand | Identical to what [`derive.py`](../docs/validation/name_isolation/derive.py) extracts from the real templates |

So the proof itself is easy at this size. That is good news about cost, but it
means that **proving Undoable's constructor is not evidence that Lean pays
off.** Undoable's constructor is too simple to test the idea:

| | Undoable | Lifecycle |
|---|---:|---:|
| Templates that contribute to the constructor | 2 | 29 |
| Names it binds | 3 | 4 |
| Names it reads from outside itself | 0 | 9 |
| Comprehension variables | 0 | 2 |
| Scopes nested inside it | 0 | 2 |
| Kinds of supplied name | 1 | 2 |
| Names on its list that the package still accepts | 0 | 11 |

The 11 are `state`, `value`, `self`, `transaction_manager`,
`TransactionManager`, `VOID`, `_HAS_DEFAULT_FACTORY`, `decorated_cls`, `object`,
`tuple` and `weakref`.

Undoable comes first because it is small. Lifecycle is the real test.

## The claim

This is the form used in the first trial. The built version replaces "one piece
per field" with any selection of pieces, and adds value slots.

```lean
inductive Occ where
  | own (s : String)      -- spelled by the template
  | field (i : Nat)       -- the i-th supplied name

def Isolated (t : Template) (n : Nat) (σ : Nat → String) : Prop :=
  (∀ r ∈ readIds t n, ∀ b ∈ bound t n, Meets σ r b ↔ r = b) ∧
  (∀ a ∈ bound t n, ∀ b ∈ bound t n, Meets σ a b ↔ a = b)

theorem isolated (t : Template) (n : Nat) (σ : Nat → String)
    (distinct : Distinct n σ) (legal : ∀ i, i < n → σ i ∉ excluded t) :
    Isolated t n σ
```

`σ` gives the i-th field its name. `Meets` says two occurrences have the same
spelling, which in Python means they are the same variable. `Isolated` says
that happens only when the template meant it to.

A companion theorem, `tight`, shows that every name in `excluded` breaks
something. Together they say the refusal list is neither too short nor too
long.

## Boundary

| Item | In this plan |
|---|---|
| `yidl/docs/validation/name_isolation/` | All new code goes here |
| `yidl/src`, `astichi`, `astichi-lean` | Reference only |
| `yidl_undoable`, `yidl-lifecycle` | Reference only. Their templates are read, not changed |
| Lean | Needed only to run this experiment. Tests skip when it is missing |

No shipped package gains a Lean dependency, a runtime check or a new refusal.

## Phases

| Phase | Milestone | Decision after it |
|---|---|---|
| 1 | A proof about Undoable's real constructor, checked against generated code | Is the model faithful? |
| 2 | The same theorem applied to Lifecycle's constructor | Is it reusable? This decides whether Lean continues |
| 3 | The class body around the constructor | Planned only if Phase 2 succeeds |

Sizes are target lines of code, including tests.

### Phase 1. Undoable's constructor

| Step | Goal | Size | Needs |
|---|---|---:|---|
| 1.1 | Put the general model and both theorems in one Lean file, with nothing specific to a package | 150 | None |
| 1.2 | Write a generator that turns the scopes `derive.py` extracts into Lean data, plus the package's refusal rule. Emit Undoable's file | 250 | None |
| 1.3 | Compare the model with generated code. For each class shape in the existing sweep, have Lean print which occurrences share a variable, and compare that with what Python's `symtable` reports | 300 | 1.1, 1.2 |
| 1.4 | Add controls that must fail | 150 | 1.1, 1.2 |

Steps 1.1 and 1.2 can run at the same time once the `Template` structure above
is agreed. So can 1.3 and 1.4.

Step 1.3 matters most. It must include names that collide, not only names that
work, because a model that always answers "no collision" would pass otherwise.

**Done when:**

- Lean accepts Undoable's file, and no line in it was written by hand;
- the model and `symtable` agree on every shape, with colliding names included;
- every control in [Tests that must fail](#tests-that-must-fail) fails.

**Stop if** the model disagrees with generated code and the fix would be
specific to one template.

#### Phase 1 result

Every "done when" condition is met, and the stop condition did not arise. The
[validation README](../docs/validation/name_isolation/README.md#3-lean-proof-for-a-constructor)
has the numbers.

- **Is the model faithful?** For this constructor, yes. It agreed with generated
  code on every class tried, including every one that collides.
- **The controls work.** On released 0.1.3, Lean rejects the file and names
  `field_name`, `self` and `state`. The plan expected only the last two.
  `field_name` is there because the piece that stores a field has a value slot
  of that name, so Phase 1 had to model value slots after all.
- **Size.** The general Lean file is 262 lines against a target of 150. The
  Python is 901 lines and the tests are 308, against a target of 700 for steps
  1.2 to 1.4. The Lean file is what counts towards the 800-line limit.
- **Step 2.2 is already covered.** Fields differ in which pieces they add, even
  in Undoable, so the theorem had to allow any selection of pieces from the
  start.
- **What it says about Lean's worth:** nothing yet, as expected. It found no
  defect that was not known.

### Phase 2. Lifecycle's constructor

| Step | Goal | Size | Needs |
|---|---|---:|---|
| 2.1 | Extend the model with nested scopes, comprehension variables and pieces inserted into other pieces | 300 | 1.1 |
| 2.2 (done in Phase 1) | Let the theorem cover any selection of the contributing templates, since a class uses only some of the 29 | 0 | None |
| 2.3 | Add the second kind of supplied name, which is built from a field's name | 200 | 2.1 |
| 2.4 | Emit Lifecycle's file with the generator from step 1.2, and repeat the comparison from step 1.3 | 250 | 2.1, 2.3 |
| 2.5 | Remove each exclusion rule from the theorem in turn, and record whether Lean notices | 150 | 2.4 |

Use Lifecycle at tag `v0.1.2` as the defective input. The result then stays
reproducible after Lifecycle is fixed, and the fix need not wait for this work.

**Done when:**

- for `v0.1.2`, the proof that the refusals cover the list fails, and the names
  left over include the 11 above. Nested scopes may add more;
- with those names refused, Lean accepts the file;
- Undoable's file still passes with the extended theorem and unchanged data;
- step 2.5 shows Lean rejecting the theorem for each rule removed.

**Stop if** any of these is true:

- Lifecycle needs a lemma about one of its own templates. The theorem is then
  not general, and each package would cost a new proof;
- the shared model and proofs pass 800 lines. The class body is harder than
  this, so the cost would grow from there;
- Lean accepts the theorem with a rule removed, and generated code shows that
  rule is needed. The model is then missing the behaviour that matters.

#### Phase 2 result

Three of the four "done when" conditions are met as written. The third is met
except that Undoable's data did change. The
[validation README](../docs/validation/name_isolation/README.md#3-lean-proof-for-a-constructor)
has the numbers.

- **The theorem is reusable.** One general file serves both packages. Lifecycle
  needed generated data and no lemma of its own.
- **Lifecycle 0.1.2 fails as it should.** Lean finds 44 accepted names that can
  break its constructor, and one start of a name. The 11 expected names are
  among them. With those refused, Lean accepts the file.
- **Undoable still passes, with more data.** Its scopes are unchanged, in a new
  layout. The new rule added five identifier slots, which its refusals already
  covered.
- **Every exclusion rule is needed.** For each of the six rules, Lean proves
  that without it some accepted name breaks a class.

Against the stop conditions:

| Stop condition | Result |
|---|---|
| A lemma about one of Lifecycle's templates | Not needed |
| Shared model and proofs pass 800 lines | 489 lines |
| Lean accepts the theorem without a rule that generated code needs | Not in step 2.5, but it happened once on the way. See below |

**Lean accepted an incomplete model.** The first Phase 2 model had no rule for
identifier slots: a field spelled like a slot of the template around it gets
the slot's name instead. Lean proved the theorem for that model. Only the
comparison with generated code showed the gap. `derive.py` lacked the rule too,
and its sweep had missed it because it tried the slot names with their
`__astichi_arg__` suffix still attached.

The fix was one general rule, now in both. But the lesson is the one the third
stop condition was written for: Lean checks that the list follows from the
model, and cannot say that the model is complete. The comparison has to carry
that part.

**What the work found in Lifecycle 0.1.2:**

| Field name | On a live class |
|---|---|
| 23 identifier-slot names | All change the generated code with the native engine. The three tried on a live class, `state_class_ref`, `tx_keys_for_map_name` and `default_value_name`, fail there and work with the Python engine |
| `value__astichi_scoped_1`, beside two bindings | Another field's factory receives the wrong value. No error |
| `_Model_x_default`, beside a field `x` with a default | `x` holds the other field's value. No error |
| `Model_State`, declared without a value | Construction fails |

The last two are not on the list. They collide with a name built from the class
or from another field, which the theorem rules out by assumption. A package has
to refuse them by a rule that knows the class name.

### Phase 3. The class body

Not planned in detail. Most of the names that broke Undoable met their clash
there. It is harder for two reasons: Python resolves a class-level read by
execution order, and methods skip the class scope altogether.

Write that plan only after Phase 2, using its measured sizes.

## What a result would mean

| Result | Conclusion |
|---|---|
| Phase 1 passes, Phase 2 stops | Keep the Python check in the [isolation plan](YidlDomainNameIsolationPlan.md). Drop Lean for name isolation |
| Both pass | The rule behind the refusal lists is proved for constructors, and a new package needs only generated data. Plan Phase 3 |
| Lean rejects a rule set that `derive.py` accepts | The strongest result: Lean found a gap that the tests and the hand argument missed |

Even the best result changes nothing for a package's users. The Python check
finds the same names. What Lean adds is the reason to believe the list is
complete.

## Tests that must fail

| Change | Required result |
|---|---|
| Use Undoable's constructor from tag `v0.1.3` | The refusals no longer cover the list, and `field_name`, `self` and `state` are reported |
| Remove `self` from Undoable's refusals | Lean rejects the file |
| Add a local `total` to the constructor template | `total` joins the list, and Lean rejects the file until it is refused |
| Drop the `distinct` premise | Lean rejects the general theorem |
| Make the model report "no collision" always | The comparison in step 1.3 fails on the colliding names |
| Edit one entry of a generated data file by hand | A test reports that the file does not match its source |

## What stays trusted

A proof covers the model. These parts are checked by tests, not proved:

- `templates.py` and `derive.py` read the templates correctly;
- the model's scoping rules match Python's, which step 1.3 samples;
- Astichi puts each piece where the compiled plan says. The native engine and
  the Python engine have been seen to differ, so step 1.3 runs on both;
- base-class attributes and names looked up by string. The package still
  has to list those itself.

Phase 1 covers the constructor's own scope only. Default values such as
`_u_has_default_factory` are read in the class body, so they belong to Phase 3.

## Decisions for the owner

| Decision | Recommendation |
|---|---|
| 1. Does the identifier-slot gap count as the third stop condition? | Open. By its wording, no: step 2.5 passed. By its purpose, partly: the gap was real, and Lean could not see it |
| 2. Plan Phase 3 now? | No. Fix the names found here first. The comparison found the new slot names, and it needs no proof to run on the class body |
| 3. Fix Lifecycle's names? | Yes, as separate work. Several of them return wrong data without an error |
