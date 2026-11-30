# 98 - Pure-Python `paal/ll` builtins, zero-deopt PIC/deopt reductions, `paal/hir/vault`, and `paal/viz`

2026-11-30, following docs/97 (`e283b8f`) and `x/codecache` (`895ed36`): a 12-hour work chunk (`9924415..b56ec18`, 10
code commits, 85 files, `+7,880/-941` lines) spanning three goals:

1. **Ongoing runtime & compiler performance (Waves 1–5):** pure-Python `paal/ll/builtins.py` replacing C-to-Python
   callback loops (`all`, `any`, `sum`, `list`, `tuple`, `set`, `min`, `max`, `map`/`filter` iteration, `list.sort`,
   `sorted`) plus inline `abs`/`min`/`max`/`ord`/`chr`; frameless closures, `STORE_DEREF`, and error exits; guard &
   escape follow-ups (unconditional fresh `GuardUnshadowed`/`GuardNoDict` elision, multi-block acyclic borrowed-REF
   `VirtualRecord`); zero-deopt `Optional[T]` `TO_BOOL`, sound `FOR_ITER_{LIST,TUPLE}` hints, pure `_asyncio`
   `LoadGetSet`, cold-miss zero-probe instant PIC upgrades (`miss_store`), managed-dict class-default `LoadField`, and
   event-driven `held_back` retier.
2. **Persistent disk code cache (`x/codecache` → `paal/hir/vault/`):** promoted and modernized into `paal/hir/vault/`
   (off by default, zero eager imports from `paal`, verified under `pytest`), adding `FramelessPart` persistence and
   per-stub disk caching for all **253** `paal/ll` MIR stubs.
3. **Initial JIT introspection & visualization toolbox (`paal/viz/`):** zero-dependency (`depless`) static HTML
   inspector (`paal/viz/html.py`), multi-stage pipeline capture (`paal/viz/capture.py`), and JSON-serializable
   black-box event recorder (`paal/viz/trace.py`) wired into `paal/runtime.py` with zero overhead when unused.

**Headline results:**
- **Full `pyperformance` `hir direct` hit a new all-time geomean record and cut total deopts by 25.0%:**
  - All ok in-process (`118` benches): `0.816x` (docs/96) → `0.787x` (docs/97) → **`0.780x`** (**`0.989x` / -1.1% vs
    docs/97**, **`0.935x` / -6.5% vs docs/96**).
  - Excl. `gc_traversal`/`create_gc_cycles` (`116`): `0.779x` → `0.748x` → **`0.744x`**.
  - Excl. all 3 GC-heap-size benches (`115`): `0.772x` → `0.742x` → **`0.738x`** (**1.355x faster than PGO+LTO CPython
    3.14.10t**).
  - All 122 benchmarks (incl. 4 subprocess startup commands): **`0.821x`** (`0.986x` vs docs/97, `0.938x` vs docs/96).
  - `sympy` (standalone `--timeout 600`, 4/4 sub-benchmarks passing): **`0.928x`** geomean (`sympy_expand` `0.82x`,
    `sympy_integrate` `0.91x`, `sympy_str` `0.95x`, `sympy_sum` `1.05x`).
  - **Suite-wide deopts cut -25.0% (`5,838,701 → 4,377,524`, -1.46M deopts)**, generated code size cut **-3.6%
    (`140.4 MB → 135.3 MB`, -14.5 MB since docs/96)**, total compiles cut **`30,693 → 29,962`** (opt `12,823 → 12,346`),
    and `still_compiling` dropped **`9` (docs/96) → `8` (docs/97) → `6` (docs/98)**.
  - Notable wins vs docs/97 (`hir direct`, `B/A` and `hir direct/ceval`):
    **`nqueens` `-19%` (`1.07x → 0.88x`, 158,851 → 0 deopts)**,
    **`richards_super` `-19%` (`0.27x → 0.22x`, 4.6x faster)**,
    **`xdsl_constant_fold` `-17%` (`0.95x → 0.77x`)**,
    **`richards` `-16%` (`0.25x → 0.22x`, 4.6x faster)**,
    **`scimark_sparse_mat_mult` `-16%` (`0.44x → 0.37x`)**,
    **`sqlalchemy_imperative` `-16%` (`0.94x → 0.81x`)**,
    **`sphinx` `-13%` (`1.21x → 1.05x`, deopts `-35%`)**,
    **`regex_compile` `-12%` (`0.69x → 0.61x`)**,
    **`sqlglot_v2_parse` `-12%` (`0.79x → 0.69x`, deopts `-95%`)**,
    **`float` `-10%` (`0.60x → 0.54x`)**,
    **`xml_etree_iterparse` `-10%` (`1.00x → 0.91x`)**,
    **`stdlib_startup` `-20%` (`3.31x → 2.68x`)**,
    **`python_startup` `-11%` (`26.40x → 23.31x`)**,
    **`create_gc_cycles` `-23%`**, **`gc_traversal` `-21%`**,
    **`async_tree_none` (`207,701 → 0` deopts)**,
    **`docutils` (`385,604 → 119,143` deopts, `-69.1%`)**.
