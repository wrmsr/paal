# 100 - PyPy-Inspired Numeric, String, and OOP Optimizations

## 1. Goal and Methodology

Following the Dec 1 `pyperformance` comparison baseline (`paal/docs/bench_20261201_pyperformance.json`), this work chunk
analyzed where PyPy (`pypy3.12-8.0.1`) outperformed PAAL's `hir direct` JIT across numerics, strings/bytes, and
Java-style sparse OOP glue code, and implemented heap-neutral, method-JIT counterparts in `paal/hir` and `paal/llpy`.

All PyPy inspection was strictly for conceptual understanding (no rote cloning); Graal/GraalPy was treated strictly as a
black box; and all optimizations preserve PAAL's standing constraints (heap-neutral live CPython 3.14t layouts, free-threading
safety, `<= 30` `_rt` helpers, `paal/rote` isolation, lazy `vault`/`viz`, first-class `arm64`/Darwin support).

### Key Takeaways from PyPy vs PAAL

1. **Loop-invariant buffer & metadata hoisting (`scimark_*`, `spectral_norm`, `fannkuch`, `nbody`):** PyPy unboxes
   `array.array` raw data pointers and lengths out of tight numeric loops and avoids per-iteration loop-counter boxing.
   PAAL previously re-validated `array.array` layout and boxed `range` indices (`BoxInt -> SwapLocal -> Release`) on
   every iteration, blocking loop LICM across spliced helpers.
2. **Bytes/string scalar fusion (`base32_*`, `base85_*`, `ascii85_*`, `pyflate`):** PyPy avoids allocating intermediate
   1-char `str` / 1-byte slice objects for `ord(s[i])` and `int.from_bytes(b[i:j], ...)`, and avoids `bytes_iterator`
   allocations in `for b in data:`.
3. **Cold-branch pruning & path-sensitive specialization (`logging_silent`, `deltablue`, `sqlglot_v2_*`):** Tracing JITs
   naturally compile only taken paths and fold dominated guards/branches; PAAL's method JIT previously lifted untaken
   cold arms eagerly, carrying their side effects and clobbering ops into loop bodies and blocking LICM.
4. **Dict lookup specialization & CSE (`logging_*`, `deepcopy_*`, `glue:dict_get`):** Inline probe-0 hash lookups
   without C-call overhead on exact `str`/`int`/`type` keys, plus intra-block/dominator dict CSE and loop hoisting.
5. **Subclass sequences, direct libm trig / `dtosi`, and quiet-release provenance (`deltablue`, `float`, `go`, `xdsl`):**
   Subclasses of `list`/`tuple` inheriting default dunders (`Plan(list)`, `NodeList(list)`, `SSAValues(tuple)`) missed
   `VirtualSeqIter` and unboxed `Length`/`Item`/`Truth`; `math.sin`/`math.cos` and `int(float)` paid full Python call +
   boxing overhead; and container-backed `Release`s / comprehension `LOAD_FAST_AND_CLEAR` locals broke non-clobbering
   loop proofs.

## 2. Implemented Changes (`3a71baf`..HEAD)

Six incremental, lint/type/test-gated commits landed directly on `master`:

### Wave 1 (`3a71baf`): `array.array` Buffers, `RangeIdx` Unboxing, and Spliced-Call Loop LICM
- Added `ArrayBuf` / `ArrayLen` HIR ops lifting single-threaded `array.array('d'|'i')` data pointers and lengths out of
  loops, feeding unboxed `ArrayDoubleItem` / `StoreArrayDouble` / `ArrayIntItem` / `StoreArrayInt`.
- Added `RangeIdx` unboxing and `_elide_range_idx_boxes` to eliminate per-iteration `BoxInt`/`SwapLocal`/`Close` on
  `for i in range(...)` loops.
- Added `_detach_loop_resumed_blocks` in `paal/hir/passes/hoisting.py` so cold `Resumed` blocks from spliced callees
  inside non-clobbering loops detach to `Leave`, unlocking full loop-invariant code motion across spliced calls.

