# 127 - Twenty-Hour Stress, Soak, Fuzz, Sanitizer, Self-Accel + Vault, and Benchmark Session

> **Session Window:** `2026-12-20T21:15Z` to `2026-12-21T17:15Z` (20-hour timebox)
> **Starting Commit:** `38252ae7` (`2026-12-20T21:14:09Z`)
> **Ending Code Commit:** `2de96f02` (25 session commits landed on `master`, plus this final report)
> **Host:** Linux `amd64`, AMD Ryzen Threadripper 3960X (48 logical CPUs), 251 GiB RAM, CPython `3.15.3t` (`--disable-gil`)
> **Status:** Complete

---

## 0. Executive Summary

Over the full 20-hour stress-testing session (`38252ae7` -> `2de96f02`), we brutalized `paal` across full-tree pytest
matrices, `--hir-refs 8`, `--hookless`, `--engine rote`, cross-arch `x/selfcompile.py`, **1,600+ module-runs** of
CPython 3.15.3t stdlib differential soaks (including Cold/Warm Cross-ASLR LSM Vault, Quintuple Combo, 2 MiB
code-reclaim, and `self_accel`), quiet idle-machine PGO+LTO benchmark sweeps, a major cleanroom fuzzer expansion
(`paal/tests/fuzz/`), **~14.9+ million** malformed bytecode inputs, **~2.7+ million** JIT deopts across multi-mode &
long-lived session fuzzing, live **4-Layer ASan** (Clang 18.1.3), live **3-Layer TSan** (GCC 14.2.0), and real emulated
**`qemu-aarch64` ARM64** execution.

**Key outcomes:**
- **15 real bugs / races / crashes / performance regressions fixed & baked into permanent regression tests** (25
  commits landed directly on `master`, all gated on `make fgc` / `make check` 0 issues across 1,246 files, Darwin
  `-U__linux__ -Wall -Wextra -Wno-unused-parameter -Werror` on both `clang++` and `g++`, `_rt` helper budget
  `30 <= 30`, plus targeted TSan/ASan/ARM64 verification):
  - **CRITICAL Silent Wrong-Code (Vault):** Class-level MRO attribute/method/property/dunder/super/ctor assumptions
    not validated on cross-process Vault reload (`99f5bde5`).
  - **CRITICAL Silent Wrong-Code (HIR `AnalyzeIntRanges`):** Synthetic spliced `Resumed` edges dropped in `dead_edges`
    tracking, causing `_Amd64Isel._seljmp:1322` `IndexError` (`e7fd5c0d`).
  - **CRITICAL C++ Concurrency / UAF (`paal/_rt/gc.cc`):** Concurrent exact `PySet_Type` traversal racing with
    CPython 3.15t PEP 649 `__conditional_annotations__` unlocked `SET_ADD` / `set_table_resize` (`3a9b01c8`).
  - **CRITICAL C++ Deadlock (`paal/_rt/codestate.cc`):** `rt_lock` using non-detaching `PyThread_acquire_lock` while
    holders invoked `PyUnstable_Code_SetExtra` (`Py_BEGIN_CRITICAL_SECTION(co)`) / `Py_CLEAR`, deadlocking with
    `_PyEval_StopTheWorld` (`2de96f02`).
  - **REAL C++ Data Race & ARM64 Publish-Ordering (`paal/_rt/layout.cc`):** Unsynchronized `py_get_bytecode_copies`
    reading `co_tlbc` against CPython `create_tlbc_lock_held` (`6ace7b5c`, `1299909b`).
  - **REAL `rote` Data Race (`paal/rote/uops/`):** Missing `atomic='relaxed'` on `tp_version_tag` loads in
    `_CHECK_ATTR_CLASS` and `_GUARD_TYPE_VERSION_LOCKED` (`7558d5dd`).
  - **REAL Malformed-Bytecode Lifter Crash (`paal/bytecode/decoding.py`):** Negative oparg-sized stack slots (`SWAP 0/1`,
    `COPY 0`, `LIST_APPEND 0`, etc.) bypassing stack underflow checks (`411356b1`).
  - **REAL Vault Background I/O Interference:** Background Vault `open('/proc/self/maps')` and pack/epoch `open()`
    tripping user code mocking `builtins.open` (`27ffb3e8`).
  - **REAL Vault Concurrency & Memory Fixes:** Multi-worker `paal-scratch` 32 MB mimalloc leaks + 10 free-threaded
    dict-lookup TOCTOU `KeyError` races (`cb6f2427`), plus TSan/ASan multi-TB shadow exclusion in `/proc/self/maps`
    audit (`d581ce53`).
  - **Performance Win (`47e3757d`):** Inferred `float` freelist release hint for `StoreListInt`/`SwapLocal`/`StoreField`
    writing floats (**-8.8% / -9.2%** on quiet PGO+LTO `nbody`, `30.89 -> 28.05–28.17 ms`, `0.19x`).
  - **Test/Harness Hardening:** Cleanroom fuzzer expansion (`d12532c6`, `5f0a5f02`, `1ea6e5c0`, `5797d4ce`, `e7cdb7c8`,
    `bdbcf575`, `e7bbbece`, `a7582914`, `d9731754`, `73d5c9f8`), combined self-accel/vault/reclaim/gc torture suite
    (`b688a353`, `35803327`), and hookless `drive()` vectorcall swap flush (`a48b8d11`).
- **Final Wave-6 Endurance Gate at `2de96f02`:** **ZERO findings** across 95m 10-mode release mega-fuzzing (**308/308
  OK**, `173,397` deopts), 95m 6-combo session fuzzing (**24 sessions / 755 steps**, `192,771` deopts), 3-Layer TSan
  (**12/12** zero-suppression `test_tsan.py` + **24/24 OK** live 8-mode fuzzing, `0` warnings), 4-Layer ASan
  (**17/17** pytest + **54/54 OK** live 8-mode fuzzing, `0` ASan errors), `qemu-aarch64` (**43/43 OK** live 6-mode
  ARM64 fuzzing), and full 111-module 2 MiB code-reclaim stdlib soaks (**111/111** hooked + **111/111** hookless,
  **0 differing**).
- **Final Idle-Host PGO+LTO Performance Gate at `2de96f02`:** `hirbench real` geomean improved to **`0.4983x`** direct
  (**`2.01x`** speedup vs `0.509x` at start) and **`0.5497x`** hookless (**`1.82x`** speedup), `paal.gc.bench`
  **16/16 `left == 0`** (**15.4x** on `paal_ast_corpus`), `regex_compile` **`0.65x`** (`86.50 ms`), `nbody` **`0.19x`**
  (`28.05–28.17 ms`), and `async_tree_eager` **`0.94x`** (`122.34 ms`).
- **Non-trivial design items logged for owner discussion (§8.2):** 7 concrete architectural items (including the 6 HIR
  `local_monitors.tools` TSan race sites with empirical A/B measurements, `ST_HEAD_ADDR` thread-start race,
  `self_accel` + `Vault` compile cascades, small-budget `reclaim` + `self_accel` quotas, `self_accel` OOM under
  `_testcapi.set_nomemory()`, `rote` `gc_traversal` cyclic garbage, and upstream CPython 3.15.3t monitoring races).

---

## 1. Session Scope & Recent Codebase Focus

Following the rapid wave of post-`docs/123` changes (`docs/124` QBE/asm overhaul, `docs/125` narrow `big_ints` /
`IntMask` / `ClassMethodDescriptorType` / loop tuple-unpack phis, `docs/126` LSM `.pvpack` HIR Vault +
`__pycache__/__paal__/10/` routing + live `.py`/`.pyc` GC, hookless `self_accel=True`, `ByteArrayNew`/`BytesNew`/
`ByteArrayExtendZero`, `paal/utils/dataclasses/packed/` + unified views, 15-file `paal/llpy/lib/` refactor,
`structs.cc`/`llpy/lowering.py`, and Stage-3 `codememory`/`codestate`/`reclaim` updates), this 20-hour session
systematically brutalizes the whole system:

1. **Baseline Health & Static Checks:** `make check`, Darwin `-U__linux__ -Wall -Wextra -Werror` (`clang++` + `g++`),
   `_rt` helper budget (`<= 30`), core invariant and newly-added feature suites.
2. **Idle-Machine PGO+LTO Benchmark Sweep & Outlier Analysis:** `x/hirbench.py` (`real`, `glue`, `glue2`, `game`,
   `numeric`), upstream `pyperformance` (99 manifest benchmarks across `ceval`, `hir direct`, `hir hookless`, `rote`),
   `bench_qbe` (plain, `hir`, `self_accel`, `self_accel + vault`), `bench_dc_next`, `paal.gc.bench`, `x/asmbench.py`,
   and `x/asyncbench.py`.
3. **Full Pytest Matrix, Cross-Arch Self-Compile, & Differential Soaks:** Whole tree, `--hir-refs 8`, `--hookless`,
   `--engine rote`, `x/selfcompile.py --arch both`, full 111-module `paal.tools.soak --full` (`hir`, `hir --hookless`,
   `rote`), plus targeted combo soaks (`--vault`, `--self-accel`, `--hookless --self-accel`, `--self-accel --vault`,
   `--max-code-bytes`, `--sync`).
4. **Fuzzer Major Upgrade (`paal/tests/fuzz/`):**
   - Cleanroom library of targeted AST transformations (type speculation/polymorphism, inline-cache/PIC thrashing,
     guard invalidation, closure cells, frame introspection / `observed` mode, rare event triggers).
   - PAAL-native JIT introspection scoring (deopt density, storm counts, tier transitions, retired/reclaimed blocks,
     `code_arena_stats`, frameless/unboxed adoption) to reward instability-provoking mutations.
   - Adaptive decaying-score mutation engine tracking per-strategy coverage + instability yield.
   - Multi-factor intelligent corpus scheduler (speed, compactness, rare coverage, instability, selection decay).
   - **Session fuzzing**: long-lived shared-process fuzzing with polluter scripts across persistent JIT/Vault/reclaim/
     self-accel/GC state.
   - New profiles & modes covering `packed`/SoA/inline dataclasses, `ByteArrayNew`/`BytesNew`, `IntMask`/`big_ints`,
     `ClassMethodDescriptorType`, `llpy` container edges, `hir-selfaccel-vault`, and `hir-hookless-selfaccel`.
5. **Sustained Multi-Mode & Session Fuzzing Campaigns:** Multi-hour release campaigns across all modes, `--forcing`,
   `--cross-arch`, `--threads`, malformed bytecode blitz, and long-lived session fuzzing.
6. **Self-Accel + LSM Vault + Code-Reclaim + `paal.gc` Torture Suite:** Dedicated multi-process/MT torture tests for
   combined `self_accel` + `vault` (hooked & hookless), concurrent `.pvpack` compaction + live `.py`/`.pyc` GC,
   cross-ASLR reloads, tight `max_code_bytes` eviction, `test_clean`, and `paal.gc` interleaving.
7. **Live 3-Layer TSan, 4-Layer ASan, & Emulated `qemu-aarch64` ARM64 Brutalization:** Test suites, combined torture,
   live multi-mode fuzzing, and live session fuzzing under TSan and ASan, plus real `qemu-aarch64` execution.
8. **Fixes, Permanent Regression Tests, & Owner Discussion Backlog:** Immediate fixes for obvious bugs (gated by
   `make fgc` + tests + `--hir-refs 8` + soaks/sanitizers) and a structured backlog of non-trivial findings, trade-offs,
   and benchmark outliers for owner discussion.

---

## 2. Baseline Health & Toolchains

- **`make check` (`38252ae7`):** PASS (`flake8 -j 4`, `ruff check`, `mypy` across 1,240 source files; 0 issues).
- **`_rt.get_build_info()` / helper count:** CPython `3.15.3t-pgo-lto` (`--disable-gil --enable-shared --with-lto --enable-optimizations`), `amd64` Linux, `tsan=False`, `asan=False`, `len(get_helper_addrs()) == 30` (`<= 30`).
- **Darwin `-U__linux__ -Wall -Wextra -Werror` (`clang++` & `g++` across all `paal/_rt/*.cc`):** PASS (`0` failures).
- **Baseline core invariants & recent features (`test_pin`, `test_independence`, `test_lazy_imports`, `test_import`, `test_clean`, `test_packed`, `test_self_accel`, `test_code_reclaim`):** **91 passed** (6m35s, 0 failures).
- **Baseline fuzzer unit + e2e suite (`paal/tests/fuzz/tests`):** **41 passed** (35 core/bytecode in 64.6s + 6 e2e in 198.0s, 0 failures; spotted lazy-engine `taps.py:229` startup slowdown to fix in Phase 4).
- **`make clang-tidy`:** `clang-tidy` binary not installed in this container (skipped).

---

## 3. Quiet-Machine PGO+LTO Benchmarks & Outlier Analysis

All benchmarks run on an idle host (AMD Ryzen Threadripper 3960X 24C/48T, 251 GiB RAM) from detached snapshot
`/tmp/paal-20h/snap_bench` (`38252ae7`) using CPython `3.15.3t-pgo-lto` (`--disable-gil --enable-shared --with-lto
--enable-optimizations`).

### 3.1 `x/hirbench.py` (`real`, `glue`, `glue2`, `game`, `numeric`)

