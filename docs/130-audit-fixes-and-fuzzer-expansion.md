# 130 - Audit Fixes, Zero-Day Catches, Runtime Cleanups, Fuzzer Expansion, and Memory Model

> **Rebased Base:** `070e57ad` (originally audited against `bdf015a1`)
> **Host:** Linux `x86_64`, CPython `3.15.3t` (`--disable-gil`)
> **Status:** Complete (including `HIR-B1c` resolved via `memory_model: Literal['strict', 'relaxed'] = 'strict'`)

---

## 1. Motivation & Audit Review

Reviewed two prior audit reports (`findings-hir-passes.md` and `findings-rt-core.md`) against `bdf015a1` to verify which findings still applied after recent refactors, why the 20-hour stress session (`docs/127`) missed them, how to close those fuzzer blind spots first, and then fix every confirmed non-discussion bug plus approved runtime cleanups.

- **Confirmed still applicable in HIR (`6` bugs):** `HIR-B1`, `HIR-B1b`, `HIR-B1c` (deferred for discussion), `HIR-B2`, `HIR-B3`, `HIR-B4`, `HIR-B5`.
- **Confirmed still applicable in `_rt` (`6` bugs):** `RT-B1`, `RT-B2`, `RT-B5`, `RT-B7`, `RT-B8`, `RT-B9`.
- **Additional zero-day bugs uncovered while probing and validating the expanded fuzzer (`2` bugs):**
  1. **PEA nested `VirtualTuple` UAF (`SIGSEGV`)** when an inner `AllocInstance` aborts during `finalize` while an outer `BuildTuple` (`stolen=False`) stays active without a `Dup` capture.
  2. **Spliced `VirtualEmptyDict` detached-materialization bug** where `LiftContext.boxed()` materialized `VirtualEmptyDict` into a fresh `BuildEmptyDict` without updating aliased locals, silently dropping mutations in spliced `**kw` callees.

---

## 2. Fuzzer Expansion & Proof-of-Life (`15abf1ab`, `51939bc7`)

Expanded `paal/tests/fuzz/` across every blind-spot category while keeping all additions macOS/Darwin-compatible (guarding optional `_testcapi` and platform-specific checks):

- **Compositional synthetic profiles (`paal/tests/fuzz/synthgen.py`):** Registered 4 randomized profiles on `DEFAULT_REGISTRY`:
  - `synth_alias_loops` (cross-field scalar aliasing loops -> caught `HIR-B1`, 4/4 seeds).
  - `synth_varargs_guards` (3-path `*args`/`**kw` guard stitching + kw-only/`**kw` spliced callees -> caught `HIR-B3`, 4/4 seeds, zero-day `VirtualEmptyDict`, and with `--depth-sweep` caught `RT-B5`, 4/4 seeds).
  - `synth_ownership_pea` (nested virtual containers, aborted inner allocs, borrowed tuple-item lifetime patterns -> caught bonus PEA `VirtualTuple` UAF `SIGSEGV`).
  - `synth_signals_gens` (`SIGALRM` during `re.Pattern.match` + closure generators / coroutine origin tracking via `*args` -> caught `HIR-B1b`, 5/5 seeds, and with whole-module refcount oracle caught `RT-B2`).
- **4 new AST transforms (`paal/tests/fuzz/asttransforms.py`):** `cross_field_alias_loop`, `side_arm_class_clobber`, `three_path_guard_stitch`, `nested_tuple_walrus_drop`.
- **New oracles (`oracle.py`, `taps.py`, `models.py`, `compiling.py`):**
  - Whole-module strict refcount oracle (`_measure_module_refcounts`) tracking `REFCOUNT_WATCH`, module functions, and non-immortal `__defaults__`/`__kwdefaults__` (compatible with CPython 3.15t deferred refcounts, with settled confirmation passes in `51939bc7` so one-time tier-up metadata pins produce zero false positives).
  - Datastack chunk-boundary depth sweep (`--depth-sweep`, spanning depths 40..174).
  - White-box HIR pass-bisection oracle (`--pass-oracle`, `compile_code(..., passes=...)`) that automatically bisected `HIR-B1` to `pass[11]=HoistInvariants`.