- **Self-acceleration (`selfaccel`) hit new records on `amd64` QBE and Full HIR→ASM:**
  - `amd64` QBE+ASM (43 jitcases): **`6.637 s (0.642x, 1.56x faster)`**, `0` failed, `0` mismatches.
  - `arm64` QBE+ASM (43 jitcases): **`8.080 s (0.727x)`** (`7.566 s / 0.688x` with `--passes`), `0` failed, `0` mismatches.
  - Full HIR→MIR→QBE→ASM (`amd64`, 30 funcs): `21.727 s (0.755x)` (docs/97) → **`20.293 s (0.701x, 1.43x faster)`** (**-6.6%**).
- **`paal/hir/vault/` cold-start disk cache works end-to-end on modern PAAL (`253` `paal/ll` stubs + frameless entries):**
  - All **253** `paal/ll` MIR stubs reload from disk in **`26.13 ms` with `0` QBE compiles** vs **`6,132.83 ms` (`260` QBE compiles)** cold (**235x faster**).
  - `live-qbe` (28 jitcases, 17,664 IL lines): bit-identical across all 5 processes (`cpython`, `stock-hir`, `train`,
    `cold-reload`, `cold-reload-pre`); `cached-preload` cuts pass-1 time from `0.95s` (`stock-hir`) / `0.73s` (`cpython`)
    to **`0.59s`** (`preload=254.9ms`, total cold `0.85s` vs `0.95s` stock-hir) and cuts live compiles **-73% (`987 → 263`)**.
- **All standing invariants preserved:** `paal/_rt/` flat at **4 `.cc` files**, `paal/_rt/helpers.cc` at **2,132 lines /
  29 `H(...)`**, `paal/rote` strictly independent of `paal/hir` (`0` imports), `paal/hir/vault` and `paal/viz` off by
  default (`vault loaded: False`, `viz loaded: False` after `import paal; paal.install()`), `make check` (`flake8`,
  `ruff`, `mypy`) **0 issues across 641 source files**, Darwin `-U__linux__ -Wall -Wextra -Werror` 4/4 clean, and live
  runtime self-acceleration remains disabled.

**Environment & interpreter:** AMD Ryzen Threadripper 3960X (48 vcores). Host interpreter: **CPython 3.14.10t**
(`--enable-shared --disable-gil --enable-optimizations --with-lto`, GCC 13.3.0 **PGO+LTO**).

---

## 1. Performance work (Waves 1–5)

### Wave 1 (`9924415`): Frameless error exits, fresh guard elision, borrowed-REF `VirtualRecord`, and compile latency

- **Frameless `Raise` and error exits (`paal/hir/lowering/{frameless,calls,mirlowering}.py`):** fixed frameless lowering
  so raising paths materialize the Python frame cleanly on the cold path rather than disqualifying functions containing
  `Raise` from `fast_frameless_entry`.
- **Unconditional fresh `GuardUnshadowed` / `GuardNoDict` elision (`paal/hir/passes/guards.py`):** when an instance is
  freshly constructed (`AllocInstance` / `VirtualRecord`) in the same function with no escaping store into its
  `__dict__`, `GuardUnshadowed` and `GuardNoDict` are statically redundant and unconditionally deleted.
- **Multi-block acyclic borrowed-REF `VirtualRecord` (`paal/hir/passes/escape.py`):** relaxed the single-block
  requirement for `has_borrowed_ref_fields` to arbitrary acyclic CFGs (preserving soundness across diamonds and early
  exits while still refusing loops that might overwrite borrowed references across back-edges).
- **1-compile bitop `big_int_sites` (`paal/hir/runtime/engine.py`):** when any bitop/shift site overflows 59-bit compact
  int, promote sibling bitop sites in the function together in a single compile rather than cascading one site per storm
  round.
