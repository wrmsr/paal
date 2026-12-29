# 142 - Protocol-Entry Specialization, Plain `dict` Subclasses in `CONTAINS`/`SUBSCR`, and Frameless `vectorcall_entry`

**Environment:** CPython 3.15.3t free-threading build (`main`, GCC 13.3.0, **plain `-O3` non-PGO/non-LTO** in `/work/git/.venv`), Linux 6.8.0 `x86_64`, AMD Ryzen Threadripper 3960X (24C/48T).
**Commits:** Baseline `f769218c` -> `4e888408` (Track 3C: frameless `vectorcall_entry`) -> `89f98962` (Track 3B: `dict` subclasses & polymorphic `dict` subtypes) -> `34b0344d` (Track 3A: direct/frameless `CallGetter` protocol dispatch & tests) -> `45e618a9` (`--hookless` compatibility in `test_protocol_entries`) -> `646109c7` (deduplicated monitor checks on `vectorcall_entry` frameless path).
**Scope:** Addresses Priority **3** (protocol-entry specialization) from the call-allocation study (`paal-call-allocation.md`), building on `docs/141` (`LOAD_SUPER_ATTR` / `ObjectGetAttr` / `GetAttrDefault`). Bounded `@lru_cache(maxsize=128)` custom-key inlining (e.g. `pydantic` `CallId.__hash__`/`__eq__` inside C `_functools._lru_cache_wrapper`) was intentionally deferred to avoid coupling to CPython's private C LRU cache layout.
**Not measured here:** Full `django:portal` / `django:template` / `fastapi:asgi` application benchmarks and PGO+LTO CPython runs were not measured in this environment (`django`, `fastapi`, and a PGO+LTO 3.15.3t build are not installed here). All numbers below are apples-to-apples micro-benchmarks reproducing the exact patterns sequentially in isolated detached git worktrees on an idle machine.

---

## 1. Benchmark Summary (`f769218c` vs Priority 3 HEAD)

### 1.1 Tracks 3A + 3B: Eval-Hook HIR (`f769218c` vs `45e618a9`)

Measured strictly sequentially in detached git worktrees (`PYTHONDONTWRITEBYTECODE=1`), median of 7 trials × 100,000 operations per trial after warming every outer driver and callee to Tier 2 (`optimizing`, `engine='hir'`, `threshold=2`). In every benchmark below, both the outer caller and protocol callee reached `tier='optimizing'` with `0` deopts at steady state:

| Kernel (Pattern) | Track | Plain 3.15.3t (ns) | Base `f769218c` (ns) | Head `45e618a9` (ns) | Speedup vs Plain | Speedup vs Base | Caller Frameless (base -> head) |
|---|---|---:|---:|---:|---:|---:|---|
| `base_context_mixed` (`BaseContext([dict, ContextDict])[k]`) | 3B + 3A | 384.96 | 179.90 | **59.98** | **6.42x** | **3.00x** | `False` -> **`True`** |
| `custom_ga_only` (`o.magic`, custom `__getattribute__` only) | 3A | 270.71 | 128.85 | **53.56** | **5.05x** | **2.41x** | `False` -> **`True`** |
| `lazy_attr_hit` (Django `LazyObject`/`LazySettings` `s.DEBUG`) | 3A | 548.08 | 140.00 | **65.84** | **8.32x** | **2.13x** | `False` -> **`True`** |
| `base_context_body` (direct `BaseContext.__getitem__` on `[dict, ContextDict]`) | 3B | 384.09 | 121.73 | **59.30** | **6.48x** | **2.05x** | `False` -> **`True`** |
| `base_context_plain` (`PlainBaseContext([dict])[k]`, non-spliced `__getitem__`) | 3A | 329.39 | 111.18 | **57.96** | **5.68x** | **1.92x** | `False` -> **`True`** |
| `non_spliced_property` (`m.count`, non-spliced `@property`) | 3A | 269.87 | 119.07 | **77.37** | **3.49x** | **1.54x** | `False` -> **`True`** |
| `non_spliced_contains` (`'a' in m` / `'z' not in m`, non-spliced `__contains__`) | 3A | 366.22 | 152.89 | **100.36** | **3.65x** | **1.52x** | `False` -> **`True`** |
| `non_spliced_len` (`len(m)`, non-spliced `__len__`) | 3A | 378.80 | 150.98 | **114.75** | **3.30x** | **1.32x** | `True` -> **`True`** |
| `non_spliced_setitem` (`m['c'] = 3`, non-spliced `__setitem__`) | 3A | 358.80 | 142.48 | **119.38** | **3.01x** | **1.19x** | `False` -> **`True`** |