- **Isolated OOM fault-injection harness (`paal/tests/fuzz/oom.py`, CLI `paal.tests.fuzz oom`):** Subprocess `_testcapi.set_nomemory(k, 1)` sweeps with `faulthandler.dump_traceback_later` deadlock watchdog across 5 scenarios (`first_sight_entry`, `compile_enqueue`, `compiled_call_paths`, `hookless_entry`, `install_and_teardown`), cleanly skipped if `_testcapi` is unavailable. Caught `RT-B1` (`first_sight_entry k=0` deadlock) before the fix.
- **Shared-generator concurrent chaos (`paal/tests/fuzz/chaos.py`):** Hammers `next(g)`/`g.send(None)` concurrently on `SHARED_GEN_FACTORIES` (avoiding concurrent `g.close()`, which triggers an upstream CPython 3.15.3t crash without PAAL installed).
- **Unit tests:** Added 7 tests in `paal/tests/fuzz/tests/test_expansions.py` and wired the 4 AST transforms into `paal/tests/fuzz/tests/test_advanced.py`.

---

## 3. HIR Pass, PEA, and Lifter Fixes (`45719231`)

All 8 fixes landed with permanent regression tests (leaving `HIR-B1c` untouched):

1. **`HIR-B1` (`paal/hir/passes/hoisting/scalarfields.py`):** Replaced stale `dom_unbox_by_field` keyed by `(obj, off)` with live `_find_dom_unbox_for_val` requiring an exact SSA `LoadField` match (`uop.args[0] is val`) preceding `sf` and still live in `cur_d.ops`.
2. **`HIR-B1b` (`paal/hir/lifting/calls/purec.py`):** Removed `re.Pattern.{match,search,fullmatch}` from `PURE_C_SPECS`, `BOUND_PURE_C_SPECS`, and `PURE_BOUND_ML_MAP` because `_sre` polls `PyErr_CheckSignals()` every 4096 steps. Updated 3 tests that previously asserted pure/frameless on `re.Pattern.{match,fullmatch}`.
3. **`HIR-B2` (`paal/hir/passes/hoisting/factrules.py`):** Added `_paths_clobber_free(idom, parent, child)` (backward BFS over predecessors stopping at `parent`) so `entry_facts` drops `guarded_types`/`guarded_vsets` whenever any non-dominating side arm or cold `Resumed` path between consecutive dominators clobbers state.
4. **`HIR-B3` (`paal/hir/passes/guards.py`):** Invalidated `('emptydict', ...)` facts on `StoreDictItem` in `_eliminate_mutable`.
5. **`HIR-B4` (`paal/hir/passes/refcounts/common.py`, `dups.py`):** Classified `getattr(src, 'borrowed', False)` as `'borrowed'` in `classify_src` and rejected `'borrowed'` in `op_kills_src`, `first_src_kill_or_clobber_between`, `_try_eliminate_dup_intra`, `_try_elim_branch_dup`, and `borrow_tuple_items`.
6. **`HIR-B5` (`paal/hir/ir/optraits.py`, `factrules.py`, `_matchers_factrules.py`, `hoistrules.py`):** Removed `LoadStack` from `_NON_NULL_DEF_SET` (keeping it in `_FRESH_OWNED_SET`), honored `LoadStack.non_null` explicitly in `factrules.py` and `hoistrules.py`, and regenerated `_matchers_factrules.py` via `make fgc`.
7. **Bonus PEA nested `VirtualTuple` UAF (`paal/hir/passes/escape/pea/stepping.py`):** In `_capture_ref_slot`, coupled outer `vid` to nested `slot.vid` when capturing without `Dup` (`coupled_vids.append((vid, (slot.vid,)))`) so inner allocation aborts cascade cleanly to Round 2.
8. **Zero-day spliced `VirtualEmptyDict` bug (`paal/hir/lifting/lifter/context.py`, `inlining/splicecfg.py`, `inlining/polymorphic.py`):** Added `LiftContext.materialize_virtual_empty_dict` so materializing a `VirtualEmptyDict` updates all aliased locals and stack slots in place and transfers ownership cleanly across CFG joins.

Regression tests added in `paal/hir/tests/test_escape.py`, `paal/hir/tests/test_refcounts.py`, and `paal/hir/tests/test_passes.py`.

---

## 4. `_rt` Bug Fixes and Runtime Cleanups (`4a770b57`)

