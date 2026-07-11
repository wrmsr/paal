# 26 — inlined guards (landed) + loop-carried unboxing (design)

Following doc 25's honest read — forwarding is correct but the per-op *boundary* traffic keeps the JIT slower than
ceval — this covers the two edge-cost attacks, in the order chosen: the safe shim-inlining slice (landed), then the
design for loop-carried unboxing (the slice that actually crosses 1.00×).


## Landed: inlining the two hot guard shims

The type guard on every specialized/trace operand was two shim *calls* — `paal_sr_as_object_borrow` then `paal_type`.
Both are trivial and, crucially, **identical to a single machine op**:

- `PyStackRef_AsPyObjectBorrow(ref)` in this free-threaded build is exactly `(PyObject *)(ref.bits & ~Py_TAG_BITS)`
  (`Py_TAG_BITS == 1`) — one AND. The shim just wraps that mask, so inlining is behavior-identical; like the shim it
  assumes the operand is not an embedded tagged int, which CPython's own macro also assumes (it never special-cases
  tagged ints), so it holds for every operand a guard sees.
- `Py_TYPE(o)` is `o->ob_type` — one load at `offsetof(PyObject, ob_type)` (`0x18` here; the free-threaded
  `PyObject_HEAD` puts `ob_type` after the split refcount fields, so it is *not* offset 0 — baked in from C, never
  hard-coded).

Both offsets/masks are exposed from `paal_rt_get_type_layout` (`ob_type_offset`, `stackref_tag_bits`) and inlined via
`_borrow_obj` / `_py_type`, replacing the calls in every hot guard: the trace unbox (`_unbox_vstack_operand`), the
specialized binop and compare, the method inline cache, and the baseline feedback probe (`_emit_feedback_operand`, so
baseline profiling gets faster too). Pure call-elimination, no semantic change — proven by the unchanged suite (186
green) and `test_specialize`'s structural check (rewritten to count the inlined guard's baked type-address immediate
instead of the eliminated call).

**Result** (`bench.py`, opto/ceval, <1.00× = faster than the interpreter):

| workload    | doc 25 (forwarding) | + inlined guards |
|-------------|---------------------|------------------|
| int_loop    | ~1.25×              | **~1.15×** |
| poly_chain  | ~1.61×              | **~1.28×** |
| float_loop  | ~1.69×              | ~1.63× |
| method_loop | ~3.53×              | ~3.23× |

Every workload moved; `poly_chain` (guard-dominated) moved most. Still short of 1.00× — the remaining boundary cost is
the per-iteration rebox/store/reload/unbox of the loop locals, which only loop-carried unboxing removes.


## Design: loop-carried unboxed locals (the slice that crosses 1.00×)

**The waste.** In `while i < n: s = s + …; i = i + 1`, the counter `i` and accumulator `s` are always compact ints, yet
each iteration reboxes them into localsplus at the bottom (`STORE_FAST` → `PyLong_FromSsize_t` + steal + xclose) and
re-loads + re-unboxes them at the top (`LOAD_FAST` + borrow + type/compact guard). That round-trip — not the arithmetic
— is what keeps the numeric loops above 1.00×.

**The idea.** Keep an eligible loop local **`_Unboxed` in a machine register across the back-edge**. Then `LOAD_FAST i`
reads the register (no load, no dup, no guard), `STORE_FAST i` updates the register (no rebox, no store, no xclose), and
`i < n` / `i + 1` are pure register ops. The rebox happens once on *leaving* the loop, not once per iteration.

**Why this is hard (and where the risk is).** The tier is strictly per-block today: each block's operand stack enters
fully materialized in localsplus, and locals *always* live in localsplus. A register-resident local that persists across
the loop's blocks is a genuinely new, cross-block abstraction. The correctness crux is not the fast path — it is that an
unboxed local in a register is invisible in its localsplus slot, so **every edge that leaves the loop region must first
materialize it** (rebox to the slot): the normal loop-exit, every guard-miss deopt, and every exception unwind. Miss one
edge and the frame is seen with a stale/garbage localsplus slot — a miscompile, the one thing the baseline must never
do.

**The plan — fail-closed, region-scoped, materialize-on-every-exit.**

1. **Eligibility analysis (fail-closed).** Recognize only the simplest safe shape: a single natural loop (one header,
   one back-edge) whose candidate locals are (a) proven always-`int`+compact by feedback at every op that touches them,
   and (b) touched *only* by the whitelisted register ops (`LOAD_FAST`/`STORE_FAST`/specialized int add·sub·compare).
   Any local failing any test stays boxed in localsplus exactly as today. Any loop shape we don't recognize → no
   loop-carried locals at all. This is the "refuse, don't miscompile" discipline applied to the analysis.
2. **A carried register per local**, threaded across the loop blocks as a MIR value with a phi at the header (entry
   value vs. back-edge value).
3. **Prologue** (loop pre-header): unbox each carried local once — guard int+compact, deopt-to-ceval on a miss — into
   its carried register.
4. **Body**: `LOAD_FAST`/`STORE_FAST` of a carried local read/write the register; the arithmetic forwards unboxed as it
   already does. No per-iteration localsplus traffic for carried locals.
5. **Every region-exit edge routes through a materialize block** that reboxes each carried local to its localsplus slot
   before control leaves the loop — the normal exit, each in-loop guard's deopt (materialize *then* deopt-to-ceval), and
   the error/exception path. deopt-to-ceval (doc 22) is what makes the deopt edges tractable: rebox the carried locals,
   set `instr_ptr`, hand a fully-boxed frame to ceval.

**Verification** must be heavier than step 2's, because the failure mode is a silent miscompile on a rare exit: the
differential fuzz has to exercise loop-exit, mid-loop overflow deopt, mid-loop type deopt, and an exception raised inside
the loop body — each asserting the post-loop / post-exception observable state (the locals' values) matches the
interpreter exactly, not just the return value.

This is the first optimization that keeps state in registers *across* CPython's bytecode-boundary contract, so it is
scoped tightly (one loop shape, whitelisted ops, fail-closed) and built behind the same differential harness. It is the
step that takes the numeric loops below 1.00×.
