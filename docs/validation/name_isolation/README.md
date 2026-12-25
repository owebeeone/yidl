# Name isolation: one-assembly check

A validation experiment for the
[domain-name isolation design](../../../dev-docs/YidlDomainNameIsolation.md).
It is the first of that design's three verification levels. It is not part of
YIDL's product code and changes nothing in any package.

## What it checks

A package writes a user's field name into generated Python as an identifier.
The check asks whether that name changed what any other name in the generated
module means.

It generates the module twice from the same declaration: once with the name
under test and once with a name used nowhere else. The name is isolated when
the two modules:

1. have the same syntax tree shape;
2. differ in text only where the fresh name appears, including inside
   identifiers the package derives from it, such as `_y_<name>_current`;
3. look every identifier up in the corresponding scope.

Nothing generated is executed. A package refusing the declaration is recorded
as a refusal, not a finding.

## Result

Each name was declared as one field of a two-field class, for every field
kind, in both positions. The names tried are every identifier in the package's
templates and every Python builtin.

| Package | Names tried | Flagged | Refused by the package | Clean |
| --- | ---: | ---: | ---: | ---: |
| `yidl_undoable` | 284 | 7 | 33 | 244 |
| `yidl_lifecycle` | 516 | 21 | 26 | 469 |

**Undoable.** The seven flagged names are `_HAS_DEFAULT_FACTORY`, `fact`,
`field_name`, `property`, `schema`, `self` and `state`. They are the same
seven that an earlier probe found by running generated classes, recorded in
`dev-docs/FieldNameCollisionFindings.md` in the `yidl_undoable` repository.
The check flags no other name.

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

Five of these return wrong data without raising. Before this check, five
Lifecycle names were known, from a hand-picked list.

Environment: CPython 3.12.12 on macOS arm64, released Astichi 1.1.5 and YIDL
0.1.4, `yidl_lifecycle` 0.1.2 and `yidl_undoable` 0.1.3 from source.

## Run it

Use an environment where the package and its dependencies import. From this
directory:

```sh
python check.py undoable
python check.py lifecycle state schema
```

With no names it runs the full sweep, which took about two minutes for
Undoable and four for Lifecycle.
It prints each flagged name with what differs and exits with status 1 if any
name is flagged.

The comparison has its own tests, which need only the standard library and
pytest. From the repository root:

```sh
python -m pytest docs/validation/name_isolation -q
```

They are outside the configured test paths and do not run with the main suite.

## Files

- [isolation.py](isolation.py): the scope resolver and the comparison. Standard
  library only.
- [packages.py](packages.py): how to ask each package for its generated module
  without running it. This is the only file that imports a package.
- [check.py](check.py): the sweep.
- [test_isolation.py](test_isolation.py): the comparison on small hand-written
  modules. The tests fail under each of six deliberate breaks of the resolver
  and comparison.

## What the check does not show

- **One assembly at a time.** A clean result covers the classes generated
  here: two fields, one of each kind beside a managed companion. It is not a
  statement about every class or every name.
- **One supplied name.** Two field names that collide with each other, for
  example through derived identifiers, are not tried.
- **Names never tried.** A name that is neither in the templates nor a builtin
  was not swept. The comparison would report it if asked.
- **Lookups at run time.** A name passed to `getattr`, or an attribute
  inherited from a base class, is invisible in the generated module. Lifecycle
  and Undoable refuse such names by a hand-kept list; this check cannot tell
  whether that list is complete.
- **Class bodies with branches.** A class body is followed in source order.
  A read inside a loop or branch of a class body may be judged wrongly.
- **Behaviour.** The check reports that meaning changed, not what happens. The
  live observations above came from separate runs.

## What this taught the design

- Packages derive identifiers from a supplied name. The text rule has to work
  from the fresh module back to the real one, where it is exact.
- A class body looks names up as it runs. A builtin read before the field's
  property is defined is unaffected; three names were wrongly flagged until
  the check followed that rule. A name from an enclosing function is hidden
  wherever in the body the property is defined.
- The structural check found a real failure that needs two binding fields in
  a particular order (`value`), from a class with only one. Running classes
  would have needed that exact arrangement.
