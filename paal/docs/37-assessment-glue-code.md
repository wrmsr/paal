# 37 — assessment: where the JIT stands against its actual target (glue code)

The project's target is not numeric inner loops. Those already run in C, C++, Fortran or Rust. The target is
*glue*, the way a modern JDK optimizes ordinary application code:

- attribute reads, method dispatch and dict lookups;
- deep call stacks across layers of abstraction, whose targets settle down after warm-up;
- "well-behaved" Python, in data-oriented, Java-like style;
- call sites that are mostly mono-, bi- or megamorphic.

Inlining is the central optimization. This doc measures the JIT against that target, explains why the generated code
looks the way it does, and sets the course correction.


## The scoreboard was the wrong one

Docs 24–33 were steered by `tools/bench.py`, and all of its workloads are numeric loops: `int_loop`, `float_loop`,
`poly_chain`, `counter_loop` and the rest. The one object-flavoured case is `method_loop`, a zero-arg method on a
`__slots__` class. All of them now beat ceval. The same tiers on glue code are below: ceval vs. baseline vs. opto, 200
elements per call, steady state, x86_64, 3.14.10t.

| workload    | shape                                              | base/ceval | opto/ceval |
|-------------|----------------------------------------------------|------------|------------|
| attr_sum    | `for o in xs: t += o.qty * o.price` (plain class)  | 4.2×       | 4.0×       |
| method_sum  | `t += o.total()`                                   | 6.8×       | 6.5×       |
| filter_map  | `if o.is_open(): out.append(o.sku)`                | 10.3×      | 9.7×       |
| slots_dot   | `s = s + v.dot(w)` (`__slots__`, one arg)          | 3.4×       | 3.5×       |
| bimorphic   | `s += sh.area()` over two alternating classes      | 4.4×       | 4.5×       |
| dict_get    | `v = D.get(k); if v is not None: s += v`           | 3.5×       | 3.2×       |
| call_chain  | `s += top(i)`, top → mid → leaf (tiny functions)   | 4.4×       | 4.2×       |

On glue code the JIT is **3–10× slower than the interpreter, and the optimizing tier barely differs from the
baseline.** None of these hit an inline, a method cache, or loop carry. The reasons:

- **The method cache only accepts dict-less types**: `__slots__`-only, no managed dict (`_resolve_method`). Ordinary
  classes, including non-slots dataclasses, are excluded.
- **Inlining only recognizes `LOAD_ATTR` immediately followed by `CALL`**, i.e. zero-arg calls. `v.dot(w)` has its
  argument load in between, so it is never considered. The callee must also be a single block, with no stores, no
  calls, no `LOAD_CONST` and no locals beyond its args. Deopt is "re-run the whole call in ceval", so it requires a
  side-effect-free callee.
- **Feedback is monomorphic-or-nothing, on nine opcodes.** `CALL`, `FOR_ITER`, `STORE_ATTR` and `LOAD_GLOBAL` are not
  profiled at all, and there is no bimorphic state.
- **Only `+`, `-` and `*` specialize**, and not their in-place forms, so the idiomatic `t += x` stays generic.
- **Plain attribute reads go through generic `PyObject_GetAttr`.** CPython's own specializing interpreter does the same
  read as a type-version check plus one load (`LOAD_ATTR_INSTANCE_VALUE`). paal deliberately decodes the unquickened
  bytecode and so ignores the shape information CPython has already gathered by tier-up time.


## Fixed costs that sit under everything

**The eval-frame hook takes a global mutex on every Python frame entry**, compiled or not (`paal_rt_lock_runtime` in
`paal_eval_frame`).

- Hook installed with nothing ever compiling: call-heavy code runs **3.2× slower**, about 110 ns per frame entry.
- Four threads running the same work take **11.3×** the single-thread wall time with the hook installed, versus
  **1.13×** under plain ceval. A free-threaded program gets worse than serial once paal is installed.

**PEP 523 itself disables CPython's call fast paths.** With `interp->eval_frame` set, ceval refuses to specialize
`CALL_PY_EXACT_ARGS` and friends, as well as `LOAD_ATTR_PROPERTY`, `BINARY_OP_SUBSCR_GETITEM` and `FOR_ITER_GEN`. See
`specialize.c`, and the `DEOPT_IF(tstate->interp->eval_frame)` guards in `bytecodes.c`. Every Python-to-Python call
then recurses through C and the hook. Jitted code calls through `paal_call`, which is vectorcall, so jitted→jitted
calls pay the same. For deep call stacks this is the dominant cost before any generated code runs.


## Why the generated code looks the way it does

`return a + b`, int-specialized at the opto tier, is 184 arm64 instructions with 14 calls, or 120 instructions on
amd64. Symbolized, the IL is:

```
%t1 =l call $paal_localsplus(l %frame)            # frame + constant
%t5 =l call $paal_sr_borrow(l %t3)                # one OR
%t9 =l call $paal_sr_borrow(l %t7)
storel %t5, [stack+16]; storel %t9, [stack+24]    # spill both to the frame...
call $paal_set_stacktop(l %frame, l 4)            # one store
%t13 =l loadl [stack+16]                          # ...and reload them immediately
<type guard, compact guard, unbox ×2, add, range check>
call $paal_sr_close(l %t13); call $paal_sr_close(l %t27)
%t46 =l call $paal_sr_null()                      # returns the constant 0
call $paal_set_stacktop(...); call $PyLong_FromSsize_t(...); call $paal_sr_steal(...); ...
```

There are three layers, in order of cost.