Notes:
- In `base_context_mixed`, Track 3B compiles `BaseContext.__getitem__` itself frameless (`fl: False -> True`) by eliminating its `Leaf CONTAINS_OP` and `Leaf BINARY_OP 26` fallbacks on `[dict, _ContextDict(dict)]`, and Track 3A lets the caller invoke `BaseContext.__getitem__` directly over the frameless protocol ABI (`fl: False -> True`), stacking both wins to **3.00x over `f769218c`** (**6.42x over plain 3.15.3t**).
- In `lazy_attr_hit`, `docs/141` already made `LazyObject.__getattribute__` frameless; Track 3A removes the C `PyObject_GetAttr` -> `slot_tp_getattr_hook` -> `_PyEval_Vector` bridge at the `s.DEBUG` callsite, making the caller frameless too (**2.13x over `f769218c`**, **8.32x over plain 3.15.3t**).
- In the four `_BigMap` (`non_spliced_*`) microbenchmarks, `self.hits += 1` crosses small-int allocation after 256 iterations and shares one mutable `_BigMap` instance across the 7 trials (so `min_ns` was `57.6–62.1 ns` while medians were `77.4–119.4 ns` due to periodic heap-int GC); medians are reported above.

### 1.2 Track 3C: Hookless `vectorcall_entry` (`f769218c` vs `646109c7`)

Measured sequentially in detached git worktrees with `hookless=True`, median of 11 trials after warming callbacks to `tier='optimizing'` with `frameless_offset != None` and `has_vectorcall_entry == True`:

| C-Callback Workload | Plain 3.15.3t (ns) | Base `f769218c` (ns) | Head `646109c7` (ns) | Speedup vs Plain | Speedup vs Base |
|---|---:|---:|---:|---:|---:|
| `reduce_add2` (`functools.reduce(add2, xs)`) | 94.30 | 80.19 | **76.48** | 1.23x | **1.05x** |
| `re_sub_repl` (`re.sub(..., repl_fn, s)`) | 252.64 | 195.33 | **193.27** | 1.31x | **1.01x** |
| `starmap_box_4arg` (`itertools.starmap(sum4, quads)`) | 177.58 | 60.71 | **60.60** | 2.93x | **1.00x** |
| `min_key` (`min(xs, key=key_fn)`) | 119.40 | 47.29 | 47.70 | 2.50x | 0.99x |
| `reduce_box_2arg` (`functools.reduce(pick_max, boxes)`) | 86.52 | 62.02 | 63.46 | 1.36x | 0.98x |
| `dict_custom_key` (`d[Key]` calling `__hash__` + `__eq__`) | 336.53 | 197.21 | 201.12 | 1.67x | 0.98x |

- **Dispatch verification:** `test_hookless_vectorcall_frameless_c_callbacks` verifies `native_calls` delta is **`0/1000`** for both `operator.call(add1, 5)` and `hash(k)` (`__hash__`), confirming 100% frameless dispatch out of `vectorcall_entry` with zero `_PyInterpreterFrame` pushes.
- **Wall-clock interpretation:** Pure C-callback wall-clock delta is parity (`0.98x–1.05x` vs `f769218c`). CPython 3.15t's L1-hot thread datastack frame push in `vectorcall_entry` costs only a few nanoseconds, while the frameless path still pays the `hot_code_state` lookup, `FramelessGuard` release barriers, and C iterator/callback loop overhead. The optimization remains worthwhile as clean hookless infrastructure that avoids `_PyInterpreterFrame` / datastack / stackref churn on C-initiated calls into frameless functions.

---

## 2. Implementation Summary

### 2.1 Track 3C — Frameless Dispatch in Hookless `vectorcall_entry` (`4e888408`, `646109c7`)

