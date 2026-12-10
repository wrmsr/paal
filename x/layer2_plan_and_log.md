# Layer 2 Performance Plan & Log (Int Collections + Arena Cage)

**Started:** `2026-12-09T20:47Z`  
**Post-Layer-1 + `deopt_storms_2` Baseline:**
- 43-jitcase QBE+ASM (`amd64`, SHA `21eeda64834480f4`): `4.973–5.085 s min` (`ex_gc_min = 4.851 s`, `avg = 5.315 s`)
- Full HIR→QBE→ASM (40 targets): `1.228–1.313 s min` (`ex_gc_min = 1.228–1.252 s`)
- `hirbench real` (18 workloads): `0.462x` geomean (`2.16x` speedup vs CPython 3.15.2t PGO+LTO)
- Helper count invariant: `29 / 30` (must stay `<= 30`)
- Ongoing 8-vcore external workload: keep test/benchmark concurrency bounded (`<= 6` workers, `--jobs 3-4`)

---

## Roadmap

### Pillar 1 — Pure-Python Int Collections, General-Python HIR `array.array` Ops, & SSA Range Analysis
- [x] **P1-A — HIR `array.array` Acceleration:** inline `'I'` (`u32`) and `'B'` (`u8`) in `ArrayBuf`/`ArrayIntItem`/`StoreArrayInt`, unboxed `ArrayAppendInt` & `ArrayPopInt`, `VirtualSeqIter(array.array, unboxed_int=True)` (zero-alloc unboxed `for x in arr:`), `paal_fast_len` `array.array` support, Vault + `amd64`/`arm64` support
- [x] **P1-B — SSA Integer Range Analysis (`paal/hir/passes/ranges.py`):** forward dominator-tree `[lo, hi]` interval propagation from `ConstInt`, `ArrayIntItem`, `LoadMember`, `Length`, `RangeIdx`, `IntBitCount`/`IntBitLength`, bitmasks (`& mask`), and dominated `IntCompare` branches (incl. short-circuit `0 <= u <= MAX` & `assert 0 <= u <= MAX`); eliminates `_check_s59` (`IntBinary.checked = False`), folds provable compares, and elides element-range checks on `StoreArrayInt`/`ArrayAppendInt`/`StoreMember`; bonus general-Python fixes: `_number_fed` unboxed bitwise loop vars (`lifter.py`), `loop_backed_locals` for virtual `ForIter` + reaching-write reverse BFS (`refcounts.py`), and `PAAL_SEEN_ARRAY_INT`/`PAAL_SEEN_ARRAY_DBL` runtime typecode profiling (`runtime.py`/`operand_types.py`/`vault/profiles.py`)
- [x] **P1-C — `paal/utils/collections/` (Pure Python, Zero `__paal__`, Zero Builtin Fallback) + Zero-Mock JIT Verification Tests:** `BitIntSet`, `SparseBitIntSet`, `HashIntSet`, `IntIntMap`, `IntMap`, `IntList`; explicit `CompileReport` + `HirEngine.on_compile` hook + zero-mock JIT verification tests (`8/8` passing under `--hir-refs 8`, 0 steady-state deopts, `make check` 0 issues across 710 files)
- [x] **P1-D — Compiler Integration & Pillar 1 Benchmark Checkpoint:** microbenchmarked all 6 collections under HIR JIT vs builtins (`BitIntSet` `2.31x` faster than builtin `set` on bulk bitset algebra `141.1us` vs `326.4us`; `IntIntMap.get_int` `21ns` vs `15.6ns`; `HashIntSet.has` `17ns`), measured QBE `BSet` occupancy (`max ntmp = 43,315`, `median live = 9`), adopted `BitIntSet` in QBE `spill.sink_cold_spills` backward cold-spill dataflow (`1,633/1,633` QBE tests incl. `amd64`+`arm64` goldens pass, `make check` 0 issues); post-P1 checkpoint: QBE `ex_gc_min = 5.058s` (`HASHES: 21eeda64834480f4`), HIR→ASM `1.293s min` (`0` errors)

