# 26 — inlined guards + loop-carried unboxing (both landed; the numeric loops cross 1.00×)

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


## Landed: loop-carried unboxing crosses 1.00×

Built as designed. `paal/baseline/loops.py` is the fail-closed `analyze_loop_carry`; the lowering carries the recognized
locals through a stack-alloc'd scratch home (a new `Alloc` MIR node → QBE `alloc8`, GC-invisible and per-invocation).
The pieces that made it a *win* rather than merely correct:

- **`LOAD_SMALL_INT` on the vstack** — pushing the immortal small int as a boxed temp instead of materializing, so a
  following `i + 1` const fast path does not force a rebox of the carried operand already in a register.
- **A vstack-aware int compare** (`_reg_specialized_compare`, region-only) — so the loop's `i < n` test reads the
  carried counter directly instead of materializing (reboxing) it every iteration.

Together these mean a pure add/sub counter loop touches localsplus **zero times per iteration**: the counter and
accumulator live in registers across the back-edge, reboxed only on the way out.

**Two real bugs the differential harness + suite caught before landing** (both would have been silent miscompiles):

1. A carried local that is *not bound on loop entry* (assigned inside the loop, e.g. a temporary) — the preheader unbox
   read its NULL localsplus slot and segfaulted. Fixed by requiring every carried local to be a parameter or
   preheader-assigned (bound-on-entry); a stored local that is not disqualifies the whole loop.
2. A **latent** missing `sync_sp` on the specialized-binop deopt: it had always relied on a preceding eager
   `LOAD_SMALL_INT` to sync the stackpointer, and moving that op onto the vstack exposed it — a deopt bailed to ceval
   with a stale stackpointer and a corrupt frame. Fixed by syncing at the deopt itself (the carried path already did,
   via the flush).

**Result** (`bench.py`, opto/ceval, <1.00× = faster than the interpreter):

| workload     | + inlined guards | + loop-carried |
|--------------|------------------|----------------|
| counter_loop | —                | **0.16×** (≈6× faster; pure carried add/sub) |
| poly_chain   | 1.28×            | **0.86×** (the small-int/vstack change helps its const chain) |
| int_loop     | 1.15×            | **0.98×** (carried, though the `i*i` mul still reboxes) |
| float_loop   | 1.63×            | 1.59× (floats not forwarded/carried yet) |
| method_loop  | 3.23×            | 2.96× (call-bound) |

Three numeric loops now run **faster than the interpreter**, the counter loop by ~6×. The scoreboard goal doc 24 set —
cross 1.00× on the numeric loops — is met. Correctness: 195 tests green (`test_loops.py` covers the analysis and the
carried lowering's fast path + overflow-deopt + non-int-condition-deopt edges, each vs the interpreter incl. post-loop
local state), plus 15000 differential-fuzz cases (0 mismatches) hammering the overflow / type-miss / never-entered
edges. `make check` clean.

Not yet carried (all fail-closed, so correct — just left on the interpreter-parity path): loops with a non-forwarded op
in the body (`i*i`), float locals, nested loops, loops with a call or an exception handler in the region, and locals not
bound on entry. Widening these is future work; the mechanism (scratch homes, region flush-on-every-exit, deopt-to-ceval)
is now in place.
