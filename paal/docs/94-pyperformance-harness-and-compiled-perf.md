# 94 - Upstream `pyperformance` harness and compiled-code optimizations

2026-11-27, following docs/93 (`bad9c20`): a 10-hour work chunk (`ed0af09..9098924`, 9 commits) roping in
upstream `https://github.com/python/pyperformance` as a git submodule in `ref/pyperformance`, building a 4-engine
benchmarking harness (`paal/tools/bench_pyperf.py`, `x/pyperfbench.py`), establishing a full-suite baseline across
all 99 MANIFEST benchmarks, and executing five targeted correctness and compiled-code optimization waves surfaced by
`pyperformance` — while keeping all existing `real`/`glue`/`glue2` workloads fast and preserving every architectural
invariant (`paal/_rt/` flat at 4 `.cc` files, `paal/rote` strictly independent of `paal/hir`, full `qbe`/`asm` text
parsing/rendering intact, and `arm64`/Darwin first-class).

**Environment & interpreter:** AMD Ryzen Threadripper 3960X (48 vcores; concurrency capped `<= 44`). Host interpreter:
**CPython 3.14.10t** (`--enable-shared --disable-gil --enable-optimizations --with-lto`, GCC 13.3.0 **PGO+LTO**).
Cross-compiled **aarch64 CPython 3.14.10t** + `paal._rt` verified under `qemu-aarch64` in an isolated detached worktree;
Darwin compile-checked with `-U__linux__ -Wall -Wextra -Werror`.

## The short version

1. **Harness & submodule (`ed0af09`).**
   Added `ref/pyperformance` (`c3550b5`) as a git submodule, a dedicated `.venv-pyperf` built against host
   CPython 3.14.10t, and `paal/tools/bench_pyperf.py` / `x/pyperfbench.py` / `paal/tools/pyperf_site/sitecustomize.py`
   running all 99 MANIFEST benchmarks (127 sub-benchmarks) across `ceval`, `rote`, `hir hookless`, and `hir direct`
   with in-process JIT settling, JSON checkpointing, and `--compare` diffs.
2. **Wave 0 — Correctness & GC hygiene (`6f2a780`).**
   - Fixed a `docutils` SIGSEGV caused by `lifter.py` joining pending-local values across flagged control flow.
   - Deferred `import paal` lazily inside `sitecustomize.py` so `ceval` runs cleanly without importing `paal` and
     `pickle_pure_python` / `unpickle_pure_python` no longer fail on C-accelerator `_pickle` pre-import checks.
   - Added HIR `Graph.dispose()` and skipped unused `format_graph` text rendering in `compiling.py`.
3. **Wave 1 — Settled-tier probes, hookless churn, and compiler GC cycles (`23edfe8`).**
   - Stopped emitting profiling probes in settled optimizing compiles (`probes = () if plan.settled else tier.probes()`),
     raised `PAAL_DEOPT_SITES` `8 -> 32`, raised `MAX_STORMS` `4 -> 8`, capped `hookless_queued` at `64`, skipped
     `monitoring_disable` for generators/coroutines/non-functions, cached `paal_rt_monitored_ivers`, and fast-delegated
     `paal_vectorcall_entry`.
   - Eliminated **all** compiler cyclic garbage (`95,497 -> 0` cycles per `compile_code`) via iterative stacks across
     6 passes + `dispose()`, fixing `gc_traversal` (`AssertionError` on `collected == 0`) and cutting compiler memory
     churn across the entire suite.
4. **Wave 2 — Polymorphic `STORE_ATTR`, storm re-profiling, and QBE `Ref` table trim (`8cd629a`).**
   - Moved `STORE_ATTR` onto `Receivers` and added 2..6-way `AttributeRules._polymorphic_store` PICs.
   - Added one-shot storm re-profiling in `engine.py` so sites that hit a monomorphic guard storm re-collect runtime
     observations and upgrade to a PIC instead of immediately despecializing.
   - Trimmed preallocated `Ref` tables in `paal/qbe/types.py` (`30,598 -> 3,392` preallocated refs).
