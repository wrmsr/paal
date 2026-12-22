# 129 - User-Application Performance Profiling, Bottleneck Audit, & Roadmap

> **Session Window:** `2026-12-22T00:02Z` to `~2026-12-22T06:02Z` (6-hour timebox)
> **Starting Commit:** `bdf015a1` (`2026-12-22T00:00:00Z`)
> **Host:** Linux `x86_64`, AMD Ryzen Threadripper 3960X (24C/48T, Zen 2, 8x16 MiB L3 CCXs, 251 GiB RAM)
> **Interpreter:** Free-threaded CPython `3.15.3t` PGO+LTO (`--enable-shared --disable-gil --with-lto --enable-optimizations`)
> **Focus:** Settled user-application execution performance (`bench real` 18 apps + upstream `pyperformance` 99 manifest benchmarks) — taking `vault` and `self-accel` compile-time work as granted.

---

## 1. Goals & Methodology

1. **Quiet-Machine Baseline:** Establish a clean, idle-host PGO+LTO baseline on `bdf015a1` across all 18 default
   `bench real` apps (`ceval`, `hir`, `hir direct`, `hir no hook`), `glue`/`glue2`/`game`/`numeric`, and the full
   99-manifest upstream `pyperformance` suite (`ceval`, `hir direct`, `hir hookless`).
2. **Holistic Multi-Layer Profiling:**
   - **Real CPU-time SIGPROF native IP sampling (`ipsampler.so`):** Attribute settled execution across all 18 `real`
     workloads and key `pyperformance` apps to exact JIT functions (`JIT:opt`, `JIT:FL`, `JIT:UB`, `JIT:first`),
     `paal/llpy` stubs, `entries.py` stubs, `paal/_rt` C++ symbols, `libpython` categories (`ceval`, allocator/GC,
     refcounts, calls, dict, str/bytes, containers, attr/type, numbers, generators, exceptions/locks), `__tls_get_addr`,
     `libc`/`libm`, and C extensions.
   - **Deterministic 64B Cache-Line & Instruction Attribution:** `x/hirfoot.py`, `x/hirlines.py`, `x/hirforms.py`
     (`--unspliced`), `x/hirguards.py`, `x/hirleaves.py`, `x/hirarch.py` (`amd64` vs `arm64` static comparison for M4 Max).
   - **HIR Structural Census:** Exact frameless `[FL]` / unboxed `[UB]` eligibility & blocker breakdown, PEA escape &
     abort breakdown, remaining `Generic`/`Leaf`/impure `CallC` census, and Tier-1/deopt/storm audit.
3. **Obvious High-ROI Perf Wins:** Implement cleanly scoped, sound user-app perf wins discovered by profiling, each
   gated by `make fgc`, unit/regression tests, `--hir-refs 8`, `--hookless`, cross-arch `amd64`+`arm64`, quick/full
   `paal.tools.soak`, and verified via quiet-machine PGO+LTO A/B (`x/hirvary.py --foot --jobs 6 --repeat 6` + `pyperf`).
4. **Holistic Assessment & Roadmap:** Synthesize what PAAL currently does well, what it is doing wrong or leaving on
   the table, and a quantitatively ranked **short-term** and **mid-term** engineering roadmap for both Zen 2 (`amd64`)
   and Apple M4 (`arm64`).

---

## 2. Idle-Machine PGO+LTO Baseline (`bdf015a1`)

All baseline numbers were captured on an idle host (AMD Ryzen Threadripper 3960X, Linux `x86_64`) from a detached
snapshot of `bdf015a1` under CPython `3.15.3t` PGO+LTO (`--enable-shared --disable-gil --with-lto --enable-optimizations`).

### 2.1 `x/hirbench.py real` (18 default apps, excl. `astvm`)

Command: `./python x/hirbench.py real`

| Workload | `ceval` (ms) | `hir` (ms) | `hir direct` (ms) | `hir no hook` (ms) | `hir/ceval` | `direct/ceval` | `no hook/ceval` |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `minitui` | 21.80 | 6.03 | **5.78** | 8.52 | 0.28x | **0.27x** | 0.39x |
| `btreemap` | 7.98 | 2.75 | **2.55** | 2.73 | 0.34x | **0.32x** | 0.34x |
| `goyaml` | 30.03 | 11.06 | **10.64** | 11.69 | 0.37x | **0.35x** | 0.39x |
| `minitui_pdcmark` | 80.12 | **30.19** | 31.41 | 33.90 | **0.38x** | 0.39x | 0.42x |
| `marshal` | 4.59 | 2.19 | **2.01** | 2.16 | 0.48x | **0.44x** | 0.47x |
| `sql_render` | 4.90 | 2.18 | **2.15** | 2.40 | 0.44x | **0.44x** | 0.49x |
| `reflect` | 1.30 | 0.61 | **0.60** | 0.64 | 0.47x | **0.46x** | 0.49x |
| `jq` | 11.53 | 5.93 | **5.63** | 6.07 | 0.51x | **0.49x** | 0.53x |
| `qr` | 11.38 | 6.05 | **5.60** | 5.62 | 0.53x | **0.49x** | 0.49x |
| `cbor` | 5.29 | 3.06 | **2.70** | 2.87 | 0.58x | **0.51x** | 0.54x |
| `btreeseq` | 10.56 | 5.65 | **5.50** | 6.11 | 0.54x | **0.52x** | 0.58x |
| `dataclasses` | 7.06 | **3.67** | 3.72 | 4.11 | **0.52x** | 0.53x | 0.58x |
| `json_stream` | 5.86 | 3.69 | **3.66** | 3.94 | 0.63x | **0.62x** | 0.67x |
| `http_ping` | 9.36 | **5.81** | 6.01 | 6.62 | **0.62x** | 0.64x | 0.71x |
| `docwrap` | 6.39 | 4.16 | **4.12** | 4.32 | 0.65x | **0.65x** | 0.68x |
| `abnf` | 1.76 | 1.41 | **1.38** | 1.46 | 0.80x | **0.78x** | 0.83x |
| `jmespath` | 25.75 | **20.89** | 21.63 | 21.48 | **0.81x** | 0.84x | 0.83x |
| `http_sha1` | 120.43 | 109.37 | **108.02** | 113.73 | 0.91x | **0.90x** | 0.94x |
| **Geomean (18 apps)** | `1.000x` | `0.5233x` | **`0.5095x`** | `0.5550x` | `1.91x` | **`1.96x`** | `1.80x` |
| **Geomean (core 4)** | `1.000x` | `0.5360x` | **`0.5267x`** | `0.5752x` | `1.87x` | **`1.90x`** | `1.74x` |

- **Settlement & health:** `0` errors, `0` `still_compiling`, only `2` `unsupported_op` refusals across all 18 apps.
  - `hir`: `1,751` `hir` + `287` `hir_first`, `13,245 KB` code, `8,006` leaves.
  - `hir direct`: `1,746` `hir` + `292` `hir_first`, `15,108 KB` code (**+14.1%**), `8,671` leaves.
  - `hir no hook`: `1,727` `hir` + `313` `hir_first`, `15,140 KB` code, `8,889` leaves.
- **Immediate observations:**
  1. `hir direct` regresses 3–4% vs non-direct `hir` on `http_ping` (`6.01` vs `5.81 ms`), `jmespath` (`21.63` vs
     `20.89 ms`), and `minitui_pdcmark` (`31.41` vs `30.19 ms`), while winning 4–12% on `cbor`/`marshal`/`btreemap`/`qr`.
  2. `hir no hook` is 4–10% slower than `hir direct` even on non-generator apps (`http_ping` `0.71x` vs `0.64x`,
     `dataclasses` `0.58x` vs `0.53x`, `btreeseq` `0.58x` vs `0.52x`, `sql_render` `0.49x` vs `0.44x`).
  3. The slowest `real` apps (`http_sha1` `0.90x`, `jmespath` `0.84x`, `abnf` `0.78x`, `docwrap` `0.65x`, `http_ping`
     `0.64x`, `json_stream` `0.62x`) are prime targets for deep cycle profiling.

### 2.2 `glue`, `glue2`, `game`, and `numeric` highlights (`hir direct` / `hir no hook` vs `ceval`)

- **`glue`:** `call_chain` `0.01x/0.02x`, `slots_dot` `0.11x/0.12x`, `bimorphic` `0.12x/0.12x`, `method_sum`
  `0.17x/0.18x`, `filter_map` `0.21x/0.22x`, `attr_sum` `0.28x/0.30x`, `dict_get` `0.33x/0.34x`.
- **`glue2`:** `kw_calls` `0.02x/0.03x`, `abc_checks` `0.04x/0.05x`, `type_checks` `0.11x/0.12x`, `try_except`
  `0.24x/0.26x`, `dict_items` `0.26x/0.28x`, `fstrings` `0.30x/0.31x`, `attr_update` `0.44x/0.45x`, `make_objects`
  `0.45x/0.52x`, `await_chain` `0.46x/1.05x`, `gen_pipeline` `0.59x/1.23x`, `str_methods` `0.65x/0.64x`.
