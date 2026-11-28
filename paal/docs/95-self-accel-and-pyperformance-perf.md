# 95 - Self-acceleration compiler codegen and `pyperformance` optimizations

2026-11-28, following docs/94 (`c04ce2a`): a 10-hour work chunk (`82d45bf..1bd93ae`, 10 commits, 39 files,
`+5949/-229` lines) targeting two coupled goals:

1. **Self-acceleration code quality** — measuring and optimizing the native machine code `paal` compiles for its own
   compiler (`paal/qbe`, `paal/asm`, `paal/mir`, `paal/hir`) offline on real compiler workloads (43 real `.ssa.xz`
   jitcases on `amd64` and `arm64`, plus full HIR->MIR->QBE->ASM compilation of 30 compiler functions), **without**
   enabling live self-acceleration inside the runtime yet.
2. **`pyperformance` reliability and throughput** — fixing the `sympy (hir hookless)` 180s timeout so **all 99/99
   MANIFEST benchmarks** pass across `ceval`, `hir hookless`, and `hir direct`, and landing broad HIR, MIR, and `_rt`
   optimizations that cut deopts by **99%** on `paal/qbe+asm` (`135,249 -> 1,309`) and push `pyperformance` to
   **`0.860x`** (`hir hookless`) / **`0.844x`** (`hir direct`) across all 122 in-process benchmarks (**`0.824x`** /
   **`0.807x`** excluding the two GC-heap-size benchmarks), while keeping `real`/`glue`/`glue2` fast and preserving
   every architectural invariant (`paal/_rt/` flat at 4 `.cc` files, `paal/rote` strictly independent of `paal/hir`,
   full `qbe`/`asm` text parsing/rendering intact, and `arm64`/Darwin first-class).

**Environment & interpreter:** AMD Ryzen Threadripper 3960X (48 vcores; concurrency capped `<= 44`). Host interpreter:
**CPython 3.14.10t** (`--enable-shared --disable-gil --enable-optimizations --with-lto`, GCC 13.3.0 **PGO+LTO**).
Cross-compiled **aarch64 CPython 3.14.10t** + `paal._rt` verified under `qemu-aarch64` in an isolated detached worktree;
Darwin compile-checked with `-U__linux__ -Wall -Wextra -Werror`.

---

## The short version

1. **Wave 1 — Worker compile deduplication & `counted` safeguard (`82d45bf`).**
   - Added an atomic `IDLE / QUEUED / IN_FLIGHT / REQUEUE` compile-state machine in `paal/_rt/rt.cc` +
     `paal/runtime.py` so hot call sites on multiple threads or deep recursion no longer enqueue duplicate tier-up
     compiles for the same code object while a worker is already compiling it.
   - Added a `ran == 0 and out == 0` guard in `paal/hir/runtime/engine.py` (`counted`) so hookless tier-up handles
     edge cases cleanly.
   - **Result:** Fixed `sympy (hir hookless)` 180s timeout — all **`99/99`** `pyperformance` MANIFEST benchmarks now
     pass under `ceval`, `hir hookless`, and `hir direct`.
2. **Wave 2A — Worker recursionlimit, `LOAD_FAST_CHECK`, big-int/unary/bool bitops & `IntEnum` (`8a637ef`).**
   - Propagated `sys.setrecursionlimit` to compiler worker threads (`failed=0` on deep recursive compiler graphs).
   - Added `GuardNonNull` (`LOAD_FAST_CHECK`), `UnboxIntIndex`, `IntUnary` (`~`, unary `-` on ints), `FloatNeg`,
     `BoolBitop`, and `IntCompareObj` (`paal_int_compare_obj` for 64-bit / arbitrary-precision ints).
3. **Wave 2B — Fast big-int arithmetic/bit queries, pure set ops, `list * n`, pure tuple keys & targeted reprofile (`4a96a43`, `777a559`, `17eb65f`).**
   - Added inline 1/2/3-digit `paal_try_int64` / `paal_try_uint64` fast paths in `paal/_rt/helpers.cc` plus
     `IntArithObj`, `IntBitLength` (`int.bit_length()`), `IntBitCount` (`int.bit_count()`), `SetAdd`, `SetDiscard`,
     `SetBinop` (`O(min(|a|, |b|))` with cached entry hashes in `777a559`), and `ListRepeat` (`[x] * n`).
   - Extended `_PURE_KEYS` (`paal_pure_key_hash` / `paal_pure_key_equal`) to cover pure `tuple` keys and `IntEnum`
     keys for `dict`/`set` lookups and membership checks.
   - Added targeted `OperandTypes` storm re-profiling and `big_ints` promotion so sites that see >30-bit masks (very
     common in `paal/qbe` bitsets and `paal/asm` encoders) upgrade directly to 64-bit C fast paths without churning.
   - Fixed NULL-receiver splicing under observed/Phi frames and `GuardNonNull` dominator undo (`17eb65f`).
