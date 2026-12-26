# Name isolation

Validation experiments for the
[domain-name isolation design](../../../dev-docs/YidlDomainNameIsolation.md).
A package writes a user's field name and class name into generated Python as
identifiers. These experiments ask whether such a name can change what any
other name in the generated code means.

There are three, matching the design's verification levels:

1. **One-assembly check.** Generate a class with the name under test and
   again with a fresh name, and compare the two modules. It answers for the
   classes it generates.
2. **Template-derived exclusion set.** Work out from the templates alone which
   names a supplied identifier must avoid. It answers for every class the
   concept can generate, as far as its model of composition is right.
3. **Lean proof for a constructor.** Prove that no accepted field name can
   break the generated `__init__`, for any number of fields. So far this
   covers `yidl_undoable` only.

None is part of YIDL's product code, and none changes any package. Nothing
generated is executed. Only the third needs Lean.

## Summary of results

Released Astichi 1.1.5 and YIDL 0.1.4, `yidl_lifecycle` 0.1.2 and
`yidl_undoable` 0.1.3 from source, CPython 3.12.12 on macOS arm64.

The derived set for a **field name**, with each member then put through the
one-assembly check:

| Package | In the derived set | Refused by the package | Changes the generated code | Not confirmed |
| --- | ---: | ---: | ---: | ---: |
| `yidl_undoable` | 17 | 2 | 15 | 0 |
| `yidl_lifecycle` | 47 | 17 | 30 | 0 |

The full sweep of every template identifier and builtin found no name that
changes the generated code and lies outside the derived set: 0 of 293 names
for Undoable and 0 of 526 for Lifecycle.

The derived set for the **class name**:

| Package | In the derived set | Refused by the package | Changes the generated code | Not confirmed |
| --- | ---: | ---: | ---: | ---: |
| `yidl_undoable` | 8 | 0 | 7 | 1 |
| `yidl_lifecycle` | 33 | 0 | 32 | 1 |

Deriving both sets takes 6 ms for Undoable and 12 ms for Lifecycle.

## 1. One-assembly check

It generates the module twice from the same declaration: once with the name
under test and once with a name used nowhere else. The name is isolated when
the two modules:

1. have the same syntax tree shape;
2. differ in text only where the fresh name appears, including inside
   identifiers the package derives from it, such as `_y_<name>_current`;
3. look every identifier up in the corresponding scope.

A package refusing the declaration is recorded as a refusal, not a finding.

### Result

Each name was declared as one field of a two-field class, for every field
kind, in both positions. The names tried are every identifier in the package's
templates and every Python builtin, leaving out names that begin with two
underscores.

| Package | Names tried | Flagged | Refused by the package | Clean |
| --- | ---: | ---: | ---: | ---: |
| `yidl_undoable` | 284 | 7 | 33 | 244 |
| `yidl_lifecycle` | 516 | 21 | 26 | 469 |

**Undoable.** The seven flagged names are `_HAS_DEFAULT_FACTORY`, `fact`,
`field_name`, `property`, `schema`, `self` and `state`. They are the same
seven that an earlier probe found by running generated classes, recorded in
`dev-docs/FieldNameCollisionFindings.md` in the `yidl_undoable` repository.

**Lifecycle.** Twenty of the 21 flagged names fail on a live class. The
twenty-first changes a comparison in the constructor with no effect found.

| Field name | Observed on a live class |
| --- | --- |
| `state` | The field holds the internal state object. No error. |
| `VOID` | Another managed or transient field returns this field's value. No error. |
| `index`, `key` | A managed or transient field holds its marker declaration. No error. |
| `state_slot` | A transient field returns the string `'_y_state_slot_current'`. No error. Plain, const and lazy fields fail at class build. |
| `current_slot`, `working_slot`, `field_name` | Class build fails: `'str' object has no attribute 'setter'` |
| `tx_index` | Class build fails: `'int' object has no attribute 'setter'` |
| `decorated_cls` | Class build fails: `name 'decorated_cls' is not defined` |
| `property` | Class build fails when another field follows: `'property' object is not callable` |
| `self`, `transaction_manager` | Class build fails: duplicate argument |
| `lifecycle_field_names` | Generation fails inside Astichi |
| `object` | Construction fails: `Model_State is not a subtype of int` |
| `weakref` | Construction fails: `'int' object has no attribute 'ref'` |
| `tuple`, `TransactionManager` | Construction without a transaction manager fails: `'int' object is not callable` |
| `_HAS_DEFAULT_FACTORY` | A lazy field fails on read: `static field ... is not initialized` |
| `value` | A binding or owned field declared after another such field fails: `UnboundLocalError` |
| `DEFAULT_TRANSACTION` | No visible effect found. The constructor compares each group with the argument instead of the constant. |

