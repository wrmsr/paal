# 139 — Application Generated-Code Perf: Quiet `hir_deopt_vm` Dealloc, Preload GC Pinning, Static `CALL_KW` Coroutine Binding, and `__getattr__`-Hook Specialization

**Environment:** CPython 3.15.3t free-threaded (PGO+LTO, GCC 13.3.0), Linux 6.8.0 x86_64, AMD Ryzen Threadripper 3960X (24C/48T), pinned to 4 logical CPUs (`--cpu-mask 8-11`, `--workers 3`, parallelism `<= 20` vcores).
**Benchmark configuration:** Modern Vault prepack (`use_bundled=True`, `preload_self=True`, `adaptive_self=False` — dynamic self-accel off), with background subprocess compiler workers (`--reloc-worker`, `worker_preload_cache=True`) on cold runs.

---

## 1. Summary of Results

| Workload | Metric | Before (`a6649367`) | After (this commit) | Delta |
|---|---|---:|---:|---:|
| **`fastapi:asgi`** | Paired steady-state (10 reps) | `1.243×` `[1.238, 1.248]` (`3.01 -> 2.43 ms`) | **`1.372×`** `[1.368, 1.384]` (`3.01 -> 2.19 ms`) | **`+12.9` pp (`-9.9%` JIT ms)** |
| **`fastapi:asgi`** | Cold 30s work (`--reloc-worker`) | `103.6%` (`18.05s` idle) | **`107.8%`** (`22.23s` idle) | **`+4.2` pp work** |
| **`fastapi:asgi`** | Restart idle / CPU / 30s work / RSS | `3.03s` / `6.76s` / `113.7%` / `205.3 MiB` | **`2.15s` / `4.32s` / `121.6%` / `195.5 MiB`** | **`-29%` wall, `-36%` CPU, `+7.9` pp work, `-9.8 MiB`** |
| **`django:portal`** | Paired steady-state (10 reps) | `1.056×` `[1.036, 1.122]` (`8.55 -> 8.14 ms`) | **`1.120×`** `[1.117, 1.162]` (`8.48 -> 7.62 ms`) | **`+6.4` pp (`-6.4%` JIT ms)** |
| **`django:portal`** | Cold 30s work (`--reloc-worker`) | `85.6%` (`28.37s` idle, `71.12s` CPU) | **`90.5%`** (`27.38s` idle, `69.05s` CPU) | **`+4.9` pp work, `-1.0s` idle** |
| **`django:portal`** | Restart 30s work | `101.2%` | **`102.0%`** | `+0.8` pp |
| **`django:portal`** | `gc.collect()` pause after `preload(w=4)` | `47.26 ms` (1,028 retained `SiteWords`) | **`31.13 ms`** (`0` retained `SiteWords`) | **`-16.13 ms` (`-34.1%`)** |
| **`django:template`** | Paired steady-state (8 reps) | — | **`1.458×`** `[1.447, 1.463]` (`37.36 -> 25.60 ms`) | 8/8 wins |
| **`mixed`** | Paired steady-state (8 reps) | — | **`1.995×`** `[1.985, 2.011]` (`37.57 -> 18.80 ms`) | 8/8 wins |
| **`fastapi:http`** | Paired steady-state (8 reps) | — | **`1.324×`** `[1.292, 1.375]` (`619.15 -> 464.24 ms`) | 8/8 wins |

### SIGPROF Hotspot Attribution (Normalized per Round)

- **`fastapi:asgi` (`2.43 -> 2.20` samples/rnd):**
  - `rt:deopt_vm` (`rt::hir_deopt_vm`): `0.095 -> 0.013` /rnd (`3.90% -> 0.60%`, **`-86%`**)
  - `rt:other` (incl. `rt::read_loc`): `0.081 -> 0.038` /rnd (`3.32% -> 1.73%`, **`-53%`**)
  - `rt:frames`: `0.058 -> 0.034` /rnd (`2.40% -> 1.53%`, **`-42%`**)
  - `rt:calls` (`rt_call_kw_py` + `bind_args`): `0.075 -> 0.058` /rnd (`3.10% -> 2.63%`, **`-23%`**)
  - `py:refcnt`: `0.278 -> 0.226` /rnd (`11.42% -> 10.31%`, **`-19%`**)
  - `solve_dependencies@utils.py:742`: `0.050 -> 0.039` /rnd (**`-21%`**)
