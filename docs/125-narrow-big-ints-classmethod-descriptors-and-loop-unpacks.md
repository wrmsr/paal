# 125 - Narrowing `big_ints` Contagion, Classmethod Descriptors, Loop Tuple-Unpack Phis, and Hygiene Wins

## Motivation

Benchmarking unmodified `x/sha256.py` against CPython 3.15.3t PGO+LTO revealed surprisingly modest JIT speedups (`0.697x` on 160 KB, `0.838x` instructions on 1 block) despite the workload being straight-line 32-bit integer arithmetic. Inspecting the compiled HIR graph and storm history isolated four compiler gaps (leaving signed 60-bit `Rep.INT` widening explicitly deferred):

1. **Blanket `big_ints` promotion and unbreakable contagion**: Only a single shift in `x/sha256.py` (`a << 30`, offset `1302`) exceeded signed 60-bit `Rep.INT` (`0xffffffff << 30` is 62 bits). `StormReviewer._promote_big_ints` promoted all 38 `bitop_int_sites` in the function at once, and `ArithLifter` kept every downstream bitwise/arithmetic op boxed even past `& 0xffffffff`.
2. **Parallel tuple-unpack rotations boxed state variables**: 4-tuple state rotations (`hh, g, f, e = g, f, e, ...`) compile in Python 3.15 to `BUILD_TUPLE 4` + `UNPACK_SEQUENCE 4` + `STORE_FAST_STORE_FAST`. `JoinAndLoopLifter` only inspected `instrs[at - 1]` and marked the second target of `STORE_FAST_STORE_FAST` as non-numeric, leaving all 8 SHA-256 working variables boxed across the 64-round compression loop.
3. **Missing `types.ClassMethodDescriptorType` planning**: `paal/sites/attributes.py:class_member()` did not handle `ClassMethodDescriptorType` (`int.from_bytes`, `dict.fromkeys`, `bytes.fromhex`, `float.fromhex`), leaving `int.from_bytes(b[i:i+4], 'big')` as `Generic LOAD_ATTR` + `BytesSlice` + `CallC` instead of fusing to `BytesSliceToInt`.
4. **Two hygiene gaps**:
   - `CallRules._try_pure_c_call` passed `allow_guards=speculate` without gating on `lf.speculates`, causing Tier 1 (`tier='first'`) to emit speculative `(list, tuple)` argument guards on `ll_str_join` and deopt 31 times on `''.join(<genexpr>)`.
   - `paal/hir/passes/escape/iters/ranges.py:_match_range_call_span` rejected inline comprehensions over `range(...)` because `SwapLocal([Null])` and empty `BuildList`/`BuildEmptyDict` sit between `CallC(range)` and `GetIter(range)`.

---

## Changes

### 1. Narrow `big_ints` Promotion & `IntMask` Contagion Break