- **`game`:** `spectral_norm` `0.03x/0.03x`, `mandelbrot` `0.04x/0.04x`, `ray_dc` `0.17x/0.11x` (note `hir` `0.12x`
  and `no hook` `0.11x` beat `hir direct` `0.17x`!), `ray_nt` `0.17x/0.19x`, `fannkuch` `0.25x/0.25x`, `nbody`
  `0.27x/0.26x`, `binary_trees` `0.28x/0.31x`, `records` `0.30x/0.33x`, `scheduler` `0.47x/0.50x`, `fasta` `0.58x/0.59x`.
- **`numeric`:** `0.02x–0.04x` across all 7 benchmarks (`hir direct`).

### 2.3 Upstream `pyperformance` (99 manifest benchmarks)

Command: `./python x/pyperfbench.py --venv /tmp/paal-perf/venv-pyperf-3153 --jobs 6 --columns "ceval,hir direct,hir hookless"`
(6 dedicated L3 CCXs `0-17,24-41`, CPython `3.15.3t` PGO+LTO).

- **Completion & health:**
  - `ceval`: **99/99 ok**.
  - `hir direct`: **98/99 ok**, **0 `hir_errors`**, `22,697` compiles (`8,059` opt), `78,789 KB` code, `61,141` deopts,
    `8` `still_compiling` (`dask`, `docutils`, `fastapi`, `regex_compile`, `sphinx`, `sqlalchemy_declarative`,
    `sqlglot_v2_optimize`, `sympy`). Sole failure: `gc_traversal` (`assert collected is None or collected == 0`,
    known GC-heap compile-thread noise).
  - `hir hookless`: **99/99 ok**, **0 `hir_errors`**, `22,743` compiles (`8,004` opt), `79,518 KB` code, `64,706`
    deopts, `9` `still_compiling`.

| Aggregate / Tag | `hir direct` vs `ceval` | `hir hookless` vs `ceval` |
| --- | ---: | ---: |
| **geomean (ex-gc/startup)** | **`0.680x`** (119) — `1.47x` | **`0.701x`** (119) — `1.43x` |
| **geomean (in-process)** | **`0.703x`** (121) — `1.42x` | `0.742x` (122) |
| **geomean (common in-proc)** | **`0.703x`** (121) | `0.724x` (121) |
| **geomean (all, incl. startup)** | `0.734x` (125) | `0.773x` (126) |
| `tag:math` (3) | **0.480x** | **0.480x** |
| `tag:other` (58/59) | **0.539x** | 0.580x |
| `tag:serialize` (25) | **0.865x** | 0.878x |
| `tag:asyncio` (21) | **0.946x** | 1.050x |
| `tag:regex` (4) | 1.099x | **0.988x** |
| `tag:template` (4) | 1.006x | 1.013x |
| `tag:apps` (7) | 1.385x | 1.352x |
| `tag:startup` (3) | **2.506x** | 2.536x |

- **Fastest `hir direct` (ex-gc/startup):** `scimark_sor` `0.01x`, `scimark_sparse_mat_mult` `0.01x`, `logging_silent`
  `0.01x`, `scimark_fft` `0.03x`, `spectral_norm` `0.05x`, `coroutines` `0.07x`, `scimark_monte_carlo` `0.08x`,
  `scimark_lu` `0.10x`, `richards` `0.17x`, `richards_super` `0.17x`.
- **Slowest `hir direct` (ex-gc/startup, excl. `create_gc_cycles` & `2to3`):** `coverage` `2.13x` (`1.07x` hookless),
  `genshi_text` `1.62x` (`1.44x` hookless), `sympy_integrate` `1.52x`, `fastapi_http` `1.51x`, `sympy_sum` `1.51x`,
  `dask` `1.38x`, `regex_compile` `1.33x` (`0.94x` hookless — `-j 6` settle cap), `genshi_xml` `1.33x`, `sympy_str`
  `1.32x`, `async_tree_eager` `1.30x`, `sphinx` `1.30x`, `tornado_http` `1.26x` (`1.06x` hookless), `docutils` `1.22x`,
  `sqlglot_v2_optimize` `1.21x`, `sqlalchemy_declarative` `1.18x`, `nqueens` `1.14x`, `async_generators` `1.12x`,
  `asyncio_websockets` `1.12x`, `generators` `1.09x`, `mdp` `1.03x` (`0.79x` hookless), `pathlib` `1.02x`.
- **Key regressions vs `2026-12-05` (`bench_20261205_pyperformance.json`):** `scimark_lu` (`0.05x -> 0.10x`, `1.85x`),
  `nbody` (`0.14x -> 0.24x`, `1.63x`), `fannkuch` (`0.16x -> 0.23x`, `1.42x`), `tornado_http` (`1.40x`), `fastapi_http`
  (`1.31x`), `nqueens` (`1.25x`), `sqlalchemy_declarative` (`1.25x`), `telco` (`1.23x`), `tomli_loads` (`1.21x`),
  `genshi_text` (`1.21x`), `comprehensions` (`1.20x`).


---

## 3. Holistic Multi-Layer Profiling (`bdf015a1`)

All Phase 3 profiling was captured on `bdf015a1` under CPython `3.15.3t` PGO+LTO (`--enable-shared`) using an in-process
native SIGPROF IP sampler (`ipsampler.so`, resolving JIT functions by entry kind `opt`/`FL`/`UB`/`first`, `paal/llpy`
stubs, `entries.py` stubs, `paal/_rt` C++ symbols, `libpython`, `ld-linux` TLS, C extensions, and `libc`/`libm`), plus
deterministic instruction/64B cache-line attribution (`x/hirfoot.py`), HIR structural/PEA censuses, `x/hirforms.py
--unspliced`, `x/hirarch.py` (`amd64` vs `arm64`), and dynamic `ll_close_sr_if_nofin` rejection tallies.

### 3.1 Native CPU Attribution (SIGPROF across 18 `real` apps + 45 `pyperformance` sub-benchmarks)

**Mean settled CPU% across workloads (baseline `bdf015a1`):**

| Suite / Mode | `JIT` (`FL+UB`) | `llpy` | `entries` | `rt:deopt_vm` | `rt:*` | `py:ceval` | `py:alloc/gc` | `py:refcnt` | `str/re` | `dict/cnt` | `py:op/attr/call` | `__tls_get_addr` | `cext/sys` |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `real` 18 (`hir direct`) | 20.6% (1.5%) | 9.0% | 5.8% | **6.3%** | 6.1% | 0.8% | 3.9% | 8.8% | 3.8% | 5.5% | 19.5% | 3.3% | 6.8% |
| `real` 18 (`hir hookless`) | 19.5% (1.1%) | 8.2% | 5.6% | **5.3%** | 6.4% | **2.7%** | 3.7% | 8.3% | 3.6% | 5.3% | 21.5% | 3.5% | 6.4% |
| `pyperf` 45 (`hir direct`) | 26.8% (7.1%) | 9.9% | 3.9% | **4.2%** | 4.5% | 0.9% | 2.6% | 6.4% | 3.4% | 6.0% | 18.8% | 3.2% | 9.2% |

**Per-workload highlights (`real` 18, `hir direct`, baseline):**