### Pillar 2 — Zero-Naughty-Write `mmap` VA Arena Cage & Explicit Typed `arena.alloc`
- [x] **P2-A — C++ `mmap` VA Arena Cage (`paal/_rt/arena.cc/.hh`) + `structs.cc` Integration + `@dc.arena(True)` API:** 512 MB 64 KB-aligned VA cage (`0` RSS idle), chunk-aligned `PaalArenaSlab` biased refcounting (`0` extra bytes/object, `0` CPython header writes), QSBR-gated slab recycling & `madvise` release, batched 1x `qsbr_advance_goal()` per `arena_close_impl()`, `kPerThreadReadyCap = 512` (32 MiB warm slabs per active thread + automatic `_rt.arena_reclaim()` on idle `paal-jit` workers -> `0` RSS idle), explicit `ParamSpec`-typed `arena.alloc(cls, *args, **kwargs)` (`METH_FASTCALL | METH_KEYWORDS`), `helpers == 29/30`
- [x] **P2-B — HIR Fast Bump Allocator + Constructor Splicing (`AllocInstance ... arena`) + `ll_close_sr_if_nofin` Cage Fast Path + Vault:** shared `@mir_fn ll_arena_alloc_fast(arena, cls, basicsize, tid) -> ptr` stub (2-block direct `call` per `AllocInstance ... arena`, covers all `@dc.arena(True)` structs up to 4096 B with zero MIR/I-cache bloat), spliced `cls.__init__`, `ll_close_sr_if_nofin` inline cage POD fast dealloc, Vault relocations + `TypeCheck.require_arena_basicsize` fail-closed validation; microbenchmarks: `Tmp` **4.45× faster** (`91.0 ns` vs `405.1 ns`), `ObjNode` alloc **2.03× faster** (`21.5 ns` vs `43.7 ns`), `Ins` **1.36× faster**, `Use` **1.32× faster**
- [x] **P2-C — Compiler Opt-In (`@dc.arena(True)` + Explicit `arena.alloc`) Across QBE, MIR, CPY, & HIR:** opted in all concrete `@no_gc` compiler IR nodes across QBE (19 classes), MIR (31 classes), CPY (20 `Macro` subclasses), and HIR (200 classes: 185 `Op` subclasses + `Phi`, `StackEntry`, `CalleeFrame`, `FrameState`, `Block`, 9 `Term`s, `Record`); wired explicit `arena.alloc(...)` across QBE, MIR/CPY builders/expander/passes, and 931 HIR lifting + pass allocation sites; fixed `AnalyzeIntRanges.run` recursive closure cycle (eliminating silent cyclic-GC pinning of HIR `Graph` slabs) and cross-thread GC `__del__` disposal (`dispose(close_arena=False)` letting `Arena.__dealloc__` seal safely)

### Final Verification & Soak
- [x] **V1 — Benchmarks:** QBE+ASM (`amd64` + `arm64`), Full HIR→QBE→ASM (40 targets), all 5 `hirbench` suites (`glue`, `glue2`, `game`, `numeric`, `real` 18 workloads), and `pyperformance` (99 manifest / 121 sub-benchmarks `--columns "hir direct"`)
- [x] **V2 — Correctness & Soak:** 31 CPython stdlib differential soak modules (`--direct-entries`: 24 default + 7 Pillar 1/2 targeted, incl. `test_array` 1,098×3 & `test_argparse` 1,963×3 after fixing `llpy` `io.open` capture), `test_clean.py` (all 3 modes), full Vault suite, full repo `pytest -q -n 6` (**4,265 passed, 0 failed**), `-W error::pytest.PytestUnraisableExceptionWarning` (116 passed, 0 warnings), `make check` (**0 issues across 712 files**), `helpers == 29/30`, `slabs_in_use == 0`

---

## Execution Log

### Wave P1-A, P1-B, P1-C (`2026-12-09T21:48Z`)
- **P1-A:** Extended `ArrayLayout` (`allocated_offset=48`, `ob_exports_offset=72`, `arrayiter_index_offset=32`, `arrayiter_ao_offset=40`), added FT-safe `ll_array_append_int`/`ll_array_pop_int`/`ll_array_viter_next_int` + `array.array` in `paal_fast_len`, 2-bit tagged `ArrayBuf` (`'i'/'q'/'l'/'I'/'B'`), `ArrayAppendInt`, `ArrayPopInt`, `VirtualSeqIter(array.array, unboxed_int=True)`.
- **P1-B:** Implemented `AnalyzeIntRanges` (`paal/hir/passes/ranges.py`) + `checked: bool` on `IntBinary`/`IntAbs`/`StoreMember` + `val_fits` on `StoreArrayInt`/`ArrayAppendInt`. Discovered & fixed 3 general-Python HIR bottlenecks:
  1. `_number_fed` (`lifter.py`) extended to all `_INT_ONLY_OPS` (unboxes bitwise loop variables `idx = (idx + 1) & mask`, `w &= w - 1`).
  2. `loop_backed_locals` (`refcounts.py`) extended to virtual/builtin `ForIter` loops and filtered non-reaching outside writes via reverse BFS (prevents a later cold `for i in ...` loop from blocking `RangeIdx` box elision & `ArrayBuf` hoisting in earlier loops).
  3. `PAAL_SEEN_ARRAY_INT=7` / `PAAL_SEEN_ARRAY_DBL=9` in `paal_profile_seen_operand` / `OperandTypes` / Vault profiles (eliminates blind `float` guessing & deopt storms on `return arr[i]`).
