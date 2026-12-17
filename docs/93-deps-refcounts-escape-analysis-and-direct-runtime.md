# 93 - Compile dependencies (`DepSet`), `OptimizeRefcounts`, `EscapeAnalysis`, and direct runtime fast paths

2026-11-26, following docs/92 (`29ff553`): a 10-hour aggressive compiled-code performance pass
(`4fd4568..bad9c20`, 10 commits) targeting real Java-y, gluey Python workloads (`http_ping`, `marshal`, `json_stream`,
`sql_render`), `glue`/`glue2`, and live self-acceleration of `paal/qbe`+`paal/asm` — moving HIR and `_rt` decisively
out of conventional interpreted-dynalang territory via watcher-driven compile dependencies, a dedicated refcount
elimination pass, scalar replacement & virtual-iterator escape analysis, TLS scratch pools, and direct-entry call /
generator / coroutine / ABC / `map` runtime fast paths, while keeping `paal/_rt` flat (4 `.cc` files), `paal/rote`
strictly independent of `paal/hir`, full `qbe`/`asm` text parsing/rendering intact, and `arm64`/Darwin first-class
(verified on real `qemu-aarch64` and via `-U__linux__`).

**Environment & interpreter:** AMD Ryzen Threadripper 3960X (48 vcores; concurrency capped `<= 44`). Host interpreter:
**CPython 3.14.10t** (`--enable-shared --disable-gil --enable-optimizations --with-lto`, GCC 13.3.0 **PGO+LTO**).
Cross-compiled **aarch64 CPython 3.14.10t** + `paal._rt` verified under `qemu-aarch64` in an isolated detached worktree.

## The short version

1. **Wave 1 — Watcher-driven compile dependencies (`DepSet`) & compact `LoadField` (`4fd4568`).**
   Added `paal/hir/lowering/deps.py` (`DepSet` + native `PaalDepBlock` registered with CPython's `PyDict_AddWatcher`,
   `PyType_AddWatcher`, and `PyFunction_AddWatcher`), replacing repeated inline `GuardGlobal`, `GuardClassVersion`,
   and `GuardFunction` invariant checks with a single entry/barrier validity word (with an exact byte-profitability
   gate and minimal post-clobbering `CheckDeps` placement). Also fused `count_inline` `LoadField` lowering.
2. **Wave 2 — `OptimizeRefcounts` pass, borrowed `CopyFreeVars`, watched `CallKnown` (`2fcb86e`).**
   Added `paal/hir/passes/refcounts.py` (`OptimizeRefcounts`, 993 lines): eliminates redundant `Dup`/`Close` pairs,
   downgrades `Release` of proven finalizer-free values (`NO_FINALIZER`, including phis over finalizer-free values) to
   inline `Close`, sinks `Dup` into cold exits, and eliminates dead `vectorcall` setups. Switched non-generator
   `CopyFreeVars` to borrowed stackrefs (zero entry INCREF / teardown DECREF on closure cells) and added watched
   `CallKnown` (eliding code checks and cold general arms).
3. **Wave 3A & 3B — `PaalVirtPool`, `StrConcat`, `GuardFieldIs`, cold-miss `LoadField`, pure attrs (`d0726a8`, `ebfee67`).**
   - Added a `PAAL_TLS_FAST` per-thread `PaalVirtPool` in `paal/_rt/rt.cc` (attached to `tstate->dict` via a
     `PyCapsule` for clean thread-exit/shutdown teardown) recycling short-lived empty dicts and 1/2-tuples materialized
     into lazily pushed spliced frames.
   - Added pure `StrConcat` (including f-string `FORMAT_SIMPLE` + `BUILD_STRING`), fused `GuardFieldIs`, closure
     `object.__setattr__`/`__delattr__`, cold-miss `LoadField`, always-true `TO_BOOL`, expanded `_PURE_ITERS`, exact
     `CallC(pure)` return types, `Const` dedup, and `Py_TPFLAGS_IMMUTABLETYPE` fast checks.
