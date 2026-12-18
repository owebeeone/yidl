# The economics of correctness in declarative program generation

Research brief · 17 December 2026 · Proposed study

**Research question.** Across a family of applications, can YIDL and Astichi
reduce the amount of code people must write and maintain while preserving the
behaviours they can express and providing machine-checked guarantees about the
generated programs?

**Hypothesis.** A recurring implementation decision is a good candidate for
generation when the same correctness argument applies across many applications.
The economic benefit comes from reusing that argument as well as the code.

## A first case study — YIDL Resource Manager

A developer declares a pool, a cache that needs the pool, and a mailer that
needs the cache. The generator determines acquisition order and emits the
lifecycle methods. The interesting case is what happens when setup only partly
succeeds.

| Event | Required cleanup attempts, in order |
|---|---|
| Pool factory fails before registration | None |
| Cache entry fails after pool registration | Pool |
| Mailer factory fails after cache and pool registration | Cache, pool |
| All three register, then the body raises | Mailer, cache, pool |
| Mailer cleanup raises | The manager must still attempt cache and pool cleanup |

The initial implementation took about **two hours of elapsed collaboration
time** on top of existing YIDL, Dataclass and Astichi infrastructure.
[CI recorded 53 passing tests on each of four Python versions](https://github.com/owebeeone/yidl-resource-mgr/actions/runs/49917397321).
That establishes feasibility. Active human effort, comparative savings and
formal correctness remain unmeasured.

## What to prove

For one activation of a manager, let **R** be the sequence of successful
cleanup registrations. Under the stated execution assumptions, once unwinding
begins, the sequence of cleanup attempts must equal **reverse(R)**. Each
registration is attempted exactly once.

A second obligation connects that theorem to the user's declaration. Every
acquired resource for which the manager accepts ownership must receive the
appropriate registration before setup advances. Otherwise a generator that
registers nothing could satisfy the first theorem vacuously.

The proof should cover normal exit, partial setup failure and exceptions during
cleanup. Model asynchronous cancellation separately, stating when execution
can resume and whether a cleanup operation can be interrupted. Assume the
process continues and callbacks eventually return or raise. An attempted
cleanup does not establish that an external service released a resource.

## How to connect a Lean proof to Python

1. **Specify the contract independently.** Derive expected behaviour from
   declared ownership and dependencies. Keep the contract independent of the
   generator's chosen sequence of calls.
2. **Prove the reusable rule.** In Lean, prove the cleanup property for
   arbitrary valid registration sequences, including partial ones.
3. **Check the emitted program.** Start with a restricted subset of generated
   Python. Independently inspect its control flow, registration points and
   exception paths. Reject unsupported constructs. Document which Python and
   exit-stack behaviours the checker assumes.
4. **Try to falsify the guarantee.** Deliberately omit a registration, reverse
   a dependency or remove rollback on setup failure. The checker must reject
   each faulty output even when the original YIDL model is unchanged.

## What would count as a win?

Compare hand-written Python using standard exit stacks, an ordinary reusable
Python helper, and YIDL with verification. Give all three the same requirements
and failure cases. The reusable helper is essential for distinguishing the
benefit of generation from the benefit of ordinary library reuse.

| Claim | Evidence to collect |
|---|---|
| Less human effort | Authored and maintained lines, active hours, debugging and change effort. Include annotations, proofs, checker and generator maintenance. |
| No loss of generality within the chosen domain | Define the supported behaviours in advance. Record rejected cases, escape hatches and custom code needed for each approach. |
| Stronger assurance | State exactly which faults are ruled out, which are detected by tests and which remain trusted assumptions. |
| Reuse pays off | Measure the fixed investment and marginal cost per application. Identify the number of applications at which total effort breaks even, if it does. |

## Where another generation stage might help

A parametric CAD system could generate a specialised update program for each
design. A higher stage could generate the compiler for an entire manufacturer's
product family. A candidate invariant is that every accepted edit preserves
locked dimensions and declared clearances.

Compare a general solver, a single generator and a staged generator. Hold
supported edits constant. Measure how much implementation **and proof work**
survives a change to a family-wide design rule. That is where the extra stage
could earn its place.

## Related work

- [CompCert's compiler correctness proof](https://compcert.org/doc/html/compcert.driver.Compiler.html)
  illustrates proving that compilation preserves specified program behaviour.
- [Pnueli, Siegel and Shtrichman on translation validation](https://cs.nyu.edu/home/people/in_memoriam/pnueli/transval-icalp98.html)
  offers a complementary approach to checking individual translations.
- [The Genesis of Mix](https://researcher.itu.dk/ws/portalfiles/portal/102597804/mix-history-20231218T0709.pdf)
  explains how separating stages made compiler generation practical.
- [MIT Fab Forms](https://dspace.mit.edu/entities/publication/eeca9d83-3212-4254-833c-8c2f2e2d9b50)
  demonstrates moving expensive CAD calculations ahead of interactive editing.

**The decisive question** is how much correctness evidence survives when the
application changes. If every new application requires rebuilding the proof,
the central economic hypothesis fails.