- **`django:portal` (`7.97 -> 7.45` samples/rnd):**
  - `rt:deopt_vm` (`rt::hir_deopt_vm`): `0.109 -> 0.017` /rnd (`1.37% -> 0.23%`, **`-84%`**)
  - `py:attr_type`: `0.441 -> 0.277` /rnd (`5.54% -> 3.72%`, **`-37%`**), led by `py:_PyType_LookupStackRefAndVersion` (`0.225 -> 0.144` /rnd, `-36%`) and `py:_PyObject_GenericGetAttrWithDict` (`0.099 -> 0.074` /rnd, `-25%`)
  - `py:ceval`: `0.241 -> 0.163` /rnd (`3.02% -> 2.19%`, **`-32%`**)
  - `py:_mi_heap_area_visit_blocks` (GC heap scan): `0.133 -> 0.092` /rnd (`1.67% -> 1.23%`, **`-31%`**)

---

## 2. Four Optimization Tracks

### Track 1 — Eliminate `hir_deopt_vm` `OP_XCLOSE` Deallocation Overhead

**Diagnosis:** SIGPROF showed `rt::hir_deopt_vm` (`3.9%` in FastAPI, `1.4%` in Django) and `rt::read_loc` (`0.8%` in FastAPI) firing on steady-state **0-deopt** paths because `Release` materialized the interpreter frame via `hir_deopt_vm` whenever `ll_close_sr_if_nofin` bailed out on non-trivial dying/GC-merged objects. Instrumenting `OP_XCLOSE` miss types revealed the exact culprits:

- **FastAPI (869k `OP_XCLOSE` misses / 100 rounds):** finished `coroutine` (`gi_frame_state == FRAME_CLEARED`, **67.5%**), `function` (**9.2%**), suspended `generator` (`FRAME_SUSPENDED`, 6.8% — must remain slow!), `_CallableGenericAlias` (3.7%), `tuple` containing `list` (1.9%), `list` containing `tuple` (1.1%), `builtin_function_or_method` (0.9%), `zip` (0.8%).
- **Django (609k `OP_XCLOSE` misses / 40 rounds):** `method-wrapper` (**17.7%**), `function` (**16.0%**), `ContextDict(dict)` (**13.2%**), `list` containing `SafeString` (**8.7%**), `method` (**6.1%**), `list` containing `tuple` (**4.1%**), `_contextvars.Token` (**3.6%**), `builtin_function_or_method` (**3.2%**), `zip` (**2.2%**), suspended `generator` (2.2%).

