# 141 — `LOAD_SUPER_ATTR` / `object.__getattribute__`, 3-Arg `getattr` with `ATTR_ABSENT` + Lazy-Dict Probing, and Thin Vault Loader (`lazy_compiler`)

**Environment:** CPython 3.15.3t free-threaded (PGO+LTO, GCC 13.3.0), Linux 6.8.0 x86_64, AMD Ryzen Threadripper 3960X (24C/48T), pinned to 4 logical CPUs (`--cpu-mask 8-11`, `--workers 3`, parallelism `<= 20` vcores).
**Benchmark configuration:** Modern portable baseline Vault prepack (`use_bundled=True`, `preload_self=True`, `adaptive_self=False` — dynamic self-accel off) with background subprocess compiler workers (`--reloc-worker`, `worker_preload_cache=True`, `lazy_compiler=None` resolving to `True`).

---

## 1. Summary of Results

### Application Suite (`x/bench/apps`, `--cpu-mask 8-11`, `--workers 3 --reloc-worker --require-preload`)

| Workload | Metric | Wave 1 (`docs/139`) | Wave 2 (this commit) | Delta |
|---|---|---:|---:|---:|
| **`django:template`** | Paired steady-state (8 reps) | `1.458×` `[1.447, 1.463]` (`37.36 -> 25.60 ms`) | **`1.482×`** `[1.478, 1.489]` (`36.78 -> 24.79 ms`, 8/8 wins) | **`+2.4` pp (`-3.2%` JIT ms)** |
| **`django:template`** | Cold idle / CPU / 30s work | — | **`5.34s` / `9.75s` / `133.1%`** (`260.8 ms` install, `0` uncacheable) | — |
| **`django:portal`** | Paired steady-state (10 reps) | `1.120×` `[1.117, 1.162]` (`8.48 -> 7.62 ms`) | **`1.126×`** `[1.109, 1.144]` (`8.51 -> 7.47 ms`, 10/10 wins) | **`-2.0%` JIT ms (`-0.15 ms`)** |
| **`django:portal`** | Cold idle / CPU / 30s work | `27.38s` / `69.05s` / `90.5%` | **`26.74s` / `68.54s` / `91.9%`** (`273.8 ms` install) | **`-0.64s` idle, `+1.4` pp work** |
| **`django:portal`** | Restart 30s work | `102.0%` | **`108.0%`** (`4.29s` idle, `272.2 ms` install, `327/351` hits) | **`+6.0` pp work** |
| **`fastapi:asgi`** | Paired steady-state (10 reps) | `1.372×` `[1.368, 1.384]` (`3.01 -> 2.19 ms`) | **`1.373×`** `[1.372, 1.377]` (`2.94 -> 2.14 ms`, 10/10 wins) | **`-2.3%` JIT ms** |
| **`fastapi:asgi`** | Cold idle / CPU / 30s work | `22.23s` / — / `107.8%` | **`16.29s` / `43.58s` / `115.9%`** (`264.7 ms` install) | **`-26.7%` idle (`-5.94s`), `+8.1` pp work** |
| **`fastapi:asgi`** | Restart 30s work | `121.6%` | **`129.9%`** (`2.27s` idle, `261.1 ms` install, `195/211` hits) | **`+8.3` pp work** |
| **`mixed`** | Paired steady-state (8 reps) | `1.995×` `[1.985, 2.011]` (`37.57 -> 18.80 ms`) | **`1.990×`** `[1.986, 2.008]` (`37.63 -> 18.86 ms`, 8/8 wins) | parity |
| **`fastapi:http`** | Paired steady-state (8 reps) | `1.324×` `[1.292, 1.375]` | **`1.359×`** `[1.317, 1.389]` (8/8 wins) | **`+3.5` pp** |

### Thin Vault Boot Footprint (`use_bundled=True`, `preload_self=True`, `use_reloc_worker=True`, `compile_workers=3`, `read_only=True`)

