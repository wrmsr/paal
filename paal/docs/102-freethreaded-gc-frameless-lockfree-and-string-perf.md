# 102 - Aggressively Free-Threaded GC, Frameless Dispatch, Lock-Free Sequences/Dicts, and String Perf

## 1. Goal and Design Constraint

Following the CPython 3.15.2t upgrade (`docs/100`) and fresh 7-engine `pyperformance` baseline
(`paal/docs/bench_20261203_pyperformance.json`, baseline commit `70d570a`), this 8-hour performance chunk re-profiled
PAAL's `hir direct` JIT on PGO+LTO CPython 3.15.2t against PyPy and CPython `ceval` using hardware/SIGPROF native
instruction sampling, HIR/deopt inspection, and micro-benchmarking.

**Hard architectural constraint:** every new optimization must be **aggressively free-threaded only** — working
identically across 1 or 24 threads without introducing new single-threaded (`ST_HEAD_ADDR`) dual-mode crutches. All
standing invariants were preserved throughout: heap-neutral live CPython 3.15t layouts, `<= 30` `_rt` `H(...)` helpers
(unchanged at **29**), `amd64` + `arm64` / Linux + Darwin parity, synced `vault/reloc.py`, zero `paal/hir` imports in
`paal/rote`, and lazy `vault`/`viz`.

### Key Findings from Native Profiling (`PGO+LTO 3.15.2t`, `hir direct`)

1. **Free-threaded 3.15t mimalloc GC segment pinning (`float`, `deltablue`, `sqlglot_v2_parse`, `xdsl_constant_fold`):**
   Compile worker threads allocated massive temporary compiler graphs alongside long-lived JIT metadata (`SitePlans`,
   `CodeMap`, `Stubs`, `Layout`, pinned C strings, lazy imports) on the same mimalloc thread heap. Those tiny retained
   objects pinned thousands of sparse mimalloc segments forever, causing CPython 3.15t's stop-the-world GC sweep
   (`_mi_heap_area_visit_blocks`) to spend 15–30% of benchmark wall time scanning dead compiler pages.
2. **Generator yield-exit barrier & depth-1 `yield from` (`glue2:gen_pipeline`):**
   QBE lacked an 8-bit atomic release store (`O.stlrb`), forcing a full helper call on yield-exit; `paal_yf_step`
   allocated a 64-byte stack array even for depth-1 `yield from` pipelines; and `ForIter` branch targets were omitted
   from `frame_guards`.
3. **Polymorphic inherited-method splicing & frameless direct entries (`richards`, `deltablue`, `raytrace`):**
   `may_be_null` conservatively returned `True` for all `Phi` and `LoadStack` values, blocking polymorphic splicing of
   shared inherited methods (`TaskState.isTaskHoldingOrWaiting`) and frameless `CallKnown` (`self_known=True`);
   constant global `range` objects (`for i in BUFSIZE_RANGE:`) were not virtualized; `CALL_FOUND`/`CALL_VEC`/
   `paal_rt_call_ex` lacked direct `fast_frameless_entry` dispatch; and 2-arm polymorphic `NUMBER` binary ops exploded
   code size in `raytrace`.
4. **Non-quiet `Release` frame flushes, 2-digit `UnboxInt`, and free-threaded `list`/`dict` cliffs (`nbody`,
   `crypto_pyaes`, `tomli_loads`, `bench_thread_pool`):**
   - Non-quiet `Release` jumped straight to `slow` (flushing all pending unboxed float locals via `ll_local_float`)
     whenever `ob_ref_local == 1`, instead of recycling finalizer-free `PyFloatObject`s into CPython's per-thread
     freelist (`_Py_freelist_push`) without flushing.
   - 2-digit `PyLong` (`|x| < 2**59`) unboxing always called out-of-line `ll_unbox_int_wide`.
   - `list_item_fast_inline` gated on single-threaded `ST_HEAD_ADDR` instead of CPython 3.15t's lock-free
     `list_get_item_ref` + `_Py_TryIncrefFast`.
   - `dict_probe0_*_inline` and `dict_probe_dispatch` fell back to mutex-locked `ll_dict_probe_locked` on thread-owned
     dicts (`ob_tid == tid`, `GC_BITS_SHARED == 0`) whenever `ST_HEAD_ADDR == 0` (multithreaded execution or background
     compiles), even though CPython 3.15t's `ensure_shared_on_read` / `ensure_shared_on_resize` QSBR invariant guarantees
     lock-free reads whenever `ob_tid == tid || (ob_gc_bits & GC_BITS_SHARED) != 0`.
