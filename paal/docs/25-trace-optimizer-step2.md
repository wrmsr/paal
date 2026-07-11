# 25 — the trace optimizer, step 2: unboxed forwarding (and what the benchmark says)

Doc 24 laid out the trace optimizer and its verified correctness model. This is the first implemented slice —
**unboxed forwarding of int add/sub across ops** — plus an honest read of where it leaves the scoreboard.


## What landed

Register mode's VStack gained a third entry kind. A slot is now one of:

- `None` — boxed, live in its localsplus slot;
- a `Value` — a boxed stackref held in a machine temp;
- `_Unboxed(val)` — a **raw `Py_ssize_t` in a machine register, of known-int type**, its rebox *deferred*.

A specialized int `add`/`sub` site (`_reg_specialized_binop`) now:

1. reads each operand — an already-`_Unboxed` one is used directly (no load, no borrow, no type/compact guard, no
   unbox); a boxed one is borrowed, guarded exactly `int` + compact, and unboxed, deopting on a miss;
2. does the one machine `add`/`sub`;
3. bound-checks the result `|r| < 2**30` (compact range) **before consuming the operands**, so a deopt re-runs the op
   cleanly. In range → close the consumed int operands (an int close is *not* a safepoint — `int` has no `__del__` and
   is not GC-tracked) and push the result **`_Unboxed`**, deferring the rebox. Out of range → deopt.

Both the **non-const** shape (`a + b - c`) and the **folded-const** shape (`a - 1 + 2`, each right operand a
`LOAD_SMALL_INT` whose value is baked) forward. `_materialize` reboxes any live `_Unboxed` slots GC-safely (seed every
slot with a NULL stackref, sync the stackpointer, *then* rebox each over its NULL — so a GC triggered by one rebox never
scans a not-yet-reboxed garbage slot). `STORE_FAST`/`POP_TOP` handle an `_Unboxed` top (rebox-and-store; drop with
nothing to close). Every guard miss / overflow materializes the live intermediates and **deopts to ceval** (doc 22).

Correctness is well covered: `test_trace.py` (non-const + const chains, overflow-out-of-compact, type-guard-miss, and a
3000-case differential fuzz vs the interpreter), plus ad-hoc fuzzing (8000 cases, 0 mismatches, including overflow /
float / str deopt triggers). The full suite is **181 + 5 green**; `make check` clean.


## What the benchmark says — and why it isn't the win yet

`python -m paal.tools.bench` (steady-state ns/call, opto/ceval; <1.00× is faster than the interpreter):

| workload    | before step 2 | after step 2 |
|-------------|---------------|--------------|
| int_loop    | 1.50× slower  | ~1.25× slower |
| float_loop  | 1.64× slower  | ~1.69× slower (unchanged; float not yet forwarded) |
| poly_chain  | —             | ~1.61× slower (new: a straight-line add/sub chain) |
| method_loop | 3.55× slower  | ~3.53× slower (call-bound; unaffected) |

Forwarding is correct and it *does* remove the intermediate reboxes — but it does **not yet cross 1.00×**, and the
benchmark says exactly why. Even a fully-forwarding chain like `poly_chain` is bookended by per-op **boundary** cost:

- every `LOAD_FAST` dups through a shim *call* (`paal_sr_dup`);
- every operand entering the chain is unboxed through `paal_sr_as_object_borrow` + `paal_type` (both *calls*) + two
  guards;
- every `STORE_FAST` reboxes (`PyLong_FromSsize_t` + `paal_sr_steal`) and `xclose`s the old value — *calls*;
- the loop counter `i` is reboxed-and-stored at the bottom of each iteration and re-loaded-and-unboxed at the top of the
  next.

The chains in real loops are short, so this boundary traffic — not the inner arithmetic — dominates. Forwarding
collapsed the *interior* of the trace; the **edges** are still call-bound, which is the same disease doc 24 named. Two
follow-ups attack the edges directly:

1. **Loop-carried unboxed locals** (doc 24, step 3) — the big one. Keep always-int loop locals (the counter `i`, an
   accumulator `s`) `_Unboxed` **across the back-edge**: no per-iteration rebox/store/reload/unbox, and `i < n` / `i + 1`
   become pure register ops. This is the trace optimizer genuinely *exploding the loop CFG* rather than specializing a
   site — and it needs cross-block value state, a phi at the loop header, and materialization on every loop exit
   (fall-through, deopt, exception). It is where the numeric loops actually cross 1.00×.
2. **Inlining the trivial hot shims** — `paal_type` is a single `ob_type` load; the borrow/dup/close family is
   `_PyStackRef` tag arithmetic. Inlining removes a call per operand and benefits *every* op, not just numeric — but it
   must faithfully reproduce free-threaded deferred-refcount / tag semantics, so it is its own careful slice.

Step 2 is a correct, necessary foundation (the `_Unboxed` entry, GC-safe materialize, and the deopt plumbing are what
steps 3+ build on) — but it is explicitly *not* the finish line. The scoreboard still reads "slower than ceval," and the
next slice that moves it is loop-carried unboxing.