4. **Wave 3A — Quiet non-clobbering `Release`, local `NO_FINALIZER` inference, pipeline reorder, `BoolToInt`, direct `big_ints` (`54f464c`).**
   - Added `Release(quiet=True)` lowering to `paal_close_sr_check_nofin` (skipping full finalizer/weakref-clobber
     side-effect assumptions when releasing proven live container-backed references across non-clobbering spans).
   - Added local-slot `NO_FINALIZER` type inference in `OptimizeRefcounts` to demote `Release -> Close` on locals proven
     to hold only finalizer-free types (`int`, `float`, `str`, `bytes`, `bool`, `None`, `tuple` of same).
   - Reordered `OptimizeRefcounts` **before** `EliminateGuards`, `ForwardLoads`, and `HoistInvariants` in
     `paal/hir/passes/pipelines.py`, letting load-forwarding and LICM see across demoted `Close` ops.
   - Added `BoolToInt` and direct `big_ints` storm promotion.
5. **Wave 3B — `VirtualRangeIter`, reversed `VirtualSeqIter`, `DictPop`, `SetIsDisjoint`, 64-bit const cmp & dead `BoxInt` DCE (`591d460`).**
   - Added `VirtualRangeIter` + `RangeIdx` in `paal/hir/passes/escape.py` and `paal/hir/lowering/loops.py`, eliminating
     `PyRangeObject` + `PyRangeIterObject` allocation across `for i in range(...)` loops (including step != 1).
   - Extended `VirtualSeqIter` to `reverse=True` (`for x in reversed(seq):` — pervasive in backward QBE passes like
     `rega`, `spill`, `live`, `isel`).
   - Added `DictPop` (`dict.pop(k[, default])`), `SetIsDisjoint` (`set.isdisjoint`), 64-bit `ConstInt` comparisons,
     non-compact int loop-phi handling, and dead `BoxInt`/`BoxFloat` + `Close` DCE.
6. **Wave 4A — Gated managed-dict overflow fallback, negative `floordiv`/`mod`, spliced `DICT_MERGE`/`DELETE_FAST`, polymorphic `FOR_ITER_STUB`, bool-phi threading (`b1a3871`, `80b9d3b`).**
   - Added 4 pure-C managed-dict fallback helpers in `paal/_rt/helpers.cc` (`paal_load_managed_dict`,
     `paal_managed_dict_lacks`, `paal_store_attr_values_named`, `paal_store_attr_values_keep_named`; keeping the 4-arg
     `paal_store_attr_values` signature intact for `paal/rote`) so objects with >21 attributes (whose inline shared-keys
     values array overflows to a managed `PyDictObject`, e.g. `docutils`, `sphinx`, `sqlalchemy`) stay on a fast C path
     instead of deopting.
   - Gated the managed-dict fallback (`80b9d3b`) on `paal_rt_type_keys_overflowed` (`usable == 0 && nentries >= 20` in
     `paal/_rt/plans.cc`) or `managed_dict_sites` storm promotion (`managed_dict: bool = False` on `LoadField` /
     `GuardUnshadowed`), keeping the 99.9% `valid == 1` fast path completely straight-line with zero cold call diamonds
     or caller-saved register clobbers.
   - Added branchless power-of-2 `IntBinary` `floordiv`/`mod` (`sar`/`and_`) and a cold negative-dividend correction
     branch (`q = (left + 1) / right - 1`), spliced `DICT_MERGE 1` (`VirtualEmptyDict`) and `DELETE_FAST`,
     `FOR_ITER_STUB` for polymorphic `step.kind is None`, `_thread_bool_phis` + dead `Phi`/`LoadLocal` DCE, and
     `hir_first` `frame_guards` storm `observed=True`.