5. **String scanning, ASCII `frozenset` bitmasks, mixed-store loop unboxing, tuple-slice virtualization, and `Truth(float)`
   (`tomli_loads`, `raytrace`):**
   - Module-global 1-char ASCII `frozenset` constants and `Phi` joins of them missed 128-bit compile-time bitmasks;
     `StrEqual(Item str, Const 1-char ASCII)` emitted 4 blocks + 3 loads instead of a single singleton pointer compare;
     `Contains(set)` threw away `kind=set` and missed an inline `PySetObject.used == 0` empty-set fast path.
   - Loop-carried `Rep.INT` counters with a cold unknown store (e.g. `pos, esc = parse_basic_str_escape(...)`) were
     demoted to boxed `Rep.REF` across the entire hot character loop.
   - `for k in key[:-1]:` allocated a slice `tuple` and blocked frameless compilation of `Flags.is_`.
   - `float` was missing from `TRUTHS`, leaving `Leaf TO_BOOL` on `int | float` and `float | None` values.

---

## 2. Implemented Changes (`70d570a`..`a2bcd9a`)

Ten gated commits landed directly on `master`:

### Wave 1 (`bb4b292`): 3.15t Free-Threaded GC Segment-Pinning Elimination
- Added a persistent, fork-safe `paal-pool` clean-heap thread (`paal/pool.py`) for long-lived JIT metadata
  (`SitePlans`, `CodeMap`, `Stubs`, `Layout`, lazy imports, `WorkerTextStage`).
- Switched pinned C strings (`_PINNED_CSTRS`) to non-GC `bytes` and stub/shape keys to `str`; pre-allocated
  `struct.Struct` objects; read source directly without pinning compiler arenas.
- Added idle dirty compile worker self-recycling (`_WORKER_IDLE_RECYCLE`, tuned to `50` polls / ~500 ms in `a2bcd9a`)
  so `_PyMem_mi_thread_fini()` returns 100% of empty temporary compiler mimalloc pages to the OS after compile bursts.

### Wave 2 (`897aa8a`): `O.stlrb`, Depth-1 `yield from` & `sum(gen)`, `ForIter` `frame_guards`, Monitoring Abort
- Added `O.stlrb` (atomic 8-bit release store) across QBE IR, selection, and `amd64`/`arm64` emission for generator
  yield-exit.
- Split `paal_yf_step` into a zero-stack-array register fast path for depth-1 `yield from` + cold deep fallback; added
  `paal_gen_next_fast` and `paal_gen_sum_int` in `paal/llpy/calls.py`.
- Added `ForIter` `body_at` / `exhausted_at` to `frame_guards` and threaded `check_abort` for fast monitoring abort.

### Wave 3 (`1323cfd`): Polymorphic Splicing, Constant `range` Virt, Frameless Direct Dispatch, 2-Arm `NUMBER` Split
- `paal/hir/lifting/inlining.py`: collapse 1-unique-fn polymorphic `Phi(Const(f), ...)` to `Const(f)` and splice; added
  `Inliner.split_conjunction`.
- `paal/hir/lifting/tracking.py`, `ops.py`, `lifter.py`: cycle-safe `may_be_null` recursion through `Phi` and
  `LoadStack(non_null=True)` on `ForIter` yielded items, unblocking inherited-method splicing and frameless `CallKnown`.
- `paal/hir/lifting/lifter.py`, `passes/escape.py`: 2-arm conjunction split for `_polymorphic_number_binary`; lift
  `GuardGlobal + Const(range)` and virtualize constant `GetIter(range)` into `VirtualRangeIter` + `RangeIdx`.
- `paal/hir/lowering/entries.py`, `paal/_rt/calls.cc`: added 0..7 arg `fast_frameless_entry` dispatch to `CALL_FOUND`,
  `CALL_VEC`, and `paal_rt_call_ex`; non-mutating `PyMethod_Type` unwrap in `CALL_FOUND`; thread-local `PaalVirtPool`
  reuse and zero-copy `Py_NewRef(callargs)` pass-through in `paal_rt_call_ex`.
- Raised frameless eligibility caps (`FRAMELESS_MAX_BLOCKS = 128`, `FRAMELESS_MAX_MACHINE_BYTES = 49152` after tuning
  in `a2bcd9a`; `FRAMELESS_MAX_LOCALS = 48` in `81c586c`).

