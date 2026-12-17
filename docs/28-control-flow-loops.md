# 28 — control flow: guarded, nested, and half-carried loops

Doc 27 finished the numeric-op frontier (mul, float, mixed). This finishes the control-flow frontier: loops whose region
is more than a single straight-line body — an `if` inside the loop, and a nested loop nest — plus **half-carrying**,
which carries the locals it can and leaves the rest on the normal path instead of refusing the whole loop.


## Guarded loops (an `if` in the body) — already correct, now tested

A guarded loop (an `if`/`if-else` that rejoins, no `break`) was already handled by construction: carried locals live in
a stack-alloc'd scratch home that persists across *all* the region's blocks, so a store in one branch and a read in the
join just move the same scratch slot; the sole flush is still the header's loop-exit edge, and the earlier `break` fix
(doc 27) guarantees no other edge leaves the region. Verified with differential fuzzing (both branches, one-sided
guards, mid-branch overflow/type deopts) and pinned by `test_loops.py`.


## Nested loops (a `while` nest) + half-carrying

The analysis was rewritten from "exactly one back-edge, carry all stored locals or refuse" to a nest recognizer:

- **Multiple back-edges → the outermost natural loop is the region.** Every back-edge's natural loop must nest inside
  the largest one (a proper nest); sibling or irreducible loops (no single region is a superset) refuse. Inner headers'
  loop-exit edges land back in the outer body (in-region), so — with the doc-27 rule that *every* region-exit must come
  from the outer header — the only flush point is still the one outer-header exit.
- **Half-carrying.** A local is carried iff all its stores are forwarding-fed, agree on kind, and it is bound on entry to
  the *outer* loop. A nested loop's inner counter is re-initialised (`j = 0`) inside the region, so it is not bound on
  entry and is left **non-carried** — it lives boxed in localsplus and its stores take the normal (rebox) path. The
  region is genuinely half-carried: `s`/`i` (outer accumulator/counter) in scratch, `j` in localsplus. Deopts still
  flush the carried set; the non-carried `j` is already boxed, so ceval resumes a correct frame.
- **Tightened region.** Every `BINARY_OP`/`COMPARE_OP` in the region must be *specialized*. A generic op could raise
  in-JIT (ZeroDivisionError, a TypeError) and take an error edge that does not flush the carried locals — a traceback
  would then observe their stale localsplus slots. Specialized ops instead deopt-to-ceval (flushing carried) on any
  type/value miss, never raising in-JIT. This closes a latent hole for single loops too.

Half-carrying also *widens* single loops: `poly_chain` (`a = <chain>; acc = acc - acc + a; ...`) has an `a` that is
written-before-read and not bound on entry — the old all-or-nothing analysis refused the whole loop; now it carries
`acc` and `i` and leaves `a` non-carried. **poly_chain: 0.69× → 0.32×.**


## Scoreboard (opto/ceval, <1.00× = faster than the interpreter)

| workload     | before | now |
|--------------|--------|-----|
| counter_loop | 0.16×  | **0.16×** |
| float_loop   | 0.18×  | **0.17×** |
| float_accum  | 0.21×  | **0.20×** |
| poly_chain   | 0.69×  | **0.32×** |
| nested_loop  | —      | **0.36×** |
| int_loop     | 0.39×  | **0.39×** |
| method_loop  | 2.81×  | 2.79× (call-bound) |

**Six of seven** benchmark loops now run faster than the interpreter — most by 2.5–6× — covering straight-line, guarded,
and nested control flow. Correctness: 204 tests green (`test_loops.py` adds guarded-both-branches, one-sided-guard,
nested-half-carried analysis + e2e, and turns the old "refuses nested" into "accepts nested half-carried"), plus
differential fuzz on guarded loops (both/one-sided branches), nested loops (inner-loop overflow/type deopts, post-loop
`(s,i,j)` incl. the non-carried counter), ≈75k fuzz cases total across the whole trace optimizer, 0 mismatches.
`make check` clean.

Only `method_loop` remains slower — it is call-bound, and calls (speculative method inlining) are the next frontier.
Still on the interpreter-parity path: `for` loops (FOR_ITER is bespoke, not whitelisted), loops with a call or exception
handler in the region, and irreducible control flow — all fail-closed, so correct.