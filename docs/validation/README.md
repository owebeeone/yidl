# Validation

This directory holds empirical validation material for YIDL design and
implementation work.

## Layout (PRE_IMPL Phase 0a)

Subdirectories are fixed up front so contributors know where new artifacts go:

| Directory | Purpose |
|-----------|---------|
| [obligations/](obligations/README.md) | Generate Lean proofs from YIDL, exercise the transaction guard and rollback matchers, check factory and lifetime models, and compare recorded examples for ten Lifecycle field policies. |
| [name_isolation/](name_isolation/README.md) | Check, without running generated code, that a user's field name or class name does not change what a package's own names mean: by comparing generated modules, and by deriving the unsafe names from the templates. Results for Lifecycle and Undoable. |
| `generated_example/` | Behavioral validation: reference lifecycle vs hand-crafted generated strategies; shared scenario harness entry points live alongside this tree as the study grows. |
| `field_representability/` | Focused probes for unclear helper kinds or edge cases. |
| `perf/` | Dedicated performance runners and measurement helpers (same scenarios as behavior, separate execution layer). |
| `study/` | PRE_IMPL harness: scenario + backend ABCs, lifecycle vs `generated_strategy_a` smoke (see `study/CONTRACT.md`). |

Normative study intent: `dev-docs/history/PRE_IMPL_STUDY_DESIGN.md`.  
Ordered execution: `dev-docs/history/PRE_IMPL_STUDY_IMPL_PLAN.md`.

Typical contents also include:

- Python-version comparison work driven by the study matrix
- other bounded experiments that help validate the design

This directory is intentionally separate from:

- `src/` product/source code
- `tests/` parity and main regression suites

Artifacts here are for validation and de-risking. They should not be treated as
supported product code unless they are deliberately promoted.