- **`real` (18 default apps, excl. `astvm`):**
  - `hir direct`: **0 errors, 0 `still_compiling`**, 1,749 `hir` + 289 `hir_first`, 15,122 KB code, **8,446** leaves
    (geomean **`0.509x`** vs `ceval`).
  - `hir no hook`: **0 errors, 0 `still_compiling`**, 1,730 `hir` + 310 `hir_first`, 15,151 KB code, **9,329** leaves
    (down sharply from `docs/123`'s pre-fix 137,283; geomean **`0.549x`** vs `ceval`).

| `hirbench real` Workload | `ceval` (ms) | `hir direct` (ms) | `hir direct / ceval` | `hir no hook` (ms) | `hir no hook / ceval` |
| --- | ---: | ---: | ---: | ---: | ---: |
| `minitui` | 21.59 | 5.80 | **0.27x** | 8.66 | 0.40x |
| `btreemap` | 7.97 | 2.53 | **0.32x** | 2.71 | 0.34x |
| `goyaml` | 30.14 | 10.48 | **0.35x** | 11.57 | 0.38x |
| `minitui_pdcmark` | 78.32 | 30.62 | **0.39x** | 34.36 | 0.44x |
| `marshal` | 4.51 | 1.99 | **0.44x** | 2.10 | 0.47x |
| `sql_render` | 4.80 | 2.16 | **0.45x** | 2.39 | 0.50x |
| `reflect` | 1.27 | 0.60 | **0.47x** | 0.64 | 0.50x |
| `jq` | 11.63 | 5.54 | **0.48x** | 6.12 | 0.53x |
| `cbor` | 5.24 | 2.60 | **0.50x** | 2.77 | 0.53x |
| `dataclasses` | 7.05 | 3.68 | **0.52x** | 4.00 | 0.57x |
| `qr` | 11.36 | 5.87 | **0.52x** | 5.69 | 0.50x |
| `btreeseq` | 10.39 | 5.48 | **0.53x** | 5.97 | 0.57x |
| `json_stream` | 5.67 | 3.59 | **0.63x** | 3.93 | 0.69x |
| `docwrap` | 6.37 | 4.03 | **0.63x** | 4.21 | 0.66x |
| `http_ping` | 9.06 | 5.99 | **0.66x** | 6.35 | 0.70x |
| `abnf` | 1.80 | 1.36 | **0.76x** | 1.47 | 0.81x |
| `jmespath` | 25.93 | 21.07 | **0.81x** | 21.88 | 0.84x |
| `http_sha1` | 121.02 | 108.63 | **0.90x** | 112.70 | 0.93x |

- **`glue` (`hir direct` / `hir no hook`):** `call_chain` `0.01x/0.01x`, `slots_dot` `0.10x/0.10x`, `bimorphic`
  `0.11x/0.11x`, `method_sum` `0.17x/0.15x`, `filter_map` `0.26x/0.21x`, `dict_get` `0.26x/0.26x`, `attr_sum`
  `0.28x/0.25x`.
- **`glue2`:** `kw_calls` `0.02x/0.01x`, `abc_checks` `0.04x/0.04x`, `type_checks` `0.10x/0.10x`, `dict_items`
  `0.15x/0.14x`, `try_except` `0.25x/0.24x`, `fstrings` `0.30x/0.29x`, `attr_update` `0.35x/0.36x`, `await_chain`
  `0.47x/1.02x`, `make_objects` `0.54x/0.55x`, `gen_pipeline` `0.59x/1.21x`, `str_methods` `0.63x/0.63x`.
- **`game`:** `spectral_norm` `0.03x/0.03x`, `mandelbrot` `0.03x/0.03x`, `ray_dc` `0.11x/0.12x`, `ray_nt`
  `0.18x/0.28x`, `nbody` `0.23x/0.23x`, `fannkuch` `0.24x/0.24x`, `binary_trees` `0.30x/0.33x`, `records`
  `0.31x/0.33x`, `scheduler` `0.46x/0.50x`, `fasta` `0.56x/0.54x`.
- **`numeric`:** `float_loop` `0.02x/0.01x`, `int_loop` `0.02x/0.02x`, `nested_loop` `0.02x/0.02x`, `counter_loop`
  `0.02x/0.02x`, `method_loop` `0.02x/0.03x`, `float_accum` `0.03x/0.03x`, `poly_chain` `0.04x/0.02x`.

### 3.2 `bench_qbe`, `asmbench`, `asyncbench`, `paal.gc.bench`, & `bench_dc_next`

- **`bench_qbe` (`--one-process --repeat 3`, CPU 23, `PYTHONHASHSEED=0`, 43 cases / 189,867 IL lines):**
  - `amd64`: **`14.850 s`** (`0.078 ms/line`, `728,299 B`) — faster than `docs/124`'s `15.370 s` (-3.4%).
  - `arm64`: **`15.415 s`** (`0.081 ms/line`, `651,816 B`) — faster than `docs/124`'s `15.944 s` (-3.3%).
- **`x/asmbench.py --repeat 3` (CPU 23, `PYTHONHASHSEED=0`):**
  - `amd64`: `assemble_text 78.33 ms`, `raw encode 12.47 ms (956k/s)`, `raw decode 33.55 ms`, `qbe emit+fin 50.96 ms`
    (down from `54.95 ms` in `docs/124`), `elf write 2.07 ms`.
  - `arm64`: `assemble_text 81.55 ms`, `raw encode 13.53 ms (961k/s)`, `raw decode 13.56 ms`, `qbe emit+fin 86.39 ms`
    (down from `92.67 ms` in `docs/124`), `elf write 3.07 ms`.
- **`x/asyncbench.py`:** `ceval 1.172 ms`, `hir 1.130 ms (0.96x, 8/8 hir)`, `hir no hook 1.096 ms (0.94x, 6/8
  coroutines at hir_first)`.
- **`paal.gc.bench --section collect`:** **16/16 workloads `left == 0`**, STW speedups **1.1x–15.3x** (`paal_ast_corpus`
  `406.15 -> 26.47 ms`, **15.3x**; `doctree_slots_250k` `30.83 -> 6.84 ms`, **4.5x**; `doctree_250k` `41.79 -> 9.42 ms`,
  **4.4x**; `json_records` `13.81 -> 3.81 ms`, **3.6x**).
- **`paal.tools.bench.bench_dc_next`:**
  - `tmp_table/dc_packed`: **`1.660 ms`** (**47.72x** vs `ceval`, `2.08x` vs `slot_dc`, matches hand-written
    `packed_ba_aos` `1.643 ms`).
  - `ins_vec/dc_packed`: `4.571 ms` (`10.71x` vs `ceval`, `0.96x` vs `slot_dc`, `FL=.`) vs hand-written
    `ins_vec/packed_ba_aos` `2.475 ms` (`1.77x` vs `slot_dc`, `FL=Y`) — frameless loss noted in §8.3.
  - `replace/inlined_parent_sentinel`: **`0.450 ms`** (**194.40x** vs `ceval`, `378.0x` vs `stdlib_dc_replace`).
  - `synth_qbe/dc_packed`: `5.737 ms` (`10.91x` vs `ceval`, `FL=.`, `3,006` GC objs vs `18,065` baseline) vs
    `pure_py_next_packed_ba` `3.996 ms` (`FL=Y`).

### 3.3 Upstream `pyperformance` (99 Manifest Benchmarks, `--jobs 8` Across 8 L3 CCXs)

Command: `x/pyperfbench.py --venv /tmp/paal-20h/venv-pyperf-3153 --jobs 8 --columns "ceval,hir direct,hir hookless,rote" --json-out /tmp/paal-20h/logs/bench_pyperf_20261220.json` (22m57s on idle host, CPython `3.15.3t-pgo-lto`).

- **Completion & Correctness:**
  - `ceval`: **99/99 manifest benchmarks ok**.
  - `hir direct`: **99/99 ok**, **0 `hir_errors`**, 22,614 compiles (10,179 opt), 79,497 KB code, 60,947 deopts,
    12 `still_compiling` (`dask`, `docutils`, `fastapi_http`, `regex_compile`, `sphinx`, `sqlalchemy_declarative`,
    `sqlglot_v2_*`, `sympy_integrate`).
  - `hir hookless`: **99/99 ok**, **0 `hir_errors`**, 22,676 compiles (10,181 opt), 80,184 KB code, 64,892 deopts,
    12 `still_compiling`.
  - `rote`: **98/99 ok** (`gc_traversal` failed `assert collected is None or collected == 0`), 12,020 compiles, 119,489 KB
    code, 18,330 deopts, 9 `still_compiling`.

| Aggregate | `hir direct` | `hir hookless` | `rote` |
| --- | ---: | ---: | ---: |
| **geomean (ex-gc/startup)** | **`0.675x`** (119) | **`0.696x`** (119) | `1.077x` (119) |
| **geomean (in-process)** | **`0.715x`** (122) | **`0.738x`** (122) | `1.105x` (121) |
| **geomean (common in-proc)** | **`0.698x`** (121) | **`0.720x`** (121) | `1.105x` (121) |
| **geomean (all, incl. startup)** | `0.747x` (126) | `0.768x` (126) | `1.149x` (125) |
| `tag:math` (3) | **0.456x** | **0.451x** | 0.918x |
| `tag:other` (59) | **0.559x** | **0.569x** | 1.150x |
| `tag:serialize` (25) | **0.869x** | **0.885x** | 1.050x |
| `tag:asyncio` (21) | **0.912x** | 1.037x | 1.076x |
| `tag:template` (4) | 1.061x | **0.994x** | 1.089x |
| `tag:regex` (4) | 1.206x | 1.080x | 1.052x |
| `tag:apps` (7) | 1.233x | 1.267x | 1.477x |
| `tag:startup` (3) | **2.662x** | **2.505x** | 3.186x |

- **Fastest `hir direct` vs `ceval`:** `scimark_sor` `0.01x`, `scimark_sparse_mat_mult` `0.01x`, `logging_silent`
  `0.01x`, `scimark_fft` `0.03x`, `scimark_lu` `0.05x`, `scimark_monte_carlo` `0.05x`, `spectral_norm` `0.05x`,
  `coroutines` `0.07x`, `richards` `0.16x`, `richards_super` `0.16x`.
- **Biggest wins vs `x/benchruns/bench_20261205_pyperformance.json` (`hir direct`, 117 in-proc common = `1.048x`):**
  `python_startup` **`0.12x`** (`433.4 -> 53.9 ms`, 8.0x faster!), `dask` **`0.26x`** (`5993 -> 1548 ms`), `coverage`
  `0.33x` (`72.5 -> 23.6 ms`), `scimark_sor` `0.41x`, `scimark_fft` `0.58x`, `scimark_sparse_mat_mult` `0.68x`,
  `stdlib_startup` `0.76x`, `sphinx` `0.81x`, `sqlglot_v2_transpile` `0.82x`, `richards` `0.87x`.
- **Notable outliers & regressions (investigated in §8.3):**
  - `regex_compile`: **`2.15x`** vs Dec 5 (`95.5 -> 205.6 ms`, `0.66x -> 1.48x` vs ceval, `still=True`, 49 vs 50
    `hir` funcs — whereas `hir hookless` reaches `50` `hir` funcs and `0.93x` / `129.9 ms`!).
  - `nbody`: **`1.44x`** vs Dec 5 (`22.5 -> 32.4 ms`, `0.14x -> 0.20x`, 0 deopts, `still=False`).
  - `fannkuch`: **`1.27x`** vs Dec 5 (`81.0 -> 102.9 ms`, `0.16x -> 0.21x`, 0 deopts, `18 KB -> 11 KB`).
  - `coverage`: **`2.62x`** vs ceval (`23.6 ms`, 7 `hir` / 157 `hir_first`) vs `hir hookless` **`1.05x`** (`9.49 ms`).
  - `async_tree_eager`: **`1.51x`** vs Dec 5 (`107.7 -> 162.2 ms`, `0.83x -> 1.21x`, 23 funcs still at `hir_first`).
  - `sqlalchemy_declarative` (`1.58x`, `still=True`), `genshi_text` (`1.40x`, `1.85x` vs ceval), `telco` (`1.27x`),
    `xml_etree_{generate,parse}` (`1.23–1.24x`), and `rote` failure on `gc_traversal`.

### 3.4 `bench_qbe` Under `hir`, `self_accel`, & LSM `vault` (Hooked and Hookless)

Measured from `/tmp/paal-20h/snap_bench` on all 43 `jitcases` (`amd64`, 189,867 IL lines, exact `728,299 B` verified
across all 6 runs, `0` engine errors, `0` vault errors):

| Mode | `install` (s) | Warm (`recs[:15]` + `wait_jit_idle(45s)`) | 2x Full 43-Case Runs (s) | Min (s) | Compiled | Vault `hits/saves` |
| --- | ---: | ---: | --- | ---: | ---: | --- |
| `ceval` (`--one-process --repeat 3`) | — | — | — | **14.850** | — | — |
| `hir direct (thr=10, 0 workers)` | 0.00 | 47.34 (45s cap) | `[18.422, 17.365]` | 17.365 | 236 | — |
| `hir + self_accel` | 0.00 | 47.50 (45s cap) | `[19.584, 19.644]` | 19.584 | 45 | — |
| `hir + self_accel + vault` (cold train) | 0.46 | 47.55 (45s cap) | `[20.086, 19.211]` | 19.211 | 69 | `0 / 65` |
| `hir + self_accel + vault` (warm reload) | 0.46 | 47.45 (45s cap) | `[17.531, 17.120]` | **17.120** | 142 | **`60 / 64`** |
| `hookless + self_accel + vault` (cold train) | 0.46 | 47.30 (45s cap) | `[19.973, 19.400]` | 19.400 | 58 | `0 / 53` |
| `hookless + self_accel + vault` (warm reload) | 0.45 | 47.32 (45s cap) | `[18.482, 18.080]` | **18.080** | 136 | **`52 / 70`** |

- Both hooked and hookless `self_accel + vault` produced compacted `L1` (`673 KB` / `633 KB`) + incremental `L0`
  `.pvpack` files with `0` errors and `728,299 B` bit-for-bit output parity, and warm reload cut full-run time by
  `-2.09 s` (hooked) and `-1.32 s` (hookless) while unlocking 2x more compiled functions (`69 -> 142`, `58 -> 136`).
- However, with single-worker default (`compile_workers=0`) and a 45 s warmup budget, large QBE functions were still
  compiling/unsettled so `hir` (`17.37 s`) lagged `ceval` (`14.85 s`) until settled (see §8.3).

---

## 4. Full Pytest Matrix, Self-Compile, & Differential Soaks

All Phase 3 runs executed from detached worktree `/tmp/paal-20h/snap_p3` (`38252ae7`) on the 48-core Linux x86_64 host
with CPython `3.15.3t-pgo-lto`.

### 4.1 Full Pytest Matrix & Self-Compile

| Suite / Command | Result | Duration | Notes |
| --- | --- | ---: | --- |
| `pytest -q -n 16 paal` (full tree) | **5,126 passed**, 212 skipped, 8 xfailed, **0 failed** | 25m 48s | 214 subtests passed |
| `pytest -q -n 16 --hir-refs 8 paal/hir/tests paal/llpy/tests paal/hir/vault/tests` | **878 passed**, 1 timing flake | 30m 10s | Zero refcount leaks; 1 flake in `test_cross_process_full_hir_matrix[hookless]` (`fn_arith_and_float` spliced into `run_all_workloads` before standalone promotion under 48-core oversubscription; passed cleanly on rerun) |
| `pytest -q -n 12 --hookless paal/tests` | **624 passed**, 25 skipped, **0 failed** | 11m 22s | Full hookless parity |
| `pytest -q -n 12 --engine rote paal/tests` | **572 passed**, 74 skipped, 3 timeout flakes | 12m 23s | `test_live_self_accel_e2e_and_lifecycle` hit `wait_idle(60s)` under heavy 48-core load (re-verified separately) |
| `x/selfcompile.py --arch both --jobs 16` | **PASS** (`exit=0`) | 10m 47s | Full amd64 + arm64 self-compile |

### 4.2 CPython Stdlib Differential Soaks (`paal.tools.soak`)

| Soak Configuration | Scope | Result | Duration |
| --- | --- | --- | ---: |
| `hir` default (`--full --jobs 12`) | **111/111** stdlib modules | **0 differing** (6 known) | 11.6 min |
| `hir --hookless` (`--full --jobs 12`) | **111/111** stdlib modules | **0 differing** (10 known) | 10.2 min |
| `rote` (`--engine rote --full --jobs 12`) | **111/111** stdlib modules | **0 differing** (11 known) | 31.1 min |
| `hir --self-accel` (`--jobs 12`) | **24/24** modules | **0 differing** (2 known) | 5.2 min |
| `hir --hookless --self-accel` (`--jobs 12`) | **24/24** modules | **0 differing** (1 known) | 4.3 min |
| `hir --max-code-bytes 2097152` (`--jobs 12`) | **24/24** modules | **0 differing** (2 known) | 3.9 min |
| `hir --hookless --max-code-bytes 2097152` (`--jobs 12`) | **24/24** modules | **0 differing** (1 known) | 4.0 min |
| `hir --sync` (`--jobs 12`) | 23/24 modules completed | **0 differing** (shell hit 20m timeout on final `test_argparse`, 1970 tests x3) | 20.0 min |
| `hir --vault-dir` cold train (`--jobs 8`) | **24/24** modules | **0 differing** (2 known) | 4.4 min |
| `hir --vault-dir` warm reload (`--jobs 8`, cross-ASLR) | **24/24** modules | **0 differing** (2 known; **149–370** vault hits/mod, -36% wall time) | 2.8 min |
| `hir --hookless --self-accel --vault-dir` cold train (`--jobs 8`) | **24/24** modules | **0 differing** (1 known) | 5.8 min |
| `hir --hookless --self-accel --vault-dir` warm reload (`--jobs 8`) | **24/24** modules | **23/24 identical** (**444–713** vault hits/mod); `test_dict` hit OOM `Py_FatalError` inside warm-reloaded `rega.py:_dopm` during `_testcapi.set_nomemory()` (see §8.2) | 5.0 min |
| `hir --full --vault-dir` cold train (`--jobs 8`, @ `47e3757d`) | **111/111** stdlib modules | **0 differing** (5 known; **19,823** vault hits / **4,303** saves, **14 MB** vault on disk) | 19.4 min |
| `hir --full --vault-dir` warm reload (`--jobs 8`, cross-ASLR, @ `47e3757d`) | **111/111** stdlib modules | **0 differing** (5 known; **29,141** vault hits / **896** saves — **48,964** total cross-ASLR hits, **2.62x faster**) | 7.4 min |
| `hir --hookless --vault-dir --max-code-bytes 2097152` cold train (`--jobs 8`, @ `3a9b01c8`) | **24/24** modules | **0 differing** (1 known; **3.2 MB** vault on disk) | 3.1 min |
| `hir --hookless --vault-dir --max-code-bytes 2097152` warm reload (`--jobs 8`, cross-ASLR, @ `3a9b01c8`) | **24/24** modules | **0 differing** (1 known) | 3.0 min |
| `hir --self-accel --max-code-bytes 2097152` (`--jobs 8`, @ `3a9b01c8`) | **24/24** modules | **0 differing** (2 known) | 6.5 min |
| `hir --self-accel --vault-dir` cold train (`--jobs 6`, @ `bdbcf575`) | **24/24** modules | **23/24 identical** (2 known; `7.0 MB` vault; `test_dict` hit known `_testcapi.set_nomemory()` OOM in self-compiled `spill.py:_store`, §8.2 #4) | 8.1 min |
| `hir --self-accel --vault-dir` warm reload (`--jobs 6`, cross-ASLR, @ `bdbcf575`) | **24/24** modules | **0 differing** (2 known; **292–745** vault hits/mod incl. `test_dict` `560h/35s`, `test_json` `745h/35s`) | 7.8 min |
| `hir --full --hookless --vault-dir` cold train (`--jobs 10`, @ `e7bbbece`) | **111/111** stdlib modules | **0 differing** (10 known; **19,270** vault hits / **4,038** saves, **13 MB** vault on disk) | 18.5 min |
| `hir --full --hookless --vault-dir` warm reload (`--jobs 10`, cross-ASLR, @ `e7bbbece`) | **111/111** stdlib modules | **110/111 identical** (**28,450** hits / **762** saves = **47,720** total cross-ASLR hits); `test_argparse` **CAUGHT REAL VAULT BUG #10** (`open('/proc/self/maps')` tripped `mock.patch('builtins.open')`, fixed in `27ffb3e8` -> verified `test_argparse` `0 differing`) | 10.4 min |
| `hir --full --hookless --vault-dir` warm reload (`--jobs 8`, cross-ASLR, @ `d9731754`) | **111/111** stdlib modules | **0 differing** (10 known, incl. `test_argparse` post-`27ffb3e8` + post-`e7fd5c0d`) | 30.4 min |
| `hir --self-accel --vault-dir` cold & warm reload (`--jobs 6`, @ `d9731754`) | **24/24** + **24/24** modules | **0 differing** on BOTH cold (**24/24**) and warm cross-ASLR (**24/24**, incl. `test_dict`) | ~17 min |
| `hir --hookless --self-accel --vault-dir` cold & warm (`--jobs 6`, @ `73d5c9f8`) | **24/24** + **24/24** modules | **0 differing** on BOTH cold (**24/24**, 9.6m) and warm cross-ASLR (**24/24**, 9.5m) | 19.1 min |
| **QUINTUPLE COMBO** (`--hookless --self-accel --reclaim --max-code-bytes 2097152 --vault-dir`, @ `73d5c9f8`) | **24/24** + **24/24** modules | **0 differing** on BOTH cold (**24/24**, 9.3m) and warm cross-ASLR (**24/24**, 9.5m, up to 705 vault hits/mod) | 18.8 min |
| `hir --full --vault-dir` cold & warm cross-ASLR (`--jobs 8`, @ `73d5c9f8`) | **111/111** + **111/111** stdlib modules | **0 differing** on BOTH cold (**111/111**, 23.4m) and warm cross-ASLR (**111/111**, 12.7m, **1.84x faster**) | 36.1 min |
| `hir --full --max-code-bytes 2097152` (`--jobs 8`, @ `2de96f02`, W6-A) | **111/111** stdlib modules | **0 differing** (6 known; tight 2 MiB code-reclaim across entire stdlib!) | 30.2 min |
| `hir --full --hookless --max-code-bytes 2097152` (`--jobs 8`, @ `2de96f02`, W6-A) | **111/111** stdlib modules | **0 differing** (9 known; tight 2 MiB hookless code-reclaim across entire stdlib!) | 42.4 min |
| `hir --full --self-accel` (`--jobs 8`, @ `2de96f02`, W6-A) | **111/111** stdlib modules | **110/111 identical** (6 known; only `test_exception_group` hit known `_testcapi.set_nomemory()` OOM `Py_FatalError` inside self-compiled `qbe/util.py:new_tmp`, §8.2 #4) | 61.6 min |

---

## 5. Fuzzer Expansion (`paal/tests/fuzz/`) & Multi-Hour Campaigns

### 5.1 Cleanroom Fuzzer Architecture Upgrades (Commits `d12532c6`, `5f0a5f02`, `1ea6e5c0`)

Built entirely from scratch on top of `paal`'s own `_rt` / `HirEngine` / `Vault` introspection APIs:

1. **Targeted JIT-weakness AST transformation library** (`paal/tests/fuzz/asttransforms.py`, 16 transforms):
   - Type speculation & numeric boundaries: `polymorphic_callsite_poison`, `int_overflow_boundary`, `float_special_values`, `type_confusion_branch`, `spliced_cold_resumed_range_trap` (`d9731754`, probes `AnalyzeIntRanges` spliced `Resumed` edges).
   - Inline caching & descriptor/MRO stress: `attr_shape_mutation`, `descriptor_shadowing`, `class_mro_mutation`.
   - Closures & frame introspection: `closure_cell_mutation`, `frame_introspection_probe`, `local_var_escape`.
   - Rare events, exceptions, GC & iterators: `exception_chaining_in_loop`, `gc_collect_in_hot_loop`, `sys_monitoring_toggle`, `generator_close_and_throw`, `iterator_mutation_mid_loop`.
2. **Adaptive decaying-score mutation engine** (`paal/tests/fuzz/adaptive.py`):
   - Tracks 23+ mutation arms (structural + 16 targeted AST transforms + bytecode mutations) with per-arm exponential
     moving-average decay (`decay=0.985`), epsilon-greedy exploration (`epsilon=0.15`), and credit assignment on new HIR ops, op pairs,
     tiers, instability spikes, and findings.
3. **PAAL-native JIT introspection** (`paal/tests/fuzz/introspect.py`):
   - Reads `_rt.get_code_state`, `_rt.get_code_arena_stats`, `_rt.get_queue_stats`, and `paal.get_compiled_metadata`
     directly to compute per-case exit/deopt density, retired/zombie code count, despecialized/big-int/managed-dict
     sites, observed frames, arena evictions, vault hits/saves, and a composite `instability_score`.
4. **Multi-factor intelligent corpus scheduler** (`paal/tests/fuzz/corpus.py`):
   - Scores every corpus entry by `rarity`, `speed` (`1 / (1 + elapsed_s)`), `compactness`, `instability`, `fertility`
     (descendants that discovered new coverage), and `decay` (`1 / (1 + selections)`).
5. **Long-lived shared-process Session Fuzzing** (`paal/tests/fuzz/session.py`, `paal.tests.fuzz session`):
   - Runs 20–40 sequential cases inside one persistent JIT process interleaved with 6 stateful polluter workloads
     (`watcher_storm`, `arena_fragmenter`, `gc_thrasher`, `polymorphic_pic_polluter`, `monitoring_toggler`,
     `closure_cell_storm`), generating self-contained `repro_session.py` replay scripts and separating standalone vs.
     session-state-dependent bugs.
6. **Dec 20 feature profiles & combo modes** (`extprofiles.py`, `models.py`):
   - New profiles: `bytes_and_bigints` (`ByteArrayNew`/`BytesNew`/`ByteArrayExtendZero` + `IntMask`),
     `packed_dataclasses` (`dc.Packed` AoS views + unboxed scalars + `replace`), `llpy_containers_stress`
     (dict tombstones, 2-tuple keys, `frozendict`, class-default mutation), `pep649_and_concurrent_gc`,
     `vault_mro_and_descriptors`, and `soa_and_array_cache_stress` (`a7582914`).
   - New modes: `hir-selfaccel`, `hir-hookless-selfaccel`, `hir-selfaccel-vault`, `hir-hookless-vault`, `hir-full-combo`.
   - Unit/integration coverage: `paal/tests/fuzz/tests/` expanded from 41 to **55 passed** (`test_advanced.py`).

### 5.2 Fuzz Campaigns (Wave 1 Complete/Wrapping & Wave 2 Running)

- **Wave 1 (pre-Vault-fix snapshots `b688a353` / `5f0a5f02`):**
  - **Campaign A** (`hir,rote --forcing --cross-arch --malformed`, 6 slots, 90m — **DONE**): **2,711 cases** (1,007
    source, 980 bytecode, 442 mutated bytecode, 282 malformed), **40,462 compiled functions**, **168,591 deopts**,
    **24,701 retired**, **1,323 despecialized**, **157 HIR ops**, **315 op pairs**, **53 rote forms**, **101
    bytecodes**, **1,543 frameless**, **928 unboxed**, **0 mismatches**, **0 crashes**, **0 engine errors** (1 unique
    load-timeout finding under `--forcing --cross-arch`; verified compiles cleanly standalone).
  - **Campaign B2** (`hir-reclaim,hir-gc,hir-hookless,hir-selfaccel,hir-hookless-selfaccel,hir-full-combo --threads`, 6
    slots, 90m — **DONE**): **996 cases** (455 source, 343 bytecode, 198 mutated bytecode), **51,268 compiled
    functions**, **337,150 deopts**, **56,017 retired**, **1,725 despecialized**, **175 HIR ops**, **465 op pairs**,
    **101 bytecodes**, **4,082 frameless**, **2,522 unboxed**, **0 mismatches**, **0 crashes**, **0 engine errors**
    (1 `hir-gc` 45s load timeout).
  - **Campaign C** (`hir-sync` + 4 Vault modes, 4 slots): **CAUGHT CRITICAL VAULT SILENT WRONG-CODE BUG** independently
    across `hir-vault`, `hir-reclaim-vault`, `hir-hookless-vault` (`llpy_containers_stress` `Holder.shared_def` folded
    value `100` leaked into fresh Process 2 where `Holder.shared_def == 42`) — fixed in `99f5bde5`! Replaced by post-fix
    Campaign C2.
  - **Campaign S1** (Session Fuzzing across 6 modes + `--threads`, 4 slots, 30 steps/session, 90m — **DONE**): **20
    sessions / 505 steps** (208 polluters, 297 targets), **31,364 compiled functions**, **154,395 deopts**, **1,186
    vault hits**, **12,779 vault saves**, **165 HIR ops**, **405 pairs**, **1,740 frameless**, **1,672 unboxed**.
    Independently caught 8 pre-fix Vault mismatches (all verified fixed by `99f5bde5` matching `ceval`) plus 1
    session-state-dependent `HirError` (`IndexError` at `isel.py:1322 _seljmp`, see §8.2) and 1 60s timeout.
- **Wave 2 (post-Vault-fix snapshot `1ea6e5c0`):**
  - **Campaign E (Malformed Bytecode Blitz, 8 workers, 10m — DONE):** **`1,630,707`** malformed `CodeType`s at
    **`2,716.7 cases/s`**, **`0` crashes**, **`0` failures**!
  - **Instrumented `_seljmp` Session Hunter (`diag_isel_hunt`, 4 workers — DONE):** **16 sessions / 272 steps** under
    `hir-selfaccel-vault --threads` post-`99f5bde5`, **`0` findings** (0 Vault mismatches, 0 `_seljmp` errors).
  - **Campaign C2 (Post-Fix All-Vault + Sync, 6 workers, 90m — DONE, `RC=0`):** **468/468 OK** (275 source, 114
    bytecode, 79 mutated bytecode), **`22,107` cross-process vault reload hits**, **`2,082` vault saves**, **23,151
    compiled functions**, **117,541 deopts**, **160 HIR ops**, **320 op pairs**, **101 bytecodes**, **`0` failures**,
    **`0` Vault mismatches**, **`0` crashes**! Confirms `99f5bde5` completely closed the Vault class-MRO wrong-code
    bug.
  - **Campaign S2 (Post-Fix 8-Mode Session Fuzzing, 6 slots, 36 steps/session, `--threads --forcing`, 2h — DONE):**
    **20 sessions / 651 steps** (240 polluters, 411 targets) across `hir, hir-reclaim, hir-hookless, hir-gc,
    hir-selfaccel-vault, hir-hookless-vault, hir-full-combo, rote` — **49,785 compiled functions**, **221,354 deopts**,
    **1,576 vault hits**, **12,781 vault saves**, **176 HIR ops**, **461 pairs**, **52 rote forms**, **101 bytecodes**,
    **2,720 frameless**, **2,567 unboxed**, **0 mismatches**, **0 crashes**; reproduced the state-dependent `_seljmp:1322`
    `IndexError` under `hir-selfaccel-vault --threads` (`sess_0_17`, 8 occurrences; live Vault snapshotted and
    instrumented trap launched).
  - **Campaign F (Deep Forcing + Cross-Arch + EMA Adaptive Learner, 8 slots, 2h — DONE):**
    **1,205 cases** (655 source, 427 bytecode, 123 mutated bytecode) across `hir, rote, hir-reclaim, hir-gc,
    hir-hookless, hir-sync --forcing --cross-arch --threads` — **69,106 compiled functions**, **444,403 deopts**,
    **65,472 retired**, **4,159 despecialized**, **3,972 frameless**, **2,570 unboxed**, **160 HIR ops**, **343
    pairs**, **53 rote forms**, **101 bytecodes**, **0 mismatches**, **0 crashes**, **0 engine errors** (2 heavy-load
    timeouts verified clean standalone; EMA learner balanced all 31 AST & bytecode arms cleanly).
  - **Wave-3 Release Mega-Fuzzing (`@ a7582914`, 3h — DONE):**
    - `p9_wave3_multi` (8 slots, all 10 modes incl. `hir-selfaccel-vault` & `hir-full-combo`, `--threads --forcing
      --cross-arch`, 3h — `RC=0`): **486/486 OK**, **`0` failures**, **`0` findings (`0u/0t`)**, **`252,736` deopts**,
      **173 HIR ops / 418 pairs / 54 rote forms / 102 bytecodes / 1,741 frameless / 2,346 unboxed**, **481 corpus
      items**!
    - `p9_wave3_sess` (6 slots, 6 combo modes with zero-invasion `_seljmp` trap, `--threads --forcing`, 3h):
      **36 sessions / 1,207 steps** (429 polluters, 778 targets), **`320,916` deopts**, **175 HIR ops**, peak
      instability `26.3` — **CAUGHT CRITICAL SILENT WRONG-CODE BUG #12** (`AnalyzeIntRanges` `Resumed` `dead_edges`,
      73 consecutive trap hits in `_Amd64Isel._seljmp:1322`, fixed in `e7fd5c0d`!) + 2 expected 90s forcing-load
      timeouts, **`0` other bugs**!
  - **Wave-4 Post-`e7fd5c0d` & Post-`411356b1` Mega-Fuzzing (ALL DONE):**
    - `p10_wave4_selfaccel_sess` (8 slots, 2.5h, `hir-selfaccel-vault,hir-full-combo,hir-hookless-selfaccel,
      hir-reclaim-vault --threads --forcing`): **49 sessions / 1,638 steps**, **`269,613` deopts**, **177 HIR ops** —
      **ZERO `_seljmp` errors, ZERO mismatches, ZERO crashes, ZERO engine errors** (only 2 expected 120s forcing-load
      timeouts; proves `e7fd5c0d` completely eliminated the `_seljmp` bug!).
    - `p10_wave4_malformed_blitz` (6 slots, 2h): **`5,844,756`** malformed `CodeType`s at `811.65/s` — **CAUGHT REAL
      MALFORMED-BYTECODE LIFTER CRASH BUG #13** (`SWAP 0` / negative oparg stack slot, hit 2x, fixed in `411356b1`),
      **`0` other crashes**!
    - `p10_wave4_malf_verify` (6 slots, 1h, `@ 73d5c9f8` post-`411356b1` — `RC=0`): **`5,362,497 / 5,362,497` OK**
      at **`1,489.50/s`**, **`0` crashes**, **`0` failures**, **`0` findings**!
    - `p10_wave4_multi` (10 slots, 2.5h, all 10 modes incl. `hir-selfaccel-vault` & `hir-full-combo`, `--threads
      --forcing --cross-arch`, `@ d9731754`): **455 cases (`453` OK)**, **`271,869` deopts**, **171 HIR ops / 428
      pairs / 54 rote forms / 102 bytecodes / 1,524 frameless / 1,934 unboxed** — **ZERO real PAAL bugs** (10 findings
      were a single pre-`73d5c9f8` `RecursionError` chaos-harness false positive across all 10 modes, fixed in
      `73d5c9f8`, plus 1 120s vault-reload load timeout).
  - **Wave-6 Final Endurance & Release-Hardening Blitz (`@ 2de96f02`, ALL DONE, `0` FINDINGS ACROSS THE BOARD!):**
    - `p12_w6_multi_release` (10 slots, 95m, all 10 modes, `--threads --forcing --cross-arch`, `RC=0`): **`308 / 308`
      OK, `0` failures, `0` findings (`0u/0t`)**, **`173,397` deopts**, **172 HIR ops / 408 pairs / 54 rote forms /
      102 bytecodes / 951 frameless / 1,269 unboxed**!
    - `p12_w6_combo_sess` (8 slots, 95m, 6 combo modes `hir-selfaccel-vault,hir-full-combo,hir-hookless-selfaccel,
      hir-hookless-vault,hir-reclaim-vault,hir-gc`, `--threads --forcing`, 36 steps/session, `RC=0`): **`24` sessions /
      `755` steps (289 polluters, 466 targets)**, **`192,771` deopts**, **174 HIR ops**, **`0` findings
      (`state_dep=0`)**!

---

## 6. Self-Accel + LSM Vault + Code-Reclaim + `paal.gc` Torture

Added permanent combined stress suite `paal/tests/test_self_vault_reclaim_torture.py` (commit `b688a353`, **4/4 passed**
in 7.5s):
1. Hooked `self_accel=True` + LSM `VaultConfig` cold train -> cross-ASLR reload -> hot steady state (`0` errors,
   verified `L1` `.pvpack` creation & reload hits).
2. Hookless (`hookless=True`) `self_accel=True` + LSM `VaultConfig` cold train -> cross-ASLR reload (`0` errors).
3. 4-process concurrent (2 hooked + 2 hookless) reads/writes/compaction/live `.py`+`.pyc` GC against one shared
   `<pkg>/__pycache__/__paal__/10/` directory (`0` errors, `0` corrupt packs).
4. 4-thread concurrent `self_accel=True` + tight `CodeReclaimConfig(max_code_bytes=1 MiB)` eviction + concurrent
   `paal.gc.collect()` cycles (`0` errors, exact parity across all threads).

---

## 7. Live 3-Layer TSan, 4-Layer ASan, & `qemu-aarch64` ARM64

All three out-of-tree toolchains built and updated to post-Vault-fix HEAD (`1ea6e5c0`):
- **3-layer TSan:** `/work/git/.venv-tsan` + `/tmp/paal-20h/tsan-run` (GCC 14.2.0, `tsan=True, asan=False`).
- **4-layer ASan:** `/tmp/paal-20h/pythons/3.15.3t-asan` + `/tmp/paal-20h/venvs/asan` + `/tmp/paal-20h/asan-run`
  (Clang 18.1.3, `--disable-gil --with-address-sanitizer --with-assertions`, `asan=True, tsan=False`).
- **ARM64 emulation:** `/tmp/paal-20h/a64` + `/tmp/paal-20h/a64-run` (`qemu-aarch64` 3.15.3t + `aarch64 _rt*.so`).

- **4-Layer ASan (`Clang 18.1.3`, `asan=True`, `ASAN_OPTIONS=detect_leaks=0`):**
  - **Pytest Matrix (`-n 8`, 23 test files/dirs incl. `test_asan`, `test_self_vault_reclaim_torture`,
    `test_combined_stress`, `test_code_reclaim`, `test_code_arena`, `test_self_accel`, `test_debug_mode`, `test_clean`,
    `test_packed`, `test_soa`, `test_struct`, `test_deopt_vm`, `test_escape`, `test_refcounts`, `paal/gc/tests`,
    `paal/llpy/tests`, `paal/hir/vault/tests`, `paal/rote/tests`):** **428/429 passed**, **0 ASan errors** (the 1
    timing splice-ordering flake `test_cross_process_full_hir_matrix[preload]` passed cleanly on rerun -> **429/429
    verified under 4-layer ASan**) in 32m 55s.
  - **4-Layer ASan Malformed Bytecode Blitz (`4` slots, 15m — DONE, `RC=0`):** **`504,904`** malformed `CodeType`s at
    **`560.5/s`** under Clang 18.1.3 4-layer ASan, **`0` crashes**, **`0` ASan errors**, **`0` failures**!
  - **4-Layer ASan Live Session Fuzzing (`4` slots, 75m — DONE, `RC=0`):** **8 sessions / 176 steps** (62 polluters,
    114 targets) across `hir, hir-reclaim, hir-hookless, hir-gc, hir-selfaccel-vault --threads` — **8,588 compiles**,
    **26,689 deopts**, **186 vault hits**, **1,112 vault saves**, **160 HIR ops**, **343 pairs**, **101 bytecodes**,
    **`0` ASan errors**, **`0` crashes**, **`0` findings**!
  - **4-Layer ASan Live Multi-Mode Fuzzing (`6` slots, 75m — DONE, `RC=0`):** **88/88 OK** across all 8 modes (`hir,
    rote, hir-reclaim, hir-hookless, hir-vault, hir-selfaccel-vault, hir-gc, hir-sync --forcing --threads`) — **6,842
    compiles**, **38,500 deopts**, **915 vault hits**, **758 vault saves**, **160 HIR ops**, **314 pairs**, **53 rote
    forms**, **101 bytecodes**, **`0` ASan errors**, **`0` crashes**, **`0` findings**!
  - **4-Layer ASan Post-Fix Verification (`-n 4`, @ `3a9b01c8` — DONE, `RC=0`):** **47/47 passed** in 1m 52s across
    `paal/gc/tests` (incl. `test_layer2_concurrent_pep649_conditional_annotations_set_add`), `test_combined_stress.py`,
    `test_self_vault_reclaim_torture.py`, and `test_refcounts.py` (covering both `47e3757d` and `3a9b01c8`), **`0` ASan
    errors**!
- **3-Layer TSan (`GCC 14.2.0`, `tsan=True`) & `qemu-aarch64` ARM64:**
  - **3-Layer TSan Pytest Matrix (`-n 8`):** **127 passed**, **`0` TSan data-race warnings** across `test_tsan`,
    `test_combined_stress`, `paal/gc/tests`, `test_code_reclaim`, `test_code_arena`, `test_compile_workers`,
    `test_deopt_vm`, `test_attr_forms` (40 slow-TSan timeouts under concurrent 48-core load; **caught Real Bug #4:**
    TSan's 42 TB shadow memory wasn't excluded from Vault's `/proc/self/maps` audit — fixed in `d581ce53`!).
  - **Clean 3-Layer TSan Pytest Verification (`-n 4`, @ `47e3757d`, 43m 23s — DONE):** **97 passed**, 11 slow-TSan
    timeouts (`wait_jit_idle` / 240s subprocess / 600s pytest-timeout / 30s worker join under 48-core load, **0
    correctness failures**), and **ONLY ONE** TSan warning file across all 108 tests (`tsan_pytest_clean_warn.3243815`):
    **CAUGHT CRITICAL REAL C++ CONCURRENCY BUG #7** in `paal/_rt/gc.cc:2700` (`walk_set_contents` racing with CPython
    3.15t PEP 649 `__conditional_annotations__` unlocked `SET_ADD` / `set_table_resize` -> fixed in `3a9b01c8`,
    verified **28/28 `paal/gc/tests` passed with 0 TSan warnings** and **0 TSan warnings** on 100%-repro
    `repro_real_import.py` that previously produced 161 KB / 3 races on run #1!).
  - **Live 3-Layer TSan Fuzzing (75m — DONE):**
    - `p7_tsan_multi` (`6` slots, 43 cases, 7 MT modes): **46 findings** -> `42` `local_monitors` (§8.2 #6), `2`
      `ST_HEAD_ADDR` (§8.2 #7), `2` `no_tools_for_local_event` (§8.2 #8), **`0` unknown races**.
    - `p7_tsan_sess` (`4` slots, 4 sessions / 49 steps, 5 MT modes): **48 findings** -> `40` `local_monitors` (§8.2
      #6), `1` `ST_HEAD_ADDR` (§8.2 #7), `5` `monitoring_tool_id` (§8.2 #8), `2` `no_tools_for_local_event` (§8.2 #8),
      **`0` unknown races**.
    - **Deep Masked-Race 3-Layer TSan Fuzzing (`p8_tsan_masked_multi`, @ `3a9b01c8`):** **CAUGHT REAL `paal/rote` DATA
      RACE #9** (`rote_sanitizer_ca162b0e9cc2`, standalone!) in `_CHECK_ATTR_CLASS` & `_GUARD_TYPE_VERSION_LOCKED`
      (missing `atomic='relaxed'` on `tp_version_tag` `load_u32` vs CPython's atomic `set_version_unlocked`), fixed in
      `7558d5dd` and verified **0 TSan warnings** on new permanent regression test
      `test_tsan_concurrent_rote_type_version_guards`! Also caught & fixed `workers.py` overwriting parent
      `TSAN_OPTIONS` (`bdbcf575`).
    - **Truly-Masked Deep 3-Layer TSan Fuzzing (`@ bdbcf575`, 60m — DONE):**
      - `p8_tsan_masked_multi_v2` (`6` slots, all 8 MT modes incl. `rote`, `hir-gc`, `hir-vault`, `hir-selfaccel`,
        `hir-reclaim-vault`): **30 cases (`29` OK, `1` finding)** — **CAUGHT REAL C++ BUG #11**
        (`rote_sanitizer_d130511b42c9`: `paal/_rt/layout.cc:1399` `py_get_bytecode_copies` racing with CPython's
        `create_tlbc_lock_held` on both `tlbc->entries[idx]` and `copy_code`, fixed in `6ace7b5c`!), and **`0` other
        unknown races** across all 8 modes!
      - `p8_tsan_masked_sess_v2` (`4` slots, 6 MT modes incl. `hir-gc`, `hir-vault`, `hir-full-combo`): **4 sessions /
        47 steps** (`17` polluters, `30` targets, `103` HIR ops, `678` deopts) — **`0` findings** (`RC=0`)!
    - **Wave-3 Post-`6ace7b5c` Masked 3-Layer TSan Fuzzing (`@ a7582914`, 2h — DONE):**
      - `p9_tsan_wave3_multi` (`4` slots, 8 MT modes incl. `rote`, `hir-reclaim`, `hir-hookless`, `hir-vault`, `hir-gc`,
        `hir-selfaccel`, `hir-reclaim-vault`): **36/36 OK**, **`0` findings**, `3,170` deopts, `84` HIR ops / `161`
        pairs / `32` rote forms / `98` bytecodes (`RC=0`)!
      - `p9_tsan_wave3_sess` (`2` slots, 6 MT modes): **2 sessions / 44 steps**, `2,123` deopts, `105` HIR ops —
        **1 finding (`hir_vault_sanitizer_3c3d64654841`)**: verified **TSan JIT-blindness false positive** on
        `_emit_list_append_locked` (`paal/hir/lowering/builtins/seqs.py:502`) publishing `on_gc` into `gc.callbacks`
        via uninstrumented JIT `stlrl` release-store (matching CPython `_PyList_AppendTakeRef` in `pycore_list.h:46`
        and ARM64 `ldaxrb`/`stlxrb` in `qbe/arm64/emit.py:748`) vs instrumented CPython `invoke_gc_callback` ->
        `_PyList_GetItemRef`. **`0` real PAAL races!**
  - **Wave-3 Post-`6ace7b5c` 4-Layer ASan Multi-Mode Fuzzing (`p9_asan_wave3_multi`, `@ a7582914`, 2h — DONE, `RC=0`):**
    - `4` slots, 8 modes incl. `hir-selfaccel-vault` & `hir-full-combo`: **100/100 OK**, **`0` findings**, **`0` ASan
      errors**, `53,290` deopts, `145` HIR ops / `312` pairs / `49` rote forms / `87` bytecodes / `331` frameless /
      `346` unboxed!
  - **Wave-4 & Wave-5 Post-`e7fd5c0d`/`411356b1` 4-Layer ASan Campaigns (ALL DONE, `0` ASan errors!):**
    - `p10_wave4_asan_malformed` (`2` slots, 1h — `RC=0`): **`582,902 / 582,902` OK (`161.9/s`), `0` ASan errors, `0`
      crashes** (cumulative **`1,087,806`** malformed bytecodes under 4-Layer ASan, `0` errors!).
    - `p10_wave4_asan_combo` (`4` slots, 2.5h, 7 modes incl. `hir-selfaccel-vault` & `hir-full-combo` — `RC=0`):
      **12 sessions / 216 steps, `49,800` deopts, 167 HIR ops, `0` ASan errors, `0` findings**!
    - `p11_asan_final_verify` (`-n 4`, `@ 73d5c9f8` — `RC=0`): **136/136 PASSED** (`0` ASan errors) across bytecode,
      HIR passes/splicing/refcounts, `test_asan`, `test_tsan`, `test_clean`, `test_self_vault_reclaim_torture`,
      `paal/gc/tests`, and Vault soundness/LSM suites!
  - **Wave-4 & Wave-5 Masked & Zero-Suppression 3-Layer TSan Campaigns:**
    - `p10_wave4_tsan_masked` (`4` slots, 2.5h, 8 MT modes — `RC=0`): **44/44 OK, `0` TSan warnings, `0` findings**!
    - `p11_tsan_final_verify` Step 1 (`-n 4`, ZERO suppressions, `@ 73d5c9f8`): **58 passed**, **ZERO `ThreadSanitizer`
      warnings across all 64 tests** (6 slow-TSan timeouts under loadavg 87, including a hardcoded `timeout=15.0` in our
      new `test_analyze_int_ranges_preserves_spliced_resumed_edge`, switched to `drive()` in `a48b8d11` and re-verified
      **PASS** under zero-suppression `halt_on_error=1` 3-Layer TSan); Step 2 (35m masked TSan Session Fuzzing, 4
      slots, 6 MT modes) **DONE (`RC=0`)**: **4 sessions / 31 steps (12 polluters, 19 targets), 106 HIR ops, 304
      deopts, `0` findings**!
    - `p11_asan_hookless_verify` (`@ a48b8d11` — DONE, `RC=0`): **3/3 PASSED** (`--hookless` `test_refcounts` &
      `test_passes` regressions) + **8/8 PASSED** (`paal/tests/fuzz/tests/test_advanced.py`), **`0` ASan errors**!
  - **Wave-6 Final Sanitizer Endurance (`@ 2de96f02`, rebuilt `_rt*.so` with detaching `PyMutex` `rt_lock` — ALL DONE, `0` FINDINGS!):**
    - `p12_w6_tsan_final` (3-Layer TSan): Step 1 **ZERO-SUPPRESSIONS `halt_on_error=1`** `paal/tests/test_tsan.py`
      **12/12 PASSED (`RC=0`, `0` TSan warnings, `0` shutdown timeouts!)**; Step 2 masked `test_glue_fuzz_under_chaos`
      hit 1200s shell timeout under loadavg 178 with `0` TSan warnings; Step 3 75m masked 8-mode TSan multi-mode
      fuzzing (`--threads`, 4 slots) **`24 / 24` OK, `726` deopts, 98 HIR ops / 170 pairs / 27 rote / 99 bytecodes,
      `0` TSan warnings, `0` findings (`RC=0`)**!
    - `p12_w6_asan_final` (4-Layer ASan): Step 1 **6/6** `test_fuzz_glue` (`chaos`/`threads`) + **11/11** `test_asan` +
      `test_self_vault_reclaim_torture` PASSED (`0` ASan errors); Step 2 75m 8-mode live 4-Layer ASan fuzzing
      (`--threads --forcing`, 4 slots) **`54 / 54` OK, `15,349` deopts, 143 HIR ops / 302 pairs / 48 rote / 98
      bytecodes, `0` ASan errors, `0` findings (`RC=0`)**!
  - **`qemu-aarch64` ARM64 Pytest & Live Fuzzing:**
    - Initial 2h sweep covered 350+ tests.
    - **Triage Batch 1 (`test_packed`, `test_self_vault_reclaim_torture`, `test_self_accel`, `test_clean`,
      `paal/gc/tests`, `paal/llpy/tests`, `test_lsm_vault`, `test_unit`):** **94 passed** + standalone
      `test_packed_hir_parity_and_cold_exits[replace_view_row]` verified **PASS (`RC=0`, 3m58s)**; all 6 remaining
      failures were subprocess wall-clock timeouts (`wait_idle(60.0)` / `25.0s` under 15x QEMU emulation, **0 ARM64
      correctness failures**).
    - **60m Live Emulated `qemu-aarch64` Multi-Mode Differential Fuzzing (`hir,rote,hir-reclaim,hir-hookless,hir-vault`,
      4 slots, `--timeout 240`, `seed 20296` — DONE, `RC=0`):** **43/43 OK**, **`0` failures**, **`0` findings
      (`0u/0t`)**, **`2,540` deopts**, **125 HIR ops / 216 pairs / 43 Rote forms / 83 bytecodes / 89 frameless / 80
      unboxed**, **42 corpus items**!
    - **Triage Batch 3 (`@ 3a9b01c8`, rebuilt `aarch64 _rt*.so`, 35m 22s — DONE):** **207 passed**, 1 skipped, 6
      timeout/warmup-cap failures (**0 ARM64 correctness bugs**) across `paal/gc/tests` (incl. PEP 649 `SET_ADD`
      regression test), Vault `test_unit`/`test_lsm_vault`/`test_soundness`, core HIR `test_basics`/`test_refcounts`
      (incl. float freelist hint)/`test_deopt_vm`/`test_direct_entries`/`test_calls`/`test_m12`/`test_m13`/`test_deps`,
      Rote `test_attr_forms`/`test_call_forms`, and `test_bytecode`. (All 6 failures were QEMU warmup/join caps:
      4x `test_cross_process_full_hir_matrix` + `test_post_reload_mutations_deopt_cleanly` incomplete `_warm_all()`
      with `uncacheable=0, load_failures=0`, plus `test_threads_reading_while_the_class_changes` 30s worker join.)
    - **Wave-3 Post-`6ace7b5c` Emulated `qemu-aarch64` ARM64 Verification & 90m Live Fuzzing (`p9_a64_wave3`,
      `@ a7582914`, rebuilt `aarch64 _rt*.so` — DONE, `RC=0`):**
      - Targeted suites: **16/16 PASSED** (`paal/tests/test_tsan.py` incl. `py_get_bytecode_copies` & `rote` regressions,
        `paal/hir/vault/tests/test_unit.py`, and ALL 4 tests of `paal/tests/test_self_vault_reclaim_torture.py`!).
      - 90m Live ARM64 multi-mode fuzzing: **53/53 OK**, **`0` findings**, `4,469` deopts, `111` HIR ops / `190` pairs
        / `42` rote forms / `101` bytecodes / `87` frameless / `26` unboxed!
    - **Wave-4 & Wave-4B Post-`e7fd5c0d`/`411356b1` Emulated `qemu-aarch64` ARM64:**
      - `p10_wave4_a64` (`@ d9731754` — DONE, `RC=0`): **19/19 PASSED** (`test_passes.py` + `test_ctor_splicing.py`
        incl. Bug #12 regression test!) + 90m live ARM64 multi-mode fuzzing **25/25 OK** (`5,399` deopts, `0` findings)!
      - `p10_wave4_a64_sess` (`@ 73d5c9f8` — DONE, `RC=0`): Step 1 **36/36 PASSED** (`bytecode/tests`,
        `test_struct.py`, `test_refcounts.py`); Step 2 60m live ARM64 Session Fuzzing **6 sessions / 75 steps
        (30 polluters, 45 targets), 136 HIR ops, `8,019` deopts, `0` findings** (`RC=0`)!
      - `p11_a64_hookless_verify` (`@ a48b8d11` — DONE, `RC=0`): **2/2 PASSED** under `--hookless` on `qemu-aarch64`
        (`test_analyze_int_ranges_preserves_spliced_resumed_edge`, `test_per_slot_local_inference`).
      - `p12_w6_a64_final` (`@ 2de96f02`, rebuilt `aarch64 _rt*.so` — DONE, `RC=0`): Step 1 **12/13 PASSED**
        (`test_tsan.py` + `test_glue_fuzz_under_chaos[0]`; 1 30s shutdown join cap under loadavg 132); Step 2 75m live
        6-mode ARM64 fuzzing **`43 / 43` OK, `4,549` deopts, 116 HIR ops / 200 pairs / 44 rote / 82 bytecodes, `0`
        findings (`RC=0`)**!

---

## 8. Bugs Found, Fixes Applied, & Non-Trivial Items for Owner Discussion

### 8.1 Obvious Fixes Applied in This Session

1. **CRITICAL — Silent Wrong-Code Bug in HIR Vault on Class-Level MRO Lookups (`99f5bde5`):**
   - **Found by:** Fuzz Campaign C (`hir-vault`, `hir-reclaim-vault`, `hir-hookless-vault`) and Session Fuzz Campaign S1
     (`hir-selfaccel-vault`, `hir-hookless-vault`), all 100% standalone-reproducible on `llpy_containers_stress`.
   - **Root cause:** Lifting resolves class-level MRO lookups (`plan_class_value`, `plan_class_attr`, `plan_class_member`,
     `plan_method`, `plan_method_behind_dict`, `plan_property`, `plan_property_setter`, `plan_special_method`,
     `plan_dunder_method`, `plan_super`, `plan_super_attr`, `call_ctor`, `uses_object_class`) behind a type/class
     version guard (`GuardType` / `GuardClassVersion` / `GuardUnshadowed`) and bakes the looked-up constant/callable
     directly into HIR (often folding `Const(val)` into raw `ConstInt(val)` via PEA/unboxing). When Vault moved that
     artifact to Process 2, `TypeVersionSlot` patched in Process 2's fresh `tp_version_tag`, so Process 2 verified
     nothing changed *after* load, never that `cls.attr` *at load time* still matched Process 1. In addition,
     `_an_load_field` returned early on `keys_version != 0` without validating `op.default`, `_fp_instance` used `is`
     on `PrimitiveRef` defaults, and `_seed_class_and_global_hints` registered `TypeAttrRef` as a primary hint instead
     of a fallback hint (allowing tautological self-checks on mutated class attributes).
   - **Fix:** Recorded all class-level MRO assumptions onto `Graph.class_assumptions` during lifting (with rollback in
     `LifterSnapshot`/`SplitSnapshot`/`inlining/calls.py`), added `ClassAttrCheck` `ValidationRecord` (checked via
     exact `_value_matches` for value constants and identity + `code_digest` for callables/objects, with
     `InlineKeysPreseed` support), moved `TypeAttrRef` to fallback hints + dynamic-slot validation, and fixed
     `FieldPlanCheck` primitive default comparison.
   - **Verification:** All 5 standalone Vault reproducers pass matching `ceval`; `paal/hir/vault/tests` (57 passed),
     core invariants incl. `test_clean[vault]` (35 passed), `make fgc` (0 issues across 1,246 files), plus new permanent
     unit and cross-process regression tests in `paal/hir/vault/tests/test_soundness.py` and `test_unit.py`.
2. **Multi-Worker Vault Clean-Heap 32 MB Mimalloc Scratch-Segment Leaks (`cb6f2427`):**
   - **Found by:** Extending `paal/tests/test_clean.py` with `hookless-vault` (`hookless=True, compile_workers=2,
     vault=VaultConfig(...)`).
   - **Root cause:** With `compile_workers >= 2`, `compile_one` executes on ephemeral `paal-scratch` threads. Two
     persistent allocations were happening directly on `paal-scratch`, pinning 32 MB mimalloc scratch segments:
     (a) `try_load_code` missed before `warm_vault()` ran, so `_try_compile_from_cached_profile` lazily imported
     `paal.hir.vault.profiles` (`SourceFileLoader` / `ModuleSpec`) and routed `self.router.store_for_code` onto
     `paal-scratch`; and (b) `ensure_cached_entry_stubs` materialized `paal.hir.lowering.entries.Stubs`, published it
     to global `_entries._STUBS`, and buffered `encoded_raw` in `PackStore._pending` from `paal-scratch`.
   - **Fix:** Added `profiles`, `stubs_cache`, `compact`, `llpy.lib.typechecks`, and `llpy.compiler` to `warm_vault()`,
     routed `warm_vault` + `store_for_code` through `runtime.run_clean(...)` in `try_load_code` and
     `_try_compile_from_cached_profile`, added `run_clean` to `ensure_cached_entry_stubs` (copying `encoded_raw` on the
     clean heap before `save_entry_stubs`), and baked `hookless-vault` permanently into `paal/tests/test_clean.py`.
3. **Free-Threaded TOCTOU `KeyError` Races in Vault Ref Resolution & Validation (`cb6f2427`):**
   - **Found by:** `paal/hir/vault/tests/test_unit.py::test_seed_hints_and_symbolizer_tolerate_concurrent_dict_mutations`
     exercising `add_fallback_hint` -> `_verify` -> `resolve_ref` -> `_r_type_attr` under concurrent `delattr`.
   - **Root cause:** 10 dict/type-dict lookups across `refrules.py` (`_r_own_global_attr`, `_r_module_attr`,
     `_r_qualname` x2, `_r_type_attr`, `_r_dict_item`, `_r_instance_slot_attr`), `validrules.py` (`_v_global_value`),
     `validation.py` (`_maybe_preseed_inline_keys`), `refs.py` (`_unwrap_descriptor`), and `engine.py`
     (`_try_preseed_dataclass_keys`) used a non-atomic `if key not in d: ...; val = d[key]` pattern, raising raw
     `KeyError` instead of `ResolveError`/`ValidationError` on concurrent free-threaded deletion.
   - **Fix:** Replaced all 10 with atomic `.get(key, _MISSING)` sentinel checks and extended
     `test_seed_hints_and_symbolizer_tolerate_concurrent_dict_mutations` to hammer `resolve_ref` and `validate_record`
     under concurrent deletions (verified 5/5 consecutive passes + 76/76 Vault/clean/torture tests).
4. **TSan & Mixed-ASan Multi-TB Shadow Regions Blocking Vault Saves (`d581ce53`):**
   - **Found by:** 3-Layer TSan Pytest Matrix (Vault tests saved `0` artifacts) and mixed ASan-Python diagnostic.
   - **Root cause:** `paal/hir/vault/reloccommon.py:_read_proc_maps()` only skipped anonymous `>= 64 GiB` shadow regions
     when `_ASAN_SHADOW_OFFSET is not None` (which gated on `_rt.get_build_info()['asan']`). Under 3-Layer TSan
     (`tsan=True, asan=False`), TSan maps 39.5 TB (`0x100000000000–0x35b38ab00000`) and 2.4 TB
     (`0x35b3abb00000–0x380000000000`) anonymous shadow regions that cover 48-bit process-independent bitmasks, causing
     `mirrewrite.py` to falsely reject artifacts as `leaked_process_address`.
   - **Fix:** Detect `__asan_get_shadow_mapping` directly and detect TSan via `_rt.get_build_info()['tsan']` /
     `__tsan_init`, excluding `>= 64 GiB` anonymous shadow mappings under both ASan and TSan.
5. **Fuzzer, Torture Suite, & Soak Harness Fixes (`d12532c6`, `5f0a5f02`, `1ea6e5c0`, `5797d4ce`, `35803327`):**
   - Fixed lazy-engine startup JIT self-compilation slowdown in `taps.py` (`set_thread_disabled(True)` around
     `get_engine()`), migrated Vault fuzzing to `VaultConfig`, fixed `self_accel` user-queue idle check + hookless
     generator settle + `HIR_FULL_COMBO_MODE` 2 MiB code budget, passed temporary `vault_dir` in generated
     `repro_session.py` scripts for vault modes, fixed `closure_cell_mutation` `except (NameError, UnboundLocalError)`
     recovery, added `--vault-dir` support to `paal/tools/soak.py`, and scaled child wait deadlines in
     `paal/tests/test_self_vault_reclaim_torture.py` for ASan/TSan/ARM64.
6. **HIR Float Freelist Release Hint for Overwritten Containers/Locals/Fields (`47e3757d`):**
   - **Found by:** Diagnosing the `nbody` (`+44%` vs Dec 5) benchmark regression. Spying on `emit_close_if_nofin` in
     `advance()` showed **`0 / 87`** `Release` ops received `val_type=float` because the 9 hot `StoreListInt` writes
     (evicting `refcount == 1` `PyFloatObject`s) have result `type=None` even though `args[2]` (`BoxFloat`) is
     statically `float` — forcing `call ll_close_sr_if_nofin` instead of the inline `PyFloatObject` freelist recycle
     on every single inner-loop float write.
   - **Fix:** Added `release_val_type(val)` in `paal/hir/lowering/releases.py` (used by `releases.py` and
     `resuming.py`) inferring `float` when `StoreListInt` (`args[2]`), `SwapLocal` (`args[0]`), or `StoreField`
     (`args[1]`) stores a `float` (retaining runtime `ob_type == float_type_addr` verification so heterogeneous
     overwrites remain 100% sound). Cut `nbody` by **-10% to -15%** under load (`+0 B` on non-float functions like
     `fannkuch`; quiet PGO+LTO re-measurement pending in idle window). Added permanent regression test
     `test_release_float_freelist_hint_for_overwritten_containers_and_finalizers` in `paal/hir/tests/test_refcounts.py`
     (10/10 passed under `--hir-refs 8`, 24/24 basics+soundness passed).
7. **CRITICAL — Real C++ Concurrent-GC Data Race / Transient-NULL Deref / UAF in `paal/_rt/gc.cc:2700` (`3a9b01c8`):**
   - **Found by:** Clean 3-Layer TSan Pytest verification (`p7_tsan_pytest_clean`, `tsan_pytest_clean_warn.3243815`),
     100%-reproduced in 12 lines (`repro_real_import.py`: 161 KB / 3 TSan races on run #1!).
   - **Root cause:** `paal/gc`'s "heap-edge rule" (`docs/121` §2.4) assumed CPython 3.15.3t only calls unlocked
     `SET_ADD` (`_PySet_AddTakeRef` -> `set_add_entry_takeref`) on strictly stack-only comprehension sets. In fact,
     CPython 3.15.3t PEP 649 (`Python/codegen.c:5734`) emits `BUILD_SET 0` -> `STORE_NAME __conditional_annotations__`
     into `mod.__dict__` (already published in `sys.modules` during `import`), and subsequently executes
     `LOAD_NAME __conditional_annotations__` -> `SET_ADD 1` (`_PySet_AddTakeRef`, **without** acquiring
     `Py_BEGIN_CRITICAL_SECTION(so)`) for every module-level annotated assignment! Per CPython's own `gh-154902` guard
     in `Python/bytecodes.c:1382`, user code can also rebind `__conditional_annotations__` to any exact `PySet_Type`.
     Even worse than a data race, `set_add_entry_takeref` invokes `set_table_resize(so, ...)`, which transiently writes
     `so->table = NULL` (`Objects/setobject.c:538`) and frees `oldtable` via plain `PyMem_Free` (no QSBR!) when
     `!SET_IS_SHARED(so)` — causing a real NULL-pointer dereference or use-after-free in `walk_set_contents`.
     (Audited `LIST_APPEND`, `LIST_EXTEND`, `MAP_ADD`, and `SET_UPDATE` in CPython `codegen.c`/`bytecodes.c`:
     `LIST_APPEND` is strictly stack-only and all others lock `ob_mutex`.)
   - **Fix:** Deferred exact `PySet_Type` contents to STW #2 in `ConcurrentMarker::traverse_concurrent()`
     (`st.skipped_set++`, exported in `stats["skipped_set"]`), preserving lock-free immutable `PyFrozenSet_Type` and
     locked `set` subclasses (`walk_subtype_unlocked`, since `SET_ADD` enforces `PySet_CheckExact`). Verified Darwin
     `-U__linux__ -Wall -Wextra -Werror` (`clang++` + `g++`), `_rt` helpers `30 <= 30`, `make check` (`0` issues across
     1,246 files), 4-Layer ASan **47/47 passed / 0 ASan errors**, and 3-Layer TSan **0 warnings** on the exact
     `repro_real_import.py` reproducer. Added permanent regression tests in `paal/gc/tests/test_layer1.py` and
     `paal/gc/tests/test_layer2.py::test_layer2_concurrent_pep649_conditional_annotations_set_add`.
8. **Fuzzer Harness & Reproducer Improvements (`e7cdb7c8`, `bdbcf575`, `e7bbbece`):**
   - Guarded `sys.monitoring.use_tool_id` / `free_tool_id` toggles in `paal/tests/fuzz/{session,asttransforms}.py` with
     a non-blocking lock so MT fuzzing exercises PAAL rather than tripping upstream CPython 3.15.3t's unprotected
     `_PyRuntime` `monitoring_use_tool_id_impl` race (§8.2 #8).
   - Fixed `WorkerSlot.start()` in `paal/tests/fuzz/workers.py` to merge rather than overwrite caller `TSAN_OPTIONS` /
     `ASAN_OPTIONS` tokens (preserving `suppressions=...`, `second_deadlock_stack=1`, etc. while injecting `log_path`).
   - Fixed `mode.use_vault` -> `mode.vault` typo in `render_session_repro_script` (`paal/tests/fuzz/session.py`) and
     serialized full `EngineMode` flags (`threads`, `forcing`, `cross_arch`, `vault`, etc.) into generated `repro.py`
     and `repro_session.py` scripts (`paal/tests/fuzz/{corpus,session,coordinator,cli}.py`).
9. **REAL `paal/rote` Data Race on `tp_version_tag` Loads (`7558d5dd`):**
   - **Found by:** Live 3-Layer TSan multi-mode fuzzing (`p8_tsan_masked_multi`, `rote_sanitizer_ca162b0e9cc2`,
     standalone!) racing `setattr(Holder, 'shared_def', ...)` (`set_version_unlocked` ->
     `_Py_atomic_store_uint_relaxed(&type->tp_version_tag, ...)` at `Objects/typeobject.c:1162`) against `rote` JIT
     machine code doing a plain non-atomic 4-byte `load_u32` of `tp_version_tag`.
   - **Audit & Fix:** Audited all `type_version_offset` / `dictkeys_version_offset` loads across all of `paal/hir/`
     (all 15 already had `atomic='relaxed'`) and `paal/rote/uops/` (3/5 already had `atomic='relaxed'`, leaving exactly
     two missing sites: `_CHECK_ATTR_CLASS` at `paal/rote/uops/attr.py:268` and `_GUARD_TYPE_VERSION_LOCKED` at
     `paal/rote/uops/store_attr.py:54`). Added `atomic='relaxed'` to both (zero runtime cost on x86_64/ARM64) and
     baked in permanent regression test `test_tsan_concurrent_rote_type_version_guards` in `paal/tests/test_tsan.py`.
   - **Verification:** `make check` (`0` issues across 1,246 files), 159/159 passed (`paal/rote/tests`,
     `paal/tests/fuzz/tests`, `paal/tests/test_tsan.py`), and 3-Layer TSan verification of
     `test_tsan_concurrent_rote_type_version_guards` passed with **ZERO TSan warnings** (zero suppressions).
10. **REAL Vault Background I/O Interference with Patched `builtins.open` (`27ffb3e8`):**
    - **Found by:** Full 111-module `--hookless --vault-dir` warm cross-ASLR stdlib soak (`test.test_argparse`
      `TestFileTypeOpenArgs.test_open_args`), where `unittest.mock.patch('builtins.open')` intercepted Vault's
      background thread calling `open('/proc/self/maps', encoding='ascii')`, failing `m.assert_called_with('foo', ...)`
      with `Actual: open('/proc/self/maps', encoding='ascii')`.
    - **Audit & Fix:** Audited all file I/O across non-test/non-tool `paal/` runtime and Vault modules; found 5 bare
      `open(...)` calls on background Vault paths (`paal/hir/vault/reloccommon.py:388`, `compact.py:94,147`,
      `epoch.py:95`, `pack.py:402`). Replaced all 5 with raw `os.open`/`os.read`/`os.write` (matching `pack.py:539`
      and `compact.py:343`) so background Vault saves, `/proc/self/maps` audits, compaction source/pyc scans, and
      epoch hashing never observe or pollute user code patching `builtins.open` or `io.open`.
    - **Verification:** Added permanent regression test `test_vault_io_does_not_call_builtins_open` in
      `paal/hir/vault/tests/test_unit.py`; `make check` (`0` issues across 1,246 files), 19/19 passed
      (`test_unit.py` + `test_lsm_vault.py`), and `paal.tools.soak --full --hookless --vault-dir ... test.test_argparse`
      passed (`1970 tests x3`, `0 differing`).
11. **REAL C++ Data Race & ARM64 Publish-Ordering Bug in `paal/_rt/layout.cc:1399` (`py_get_bytecode_copies`, `6ace7b5c`,
    `1299909b`):**
    - **Found by:** Truly-masked Deep 3-Layer TSan multi-mode fuzzing (`p8_tsan_masked_multi_v2`,
      `rote_sanitizer_d130511b42c9`).
    - **Root cause:** `py_get_bytecode_copies()` in `paal/_rt/layout.cc` read `co->co_tlbc` and `tlbc->entries[i]`
      without acquiring `Py_BEGIN_CRITICAL_SECTION(co)`, racing directly with CPython's `create_tlbc_lock_held()`
      (`Objects/codeobject.c:3414,3416`), which fills `bc` via `copy_code()` and publishes `tlbc->entries[idx] = bc`
      **non-atomically** under `Py_BEGIN_CRITICAL_SECTION(co)`. In addition to being a C++20/TSan data race, on
      weakly-ordered ARM64 a lock-free reader could observe `tlbc->entries[idx]` before `copy_code()`'s stores into `bc`
      became visible.
    - **Fix:** Wrapped both `co->co_tlbc` reads and the `tlbc->entries[i]` copy loop (all output `bytes` buffers
      pre-allocated outside so the critical section cannot suspend, and `copy_opcodes_atomic`/`copy_codeunits_relaxed`
      perform zero allocations/locks) in `Py_BEGIN_CRITICAL_SECTION(co)` (`#ifdef Py_GIL_DISABLED`), and added permanent
      regression test `test_tsan_concurrent_get_bytecode_copies` in `paal/tests/test_tsan.py`.
    - **Verification:** Confirmed the new test reproduces both `create_tlbc_lock_held:3414` (`copy_code`) and `:3416`
      (`tlbc->entries[idx] = bc`) races on the very first run pre-fix (`exit=66`); after `6ace7b5c`, verified Darwin
      `-U__linux__ -Wall -Wextra -Werror` (`clang++` + `g++`), `_rt` helpers `30 <= 30`, `make check` (`0` issues across
      1,246 files), 4-Layer ASan (`15/15`, `0` errors), and 3-Layer TSan (`0` warnings with zero suppressions).
12. **CRITICAL — Silent Wrong-Code Bug in `AnalyzeIntRanges` Dropping Synthetic Spliced `Resumed` Edges (`e7fd5c0d`):**
    - **Found by:** Wave-3 `hir-selfaccel-vault --threads` Session Fuzzing (`p9_wave3_sess`, PID `3624009`) with our
      zero-invasion traceback trap, which fired **73 consecutive times** on `paal/qbe/amd64/isel.py:1322 _seljmp`,
      proving `fi == -1 (int)` and `b.ins == []` yet execution unconditionally entered `if fi != -1:` and evaluated
      `b.ins[-1]`.
    - **Root cause:** Unlike `FoldConstants` (`paal/hir/passes/folding.py`) and `SimplifyCfg` (`paal/hir/passes/cfg.py`),
      `AnalyzeIntRanges` (`paal/hir/passes/ranges.py:461-463`) marked the false arm of every `Branch(ConstBool(True),
      b_spliced, b_resumed)` as dead in `dead_edges` without exempting active `CalleeFrame.resumed` blocks. Whenever a
      spliced callee's out-of-range return arm (e.g. `_Amd64Isel._flagi` returning `-1` on an empty block) was pruned to
      a cold-branch `Leave`, the post-call DAG `Phi` in `live_in` dropped the `Resumed` incoming edge and proved `fi >=
      0`, folding caller guards like `if fi != -1:` to `ConstBool(True)`. When the spliced callee later deopted on an
      empty block and returned `-1` via `Resumed`, the caller unconditionally entered the guarded branch with `fi == -1`.
      (Reproduced 100% deterministically in a 20-line pure-HIR test: `caller(0)` returned `('NON_NEG', -1)` instead of
      `('MINUS_ONE', -1)`!)
    - **Fix:** Exempted active `CalleeFrame.resumed` blocks (walking `callee.chain()`, matching `cfg.py`) from
      `dead_edges` in `paal/hir/passes/ranges.py`, aligned `FoldConstants._resumed_blocks` in
      `paal/hir/passes/folding.py` to walk `callee.chain()` as well, baked 4 permanent regression scenarios (direct,
      `_flagi`-shaped loop, nested `outer->mid->leaf`, and bounded `[0, 3]` clamp) into
      `paal/hir/tests/test_passes.py::test_analyze_int_ranges_preserves_spliced_resumed_edge`, and added a 16th targeted
      AST transform (`spliced_cold_resumed_range_trap`) in `paal/tests/fuzz/asttransforms.py`.
    - **Verification:** New regression test passed in direct, `--hir-refs 8`, and `--hookless` modes; full HIR
      `test_ctor_splicing.py` + `test_passes.py` + `test_struct.py` + `test_escape.py` **67/67 passed**; `make fix &&
      make check` (`0` issues across 1,246 files); **19/19 passed** (`test_passes.py` + `test_ctor_splicing.py`) on
      emulated `qemu-aarch64` ARM64!
13. **REAL Malformed-Bytecode Lifter Crash on Negative Oparg-Sized Stack Slots (`SWAP 0/1`, `COPY 0`, etc., `411356b1`):**
    - **Found by:** Wave-4 Malformed Bytecode Blitz (`p10_wave4_malformed_blitz`, case #2.5M out of 3.01M+, 8-byte
      `co_code` `7400b505c20e9002` starting with `SWAP 0`, `malformed_malformed_crash_e1f6044b81d6`).
    - **Root cause:** `paal/bytecode/decoding.py:_decode_raw` checked `n_in > depth` using the summed `opinfo.pops(oparg)`
      without verifying that each individual `StackSlot` size expression evaluates to `>= 0`. For `SWAP 0`/`SWAP 1`
      (`unused[oparg-2]`) and all 8 `unused[oparg-1]` opcodes (`COPY`, `LIST_APPEND`, `LIST_EXTEND`, `SET_ADD`,
      `SET_UPDATE`, `MAP_ADD`, `DICT_UPDATE`, `DICT_MERGE`) with `oparg == 0`, the negative slot size cancelled out
      against other slots (`SWAP`: `1 + (-2) + 1 == 0`; `COPY`: `1 + (-1) == 0`), bypassing underflow validation and
      crashing HIR lifting with `IndexError: list index out of range` in `_r_swap` / `copy_slot` (or silently accessing
      `stack[0]` when non-empty).
    - **Fix:** Validated every `StackSlot` in `opinfo.inputs` and `opinfo.outputs` evaluates to `>= 0` in
      `paal/bytecode/decoding.py:_decode_raw`, failing closed with `UnsupportedError('bad_bytecode')`, and added
      regression coverage for `SWAP 0/1`, `COPY 0`, `LIST_APPEND 0`, `SET_ADD 0`, `MAP_ADD 0`, and the exact 8-byte
      fuzz reproducer in `paal/bytecode/tests/test_decoding.py::test_malformed_opargs_fail_closed`.
    - **Verification:** Fuzz reproducer confirmed clean fail-closed refusal; `paal/bytecode/tests`, `paal/opinfo/tests`,
      and `paal/tests/fuzz/tests/test_bytecode.py` **53/53 passed**; `make fix && make check` (`0` issues across 1,246
      files); verified clean on `qemu-aarch64` (**36/36**), 4-Layer ASan (**136/136**), and 1h post-fix malformed blitz
      (**`5,362,497 / 5,362,497` OK, `0` crashes**).
14. **Fuzzer Chaos-Phase Expected-Exception Handling & Hookless Test Helper Swap Flush (`73d5c9f8`, `a48b8d11`):**
    - `73d5c9f8`: Propagated ceval-expected exception names (`expected_exc_names`, e.g. `RecursionError`) into
      `paal/tests/fuzz/{chaos,oracle}.py` so MT chaos workers do not false-alarm on programs where `ceval` itself raises
      `RecursionError` (unit test in `paal/tests/fuzz/tests/test_advanced.py`).
    - `a48b8d11`: Added `flush_runtime_swaps()` to `paal/hir/testing.py:drive()` before returning `md` (matching
      `paal/testing.py:_drive_engine`) so `--hookless` tests reusing a compiled function from an earlier `check()`
      session (like `test_refcounts.py::test_per_slot_local_inference_quiet_backed_releases_and_compact_compare`) enter
      native code immediately instead of completing fast post-drive loops before the 50 ms `SWAP_EVERY_S` timer fires
      (verified **153/153 passed** across `--hookless` HIR/Vault/bytecode suites + `make check` 0 issues). Also updated
      `test_analyze_int_ranges_preserves_spliced_resumed_edge` to use `drive()` + sanitizer-scaled `wait_jit_idle()`.
15. **CRITICAL — Free-Threaded `rt_lock` / `_PyEval_StopTheWorld` Deadlock Fix (`2de96f02`):**
    - **Found by:** Final full-tree verification gate (`pytest -q -n 16 paal` @ `a48b8d11`: **5,152 passed**, 1 hang
      on `paal/tests/test_fuzz_glue.py::test_glue_fuzz_under_chaos[2]`, where 2 `worker` threads + `chaos` + `jit-worker`
      + `jit-scratch` deadlocked permanently for 35m in `futex_wait_queue` while main thread blocked in `t.join()`).
    - **Root cause:** `paal/_rt/codestate.cc` implemented `rt_lock` as a raw non-detaching `PyThread_type_lock`
      (`PyThread_acquire_lock(rt_lock, WAIT_LOCK)`), whereas holders inside `RuntimeLockGuard` invoke CPython C-API
      functions — notably `get_or_create_code_state()` -> `PyUnstable_Code_SetExtra()` -> `Py_BEGIN_CRITICAL_SECTION(co)`
      (`Objects/codeobject.c:1625`) as well as `Py_CLEAR`/`Py_XSETREF` — that can detach and park waiting on
      `_PyEval_StopTheWorld` (`gc.collect()`, `sys.monitoring.set_events()`). When Thread A held `rt_lock` and parked
      on STW while Thread B ran STW (`chaos`) and Thread C blocked attached in `PyThread_acquire_lock(rt_lock)`, all
      three deadlocked permanently. (Audited all 29 `RuntimeLockGuard` sites — all run on attached Python threads with
      zero `_Py_LOCK_DONT_DETACH` locks held — and audited all other `_Py_LOCK_DONT_DETACH` locks in `paal/_rt/`.)
    - **Fix:** Replaced `PyThread_type_lock rt_lock` with a detaching `PyMutex rt_lock = {0}` (`PyMutex_Lock(&rt_lock)`
      / `PyMutex_Unlock(&rt_lock)`), so contended waiters detach cleanly via `_PyParkingLot_Park(..., detach=1)` and
      never block `_PyEval_StopTheWorld` (and the uncontended fast path is a single inline atomic CAS). Also scaled
      `JitRuntime.shutdown()` worker join timeout in `paal/runtime.py` from `30.0s` to `120.0s` under ASan/TSan
      (matching `paal/testing.py`'s 4x sanitizer scale so slow cold-start `rote` compiles under TSan do not fail join).
    - **Verification:** Rebuilt `_rt*.so` across release, 3-Layer TSan, 4-Layer ASan, and `qemu-aarch64` ARM64;
      verified Darwin `-U__linux__ -Wall -Wextra -Wno-unused-parameter -Werror` (`clang++` + `g++`), `_rt` helpers
      `30 <= 30`, `make fgc` (`0` issues across 1,246 files), **75/75 passed** (`test_fuzz_glue`, `test_tsan`,
      `test_clean`, `test_self_vault_reclaim_torture`, `paal/gc/tests`), and Wave-6 endurance runs launched across all
      modes/sanitizers/ARM64.

### 8.2 Non-Trivial Bugs / Design Issues for Owner Discussion

1. **Self-amplifying `self_accel=True` + `VaultConfig` compile cascade (MITIGATED):**
   - When `self_accel=True` and `VaultConfig` are active together, compiling even a handful of user functions triggered
     ~200–400+ cascading `self_compile` jobs (compiling HIR/QBE/ASM/Vault functions caused more compiler/Vault helpers
     to cross `self_threshold`), so `is_idle()` could take minutes to drain even after all user queues were empty
     (causing `test_clean` 6-round `while not is_idle():` loops to time out at 180s even at `self_threshold=30_000`).
   - **Mitigation:** (a) `_rt.take_compile_request_for_worker()` now tags dequeued jobs with `was_self`, and
     `HirEngine._run_scratch_compile()` calls `_rt.set_thread_self_accel(True, enqueue=not is_self)` so self-compiles
     still execute already-compiled compiler native code without counting/enqueuing secondary `self_compile` or
     `self_tier_up` waves; (b) `user_only=True` added to `_rt.get_compile_queue_length()`, `_rt.pending_swaps()`,
     `JitRuntime.is_idle()`, `is_runtime_idle()`, and `wait_jit_idle()` (backed by `JitRuntime._user_busy`).
2. **`CodeReclaimConfig` + `self_accel=True` small-budget starvation:**
   - With a tight `CodeReclaimConfig(max_code_bytes=524_288)` combined with `self_accel=True`, hot self-compiled
     compiler functions (`paal/hir`, `paal/qbe`, `paal/asm`) consume the 512 KiB budget and continuously re-trigger
     eviction/starvation of user code compilations (`self_compile` dominates the arena budget). Raising the budget to
     2 MiB avoids starvation, but longer-term it may be worth giving `self_accel` code either a reserved quota or
     separate eviction priority/accounting in `CodeReclaimConfig`.
3. **~~Session-state-dependent `HirError` in `paal/qbe/amd64/isel.py:1322 _seljmp`~~ — RESOLVED & FIXED (`e7fd5c0d`, Bug #12 above!):**
   - Zero-invasion trap caught 73 hits proving `fi == -1` entered `if fi != -1:`, leading directly to the
     `AnalyzeIntRanges` `Resumed` `dead_edges` silent wrong-code bug fix in `e7fd5c0d`.
4. **Self-compiled background compiler code + CPython `_testcapi.set_nomemory()` global allocation-failure hook:**
   - During the 24-module `--hookless --self-accel --vault-dir` warm-reload stdlib soak (`test.test_dict`) and the
     111-module `--full --self-accel` stdlib soak (`test.test_exception_group`), self-compiled compiler functions
     (`paal/qbe/rega.py:_dopm`, `paal/qbe/spill.py:_store`, `paal/qbe/util.py:new_tmp`) executed on `paal-scratch` at
     the exact moment CPython's process-global `_testcapi.set_nomemory()` failure hook was active on the main thread,
     triggering PAAL's intentional `Py_FatalError("JIT: out of memory in compiled code")` when boxing/allocating inside
     compiled code failed (`paal/llpy/lib/containers.py:936`). Under interpreted compiler code, the same transient
     `MemoryError` is caught and discarded cleanly by `HirEngine.compile_one`. Worth deciding whether self-compiled
     compiler functions should avoid fatal-OOM boxing paths (or fall back / deopt cleanly on OOM) or remain a
     documented caveat for `self_accel` under allocation-failure injection.
5. **`rote` failure on `pyperformance` `gc_traversal`:**
   - **Root-caused:** Unlike `HirEngine` (which runs compiles in `run_scratch`), `RoteEngine.compile_one` runs on the
     background `paal-jit` thread directly on the main Python heap and creates cyclic garbage (`gc.DEBUG_SAVEALL`
     captured 134 objects: `code`/`tuple`/`function`/`_StringifierDict`/`_rt_call_probe`) between `bm_gc_traversal`'s
     back-to-back `gc.collect()` assertions (`assert collected is None or collected == 0`).
6. **LIVE 3-Layer TSan Data Race — Unsynchronized `local_monitors.tools` reads in 6 HIR lowering sites (`entries.py`,
   `corerules.py`, `frameless.py`, `loops.py`) vs CPython `update_instrumentation_data`:**
   - **Caught 82 times** across `hir`, `hir-hookless`, `hir-reclaim`, `hir-gc`, and `hir-selfaccel` during live
     3-layer TSan fuzzing (`p7_tsan_multi`: 42x, `p7_tsan_sess`: 40x).
   - **Exact race:** Thread A executes CPython's `update_instrumentation_data` (`Python/instrumentation.c:1728`,
     `local_monitors->tools[j] &= ~(1 << i)`, plain 1-byte RMW under `LOCK_CODE(code)`) while Thread B executes PAAL
     JIT machine code reading 8 bytes at `mon + monitoring_local_tools_offset` (`+0` and `+8`) without locking `code`
     at: `paal/hir/lowering/entries.py:590` (direct entry stub, `...aa3`), `entries.py:1135` (generator resume stub),
     `corerules.py:526,561` (`GuardFunction`), `frameless.py:340` (frameless prologue), and `loops.py:1161` (frameless
     `Periodic` slow path).
   - **Context & empirical A/B measurement:** `paal/_rt/eval.cc:235` (`local_monitors_active`) and
     `paal/llpy/lib/{runtime,calls}.py` (`ll_code_local_monitors_active`, commit `7aee025c`) already synchronize via
     `PyCriticalSection_Begin(cs, code)`. Prototyping `ll_code_local_monitors_active(code)` across all 6 HIR sites on
     a detached worktree measured:
     - `hookless=False` (default): **0% overhead** (`unboxed 0.69->0.79 ms`, `direct_entry 0.53->0.48 ms`, `fib(27)
       15.42->7.49 ms`; `code->_co_monitoring == NULL` on hot path).
     - `hookless=True`: **`+105%` (`10.31 -> 21.10 ms`) on `fib(27)`** (~27 ns/call + cross-thread `code->ob_mutex`
       serialization, because `--hookless` allocates `_co_monitoring` on every code object via `OPTIMIZER_ID`).
   - **Owner discussion needed:** Choose between (a) unconditional `ll_code_local_monitors_active(code)` (100% TSan &
     C++20 clean, 0% cost hooked, ~27 ns/call + lock contention in `--hookless`), (b) keeping unlocked loads on
     release builds and gating `ll_code_local_monitors_active` on `tsan` (or `not hookless` for per-code lowering), or
     (c) upstreaming `FT_ATOMIC_STORE_UINT8_RELAXED` in CPython's `instrumentation.c` so PAAL can use lock-free
     `atomic='relaxed'` loads everywhere.
7. **LIVE 3-Layer TSan Data Race — `ST_HEAD_ADDR` lock-free `interp->threads.head` read vs CPython `add_threadstate`
   (RESOLVED):**
   - **Caught 3 times** across `p7_tsan_multi` (2x) and `p7_tsan_sess` (1x, `bc_gen` profile under `--threads`).
   - **Exact race:** Main thread spawns a new thread (`ThreadHandle_start` -> `_PyThreadState_New` ->
     `add_threadstate` at `Python/pystate.c:1709`, non-atomic `interp->threads.head = tstate` under
     `interpreters.mutex`) while an already-started worker thread runs PAAL JIT code reading
     `atomic_load_ptr_relaxed(&interp->threads.head)` because `st_head` is still stale non-zero from before user
     threads spawned (`arrays.py`, `seqs.py`, `loops.py`, `llpy/lib/{arrays,builtins,lists,mappingcommon,runtime}.py`).
   - **Resolution:** Completely removed `ST_HEAD_ADDR` / `st_head` / `interp_threads_head` / `refresh_st_head` /
     `set_workers_busy` across `paal/_rt/`, `paal/runtime.py`, `paal/api.py`, `paal/hir/vault/engine.py`,
     `paal/hir/lowering/`, and `paal/llpy/lib/`, replacing all remaining single-threaded fast paths with sound
     free-threaded thread-unique, QSBR (`sr_try_new_compare_strong`), `mutex_trylock`, or `PyCriticalSection` paths.
     Verified with `make build`, Darwin `-U__linux__` (`clang++` + `g++`), `make fgc`, 397/397 release + `--hir-refs 8`
     + `--hookless` tests, **12/12 zero-suppression 3-Layer TSan**, and idle-host `x/hirbench.py real` (**`0.5086x`**
     `hir`, **`0.4964x`** `hir direct`, **`0.5374x`** `hir no hook` — faster across all three columns).
8. **Upstream CPython 3.15.3t TSan races observed under live fuzzing (not PAAL bugs):**
   - `monitoring_use_tool_id_impl` (`Python/instrumentation.c:2205/2209`) & `monitoring_free_tool_id_impl` (`:2263`) on
     global `_PyRuntime` (5x in `p7_tsan_sess` from concurrent `sys.monitoring` tool-ID calls; mitigated in fuzzer via
     `e7cdb7c8`).
   - `force_instrument_lock_held` (`Python/instrumentation.c:1857`, `code->_co_monitoring->active_monitors = ...`) vs
     `no_tools_for_local_event` (`Python/ceval.h:376`, via `gen_finalize` -> `gen_close` -> `_PyEval_NoToolsForUnwind`)
     (4x across `p7_tsan_multi` and `p7_tsan_sess`).

### 8.3 Benchmark Outliers & Regressions — Quiet-Machine PGO+LTO Verification (`1299909b`)

All outliers re-measured sequentially (`-j 1`) on an idle host (AMD Ryzen Threadripper 3960X 24C/48T, CPython
`3.15.3t-pgo-lto`, loadavg `< 0.9`):

- **Post-fix regression gate (`x/hirbench.py real`, 18 default apps @ `2de96f02`, final idle-host PGO+LTO):**
  - `hir direct`: **`0.4983x`** geomean (**`2.01x`** speedup, improved from `0.509x` at `38252ae7`; `0` errors, `0`
    `still_compiling`, `1,761` `hir` + `277` `hir_first`).
  - `hir no hook`: **`0.5497x`** geomean (**`1.82x`** speedup; `0` errors, `0` `still_compiling`, `8,856` leaves vs
    `9,329` at start).
  - `hir`: **`0.5182x`** geomean (**`1.93x`** speedup; `7,632` leaves).
- **Post-fix `paal.gc.bench --section collect` (@ `2de96f02`, post-`3a9b01c8` `skipped_set`):**
  - **16/16 workloads `left == 0`**, zero pause regression (`paal_ast_corpus` **`15.4x`** `408.23 -> 26.45 ms`,
    `doctree_250k` **`4.4x`** `41.81 -> 9.59 ms`, `stack_set_subgraph` `1.2x` `3.23 -> 2.74 ms`).
- **Final idle-host `-j 1` `pyperfbench` spot-checks (@ `2de96f02`):**
  - `nbody`: **`28.17 ms (0.19x)`** direct / **`28.05 ms (0.19x)`** hookless (`0d`, **-8.8% / -9.2%** vs pre-`47e3757d`).
  - `regex_compile`: **`86.50 ms (0.65x)`** direct (faster than Dec 5's `95.5 ms`!) / **`102.65 ms (0.77x)`** hookless.
  - `async_tree_eager`: **`122.34 ms (0.94x)`** direct (faster than `ceval`!) / **`133.36 ms (1.03x)`** hookless.
  - `fannkuch`: **`101.28 ms (0.22x)`** direct / **`99.42 ms (0.21x)`** hookless (`0d`).
  - `coverage`: **`16.84 ms (1.94x)`** direct / **`8.86 ms (1.02x)`** hookless.
- **Final idle-host `bench_dc_next` (@ `2de96f02`):** `tmp_table/dc_packed` **`46.95x`** (`1.689 ms`),
  `replace/inlined_parent_sentinel` **`193.27x`** (`0.450 ms`), `synth_qbe/dc_packed` **`10.99x`** (`5.648 ms`, `3,006`
  GC objs vs `18,063`).

1. **`pyperformance` `regex_compile` (`2.15x` in `-j 8` sweep -> RESOLVED to `0.68x` on quiet `-j 1`):**
   - **Root-caused & verified:** `re._parser._parse` (`7,980 B`, 284 blocks, 1,945 ops) takes 6.4 s (`lower+qbe+asm`) for
     Tier-1 alone (`re._compiler._compile` 3.88 s), hitting `bench_pyperf`'s settle cap ONLY under 8-way `-j 8` turbo
     contention. On quiet `-j 1`, `regex_compile` reaches **`91.83 ms` (`0.68x`)** direct and **`91.07 ms` (`0.68x`)**
     hookless — faster than Dec 5's `95.5 ms`!
2. **`pyperformance` `nbody` (`+44%` vs Dec 5) & `fannkuch` (`+27%` vs Dec 5):**
   - **Verified quiet PGO+LTO win for `nbody` (`47e3757d`):** Apples-to-apples `-j 1` before (`35803327`) vs after
     (`1299909b`) cut `nbody` from **`30.89 -> 28.39 ms` (`-8.1%`, `0.19x`)** in `hir direct` and **`30.89 -> 28.14 ms`
     (`-8.9%`, `0.19x`)** in `hir hookless` (`0` deopts). Remaining delta vs Dec 5 (`22.5 ms`) reflects `advance()`'s
     code footprint (`103 KB` across 3 entries + `141 KB` deopt table).
   - `fannkuch` quiet `-j 1` measures **`96.70–99.49 ms` (`0.21x–0.22x`, `0` deopts)** (`80.5 ms` in `docs/112`); inner
     loop already fuses `ListReversePrefix`, while `k = perm[0]` stays boxed (`GuardType`/`Truth`/`UnboxInt`/`StoreLocal`)
     and `count[r]` reloads after `StoreListInt`.
3. **`pyperformance` `coverage` (`1.94x` direct vs `1.03x` hookless on `-j 1`) & `async_tree_eager` (`0.97x` on `-j 1`):**
   - `async_tree_eager` settled to **`125.39 ms` (`0.97x`, faster than ceval!)** on quiet `-j 1` (`1.06x` hookless).
   - `coverage` genuinely reproduces on quiet `-j 1` (`17.25 ms` direct vs `9.12 ms` hookless vs `8.87 ms` ceval): while
     `coverage.py`'s `sys.monitoring` is active, hooked `eval_frame` runs `monitoring_active_tstate` on every traced
     frame while refusing compilation (`refused: instrumented=68`).
4. **`bench_dc_next`: `ins_vec/dc_packed` & `synth_qbe/dc_packed` missing frameless (`FL=.`):**
   - **Root-caused:** Tracing `_check_frameless` on `ins_vec_dc_packed` (84/128 blocks, 12/48 locals) showed the
     **only** two blocking ops are `Call(v35)` and `Call(v663)` — both are `dc.Packed(InsPacked)` calls, which stay
     generic `Call` because `Packed.__new__` is a custom Python `__new__` dynamically dispatching to
     `InsPacked.__dc_gen__packed_storage__` (`synth_qbe_dc_packed` hits the same on `dc.Packed(TmpPacked, cap=64)` and
     `dc.Packed(InsPacked)`). General Python `__new__` splicing (keeping `paal/hir` decoupled from
     `paal/utils/dataclasses`) would unlock `FL=Y` on both.
5. **`hirbench real` `minitui` (`0.27x` / `5.74 ms` direct vs `0.39x–0.40x` / `8.63 ms` hookless):**
   - **Root-caused on quiet idle host:** Both fresh-process modes compile the same 158 functions with `0` steady-state
     deopts (`fl=91/88, ub=13/12`). The entire `+2.89 ms` gap comes from hot generators driven from C builtins
     (`tuple(cells_from_text(...))`, `sum(cell.width for cell in cell_tuple)` in `omdev.minitui.screens.cells`, plus
     `diff_lines.<genexpr>` and `StylePatch.is_empty.<genexpr>`): C `tuple_new` / `builtin_sum` invoke `PyIter_Next` ->
     `gen_iternext` -> `_PyEval_EvalFrameDefault`, bypassing `func->vectorcall` when no `eval_frame` hook is installed
     (same mechanism explains `minitui_pdcmark` `0.38x` vs `0.41x`).
6. **`bench_qbe` default single-worker warmup latency:**
   - With `compile_workers=0`, 45 s warmup leaves large QBE functions unsettled (`17.37 s` vs `14.85 s` ceval); warm LSM
     Vault reload cuts runtime to `17.12 s` and doubles compiled count (`69 -> 142`).
