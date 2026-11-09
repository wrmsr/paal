# 44 — nested inlining, `for`-loop carry, and a returned-borrow fix

Two of doc 43's next steps, and a use-after-free found while doing the first:

- **Nested inlining.** A call inside an inlined body is inlined in turn, so `work -> top -> mid -> leaf` becomes one
  loop body.
- **`for` loops carry their accumulators.** The FOR_ITER is now a carried loop's header, so `t += o.qty` keeps `t`
  unboxed across iterations, as `while` loops have since doc 26.
- **The fix.** An inlined body that returned its argument handed back a borrowed reference, which the caller's
  argument cleanup could free.

Opto ÷ ceval time at steady state; below 1.00× beats the interpreter:

| glue        | doc 43 | now   |
|-------------|--------|-------|
| attr_sum    | 0.80×  | 0.64× |
| method_sum  | 0.56×  | 0.47× |
| filter_map  | 0.70×  | 0.76× |
| dict_get    | 0.78×  | 0.83× |
| bimorphic   | 0.40×  | 0.41× |
| call_chain  | 0.98×  | 0.39× |
| slots_dot   | 0.53×  | 0.47× |

(Single runs; each ratio moves by about ±0.05 between runs. filter_map, dict_get and bimorphic are within that spread,
and so is all of glue2, which none of this touches: its loops have no accumulators that qualify.)

dict_get gave 1.06–1.09× in three consecutive runs during this work, then 0.76–0.87× in eight more of the same code.
Its generated code is identical before and after this doc's changes (the IL diffs clean), and timed outside the bench
harness both versions take the same 12 µs per call. Whatever moved it lay outside the workload; a scoreboard run that
looks like a regression gets re-run before it is believed.

## Nested inlining

A body's CALL gets a function-call plan (doc 43) from the *callee's* own CALL-site feedback, specialized the same way
from the next callee's feedback. Planning stops at three levels and at 96 spliced instructions for the whole tree.
Purity is stamped bottom-up: a body's CALL is pure only as a pure nested plan, and a nested callee still waiting on
feedback keeps the whole plan pending, so the caller re-tiers once.

Two things were missing for such bodies:

- **Global reads.** `mid` and `leaf` are globals of the inlined body. Its LOAD_GLOBALs get their own cache cells
  (doc 42), keyed by (callee code, offset), and read the frame's globals and builtins. The plan's guard therefore adds
  that the callee's `__globals__` and `__builtins__` are the frame's, checked only after the callable is known to be
  the function. The value is taken as a strong reference: a scratch frame is not scanned by the GC. A cell miss calls
  `paal_global_cell_refill`, which scans str-keyed tables only, so no Python runs, and is the inline deopt.
- **Nested deopts.** A nested guard miss is the enclosing body's deopt: the body cannot make a real call, whose effects
  the re-run would repeat. Each level releases its own scratch, then continues as its parent's deopt at the CALL whose
  window is still in the parent's scratch, up to the outermost call, which the interpreter re-runs.

A nested call has one arm, and its miss is a deopt, never a real call, so its body's raw-number result goes to the
enclosing body unboxed: leaf's `x + 1` feeds mid's `* 2` without a box in between. Its slot in the enclosing scratch
holds a NULL until the value is materialized.

call_chain: 0.98× → 0.50× from nesting, 0.47× with `s` carried (below), 0.39× with results forwarded.

## The returned borrow

`def ident(o): return o`, inlined, returned the body's `LOAD_FAST_BORROW` result: a tagged reference to the argument.
The caller then closed the arguments and the call window. For a temporary (`ident([i, i])`) that was the last other
reference, so the list was freed while the result still pointed at it, and later allocations reused its memory. This
has been there since doc 43's function-call plans, and for method plans returning `self` on a temporary receiver.

CPython's RETURN_VALUE makes the value heap-safe. The inlined RETURN_VALUE now takes a strong reference to any tagged
result: one test and a branch, and nothing for an unboxed result, which is boxed fresh. A nested body's result lives
in scratch, so deferred objects need the strong reference too.

## `for`-loop carry

The loop analysis (doc 26) accepted only `while` shapes, whose header ends in a conditional jump. It now also accepts
a FOR_ITER header. The region admits the other everyday reads, each of whose misses already flushes and deopts:

- attribute-cache reads;
- two-class method caches;
- cached global loads, whose miss in a region refills the cell (no Python), flushes and resumes the instruction in
  ceval, so the next run hits.

The FOR_ITER's exits:

