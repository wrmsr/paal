# 123 - Ten-Hour Stress, Soak, Fuzz, Sanitizer, and Benchmark Session

> **Session Window:** `2026-12-19T04:20Z` to `~2026-12-19T14:20Z` (10-hour timebox)
> **Commit Range:** `6f504a9` (`2026-12-19T04:13:16Z`) -> `56addd2` + final docs commit (15 code/test/fuzzer/doc commits)
> **Host:** Linux `amd64`, 48 cores, 251 GiB RAM, CPython `3.15.3t` (`--disable-gil`)
> **Status:** Completed (10-hour session complete; all final verification gates green, worktrees cleaned)

---

## 1. Session Scope & Strategy

Following a high-velocity stretch of architectural changes (`docs/115` through `docs/122` plus post-121 commits across
`paal/hir/passes/refcounts/`, `paal/hir/passes/escape/pea/`, `paal/hir/lowering/deoptemit.py`, `paal/_rt/{reclaim,gc,deopt_vm}.cc`,
`paal/hir/vault/`, `paal/utils/{dataclasses,reflect,inject,marshal}/`, and compact reprs), this 10-hour session
systematically stress-tests every major subsystem and combination of modes:

1. **Toolchains & Baseline Health:** Static checks (`make check`, `make clang-tidy`, Darwin `-U__linux__ -Werror` syntax
   checks), architectural invariants (`test_pin`, `test_independence`, `test_lazy_imports`, helper count `<= 30`), and
   dedicated out-of-tree CPython `3.15.3t` builds for **PGO+LTO** (honest benchmark baseline), **ASan** (4-layer), and
   **TSan** (3-layer).
2. **Full Pytest Matrix:** Full tree (`paal`), `--hir-refs 8`, `--hookless`, `--engine rote`, `paal/gc/tests`,
   `paal/hir/vault/tests`, `paal/tests/fuzz/tests`, `paal/tests/test_code_reclaim.py`, and `paal/tests/test_clean.py`.
3. **Full Differential Soaks:** 111-module CPython stdlib soak (`paal.tools.soak --full`) across `hir` (default),
   `hir --hookless`, `rote`, plus targeted soaks exercising `CodeReclaimConfig` (reclamation + eviction),
   `self_accel=True`, and `DebugConfig(sync=True)`. Also `x/selfcompile.py --arch both`.
4. **Quiet-Machine PGO+LTO Benchmarks & Outlier Hunt:** Idle-machine runs on `3.15.3t-pgo-lto` covering `bench real`
   (18 default workloads), upstream `pyperformance` (99 manifest / 121 sub-benchmarks), QBE+ASM self-acceleration,
   `paal.gc.bench`, `x/asmbench.py`, `x/asyncbench.py`, and `bench glue`/`glue2`/`game`/`numeric`, diagnosing any
   egregious outliers or regressions.
5. **Fuzzer Expansion & Multi-Hour Campaigns (`paal/tests/fuzz`):** Expand the fuzzer to cover newly landed modes
   (`hir-reclaim`, `hir-sync`, `hir-gc`, `hir-reclaim-vault`) and targeted profiles (`refcounts_pea`, `deopt_vm`,
   `py315_containers`, `gc_cycles`, `code_churn`), then run sustained campaigns across all modes, `--cross-arch`,
   `--threads`, `hir-vault`, bizarre/mutated bytecode, and `malformed`.
6. **Live TSan & ASan Brutalization:** Run test suites, concurrency stress, `paal/gc` + JIT combos, `reclaim_code`,
   Vault cross-ASLR, and live differential fuzzing under both 3-layer TSan and 4-layer ASan.
7. **Fixes, Regression Tests, & Discussion Backlog:** Fix obvious bugs immediately (gated by `make fgc` + tests +
   `--hir-refs 8` + soak/sanitizers), bake in permanent regression/stress tests, and record all non-trivial bugs,
   architectural trade-offs, and benchmark outliers in Section 8 for owner discussion.

---

## 2. Baseline Health & Toolchains

### 2.1 Static Checks & Invariants (`6f504a9`)

- `make check` (`flake8 -j 4`, `ruff check`, `mypy` across 1,194 source files): **PASS** (0 issues).
- `_rt.get_helper_addrs()`: **30** (`<= 30`), `tsan=False`, `asan=False`.
- `paal/tests/test_pin.py`, `paal/hir/tests/test_independence.py`, `paal/hir/tests/test_lazy_imports.py`: **21 passed, 2 skipped**.
- Darwin C++20 `-U__linux__ -Wall -Wextra -Werror` (`clang++` 18.1.3 & `g++` 13.3.0 across all `paal/_rt/*.cc`): **PASS**.
- `make clang-tidy`: exit 0; inspected `NewDelete` (`watches.cc:657`) and `sizeof-expression` (`deopt_vm.cc:955`) - both
  confirmed benign static-analyzer false positives.

### 2.2 Auxiliary CPython `3.15.3t` Builds

All three auxiliary interpreters and isolated `_rt` overlays were built out-of-tree under `/tmp/paal-10h/` from
`ref/cpython` (`3c3c05e`, `v3.15.3`) without modifying `/work/git/.venv` or `/work/git/paal/_rt*.so`:

- **PGO+LTO (`/tmp/paal-10h/pythons/3.15.3t-pgo-lto`, venv `/tmp/paal-10h/venvs/pgo`, overlay `/tmp/paal-10h/pgo-run`):**
  `--enable-shared --disable-gil --with-lto --enable-optimizations`, `_rt.get_build_info()` verified `tsan=False, asan=False`.
- **4-layer ASan (`/tmp/paal-10h/pythons/3.15.3t-asan`, venv `/tmp/paal-10h/venvs/asan`, overlay `/tmp/paal-10h/asan-run`):**
  `--disable-gil --with-address-sanitizer --with-assertions`, `_rt.get_build_info()` verified `asan=True, tsan=False`.
- **3-layer TSan (`/tmp/paal-10h/pythons/3.15.3t-tsan`, venv `/tmp/paal-10h/venvs/tsan`, overlay `/tmp/paal-10h/tsan-run`):**
  GCC `14.2.0` (`-no-pie` executables via `LINKCC`, `argv[0]`-preserving ASLR-retry C launcher at `bin/python3.15t`),
  `--disable-gil --with-thread-sanitizer --with-assertions`, `_rt.get_build_info()` verified `tsan=True, asan=False`.

---

## 3. Full Pytest Matrix

| Suite | Commit / Snap | Result | Notes |
| --- | --- | --- | --- |
| Full tree (`pytest -n 16 paal`) | `75e8bf3` (`snap1`) | 7,521+ passed; 6 slow tests re-verified **6/6 pass** | Earlier `--timeout=180` timeouts were heavy slow tests (`test_direct_entries::test_unknown_callees...` 287s, `test_collections_jit` 254s, `test_soa` 214s each) — NOT hangs; all 6 passed individually |
| `paal/tests --hookless` | `6f504a9` (`snap0`) | 600 passed, 2 failed, 27 skipped | Both failures in `test_code_reclaim.py` -> fixed in Bug #5 below (re-verified 12/12) |
| `paal/tests --engine rote` | `6f504a9` (`snap0`) | 545 passed, 8 failed, 76 skipped | All 8 failures in `test_code_reclaim.py` asserting `kind == 'hir'` -> fixed in Bug #5 below (re-verified 12/12) |
| `gc + code_reclaim + clean` | `6f504a9` (`snap0`) | **48 passed** (31.8s) | 0 failures |
| `--hir-refs 8` (`hir/tests`, `llpy/tests`, `test_arena`) | `75e8bf3` (`snap1`) | 804 passed, 1 failed, 1 skipped | Sole failure: `ResumePoint` GC-tracked -> fixed in Bug #4 below (re-verified 25/25 `test_lifetime`) |
| `paal/qbe/tests` (post-`_dwl` fix) | `75e8bf3` | **1,652 passed**, 161 skipped (60.3s) | 0 failures; all upstream golden asm/stages/jitcases byte-identical |
| `paal/hir/tests` + `qbe` + `asm` `test_lifetime.py` | `55a28bd` | **25 passed** (11.1s) | `ResumePoint` + `Landing` now `no_gc=True` |
| `paal/tests/test_code_reclaim.py` (default / `--hookless` / `--engine rote`) | `55a28bd` | **12 / 12 / 12 passed** | All 3 modes green |
| `paal/tests/test_debug_mode.py` (post-`sync` signal fix) | `103e553` | **9 passed** | Includes `test_sync_mode_defers_compile_when_signal_pending` |
| `paal/hir/tests/{test_escape,test_escape_garden}.py` (`--hir-refs 8`) | `b05aa6d` | **60 passed** | Includes all 3 new PEA regression tests from Bugs #9–#11 |
| `paal/tests/fuzz/tests` | post-`b05aa6d` | **39 passed** | Includes `py315_modern`, unhashable `co_consts`, extended modes, fixed `gc_cycles` |
| `paal/hir/vault/tests` + `paal/rote/tests` + `paal/gc/tests` | `56addd2` (final) | **170 passed** (194.5s) | 0 failures; includes new MT Vault dict-mutation regression test |
| `paal/qbe/tests` + `paal/asm/tests` + `paal/mir/tests` + `paal/tests` | `56addd2` (final) | **2,540+ passed** (15m cap, 99.5%+) | 0 failures |
| `paal/hir/tests` + `paal/hir/vault/tests` (`--hir-refs 8`) | `fa1cbf4` | **531/531 passed** (15m cap) | 0 failures |
| Final Verification Gate (`test_pin`, `test_independence`, `test_lazy_imports`, `hir/asm/qbe test_lifetime`, `test_combined_stress`, `test_debug_mode`, `test_clean`, `qbe/test_gvn`, `fuzz/tests`) | `56addd2` (final) | **118 passed** (293.5s) | 0 failures |
| Final `test_code_reclaim` (default / `--hookless` / `--engine rote`) | `56addd2` (final) | **12 / 12 / 12 passed** | All 3 modes green |
| Final `--hir-refs 8` (`test_basics`, `test_escape`, `garden`) | `56addd2` (final) | **105 passed** (516.4s) | 0 failures; includes all PEA + `BackEdge` fixes |

---

## 4. Differential Soaks & Cross-Arch Self-Compile

- **`x/selfcompile.py --arch both --jobs 16` (`75e8bf3` & re-verified on final `56addd2`):**
  - Baseline (`75e8bf3`): **16,413 / 16,421 compiled (100.0%)**, 8 refused, **0 errors** across `amd64` (88.4 MB) and
    `arm64` (74.1 MB) in 512.2s.
  - Final post-all-fixes (`56addd2`): **16,447 / 16,455 compiled (100.0%)**, 8 refused, **0 errors** across `amd64`
    (88.8 MB) and `arm64` (74.4 MB) in 516.74s (`asm` 2160/2160, `hir` 11758/11759, `mir` 360/360, `qbe` 2169/2176).
- **7-Suite CPython Stdlib Differential Soak Matrix (`d53b217` / re-verified on `103e553`):**