- **Lazy `qbe`/`asm` imports & parallel `StubRegistry` (`paal/ll/compiler.py`):** deferred backend imports out of
  `paal.install()` (cutting `stdlib_startup` `-20%` and `python_startup` `-11%`) and parallelized stub builds safely
  under `StubRegistry._lock` / `_in_flight`.

### Wave 2 (`fe04f31`): Pure-Python `paal/ll/builtins.py` & inline scalar builtins

Following the roadmap in docs/97 (eliminating C-to-Python callback overhead in builtin higher-order loops), added
**`paal/ll/builtins.py`** (`1,542` lines; `paal/ll` now hosts **253** registered native stubs across `11,769` lines):

- **Pure-Python `paal/ll` builtin replacements (silently swapped in by HIR when `CALL` resolves to the exact builtin):**
  - `_ll_call1_fast`: invokes a 1-arg Python function through `fast_frameless_entry` when available (zero CPython frame
    push, zero `PyObject_Vectorcall` callback overhead) with exact fallback to `paal_rt_call_py` / `PyObject_CallOneArg`.
  - `_ll_iter_next_leaf` & `_ll_iter_next_fast`: fast inline stepping for `list_iterator`, `tuple_iterator`,
    `range_iterator`, compiled generators (`fast_gen_entry`), and 1-iterable `map` / `filter` without C-to-Python
    callbacks.
  - `paal_for_iter_map_filter`: powers compiled `for x in map(fn, it):` and `for x in filter(fn, it):` loops directly.
  - `paal_builtin_all`, `paal_builtin_any`, `paal_builtin_sum`, `paal_builtin_list`, `paal_builtin_tuple`,
    `paal_builtin_set`, `paal_builtin_min`, `paal_builtin_max` (including `key=` variants via `_ll_call1_fast`).
- **Inline HIR ops for hot scalar builtins:** `IntAbs`, `FloatAbs`, `Ord`, `Chr`, and 2-arg scalar `IntBinary`/`FloatBinary`
  `min`/`max`.
- **Typed `CALL` profiling & `nqueens` zero-deopt fix:** `nqueens` dropped from `158,851` deopts (`1.07x`) to **`0`
  deopts (`0.88x`, -19% vs docs/97)**.

### Wave 3 (`2d88f6c`): Frameless closures + `STORE_DEREF`, `paal/ll` `list.sort`/`sorted`, `BIG_INT=5`, and compact tier-1

- **Frameless closures & `STORE_DEREF`:** unlocked `fast_frameless_entry` for closure functions reading/writing cell
  variables, eliminating frame allocation for nested callbacks (including `key=lambda ...` inside `list.sort` / `min` /
  `max` / `map` / `filter`).
- **Pure-Python `paal/ll` `list.sort` & `sorted` (`paal/ll/builtins.py`):** evaluates `key=` via `_ll_call1_fast`,
  compares compact `int`/`bool`/`float`/2-tuple/3-tuple keys inline, uses stack-allocated scratch (`n <= 32`) + merge
  runs (`n > 32`), preserves exact stability, delegates large key-less heterogeneous/string sorts to CPython's Timsort,
  and restores the original list cleanly on key exception or mutation during sort.
- **`BIG_INT=5` profiling & `_splicers` wakeup:** records wide-int overflow directly in `ProfileStore` (persisted by
  `paal/hir/vault`) and wakes splicing callers when a callee discovers `big_int_sites`.
- **Zero-block `hir_first` probes & `fast=True` cold stubs:** streamlined first-tier lowering and compiled cold `paal/ll`
  delegates with `fast=True`.

### Wave 4 (`716786b`): Pure `_asyncio` getsets, sound fast `Release`, and deopt baseline stamp

- **Pure `_asyncio.Future`/`_asyncio.Task` `LoadGetSet` (`paal/hir/lifting/plans.py`):** lazily matches infallible
  `_asyncio` C `getset_descriptor`s via `sys.modules` (never eagerly importing `_asyncio`), eliminating the
  unconditional splice leave inside `BaseEventLoop.create_task → task._source_traceback`. **`async_tree_none` dropped
  from `207,701` deopts to `0` deopts** (and `async_tree_eager` from `24 → 0` deopts).
- **Sound compact `Release` (`paal/hir/lowering/mirlowering.py`):** guarded the tier-1 `frame_obj` check behind
  `ll_close_sr_if_nofin` so immortal or `refcount > 1` drops never false-deopt after earlier frame materialization
  (e.g. `StopAsyncIteration` in recursive async generators).