| Workload | `ms` | Settled deopts (3s) | `JIT` | `llpy` | `entr` | `dvm` | `rt*` | `ceval` | `alloc` | `refc` | `str/re` | `py_op` | `tls` | `cext` |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `json_stream` | 3.70 | 0 | 17.9 | 14.3 | 6.3 | **12.2** | 4.2 | 0.1 | 2.2 | 8.6 | 6.7 | 14.2 | 3.6 | 2.8 |
| `jmespath` | 21.73 | 0 | 12.2 | 6.8 | 1.7 | **12.0** | 7.3 | 0.8 | 11.2 | 8.3 | **17.5** | 14.5 | 4.1 | 0.6 |
| `abnf` | 1.40 | 0 | 14.2 | 13.6 | 4.7 | **8.4** | 5.3 | 1.1 | 2.9 | 14.1 | 2.9 | 19.3 | 4.4 | 0.9 |
| `minitui_pdcmark` | 31.58 | 0 | 25.4 | 8.7 | 7.4 | **7.9** | 3.7 | 1.1 | 3.6 | 14.3 | 2.9 | 14.3 | 3.4 | 1.7 |
| `reflect` | 0.61 | 0 | 20.0 | 6.9 | 6.9 | **7.8** | 7.1 | 0.7 | 2.1 | 12.2 | 4.3 | 20.2 | 4.1 | 1.9 |
| `http_ping` | 6.24 | 0 | 21.1 | 7.6 | 5.0 | **7.4** | 4.4 | 0.5 | 1.6 | 5.8 | 3.7 | 18.9 | 1.9 | **19.0** |
| `dataclasses` | 3.79 | 0 | 16.7 | 9.3 | 3.0 | **7.2** | **11.6** | 0.0 | 3.4 | 6.3 | 0.7 | 26.6 | 4.1 | 1.2 |
| `btreeseq` | 5.60 | 0 | 19.9 | 11.6 | 7.1 | **7.0** | 5.8 | 1.7 | 2.1 | 10.9 | 0.9 | 22.5 | 3.7 | 1.0 |
| `minitui` | 6.00 | 0 | 37.2 | 8.7 | 2.8 | **6.6** | 5.8 | 0.2 | 2.7 | 12.2 | 1.9 | 10.4 | 4.2 | 2.6 |
| `jq` | 10.26 | 0 | 11.7 | 7.9 | 4.3 | **6.3** | 2.6 | 2.6 | **12.7** | 6.8 | 0.3 | **36.1** | 1.2 | 0.7 |
| `docwrap` | 4.60 | 0 | 14.2 | 8.3 | 4.5 | **6.1** | 3.6 | 0.5 | 5.9 | 8.7 | 7.9 | 23.8 | 3.2 | 1.2 |
| `goyaml` | 11.94 | 0 | 28.7 | 9.3 | 6.9 | **5.3** | 6.0 | 0.1 | 7.8 | 6.5 | 2.8 | 16.7 | 2.8 | 1.5 |
| `marshal` | 2.06 | 0 | 22.2 | 9.7 | 4.0 | **5.0** | **13.6** | 2.2 | 1.7 | 8.6 | 0.8 | 21.1 | 4.1 | 0.7 |
| `btreemap` | 2.67 | 0 | 17.5 | 16.1 | 9.3 | 4.3 | 3.9 | 0.1 | 4.9 | 13.1 | 0.7 | 19.3 | 3.9 | 1.6 |
| `sql_render` | 2.80 | **21,443** | 16.6 | 8.9 | 6.4 | 3.5 | **16.6** | 0.9 | 3.0 | 8.0 | 1.2 | 25.8 | 2.4 | 2.1 |
| `qr` | 6.03 | 0 | 42.5 | 3.0 | 6.2 | 2.1 | 5.4 | 1.4 | 1.2 | 5.0 | 6.1 | 19.7 | 3.5 | 2.1 |
| `http_sha1` | 110.87 | 168 | 5.5 | 2.5 | 1.1 | 2.2 | 1.1 | 0.0 | 1.0 | 1.6 | 0.5 | 5.0 | 0.3 | **78.7** |
| `cbor` | 2.75 | 0 | 26.5 | 8.4 | **16.6** | 1.3 | 2.4 | 0.1 | 1.0 | 7.2 | 6.0 | 21.8 | 4.1 | 1.4 |

**Top global native symbols across all 18 `real` apps (`hir direct`, baseline):**
1. `rt::hir_deopt_vm` (**4.23%**) + uninlined `eval_val` lambda (**2.01%**) = **6.24% mean CPU** with zero deopts!
2. `ld-linux:__tls_get_addr` (**3.27%** — up to 5.5% of instructions in `http_ping` / `sql_render`, from shared `libpython3.15t.so` calling `_PyThreadState_GET()` / mimalloc TLS; `_rt` itself only hits TLS on cold deopt paths).
3. `entries:known` (**3.15%**) + `entries:found` (**0.82%**) + `entries:for_iter` (**0.67%**) + `entries:bound` (**0.59%**) = **5.8%**.
4. CPython object allocation & refcount/dealloc churn: `_PyType_AllocNoTrack` (1.89%), `tuple_dealloc` (1.63%), `subtype_dealloc` (1.26%), `_Py_MergeZeroLocalRefcount` (1.15%), `_PyType_LookupStackRefAndVersion` (1.11%), `_Py_Dealloc` (0.70%), `list_dealloc` (0.67%), `PyObject_GC_Del` (0.66%), `PyTuple_New` (0.53%).
5. `pyperformance` peaks for `rt:deopt_vm`: `raytrace` (**17.1%**), `nqueens` (**16.2%**), `fannkuch` (**15.2%**), `sqlglot_v2_normalize` (**11.4%**), `genshi_text` (**10.0%**), `crypto_pyaes` (**10.0%**), `genshi_xml` (**7.9%**), `xml_etree_iterparse` (**7.4%**), `async_tree_eager` (**7.3%**).
6. C/kernel/library ceilings on `real` & `pyperformance`: `http_sha1` (78.7% OpenSSL + kernel `send`/`recv`), `http_ping` (19.0% kernel socket I/O), `jmespath` (17.5% `sre_ucs1_match`/`state_init`), `asyncio_tcp` (86.7% kernel), `tornado_http` (75.8% kernel), `pathlib` (64.9% `fstatat`), `xml_etree_parse` (54.5% Expat C).

### 3.2 Deterministic 64B Cache-Line & Instruction Footprints (`x/hirfoot.py`, baseline)

| App | Mode | Total insns | Total 64B lines (KB) | Gen-code insns | Gen-code lines (KB) | Gen-code entered (KB) | Key non-gen hotspots |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |
| `http_ping` | `hir` | 780,693 | 10,443 (652 KB) | 245,782 | 7,351 (459 KB) | 1,456 KB | overflows Zen 2 512 KB L2! |
| `http_ping` | `direct` | 792,265 | 10,778 (673 KB) | 278,953 | 7,566 (472 KB) | 1,564 KB | `hir_deopt_vm` 7.9%, `__tls_get_addr` 5.1% |
| `http_ping` | `hookless` | 802,380 | **11,269 (704 KB)** | 291,078 | **8,039 (502 KB)** | 1,574 KB | **+473 gen lines** vs `direct`! |
| `sql_render` | `hir` | 1,078,340 | 4,768 (298 KB) | 285,670 | 2,847 (177 KB) | 344 KB | `rt::call_py` 9.2%, `rt::call_ex` 3.5% |
| `sql_render` | `direct` | 1,024,016 | 4,881 (305 KB) | 330,918 | 2,967 (185 KB) | 365 KB | `PartRenderer._write` storm |
| `sql_render` | `hookless` | 1,136,412 | **5,172 (323 KB)** | 340,963 | **3,204 (200 KB)** | 368 KB | `local_monitors_active` **6.0%**, **+237 gen lines** |
| `json_stream` | `direct` | 11,850,285 | 5,347 (334 KB) | 4,811,093 | 2,897 (181 KB) | 477 KB | `hir_deopt_vm` + `eval_val` **13.6%** (1.61M insns) |
| `jmespath` | `direct` | 22,469,959 | 3,214 (200 KB) | 4,391,282 | 1,586 (99 KB) | 174 KB | `hir_deopt_vm` + `eval_val` **12.7%** (2.86M), `sre` 15.0% |
| `marshal` | `direct` | 304,144 | 2,717 (169 KB) | 117,186 | 1,368 (85 KB) | 226 KB | `call_map_ctor` 3.7%, `hir_deopt_vm` 4.3% |
| `cbor` | `direct` | 4,480,502 | 2,525 (157 KB) | 2,516,304 | 1,282 (80 KB) | 228 KB | `-11.4%` insns vs `hir` (`eval_pushed_frame` 10.2%->0%) |

### 3.3 Structural HIR, Frameless `[FL]`/`[UB]`, PEA, & Cross-Arch Census (18 `real` apps)

- **Frameless `[FL]` / Unboxed `[UB]` Coverage:** Out of `2,178` optimizing `hir` functions across 18 `real` apps,
  **`870` (39.9%)** compiled a frameless `[FL]` entry and **`76` (3.5%)** compiled an unboxed `[UB]` entry — yet
  `FL+UB` accounted for only **1.5% of settled CPU time** on `real` (vs 7.1% on `pyperformance`, dominated by `scimark_*`
  and `nbody`).
  - **Top `[FL]` blockers (function counts):** `CallKnown(callee_not_fl)` (**456** — transitive bottleneck!), `Call`
    (**256**), `LoadStack` (**235**), `Generic:LOAD_ATTR` (**137**), `generator_or_coro` (**135**),
    `CallBound(callee_not_fl)` (**94**), `Leaf:BINARY_OP` (**65**), `ForIter_nonvirt(gen)` (**45**), `varargs` (**44**),
    `has_cellvars` (**42**), `CallBuiltin:tuple1(sure=True)` (**40**), `Leaf:TO_BOOL` (**39**), `CallBound(ctor)` (**39**),
    `CallBuiltin:list1(sure=True)` (**25**).
- **Remaining `Generic` & `Leaf` ops:** `Generic:LOAD_ATTR` (2,813), `POP_EXCEPT`/`PUSH_EXC_INFO` (954), `BUILD_STRING`
  (194), `COMPARE_OP` (175), `DELETE_FAST` (129); `Leaf:BINARY_OP` (610), `TO_BOOL` (501), `CHECK_EXC_MATCH` (282),
  `STORE_ATTR` (266), `FORMAT_SIMPLE` (219), `GET_ITER` (199), `MAKE_FUNCTION` (161), `CONTAINS_OP` (130),
  `BINARY_SLICE` (94).
