# 29 — speculative method inlining (design)

`method_loop` is the last benchmark loop slower than the interpreter (~2.8×). It is call-bound: `s = s + p.step()`
pays a full Python frame setup + teardown every iteration for a one-line method. The fix is to **inline `step`'s body
into the caller's trace**, guarded, so the call disappears. This is the largest feature in the project, and the two
hard constraints are frame capacity and GC-safety — both analysed below.


## The recognized shape

A method-cache'd `LOAD_ATTR` (method form) immediately followed by `CALL`, where the cached callee is an **inlinable
leaf**:

- a single block (no internal control flow), a leaf (no `CALL`, no back-edge, no exception handler);
- no cells / free vars (`co_cellvars`/`co_freevars` empty);
- **read-only args**: `co_nlocals == co_argcount` and no `STORE_FAST` — the args are never rebound, so the callee needs
  *no* local slots of its own (each `LOAD_FAST arg` reads a value we captured at the call);
- the call passes exactly `co_argcount` positional args (the method's `self` + the `CALL`'s oparg args), no
  `*args`/`**kwargs`/defaults/kwonly.

`step(self): return self.x * 3 - 1` qualifies: one arg, read-only, single block, leaf.


## GC-safety — why a scratch callee frame is safe (corrected)

The callee gets its **own localsplus in a stack-alloc'd scratch frame** (`alloc8`, sized `co_nlocalsplus + co_stacksize`
of the callee); the caller's own frame is untouched. The scary-sounding part — a boxed intermediate in scratch, live
across a safepoint — is in fact **safe as long as the scratch holds an *owned* reference**. The cyclic collector
computes reachability from refcounts: it seeds each candidate's `gc_refs` with its refcount, subtracts references *from
other tracked objects*, and treats a positive remainder as an external root. An owned reference from a C scratch buffer
(or a register) is exactly such an external root — it is not a reference from a tracked object, so it is never
subtracted, so the object keeps `gc_refs > 0` and survives. (This is the same reason an owned ref in a CPU register is
safe; the loop-carried work's hazard was *unboxed* values — raw, uncounted — and stale localsplus slots, neither of
which applies to an owned box.) So: every value the scratch frame holds across a safepoint is an owned ref → GC-safe.
Unboxed numeric intermediates are raw but not GC-tracked, so the collector ignores them, as before.

This dissolves the frame-capacity problem entirely (the callee stack lives in scratch, not the caller's fixed frame),
and — better — lets us keep the caller's **call window intact** for a clean deopt (below).


## The mechanism

Fuse the pair and guard at the call:

1. The method-cache `LOAD_ATTR` lowers as today: hit → push `(func, self)` cheaply (no getattr, no bound-method alloc);
   miss → generic getattr.
2. At the `CALL`, if it has an inline plan, **guard the callable == the cached function address**. On the method-cache
   hit path the callable *is* that function, so the guard passes and we inline; on the miss path (or a de-cached call)
   the callable differs and we fall through to the normal `_lower_call`. This re-guard makes the inline self-contained.
3. **Inline** = the callee runs in its scratch frame: copy `self`/args from the (intact) call window into the scratch
   locals as *owned* dups; lower the callee's block with `self._lp` pointed at the scratch (so `LOAD_FAST i` → scratch
   local, the operand stack → scratch stack). The callee's `LOAD_ATTR x` needs the *callee's* name (`x` lives in
   `step.co_names`), so it lowers via the name-taking shim `paal_getattr_name(owner, name)` with `name` baked from the
   callee constants (kept alive by the plan). Feedback/specialization/method-cache/inline state is cleared for the
   nested body (its offsets are in the callee's space). `RETURN_VALUE` yields the (owned) result; then close the scratch
   locals and the real call window (the `CALL`'s DECREF_INPUTS), and push the result at the call-result slot.
4. **Deopt** = the caller's call window is never disturbed during the inline, so on any callee guard-miss or may-error
   op we just release the live scratch refs (the scratch locals + the operand stack up to that op's depth) and
   deopt-to-ceval at the `CALL` offset: the frame is already in its exact pre-`CALL` state, so ceval re-runs the whole
   call (`LOAD_ATTR` + `CALL`) in a real callee frame — correct result *and* correct traceback. The guard-miss at the
   call entry is the same real call. Because the callee is side-effect-free until any possible deopt, re-running is
   sound.

An inlined `step` is then `getattr → int arithmetic → return`, with no frame push/pop and no vectorcall dispatch — the
whole point.


## Scope of the first slice

Single-block, read-only-arg, side-effect-free leaf callee; ops limited to `LOAD_FAST[_BORROW]`, `LOAD_SMALL_INT`,
`LOAD_ATTR` (attribute form), the numeric `BINARY_OP`/`COMPARE_OP`/`UNARY_*`, and `RETURN_VALUE`. (`LOAD_CONST` is
excluded — it would read the *caller's* `co_consts`.) Everything else — multiple blocks, stored args, cells, non-leaf
callees — is refused (real call), fail-closed.


## Landed

Built as designed (`inline.py` recognizer, the `paal_getattr_name` shim, `_lower_inline_call`/`_lower_inline_body`, a
per-callee `alloc8` scratch frame, and the inline-error deopt). Two bugs the tests caught before landing:

1. **A block-context bug**: the inline `_error_dest` emitted its deopt block *inline*, switching the builder's current
   block mid-expression and leaving the firing block unterminated (a malformed-QBE compile error). Fixed by *deferring*
   the deopt blocks (collected during the body, emitted after it), exactly like the exception pads.
2. **Infinite recursion**: `_lower_inline_body` cleared the nested feedback/specialize/method-cache state but not
   `_inline_plans`; a callee op whose offset collided with the caller's inlined-CALL offset re-triggered the inline.
   Fixed by clearing `_inline_plans` for the nested body too.

**Result** (`bench.py`, opto/ceval): **`method_loop`: 2.79× → 2.06×** — the per-iteration frame push/pop and vectorcall
dispatch are gone. It is not yet below 1.00× because the *inlined body's* arithmetic runs generic (the callee's ops are
in the callee's offset space, not the caller's specialization plan, so `self.x * 3 - 1` boxes each step); specializing
the spliced body is the next lever.

Correctness: 209 tests green (`test_inline.py`: the inline fires + fast path; guard-miss on a different receiver type and
on a reassigned method; a callee error — a str attribute making the arithmetic raise — deopting to the same `TypeError`
as the interpreter; a deeper 4-`LOAD_ATTR` body; and correctness with `gc.collect()` forced between calls, confirming
the scratch frame's owned refs are real GC roots). Plus ~6k adversarial-GC differential-fuzz cases, 0 mismatches.
`make check` clean.

Later slices: **specialize the inlined body** (re-run feedback/specialization in the callee's offset space so the
spliced arithmetic forwards — this is what would push `method_loop` below 1.00×), then multi-block callees, stored args,
and non-method function calls.