5. **Wave 3 — `END_SEND`, polymorphic `TO_BOOL`, `MakeGen1`, identity ctors, `SetFuncAttr`, in-tier `Receivers` re-profiling (`6b33dd0`).**
   - Inlined `END_SEND`, added `MakeGen1` (`paal_make_gen1`) and `SetFuncAttr` (`paal_set_function_attribute`), moved
     `TO_BOOL` and `GET_YIELD_FROM_ITER` onto `Receivers`, added 2..6-way `_polymorphic_truth`, added identity builtin
     constructors (`str`/`int`/`float`/`bytes`/`tuple`, `float(int) -> IntToFloat`), and upgraded storm re-profiling to
     stay in `OPTIMIZING` tier with selective `only[...]` instrumentation.
6. **Wave 4 — Polymorphic `int | float`, `array('d')`, `__setitem__` splicing, `VirtualTuple` subscript elision (`2adcdd6`).**
   - Added `PAAL_SEEN_NUMBER = 3` and `UnboxNumber` (`ops.py`, `mirlowering.py`, `folding.py`, `guards.py`,
     `hoisting.py`, `refcounts.py`), polymorphic `int | float` arithmetic (`_polymorphic_number_binary` preserving exact
     `int` vs `float` result semantics; direct `FloatBinary` for `/` or float operands) and comparisons (`UnboxNumber` +
     `FloatCompare`), and extended in-tier storm re-profiling to `OperandTypes`.
   - Added portable `PyObject_GetBuffer`/`PyBuffer_Release` `array('d')` subscripting (`paal_array_get_double` /
     `paal_array_set_double`, `ArrayDoubleItem` / `StoreArrayDouble`), `__setitem__` dunder splicing (`rotate_setitem`
     in `inlining.py`, `STORE_SUBSCR` in `resuming.py`), and `VirtualTuple` elision in `lifter._build_container` for
     `BUILD_TUPLE` feeding subscript/store/unpack (e.g. `M[i, j]`).
   - Fixed a QBE `.Lfp0` PC32 relocation bug when `FoldConstants` folded `IntToFloat(ConstInt)`.
7. **Wave 5 — Integer `array`, `bytes` pure keys/concat/eq, `ListSlice`, `Tuple2Eq` elision, `IntBinary`/`IntBitop`, loop `promote_after=2`, `_settle_task` fix (`b4a45e5`, `b4e4b87`, `9098924`).**
   - Added portable integer `array.array` ops (`paal_array_get_int` / `paal_array_set_int`, `ArrayIntItem` /
     `StoreArrayInt`) with consumer element-kind inference (`_array_elem_kind`).
   - Added `bytes` to `_PURE_KEYS` (`paal_pure_key_hash` / `paal_pure_key_equal` pure C `memcmp`, leaving `bytes` vs
     `bytearray` uncertain), plus `BytesConcat`, `BytesEqual`, `TupleEqual`, `Tuple2Eq` (folding `BuildTuple 2 +
     TupleEqual` in `EscapeAnalysis`), and `ListSlice` (covering both `BINARY_SLICE` and constant `slice(a, b, None)` in
     `BINARY_OP 26` for `list` and `str`).
   - Added `Xor`/`Shl`/`Rem` MIR nodes, compact `IntBinary` (`&`, `|`, `^`, `<<`, `>>`, `//`, `%`), and 64-bit
     `IntBitop` (`paal_int_bitop` via `PyLong_AsLongLongAndOverflow`) for general/32-bit unsigned ints (fixing
     `crypto_pyaes` from `1.08x` compact-deopt regression to `0.58x`).
   - Folded large `Const(int)` -> `ConstFloat(float(obj))` in `_float_of` / `_number_val` (eliminating all **4.2M
     deopts** in `scimark_monte_carlo`), restricted unboxed numeric `COPY` to value-only chained comparisons (`b4e4b87`),
     added loop-aware `promote_after = 2` (`has_loop`), fixed `_settle_task` in `bench_pyperf.py` so slow
     single-call-per-iter benchmarks settle past `hir_first`, and hardened `test_todays_paths_keep_refcounts_balanced`
     with a compile-free measurement window (`9098924`).

