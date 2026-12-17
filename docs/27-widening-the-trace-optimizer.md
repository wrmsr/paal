# 27 — widening the trace optimizer: mul + float forwarding/carrying

Doc 26 landed loop-carried unboxing for int add/sub loops and crossed 1.00×. This widens the covered shapes along the
two obvious axes — the `mul` operator and the `float` type — each a small, mechanical extension of the proven machinery,
each gated by the same fail-closed analysis and verified by differential fuzzing.


## `int:mul` forwarding

`_reg_specialized_binop` forwarded add/sub; it now forwards `mul` too. The overflow argument still holds: both operands
are compact (`< 2**30`), so a product is `< 2**60` — inside a 63-bit `Py_ssize_t`, no machine overflow before the same
`|result| < 2**30` bound decides forward-vs-deopt. The loop analysis's `feeds_unboxed` gains `int:mul`, so a store fed by
a mul is carriable.

The payoff is `int_loop` (`s = s + i*i - 1`): for the benchmark's `i ≤ 2000`, `i*i ≤ 4e6 < 2**30`, so the product now
stays unboxed and the *whole* body forwards and carries instead of reboxing `i*i` every iteration. **`int_loop`:
0.98× → 0.42×** (≈2.4× faster than the interpreter).


## `float` forwarding and carrying

Floats are the same shape as ints for this purpose — `float` has no `__del__` and is not GC-tracked, so a float close is
not a safepoint and a float trace is safepoint-free until its `PyFloat_FromDouble`. Two differences make the float path
*simpler* than int: it unboxes to an IEEE double (`ob_fval`, no tag/compact concept) and has **no range guard** — a
double never grows to a bignum (`inf`/`nan` are valid floats), so a forwarded float result is never rejected.

- The VStack's `_Unboxed` entry gained an `is_float` flag (a raw `Py_ssize_t` or a raw double); `_rebox` /
  `_materialize` dispatch on it (`PyLong_FromSsize_t` vs `PyFloat_FromDouble`). Int and float never mix in one chain — a
  site is monomorphic-int or monomorphic-float per feedback — so the flag is fixed per value.
- `_reg_forward_float` mirrors the int forwarder over doubles (guard `type == float`, load `ob_fval`, `fadd`/`fsub`/
  `fmul`, push `_Unboxed(is_float=True)`), sharing the same materialize-and-deopt-to-ceval miss path.
- **Float carrying**: the loop analysis now classifies each carried local as int or float (from its feeding op's spec)
  and records the float ones in `LoopCarryPlan.float_locals`; a local whose stores disagree on kind is refused. The
  scratch home holds a double, the preheader unbox guards `float` and reads `ob_fval`, the carried load/store move a
  `Ty.D`, and the region flush reboxes via `PyFloat_FromDouble`.

Payoff: a pure-float carried accumulator (`float_accum`: `s = s + 2.0 - 0.5`) crosses 1.00× — **0.83×** — and the mixed
`float_loop` (`s = s + i*2.0`, whose `int*float` product stays generic) improves **1.59× → 1.33×**.


## Mixed `int OP float`

The last numeric gap was mixed arithmetic — `float_loop`'s `i * 2.0` (an `int * float`) stayed generic because the site
is neither monomorphic-int nor -float. It is now specialized: the feedback classifies a `{int, float}` `BINARY_OP` as
`floatmix:<op>:<int_side>` (recording which operand, L or R, is the integer, since order matters for `sub`), and the
lowering coerces that operand — guard int+compact, unbox, **`sltof`** to a double (a new `Conv` MIR node → QBE
`sltof`) — then does the machine float op in operand order and forwards the result as a float. A store fed by a mixed op
carries as a float. Also whitelisted `LOAD_CONST` onto the vstack (like `LOAD_SMALL_INT`), so `x * 2.0` does not
materialize/rebox the carried operand to fetch the `2.0`.

Payoff: **`float_loop`: 1.33× → 0.18×** — the mixed product now forwards and the whole body carries. `float_accum` also
improved (0.83× → 0.23×) from the `LOAD_CONST` change.


## Scoreboard (opto/ceval, <1.00× = faster than the interpreter)

| workload     | start | now |
|--------------|-------|-----|
| float_loop   | 1.59× | **0.18×** |
| counter_loop | —     | **0.20×** |
| float_accum  | —     | **0.23×** |
| int_loop     | 1.50× | **0.41×** |
| poly_chain   | —     | **0.75×** |
| method_loop  | 3.55× | 2.96× (call-bound) |

**Five of six** benchmark loops now run faster than the interpreter — most by 3–6× — covering int add/sub/mul, pure
float, mixed int/float, const chains, and counters. Only `method_loop` (call-bound) remains slower. Correctness: 199
tests green (`test_trace.py` adds float-forwarding, mixed-int/float, and their operand-deopt cases; `test_loops.py` adds
a carried-float-accumulator), plus differential fuzz on int:mul (incl. overflow), float forwarding, float carrying, and
mixed arithmetic — both operand orders, add/sub/mul, and the int/float/str-operand deopts (≈45k fuzz cases total, 0
mismatches). `make check` clean.

Still on the interpreter-parity path (all fail-closed, so correct): `method_loop` (call-bound — wants speculative call
inlining), nested loops, and loops with a call or exception handler in the region. The numeric-loop core is now fast;
the remaining frontier is calls (method inlining) and control-flow (nested/guarded loops).


## A correctness fix found while widening: `break` (mid-loop region exits)

Widening surfaced a latent hole in the loop analysis. Carrying flushes the carried locals back to boxed localsplus on
exactly **one** edge — the header's loop-exit branch. But a loop with a `break` (or any mid-loop exit) leaves the region
from a *body* block, not the header, and that edge was never flushed: the exit block would read the carried locals'
stale localsplus slots while their live values sat unboxed in scratch — a silent miscompile. The analysis now requires
**every** region-exit edge to originate from the header; a non-header region block with an out-of-region successor
refuses the whole loop (fail-closed). `test_loops.py` pins both the refusal and that a `break` loop still compiles and
runs correctly via the non-carried path. This is the same discipline as doc 26's two bugs: the carried-state invariant
is "boxed and GC-valid on every edge that leaves the region", and each exit edge must be accounted for.
