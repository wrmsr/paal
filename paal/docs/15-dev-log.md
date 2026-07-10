# Development Log

## 2026-07-10 — Breadth push: a rock-solid baseline (49 → 71 ops, 18.6% → 62.3% self-coverage)

Strategic turn: before making the IR cleverer (SSA, specialization, inlining), make the baseline **comprehensive**. It
is the correctness oracle every fancier tier will be validated against, so it has to actually hold the weight - refuse
only the fundamentally-out-of-scope (generators/async/suspendable frames), compile everything else. This session drove
that breadth, census-first.

### The census (paal/tools/census.py)

Rather than guess what's missing, a census walks a corpus, compiles each file, and tries to `decode()` every nested code
object - functions, methods, comprehensions, lambdas, PEP-649 `__annotate__` scopes. It reports the fraction compilable
and ranks unsupported opcodes by `usage` (# code objects using it) and `sole` (# blocked *only* by it - the marginal
unlock). The corpus is **our own tree** (paal/pyasm/pyqbe/pyops), which doubles as the self-hosting metric. Baseline at
the start: **18.6%**. Every batch below was chosen by the census; the number is a standing regression signal.

### Self-hosting flag (paal/tests/test_selfhost.py)

The code paal is *made of* - pyasm/pyqbe bit-twiddling through boxed integers - is exactly the long-running-hot-loop
genre it targets. So we point the JIT at a real internal function: `pyasm.arm64.immediates.encode_logical_immediate`
(the ARM64 logical-immediate bitmask algorithm). Reference results are computed on the interpreter before install, then
compared against the jitted results across many bit patterns. paal correctly compiles and runs its own bitmask encoder.
A deliberately early flag; self-coverage grows with op support.

### RAISE_VARARGS — the `raise` statement

A faithful re-implementation of the interpreter's `do_raise` in one shim (`paal_raise`): bare `raise` re-raises the
active exception; `raise X` instantiates a class or uses an instance; `raise X from Y` chains an explicit cause
(`__cause__` + `__suppress_context__`); `raise <non-exception>` is a TypeError; bare raise with nothing active is a
RuntimeError. A `RaiseVarargs` marker (new `raise` control kind) steals the operands, calls the shim, and unwinds at the
instruction's exception dest (an enclosing handler if protected, else the frame exit) - so `raise` inside a `try` routes
to the handler like any other error.

### Batch 1 — everyday leaf/marker ops (the census's top singles)

`LOAD_COMMON_CONSTANT` was the single biggest win (997 sole-blocked - it is how `assert` loads AssertionError). Then a
run of high-frequency ops, most recognizer-derived or one small shim each: `STORE_ATTR` / `DELETE_ATTR` / `DELETE_SUBSCR`
(recognizer-derived, calling `PyObject_SetAttr`/`DelAttr`/`DelItem` directly once the recognizer learned the
`FRAME_CO_NAMES` name-load and the bare-`err` int-error idiom); `STORE_GLOBAL`, `BINARY_SLICE`, `STORE_SLICE`,
`CALL_INTRINSIC_1` (shims); the None branches `POP_JUMP_IF_NONE`/`NOT_NONE` (new `IsNone`/`IsNotNone` predicates, plus a
`Recipe.stack` explicit-net-effect for these composite ops whose uops split `value → b → jump`); the f-string trio
`FORMAT_SIMPLE` / `CONVERT_VALUE` / `BUILD_STRING`; and `UNPACK_SEQUENCE` (a bespoke marker writing oparg slots via
`_PyEval_UnpackIterableStackRef`). → **57%**.

### Batch 2 — closures (the biggest lever)

Nested functions and lambdas are everywhere, and their cell-variable ops co-occur (each ~1000 uses). Six additions -
`MAKE_CELL`, `COPY_FREE_VARS`, `LOAD_DEREF`, `STORE_DEREF` (cell ops over `localsplus`, via `PyCell_New`/`Get`/`Set`),
`MAKE_FUNCTION` (`PyFunction_New` + the frame globals), and `SET_FUNCTION_ATTRIBUTE` (a bespoke marker: attr stolen into
an internal offset, func passed through) - land nested functions, `nonlocal`, and lambdas end-to-end.

### CALL_KW — keyword-argument calls

`CALL` + a trailing kwnames tuple; `paal_call_kw` does the vectorcall with `nargsf = total - len(kwnames)` and the
kwnames tuple, reusing the CALL bespoke path (parameterized by a `kw` flag).

### A real bug fixed: jumps to NOP

The census surfaced a growing `bad_jump_target` count (as more ops let functions decode further). Root cause: a
`POP_JUMP_IF_*` can target a `NOP` (a legal landing pad; control flows through it), which we skip - so its offset was
not a decoded instruction and decode refused. Fix: re-point any jump/branch/handler target that lands on a skipped op to
the next real instruction (where a NOP would flow). This is a correctness fix, not just coverage - `bad_jump_target`
went 56 → 0.

### Where it landed

**71 ops. 18.6% → 62.3%** of our own code objects compile. 128 tests green; `make check` clean. The remaining blockers
are, by the census:
- **`LOAD_FROM_DICT_OR_GLOBALS` (sole ~894, ~22% of the corpus)** - PEP-649 `__annotate__` functions and class-body name
  resolution. Huge census weight but *low hot-value* (annotation scopes run only when `__annotations__` is accessed).
- **class-body / module scopes**: `LOAD_NAME`/`STORE_NAME`/`LOAD_LOCALS` (f_locals-based; also not hot).
- **clearly-scoped hot follow-ups**: container spreads (`LIST_EXTEND`/`SET_UPDATE`/`DICT_UPDATE`/`DICT_MERGE`/
  `LIST_TO_TUPLE`/`GET_LEN`), `CALL_FUNCTION_EX` (`*args`/`**kwargs`), `with` (`BEFORE_WITH`/`LOAD_SPECIAL`/
  `WITH_EXCEPT_START`), `LOAD_SUPER_ATTR`, imports (`IMPORT_NAME`/`IMPORT_FROM`).
- **deliberately out of scope** (keep refusing): `RETURN_GENERATOR`/`YIELD_VALUE`/`SEND`/`GET_AWAITABLE` - generators
  and coroutines need suspendable frames, a different execution model, not this tier's job.

Next up (task #33): the hot follow-ups - container spreads + `CALL_FUNCTION_EX` + `with` + `super()` + imports. The
class-body/annotation scopes (task #34) are high census but low hot-value, so lower priority. `run python -m
paal.tools.census paal pyasm pyqbe pyops` to re-measure.