4. **Wave 4A — Direct entry/generator/coroutine stubs (`a45e536`).**
   Added pre-computed `fast_direct_entry` / `fast_gen_entry` pointers on `PaalCodeState`, `paal_rt_clean_ivers` single
   load for clean monitoring, coroutine `SEND_STUB` direct dispatch, and direct in-place generator allocation
   (`paal_rt_make_gen_direct_window` / `paal_rt_make_gen_direct_borrowed`).
5. **Wave 4B & 4C — `EscapeAnalysis`, virtual iterators, `typing._SpecialGenericAlias`, `AbcToken` (`6889dc8`, `ce71bea`).**
   - Added `paal/hir/passes/escape.py` (`EscapeAnalysis`, 1,210 lines): intra-block non-escaping `BuildTuple` ->
     `VirtualTuple` scalar replacement, phi-tuple scalar replacement across inlined-call joins, `VirtualSeqIter`
     (exact `tuple`/`list` iteration in register allocas, zero iterator allocation), and `VirtualEnumIter` + `EnumIdx`
     + `GuardListOrTuple` (polymorphic `list|tuple` `enumerate()` without `PyEnumerateObject`, sequence iterator, or
     2-tuple allocations), including staying live on the caller stack across spliced callee frames.
   - Added self-iterator `GET_ITER` elision, callable heap-instance (`__call__`) direct dispatch, register-arg
     `paal_make_tuple{1,2,3}_steal`, `Truth(BoxInt(x)) -> IntCompare ne x 0`, `GuardType(IMMUTABLE_TYPES)` folding,
     lock-free `typing._SpecialGenericAlias` C unwrap (`paal_sga_setup` + inline-values fast path), inline `AbcToken`
     counter loads, empty `ListExtend(lst, BuildList 0)` elision, and `paal_eval_frame` `fast_gen_entry` fast path.
6. **Wave 4D & 4E — `CallMapCtor`, resolve seqlocks, ABC/exact `IsInstance` caches, varargs/kwonly pool, C vectorcall (`b8f5d93`, `9474ee1`, `bad9c20`).**
   - Fused `ctor(map(fn, seq))` -> `CallMapCtor` (`paal_rt_call_map_ctor`) with portable `functools.partial`
     (`PyMemberDescrObject` dynamic offset lookup), bound-method, and callable-instance unwrapping into direct frames
     — cutting `marshal` by **-13.5%** (`1.99 ms -> 1.72 ms`, **0.35x / 2.83x faster than CPython**).
   - Added lock-free deferred-RC seqlock caches in `paal_resolve_dunder_call` and `paal_resolve_method`, virtual-flag
     fast paths + single-shot datastack pop in `paal_hir_push_callee` / `paal_hir_leave_callee`, and upgraded
     `IsInstance` / `IsInstanceKnown` caches (direct exact-type pointer checks for `<= 6`-class tuples, 4-word
     `paal_isinstance_site4` 2-NO/2-YES LRU, and atomic single-word `(abc_counter << 32) | tp_version_tag` ABC/SGA
     site caches guarded by `GuardClassVersion` on `ABCMeta` + origin ABC and `GuardFieldIs` on `__origin__`).
   - Extended `paal_rt_call_py` to support `co_kwonlyargcount > 0` combined with `CO_VARKEYWORDS`/`CO_VARARGS` (e.g.
     `json.loads`), recycled transient `vargs` (1/2-tuples) and `kwdict` (empty dicts) via `PaalVirtPool` in
     `paal_exec_direct_frame_var`, added `always_inline` on `paal_try_direct_call_plan`, added direct
     `PyVectorcall_Function` dispatch for non-function/type/method C callables, passed `tstate` into
     `paal_new_tuple_record`/`paal_new_dataclass` (eliminating `PyInterpreterState_Get` / `__tls_get_addr`), added
     0-arg `list` subclass `AllocInstance` (`plan_list_subclass_alloc`), and added redundant tuple unpack-and-rebuild
     elision (`_elide_tuple_rebuild`).
   - Hardened soundness caught by full-suite validation (`bad9c20`): watched `GuardFunction` retains a deduplicated
     `func->vectorcall` check (since `PyFunction_SetVectorcall` does not fire `PyFunction_AddWatcher`), and
     `paal_eval_frame` / `paal_try_direct_call_ready` check `code_state->tier_up_at == 0` so `rote` native stubs
     arming `tier_up_at` directly are always honored.