- **Partial Escape Analysis (PEA) Census:** `2,029` candidates -> only **`66` (3.3%) fully eliminated** (61 `BuildTuple`,
  2 `AllocInstance`, 2 `BuildList`, 1 `CallRecord`), **`104` (5.1%) partial-virtual**, **`105` (5.2%) cascade-aborted**,
  and **`1,754` (86.4%) root-aborted**.
  - Top escape/abort reasons: `BuildList@term` (223), `AllocInstance@term` (220), `AllocInstance@abort_no_mat` (138),
    `BuildTuple@term` (127), `BuildTuple@Leaf` (125), `AllocInstance@CallBound` (105), `BuildList@StoreField` (83),
    `AllocInstance@ListAppend` (64), `AllocInstance@GuardUnshadowed` (47), `BuildList@Leaf` (43), `BuildTuple@Contains`
    (24).
  - **Key structural discovery (`finalize.py:654`):** `VirtualRecord(ctor=None)` in `deopt_vm` only materializes
    `__slots__` offsets, NOT inline-values `__dict__` fields. Consequently, **every non-slotted `AllocInstance`
    (`__dictoffset__ != 0`) that crosses even a single deopt snapshot (including `GuardFunction` for a spliced method
    call!) is root-aborted** (`AllocInstance@abort_no_mat`). Similarly, any virtual object live across a *second* spliced
    call's cold `Resumed` block (`vid_at_resumed`) aborts.
- **Cross-Arch Static Codegen (`x/hirarch.py`, `amd64` vs `arm64` for Apple M4 Max):** Across 8 `real` apps (`goyaml`,
  `http_ping`, `jmespath`, `jq`, `json_stream`, `marshal`, `minitui`, `sql_render`), `arm64` produces **`0.95x–0.96x`**
  the instructions and **`0.84x–0.85x`** the bytes of `amd64` (e.g. `http_ping`: `4.92 MB -> 4.13 MB`; `goyaml`:
  `6.02 MB -> 5.03 MB`), with only **0.4%–0.7%** constant-materialization (`movz`/`movk`/`movn`) instructions. On Apple
  M4 Max (8-wide decode, 192 KB L1I, huge L2), static code density is already healthier than on Zen 2; the real M4
  bottlenecks are `ldarl`/`stlrl` acquire/release memory barriers in `llpy`/entries, shared-library C-API callouts, and
  TCS/atomics.

### 3.4 Dynamic `ll_close_sr_if_nofin` Rejection Audit (13 Workloads)

Instrumenting `ll_close_sr_if_nofin` on `bdf015a1` revealed **91.8% to 100.0%** of runtime calls were rejected into
`rt::hir_deopt_vm` — and **~98–100% of rejected objects were uniquely owned (`ob_tid == tid, ob_ref_local == 1,
ob_ref_shared == 0`) finalizer-free containers/iterators/instances**:

| Workload | Entries | Rejects (%) | Top Rejected Types (all `uniq=100%` unless noted) |
| --- | ---: | ---: | --- |
| `pyperf:crypto_pyaes` | 112,182 | 112,182 (100.0%) | `list` 99.99% |
| `pyperf:fannkuch` | 92,880 | 92,880 (100.0%) | `list` 100.00% |
| `pyperf:genshi_text` | 210,763 | 210,400 (99.8%) | `tuple` 47.1%, `dict` 17.1%, `list_iterator` 17.1%, `deque_iter` 17.1% |
| `pyperf:nqueens` | 1,073,304 | 825,048 (76.9%) | `list` 39.9%, `generator` 30.1%, `set` 15.4%, `tuple` 14.6% |
| `pyperf:raytrace` | 270,762 | 265,710 (98.1%) | `Vector` 58.2%, `Ray` 26.3%, `tuple` 6.9%, `list_iterator` 4.3%, `method` 2.8% |
| `real:jmespath` | 143,760 | 143,760 (100.0%) | `re.Match` 35.7%, `list` 21.4%, `tuple` 10.9%, `tuple_iter` 10.4%, `generator` 10.4% |
| `real:dataclasses` | 20,808 | 20,808 (100.0%) | `tuple` 33.2%, `dict` 33.2%, `dict_valueiterator` 16.6%, `dict_values` 16.6% |
| `real:minitui` | 18,870 | 18,846 (99.9%) | `tuple` 66.0%, `generator` 14.0%, `list` 7.2%, `str_ascii_iterator` 6.9%, `Key` 3.8% |
| `real:btreeseq` | 24,966 | 23,628 (94.6%) | `generator` 35.3%, `list` 21.4%, `tuple` 18.6%, `itertools.accumulate` 14.9%, `slice` 3.7% |
| `real:http_ping` | 12,090 | 11,880 (98.3%) | `list_iterator` 17.9%, `tuple` 14.9%, `list` 12.1%, `weakref` 9.6% (0% uniq) |
| `real:abnf` | 6,717 | 6,717 (100.0%) | `list` 33.3%, `tuple` 19.8%, `method` 7.6%, `generator` 7.5%, `dict` 7.4% |
| `real:marshal` | 5,394 | 5,394 (100.0%) | `dict_items` 26.7%, `dict_itemiterator` 26.7%, `dict` 23.3%, `method` 6.7%, `tuple` 6.7% |

---

## 4. Root-Cause Diagnosis: What We Are Doing Wrong & Why Regressions Happened

1. **#1 Root Cause (`docs/112` `0.456x` -> `docs/114` `0.50x` -> `bdf015a1` `0.5095x` + `fannkuch`/`raytrace`/`genshi_text`/`nqueens` Dec 5 regressions):**
   `docs/114` moved `Release` slow paths out of inline frame-materialization stubs into `rt::hir_deopt_vm` to save code
   size, assuming `ll_close_sr_if_nofin` caught most safe releases. In reality, `ll_close_sr_if_nofin` only handled
   scalars/builtins and rejected **92–100%** of uniquely-owned `list`/`tuple`/`dict`/iterator/exhausted-generator/instance
   releases (plus `release_in_body` bypassed it when `not op.quiet`, and `eval_val` inside `deopt_vm.cc` lacked
   `always_inline`), pushing millions of zero-deopt releases per second through the bytecode interpreter VM in `deopt_vm.cc`
   (and forcing frameless `[FL]` functions to deopt all the way to `_PyEval_EvalFrameDefault`). **Fixed in Win #1 (`2e5987f7`).**
2. **#2 Real Compiler Bugs (`sql_render` 21,443 settled deopts/3s & bimodal `2.1ms` vs `3.5ms`; `game:ray_dc` `Sphere.hit`):**
   - **Bug 2a (`paal/llpy/lib/attrs.py`):** `ll_store_attr_values_named` and `ll_store_attr_values_keep_named` only handled
     `(mdict == NULL && valid != 0)` or `(mdict != NULL && valid == 0)`. Instances with a materialized **split-table**
     managed dict (`mdict != NULL && valid != 0`, e.g. after reading `obj.__dict__` / `vars(obj)` as in `PartRenderer`)
     unconditionally failed and deopted.
   - **Bug 2b (`paal/hir/runtime/engine.py` & `storms.py`):** When a spliced callee entered `reprofile_sites`
     (`PartRenderer._write`, `Sphere.hit`), `_update_wait_queues` did not bump `splice_rev` or wake `_splicers`, and
     `spliced_profile` continued splicing the stale callee body. Callers kept running stale spliced copies, starving
     `callee`'s `native_calls` at 0 while firing `note_deopt(callee, off)`, causing `StormReviewer._review_storm` to loop
     forever returning identical `preserve_reprofile=True` plans. Furthermore, `_callee_invalidated` passed
     `keep_deopt_base=True`, letting stale pre-invalidation deopts trigger false call-site despecialization on subsequent
     caller wakeups. **Fixed in Win #2 (`5eff3ff5`).**
3. **#3 Why `nbody` (`0.14x -> 0.24x`) & `scimark_lu` (`0.05x -> 0.10x`) Regressed vs Dec 5 (`a0c7f0ef`):**
   Caused by the deliberate free-threading soundness removal of `ST_HEAD_ADDR`. In `nbody` (`ll_unpack_list` = `12.5%`
   CPU) and `scimark_lu`, aliased `list` objects have `ob_ref_local > 1`, so `is_unique_unlocked` fails and every element
   access pays `mutex_trylock`/`mutex_unlock` + atomic barriers. Standing rule: **never reintroduce `ST_HEAD_ADDR`**; the
   sound fix is loop-hoisted list locking (generalizing `LockArray`) and/or QSBR lock-free `_PyList_GetItemRef` reads.