- **P1-C:** Added `CompileReport` + `HirEngine.on_compile` + `hir_session(on_compile=...)`; built pure-Python zero-`__paal__` `paal/utils/collections/` (`BitIntSet`, `SparseBitIntSet`, `HashIntSet`, `IntIntMap`, `IntMap`, `IntList`) + correctness/AST/zero-mock JIT tests (`8/8` pass under `--hir-refs 8`, `36/36` pass across `test_llpy` cross-arch + `test_modern` Vault + `test_clean` 3 modes, `make check` 0 issues across 710 files, `helpers == 29/30`).

### Wave P2-A, P2-B, P2-C (`2026-12-09T23:50Z`)
- **P2-A & P2-B:** Built the 512 MiB 64 KiB-aligned `mmap` VA Arena Cage (`paal/_rt/arena.{hh,cc}`) with zero writes into CPython's `PyObject` header (`ob_flags == 0`, `ob_gc_bits == 0`). Replaced inline bump expansion with a shared `@mir_fn ll_arena_alloc_fast` stub in `paal/llpy/lib/containers.py` (2 blocks per `AllocInstance ... arena`, zero I-cache/compile-time explosion when helpers splice into QBE passes). Tuned `kPerThreadReadyCap = 512` + batched 1x `qsbr_advance_goal()` per `arena_close_impl()` (95–96% slab reuse, 0 steady-state `madvise`), plus automatic `_rt.arena_reclaim()` on idle `paal-jit` workers (`paal/runtime.py`) so idle RSS returns to `0`.
- **P2-C:** Opted in `@dc.arena(True)` and explicit `arena.alloc(...)` across QBE (`Fn.arena`, `Context.arena`), MIR/CPY (`mir.Function.arena`, `FunctionBuilder`, `FrameFunctionBuilder`, `Expander`, `passes.py`, `compiling.py`, `vault/reloc.py`), and HIR (`Graph.arena`, `Lifting.arena`, `Lifter`, `Inliner`, `CallRules`, `AttributeRules`, `BuiltinRules`, `LeafRules`, `Recorder`, and all HIR passes).
- **Bugs caught & fixed during P2-C & V2:**
  1. **Recursive closure cycle in `AnalyzeIntRanges.run` (`paal/hir/passes/ranges.py`):** `def visit(...)` captured itself in its own `__closure__`, pinning every HIR `Graph` and its arena slabs until cyclic GC ran; replaced with an iterative stack walk (0 cycles, `test_lifetime.py` + `test_arena.py` green even with `gc.disable()`).
  2. **Cross-thread GC `__del__` on `Graph`/`mir.Function`/`qbe.Fn`:** calling `self.arena.close()` inside `__del__` raised `RuntimeError` when `gc.collect()` finalized a background-thread IR object on `MainThread`; changed `__del__` to `self.dispose(close_arena=False)` so cycles break cleanly and C++ `Arena.__dealloc__` seals slabs safely cross-thread (`116/116` pass under `-W error::pytest.PytestUnraisableExceptionWarning`).
  3. **`llpy` background `builtins.open` mock collision (`paal/llpy/compiler.py`):** `_read_fn_source` used `builtins.open`, which collided with `unittest.mock.patch('builtins.open')` in CPython's `test_argparse.test_open_args`; captured `_OPEN = io.open` at module import time.

### Wave V1 & V2 — Final Benchmark & Verification Results (`2026-12-10T01:55Z`)

#### 1. Self-Acceleration Benchmarks (`bench_nogc_qbe` & `bench_nogc_hir`)
| Benchmark | Metric | Result | Notes |
|---|---|---|---|
| QBE+ASM `amd64` (43 jitcases) | `min` / `ex_gc_min` / `gc` | **`5.170 s`** / **`5.007 s`** / `163.3 ms` | Exact SHA-256 `21eeda64834480f4`, `errors=0`, `96.2%` slab reuse |
| QBE+ASM `arm64` (43 jitcases) | `min` / `ex_gc_min` | **`6.451 s`** / **`6.110 s`** | Exact SHA-256 `729a3467aa677c37`, `errors=0` |
| Full HIR→QBE→ASM (40 targets) | `min` / `ex_gc_min` / `gc` | **`1.268 s`** / **`1.185 s`** / `0–83 ms` | Down from `1.228–1.313 s` baseline; `65,362` slabs reused (`95.3%`), `errors=0` |