- **`paal/llpy/lib/ints.py`**: Added `@mir_fn def ll_int_and_u59(a: ptr, mask: u64) -> i64` (annotated `# cpy: Objects/longobject.c:long_bitwise, Include/cpython/longintrepr.h:_PyLongValue`) handling exact `int` values of any digit count (0, 1, 2, or 3+ digits; two's complement `u64(0) - low` for negative values) for `0 <= mask < 2**59`, returning `-1` when `ob_type != int`.
- **`paal/hir/ir/ops.py` & `optraits.py` & `lifting/inlining/common.py`**: Added `@dc.class_options(no_gc=True)` `IntMask(Op)` (`mask: int`, `rep = Rep.INT`, `ARG_REPS = (Rep.REF,)`, `LEAVES = True`), borrowing args, pure-inlinable.
- **`paal/hir/lowering/builtins/ints.py`**: Lowered `IntMask` via `ll_int_and_u59(e.obj(op.args[0]), MirConst(op.mask))` guarded with `csgel res, 0`.
- **`paal/hir/lifting/lifter/arith.py`**: Added `_compact_nonneg_mask(entry)` and wired `int_only == 'and'` on big-int inputs (both `big & mask` and `mask & big`) to emit `IntMask`, returning an unboxed `Rep.INT` value and stopping contagion.
- **`paal/hir/lifting/bigints.py`, `lifter/core.py`, & `inlining/common.py`**: Added `infer_profile_big_ints(code, decoded, profile)` to back-propagate Tier-1 `OperandTypes` `Seen.big_int` feedback from consumer instructions (e.g. `|` after `a << 30`) directly to unambiguous overflowable producers (`+`, `-`, `*`, `<<`, `**`, `//`, unary `-`), wired for both outer functions and spliced callees. This promotes `a << 30` (offset `1302`) on the very first Tier-2 compile with zero Tier-2 deopts and zero storm rounds, avoiding slow-CPU misses against `DEOPT_WINDOW_DEFAULT_NS` (5 s) when running `./python -m paal x/sha256.py` directly.
- **`paal/hir/runtime/storms.py`**: Narrowed `StormReviewer._promote_big_ints` to promote only `direct_big` (the specific overflowing sites) rather than blanket-promoting all `bitop_int_sites` (still used as fallback when an overflowing producer has no watched `OperandTypes` consumer).
- **`paal/hir/passes/` (`foldrules.py`, `rangerules.py`, `loads.py`, `refcounts/immortal.py`)**: Added constant folding (`IntMask(Const)`), box cancellation (`IntMask(BoxInt(x), mask)` -> unchecked `IntBinary('and', x, ConstInt(mask))`), range facts (`(0, op.mask)`), CSE key (`(IntMask, op.mask, strip_dup(a))`), and exact-`int` `NO_FINALIZER` propagation.

### 2. `types.ClassMethodDescriptorType` Support & `int.from_bytes` Fusion

- **`paal/sites/attributes.py`**: Recognized `types.ClassMethodDescriptorType` in `class_member()` when `issubclass(cls, value.__objclass__)` (`mode = 1`, passing `cls` as receiver).
- **`paal/hir/lifting/tracking.py`**: Added `types.ClassMethodDescriptorType` to `IMMUTABLE_TYPES`.
- **`paal/utils/pygen/bindings.py`**: Rendered `ClassMethodDescriptorType` bindings as `f"{cqn}.__dict__['{name}']"` for AOT matcher generation.
- **`paal/hir/lifting/calls/builtinops.py` & `methodrules.py`**: Added `int_from_bytes_classmethod()` (strictly checking receiver is `Const(int)` so subclasses keep subclass construction and overrides) registered on `int.__dict__['from_bytes']`, allowing `int.from_bytes(b[i:i+4], 'big'|'little')` to fuse directly to `BytesSliceToInt`.
- **`paal/hir/lifting/calls/rules.py` & `paal/hir/vault/validation.py` & `slotrules.py`**: Extended `_c_target()`, `extract_c_target()`, and `_s_c_target()` to dispatch `ClassMethodDescriptorType` directly when receiver is a constant subclass of `obj.__objclass__`, stripping `METH_CLASS` (`0x10`) from `ml_flags` and setting `cls_addr = 0` so Vault save/reload validates and relocates identically.

### 3. Loop Symbolic Scan for Parallel Tuple Unpacks, `STORE_FAST_STORE_FAST`, and Local Copies

- **`paal/hir/lifting/lifter/joins.py`**:
  - Added `_const_mask_locals()` identifying non-parameter locals written once in the entry block from a compact non-negative int constant (e.g. `mask = 0xffffffff`).
  - Added `_sim_loop_block()` per-block symbolic stack scan tracking `_TAG_MASK`, `_TAG_BIG`, `_TAG_NON_NUM`, `_TAG_ARITH`, `_TAG_LOCAL`, and `_TAG_TUPLE` across `LOAD_FAST*`, `COPY`, `SWAP`, `BUILD_TUPLE`, `UNPACK_SEQUENCE`, `BINARY_OP` (with `_TAG_BIG & _TAG_MASK -> Rep.INT`), `UNARY_INVERT`/`UNARY_NEGATIVE`, `STORE_FAST`, `STORE_FAST_LOAD_FAST`, and both targets of `STORE_FAST_STORE_FAST`.
  - Propagated `big_locals` monotonically to a fixed point so wide locals (e.g. `s0`) stay boxed with zero doomed back-edge `UnboxInt`s, and added `_close_loop_copies()` (under `ctx.speculates`) to close copy chains (`hh <- g <- f <- e <- Rep.INT`, `a, b = b, a + b`).

### 4. Hygiene Wins

- **`paal/hir/lifting/calls/rules.py`**: Gated `_try_pure_c_call`'s `allow_guards` and `obs_args` on `speculate and lf.speculates`, eliminating Tier-1 speculative guard deopts on `''.join(<genexpr>)`.
- **`paal/hir/passes/escape/iters/ranges.py`**: Added `_is_comp_setup_op()` (`SwapLocal([Null])`, empty `BuildList`/`BuildEmptyDict`/`BuildEmptySet`, `Null`, `Const`, `ConstInt`) and preserved `mid_ops` after `VirtualRangeIter` + arg closes in `_match_range_call_span` / `_try_virtualize_range_iter`, virtualizing inline list/dict comprehensions over `range(...)`.

Regenerated AOT dataclasses and matchers via `make fgc`.

---

## Measurements

Machine: Linux `x86_64`, AMD Ryzen Threadripper 3960X (24 cores / 48 threads), idle system.
Interpreter: CPython 3.15.3t PGO+LTO (`.venv/bin/python`, free-threaded `--disable-gil --enable-optimizations --with-lto`).
Comparison: detached baseline worktree at `345c5e9f` (`before`) vs this commit (`after`), `x/sha256.py` unmodified.

### Unmodified `x/sha256.py` (`paal.install(direct_entries=True)`, settled Tier 2)

| Metric | Before (`345c5e9f`) | After | Change |
| --- | ---: | ---: | ---: |
| 160 KB (2,501 blocks) wall time (`ceval` ~393-401 ms) | 279.45 ms (`0.697x`, 1.44x) | **62.21 ms** (`0.158x`, **6.32x**) | **4.49x faster JIT** |
| 16 KB (251 blocks) wall time (`ceval` ~39.3-39.8 ms) | 28.17 ms (`0.708x`, 1.41x) | **12.11 ms** (`0.309x`, **3.24x**; 5th sample 9.52 ms) | **2.33x faster JIT** |
| 1-block (16 B) instructions (`paal.tools.footprint.measure`) | 1,485,029 (`0.838x` vs 1,771,143 ceval) | **375,837** (`0.212x` vs 1,771,769 ceval) | **3.95x fewer insns** |
| `big_int_sites` promoted | 38 | **1** (`(1302,)`) | -37 sites |
| Tier-1 deopts (`''.join(<genexpr>)`) | 31 | **0** | eliminated |
| Total warmup deopts / steady deopts (`./python -m paal x/sha256.py`) | 32 / 0 | **0 / 0** (65.5 ms from iter 18) | zero deopts, zero storms |
| `sha256` code size (`code_bytes`) | 33,280 B | **26,496 B** | -20.4% |

### Core Real Workloads Regression Check (`x/hirvary.py`)

Command: `./python x/hirvary.py http_sha1,http_ping,marshal,json_stream,sql_render --jobs 5 --repeat 3 "before=@/tmp/paal_base;" after=`

| Workload | Before median (ms) | After median (ms) | Ratio | Notes |
| --- | ---: | ---: | ---: | --- |
| `http_sha1` | 112.850 | 111.281 | `0.986x` | -1.4% |
| `http_ping` | 6.069 | 6.175 | `1.018x` | least 6.021 -> 5.995 ms (within noise) |
| `marshal` | 2.160 | 1.889 | `0.875x` | **-12.5% faster** |
| `json_stream` | 3.612 | 3.641 | `1.008x` | flat |
| `sql_render` | 2.144 | 2.265 | `1.056x` | bimodal outlier checked with `--foot` below |

Follow-up deterministic footprint check:
`./python x/hirvary.py sql_render --foot --jobs 2 --repeat 2 "before=@/tmp/paal_base;" after=`
- `before`: `1,032,261` instructions from `5,109` lines (samples `2.109`, `3.512 ms`)
- `after`: `1,030,548` instructions from `5,057` lines (samples `2.165`, `2.170 ms`, `-1,713` instructions)

---

## Verification

- `make fgc`: exit 0 (`fixdocstrings`, `ruff`, AOT dataclasses + matchers, `flake8`, `mypy` across 1,216 files).
- New unit/regression/Vault tests added and verified with `--hir-refs 8`:
  - `paal/llpy/tests/test_llpy.py::test_ll_int_and_u59_edge_cases` (+ `test_all_registered_stubs_assemble_cross_arch_via_text` on `amd64` and `arm64`)
  - `paal/hir/tests/test_builtins.py::test_int_mask_narrow_big_ints_and_classmethod_descriptors`
  - `paal/hir/tests/test_pending.py::test_loop_parallel_unpack_copies_and_tier1_str_join`
  - `paal/hir/tests/test_escape.py::test_virtual_range_iter_inline_comprehensions`
  - `paal/hir/vault/tests/test_modern.py::test_int_mask_and_classmethod_descriptor_cached_cross_process`
- `./python -m pytest -q -n 32 --hir-refs 8 paal/hir/tests paal/llpy/tests`: **806 passed, 1 skipped, 0 failed** (includes `test_cross_arch.py` for `amd64` + `arm64` and `test_refcounts.py`).
- `./python -m pytest -q -n 16 --hookless paal/hir/tests/test_builtins.py paal/hir/tests/test_pending.py paal/hir/tests/test_escape.py`: all tests passed under `--hookless`.
- `./python -m pytest -q -n 32 --skip-backends paal`: 2,757 passed; the 11 `paal/tests/fuzz/` timeouts reproduce identically on baseline `345c5e9f` (pre-existing regression from commit `88c5bd4b`'s lazy engine loading when `paal/tests/fuzz/taps.py:229` calls `get_engine()` after `paal.install()` before disabling the JIT on the harness thread). One transient GC-count flake in `test_refcounts.py` passed cleanly in isolation and under `--hir-refs 8`.
- `./python -m paal.tools.soak --direct-entries`: **24 modules, 0 differing** (2 known), 1.9 min.
- Targeted stdlib soak on `test.test_long`, `test.test_int`, `test.test_hashlib` (`--direct-entries`) and `test.test_bytes` (`--direct-entries --compile-workers 0`): **0 differing** across all 4 modules.

## Not Done / Deferred

- **Widening `Rep.INT` beyond signed 60-bit (`s59`)**: Explicitly deferred by owner; the remaining 5 boxed ops in `s0` (`a << 30`, `|`, `^`, `^`, `s0 + maj`) in `x/sha256.py` are the expected consequence of keeping `Rep.INT` 60-bit.
- **`arm64` hardware execution**: Only cross-architecture QBE + assembler verification (`test_all_registered_stubs_assemble_cross_arch_via_text` and `test_cross_arch.py`) was run on this `x86_64` host.
- **Fixing `paal/tests/fuzz/taps.py` lazy-engine loading**: Left untouched as an unrelated pre-existing issue from `88c5bd4b`.