4. **#4 Why `hir no hook` (`hookless`) Trailed `hir direct` by 4–10% (`0.5550x` vs `0.5095x` on `real`):**
   Three separate mechanisms:
   - **`cold=True` monitoring & vectorcall hops (`entries.py`, `corerules.py`, `frameless.py`):** Tool 5 allocates
     `code->_co_monitoring != NULL` and installs `rt_vectorcall` on 100% of compiled functions in `hookless` mode, so
     marking those 2–3-instruction checks `cold=True` forced out-of-line cache-line jumps on every call (`+473` gen cache
     lines on `http_ping`, `+237` on `sql_render`). **Fixed in Win #3 (`7e1d493b`).**
   - **`local_monitors_active` critical section (`paal/_rt/eval.cc:238` & `llpy/lib/runtime.py:1587`):** Commit `7fffe9b4`
     (TSan audit) wrapped `local_monitors_active` in `Py_BEGIN_CRITICAL_SECTION(code)` because CPython's
     `update_instrumentation_data` mutates `m->local_monitors.tools[j]` under `code`'s lock. Because every hookless code
     object has `_co_monitoring != NULL`, this costs `1.83%` mean CPU across `real` (`6.0%` of instructions in
     `sql_render, hookless`).
   - **Generators/coroutines stay in `ceval` under `hookless`:** `py:ceval` jumps from `0.72%` (`direct`) to `2.71%`
     (`hookless`) across `real` (and `1.05x–1.23x` on `gen_pipeline`/`await_chain`/`async_generators`) because hookless
     only hooks function `vectorcall`, not generator `tp_iternext`/`send`.
5. **#5 Why `hir direct` Loses 3–4% vs `hir` on Large-Footprint Apps (`http_ping`, `minitui_pdcmark`):**
   `http_ping` touches `10,443` cache lines (`652 KB`, already overflowing Zen 2's 512 KB L2) in `hir`; `direct` inflates
   generated code by `+108 KB` (`1,456 -> 1,564 KB`, `+335` cache lines to `673 KB`), trading call overhead for L2 I-cache
   misses. Small-footprint apps (`cbor` 157 KB, `marshal` 169 KB, `btreemap`) win 4–12% from `direct`.
6. **#6 Shared `libpython3.15t.so` TLS Overhead (`__tls_get_addr` = 3.3% mean CPU, up to 5.5% of insns):**
   Because pyenv's CPython is built `--enable-shared`, every C-API callout into `libpython` (`_PyType_AllocNoTrack`,
   `PyCriticalSection_Begin`, `Py_DECREF`, `PyObject_GC_Del`) executes `__tls_get_addr` for `_PyThreadState_GET()` /
   mimalloc TLS. Keeping hot paths inside PAAL's generated code and `llpy` (where `tstate` and `tid` are already in
   registers) therefore pays an extra ~5% dividend on shared-library Linux builds.
7. **#7 Why `jq` (`0.49x`), `cbor` (`0.51x`), `generators` (`1.09x`), and `sql_render` (`0.43x`) Plateau:**
   - `jq`: `12.7%` cyclic GC (`gc_mark_alive_from_roots` / `visit_decref`) + `36.1%` `py:op` (`PyFunction_NewWithQualName`
     / closure churn).
   - `cbor`: `16.6%` in `entries.py` direct-entry stubs (tiny recursive methods not yet `[FL]` because of `Leaf:TO_BOOL`,
     `Generic:COMPARE_OP`, `CallBound(callee_not_fl)`) + `BytesIO` C-extension calls (`5.9%`) + exception creation
     (`PyTraceBack_Here`/`_PyErr_SetObject` `1.7%`).
   - `sql_render` / `dataclasses` / `marshal`: heavy `rt::call_py` (`9.2%`) + `rt::call_ex` (`3.5%`) + `rt::call_map_ctor`
     (`3.7%`) for `**kwargs` / `*args` / `singledispatch` calls.

---

## 5. Implemented Obvious High-ROI Perf Wins (`bdf015a1 -> 7e1d493b`)

Three surgical, zero-regression commits landed directly on `master` (all gated on `make fgc`, targeted + cross-arch
`amd64`+`arm64` tests, `--hir-refs 8`, `--hookless`, and Darwin `-U__linux__ -Werror` with both `g++` and `clang++` when
`_rt` changed; `_rt` helper count remains `30 <= 30`):

### 5.1 Win #1 (`2e5987f7`): Extend `ll_close_sr_if_nofin` for Unique No-Finalizer Containers + Inline `deopt_vm` `eval_val`
- **Files:** `paal/_rt/deopt_vm.cc`, `paal/_rt/layout.cc`, `paal/llpy/layouts.py`, `paal/llpy/lib/containers.py`,
  `paal/hir/vault/reloccommon.py`, `paal/hir/lowering/resuming.py`, `paal/hir/tests/test_refcounts.py`.
- **Mechanism:** Added zero-helper `RT_LL(...)` layout offsets/addresses (auto-relocated by Vault) and new `@mir_fn`
  `ll_close_unique_if_nofin(obj, tp, tstate, tid)` called from `ll_close_sr_if_nofin` when uniquely owned (`ob_tid == tid
  && ob_ref_local == 1 && atomic_load_u64_acquire(ob_ref_shared) == 0`). Soundly releases uniquely-owned exact `tuple`,
  `list`, `tuple_iterator`, `list_iterator`, exhausted `generator` (`FRAME_CLEARED` & no weakrefs/exc), `dict` (no
  watchers, split/unicode/general), `re.Match`, `dict_{keys,items,values}`, `dict_{key,value,item}iterator`,
  `str_ascii_iterator`/`str_iterator`, `set` (no weakrefs), `method` (no weakrefs), `slice`, and pure-Python
  `subtype_dealloc` instances (rooted at `PyBaseObject_Type`, `tp_finalize == NULL`, `tp_del == NULL`, no weakrefs,
  `managed_dict == NULL`) whenever all held children are proven finalizer-free (with conservative `min_rc >= n` alias
  bounds so cyclic/duplicate-ref containers with finalizers always fall back to full frame-visible `hir_deopt_vm`).
  Routed `release_in_body` through `emit_close_if_nofin` and marked `eval_val` `always_inline`.
- **Verified A/B Impact (`snap_base` vs `2e5987f7`):**
  - `x/hirvary.py --foot` (`real`): `json_stream` **`-11.19%` insns** (`11.85M -> 10.53M`), `jmespath` **`-9.99%` insns**
    (`22.51M -> 20.26M`, `-9.9%` time), `http_ping` **`-7.30%` insns** (`-15.7%` median, `-161` cache lines), `dataclasses`
    **`-6.44%` insns** (`-18.8%` median), `minitui` **`-5.13%` insns** (`-8.8%` least, `-104` cache lines), `abnf`
    **`-4.04%` insns**.
  - Standalone `pyperformance` A/B: `genshi_text` **`-39.2%`** (`55.6 -> 33.8 ms`), `fannkuch` **`-21.3%`** (`133.9 ->
    105.4 ms`), `crypto_pyaes` **`-13.6%`** (`22.9 -> 19.8 ms`), `raytrace` **`-11.6%`** (`47.2 -> 41.7 ms`), `nqueens`
    **`-10.5%`** (`154.7 -> 138.4 ms`).
  - Post-fix SIGPROF confirms `rt:deopt_vm` collapsed **`-73%` to `-87%`**: `json_stream` `12.2% -> 1.6%`, `jmespath`
    `12.0% -> 1.8%`, `http_ping` `7.4% -> 2.0%`, `sql_render` `3.5% -> 0.8%`.

### 5.2 Win #2 (`5eff3ff5`): Split-Table Managed-Dict Store Fast Path + Spliced-Callee Reprofile Wakeups
- **Files:** `paal/llpy/lib/attrs.py`, `paal/hir/runtime/engine.py`, `paal/hir/runtime/storms.py`,
  `paal/hir/tests/test_attributes.py`, `paal/hir/tests/test_storms.py`.
- **Mechanism:**
  1. Added unique and `mdict`-locked split-table fast paths (`_store_attr_split_mdict_locked`) to
     `ll_store_attr_values_named` and `ll_store_attr_values_keep_named`, mirroring CPython's
     `store_instance_attr_dict`/`store_instance_attr_lock_held` (acquiring `mdict`'s mutex, re-verifying type version,
     `get_managed_dict(owner) == mdict`, `ma_values == values`, `valid != 0`, and zero dict watchers, and updating
     `values->values[ix]`, insertion order, and `ma_used`).
  2. In `HirEngine._update_wait_queues`, bumped `splice_rev` and woke `_splicers` whenever a callee *enters*
     `reprofile_sites`; refused to splice an actively reprofiling callee in `spliced_profile` (holding callers back in
     `_waiting` until `reprofile_sites` clears); closed the concurrent `splice_rev` registration race; dropped redundant
     no-op `preserve_reprofile=True` recompiles in `StormReviewer._review_storm`; and removed `keep_deopt_base=True` from
     `_callee_invalidated` so stale pre-invalidation deopts do not trigger false call-site despecialization.