---

## 1. Harness architecture (`ref/pyperformance`, `paal/tools/bench_pyperf.py`, `x/pyperfbench.py`)

- **Submodule**: `ref/pyperformance` tracks upstream `https://github.com/python/pyperformance` at commit `c3550b5`
  (99 MANIFEST entries expanding to 127 sub-benchmarks, matching `ref/qbe`, `ref/cpython`, `ref/pypy`, `ref/cinderx`).
- **Isolation & reproducibility**: Each `(manifest_benchmark, engine)` pair executes in its own fresh OS process under
  `.venv-pyperf/bin/python` (linked against the exact same PGO+LTO CPython 3.14.10t binary as `.venv/bin/python`,
  deterministic `PYTHONHASHSEED=0` by default).
- **In-process steady-state settling (95 of 99 MANIFEST entries)**: `run_benchmark.py` runs as `__main__` with
  `--in-process`. Module imports and benchmark setup run first; right before each `pyperf` task calibrates loops or
  records timed values, `sitecustomize.py` lazily imports `paal`, installs the requested engine (`rote`,
  `hir hookless`, or `hir direct`), and drives the benchmark task until background compilation settles (`wait_jit_idle`
  with zero new compiles across calm passes and past `hir_first` promotion).
- **Subprocess startup benchmarks (4 entries)**: `2to3`, `python_startup`, `python_startup_no_site`, and
  `stdlib_startup` use `runner.bench_command` and measure cold subprocess startup with `sitecustomize.py` active unless
  `-S` disables `site`.
- **CLI & reporting**: `x/pyperfbench.py` supports `--setup-venv`, `--list`, `--group`, `--exclude`, `--columns`,
  `--fast` / default (5 values, 2 warmups, `min-time=0.1s`) / `--rigorous`, incremental `--json-out` checkpointing
  after every benchmark, and `--compare A.json B.json`.

---

## 2. Quiet-machine `pyperformance` results (`ed0af09` baseline -> `9098924` final)

Both runs used identical quiet-machine parameters (`values=5`, `warmups=2`, `min-time=0.1s`, `threshold=2`,
`settle-timeout=60s`, `timeout=180s`, `PYTHONHASHSEED=0`, PGO+LTO CPython 3.14.10t). Ratios `< 1.00x` mean faster than
`ceval`.

### Headline summary

| metric | baseline `rote` | baseline `hir hookless` | **final `hir hookless`** | baseline `hir direct` | **final `hir direct`** |
|---|---:|---:|---:|---:|---:|
| MANIFEST benchmarks ok | 97 / 99 | 95 / 99 | **98 / 99**\* | 95 / 99 | **99 / 99** |
| geomean vs `ceval` (in-process, all ok) | 1.098x (119) | 0.952x (117) | **0.875x (117)** | 0.909x (117) | **0.853x (121)** |
| geomean vs `ceval` (in-process, common ok) | — | 0.952x (113) | **0.857x (113)** | 0.909x (117) | **0.835x (117)** |
| geomean vs `ceval` (excl. `gc_traversal`/`create_gc_cycles`)\*\* | — | 0.942x (112) | **0.837x (115)** | 0.899x (116) | **0.815x (119)** |
| geomean vs `ceval` (all, incl. cold startup `[cmd]`) | 1.162x (123) | 0.997x (121) | **0.915x (121)** | 0.954x (121) | **0.891x (125)** |
| **final / baseline geomean** (common in-process) | — | 1.000x | **0.890x (-11.0%)** | 1.000x | **0.907x (-9.3%)** |

*\*`hir hookless` hit the 180s wall timeout on `sympy`; `ceval` hit an upstream `dask` free-threaded SIGSEGV (`98/99`),
while `hir direct` passed all `99/99` MANIFEST entries including `dask`, `docutils`, `gc_traversal`,
`pickle_pure_python`, and `unpickle_pure_python`.*

