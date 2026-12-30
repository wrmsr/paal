# 143 - Six-Hour Stress, Soak, Fuzz, ASan+UBSan, and Benchmark Session

> **Session Window:** `2026-12-29T22:36Z` to `2026-12-30T04:36Z` (6-hour timebox)
> **Starting Commit:** `e07c9147` (`2026-12-29T22:33:28Z`)
> **Host:** Linux `amd64`, CPython `3.15.3t` (`--disable-gil`), parallelism capped at `<= 20` vcores (shared host)
> **Status:** In Progress (live running log)

---

## 0. Session Focus — Six Big-Ticket Post-`docs/130` Areas

Since the last major stress-testing and fuzzer-expansion sessions (`docs/127`, `docs/130`), `paal` landed a rapid series
of high-impact changes (`docs/131`–`docs/142` plus `0d88f81b`–`e07c9147`):

1. **Protocol-entry direct/frameless dispatch & plain `dict` subclasses (`docs/142`, `cb82a762`):** `CallGetter` for
   custom `__getattribute__` + pre-call `__getattr__` hook (`getattr_addr`), `@property`, `__getitem__`, `__contains__`,
   `__setitem__`, `__len__` (`PyNumber_Index`), `FRAMELESS_POST_POP_SHIFT` in `hir_frames.cc`, hookless
   `vectorcall_entry` frameless C callbacks, and polymorphic `dict` subtypes (`GuardVersionSet` + full-MRO
   `__missing__`).
2. **`VirtualFunc`, generalized `<genexpr>` fusion, `**kw` `VirtualTuple`, and `ll_issubclass` tuple-ABC caching
   (`docs/140`, `cb82a762`):** `VirtualFunc` / `MakeFunction` / `OP_MAT_FUNC`, `__builtins__` capture before clobbers,
   multi-stage `<genexpr>` fusion (`VirtualTuple`, `ForIter(viter=VirtualDictIter)`, `itertools.chain` view elision,
   1/2-arg `next`), bit-exact Neumaier compensated float `sum` fusion, and tuple-ABC `issubclass` caching.
3. **`LOAD_SUPER_ATTR` / `ObjectGetAttr`, 3-arg `GetAttrDefault` (`ATTR_ABSENT` + lazy-dict probing), `__getattr__`-hook
   specialization, quiet `OP_XCLOSE` deallocs, and wide `CallBound` coroutines (`docs/139`, `docs/141`):**
   `plan_attr_site_ex`, `ll_object_getattribute_fast`, `ll_getattr3_fast`, `ll_load_dict_at_offset`,
   `ll_close_func_if_nofin`, finished coroutine / `dict`-subclass / `str`-subclass / `zip` / `ContextToken` quiet
   teardown, and up to 24-param `CallBound(is_generator=True)`.
4. **Thin Vault loader (`lazy_compiler`), `qbe/lite` + `asm/lite` + `asm/arm64/lite`, worker `MirStage` offloading,
   `ins_memos` cross-function QBE memo reuse, and portable `cpu_caps` Vault (`docs/135`–`docs/138`, `docs/141`,
   `0d88f81b`, `8cbf87bc`, `06f82129`, `e07c9147`).**
5. **`MemoryModel` (`strict` vs `relaxed`) & Roadmap S1–M6 optimizations (`docs/130`, `docs/131`, `docs/132`):**
   strict/relaxed heap visibility, hookless monitoring, QSBR/locked lists, native generators, PEA widening, and
   zero-overhead caught exceptions.
6. **Whole-codebase soundness** under free-threaded concurrency, live 4-layer ASan + `_rt` UBSan, OOM fault injection,
   malformed bytecode, Vault reload/reclaim/self-accel combos, and cross-arch (`amd64` + `arm64`).

---

## 1. Wave 0 — Baseline Health & Quiet-Box Benchmarks (`e07c9147`)

Completed `22:36Z`–`23:18Z` (`41m`) on an otherwise quiet machine (`<= 4` vcores during benchmarks):