7. **Wave 4B — `VirtualTupleIter`, straight-line compact `IntCompare` with `big_ints` promotion, per-slot local `NO_FINALIZER` inference (`1bd93ae`).**
   - Added `VirtualTupleIter` (`1 <= k <= 4`, forward and reversed) in `escape.py` / `loops.py` — unrolling small
     literal-tuple loops (`for r in (i.arg0, i.arg1):`, `for x in (a, b):`) into an SSA cascade with zero
     `PyTupleObject` / `PyTupleIterObject` allocation and cold `paal_make_tuple_steal` +
     `paal_make_seq_iter_steal`/`paal_make_rev_iter_steal` materialization on deopt/error.
   - Restored straight-line `UnboxInt + IntCompare` for `(int, int)` `COMPARE_OP`, recording `UnboxInt` in
     `int_binary_sites` for direct `big_ints` -> `IntCompareObj` promotion on storm. This eliminated 66–84 call-clobber
     diamonds per hot QBE pass and unlocked `st.ints` unboxed register reuse (driving `rega` from `0.74x -> 0.60x` on
     `amd64` and `0.77x -> 0.58x` on `arm64`).
   - Switched `OptimizeRefcounts` from whole-function `can_infer_locals = False` on `LOAD_FAST_AND_CLEAR` to per-slot
     `unsafe_locals` tracking so functions containing list comprehensions still infer `NO_FINALIZER` on all other slots.

---

## 1. Self-Acceleration Benchmark Results (quiet machine, HEAD `1bd93ae`)