Measured in fresh subprocesses (`lazy_compiler=True` vs `lazy_compiler=False`) against the rebuilt portable baseline bundle (`434` artifacts + `1` `entry_stubs` + `253` `ll_stubs`, `5.82 MiB` zstd):

| Metric | `lazy_compiler=False` | `lazy_compiler=True` (default when `use_reloc_worker=True`) | Delta |
|---|---:|---:|---:|
| **`paal.install()` wall (app benchmarks)** | ~`1,290 ms` (standalone) | **`261–274 ms`** (`django:portal`, `fastapi:asgi`, `django:template`) | **`~4.7×` faster boot** |
| **Live GC objects (`gc.get_objects()`)** | `139,844` (`+132,694`) | **`53,003` (`+45,853`)** | **`-86,841` objects (`-62.1%`)** |
| **Peak RSS (`ru_maxrss`)** | `116.9 MiB` | **`56.9 MiB`** | **`-60.0 MiB` (`-51.3%`)** |
| **Loaded `paal.*` modules** | `475` | **`144`** | **`-331` modules** |
| **Loaded heavy compiler modules** | `195` (`qbe`, `asm`, `mir`, `llpy.lib`, `hir.ir`, `hir.passes`, ...) | **`0`** | **Zero compiler modules** |
| **`gc.collect()` median pause** | `22.08 ms` (quiet) / `41.48 ms` (loaded) | **`4.72 ms` (quiet) / `18.79 ms` (loaded)** | **`2.2–4.7×` faster GC** |
| **Vault self-bootstrapped funcs** | `47` (`stubs_from_cache=1`) | **`46`** (`stubs_from_cache=1`, `compiler_deferred=1`) | Native Vault loader active |

### SIGPROF Notes

- **`django:portal`:** `LazyObject.__getattribute__` compiles frameless (`ObjectGetAttr` + `GetAttrDefault`, `0` `LOAD_SUPER_ATTR`, `0` deopts) and drops completely out of the SIGPROF profile (`0` samples for `LazyObject.__getattribute__`, `_PySuper_Lookup`, `ll_object_getattribute_fast`, and `ll_getattr3_fast`). `py:_PyObject_GenericGetAttrWithDict` drops to `1.02%` (`0.078/rnd`) and `py:_PyType_LookupStackRefAndVersion` to `2.17%` (`0.164/rnd`).
- **`django:template`:** `FilterExpression.resolve` executes 30,000 3-arg `getattr(func, ..., False)` calls per render on `PyFunction_Type` filter functions whose `func.__dict__` is materialized (`@register.filter(is_safe=True)`). Adding lock-free `ll_load_dict_at_offset` inside `_getattr3_eval` turned a `27.71 ms` (`1.356×`) cold-fallback regression into `24.79 ms` (`1.482×`, `-3.2%` vs Wave 1), with `ll_getattr3_fast` at `1.29%` and `ll_load_dict_at_offset` at `0.87%`.
- **Remaining GC hotspot on warm restarts with uncacheable app closures:** In `django:portal` (`327/351` hits, `24` misses) and `fastapi:asgi` (`195/211` hits, `16` misses), the ~16–24 dynamically created uncacheable closures miss Vault on restart and trigger `_ensure_compiler_loaded()`, pulling compiler modules back into the app process (leaving `dict_traverse` `1.90%` + `gc_mark_alive_from_roots` `1.47%` + `_mi_heap_area_visit_blocks` `1.30%` on `django:portal`). Making those closures cacheable or compiling small read-only restart misses out-of-process is the clear next step to preserve the thin `-87k` GC footprint past restart misses.

---

## 2. Three Optimization Tracks

### Track A — `LOAD_SUPER_ATTR` on Custom-`__getattribute__` Classes & `ObjectGetAttr` (`object.__getattribute__`)