1. **`RT-B1` (`paal/_rt/eval.cc`):** In `eval_frame_locked`, exited the `RuntimeLockGuard` scope via `oom_fallback` before tail-calling `_PyEval_EvalFrameDefault`, eliminating non-reentrant `rt_lock` deadlock on nested unseen first calls under OOM.
2. **`RT-B2` (`paal/_rt/calls.cc`):** Deferred `PyStackRef_FromPyObjectNew(func_obj)` inside `make_gen_alloc_and_init_header` (when passed `PyStackRef_NULL` from `make_gen_in_place_borrowed`) until after `_Py_MakeCoro` succeeds, fixing function refcount leaks on closure generators (`COPY_FREE_VARS`) and coroutine origin tracking.
3. **`RT-B5` (`paal/_rt/hir_frames.cc`):** Replaced the `_PyEvalFramePushAndInit` / `argbuf` slow path in `hir_push_callee` with CPython's exported `_PyThreadState_PushFrame(tstate, code->co_framesize)` so chunk-crossing spliced frames use the same borrowed initialization path as the fast path (fixing bogus `TypeError` on required kw-only + `**kw` and kw-only default refcount leaks). Updated `hir_leave_callee`'s non-same-chunk loop to pop borrowed chunk-base frames cleanly via `pop_borrowed_frame` (`_PyThreadState_PopFrame`).
4. **`RT-B7` (`paal/_rt/calls.cc`):** Moved `frame_on_thread_bytecode(tstate, frame)` in `gen_resume` after atomically claiming `FRAME_EXECUTING`, restoring `gi_frame_state` with release semantics on bailout.
5. **`RT-B8` (`paal/_rt/rt.cc`):** Factored `uninstall_state_cleanup` shared by `py_uninstall` and `rt_clear` so exiting Python without calling `paal.shutdown()` clears `hot_state`, `live_generation`, `clean_ivers`, `monitored_ivers`, `own_monitors`, restores the eval-frame hook if still installed, unlinks `active_states`, clears `fast_list`, and settles noted types.
6. **`RT-B9` (`paal/_rt/hir_frames.cc`, `virtpool.hh`, `virtpool.cc`, `paal/hir/lowering/frameless.py`):** Guarded empty `tls_frameless_deopt` in `hir_frameless_finish`, caught `std::bad_alloc` across `hir_frameless_push_deopt`, `hir_frameless_finish`, and `VirtPool::active_push`, cleared transient `PyThreadState_GetDict` errors in `virt_pool_get_slow`, and removed the stale `| NULL` return annotation in `frameless.py`.
7. **Approved runtime perf & structural cleanups:**
   - `eval.cc:vectorcall_entry`: fast-fallback to `default_function_vectorcall` when `hot_state == nullptr && active_states == nullptr` (avoids frame push and `rt_lock` after `shutdown()` in hookless mode).
   - `calls.cc:call_map_ctor`: replaced per-element `Py_BEGIN_CRITICAL_SECTION` on exact `list` with lock-free `_PyList_GetItemRef`.
   - `hir_frames.cc:hir_finish_pushed` / `hir_frameless_finish`: added `HIR_FINISH_ALREADY_OWNED = 4` flag bit and stack-allocated `small_offs[16]` to skip the duplicate `hir_own_pushed` frame walk and heap allocation on frameless deopt.
   - `calls.cc:call_vec`: harmonized `virt_take_*` OOM fallback with `call_py`/`call_kw_py`/`call_ex`.
   - Cleaned stale `paal_*` identifier comments across `eval.cc`, `calls.cc`, and `hir_frames.cc`.

Added 8 permanent regression tests in `paal/tests/test_rt_regressions.py` (all passing in hook and `--hookless` modes).

---

## 5. Verification

All commands ran strictly capped at `<= 8` vcores:

- **Static checks (`make fgc`, `make fix && make check`):** `0` errors across `1255` source files (`flake8`, `ruff`, `mypy`, `fixdocstrings`).
- **Extension build & helper budget (`taskset -c 0-7 ./python setup.py build_ext --inplace -j 8`):** Clean build, `len(_rt.get_helper_addrs()) == 30 <= 30`.
- **Darwin C++20 cross-check (`-std=c++20 -U__linux__ -DPy_BUILD_CORE -Wall -Wextra -Wno-unused-parameter -Werror -fsyntax-only paal/_rt/*.cc`):** Passed with `0` warnings on both `g++` and `clang++`.
- **Post-fix expanded fuzzer:**
  - `paal.tests.fuzz oom --jobs 8`: `46 probes across 5 scenarios, failures=0`.
  - Targeted synthetic profiles (`synth_alias_loops,synth_varargs_guards,synth_ownership_pea,synth_signals_gens`, `--modes hir,hir-hookless,rote --depth-sweep --pass-oracle --threads --forcing --cross-arch --cases 40 --jobs 8`): `40/40 ok, 0 findings`.
  - Mixed all-profiles (`--modes hir,hir-hookless --depth-sweep --threads --forcing --cases 60 --jobs 8`): `60/60 ok, 0 findings`.