### Wave 2 (`8a96cff`): String/Bytes/Bytearray Specialization and Scalar Field Forwarding
- Added `BytesSlice`, `ByteArrayExtend`, `BytesToInt`, `BytesSliceToInt`, `StrOrdItem`, and `GuardCFunction` HIR ops.
- Fused `ord(s[i]) -> StrOrdItem` (zero 1-char `str` allocation) and `int.from_bytes(b[i:j], endian) -> BytesSliceToInt`
  (zero slice `bytes` allocation).
- Extended `VirtualSeqIter` to `bytes` iterators and added compact-ASCII `llpy` helpers + scalar field forwarding in
  `ForwardLoads`.

### Wave 3 (`5cc139d`): Polymorphic Dispatch Threading, `IsTypeVersion` CSE, and Virtual Records
- Added polymorphic `IsSame` jump-threading and `IsTypeVersion` dominator CSE + branch-edge propagation.
- Extended `VirtualRecord` escape analysis to spliced record constructors and added mixed `int`/`float` number-Phi
  unboxing.
- Fixed a CPython 3.14t `ConstFloat` pinning lifetime bug discovered during testing.

### Wave 4 (`3995b3a`): `Branches` Probe, Cold-Branch Pruning, Dict CSE/Hoisting, and Inline Probe-0 Dicts
- Added the `Branches` profiling probe (`paal/hir/profiling/kinds/branches.py`, `paal_profile_branch` in
  `paal/llpy/runtime.py`, vault serialization in `paal/hir/vault/profiles.py`, `_PROBE_IDS['branches'] = 4`).
- Added cold-branch pruning in `lifter.py` and `inlining.py` (guarded against pruning top-level arms reaching loop
  headers, exception handlers, or landings, verified on `pickle.whichmodule`), plus `site_leaves` tracking in
  `compiling.py`.
- Extended `ForwardLoads` (`loads.py`) with `DictItem`/`DictGet`/`Contains(dict)` CSE and store-to-load forwarding,
  `FoldConstants` (`folding.py`) with dominator-tree edge-sensitive branch truthiness folding, and `HoistInvariants`
  (`hoisting.py`) with `Const`/`ReadGlobal`/`DictItem`/`DictGet`/`Contains(dict)` hoisting and quiet-phi detachment.
- Implemented free-threading-safe inline probe-0 dict fast paths in `paal/llpy/mappings.py` (`dict_probe0_str_inline`,
  `dict_probe0_gen_inline`, `dict_probe0_contains_*_inline`, 2-digit `PyLong` hash, inline `_Py_HashPointer`), wired
  into `paal/hir/lowering/builtins.py` under `e.inline_fast`.

### Wave 5 (`a3d57c2`): Sequence Subclasses, `FloatTrig`, Scalar CSE, and Refcount Provenance
- Specialized `list`/`tuple` subclasses inheriting default `__iter__`/`__len__`/`__getitem__`/`__bool__` under exact
  `GuardType(cls, version)` (`paal/hir/lifting/builtins.py`, `calls.py`), unlocking `VirtualSeqIter` and unboxed
  `Length`/`Item`/`Truth` for `Plan(list)`, `NodeList(list)`, and `SSAValues(tuple)`.
- Added `FloatTrig` HIR op lowering `math.sin`/`math.cos` directly to libm on finite IEEE-754 doubles (leaving on
  `+-inf`/`NaN`), non-clobbering and hoistable alongside `FloatSqrt`.
- Declined splicing `FOR_ITER` + `BINARY_SLICE` callees from non-loop callers (`inlining.py`) and allowed hoisted
  non-clobbering preheader ops in `_virtualize_list_slice_iters` (`escape.py`), preserving zero-copy
  `VirtualSeqIter slice` + loop scalar field caching on `bm_float:maximize`.