**Diagnosis:** `django.utils.functional.LazyObject.__getattribute__` (backing `settings.DEBUG`, `settings.LANGUAGE_CODE`, `request.user`, etc.) calls `super().__getattribute__(name)` and `getattr(value, '_mask_wrapped', True)` on every access. All four `plan_super*` planners in `paal/hir/lifting/plans.py` previously rejected any class overriding `__getattribute__`, and `is_dispatchable_callable` in `paal/hir/lifting/inlining/polymorphic.py` rejected `types.WrapperDescriptorType` (`object.__getattribute__`), leaving `LOAD_SUPER_ATTR` completely unspecialized on `LazyObject`, `LazySettings`, and `SimpleLazyObject`.

**Soundness invariant:** CPython's `_LOAD_SUPER_ATTR_METHOD` checks `tp_getattro == PyObject_GenericGetAttr` mainly to reject `PyType_Type` (`@classmethod` where `self` is a `type`) and dynamic proxy types. Our `plan_super*` planners already verify `not issubclass(cls, type)`, `owner in cls.__mro__`, `name != '__class__'`, and `Py_TPFLAGS_METHOD_DESCRIPTOR` under a type-version guard, which is strictly sufficient even when `cls` overrides `__getattribute__`.

**Changes:**
- **`paal/_rt/{plans.hh,plans.cc,layout.cc}`:** Added `plan_attr_site_ex(tp, name, flags, out_w1, out_w2)` with `PLAN_ATTR_DIRECT_GENERIC` (bypasses `tp_getattro`, matching `object.__getattribute__` / `PyObject_GenericGetAttr` semantics directly) and `PLAN_ATTR_REQUIRE_IMMORTAL_NAME` (ensures cached `name` pointer stays valid forever without GC pinning). Helper count remains `30/30`.
- **`paal/llpy/{types.py,lib/calls.py}`:** Added `PyObject_GenericGetAttr` C signature and lock-free 8-slot × 4-word (`SiteWords(33)`) per-site `(tp_version_tag, immortal_name)` cache `ll_object_getattribute_fast` with 4-way linear probing (caches on hit only so unset attributes never poison the site with `ATTR_DICT`).
- **`paal/hir/lifting/plans.py` & `paal/hir/lifting/inlining/polymorphic.py`:** Removed the `cls.__getattribute__ is not object.__getattribute__` rejection from `plan_super*`, added `name == '__class__'` guard, and admitted `types.WrapperDescriptorType` in `is_dispatchable_callable` (non-kw calls) so polymorphic `super().__getattribute__` collapses `Phi(Const(object.__getattribute__), ...)` directly to `Const(object.__getattribute__)`.
- **`paal/hir/ir/{ops.py,optraits.py}`, `paal/hir/lifting/calls/{builtincontainers.py,methodrules.py,builtinrules.py,builtinops.py}`, `paal/hir/lowering/{fields.py,corerules.py,depsplan.py,framelessrules.py}`:** Added `ObjectGetAttr` HIR op (handling both `super().__getattribute__(name)` 1-arg method calls and direct `object.__getattribute__(obj, name)` 2-arg calls) with frameless fast-path support (`emit_resume_exit` on miss) and framed cold-side-call `PyObject_GenericGetAttr` fallback.

---

### Track B — 3-Arg `builtins.getattr(obj, const_name, default)` with `ATTR_ABSENT` & Lock-Free Lazy-Dict Probing

**Diagnosis:** 3-arg `getattr(obj, 'const_name', default)` appears throughout Django (`LazyObject.__getattribute__`, `FilterExpression.resolve`, `Variable._resolve_lookup`) and FastAPI, overwhelmingly hitting absent attributes (e.g., `getattr(val, '_mask_wrapped', True)` or `getattr(func, 'expects_localtime', False)`).