*\*\*Note on `gc_traversal` and `create_gc_cycles`: in the baseline run, `sitecustomize.py` eagerly imported `paal`
even under `ceval`, inflating baseline `ceval` (`gc_traversal = 7.27 ms`, `create_gc_cycles = 6.04 ms`). Making
`import paal` lazy in Wave 0 gave `ceval` a clean heap (`1.57 ms` and `1.19 ms`), while JIT runs still have `paal`'s
own live modules and compiled plan metadata in the Python GC heap (`17.69 ms` / `17.53 ms`, despite `create_gc_cycles`
getting **19% faster** in absolute time: `21.69 ms -> 17.53 ms`). Excluding those two GC-heap-size benchmarks,
`hir direct` reaches **`0.815x`** (1.23x faster than PGO+LTO CPython) across 119 in-process benchmarks.*

### Geometric mean by `pyperformance` tag

| tag | baseline `rote` | baseline `hir hookless` | **final `hir hookless`** | baseline `hir direct` | **final `hir direct`** |
|---|---:|---:|---:|---:|---:|
| `tag:apps` | 1.518x (7) | 1.236x (6) | **1.180x (7)** | 1.146x (6) | **1.067x (7)** |
| `tag:asyncio` | 1.136x (21) | 1.121x (21) | **1.041x (21)** | 1.078x (21) | **1.020x (21)** |
| `tag:math` | 0.955x (3) | 0.694x (3) | **0.693x (3)** | 0.686x (3) | **0.687x (3)** |
| `tag:other` | 1.116x (58) | 0.882x (57) | **0.795x (54)** | 0.851x (57) | **0.779x (58)** |
| `tag:regex` | 0.999x (4) | 0.971x (4) | **0.900x (4)** | 0.921x (4) | **0.893x (4)** |
| `tag:serialize` | 1.016x (23) | 0.924x (23) | **0.892x (25)** | 0.911x (23) | **0.879x (25)** |
| `tag:startup` | 6.788x (3) | 4.391x (3) | **3.823x (3)** | 4.545x (3) | **3.831x (3)** |
| `tag:template` | 1.141x (4) | 1.546x (4) | **1.005x (4)** | 1.044x (4) | **1.010x (4)** |

### Biggest individual wins (`hir direct` vs baseline and PGO+LTO `ceval`)