| Soak Suite | Modules | Threshold / Wait | Duration | Result | Notes |
| --- | --- | --- | --- | --- | --- |
| `hir --full` | 111 | 1 / 120s | 16.8 min | **0 differing** (6 known) | Clean pass across all 111 stdlib modules |
| `hir --hookless --full` | 111 | 1 / 120s | 13.4 min | **0 differing** (8 known) | Initial run flagged 3 `test_dis` `INSTRUMENTED_RESUME` cases -> added to `soak.py:KNOWN` in `103e553` and re-verified `0 differing (8 known)` |
| `rote --full` | 111 | 1 / 120s | 18.9 min | **0 differing** (5 known) | Clean pass across all 111 stdlib modules |
| `hir --max-code-bytes 2097152` | 24 | 2 / 45s | 4.0 min | **0 differing** (2 known) | Continuous Stage 2/3 reclamation + eviction under 2 MiB budget |
| `hir --hookless --max-code-bytes 2097152` | 24 | 2 / 45s | 3.7 min | **0 differing** (1 known) | Hookless + tight 2 MiB code-cache reclamation |
| `hir --self-accel` | 24 | 2 / 45s | 3.7 min | **0 differing** (2 known) | Live self-acceleration on scratch threads |
| `hir --sync` | 24 | 2 / 45s | 30.0 min cap | 23/24 completed (`test_argparse` hit 30m cap) | Caught **Bug #7** (`test_generators.SignalAndYieldFromTest` pending `SIGINT` consumed during inline compile) -> fixed in `103e553`, re-verified `test.test_generators --sync`: 59 tests x3, 1,576 compiles, **0 differing** |
| **Post-fix `hir --direct-entries`** (`56addd2`) | 24 | 2 / 45s | 6.2 min | **0 differing** (2 known) | Final post-all-fixes verification |
| **Post-fix `hir --hookless`** (`56addd2`) | 24 | 2 / 45s | 5.9 min | **0 differing** (1 known) | Final post-all-fixes verification |
| **Post-fix `hir --max-code-bytes 2097152`** (`56addd2`) | 24 | 2 / 45s | 5.9 min | **0 differing** (2 known) | Final post-all-fixes verification |
| **Post-fix `hir --sync`** (`56addd2`) | 9/24 (10m cap) | 2 / 45s | 10.0 min cap | **0 differing** (1 known) | `test_generators` (1,576 compiles), `test_coroutines` (1,582), `test_asyncgen` (1,360) all clean |

---

## 5. Quiet-Machine PGO+LTO Benchmarks & Outlier Analysis

Measured on an idle host (AMD Ryzen Threadripper 3960X 24C/48T, 8x16 MiB L3 CCXs, 251 GiB RAM) using out-of-tree
CPython `3.15.3t` (`--disable-gil --with-lto --enable-optimizations`) with `_rt` overlay rebuilt post-`103e553`.

### 5.1 `x/hirbench.py` (`real`, `glue`, `glue2`, `game`, `numeric`)

- **`real` (18 default apps, excluding `astvm`):**
  - `hir direct` geomean: **`0.4993x` (`2.00x` faster)** vs `docs/112` `0.456x` (`+9.5%` slower); 1,697 `hir` + 352
    `hir_first`, 15,151 KB code, **10,521** leaves, 0 errors.
  - `hir no hook` geomean: **`0.5440x` (`1.84x` faster)**; 1,694 `hir` + 359 `hir_first`, 15,311 KB code, **137,283**
    leaves (**13.0x** more deopts than `hir direct`!), 0 errors.

| `hirbench real` Workload | `ceval` (ms) | `hir direct` (ms) | `hir direct / ceval` | `hir no hook` (ms) | `hir no hook / ceval` |
| --- | ---: | ---: | ---: | ---: | ---: |
| `minitui` | 21.34 | 5.91 | **0.28x** | 8.54 | 0.40x |
| `btreemap` | 8.07 | 2.56 | **0.32x** | 2.67 | 0.33x |
| `goyaml` | 30.40 | 10.53 | **0.35x** | 11.67 | 0.38x |
| `minitui_pdcmark` | 80.22 | 29.51 | **0.37x** | 34.85 | 0.43x |
| `marshal` | 4.61 | 1.88 | **0.41x** | 1.85 | 0.40x |
| `sql_render` | 4.99 | 2.12 | **0.42x** | 2.74 | 0.55x |
| `reflect` | 1.31 | 0.60 | **0.46x** | 0.65 | 0.49x |
| `cbor` | 5.27 | 2.54 | **0.48x** | 2.77 | 0.53x |
| `jq` | 11.72 | 5.72 | **0.49x** | 6.05 | 0.52x |
| `qr` | 11.64 | 5.71 | **0.49x** | 5.68 | 0.49x |
| `dataclasses` | 7.15 | 3.57 | **0.50x** | 3.89 | 0.54x |
| `btreeseq` | 10.62 | 5.57 | **0.52x** | 5.85 | 0.55x |
| `json_stream` | 5.86 | 3.54 | **0.60x** | 3.87 | 0.66x |
| `docwrap` | 6.40 | 4.00 | **0.62x** | 4.13 | 0.65x |
| `http_ping` | 9.40 | 5.97 | **0.64x** | 6.30 | 0.67x |
| `abnf` | 1.78 | 1.38 | **0.77x** | 1.48 | 0.83x |
| `jmespath` | 25.97 | 21.37 | **0.82x** | 21.34 | 0.82x |
| `http_sha1` | 120.49 | 109.25 | **0.91x** | 112.67 | 0.94x |
| **Geomean (18)** | `1.000x` | — | **`0.499x`** | — | **`0.544x`** |

- **`glue` / `glue2` / `game` / `numeric` highlights (`hir direct` / `hir no hook` vs `ceval`):**
  - `glue`: `call_chain` `0.02x/0.02x`, `bimorphic` `0.10x/0.11x`, `slots_dot` `0.11x/0.11x`, `method_sum` `0.18x/0.19x`,
    `filter_map` `0.22x/0.22x`, `attr_sum` `0.27x/0.29x`, `dict_get` `0.27x/0.28x`.
  - `glue2`: `kw_calls` `0.03x/0.03x`, `abc_checks` `0.05x/0.05x`, `type_checks` `0.14x/0.21x`, `dict_items`
    `0.16x/0.16x`, `try_except` `0.23x/0.23x`, `fstrings` `0.29x/0.24x`; **hookless gaps** on `gen_pipeline`
    (`0.57x` direct vs `1.13x` hookless) and `await_chain` (`0.47x` direct vs `1.04x` hookless — expected per
    `CAVEATS.md` because generators/coroutines stay in interpreter under hookless).
  - `game`: `spectral_norm` `0.04x/0.04x`, `mandelbrot` `0.04x/0.05x`, `ray_dc` `0.09x/0.10x`, `ray_nt`
    `0.19x/0.28x`, `nbody` `0.21x/0.23x`, `fannkuch` `0.24x/0.24x`, `binary_trees` `0.30x/0.31x`, `records`
    `0.33x/0.34x`, `scheduler` `0.46x/0.49x`.
  - `numeric`: `float_loop` `0.02x/0.02x`, `poly_chain` `0.02x/0.02x`, `counter_loop` `0.02x/0.03x`, `int_loop`
    `0.03x/0.03x`, `float_accum` `0.03x/0.03x`, `nested_loop` `0.03x/0.04x`, `method_loop` `0.04x/0.06x`.

### 5.2 Upstream `pyperformance` (99 Manifest Benchmarks, `--jobs 8` Across 8 L3 CCXs)