- Refined `OptimizeRefcounts` (`refcounts.py`): handled `DELETE_FAST`, `LOAD_FAST_AND_CLEAR`, and dead-exit
  `Raise`/`Return` stores in `NO_FINALIZER` local inference; tracked `val_in_local`, per-loop sequence-backed locals
  (ignoring cold `Resumed` blocks), and container-backed owner re-parenting in `kill_owner` for quiet `Release`s.
- Extended `ForwardLoads` dominator-tree CSE to pure scalar arithmetic, unary math, and comparisons (preserving
  non-commutativity of IEEE-754 `min`/`max` for `+0.0`/`-0.0`).

### Wave 5.5 & Vault/Harness Sync (`2842ea5` + harness update)
- Added `FloatToInt` HIR op and `Builder.dtosi()` lowering `int(float)` directly to `cvttsd2si` (amd64) / `fcvtzs`
  (arm64) for finite `|x| < 2**59` (leaving on bigints/`+-inf`/`NaN`), wired into folding, guards, scalar CSE, and loop
  hoisting.
- Synced `paal/hir/vault` relocation (`reloc.py`, `loader.py`, `rules.py`, `builtins.py`): modeled `GuardCFunction`
  `ml`/`cself` via `CTargetSlot`, whitelisted `FloatToInt`'s `0x43A0_0000_0000_0000` bound, and added
  `Emitter.relocating` so cross-process vault builds read cached `ob_hash` rather than baking `PYTHONHASHSEED`-dependent
  constant `str`/`type` hashes into inline probe-0 dict lookups.
- Updated `paal/tools/bench.py` settle loop to pass `timeout=wait_s` to `wait_jit_idle()` (avoiding premature 60s
  timeouts while compiles are still in flight) and exposed `--wait-s` on `x/hirbench.py`.

## 3. Quiet-Machine Benchmark Results

All measurements below were captured on a quiet Linux x86-64 host using CPython 3.14.10t (PGO + LTO). Ratios `< 1.00x`
indicate speedups over `ceval`.

### 3.1 `x/hirbench.py` (`real`, `glue`, `glue2`)

| Suite | Workload | `ceval` | `hir direct` | `hir direct / ceval` |
|---|---|---:|---:|---:|
| `real` | `http_ping` | 9.59 ms | 5.21 ms | **0.54x** |
| `real` | `marshal` | 4.77 ms | 1.67 ms | **0.35x** |
| `real` | `json_stream` | 6.13 ms | 2.96 ms | **0.48x** |
| `real` | `sql_render` | 5.05 ms | 2.01 ms | **0.40x** |
| `glue` | `attr_sum` | 6.56 us | 1.28 us | **0.20x** |
| `glue` | `method_sum` | 9.64 us | 1.41 us | **0.15x** |
| `glue` | `filter_map` | 9.34 us | 2.20 us | **0.24x** |
| `glue` | `slots_dot` | 16.62 us | 2.46 us | **0.15x** |
| `glue` | `bimorphic` | 12.37 us | 1.45 us | **0.12x** |
| `glue` | `dict_get` | 8.81 us | 2.18 us | **0.25x** |
| `glue` | `call_chain` | 19.26 us | 0.53 us | **0.03x** |
| `glue2` | `make_objects` | 26.57 us | 12.09 us | **0.45x** |
| `glue2` | `kw_calls` | 13.42 us | 0.30 us | **0.02x** |
| `glue2` | `fstrings` | 32.22 us | 7.81 us | **0.24x** |
| `glue2` | `dict_items` | 4.68 us | 0.87 us | **0.19x** |
| `glue2` | `type_checks` | 13.41 us | 1.79 us | **0.13x** |
| `glue2` | `abc_checks` | 144.59 us | 8.18 us | **0.06x** |
| `glue2` | `gen_pipeline` | 30.50 us | 22.42 us | **0.74x** |
| `glue2` | `await_chain` | 136.89 us | 72.99 us | **0.53x** |
| `glue2` | `try_except` | 24.77 us | 4.73 us | **0.19x** |
| `glue2` | `str_methods` | 23.04 us | 14.32 us | **0.62x** |
| `glue2` | `attr_update` | 6.23 us | 2.25 us | **0.36x** |