- **Shared helper (`paal/_rt/eval.hh`, `paal/_rt/calls.cc`):** Moved `invoke_frameless_raw` inline into `paal/_rt/eval.hh` so `calls.cc` (`hir_dispatch_frameless` / `vectorcall_entry` callers) and `eval.cc` share a single register-passing ABI helper with zero duplicated assembly or calling-convention logic.
- **Fast path (`paal/_rt/eval.cc`):** In hookless `vectorcall_entry`, before allocating a `_PyInterpreterFrame` via `_PyEval_FramePushAndInit`, check for a frameless entry on plain optimized functions (`kwnames == nullptr`, `nargs <= 7`, `co_argcount == nargs`, no `*args`/`**kwargs`/kwonly/cells/freevars/defaults-needed, `eval_breaker == clean_ivers`, inactive monitoring). When eligible, resolve the hot `CodeState`, touch `cold_probe_state == 1` via `reclaim_touch_code_state(vcs)`, and invoke `invoke_frameless_raw` directly. Monitor/breaker checks were deduplicated in `646109c7` so the framed fallback does not re-check them.
- **Tests (`paal/hir/tests/test_hookless.py`):** Added `test_hookless_vectorcall_frameless_c_callbacks` exercising `operator.call`, `sorted(..., key=...)`, `functools.reduce`, `dict[k]` (`__hash__` + `__eq__`), `repr(k)`, exception propagation, and keyword-argument / default-argument fallback paths.

### 2.2 Track 3B — Plain `dict` Subclasses & Polymorphic `dict` Subtypes in `CONTAINS_OP`, `BINARY_OP 26`, and `STORE_SUBSCR` (`89f98962`)

- **Problem:** Django's `BaseContext.__getitem__` loops `for d in reversed(self.dicts): if key in d: return d[key]` where `self.dicts` contains both exact `dict` and `ContextDict(dict)` (which adds a `.context` attribute without overriding `__contains__`, `__getitem__`, `__setitem__`, or `__missing__`). Previously, `builtins.py` required exact `type(d) is dict`, dropping both `CONTAINS_OP` and `BINARY_OP 26` to `Leaf` and disqualifying `BaseContext.__getitem__` from frameless compilation.
- **Plain-`dict` classification & version-set planning (`paal/hir/lifting/subtypes.py`, `paal/hir/ir/ops.py`):**
  - Added `is_plain_dict_subclass(cls, dunder)` walking `cls.__mro__` via `type.__dict__` without running descriptors, verifying `issubclass(cls, dict)`, no override of `dunder` before `dict`, and (for `__getitem__`) no `__missing__` anywhere in the MRO.
  - Added `SubtypeDictPlan` and `plan_subtype_dict(types, dunder)` and extended `collect_subtype_versions` for `kind in ('dict_contains', 'dict_getitem')`. Reusing PAAL's existing `GuardVersionSet` O(1) direct-mapped `uint32_t` version table, Vault `SubtypeTableSpec`, frameless lowering, and guard/hoist passes required **zero new IR ops and zero new `_rt` helpers**.
- **Profiling & zero-probe storm upgrades (`paal/hir/profiling/kinds/receivers.py`, `paal/hir/lowering/guardsink.py`, `paal/hir/runtime/storms.py`):**
  - Added `BINARY_OP 26` (container at stack index `(0,)`) and `CONTAINS_OP` (haystack at `(1,)`) to `Receivers.watches`.
  - Recorded cold container misses on `CONTAINS_OP` / `BINARY_OP 26` into `miss_store['receivers', off]` and merged companion `operand_types` misses in `storms.py` so a monomorphic `dict` site upgrades directly to `GuardVersionSet` when a `dict` subclass arrives, without an extra profiling tier round-trip.
- **Lifting (`paal/hir/lifting/builtins.py`):** Added `_guard_dict_container` emitting `GuardVersionSet(base=dict, kind='dict_contains'|'dict_getitem')` for polymorphic `dict` subtypes and `GuardType` + `class_assumption('plain_dict', kind, dunder)` for monomorphic plain `dict` subclasses across `_subscript_dict`, `_contains_unboxed_int`, `_resolve_contains_kind` (also enabling `KEY_ANY` when keys are polymorphic pure types such as `int`/`str`), and `_store_subscript_dict` (monomorphic plain `dict` subclass with `dict.__setitem__`).
- **Vault validation (`paal/hir/vault/analyzeseed.py`, `paal/hir/vault/validrules.py`):** Added `ClassAttrCheck('plain_dict', ...)` validation calling `is_plain_dict_subclass` so mutating a subclass (e.g., adding `__missing__` or overriding `__getitem__`) rejects stale Vault artifacts cleanly.

### 2.3 Track 3A — Direct & Frameless Protocol-Entry Dispatch via Unified `CallGetter` (`34b0344d`, `45e618a9`)