**Changes:**
- **`paal/_rt/{plans.hh,plans.cc,layout.cc}`:** Added `ATTR_ABSENT = 5`, `ATTR_ABSENT_LAZY_DICT_BIT = 1 << 16`, and `PLAN_ATTR_ALLOW_ABSENT` in `plan_attr_site_ex`. Strictly requires `tp->tp_getattro == PyObject_GenericGetAttr` (never `slot_tp_getattr_hook` / `__getattr__` classes!) and `_PyType_LookupRef(tp, name) == NULL`:
  - No-dict classes (`tp_dictoffset == 0`, not managed-dict): unconditional `ATTR_ABSENT` under `tp_version_tag`.
  - Inline-values managed-heap classes: `ATTR_ABSENT` guarded by `valid_off` + `ht_cached_keys->dk_version`, falling back to `ll_load_managed_dict` if overflowed.
  - Lazy-dict types (`tp_dictoffset > 0`, e.g., `PyFunction_Type`, `PyModule_Type`): `ATTR_ABSENT | ATTR_ABSENT_LAZY_DICT_BIT` with `dict_off = tp_dictoffset`.
- **`paal/llpy/lib/{attrs.py,calls.py}`:**
  - Added lock-free `@mir_fn ll_load_dict_at_offset(owner, off, name, fallback, tid)` using `atomic_load_ptr_acquire` + `sr_try_new_compare_strong` + `dict_probe_dispatch(KEY_STR, ...)` to probe materialized `tp_dictoffset > 0` instance dicts (such as `@register.filter(is_safe=True)` function dicts in `django:template`) without locking or cold frame materialization.
  - Added `ll_getattr3_fast` (`SiteWords(25)`, 8-slot × 3-word 4-way probe covering `ATTR_INLINE`/`ATTR_SLOT`/`ATTR_CLASS`/`ATTR_DICT`/`ATTR_ABSENT`) and `ll_getattr3_slow` (`PyObject_GetOptionalAttr`).
- **`paal/hir/ir/{ops.py,optraits.py}`, `paal/hir/lifting/calls/{builtincontainers.py,builtinrules.py,builtinops.py}`, `paal/hir/lowering/{fields.py,corerules.py,depsplan.py,framelessrules.py}`, `paal/hir/vault/analyzerules.py`:** Added `GetAttrDefault` HIR op with frameless fast path, framed cold `ll_getattr3_slow` fallback, and Vault `op.attr` pin registration.

---

### Track C — Thin Vault Loader & `lazy_compiler: bool | None = None`

**Diagnosis:** Importing `paal.hir.vault` previously dragged in the entire compiler stack (`paal.qbe`, `paal.asm`, `paal.mir`, `paal.llpy.lib`, `paal.hir.ir`, `paal.hir.passes`, `paal.hir.lifting.lifter`, `paal.hir.lowering.entries`, `paal.hir.runtime.compiling`, `paal.hir.vault.reloc`, `paal.hir.matching.{codegen,tree,fusions}`) — `475` `paal.*` modules and `+132,694` live GC objects — adding `~1.0 s` to `paal.install()`, `+60 MiB` RSS, and `~17–25 ms` to every full `gc.collect()`.

**Constraint respected:** `paal/utils/dataclasses` was not modified (`git diff paal/utils/dataclasses` is empty).