### 3.2 Full `pyperformance` vs Dec 1 Baseline (`bench_20261201_pyperformance.json`) and PyPy

98 of 99 manifest benchmarks completed (`sympy` omitted due to wall-clock cap; 116 common in-process sub-benchmarks):

- **All 116 common in-process benchmarks:** geomean `hir direct / ceval` improved from **`0.7208x` -> `0.6428x` (-10.82%)**.
- **Excluding `coverage` (115 benchmarks):** geomean improved from **`0.7136x` -> `0.6268x` (-12.17%)**.
- **Common with PyPy (110 benchmarks):** PAAL `hir direct` improved from **`0.7126x` -> `0.6313x`** (vs PyPy `0.3848x`).

| Category | Benchmark | Dec 1 `hir direct` | New `hir direct` | Delta | PyPy (`pypy3.12`) |
|---|---|---:|---:|---:|---:|
| Numeric | `scimark_sparse_mat_mult` | 0.438x | **0.013x** | **-97.1%** | 0.014x |
| Numeric | `scimark_sor` | 0.117x | **0.018x** | **-84.4%** | 0.004x |
| Numeric | `scimark_fft` | 0.266x | **0.065x** | **-75.4%** | 0.009x |
| Numeric | `scimark_monte_carlo` | 0.201x | **0.061x** | **-69.6%** | 0.025x |
| Numeric | `scimark_lu` | 0.172x | **0.059x** | **-65.7%** | 0.005x |
| Numeric | `float` | 0.519x | **0.423x** | **-18.5%** | 0.143x |
| Numeric | `fannkuch` | 0.168x | **0.166x** | -1.5% | 0.150x |
| Numeric | `nbody` | 0.232x | **0.230x** | -1.0% | 0.057x |
| Numeric | `spectral_norm` | 0.067x | **0.067x** | -0.5% | 0.022x |
| Strings/Bytes | `base32_large` | 0.752x | **0.444x** | **-40.9%** | 0.142x |
| Strings/Bytes | `base32_small` | 0.739x | **0.463x** | **-37.3%** | 0.124x |
| Strings/Bytes | `base85_large` | 0.688x | **0.443x** | **-35.6%** | 0.204x |
| Strings/Bytes | `base85_small` | 0.667x | **0.459x** | **-31.2%** | 0.114x |
| Strings/Bytes | `pyflate` | 0.648x | **0.545x** | **-16.0%** | 0.202x |
| Strings/Bytes | `ascii85_large` | 0.465x | **0.426x** | **-8.4%** | 0.202x |
| Strings/Bytes | `regex_compile` | 0.592x | **0.568x** | **-4.0%** | 0.174x |
| Strings/Bytes | `tomli_loads` | 0.517x | **0.518x** | +0.2% | 0.392x |
| OOP / Glue | `logging_silent` | 0.178x | **0.011x** | **-93.9%** | 0.010x |
| OOP / Glue | `deltablue` | 0.475x | **0.355x** | **-25.2%** | 0.070x |
| OOP / Glue | `sqlglot_v2_normalize` | 0.714x | **0.560x** | **-21.6%** | 0.247x |
| OOP / Glue | `many_optionals` | 0.807x | **0.686x** | **-15.0%** | 1.552x |
| OOP / Glue | `go` | 0.542x | **0.472x** | **-12.9%** | 0.259x |
| OOP / Glue | `sqlglot_v2_optimize` | 0.792x | **0.690x** | **-12.9%** | 2.334x |
| OOP / Glue | `sqlglot_v2_parse` | 0.751x | **0.658x** | **-12.4%** | 0.092x |
| OOP / Glue | `argparse_subparsers` | 0.875x | **0.786x** | **-10.1%** | 0.304x |
| OOP / Glue | `xdsl_constant_fold` | 0.737x | **0.678x** | **-8.0%** | 0.149x |
| OOP / Glue | `raytrace` | 0.381x | **0.355x** | **-6.8%** | 0.024x |
| OOP / Glue | `deepcopy_memo` | 0.793x | **0.757x** | **-4.5%** | 0.225x |
| OOP / Glue | `deepcopy_reduce` | 0.988x | **0.951x** | **-3.7%** | 0.461x |
| OOP / Glue | `deepcopy` | 0.897x | **0.877x** | **-2.2%** | 0.271x |
| OOP / Glue | `django_template` | 0.672x | **0.667x** | -0.8% | 0.146x |
| OOP / Glue | `xml_etree_process` | 0.719x | **0.699x** | **-2.7%** | n/a |