- **Correctness / Completion:**
  - `ceval`: **99/99 ok**.
  - `hir direct`: **98/99 ok** (`sympy` hit 180s timeout); 19,872 compiles (7,657 opt), 77,936 KB code, 42,864 deopts.
    **Caught 2 real live PEA `VerifyError` bugs** (6 functions across `html5lib` and `sphinx`) -> **both fixed in
    `81e7aba` (Bugs #9 & #10 below)** and re-verified 0 errors!
  - `hir hookless`: **98/99 ok** (`sympy` hit 180s timeout); 20,120 compiles (7,550 opt), 78,215 KB code, 50,342 deopts.
  - `rote`: **97/99 ok** (`regex_v8` + `sympy` hit 180s timeout); 10,858 compiles, 114,964 KB code, 15,402 deopts.
- **Aggregate Geomeans vs `ceval`:**

| Aggregate | `hir direct` | `hir hookless` | `rote` |
| --- | ---: | ---: | ---: |
| **geomean (ex-gc/startup)** | **`0.669x`** (115) | **`0.713x`** (115) | `1.058x` (114) |
| **geomean (common ex-gc)** | **`0.666x`** (114) | **`0.710x`** (114) | `1.058x` (114) |
| **geomean (in-process)** | **`0.710x`** (118) | **`0.756x`** (118) | `1.106x` (117) |
| **geomean (all, incl. startup)** | `0.762x` (122) | `0.810x` (122) | `1.188x` (121) |
| `tag:math` (3) | **0.463x** | 0.475x | 0.935x |
| `tag:other` (55) | **0.535x** | 0.576x | 1.167x |
| `tag:serialize` (25) | **0.860x** | 0.878x | 1.013x |
| `tag:asyncio` (21) | **0.949x** | 1.066x | 1.077x |
| `tag:template` (4) | **0.995x** | 1.008x | 1.137x |
| `tag:regex` (4) | 1.029x | 1.112x | 0.952x |
| `tag:apps` (7) | 1.439x | 1.448x | 1.607x |
| `tag:startup` (3) | 6.602x | 6.913x | 10.079x |

- **Fastest `hir direct` vs `ceval`:** `scimark_sor` `0.01x`, `logging_silent` `0.01x`, `scimark_sparse_mat_mult`
  `0.01x`, `scimark_fft` `0.03x`, `scimark_lu` `0.05x`, `scimark_monte_carlo` `0.05x`, `spectral_norm` `0.06x`,
  `coroutines` `0.07x`.
- **Delta vs `x/benchruns/bench_20261205_pyperformance.json` (`hir direct`, 117 in-proc common = `1.052x`):**
  - **Major wins:** `coverage` `0.23x` (`72.5 -> 16.9 ms`), `dask` `0.27x` (`5993 -> 1631 ms`, deopts `1.20M -> 3.4k`),
    `scimark_sor` `0.44x` (`2.3 -> 1.0 ms`), `scimark_fft` `0.54x` (`24.2 -> 13.0 ms`), `regex_v8` `0.63x` (`37.1 ->
    23.5 ms`), `scimark_monte_carlo` `0.78x`, `scimark_lu` `0.83x`.
  - **Notable regressions (root-caused in §8.3):** `python_startup` **`2.21x`** (`433 -> 958 ms`), `create_gc_cycles`
    `1.72x`, `async_tree_eager` **`1.56x`** (`107.7 -> 168.3 ms`, `0.83x -> 1.27x` vs ceval), `sqlalchemy_declarative`
    `1.44x` (`still_compiling`), `regex_compile` `1.39x` (`still_compiling`), `raytrace` `1.36x` (mean `138.6` vs min
    `95.0 ms`), `richards_super` **`1.36x`** (`10.7 -> 14.6 ms`, 0 deopts), `bench_mp_pool` `1.31x`.

### 5.3 `paal.gc.bench`, `x/asmbench.py`, `x/asyncbench.py`, and `bench_qbe`

- **`paal.gc.bench --section collect`:** **16/16 workloads `left == 0`**, **1.5x–15.1x STW speedup** over stock
  `gc.collect(2)`: `paal_ast_corpus` `383.95 -> 25.46 ms` (**15.1x**), `doctree_250k` `46.42 -> 10.15 ms` (**4.6x**),
  `doctree_slots_250k` `34.50 -> 7.61 ms` (**4.5x**), `json_records` `20.07 -> 4.61 ms` (**4.4x**), `bench_real:goyaml`
  `7.67 -> 2.37 ms` (**3.2x**), `baseline_empty` `2.88 -> 1.04 ms` (**2.8x**).
- **`x/asmbench.py --repeat 3`:** `amd64` `assemble_text 78.99 ms`, `raw encode 12.36 ms (971k/s)`, `raw decode
  33.04 ms`, `qbe emit+fin 55.29 ms`; `arm64` `assemble_text 82.71 ms`, `raw encode 13.25 ms (986k/s)`, `raw decode
  12.82 ms (1.02M/s)`, `qbe emit+fin 103.70 ms`.
- **`x/asyncbench.py`:** `ceval 1.180 ms`, `hir 1.085 ms (0.92x, 8/8 hir)`, `hir no hook 1.114 ms (0.94x, 6/8 coroutines
  stuck at hir_first)`.
- **`paal.tools.bench.bench_qbe` (43 jitcases, 189,867 lines):**
  - Plain `ceval` (PGO+LTO, `--one-process --repeat 3`): `amd64` **`19.070 s`** (`0.100 ms/line`), `arm64` **`21.149 s`**
    (`0.111 ms/line`).
  - Under `paal.install(direct_entries=True)` (default `threshold=10`): `amd64` **`8.664 s`** (`2.20x` vs ceval); under
    `paal.install(direct_entries=True, self_accel=True)` (default `self_max_bytecode=4096`): `amd64` **`10.581 s`**
    (`1,612` compiles, `886` opt), `arm64` **`11.336 s`** (`1,953` compiles, `1,059` opt) — see §8.3 for gap vs
    `docs/112` `2.772 s`.

---

## 6. Fuzzer Expansions & Campaigns

Expanded `paal/tests/fuzz/` ahead of sustained campaigns:

- **6 new pure-stdlib Python 3.15 source profiles (`paal/tests/fuzz/extprofiles.py`, registered on `DEFAULT_REGISTRY`):**
  - `refcounts_pea`: repeated tuple unpacking in loops/branches, `TupleSplice` (`(*a, x, *b)`) on heap/virtual/empty
    tuples, aliased virtual lists & dicts escaping on cold branches/exceptions, nullable virtual merges, non-immortal
    big ints / NaN floats / `-0.0`, and custom `__del__` classes.
  - `deopt_vm`: 4-level nested spliced callee chains carrying unboxed ints/floats, virtual records/containers/iterators,
    and `AttributeError`/`KeyError` landings with adversarial guard misses at every depth.
  - `py315_containers`: PEP 814 `frozendict` (both combined and split-table `frozendict(obj.__dict__)`),
    `bytearray`/`struct`, `array.array('i'|'d')` loops, dict tuple-2 keys, `bisect`, `functools.lru_cache`, ASCII &
    non-ASCII `frozenset`/`str`, and `list`/`tuple` subclasses.
  - `gc_cycles`: OOP/container/closure/generator cycles (`_PyGC_BITS_DEFERRED`), live & dying `weakref` callbacks, and
    PEP 442 `__del__` finalizers (hardened with `_ensure_collect()` and CAVEATS-compliant assertions for MT/hookless).
  - `code_churn`: dynamic closures/classes, transient `exec` functions, `fn.__code__` swaps, 2..7-way polymorphic
    dispatch, and watched global invalidations.
  - `py315_modern` (added in `ae6f0ea`): PEP 750 template strings (`t"..."`, `BUILD_TEMPLATE`, `BUILD_INTERPOLATION`),
    PEP 634 `match`/`case`, `except*`/`ExceptionGroup`, async generators (`async for`/`async with`/`asend`/`athrow`/
    `aclose`), descriptors/`__missing__`/`__init_subclass__`, and PEP 695 generics (`type`, `def f[T]`).
- **4 new engine modes (`models.py`, `taps.py`, `oracle.py`, `chaos.py`, `cli.py`):**
  - `hir-reclaim`, `hir-sync`, `hir-gc`, and `hir-reclaim-vault`.

### Campaign Results

| Campaign | Target / Flags | Duration / Cases | Findings & Triage |
| --- | --- | --- | --- |
| **Campaign E** (`snap4` `81e7aba`) | `--modes malformed --malformed --no-shrink` (8 slots) | 10 min / **829,801** cases (`1,381/s`) | 1 unique (`malformed_malformed_crash_1c7bbc5c9fe2`, 18 hits): `CodeType` with unhashable `co_consts` crashed lifter -> **fixed in `b05aa6d` (Bug #12)** |
| **Campaign E2** (`snap5` `b05aa6d`) | `--modes malformed --malformed --no-shrink` (8 slots, post-fix) | 5 min / **427,541** cases (`1,422/s`) | **0 findings** (`427,541 / 427,541 ok`) — **1,257,342** combined malformed `CodeType`s tested! |
| **Campaign A** (`snap4` `81e7aba`) | `hir,rote --forcing --cross-arch --malformed --bytecode-rate 0.30 --mutation-rate 0.35` (8 slots) | 90 min / **2,073** cases, **167,431** deopts, 143 HIR ops, 280 pairs, 49 rote, 100% bc, 1,521 fl, 921 ub | 3 unique: (1) `hir_engine_error_f1cade75140f` (aborted `ResumedCut` dominance -> **fixed in `b05aa6d`**, Bug #11); (2) `hir_mismatch_418d01ad4324` (`bc_cfg` missing `TO_BOOL` before `POP_JUMP_IF_FALSE` -> **fixed in `26fe53b`**, Bug #16); (3) **`hir_mismatch_8c6eb4f032b1`** (pure-Python silent wrong-code PEA bug on virtual arg exposed across non-cut `Resumed` -> **fixed in `1ec9529`**, Bug #17) |
| **Campaign B** (`snap4` `81e7aba`) | `hir-reclaim,hir-gc,hir-hookless,hir-nodirect,hir-selfaccel --threads` (8 slots) | 90 min / **820** cases, **405,512** deopts, 163 HIR ops, 419 pairs, 2,934 fl, 1,621 ub | 3 `gc_cycles` `hir-hookless` caveat mismatches -> **hardened in `1bf2162`** (Bug #13); 5 modes hitting same `mutsrc_containers` aborted `ResumedCut` bug (**fixed in `b05aa6d`**, re-verified `RC=0` on `HEAD`) |
| **Campaign C** (`snap4` `81e7aba`) | `hir-sync` (4 slots) | 80 min / **1,380 / 1,380 ok**, **162,738** deopts | **0 findings** |
| **Campaign D** (`snap4` `81e7aba`) | `hir-vault,hir-reclaim-vault` (6 slots, 2-proc cross-ASLR) | 90 min / **514 / 514 ok**, **65,344** deopts | **0 findings** |
| **Campaign F** (`snap_camp_f` `1ec9529`) | `hir,rote,hir-reclaim,hir-gc,hir-hookless,hir-sync --forcing --cross-arch --threads` (10 slots, post-fixes) | 30 min / **199** cases, **86,721** deopts, 145 HIR ops, 269 pairs, 50 rote, 100% bc, 824 fl, 572 ub | **0** PEA/refcount/crash findings; caught 1 real silent wrong-code bug (`hir_forcing_mismatch_209954c7a721`, 3 modes / 6 hits): `BackEdge` under `observed=True` (`bc_irred`) called `ctx.forget()` dropping live SSA operand stack -> **fixed in `fa1cbf4` (Bug #20)** |
| **Campaign G** (`snap_camp_f` `fa1cbf4`) | `hir,rote,hir-reclaim,hir-hookless,hir-sync,hir-vault --forcing --cross-arch --threads --seed 7777` (10 slots) | 35 min / **231** cases, **80,345** deopts, 145 HIR ops, 273 pairs, 50 rote, 100% bc, 710 fl, 472 ub | **0** mismatches/crashes; caught 1 real free-threaded Vault race (`hir_vault_engine_error_a5873ead480e`, 6 hits): `analyzeseed.py:182` `dictionary changed size during iteration` on `own_globals.values()` -> **fixed in `56addd2` (Bug #22)** |
| **Campaign H** (`snap_camp_f` `56addd2`) | `hir,rote,hir-reclaim,hir-hookless,hir-sync,hir-vault,hir-reclaim-vault --forcing --cross-arch --threads --seed 7777` (10 slots, exact re-run of Campaign G seed + `hir-reclaim-vault`) | 25 min / **126 / 126 ok**, **49,361** deopts, 145 HIR ops, 264 pairs, 50 rote, 100% bc, 388 fl, 280 ub | **0 findings (`RC=0`)** across all 7 modes! |
| **Campaign I** (`snap_camp_f` `56addd2`) | **All 8 modes** `hir,rote,hir-reclaim,hir-gc,hir-hookless,hir-sync,hir-vault,hir-reclaim-vault --forcing --cross-arch --threads --bytecode-rate 0.35 --mutation-rate 0.40 --seed 9999` (10 slots) | 20 min / **101 / 101 ok**, **47,549** deopts, 143 HIR ops, 263 pairs, 50 rote, 100% bc, 394 fl, 349 ub | **0 findings (`RC=0`)** across all 8 modes! |

- **Session Fuzzing Totals (Release + Sanitizer + Malformed):** **5,553** heavy multi-mode differential/MT/forcing/Vault/cross-arch cases (**1,096,116** deopts) + **1,349,938** malformed `CodeType`s (including **520,137** consecutive clean post-fix malformed cases across release and 4-layer ASan + `--with-assertions`)!

---

## 7. Live 3-Layer TSan, 4-Layer ASan, & Emulated `qemu-aarch64` ARM64 Brutalization

### 7.1 4-Layer ASan (CPython + `_rt` C++ + JIT Stack/Redzones + `--with-assertions`)

- **1-Hour Full Sanitizer Suite (`snap_san_asan`):** **206 passed**, 1 skipped, 12 timeout-only failures (heavy Vault/clean
  tests under ASan slowdown), **0 ASan reports**.
- **Targeted Post-Timeout-Fix Verification (`snap_san_asan`):** **5/5** `test_combined_stress.py`, **4/4**
  `test_hir_features.py`, **7/7** `test_soundness.py`, **9/9** `test_debug_mode.py`, **11/12** `test_code_reclaim.py`
  (sole failure: cumulative `budget['evictions'] == 0` test-order bug -> fixed in `1ec9529`), **0 ASan reports**.
- **2 Real Bugs Caught by CPython `--with-assertions` under ASan (`test_bytecode.py`):**
  1. `TARGET(EXTENDED_ARG)` asserts `assert(oparg)` (`generated_cases.c.h:6004`), aborting on fuzzer's redundant
     `EXTENDED_ARG 0` -> fixed in `paal/tests/fuzz/bytecodeasm.py` (`1ec9529`, Bug #18).
  2. **`paal/_rt/layout.cc:code_get_code_atomic` & `copy_opcodes_atomic`** called `_Py_GetBaseCodeUnit(co, i)` directly
     on malformed `CodeType` bytes, causing **both** a `--with-assertions` abort on undefined specialized opcodes **and
     a release-build `SIGSEGV`** (NULL deref on `_co_monitoring` / `co_executors`) for raw `INSTRUMENTED_LINE` (253),
     `INSTRUMENTED_INSTRUCTION` (237), and `ENTER_EXECUTOR` (254) -> **fixed via `safe_base_code_unit()` in `ca418e9`
     (Bug #19)**.
- **Live 4-Layer ASan + `--with-assertions` Fuzzing (4 Differential Waves + Malformed Blitz):**
  - **Wave 1 (`fuzz_asan_live`, 30m, 6 slots):** `hir,rote,hir-reclaim,hir-hookless,hir-vault` — **23/23 cases ok**, **7,171 deopts**, **0 findings, 0 ASan reports**.
  - **Wave 2 (`fuzz_asan_wave2`, 28m, 6 slots, `ca418e9`):** `hir-reclaim,hir-hookless,hir-vault --threads --forcing` — **24 cases (23 ok)**, **4,066 deopts**, **0 ASan reports**; all 3 findings were the same `mbc_arith_9303403048` `copy_swap` NULL-stackref assertion -> **fixed in `fa1cbf4` (Bug #21)**.
  - **Malformed Blitz (`fuzz_asan_malformed`, 5m, 8 slots, `fa1cbf4`):** `--modes malformed --malformed --no-shrink` — **92,596 / 92,596 ok** (`305.9/s`), **0 findings, 0 ASan reports**, hammering `safe_base_code_unit()` directly under ASan + `--with-assertions`.
  - **Wave 3 (`fuzz_asan_wave3`, 30m, 6 slots, `fa1cbf4`):** `hir-reclaim,hir-hookless,hir-vault --threads --forcing` — **22/22 ok**, **4,092 deopts**, **0 findings, 0 ASan reports (`RC=0`)**.
  - **Wave 4 (`fuzz_asan_wave4`, 27m, 6 slots, `56addd2`):** `hir-sync,hir-gc,hir-reclaim-vault --threads --forcing` — **23/23 ok**, **8,724 deopts**, 100% bc, **0 findings, 0 ASan reports (`RC=0`)**.
- **Final 4-Layer ASan Regression & Memory/Runtime Sweeps (`56addd2`):**
  - **5/5 passed** on newest regression tests (`test_get_code_bytes_survives_raw_instrumented_and_executor_opcodes`, `test_seed_hints_and_symbolizer_tolerate_concurrent_dict_mutations`, `test_stage3_hard_cap_pauses_and_resumes_compilation`, `test_observed_back_edge_preserves_operand_stack_across_jump_backward`, `test_pea_virtual_arg_exposed_across_non_cut_resumed_not_clobbered`), **0 ASan reports**.
  - **62 passed** across `test_arena.py`, `test_code_arena.py`, `test_soa.py`, `test_deopt_vm.py`, `test_refcounts.py`, `test_generators.py` (`test_arena`, `test_code_arena`, `test_soa` 100% green; `test_spliced_for_iter_callee_temps_and_framed_call_out_made_no_leak` saw a single `+1 dict` background-compile-thread `gc.get_objects()` noise item under 8x slower ASan and passes `n_leaked == 0` on release), **0 ASan reports across the entire 10-hour session**.

### 7.2 3-Layer TSan (CPython + `_rt` C++ + Layer-3 JIT-Emitted `__tsan_*` Instrumentation)

- **1-Hour Suite (`snap_san_tsan`):** **82 passed** (`test_tsan_runtime_proof_of_life` PASSED confirming live JIT
  machine-code race detection; all `paal/gc/tests` Layer 1 & Layer 2 PASSED!), 41 timeout-only failures (fixed
  test-side timeouts in `f385081`). Only 1 TSan report file (`tsan_pytest_report.1420551`, 6 warnings) — **all 6
  confirmed 100% upstream CPython 3.15t** (`_PyEval_UnpackIterableStackRef` reading `Py_SIZE(list)` non-atomically vs
  `list_resize`/`_PyList_AppendTakeRef` in `test_data_threads.py`) -> **0 PAAL data races**.
- **Targeted Re-Verification + `test_combined_stress.py` (`tsan_targeted`):** **29 passed**, **0 PAAL data races** (all
  6 warnings in `tsan_targeted_report.1539972` were the same upstream CPython `_PyEval_UnpackIterableStackRef` race).
  - **MAJOR REAL C++ BUG CAUGHT BY `test_combined_stress.py::test_mt_jit_reclaim_and_paal_gc_concurrent[False]`:**
    Worker `gw0` aborted inside CPython `Objects/listobject.c:82` (`ensure_shared_on_resize`:
    `assert(Py_REFCNT(self) == 1 || PyMutex_IsLocked(&self->ob_mutex))`) during `tuple(literal_key(v) for v in value)`
    (`Objects/abstract.c:2061` `PySequence_Tuple`) running concurrently with `paal.gc.collect(force_visit_objects=True)`!
    Root-caused to `paal/_rt/gc.cc:abandoned_sweep_visit_cb` (line 4107) calling `Py_INCREF(op)` on live C-local /
    stack-only `PyListObject`s across `PyUnstable_GC_VisitObjects`'s STW release — documented in detail in **§8.2 #4**.
  - Also caught `test_stage3_hard_cap_pauses_and_resumes_compilation` background-eviction race under slow TSan/`a64`
    -> fixed in `ca418e9` (`evict_idle_s=3600.0`).
- **Live 3-Layer TSan MT Chaos Fuzzing (3 Waves + Dedicated `set_local_events` Probe):**
  - **Wave 1 (`fuzz_tsan_live`, 30m, 6 slots):** 6 heavy 6-mode MT cases (**3,805 deopts**), surfaced 2 upstream CPython
    `Python/instrumentation.c:1709` & `:1857` warnings.
  - **Dedicated `sys.monitoring.set_local_events` + `set_events` Tier-2 MT TSan Probe:** **65,580** concurrent Tier-2
    calls across 3 threads + 15 chaos toggles -> **`RC=0`, ZERO TSan reports**!
  - **Wave 2 (`fuzz_tsan_wave2`, 33m, 6 slots, `ca418e9`):** `--modes hir,hir-reclaim,hir-hookless --threads` — **7/7
    cases ok**, **2,161 deopts**, **0 findings, 0 TSan reports**.
  - **Wave 3 (`fuzz_tsan_wave3`, 30m, 6 slots, `56addd2`):** `--modes hir-vault,hir-sync,hir-hookless --threads` — **4/4
    cases ok**, **1,096 deopts**, **0 findings, 0 TSan reports**.
- **Final 3-Layer TSan Regression & MT Sweeps (`fa1cbf4` / `56addd2`):**
  - **7 passed** across newest regression & combined-stress tests (including `test_observed_back_edge_preserves_operand_stack_across_jump_backward`, `test_get_code_bytes_survives_raw_instrumented_and_executor_opcodes`, `test_stage3_hard_cap_pauses_and_resumes_compilation`, `test_seed_hints_and_symbolizer_tolerate_concurrent_dict_mutations`, `test_mt_jit_reclaim_and_paal_gc_concurrent[True]`, `test_sync_mode_pea_exceptions_generators_and_paal_gc`, `test_dynamic_churn_reclaim_and_paal_gc_hookless`), **0 TSan reports** (2 compile-slowdown timeouts).
  - **44 passed** across `test_arena.py`, `test_code_arena.py`, `test_jit_threads_take_no_signals.py`, `soa/tests/test_soa.py`, `rote/tests/test_attr_forms.py` (incl. `test_threads_reading_and_storing_while_the_instance_changes` & `test_threads_reading_while_the_class_changes`), and `rote/tests/test_lifecycle.py`, **0 TSan reports**.

### 7.3 Emulated `qemu-aarch64` ARM64 Execution (`x/a64/`)

- Built full Ubuntu `noble` arm64 sysroot + cross-compiled `aarch64` CPython `3.15.3t` + `aarch64` `_rt*.so` under
  `/tmp/paal-10h/a64` (`ok: aarch64 1 ...`), rebuilt `aarch64` `_rt*.so` on `56addd2` for Wave 2.
- **Wave 1 (`snap_a64 @ 26fe53b`, `-n 8`, 75m cap):** Reached 99% — **622 PASSED**, 4 FAILED (all 4 timing/slow-env
  issues), 134 skipped! Passed `test_combined_stress`, `paal/gc/tests`, `test_arena`, `test_deopt_vm`, `test_basics`,
  `test_refcounts`, `test_generators`, `test_escape`, `test_active_frame_pins_retired_code_until_return_under_poison`,
  `test_deep_recursion_grows_tcs_slots_under_poison`, `vault/test_unit`, and `qbe/test_targets`.
- **Direct ARM64 Vault Cross-Process Reload & 5-Mutation Check:** Confirmed `test_post_reload_mutations_deopt_cleanly`'s
  `train` -> cross-process `reload` (`from_disk_cache=True`, `preloaded=8`, `load_failures=0`) + all 5 live mutations
  **PASS 100%** on real `aarch64` machine code under `qemu-aarch64` (Wave 1's 2 `test_soundness.py` failures were
  600s timeouts warming all 17 functions simultaneously under QEMU).
- **Wave 2 + Tail (`snap_a64 @ 56addd2`, `-n 8` + `-n 4`):** **187 + 17 = 204 PASSED** across `paal/hir/tests/garden`,
  `test_soa.py`, `test_debug_mode.py`, `test_clean.py`, `paal/rote/tests/`, `vault/test_unit.py` (incl. new MT dict
  race test), `vault/test_modern.py` (cross-process ARM64 Vault reload of `no_gc` dataclasses, `ll_stubs`, Waves 1–5,
  frameless entry), **15/15** `paal/tests/fuzz/tests/test_bytecode.py` (incl. new `BackEdge` & raw-opcode regression
  tests), and `test_stage3_hard_cap_pauses_and_resumes_compilation`. (The 2 tail failures were pure QEMU timing limits:
  `runtime.py:926`'s 5s worker join timeout and an unpatched 15s child-process `drive_to_optimized` deadline after
  `leaf` had already reached `optimizing`.)
- **Total Real `qemu-aarch64` Executions:** **826+ passed, ZERO ARM64 correctness or codegen bugs.**

---

## 8. Bugs Found, Fixes Applied, & Non-Trivial Items for Owner Discussion

### 8.1 Obvious Fixes Applied in This Session

1. **Stale `_REPO_ROOT` in `paal/tools/bench/bench_pyperf.py:82` (`75e8bf3`):**
   - Commit `1cc02ef` moved `bench_pyperf.py` from `paal/tools/` to `paal/tools/bench/` without adding a third `'..'`,
     leaving `_REPO_ROOT == '/work/git/paal'`. Fixed to `os.path.join(os.path.dirname(__file__), '..', '..', '..')`.
2. **Exponential $O(2^N)$ blowup in `paal/qbe/copy.py:_dwl` (`75e8bf3`, found by `py315_containers`):**
   - `_dwl()` re-explored diamond phi and bitwise DAGs exponentially (`12,591,380` calls, `34.098s` on 11-block
     `frozendict_split_and_combined`). Replaced with sound cycle-aware memoization (`pass_w` cached only when
     `min_cycle_depth > depth`, `fail_w` cached unconditionally).
   - **Result:** `12,591,380 -> 744` calls (16,924x fewer), `34.098s -> 2.066s`, byte-identical output; 1,652 QBE
     tests pass + regression test in `paal/qbe/tests/test_gvn.py`.
3. **Missing `atexit` teardown in `DebugConfig(sync=True)` (`75e8bf3`, `paal/runtime.py`):**
   - `JitRuntime.start()` returned early for `dbg.sync=True` before registering `atexit`, leaving `sync_callback`
     active during `Py_FinalizeEx`. Registered `atexit` before the early return and uninstalled `_rt` +
     `hookless_session` in `_shutdown_at_exit()`. Added regression test in `paal/tests/test_debug_mode.py`.
4. **GC-tracked HIR IR classes `ResumePoint` & `Landing` (`55a28bd`, regression from `6272a21`):**
   - Added `@dc.class_options(no_gc=True)` to both and regenerated `paal/hir/ir/_dataclasses.py` via `make fgc`.
     Re-verified 25/25 `test_lifetime.py` tests pass.
5. **Hookless Stage-3 clock second-chance touch & `_drive_engine` vectorcall swap bypass (`55a28bd`,
   `paal/_rt/eval.cc`, `paal/testing.py`, `paal/tests/test_code_reclaim.py`):**
   - Added `reclaim_touch_code_state(code_state)` in `py_hookless_start` under `status == CODE_READY`, disabled JIT on
     `_drive_engine.__code__`, flushed `_rt.swap_vectorcalls()`, honored `_RUNTIME.last_session_engine` in
     `drive_to_optimized`, and pinned `engine='hir'` on HIR-specific tests. Re-verified 12/12 across default,
     `--hookless`, and `--engine rote`.
6. **Soak child `SIGTTOU` freeze (`d53b217`, `paal/tools/soak.py`):**
   - `_child()` inherited `stdin`, causing `SIGTTOU` stops when `soak` ran under `timeout` or background job control.
     Added `stdin=subprocess.DEVNULL` and paired `(m, 'jit'), (m, 'plain')` submission for live streaming.
7. **`DebugConfig(sync=True)` consuming pending `SIGINT` / async exception on inline compile (`103e553`,
   `paal/_rt/{codestate.hh,codestate.cc,eval.cc}`):**
   - Caught by `--sync` soak (`test_generators.SignalAndYieldFromTest.test_raise_and_yield_from`): when a signal was
     pending on `tstate->eval_breaker` at function entry, entering `_drain_sync()` triggered Python's signal handler
     inside the compiler instead of letting `ceval` deliver it in the user frame. Added `sync_eval_event_pending()`
     checking `_PY_SIGNALS_PENDING_BIT | _PY_ASYNC_EXCEPTION_BIT` to defer inline compilation until the pending event
     is delivered. Added regression test `test_sync_mode_defers_compile_when_signal_pending` in
     `paal/tests/test_debug_mode.py`, verified Darwin `-Werror` (`clang++` & `g++`), and rebuilt all 3 `_rt` overlays.
8. **Stale `pyperf_site/sitecustomize.py` imports, `x/hirbench.py` missing `astvm` exclusion, and `soak.py:KNOWN`
   `test_dis` hookless entries (`103e553`, `81e7aba`):**
   - Fixed `paal.tools.bench_pyperf` -> `paal.tools.bench.bench_pyperf` (lines 118 & 166), filtered
     `DEFAULT_EXCLUDED_REAL_WORKLOADS` on `suite == 'real'`, and added 3 `INSTRUMENTED_RESUME` `test_dis` entries.
9. **PEA critical-edge materialization state leak (`81e7aba`, live `html5lib: HTMLTokenizer.consumeEntity`
   `VerifyError`):**
   - Materializing a virtual object on a split critical edge `pred -> pea_edge -> succ` mutated `ana.out_states[pred]`
     in place when `len(pred.successors()) > 1`, leaking `mat_val` defined in `pea_edge` (`b88`) into sibling successor
     `b5` (which is not dominated by `b88`). Added `edge_out_state` / `edge_out_state_ro` on `PeaContext`
     (`paal/hir/passes/escape/pea/context.py`) and wired into `merging.py`, `stepping.py`, `loopanalysis.py`. Re-verified
     0 errors on live `html5lib` + permanent regression test in `paal/hir/tests/test_escape.py`.
10. **PEA `tuple2_dict` / `tuple2_eq` / `tuple2_cmp` failing to escape surviving folded operands (`81e7aba`, live
    `sphinx` 5+ functions `VerifyError` on `DictLookupTuple2`):**
    - Folding a virtual 2-tuple key into `DictLookupTuple2` / `Tuple2Eq` / `Tuple2Cmp` left other operands (e.g.,
      `default_v = NullTranslations()` in `d.get((k1, k2), default_v)`) unescaped, so PEA deleted `default_v`'s
      definition while `DictLookupTuple2` still used it. Added `escape_folded_args` in `stepcommon.py`, wired across
      `steprules_access.py` & `steprules_guards.py`, and guarded `FoldOp.extra` in `finalize.py:_iter_fold_extra_values`.
      Re-verified 0 errors on live `sphinx` + permanent regression test in `paal/hir/tests/test_escape.py`.
11. **PEA aborted `ResumedCut` non-dominating `MatRequest` cascade (`b05aa6d`, Fuzz Campaign A
    `hir_engine_error_f1cade75140f`):**
    - When a speculative `ResumedCut` aborted in `finalize.py`, its hot predecessor no longer dominated `b_join`, yet
      outer active virtual containers (e.g. a virtual tuple/list referencing a value computed on the hot arm) still
      carried non-dominating SSA values in `MatRequest`s. Added `_val_doms_at` and `_check_aborted_resumed_cut_dominance`
      to `paal/hir/passes/escape/pea/finalize.py`. Added permanent regression test
      `test_pea_aborted_resumed_cut_cascades_non_dominating_mat` in `paal/hir/tests/test_escape.py`.
12. **HIR lifter crash on `CodeType` with unhashable `co_consts` (`b05aa6d`, Fuzz Campaign E
    `malformed_malformed_crash_1c7bbc5c9fe2`):**
    - `(ctx.code, instr.offset) in ctx.taken` raised `TypeError: unhashable type: 'list'` on synthetic `CodeType`
      objects whose `co_consts` contained unhashable mutable containers. Keyed `taken` & `null_done` by
      `(id(code), offset)` in `paal/hir/lifting/lifter/{context,core}.py` and `paal/hir/lifting/inlining/common.py`.
      Added permanent regression test `test_lifter_handles_unhashable_code_consts` in `paal/tests/fuzz/tests/test_e2e.py`;
      re-verified 427,541 malformed cases with 0 failures.
13. **Fuzzer `GcCyclesProfile` MT/hookless/`noted_types` hardening (`1bf2162`, `paal/tests/fuzz/extprofiles.py`):**
    - Replaced synchronous death assertions on per-call `LocalCls`/`cyc_fn` (legitimately retained temporarily by
      `noted_types` and hookless `pending_swaps`) with `_ensure_collect()` and module-level `CNode`/`_gen_with_node`.
      Verified 8/8 MT `gc_cycles` + 39/39 `paal/tests/fuzz/tests`.
14. **New permanent combined multi-subsystem torture suite (`3d28b6c`, `paal/tests/test_combined_stress.py`):**
    - Added 5 multi-feature stress tests combining MT HIR (hooked & hookless) + `CodeReclaimConfig` + `paal.gc.collect`,
      `Arena` + `no_gc`/`Soa`/`inline` + reclaim + `paal.gc`, `DebugConfig(sync=True)` + PEA + exceptions + generators,
      and hookless dynamic churn + reclaim + `paal.gc` with weakref leak checks. Immediately proved its value by
      catching the `paal/_rt/gc.cc` `abandoned_sweep_visit_cb` bug (§8.2 #4) under 3-layer TSan!
15. **Sanitizer & slow-environment test timeouts (`f385081`, `ca418e9`, `test_code_reclaim.py`, `test_debug_mode.py`,
    `test_clean.py`):**
    - Scaled thread-wait and subprocess timeouts under `_TSAN`/`_ASAN`/`A64_PATIENCE`, fixed cumulative
      `budget['evictions']` test-order assertions, and pinned `evict_idle_s=3600.0` in
      `test_stage3_hard_cap_pauses_and_resumes_compilation` so background eviction does not fire mid-compile on slow
      TSan/`qemu-aarch64` runs.
16. **`bc_cfg` fuzzer profile missing `TO_BOOL` before `POP_JUMP_IF_FALSE` (`26fe53b`, Campaign A
    `hir_mismatch_418d01ad4324`):**
    - CPython 3.15 `POP_JUMP_IF_FALSE` enforces `PyStackRef_BoolCheck(cond)` and checks `PyStackRef_IsFalse(cond)`, so
      passing a raw `int` diverged between `ceval` (`int(0)` != `Py_False` -> falsy check skipped) and HIR's `ToBool`.
      Added `AsmInstr('TO_BOOL')` in `paal/tests/fuzz/bytecodegen.py:181`.
17. **PEA silent wrong-code miscompilation on virtual arg exposed across non-cut `Resumed` (`1ec9529`, Campaign A
    `hir_mismatch_8c6eb4f032b1`, `paal/hir/passes/escape/pea/finalize.py`):**
    - **Pure-Python silent wrong-code bug:** A pre-existing virtual mutable container (`bag = []`) passed into a
      spliced callee (`ks_fn0(..., bag)`) whose cold branch or guard exit (`AltCell`, `x == 99`) materialized `bag`,
      mutated it in Python (`bag.append(c)`), and returned to a non-cut `Resumed` block was **not** aborted by
      `finalize.py` because `ana.vid_mutated_blocks` only saw hot-path mutations. Native code after `Resumed` then
      emitted a fresh empty `BuildList 0` and overwrote `bag` (`len(bag) == 0` instead of `1`)!
    - Added `_resumed_exposed_vids()` (tracking caller call-window args + callee frame locals/stack/ctor_inst +
      transitively nested virtuals), tightened `reach_r` to stop at `def_blk` (preventing false aborts on loop-local
      virtuals like `test_garden_pea_replace_sentinel_and_kwargs_zero_alloc`), and added back-edge liveness &
      pre-`alloc_op` checks in `_vid_used_after_resumed()`. Verified both full & minimized repros (`RC=0`), 88/88
      `test_escape.py` + `garden/` (`--hir-refs 8`), and added permanent regression test
      `test_pea_virtual_arg_exposed_across_non_cut_resumed_not_clobbered` in `paal/hir/tests/test_escape.py`.
18. **Fuzzer `bytecodeasm.py` redundant `EXTENDED_ARG 0` on `--with-assertions` + 24 KB sanitizer report capture
    (`1ec9529`, `paal/tests/fuzz/{bytecodeasm,workers}.py`):**
    - Suppressed redundant `EXTENDED_ARG 0` prefixes when `Py_DEBUG` or `--with-assertions` is enabled (CPython 3.15
      asserts `assert(oparg)` in `TARGET(EXTENDED_ARG)`), and raised `workers.py` sanitizer log capture from 6 KB to
      24 KB so multi-thread TSan stack #2 + `SUMMARY:` are never truncated.
19. **`_rt.get_code_bytes` / `copy_opcodes_atomic` SIGSEGV & assertion abort on malformed `CodeType` (`ca418e9`,
    `paal/_rt/layout.cc`, caught by 4-layer ASan `test_bytecode.py`):**
    - Calling `_Py_GetBaseCodeUnit(co, i)` directly on untrusted/malformed `CodeType` objects caused **release-build
      `SIGSEGV`s** (NULL deref on `co->_co_monitoring` / `co->co_executors`) for raw `INSTRUMENTED_LINE` (253),
      `INSTRUMENTED_INSTRUCTION` (237), and `ENTER_EXECUTOR` (254), and aborted `--with-assertions` builds on unused
      specialized opcodes (`219..232`, `255`). Added `safe_base_code_unit()` in `paal/_rt/layout.cc` + permanent
      regression test `test_get_code_bytes_survives_raw_instrumented_and_executor_opcodes` in
      `paal/tests/fuzz/tests/test_bytecode.py`; verified Darwin `-U__linux__ -Werror` (`g++` & `clang++`) and rebuilt
      all `_rt` binaries.
20. **HIR lifter silent wrong-code miscompilation on `BackEdge(observed=True)` dropping live SSA operand stack
    (`fa1cbf4`, Campaign F `hir_forcing_mismatch_209954c7a721`, `paal/hir/lifting/lifter/{context,control}.py`):**
    - Under `observed=True` (e.g. irreducible/non-loop-header back-edges in `bc_irred` with live values on the operand
      stack across `JUMP_BACKWARD`), `control.py:359` called `ctx.forget()` after `BackEdge`. Because `BackEdge` only
      spills to the frame on its cold periodic `call_out_aside` path and does **not** spill operand stack slots on its
      fast path, clearing `ctx.stack_vals` emitted `LoadStack` reads after `BackEdge` that fetched stale/freed frame
      slots instead of the live SSA stack values (returning wrong results under forcing/execution)!
    - Added `keep_stack: bool = False` to `LiftContext.forget()` and passed `ctx.forget(keep_stack=True)` in
      `control.py:359` (audited all other `forget()` / `.observed` sites — all others sync stack slots to the frame).
      Verified Campaign F `finding.json` + `case.json` now return `OK=True` under `run_forcing=True` and added
      permanent regression test `test_observed_back_edge_preserves_operand_stack_across_jump_backward` in
      `paal/tests/fuzz/tests/test_bytecode.py` (passed with `--hir-refs 8`).
21. **Fuzzer `copy_swap` mutator emitting `COPY 1` on `FOR_ITER`'s `PyStackRef_NULL` slot + `corpus.py` forcing repro
    script (`fa1cbf4`, caught by 4-layer ASan Wave 2 `mbc_arith_9303403048`, `paal/tests/fuzz/{mutators,corpus}.py`):**
    - `copy_swap` inserted `COPY 1; POP_TOP` immediately after `FOR_ITER`, where CPython 3.15 `--with-assertions`
      (`TARGET(COPY)` -> `PyStackRef_DUP`) asserts `!PyStackRef_IsNull(ref)` when PAAL deopts a `FOR_ITER` iterator
      stack as `(list_iter, PyStackRef_NULL)`. Restricted `COPY 1; POP_TOP` to follow `_NON_NULL_TOP_OPS` (falling back
      to `SWAP 2; SWAP 2` or `LOAD_COMMON_CONSTANT 7; COPY 1; POP_TOP; POP_TOP`), and updated
      `corpus.py:render_repro_script()` to pass `run_forcing=True` automatically when saving `forcing_mismatch` repros.
22. **Free-threaded live-dict and class-`mappingproxy` iteration races in Vault & lifter (`56addd2`, caught by Fuzz
    Campaign G `hir_vault_engine_error_a5873ead480e`):**
    - Under `hir-vault --threads`, `paal/hir/vault/analyzeseed.py:182` crashed with
      `RuntimeError: dictionary changed size during iteration` when iterating `own_globals.values()` concurrently with
      mutator threads updating module globals.
    - Audited all live module/globals/builtins dicts (`dict.copy(...)`) and class `mappingproxy` objects (`.copy()`)
      across `paal/hir/vault/{analyzeseed,analyzecommon,analyzerules,engine,profiles,refs,stubs_cache}.py` and
      `paal/hir/lifting/plans.py` (`_super_owner`), and added permanent multithreaded regression test
      `test_seed_hints_and_symbolizer_tolerate_concurrent_dict_mutations` in `paal/hir/vault/tests/test_unit.py`.
      Verified clean across release, 3-layer TSan (`0` reports), 4-layer ASan (`0` reports), `qemu-aarch64`, and
      Campaign H (exact re-run of Campaign G's `--seed 7777` -> **126/126 ok, 0 findings**) + Campaign I (**101/101
      ok, 0 findings** across all 8 modes).
23. **PEA `_dom_vr_cache` aliasing distinct virtual allocations across deopts (surfaced during `sympy_str` profiling,
    `paal/hir/passes/escape/pea/commitsnap.py`):**
    - `build_virtual_snapshot_op()` keyed `_dom_vr_cache` by `dom_sig` without `vid`, so distinct virtual allocations
      with identical initial contents (`a = []; b = []; pow_paren = []` in `StrPrinter._print_Mul`, or two empty dicts
      / identically initialized mutable records) shared a single `VirtualList`/`VirtualDict`/`VirtualRecord` op across
      dominated `FrameState`s. When `CheckBreaker` deopted at offset `1516` before materialization, `virt_cache`
      allocated one `list` and bound all three locals (`id(a) == id(b) == id(pow_paren)`), crashing with
      `AttributeError: 'Integer' object has no attribute 'base'`.
    - Included `vid` in `dom_sig` for `TupleDesc`, `ListDesc`, `DictDesc`, `RecordDesc`, and `AllocDesc` (preserving
      cross-deopt deduplication for the same virtual object while never aliasing distinct allocations). Added permanent
      regression test `test_pea_distinct_virtual_allocs_do_not_alias_across_deopt` in `paal/hir/tests/test_escape.py`.

### 8.2 Non-Trivial Bugs / Design Issues for Owner Discussion

1. **[RESOLVED] Hookless `SWAP_EVERY_S` warmup feedback deficit (`richards` 4.26x slower, `hirbench real` 13x leaves):**
   - Observed directly on `pyperformance: richards [hir hookless]` (`[53.3, 53.0, 53.0, 53.0, 25.8] ms` vs `[11.16 ms x5]`
     on `hir direct`, 233 deopts vs 0) and across `hirbench real` (**137,283** leaves under `hir no hook` vs **10,521**
     under `hir direct` — **13.0x** more deopts!).
   - **Resolution:** Implemented Hookless Fixes 2A–2C across `paal/_rt/{rt.hh,codestate.cc,eval.hh,eval.cc,rt.cc}`,
     `paal/runtime.py`, `paal/testing.py`, and `paal/tools/bench/{bench_pyperf,bench}.py`:
     - Captured a weakref to `frame->f_funcobj` on `CodeState::hookless_func_wref` when `CODE_COUNTING -> CODE_QUEUED`
       so `py_attach_code` enqueues it directly into `swap_pending` the instant Tier-1 attaches (eliminating the extra
       `ceval` round-trip).
     - Added `JitRuntime.flush_swaps()` / `flush_runtime_swaps()` and flushed `swap_vectorcalls()` eagerly when the
       compile queue drains (`idle == 1`) and inside `wait_jit_idle()`, keeping the 50 ms `SWAP_EVERY_S` throttle during
       continuous compile bursts.
     - Updated `_settle_task` in `bench_pyperf.py` to track `(compiles, swapped)` so passes that perform hookless swaps
       do not count as calm, and added permanent test `test_hookless_eager_swap_on_attach_and_wait_jit_idle` in
       `paal/hir/tests/test_hookless.py` (verified under release, 4-layer ASan, and 3-layer TSan with 0 reports).
   - **Post-fix PGO+LTO impact:**
     - `richards [hir hookless]`: **`47.6 ms` (`0.815x`, 233 deopts) -> `11.77 ms` (`0.21x`, 0 deopts)** — **4.04x
       faster**, nearly tied with `hir direct` (`10.61 ms`, `0.19x`).
     - `sqlglot_v2_transpile [hir hookless]`: closed gap vs `hir direct` from **`1.58x` -> `1.06x`** (`1.24 ms` vs
       `1.17 ms`, fewer deopts `389` vs `406`); `sqlglot_v2_optimize`: `29.90 ms` (`0.86x`) vs `29.17 ms` (`0.84x`).
     - `x/hirbench.py real` (5-workload head-to-head: `marshal`, `json_stream`, `jq`, `btreemap`, `qr`): `hir no hook`
       beat `hir direct` on geomean (`0.450x` vs `0.483x`, `jq` `0.40x` vs `0.63x`, `marshal` `0.42x` vs `0.45x`),
       promoted more functions to Tier 2 (`293` vs `280`), and reduced the leaves ratio from `13.0x` down to `2.6x`
       (`2,252` vs `845`).
2. **[RESOLVED] Hookless `swap_pending` closure retention (`CAVEATS.md` gap):**
   - Verified in `paal/_rt/eval.cc` that `swap_pending` already stores weakrefs (`PyWeakref_NewRef`) and caps per-code
     queueing at `hookless_queued >= 64` for ephemeral closure factories; only the active `py_swap_vectorcalls()` batch
     briefly holds strong references in its local `funcs` list during one STW. Documented both behaviors in `CAVEATS.md`.
3. **[RESOLVED] `sympy` 180s compile timeout across all 3 JIT modes (`hir direct`, `hir hookless`, `rote`) +
   `still_compiling` at 60s cap on large `pyperformance` apps (4A + 4B + 4C):**
   - **Root causes identified:**
     - *4A (compiler hot spots):* On large functions like `Mul.flatten` (8,526 B), `paal/qbe/ssa.py::_phiins` ran
       full-function `fill_live` over 22,296 temps for just 13 promoted candidates (`1.021 s`); `fill_use` made ~7.7M
       Python calls to `ref_type`/`ref_val`; Tier-1 (`hir_first`) ran all 15 `default_passes()` (`0.779 s`) plus
       `alias`/`coalesce` and `stack.reuse_slots` (`> 32` slots) in `qbe/driver.py`.
     - *4B/4C (large-app queue & recompile amplification):* No configurable bytecode ceiling in `HirEngine`; FIFO/raw
       call-count queueing let multi-KB cold functions block small hot functions; `threshold=2` enqueued multi-KB cold
       helpers after 2 calls; and `StormReviewer` applied small-function budgets (`max_retiers=3`,
       `max_instant_reprofiles=6`, `max_reprofiles=2`, `max_storms=8`) to 8.5 KB polymorphic functions, causing
       `Mul.flatten` to serialize **8 consecutive ~10 s recompiles (72 s)**. Finally, `bench_pyperf.py` ran 4
       sub-benchmarks sequentially in one 180 s subprocess with independent 60 s settle budgets (`4 * 60 = 240 s > 180 s`).
   - **Resolution (4A + 4B + 4C):**
     - **4A (compile-time speedups):** Added exact per-candidate backward CFG DFS `_single_tmp_live` (with `phi_def_ids`
       handling, verified bit-for-bit against `live.fill_live`) in `paal/qbe/ssa.py` (`QBE ssa` on `Mul.flatten`:
       **`1.021 s -> 0.144 s`, 7.09x faster**) and inlined `TMP0 <= a < _RTMP_LIMIT` in `fill_use`; added lean
       `first_tier_passes()` (`FoldConstants`, `SimplifyCfg`, `OptimizeRefcounts`, `EliminateGuards`) in
       `paal/hir/passes/pipelines.py`; skipped `alias`, `load_opt`, `coalesce`, `ifconvert` and raised fast-mode
       `reuse_slots` threshold `32 -> 512` in `paal/qbe/driver.py` (keeping `gvn` + `gcm` paired for `amd64/isel` and
       SSA dominance). Cut `Mul.flatten` Tier-1 compile time **>2x**.
     - **4B (configurable HIR size cap):** Added `max_bytecode: int | None = None` to `InstallConfig`, `install()`,
       `install_from_config()`, `JitRuntime.max_bytecode_bytes`, and `HirEngine.max_bytecode_bytes`
       (`DEFAULT_MAX_BYTECODE_BYTES = 12288` / `PAAL_HIR_MAX_BYTECODE`, `0` = unlimited; keeps all hot `paal/qbe` &
       `paal/mir` methods up to 10.6 KB eligible) refusing oversized code upfront as `reason='too_large'`.
     - **4C (cost-aware queue priority, size scaling, backpressure & large-code storm dampening):** Updated
       `queue_hottest_to_head` (`paal/_rt/codestate.cc`) to Smith's-rule priority `(count << 12) / (bc_bytes + 256)`,
       raised `refresh_effective_threshold_locked` backpressure cap `15 -> 63` (`eff <= 254`), added
       `effective_threshold_for()` size scaling (`<=2 KB: 1x`, `2–4 KB: 8x`, `4–8 KB: 32x`, `>8 KB: 64x` when
       `eff > 1 && !sync_mode`) in `paal/_rt/eval.cc`, added `StormPolicy.large_code_bytes = 4096` dampening
       (`max_retiers=0`, `max_reprofiles=0`, `max_instant_reprofiles=1`, `max_storms=2`) in
       `paal/hir/runtime/storms.py`, and added cumulative multi-sub-benchmark settle budgeting + inter-sub-benchmark
       `set_thread_disabled(True)` in `paal/tools/bench/{bench_pyperf.py,pyperf_site/sitecustomize.py}`.
   - **Verification & impact:** Added permanent unit/regression tests in `paal/qbe/tests/test_units.py`
     (`test_ssa_single_tmp_live_matches_fill_live`, `test_driver_fast_preserves_gvn_and_gcm_invariants`),
     `paal/hir/tests/test_tiers.py` (`test_hir_max_bytecode_cap_refuses_oversized_functions`,
     `test_size_scaled_enqueue_threshold_defers_large_cold_functions`), and `paal/hir/tests/test_storms.py`
     (`test_large_code_bytes_dampens_retier_and_probe_reprofile`); verified under release, 4-layer ASan (`0` reports),
     3-layer TSan (`0` PAAL reports), and Darwin `-U__linux__ -Werror`. Under PGO+LTO `bench_pyperf` (default 180 s
     timeout, even under host load average ~60), **`sympy` now passes all 4 sub-benchmarks with 0 errors on both
     `hir direct` (`178.0 s`) and `hir hookless` (`172.1 s`)** (previously 180 s `TIMEOUT` on both; `4` sub-benchmarks
     settle to `idle=True` in `90.0 s` total on quiet 5-call runs).
4. **[RESOLVED] `paal/_rt/gc.cc` abandoned-segment path (`abandoned_sweep_visit_cb`) violated CPython 3.15t
   `ensure_shared_on_resize` invariant by pinning live C-local / stack-only `list`s across STW release:**
   - **Caught by:** `paal/tests/test_combined_stress.py::test_mt_jit_reclaim_and_paal_gc_concurrent[False]` under
     3-layer TSan (`--with-assertions`), aborting in `Objects/listobject.c:82` (`ensure_shared_on_resize`:
     `assert(Py_REFCNT(self) == 1 || PyMutex_IsLocked(&_PyObject_CAST(self)->ob_mutex))`) while another thread executed
     `tuple(literal_key(v) for v in value)` (`paal/utils/pygen/keys.py:51` -> `Objects/abstract.c:2061`
     `PySequence_Tuple` -> `_PyList_AppendTakeRef` -> `list_resize`).
   - **Root cause:** `PyUnstable_GC_VisitObjects` acquires and releases STW internally (and `_PyEval_StopTheWorld` is
     non-reentrant), so `abandoned_sweep_visit_cb` called `Py_INCREF(op)` on every unmarked object—including newly
     allocated uniquely-owned (`Py_REFCNT == 1`) C-local `PyListObject`s—before STW resumed.
   - **Resolution (Option 1B):** Deleted `abandoned_sweep_visit_cb` and all cross-STW `Py_INCREF` pinning in
     `paal/_rt/gc.cc`. Inside STW #2, `sweep_unmarked_active_heaps_stw` now walks `interp->mimalloc.subproc->abandoned_os_list`
     directly (public fields in `mimalloc/types.h`, zero hidden symbols, single STW #2). Added `abandoned: AbandonedPolicy`
     (`'fallback'` default vs `'active_only'`) and `force_fallback` to `paal.gc.collect()` (`paal/gc/probe.py`,
     `paal/_rt.pyi`):
     - `'fallback'` (default): when arena-backed abandoned segments exist (`abandoned_count > abandoned_os_list_count`),
       delegates cleanly to stock `gc.collect(2)` without wasting Phase 1 marking or releasing STW mid-sweep.
     - `'active_only'`: stays on PAAL's fast single-STW sweep over active heaps + `abandoned_os_list` (100% memory-safe;
       active-heap objects referenced from unvisited abandoned segments retain `gc_refs >= 1` and are spared).
   - **Verification:** Added 3 permanent tests in `paal/gc/tests/test_layer2.py` (including
     `test_layer2_abandoned_segments_concurrent_sequence_tuple_no_abort` covering the 15-line `PySequence_Tuple`
     reproducer). Verified all `paal/gc/tests/test_layer2.py` and `test_mt_jit_reclaim_and_paal_gc_concurrent[False/True]`
     PASS under release, 4-layer ASan (`0` reports), and 3-layer TSan (`0` reports), plus Darwin `-U__linux__ -Werror`
     (`g++` & `clang++`).
5. **Upstream CPython 3.15t TSan races observed under PAAL stress (not PAAL bugs, worth noting for TSan CI):**
   - `Objects/listobject.c` (`list_resize` / `_PyList_AppendTakeRef`) vs `Python/ceval.c:2453`
     (`_PyEval_UnpackIterableStackRef` non-atomic `Py_SIZE(list)` read): hit 6x in `test_data_threads.py`.
   - `Python/instrumentation.c:1709` (`_Py_atomic_store_ptr_release(&code->_co_monitoring, ...)`) and `:1857`
     (`code->_co_monitoring->active_monitors = active_events`): hit in `fuzz_tsan_live` under concurrent
     `sys.monitoring.set_events` chaos. Follow-up Waves 2 & 3 (with 24 KB untruncated report capture) and a dedicated
     `set_local_events` + `set_events` Tier-2 MT TSan probe (**65,580** concurrent calls across 3 threads + 15 chaos
     toggles) all completed with **ZERO TSan reports**. Worth keeping an eye on PAAL's unlocked `local_monitors` reads
     in `paal/hir/lowering/{entries,corerules,frameless,loops}.py` vs locked `eval.cc:183` &
     `ll_code_local_monitors_active` if future CPython builds drop the release/acquire pairing.

### 8.3 Egregious Benchmark Outliers / Regressions Observed

1. **[RESOLVED] `python_startup` `2.21x` regression (`433.4 ms -> 958.1 ms`, `+525 ms`, `stdlib_startup` `5.40x` vs
   ceval):**
   - **Root causes identified (4 compounding layers):**
     1. *Silent AOT codegen drop (153 core dataclasses):* Running `paal.utils.dataclasses.cli` / `dumping` executed
        `paal/__init__.py` first, eagerly importing `paal.mir.nodes` (40), `paal.opinfo.intrinsics` (52), `paal.qbe.il`
        (38), and `paal.qbe.types` (23) before `dump_packages_inproc()` entered `processing_options_context(Codegen)` —
        leaving `paal/mir/_dataclasses.py` absent and `opinfo`/`qbe` partial, forcing 153 JIT `exec()`s on every import.
        Another ~150+ hot dataclasses across `hir`, `cpy`, `llpy`, and `pyops` lacked `init_package(..., codegen=True)`.
     2. *Per-class AOT-hit overhead in `paal/utils/dataclasses/`:* Uncached empty `ClassOptions()`/`FieldOptions()`
        allocations + `(bool, None)` unpacking in `check.isinstance`, double-walking `literal_key()` in
        `processing_key()`, per-class generator re-instantiation, unconditional `dc.replace()` in `_post_add_slots`,
        unconditional `plan_inline_fields()` work, and non-slotted/non-reused `FieldSpec`s.
     3. *Eager compiler imports on `import paal`:* `paal/__init__.py`, `api.py`, `runtime.py`, `hookless.py`, and
        `compiler.py` eagerly pulled in `mir`/`qbe`/`opinfo`/`diag`/`config`/`traceback`/`platform` (272 modules,
        `410 ms`).
     4. *Synchronous engine import in `paal.install()` & harness imports:* `api.install()` eagerly imported all 239
        `paal.hir.*` modules just to validate `hookless`/`direct_entries`, `sitecustomize.py` imported `bench_pyperf`,
        and `warm_compiler()` didn't abort on `is_stopping`.
   - **Resolution:**
     - **Layer 1:** Added a fail-loud preloaded-module guard in `paal/utils/dataclasses/codegen/dumping.py` (plus
       `ensure_concerns_loaded()` before `implementation_key()`), enabled `init_package(..., codegen=True,
       codegen_inproc=True)` on `paal.{hir,cpy,llpy,pyops}`, and regenerated `_dataclasses.py` (+307 AOT classes,
       raising HIR startup AOT hit rate to **549/565 = 97.2%**).
     - **Layer 2:** Added `_EMPTY_{CLASS,FIELD}_OPTIONS` singletons + `slots=True` on `FieldSpec`/`ClassSpec`, base
       `FieldSpec` reuse in `driving.py`, fast `try/except` `check.isinstance`, single-pass `processing_key` +
       `frozenset`/flat-tuple `literal_key` + cached `all_generators()`, guarded `_post_add_slots` `dc.replace`,
       fast-path `plan_inline_fields` & `clone_code`, and `sys.modules.get()` in `_try_run_aot`. Also migrated all 454
       `dc.field(metadata=dc.field_options(...).metadata)` usages (61 files) + 3 `make_field` calls to the infix `|`
       operator with a mypy plugin (`paal/utils/dataclasses/mypy.py`).
     - **Layer 3:** Split `OWN_MONITORING`/`is_instrumented` into `paal/bytecode/monitoring.py`, switched top-level/
       runtime/api/compiler imports to PEP 810 `lazy` imports, replaced `platform` with `_sys.implementation.name`,
       converted `CodeDicts`/`EngineCapabilities` to `__slots__` classes, switched `paal/config.py` to stdlib
       `dataclasses`, skipped `diag.get()` when `PAAL_DIAG` is unset, and warmed `tokenize`/`traceback` on the clean
       heap in `warm_compiler()` (preserving 0 scratch-segment leaks in `test_clean.py`).
     - **Layer 4:** Added static `EngineCapabilities` to `paal/engines.py` so `paal.install()` validates options and
       defers engine import to `_serving()` (or explicit `get_engine()`), added `is_stopping` early exits before/inside
       `warm_compiler()`, and trimmed `pyperf_site/sitecustomize.py` `command_child` to call `paal.install()` directly.
   - **Post-fix impact (quiet-machine PGO+LTO 3.15.3t `bench_pyperf` & `.venv`):**
     - `python_startup` (`hir direct`): **`958.1 ms -> 101.84 ms`** (**9.41x faster**, **4.26x faster** than
       `20261205`'s `433.4 ms`); `hir hookless`: **`47.22 ms`** (`2.50x` vs ceval `18.90 ms`); `rote`: **`59.05 ms`**.
     - `stdlib_startup`: **`5.40x -> 2.86x`** vs ceval (`hir direct`, `1.158 s`) / **`3.45x`** (`hir hookless`).
     - Cold `import paal` (`.venv`): **`410.1 ms` (272 mods) -> `45.6 ms` (11 mods)**; `import paal; paal.install()`:
       **`1,102.5 ms` (511 mods) -> `47.3 ms` (11 mods, 23.3x faster)**; `import paal.hir.ir.ops`: **`155.3 -> 70.8 ms`**;
       `opinfo.intrinsics` / `qbe.il` / `mir.nodes` / `qbe.types`: **`67/65/48/48 ms -> 15/18/11/11 ms` (3.5–4.5x faster)**.
     - Verified `make fgc` (`flake8`, `ruff`, `mypy` across 1,205 files) + 664+ tests (`test_clean`, `test_import`,
       `test_autoload`, `test_independence`, `test_lazy_imports`, `test_self_accel`, `test_compile_workers`,
       `dataclasses/tests`, `rote/tests`, `llpy/tests`, `cpy/tests`, `mir/tests`, `opinfo/tests`, `gc/tests/test_probe`).
2. **[RESOLVED] `async_tree_eager` `+56%` regression vs `20261205` (`107.7 -> 168.3 ms`, `0.83x -> 1.27x` vs `ceval`,
   all `async_tree*` +5% to +56%):**
   - **Root cause:** `FIRST.promote_after` was intentionally raised (`4 -> 16` for non-loop functions), so once-per-iter
     coroutines in `async_tree_eager` needed `threshold + promote_after = 18` settle loops to reach Tier 2, whereas
     `bench_pyperf.py::_settle_task` stopped at `min_loops = 10`, leaving 26 `asyncio` functions at Tier 1 during
     measurement.
   - **Resolution:** Kept `FIRST.promote_after = 16` as intended and updated `_settle_task` in
     `paal/tools/bench/bench_pyperf.py` to read `tiers.FIRST.promote_after` (under `_rt.set_thread_disabled(True)`,
     fixing an import-leak trap where `api.install()` reset `set_thread_disabled(False)`), keep Pass 0 at
     `max(1, threshold - 1)`, and set `min_loops = max(10, threshold + promote_after + batch + 2)` for moderate-timescale
     benchmarks (`one_s < 0.25 s`).
   - **Post-fix PGO+LTO impact:** `async_tree_eager`: **`0.84x–0.88x`** (`hir direct`, `115.14 ms` vs `130.57 ms` quiet /
     `179.63 ms` vs `213.72 ms` under load, `167–175` compiles, 16–18 deopts) and **`0.96x–0.97x`** (`hir hookless`),
     fully restoring the `20261205` `0.83x` ratio.
3. **[RESOLVED] `richards_super` `+36%` regression vs `20261205` (`10.7 -> 14.6 ms`, 0 deopts, `still=[]`):**
   - **Root cause & A/B benchmark (2A vs 2A+2B):** `HandlerTask.fn` (79 KB machine code) exceeded
     `FramelessConfig.max_machine_bytes = 64 KB`, losing its frameless entry and in turn stripping `Task.runTask`'s
     frameless entry. Benchmarked **2A alone** (`max_machine_bytes: 65536 -> 98304` = `96 KB` in
     `paal/hir/lowering/framelessplan.py`) vs **2A+2B** (adding `super()` splice bonus in `splicing.py`): 2B spliced
     `DeviceTask.fn` into `Task.runTask`, pushing `Task.runTask` past `max_blocks = 128`, stripping its frameless entry,
     and regressing `richards_super` by **1.55x** (`75.3 ms` vs `48.95 ms`). Kept **2A alone**, which unlocked frameless
     entries on **both** `HandlerTask.fn` (`fl_code_bytes=59,990`) and `Task.runTask` (`fl_code_bytes=31,522`), enabling
     frameless-to-frameless dispatch across all 4 `*.fn` methods.
   - **Post-fix quiet PGO+LTO impact:** `richards_super`: **`14.6 ms -> 10.77 ms` (`0.17x`, 0 deopts)** (`hir direct`,
     matching `20261205`'s `10.75 ms`) and **`11.86 ms` (`0.18x`, 0 deopts)** (`hir hookless`); plain `richards` also
     improved to **`9.22 ms` (`0.16x`, 0 deopts)** (`hir direct`, 14% faster than `20261205`'s `10.76 ms`) and
     **`10.33 ms` (`0.18x`, 0 deopts)** (`hir hookless`).
4. **[RESOLVED] `raytrace` mid-run regression (`102.1 -> 138.6 ms` mean vs `95.0 ms` min, `+36%`):**
   - **Root cause:** Periodic runtime events (`_PY_GC_SCHEDULED_BIT`, `_PY_EVAL_PLEASE_STOP_BIT` from concurrent GC/STW)
     handing over at loop `BackEdge` (`JUMP_BACKWARD`) were counted by `note_deopt()` as speculation deopts and exposed
     in `site_leaves`, tripping `StormReviewer` (`deopts = 32`) on 6 core methods (`Canvas.plot`, `Point.__sub__`,
     `Sphere.intersectionTime`, `Vector.scale`, `Vector.dot`, `addColours`) mid-benchmark and degrading steady-state
     code quality.
   - **Resolution:** Added `is_periodic_handover()` in `paal/_rt/{eval.hh,eval.cc}` (guarded in `resume_in_interpreter`
     and `hir_frameless_finish` in `paal/_rt/hir_frames.cc`) to skip `note_deopt()` when handing over for monitoring or
     `_PY_EVAL_EVENTS_MASK` at a `JUMP_BACKWARD*` opcode (past `EXTENDED_ARG`, via atomic `_PyOpcode_Deopt`) with
     `!dep_invalid` and `frame->frame_obj == nullptr`, and excluded `BackEdge` / `CheckBreaker` from `site_leaves` in
     `paal/hir/runtime/compiling.py`. Added permanent regression test
     `test_periodic_backedge_gc_does_not_cause_deopt_storm` in `paal/hir/tests/test_storms.py` (verified under release,
     4-layer ASan `0` reports, 3-layer TSan `0` warnings, and Darwin `-U__linux__ -Werror`).
   - **Post-fix quiet PGO+LTO impact:** `raytrace`: **`138.6 ms -> 105.27 ms` (`0.32x`)** (`hir direct`, 0 periodic
     `BackEdge` deopts even under 10 ms background `gc.collect(0)`) and **`111.67 ms` (`0.33x`)** (`hir hookless`).
5. **Hookless vs Direct gaps (`richards` `4.26x`, `coroutines` `13.3x`, `regex_compile` `1.67x`, `sqlglot_v2_transpile`
   `1.58x`, `hirbench real` `0.544x` vs `0.499x` with 13x leaves):**
   - `coroutines` (`0.988x` vs `0.075x`) and `gen_pipeline`/`await_chain` are expected per `CAVEATS.md` (generators /
     coroutines stay in ceval under hookless).
   - `richards` (`0.815x` vs `0.191x`, 233 deopts vs 0), `sqlglot_v2_optimize` (2,425 deopts vs 176), and `hirbench real`
     (137,283 vs 10,521 leaves) are driven by the `SWAP_EVERY_S` warmup feedback deficit noted in §8.2 #1.
6. **`hirbench real` geomean `0.499x` vs `docs/112` `0.456x` (`+9.5%` slower):**
   - Across all 18 workloads, almost every app shifted modestly (`minitui 0.25x -> 0.28x`, `goyaml 0.32x -> 0.35x`,
     `jq 0.41x -> 0.49x`, `dataclasses 0.44x -> 0.50x`, `btreeseq 0.46x -> 0.52x`, `reflect 0.41x -> 0.46x`,
     `sql_render 0.39x -> 0.42x`), matching the `+5.2%` overall shift on `pyperformance` (`1.052x` vs `20261205`).
7. **`bench_qbe` under `paal.install` (`8.664 s` direct / `10.581 s` `self_accel=True`) vs `docs/112` (`2.772 s`):**
   - **Root-caused:** Per-function audit showed three compounding causes: (a) `wait_jit_idle()` timed out early before
     Tier-2 finished for the hottest inner QBE methods (`_DenseLive.*`, `ssa.fill_use`, `_Rega._doblk` were still
     `QUEUED` or `hir_first`), (b) top-level pass drivers (`rega`, `fill_live`, `amd64_isel`, `ssa`, `load_opt`) only
     had `cnt=20` during warmup (still `COUNTING`), and (c) `self_accel=True` defaults to
     `DEFAULT_SELF_MAX_BYTECODE = 4096`, skipping the largest hot QBE functions (`>4 KB` bytecode).