---

## 1. Quiet-machine benchmark results (`29ff553` -> `bad9c20`)

### Real-world workloads (`x/hirbench.py real --columns 'ceval,hir direct,hir no hook'`, PGO+LTO CPython 3.14.10t)

| workload | docs/92 `hir direct` (`29ff553`) | final `ceval` | **final `hir direct`** | final `hir no hook` | **`hir direct` / `ceval`** | `hir no hook` / `ceval` | **`hir direct` vs docs/92** |
|---|---:|---:|---:|---:|---:|---:|---:|
| `http_ping` | 5,481,135 ns (0.59x) | 9,311,494 ns | **5,168,941 ns** | 5,711,922 ns | **0.56x (1.80x)** | 0.61x | **-5.7%** |
| `marshal` | 1,992,133 ns (0.42x) | 4,876,228 ns | **1,722,556 ns** | 1,827,923 ns | **0.35x (2.83x)** | 0.37x | **-13.5%** |
| `json_stream` | 3,614,923 ns (0.57x) | 6,260,656 ns | **3,285,804 ns** | 3,507,565 ns | **0.52x (1.91x)** | 0.56x | **-9.1%** |
| `sql_render` | 2,479,985 ns (0.49x) | 5,093,345 ns | **1,905,433 ns** | 2,044,923 ns | **0.37x (2.67x)** | 0.40x | **-23.2%** |

Settled facts (`hir direct` / `hir no hook`):
- `hir direct`: 486 `hir` + 641 `hir_first` functions, **7,076 KB** generated code (down **-6.7%** from docs/92's
  7,583 KB despite adding new optimizations!), **750,650 leaves** (down **-24.7%** from docs/92's 996,620 leaves).
- `hir no hook`: settled all 4 workloads in `{'http_ping': 171, 'marshal': 90, 'json_stream': 30, 'sql_render': 31}` s;
  492 `hir` + 635 `hir_first`, 7,090 KB code, 871,177 leaves.
- `hir direct` now runs **1.80x-2.83x faster than PGO+LTO CPython 3.14.10t `ceval`** across all four real workloads.

### Single-request exact instruction footprint (`x/hirfoot.py <workload> direct`, HEAD `bad9c20`)

| workload | docs/92 (`424ddf3`) instrs | **final (`bad9c20`) instrs** | delta vs docs/92 | cache lines (KB) | pages | funcs entered | `paal _rt` instrs |
|---|---:|---:|---:|---:|---:|---:|---:|
| `http_ping` | 713,385 | **684,680** | **-4.0%** | 10,223 (638 KB) | 674 | 153 | 85,777 |
| `marshal` | 345,716 | **290,294** | **-16.0%** | 2,527 (157 KB) | 239 | 38 | 67,090 |
| `json_stream` | 11,000,322 | **10,108,198** | **-8.1%** | 4,703 (293 KB) | 358 | 47 | 1,367,808 |
| `sql_render` | 996,400 | **~839,250*** | **-15.8%*** | 5,014 (313 KB) | 372 | 84 | 263,838 |

*\*On `sql_render`, CPython 3.14t's free-threaded mimalloc QSBR delayed-free drain (`free_work_item` + `process_queue`
+ `_Py_qsbr_poll` + `mi_free_*`, 782,450 instrs from compile-worker shutdown) fired inside the single stepped request
(raw total 1,621,700; subtracting QSBR drain leaves ~839,250 request instrs, matching Wave 4D's 840,589 non-QSBR
measurement, with `__tls_get_addr` down from 40,176 -> 33,204 and `_Py_MergeZeroLocalRefcount` down from 22,220 ->
14,652).*

