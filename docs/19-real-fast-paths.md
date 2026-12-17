# 19 — real fast paths: unboxed int/float arithmetic and int comparison

Doc 18 closed the profile → specialize → guard → deopt loop with a placeholder fast path (a direct `_PyLong_Add` call).
This replaces it with *actual* machine-code fast paths — unbox into registers, one machine instruction, rebox — and
extends specialization from int addition to int/float arithmetic and int comparison. Everything still rides the tier-up
loop and the inline deopt from doc 18; only the fast-path bodies got real.


## Unboxing, correctly and by build

The fast paths read CPython object guts directly, so the layout must be exact for *this* free-threaded build — never
hard-coded. Two new `_rt` accessors expose it via `offsetof` / the header macros:

- `get_long_layout()` → `tag_offset`, `digit_offset`, `sign_mask`, `both_compact_limit`, `int_type_addr`.
- `get_float_layout()` → `fval_offset`, `float_type_addr`.

(On this build: PyObject_HEAD is 32 bytes, so `lv_tag` is at 32 and `ob_digit` at 40 — quite different from the default
build, which is exactly why it's read, not assumed.)

To unbox a digit without a 4-byte over-read at a single-digit int's tail, the MIR gained a `loaduw` load (`load_u32`,
zero-extends a 32-bit field into a 64-bit temp), plus `and`/`or` bitwise ops and a `Ty.D` (double) type — all of which
the pyqbe backend already supports (`loaduw`, `mulsd`, the FP-register call ABI). The MIR extensions are in paal's own
`mir/`; pyqbe was not touched.

### int (`int:add` / `int:sub` / `int:mul`)

Guard 1: both operands are exactly `int` (`Py_TYPE == PyLong_Type`). Guard 2: both are **compact** —
`(tag_l | tag_r) < both_compact_limit`, one OR + one unsigned compare (this is CPython's own `_PyLong_BothAreCompact`).
Then unbox each — `(1 - (lv_tag & sign_mask)) * ob_digit[0]`, a `loaduw` + a couple of ALU ops — do a single machine
`add`/`sub`/`mul` on the `Py_ssize_t` values, and rebox with `PyLong_FromSsize_t` (small results hit the small-int
cache → no allocation). A compact pair *cannot overflow* these ops (values < 2**30, so add/sub < 2**31 and mul < 2**60,
all inside a 63-bit `Py_ssize_t`), so there is **no overflow deopt** — the compact guard subsumes it. Either guard miss
falls through to the generic `BINARY_OP`.

### float (`float:add` / `float:sub` / `float:mul`)

Simpler — a float has no "compact" concept. Guard both are exactly `float`, `loadd` both `ob_fval` doubles into FP
registers, one machine `add`/`sub`/`mul` (`addsd`/…), rebox with `PyFloat_FromDouble`. Reuses the *same* BINARY_OP
feedback (it already records float monomorphism); the plan just recognizes `{float}` operand types.

### int comparison (`cmp:csltl` / `cslel` / `ceql` / `cnel` / `csgtl` / `csgel`)

`COMPARE_OP` is a bespoke path, so it had to be added to the feedback instrumentation (a `_emit_feedback` call in
`_lower_compare`, and `COMPARE_OP` in `INSTRUMENTED_OPS`). Specialized: guard both int + compact, unbox, one signed
machine compare, and materialize `Py_True`/`Py_False` from the 0/1 flag. An int comparison's result is a bool regardless
of the `oparg & 16` coerce bit, so it matches the generic op. Nothing here runs Python or allocates (the bools are
immortal), so the fast path has **no safepoint and no error edge** — pure guards + compare + a branchless bool select.

The plan value is now `<family>:<op>` — `int:add`, `float:mul`, `cmp:csltl` — and the lowering dispatches on the family
prefix. `metadata['specialized']` surfaces the map for tests/observability.


## Proven

`paal/tests/test_specialize.py` (all green, plus ~9000 fuzz cases run during development):

- **int**: tiers up; correct across zero, both signs, the single-digit boundary, and non-compact bigints (deopt).
- **float**: correct across signed zero, large magnitudes, and inf/nan; ints and non-numerics deopt.
- **comparison**: all six operators specialize to the right mnemonic; correct across signs/equality; non-int and
  non-compact operands deopt.
- **a hot loop specializes end-to-end**: `while i < n: s = s + i; i = i + 1` specializes *all three* sites —
  `cmp:csltl` for the condition and two `int:add`. `loop(100) == 4950`.

The int/float/compare fast paths are pure machine code behind their guards — this is where feedback + the eager-localsplus
substrate turn into genuine speed.


## What's next

**Deferred — method-call type guards** (the third item of the "more specializations" batch). Unlike arithmetic/compare,
`CALL` is a bespoke path with no feedback instrumentation, and useful specialization there means caching a method
lookup / guarding the receiver type — a larger piece (CALL-site feedback + a guarded inline cache) than the numeric
fast paths. Left for a focused pass.

### #3 first increment (landed): constant-operand folding

A deopt-free slice of the block analysis: when a specialized int `BINARY_OP`/`COMPARE_OP`'s right operand is produced by
a directly-preceding `LOAD_SMALL_INT` (`i + 1`, `i < 10`, `x * 2`), that operand is a compile-time known compact int, so
its type guard, its compact check, and its unbox all **fold away** — the value is baked as an immediate and only the
variable (left) operand is guarded. Verified: `i + 1` emits one `paal_type` guard where `a + b` emits two; correct
across the fuzzed value range and the non-int / non-compact deopts. This is the piece of the block analysis that needs
*no* deopt state reconstruction (a constant never fails its guard), so it is directly correct.

The remaining, larger #3 — **cross-op unboxed traces** — is where the deopt gets real:

**The higher-level IR now has a concrete, measured driver.** The hot-loop result above shows the pressure precisely:
`i` is type-guarded **three times per iteration** (`i < n`, `s + i`, `i + 1`), and `n` once — none of which change type
within the loop. And `a + b + c` unboxes and reboxes the intermediate needlessly. Eliminating those redundant guards and
intermediate reboxes is not a peephole: it needs a value's "known int, currently unboxed in register `r`" fact to flow
*across* ops, which means chaining fast paths into a **trace/region with a single shared deopt** rather than the
per-op guard/deopt diamonds we emit today. That restructuring — a typed, profile-annotated middle IR between the recipe
lowering and MIR, with a small type/liveness analysis — is the "higher-level IR and analysis" piece (#3), now with two
real consumers (arithmetic + comparison) and a benchmark-shaped motivating case rather than an abstract one. It is a
genuine control-flow change to the hot path and the right place for a design checkpoint before building.