### Wave 4A (`6847692`): Inline Float-Freelist `Release`, 2-Digit `UnboxInt`, Free-Threaded Lock-Free `list_item`
- Added `@mir_inline try_close_float_freelist_inline` (free-threaded safe via `atomic_load_u64_acquire(ob_ref_shared) == 0`)
  and routed all three `Release` paths (`frameless`, `quiet`, and non-quiet `Release`) through `_emit_close_if_nofin`,
  eliminating pending-local flushes when overwriting dead `PyFloatObject`s.
- Inlined 2-digit `PyLong` (`|x| < 2**59`) unboxing inside `_unbox_int`.
- Replaced `list_item_fast_inline`'s single-threaded `ST_HEAD_ADDR` gate with CPython 3.15t's true free-threaded
  lock-free `list_get_item_ref` + `_Py_TryIncrefFast` (returning deferred `sr_borrow` for immortals and `sr_steal` for
  thread-local items across 1..24 threads); added unique-list check before `ST_HEAD_ADDR` in `list_store_local_inline`
  / `list_append_local_inline`.
- Fixed a worker-recycle race on `paal_st_head` in `paal/runtime.py`.

### Wave 4B (`fa1da47`): Global & `Phi` ASCII `frozenset` Bitmasks, Mixed-Store Loop Unboxing, Tuple-Slice `VirtualSeqIter`
- Lifted module-global 1-char ASCII `frozenset` constants as `GuardGlobal + Const(frozenset)`, matched `Phi` of 2..4
  constant `frozenset`s in `Contains`, and lowered them to inline 128-bit compile-time bitmasks.
- Preserved `Rep.INT` / `Rep.FLOAT` in `_loops` for arithmetic-driven loop counters (`BINARY_OP` / `UNARY_NEGATIVE`)
  that also have cold unknown `STORE_FAST` updates, keeping hot inner loops unboxed in registers.
- Virtualized constant-bound `tuple` slices (`BINARY_SLICE` and `BINARY_OP 26` with constant `slice(s, e, None)`)
  consumed by `VirtualSeqIter(tuple)` with cold-deopt materialization via `paal_make_tuple_slice_iter_steal`.

### Wave 5 (`c83f254`): `Item(str)` Singleton Eq, Empty-Set `Contains`, `Truth(float)`, Lock-Free Owned-Dict Reads
- Collapsed `StrEqual(Item str, Const 1-char ASCII singleton)` to a single pointer compare; skipped `length == 1` checks
  for `Item str` needles in `Contains(frozenset)`; shared identical `lo_mask`/`hi_mask` halves across `Phi` frozenset
  arms without `haystack == id(fs)` branches and folded single-bit masks (`0x7f`) to one `ceqw`/`cnew` compare.
- Preserved `kind=set`/`frozenset` and `key_type` in `Contains`, added a free-threaded inline `PySetObject.used == 0`
  fast path for scalar pure keys (`str`/`int`/`bytes`/`type`/`bool`/`NoneType`), and called `ll_set_probe_pure` directly.
- Added `float` to `TRUTHS` with `(fval_bits << 1) != 0` lowering (exact IEEE 754 `+0.0`/`-0.0`/`NaN`/`inf`/subnormal
  semantics, zero FP constants/relocs), plus `Rep.FLOAT` / `BoxFloat` / `Const(float)` folding.
- Fixed the free-threaded dict-read cliff in `paal/llpy/mappings.py`: enabled lock-free `dict_probe0_*_inline` and
  `dict_probe_dispatch` -> `ll_dict_probe_shared` whenever `mp.ob_tid == tid or (mp.ob_gc_bits & GC_BITS_SHARED) != 0`,
  matching CPython 3.15t's QSBR invariant with zero reliance on `ST_HEAD_ADDR`.

### Hardening & Tuning (`f730164`, `81c586c`, `784f4ec`, `a2bcd9a`)
- Wired worker-TLS-scoped `runtime.is_stopping` into `check_abort` so `paal.shutdown()` cleanly aborts in-flight
  background compiles without hanging `thread.join(timeout=30.0)`.
- Added `FRAMELESS_MAX_LOCALS = 48` and caught `QbeDieError` on the optional secondary frameless assemble in both
  `compiling.py` and `vault/reloc.py`.
- Fixed top-level relative imports in `paal/tools/pyperf_site/sitecustomize.py`.
- Tuned `FRAMELESS_MAX_MACHINE_BYTES = 49152` (48 KB), `FRAMELESS_MAX_BLOCKS = 128`, and `_WORKER_IDLE_RECYCLE = 50`
  after the full-suite run caught compile-budget regressions on large multi-function apps (`sqlalchemy_declarative`,
  `sqlglot_v2_optimize`, `2to3`, `dask`) when 55–128 KB functions were double-compiled through QBE.