- **Post-`attach_code` deopt baseline re-stamp (`paal/hir/runtime/engine.py`):** re-stamps `deopts_at_compile`,
  `deopt_sites_at_compile`, and `native_calls_at_compile` *after* `_rt.attach_code` so in-flight deopts from retired
  code do not spuriously increment `storms`.

### Wave 5 (`2d488b0`): Zero-deopt `Optional[T]` `TO_BOOL`, sound `GET_ITER` hints, cold-miss instant PIC upgrades, managed class-default `LoadField`, and event-driven `held_back` retier

- **Sound `GET_ITER` hints & zero-deopt `Optional[T]` `TO_BOOL` (`paal/hir/lifting/builtins.py`,
  `paal/hir/profiling/hints.py`):** stopped emitting deopting `GuardType list/tuple` on `GET_ITER` from CPython's
  `FOR_ITER_{LIST,TUPLE}` `InterpreterHints` (retaining the non-deopting `ForIter.kind` hint), removed the fragile
  `'TO_BOOL_NONE'` hint, and specialized `(type(None), cls)` directly in `TO_BOOL`. Cut `docutils` deopts by **-69.1%
  (`385,604 → 119,143`)**.
- **Separate per-compile `miss_store` & instant zero-probe PIC upgrades (`paal/hir/profiling/store.py`,
  `paal/hir/lowering/mirlowering.py`, `paal/hir/runtime/{compiling,engine}.py`):** cold `.cold` guard-miss trampolines
  record missed receiver/operand types into a separate per-compile `miss_store` (zero instructions on the hot path, zero
  mutation of `md['profile']` on one-off cold misses). When a site actually storms, `miss_store` is merged into `store`
  for instant zero-probe PIC expansion (`MAX_INSTANT_REPROFILES = 6`).
- **Managed-dict class-default `LoadField` & direct promotion (`paal/hir/ir/ops.py`, `paal/hir/lifting/attributes.py`,
  `paal/hir/lowering/mirlowering.py`, `paal/hir/passes/{loads,refcounts,escape}.py`, `paal/hir/vault/reloc.py`):**
  extended `LoadField(keys_version=..., cls=..., managed_dict=True)` so class-default reads whose `valid == 0` instances
  shadow the attribute in `obj.__dict__` stay native instead of despecializing (`xdsl_constant_fold` **`-17%`, `0.95x →
  0.77x`**, opt compiles `389 → 336`).
- **Event-driven `held_back` retier (`paal/hir/runtime/engine.py`, `paal/hir/vault/engine.py`):** suppressed redundant
  `RETIER_AFTER` timer recompiles when a function was held back waiting for known callees (waking immediately on callee
  readiness instead), cutting `genshi` warmup from `64.4s → 56.8s` and `sqlglot_v2` from `36.7s → 23.3s`.

### Three real bugs caught & fixed by full `--hir-refs 8` and test-suite verification (`65a9f0b`, `6317375`, `b56ec18`)

1. **Free-threaded `list_iterator` exhaustion (`65a9f0b`, `paal/ll/builtins.py`):** CPython 3.14t `FOR_ITER_LIST` marks a
   `list_iterator` exhausted by setting `it_index = -1` without clearing `it_seq`. `_ll_iter_next_leaf` used a signed
   `idx < l_seq.ob_size` check, so re-stepping an exhausted `list_iterator` wrapped in `map`/`filter` read `ob_item[-1]`
   and crashed. Fixed both list and tuple iterators to unsigned `u64(idx) < u64(ob_size)` and added
   `test_exhausted_list_iter_wrapped_in_map_and_filter`. Also froze `check()`'s background runtime before `_hold_refs`
   so `--hir-refs 8`'s extra 9x calls test the specialized compile rather than storming it behind the test's back.
2. **Free-threaded `_PyListArray` mutation recovery (`6317375`, `paal/ll/builtins.py`):** in free-threaded CPython 3.14t,
   `PyListObject.ob_item` points `+8` bytes inside a `_PyListArray` header freed via QSBR. `paal_builtin_list_sort`'s
   mutation-during-sort recovery called `PyMem_Free(mut_items)` on that interior pointer, corrupting `mimalloc` and
   crashing the next test in the same `xdist` worker. Replaced with public `cpy.PyList_Clear(lst)` and added a 64x
   mutation-during-sort stress loop in `test_wave3_list_sort_and_sorted`.