### `glue` and `glue2` suites (`x/hirbench.py`, quiet machine, PGO+LTO CPython 3.14.10t)

| suite / workload | docs/92 `hir direct` | final `ceval` | **final `hir direct`** | final `hir no hook` | **`hir direct` / `ceval`** | `hir no hook` / `ceval` | vs docs/92 |
|---|---:|---:|---:|---:|---:|---:|---:|
| `glue` / `attr_sum` | 1,776 ns (0.26x) | 6,722 ns | **1,342 ns** | 1,345 ns | **0.20x (5.0x)** | 0.20x | **-24.4%** |
| `glue` / `method_sum` | 1,886 ns (0.20x) | 10,959 ns | **1,586 ns** | 1,875 ns | **0.14x (6.9x)** | 0.17x | **-15.9%** |
| `glue` / `filter_map` | 3,142 ns (0.34x) | 9,235 ns | **2,827 ns** | 3,052 ns | **0.31x (3.3x)** | 0.33x | **-10.0%** |
| `glue` / `slots_dot` | 3,050 ns (0.18x) | 16,483 ns | **2,394 ns** | 2,651 ns | **0.15x (6.9x)** | 0.16x | **-21.5%** |
| `glue` / `bimorphic` | 1,867 ns (0.15x) | 12,358 ns | **1,685 ns** | 1,842 ns | **0.14x (7.3x)** | 0.15x | **-9.7%** |
| `glue` / `dict_get` | 3,135 ns (0.36x) | 8,738 ns | **2,834 ns** | 2,972 ns | **0.32x (3.1x)** | 0.34x | **-9.6%** |
| `glue` / `call_chain` | 1,390 ns (0.07x) | 19,394 ns | **1,233 ns** | 1,560 ns | **0.06x (15.7x)** | 0.08x | **-11.3%** |
| `glue2` / `make_objects` | 15,478 ns (0.61x) | 27,496 ns | **13,205 ns** | 13,432 ns | **0.48x (2.1x)** | 0.49x | **-14.7%** |
| `glue2` / `kw_calls` | 1,046 ns (0.08x) | 13,673 ns | **1,007 ns** | 1,172 ns | **0.07x (13.6x)** | 0.09x | **-3.7%** |
| `glue2` / `fstrings` | 30,120 ns (0.96x) | 32,502 ns | **28,702 ns** | 30,749 ns | **0.88x (1.13x)** | 0.95x | **-4.7%** |
| `glue2` / `dict_items` | 3,941 ns (0.86x) | 4,819 ns | **3,724 ns** | 3,534 ns | **0.77x (1.29x)** | 0.73x | **-5.5%** |
| `glue2` / `type_checks` | 2,841 ns (0.21x) | 13,999 ns | **2,310 ns** | 2,409 ns | **0.17x (6.1x)** | 0.17x | **-18.7%** |
| `glue2` / `abc_checks` | 6,550 ns (0.05x) | 146,997 ns | **6,486 ns** | 6,039 ns | **0.04x (22.7x)** | **0.04x** | **-1.0%** (`no hook`: **-85.4%**) |
| `glue2` / `gen_pipeline` | 30,650 ns (0.99x) | 31,496 ns | **29,258 ns** | 30,778 ns | **0.93x (1.08x)** | 0.98x | **-4.5%** |
| `glue2` / `await_chain` | 154,715 ns (1.09x) | 146,414 ns | **140,548 ns** | 184,360 ns | **0.96x (1.04x)** | 1.26x | **-9.2%** |
| `glue2` / `try_except` | 25,620 ns (1.04x) | 24,790 ns | **25,083 ns** | 25,079 ns | **1.01x** | 1.01x | **-2.1%** |
| `glue2` / `str_methods` | 13,980 ns (0.63x) | 22,394 ns | **13,733 ns** | 12,894 ns | **0.61x (1.63x)** | 0.58x | **-1.8%** |
| `glue2` / `attr_update` | 5,152 ns (0.76x) | 6,656 ns | **4,838 ns** | 4,939 ns | **0.73x (1.38x)** | 0.74x | **-6.1%** |