---

## 3. Benchmarks (`PGO+LTO CPython 3.15.2t`, Quiet Machine)

### 3.1 `pyperformance` (Full Suite, `--jobs 4` L3-Pinned, Explicitly Ignoring `gc` & `startup`)

Compared head-to-head against baseline `paal/docs/bench_20261203_pyperformance.json` (`70d570a`) using identical
`x/pyperfbench.py --jobs 4` settings (`values=5, warmups=2, min_time=0.1s, hash_seed=0`):

| Metric (ex-`gc` / ex-`startup`) | Baseline (`70d570a`) | Final (`a2bcd9a`) | Delta |
| --- | ---: | ---: | ---: |
| `hir direct / ceval` geomean (115 matched) | `0.6807x` (`1.469x` faster) | **`0.6686x`** (**`1.496x` faster**) | **`-1.78%`** ceval-norm |
| `hir direct / ceval` geomean (all 114 ex-gc/startup ok) | — | **`0.659x`** (**`1.517x` faster**) | — |
| `hir direct / pypy` geomean (109 matched) | `1.464x` | **`1.458x`** | `-0.4%` |

*(Note: `dask` crashed under plain CPython 3.15.2t `ceval` with SIGSEGV inside `distributed` during the final run while
`hir direct` completed; `gc_traversal` and `sympy` remain unchanged from baseline.)*

#### Largest Improvements (ex-`gc`/`startup`, `hir direct`)

| Benchmark | Baseline (`70d570a`) | Final (`a2bcd9a`) | Delta | `hir direct / ceval` |
| --- | ---: | ---: | ---: | ---: |
| `sqlglot_v2_transpile` | `2.32 ms` | **`1.52 ms`** | **-34.7%** | `1.05x -> 0.68x` |
| `sqlglot_v2_parse` | `1.62 ms` | **`1.09 ms`** | **-32.3%** | `1.09x -> 0.76x` |
| `nbody` | `33.69 ms` | **`22.97 ms`** | **-31.8%** | `0.22x -> 0.15x` |
| `deltablue` | `2.25 ms` | **`1.58 ms`** | **-29.7%** | `0.66x -> 0.46x` |
| `regex_v8` | `50.05 ms` | **`36.84 ms`** | **-26.4%** | `2.40x -> 1.84x` |
| `html5lib` | `73.35 ms` | **`57.54 ms`** | **-21.5%** | `1.04x -> 0.80x` |
| `tomli_loads` | `1172.02 ms` | **`921.74 ms`** | **-21.4%** | `0.54x -> 0.44x` |
| `coverage` | `116.89 ms` | **`93.02 ms`** | **-20.4%** | `12.74x -> 10.15x` |
| `float` | `73.84 ms` | **`60.08 ms`** | **-18.6%** | `0.76x -> 0.62x` |
| `docutils` | `4424.99 ms` | **`3704.48 ms`** | **-16.3%** | `1.42x -> 1.14x` |
| `async_tree_memoization` | `664.66 ms` | **`566.82 ms`** | **-14.7%** | `1.11x -> 0.93x` |
| `subparsers` | `0.97 ms` | **`0.83 ms`** | **-14.0%** | `1.09x -> 0.86x` |
| `sqlglot_v2_normalize` | `10.79 ms` | **`9.40 ms`** | **-12.8%** | `0.93x -> 0.81x` |
| `many_optionals` | `11.71 ms` | **`10.21 ms`** | **-12.8%** | `1.10x -> 0.91x` |
| `async_tree_eager_io_tg` | `960.04 ms` | **`841.95 ms`** | **-12.3%** | `1.10x -> 0.87x` |
| `richards_super` | `12.38 ms` | **`10.89 ms`** | **-12.1%** | `0.19x -> 0.17x` |
| `richards` | `12.18 ms` | **`10.90 ms`** *(8.99 ms @ 128 KB cap)* | **-10.5%** | `0.22x -> 0.20x` |
| `xdsl_constant_fold` | `52.87 ms` | **`48.39 ms`** | **-8.5%** | `0.85x -> 0.80x` |
| `2to3` | `1219.59 ms` | **`1167.84 ms`** | **-4.2%** | `3.84x -> 3.46x` |
| `django_template` | `26.36 ms` | **`25.72 ms`** | **-2.4%** | `0.69x -> 0.67x` |
| `crypto_pyaes` | `20.10 ms` | **`19.81 ms`** | **-1.5%** | `0.20x -> 0.20x` |