3. **Deep generator frame stack reuse under `fast=True` (`b56ec18`, `paal/qbe/driver.py`):** skipping `stack.reuse_slots`
   unconditionally under `fast=True` grew `_iterencode_dict`'s tier-1 stack frame back to ~2.8 KB/level, overflowing the
   8 MB C stack at 5,000 nested levels in `test_generator_chain_resume.py`. Kept `stack.reuse_slots` enabled whenever
   spill storage exceeds 128 bytes (`fn.slot - first_spill_slot > 32`).

---

## 2. Persistent disk code cache: `paal/hir/vault/` (`89530da`)

Promoted `x/codecache` into `paal/hir/vault/` (13 modules, `7,286` lines; `x/codecache/__init__.py` re-exports it for
benchmark compatibility). **Off by default**: `import paal; paal.install()` does not import `paal.hir.vault`.

- **Architecture:**
  - `epoch.py` / `keys.py`: deterministic, salted ABI/compiler-version epoch and bytecode/layout-sensitive cache keys.
  - `reloc.py` / `refs.py` / `artifact.py`: relocatable HIR→MIR→QBE compilation capturing all process-local addresses
    (runtime helpers, CPython C-API symbols, interned/type/global/method refs, `FieldPlanCheck`s, class-default
    `managed_dict` reads, `CasB`, `VirtualRecord`, `STORE_DEREF`, `BIG_INT=5`, `AllocInstance`, `FloatSqrt`, and all
    Wave 2–4 `paal/ll` builtins) plus **`FramelessPart`** bundled in the same `CodeMemory` and attached via
    `_rt.set_frameless_entry`.
  - `stubs_cache.py`: caches the entry stubs AND all **253** `paal/ll` MIR stubs per-stub on disk
    (`CachingSymbolTable` + `ensure_cached_ll_stub`, synchronized on `StubRegistry._lock`/`_in_flight`, with
    `PYTHONHASHSEED`-safe `*_HASH` relocations).
  - `loader.py` / `validation.py` / `profiles.py` / `store.py` / `worker.py` / `engine.py`: fail-closed validation,
    atomic disk storage with GC/epoch pruning, persisted symbolic `ProfileStore` for fast layout-shift recompiles,
    optional parallel preload + pure-C dataclass `_ht_cached_keys` pre-seeding, and `CachingHirEngine` (`register_engine`).
- **Measured cold-start numbers (quiet machine, `amd64`):**
  - **253 `paal/ll` stubs:** cold compile **`6,132.83 ms` (`260` QBE compiles)** → disk reload **`26.13 ms` (`0` QBE
    compiles, 235x faster)**.
  - **`live-qbe` (28 jitcases, 17,664 IL lines, 4 workers, `threshold=10`):** 28/28 bit-identical across all 5 processes:

| Mode | install | preload | pass1 | cold_tot | steady | vs cpython | compiles | deopts |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `cpython` | 0.0 ms | 0.0 ms | 0.73 s | 0.73 s | 0.72 s | 1.00x | 0 | 0 |
| `stock-hir` | 2.3 ms | 0.0 ms | 0.95 s | 0.95 s | 0.45 s | 1.59x | 987 | 12,743 |
| `cached-train` | 2.4 ms | 0.0 ms | 1.00 s | 1.00 s | 0.40 s | 1.81x | 1,014 | 20,262 |
| `cached-lazy` | 2.3 ms | 0.0 ms | 0.92 s | 0.93 s | 0.47 s | 1.52x | 587 | 12,583 |
| `cached-preload` | 2.2 ms | 254.9 ms | **0.59 s** | **0.85 s** | 0.49 s | 1.47x | **263** | 27,535 |

---

## 3. Initial JIT introspection & visualization toolbox: `paal/viz/` (`1ea4d6c`)

Built `paal/viz/` (`1,918` lines across 5 modules + tests; **off by default**, zero eager imports from `paal`):

- **`paal/viz/trace.py` (`JitEvent`, `JitTrace`, `TraceRecorder`):** structured, JSON-serializable black-box recorder
  capturing compile-start, compile-end, compile-fail, retier, storm, and deopt-snapshot events with timestamps, tier,
  bytecode/HIR/MIR/code sizes, and guard/profile summaries (`to_json()` / `from_json()` for future bug-report replay).
  Wired into `paal/runtime.py` via an optional listener list with zero hot-path overhead when empty.
- **`paal/viz/capture.py` (`FunctionView`, `capture_function`, `capture_session`):** captures a function's full
  compilation pipeline across stages (Python source + bytecode disassembly, HIR SSA before/after passes, MIR SSA, QBE IL,
  and disassembled `amd64`/`arm64` native machine code, including frameless entries) offline or from a live JIT session.
