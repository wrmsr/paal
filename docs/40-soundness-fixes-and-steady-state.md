# 40 — two inlining soundness bugs fixed, builtin method calls, and a bench that measures steady state

Three things since doc 39:

- the open soundness question it recorded was a real bug, and a second one turned up next to it; both are fixed;
- the cache records got names;
- the scoreboard was measuring the wrong thing (CPU frequency ramp-up).

Re-measured at steady state, the glue suite now has three workloads faster than the interpreter (opto ÷ ceval time,
below 1.00× beats it):

| workload    | doc 39 (as measured then) | now (steady state) |
|-------------|---------------------------|--------------------|
| attr_sum    | 1.48×                     | 0.78×              |
| method_sum  | 1.01×                     | 0.53×              |
| filter_map  | 2.37×                     | 0.91×              |
| dict_get    | 2.47×                     | 1.23×              |
| bimorphic   | 2.89×                     | 2.10×              |
| call_chain  | 2.45×                     | 2.25×              |
| slots_dot   | 2.48×                     | 2.23×              |

Part of that move is real work (builtin method caching below), but most of it is measurement. The two columns are not
comparable as a before/after.


## Soundness bug 1: an inlined body's result was invisible to the GC

Doc 39 named this as an open question. A deterministic reproduction showed it was a real bug.

The free-threaded GC keeps a *deferred-refcount* object alive only through references it can see on frames. Deferred
objects include classes, top-level functions, methods and modules. Their tagged stackrefs hold no reference count, so
the GC counts them by scanning each frame's localsplus up to its stackpointer.

An inlined body's attribute read took its reference with `SrTryNewCompare`, which pushes a deferred object tagged.
The body's registers and scratch frame are on no frame. So in this sequence:

1. the body returns `self.v`, a fresh class whose only other reference is the holder;
2. the caller closes the call window, freeing the holder;
3. the holder's next slot has a `__del__` that runs a GC;
4. the result has not been stored to the frame yet.