- **Inline list / tuple / range paths:** no Python. Their exhausted edge leaves the region through the carried flush.
- **The generic path** (a generator, `reversed`, `map`, an iterator that is not uniquely referenced) runs arbitrary
  Python, so the carried locals are spilled around it: flushed before the call, re-read with guards after it. The call
  may have rebound one through the frame's `f_locals`; a re-read that finds a non-int resumes the body's first
  instruction in ceval. Its exhausted and error edges leave without a second flush, which would overwrite a value the
  call had just rebound. A plain deopt here instead would have sent every generator loop to the interpreter on its
  first iteration.

`for x in xs: s += x` went from 27.9 to 9.1 ns per item.

A `continue` is a second back-edge into the header. The analysis took each back-edge as its own loop, and since
neither region contained the other it refused the loop as not nested. A header's loop is now the union over all its
back-edges, for `while` loops too.

## Tests

- `test_inline_nested.py`:
  - the chain;
  - rebinding, replacing and deleting a global at each level;
  - the same code under other globals;
  - a global constant and a builtin read in a body (rebound, shadowed, deleted);
  - the returned borrow, with a deferred object and refcounts;
  - forwarded raw results meeting every deopt: the compact limit crossed at each level, big ints, floats, bools, a
    TypeError.

  Negative controls: no globals guard; no strong return; forwarding at the top level too.
- `test_loops_for.py`:
  - list, tuple and range loops, the post-loop locals and a never-entered loop;
  - overflow, float and TypeError mid-loop;
  - generators, dict and `map` iterators, a shared iterator;
  - a generator rebinding the accumulator through `f_locals` mid-loop, to a float, and in the call that ends the loop;
  - an exception out of `__next__`, the frame's locals at the raise checked;
  - global and attribute reads in the loop, missed every way;
  - `continue` and `for ... else`.

  Negative controls: no re-read after the generic call; a second flush on its exhausted edge; no flush on the inline
  exhausted edge.
- The glue fuzzer gains:
  - chains, returned arguments and argument attribute reads (nested inlines in 11 of its first 12 seeds' programs);
  - a finalizer that stores to a global those bodies read;
  - chaos that rebinds the chain's inner function;
  - a carried-loop fuzz: random accumulator bodies over seven kinds of iterator, fed what deopts them mid-loop. About
    half its loops carry.
- The cross-arch test compiles function-call and nested inlines for arm64 (it passed no code resolver before, so it
  never planned them).

## Next

- **The call cost.** A call to a function that is not inlined still costs about 45 ns against the interpreter's 25.
  Profiling found no single hotspot: each of the five C layers between the caller's code and the callee's
  (`paal_call_py`, the direct-call helper, `_PyEval_EvalFrame`, the hook, `run_native`) adds a few.
- **Unboxed results at the top level.** The outermost inlined call still boxes its result: its miss is a real call,
  which returns a box, and the two paths must agree. Rebox on the miss path instead, and the loop's add would take the
  raw number.
- **Spilling around real calls.** A loop with a real call carries nothing; spilling around the call would cost a box
  per iteration unless only changed values were flushed.

## Under load

Two of the day's parallel runs (`-n auto`) failed the same pair: `test_attr_cache.py::test_concurrent_writers` at
shutdown ("paal JIT thread did not stop"), then the next test on that worker, which saw no compile within 60 s. A
compile in flight is not interrupted. On a loaded machine the slowest compiles here took over 3 s, and the shutdown
join waited 5 s. After the timeout the next `start()` cleared the shared stop event, which revived the old thread:
two JIT threads, with the next test's compile queued behind the old one's. Each JIT thread now has its own stop event,
so a thread that misses the join still exits after its compile, and the join waits up to 30 s.

Overloading the machine (`-n 64`) fails two or three timing-bound tests per run, on today's commits and on the
session's starting commit alike: pdb stepping, compiles still QUEUED, and the refcount test's allocated-block bound
(its quiesce check passes while the JIT thread is still compiling; alone, the block count moves by 4). Results stayed
correct.

**Truth tests in carried loops.** A specialized TO_BOOL and the `is None` branches are admitted in a region too: the
former's miss already flushes and deopts, and the latter run no Python. Counting loops (`if o.active: n += 1`) carry.

`make check` clean. JIT suite (`make test-fast`): 563 passed, 1 xfailed. Full tree (`make test-par`): 2388 passed,
130 skipped, 8 xfailed, and one failure: `test_inline.py::test_inline_body_attrs_are_slot_lowered` found the caller
optimized before its inline plan was (it waits on the callee's feedback); alone it passed three times out of three.
Another timing bound, to watch.
