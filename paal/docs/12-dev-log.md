# Development Log

## 2026-07-09

Checkpoint: a batch of small, high-frequency operators. New ops: `CONTAINS_OP` (`in` / `not in`), `IS_OP` (`is` /
`is not`), and the unary ops `UNARY_NEGATIVE`, `UNARY_INVERT`, `UNARY_NOT`.

### The batch

All five needed only a shim plus a recipe made of existing intrinsics - no lowering changes - which is exactly what a
mature op vocabulary should feel like:

- **UNARY_NEGATIVE / UNARY_INVERT** are the one-operand shape of `BINARY_OP`: borrow, call `PyNumber_Negative` /
  `PyNumber_Invert`, steal, close. may_error.
- **UNARY_NOT** flips a bool (a preceding `TO_BOOL` guarantees the input is one): `paal_unary_not` returns the opposite
  immortal singleton. Pure, no error, no close (the input is an immortal `DEAD` bool).
- **IS_OP** is an identity compare xored with the negate bit - `paal_is` returns an immortal bool, no error.
- **CONTAINS_OP** folds `PySequence_Contains` + its `< 0` error + the `^ oparg` bool coercion into one leaf that returns
  an immortal bool or NULL, exactly like `COMPARE_OP`.

### Two that were already covered

Writing the tests surfaced two ops that need no work at all, because 3.14 routes them through machinery we already
handle:

- **Augmented assignment** (`x += 1`) is `BINARY_OP` with an in-place operator (`NB_INPLACE_ADD`, ...), which the generic
  `_PyEval_BinaryOps[oparg]` recipe already dispatches.
- **Constant slices** (`x[1:3]`) compile to `BINARY_OP` with the `[]` operator over a pre-built slice constant - the same
  path as ordinary subscript. (Non-constant slices, `x[a:b]`, still need `BUILD_SLICE` / `BINARY_SLICE`.)

### The refusal tests moved on

Four tests used `-x` / `UNARY_NEGATIVE` as their stand-in "unsupported opcode"; now that it compiles they were retargeted
at `DELETE_FAST` (`del x`), which is cleanly out of scope. A small sign of progress: the go-to example of something the
baseline can't do had to be replaced.

Verified natively on amd64: membership over lists/dicts/strings and its negation; identity and its negation; numeric
negate/invert; truthiness negation over ints/strings/containers; augmented add; constant slicing; and `TypeError`
propagation for `-"str"` and `1 in 5`, all leak-free. The histogram that motivated this batch (`counts = {}`, `for x in
items`, `if x in counts`, `counts[x] = counts[x] + 1`) now compiles and runs entirely native.

### State

`make check` (flake8 / ruff ALL / mypy) green; the paal suite is 90 tests on amd64 Linux 3.14.6t. 36 ops in the
generated table.

The pattern of the last few slices is now unmistakable: each new op is a shim + a recipe of existing intrinsics, and the
recipes are increasingly mechanical transcriptions of the `bytecodes.c` uop bodies. That is the cue to build the
auto-recognizer next - derive recipes from the DSL AST (which pyops already parses) instead of hand-authoring them -
which is the assessment to make now.