#### 2. `hirbench` Suites (`hir direct` / `ceval`, `< 1.00x` = faster)
- **`glue`:** `0.01x`–`0.27x` (`call_chain 0.01x`, `bimorphic 0.09x`, `method_sum 0.17x`, `slots_dot 0.18x`, `filter_map 0.25x`, `attr_sum 0.26x`, `dict_get 0.27x`)
- **`glue2`:** `0.03x`–`0.96x` (`kw_calls 0.03x`, `abc_checks 0.04x`, `type_checks 0.11x`, `dict_items 0.14x`, `try_except 0.22x`, `fstrings 0.23x`, `attr_update 0.38x`, `make_objects 0.43x`, `str_methods 0.68x`, `gen_pipeline 0.75x`, `await_chain 0.96x`)
- **`game`:** `0.03x`–`0.57x` (`spectral_norm 0.03x`, `mandelbrot 0.04x`, `fannkuch 0.15x`, `nbody 0.17x`, `ray_nt 0.18x`, `ray_dc 0.21x`, `records 0.22x`, `binary_trees 0.29x`, `scheduler 0.44x`, `fasta 0.57x`)
- **`numeric`:** `0.01x`–`0.04x` (`method_loop 0.01x`, `int_loop/nested_loop/counter_loop 0.02x`, `float_loop/float_accum 0.03x`, `poly_chain 0.04x`)
- **`real` (all 18 workloads):** **`0.4839x` geomean** (**`-5.44%`** faster vs `final_real.json` `0.5118x`; 16/17 comparable workloads improved: `minitui 0.26x (-26.8%)`, `goyaml 0.32x`, `marshal 0.34x (-10.5%)`, `minitui_pdcmark 0.35x (-8.2%)`, `btreemap 0.35x`, `sql_render 0.38x (-7.0%)`, `reflect 0.41x (-8.7%)`, `dataclasses 0.45x`, `qr 0.48x`, `btreeseq 0.49x`, `json_stream 0.51x`, `cbor 0.56x`, `docwrap 0.57x`, `http_ping 0.59x`, `abnf 0.69x`, `jmespath 0.69x`, `jq 0.88x`, `http_sha1 0.89x`; 0 errors, 0 `still_compiling`)

#### 3. `pyperformance` (`--columns "hir direct"`, 97/99 manifest / 121 sub-benchmarks)
| Scope | `2026-12-05` / `ceval` | Layer 1 (`v2`) / `ceval` | **Layer 2 / `ceval`** | Notable Layer 2 vs `v2` wins |
|---|---|---|---|---|
| In-process (117 benches) | `0.6613x` | `0.6593x` | **`0.6567x`** | `sqlalchemy_declarative` **0.56×**, `sqlglot_v2_optimize` **0.58×**, `sphinx` **0.72×** |
| All (121 benches) | `0.7035x` | `0.7018x` | **`0.6991x`** | `dask` **0.93×**, `scimark_fft` **0.94×**, `bpe_tokeniser` **0.95×** |

#### 4. Exhaustive Correctness & Soak Matrix
- **CPython stdlib differential soak (`--direct-entries`, 3 rounds):** **31/31 modules, 0 unexpected diffs** (24 default modules + `test_array` 1,098×3, `test_int`, `test_float`, `test_math`, `test_bisect`, `test_heapq`, `test_weakref`; `test_argparse` 1,963×3 clean after `io.open` fix).
- **Full repository test suite (`pytest -q -n 6`):** **4,265 passed, 0 failed**, 167 skipped, 8 xfailed, 214 subtests passed (includes all Vault, `test_clean` 3 modes, `test_collections_jit`, `test_arena`, `test_lifetime`, `amd64`+`arm64` golden jitcases).
- **Unraisable warning regression check (`-W error::pytest.PytestUnraisableExceptionWarning`):** **116 passed, 0 warnings**.
- **Static checks (`make check`):** `flake8`, `ruff`, and `mypy` — **0 issues across 712 source files**.
- **Invariants:** `_rt` helper count **`29 / 30`** (`<= 30`), `paal/utils/collections/` **0 `__paal__` annotations**, `arena_cage_stats()['slabs_in_use'] == 0` after idle / `arena_reclaim()`.