Five of these return wrong data without raising.

## 2. Template-derived exclusion set

### What it reads

The input is the package's compiled assembly plan, the same object the package
hands to YIDL's runtime. From it the derivation takes:

- every template's source;
- which template is inserted into which hole of which other template;
- which positions in a template receive an identifier from a property of the
  input model, and in what order a contribution's bindings are applied.

It does not run Astichi and generates no class. A declaration with a fresh
field name is harvested once, to learn which properties carry the field name
unchanged. In both packages that is `FieldName` only.

### The rules

A supplied name lands in a Python scope, as a binding or as a read. The
exclusion set is the union of what each rule below contributes, over every
place the name can land.

| Rule | Names it excludes | Source of the rule |
| --- | --- | --- |
| Bound in the scope | Names any template binds in the scope the supplied name is bound in, including parameters other templates contribute | Python |
| Read in the scope | Names read in that scope and bound outside it. A function-level name captures reads in nested scopes too. A class-level name is not seen by methods; it hides an enclosing function's name wherever the body reads it, and a global or builtin only for reads that run at or after the hole | Python |
| Bound on the lookup path | Names a template binds between a read of the supplied name and the binding that read is meant to find | Python |
| Comprehension variable | Comprehension variables in the scope the assembler inserts into, which it counts as bound there and renames the supplied name to avoid | Astichi, traced |
| Value slot | Value slots of a template that also reads the supplied name, when the value is filled after the identifier | Astichi and YIDL, traced |
| Enclosing value slot | Value slots of any template the supplied name is inserted into | Observed, not traced |

A template's top level is not a scope. Its contents join the scope that holds
the hole it is inserted into, through as many templates as it takes. A
parameter template adds its parameters to the function with the parameter
hole, and its defaults are read where that function is defined.

### What the derivation found that the sweep had not

Every one of these was in the derived set before any class was generated for
it.

**Four Lifecycle field names in class shapes the sweep never declared.** The
two-field sweep found them clean. Each is flagged once the class has the shape
its template needs:

| Field name | Class shape | What changes |
| --- | --- | --- |
| `working_tx_index` | A managed field that may be `None`, with `thaw` | The name is replaced by `0` |
| `retained_slot` | An initvar read by a transient field's working factory | The name is replaced by `'_y_retained_slot_initvar'` |
| `group`, `_group` | An initvar with a default and no constructor parameter | The name is renamed to `group__astichi_scoped_1` |

**Thirteen field names that begin with two underscores.** The sweep left such
names out. Undoable accepts and miscompiles `__eq__`, `__ge__`, `__gt__`,
`__hash__`, `__init__`, `__le__`, `__lt__` and `__slots__`. Lifecycle does the
same for `__annotations__`, `__delattr__`, `__init__`, `__setattr__` and
`__slots__`. These are unlikely field names.

**Class names.** The sweep never varied the class name. Neither package
refuses any class name in its derived set.

- Undoable: `AttributeError`, `NotImplemented`, `_HAS_DEFAULT_FACTORY`,
  `base_cls`, `isinstance`, `property` and `schema` change the generated code.
  On a live class, `property`, `schema` and `base_cls` fail at class build.
- Lifecycle: 32 names change the generated code. They include likely class
  names: `Mapping`, `TransactionManager`, `BindingBase`, `BindingDict`,
  `TypeError`, `RuntimeError`, `AttributeError` and `VOID`. On a live class,
  a class called `TransactionManager` builds and then fails when constructed
  without a manager, because the generated constructor calls the user's class.
  A class called `Mapping` with a binding field builds and then fails on
  construction. Classes called `TypeError` and `VOID` build and pass a simple
  read; their effect was not looked for further.