Here the GC found the class unreachable and collected it under the result.
`test_inline.py::test_inlined_result_survives_a_gc_before_it_reaches_the_frame` reproduces it every time: the old op
fails it (the class's `tag` attribute is gone), the fixed one passes.

The fix is `SrTryNewCompareStrong` (`_Py_TryIncrefCompare`): always an owned reference, even for a deferred object. Its
slow path is a new helper, `paal_try_incref_compare_strong`. Inlined bodies use it for every attribute read.

What makes everything else safe, audited:

- **The caller's register-mode values** are materialized to the frame before every point where a GC could run. That
  was already the vstack's invariant.
- **The caller-level attribute cache** stores its result to the frame before anything else can run.
- **An inlined call's arguments** are copies of the caller's call window. The window stays inside the visible stack
  until after the result is stored.
- **Pinned constants** are kept alive by the compiled code itself.


## Soundness bug 2: inlined bodies could run user code twice

Every deopt inside an inlined body hands the frame to ceval to re-run the whole call. That is only sound if nothing the
body did before the deopt is observable. But bodies could contain a generic getattr (a property) or a generic
operator (a dunder method). If one ran and then a later op missed its guard, the re-run ran it again.

`test_property_side_effects_run_once_across_a_deopt` has a property with a side effect, followed by a multiply whose
int guard misses on a float. Without the fix the property ran 11 times for 10 calls.

**Now only pure bodies are spliced.** A pure body contains only slot or inline-value reads, specialized arithmetic and
stack ops, so a re-run repeats nothing observable. An impure body stays a real call. A plan that is impure only because
its callee has no feedback yet still asks for the re-tier, after which it may specialize into a pure one.


## Records, not tuples

These now have names:

- **`MethodCacheEntry`** and **`AttrCacheEntry`** (`baseline/caches.py`, NamedTuples) replace the 5- and 3-int tuples
  threaded through codegen, the lowering, the inliner and loop analysis.
- **`_PadKey` / `_PadSpec`** replace the lowering's exception-pad tuples.
- **`Census`** replaces the census tool's 5-tuple.

The stringly-typed specialization plan (`'int:add'`, `'floatmix:add:L'`) is the next candidate.


## Builtin method calls (CPython's LOAD_ATTR_METHOD_NO_DICT)

The method cache took only Python functions. Builtin types' method descriptors (`dict.get`, `list.append`, `str.join`)
now qualify too: the CALL vectorcalls the descriptor with `self` first, so no bound method is allocated.

The generic-getattr precondition is now CPython's exact test (`_rt.has_generic_getattr`: `tp_getattro ==
PyObject_GenericGetAttr`). It replaces a scan for a `__getattribute__` entry, which wrongly refused `str` (it lists a
plain slot wrapper) and missed `__getattr__` hooks entirely.


## The back-edge periodic check, mostly inline

ceval reports a QSBR quiescent state and checks the eval breaker on every back-edge. The report is a release store,
which QBE can't express on arm64. But reporting quiescence *less often* is always safe: it only delays reclaiming
memory other threads freed, the kind of deferral you said is fine.

So the back-edge now:

- reads the eval breaker inline, a relaxed load (a plain load on both arches);
- decrements a per-invocation countdown, which QBE keeps in a register;
- calls `paal_check_periodic` only when work is pending or the countdown expires: on the first back-edge of each
  invocation, then every 64.

Signals and stop-the-world requests are still seen on the very next back-edge. The existing out-of-process
interruptibility test passes.


## The bench was measuring CPU frequency ramp-up

`attr_sum` timed at 14.7 µs per call in the bench but 7.5 µs in a longer run. Timing 100-call batches showed the JIT's
code running about 2× slower for its first ~50 ms of load, dropping in two flat steps. The interpreter column showed
nothing of the kind.

The chase, recorded because it ruled out a lot:

- **Not the code path.** Deopts, getattr fallbacks, `for_iter` and periodic calls were counted per batch, and are
  identical before and after the steps.
- **Not ownership, the GC, or the JIT thread.** No objects changed owner, and the same steps happen with
  `gc.disable()` and with the JIT thread stopped.
- **Not the code pages.** Re-attaching identical code, compiled and written by the main thread, was fast immediately.
  The same code written by another thread was slow again. That pointed at the instruction bytes being cached on the
  writer's core, but flushing them (`clflush`) changed nothing.
- **It is the CPU clock.** The machine runs the `schedutil` governor. A core that has been idle runs slow until
  sustained load boosts it, in steps.
  - The JIT columns always started right after the tier-up wait, which sleeps between polls; the interpreter columns
    did not.
  - The "fast when the main thread compiled" case is explained by that compile having kept the core busy.
  - The test: a 300 ms busy spin before measuring makes the same code fast from the first batch.

So nothing is wrong with the generated code. The bench now measures steady state, every column alike:

- it runs each workload for at least 1 s, then until the per-call time stops improving;
- it then waits for the JIT thread to go idle (`testing.wait_jit_idle`, backed by `_rt.get_compile_queue_length` and
  `JitRuntime.is_idle`), so no concurrent compile skews the timing;
- its tier-up wait accepts a re-tier that is still pending after 10 s. The re-tier is bounded and never re-arms, and a
  still-pending flag had made the bench time out intermittently.

Every JIT number in docs 38 and 39 was taken on a clocked-down core and overstates steady-state time. Doc 39 has an
erratum: its "correction" of method_sum's 0.54× was wrong; that run had landed after the ramp.


## Next

- **`LOAD_GLOBAL` caching** (CPython's `LOAD_GLOBAL_MODULE`/`BUILTIN`: a keys-version guard on globals, and on
  builtins too). Every call to a module-level function or class goes through it; it would help call_chain and
  dict_get.
- **Bimorphic call sites** (two-entry feedback, a two-way method cache, two inlined arms).
- **Inlining calls with arguments**, whose callee reads attributes of an argument (`o.x` in `dot`). That needs guards
  on the argument's type, from the callee's own feedback.

`make check` clean; full tree (`pytest paal`): 2272 passed, 130 skipped, 8 xfailed.
