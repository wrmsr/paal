# 33 — loop-carry over inlined-call regions (design, then build; landed — every benchmark loop now beats ceval)

`method_loop` (`while i < n: s = s + p.step(); i = i + 1`) is the last benchmark loop slower than the interpreter
(~1.5× after doc 32). What remains is the traffic *around* the call: `s` and `i` rebox/store/reload/unbox through
localsplus every iteration, because `analyze_loop_carry` refuses any region containing a CALL — and the body still
pays a full `PyObject_GetAttr` per `self.x`. This doc designs carrying across a region that contains a **guarded,
provably-pure inlined call**, and the attribute lowering that makes the purity real.

## The correctness model, stated plainly

The carried-state invariant has always been: *carried locals are boxed and GC-valid in localsplus on every edge that
leaves the region*. A call in the region adds a second axis — **observability**. While carried state lives in scratch,
the caller's localsplus slots hold *valid but stale* boxes. That is GC-safe (live owned refs) but semantically visible
to any Python that inspects the frame (`sys._getframe`, PEP-667 write-through `f_locals`, tracebacks).

The existing carried machinery already accepts one narrow observation window: allocation-triggered GC finalizers (a
rebox can collect; `__del__`/weakref callbacks could read — or even write — the frame's stale carried slots, and a
write would be lost on flush). That is adversarial-finalizer territory, accepted since doc 26. What must NOT be
allowed is *ordinary* code observing the frame mid-region: a called method, a property getter, a dunder — that is
everyday semantics, not an adversarial corner. So the line is drawn exactly there:

> **While carried state is live, no ordinary Python may run.** Every path that would run some — an inline-guard miss
> (the real call), a method-cache miss (the generic getattr), any deopt — first flushes the carried locals and then
> hands the whole frame to ceval. The hit path must be *provably pure*.

A consequence worth naming: inside a carried region, guard misses that today fall back inline (the real call, the
generic getattr) instead become flush + deopt-to-ceval — a receiver-type change mid-loop finishes that invocation in
the interpreter. That is the established deopt philosophy (rare shape -> ceval), applied one level up.

## What "provably pure" means for an inlined body

Every op on the body's hit path must run no ordinary Python:

- `LOAD_FAST[_BORROW]` (scratch locals), `LOAD_SMALL_INT`, `COPY`/`SWAP`/`POP_TOP`: pure.
- every `BINARY_OP`/`COMPARE_OP` **specialized** from the callee's feedback (doc 32) — machine ops + a rebox
  (allocation only); their guard misses are deopts, never in-JIT raises.
- `LOAD_ATTR` is the crux. `paal_getattr_name` is a full `PyObject_GetAttr` — a property getter or `__getattr__`
  is arbitrary Python. But on the inline hit path the receiver's type is already pinned (the method cache guarded
  type identity + `tp_version_tag`, and the CALL's callable guard only passes via that path), so the attribute can
  be resolved **at plan time** on the guarded type: if it is a `__slots__` member descriptor, the read is a raw
  offset load — pure C. Anything else (property, class attr, `__getattr__`) is not pure.
- the attr's *owner* must provably be `self` (the guarded receiver): a tiny stack simulation over the single block
  tracks which stack entries are LOAD_FAST-0 values. `self.other.x`'s inner LOAD_ATTR has an unguarded owner type —
  not slot-lowerable, body not pure.

## Increment A — slot-offset attribute reads (standalone win, lands first)

For any inline plan (carried or not): resolve each body LOAD_ATTR name on the cached receiver type; a slots member
(`types.MemberDescriptorType`, `Py_T_OBJECT_EX`) records its byte offset (a new `_rt.get_member_offset(descr)` —
`PyMemberDescr.d_member->offset` is not reachable from Python). The body lowering replaces the getattr chain with:

    borrow(owner) -> load [owner + offset] -> NULL? -> deopt (re-run in ceval: the real getattr raises the real
    AttributeError) -> paal_sr_new (owned) -> replace the vstack top

vstack-native: no materialize on the hit path (the miss arm materializes then takes the inline deopt, the same
pre/post discipline as the forwarding ops). The value is taken *owned* (`paal_sr_new`), not borrowed — in a body that
still contains a generic getattr, arbitrary Python could `del self.x` mid-body and a borrow would dangle. Soundness of
the baked offset: type identity + version tag are guarded on this path, and assigning over the class attr (e.g.
making `x` a property later) bumps `tp_version_tag` -> the cache misses -> generic path.

Non-slot attrs keep the getattr shim (and merely make the body impure — inlining and body specialization still apply).

## Increment B — the carried region admits the pure call

