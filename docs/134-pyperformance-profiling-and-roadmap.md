# 134 - Pyperformance Profiling, Near-Term Wins, and Mid/Long-Term Roadmap

> **Session Window:** `2026-12-24T18:23Z` to `~2026-12-24T22:15Z` (4-hour profiling & prototype session)
> **Starting Commit:** `adbd7bc6` (`master`)
> **Host:** Linux `x86_64`, AMD Ryzen Threadripper 3960X (24C/48T, Zen 2, 8x16 MiB L3 CCXs, 251 GiB RAM)
> **Interpreter:** Free-threaded CPython `3.15.3t` PGO+LTO (`--enable-shared --disable-gil --with-lto --enable-optimizations`)
> **Mode:** "Hard mode" (in-process compiler threads sharing the workload runtime, `self_accel=False`, `vault=None`).
> Pure GC-stress (`btree_gc_only`, `gc_collect`, `gc_traversal`) and startup-dominated (`tag:startup`, `2to3`)
> benchmarks are skewed by hard-mode compilation noise and excluded from focus.
> **Tooling Added:** [`x/ipsampler.c`](../x/ipsampler.c) (async-signal-safe 2000 Hz `ITIMER_PROF` `(pc, caller_pc)`
> sampler for Linux `x86_64`/`aarch64` and macOS `arm64`/`x86_64`) and [`x/pyperfprof.py`](../x/pyperfprof.py)
> (`profile`, `analyze`, and `inspect` CLI pairing SIGPROF attribution with HIR structural diagnostics).

---

## 1. Baseline Performance Numbers (`adbd7bc6`)

All timing numbers below were collected on an idle host under CPython `3.15.3t` PGO+LTO.

### 1.1 Upstream `pyperformance` (99/99 manifest benchmarks)

Command: `./python x/pyperfbench.py --venv /tmp/paal-pyperf-prof/venv-pyperf-3153 --jobs 6 --columns "ceval,hir direct,hir hookless"`
(0 failures, 0 `hir_errors`).

| Aggregate / Tag | Sub-benches | `hir direct / ceval` | `hir hookless / ceval` | Notes |
| --- | ---: | ---: | ---: | --- |
| **Geomean (ex-GC, ex-startup)** | **119** | **`0.6762x`** (`1.48x` faster) | **`0.6929x`** (`1.44x` faster) | Default 60s settle cap |
| **Geomean (settled big apps)** | **119** | **`0.6607x`** (`1.51x` faster) | — | With `--settle-timeout 180` on 9 `still_compiling` manifests |
| `tag:math` | 3 | `0.472x` | `0.472x` | `float 0.601x`, `nbody 0.175x`, `spectral_norm` |
| `tag:untagged` | 56 | `0.509x` | `0.538x` | Core numeric, algorithmic, OO, container workloads |
| `tag:serialize` | 25 | `0.852x` | `0.855x` | Heavy C-extension share (`_pickle`, `binascii`, `zlib`, `json`) |
| `tag:asyncio` | 21 | `0.896x` | `0.942x` | Direct entries save ~5% across coroutine chains |
| `tag:template` | 4 | `0.903x` | `0.961x` | `mako 0.614x`, `django 0.710x`, `chameleon 0.814x`, `genshi_* 1.17–1.30x` |
| `tag:regex` | 4 | `0.968x` | `0.893x` | `regex_compile` was `still_compiling` at 60s (`0.918x` -> `0.671x` settled) |
| `tag:apps` | 6 | `1.063x` | `1.031x` | Drops to `~0.98x` once settled (`sphinx` settles to `0.995x`) |

#### Settled Big Apps (`--settle-timeout 180` vs default 60s cap)

On hard mode without `vault` or `self-accel`, 10 large manifests hit the default 60s settle cap while still compiling
hot functions in Tier-1 (`hir_first`). Allowing 180s to settle reveals their true steady-state HIR performance:

| Sub-benchmark | 60s cap (`hir direct`) | 60s `/ ceval` | 180s settled (`hir direct`) | 180s `/ ceval` |
| --- | ---: | ---: | ---: | ---: |
| `dask` | `1512.5 ms` | `1.398x` | `1246.2 ms` | `1.152x` |
| `docutils` | `3750.9 ms` | `1.174x` | `2735.2 ms` | **`0.856x`** |
| `fastapi_http` | `311.9 ms` | `1.593x` | `213.6 ms` | `1.091x` |
| `regex_compile` | `129.9 ms` | `0.918x` | `95.0 ms` | **`0.671x`** |
| `sqlalchemy_declarative` | `146.4 ms` | `1.268x` | `118.4 ms` | `1.026x` |
| `sqlglot_v2_optimize` | `46.0 ms` | `1.271x` | `33.4 ms` | **`0.922x`** |
| `sqlglot_v2_parse` | `1.150 ms` | `0.807x` | `0.773 ms` | **`0.543x`** |
| `sqlglot_v2_transpile` | `1.525 ms` | `0.696x` | `1.208 ms` | **`0.552x`** |
| `sympy_expand` | `382.7 ms` | `0.917x` | `385.8 ms` | `0.924x` |
| `sympy_integrate` | `17.15 ms` | `1.116x` | `13.35 ms` | **`0.868x`** |
| `sympy_str` | `329.3 ms` | `1.385x` | `323.8 ms` | `1.361x` |
| `sympy_sum` | `204.7 ms` | `1.542x` | `177.7 ms` | `1.339x` |
| `sphinx` (standalone 180s) | `692.5 ms` | `1.262x` | `~546 ms` | **`0.995x`** |

#### Selected Individual Benchmarks (`adbd7bc6` HEAD)

| Benchmark | `ceval` | `hir direct` | `direct/ceval` | `hookless/ceval` | Primary Bottleneck Observed |
| --- | ---: | ---: | ---: | ---: | --- |
| `scimark_sparse_mat_mult` | `7.024 ms` | `0.074 ms` | `0.011x` | `0.011x` | Already ~95x faster |
| `scimark_fft` | `421.6 ms` | `15.19 ms` | `0.036x` | `0.033x` | `identity_ctor` rejecting local + `_MAX_NUMBER_LOCALS` spilling inner temps |
| `scimark_sor` | `145.5 ms` | `7.114 ms` | `0.049x` | `0.049x` | `strict` blocks `LoadField(G.*)` + `ArrayBuf` hoisting (`0.942 ms` under `relaxed`, **7.55x**) |
| `scimark_lu` | `139.2 ms` | `14.16 ms` | `0.102x` | `0.117x` | `Item` missing from `_check_pure_leaf_op` + `strict` blocks field/row hoisting |
| `richards` / `richards_super` | `57.5 / 65.1 ms` | `10.5 / 12.3 ms` | `0.183x / 0.189x` | `0.209x / 0.217x` | `COMPACT_MAX_BLOCKS=64` cliff + `inline_refcounts` counting cold blocks |
| `raytrace` | `363.2 ms` | `68.87 ms` | `0.190x` | `0.206x` | Cold-block count pushing hot loops out of `'hot'` refcounts; `Vector` allocs |
| `crypto_pyaes` | `101.9 ms` | `20.88 ms` | `0.205x` | `0.211x` | `ll_lock_array_slot`/`ll_unlock_array_slots` (6.3%) on read-only tables |
| `chaos` | `70.71 ms` | `18.89 ms` | `0.267x` | `0.278x` | `GVector` allocation/deallocation (17.5%) |
| `hexiom` | `6.211 ms` | `2.299 ms` | `0.370x` | `0.439x` | `CONTAINS_OP` on `list` blocking `<genexpr>` fusion |
| `deltablue` | `3.613 ms` | `1.419 ms` | `0.393x` | `0.466x` | `COMPACT_MAX_BLOCKS=64` cliff + mutated global `CURRENT_MARK` |
| `go` | `119.2 ms` | `64.85 ms` | `0.544x` | `0.623x` | Mutated global `TIMESTAMP` (8.3% `ll_load_global`) |
| `unpickle_pure_python` | `0.246 ms` | `0.140 ms` | `0.569x` | `0.573x` | `_Unpickler.load` poisoned `observed=True` by `except _Stop:` `Release` |
| `float` | `96.68 ms` | `58.14 ms` | `0.601x` | `0.650x` | 600k `BoxFloat` in `Point.__init__`/`normalize` + 3.15 constant slice in `maximize` |
| `btree` | `1878 ms` | `1350 ms` | `0.719x` | `0.748x` | `__slots__` class-attr planning gap + infinite `FRAMELESS_SOFT_DEOPT` loop |
| `dulwich_log` | `122.8 ms` | `100.7 ms` | `0.820x` | `0.859x` | Polymorphic class attr (`ShaFile.type_num`) missing `ATTR_CLASS` in `ll_getattr_site` |
| `deepcopy_memo` / `deepcopy` | `34 / 290 us` | `29 / 274 us` | `0.835x / 0.945x` | `0.821x / 1.010x` | 2-digit `id(x)` int keys + split-dict `ForIter` poisoning `_deepcopy_dict` `observed=True` |
| `comprehensions` | `18.0 us` | `15.2 us` | `0.846x` | `0.820x` | `<genexpr>` fusion missing `take_hints` + `BoolOf` |
| `meteor_contest` | `115.8 ms` | `108.7 ms` | `0.938x` | `0.939x` | CPython `set.issubset`/`difference` (30.8%) + `frozenset`/`set` `hir_deopt_vm` (6.2%) |
| `nqueens` | `90.83 ms` | `89.31 ms` | `0.983x` | `1.034x` | Generator/list comprehension + `set(...)` over genexpr |
| `k_core` / `shortest_path` | `3245 / 789 ms` | `3322 / 809 ms` | `1.024x / 1.026x` | `0.941x / 1.029x` | `dict_probe0` `log2>=16` cliff + single-probe `set_probe0_str_inline` |
| `genshi_xml` / `genshi_text` | `59.5 / 26.4 ms` | `69.7 / 34.3 ms` | `1.172x / 1.301x` | `1.503x / 1.294x` | Chained generator filter pipelines (`7.7%` `entries:for_iter`) |
| `coverage` | `9.263 ms` | `17.77 ms` | `1.918x` | `1.011x` | Active `sys.monitoring` (`instrumented` refusals + `rt::eval_frame` overhead) |

### 1.2 `memory_model='strict'` vs `'relaxed'` (36 manifests / 44 sub-benchmarks)

| Benchmark | `strict` (`hir direct`) | `relaxed` (`hir direct`) | `relaxed / strict` | `relaxed / ceval` |
| --- | ---: | ---: | ---: | ---: |
| `scimark_sor` | `7.114 ms` | **`0.942 ms`** | **`0.132x` (7.55x faster)** | **`0.0065x`** |
| `scimark_fft` | `15.193 ms` | `13.832 ms` | `0.910x` | `0.0328x` |
| `deepcopy_memo` | `0.029 ms` | `0.027 ms` | `0.935x` | `0.7804x` |
| `k_core` | `3321.7 ms` | `3145.1 ms` | `0.947x` | `0.9691x` |
| `scimark_monte_carlo` | `7.088 ms` | `6.729 ms` | `0.949x` | `0.0776x` |
| `xdsl_constant_fold` | `46.614 ms` | `44.418 ms` | `0.953x` | `0.7165x` |
| `comprehensions` | `0.015 ms` | `0.015 ms` | `0.955x` | `0.8073x` |
| `deepcopy` | `0.274 ms` | `0.263 ms` | `0.961x` | `0.9080x` |
| `chaos` | `18.891 ms` | `18.225 ms` | `0.965x` | `0.2577x` |
| Suite geomean ex-SOR | — | — | `~0.99x` | — |

### 1.3 `real5` and `selfcompile` Baselines (`adbd7bc6`)

- **`x/hirbench.py real` (core 5):** `http_ping 5.45 ms (0.58x)`, `dataclasses 3.27 ms (0.45x)`, `jq 4.93 ms (0.33x)`
  *(note: `jq` is bimodal `~5.0 ms` vs `~8.4 ms` on unmodified HEAD with byte-identical compiled code)*,
  `btreemap 2.33 ms (0.30x)`, `goyaml 9.87 ms (0.33x)`; `5,762 KB` code, `19,713` leaves.
- **`x/selfcompile.py --pkg paal/qbe --arch both --jobs 16`:** `2,632 / 2,637` ok (`5` `LOAD_BUILD_CLASS` refused,
  `0` errors), `amd64 16,903.6 KB`, `arm64 14,027.5 KB`, `cpu 847.70 s`, `wall 84.13 s`.
  - Per-stage compile CPU breakdown: `decode 0.2%`, `lift 0.6%`, `hir_passes 2.6%`, `lower 5.5%`, `legalize 2.1%`,
    `records 1.0%`, **`qbe+asm[amd64] 43.2%`**, **`qbe+asm[arm64] 44.7%`** (**87.9%** total in `qbe+asm`!).

### 1.4 Suite-Wide SIGPROF CPU Attribution (118 sub-benchmarks, `hir direct`)

Collected via `x/pyperfprof.py profile` (2000 Hz `ITIMER_PROF` after settling each task):

| Category | Mean CPU% (All 118) | Mean CPU% (`Slow >= 0.45x`, 100) |
| --- | ---: | ---: |
| `JIT:opt` | `13.30%` | `9.60%` |
| `JIT:FL` | `4.82%` | **`0.37%`** |
| `JIT:first` + `JIT:other` | `0.14%` | `0.12%` |
| `llpy` stubs | `9.43%` | `8.39%` |
| `entries` stubs | `3.22%` | `3.63%` |
| `rt:*` (`calls 2.09`, `frames 1.56`, `other 1.06`, `deopt_vm 0.83`) | `5.54%` | `6.22%` |
| `py:alloc_gc` + `py:refcnt` | **`12.29%`** | **`13.28%`** |
| `py:str_re` + `py:dict` + `py:containers` | `13.32%` | `15.29%` |
| `py:attr_type` + `py:call` + `py:num` + `py:gen_coro` + `py:exc_lock` | `7.26%` | `8.00%` |
| `py:ceval` | `1.30%` | `1.45%` |
| `py:other` | `9.99%` | `11.32%` |
| `tls:__tls_get_addr` | `2.60%` | `2.81%` |
| `cext` + `libc_libm` | `16.79%` | `19.52%` |

- **Top `llpy` stubs (CPU%-points summed across 118 benches):** `ll_close_sr_if_nofin` (`89.9`),
  `ll_dict_probe_shared` (`82.0`), `ll_close_unique_if_nofin` (`75.8`), `ll_decref_fast` (`66.0`),
  `ll_store_attr_values_keep_named` (`56.6`), `ll_getattr_site` (`32.6`), `ll_dict_iter_step` (`30.8`),
  `ll_local_int` (`27.9`), `ll_set_probe_pure_str` (`27.8`), `ll_read_global_cell` (`25.6`), `ll_sr_close` (`24.6`),
  `_paal_yf_step_deep` (`23.8`), `ll_set_probe_pure` (`20.6`), `ll_load_global` (`20.1`),
  `ll_store_attr_slot_keep` (`18.8`), `ll_contains_list_int` (`15.7`), `ll_lock_array_slot` (`10.6`).