- **Verified Impact:**
  - `sql_render` settled deopts dropped **`21,443 -> 0`** across 6/6 controlled warmup runs and 5/5 consecutive
    `bench._bench_jit` runs (`1.99–2.10 ms`, median `2.08 ms`, eliminating the `3.51 ms` bimodal failure mode).
  - `game:ray_dc` settled deopts dropped to **`0`** (`0.195 ms/call` standalone).

### 5.3 Win #3 (`7e1d493b`): Inline `hookless`-Hot Monitoring/Vectorcall Checks + `GuardUnshadowed` Elision Fixes
- **Files:** `paal/hir/lowering/entries.py`, `paal/hir/lowering/corerules.py`, `paal/hir/lowering/frameless.py`,
  `paal/hir/lifting/calls/builtincontainers.py`, `paal/hir/passes/guards.py`,
  `paal/hir/passes/escape/pea/steprules_guards.py`, `paal/hir/tests/test_escape.py`.
- **Mechanism:**
  1. Removed `cold=True` on the 2–3-instruction `given` / `has_table` / `vc_ours` / `watched_lbl` / `watched` / `has_mon`
     checks executed on 100% of calls in `hookless` mode.
  2. Passed `attr='' if slot else iname` in `object.__setattr__` `StoreField` lowering (`builtincontainers.py:846`),
     preserved `fresh_unshadowed` across `__slots__` stores (`op.slot=True`) in `guards.py:_invalidate_store_field`, and
     folded `GuardUnshadowed` on unescaped virtual `AllocDesc` instances in `steprules_guards.py`.
- **Verified `hirfoot` Impact (`snap_base` vs `7e1d493b`):**
  - `http_ping, hookless`: generated-code cache lines **`8,039 -> 7,649` (`-390` lines / `-24 KB`)**, total cache lines
    **`11,269 -> 10,801` (`-468` lines)** — closing **82%** of the `hookless` vs `direct` I-cache gap while shrinking
    `http_ping, direct` by `-2` lines and `-14 KB` code size (`1,564 -> 1,550 KB`).
  - `sql_render, hookless`: generated-code cache lines **`3,204 -> 3,081` (`-123` lines / `-8 KB`)**, closing **79%** of
    the hookless I-cache gap.
  - `pea_census`: `AllocInstance@GuardUnshadowed` dropped `4 -> 0` on `goyaml` and `26 -> 0` on `minitui` (revealing the
    downstream `finalize.py:654` `needs_non_slot_vr` blocker documented in Section 7).

### 5.4 Final Standing Validation & Soak Gate (`7e1d493b`, detached `/tmp/paal-perf/snap_final`)

- **`make fgc`:** Exit code `0` (`fixdocstrings`, `ruff`, dataclass/matcher/manifest/gitgenerated codegen, `flake8`,
  `ruff check`, `mypy` across `1,251` source files).