- **Pytest suites (`-n 8`):**
  - `paal/tests/fuzz/tests`: `66 passed, 0 failed`.
  - `paal/hir/tests --hir-refs 8` (pre-commit verification of `45719231` on modified HIR test files): `119 passed, 0 failed`.
  - Core hook-mode suites (`paal/tests --ignore=paal/tests/fuzz`, `paal/llpy/tests`, `paal/hir/tests`, `paal/rote/tests`, `paal/gc/tests`, `paal/hir/vault/tests`): `1635 passed, 3 skipped, 0 failed`.
  - Hookless suite (`--hookless --ignore=paal/tests/fuzz paal/tests`): `595 passed, 27 skipped, 0 failed`.
- **CPython stdlib differential soaks (`paal.tools.soak --jobs 8 --compile-workers 0`):**
  - Default 24-module hook soak: `24 modules, 0 differing (2 known)`.
  - Targeted hook soak (`test_coroutines`, `test_generators`, `test_re`, `test_signal`): `4 modules, 0 differing`.
  - Targeted `--hookless` soak (`test_coroutines`, `test_generators`, `test_itertools`, `test_functools`, `test_re`, `test_signal`): `6 modules, 0 differing`.
- **Not run on this host:** Native macOS/Darwin hardware execution, `qemu-aarch64` emulation, ASan/TSan instrumented builds, and 111-module `--full` soak.

---

## 6. Cross-Object Memory Visibility (`HIR-B1c`): `memory_model: Literal['strict', 'relaxed'] = 'strict'`

`HIR-B1c` (cross-object linearizability under free-threaded concurrent mutation) was benchmarked across all 5 suites (`real`, `game`, `numeric`, `glue`, `glue2`), deterministic instruction footprints (`paal.tools.footprint`), and targeted synthetic tight loops, then resolved as a configurable `MemoryModel = Literal['strict', 'relaxed']` enum defaulting to `'strict'`:

- **Measured A/B impact (`strict` vs `relaxed`, `direct_entries=True`):**
  - Wall-time geomeans: `glue` **+13.13%** (`slots_dot` **+64.1%**, `dict_get` **+44.4%**), `glue2` `-1.10%` (`attr_update` **+10.2%**), `game` `-0.27%`, `numeric` `-0.46%`, `real` `-1.52%`.
  - Deterministic instruction footprints (`paal.tools.footprint`): `glue/slots_dot` **+76.2%** (+90.3% generated), `real/marshal` **+29.9%** (+11.2% generated), `glue/dict_get` **+24.4%**, `glue2/attr_update` **+9.5%**, `game/scheduler` `+0.86%`, numeric/tuple kernels `~0%`.
  - Synthetic worst cases: `for x in xs: total += x * cfg.scale + cfg.bias` **+36.4%**, `for k in keys: d[k] * cfg.scale` **+13.6%**, straight-line `a = cfg.scale; b = xs[i]; c = cfg.scale` **+14.5%**, B2 cross-object scalar field caching **+5.4%**.
- **Design landed:**
  - `paal.MemoryModel = Literal['strict', 'relaxed']` (`DEFAULT_MEMORY_MODEL = 'strict'`), exposed via `paal.install(memory_model=...)`, `paal.set_default_memory_model(...)` / `paal.get_default_memory_model()`, `Config(memory_model=...)` / `PAAL_CONFIG`, and CLI `--memory-model {strict,relaxed}` (rejected with `--rote`).
  - Fail-closed `OpTraits.HEAP_FREE` / `HEAP_FREE_IR_OPS` allowlist and `is_shared_heap_op` / `is_shared_heap_for_iter` predicate split from `is_non_clobbering` so structural guard elimination stays fast while `EliminateGuards`, `ForwardLoads`, `HoistInvariants`, `scalarfields`, and `acache` enforce cross-object linearizability in `'strict'` mode.
  - Vault `VariantSpec` includes `memory_model` (`:mm=strict` / `:mm=relaxed` tag) so cached artifacts never cross-load between modes; switching `memory_model` between `install()` sessions forces `fresh=True` and live switching while installed raises `RuntimeError`.
  - Documented in `CAVEATS.md` with regression tests covering both `'strict'` and `'relaxed'` modes, concurrent `HIR-B1c` stress, Vault variant isolation, CLI, and autoload.