- **`paal/viz/html.py` & `paal/viz/__main__.py`:** generates a **100% self-contained, zero-dependency (`depless`) static
  HTML** report (0 external URLs/CDNs) with syntax colorization, collapsible IR/CFG/guard trees, side-by-side QBE IL /
  ASM / HIR views, searchable function list, and an interactive compile/retier timeline. Also usable via CLI
  (`python -m paal.viz ...`).
- **Pre-install stub-cache bug fixed along the way (`paal/hir/lowering/entries.py`):** calling `entries.stubs()` before
  `paal.install()` previously baked `code_extra_index == -1` into `_STUBS[0]` and used signed `csgtl` (treating
  `ce_size=1 > -1` as true and dereferencing `1` as `PaalCodeState*`). Switched all 3 checks to unsigned `cugtl` and
  refused to cache `_STUBS` when `code_extra_index >= (1 << 63)`.

---

## 4. Quiet-machine benchmark results

### 4a. `selfaccel` (43 QBE+ASM jitcases; 30 full HIR→ASM functions)

| Workload | `ceval` | `hir` (docs/97) | `hir` (docs/98) | Ratio vs `ceval` | Delta vs docs/97 | Mismatches |
|---|---:|---:|---:|---:|---:|---:|
| QBE+ASM `amd64` | 10.340 s | 6.809 s (0.648x) | **6.637 s** | **0.642x** (1.56x) | -2.5% | 0 |
| QBE+ASM `amd64` `--passes` | 9.964 s | — | **6.869 s** | **0.689x** (1.45x) | — | 0 |
| QBE+ASM `arm64` | 11.118 s | 7.656 s (0.691x) | **8.080 s** | **0.727x** (1.38x) | +5.5% | 0 |
| QBE+ASM `arm64` `--passes` | 10.994 s | 7.452 s (0.668x) | **7.566 s** | **0.688x** (1.45x) | +1.5% | 0 |
| Full HIR→ASM `amd64` (30 funcs) | 28.936 s | 21.727 s (0.755x) | **20.293 s** | **0.701x** (1.43x) | **-6.6%** | *(raw addrs)* |

### 4b. `x/hirbench.py` (`real`, `glue`, `glue2`)

| Suite / Workload | `ceval` | `hir` | `hir direct` | `hir no hook` | `hir direct/ceval` |
|---|---:|---:|---:|---:|---:|
| `real:http_ping` | 9.31 ms | 5.26 ms | **5.22 ms** | 5.63 ms | **0.56x** |
| `real:marshal` | 4.66 ms | 1.87 ms | **1.68 ms** | 1.70 ms | **0.36x** |
| `real:json_stream` | 6.24 ms | 3.05 ms | **2.90 ms** | 3.33 ms | **0.47x** |
| `real:sql_render` | 5.04 ms | 2.05 ms | **1.90 ms** | 2.10 ms | **0.38x** |
| `glue:attr_sum` | 6,830 ns | 1,335 ns | **1,321 ns** | 1,362 ns | **0.19x** |
| `glue:method_sum` | 11,090 ns | 1,653 ns | **1,616 ns** | 1,866 ns | **0.15x** |
| `glue:filter_map` | 9,225 ns | 2,200 ns | **2,275 ns** | 2,425 ns | **0.25x** |
| `glue:slots_dot` | 16,758 ns | 2,657 ns | **2,646 ns** | 2,843 ns | **0.16x** |
| `glue:bimorphic` | 12,445 ns | 1,644 ns | **1,631 ns** | 1,797 ns | **0.13x** |
| `glue:dict_get` | 8,678 ns | 2,560 ns | **2,649 ns** | 2,591 ns | **0.31x** |
| `glue:call_chain` | 19,278 ns | 868 ns | **1,009 ns** | 1,758 ns | **0.05x** |
| `glue2:make_objects` | 26,243 ns | 12,244 ns | **12,053 ns** | 12,360 ns | **0.46x** |
| `glue2:kw_calls` | 13,403 ns | 805 ns | **753 ns** | 836 ns | **0.06x** |
| `glue2:fstrings` | 33,461 ns | 29,033 ns | **29,813 ns** | 29,228 ns | **0.89x** |
| `glue2:dict_items` | 5,101 ns | 2,487 ns | **2,624 ns** | 3,002 ns | **0.51x** |
| `glue2:type_checks` | 13,591 ns | 1,713 ns | **1,785 ns** | 1,767 ns | **0.13x** |
| `glue2:abc_checks` | 144,677 ns | 8,232 ns | **9,085 ns** | 25,853 ns | **0.06x** |
| `glue2:gen_pipeline` | 31,561 ns | 20,852 ns | **19,819 ns** | 22,159 ns | **0.63x** |
| `glue2:await_chain` | 139,540 ns | 140,418 ns | **135,490 ns** | 139,049 ns | **0.97x** |
| `glue2:try_except` | 25,166 ns | 23,521 ns | **23,829 ns** | 23,938 ns | **0.95x** |
| `glue2:str_methods` | 22,798 ns | 12,887 ns | **13,093 ns** | 12,699 ns | **0.57x** |
| `glue2:attr_update` | 6,811 ns | 2,500 ns | **2,519 ns** | 2,463 ns | **0.37x** |

