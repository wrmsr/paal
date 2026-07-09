# Development Log

## 2026-07-09

Checkpoint: method calls and `for` loops compile natively - the baseline now handles the two control/dispatch shapes
that dominate ordinary Python. New/extended ops: method-load `LOAD_ATTR`, and `GET_ITER` / `FOR_ITER` / `END_FOR` /
`POP_ITER`.

### Method calls (`obj.meth(...)`)

The method-load form of `LOAD_ATTR` (`oparg & 1`) exists so CPython can push `(unbound_func, self)` and skip allocating a
bound method. We take the simpler equivalent: `PyObject_GetAttr` already yields a *bound* method, so method-load lowers
to exactly the classic getattr plus a NULL `self_or_null` - the following CALL then calls the bound method directly. Same
result, one allocation heavier, and it reuses everything already in place. Mechanically it was a one-line recipe change
(add a `Null` for the conditional `self_or_null` output); the conditional-slot machinery from the globals/attrs slice
does the rest, and the automatic method-load refusal simply turns off. Verified: `x.append(y)`, chained
`s.upper().strip()`, `int.bit_length`, and user methods with `self`, all native and leak-free.

### `for` loops (the iterator protocol)

`GET_ITER` is an ordinary borrow/leaf/steal/close recipe (`PyObject_GetIter`). `FOR_ITER` is the interesting one, and it
stretched the CFG in two new ways:

- **Asymmetric branch.** `FOR_ITER (iter -- iter, next)` keeps `iter` on the stack and, on success, pushes `next` and
  falls through to the loop body; on exhaustion it jumps to the loop exit *without* `next`. So its two edges have
  different operand-stack depths - the taken (exhausted) edge is one shallower. The stack-depth worklist now propagates
  a per-edge depth for the new `for_iter` control kind; eager-localsplus still needs no phis because `iter` simply lives
  at a fixed stack slot across iterations (loop-carried through memory, like every other value).
- **The dead END_FOR.** `FOR_ITER`'s exhausted jump is `JUMPBY(oparg + 1)` - dis reports the target as the `END_FOR`
  landing pad, but the runtime skips it and lands on `POP_ITER`. So `END_FOR` is dead code in a plain loop; the
  front-end re-points the exhausted edge past it (to the following instruction) and the unreachable `END_FOR` block is
  pruned. `END_FOR`/`POP_ITER` still get recipes (they are decoded) - both are just a `Close`.

`FOR_ITER` is bespoke-lowered (a `ForIter` marker, like CALL's `DoCall`): peek `iter`, call `paal_for_iter` (advance the
iterator, swallowing `StopIteration` so a null result with no exception means clean exhaustion), then a three-way split -
non-null result steals `next`, pushes it, and falls through; a null result tests `paal_err_occurred` to send a real
error to the error exit or a clean exhaustion to the loop-exit block (which `POP_ITER` closes the iterator in). GC safety
holds throughout: `iter` is synced onto the operand stack before the arbitrary-Python `__next__`.

`FOR_ITER`'s outputs also introduced **pass-through outputs**: `iter` is both an input and an output (it stays), so
codegen now treats an output whose name matches an input as satisfied without a producing intrinsic.

Verified natively on amd64: sums/counts over lists, tuples, strings, `range`, and empty iterables; iterator exceptions
and non-iterable `TypeError` propagating; no leaks (1500/1500 iterated objects finalized across 500 loops); and - the
one I couldn't resist - an unbounded `for _ in itertools.count()` taking a `Ctrl-C`, since `FOR_ITER` falls through to a
`JUMP_BACKWARD` whose periodic check services signals (tested out-of-process with a hard timeout).

### State

`make check` (flake8 / ruff ALL / mypy) green; the paal suite is 77 tests, all passing on amd64 Linux 3.14.6t. The
generated `_op_infos.py` holds 26 ops. Between this and doc 08, the tier now compiles recursive, call-heavy,
loop-and-method Python - real code, not kernels.

Remaining big gaps: container builds (`[...]`, `{...}`, `BUILD_LIST`/`BUILD_MAP`), subscript (`x[i]`), unary ops,
augmented assignment, `CALL_KW`/`*args`, and the still-unbuilt seams (exceptional CFG edges + handler lowering; the
operand-stack-evaporation pass; the recipe auto-recognizer). At 26 ops hand-authored, the auto-recognizer is looking
increasingly like the right next investment.