**Changes:**
- **`paal/_rt/watches.{hh,cc}`, `paal/_rt/layout.cc`:** Exposed `paal_func_watcher_mask` (updated under STW when PAAL registers its pure-C `func_watcher`), plus exact CPython 3.15t struct offsets for `dict`/`unicode`/`bytes`/`int`/`float` `tp_basicsize`, `PyGenObject.gi_origin_or_finalizer`, `PyCellObject`, `PyContextTokenObject` (`tok_ctx`, `tok_var`, `tok_oldval`), `PyFunctionObject` fields, and `interp->active_func_watchers`. Zero new entries added to `_rt.get_helper_addrs()` (remains `30/30`).
- **`paal/llpy/lib/containers.py` & `paal/hir/vault/reloccommon.py`:**
  - Added top-level `if o.ob_tid != tid and likely(rt.rt_close_shared_quiet(obj) == 0): return 0` to `ll_close_sr_if_nofin` so all non-dying GC-merged (`ob_tid == 0`) objects of any type close quietly without calling `hir_deopt_vm`.
  - Added race-free, alias-safe `_close_unique_slot_quiet` (uses `rt_close_shared_quiet` for GC-merged children and overwrites slots with `NONE_ADDR`/`NULL` before `_dealloc_unique` so repeated/aliased references never double-close) and `_close_list_elem_quiet` (1-level unique `SafeString`/`tuple`/`list`/`dict` + shared quiet fallback).
  - Extended `ll_close_unique_if_nofin` to cover finished `CORO_TYPE_ADDR` (verifying `gi_frame_state == FRAME_CLEARED` and `gi_origin_or_finalizer == NULL`), `METHOD_WRAPPER_TYPE_ADDR`, `METHOD_TYPE_ADDR` quiet-slot fallback, `FUNC_TYPE_ADDR` via new `@mir_fn ll_close_func_if_nofin` (verifying `(active_func_watchers & ~paal_mask) == 0`, no weakrefs/dict/annotations/typeparams, safe defaults/kwdefaults/unique closure tuple of unique cells), `CELL_TYPE_ADDR`, `LIST_TYPE_ADDR` backward-pop loop up to `n <= 256` (exact `list_dealloc` order `n-1..0`, shrinking `ob_size` on bailout), and `TUPLE_TYPE_ADDR` 1-level unique child descent (`fm = 96`).
  - Extended `ll_close_subtype_if_nofin` to `dict` subclasses (`ContextDict`, `QueryDict`, `MultiValueDict`, `Headers`), `str` subclasses (`SafeString`), and `bytes`/`int`/`float` subclasses with no finalizer/weakrefs/custom `tp_dealloc`.
  - Extended `ll_close_extra_if_nofin` to `CFUNCTION_TYPE_ADDR` quiet-slot fallback, `_contextvars.Token`, and `zip`.
  - Registered probed `METHOD_WRAPPER_TYPE_ADDR` and `ZIP_TYPE_ADDR` in `reloccommon.py` for cross-process amd64/arm64 relocation.

---

### Track 2 — Eliminate Preload Mimalloc GC Segment Pinning and Vault GC Bloat

**Diagnosis:** Free-threaded CPython 3.15t's `gen0` GC walks every mimalloc GC heap (`_mi_heap_area_visit_blocks`) on every collection. Two issues inflated Django's `gc.collect()` pause from `31.96 ms` to `47.26 ms`:
1. `preload_modules(..., workers=4)` spawned raw `_thread` workers that unmarshaled 428 `CachedArtifact`s and created surviving `LoadedCode` metadata on those 4 worker thread heaps without `is_scratch_thread()` or `drain_thread_freelists(True, 50)`, abandoning sparse peak-unmarshal GC segments across 4 threads permanently (`+10.65 ms` purely from `w=4` vs `w=1`).
2. `paal/hir/vault/loader.py` retained `SiteWords` wrappers (`1,028` live GC containers), unfinalized `DepSet` dedup sets (`~3,000` mutable sets), fresh empty `callee_*` dicts (`~3,000` GC dicts), and un-deduplicated `pins`, while all frozen acyclic Vault schema dataclasses (`CachedArtifact`, `PatchSlot`, `ObjRef`, `ValidationRecord`, `VariantSpec`) were GC-tracked, spraying temporary GC allocations onto `paal-clean` during `try_load_clean`.

**Changes:**
- **`paal/clean.py`:** Added `enter_scratch_thread()` / `exit_scratch_thread(wait_ms=50)` and updated `clone_clean_metadata` so `CleanAdoptable` items (e.g. `GlobalCacheCells`) inside `pins` are adopted cleanly onto the clean heap.
- **`paal/hir/vault/engine.py`:** Isolated `preload_modules` parallel worker threads as ephemeral scratch threads (`enter_scratch_thread()` / `exit_scratch_thread()`) committing surviving metadata onto `runtime.run_clean` (or main-thread commit when single-worker).
- **`paal/hir/lowering/deps.py` & `paal/hir/vault/loader.py`:** Initialized `DepSet._keep = ()`, converted `_keep` to a deduplicated `tuple` in `DepSet.finalize()` off scratch threads, called `deps.finalize()` and `site_words.detach()` on both primary and secondary parts in `loader.py`, replaced empty `callee_*` dicts with `EMPTY_DICT`, and deduplicated `pins_list` by `id()`.
- **`paal/hir/vault/{keys,refs,validation,artifact}.py`:** Marked all 76 frozen acyclic Vault schema dataclasses `@dc.class_options(no_gc=True)` and regenerated `paal/hir/vault/_dataclasses.py`.

