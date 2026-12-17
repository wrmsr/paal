# 18 — the first specialization: profile → specialize → guard → deopt

The feedback substrate (doc 16) and register-decoupling mode (doc 17) were both, until now, *inert* — machinery with no
consumer. This closes the loop: `install(specialize=True)` makes a hot function tier up from the baseline to a recompile
that reads its own recorded type feedback and emits a **guarded int fast path** at each monomorphic `(int, int)`
`BINARY_OP` site. It is the smallest possible vertical slice through the whole optimizing-tier pipeline, and it validates
that the feedback is shaped right.


## Why the first specialization is small: deopt is an inline branch

The scary part of any optimizing JIT is **deopt** — bailing out of specialized native code when a runtime guard fails.
Most JITs reconstruct an interpreter frame mid-execution to do it. paal doesn't have that problem, and the reason is the
eager-localsplus baseline: the specialized path and the generic path live in the **same compiled function** and share
the **same localsplus**. So a guard miss is just a local branch to the generic lowering of that same instruction:

```
BINARY_OP @ a monomorphic (int,int) site, operator NB_ADD:

    left_o  = borrow(localsplus[base])
    right_o = borrow(localsplus[base+1])
    if Py_TYPE(left_o)==PyLong_Type && Py_TYPE(right_o)==PyLong_Type:   # the guard
        res_o = _PyLong_Add(left_o, right_o)                            # fast path: skip the binary-op table dispatch
        steal, DECREF_INPUTS, store, sync
    else:
        <the generic BINARY_OP lowering>                               # deopt: same localsplus, same function
```

No frame reconstruction, no global deopt table, no separate "bailout" entry point. The worrystone baseline isn't just a
fallback we keep for safety — it *is* the deopt target, emitted inline. That is the payoff of having built a dumb,
correct, eager-localsplus executor first.


## The pieces

**Specialization codegen** (`lowering._lower_specialized_binop`, `codegen._plan_specialization`). From a recorded
`FeedbackBuffer`, `_plan_specialization` picks the `BINARY_OP` sites that stayed monomorphic `(int, int)` *and* whose
operator has an int fast path — `NB_ADD`/`NB_SUBTRACT`/`NB_MULTIPLY` → the exported `_PyLong_Add`/`_Subtract`/`_Multiply`
(true-divide is deliberately absent: it returns float). The guard compares `paal_type(operand)` against a baked-in
`id(int)` (PyLong_Type's immortal address); `_PyLong_<op>` on two ints can only raise `MemoryError`, so it is an
ordinary may-error leaf whose NULL path takes the existing error edge. The whole thing is a bespoke path in `_instr`,
falling through to the factored-out `_lower_generic` for the deopt arm.

**Tier-up** (the runtime + `_rt`). A single compile is not enough — specialization consumes feedback recorded by a
*prior* run, so it is inherently two-phase:

1. `install(specialize=True)` compiles the hot function with **feedback instrumentation** (the baseline) and arms
   tier-up: `attach_code(..., tier_up_threshold=N)` sets a native-call count on the per-code state.
2. The eval-frame hook increments `native_calls` on each native entry; when it crosses `tier_up_at`, it **re-queues**
   the code (while the correct baseline code keeps running).
3. The compile thread sees a re-queued code that already has recorded feedback → recompiles with `specialize=<that
   buffer>` and **re-attaches** (`tier_up_threshold=0`, so it never re-tiers).

**Re-attach lifetime** — the subtle bit. When the specialized code replaces the baseline, a call may still be executing
the old code on another thread (the runtime lock is only held during hook dispatch, not across native execution).
Freeing the old `CodeMemory` would be a use-after-free; and the old code still writes to the feedback buffer its
metadata holds. So `attach_code` **retires** the old code + metadata into `retired_code_mem` / `retired_metadata` on the
state, kept alive (not freed) until the code object itself dies, when no frame can be running it. Tier-up is once, so
those slots are only ever written from null.


## Proven end-to-end

`paal/tests/test_specialize.py` drives the real runtime loop:

- **Tiers up + stays correct** — `a + b - 1` warms as baseline, runs hot, and reaches `kind == 'specialized'` with both
  sites mapped to `_PyLong_Add` / `_PyLong_Subtract`; the fast path returns the right answers.
- **Deopt handles non-int** — the same specialized `a + b` is correct for floats, mixed int/float, strings, and lists —
  every guard-miss falls through to the generic op.
- **Non-monomorphic sites are left generic** — a site fed mixed types from the start is never specialized.
- **Non-arithmetic ops are left generic** — true-divide (returns float) is not int-specialized.
- **Off by default** — without `specialize=True`, `kind` stays `'baseline'`.


## What this unlocks / what's next

The loop is closed and the feedback's shape is validated. Natural extensions, roughly in order:

1. ~~**A real fast path, not just a direct call.**~~ **Done — see doc 19.** The fast path now unboxes compact ints
   into machine registers, does a single machine add/sub/mul, and re-boxes via `PyLong_FromSsize_t` (no `_PyLong_*`
   dispatch; small results hit the small-int cache with no allocation). The initial `_PyLong_Add` direct call described
   below was the stepping stone; the compact-unbox version replaced it.
2. **More specializations** — float arithmetic, `COMPARE_OP` on ints (branch fusion), attribute/type guards for method
   calls, container indexing. Each is another entry in the plan + a guarded fast path.
3. **The higher-level IR emerges here.** Right now the specialization decision is a flat `{offset -> symbol}` map. As the
   fast paths grow (unbox/rebox, shared guards, redundant-guard elimination across a block), the recipe→MIR gap wants a
   typed, profile-annotated middle IR to carry "this value is a known-int register temp" between ops — the "higher-level
   IR and analysis" piece, now with a concrete consumer driving its design rather than being drawn in the abstract.
4. **Tier-up policy** — the threshold is a fixed constant today; a real policy would weigh call count against site
   monomorphism and re-tier (or de-specialize) if a guard starts missing a lot.

Throughout, the guarantee holds: `specialize=False` (the default) is the dumb 1:1 executor, and every fast path carries
its own inline deopt to it.