- **Top `entries` & `_rt` symbols:** `entries:known` (`192.2`), `entries:bound` (`85.1`), `entries:for_iter` (`48.2`),
  `entries:found` (`36.7`), `entries:send` (`17.5`); `rt::hir_deopt_vm` (`97.8`), `rt::eval_frame` (`90.3`),
  `rt::call_py` (`78.8`), `rt::call_kw_py` (`52.5`), `rt::call_ex` (`38.3`), `rt::call_py_fallback` (`28.2`),
  `rt::hir_push_callee` (`27.8`), `rt::read_loc` (`18.1`), `rt::bind_borrowed_dict_args` (`10.4`).
- **Top frameless blockers (weighted by hot-fn JIT CPU%):** `CallC(pure=False)` (`389.3` pts / 294 fns),
  `CallKnown(callee_not_fl)` (`351.5`), `Call` (`309.2`), `LoadStack` (`244.9`), `CallBound(callee_not_fl)` (`192.1`),
  `ForIter(nonvirt)` (`160.2`), `generator_or_coro` (`160.0`), `Leaf:BINARY_OP` (`113.4`), `CallEx` (`84.1`),
  `ForIter(callee)` (`75.1`), `has_cellvars` (`56.6`), `max_blocks` (`55.6`), `IsSubclass` (`51.2`),
  `Generic:LOAD_ATTR` (`43.2`), `spliced_ctor_inst` (`42.1`), `observed` (`31.4` / 39 hot fns).

### 1.5 Cross-Architecture Static Codegen (`amd64` vs `arm64` / Apple M4)

Compiling hot `pyperformance` modules (`richards`, `richards_super`, `deltablue`, `scimark`, `hexiom`, `deepcopy`)
for both targets via `paal/qbe`:

- **Code density:** `arm64 / amd64` = **`0.83–0.84x` bytes** and **`0.94–0.96x` instructions**. Constant pooling
  already eliminated the old `movz`/`movk` materialization bloat (`0.2–0.9%` of instructions).
- **Atomics & barriers (`arm64` vs `amd64` TSO):**
  - `richards` (124 fns, `963.1 KB` `arm64`): **`1,569 ldar`**, **`913 ldaxrb` + `913 stlxrb`**, **`190 stlr`**
    (`1.45%` of all instructions vs `0` explicit acquire/release barriers on `amd64` TSO).
  - `deepcopy` (20 fns, `142.7 KB` `arm64`): `121 ldar`, `52 ldaxrb` + `52 stlxrb`, `10 stlr` (`0.64%`).
  - Across the 6 benchmarks, atomic barrier density is **`0.64–1.51%`**, dominated by `O.casb`/`O.xcasb` LL/SC
    loops for `ob_mutex` try-locks and `ldar` acquire loads.
- **Register-move & indirect-call pressure on `arm64`:** `mov` is **`18.9–20.2%`** of all emitted `arm64`
  instructions (roughly 1 in 5) and `blr` is `4.6–4.9%`.

---

## 2. Near-Term Optimizations (Experiments 1–7, Implementing Now)

All seven experiments were prototyped in isolated detached worktrees, verified individually and combined against
`pyperformance`, `real`, `selfcompile`, and unit tests, and are now being landed cleanly with regression tests.

### Exp 1: `__slots__` Class-Value Planning, Frameless Soft-vs-Hard Deopt, & Keyword Binding Fast-Skip
- **Files:** [`paal/_rt/plans.cc`](../paal/_rt/plans.cc), [`paal/_rt/calls.cc`](../paal/_rt/calls.cc),
  [`paal/llpy/lib/calls.py`](../paal/llpy/lib/calls.py), [`paal/hir/lowering/generic.py`](../paal/hir/lowering/generic.py).
- **Root Causes:**
  1. `py_plan_class_value` rejected any type failing `is_inline_managed_heap(type)` — including `__slots__`-only
     classes (`!(tp_flags & Py_TPFLAGS_MANAGED_DICT) && tp_dictoffset == 0`, e.g. `BNode` in `btree` and `sympy`
     `Basic` subclasses) even though such classes *cannot* have an instance `__dict__` to shadow class attributes.
     Allowing `no_dict` classes (returning `keys_version=0, valid_offset=0`) compiles class constants/attributes on
     `__slots__` classes directly instead of falling back to `Generic LOAD_ATTR`.
  2. `ll_getattr_site_frameless` returned `NULL` for *every* failure (transient race, uncached type, or genuinely
     unplannable descriptor/property/overflowed dict), and `generic.py` unconditionally jumped to
     `FRAMELESS_SOFT_DEOPT` (which does not increment `deopts` and never retires the frameless entry). When a site
     hit an unplannable attribute (like a `@property` or class attribute on a `__slots__` class), the frameless
     entry silently soft-deopted to `ceval` on 100% of calls forever with `deopts == 0`! Returning `ptr(1)` for
     transient races vs `NULL` for hard misses lets `generic.py` soft-deopt only on `ptr(1)` and hard-deopt on `NULL`
     (which de-framelesses once and runs natively in framed HIR). *(Note: also examine `ll_getattr_site_frameless`
     handling of overflowed managed dicts so `BigObj.computed` in `test_managed_dict_overflow_attrs_and_methods_no_deopt`
     stays zero-deopt without falling back to `ceval`!)*
  3. `bind_borrowed_dict_args` in `paal/_rt/calls.cc` fell through to O(nparams) `PyUnicode_Compare` when pointer
     identity failed, without skipping already-interned `varnames` (when `keyword` is also interned) or mismatched
     string lengths.
- **Measured Prototype Gains:** **`btree 0.55x`** (`1.350 s -> 746.9 ms`), **`sympy_str 0.69x`**,
  **`sympy_sum 0.76x`**, **`sympy_expand 0.80x`**, `unpickle_pure_python 0.90x`, `sqlalchemy_imperative 0.91x`,
  **`real/btreemap 0.91x`** (`2.33 -> 2.13 ms`).

### Exp 2b: `<genexpr>` Fusion `take_hints`, `BoolOf`, & Inline `CONTAINS_OP` on `list`
- **Files:** [`paal/hir/lifting/inlining/genexpr.py`](../paal/hir/lifting/inlining/genexpr.py),
  [`paal/hir/lifting/builtins.py`](../paal/hir/lifting/builtins.py).
- **Root Causes:**
  1. `_detect_genexpr_source` only read `policy.profiles(gen_code)`, which often hadn't recorded `GET_ITER` yet when
     the enclosing function compiled (racing `seen_it=(None,)`), missing CPython's already-specialized `FOR_ITER_LIST`
     / `FOR_ITER_TUPLE` interpreter hints (`hints.take(gen_code)`).
  2. `_bool_of_entry` raised `NotInlinedError` whenever the yielded expression's static type was unknown instead of
     emitting `BoolOf(args=[v], state=call0_state)`.
  3. `builtins.py` rejected `CONTAINS_OP` on `list` whenever `scopes.inline is not None`, even inside pure
     unresumed inline/genexpr bodies (`inline.resumed is None`), blocking fusion of `any(v in cell for ...)` in
     `hexiom`.
- **Measured Prototype Gains:** **`comprehensions 0.78x`**, **`hexiom 0.80x`** (`~3.4x` faster than ceval),
  **`nqueens 0.95x`**, `real` `1.00x`, 0 deopts.

### Exp 3b: Hot-Block Counting for Inline Refcounts & Raising `COMPACT_MAX_{BLOCKS,OPS}`
- **Files:** [`paal/hir/runtime/compiling.py`](../paal/hir/runtime/compiling.py),
  [`paal/hir/lowering/mirlowering.py`](../paal/hir/lowering/mirlowering.py).
- **Root Causes:**
  1. `inline_refcounts_for` compared `len(ir.blocks) > large_blocks (300)` including all `cold=True` deopt/slow-path
     MIR blocks (which are 3–5x more numerous than hot blocks!). Medium hot functions (`raytrace`, `richards`,
     `deltablue`) exceeded 300 total blocks and fell back from `'hot'` to `'loops'`/out-of-line refcount calls.
     Counting only hot blocks (`not getattr(b, 'cold', False)`) with `large_blocks=300` keeps hot paths inlined
     while leaving genuinely huge functions compact.
  2. `COMPACT_MAX_BLOCKS = 64`, `COMPACT_MAX_OPS = 320` pushed polymorphic dispatchers (`richards` `HandlerTask.fn`
     119 blks, `Task.runTask` 170 blks; `deltablue`) just past the cliff, disabling inline float freelist / fast
     helper lowering. Raising to `160` blocks / `400` ops recovers those dispatchers with negligible code growth.
- **Measured Prototype Gains:** **`raytrace 0.89x`**, **`richards 0.93x`**, **`richards_super 0.94x`**,
  **`deltablue 0.96x`**, `logging_simple 0.97x`, **`real/dataclasses 0.97x`**, `selfcompile` `+0.06%` amd64 /
  `+0.02%` arm64.

### Exp 4b: `llpy` Container & Probe Fast Paths
- **Files:** [`paal/llpy/lib/mappingcommon.py`](../paal/llpy/lib/mappingcommon.py),
  [`paal/llpy/lib/mappings.py`](../paal/llpy/lib/mappings.py),
  [`paal/llpy/lib/dicts.py`](../paal/llpy/lib/dicts.py),
  [`paal/llpy/lib/sets.py`](../paal/llpy/lib/sets.py).