Measured using a standalone harness driving `paal`'s real compiler code under `ceval` vs `hir` (`paal.install(engine='hir',
...)` compiling `paal.qbe`, `paal.asm`, `paal.mir`, and `paal.hir` offline on saved compiler workloads, with strict
byte-for-byte machine-code verification on QBE+ASM).

### 1a. Live QBE + ASM backend (43 real `.ssa.xz` jitcases, `--warmup 5 --repeats 3 --workers 8`)

| target & mode | `ceval` | **`hir` (`1bd93ae`)** | **ratio** | compiled (`hir`) | failed | measured deopts | byte mismatches |
|---|---:|---:|---:|---:|---:|---:|---:|
| `amd64` baseline (`82d45bf`, `--passes`) | 10.233 s | 7.570 s | 0.740x | 497 (486) | 0 | 135,249 | 0 |
| **`amd64` final (`1bd93ae`, pure)** | **10.051 s** | **7.056 s** | **0.702x (1.42x)** | **499 (485)** | **0** | **1,309 (-99.0%)** | **0** |
| `amd64` final (`1bd93ae`, `--passes`) | 10.151 s | 7.231 s | 0.712x (1.40x) | 500 (486) | 0 | 1,459 (-98.9%) | 0 |
| **`arm64` final (`1bd93ae`, pure)** | **11.040 s** | **8.212 s** | **0.744x (1.34x)** | **543 (517)** | **0** | **1,642** | **0** |
| `arm64` final (`1bd93ae`, `--passes`) | 11.269 s | 8.284 s | 0.735x (1.36x) | 544 (517) | 0 | 1,585 | 0 |

Measured deopts across the 3x43 = 129 timed jitcase compiles dropped from **135,249** (~1,048/jitcase, dominated by
`_mask`, `_LoadOpt._def`, `remember`, `load_opt`, `_assemble`, `alias`) down to **1,309** (~10/jitcase, mostly cold
1-per-function exits like `amd64_sysv_asmemitfn` and `AsmOut.finish`).

### 1b. Per-pass QBE + ASM breakdown (`--passes`, HEAD `1bd93ae`)

| QBE / ASM pass | `amd64` `ceval` | `amd64` `hir` | **`amd64` ratio** | `amd64` share | `arm64` `ceval` | `arm64` `hir` | **`arm64` ratio** |
|---|---:|---:|---:|---:|---:|---:|---:|
| `rega` | 2.142 s | 1.280 s | **0.60x** | 17.7% | 2.770 s | 1.615 s | **0.58x** |
| `other(build/abi/emit/asm)` | 1.608 s | 1.157 s | **0.72x** | 16.0% | 2.140 s | 1.311 s | **0.61x** |
| `fill_use` | 0.807 s | 0.745 s | 0.92x | 10.3% | 0.831 s | 0.854 s | 1.03x |
| `spill` | 0.923 s | 0.713 s | **0.77x** | 9.9% | 1.013 s | 0.876 s | 0.86x |
| `fill_live` | 0.602 s | 0.665 s | 1.10x | 9.2% | 0.630 s | 0.725 s | 1.15x |
| `ssa` | 0.514 s | 0.469 s | 0.91x | 6.5% | 0.535 s | 0.531 s | 0.99x |
| `gcm` | 0.716 s | 0.440 s | **0.61x** | 6.1% | 0.741 s | 0.648 s | 0.87x |
| `reuse_slots` | 0.533 s | 0.414 s | **0.78x** | 5.7% | 0.433 s | 0.348 s | **0.80x** |
| `gvn` | 0.489 s | 0.263 s | **0.54x** | 3.6% | 0.505 s | 0.276 s | **0.55x** |
| `isel` (`x64` / `a64`) | 0.565 s | 0.249 s | **0.44x** | 3.4% | 0.423 s | 0.237 s | **0.56x** |
| `fill_alias` | 0.199 s | 0.198 s | 1.00x | 2.7% | 0.209 s | 0.207 s | 0.99x |
| `remat` | 0.276 s | 0.167 s | **0.61x** | 2.3% | 0.283 s | 0.174 s | **0.62x** |
| `sink_cold_spills` | 0.218 s | 0.116 s | **0.53x** | 1.6% | 0.177 s | 0.111 s | **0.63x** |
| `fill_cfg` | 0.139 s | 0.096 s | **0.69x** | 1.3% | 0.140 s | 0.100 s | **0.71x** |
| `load_opt` | 0.184 s | 0.096 s | **0.52x** | 1.3% | 0.189 s | 0.096 s | **0.51x** |
| `fill_cost` | 0.101 s | 0.066 s | **0.65x** | 0.9% | 0.110 s | 0.076 s | **0.70x** |
| `coalesce` | 0.062 s | 0.060 s | 0.96x | 0.8% | 0.064 s | 0.061 s | 0.95x |
| `fill_dom` | 0.044 s | 0.020 s | **0.44x** | 0.3% | 0.046 s | 0.020 s | **0.44x** |

Notice how cleanly the remaining self-accel headroom concentrates in just 4 passes: `fill_live` (`1.10x`), `fill_use`
(`0.92x`), `ssa` (`0.91x`), and `spill` (`0.77x`), where `BSet` bitset operations and `fill_live` storm retirement
(`ret=5`) are the clear next targets.

### 1c. Full HIR -> MIR -> QBE -> ASM Compiler Self-Acceleration (30 compiler functions, `amd64`, `--warmup 3 --repeats 2`)

Driving the entire `paal` compiler stack (bytecode -> HIR lifting -> all HIR optimization passes -> MIR lowering ->
QBE -> ASM machine-code emission) across 30 real functions from `paal/qbe` and `paal/hir`:

- **`ceval`**: `28.685 s (1.000x)`
- **`hir` (`1bd93ae`)**: **`21.687 s (0.756x, 1.32x faster)`** — `compiled=1,323 (hir=1,279)`, `failed=0`.
  *(Note: raw output bytes differ between separate `ceval` and `hir` subprocesses purely because `Lowerer` embeds
  process-specific ASLR `id(const)` / C-helper addresses into the emitted machine code.)*

### 1d. Offline self-compile census (`x/selfcompile.py --arch both --jobs 16`)

- **6,416 / 6,423 functions compiled (99.9%)**, **0 errors**, wall `116.45 s`.
- 7 expected refusals: `5 LOAD_BUILD_CLASS`, `1 CALL_INTRINSIC_2`, `1 MATCH_CLASS`.

---

## 2. Quiet-machine `pyperformance` results (`c04ce2a` docs/94 -> `1bd93ae` docs/95)

Identical quiet-machine settings as docs/94 (`values=5`, `warmups=2`, `min-time=0.1s`, `threshold=2`,
`settle-timeout=60s`, `timeout=180s`, `PYTHONHASHSEED=0`, PGO+LTO CPython 3.14.10t). Ratios `< 1.00x` mean faster than
`ceval`.

### Headline summary

| metric | docs/94 `hir hookless` | **docs/95 `hir hookless`** | docs/94 `hir direct` | **docs/95 `hir direct`** |
|---|---:|---:|---:|---:|
| MANIFEST benchmarks ok | 98 / 99\* | **99 / 99** | 99 / 99 | **99 / 99** |
| geomean vs `ceval` (in-process, all ok) | 0.875x (117) | **0.860x (122)** | 0.853x (121) | **0.844x (122)** |
| geomean vs `ceval` (excl. `gc_traversal`/`create_gc_cycles`) | 0.837x (115) | **0.824x (120)** | 0.815x (119) | **0.807x (120)** |
| geomean vs `ceval` (excl. all 3 GC-heap-size benches)\*\* | 0.833x (114) | **0.819x (119)** | 0.810x (118) | **0.802x (119)** |
| geomean vs `ceval` (all, incl. cold startup `[cmd]`) | 0.915x (121) | **0.899x (126)** | 0.891x (125) | **0.882x (126)** |
| **docs/95 / docs/94 geomean** (common in-process) | 1.000x | **0.974x (-2.6%, 118)** | 1.000x | **0.984x (-1.6%, 122)** |
| in-process faster / slower than `ceval` | 71 / 46 | **79 / 43** | 85 / 36 | **82 / 40** |

*\*`sympy` (4 sub-benchmarks) timed out at 180s in docs/94 `hir hookless` and now passes cleanly (`sympy_expand 0.86x`,
`sympy_str 0.88x`, `sympy_integrate 0.98x`, `sympy_sum 1.01x`). `ceval` also passed `99/99` (including `dask`).*

*\*\*Excluding `gc_traversal`, `create_gc_cycles`, and `btree_gc_only`, which measure scanning `paal`'s live compiler
metadata in the Python GC heap rather than compiled code throughput.*

### Geometric mean by `pyperformance` tag

| tag | docs/94 `hir hookless` | **docs/95 `hir hookless`** | docs/94 `hir direct` | **docs/95 `hir direct`** |
|---|---:|---:|---:|---:|
| `tag:apps` | 1.180x (7) | **1.167x (7)** | 1.067x (7) | 1.086x (7) |
| `tag:asyncio` | 1.041x (21) | **1.035x (21)** | 1.020x (21) | **1.011x (21)** |
| `tag:math` | 0.693x (3) | 0.735x (3) | 0.687x (3) | 0.720x (3) |
| `tag:other` | 0.795x (54) | **0.773x (59)** | 0.779x (58) | **0.758x (59)** |
| `tag:regex` | 0.900x (4) | 0.911x (4) | 0.893x (4) | 0.958x (4) |
| `tag:serialize` | 0.892x (25) | 0.893x (25) | 0.879x (25) | 0.890x (25) |
| `tag:startup` | 3.823x (3) | 3.883x (3) | 3.831x (3) | **3.822x (3)** |
| `tag:template` | 1.005x (4) | **0.992x (4)** | 1.010x (4) | **0.962x (4)** |

### Standout improvements vs docs/94 (`pyperf_final.json` -> `pyperf_95.json`)

| benchmark | `ceval` | docs/94 `hookless` -> **docs/95** | B/A (`hookless`) | docs/94 `direct` -> **docs/95** | B/A (`direct`) | primary drivers |
|---|---:|---:|---:|---:|---:|---|
| `spectral_norm` | 138.86 ms | 0.19x -> **0.11x** | **0.59x (-41%)** | 0.16x -> **0.10x (10.2x)** | **0.61x (-39%)** | `VirtualRangeIter`, quiet `Release`, pipeline reorder |
| `sqlglot_v2_transpile` | 2.20 ms | 1.05x -> **0.58x** | **0.57x (-43%)** | 0.79x -> **0.75x** | 0.97x (-3%) | Compile dedup, `NO_FINALIZER`, managed-dict fallback |
| `sqlglot_v2_optimize` | 34.62 ms | 1.21x -> **0.94x** | **0.77x (-23%)** | 0.72x -> **0.66x** | **0.91x (-9%)** | Compile dedup, `DictPop`, `SetBinop`, `VirtualRangeIter` |
| `sqlalchemy_declarative` | 110.43 ms | 1.23x -> **0.98x** | **0.79x (-21%)** | 1.17x -> **0.94x** | **0.80x (-20%)** | Gated managed-dict fallback, compile dedup, `DICT_MERGE` |
| `sqlalchemy_imperative` | 17.92 ms | 0.92x -> **0.83x** | **0.94x (-6%)** | 0.89x -> **0.75x** | **0.88x (-12%)** | Gated managed-dict fallback, `DictPop`, `VirtualRangeIter` |
| `crypto_pyaes` | 93.03 ms | 0.58x -> **0.47x** | **0.81x (-19%)** | 0.58x -> **0.46x** | **0.80x (-20%)** | `VirtualRangeIter`, fast 64-bit `IntArithObj`/bitops, `ListRepeat` |
| `chaos` | 69.67 ms | 0.43x -> **0.36x** | **0.82x (-18%)** | 0.42x -> **0.35x** | **0.82x (-18%)** | `VirtualRangeIter`, `FloatNeg`, `NO_FINALIZER` + LICM |
| `xdsl_constant_fold` | 57.88 ms | 0.85x -> 0.97x | 1.13x | 0.97x -> **0.80x** | **0.83x (-17%)** | `VirtualTupleIter`, `VirtualRangeIter`, `NO_FINALIZER` |
| `scimark_sparse_mat_mult` | 7.16 ms | 0.56x -> **0.50x** | **0.89x (-11%)** | 0.57x -> **0.48x** | **0.84x (-16%)** | `VirtualRangeIter`, quiet `Release`, pipeline reorder |
| `scimark_monte_carlo` | 83.22 ms | 0.30x -> **0.25x** | **0.84x (-16%)** | 0.26x -> **0.25x** | 0.97x (-3%) | `VirtualRangeIter`, `NO_FINALIZER` |
| `many_optionals` | 11.36 ms | 1.17x -> **0.98x** | **0.85x (-15%)** | 0.99x -> **0.99x** | 1.01x | Gated managed-dict fallback, `DictPop`, `VirtualRangeIter` |
| `genshi_xml` | 58.83 ms | 1.18x -> 1.19x | 1.01x | 1.32x -> **1.13x** | **0.85x (-15%)** | `FOR_ITER_STUB` poly, `VirtualTupleIter`, compile dedup |
| `richards` | 55.09 ms | 0.33x -> **0.27x** | **0.86x (-14%)** | 0.27x -> **0.26x** | 0.99x (-1%) | `VirtualRangeIter`, pipeline reorder, bool-phi threading |
| `subparsers` | 905.40 us | 1.08x -> **0.93x** | **0.86x (-14%)** | 0.99x -> **0.92x** | **0.93x (-7%)** | Managed-dict fallback, `DictPop`, `VirtualRangeIter` |
| `scimark_fft` | 460.96 ms | 0.43x -> **0.37x** | **0.87x (-13%)** | 0.41x -> **0.38x** | **0.93x (-7%)** | `VirtualRangeIter`, `FloatNeg`, power-of-2 `floordiv` |
| `sphinx` | 513.60 ms | 1.22x -> **1.06x** | **0.87x (-13%)** | 1.08x -> 1.17x | 1.08x | Managed-dict fallback, compile dedup |
| `go` | 122.73 ms | 0.75x -> 0.77x | 1.03x | 0.73x -> **0.65x** | **0.89x (-11%)** | `VirtualRangeIter`, `SetAdd`/`SetDiscard`, `VirtualTupleIter` |
| `sympy` (4 benches) | — | TIMEOUT -> **0.86–1.01x** | **fixed** | 0.85–1.03x -> **0.82–0.94x** | **0.94–0.99x** | Atomic in-flight compile dedup (`82d45bf`), pure tuple keys |
| `docutils` | 2.546 s | 1.33x -> **1.28x** | **0.95x (-5%)** | 1.28x -> **1.26x** | **0.97x (-3%)** | Gated managed-dict fallback (`BigObj` >21 attrs) |
| `btree` | 1.753 s | 0.59x -> **0.59x** | 1.00x | 0.60x -> **0.57x** | **0.95x (-5%)** | `VirtualRangeIter`, `NO_FINALIZER`, bool-phi threading |

Fastest `hir direct` ratios across the full suite:
`spectral_norm=0.10x`, `scimark_sor=0.12x`, `scimark_lu=0.18x`, `logging_silent=0.22x`, `scimark_monte_carlo=0.25x`,
`richards=0.26x`, `richards_super=0.26x`, `chaos=0.35x`, `scimark_fft=0.38x`, `crypto_pyaes=0.46x`,
`scimark_sparse_mat_mult=0.48x`, `nbody=0.49x`, `raytrace=0.50x`.

---

## 3. Existing `real`, `glue`, and `glue2` workloads (`1bd93ae`, quiet machine)

| workload | `ceval` | **`hir direct`** | `hir no hook` | **`hir direct` / `ceval`** | `hir no hook` / `ceval` |
|---|---:|---:|---:|---:|---:|
| `http_ping` | 9,306,886 ns | **5,217,633 ns** | 5,733,806 ns | **0.56x (1.78x)** | 0.62x |
| `marshal` | 4,745,975 ns | **1,767,898 ns** | 1,796,349 ns | **0.37x (2.68x)** | 0.38x |
| `json_stream` | 6,226,085 ns | **3,215,156 ns** | 3,530,619 ns | **0.52x (1.94x)** | 0.57x |
| `sql_render` | 5,049,835 ns | **2,006,773 ns** | 2,057,795 ns | **0.40x (2.52x)** | 0.41x |

`x/hirbench.py glue` (`hir direct` / `hir no hook` vs `ceval`): `attr_sum 0.19x/0.19x`, `method_sum 0.16x/0.18x`,
`filter_map 0.27x/0.29x`, `slots_dot 0.14x/0.16x`, `bimorphic 0.13x/0.15x`, `dict_get 0.32x/0.32x`,
`call_chain 0.05x/0.06x`.

`x/hirbench.py glue2` (`hir direct` / `hir no hook` vs `ceval`): `make_objects 0.49x/0.51x`, `kw_calls 0.05x/0.06x`,
`fstrings 0.93x/0.89x`, `dict_items 0.81x/0.88x`, `type_checks 0.18x/0.18x`, `abc_checks 0.05x/0.05x`,
`gen_pipeline 0.79x/1.02x`, `await_chain 0.94x/1.04x`, `try_except 1.01x/1.03x`, `str_methods 0.58x/0.58x`,
`attr_update 0.95x/1.00x`.

---

## 4. Key technical lessons & pitfalls caught

- **Cold C-call diamonds on hot straight-line ops destroy QBE register allocation.**
  We hit this twice on `paal/qbe` self-acceleration and both times the fix was dramatic:
  1. Unconditionally attaching a cold `paal_load_managed_dict` / `paal_managed_dict_lacks` diamond to every `LoadField`
     and `GuardUnshadowed` regressed QBE `amd64` from `0.705x` to `0.813x` and bloated `rega._doblk` to `738 KB`,
     because a C call inside a re-joining diamond kills all caller-saved registers across every field load in the
     function. Gating it on `paal_rt_type_keys_overflowed` (`usable == 0 && nentries >= 20`) or `managed_dict_sites`
     storm promotion (`80b9d3b`) recovered `0.702x` immediately while keeping all `docutils`/`sphinx`/`sqlalchemy` wins.
  2. Routing every non-compact-proven `(int, int)` `COMPARE_OP` to `IntCompareObj` (with a cold C fallback diamond)
     injected 66–84 call-clobber diamonds per hot QBE pass and prevented `st.ints` unboxed register reuse. Restoring
     straight-line `UnboxInt + IntCompare` with `UnboxInt` tracked in `int_binary_sites` for direct `big_ints`
     promotion (`1bd93ae`) cut `rega` from `0.74x -> 0.60x` (`amd64`) and `0.77x -> 0.58x` (`arm64`).
- **List comprehensions (`LOAD_FAST_AND_CLEAR`) disabled whole-function `NO_FINALIZER` local inference.**
  `OptimizeRefcounts._demote_and_elide_immortal` previously set `can_infer_locals = False` whenever any
  `LOAD_FAST_AND_CLEAR` appeared in the function. Tracking per-slot `unsafe_locals` instead (`1bd93ae`) unlocked
  `Release -> Close` demotion across every QBE pass and `pyperformance` function containing list comprehensions.
- **Do not over-apply `Release(quiet=True)` to mutable-slot or `StoreListInt` overwrites.**
  Speculatively marking `SwapLocal` (`local_backed`) or `StoreListInt` (which means `list[int_index] = arbitrary_obj`,
  **not** `list[int]`!) as `quiet=True` caused correctness bugs and deopt storms whenever a loop replaced a container
  (`b.ins = new_ins`) or overwrote a heap object (`self._mask[0] = BSet(ntmp)`). Keeping `_mark_quiet_releases`
  strictly to proven live backing containers across non-clobbering spans eliminates all storms.
- **CPython 3.14 shared-keys overflow threshold (`paal_rt_type_keys_overflowed`).**
  CPython 3.14 caps inline shared keys at `log2_size = 5` (`USABLE_FRACTION(32) = 21`) before `SHARED_KEYS_MAX_SIZE =
  30`, so checking `usable == 0 && nentries >= 20` reliably detects classes whose instances overflow to managed dicts
  without false-positiving on normal small classes.

### Next high-ROI targets for docs/96
- **Self-acceleration remaining hot passes (`fill_live 1.10x`, `fill_use 0.92x`, `ssa 0.91x`, `spill 0.77x`):**
  investigate `fill_live` storm retirement (`ret=5`), `BSet` bitset fast paths, and lowering/regalloc of large hot
  QBE methods so QBE+ASM pushes into the `0.55x–0.60x` range before enabling live runtime self-acceleration.
- **`pyperformance` slow outliers:** `dask` (`1.84x` / `1.92x`, ~1M deopts and 2,900 compiles — mostly dynamic
  container/dict/tuple churn), `docutils` (`1.26x`, still compiling at measurement), `regex_v8` (`1.31x` direct — still
  compiling), `generators` / `async_tree_*` (`1.04x–1.15x`), and GC-heap-size footprint for `gc_traversal` /
  `create_gc_cycles`.

---

## 5. Verification summary (HEAD `1bd93ae`)

- `make build` & `make check` (C++20 `-Wall -Wextra -Werror`, `flake8`, `ruff`, `mypy` across 597 files): **0 issues**.
- Darwin cross-headers compile check (`g++ -std=c++20 -U__linux__ -Wall -Wextra -Werror -Wno-unused-parameter
  -fsyntax-only` across all 4 `paal/_rt/*.cc` files): **4/4 PASSED**.
- Standing invariants: `paal/_rt/` flat at 4 `.cc` files; `paal/rote` strictly independent of `paal/hir` (4-arg
  `paal_store_attr_values` preserved); full `qbe`/`asm` text parsing/rendering intact; `/tmp/paal-a64/tree` cleaned up.
- `pytest -q --hir-refs 8 -n 32 paal/hir/tests`: **556 passed, 0 failed** (480.22s).
- `pytest -q -n 32 paal/tests paal/cpy/tests paal/rote/tests paal/qbe/tests paal/asm/tests paal/mir/tests`: **2,301
  passed, 163 skipped, 0 failed** (244.98s).
- `pytest -q --hookless -n 32 paal/tests`: **469 passed, 24 skipped, 0 failed** (123.79s).
- `python -m paal.tools.soak --jobs 24`: **24/24 stdlib modules, 0 differing** (1 known `test_slots`, 2.0 min).
- `python -m paal.tools.soak --hookless --jobs 24`: **24/24 stdlib modules, 0 differing** (1 known `test_slots`, 1.9 min).
- `PYTHONPATH=. .venv/bin/python x/selfcompile.py --arch both --jobs 16`: **6,416/6,423 compiled (99.9%), 7 refused, 0
  errors** (116.45s).
- Real `qemu-aarch64` (`x/a64/build_rt.sh` + `x/a64/run.sh`): clean aarch64 `_rt` build, **264 passed, 0 failed**
  (2,205.31s) across `test_attributes`, `test_escape`, `test_passes`, `test_refcounts`, `test_builtins`, `test_loops`,
  `test_storms`, `test_fused`, `test_basics`, `paal/cpy/tests`, `paal/rote/tests`, `paal/mir/tests`.

---

## 6. Commits (`82d45bf..1bd93ae` + this doc)

- `82d45bf` `rt, hir: deduplicate in-flight tier-up compiles across worker threads`
- `8a637ef` `hir/mir: worker recursionlimit, LOAD_FAST_CHECK, big-int/unary/bool bitops & IntEnum ops`
- `4a96a43` `hir/rt: fast big-int arith/bit_length/bit_count, pure set ops, list*n, pure tuple keys & targeted reprofile`
- `777a559` `rt: make paal_set_binop_pure O(min(|a|, |b|)) with cached hashes`
- `17eb65f` `hir: fix NULL receiver splicing under observed/Phi frames and GuardNonNull dominator undo`
- `54f464c` `hir: quiet non-clobbering Release, local NO_FINALIZER inference, pipeline reorder, BoolToInt, direct big_ints`
- `591d460` `hir: VirtualRangeIter, reversed VirtualSeqIter, DictPop, SetIsDisjoint, 64-bit const cmp & dead BoxInt DCE`
- `b1a3871` `hir: managed-dict overflow fallback, negative floordiv/mod, spliced DICT_MERGE/DELETE_FAST, FOR_ITER_STUB poly, bool-phi threading`
- `80b9d3b` `hir: gate managed-dict fallback on type_keys_overflowed or managed_dict_sites storm promotion`
- `1bd93ae` `hir: VirtualTupleIter, straight-line compact IntCompare with big_ints promotion, per-slot local NO_FINALIZER inference`