### 4c. Full `pyperformance` (99/99 manifest, `--values 5 --warmups 2 --min-time 0.1`, `hir direct` vs `ceval`)

| Aggregate metric | docs/96 | docs/97 | docs/98 | `98/97` | `98/96` |
|---|---:|---:|---:|---:|---:|
| Geomean — in-process (`118` benches) | 0.816x | 0.787x | **0.780x** | **0.989x** | **0.935x** |
| Geomean — excl. `gc_traversal`/`create_gc_cycles` (`116`) | 0.779x | 0.748x | **0.744x** | — | — |
| Geomean — excl. all 3 GC-heap benches (`115`) | 0.772x | 0.742x | **0.738x** | — | — |
| Geomean — all (`122` incl. 4 cmd benches) | — | — | **0.821x** | **0.986x** | **0.938x** |
| Total compiles (opt compiles) | 30,214 (12,444) | 30,693 (12,823) | **29,962 (12,346)** | -2.4% (-3.7%) | -0.8% |
| Total generated code | 149,808 KB | 140,388 KB | **135,324 KB** | **-3.6%** | **-9.7%** |
| Total deopts | 5,183,931 | 5,838,701 | **4,377,524** | **-25.0%** | **-15.6%** |
| `still_compiling` benchmarks | 9 | 8 | **6** | -2 | -3 |

**By tag (`hir direct/ceval`):** `math` **0.534x** (3), `other` **0.675x** (55), `serialize` **0.798x** (25), `regex`
**0.912x** (4), `template` **0.960x** (4), `asyncio` **1.020x** (21), `apps` **1.149x** (7), `startup` **4.041x** (3).

**Biggest movers vs docs/97 (`hir direct`):**
- **Wins:** `create_gc_cycles` (`0.77x`), `gc_traversal` (`0.79x`), `stdlib_startup` (`0.80x`, `3.31x → 2.68x`),
  `nqueens` (`0.81x`, `1.07x → 0.88x`), `richards_super` (`0.81x`, `0.27x → 0.22x`), `xdsl_constant_fold` (`0.83x`,
  `0.95x → 0.77x`), `richards` (`0.84x`, `0.25x → 0.22x`), `scimark_sparse_mat_mult` (`0.84x`, `0.44x → 0.37x`),
  `sqlalchemy_imperative` (`0.84x`, `0.94x → 0.81x`), `sphinx` (`0.87x`, `1.21x → 1.05x`), `regex_compile` (`0.88x`,
  `0.69x → 0.61x`), `sqlglot_v2_parse` (`0.88x`, `0.79x → 0.69x`), `python_startup` (`0.89x`, `26.40x → 23.31x`),
  `float` (`0.90x`, `0.60x → 0.54x`), `xml_etree_iterparse` (`0.90x`, `1.00x → 0.91x`), `hexiom` (`0.92x`, `0.50x →
  0.46x`), `dask` (`0.92x`, `1.96x → 1.84x`), `async_tree_eager_io` (`0.93x`, `1.03x → 0.95x`).
- **Notable regressions / caveats:** `fastapi_http` (`0.85x → 1.18x`), `many_optionals` (`0.77x → 1.02x`),
  `sqlglot_v2_normalize` (`0.62x → 0.79x`), `genshi_text` (`1.20x → 1.37x`), `coroutines` (`0.79x → 0.89x`), `raytrace`
  (`0.35x → 0.37x`), `scimark_fft` (`0.25x → 0.26x`). `sympy` exceeded the default 180s per-benchmark cap in the full run
  (just as in docs/96 and docs/97, completing in 192.1s standalone with `--timeout 600` at **`0.928x`** geomean across
  all 4 sub-benchmarks).

