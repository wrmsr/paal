# Development Log

## 2026-07-09

Checkpoint: container literals and subscripting compile natively. New ops: `BUILD_LIST` / `BUILD_TUPLE` / `BUILD_SET` /
`BUILD_MAP` and `STORE_SUBSCR`.

### Subscript reads were already free

`x[i]` is not a distinct opcode in 3.14 - it is `BINARY_OP` with the `[]` operator, which already routes through the
generic `_PyEval_BinaryOps[oparg]` recipe. So list/dict/string reads compiled and ran correctly with no new code; only
item *assignment* and the container builds were missing.

### Container builds

`BUILD_LIST/TUPLE/SET/MAP` are variable-arity (`values[oparg]`, or `values[oparg*2]` key/value slots for MAP - a new
size expression), so they get bespoke lowering behind a `BuildContainer` marker, the same shape as CALL. The ownership
choice is the interesting part: the interpreter *steals* the values into the container on success (and leaves them on
error), which is efficient but makes the error path fiddly. We take the uniform, CALL-shaped route instead - the
`paal_build_*` shim borrows each value into the container (incref'ing it in) and never consumes the inputs; the
generated code closes the input values on the success path and leaves them live at full depth for frame teardown on
error. One refcount round-trip per element heavier than the interpreter, and much simpler to reason about. A nice
consequence specific to builds: the close loop is unconditionally safe, because the container holds a reference to every
value, so closing the originals can never drop one to zero (no dealloc, no `__del__`, no GC surprise mid-loop).

### STORE_SUBSCR

`container[sub] = v` is a fixed three-input, no-output op, so it is an ordinary recipe (borrow the three, call the leaf,
close the three). `PyObject_SetItem` returns an `int`, which the recipe's `jnz`-on-result error path can't branch on, so
`paal_setitem` returns a non-null success sentinel / NULL on error - the same trick used for `TO_BOOL` and the periodic
check.

Verified natively on amd64: list/tuple/set/dict literals (including empty and duplicate-collapsing sets); list and dict
subscript stores; item-assignment on a tuple raising `TypeError`, unhashable set elements raising `TypeError`, and
out-of-range list stores raising `IndexError`, all propagating with correct tracebacks; and no leaks - 1500/1500 list
elements and 1500/1500 store-subscr-replaced values finalized. Real composite functions now compile end to end: a
length-indexed dict built in a loop, an even-number filter (`out.append` in a `for` with a modulo guard), a list of
tuples.

### State

`make check` (flake8 / ruff ALL / mypy) green; the paal suite is 86 tests on amd64 Linux 3.14.6t. 31 ops in the
generated table.

The most conspicuous remaining gap, surfaced by trying to write a histogram, is `CONTAINS_OP` (`x in c`) - and `IS_OP`
(`is`), unary ops, `BINARY_SLICE`, augmented assignment, and `CALL_KW`/`*args`. With 31 hand-authored recipes and the
long tail of small ops ahead, the recipe auto-recognizer is now clearly the highest-leverage next step.