- **Static & platform checks:**
  - `make check` (`flake8`, `ruff`, `mypy`): **0 issues** across 1,315 files.
  - `_rt.get_build_info()`: CPython `3.15.3t` (`py_gil_disabled=True`, `amd64` Linux), `len(_rt.get_helper_addrs()) == 30 <= 30`.
  - Darwin C++ compile check (`-std=c++20 -DPy_BUILD_CORE -D_GNU_SOURCE -U__linux__ -Wall -Wextra -Wno-unused-parameter -Werror -fsyntax-only paal/_rt/*.cc`): **PASS** on both `g++` and `clang++`.
- **Quiet `hirbench` baselines (ratios `< 1.00x` faster than ceval):**
  - `glue`: `attr_sum` `0.35x`/`0.25x`, `method_sum` `0.17x`/`0.15x`, `filter_map` `0.26x`/`0.22x`, `slots_dot` `0.17x`/`0.17x`, `bimorphic` `0.09x`/`0.09x`, `dict_get` `0.44x`/`0.44x`, `call_chain` `0.01x`/`0.01x` (`hir direct` / `hir no hook`).
  - `glue2`: `make_objects` `0.33x`/`0.33x`, `kw_calls` `0.03x`/`0.02x`, `fstrings` `0.31x`/`0.29x`, `dict_items` `0.22x`/`0.22x`, `type_checks` `0.12x`/`0.12x`, `abc_checks` `0.04x`/`0.04x`, `gen_pipeline` `0.66x`/`0.78x`, `await_chain` `0.25x`/`0.28x`, `try_except` `0.25x`/`0.22x`, `str_methods` `0.59x`/`0.59x`, `attr_update` `0.57x`/`0.88x`.
  - `game`: `nbody` `0.19x`/`0.19x`, `fannkuch` `0.17x`/`0.16x`, `spectral_norm` `0.03x`/`0.03x`, `binary_trees` `0.28x`/`0.31x`, `fasta` `0.60x`/`0.60x`, `mandelbrot` `0.05x`/`0.05x`, `ray_dc` `0.08x`/`0.16x`, `ray_nt` `0.17x`/`0.18x`, `records` `0.24x`/`0.25x`, `scheduler` `0.41x`/`0.44x`.
  - `numeric`: `int_loop` `0.02x`/`0.01x`, `float_loop` `0.03x`/`0.02x`, `poly_chain` `0.03x`/`0.02x`, `float_accum` `0.03x`/`0.03x`, `nested_loop` `0.02x`/`0.02x`, `counter_loop` `0.02x`/`0.02x`, `method_loop` `0.02x`/`0.05x`.
  - `real` (18 workloads): `http_ping` `0.57x`/`0.61x`, `marshal` `0.58x`/`0.52x`, `json_stream` `0.52x`/`0.53x`, `sql_render` `0.44x`/`0.46x`, `http_sha1` `0.89x`/`0.95x`, `dataclasses` `0.45x`/`0.60x`, `docwrap` `0.70x`/`0.73x`, `abnf` `0.67x`/`0.72x`, `jmespath` `0.71x`/`0.72x`, `jq` `0.43x`/`0.44x`, `btreeseq` `0.36x`/`0.46x`, `btreemap` `0.27x`/`0.29x`, `cbor` `0.50x`/`0.53x`, `goyaml` `0.33x`/`0.36x`, `reflect` `0.43x`/`0.44x`, `minitui_pdcmark` `0.34x`/`0.50x`, `minitui` `0.25x`/`0.35x`, `qr` `0.45x`/`0.46x`.
- **`bench_qbe` (`--one-process --repeat 2`, amd64):** 43 cases, 189,867 IL lines, 726,207 code bytes in **14.221s** (`0.075 ms/line`).
- **`paal.gc.bench --section collect`:** `paal_ast_corpus` **14.7x** STW speedup (`445.82 -> 30.36 ms`), `doctree_slots_250k` **5.1x** (`34.02 -> 6.72 ms`), `doctree_250k` **4.4x** (`43.88 -> 9.94 ms`), `json_records` **4.0x** (`15.61 -> 3.95 ms`), `mixed_cycles` **1.8x** (`26.33 -> 14.38 ms`), 0 objects left across all 16 workloads.
- **`x.bench.apps paired` (`--reps 4 --no-sampler --workers 3 --reloc-worker --cpu-mask 8-11`, py / jit speedup, larger is faster):**
  - `django:portal`: **1.174x** `[1.163, 1.180]` (4/4 wins, `8.49 -> 7.23 ms`)
  - `django:template`: **2.151x** `[2.142, 2.160]` (4/4 wins, `37.03 -> 17.22 ms`)
  - `fastapi:asgi`: **1.371x** `[1.364, 1.376]` (4/4 wins, `2.99 -> 2.19 ms`)
  - `mixed`: **1.984x** `[1.934, 1.990]` (4/4 wins, `37.60 -> 18.95 ms`)