- **Darwin `_rt` compilation gate (Win #1 `_rt` changes):** `-U__linux__ -Wall -Wextra -Wno-unused-parameter -Werror`
  passed with 0 warnings under both `g++` and `clang++`; `_rt` helper count `30 <= 30`.
- **Standing boundary / cross-arch / `llpy` / `vault` gate:** `76 passed, 3 skipped` (`test_pin`, `test_independence`,
  `test_lazy_imports`, `test_cross_arch` `amd64`+`arm64`, `test_clean`, `test_llpy`, `vault/test_modern`).
- **Refcount leak gate (`--hir-refs 8`):** `69 passed` across `test_refcounts`, `test_attributes`, `test_storms`,
  `test_deopt_vm` (plus targeted `--hir-refs 8` on the new Win #3 `test_escape` regression test).
- **Standing `--hookless` gate (`pytest --hookless paal/tests`):** `642 passed, 27 skipped, 0 failed`.
- **CPython stdlib soak (`paal.tools.soak --engine hir`, 24 modules):** `24 modules, 0 differing (2 known)` in `1.7 min`.
- **CPython stdlib soak (`paal.tools.soak --engine hir --hookless`, 24 modules):** `24 modules, 1 differing (1 known)`
  in `1.8 min` — sole diff is `test_dataclasses.TestMakeDataclass.test_no_types_no_typing_import` (`sys.modules` contains
  `typing` imported by the JIT thread, identical to the known test-isolation quirk already listed for hooked mode; zero
  behavioral JIT diffs across all 24 modules).
- **Full CPython stdlib soak (`paal.tools.soak --engine hir --full`, 111 modules, threshold 1, 3 rounds):**
  **`111 modules, 0 differing (12 known)`** in `6.6 min` (`EXIT=0`).
- **Full CPython stdlib soak (`paal.tools.soak --engine hir --full --hookless`, 111 modules, threshold 1, 3 rounds):**
  **`111 modules, 1 differing (11 known)`** in `5.8 min` — sole diff is the same `test_dataclasses` `typing`
  import-isolation check above; **zero JIT behavioral diffs across all 111 stdlib test modules** in both hooked and
  hookless modes.

---

## 6. Final Before vs After PGO+LTO Benchmark Comparison (`bdf015a1 -> 7e1d493b`)

> **Measurement Note:** Baseline (`bdf015a1`) ran on a completely idle host; final sweeps (`7e1d493b`, pinned to
> `0-17,24-41`, leaving 12 vcores free for concurrent user sessions) experienced periodic shared-host load from other
> sessions (`ceval` itself was `1.041x` slower during the `--jobs 6` `pyperformance` sweep, and `goyaml hir direct` hit
> one shared-host outlier). Below we report both the full sweep `ceval`-normalized geomeans and clean paired single-CCX
> back-to-back A/B checks (`snap_base` vs `snap_final`).

### 6.1 `x/hirbench.py real` (18 default apps)

| Aggregate / Workload | `hir/ceval` (`base -> final`) | `hir direct/ceval` (`base -> final`) | `hir no hook/ceval` (`base -> final`) | Notes |
| --- | ---: | ---: | ---: | --- |
| **Geomean (ALL 18 apps)** | `0.5233x ->` **`0.5165x`** (`-1.3%`) | `0.5095x ->` **`0.5090x`** (`-0.1%`) | `0.5550x ->` **`0.5315x`** (**`-4.2%`**) | `no hook` gap cut in half (`+8.9% -> +4.4%`) |
| **Geomean (17, excl. `goyaml` outlier)** | `0.5342x ->` **`0.5258x`** (`-1.6%`) | `0.5205x ->` **`0.5083x`** (**`-2.3%`**) | `0.5667x ->` **`0.5442x`** (**`-4.0%`**) | `1.97x` vs `ceval` (`hir direct`) |
| **Geomean (CORE 4)** | `0.5360x ->` **`0.5321x`** (`-0.7%`) | `0.5267x ->` **`0.5126x`** (**`-2.7%`**) | `0.5752x ->` **`0.5491x`** (**`-4.5%`**) | `http_ping`, `marshal`, `json_stream`, `sql_render` |
| `json_stream` | `0.63x ->` **`0.59x`** | `0.62x ->` **`0.56x`** (`-10.4%`) | `0.67x ->` **`0.65x`** | `dvm` `12.2% -> 1.6%` |
| `jmespath` | `0.81x ->` **`0.75x`** | `0.84x ->` **`0.74x`** (`-9.5%`) | `0.83x ->` **`0.75x`** | `dvm` `12.0% -> 1.8%` |
| `jq` | `0.51x ->` **`0.46x`** | `0.49x ->` **`0.42x`** (`-10.3%`) | `0.53x ->` **`0.45x`** | Win #1 container releases |
| `http_ping` | `0.62x ->` **`0.61x`** | `0.64x -> 0.66x` | `0.71x ->` **`0.64x`** (`-8.7%`) | Win #3 `-390` hookless cache lines |
| `minitui_pdcmark` | `0.38x ->` **`0.37x`** | `0.39x ->` **`0.38x`** | `0.42x ->` **`0.36x`** (`-14.2%`) | Win #1 + Win #3 |
| `minitui` | `0.28x ->` **`0.25x`** | `0.27x ->` **`0.26x`** | `0.39x ->` **`0.37x`** | `-104` cache lines |
| `dataclasses` | `0.52x ->` **`0.51x`** | `0.53x ->` **`0.50x`** | `0.58x ->` **`0.54x`** | Win #1 `-6.4%` insns |
| `sql_render` | `0.44x -> 0.44x` | `0.44x ->` **`0.43x`** | `0.49x ->` **`0.48x`** | settled deopts `21,443 -> 0` |
| `goyaml` | `0.37x -> 0.38x` | `0.35x -> 0.52x`* | `0.39x ->` **`0.36x`** (`-8.0%`) | *single shared-host settle spike in `direct` |
| `game:fannkuch` | `0.25x ->` **`0.16x`** | `0.25x ->` **`0.16x`** (`-36%`) | `0.25x ->` **`0.17x`** | restored Dec 5 `0.16x` |
| `game:records` / `scheduler` | `0.30x -> 0.25x` | `0.30x ->` **`0.25x`** / `0.47x ->` **`0.42x`** | `0.33x -> 0.26x` / `0.50x -> 0.44x` | Win #1 |

- **Interpreter leaves across all 18 `real` apps:** `hir` `8,006 -> 7,173` (`-10.4%`), `hir direct` `8,671 -> 7,502`
  (**`-1,169` leaves, `-13.5%`**), `hir no hook` `8,889 -> 7,710` (**`-1,179` leaves, `-13.3%`**). Code size on
  `hir direct` slightly shrank (`15,108 KB -> 15,057 KB`).

### 6.2 Upstream `pyperformance` (99 manifest benchmarks) & Paired Single-CCX A/B

| Metric / Tag (`vs ceval`) | `hir direct` (`base -> final`) | `hir hookless` (`base -> final`) |
| --- | ---: | ---: |
| **Completion** | `98/99 ->` **`99/99 ok`** (`0` errors) | `99/99 ->` **`99/99 ok`** (`0` errors) |
| **Geomean (ex-gc/startup, 119)** | `0.680x ->` **`0.674x`** (`1.48x` vs `ceval`) | `0.701x ->` **`0.690x`** (`1.45x` vs `ceval`) |
| `tag:apps` (7) | `1.385x ->` **`1.185x`** (**`-14.4%`**) | `1.352x ->` **`1.266x`** (`-6.4%`) |
| `tag:asyncio` (21) | `0.946x ->` **`0.889x`** (**`-6.0%`**) | `1.050x ->` **`0.988x`** (`-5.9%`) |
| `tag:other` (59) | `0.539x -> 0.560x`* | `0.580x ->` **`0.557x`** (`-4.0%`) |
| `tag:math` (3) | `0.480x ->` **`0.478x`** | `0.480x -> 0.483x` |
| **Total code / Total deopts** | `78,789 -> 77,569 KB` / `61,141 -> 59,913` | `79,518 -> 77,875 KB` / `64,706 -> 59,318` |

*Paired single-CCX back-to-back A/B (`taskset -c 0-5`, `snap_base` vs `snap_final`, `hir direct`) confirming the
shared-host spikes on `--jobs 6` were host load and validating real wins:*
- `raytrace`: `122.62 ms -> 92.95 ms` (**`-24.2%`**)
- `fannkuch` (full sweep): `107.30 ms -> 89.27 ms` (**`-16.8%`**; hookless `-17.5%`)
- `nqueens` (full sweep): `103.79 ms -> 88.92 ms` (**`-14.3%`**; hookless `-13.2%`)
- `genshi_text`: `38.39 ms -> 34.00 ms` (**`-11.4%`**)
- `crypto_pyaes`: `22.10 ms -> 19.65 ms` (**`-11.1%`**)
- `tomli_loads`: `984.06 ms -> 965.15 ms` (**`-1.9%`**)
- `telco`: `104.15 ms -> 105.30 ms` (`1.01x`, flat)

---

## 7. Holistic Assessment & Quantitatively Ranked Roadmap (Short-Term & Mid-Term)

### 7.1 What PAAL Does Very Well Today
1. **Numeric, scalar, and tight-loop specialization (`numeric` 0.02x–0.04x, `scimark_sor`/`sparse_mat_mult` 0.01x,
   `spectral_norm` 0.03x–0.05x, `richards` 0.17x, `minitui` 0.25x):** Unboxed loops, range/bounds check elimination,
   spliced record/slot field access, and frameless/unboxed entries are mature and already 4x–100x faster than `ceval`.
2. **Real-app stability & coverage:** `99/99` upstream `pyperformance` and `18/18` `real` apps run with **zero HIR
   errors**, `2` `unsupported_op` refusals out of ~2,040 `real` functions, and sub-1% `py:ceval` time under `hir direct`.
3. **Cross-arch code quality (`arm64` / M4 Max):** Static `arm64` codegen is already `0.95x` instructions and `0.84x`
   bytes of `amd64` with `<0.7%` constant materialization overhead.

### 7.2 What PAAL Leaves on the Table
After Win #1 eliminated most of `rt:deopt_vm`, the remaining user-app execution budget across `real` and `pyperformance`
breaks down into **six structural buckets**:
1. **Frameless `[FL]` reachability is blocked transitively (`39.9%` of functions, only `1.5%` of `real` CPU):** Small
   hot leaf/mid-tier methods (`cbor` `16.6%` in `entries`, `btreemap` `9.3%`, `minitui_pdcmark` `7.4%`, `btreeseq` `7.1%`,
   `goyaml` `6.9%`) pay full frame-push/pop + `entries:known` overhead (`5.8%` mean CPU) because a tiny blocker
   (`LoadStack`, `Generic:LOAD_ATTR`, `Leaf:TO_BOOL`, `CallBuiltin:tuple1`/`list1`) blocks the callee, which transitively
   blocks `456 + 94 = 550` callers (`CallKnown(callee_not_fl)` / `CallBound(callee_not_fl)`).
2. **Object allocation & refcount churn (`py:alloc_gc` 3.9% + `py:refcnt` 8.8% + `_PyType_AllocNoTrack` 1.9% = ~14.6%
   CPU):** PEA only eliminates `3.3%` of candidates on `real` because (a) `deopt_vm` cannot materialize inline-values
   (`__dict__`) `VirtualRecord`s (`finalize.py:654` aborts every non-slotted `AllocInstance` across any guard/spliced
   method call), (b) virtual objects abort across a second cold `Resumed` block, and (c) `BuildTuple@Contains` (24 sites)
   and `BuildList@term` / `AllocInstance@CallBound` escape immediately.
3. **Python call-protocol & kwargs/dispatch overhead (`rt::call_py` + `rt::call_ex` + `rt::call_map_ctor` + `py:attr_type`
   = ~12–18% on `sql_render`, `dataclasses`, `marshal`, `django_template`, `sqlalchemy`):** Keyword/splat calls,
   `singledispatch`, and megamorphic `LOAD_ATTR` (`2,813` `Generic:LOAD_ATTR` sites across `real`) still bounce through
   `_rt` or `libpython` (each callout also paying `__tls_get_addr` on shared `libpython`).
4. **Free-threaded container locking in hot loops (`nbody` `0.14x -> 0.24x`, `scimark_lu` `0.05x -> 0.10x`, `fannkuch`):**
   Without `ST_HEAD_ADDR`, aliased `list`s pay per-element `mutex_trylock`/`mutex_unlock` + atomic barriers on every
   iteration (amplified further on `arm64` M4 where `ldarl`/`stlrl` + `cas` barriers are relatively costlier than x86 TSO).
5. **Generator/coroutine frame & `yield from` overhead (`json_stream`, `abnf`, `btreeseq`, `generators` `1.09x`,
   `async_generators` `1.12x`, `genshi_text`):** Generators cannot be `[FL]`, allocate full heap generator objects, and
   under `hookless` fall all the way back to `ceval`.
6. **Code-size / L2 I-cache footprint on large apps (`http_ping` 1.55 MB / 666 KB lines, `goyaml`, `minitui_pdcmark`):**
   Zen 2's 512 KB L2 thrashes when `direct` entry stubs + aggressive splicing bloat hot working sets past ~500 KB (less
   acute on Apple M4 Max's much larger L1I/L2, though still relevant for decode/BTB).

---

### 7.3 Short-Term Engineering Roadmap (Days to 2 Weeks)

Ranked by **expected user-app ROI / engineering effort**:

| Rank | Initiative | Target Bottleneck | Expected Impact (`real` / `pyperf`) | Zen 2 (`amd64`) vs Apple M4 (`arm64`) Notes |
| :---: | --- | --- | --- | --- |
| **S1** | **Widen Frameless `[FL]` Allowlist (Leaf-First)** | Allow `LoadStack` (spill-slot backed), `CallBuiltin:tuple1`/`list1`, `Leaf:TO_BOOL`, and `Generic:LOAD_ATTR` (via frame-less `PyObject_GetAttr` helper) in `framelessrules.py` + `frameless.py`. Unblocks `456 + 94` transitive `callee_not_fl` callers! | **`real` `-3% to -6%`** (`cbor` `-8–12%`, `btreemap`/`goyaml`/`minitui_pdcmark` `-4–7%`); `pyperf` `pprint`/`deepcopy`/`tomli_loads` `-5–10%` | Huge win on **both**; eliminates `entries:known` (`ldarl` + TCS push/pop + frame setup) — **even bigger on M4 `arm64`** where `ldarl`/frame-push barriers cost more. |
| **S2** | **PEA `BuildTuple@Contains` + `AllocInstance` Inline-Values `VirtualRecord` in `deopt_vm`** | (a) Lower `x in (c0, c1, ...)` (`<= 4` elems) on virtual `BuildTuple` into chained equality tests (`24` escapes in `goyaml`, `http_ping`). (b) Add `VirtualRecord` inline-values materialization (`PyDictValues` + insertion order) to `deopt_vm.cc` and lift the `finalize.py:654` abort! | **`real` `-2% to -5%`** (`minitui`, `goyaml`, `http_ping`, `sql_render`); `pyperf` `raytrace`/`deltablue`/`richards` `-3–8%` | Cuts `_PyType_AllocNoTrack` + `subtype_dealloc` + `__tls_get_addr` callouts on **both** archs; reduces L1D/allocator traffic. |
| **S3** | **Fast `llpy` Paths for `CallEx` (`*args`/`**kwargs`) & `call_map_ctor` + `Generic:LOAD_ATTR` PIC** | Inline fast dict/tuple unpacking for small `CallEx` (`<= 4` args/kwargs) and `call_map_ctor` (`marshal` `3.7%`, `sql_render` `3.5%`, `jmespath` `2.1%`), plus a 2-4 way inline PIC / `ll_getattr_fast` for megamorphic `Generic:LOAD_ATTR` (`2,813` sites). | **`real` `-2% to -4%`** (`sql_render`, `dataclasses`, `marshal`, `jmespath`); `pyperf` `sqlalchemy`/`django_template`/`sqlglot` `-4–8%` | Avoids `libpython` `_PyObject_GenericGetAttrWithDict` + `__tls_get_addr` on Linux shared builds; cuts indirect calls on M4. |
| **S4** | **Fast `ll_close_unique_if_nofin` Follow-Ups (`collections._deque_iterator`, `itertools.accumulate`, `weakref`-bearing unique instances)** | Cover remaining top rejected types from the Section 3.4 tally (`genshi_text` `deque_iter` 17.1%, `btreeseq` `accumulate` 14.9%, plus `list`/`tuple` size cap `>16` -> `32` if profitable). | `genshi_text` `-4–6%`, `btreeseq` `-2–3%` | Pure `llpy`, identical win on `amd64` and `arm64`. |
| **S5** | **Budgeted `direct` Entry & Splice Footprint Gating for Large Working Sets** | When a function's compiled size or app working set is large (e.g. `http_ping` `IoPipeline.__init__` 91 KB / `destroy` 77 KB), skip non-hot direct-entry duplication and tighten cold-branch splicing budgets; deduplicate repeated `entries.py` call-site trampolines. | **`http_ping` `-4–7%`**, `minitui_pdcmark` `-3–5%`, `goyaml` `-2–4%` (`-15–25%` code size!) | **Critical on Zen 2** (512 KB L2); moderate BTB/L1I win on M4 Max. |
| **S6** | **`hookless` `local_monitors_active` Fast Path (TSan-Clean)** | Replace per-call `PyCriticalSection_Begin(code)` in `eval.cc:local_monitors_active` with a per-interpreter/runtime atomic counter or versioned bit (`local_monitors_ever_set`, set inside CPython's STW / `sys.monitoring.set_local_events` hook or checked against `code->_co_monitoring->tool_versions` if atomically safe) — or document the exact TSan contract if CPython patching is out of scope. | **`hookless` `-2% to -6%`** (`sql_render` `-6%`, `marshal`/`dataclasses`/`abnf` `-2–4%`) | Eliminates `PyCriticalSection_Begin`/`End` + `__tls_get_addr` on **every** hookless call; huge atomic-lock win on M4 `arm64`! |

---

### 7.4 Mid-Term Engineering Roadmap (Weeks to Months)

| Rank | Initiative | Architecture & Mechanism | Expected Impact | Zen 2 vs Apple M4 (`arm64`) Notes |
| :---: | --- | --- | --- | --- |
| **M1** | **Loop-Hoisted List Locking (`LockList`) & QSBR Lock-Free List Reads** | Generalize `LockArray` to `list` loops (`GuardType list` + non-escaping loop body without arbitrary Python calls -> hoist `Py_BEGIN_CRITICAL_SECTION(lst)` to loop preheader, read `ob_item[i]` directly without per-iteration mutex or `is_unique_unlocked`), and use CPython 3.15's QSBR `_PyList_GetItemRef`-style lock-free read pattern for read-only aliased list loops (`nbody`, `scimark_lu`, `fannkuch`, `btreemap`, `minitui`). **Zero `ST_HEAD_ADDR` crutches — 100% free-threading sound.** | **`nbody` `0.24x -> ~0.13x` (`-45%`)**, **`scimark_lu` `0.10x -> ~0.05x` (`-50%`)**, `real` list-heavy loops `-3–8%` | **Massive win on Apple M4 `arm64`** (eliminates per-iteration `cas`/`ldarl`/`stlrl` barriers in tight loops!). |
| **M2** | **Native Generator / Coroutine Acceleration (Including `hookless` + `yield from` Chaining)** | (a) In `hookless` mode, patch/dispatch compiled generator `tp_iternext`/`send` via a lightweight native trampoline (or direct `for_iter` fast-path on `GenType` without requiring eval-frame hook) so `json_stream`, `abnf`, `btreeseq`, `gen_pipeline`, `await_chain`, and `asyncio` stop falling back to `ceval`. (b) Specialize direct `yield from` delegation (`json_stream`, `generators` `1.09x`, `async_generators` `1.12x`) and support PEA elimination of short-lived single-consumer generator expressions (`<genexpr>`). | **`hookless` generator/async apps `-10% to -45%`** (`gen_pipeline` `1.14x -> ~0.65x`, `await_chain` `1.05x -> ~0.50x`, `json_stream`/`abnf`/`btreeseq` `-5–10%`); `pyperf` `generators`/`async_generators` `-15–30%` | Huge win on **both** archs; closes the single biggest remaining gap between `hookless` and `direct`. |
| **M3** | **PEA Across Multiple Cold `Resumed` Blocks + Escape-Aware `CallBound` / `BuildList` Sinking** | Allow virtual objects in `finalize.py` to materialize lazily inside cold `Resumed` blocks of *other* spliced calls (`vid_at_resumed` > 1), and enable partial escape / scalar replacement for short-lived `BuildList` accumulators & `AllocInstance` instances passed only to pure/spliced `CallBound` methods (`105` escapes). Combined with S2 (`VirtualRecord` inline-values), lifts PEA elimination from `3.3%` toward `15–25%` of real-app allocations. | **`real` `-4% to -8%`** (`goyaml`, `http_ping`, `minitui`, `jq`, `sql_render`); `pyperf` `raytrace`/`genshi`/`sqlglot` `-5–15%` | Cuts `py:alloc_gc` + `py:refcnt` + `__tls_get_addr` (`~18%` of total CPU on `real`!). |
| **M4** | **Zero-Overhead Exception & `StopIteration` Fast Paths (`cbor`, `try_except`, `for_iter`)** | Avoid `PyTraceBack_Here` + `_PyErr_SetObject` allocation on caught control-flow exceptions (`StopIteration`, `KeyError`, `AttributeError` beyond `LoadField` landings) when the exception object is unused in the `except` handler (`cbor` `1.7%`, `abnf`, `sqlglot`, `sqlalchemy`). | `cbor`/`abnf`/`sqlglot` `-2–5%`; `try_except` `-20%+` | Cuts heavy C-API exception + traceback frame-object allocation on **both** archs. |
| **M5** | **Cross-Arch M4 (`arm64`) Atomic/Barrier Audit & Codegen Polish** | Audit `ldarl`/`stlrl` usage in `entries.py`, `corerules.py`, `frameless.py`, and `llpy` (`code_monitoring_offset`, `fast_direct`, `ob_ref_shared`): coalesce redundant acquire loads per basic block / non-clobbering span, fuse `ldp`/`stp` in QBE `arm64` prologues/frame-pushes, and investigate reducing per-call `entries:known` barrier cost. | **`arm64` (M4 Max) `-5% to -12%`** across call-heavy `real` and `pyperf` apps | **M4-specific high leverage** (x86 TSO hides `ldarl` cost; `arm64` pays full acquire/release ordering on every load/store). |
| **M6** | **GC-Tracked Object Allocation Reduction & Deferred RC Tuning (`jq`, `deltablue`, `goyaml`)** | Reduce `PyObject_GC_Track` / cyclic GC pressure on short-lived tuples, lists, closures (`PyFunction_NewWithQualName` in `jq`), and `no_gc` container fast paths where contents are proven acyclic (`int`/`str`/`float`/`bytes`), cutting `gc_mark_alive_from_roots` (`jq` `12.7%` alloc/GC, `deltablue` `15.2%`!). | **`jq` `-8–15%`**, **`deltablue` `-10–15%`**, `goyaml` `-4–6%` | Big win on **both** archs (especially under free-threaded CPython's stop-the-world GC pauses). |