---

## 5. Standing invariants & complete verification record (`b56ec18`)

- **Standing invariants:**
  - `paal/_rt/*.cc`: **4 files** (`codememory.cc`, `helpers.cc`, `plans.cc`, `rt.cc`).
  - `paal/_rt/helpers.cc`: **2,132 lines / 29 `H(...)`** (unchanged from docs/97; zero C++ helper growth).
  - `paal/rote` imports of `paal/hir`: **0**.
  - `import paal; paal.install()`: `paal.hir.vault` loaded = **False**, `paal.viz` loaded = **False**.
  - Live runtime self-acceleration remains disabled.
- **Static & cross-header checks:**
  - `make check` (`flake8`, `ruff`, `mypy`): **0 issues across 641 source files**.
  - Darwin cross-header syntax check (`g++ -std=c++20 -U__linux__ -Wall -Wextra -Werror -Wno-unused-parameter ... -fsyntax-only paal/_rt/*.cc`): **OK**.
- **Host test suites (`x86_64`, CPython 3.14.10t):**
  - `.venv/bin/pytest --hir-refs 8 -n 32 paal/hir/tests paal/ll/tests`: **584 passed, 0 failed**.
  - `.venv/bin/pytest -n 32 paal/qbe/tests paal/hir/vault/tests paal/viz/tests paal/tests`: **2,142 passed, 163 skipped, 0 failed**.
  - `.venv/bin/pytest -n 32 paal/cpy/tests paal/rote/tests paal/asm/tests paal/mir/tests x/mircc`: **100% passed, 0 failed**.
  - `.venv/bin/pytest --hookless -n 32 paal/tests`: **469 passed, 24 skipped, 0 failed**.
  - `.venv/bin/python -m paal.tools.soak --jobs 24`: **24/24 modules, 0 differing (1 known `test_slots`), 2.0 min**.
  - `.venv/bin/python -m paal.tools.soak --hookless --jobs 24`: **24/24 modules, 0 differing (1 known `test_slots`), 2.0 min**.
  - `PYTHONPATH=. .venv/bin/python x/selfcompile.py --arch both --jobs 16`: **7,333 / 7,341 compiled (99.9%), 8 refused, 0 errors**.
- **Real `arm64` (`qemu-aarch64`, `/tmp/paal-a64/tree` deleted via `trap` on exit):**
  - **207 passed**, including 100% of `paal/ll/tests`, `paal/viz/tests`, `paal/cpy/tests`, `paal/mir/tests`, all 9 tested
    `paal/hir/tests` suites (`test_wave5_deopts_and_pic`, `test_loops`, `test_builtin_calls`, `test_escape`,
    `test_records`, `test_attributes`, `test_strings`, `test_store_subscr_and_waiting`, `test_ends`), and
    `paal/hir/vault/tests` unit/arm64-reloc/concurrency/stubs-cache tests. (9 subprocess-based tests in
    `paal/hir/vault/tests/` timed out solely due to hardcoded 15–30s host deadlines inside embedded child scripts under
    ~20x QEMU emulation.)

---

## 6. Roadmap / follow-ups

1. **Investigate the 4 Wave-5/Wave-3 `pyperformance` regressions** (`fastapi_http`, `many_optionals`,
   `sqlglot_v2_normalize`, `genshi_text`) — likely tied to `miss_store` cold-path overhead or `held_back` / instant-PIC
   interactions in short-lived or high-call-diversity benchmarks.
2. **Stretch child-script deadlines in `paal/hir/vault/tests/`** via an env multiplier (e.g. `A64_PATIENCE`) so all 28
   cross-process vault tests also pass under `qemu-aarch64`.
3. **Optional `re.sub(fn, ...)` callback-free loop** in `paal/ll/builtins.py` (iterating CPython's `Pattern.finditer`
   matches and invoking `fn` via `_ll_call1_fast` — explicitly keeping CPython's `re` engine itself untouched).
4. **Live self-acceleration + `paal/hir/vault` integration:** pre-warm and disk-cache PAAL's own QBE/MIR/HIR hot loops
   via `paal/hir/vault` so cold startup + steady compile latency both beat CPython simultaneously, before enabling
   either by default.
5. **Interactive `paal/viz` evolution:** build on the `JitTrace` JSON schema and static HTML frontend for a live
   local-HTTP process observer, Godbolt-style live recompile explorer, and replayable bug-report bundles.