---

## 2. Wave 1 — Fuzzer Cruelty Expansion & Full Pytest Matrix

Completed `23:18Z`–`00:01Z` (`43m`):

- **Cruel fuzzer expansions (all Darwin-safe / gracefully auto-disabling):**
  - 4 new compositional synthetic profiles in [paal/tests/fuzz/synthgen.py](file:///work/git/paal/tests/fuzz/synthgen.py)
    (`synth_protocol_lifetimes`, `synth_virtualfunc_genexpr`, `synth_super_getattr3_xclose`,
    `synth_strict_relaxed_races`; total 8 compositional profiles).
  - 4 new targeted AST transforms in [paal/tests/fuzz/asttransforms.py](file:///work/git/paal/tests/fuzz/asttransforms.py)
    (`protocol_temp_lifetime_trap`, `virtual_func_builtins_swap_trap`, `compensated_float_sum_genexpr_trap`,
    `getattr3_lazy_dict_and_super_trap`; total 24 transforms).
  - 2 new long-lived session polluters in [paal/tests/fuzz/session.py](file:///work/git/paal/tests/fuzz/session.py)
    (`protocol_getattr_polluter`, `xclose_coro_func_churn`; total 8 polluters).
  - 2 new built-in engine modes in [paal/tests/fuzz/models.py](file:///work/git/paal/tests/fuzz/models.py),
    [taps.py](file:///work/git/paal/tests/fuzz/taps.py), and [cli.py](file:///work/git/paal/tests/fuzz/cli.py):
    `hir-reloc-worker` (2-process Vault + `use_reloc_worker=True`, `lazy_compiler=True`, `compile_workers=2`) and
    `hir-relaxed` (`memory_model='relaxed'`).
  - Unit & differential test coverage added in [test_expansions.py](file:///work/git/paal/tests/fuzz/tests/test_expansions.py)
    and [test_advanced.py](file:///work/git/paal/tests/fuzz/tests/test_advanced.py).
- **Verification matrix (`<= 16` vcores):**
  - `make fgc`: **PASS** (0 issues across 1,315 files; 47 generated files `[unchanged]`).
  - `pytest -n 16 paal/tests/fuzz/tests`: **76 passed** (`3m08s`).
  - `pytest --skip-backends -n 16 -q`: **3,079 passed, 6 skipped, 1 xfailed, 214 subtests passed** (`19m07s`).
  - `pytest --hookless -n 16 paal/tests -q`: **684 passed, 29 skipped** (`8m57s`).
  - `pytest -n 16 --hir-refs 8` (10 big-ticket HIR test suites): **147 passed** (`5m27s`, 0 refcount leaks).
  - `x/selfcompile.py --arch both --jobs 16`: **19,781 code objects | 19,773 compiled (100.0%) | 8 refused | 0 errors**
    across `amd64` and `arm64` (`296.10s`).

---

## 3. Wave 2 — Differential Stdlib, Vault, Worker, & Reclaim Soaks

*(Pending)*

---

## 4. Wave 3 — Live 4-Layer ASan + `_rt` UBSan, OOM Fault Injection, & Atomic/TSan Audit

*(Pending)*

---

## 5. Wave 4 — Sustained Multi-Mode, Session, & Concurrency Fuzzing

*(Pending)*

---

## 6. Wave 5 — Final Benchmarks, Invariant Gates, & Summary

*(Pending)*

---

## 7. Bugs Found & Fixed During Session

### Bug #1 (High — Heap-Use-After-Free): `deps_watch_global` dangling `&b->valid` pointer on partial `builtins` registration failure
- **Location:** [paal/_rt/watches.cc](file:///work/git/paal/_rt/watches.cc#L739-L832) (`deps_watch_global`)
- **Discovery:** Static C++ concurrency/lifetime audit during Wave 0, immediately confirmed with a 15-line reproducer under live ASan (`ERROR: AddressSanitizer: heap-use-after-free`, `WRITE of size 8` in `rt::watched_name_clear` into an 80-byte `DepBlock` previously freed by `rt::deps_release`).
- **Root Cause:** When resolving a builtin-sourced global (`from_builtins == true`), `deps_watch_global` registered `&b->valid` in `w->dicts[globals]` first, and then called `global_watch_register(w, builtins, ...)`. If the second call returned `false` (deterministically triggered with zero OOM whenever `builtins[name]` hit `GLOBAL_WATCH_MAX_MUTATIONS == 8`, or on OOM), `ok` became `false`, `globals` was never appended to `b->dict_keys`, and `deps_release(b)` freed `b` while leaving `&b->valid` dangling inside `w->dicts[globals]`. Any subsequent mutation or deallocation of `globals` wrote `0` (8 bytes) into freed heap memory. The same UAF also occurred if `b->dict_keys.push_back(...)` threw `std::bad_alloc`.
- **Fix:** Pre-reserve `b->dict_keys.reserve(b->dict_keys.size() + 2)` before mutating `GlobalWatch` (making subsequent `push_back`s noexcept), track `globals_already_tracked`, and roll back the `globals` watch via `global_watch_unregister` while still holding `w->mutex` whenever `builtins` registration fails.
- **Regression Test:** `test_deps_watch_global_rolls_back_globals_on_builtins_failure` in [paal/hir/tests/test_deps.py](file:///work/git/paal/hir/tests/test_deps.py#L326-L368) (verified failing under ASan before fix, passing under ASan+UBSan and release after fix; Darwin `g++`/`clang++` `-Werror` PASS).

### Bug #2 (Medium — OOM Heap-Use-After-Free): `deps_watch_type` and `deps_watch_func` leave dangling `&b->valid` if `std::vector::push_back` throws
- **Location:** [paal/_rt/watches.cc](file:///work/git/paal/_rt/watches.cc#L835-L915) (`deps_watch_type`, `deps_watch_func`)
- **Discovery:** Static C++ lifetime audit alongside Bug #1.
- **Root Cause:** Both functions inserted `&b->valid` into `tw->types[cls]` / `fw->funcs[fn]` before calling `b->types.push_back(cls)` / `b->funcs.push_back(fn)`. If `push_back` threw `std::bad_alloc`, the `catch (...)` block returned `0` without erasing `&b->valid` from the global watch table, leaving a dangling pointer after `deps_release(b)`.
- **Fix:** Call `b->types.reserve(b->types.size() + 1)` / `b->funcs.reserve(b->funcs.size() + 1)` inside the `try` block *before* inserting into `tw->types` / `fw->funcs`.

### Bug #3 (Low — TSan Data Race / Memory Ordering): Non-atomic `instance_dict_getter` and relaxed loads in `is_generic_or_getattr_hook`
- **Location:** [paal/_rt/plans.cc](file:///work/git/paal/_rt/plans.cc#L113-L115), [paal/_rt/plans.cc](file:///work/git/paal/_rt/plans.cc#L1066-L1135)
- **Discovery:** Static C++ atomic-ordering / TSan audit.
- **Root Cause:** `static getter instance_dict_getter` was lazily read/written non-atomically across compile worker threads in `find_instance_dict_getter` / `py_plan_own_value`, and `is_generic_or_getattr_hook` used `memory_order_relaxed` loads paired with `memory_order_release` stores in `init_plans`.
- **Fix:** Converted `instance_dict_getter` to `std::atomic<getter>` with acquire/release ordering and upgraded `is_generic_or_getattr_hook` loads to `std::memory_order_acquire`.

---

## 8. Tricky / Discussion Backlog (Deferred for Owner Input)

*(None yet)*