Every single workload across all three suites (`real`, `glue`, `glue2`) improved over docs/92! Notably, `await_chain`
crossed below `ceval` (`1.09x -> 0.96x`), `hir no hook` on `abc_checks` dropped **6.8x** (`41,246 ns -> 6,039 ns`),
and `glue` now runs **3.1x-15.7x faster than PGO+LTO CPython 3.14.10t**.

### `paal/qbe` compile speed & live self-acceleration (43 real JIT cases, 189,867 IL lines)

- **`python -m paal.tools.bench_qbe` (`amd64`):** `11.941 s` (`0.063 ms/line`, matching docs/92's `11.905 s`).
- **Live self-acceleration of `paal.mir.backend.records_to_code` across all 43 `.ssa.xz` jitcases**
  (`paal.install(threshold=20, engine='hir', compile_workers=4, direct_entries=True)`):
  - **`amd64`**: `10.096 s` (`ceval`) -> **`8.194 s` (`0.81x`, down from docs/92's `0.90x` / `9.049 s`, -9.4% faster; 817,616 B, byte-identical)**
  - **`arm64`**: `11.324 s` (`ceval`) -> **`8.979 s` (`0.79x`, down from docs/92's `0.89x` / `10.073 s`, -10.9% faster; 718,484 B, byte-identical)**
- **Offline self-compilation (`x/selfcompile.py --pkg paal/qbe paal/asm --arch both --jobs 16`):**
  - **3,172 / 3,178 code objects compiled (99.8%)**, 6 refused (`5 LOAD_BUILD_CLASS`, `1 MATCH_CLASS`), **0 errors**
    (49.35 s wall; 151,059 typed ops vs 39,988 Generic across all 3,172 functions).

---

## 2. Architecture & pass details

### Expanded `paal/hir` pass pipeline (`default_passes()`)

`paal/hir/passes/pipelines.py` now runs ten pass invocations across eight distinct passes:

```
FoldConstants -> SimplifyCfg -> EliminateGuards -> OptimizeRefcounts -> ForwardLoads ->
EscapeAnalysis -> OptimizeRefcounts -> HoistInvariants -> FoldConstants -> SimplifyCfg
```

- **`OptimizeRefcounts` (`paal/hir/passes/refcounts.py`, 993 lines):**
  1. Eliminates `Dup`/`Close` pairs where the source stays proven alive on this thread (never closed, released,
     stolen, or overwritten in its local slot).
  2. Downgrades `Release` of `NO_FINALIZER` values (including immutable primitives, pure string/int/float ops, and
     phis whose incoming values are all `NO_FINALIZER`) to inline `Close` (eliminating cold finalizer-sync paths).
  3. Sinks `Dup` into cold exits and eliminates dead `Dup`/`Close` churn created by `ForwardLoads` and `EscapeAnalysis`.
- **`EscapeAnalysis` (`paal/hir/passes/escape.py`, 1,210 lines):**
  1. Intra-block non-escaping `BuildTuple` -> `VirtualTuple` scalar replacement (folding `GuardType`, `GuardTupleLen`,
     `Length`, `Truth`, `IsNone`, and constant-index `TupleItem`/`LoadTupleItem`/`Item`).
  2. Phi-tuple scalar replacement across inlined-call joins `phi(BuildTuple(...), Resumed)`.
  3. Non-escaping `GetIter(tuple|list)` -> `VirtualSeqIter` and `enumerate(tuple|list)` -> `VirtualEnumIter` +
     `EnumIdx` + `GuardListOrTuple`, keeping register-promoted loop indices live across spliced callee frames and
     materializing real CPython iterators (`paal_make_seq_iter_steal` / `paal_make_enum_iter_steal`) only on cold
     deopt/leave paths (carefully honoring free-threaded CPython 3.14t's `it_seq != NULL` invariant in
     `tupleiter_next` and `listiter_next`).
  4. Empty `ListExtend(lst, BuildList 0)` elision, redundant exact-tuple unpack-and-rebuild elision
     (`_elide_tuple_rebuild`, e.g. `JSONDecoder.raw_decode`), and `ctor(map(fn, seq))` -> `CallMapCtor` fusion.
- **`DepSet` (`paal/hir/lowering/deps.py`, 113 lines) & `Lowerer` (`mirlowering.py`):**
  Registers watchable `GuardGlobal`, `GuardClassVersion`, `GuardFunction`, and `CallKnown` assumptions on one native
  `PaalDepBlock` validity word zeroed atomically by CPython's dict/type/function watchers, with exact backward
  reachability + forward validity fixed-point placement of `CheckDeps` barriers and a byte-profitability gate.
  Watched `GuardFunction` retains a deduplicated `func->vectorcall` + `co_monitoring` check so
  `PyFunction_SetVectorcall` and `sys.monitoring.set_local_events` take effect immediately.

### Runtime footprint & standing invariants

- `paal/_rt` remains flat at four `.cc` files (`codememory.cc`: 648 lines, `helpers.cc`: 6,173 lines, `plans.cc`: 880
  lines, `rt.cc`: 5,934 lines).
- `paal/rote` remains strictly independent of `paal/hir` (`paal/hir/tests/test_independence.py`).
- Full text parsing and rendering in `paal/qbe` and `paal/asm` remain intact.

---

## 3. Validation

| Check / Suite | Result |
|---|---|
| `make build` (`-std=c++20 -Wall -Wextra -Werror -Wno-unused-parameter`) | **Pass** (0 warnings/errors) |
| `make check` (`flake8` + `ruff` + `mypy`) | **0 issues** across 594 source files |
| Darwin `-U__linux__` C++ syntax check (`paal/_rt/*.cc`) | **Pass** (0 warnings/errors across all 4 `.cc` files) |
| `pytest paal/hir/tests --hir-refs 8 -n 32` | **539 passed, 0 failed** |
| `pytest paal/tests paal/cpy/tests paal/rote/tests paal/qbe/tests paal/asm/tests paal/mir/tests -n 36` + `test_refcounts.py` | **2,300 passed, 163 skipped, 0 failed** (`test_refcounts.py`: 0 allocated block delta across all 7 workloads) |
| `pytest paal/tests --hookless -n 36` | **468 passed, 24 skipped, 0 failed** |
| `python -m paal.tools.soak --jobs 24` (CPython stdlib soak) | **24 modules, 0 differing** (1 known `test_slots`), 2.0 min |
| `python -m paal.tools.soak --hookless --jobs 24` (hookless stdlib soak) | **24 modules, 0 differing** (1 known `test_slots`), 2.0 min |
| `x/selfcompile.py --pkg paal/qbe paal/asm --arch both --jobs 16` | **3,172 / 3,178 compiled (99.8%)**, 6 refused, **0 errors** |
| Live self-acceleration (`records_to_code` on 43 jitcases, `amd64` + `arm64`) | **Byte-identical** (`0.81x` amd64, `0.79x` arm64) |
| QEMU `aarch64` cross-build (`x/a64/build_rt.sh`) | **Pass** (`ok: aarch64 1`, `_rt.cpython-314t-aarch64-linux-gnu.so`) |
| QEMU `aarch64` pytest (`x/a64/run.sh -n 16`, 19 HIR/MIR/cpy/rote/core modules) | **181 passed, 1 skipped, 0 failed** (21m30s) |
| Invariants (`paal/_rt` 4 `.cc` files; `paal/rote` independent of `paal/hir`) | **Verified** |