| benchmark | final `ceval` | baseline `hir direct` | **final `hir direct`** | final / base | **final vs `ceval`** | primary drivers |
|---|---:|---:|---:|---:|---:|---|
| `scimark_sor` | 135.71 ms | 102.09 ms (0.74x) | **16.92 ms** | **0.17x (-83%)** | **0.12x (8.0x)** | `array('d')`, `int\|float`, `VirtualTuple`, `__setitem__` splice, `promote_after=2` |
| `scimark_lu` | 143.18 ms | 109.08 ms (0.76x) | **26.95 ms** | **0.25x (-75%)** | **0.19x (5.3x)** | `array('d')` + int `array`, `int\|float`, `VirtualTuple`, `promote_after=2` |
| `spectral_norm` | 137.03 ms | 83.87 ms (0.62x) | **22.23 ms** | **0.26x (-74%)** | **0.16x (6.2x)** | `int\|float` ops, `_settle_task` + `promote_after=2`, `VirtualTuple` |
| `scimark_monte_carlo` | 82.53 ms | 57.77 ms (0.69x) | **21.79 ms** | **0.38x (-62%)** | **0.26x (3.8x)** | Large `Const(int)` -> `ConstFloat` (4.2M -> 0 deopts), `int\|float` |
| `sqlglot_v2_optimize` | 34.99 ms | 64.79 ms (1.84x) | **25.12 ms** | **0.39x (-61%)** | **0.72x (1.4x)** | Settled probes, polymorphic `STORE_ATTR`/`TO_BOOL`, in-tier re-profiling |
| `scimark_fft` | 461.50 ms | 343.94 ms (0.76x) | **190.41 ms** | **0.55x (-45%)** | **0.41x (2.4x)** | `array('d')`, `int\|float`, `IntBinary`, `promote_after=2` |
| `richards_super` | 62.37 ms | 23.32 ms (0.37x) | **15.95 ms** | **0.68x (-32%)** | **0.26x (3.9x)** | Polymorphic `STORE_ATTR`, settled probes, in-tier re-profiling |
| `raytrace` | 333.56 ms | 228.57 ms (0.68x) | **159.23 ms** | **0.70x (-30%)** | **0.48x (2.1x)** | `int\|float` polymorphic ops, `UnboxNumber`, `float()` identity ctor |
| `bpe_tokeniser` | 4.759 s | 5.256 s (1.12x) | **3.782 s** | **0.72x (-28%)** | **0.79x (1.3x)** | `bytes` pure keys/concat/eq, `ListSlice`, `Tuple2Eq` elision |
| `richards` | 53.05 ms | 19.14 ms (0.37x) | **14.21 ms** | **0.74x (-26%)** | **0.27x (3.7x)** | Polymorphic `STORE_ATTR`, settled probes |
| `scimark_sparse_mat_mult` | 7.16 ms | 5.43 ms (0.77x) | **4.07 ms** | **0.75x (-25%)** | **0.57x (1.8x)** | Integer + double `array.array` ops (0 deopts) |
| `fastapi_http` | 196.32 ms | 212.82 ms (1.14x) | **163.44 ms** | **0.77x (-23%)** | **0.83x (1.2x)** | `END_SEND`, settled probes, compiler GC elimination, `SetFuncAttr` |
| `deltablue` | 3.21 ms | 2.36 ms (0.71x) | **1.83 ms** | **0.78x (-22%)** | **0.57x (1.8x)** | Polymorphic `STORE_ATTR`/`TO_BOOL`, settled probes |
| `sqlglot_v2_transpile` | 2.15 ms | 2.17 ms (0.98x) | **1.69 ms** | **0.78x (-22%)** | **0.79x (1.3x)** | Polymorphic `STORE_ATTR`/`TO_BOOL`, in-tier re-profiling |
| `sphinx` | 513.53 ms | 688.40 ms (1.34x) | **555.81 ms** | **0.81x (-19%)** | **1.08x** | Settled probes, `MAX_STORMS=8`, compiler GC elimination |
| `generators` | 31.68 ms | 42.30 ms (1.33x) | **34.56 ms** | **0.82x (-18%)** | **1.09x** | `END_SEND`, `MakeGen1`, hookless `monitoring_disable` skip |
| `crypto_pyaes` | 92.75 ms | 65.43 ms (0.70x) | **54.00 ms** | **0.83x (-17%)** | **0.58x (1.7x)** | `IntBinary` + 64-bit `IntBitop` (32-bit unsigned ints, 36 deopts) |
| `genshi_text` | 27.03 ms | 39.47 ms (1.46x) | **33.24 ms** | **0.84x (-16%)** | **1.23x** | Hookless generator churn fix (`hir hookless`: `95.03 -> 33.58 ms`, **-65%!**) |
| `docutils` | 2.583 s | FAIL (SIGSEGV) | **3.303 s** | fixed | **1.28x** | `lifter.py` flagged pending-local join fix |
| `pickle_pure_python` | 329.09 us | FAIL | **223.71 us** | fixed | **0.68x (1.5x)** | Lazy `import paal` in `sitecustomize.py` |
| `unpickle_pure_python` | 231.27 us | FAIL | **149.35 us** | fixed | **0.65x (1.5x)** | Lazy `import paal` in `sitecustomize.py` |

Additional notable `hir hookless` wins (fixing generator/closure queue and monitoring churn in Wave 1):
- `genshi_text`: `95.03 ms (3.52x)` -> **`33.58 ms (1.24x)`** (**-64.7%**)
- `genshi_xml`: `126.30 ms (2.16x)` -> **`69.69 ms (1.18x)`** (**-44.8%**)
- `sqlalchemy_declarative`: `225.72 ms (2.01x)` -> **`135.93 ms (1.23x)`** (**-39.8%**)
- `regex_v8`: `26.31 ms (1.33x)` -> **`19.77 ms (1.02x)`** (**-24.8%**)
- `coroutines`: `36.06 ms (1.31x)` -> **`27.32 ms (0.99x)`** (**-24.2%**)
- `many_optionals`: `16.93 ms (1.54x)` -> **`13.08 ms (1.17x)`** (**-22.8%**)