- **Root Causes:**
  1. `pure_key_equal` / `pure_key_equal_k` only handled 1-digit compact ints (`< 2^30`), sending every 64-bit
     `id(obj)` dict key (`47–48` bits = **2 digits** in CPython 30-bit digits!) to `ll_pure_key_equal_slow`! Adding a
     2-digit fast path (comparing `nda == ndb` and `(taga & LONG_SIGN_MASK) == (tagb & LONG_SIGN_MASK)` — carefully
     masking out bit 2's reserved flag so `True == 1` stays exact!) eliminates the slow call on `deepcopy`'s `memo`
     dict and pointer-keyed caches.
  2. `ll_contains_list_int` unboxed every element via `PyObj(item).ob_type` + `PyLong(item).lv_tag` even for small
     ints (`[-5, 256]`) which live in CPython's contiguous `_PyLong_SMALL_INTS` singleton table; pointer-equality +
     contiguous range skip avoids chasing pointers on small-int lists.
  3. All 6 `dict_probe0_*` inline helpers bailed at `dk_log2_size >= 16` (`>= 65,536` hash buckets, i.e. dicts with
     `> ~43k` entries, hit directly by `networkx` graphs!). Extending to `log2 < 32` via `load_i32` keeps large dicts
     on the single-probe inline fast path.
  4. `set_probe0_str_inline` only checked slot 0 and immediately fell back to `ll_set_probe_pure_str` on any collision.
     Unrolling up to 3 linear probes — **strictly gated on CPython's exact `LINEAR_PROBES = 9` condition
     `idx + u64(9) <= mask`** and checking hash inequality before advancing — handles 4-slot probe chains inline.
- **Measured Prototype Gains:** **`deepcopy_memo 0.88x`**, **`k_core 0.92x`** (`<1.0x` ceval),
  **`connected_components 0.95x`**, **`shortest_path 0.96x`** (`<1.0x` ceval), `comprehensions 0.96x`,
  `tomli_loads 0.98x`, `real` `0.99x`.

### Exp 5: `identity_ctor` on Borrowed Locals, `Item` Pure-Leaf Splicing, & 3.15 Constant-Slice Gate
- **Files:** [`paal/hir/lifting/calls/builtinops.py`](../paal/hir/lifting/calls/builtinops.py),
  [`paal/hir/lifting/inlining/spliceprofit.py`](../paal/hir/lifting/inlining/spliceprofit.py),
  [`paal/hir/lifting/inlining/splicing.py`](../paal/hir/lifting/inlining/splicing.py).
- **Root Causes:**
  1. `identity_ctor` had `if arg.local is not None: return False`, rejecting `float(dual)`, `int(x)`, `str(x)` on
     *every* `LOAD_FAST_BORROW` local (which sets `arg.local = idx`)! Removing that guard (and checking ownership/dup
     soundly for `int(int)`/`float(float)`/`str(str)` identity returns!) dropped `FFT_transform_internal` from
     27 `MaterializeLocal`s + 1 `Call` to 9 `MaterializeLocal`s + 0 `Call`s.
  2. `_check_pure_leaf_op` omitted read-only `Item` (`landing is None`), blocking pure leaf-abort splicing on
     2D-array row wrappers (`ArrayList.__getitem__` in `scimark_lu`), dropping `LU_factor` from 12 `Resumed` + 10
     `CheckBreaker` to 2 `Resumed` + 0 `CheckBreaker`.
  3. CPython 3.15 compiles constant slices (`points[1:]` in `float:maximize`) as `LOAD_CONST slice; BINARY_OP 26`
     instead of `BINARY_SLICE`; updating `splicing.py`'s slice-loop gate recognizes both forms.
- **Measured Prototype Gains:** All 5 `scimark_*` `0.96–0.97x` (synergizing with Exp 3b + 7c to **`scimark_fft
  0.775x`**), `django_template 0.98x`, `mako 0.98x`, `nbody 0.98x`.

### Exp 6: Frameless Widening (`len`, Plain `IsSubclass`, & Pure-C Additions)
- **Files:** [`paal/hir/lifting/calls/rules.py`](../paal/hir/lifting/calls/rules.py),
  [`paal/hir/lifting/calls/purec.py`](../paal/hir/lifting/calls/purec.py),
  [`paal/hir/lowering/framelessrules.py`](../paal/hir/lowering/framelessrules.py).
- **Root Causes:**
  1. Polymorphic/unknown-type `len(x)` fell back to generic `Call` instead of `CallBuiltin('len', sure=True)` (gated
     on `cal_len.kind != 'never'` so unexecuted cold paths stay prunable, and gated on `offset not in despecialized`
     in `framelessrules.py`).
  2. `IsSubclass` was in `_DISALLOWED_FRAMELESS_OPS` even though `typechecks.py` already lowers non-ABC `Const`
     classes purely; allowing plain non-ABC `Const` types (`not hasattr(cls, '_abc_impl')`) unlocks frameless
     compilation for dispatch/type-check helpers (`deepcopy`, `pprint`, `dataclasses`).
  3. High-frequency pure-C calls (`list.insert`, `io.BytesIO.getbuffer`, `contextvars.ContextVar.get`, `math.gcd`,
     and 2-arg `str.encode` with builtin C error handlers) were marked `CallC(pure=False)`, blocking frameless entry
     and emitting unnecessary frame-sync barriers.
- **Measured Prototype Gains:** **`deepcopy_memo 0.93x`**, **`telco 0.96x`**, `deepcopy 0.97x`,
  `django_template 0.97x`, `pprint_safe_repr 0.97x`, **`real/dataclasses 0.97x`**.

### Exp 7c: Eliminating False `observed=True` Poisoning & Inner-Loop Priority for `_MAX_NUMBER_LOCALS`
- **Files:** [`paal/hir/ir/ops.py`](../paal/hir/ir/ops.py),
  [`paal/hir/runtime/compiling.py`](../paal/hir/runtime/compiling.py),
  [`paal/hir/vault/reloc.py`](../paal/hir/vault/reloc.py),
  [`paal/llpy/lib/dicts.py`](../paal/llpy/lib/dicts.py),
  [`paal/hir/lifting/capabilities/effects.py`](../paal/hir/lifting/capabilities/effects.py),
  [`paal/hir/lifting/lifter/core.py`](../paal/hir/lifting/lifter/core.py),
  [`paal/hir/lowering/releases.py`](../paal/hir/lowering/releases.py),
  [`paal/hir/lowering/deoptemit.py`](../paal/hir/lowering/deoptemit.py),
  [`paal/hir/lifting/lifter/joins.py`](../paal/hir/lifting/lifter/joins.py).
- **Root Causes:**
  1. **Bug A (`ForIter` missing from `site_leaves` + split-dict `ll_dict_iter_step`):** `_collect_leave_sites` (in
     both `compiling.py` and `vault/reloc.py`) added `ForIter`'s `body_at`/`exhausted_at` to `frame_guards` but never
     added `ForIter.state.instr.offset` to `site_leaves`. Meanwhile `ll_dict_iter_step` returned `-1` (deopt) on
     every split dict (`values != NULL`, e.g. `A().__dict__` in `deepcopy`). Because a `GuardNoFrameObject` sat at
     the same loop-header offset, `StormReviewer` misclassified the split-dict `ForIter` deopt as a frame-object
     observation and poisoned `_deepcopy_dict` with `observed=True`! Adding `ForIter.state` to `site_leaves` and
     handling split dicts under `mutex_trylock` in `ll_dict_iter_step` fixes both.
  2. **Bug B (Exception-handler `Release` checking `frame_obj != NULL`):** In every `try: ... except E as e:` block
     (e.g. `_Unpickler.load`, `regex_compile:_compile`/`_optimize_charset`, `Tree.__aiter__`,
     `ArgumentParser._parse_known_args`, `_ProtocolMeta.__instancecheck__`), CPython's exception unwind calls
     `PyTraceBack_Here`, which *always* materializes `frame->frame_obj` before entering the handler. The compiler's
     auto-generated `e = None` cleanup then runs a `Release` on the exception instance whose slow path checks
     `if (frame->frame_obj != NULL) deopt()`, failing on 100% of exceptions and causing `StormReviewer` to poison the
     *entire* function (including the hot `try` loop!) with `observed=True`. For non-looping blocks reachable *only*
     from exception handlers (`handler_only` and `not block.loop`), clearing cached locals via `forget_locals(st)`
     and emitting `Release(check_frame=False)` (using `deoptemit`'s already-existing
     `check_frame_or_deps(check_frame_obj=False, ...)` parameter, while still checking deps if any!) is 100% sound
     and eliminates false `observed=True` poisoning without touching hot paths or loop blocks after `except: pass`
     (such as `_deepcopy_tuple`).
  3. **Bug C (`_MAX_NUMBER_LOCALS = 16` spilling inner-loop temps):** In `joins.py`, `open_join` forgot to check
     `index in spill_inv` on `same_pending_val`, and allocated numeric locals in `co_varnames` declaration order
     (`0..15`), so in `FFT_transform_internal` (23 locals) outer-loop variables at indices `4..12` starved the
     innermost loop's float temps at indices `16..22`. Ranking candidates by loop-nesting depth weight (`1 << (2*d)`)
     in `_select_loop_spills` keeps the innermost loop's numeric locals unboxed.
- **Measured Prototype Gains:** **`regex_compile 0.715x`** (settles cleanly in <60s with 0 `still_compiling`),
  **`unpickle_pure_python 0.787x`** (`0.449x` ceval), **`deepcopy_memo 0.955x`**, **`deepcopy 0.961x`**,
  `scimark_fft 0.970x`, `many_optionals 0.972x`, `async_generators 0.972x`.

### Combined Exp 1–7c Validation Summary (Idle Host, `adbd7bc6` Baseline)

| Suite / Metric | `adbd7bc6` HEAD | Combined Exp 1–7c | Delta |
| --- | ---: | ---: | ---: |
| `pyperformance` (119 ex-GC/startup, default 60s) | `0.6762x` ceval | **`0.6578x` ceval** | **`0.9728x` (+2.72%)** |
| `pyperformance` (119, with 180s settled apps) | `0.6607x` ceval | **`0.6479x` ceval** | **`0.9806x` (+1.94%)** |
| 12 settled big apps (`--settle-timeout 180`) | `1.000x` | **`0.9461x`** | **+5.39%** |
| `real4` (`http_ping` / `dataclasses` / `btreemap` / `goyaml`) | `5.45 / 3.27 / 2.33 / 9.87 ms` | **`5.39 / 3.23 / 2.12 / 9.89 ms`** | `0.99 / 0.99 / 0.91 / 1.00x`, code `-3.8%` |
| `selfcompile --pkg paal/qbe --arch both` | `16903.6 / 14027.5 KB`, `84.13 s` | `16914.1 / 14031.0 KB`, `84.46 s` | `+0.06%` amd64, `+0.02%` arm64, `+0.39%` wall |

Top combined sub-benchmark wins vs HEAD: `btree 0.642x`, `regex_compile 0.695x`, settled `sqlglot_v2_optimize 0.713x`,
`asyncio_tcp_ssl 0.760x`, `sqlglot_v2_parse 0.762x`, `scimark_fft 0.775x`, `unpickle_pure_python 0.790x`,
`comprehensions 0.814x`, `hexiom 0.828x`, settled `sympy_expand 0.824x`, settled `fastapi_http 0.835x`,
settled `dask 0.855x`, settled `sqlalchemy_declarative 0.883x`, `richards_super 0.922x`, `shortest_path 0.937x`,
`generators 0.937x`, `richards 0.939x`, `many_optionals 0.951x`, `deepcopy 0.953x`, `raytrace 0.953x`,
`genshi_xml 0.954x`, `subparsers 0.954x`, `deepcopy_memo 0.961x`.

### Negative / Rejected Prototype Ideas (Do Not Re-Try Without Redesign)

1. **Degrading despecialized `LOAD_GLOBAL` to `ReadGlobal`:** Regressed `go 1.26x`, `chameleon 1.20x`, and
   `deltablue 1.17x`. `ReadGlobal` invalidates and deopts on global mutation; hot mutated globals need a
   live-updated cell slot (see **M3** below).
2. **Raising `_nl_scan_list` cap from `32 -> 256` in `ll_close_unique_if_nofin`:** Regressed `genshi_xml 1.39x`
   due to O(n) pre-scan overhead on medium lists. Restrict fast-closing expansion to `frozenset` and `set`
   (`mask < 128`) or homogeneous small-int lists (see **M5**).
3. **Lock-free QSBR scan in `ll_dict_iter_step`:** Segfaulted (`exit -11`) on multi-threaded `dask` under concurrent
   dict resize/mutation and regressed `genshi_xml`/`raytrace` via CAS contention. Keep `mutex_trylock` for shared
   dicts (unique dicts already bypass `ll_dict_iter_step` inline in `loops.py`).

---

## 3. Mid-Term Optimization Roadmap (Detailed Technical Designs)

These items require localized IR/lowering/backend design work (typically 1–3 days each) and offer large,
cleanly scoped payoffs on both Zen 2 (`amd64`) and Apple M4 (`arm64`) without compromising `strict` free-threading.

### M1. Loop-Scoped `ObjectLock` (`ob_mutex` Try-Lock) for `strict`-Linearizable Field Hoisting
- **Target Benchmarks & Expected Impact:** **`scimark_sor` (`7.114 ms -> ~0.95 ms`, up to 7.5x faster under `strict`!)**,
  `scimark_lu`, `scimark_fft`, `deepcopy_memo`, `raytrace`, `nbody`, and any real-world loop reading `self.buf` /
  `self.width` / `self.height` alongside `self.buf[i] = ...`.
- **Root Cause Analysis:**
  - In [`paal/hir/passes/hoisting/core.py:658`](../paal/hir/passes/hoisting/core.py#L658), `_loop_heap_hoist_ok`
    disables `muts.heap_hoist_ok` under `memory_model='strict'` whenever *any* non-hoistable shared-heap op (such as
    `ArrayDoubleItem`, `StoreArrayDouble`, `Item`, or `StoreListInt`) remains in the loop body.
  - This prevents Dekker / message-passing reorderings (`box[0] = 1; s.flag = 1` vs `for _: bad += box[0] * (1 - s.flag)`,
    tested in [`test_passes.py:2239`](../paal/hir/tests/test_passes.py#L2239)).
  - In `SOR_execute`, this cascades catastrophically: `LoadField(G, +40/+48/+56)` (`G.data`, `G.h`, `G.w`) cannot
    hoist -> `G.data` is not loop-invariant -> `_hoist_array_views` cannot hoist `ArrayBuf`/`ArrayLen` ->
    `attach_array_locks` cannot lock `G.data` -> the inner loop executes 20 `LoadField`s, 16 `UnboxInt`s, 7
    `GuardType`s, and 6 unlocked `ArrayDoubleItem`/`StoreArrayDouble` ops per grid cell!
- **Proposed Design (100% Linearizable Under `memory_model='strict'`):**
  1. **Critical Invariant:** In CPython 3.15t (`Py_GIL_DISABLED`) and `paal/llpy`
     ([`attrs.py:254-470`](../paal/llpy/lib/attrs.py#L254)), **every** mutating attribute store or delete on a heap
     instance (`STORE_ATTR_INSTANCE_VALUE`, `_PyObject_StoreInstanceAttribute`, `PyObject_GenericSetAttr`,
     `STORE_ATTR_SLOT`, `member_set`, `DELETE_ATTR`, `ll_store_attr_slot`, `ll_store_attr_values_named`, and
     `PyObject_GenericGetDict`) either checks `is_unique_unlocked(owner, tid)` (which requires `ob_mutex == 0`) or
     acquires `owner->ob_mutex` (`Py_BEGIN_CRITICAL_SECTION(owner)`).
  2. **New IR Op & Slot Reuse:** Introduce `ObjectLock(slot: int, check_no_dict: bool, args=[owner])` reusing the
     exact same stack-resident lock-slot array and `ArrayUnlock(slot)` / `emit_unlock_all_array_locks()` /
     `BackEdge.deopt_on_pending = True` machinery already implemented in
     [`paal/hir/lowering/arraylocks.py`](../paal/hir/lowering/arraylocks.py) and
     [`paal/hir/passes/hoisting/arraylocks.py`](../paal/hir/passes/hoisting/arraylocks.py).
     - Preheader lowering: non-blocking `mutex_trylock(owner)` (deopt immediately on contention or aliasing with
       another locked object — zero deadlock risk!).
     - For inline-value objects (`check_no_dict=True`): immediately after locking `owner->ob_mutex`, verify
       `load_ptr(owner + MANAGED_DICT_OFF) == NULL` (so no thread can hold an external reference to `owner.__dict__`
       and mutate it behind `owner->ob_mutex`; creating `__dict__` requires `PyObject_GenericGetDict(owner)` which
       blocks on `owner->ob_mutex`!). For `__slots__`-only objects (`no_dict`), no dict check is needed at all.
     - Store `owner` in `array_lock_slot(slot)`; unlock via `ArrayUnlock(slot)` on every normal exit, `Return`, or
       deopt/eval-breaker (`BackEdge.deopt_on_pending = True`).
  3. **Hoisting Pass Integration (`hoisting/core.py`):**
     - In `_analyze_loop_mutations`, when `strict_heap=True` and `nc_ok=True` and `_loop_heap_hoist_ok` returns
       `False`: identify invariant receiver objects `O` whose fields are read via `LoadField(O, off)` (with
       `landing is None`, `not cold_attr`, `not keys_version`, `off not in stored_offsets`, `not has_delete_field`)
       and where `O` is not mutated by any op in the loop body (at most `K = 2` distinct locked objects per loop,
       bounded by `MAX_ARRAY_LOCK_SLOTS`).
     - Emit `ObjectLock(O)` in `pre` (before the hoisted `LoadField`s) and allow `LoadField(O, off)` to hoist into
       `pre`!
     - Because `HoistInvariants.run` already runs 2 hoisting passes, pass 2 immediately sees `v_data = LoadField(G, +40)`
       as loop-invariant, hoists `GuardType(array, v_data)`, `ArrayBuf(v_data)`, `ArrayLen`, and `attach_array_locks`
       locks `v_data` into the next `lock_slot`!
  4. **Linearizability Proof:** While the loop executes `[t_enter, t_exit]`, holding `O->ob_mutex` prevents any other
     thread from writing any attribute of `O` or materializing `O.__dict__`. Any concurrent writer attempting
     `box[0] = 1; O.flag = 1` either completes `O.flag = 1` before `t_enter` (visible to the hoisted load) or blocks
     on `O->ob_mutex` until after `t_exit` (linearized strictly after all loop iterations).
  5. **Edge Cases & Verification:**
     - Double-check CPython 3.15t's `Objects/descrobject.c:member_set` and `Python/bytecodes.c:_STORE_ATTR_SLOT` to
       confirm `_Py_CRITICAL_SECTION_OBJECT` wraps every slot write (if any C-level slot writer is lock-free atomic
       without `ob_mutex`, restrict `ObjectLock` to inline managed-dict objects where `Py_BEGIN_CRITICAL_SECTION` is
       guaranteed).
     - Test with a multi-threaded linearizability stress test mirroring `test_memory_model_strict_and_relaxed_hir_and_linearizability`
       (concurrent writer toggling `box[0]` and `s.flag` while reader runs `ObjectLock`-hoisted loop: assert `bad == 0`
       and zero deadlocks under contending threads + signals).

### M2. ARMv8.1 LSE Atomics (`casalb` / `swpalb`) for `O.casb` / `O.xcasb` in QBE `arm64`
- **Target Architecture & Expected Impact:** Apple M4 / ARMv8.1+ (`arm64`). Eliminates **~900–2,000 LL/SC loop
  sequences per hot module** (`richards`: 913 `ldaxrb` + 913 `stlxrb` pairs, 5 insns each -> 2–3 insns each),
  shrinking `arm64` `.text` by ~2–4% and removing LL/SC reservation-granule retry overhead on every `ob_mutex`
  try-lock (`ArrayBuf`, `Item(list)`, `StoreListInt`, `StoreField`, `DictItem`, `llpy` stubs).
- **Root Cause Analysis:**
  - [`paal/qbe/arm64/asmemit.py:455-473`](../paal/qbe/arm64/asmemit.py#L455) and
    [`paal/qbe/arm64/emit.py:765-777`](../paal/qbe/arm64/emit.py#L765) lower `O.casb` and `O.xcasb` using legacy
    ARMv8.0 LL/SC loops (`ldaxrb` / `cmp` / `b.ne +12` / `stlxrb` / `cbnz -16` / `cset`).
  - Meanwhile, [`paal/asm/arm64/specs.py:512`](../paal/asm/arm64/specs.py#L512) and
    [`paal/asm/tests/test_atomics.py`](../paal/asm/tests/test_atomics.py) **already encode and verify ARMv8.1 LSE
    atomics (`casal`, `casab`, `casalb`, `swp`, `ldadd`) against `llvm-mc`**!
- **Proposed Design:**
  1. Add a target feature flag (`use_lse: bool`, default `True` on macOS `arm64` / Apple Silicon and runtime-detected
     via `HWCAP_ATOMICS` / `sysctl hw.optional.arm.FEAT_LSE` on Linux/macOS, configurable in `QbeTarget` / `Vault`
     variant keys if cross-compiling).
  2. For `O.casb` (compare `*addr == exp` and swap to `0`, or `0 -> 1` in `mutex_trylock`):
     - `mov w17, #exp` (or `wzr`)
     - `casalb w17, w_des, [addr]` (single atomic acquire-release byte CAS; writes old value back into `w17`!)
     - `cmp w17, #exp` + optional `cset dst, eq` (3–4 instructions, **zero branches, zero loop**!).
  3. For `O.xcasb` (packed `(expected << 8) | desired` in `arg1`):
     - `lsr w17, w_arg1, #8`
     - `casalb w17, w_arg1, [addr]`
     - `cmp w17, w_arg1, lsr #8` + optional `cset dst, eq`.
  4. Update [`paal/qbe/tests/test_codegen_opts.py:306`](../paal/qbe/tests/test_codegen_opts.py#L306) to test both
     LL/SC (`use_lse=False`) and LSE (`use_lse=True`) codegen and verify byte-for-byte encoding against `llvm-mc`.

### M3. Live-Updated Mutable-Global Cell (`ReadMutableGlobal`)
- **Target Benchmarks & Expected Impact:** `go` (`TIMESTAMP` = **8.3%** CPU in `ll_load_global`), `deltablue`
  (`CURRENT_MARK`), `logging_*`, and module-level counters/caches across `real` apps.
- **Root Cause Analysis:**
  - Currently a `LOAD_GLOBAL` is either: (a) `GuardGlobal` / `ReadGlobal` (watcher-backed, which **invalidates the
    dep block and deopts** on any write to that global), or (b) despecialized `Generic LOAD_GLOBAL` / `ll_load_global`
    (full hash lookup on every access).
  - Our rejected Exp 7 test proved why degrading despecialized `LOAD_GLOBAL` to `ReadGlobal` regresses `go 1.26x`
    and `deltablue 1.17x`: any write to `TIMESTAMP` triggers an immediate deopt storm!
- **Proposed Design:**
  1. Extend `paal/_rt/watches.cc` global-dict watcher cells (`GlobalCacheCell`) with a **mutable-value mode**:
     instead of setting `dep_valid = 0` when key `name` is modified in `globals_dict`, the dict watcher callback
     (`PyDict_EVENT_MODIFIED`) atomically updates `cell->value` (release-storing the new borrowed `PyObject*` — or
     setting `cell->value = NULL` on `PyDict_EVENT_DELETED` / `PyDict_EVENT_CLEARED` / `PyDict_EVENT_DEALLOCATED`
     so lookup falls back to builtins/slow path!).
  2. Wait — **refcount / lifetime safety under free-threading:** A concurrent reader reading `cell->value` while a
     writer overwrites `globals[name]` must safely acquire a strong ref before the old object is freed!
     - Because CPython 3.15t's `PyDict_Watch` callback runs **while `globals_dict`'s critical section (`ob_mutex`) is
       held** and *before* the old value is decrefed (or after storing the new value into `ma_keys` while holding the
       dict lock), the cell can either store a **pointer to the `PyDictUnicodeEntry`'s value slot** (invalidated only
       on `ma_keys` resize/dealloc!) and read it with `sr_try_new_compare_strong(vslot, val, tid)` — **zero extra
       refcount management in the watcher, 100% QSBR-safe under `Py_GIL_DISABLED`**!
     - On `ma_keys` resize (`dk != cell->expected_keys`), a cold helper refreshes `(expected_keys, vslot)` in O(1)
       without ever deopting or recompiling the function!
  3. Trigger transition: when `StormReviewer` sees a `GuardGlobal` / `ReadGlobal` site storming solely due to
     value writes (same `globals_dict`, key still present), promote that offset to `mutable_globals` (emitting
     `LoadMutableGlobal(cell)` — frameless-compatible, 4 instructions on hit!) instead of despecializing to
     `Generic LOAD_GLOBAL`.

### M4. Polymorphic `ATTR_CLASS` & Overflowed Managed-Dict Fast Path in `ll_getattr_site*`
- **Target Benchmarks & Expected Impact:** `dulwich_log` (`ShaFile.type_num` polymorphic class attributes),
  `sympy_*` (deep AST class hierarchies with class-level constants), `sqlalchemy_*`, and `BigObj`-style classes with
  `>32` attributes (`test_managed_dict_overflow_attrs_and_methods_no_deopt`).
- **Root Cause Analysis:**
  - `paal/_rt/plans.cc:plan_attr_site` currently encodes only `ATTR_INLINE` (inline `PyDictValues`) and `ATTR_SLOT`
    (`__slots__`) into the 64-bit site word (`words[0..7]`).
  - When a polymorphic `LOAD_ATTR` site accesses a class attribute (e.g. `obj.type_num` across `Blob`, `Tree`,
    `Commit`, `Tag` in `dulwich`), `plan_attr_site` returns `0` -> every access hits `_PyObject_GenericGetAttrWithDict`
    or hard-deopts frameless callers!
  - Likewise, when an object's inline `PyDictValues` has overflowed (`valid == 0`, so attrs live in `owner.__dict__`),
    `ll_getattr_site_frameless` bails instead of probing `owner.__dict__` via `dict_probe0_str_inline`.
- **Proposed Design:**
  1. **Overflowed managed-dict check in `ll_getattr_site_frameless`:** When `kind == ATTR_INLINE` and
     `atomic_load_u8_relaxed(owner, valid_off) == 0`, load `md = atomic_load_ptr_acquire(owner + MANAGED_DICT_OFF)`.
     If `md != NULL && PyObj(md).ob_type == DICT_TYPE_ADDR`, call `dict_probe0_str_inline(md, name, ...)` directly!
     This keeps overflowed-dict reads (like `BigObj.computed` after first population) 100% frameless with 0 deopts.
  2. **`ATTR_CLASS` in `plan_attr_site` / `ll_getattr_site`:** Expand the per-site 8-way cache entry from 1 word to
     2 words (`(meta_word, extra_word)` = 128 bytes for 8 ways, or a 4-way 2-word cache = 64 bytes = 1 cache line!).
     When `plan_attr_site` finds a non-descriptor immutable (or type-version-guarded) class attribute on a `no_dict`
     or unshadowed-keys class:
     - Store `kind = ATTR_CLASS`, `valid_off` (or `0` for `no_dict`), and `extra_word = PyObject* class_val` (kept
       alive by the site's `SiteWords` keepalive list, invalidated if `tp_version_tag != ver`!).
     - Fast path checks `tp->tp_version_tag == ver` and (if `valid_off != 0`) `owner[valid_off] != 0` with `keys_version`
       unshadowed (or `md == NULL`), then returns `sr_new(class_val, tid)`!

### M5. `set.issubset` / `set.difference` Fast Paths & `frozenset`/`set` Fast-Closing
- **Target Benchmarks & Expected Impact:** **`meteor_contest`** (`30.8%` CPU in CPython `set_issubset`/`set_difference`
  + `6.2%` in `rt::hir_deopt_vm` from `frozenset`/`set` releases), `nqueens`, `hexiom`, `networkx_*`.
- **Root Cause Analysis:**
  1. [`paal/llpy/lib/containers.py`](../paal/llpy/lib/containers.py) `ll_close_unique_if_nofin` handles `tuple`,
     `list` (`<= 32`), `dict`, and `set` (`mask < 64`), but **misses `frozenset` completely** (`FROZENSET_TYPE_ADDR`)
     and caps `set` at `mask < 64` (rejecting 65-element sets like `meteor_contest`'s board-mask sets, forcing full
     `hir_deopt_vm` frame flush on release!).
  2. `set.issubset` / `set.isdisjoint` / `set.difference` / `set.__sub__` / `set.__le__` go through generic CPython
     calls with argument parsing and lock overhead, even for exact `set`/`frozenset` of pure `int`/`str` keys.
- **Proposed Design:**
  1. Add `FROZENSET_TYPE_ADDR` to `ll_close_unique_if_nofin` (exact same table layout as `set`, and even cheaper
     because `frozenset` is immutable!) and raise the `set`/`frozenset` table cap from `mask < 64` to `mask < 256`
     (keep `list` cap at `32` so `genshi_xml` stays regression-free!).
  2. Add `llpy` helpers `ll_set_issubset_pure`, `ll_set_isdisjoint_pure`, and `ll_set_diff_pure` (for exact
     `set`/`frozenset` with small-int/compact-int/str keys, walking the smaller table and probing the larger via
     `set_probe0_*` / `set_lookup_pure`), registered in `PURE_C_LL_HELPERS` / `BINARY_OP` lowering.

### M6. `<genexpr>` Fusion Expansion (`set(...)`, `tuple(...)`, `max(...)`, `min(...)`)
- **Target Benchmarks & Expected Impact:** `nqueens`, `mdp`, `hexiom`, `comprehensions`, `sqlglot_v2`, `sympy_*`.
- **Root Cause Analysis:**
  - [`paal/hir/lifting/inlining/genexpr.py`](../paal/hir/lifting/inlining/genexpr.py) currently fuses only `sum`,
    `any`, and `all` over a single-loop `<genexpr>`.
  - `list(<genexpr>)` is already handled or written as a listcomp, but `tuple(expr for x in seq)`,
    `set(expr for x in seq)`, `max(expr for x in seq)`, and `min(expr for x in seq)` still allocate a `PyGenObject`
    and resume through `entries:for_iter` on every element!
- **Proposed Design:**
  1. **`min`/`max` over `<genexpr>` (1-arg, no `key`/`default`):** Reuse `_GenexprFuser`'s exact unboxed accumulator
     pattern (`acc_phi` + `has_acc: bool` phi for empty-iterable bailout to `ValueError`), specializing `Rep.INT` /
     `Rep.FLOAT` with `IntCompare`/`FloatCompare` (`lt`/`gt`) and bailing to `call0_state` on type mismatch or empty
     input.
  2. **`tuple(<genexpr>)` / `set(<genexpr>)`:** Allocate the target container once before the loop (pre-sized to
     `Length(seq)` for unfiltered `tuple(f(x) for x in seq)` -> direct `TupleStoreInit`, or `BuildList` +
     `ListToTuple` when filtered; `BuildEmptySet` + `SetAdd` for `set(...)`), eliminating `PyGenObject` allocation
     and generator resumption entirely.

### M7. Read-Only / Tuple Lock Elision (`crypto_pyaes`) & `VirtualTuple` Range-Index Box Elision (`SOR_execute`)
- **Target Benchmarks & Expected Impact:** `crypto_pyaes` (`6.3%` CPU in `ll_lock_array_slot`/`ll_unlock_array_slots`),
  `scimark_sor` (additional ~15–25% on top of M1!).
- **Root Cause Analysis:**
  1. In `crypto_pyaes`, loops index constant lookup tables (`Sbox`, `Rcon`, `G2`, `G3` — Python `list`s or `tuple`s
     stored as module globals / class constants) using `ArrayBuf('list', lock=slot)`, acquiring and releasing
     `ob_mutex` via `ll_lock_array_slot` on every call even though the loop **never mutates** the list!
     - Note: read-only `Item(list)` on a shared list is *already* lock-free via QSBR (`ll_list_item` / `ob_item`
       acquire-load + `sr_try_new_compare_strong`), and `tuple` is immutable (`ob_item` never reallocates). Only
       loops containing `StoreListInt` or needing non-escaping buffer pointer stability across `ArrayDoubleItem`
       require `ob_mutex`!
     - For read-only `list` accesses of pure immutable elements (like `int` S-boxes), `ArrayBuf` lock-slot overhead
       is unnecessary if `Item(list)` is already inline QSBR, or `attach_array_locks` should skip locking read-only
       lists when `len(loop) < threshold` / outer call frequency is high.
  2. In `SOR_execute` (even under `relaxed`!), `for x in range(1, G.w - 1): ... G[x, y - 1] ...` builds
     `v74 = VirtualTuple 2 v393 v73` where `v393 = BoxInt v392` (`RangeIdx`) and `SwapLocal 6 v393`! Even though
     `VirtualTuple` is completely scalar-replaced by PEA and every spliced `Array2D._idx` immediately does
     `Dup v393` + `UnboxInt`, `elide_range_idx_boxes` ([`boxelision.py`](../paal/hir/passes/hoisting/boxelision.py))
     failed to eliminate `v393 = BoxInt v392` because `v393` appeared as an operand of `VirtualTuple`! Teaching
     `boxelision.py` to treat `VirtualTuple` operands (whose unpacked consumers only `UnboxInt` / `Close` / `Dup`) as
     box-elidable eliminates `BoxInt`, `SwapLocal`, `Close`, 8 `Dup`s, and 4 `UnboxInt`s from every inner iteration
     of `SOR_execute`.

---

## 4. Long-Term Architectural Directions (Detailed Technical Designs)

These are multi-week architectural investments that address the structural ceiling remaining between PAAL (`~0.65x`
CPython 3.15t on `pyperformance`, `~0.50x` on `real`) and tracing/JIT VMs like PyPy/GraalPy on allocation-heavy OO,
generator-pipeline, and large-application workloads.

### L1. Shape-Specialized Unboxed Scalar Instance Fields & Cross-Call Return-Value Scalar Replacement
- **Motivation & Measured Ceiling:**
  - Across 118 `pyperformance` benchmarks, **`py:alloc_gc` (6.24%) + `py:refcnt` (6.05%) + `tls:__tls_get_addr`
    (2.60%, called inside `libpython` mimalloc/decref) = 14.89% of total suite CPU**, rising to **30–55%** on OO
    numeric/geometry benchmarks:
    - `float` (`0.601x` ceval): allocates **600,000 boxed `PyFloatObject`s** inside `Point.__init__` and
      `Point.normalize` (`self.x /= l; self.y /= l; self.z /= l` boxes 3 floats and decrefs 3 old floats per point!).
    - `chaos` (`0.267x` ceval): **17.5%** CPU allocating/freeing short-lived `GVector` return values from
      `GVector.__add__`/`__sub__`/`__mul__`.
    - `raytrace` (`0.190x` ceval): `Vector` / `Point` / `Ray` allocation and `BoxFloat` churn across ray-sphere
      intersections.
    - `nbody` (`0.175x` ceval): `BoxFloat` stores into body velocity lists.
  - Today, PAAL's PEA (`paal/hir/passes/escape/pea/`) eliminates allocations *only* when an instance never escapes a
    single compiled function (plus its inlined callees). Any object stored in a `list` (`points = [Point(i) ...]`),
    mutated across calls (`p.normalize()`), or returned from a non-inlined method (`v1 + v2 -> GVector`) must be
    fully heap-allocated with every scalar field stored as a boxed `PyFloatObject*` / `PyLongObject*`.
- **Architectural Design Sketch — Part A: Unboxed Scalar Instance Slots (CPython-Compatible):**
  1. **Observation:** CPython 3.15's heap instances store inline attributes in a trailing `PyDictValues` array of
     `PyObject*` slots (8 bytes per slot). A `double` or unboxed 64-bit `int` is *also* 8 bytes!
  2. **Type-Controlled Unboxed Slot Layout (Option A — Companion Unboxed Buffer / Custom `tp_alloc`):**
     - Rather than storing raw bits in CPython's `PyDictValues` (which CPython's GC `subtype_traverse`, `ceval`
       `LOAD_ATTR_INSTANCE_VALUE`, and `obj.__dict__` all expect to hold valid `PyObject*` pointers!), attach a
       **tagged shadow-field layout** or **per-class `FloatSlot`/`IntSlot` descriptor protocol** ONLY when a class
       is observed to store exclusively `float` or compact `int` into a `__slots__` or inline field:
     - **Cleanest CPython-ABI-safe path (`__slots__` / descriptor replacement via watched heap-type layout):**
       - On a watched heap type `T` with fixed slots (or un-overflowed inline keys) where profiling observes field
         `x` is 100% `float` (e.g. `Point.x`, `Point.y`, `Point.z`):
       - Allocate an extra `N * 8` bytes in `T`'s instance trailer (or use a PAAL-managed `PyMemberDef` of type
         `Py_T_DOUBLE` / `Py_T_LONGLONG` — wait: CPython **already has native `T_DOUBLE` / `T_LONGLONG` member
         descriptors** (`PyMemberDescrObject`) that CPython's `ceval`, GC, `getattr`, `setattr`, `pickle`, and
         `inspect` ALL understand natively, AND PAAL already lowers `LoadMember`/`StoreMember` to a single raw
         `loadd`/`stored` instruction with ZERO boxing, ZERO refcounting, ZERO GC traversal!!).
       - **Subtlety:** `tp_basicsize` cannot be changed after instances of `T` already exist. However:
         - **Sub-option A1 (New-instance subclass / versioned layout):** Not transparent to `type(obj) is Point`.
         - **Sub-option A2 (Shadow unboxed slab / side-table or pre-materialized `PyFloatObject` reuse?):**
           Wait — for **in-place float field mutation (`self.x = new_val` in `Point.normalize`)**: if `old_val` is a
           `PyFloatObject` with **`is_unique_unlocked(old_val, tid)` (`ob_ref_local == 1 && ob_ref_shared == 0`)**,
           then **NO OTHER REFERENCE TO `old_val` EXISTS ANYWHERE IN THE PROCESS**! Wait: mutating `old_val->ob_fval`
           in place when `ob_ref_local == 1 && ob_ref_shared == 0 && ob_tid == tid` is **100% observationally
           indistinguishable from freeing `old_val` to the float freelist and immediately reallocating `old_val` from
           the float freelist** (except it skips freelist pop/push, `ob_type`/`ob_ref_local` init, `StoreField`
           slot write, AND `Release` decref — saving ~25 instructions per `self.x /= l`!!).
           - **Caution:** Verify `ob_tid == tid`, `ob_ref_local == 1`, `ob_ref_shared == 0`, `ob_type == &PyFloat_Type`,
             `ref_tracer == NULL`, AND that no `id(old_val)` dependency exists (actually, since `old_val` is dead
             after `StoreField`, Python *permits* a newly allocated float to have the exact same `id()` as the
             just-freed float — CPython's own float freelist does this on every allocation!).
           - Check `Point.normalize`: `self.x = self.x / l` -> `old_val` is loaded from `self.x`, unboxed, divided,
             and if `old_val` is unique (`refcnt == 1`), `old_val->ob_fval = new_fval` in place! Zero `BoxFloat`,
             zero `Release`, zero `ob_mutex` if `self` is unique! (That alone is actually a **near/mid-term** sub-project!)
         - **Sub-option A3 (True unboxed instance fields via `tp_basicsize` specialization at class creation / vault):**
           When PAAL's vault or class-creation hook (`LOAD_BUILD_CLASS` / `__init_subclass__`) knows from a prior
           profile/vault artifact that `Point` has unboxed float fields `(x, y, z)`, allocate `Point` instances with
           3 raw `double` slots + a 1-byte validity/boxed bitmask and custom `tp_getattro`/`tp_setattro` (or
           `PyMemberDef` `T_DOUBLE` fallback for `ceval` + deopt-to-boxed-fallback on non-float store). Requires
           careful handling of `obj.__dict__`, `vars(obj)`, `pickle`, and `copy` — high engineering cost, highest
           long-term payoff (2–4x on `float`, `chaos`, `raytrace`, `richards`).
- **Architectural Design Sketch — Part B: Cross-Call Return-Value Scalar Replacement / Unboxed Multi-Return ABI:**
  1. Currently PAAL already has an unboxed calling convention (`[UB]` entry, `unboxed_offset`) for scalar `int`/`float`
     arguments and returns.
  2. Extend `[UB]` calling convention to **out-pointer / multi-register virtual-record returns** (e.g.
     `GVector.__add__(self, other)` returning `(double x, double y, double z)` in `xmm0/xmm1/xmm2` or a caller
     stack-allocated `double[3]` buffer instead of `AllocInstance(GVector)` + 3 `BoxFloat`s!).
  3. Caller PEA treats a call to an `[UB]` virtual-record-returning callee as producing a local `VirtualRecord`
     (zero heap allocation if the returned `GVector` is immediately consumed by another vector op like `(a + b) * 0.5`,
     materializing a real `GVector` only if the caller escapes it!).
  4. **Impact:** Directly attacks `chaos` (`17.5%` `GVector` alloc), `raytrace` (`Vector`), `sympy` small expression
     temporaries, and `real/goyaml`/`real/minitui` short-lived value objects.

### L2. Generator-Chain / Coroutine Pipeline Fusion & Single-Consumer Stack Coroutines
- **Motivation & Measured Ceiling:**
  - `genshi_xml` (`1.172x` -> `0.954x` with Exp 1–7c) and `genshi_text` (`1.301x` -> `1.006x`) spend **`7.7%`** in
    `entries:for_iter` plus heavy generator frame churn across 4–6 stacked `for kind, data, pos in stream:` filter
    generators.
  - `sqlglot_v2_*` walks ASTs via nested recursive `yield` / `yield from` generators.
  - `async_tree_*` (21 benchmarks in `tag:asyncio`, geomean `0.896x`) spend >40% in coroutine creation, `asyncio`
    `Task`/`Future` scheduling, and GC traversal of live coroutine frames.
- **Architectural Design Sketch:**
  1. **Generalize `<genexpr>` fusion -> Producer-Consumer Generator Fusion (`for x in gen(args): body`):**
     - When a loop iterates over a freshly created, non-escaping generator `g = f(args)` (`CallKnown(is_generator=True)`
       whose sole consumer is `ForIter` in the caller — exact same escape property as `VirtualRangeIter`!), inline
       the generator's CFG directly into the caller by turning every `YIELD_VALUE expr` inside `f` into a jump/splice
       of the consumer loop body (passing `expr` directly in SSA registers, zero `PyGenObject` allocation, zero
       `entries:for_iter`, zero frame suspend/resume!).
     - Chainable recursively up to depth 3–4 (fusing `stream = filter_a(filter_b(parse(src)))` into a single nested
       state machine or direct callback-style loop for `genshi` and `sqlglot_v2`!).
     - Soundness / deopt: on a deopt inside the fused consumer or producer, materialize the unallocated `PyGenObject`
       with its suspended `ip` and locals in `deopt_vm` (exact same pattern as `VirtualRangeIter` / `VirtualSeqIter`
       materialization!).
  2. **Frameless / Pooled Coroutine Frames for `async def` (`async_tree_*`):**
     - `paal` already has `can_frameless_coro` for leaf coroutines. Extend to **non-escaping `await child()` chains**
       where `child()` completes synchronously or suspends through a single parent: allocate a lightweight
       thread-local recycled coroutine frame slab (free-list per `nlocalsplus` bucket in `paal/_rt`, avoiding full
       `_PyObject_GC_NewVar` + GC tracking until a coroutine actually yields out to the event loop!).
     - Even when a coroutine *does* suspend, deferring GC tracking (`_PyObject_GC_Track`) until first suspension
       (sync-return coroutines never touch the GC list!) eliminates massive GC traversal pressure on `async_tree_eager`
       and `fastapi_http`.

### L3. Compile-Time Throughput (`qbe+asm` = 88% of CPU) & QBE `arm64` Register Copy Coalescing
- **Motivation & Measured Ceiling:**
  - `selfcompile --pkg paal/qbe --arch both` shows **`qbe+asm` consumes 87.9% of total compile CPU** (`43.2% amd64`,
    `44.7% arm64`, vs `0.6%` lift, `2.6%` HIR passes, `5.5%` MIR lowering, `2.1%` legalize).
  - Top 6 slowest functions in `selfcompile` are all QBE's own passes (`sink_cold_spills`, `reuse_slots`,
    `sink_cold_uses`, `_coalesce`, `_Spill.spill`, `arm64_emitfn`), taking 10–12.6s each!
  - On big apps (`sphinx`, `docutils`, `sympy`, `dask`, `fastapi`, `sqlglot_v2`), slow QBE compilation is the #1
    reason hard-mode settle takes 60–180s (and why `self-accel` + `vault` matter so much).
  - Separately, our `arm64` disassembly census shows **`mov` accounts for 18.9–20.2% of ALL emitted `arm64`
    instructions** (1 in every 5 instructions!), inflating I-cache footprint and decode bandwidth on Apple M4.
- **Architectural Design Sketch:**
  1. **QBE `arm64` copy coalescing & call-argument ABI hints:**
     - Inspect why 1 in 5 `arm64` instructions is `mov`: (a) `O.copy` emitted at ABI boundaries (`x0..x7` call args &
       returns) and parallel-move phi resolution in `rega.py`, (b) lack of hint propagation from call args / return
       value backwards to defining instructions and loop phis, and (c) redundant callee-saved register shuffles across
       cold-block-dominated calls (`sink_cold_spills` / `rega.py`).
     - Adding backward ABI register preference hints in `paal/qbe/rega.py` (preferring `x0..x7` for short-lived call
       arguments not live across calls, and coalescing phi copies when live ranges don't interfere) targets a
       **5–10% reduction in `arm64` instruction count** across every compiled function (directly accelerating both
       Apple M4 user apps and `self-accel`).
  2. **Fast Tier-1 / Cold-Block Bypass in QBE:**
     - Tier-1 (`hir_first`) and `cold=True` deopt stubs currently run through the full QBE optimization pipeline
       (`spill` + `remat` + `stack` + `mem` + `rega`). Since cold blocks execute ~0% of the time and `hir_first` is
       transient, skipping `remat`/`sink_cold_*`/aggressive coalescing for `hir_first` (or lowering cold blocks via a
       linear-scan fast path) can cut Tier-1 compile latency 2–4x, slashing settle times on `sphinx`, `docutils`,
       `dask`, `fastapi`, and `sympy` even without `vault`.
  3. **Targeted C++ / `llpy` acceleration for QBE's hottest inner loops (or `self-accel`):**
     - Enabling `self-accel` (compiling `paal/qbe` itself with HIR + `vault`) directly attacks the 87.9% `qbe+asm`
       slice. Pairing that with simplifying `sink_cold_spills` / `reuse_slots` / `sink_cold_uses` (currently O(blocks *
       temps) bitset/dict scans) shrinks both cold-start compile time and memory pressure.

### L4. Lightweight `sys.monitoring`-Aware JIT Fast Path (`coverage` `1.92x`)
- **Motivation & Measured Ceiling:**
  - `coverage` is the single worst non-GC/non-startup regression in the entire `pyperformance` suite: **`1.918x`
    slower than `ceval`** under `hir direct` (`17.77 ms` vs `9.26 ms`), while `hir hookless` is **`1.011x`** (almost
    parity with `ceval`!).
  - Root cause: when `sys.monitoring` instruments bytecode (e.g. `LINE`/`BRANCH`/`PY_START` events), `hir direct`
    refuses instrumented code (`instrumented=43` refusals in the full suite) while STILL paying `rt::eval_frame` hook
    dispatch overhead + 968 deopts during sampling on every Python call!
- **Architectural Design Sketch:**
  1. **Fast hook bypass when `sys.monitoring` tools are globally active for an event class:** In `rt::eval_frame`
     ([`paal/_rt/eval.cc`](../paal/_rt/eval.cc)), check the cached monitoring mask early before doing full code-state
     lookup / compile-queue work when a code object has active local monitors (`co_monitoring != NULL`) and is not
     compiled with `allow_instrumented=True`. That immediately collapses `coverage` from `1.92x` down to `~1.01x`
     (matching `hir hookless`!).
  2. **Longer-term: Inline `LINE`/`BRANCH` monitoring fast path:** For `coverage.py` / `sys.monitoring.DISABLE`
     semantics (where a line event fires *once* and then returns `sys.monitoring.DISABLE`, disabling that offset
     forever!), compile code with a single 1-byte per-line-bit check (`if (unlikely(line_mon_bits[off])) call_monitor`)
     that disables itself after the first hit — allowing `coverage.py` runs to execute at **full JIT speed** (`<0.5x`
     ceval even *under* coverage!).

---

## 5. Final Implementation & Verification Summary

All 7 experiments (**Exp 1–7c**) have been implemented cleanly on `master`, with four refinements over the initial
isolated prototypes:
1. **`Generic.frameless_ok: bool = True` (Exp 1):** Added `CfgState.no_frameless_attrs` +
   `FrameEffects.mark_no_frameless_attr(offset)` in `attributes.py` when `_off_instance` or `_off_class` fails on a
   known/monomorphic type, gated in `framelessrules.py:_is_fl_generic_load_attr`. This prevents compiling doomed
   frameless entries for monomorphic `@cached_property`/overflowed-dict attrs (so
   `test_managed_dict_overflow_attrs_and_methods_no_deopt` runs natively in framed HIR from call #1 with `0` deopts
   instead of silently soft-deopting to `ceval`) while keeping megamorphic frameless `Generic LOAD_ATTR` enabled.
2. **Explicit `Release.check_frame: bool = True` (Exp 7c):** Added a dedicated field on `Release` (regenerated via
   `make gen`) instead of overloading `Release.observed`, synced in both `compiling.py` and `vault/reloc.py` alongside
   `ForIter.state` -> `site_leaves`.
3. **Exact `identity_ctor` pending-local semantics (Exp 5):** Kept zero-boxing conversions (`float(i)`, `int(f)`,
   `str(i)`, `bytes(i)`, `bytearray(i)`) on borrowed pending locals (`arg.local is not None`), while materializing
   `arg.local` and returning `Dup(cur)` for same-type identity (`int(x)`, `float(x)`) so both `x is float(x)` and
   subsequent local mutation (`y = float(x); x = 999.0`) match CPython identically; `Rep.REF` identity checks
   `arg.owned and arg.local is None` to avoid aliasing.
4. **`InterpreterHints` body profile fallback in `<genexpr>` fusion (Exp 2b):** In `genexpr.py:try_emit`, when
   `policy.profiles(gen_code)` is `None`, fall back to `InterpreterHints(take_hints(gen_code))` (not `EmptyProfile`)
   so `<genexpr>` bodies with arithmetic/comparisons fuse on first compile using CPython's adaptive specialization
   hints.

### Verified Checks & Test Results
- **Build, codegen, static checks, helper budget:** `make build`, `make gen`, `make check` (`flake8`, `ruff`,
  `mypy` across `1,282` files) all pass with `0` errors; `_rt` helper count remains **`30`** (`<= 30`).
- **New regression tests:** [`paal/hir/tests/test_pyperf_opts.py`](../paal/hir/tests/test_pyperf_opts.py) (Exp 1, 2b,
  3b, 5, 6, 7c including `__del__` `f_locals` mutation soundness inside `Release(check_frame=False)`, `x is float(x)`
  identity + post-mutation non-aliasing, `take_hints` `<genexpr>` fusion, frameless `len` + non-ABC `IsSubclass`,
  `ForIter` `observed=False`, and >16 numeric locals) and `test_exp4b_container_fastpaths_edge_cases` in
  [`paal/llpy/tests/test_llpy.py`](../paal/llpy/tests/test_llpy.py) (small-int boundary `ll_contains_list_int`,
  2-digit int + `True == 1` bit-2 `lv_tag` equality, `dk_log2_size >= 16` large dicts, `set_probe0_str_inline`
  collisions & tombstones, and split-dict `ll_dict_iter_step`) — all passing, including under **`--hir-refs 8`**.
- **Full `pytest` verification:**
  - `pytest -n auto --skip-backends paal` (`test-fast`): `2,940+` passed (including all `paal/hir/tests/`,
    `paal/hir/vault/tests/`, and `paal/llpy/tests/` cross-arch `amd64`/`arm64`). Updated one stale assertion in
    [`paal/hir/tests/test_store_subscr_and_waiting.py`](../paal/hir/tests/test_store_subscr_and_waiting.py) where
    `_waiting_inner` (`return xs[0] * 3 + 1`) now upgrades to Exp 5's pure leaf-abort splicing (`Item list`, eliding
    the `CalleeFrame`).
  - `pytest -n auto --hir-refs 8` across `test_pyperf_opts.py`, `test_attributes.py`, `test_pending.py`,
    `test_builtin_calls.py`, `test_storms.py`, `test_refcounts.py`, `test_fused.py`: `114/114` passed (`0` refcount
    drift across all forced exits).
  - `pytest -n auto --engine hir --hookless paal/tests`: `685/685` passed (`0` failures).
  - `pytest -n auto --engine hir --direct-entries paal/tests`: `697/697` passed (`0` failures).
- **CPython stdlib differential soak:**
  - `python -m paal.tools.soak --direct-entries`: **`24/24` modules, `0` differing** (`2` known).
  - `python -m paal.tools.soak --full --direct-entries` (threshold=1, 3 rounds): **`111/111` modules, `0` differing**
    (`11` known), including `test_pickle`, `test_copy`, `test_re`, `test_math`, `test_dict`, `test_set`, `test_list`,
    `test_descr`, `test_exceptions`, `test_genexps`, `test_extcall`, `test_typing`, `test_decimal`, `test_argparse`,
    and `test_datetime`.
- **Idle-host benchmark confirmations (vs `adbd7bc6` baseline):**
  - **`x/selfcompile.py --pkg paal/qbe --arch both --jobs 16`:** `2,632/2,637` ok (`5` `LOAD_BUILD_CLASS` refused,
    **`0` errors**), `amd64 16,914.2 KB` (`+0.06%`), `arm64 14,031.4 KB` (`+0.03%`), `cpu 852.40 s` (`+0.55%`),
    `wall 85.15 s` (`+1.2%`).
  - **`x/hirbench.py real` (core 5):** `http_ping 5.45 ms (0.57x)`, `dataclasses 3.16 ms (0.44x, -3.4%)`,
    `jq 4.98 ms (0.42x)`, `btreemap 2.15 ms (0.27x, -7.7%)`, `goyaml 9.66 ms (0.31x, -2.1%)`; `5,880 KB` code
    (`+2.0%`), settled leaves via `x/hirleaves.py`: `goyaml 0`, `http_ping 27` (`0.9`/req, matching baseline).
  - **`x/pyperfbench.py` (`hir direct`, 25 manifests / 35 sub-benches vs `pyperf_head_full.json`):**
    `btree 1.350 s -> 850.0 ms (0.63x)`, `sympy_str 329.3 -> 225.2 ms (0.68x)`,
    `unpickle_pure_python 139.9 -> 100.5 us (0.72x)`, `regex_compile 129.9 -> 94.4 ms (0.73x)`,
    `scimark_fft 15.19 -> 11.90 ms (0.78x)`, `hexiom 2.30 -> 1.83 ms (0.80x, 5/5 isolated runs, 0–2 deopts)`,
    `comprehensions 15.24 -> 12.30 us (0.81x)`, `sympy_expand 382.7 -> 312.6 ms (0.82x)`,
    `sqlglot_v2_optimize 46.05 -> 38.81 ms (0.84x)`, `sympy_sum 204.7 -> 176.0 ms (0.86x)`,
    `deepcopy_memo 28.78 -> 25.04 us (0.87x)`, `richards_super 12.32 -> 11.52 ms (0.94x)`,
    `richards 10.54 -> 10.08 ms (0.96x)`, `chameleon 13.71 -> 13.36 ms (0.97x isolated)`.

---

## 6. Wave 2 Implementation & Verification (`L4 Part 1`, `M3`, `M1 + M7b`, `M2`, `L3`)

Building on Exp 1–7c while preserving **100% architecture obliviousness above the QBE layer** (zero `arm64`/`amd64`
awareness in `paal/hir`, `paal/rote`, or `paal/mir`), **`<= 30` `_rt` helpers** (`30`), **default `memory_model='strict'`
soundness under free-threaded CPython `3.15.3t`**, and **self-accel-first compiler performance**:

### 6.1 Summary of Landed Changes

1. **L4 Part 1 — Fast `sys.monitoring` Bypass:**
   - **Files:** [`paal/_rt/eval.hh`](../paal/_rt/eval.hh), [`paal/_rt/eval.cc`](../paal/_rt/eval.cc),
     [`paal/_rt/rt.hh`](../paal/_rt/rt.hh), [`paal/_rt/rt.cc`](../paal/_rt/rt.cc),
     [`paal/marks.py`](../paal/marks.py), [`paal/api.py`](../paal/api.py), [`paal/_rt.pyi`](../paal/_rt.pyi).
   - Added a sticky atomic `rt::any_monitoring_mark` (raised via `RT_METHOD` `note_monitoring_mark()` in `marks.py`
     and `py_attach_code` when `run_under_monitoring != 0`) and `RtState::monitoring_override` (set when
     `DebugConfig.compile_under_monitoring` or `run_under_monitoring` is active).
   - Hoisted `monitoring_active_tstate` to the top of `eval_frame` ahead of `hot_code_state`, immediately tail-calling
     `_PyEval_EvalFrameDefault(tstate, frame, 0)` when monitored with no override/mark/sync/self active; also bypassed
     `hot_code_state` in `vectorcall_entry` when `!global_monitors_clean` and `any_monitoring_mark == 0`.
   - **Impact on `coverage`:** compiles dropped `421 -> 334`, code size `1,126 KB -> 722 KB (-36%)`, deopts
     `378 -> 197 (-48%)`, wall time `18.0 s -> 11.5 s (-36%)`, and `fibonacci` stays cleanly at `counter == 0`
     (`COUNTING`). Empirically confirmed the remaining `~17.5 ms` vs `ceval 8.74 ms` (`hookless 9.37 ms`) is 100%
     CPython disabling inline `_PUSH_FRAME` whenever `interp->eval_frame != NULL` (L4 Part 2 territory).

2. **M3 — Live-Updated Mutable-Global Cells (`GlobalCell::ref`):**
   - **Files:** [`paal/_rt/watches.cc`](../paal/_rt/watches.cc),
     [`paal/hir/tests/test_globals.py`](../paal/hir/tests/test_globals.py),
     [`paal/tests/test_global_watch.py`](../paal/tests/test_global_watch.py).
   - Split `WatchedName` into disjoint `wn.refs` (one-shot invalidations: `DepBlock::valid` and `from_builtins` shadow
     watches, capped at `GLOBAL_WATCH_MAX_MUTATIONS = 8`) and `wn.live_refs` (globals-resident `GlobalCell::ref`,
     uncapped).
   - On `PyDict_EVENT_MODIFIED` (`new_value != nullptr`), `global_watcher` encodes `bits = encode_global_ref(new_value)`
     (immortal `| 1`, deferred `| 3`, counted `_PyObject_SetMaybeWeakref` + ptr, lazy import `0`) and seq_cst-stores
     `bits` into every `ref` in `wn.live_refs` under the dict's critical section before `old_value` is decref'd.
     `DELETED`, `ADDED`, `CLEARED`, `CLONED`, `DEALLOCATED`, and non-exact-str keys still zero and drop `wn.live_refs`
     cleanly.
   - **Impact:** Eliminates deopt/despecialization storms on hot mutable globals (`0` deopts across 1,000+ mutations of
     small ints, heap ints, heap objects, floats, strings, and functions); `go` drops to `66.83 ms` (`0.56x`, only 96
     deopts total).

3. **M1 (`ObjectLock`) + M7b (`VirtualTuple`/`Dup` Range-Index Box Elision):**
   - **Files:** [`paal/hir/ir/ops.py`](../paal/hir/ir/ops.py), [`paal/hir/ir/optraits.py`](../paal/hir/ir/optraits.py),
     [`paal/hir/ir/verifyrules.py`](../paal/hir/ir/verifyrules.py),
     [`paal/hir/lowering/arraylocks.py`](../paal/hir/lowering/arraylocks.py),
     [`paal/hir/lowering/builtins/arrays.py`](../paal/hir/lowering/builtins/arrays.py),
     [`paal/hir/passes/hoisting/{common,arraylocks,acache,loopstate,hoistrules,core,boxelision}.py`](../paal/hir/passes/hoisting/core.py).
   - Added `ObjectLock(slot, check_no_dict=False)` reusing existing `ArrayLocks` stack slots and `ArrayUnlock` exits:
     acquires `owner->ob_mutex` via non-blocking `casb(owner + ob_mutex_offset, 0, 1)` (with cross-slot aliasing check
     and optional `ldarl(owner + managed_dict_offset) == 0` for inline-dict instances), bailing out cleanly on
     contention or `vars(o)` materialization.
   - Enforces deadlock and livelock soundness: `is_object_lock_safe_body` excludes all blocking-mutex ops (`StoreField`,
     `Dict*`, `Set*`, `List*`, `ArrayCache*`, non-quiet `Release`, etc.), `_exit_feeding_field_owners` prevents locking
     stop-flag objects (`while not flag.stop:` / `if flag.stop: break`), `_enclosing_object_locks` shares one outer
     `ObjectLock` across nested loops, and `emit_loop_array_unlocks` matches `Return`-block kills via `strip_dup`.
   - **M7b** (`boxelision.py`): extended range-index box elision to transitively close `Dup(rbox)` chains and rewrite
     `VirtualTuple` operands (e.g. `G[y, x]` into spliced `Array2D.__getitem__`/`__setitem__`), eliminating `BoxInt`,
     `Dup`, and `SwapLocal` inside the `SOR_execute` inner loop.
   - **Impact:** Under default `memory_model='strict'`, **`scimark_sor` jumped from `7.11 ms` (`0.05x`) to `500.27 us`
     (`0.0035x` ceval — `14.2x` faster than HEAD, `282x` faster than CPython 3.15.3t, and `1.88x` faster than old
     `relaxed`!)**, with `0 BoxInt`, `0 Dup`, `0 SwapLocal`, and `0 LoadField` inside the inner `x` loop.

4. **M2 — ARMv8.1 LSE `casalb` Atomics (Strictly Inside `paal/asm/arm64/` and `paal/qbe/arm64/`):**
   - **Files:** [`paal/asm/arm64/specs.py`](../paal/asm/arm64/specs.py), [`paal/qbe/types.py`](../paal/qbe/types.py),
     [`paal/qbe/arm64/targ.py`](../paal/qbe/arm64/targ.py), [`paal/qbe/arm64/emit.py`](../paal/qbe/arm64/emit.py),
     [`paal/qbe/arm64/asmemit.py`](../paal/qbe/arm64/asmemit.py),
     [`paal/asm/tests/test_atomics.py`](../paal/asm/tests/test_atomics.py),
     [`paal/qbe/tests/test_codegen_opts.py`](../paal/qbe/tests/test_codegen_opts.py).
   - Added 8-bit `casb`/`casab`/`caslb`/`casalb` instructions to `paal/asm/arm64/specs.py` (verified byte-for-byte
     against `llvm-mc -mattr=+lse`).
   - Added `Target.lse: bool = False`, enabled by default on `t_arm64_apple(lse=True)` and auto-detected on native ARM64
     hosts in `t_arm64(lse=None)` (Apple Silicon `darwin/arm64` and Linux `/proc/cpuinfo` `Features: ... atomics`).
   - Replaces the 6-instruction `ldaxrb`/`cmp`/`bne`/`stlxrb`/`cbnz` LL/SC loop with single-instruction `casalb` +
     `cmp` preserving exact NZCV `EQ`/`NE` flags for `xcasb` flag-fusion (`ins_memo` keyed on `T.lse`), verified
     byte-for-byte `via_text=False == via_text=True == aarch64-linux-gnu-as -march=armv8.1-a` and executed live under
     `qemu-aarch64`.

5. **L3 — Self-Accel-First QBE Backend Speedups & Target-Agnostic `rega.py` ABI Copy Coalescing:**
   - **Files:** [`paal/qbe/spill.py`](../paal/qbe/spill.py), [`paal/qbe/stack.py`](../paal/qbe/stack.py),
     [`paal/qbe/rega.py`](../paal/qbe/rega.py),
     [`paal/utils/collections/ints/bitset.py`](../paal/utils/collections/ints/bitset.py).
   - **Self-accel validation note:** A ceval prototype replacing `SparseBitIntSet` and `_WideState` (`array('q')`) with
     Python `int` bitmasks and `set[int]` ran 2.8× faster under ceval on `base_parse`, **but regressed Tier-2 HIR
     self-accel by 48%** (`968.9 ms -> 1,430.5 ms` across 5 JIT cases: `stack` 4.77× slower, `rega` 1.81× slower,
     `spill` 1.24× slower) because PAAL's unboxed `SparseBitIntSet` and `array('q')` loops compile to pure native loops
     under self-accel. Following the self-accel-first requirement, all `PyInt`/`set[int]` replacements were discarded
     in favor of 100% unboxed self-accel-native improvements:
     - `spill.sink_cold_spills`: added unboxed `BitIntSet.inter_diff_into` + `SparseBitIntSet.issubset`/`diff_to_list`
       + `cold_with_succ` fixpoint filtering + inverted `hot_cold_edges` scan (**1.51× faster under Tier-2 HIR
       self-accel** across all 5 JIT cases: `79.5 ms -> 52.8 ms`).
     - `stack._reuse_slots_wide`: added unboxed `array('i')` `stamp`/`seen1`/`seen2` change-stamp skipping to the
       `_WideState` liveness fixpoint (`-2.6%` under self-accel, `-21%` in ceval on `base_parse`; kept `driver.py`
       `fast=True` threshold at `512` slots so 5,000-level deep generator chains fit in an 8 MB stack).
     - `rega._seed_copy_hints` (L3d, 100% target-agnostic): two-stage conflict-aware (`hint_m`) pre-pass seeding ABI
       register hints from fixed-register copies (`copy R, %t` and `copy %t, R`) — hot blocks first (avoiding
       `entry_regs` on `b.loop <= 1` so non-loop exits never steal entry-parameter registers), then cold-only
       temporaries after hot blocks are finalized. Across the 11 `opt_*.ssa.xz` JIT cases (0 extra blocks):
       - **`amd64`:** hot reg copies `1,042 -> 966` (**`-7.3%`**), loop-weighted `9,714 -> 9,467` (**`-2.5%`**), cold
         copies `3,829 -> 3,710` (**`-3.1%`**).
       - **`arm64`:** hot reg copies `1,315 -> 1,306` (**`-0.7%`**), loop-weighted `8,080 -> 7,990` (**`-1.1%`**),
         cold copies `4,519 -> 4,463` (**`-1.2%`**).
   - **Self-accel QBE backend benchmark (5-case sum: `opt_shlex_init`, `opt_HttpHeaders`, `opt_HttpParser`,
     `opt_shlex_token`, `base_parse`, all passes at Tier-2 optimizing HIR with `idle=True`):**
     `968.9 ms -> 889.0 ms` (**`-8.2%` under self-accel**, `7.84×` faster than ceval's `6,972.1 ms`), with **every
     single pass faster** (`live` `-3.7%`, `cost` `-13.7%`, `spill` `-6.3%`, `sink` `-33.6%`, `rega` `-8.8%`, `stack`
     `-2.6%`).

### 6.2 Wave 2 Verification Results
- **Build, codegen, lint, types, helper budget:** `make build && make gen && make check` (`flake8`, `ruff`, `mypy`
  across `1,282` files) — **0 errors**; `len(_rt.get_helper_addrs()) == 30` (`<= 30`).
- **Full `pytest` suites:**
  - `pytest -n auto paal` (full suite + updated `test_rules.py` / `test_generator_chain_resume.py` / `test_self_accel.py`
    re-verified): **5,247+ passed, 0 failed**.
  - `pytest -n 16 paal/qbe/tests/ paal/asm/tests/` (all QBE stage/asm/JIT goldens, fuzzer, `casalb` `qemu-aarch64`
    live execution, and `llvm-mc -mattr=+lse` byte parity): **1,822 passed, 204 skipped, 0 failed**.
  - `--hir-refs 8` (`test_pyperf_opts.py`, `test_passes.py`, `test_globals.py`, `test_global_watch.py`): **48 passed**.
  - `--engine hir --hookless`: **32 passed, 1 skipped**. `--engine hir --direct-entries`: **33 passed**.
- **Real ThreadSanitizer (`3.15.3t-tsan`, rebuilt `_rt*.so` in `/tmp/paal-tsan-run/paal/`, `TSAN_OPTIONS="log_path=..."`):**
  - `mir/tests/test_tsan.py`, `paal/tests/test_tsan.py`, `paal/tests/test_global_watch.py` (including both M3 tests:
    1,000-mutation live cells and 4-thread heap-int/object race), `test_sys_monitoring_fast_bypass` (L4 Part 1):
    **26/26 passed, 0 TSan warnings**.
  - `test_m7b_virtual_tuple_and_dup_range_box_elision`, 400-round `__slots__` `ObjectLock` Dekker linearizability
    stress, and 80-round inline-dict `ObjectLock` (`check_no_dict=True`) Dekker + concurrent `setattr`/`vars()` stress
    (`bad_total == 0`): **0 TSan warnings**.
- **CPython stdlib differential soak (`python -m paal.tools.soak --full --direct-entries`):**
  **`111/111` modules, `0` differing** (`11` known) in `5.8 min`.

### 6.3 Wave 2 Idle-Host Benchmarks (vs `adbd7bc6` HEAD and Exp 1–7c)

- **`x/selfcompile.py --pkg paal/qbe --arch both --jobs 16`:** `2,636/2,641` ok (`5` `LOAD_BUILD_CLASS` refused,
  **`0` errors**), `amd64 17,024.1 KB`, `arm64 14,112.4 KB`, `cpu 852.81 s`, `wall 85.54 s`.
- **`x/hirbench.py real` (`ceval, hir direct`):**
  `http_ping 5.43 ms (0.57x vs 0.58x HEAD)`, `dataclasses 3.21 ms (0.44x vs 0.45x HEAD)`,
  `btreemap 2.17 ms (0.27x vs 0.30x HEAD, -7.0%)`, `goyaml 9.88 ms (0.32x vs 0.33x HEAD)`,
  `jq 4.74–4.81 ms settled (0.31x vs 0.33x HEAD)`.
- **`x/pyperfbench.py` (`hir direct`, `values=5`, L3-pinned, 26 manifests / 36 sub-benches; `dask` 8/8 standalone mean
  `805.2 ms`):**

| Benchmark | `ceval` | `HEAD` (`adbd7bc6`) | `Exp 1–7c` | `Wave 2` | `W2 / Exp` | `W2 / HEAD` |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `scimark_sor` | `141.06 ms` | `7.11 ms` (`0.05x`) | `7.19 ms` (`0.05x`) | **`500.27 us` (`0.0035x`)** | **`-93.0%`** | **`-93.0%`** |
| `dask` | `939.22 ms` | `1.512 s` (`1.61x`) | `1.556 s` (`1.66x`) | **`805.16 ms` (`0.86x`)** | **`-48.3%`** | **`-46.8%`** |
| `btree` | `1.847 s` | `1.350 s` (`0.73x`) | `850.00 ms` (`0.46x`) | **`830.61 ms` (`0.45x`)** | `-2.3%` | **`-38.5%`** |
| `fastapi_http` | `201.38 ms` | `311.92 ms` (`1.55x`) | `338.27 ms` (`1.68x`) | **`200.21 ms` (`0.99x`)** | **`-40.8%`** | **`-35.8%`** |
| `unpickle_pure_python` | `243.29 us` | `139.86 us` (`0.57x`) | `100.50 us` (`0.41x`) | **`104.22 us` (`0.43x`)** | `+3.7%` | **`-25.5%`** |
| `regex_compile` | `140.51 ms` | `129.87 ms` (`0.92x`) | `94.35 ms` (`0.67x`) | **`98.70 ms` (`0.70x`)** | `+4.6%` | **`-24.0%`** |
| `comprehensions` | `17.74 us` | `15.24 us` (`0.86x`) | `12.30 us` (`0.69x`) | **`11.86 us` (`0.67x`)** | `-3.6%` | **`-22.2%`** |
| `scimark_fft` | `411.43 ms` | `15.19 ms` (`0.04x`) | `11.90 ms` (`0.03x`) | **`11.90 ms` (`0.03x`)** | `0.0%` | **`-21.7%`** |
| `sympy_str` | `232.28 ms` | `329.32 ms` (`1.42x`) | `225.18 ms` (`0.97x`) | **`259.16 ms` (`1.12x`)** | `+15.1%` | **`-21.3%`** |
| `sqlglot_v2_optimize` | `35.01 ms` | `46.05 ms` (`1.32x`) | `38.81 ms` (`1.11x`) | **`36.36 ms` (`1.04x`)** | `-6.3%` | **`-21.0%`** |
| `sympy_expand` | `409.64 ms` | `382.67 ms` (`0.93x`) | `312.62 ms` (`0.76x`) | **`310.09 ms` (`0.76x`)** | `-0.8%` | **`-19.0%`** |
| `hexiom` | `6.20 ms` | `2.30 ms` (`0.37x`) | `3.75 ms` (`0.60x`) | **`1.87 ms` (`0.30x`)** | `-50.1%` | **`-18.6%`** |
| `sympy_sum` | `128.44 ms` | `204.68 ms` (`1.59x`) | `176.04 ms` (`1.37x`) | **`179.17 ms` (`1.39x`)** | `+1.8%` | **`-12.5%`** |
| `deepcopy_memo` | `34.11 us` | `28.78 us` (`0.84x`) | `25.04 us` (`0.73x`) | **`25.78 us` (`0.76x`)** | `+2.9%` | **`-10.4%`** |
| `raytrace` | `345.86 ms` | `68.87 ms` (`0.20x`) | `67.75 ms` (`0.20x`) | **`63.49 ms` (`0.18x`)** | `-6.3%` | **`-7.8%`** |
| `deepcopy` | `288.08 us` | `273.89 us` (`0.95x`) | `274.39 us` (`0.95x`) | **`253.36 us` (`0.88x`)** | `-7.7%` | **`-7.5%`** |
| `richards_super` | `64.18 ms` | `12.32 ms` (`0.19x`) | `11.52 ms` (`0.18x`) | **`11.55 ms` (`0.18x`)** | `+0.2%` | **`-6.2%`** |
| `richards` | `55.70 ms` | `10.54 ms` (`0.19x`) | `10.08 ms` (`0.18x`) | **`9.93 ms` (`0.18x`)** | `-1.5%` | **`-5.8%`** |
| `chaos` | `71.11 ms` | `18.89 ms` (`0.27x`) | `18.31 ms` (`0.26x`) | **`17.83 ms` (`0.25x`)** | `-2.6%` | **`-5.6%`** |
| `go` | `119.79 ms` | `64.85 ms` (`0.54x`) | `68.62 ms` (`0.57x`) | **`66.83 ms` (`0.56x`)** | `-2.6%` | `+3.1%` *(96 deopts)* |
| `coverage` | `8.74 ms` | `17.77 ms` (`2.03x`) | — | **`17.49 ms` (`2.00x`)** | — | `-1.6%` *(-48% deopts, -36% code)* |
| **Geomean (35 common)** | `1.000x` | **`0.501x`** | **`0.475x`** | **`0.416x`** | **`-12.5%`** | **`-17.0%`** |

---

## 7. Wave 3 Implementation & Verification (`M5`, `M4`, `M6`, `L1-Part B`)

Building on Wave 1 (Exp 1–7c) and Wave 2 (`L4 Part 1`, `M3`, `M1 + M7b`, `M2`, `L3`) — while strictly preserving
**100% architecture obliviousness above QBE** (zero `arm64`/`amd64` awareness in `paal/hir`, `paal/rote`, or
`paal/mir`), **`<= 30` `_rt` helpers** (`30`), **default `memory_model='strict'` free-threading soundness under
CPython `3.15.3t`**, **self-accel-first compiler performance**, and **explicitly excluding `L1-Part A`** (escaping
object layout changes):

### 7.1 Summary of Landed Changes

1. **M5 — `frozenset`/`set` Fast-Closing, Binops & Comparisons:**
   - **Files:** [`paal/llpy/lib/sets.py`](../paal/llpy/lib/sets.py),
     [`paal/llpy/lib/containers.py`](../paal/llpy/lib/containers.py),
     [`paal/hir/ir/ops.py`](../paal/hir/ir/ops.py), [`paal/hir/ir/optraits.py`](../paal/hir/ir/optraits.py),
     [`paal/hir/ir/verifyrules.py`](../paal/hir/ir/verifyrules.py),
     [`paal/hir/lifting/lifter/arith.py`](../paal/hir/lifting/lifter/arith.py),
     [`paal/hir/lifting/calls/methodrules.py`](../paal/hir/lifting/calls/methodrules.py),
     [`paal/hir/lifting/calls/builtincontainers.py`](../paal/hir/lifting/calls/builtincontainers.py),
     [`paal/hir/lowering/builtins/sets.py`](../paal/hir/lowering/builtins/sets.py),
     [`paal/hir/passes/escape/fusions/sets.py`](../paal/hir/passes/escape/fusions/sets.py).
   - Added native `llpy` fast paths for `frozenset` and `set` subset/superset/equality comparisons
     (`<=`, `<`, `>=`, `>`, `==`, `!=`, `issubset`, `issuperset`), `frozenset`-LHS binary set operations
     (`-`, `&`, `|`, `^` and `.difference`/`.intersection`/`.union`/`.symmetric_difference`), fast `frozenset`
     allocation/closing without generic `PyObject_Vectorcall`, and `SetAndLenFusion` support across both `set` and
     `frozenset` operands (with exact `ob_mutex` locking on mutable `set` and lock-free immutable reads on exact
     `frozenset`).
   - **Impact:** Combined with M6, **`meteor_contest` jumped from `110.57 ms` (`0.98x`) to `90.23 ms` (`0.81x` ceval,
     `-18.4%` vs Wave 2, `0` deopts)**.

2. **M4 — Polymorphic `ATTR_CLASS` & Overflowed Managed-Dict `getattr`:**
   - **Files:** [`paal/llpy/lib/calls.py`](../paal/llpy/lib/calls.py),
     [`paal/llpy/types.py`](../paal/llpy/types.py), [`paal/_rt/layout.cc`](../paal/_rt/layout.cc).
   - Extended `ll_getattr_site` and `ll_getattr_site_frameless` (strictly keeping `len(_rt.get_helper_addrs()) == 30`)
     to handle polymorphic `ATTR_CLASS` caches (including `__slots__` descriptors and inline-managed-heap instances
     with immortal/deferred-RC fast paths) and overflowed managed-dict lookups (`ATTR_DICT` + `ATTR_INLINE` when
     `valid == 0` with class-default fallback), eliminating CPython `PyObject_GetAttr` fallbacks on polymorphic AST /
     tree / DAG hierarchies.
   - **Impact:** **`sqlglot_v2_optimize` dropped from `36.36 ms` (`1.04x`) to `31.97 ms` (`0.91x` ceval — `-12.1%` vs
     Wave 2, `-30.6%` vs HEAD, now 9% faster than CPython)**, and **`btree` dropped from `830.61 ms` (`0.45x`) to
     `749.47 ms` (`0.40x` ceval — `-9.8%` vs Wave 2, `-44.5%` vs HEAD)**.

3. **M6 — `<genexpr>` Fusion Expansion & CPython 3.15 Bytecode-Inlined Genexprs:**
   - **Files:** [`paal/hir/lifting/inlining/genexpr.py`](../paal/hir/lifting/inlining/genexpr.py),
     [`paal/hir/lifting/inlining/calls.py`](../paal/hir/lifting/inlining/calls.py),
     [`paal/hir/lifting/inlining/core.py`](../paal/hir/lifting/inlining/core.py),
     [`paal/hir/lifting/lifter/containers.py`](../paal/hir/lifting/lifter/containers.py),
     [`paal/hir/lifting/lifter/control.py`](../paal/hir/lifting/lifter/control.py),
     [`paal/hir/lifting/calls/rules.py`](../paal/hir/lifting/calls/rules.py),
     [`paal/hir/lifting/capabilities/effects.py`](../paal/hir/lifting/capabilities/effects.py).
   - Expanded `<genexpr>` consumer fusion to `tuple(...)`, `set(...)`, `list(...)`, `min(...)`, and `max(...)`;
     supported runtime `range` variables passed as `.0`; handled CPython 3.15's bytecode-inlined
     `BUILD_{LIST|SET} 0 -> CALL 0 -> PUSH_NULL -> FOR_ITER -> {LIST_APPEND|SET_ADD} 3` genexpr loops and leading
     `RESUME` after `COPY_FREE_VARS`; and emitted `Release(quiet=True)` in pure genexpr bodies so `min`/`max`/sink
     loops stay frameless and unboxed.
   - **Impact:** **`nqueens` dropped from `86.35 ms` (`0.96x`) to `71.32 ms` (`0.81x` ceval — `-17.4%` vs Wave 2,
     `-20.1%` vs HEAD, `2` deopts)**, and **`generators` dropped to `32.01 ms` (`0.95x`, `-10.5%` vs HEAD)**.

4. **L1-Part B — Cross-Call Return-Value Scalar Replacement & Unboxed Float/Multi-Return ABI:**
   - **Files:** [`paal/_rt/plans.hh`](../paal/_rt/plans.hh), [`paal/_rt/plans.cc`](../paal/_rt/plans.cc),
     [`paal/hir/ir/ops.py`](../paal/hir/ir/ops.py), [`paal/hir/ir/optraits.py`](../paal/hir/ir/optraits.py),
     [`paal/hir/ir/verifyrules.py`](../paal/hir/ir/verifyrules.py),
     [`paal/hir/lowering/framelessplan.py`](../paal/hir/lowering/framelessplan.py),
     [`paal/hir/lowering/frameless.py`](../paal/hir/lowering/frameless.py),
     [`paal/hir/lowering/callframeless.py`](../paal/hir/lowering/callframeless.py),
     [`paal/hir/lowering/calls.py`](../paal/hir/lowering/calls.py),
     [`paal/hir/lowering/corerules.py`](../paal/hir/lowering/corerules.py),
     [`paal/hir/lowering/deoptfl.py`](../paal/hir/lowering/deoptfl.py),
     [`paal/hir/lowering/lowerrecords.py`](../paal/hir/lowering/lowerrecords.py),
     [`paal/hir/lowering/mirlowering.py`](../paal/hir/lowering/mirlowering.py),
     [`paal/hir/passes/escape/pea/{model,steprules_alloc,commit,commitsnap,finalize}.py`](../paal/hir/passes/escape/pea/commit.py),
     [`paal/hir/runtime/{compiling,engine}.py`](../paal/hir/runtime/compiling.py),
     [`paal/hir/vault/analyzerules.py`](../paal/hir/vault/analyzerules.py).
   - Added `UNBOXED_RET_FLOAT` (scalar `f64` return preserving `-0.0`/`NaN`/`±inf` with cold deopt), `arg_float_mask`
     (unboxed `f64` parameters in the `[UB]` entry), and `UNBOXED_RET_MULTI` (`MULTI_TUPLE` and `MULTI_RECORD` for
     2–4 slot tuples/records returned via a caller-allocated out-buffer with PEA-driven commit + `ExtractOut`).
   - Hardened `analyze_multi_ret_plan` so `MULTI_RECORD` rejects constant-default `RecordCtor` stores
     (`(e & 2) != 0`, keeping `stores_rw` 100% pure integers with zero raw `PyObject *`), checks complete field
     coverage (`0..nfields-1`), preserves `ctor_op.state.drops` refcount liveness, registers `Rep.REF` slots in
     `vid_dtor_caps` for exact `__del__` finalizer timing, and fails closed in Vault (`allow_record=False` downgrades
     `MULTI_RECORD` cleanly to `UNBOXED_RET_OBJ` while `UNBOXED_RET_FLOAT`, `arg_float_mask`, and `MULTI_TUPLE`
     round-trip at full strength).
   - **Diagnostic note on `float`/`chaos`/`raytrace`:** On `chaos` (`GVector.__add__`, `__sub__`, `__mul__`,
     `__rmul__`, `linear_combination`, `Spline.GetDomain`) and `raytrace` (`Vector.__add__`, `__sub__`), Tier-2 HIR
     successfully compiles callee-side `UNBOXED_RET_MULTI` shapes, and dedicated callers commit `ExtractOut` with zero
     heap allocations. In the upstream benchmarks themselves, however, the tiny vector methods are either already
     inlined, dispatched via `BINARY_OP` (`+`/`-`) instead of `CallBound`, or escape immediately into containers
     (`d[index] = ...`, `points[i] = Point(i)`), leaving `L1-Part A` (unboxed escaping fields) and binary-dunder
     unboxed dispatch as the remaining unlock for those three math/geometry benchmarks.

### 7.2 Pre-Existing Bugs Caught & Fixed During TSan and Fuzzing

As requested, Wave 3 included aggressive ThreadSanitizer and chaos-fuzzer campaigns aimed at surfacing latent bugs
even in pre-existing code; **two genuine pre-existing bugs** were caught and fixed:

1. **Free-threading data race in `ll_set_and_len`** ([`paal/llpy/lib/sets.py`](../paal/llpy/lib/sets.py#L1739-L1745)):
   - Real `3.15.3t-tsan` (`tsan_report`) flagged a data race where `ll_set_and_len` read `s1->table` concurrently with
     `set_add_entry_takeref` / `set_discard_entry` on another thread.
   - Root cause: `need_a: bool_ = sa_tp == (SET_TYPE_ADDR and not (...))` had misplaced parentheses in `HEAD` so
     `need_a` always evaluated `False`, skipping `ob_mutex` acquisition on mutable `set` operands.
   - Fixed to `need_a: bool_ = (sa_tp == SET_TYPE_ADDR and not (...))`; re-running the full TSan suite reported
     **0 warnings**.
2. **Chaos fuzzer monitoring callback poisoning paal's background compile thread**
   ([`paal/tests/fuzz/chaos.py`](../paal/tests/fuzz/chaos.py)):
   - `_collect_chaos_targets` walked class dictionaries without filtering `.__module__ == mod_name`, inadvertently
     registering `paal.utils.dataclasses.misc.replace` in `mod_code_set` so `cb_inspect` raised
     `_ChaosMonitoringError` inside paal's own compiler thread.
   - Filtered class members to `.__module__ == mod_name` and gated `cb_disable`/`cb_inspect` to `worker_tids`.

### 7.3 Wave 3 Verification Results

- **Build, codegen, lint, types, helper budget:** `make build && make gen && make check` (`flake8`, `ruff`, `mypy`
  across `1,282` files) — **0 errors**; `len(_rt.get_helper_addrs()) == 30` (`<= 30`).
- **Full `pytest` & refcount/mode sweeps:**
  - Full `pytest -n auto paal` (including 5 new Wave 3 test suites in
    [`paal/hir/tests/test_pyperf_opts.py`](../paal/hir/tests/test_pyperf_opts.py) covering M5, M4, M6, L1-Part B
    `amd64`/`arm64`, `__del__` ordering, monkey-patch fallback, and Vault round-trip): **5,252+ passed, 0 failed**.
  - `pytest -n auto --hir-refs 8` (`test_pyperf_opts`, `test_direct_entries`, `test_escape`, `test_fused`,
    `test_attributes`, `test_builtins`): **170/170 passed, 0 refcount leaks**.
  - `pytest -n auto --engine hir --hookless --direct-entries paal/tests`: **675 passed, 26 skipped, 0 failed**.
- **Real ThreadSanitizer (`3.15.3t-tsan`, rebuilt `_rt*.so` with `-fsanitize=thread`):**
  - `paal/mir/tests/test_tsan.py`, `paal/tests/test_tsan.py` (including 2 new Wave 3 multithreaded stress tests:
    `test_tsan_wave3_poly_attrs_and_sets` and `test_tsan_wave3_genexpr_and_unboxed_multi_ret`),
    `paal/tests/test_global_watch.py`: **27/27 passed, 0 TSan warnings** (verified via `TSAN_OPTIONS="log_path=..."`).
- **CPython stdlib differential soak:**
  - `python -m paal.tools.soak --full --direct-entries --jobs 20` (threshold=1, 3 rounds): **`111/111` modules,
    `0` differing** (`12` known, `9.1 min`).
  - `python -m paal.tools.soak --hookless --direct-entries --jobs 12` (threshold=2, 3 rounds): **`24/24` modules,
    `0` differing** (`1` known, `3.9 min`).
- **Heavy fuzzing & OOM testing:**
  - Dedicated Wave 3 differential fuzzer (M4/M5/M6/L1-Part B + hookless + refcounts): **6,566 cases, 0 JIT bugs**.
  - `paal.tests.fuzz run` (`hir`, `hir-hookless`, `hir-reclaim`, `hir-gc`, `--forcing-rate 0.3 --threads --cross-arch
    --jobs 20`): **178/178 cases passed, 0 findings** (`165` HIR ops, `526` frameless, `343` unboxed, `28,028` deopts).
  - `paal.tests.fuzz session` (`hir`, `hir-reclaim`, `--threads --forcing --jobs 8`, polluters): **8 sessions / 85
    steps, 0 findings** (`161` ops, `6,184` deopts).
  - `paal.tests.fuzz oom` (`--watchdog 25 --timeout 40 --jobs 12`): **46/46 probes across 5 scenarios, 0 failures**.

### 7.4 Wave 3 Idle-Host Benchmarks (vs `adbd7bc6` HEAD and Wave 2)

- **`x/selfcompile.py --pkg paal/qbe --arch both --jobs 16`:** `2,636/2,641` ok (`5` `LOAD_BUILD_CLASS` refused,
  **`0` errors**), `amd64 17,024.0 KB` (`-0.0%` vs Wave 2), `arm64 14,123.2 KB` (`+0.08%`), **`cpu 844.01 s`
  (`-1.0%` vs Wave 2 `852.81 s`)**, **`wall 84.72 s` (`-1.0%` vs Wave 2 `85.54 s`)**.
- **Self-accel QBE backend 5-case benchmark (Tier-2 optimizing HIR, `idle=True`):**
  **`889.0 ms`** (exact parity with Wave 2's `889.0 ms` — **`0.0%` self-accel regression**; `opt_shlex_init 19.5 ms`,
  `opt_HttpHeaders 119.5 ms`, `opt_HttpParser 40.9 ms`, `opt_shlex_token 208.0 ms`, `base_parse 501.2 ms`).
- **`x/hirbench.py real` (full 18-workload suite, `ceval` vs `hir direct`):**
  Core 5: `http_ping 5.46 ms (0.58x)`, `dataclasses 3.27 ms (0.46x)`, `jq 4.83 ms (0.41x)`,
  `btreemap 2.12 ms (0.27x, -2.3% vs W2)`, `goyaml 9.68 ms (0.32x, -2.0% vs W2)`; `15,030 KB` code, `2,666` compiles,
  `2` refused.
- **`x/pyperfbench.py` (`hir direct`, `values=5`, L3-pinned `-j 4`, 32 manifests / 42 sub-benches vs `wave2_pyperf.json`
  and `pyperf_head_full.json`):**

| Benchmark | `ceval` | `HEAD` (`adbd7bc6`) | `Wave 2` | `Wave 3` | `W3 / W2` | `W3 / HEAD` |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `meteor_contest` | `112.00 ms` | `108.68 ms` (`0.94x`) | `110.57 ms` (`0.98x`) | **`90.23 ms` (`0.81x`)** | **`-18.4%`** | **`-17.0%`** |
| `nqueens` | `88.15 ms` | `89.31 ms` (`0.98x`) | `86.35 ms` (`0.96x`) | **`71.32 ms` (`0.81x`)** | **`-17.4%`** | **`-20.1%`** |
| `sqlglot_v2_optimize` | `35.19 ms` | `46.05 ms` (`1.27x`) | `36.36 ms` (`1.04x`) | **`31.97 ms` (`0.91x`)** | **`-12.1%`** | **`-30.6%`** |
| `btree` | `1.863 s` | `1.350 s` (`0.72x`) | `830.61 ms` (`0.45x`) | **`749.47 ms` (`0.40x`)** | **`-9.8%`** | **`-44.5%`** |
| `regex_compile` | `137.39 ms` | `129.87 ms` (`0.92x`) | `98.70 ms` (`0.70x`) | **`92.71 ms` (`0.67x`)** | **`-6.1%`** | **`-28.6%`** |
| `deltablue` | `3.54 ms` | `1.42 ms` (`0.39x`) | `1.59 ms` (`0.45x`) | **`1.50 ms` (`0.42x`)** | **`-5.7%`** | `+5.6%` |
| `coverage` | `8.88 ms` | `17.77 ms` (`1.92x`) | `17.49 ms` (`2.00x`) | **`16.70 ms` (`1.88x`)** | **`-4.5%`** | **`-6.0%`** |
| `chameleon` | `16.52 ms` | `13.71 ms` (`0.81x`) | `13.77 ms` (`0.85x`) | **`13.31 ms` (`0.81x`)** | **`-3.3%`** | `-2.9%` |
| `sympy_str` *(`-j 4`)* | `234.41 ms` | `329.32 ms` (`1.38x`) | `259.16 ms` (`1.12x`) | **`251.14 ms` (`1.07x`)** | `-3.1%` | **`-23.7%`** |
| `fastapi_http` | `197.50 ms` | `311.92 ms` (`1.59x`) | `200.21 ms` (`0.99x`) | **`194.72 ms` (`0.99x`)** | `-2.7%` | **`-37.6%`** |
| `genshi_xml` | `59.79 ms` | `69.75 ms` (`1.17x`) | `79.17 ms` (`1.38x`) | **`77.06 ms` (`1.29x`)** | `-2.7%` | `+10.5%` |
| `richards` | `56.69 ms` | `10.54 ms` (`0.18x`) | `9.93 ms` (`0.18x`) | **`9.73 ms` (`0.17x`)** | `-2.0%` | **`-7.7%`** |
| `richards_super` | `63.55 ms` | `12.32 ms` (`0.19x`) | `11.55 ms` (`0.18x`) | **`11.32 ms` (`0.18x`)** | `-2.0%` | **`-8.1%`** |
| `scimark_fft` | `417.99 ms` | `15.19 ms` (`0.04x`) | `11.90 ms` (`0.03x`) | **`11.70 ms` (`0.03x`)** | `-1.7%` | **`-23.0%`** |
| `sympy_sum` *(`-j 4`)* | `129.62 ms` | `204.68 ms` (`1.54x`) | `179.17 ms` (`1.39x`) | **`176.13 ms` (`1.36x`)** | `-1.7%` | **`-13.9%`** |
| `deepcopy` | `284.59 us` | `273.89 us` (`0.94x`) | `253.36 us` (`0.88x`) | **`249.72 us` (`0.88x`)** | `-1.4%` | **`-8.8%`** |
| `scimark_sor` | `141.31 ms` | `7.11 ms` (`0.05x`) | `500.27 us` (`0.0035x`) | **`493.53 us` (`0.0035x`)** | `-1.3%` | **`-93.1%`** |
| `unpickle_pure_python` | `244.38 us` | `139.86 us` (`0.57x`) | `104.22 us` (`0.43x`) | **`102.97 us` (`0.42x`)** | `-1.2%` | **`-26.4%`** |
| `generators` | `33.80 ms` | `35.75 ms` (`0.98x`) | — | **`32.01 ms` (`0.95x`)** | — | **`-10.5%`** |
| `nbody` | `154.01 ms` | `27.08 ms` (`0.18x`) | — | **`26.18 ms` (`0.17x`)** | — | `-3.3%` |
| `spectral_norm` | `135.99 ms` | `7.57 ms` (`0.05x`) | — | **`7.51 ms` (`0.06x`)** | — | `-0.8%` |
| `mdp` | `1.373 s` | `1.110 s` (`0.82x`) | — | **`1.111 s` (`0.81x`)** | — | `+0.1%` |
| `dask` *(standalone `-j 1`)* | `731.53 ms` | `1.512 s` (`1.40x`) | `805.16 ms` (`0.86x`) | **`787.23 ms` (`1.08x`)** | `-2.2%` | **`-47.9%`** |
| **Geomean (35 W2 common, `-j 4`)** | `1.000x` | **`0.497x`** | **`0.426x`** | **`0.418x`** | **`-2.0%`** | **`-17.3%`** |
| **Geomean (42 HEAD common, `-j 4`)** | `1.000x` | **`0.475x`** | — | **`0.409x`** | — | **`-15.7%`** |

*(Note: In standalone `-j 1` runs where all cores are available for background compilation during settle, `sympy`
improves further to `sympy_integrate 14.13 ms (0.99x)`, `sympy_str 227.68 ms (1.00x)`, `sympy_sum 136.30 ms (1.08x)`,
and `sympy_expand 305.92 ms (0.75x)`.)*
