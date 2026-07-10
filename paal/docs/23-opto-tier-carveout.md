# 23 — carving out the optimizing tier

Until now "the optimizing tier" was a mode of the baseline compiler — specialization woven into the baseline lowering,
driven by a `specialize=` flag. This makes it a **distinct tier**: `paal/opto/`, a separate compiler that shares the
baseline's front-end and back-end but owns the optimization policy. It is the structural realization of the project's
stated shape — *the baseline's job is not to optimize; it is to enable the optimizing tier.*


## The tier boundary

Two compilers now, sharing the middle:

```
            decode  ─────────────────────────────►  the shared IR
          (front-end)                        (CFG of blocks + recipe semantics + feedback)
                                                       │            │
                              baseline: dumb 1:1  ◄────┘            └────►  opto: specialize + register-decouple
                              + feedback profiling                          (consumes the recorded feedback)
                                                       │            │
                                                       └──►  MIR → native  ◄──┘
                                                              (shared back-end: pyqbe/pyasm)
```

- **`BaselineCompiler`** (`paal/baseline/tier.py`) — dumb, correct, eager-localsplus 1:1. Its *only* non-dumb option is
  feedback instrumentation (profiling). It never specializes. It is the worrystone and the deopt/fallback target.
- **`OptoCompiler`** (`paal/opto/tier.py`) — given a code object *plus the type feedback the baseline recorded*, it
  recompiles with the optimizing policy on: register decoupling (values kept in machine registers off localsplus) and
  feedback-driven specialization (guarded unboxed int/float arithmetic, int comparison, the method inline cache,
  constant folding). It stamps `kind: 'optimized'`.

Both go through the same `codegen()` pipeline and the same `build_compiled()` finalizer (shared so the CodeMemory + the
co_extra-pinned metadata are built one way). The runtime's tier-up now reads: baseline compiles a hot function (dumb +
feedback); once it runs hot, the runtime hands it to the **opto tier** to recompile. `test_opto.py` pins the boundary —
the opto tier specializes and stamps `optimized`; the baseline, on the same code, never specializes and stamps
`baseline`, even with feedback on.


## Why this is the honest carveout (and what it is not)

The *policy* is now cleanly separated: optimization lives in `paal/opto/`, correctness in `paal/baseline/`. What the
opto tier does *today* is the specialization set built over the last docs — real, but still per-site fast paths stitched
into the shared lowering, each with an inline deopt to the generic op. It does **not yet** exercise its defining freedom:
to *explode and rearrange* the profiled CFG (trace formation, unbox-forwarding across ops, guard/rebox elimination,
speculative inlining). That is the work that now lives in this module.

The two pieces that unblock it are already in place:

- **The shared IR** it consumes — `DecodedCode` (the CFG) + `OpInfo`/recipes (op semantics) + `FeedbackBuffer` (the
  profile) — exists and is what both tiers read. Making it a *typed, transformation-oriented* IR (carrying "this value
  is a known-int register temp") is the next refactor, now with a real second consumer to shape it.
- **Deopt-to-ceval** (doc 22) — the escape hatch. This is what makes the aggressive rearrangement tractable: an opto
  trace can keep intermediates unboxed in registers and, on any guard miss, materialize the frame at a bytecode
  boundary and bail to the interpreter — *no* baseline-state reconstruction, because ceval owns everything from there.
  That was the crux that made the full `a + b + c`-style unboxed trace hard under an inline-baseline deopt; deopt-to-
  ceval dissolves it.


## Status

181 tests green; `make check` clean. The optimizing tier is a separate tier sharing input IR and asm machinery with the
baseline, free to grow its own transformations, with two fallbacks it can always reach: the baseline (inline, for a
single guarded op) and ceval (deopt-to-ceval, for a whole rearranged region). The baseline stays the dumb worrystone.

Next in this module: the typed IR + trace formation (explode the CFG, forward unboxed values across ops, one shared
deopt-to-ceval per trace) — the first optimization that genuinely rearranges the profiled code rather than specializing
it site by site.