### 3.3 Known Outliers & Follow-Up Opportunities

1. **`coverage` (`2.28x -> 11.66x`):** `coverage` installs `sys.monitoring` instrumentation (`171` functions refused as
   `instrumented`), causing heavy interaction with `hir_first` branch profiling / instrumentation overhead. Gating
   `Branches` probe emission off when `observed=True` or `sys.monitoring` tools are active is a straightforward next fix.
2. **`http_ping` on ARM64 / M4:** On Linux x86-64 `http_ping` measured `5.21 ms` (`0.54x`, vs `5.09 ms` / `0.55x` in
   `docs/99`), while M4 showed `0.37x -> 0.40x`. Worth profiling `http_ping` with the fixed `--wait-s` settle loop to
   check whether Wave 4's inline probe-0 dict expansion or cold-branch pruning added I-cache pressure or late deopts on
   arm64.
3. **Remaining PyPy gap on strings/parsers (`tomli_loads`, `django_template`, `pickle_pure_python`):**
   `tomli_loads:skip_chars` still boxes 1-char `str` objects for `while src[pos] in chars:` when `chars` is a parameter
   `frozenset` rather than a compile-time `Const`; specializing `str[i] in frozenset_param` (or runtime-cached ASCII
   bitmask on `frozenset` parameters) and fusing `list.append`/`''.join` string builders are the highest-leverage next
   string optimizations.

## 4. Verification Summary

- **Static checks:** `make fix && make check` (`flake8`, `ruff`, `mypy`) exited 0 across all 647 source files.
- **Core & HIR pytest suites:** `paal/hir/tests/`, `paal/tests/`, `paal/mir/tests/` — **1,098 passed, 2 skipped, 0 failed**.
- **Vault & Viz suites:** `paal/hir/vault/tests/` + `paal/viz/tests/` — **36 passed, 0 failed**, including new
  cross-process vault round-trip test `test_waves1_to_5_ops_cached_cross_process` (`from_cache=True`, `0 deopts` across
  randomized `PYTHONHASHSEED`).
- **Low-level helpers & hookless mode:** `paal/llpy/tests/` (direct vs text bit-identical on both `amd64` and `arm64`) +
  `paal/hir/tests/test_hookless.py` — **25 passed, 0 failed**.
- **Reference-count stress:** New Wave 4 & Wave 5/5.5 tests verified under `--hir-refs 8`.
- **Differential soak:** `python -m paal.tools.soak --direct-entries` — **24/24 CPython stdlib modules, 0 differing**
  (1 known `test_descr.test_slots`).
- **Real `aarch64` QEMU verification (`x/a64`):** Cross-compiled `_rt.cpython-314t-aarch64-linux-gnu.so` and verified
  `test_wave5_seq_subclasses_trig_refcount_and_scalar_cse` and `test_waves1_to_5_ops_cached_cross_process` (including
  `Arm64Linker` relocation and `fcvtzs` / libm `sin`/`cos` / probe-0 dict) under QEMU — **2 passed, 0 failed**.
- **Standing invariants:** `_rt` helper count = **29** (`<= 30`), `paal/rote` has 0 imports of `paal/hir`, and
  `paal/hir/vault` + `paal/viz` remain lazily imported.