- **Problem:** Even after `docs/141` made `LazyObject.__getattribute__` frameless and Track 3B made `BaseContext.__getitem__` frameless, every caller site (`s.DEBUG`, `ctx[k]`, `k in m`, `m[k] = v`, `len(m)`, non-spliced `m.prop`) still emitted `Leaf` (or a framed-only `CallGetter` for `@property`), routing through CPython's C protocol wrappers (`PyObject_GetAttr` -> `slot_tp_getattr_hook` -> `PyObject_Vectorcall` -> `_PyEval_Vector`) and forcing callers out of frameless mode.
- **Unified IR extension (`paal/hir/ir/{ops.py,verifyrules.py}`):** Rather than adding new IR ops (keeping `corerules.py` at 64 rules and reusing Vault's `_an_call_getter` `CodeStateSlot` + `ObjSlot` relocations), extended `CallGetter` with:
  - `code_addr: int` (callee `PyCodeObject*` for `emit_frameless_prefix`),
  - `window: tuple[int, ...]` (per-arg ref ownership / lifetime window matching `Call`),
  - `result_kind: str` (`''`, `'push_null'`, `'discard'`, `'bool'`, `'bool_not'`, `'len'`),
  - `getattr_hook: bool` (implements CPython's `slot_tp_getattr_hook` `AttributeError` -> `__getattr__` fallback),
  - `MEETS = True`, `MEETS_W = True`, `SCRATCH = 3`, plus verifier rule `_v_call_getter` (regenerating `_dataclasses.py` and `_matchers_verifyrules.py`).
- **Lifting (`paal/hir/lifting/{plans.py,attributes.py,builtins.py,calls/builtincontainers.py}`):**
  - Added `exact_plain_params(code, nargs)` gating direct protocol dispatch to plain `CO_OPTIMIZED` functions with exact positional arity (no `*args`/`**kwargs`/kwonly/defaults-needed/freevars/generators).
  - **`LOAD_ATTR` (`attributes.py`):** Added `_off_instance_getattribute` for classes overriding `__getattribute__` (both with and without `__getattr__` in MRO), supporting both regular attribute loads and `method_form` (`LOAD_ATTR` with `push_null`, preserving bound-method `NULL | bound_method` vs `LOAD_METHOD` semantics), recording `ClassAttrCheck('dunder', cls, '__getattribute__', flag=has_getattr)` so adding/removing `__getattr__` invalidates cached code and Vault artifacts.
  - **`@property` (`attributes.py`):** Passed `code_addr`, `window`, and `result_kind='push_null'` (for `method_form`) to `CallGetter`, enabling frameless callers & callees for non-spliced properties.
  - **Non-spliced protocol dunders (`builtins.py`, `calls/builtincontainers.py`):** Wired `CallGetter` into non-spliced `BINARY_OP 26` (`__getitem__`, `result_kind=''`), `CONTAINS_OP` (`__contains__`, `result_kind='bool'|'bool_not'`), `STORE_SUBSCR` (`__setitem__`, `result_kind='discard'`), and `len()` (`__len__`, `result_kind='len'`).
- **Runtime & `llpy` support (`paal/_rt/{hir_frames.cc,layout.cc}`, `paal/llpy/{layouts.py,types.py,rtconsts.py,lib/calls.py}`):**
  - Exposed `PyType.tp_descr_get` (`type_descr_get_offset`) and `PyNumber_AsSsize_t`, `STR_GETATTR_ADDR`, `ERR_LEN_NEG_ADDR`, `OVERFLOW_ERROR_ADDR`.
  - Extended `hir_finish_pushed` / `hir_frameless_finish` (`hir_frames.cc`) with four result-postprocessing bits: `HIR_BOOL_RESULT` (`1<<31`), `HIR_BOOL_NOT_RESULT` (`1<<32`), `HIR_LEN_RESULT` (`1<<33`), and `HIR_GETATTR_HOOK` (`1<<34`), plus static `getattr_hook_fallback` (decodes `EXTENDED_ARG` + `LOAD_ATTR` oparg from the resumed bytecode offset, looks up `_PyType_LookupRef(tp, &_Py_ID(__getattr__))`, binds `tp_descr_get` for descriptor `__getattr__` such as `@staticmethod`/custom descriptors, and invokes with `(name,)` without re-entering `__getattribute__`). Runtime helper count remains **`30/30`**.
  - Added pure-`llpy` cross-arch stubs (`amd64` + `arm64`): `ll_getattr_hook_fallback`, `ll_call_dunder`, `ll_result_to_bool`, and `ll_validate_len_ref` (raising `ValueError("__len__() should return >= 0")` or `OverflowError` matching CPython's `PyObject_Size`).
- **Frameless & framed lowering (`paal/hir/lowering/{framelessrules.py,framelessplan.py,callframeless.py,calls.py,mirlowering.py}`):**
  - Removed `CallGetter` from `_DISALLOWED_FRAMELESS_OPS`, added `_fa_call_getter` (regenerating `_matchers_framelessrules.py`), and registered `CallGetter` in `_SIDE_EFFECT_OPS`, `_NON_LEAF_ABORT_OPS`, `waiting_state_addrs`, and `tcs_home`.
  - Upgraded `call_getter` with `emit_frameless_prefix` direct register-passing dispatch, `post_process_getter` (`mir.meet` / `mir.meet_w`) for `bool`/`bool_not`/`len`/`discard`/`push_null`, `FRAMELESS_RESUME` flags + `getattr_hook` exception-intercept path, and cold `ll_call_dunder` fallback.
- **Vault soundness (`paal/hir/vault/validrules.py`):** Validated `has_getattr == rec.flag` on `ClassAttrCheck('dunder', cls, '__getattribute__')`.

---

## 3. Verification

- **`make fgc`:** Exit code `0` — `0` errors across `1,304` source files (`fixdocstrings`, `ruff`, `dataclasses`, `hir.matching`, `manifests`, `gitgenerated` 46/46 `[unchanged]`, `flake8`, `mypy`).
- **C++ runtime & invariants:**
  - `make build` clean; `len(_rt.get_helper_addrs()) == 30 <= 30`.
  - Darwin cross-platform syntax check (`g++ -std=c++20 -DPy_BUILD_CORE -D_GNU_SOURCE -U__linux__ -Wall -Wextra -Wno-unused-parameter -Werror -fsyntax-only`) passed cleanly on `paal/_rt/{eval.cc,calls.cc,hir_frames.cc,layout.cc}`.
- **New & targeted tests:**
  - `paal/hir/tests/test_protocol_entries.py --hir-refs 8`: **7/7 passed** (0 refcount leaks across forced-leave `check()`, 11 Vault compile+materialize round-trips, 22 cross-arch `amd64` + `arm64` codegens, and both Vault soundness rejections: adding `__getattr__` to `_CustomGAOnly` and adding `__missing__` to `_ContextDict`).
  - `paal/hir/tests/test_protocol_entries.py --hookless`: **7/7 passed**.
  - `paal/llpy/tests/test_llpy.py` (including `test_all_registered_stubs_assemble_cross_arch_via_text` on `amd64` + `arm64`): **21 passed**, 1 skipped.
  - `paal/hir/tests/{test_generic,test_inlined_callouts,test_attributes,test_own_values,test_direct_entries,test_hookless}.py`, `paal/hir/vault/tests/{test_lazy_compiler,test_modern}.py`, `paal/hir/matching/tests/test_tree.py`: **149/149 passed** (plus `test_hookless.py` re-verified after `646109c7`).
- **Full pytest suites:**
  - `.venv/bin/pytest -q --skip-backends -n 32`: **3,064 passed**, 6 skipped, 1 xfailed, 1 pre-existing timing flake (`paal/tests/test_inline_cold.py::test_references_are_balanced`: `+1` refcount on `checks` over 200 iters from background-compile pinning; passed 3/4 standalone runs, unrelated to Priority 3).
  - `.venv/bin/pytest -q --hookless -n 16 paal/tests`: **678/678 passed** (including fuzzers and `bench_real`).
- **CPython stdlib differential soak (`paal.tools.soak --engine hir --direct-entries`):**
  - Quick 24-module suite: **23/24 matched plain CPython** (`test_descr`, `test_dict`, `test_collections`, `test_abc`, `test_functools`, `test_enum`, `test_json`, `test_argparse`, etc.); the sole diff (`test_dataclasses` with `0 optimizing` compiles, a circular-import flake when `test_dataclasses` pops `typing` during background compilation) passed **`0 differing` (`285 tests x3, 164 optimizing`)** on standalone re-run alongside `test_builtin` (`159 tests x3`, `0 differing`) and `test_super` (`40 tests x3`, `0 differing`).
  - `--hookless` targeted soak: `test_super`, `test_abc`, `test_dict`, `test_descr`, `test_functools`, `test_collections` — **6/6 passed with `0 differing`** (`test_builtin` exhibited 1 known compile-thread interaction where `TestBreakpoint.test_envar_good_path_builtin` globally monkey-patches `builtins.int` while the compiler thread invokes `int()`).