---

### Track 3 — Static `CALL_KW` Coroutine / Generator Binding & Wide-Param `CallBound`

**Diagnosis:** `rt::bind_args` + `rt::call_kw_py` consumed `1.5%` of FastAPI steady-state CPU. `call_bound` in `paal/hir/lifting/inlining/calls.py` rejected all `CO_GENERATOR_FLAGS` functions even though `ll_call_bound` already dispatched `CO_GEN_CORO_MASK` through `RT_MAKE_GEN_DIRECT_BORROWED_ADDR` (`make_gen_direct_borrowed`) with full frame-push + `eval_pushed_frame_known` fallback for `COPY_FREE_VARS`/`MAKE_CELL`/cold callees. Furthermore, `max_bound_params = 16` missed `pydantic.TypeAdapter.dump_json` (17 params) by 1 parameter despite `MAX_BOUND = 32` in `paal/_rt/helpers.hh`.

**Changes:**
- **`paal/hir/ir/ops.py` & `paal/hir/lifting/capabilities/inliningstate.py`:** Added `CallBound.is_generator: bool = False`, bumped `InliningConfig.max_bound_params` from `16 -> 24` and `CallBound.SCRATCH` from `18 -> 26` (`<= MAX_BOUND = 32`), and regenerated `paal/hir/ir/_dataclasses.py`.
- **`paal/hir/lifting/inlining/calls.py`:** Allowed `CO_GENERATOR_FLAGS` in `call_bound` (when `ctor_cls is None`), disabling `fl_keep_locals` and `_try_unboxed_bound_args` for generator/coroutine calls.
- **`paal/hir/lowering/{calls,framelessrules,framelessplan,mirlowering}.py` & `paal/hir/passes/escape/common.py`:** Treated `CallBound(is_generator=True)` as non-frameless everywhere and bypassed the non-generator `CALL_BOUND` direct-entry stub to call `ll_call_bound` directly.
- Every hot FastAPI `CALL_KW` coroutine (`solve_dependencies`, `request_body_to_args`, `run_endpoint_function`, `serialize_response`, `_solve_generator`) plus `TypeAdapter.dump_json` (`CallBound 17`) now compiles to `CallBound`.

---

### Track 4 — Specialize `__getattr__`-Hook Types (`slot_tp_getattr_hook`)