Fastest `hir direct` ratios across the full suite:
`scimark_sor=0.12x`, `spectral_norm=0.16x`, `scimark_lu=0.19x`, `logging_silent=0.22x`, `richards_super=0.26x`,
`scimark_monte_carlo=0.26x`, `richards=0.27x`, `scimark_fft=0.41x`, `chaos=0.42x`, `raytrace=0.48x`, `nbody=0.49x`.

---

## 3. Existing `real`, `glue`, and `glue2` workloads (`9098924`, quiet machine)

All four `real` workloads stayed at or faster than docs/93 (`bad9c20`):

| workload | docs/93 `hir direct` (`bad9c20`) | final `ceval` | **final `hir direct`** | final `hir no hook` | **`hir direct` / `ceval`** | `hir no hook` / `ceval` |
|---|---:|---:|---:|---:|---:|---:|
| `http_ping` | 5,168,941 ns (0.56x) | 9,499,775 ns | **5,155,729 ns** | 5,557,998 ns | **0.54x (1.84x)** | 0.59x |
| `marshal` | 1,722,556 ns (0.35x) | 4,951,939 ns | **1,670,511 ns** | 1,793,944 ns | **0.34x (2.96x)** | 0.36x |
| `json_stream` | 3,285,804 ns (0.52x) | 6,425,842 ns | **3,261,314 ns** | 3,494,753 ns | **0.51x (1.97x)** | 0.54x |
| `sql_render` | 1,905,433 ns (0.37x) | 5,217,411 ns | **1,975,096 ns** | 2,104,896 ns | **0.38x (2.64x)** | 0.40x |

`x/hirbench.py glue` (`hir direct` / `ceval`): `attr_sum 0.19x`, `method_sum 0.14x`, `filter_map 0.31x`,
`slots_dot 0.14x`, `bimorphic 0.13x`, `dict_get 0.35x`, `call_chain 0.06x`.

`x/hirbench.py glue2` (`hir direct` / `ceval`): `make_objects 0.49x`, `kw_calls 0.08x`, `fstrings 0.84x`,
`dict_items 0.73x`, `type_checks 0.18x`, `abc_checks 0.04x`, `gen_pipeline 0.91x`, `await_chain 0.94x`,
`try_except 0.98x`, `str_methods 0.57x`, `attr_update 0.79x`.

---

## 4. Key technical lessons & pitfalls caught

- **Compact vs general bitwise ops (`crypto_pyaes`)**: Routing bitwise ops exclusively through 30-bit compact
  `IntBinary` caused 25,960 deopts on 32-bit unsigned AES round words (`0..0xFFFFFFFF`), demoting `AES.encrypt` to
  `hir_first` (`1.08x`). Keeping compact `IntBinary` for proven-small ints while routing general integer bitops to a
  pure-C 64-bit `IntBitop` (`paal_int_bitop` using `PyLong_AsLongLongAndOverflow`) eliminated the storms and drove
  `crypto_pyaes` to **`0.58x`** (36 deopts).
- **Large `Const(int)` in float expressions (`scimark_monte_carlo`)**: `Random.nextDouble` added a large constant
  (`m1 = 2147483563`, not compact) inside float arithmetic, generating 4.2M deopts when guarded as a compact int.
  Folding large `Const(int)` directly to `ConstFloat(float(obj))` inside `_float_of` / `_number_val` dropped deopts to
  **0** and took `scimark_monte_carlo` from `0.69x` to **`0.26x`**.
- **Unboxed numeric `COPY` identity (`test_pending.py`)**: Chained assignments `x = y = a * b; x is y` must share a
  single boxed `PyObject*`; restricting unboxed numeric `COPY` in `lifter.py` strictly to value-only chained
  comparisons (`0 <= x < w`) keeps zero-boxing comparisons while preserving exact object identity (`b4e4b87`).
- **`array.array` weakref & finalizer policy**: `weakref.ref(array('d'))` succeeds, so `array.array` must **not** be
  placed in `NO_FINALIZER`.