Two class names are in a derived set and unconfirmed: `hash` in Undoable and
`BaseException` in Lifecycle. The templates that read them were not reached by
the class tried.

### Two rules were written after seeing results

The first run used only the first five rules, with the value-slot rule not
looking at binding order.

- It missed `lifecycle_field_names`. The enclosing-value-slot rule was added
  to cover it. Why that name breaks generation was not traced.
- It listed `getter_capture` and `setter_capture` for Undoable, which do not
  change the generated code. Those slots are bound before the identifiers in
  their contributions. An earlier experiment on Astichi alone had shown that
  order decides the outcome, so the rule now excludes a value slot only when
  it is filled after an identifier.

So agreement on those three names was fitted. The four class shapes, the
double-underscore names and the class names were predicted.

## 3. Lean proof for a constructor

This is Phase 1 of the
[proof plan](../../../dev-docs/YidlNameIsolationProofPlan.md).

[lean/ConstructorNames.lean](lean/ConstructorNames.lean) models one generated
function: a fixed part, plus pieces inserted for each field. It knows nothing
about any package. It proves two things:

- **`isolated`**: a field name outside the computed list cannot change what any
  name in the function means. This holds for any selection of pieces, any number
  of fields and any different names.
- **`tight`**: every name on the list breaks some class with one field, so the
  list refuses nothing needlessly.

[lean/UndoableConstructor.lean](lean/UndoableConstructor.lean) applies them to
Undoable. It is generated from the package's templates and the refusal rule in
its harvester. Lean accepts it only if the refusals cover the whole list.

### Results

`yidl_undoable` at commit `4a54b97`, Lean 4.37.0, Astichi 1.1.5.

| Check | Result |
| --- | --- |
| Undoable's current refusals cover its constructor | Accepted by Lean |
| The same check on released 0.1.3 | Rejected. Lean names `field_name`, `self` and `state`, which are the three known names that broke that constructor |
| Model against generated code, full sweep, native engine | Agrees on all 15,738 classes on Python 3.12 and all 15,846 on 3.13. 192 of them collide in each |
| The same with the constructor's own names, Python engine, 3.12 | Agrees on all 294 classes. In 150 the engine stops with its own error, and the model has a collision in each |
| Ordinary names, Python engine, 3.13, two class shapes | Agrees on all 576 classes |

The comparison does not trust the model's own idea of scope. A class is
generated with fresh names, to learn what each identifier is meant to refer to,
and again with the names under test. Python's `symtable` then says which
identifiers are local. The refused names are put in after the harvester has
run, since they are the ones that collide.

### What this does not show

- **It found nothing new.** The three names were known, and `derive.py` lists
  them without Lean.
- **Undoable's constructor is simple.** It reads nothing from outside itself, so
  the rule about capturing an outside name is proved but was not exercised by
  generated code.
- **It covers the constructor's own scope.** Default values are read in the class
  body, which is not modelled.
- **The list of pieces a class uses is read from its fresh version.** The model
  does not predict which pieces YIDL selects. It covers every selection.
- **The reading of templates is tested, not proved.** `constructor_model.py`
  raises an error for a nested scope, a comprehension or any other form the
  model lacks.

## Run it

Use an environment where the package and its dependencies import. From this
directory:

```sh
python check.py undoable
python check.py lifecycle state schema
python derive_check.py undoable
python derive_check.py lifecycle --sweep
python constructor_check.py undoable
python constructor_check.py undoable --sweep
```

`check.py` with no names runs the full one-assembly sweep, which took about
two minutes for Undoable and four for Lifecycle. It exits with status 1 if any
name is flagged.

`derive_check.py` prints the derived sets with a reason for each name, then
puts each name through the one-assembly check. That took 7 seconds for
Undoable and 16 for Lifecycle. `--sweep` adds every template identifier and
builtin, so that a name the derivation missed would show. It exits with status
1 if any flagged name lies outside the derived set.