**Changes:**
- **`paal/config.py` & `paal/hir/vault/engine.py`:** Added `lazy_compiler: bool | None = None` and `effective_lazy_compiler` property on both `VaultConfig` and `CacheConfig`, defaulting to `bool(use_reloc_worker)` when `None`. When active, `preload_on_install` warms only Vault's load-path matchers (`warm_vault_loader`), bootstraps `paal.hir.vault` from the bundle/cache, sets `res['compiler_deferred'] = 1`, and defers importing/warming/preloading compiler packages until the first Vault cache miss via `_ensure_compiler_loaded()` (always importing compiler modules on `CleanRunner` via `ensure_compiling_imported(runtime)` to preserve zero scratch-segment leaks).
- **Zero-compiler leaf splits:**
  - `paal/hir/lowering/entrymeta.py`: `Stubs`, `_STUBS`, `_STUBS_LOCK`, `Layout`, `layout()`, `has_direct_entry()`, `OOM_MESSAGE`, stub name constants.
  - `paal/hir/lowering/deoptformat.py`: `DEOPT_MAGIC`, `DEOPT_VERSION`, structs, `materialize_deopt_raw_words`.
  - `paal/hir/profiling/tags.py`: probe name strings and word sentinels.
  - `paal/llpy/rtconsts.py`: zero-dependency leaf holding the 89 runtime constant & ctypes cache table addresses shared by `paal.llpy.lib` and `paal.hir.vault.reloccommon`, eliminating `mod_const:paal.llpy.lib.*` imports on warm Vault restarts (`+8,061` GC objects saved).
- **Lazy package exports & deferred compiler imports:** Converted `paal/hir/vault/__init__.py`, `paal/hir/matching/__init__.py`, `paal/llpy/__init__.py`, and `paal/mir/__init__.py` to lazy `__getattr__` + `__dir__`; severed `paal/hir/matching/{patterns,rules,runtime}.py` top-level `paal.hir.ir` / `codegen` / `tree` imports; split `paal/hir/vault/warmup.py` into `warm_vault_loader` and `warm_vault_compiler`; added thin zero-`llpy`-import `LL_STUB` loading in `paal/hir/vault/stubs_cache.py` (`_VAULT_LL_MEMS` + direct `dlsym` for non-`ll_*` symbols); wired `--lazy-compiler` / `--no-lazy-compiler` and fixed missing worker flag forwarding in `x/bench/apps/{types,cli,warmup,paired}.py`.

---

## 3. Verification

- **`make fgc`:** Exit 0 — `0` issues across `1,300` source files (`fixdocstrings`, `ruff`, `dataclasses gen`, `hir.matching gen`, `manifests gen`, `gitgenerated`, `flake8`, `mypy`).
- **Invariants:** `len(_rt.get_helper_addrs()) == 30 <= 30`; `git diff paal/utils/dataclasses` empty; `c++ -std=c++20 -O2 -U__linux__ -Werror -fsyntax-only` clean on `paal/_rt/plans.cc` and `paal/_rt/layout.cc`.
- **New tests added and passing (including `--hir-refs 8`):**
  - `paal/hir/tests/test_super.py::test_super_and_object_getattribute_on_custom_getattribute_classes`
  - `paal/hir/tests/test_attributes.py::test_getattr3_default_and_attr_absent_cache`
  - `paal/hir/vault/tests/test_lazy_compiler.py::{test_lazy_compiler_config_defaults_and_overrides,test_lazy_package_reexports,test_warm_vault_restart_keeps_compiler_unloaded_and_misses_load_lazily}`
- **Broad test & soak runs (`<= 20` vcores):**
  - 342 tests across `test_super`, `test_attributes`, `test_refcounts`, `test_tiers`, `test_hints`, `test_polymorphic`, `test_m9_bound_calls`, `test_pyperf_opts`, `test_direct_entries`, `test_hookless`, `test_independence`, `test_clean` (all 5 modes including `hir-workers`, `vault`, `hookless-vault`, `self-accel-vault` — zero scratch leaks / zero freelist contamination), `paal/llpy/tests/`, `paal/hir/matching/tests/`, `paal/hir/vault/tests/`, and `x/bench/apps/tests/`.
  - `paal.tools.soak --jobs 6 --compile-workers 1 --direct-entries`: 24 default CPython stdlib modules (`0` differing, `2` known) + `test.test_super` & `test.test_builtin` (`0` differing).
- **Portable baseline bundle rebuilt:** `434` artifacts + `1` `entry_stubs` + `253` `ll_stubs` (`90.7%` compiler self-time bundled, `caps=baseline`, `5.82 MiB` zstd).