- **Analysis** (`loops.py`): the region may contain the (method-cache'd LOAD_ATTR, inline-planned CALL) pair iff the
  plan is pure; codegen reorders so the inline plans (and their purity) exist before `analyze_loop_carry` runs, and
  passes them in. Everything else keeps the existing whitelist + specialization requirements.
- **Lowering**:
  - method-cache miss and inline-guard miss, in-region: flush carried + deopt-to-ceval (at the LOAD_ATTR / CALL
    offset respectively) instead of the inline generic/real-call fallbacks.
  - the body's inline deopts, when the CALL sits in a carried region: release scratch refs, **flush carried**, then
    deopt at the CALL. (`_InlineCtx` carries what the deopt block needs; scratch addressing moves off `self._lp` so
    the flush can use the caller's.)
  - `_cur_region` is forced False while splicing a body (the callee's local indices must not collide with the
    caller's carried set).
  - the region's残 generic may-error edge — `JUMP_BACKWARD`'s periodic check — routes through a flush-then-error pad.
    This closes a **pre-existing gap**: a KeyboardInterrupt on a carried backedge exited the frame with the carried
    locals' stale boxes in localsplus (valid, so no crash — but the traceback observed stale values, exactly the
    class doc 28 closed for arithmetic). Found by this design review, fixed for all carried regions.
- **What still reboxes**: the accumulator's *operand-stack copy* under the call window (`s` in `s + p.step()`) — the
  vstack materializes before the eager CALL machinery. Killing that too is Increment C (below), if A+B don't cross
  1.00×.

## Increment C (named, built only if needed) — partial materialization across the pure call

Materialize only the call window; deeper unboxed vstack entries keep their registers, their slots NULL-seeded for GC
validity (the same seeding trick `_materialize` already uses), and every deopt inside the call reboxes them before
handing to ceval. This removes the last per-iteration rebox but complicates every deopt path — measure A+B first.

## Verification

The doc-26/28 discipline, extended to the new edges: differential fuzz asserting post-loop locals (not just returns)
across — receiver-type change mid-loop (flush+deopt), method reassignment mid-loop (version miss), unset-slot
AttributeError mid-loop, non-int attr values (body deopt), exceptions from the loop's own arithmetic, and forced-GC
sweeps; plus the slot-resolution boundary tests (property/`__getattr__`/class-attr stay on the getattr shim; a
property assigned over a slot after tier-up correctly misses via the version guard).

## Landed

Built as designed, plus three things the build surfaced:

- **Increment A** (slot-offset attribute reads, vstack-native): `method_loop` **~1.5× -> 1.04×** on its own — the
  per-iteration `PyObject_GetAttr` was the single biggest remaining cost. The value is taken owned via `paal_sr_new`;
  the unset-slot NULL deopts to ceval, which raises the interpreter's own AttributeError.
- **Increment B** (the carry): an A/B measurement with verified tier state gave no-carry 1.02× vs carried **0.74×** —
  but the *benchmark* sat at ~1.4× because of the doc-32 scheduling gap: the caller tiers up before the callee's
  feedback exists (or before its buffer has *observed* anything — a subtlety: the buffer is allocated at the callee's
  baseline compile, so "feedback present" is not "feedback recorded"; pending covers unobserved sites too), the body
  isn't pure, no carry — and tier-up never retried. So the **bounded re-tier** landed with it: a first opto compile
  with `inline_pending` re-arms tier-up once at a longer fuse (64), converging to the full plan once the callee has
  run; a re-tier compile never re-arms, so a forever-cold callee costs exactly one extra recompile. The bench's
  warm-up now waits for the settled (non-pending) state before measuring — it measures steady state, so it should
  wait for steady state.
- **A second latent C bug**: the re-tier means a code object can be re-attached twice, but `attach_code`'s retire
  slots were single-shot ("tier-up is once") — a second re-attach would have freed the first retired CodeMemory while
  another thread might still be executing it. Retirement is now a chain (lists), every superseded generation kept
  until the code object dies.
- The pre-existing carried-region gap flagged in the design (the backedge periodic check's error edge not flushing
  carried locals) is fixed via region error pads for all carried regions, not just call-bearing ones.
- **Increment C (partial materialization) was not needed** — the accumulator's one operand rebox under the call
  window remains, and the loops cross 1.00× comfortably without touching it. It stays named for a rainy day.

Scoreboard (opto/ceval, <1.00× = faster than the interpreter): **method_loop 4.9× -> 0.67×** end to end (doc 24's
starting point was 3.55×) — and with it, **every benchmark loop now runs faster than the interpreter**:
float_loop/counter_loop 0.17×, float_accum 0.21×, poly_chain 0.30×, nested_loop 0.33×, int_loop 0.39×,
method_loop 0.67×.

Correctness: 223 tests green (`make check` clean) — new coverage per the verification plan: the slot boundary tests,
the carried-call fast path + every flush edge (mid-loop compact overflow, body deopts incl. the unset slot, the
receiver-type cache miss, str-TypeError), the impure-body carry refusal, and the no-prewarm convergence test; plus
16k differential-fuzz cases (2 seeds, post-loop locals pinned via `(s, i)` returns) through the carried call region,
0 mismatches.