`constructor_check.py` compares the committed Lean file with the templates, runs
Lean on it, and compares the model with generated code. It takes about 10
seconds, or longer with `--sweep`. `--write` updates the Lean file after an
intended template change. It exits with status 1 if any of the three fails.

The tests need only the standard library and pytest. Those for the Lean proof
skip when Lean or `yidl_undoable` is missing. From the repository root:

```sh
python -m pytest docs/validation/name_isolation -q
```

They are outside the configured test paths and do not run with the main suite.

## Files

- [isolation.py](isolation.py): the scope resolver and the comparison for the
  one-assembly check. Standard library only.
- [templates.py](templates.py): reads one template as scopes, names, holes and
  supplied-name positions. Standard library only.
- [derive.py](derive.py): the exclusion sets, from a compiled plan. Standard
  library only.
- [packages.py](packages.py): how to ask each package for its plan and its
  generated module without running it. This is the only file that imports a
  package.
- [check.py](check.py) and [derive_check.py](derive_check.py): the drivers for
  the first two experiments.
- [constructor_model.py](constructor_model.py): turns the constructor's scopes
  and the refusal rule into Lean data.
- [constructor_observation.py](constructor_observation.py): what a generated
  constructor does with its names, from `symtable`. Standard library only.
- [constructor_check.py](constructor_check.py): the driver for the Lean proof.
- [test_constructor_names.py](test_constructor_names.py): 27 tests, mostly of
  changes that must make the proof or the comparison fail.
- [test_isolation.py](test_isolation.py): 30 tests of the comparison on small
  hand-written modules. They fail under each of six deliberate breaks.
- [test_derive.py](test_derive.py): 16 tests of the derivation on small
  hand-written plans, one rule at a time. They fail under each of 18
  deliberate breaks of the rules and the template reader.

## What these experiments do not show

- **The implication is proved for one constructor only.** Elsewhere, that a name
  outside the derived set cannot change the generated code rests on the rules
  being complete. The evidence is that the full sweeps found no counterexample.
- **Three rules restate assembler behaviour.** The comprehension-variable and
  value-slot rules describe what Astichi 1.1.5 does, from tracing. They are
  not read from Astichi and would go stale without notice if it changed.
- **Confirmation is by example.** A name is confirmed when some class shows
  the change. A derived name with no such class would be an over-approximation
  or a shape not yet tried; the experiment cannot tell which.
- **The derived set over-approximates on purpose.** It assumes any two
  contributions can occur together, and that a read in the same hole as the
  supplied binding runs after it.
- **One supplied name at a time.** Two field names that collide with each
  other, or a field name and a class name that collide through a built
  identifier such as `_Model_<name>_default`, are not covered.
- **Other supplied identifiers.** Lifecycle supplies more than twenty other
  properties as identifiers, such as parameter names of a user's default
  factory. Their sets can be derived but were not judged.
- **Lookups at run time.** A name passed to `getattr`, or an attribute
  inherited from a base class, is in no template. Both packages refuse such
  names by a hand-kept list that neither experiment can check.
- **Python the reader skips.** `global`, `nonlocal`, assignment expressions
  inside comprehensions and `match` patterns are not modelled. Neither package
  uses them where a supplied name lands.
- **Behaviour.** Both experiments report that meaning changed, not what
  happens. The live observations came from separate runs.

## What this taught the design

- The reduction holds on both packages. A finite set read from the templates
  contained every known collision and predicted new ones, with no
  over-approximation left among field names.
- Packages derive identifiers from a supplied name. The text rule has to work
  from the fresh module back to the real one, where it is exact.
- A class body looks names up as it runs. A builtin read before the field's
  property is defined is unaffected. A name from an enclosing function is
  hidden wherever in the body the property is defined.
- The order of a contribution's bindings is part of the meaning. A value slot
  bound before the identifiers is safe; the same slot bound after them is not.
- Testing by example depends on the shapes tried. Four Lifecycle names needed
  a shape the sweep did not have, and the class name was never varied.
- YIDL's compiled plan was enough for the Python rules. The three assembler
  rules had to be learned from behaviour, which is the case for Astichi
  reporting them or removing their cause.
