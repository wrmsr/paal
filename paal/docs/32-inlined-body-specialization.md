# 32 — specializing the inlined callee body (and the use-after-free the fuzz dug up)

Doc 29 landed speculative method inlining and named its next lever: the spliced body's arithmetic ran *generic*
(`self.x * 3 - 1` boxed each step through the binary-op table), because the callee's ops live in the callee's offset
space, invisible to the caller's specialization plan. This closes that: the inlined body now gets its own
feedback-driven specialization, in two slices — and the differential fuzz built to prove it uncovered a latent
use-after-free in the deopt-to-ceval hand-off that predates this work entirely.

## Where the body's plan comes from: the callee's own feedback

The key observation: a callee worth inlining is *hot in its own right*, so it has been baseline-compiled with feedback
and has recorded monomorphic type facts — keyed by **its own bytecode offsets**, which is exactly the space the spliced
body's instructions lower in. No new profiling machinery needed; the plan is sitting there.

- `codegen(..., callee_feedback=)` takes a lookup (`code -> FeedbackBuffer | None`); `_specialize_inline_plan` runs the
  ordinary `_plan_specialization` over the callee's decoded block and annotates the `InlinePlan` (`spec`/`const_rhs`,
  callee-offset-keyed). No feedback -> the plan is unchanged and the body lowers generic, fail-closed as before.
- The runtime supplies `JitRuntime._lookup_feedback` (the compiled-metadata map) to the opto tier's compile.
- **The opto tier now carries the feedback buffer it consumed forward into its metadata.** Load-bearing, not
  observability: once the callee has *itself* tiered up, its metadata is the optimized one — without the
  carry-forward, a caller tiering up after its callee found no feedback and silently inlined a generic body. (It also
  keeps `get_type_feedback()` working after tier-up.)
- `metadata['inline_specialized']` = `{CALL offset -> {callee offset -> descriptor}}` surfaces the result.

## Slice 1: the eager body specializes

`_lower_inline_body` installs `plan.spec`/`plan.const_rhs` instead of clearing them, and the existing eager
specialized lowerings just work inside the body: `_sync_sp`/`_set_instr_ptr` already pin the caller frame at the CALL
while inlining, and a fast path's error edge already routes through `_error_dest`'s inline deopt like any body leaf's.
`self.x * 3` even gets the const-fold (the preceding `LOAD_SMALL_INT` bakes, only the attr operand is guarded).
**method_loop: 1.95× -> 1.68×** — the op-table dispatch is gone, but each op still reboxed its result.

## Slice 2: the body forwards unboxed (register mode in the scratch frame)

The body now lowers in register mode: the callee's operand stack rides the vstack, so `self.x * 3 - 1` is one
guard+unbox, two machine ops, and a single rebox at the return. Three pieces made the existing trace machinery compose
with the inline context:

- **The forwarding deopt**: `_reg_specialized_binop`/`_reg_forward_float`'s guard-miss arm, inside a body,
  materializes the vstack to scratch and then jumps to the standard *inline* deopt (release scratch + arg dups,
  re-run the whole CALL in ceval) instead of the plain deopt-at-instr — the callee has no frame of its own to resume.
  The composition is safe because the fault depth always equals the live vstack length, and materialize makes exactly
  the `[0..depth)` scratch slots valid that the inline deopt then closes.
- **`_rebox`'s OOM edge** is likewise inline-aware (an inline deopt, not the frame exit, which knows nothing of
  scratch).
- `LOAD_ATTR` and `RETURN_VALUE` read the scratch operand stack directly, so the body materializes around them.

Carried-loop state cannot leak in: a carried region can never contain a CALL (`loops._REGION_OPS`), so `_cur_region`
is always false while splicing. `floatmix` bodies (`self.x * self.y`, int × float) specialize too — the register path
handles the coercion. **method_loop: 1.68× -> ~1.5×.**

## The fuzz, and the latent segfault it found

A 4000-case differential fuzz (compact/boundary/bignum ints, floats, bools, error shapes, forced `gc.collect()`)
segfaulted almost immediately — and bisection showed it was **not this work**: a stashed pre-change build crashed
identically. The trigger: a *jitted caller* whose *jitted callee* deopts-to-ceval mid-call, isolated to
`ref_p (baseline) -> step (optimized, guard-miss deopt on a None attr)`.

The bug was in the sentinel hand-off (doc 22). The hook enters native code with `tstate->current_frame = frame`; on a
sentinel it delegated to `_PyEval_EvalFrameDefault` *leaving that in place*. But ceval's entry pushes a C-stack entry
frame whose `previous` captures `tstate->current_frame` — and restores current_frame FROM that capture when the frame
returns or unwinds. So ceval restored `current_frame` to the very frame it had just cleared and popped. An interpreted
caller immediately re-sets current_frame after the call, which is why doc 22's tests (interpreter callers all) never
saw it; a **jitted** caller does not, so it kept running with a dangling current_frame — and its own later NULL-path
traceback materialization (`PyThreadState_GetFrame`) or any GC frame scan dereferenced freed memory.

The fix is one line in `paal_eval_frame`: unwind `tstate->current_frame = frame->previous` *before* the sentinel
delegate — exactly matching the hook's not-compiled delegate path, where current_frame is still the caller's. The
regression test (`test_deopt.py::test_callee_deopt_keeps_caller_frame_chain`) drives the real tier-up loop and was
verified to segfault against the pre-fix runtime. This class of bug — correct under interpreted callers, fatal under
jitted ones — will recur as more of the stack goes native; the fuzz's jitted-caller-of-jitted-callee shape is the
oracle that catches it.

## A scheduling gap, noted

The body's plan is read once, at the caller's tier-up. A caller that tiers up before its callee has recorded feedback
inlines a generic body — and tier-up fires once, so it never heals. The tests warm the callee first (also the
realistic steady-state); the standing fix is a re-tier policy (doc 18's open item), not special-casing here.

## Where it landed

- `method_loop`: **1.95× -> ~1.5×** (1.45–1.54× across runs; the last benchmark loop still above 1.00× — all others
  unchanged, 0.16×–0.41×).
  The remaining cost is the per-iteration traffic *around* the call: the caller's loop locals rebox/reload every
  iteration because a region containing a CALL refuses loop-carry, plus the call-window dance (method-cache push, arg
  dup, DECREF_INPUTS closes). The named next lever is **loop-carry over inlined-call regions** — carrying `s`/`i`
  across a back-edge whose body contains a guarded, side-effect-free inlined call. That is a real design piece (the
  carried-state flush contract vs. the inline guard's real-call miss arm) and the right place for its own checkpoint.
- 187 tests green in paal/tests + baseline/tests (new: body-specialization + mixed-body + body-deopt e2e, the
  metadata carry-forward unit test, the frame-chain regression); `make check` clean; the 4000-case fuzz runs
  mismatch- and crash-free post-fix.