#### Honest Tradeoffs & Remaining Regressions

- **Frameless size cap tradeoff (`48 KB` vs `128 KB`):** At `FRAMELESS_MAX_MACHINE_BYTES = 128 KB` (`784f4ec`),
  `richards` hit **`8.99 ms` (-26.2%)** and `raytrace` hit **`103.1 ms`**, because all 4 `*Task.fn` methods and
  `Sphere.intersectionTime` qualified for frameless entries, while large multi-function apps (`sqlalchemy_declarative`
  `333 ms`, `2to3` `1513 ms`, `sqlglot_v2_optimize` `67.7 ms`) suffered compile-budget pressure from double-compiling
  55–128 KB functions. Lowering the cap to `48 KB` / `128` blocks (`a2bcd9a`) cut `sqlalchemy_declarative` by 2.2x
  (`333 -> 152 ms`), returned `2to3` to net faster (`1168 ms`, -4.2%), and improved overall ex-gc/startup geomean from
  `0.675x` to **`0.659x`**, at the cost of `richards` (`8.99 -> 10.90 ms`) and `raytrace` (`103.1 -> 125.9 ms`).
  **Clear next step:** gate secondary frameless compilation for 48–128 KB functions on actual runtime call-count hotness
  instead of a static byte threshold so hot functions (`*Task.fn`, `Sphere.intersectionTime`) get frameless entries
  without double-compiling cold large functions in `sqlalchemy`/`sqlglot`/`dask`.
- **Aggressively free-threaded `list_item_fast_inline`:** Removing the single-threaded `ST_HEAD_ADDR` gate in favor of
  CPython 3.15t's lock-free acquire-load + capacity check adds ~7% on single-threaded `fannkuch` (`78.5 -> 84.2 ms`,
  still `0.17x` / `5.8x` faster than ceval) in exchange for identical lock-free speed under true 1..24-thread execution.
- **`still_compiling` apps (`sqlalchemy_declarative`, `sqlglot_v2_optimize`, `genshi_text`, `asyncio_tcp_ssl`,
  `asyncio_websockets`):** Benchmarks that hit the 60s settle timeout still show variance depending on which functions
  finish tier-2 compilation before measurement starts.

### 3.2 `x/hirbench.py` (`PGO+LTO CPython 3.15.2t`, Quiet Machine)

- **`glue` (`hir direct / ceval`):** `attr_sum 0.28x`, `method_sum 0.21x`, `filter_map 0.22x`, `slots_dot 0.18x`,
  `bimorphic 0.10x`, `dict_get 0.28x`, `call_chain 0.02x`.
- **`glue2` (`hir direct / ceval`):** `make_objects 0.44x`, `kw_calls 0.02x`, `fstrings 0.24x`, `dict_items 0.85x`,
  `type_checks 0.11x`, `abc_checks 0.04x`, **`gen_pipeline 0.73x`** (down from `1.07x`), `await_chain 0.98x`,
  `try_except 0.24x`, `str_methods 0.73x`, `attr_update 0.35x`.

---

## 4. Verification Matrix

- **Static / lint / type:** `make fix && make check` (`flake8`, `ruff`, `mypy` across 652 files) — **0 errors**.
- **Standing invariants:** `paal/_rt/helpers.cc` `H(...)` count = **29** (`<= 30`), Darwin
  `-U__linux__ -std=c++20 -Wall -Wextra -Werror` clean on all `paal/_rt/*.cc`, `paal/rote` zero `paal/hir` imports,
  `ref/cpython` and `ref/pyperformance` clean.
- **Full pytest suite (`pytest -n 16 paal`):** **3,969 passed** (caught and fixed 2 edge cases in `test_runtime.py` and
  `test_pending.py`, re-verified 25/25 passing).
- **Strict refcount check (`pytest --hir-refs 8 -n 16` on touched HIR + llpy suites):** **123 passed, 0 failed**.
- **Hookless suite (`pytest --hookless -n 16 paal/tests`):** **477 passed, 22 skipped, 0 failed**.
- **Differential stdlib soak (`python -m paal.tools.soak --direct-entries`):** **24 modules, 0 differing** (2 known) in
  2.0 min.
- **Real ARM64 execution (`x/a64/build_rt.sh` + `x/a64/run.sh` under `qemu-aarch64`):** ARM64 `_rt` built cleanly;
  **36/36 passed** across all Wave 1–5 regression tests, `test_generators.py` (`O.stlrb`), and `test_arm64_selection.py`.