- **QBE `.Lfp0` PC32 relocation on `IntToFloat(ConstInt)`**: Constant-folding `IntBinary` into `ConstInt` feeding
  `IntToFloat` caused QBE to emit an unlinked `.Lfp0` float-pool relocation; fixed both in `FoldConstants` (folding
  directly to `ConstFloat` + pinning) and defensively in `mirlowering.py`.
- **`VirtualTuple` vs recording**: `VirtualTuple` cannot be passed to profiling `Record` ops; `lifter._build_container`
  now gates `VirtualTuple` creation on `self._recorder is None`.
- **Slow single-call-per-iter settling**: `promote_after=8` plus `_settle_task`'s early `calm_passes == 2` exit for
  slow (`>= 50 ms`) loops left outer scientific kernels (`scimark_*`, `spectral_norm`) running in `hir_first` during
  measurement. Lowering `promote_after` to `2` for functions containing backward jumps (`has_loop`) and keeping
  `_settle_task` running until promotion completed unlocked 3x-8x speedups across all `scimark_*` and `spectral_norm`.

---

## 5. Verification summary (HEAD `9098924`)

- `make build` & `make check` (`flake8`, `ruff`, `mypy` across 597 files): **PASSED**.
- Darwin cross-headers check (`-U__linux__ -Wall -Wextra -Werror` across all 4 `paal/_rt/*.cc` files): **4/4 PASSED**.
- Standing invariants: `paal/_rt/` flat at 4 `.cc` files; `paal/rote` zero references/imports of `paal/hir`;
  `ref/pyperformance` cleanly registered in `.gitmodules`; `/tmp/paal-a64/tree` removed.
- `paal/hir/tests --hir-refs 8 -n 32`: **546/546 PASSED**.
- `paal/tests paal/cpy/tests paal/rote/tests paal/qbe/tests paal/asm/tests paal/mir/tests -n 32`: **ALL PASSED**.
- `paal/tests --hookless -n 32`: **468 passed, 24 skipped, 0 failed**.
- `python -m paal.tools.soak --jobs 24`: **24/24 stdlib modules, 0 differing** (1 known `test_slots`).
- `python -m paal.tools.soak --hookless --jobs 24`: **24/24 stdlib modules, 0 differing** (1 known `test_slots`).
- Real `qemu-aarch64` (`x/a64/build_rt.sh` + `x/a64/run.sh`): clean aarch64 `_rt` build, **163/163 PASSED** across
  12 suites (`test_builtins`, `test_escape`, `test_generators`, `test_stores`, `test_tiers`, `test_storms`,
  `test_pending`, `test_profiling`, `test_hints`, `paal/mir/tests`, `paal/cpy/tests`, `paal/rote/tests/test_sessions.py`).

## 6. Commits (`ed0af09..9098924` + this doc)

- `ed0af09` Add `ref/pyperformance` submodule and `paal.tools.bench_pyperf` runner
- `6f2a780` Fix flagged pending-local join SIGSEGV (`docutils`), dispose HIR graphs, and defer `sitecustomize` `paal` import
- `23edfe8` Eliminate settled-tier probes, hookless generator/closure churn, and compiler GC cycles
- `8cd629a` Add polymorphic `STORE_ATTR`, one-shot storm re-profiling, and trim preallocated QBE `Ref` tables
- `6b33dd0` Inline `END_SEND`, polymorphic `TO_BOOL`, `MakeGen1`, identity ctors, `SetFuncAttr`, and in-tier `Receivers` re-profiling
- `2adcdd6` HIR: polymorphic `int|float` ops, `array('d')` unboxed subscripting, `__setitem__` splicing, and `VirtualTuple` subscript elision
- `b4a45e5` HIR, MIR, `_rt`, tools: integer `array` ops, unboxed `COPY`, `bytes` pure keys/concat/eq, `ListSlice`, `Tuple2Eq` elision, `IntBinary`/`IntBitop`, loop `promote_after=2`, settle fix
- `b4e4b87` HIR: restrict unboxed numeric `COPY` to value-only chained comparisons
- `9098924` Tests: wait for compile-free window in `test_todays_paths_keep_refcounts_balanced`