**Diagnosis:** `py:_PyType_LookupStackRefAndVersion` (`2.8%`, #1 symbol in Django) and `py:_PyObject_GenericGetAttrWithDict` (`1.2%`) were dominated by `asgiref.local.Local` / `_DefaultLocal` / `_CVar` (`self._lock`, `self._storage`, `self._data` — 25% of all Django `ll_getattr_site` entries), plus `django.db.backends.utils.CursorWrapper`, `ConnectionProxy`, `Trans`, and `typing._*GenericAlias` (56 `__getattr__`-only classes in a loaded Django app). All planners rejected any type where `tp->tp_getattro != PyObject_GenericGetAttr`.

**Soundness invariant:** CPython shares `slot_tp_getattr_hook` between classes that only define `__getattr__` AND classes that override `__getattribute__` (e.g. `django.utils.functional.LazyObject`). A class runs `PyObject_GenericGetAttr` first (invoking `__getattr__` only on `AttributeError`) if and only if:
1. `tp->tp_getattro == slot_tp_getattr_hook` (probed once at `_rt` module exec in `init_plans()` via a dummy heap type — zero private CPython symbols, lock-free at runtime),
2. `tp->tp_getattr == nullptr`, AND
3. `_PyType_LookupRef(tp, &__getattribute__) == object.__dict__["__getattribute__"]` (verified inside the type-version bracket so dynamic `__getattribute__` mutation invalidates immediately).

**Changes:**
- **`paal/_rt/{plans.hh,plans.cc,rt.cc}`:** Added `init_plans()` (called from `rt_exec`) and `is_generic_or_getattr_hook(tp)`. Enabled it inside the type-version bracket of `plan_instance_attr`, `plan_slot_attr`, `plan_member_attr`, `plan_own_value`, `plan_instance_method`, `plan_class_value`, and `plan_attr_site` (`ll_getattr_site` / `ll_getattr_site_frameless`). Kept `has_generic_getattr`, `plan_getset_attr`, and `plan_property` strictly `PyObject_GenericGetAttr` (because a `@property`/C getset getter raising `AttributeError` must still trigger `__getattr__`).
- **`paal/hir/lifting/attributes.py`:** Forced `LoadField.landing = None` whenever `not _rt.has_generic_getattr(cls)` so an absent inline/slot attribute leaves to `PyObject_GetAttr` (invoking `__getattr__`) instead of jumping directly to `except AttributeError:`.
- **`paal/hir/vault/{validation,analyzecommon,validrules}.py`:** Added `FieldPlanCheck.require_generic_getattr: bool = False` (set when `op.landing is not None`) so Vault fails closed if a class gains `__getattr__` between processes.

---

## 3. Verification

- `make fgc`: 0 issues across 1,292 source files (`flake8`, `ruff`, `mypy`, generated dataclasses/matchers).
- `len(_rt.get_helper_addrs()) == 30 <= 30`; `g++ -U__linux__ ... -Werror -fsyntax-only` clean on all modified C++ files.
- New targeted tests added and passing across default, `--hir-refs 8`, and `--hookless`:
  - `paal/hir/tests/test_refcounts.py::test_close_unique_if_nofin_coro_func_subtypes_wrapper_token_zip_soundness`
  - `paal/tests/test_clean.py::{test_vault_schema_dataclasses_are_non_gc_and_pins_adopt_clean,test_preload_workers_zero_sitewords_and_zero_pinned_segments}`
  - `paal/hir/tests/test_m9_bound_calls.py::test_call_bound_coroutines_generators_and_wide_params`
  - `paal/hir/tests/test_attributes.py::test_getattr_hook_specialization_and_soundness`
- Broad verification: 265 tests across `test_clean.py`, `test_refcounts.py`, `test_m9_bound_calls.py`, `test_attributes.py`, `test_direct_entries.py`, `test_pyperf_opts.py`, `test_generators.py`, `test_objects.py`, and `paal/hir/vault/tests/` + 61/61 under `--hir-refs 8` + 15/15 in `test_hookless.py` + `paal.tools.soak --jobs 8 --compile-workers 2 --rounds 2` (24 CPython stdlib test suites, 0 differing).
- Portable baseline prepack bundle rebuilt (`428` artifacts + `1` entry_stubs + `248` ll_stubs, `5.90 MiB` zstd, `load_failures=0`, `preload_skipped=0`).

---

## 4. Next High-ROI Opportunities Surfaced by Post-Change SIGPROF

1. **`tls:__tls_get_addr` (`2.96%` #1 symbol in Django, `2.86%` #3 symbol in FastAPI):** `paal/_rt` is compiled `-fPIC` using General-Dynamic TLS, causing an external PLT/GOT call to `__tls_get_addr` on hot C runtime entry points (`tls_disabled`, `tls_self_no_enqueue`). Switching hot TLS reads to `tstate`-anchored or `-ftls-model=initial-exec` / single-call TLS fetch is a pure ~2-3% win across all apps.
2. **Keep compiler Python modules out of the app process when `--reloc-worker` is active:** Importing `paal.qbe`/`paal.asm`/`paal.hir` on the main process adds ~127k live GC objects (`gc_med` `9.6 ms` CPython vs `36.2 ms` settled PAAL), accounting for ~6.6% of Django's steady-state CPU in `gc_mark_alive_from_roots` / `dict_traverse` / `visit_decref` / `_mi_heap_area_visit_blocks`.
3. **Django `LazyObject.__getattribute__` (`settings.*`) & `super().__getattribute__`:** `LazySettings` accesses `settings.DEBUG` / `settings.LANGUAGE_CODE` / `settings.DEFAULT_CHARSET` hundreds of times per request through `LazyObject.__getattribute__` -> `super().__getattribute__` -> `getattr(val, '_mask_wrapped', True)`.
