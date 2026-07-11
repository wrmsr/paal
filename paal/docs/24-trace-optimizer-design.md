# 24 — the trace optimizer: benchmark finding + verified design

## The finding: the JIT is currently slower than the interpreter

`python -m paal.tools.bench` (steady-state ns/call, min over rounds):

| workload    | ceval | baseline-JIT | opto-JIT |
|-------------|-------|--------------|----------|
| int_loop    | 1.00× | 1.71× slower | 1.50× slower |
| float_loop  | 1.00× | 2.07× slower | 1.64× slower |
| method_loop | 1.00× | 4.77× slower | 3.55× slower |

This is the expected consequence of the eager-localsplus baseline: it is **call-bound**. Every operand it touches goes
through a shim *call* (`paal_sr_borrow`/`_dup`/`_close`/`_steal`), every may-error op calls `paal_set_stacktop` +
`paal_set_instr_ptr`, and every value round-trips localsplus. ceval inlines all of that. Opto specialization removes the
op-table dispatch and unboxes, which helps (1.71→1.50, 4.77→3.55), but it still reboxes and re-materializes *per op*, so
the per-op call overhead dominates and the JIT stays a net loss.

The fix is the trace optimizer: keep values **unboxed in registers across ops**, so intermediate reboxes, the
safepoints they require, and the borrow/close shim calls all disappear. This is where the win is, and it is what
`paal/opto/` exists for.


## The correctness crux, verified

The scary part of keeping intermediates unboxed is GC safety: an unboxed `Py_ssize_t` in a register is invisible to the
collector, and the localsplus slot it *would* occupy holds a stale/garbage ref. If the collector scanned that slot at a
safepoint mid-trace, it would trace garbage → crash. So the trace body must have **no safepoint**.

For an **int-only** trace, it doesn't — verified empirically (see the churn test):

- `int` has no `__del__`; ints are **not** cyclic-GC-tracked.
- Therefore closing an int operand (`Py_DECREF` → dealloc) runs no Python and **triggers no GC** — it is *not* a
  safepoint. (100k allocate-and-drop of non-cached ints fired zero gc callbacks.)
- The *only* safepoint in an int trace is a **rebox** (`PyLong_FromSsize_t` allocates → may hit a GC threshold).

So: forward unboxed values across an int-arithmetic run, and the run is safepoint-free until the final rebox. At that
one rebox, sync the stackpointer; the unboxed intermediates are raw ints the GC doesn't care about, and the localsplus
operand slots they "occupy" are never scanned because there is no safepoint before them. GC-safe by construction.

Floats are the same shape (`float` has no `__del__`, not GC-tracked); a float trace is safepoint-free until its
`PyFloat_FromDouble`.


## The mechanism

Extend register mode's VStack with a third entry kind: **unboxed** (a raw `Py_ssize_t`/`double` in a temp, of known
type). Then:

- A specialized numeric op reads each operand: if the VStack entry is already *unboxed*, use it directly (no load, no
  borrow, no type/compact guard, no unbox); if *boxed*, guard type (+ compact for int) and unbox, deopting on a miss.
- It does the single machine op and pushes an **unboxed** result — **deferring the rebox**. No `sync_sp`, no
  `set_instr_ptr`, no rebox, no per-op close-of-a-boxed-result.
- **Overflow bound (int):** forward the unboxed result only if `|result| < 2**30` (compact range). Then every forwarded
  operand is `< 2**30`, so the next op's add/sub is `< 2**31` and mul is `< 2**60` — always inside a 63-bit
  `Py_ssize_t`, never overflowing. A result `>= 2**30` is reboxed and stored (it becomes a non-compact int; a downstream
  op's compact guard then deopts it) — exactly today's per-op behavior at that boundary.
- **Materialize** an unboxed entry (rebox + store to its localsplus slot, sync the stackpointer) before anything that
  needs it boxed and GC-visible: a non-numeric consumer, a block boundary, or a **deopt**.
- **Deopt** on a guard miss: materialize the live unboxed intermediates (rebox each to its localsplus slot), set
  `instr_ptr` to the guard's bytecode offset, and **deopt-to-ceval** (doc 22). The interpreter resumes from a fully
  boxed, correct frame and owns the rest — *no* baseline-state reconstruction, which is the whole reason deopt-to-ceval
  had to exist first. This is what makes the multi-op trace's deopt tractable where an inline-baseline deopt was not.

For `a + b + c` this becomes: guard a,b,c int+compact once → unbox → `t = a+b`, `r = t+c` (two machine adds) → one
rebox. For the `int_loop` body `s = s + i*i - 1`: `i*i` reboxes (product leaves compact range), but `s + … - 1` chains
unboxed. The per-op shim/rebox/safepoint traffic collapses to the trace's edges.


## Implementation plan (a focused build)

This touches the hottest, most correctness-critical code (the VStack, specialization, materialization, deopt, and GC
safety), so it wants a careful, incremental build with the differential harness (opto result == interpreter result) and
the benchmark run at each step:

1. Unboxed VStack entry + `materialize` handling (rebox on demand); prove register mode still matches the interpreter.
2. Unboxed *forwarding* for a straight-line int add/sub run within one block (`a + b - c`), with the `< 2**30` bound;
   differential-fuzz it; measure `int_loop`.
3. Extend to mul and to float; extend across the loop back-edge (loop-carried unboxed locals) — the big `int_loop` /
   `float_loop` win.
4. The trace deopt (materialize-live + deopt-to-ceval) at every guard; fuzz the deopt paths hard (non-int, non-compact,
   overflow-boundary, exception-after-deopt).

Step 2 is the first measurable milestone; the correctness model above is verified, so the risk is in the mechanics, not
the concept. The benchmark is the scoreboard: the goal is to cross 1.00× (faster than ceval) on the numeric loops.