1. **What paal emits.** Most calls are to `_rt` shims that wrap one-to-five-instruction macros: the stackref
   borrow/steal/close/null ops, `set_stacktop`, `set_instr_ptr` and `localsplus`. Every value also round-trips through
   frame memory at every op, to keep the frame exact at each bytecode boundary. To QBE these are opaque calls: they
   clobber caller-saved registers and act as memory barriers, so stores and loads around them cannot be forwarded. No
   backend can clean this up, not even LLVM, because the waste is semantically required by the IL as written.
   `get_sku` (`return o.sku`) makes 10 calls, `order_total` 59.
2. **QBE's arm64 instruction selector**, which pyqbe translates faithfully from upstream `arm64/isel.c`, is naive:
   - `fixarg` puts every constant operand into a register (`mov x2, #16; add x2, x20, x2`);
   - there is no addressing-mode folding (`ldr x0, [x0]` only; amd64 has `amatch` for this);
   - every call target is a three-to-four-instruction `movz/movk` sequence plus `blr`.

   This alone makes arm64 about 1.5× larger than amd64 for the same IL.
3. **QBE's register allocator** leaves move ping-pong around calls (`mov x0, x19; mov x19, x0`), on both arches.

QBE's optimizer does run: promote, SSA, load elimination, GVN, GCM and if-conversion. The guard and unbox arithmetic
comes out tight. It just has almost nothing it is allowed to touch.

**Compile latency**: about 5 ms per bytecode (a 23-bytecode function takes 121 ms: 78% pyqbe, 19% pyasm). That is fine
now, but a deeply inlined compilation unit of a few hundred bytecodes would take seconds.


## What is on track

- **Correctness culture and machinery:** fail-closed analyses, differential fuzzing, negative controls, and 2249
  tests. The runtime gets frames, tracebacks, recursion limits, GC visibility and code lifetime right under free
  threading.
- **Deopt-to-ceval** (doc 22), the escape hatch every speculative optimization needs.
- **Tiering**: a baseline that profiles, an async compile thread, and re-attach with chained retirement.
- **The cheap feedback-buffer mechanism**, with baked addresses and a word per operand. It is the right shape; it
  just profiles too little.
- **Op semantics from CPython's own DSL**, now pinned by fingerprint (doc 36).
- **QBE/pyasm in-house** as the bottom of the stack.

The *concepts* the opto tier has been building are the right ones: speculation with guards, unboxing, values in
registers across ops, inlining with deopt.


## What is off track

- **Workload.** Ten docs of effort went into unboxed int/float forwarding and loop-carried registers, which the target
  code doesn't need. The one glue-shaped case was met through a stack of narrow special cases (slots-only, zero-arg,
  single-block, pure leaf) that don't generalize.
- **Vehicle.** Every optimization is a mode or special case inside the single bytecode→MIR lowering: `_Lowering`, 67
  methods, with the vstack, carried regions and inline context all threaded through it. There is no optimizing IR in
  which types, guards, calls and frame state are values a pass can reason about. The interaction bugs docs 26–33
  record (missed `sync_sp`, inline-plan recursion, the region error edge) are the symptom. This won't stretch to deep,
  general inlining.
- **Inlining's deopt model.** Re-running the whole call in ceval only works for side-effect-free callees, while real
  glue methods append, store and call. General inlining needs **multi-frame deopt**: materialize the inlined callees'
  `_PyInterpreterFrame`s from recorded frame state, then hand the stack to ceval.


## Course correction, in order

1. **Make glue the scoreboard.** Add the workloads above plus a Richards- or DeltaBlue-style OO program, written
   in-house. Keep the numeric loops as regression checks.
2. **Remove the fixed costs.** These are mechanical, all in the baseline, and benefit everything.
   - Take the global lock off the hook's hot path: per-code state read atomically, the lock held only for state
     transitions.
   - Emit the trivial shims as MIR: stackref tag ops, `stackpointer`/`instr_ptr` stores, the localsplus base, and
     inline incref/decref with the free-threaded biased-refcount fast path.
   - Call jitted code directly from jitted code: at a `CALL` whose target is a jitted plain function, push the frame
     inline and call its native entry, bypassing vectorcall and the hook. This recovers what PEP 523 takes from ceval.
   - Add attribute inline caches for ordinary instances (type version plus inline-values index), `LOAD_GLOBAL` caching
     (dict keys versions or watchers), and inline `FOR_ITER` for list and range. Consider seeding these from CPython's
     own quickened inline caches.

   Target: the baseline at or below ceval on glue.
3. **Give the opto tier a real IR.** A typed SSA IR above MIR, with explicit guards, calls as nodes, and a frame state
   at every deopt point. Today's unboxing, loop carry and slot loads become ordinary passes (type propagation, guard
   elimination, unbox and escape analysis) instead of lowering modes.
4. **General inlining on that IR.**
   - Profile call sites and receivers as mono, bi or mega.
   - Inline monomorphic sites, and bimorphic ones as two guarded arms. Megamorphic sites get a plain, fast direct
     call.
   - Allow arguments, multiple blocks, stores and nested calls, made sound by multi-frame deopt.
5. **Backend hygiene.**
   - pyqbe arm64 isel: immediate operands and addressing modes. This is cheap and is most of what makes the darwin
     output look bad.
   - Later: a way to mark calls that don't touch frame memory, cold-path layout, and pyqbe compile speed (which will
     matter once inlining grows compilation units).

Items 1–2 use only infrastructure that exists today. Items 3–4 are the real build, and they reuse the runtime, deopt,
feedback and backend as they are.
