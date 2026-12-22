# 128 - External Black-Box Fuzzing (`fusil` & `lafleur`), QBE Recursion Fixes, Storm Bounds, and Cleanroom Fuzzer Additions

> **Base Commit:** `bdf015a` (`2026-12-22T00:00:00Z`)
> **Code Commits:** `b8b37dd`, `27e8457`, `ee2ebd8`, `3309128`, `d02d926`
> **Host:** Linux `amd64`, CPython `3.15.3t` (`--disable-gil`, non-PGO)
> **Parallelism Cap:** `<= 8` vcores throughout
> **Cleanroom Boundary:** Both `fusil` and `lafleur` are GPL-licensed and were treated strictly as external black-box fuzzers in `/tmp/paal-ext-fuzz/`; zero code or algorithms were read or ported into our BSD-3 codebase or `paal/tests/fuzz/`.

---

## 0. Executive Summary

We ran two external GPL Python fuzzers (`devdanzin/fusil` and `devdanzin/lafleur`) as black boxes against `paal` across 3 waves (`<= 8` vcores) using isolated target venvs and a pre-warmed read-only stub Vault:

- **`fusil`:** 445 sessions across 7 configurations (stdlib HIR, `--gc-aggressive --sys-monitoring --new-uninit`, `--concurrency-stress` with state/type/callable mutations and weird subclasses on default HIR and hookless+reclaim, `--deep-dive --fuzz-exceptions --only-c`, HIR+reclaim GC/monitoring/deep-dive, and `rote`). **Zero `paal` crashes** (3 SIGSEGVs triaged to upstream CPython 3.15.3t: `_tracemalloc`, `_pickle`, `concurrent.interpreters`).
- **`lafleur`:** 833 live mutations across 8 configurations (`--differential-testing` and `--session-fuzz` across sync HIR, async HIR, hookless, hookless+reclaim, and x30 wrapper), plus a 6-mode x35 differential replay of all **175 unique evolved corpus scripts** (`hir_sync`: 1,718 Tier-1 / 1,507 Tier-2 / 564 optimizing harnesses, 0 crashes, 0 engine errors, 0 value diffs; `hir_async`, `hir_reclaim`, `hir_hookless`, `rote`: 0 crashes, 0 errors, 0 value diffs).

Four real `paal` defects / performance gaps surfaced and were fixed in order, followed by 4 cleanroom additions to `paal/tests/fuzz/`:

1. **A1 (`b8b37dd`) - QBE `RecursionError` under default `sys.getrecursionlimit() == 1000`:** Converted remaining recursive CFG/SSA/copy/load traversals (`cfg.py`, `gcm.py`, `copy.py`, `load.py`) to iterative algorithms.
2. **A2 (`27e8457`) - Vault stub reuse on Tier-1 and `read_only=True` compiles:** Wired `CachingSymbolTable` and clean-heap `ensure_cached_entry_stubs` through `HirEngine._make_helpers` so Tier-1 (`first`) and `read_only=True` / fallback compiles reuse cached `llpy` and entry stubs from disk with zero cold QBE stub builds.
3. **A3 (`ee2ebd8`) - `StormReviewer` local-class recompile churn:** Eliminated bogus `managed_dict` detours on receiver-type misses, suppressed wasted probe-reprofile rounds after `SEVERAL` / exhausted `instant_reprofiles`, cascaded same-local receiver despecialization on unrelated megamorphic classes, and added a hard `max_opt_compiles` ceiling (`12`, `4` for large functions).
4. **A4 (`3309128`) - `paal.autoload` subinterpreter guard:** Made `paal.autoload._autoload` lazy-import `paal.api` and skip non-main subinterpreters cleanly via `_interpreters.get_current() != _interpreters.get_main()`, eliminating `ImportError: module paal._rt does not support loading in subinterpreters` on stderr.
5. **B5-B8 (`d02d926`) - Cleanroom `paal/tests/fuzz/` expansions:** Added `deep_cfg_ssa`, `local_class_storm`, and `hostile_protocols` profiles in `paal/tests/fuzz/stressprofiles.py`, and extended `paal/tests/fuzz/chaos.py` with `gc.set_threshold(1, 1, 1)` bursts, live `sys.monitoring` callbacks (`DISABLE`, inspection, local events, guarded raises), and reversible concurrent class/callable mutations.

---

## 1. Findings From Black-Box Fuzzing

### 1.1 `paal` Compiler Crash: `RecursionError` in `paal/qbe/cfg.py:_reachrec`
A 4,098 B bytecode `lafleur --session-fuzz` script triggered `RecursionError` in `paal/qbe/cfg.py:555` (`_reachrec`, called from `gvn.py:_branchdom` -> `reachesnotvia`) under Python's default `sys.getrecursionlimit() == 1000`. Because `paal/qbe/tests/conftest.py` raises the recursion limit to `100_000`, deep-CFG recursion hazards were invisible to QBE unit tests.

An audit of `paal/qbe/` found 4 passes with O(blocks) or O(SSA-depth) Python recursion:
- `paal/qbe/cfg.py`: `_uffind` (union-find parent chain) and `_reachrec` (`reaches` / `reachesnotvia` DFS).
- `paal/qbe/gcm.py`: mutually recursive `_schedearly` / `_earlyins` (blew `recursionlimit=1000` at ~480 chained ops), `_schedlate`, and `_schedins`.
- `paal/qbe/copy.py`: `_uwl` and `_dwl` worklist walks.
- `paal/qbe/load.py`: `_def` backward single-pred / blit / partial-mask / multi-pred phi walk.

### 1.2 Secondary `paal` Gaps
- **Vault Tier-1 & `read_only` stub cache miss:** `CachingHirEngine._compile()` only used `CachingSymbolTable` in writable single-pass optimizing compiles (`_compile_and_cache_single_pass`). Tier-1 (`first`) and `read_only=True` / fallback compiles fell through to `HirEngine._compile()`, which constructed plain `SymbolTable`, cold-compiling ~20+ `llpy` stubs per fresh process even when a pre-warmed stub Vault pack existed on disk.
- **`StormReviewer` churn on per-call local-class factories:** A hot function defining a fresh `class` per call shares one `PyCodeObject` across unbounded receiver types. On `25.py` (x35 replay: 40.3 s), `AsyncIter_8316.__anext__` ran 20 optimizing compiles because `instant_reprofiles` (6) fell through to 2-compile `reprofile` rounds (4 compiles), followed by bogus `managed_dict` detours on unseen receiver types and one-site-at-a-time despecialization across all `self.*` sites.
- **`paal.autoload` subinterpreter startup noise:** Installing `paal_autoload.start` caused subinterpreters created via `concurrent.interpreters` to eagerly import `paal.api` -> `paal._rt`, printing `ImportError: module paal._rt does not support loading in subinterpreters`.

### 1.3 Upstream CPython 3.15.3t Bugs (Not `paal`)
Four crashes observed during external fuzzing reproduced cleanly on plain CPython 3.15.3t without `paal`:
1. `_tracemalloc` SIGSEGV under hostile fuzzing.
2. `_pickle` SIGSEGV under uninitialized / mutated objects.
3. `concurrent.interpreters` SIGSEGV under aggressive concurrent fuzzing.
4. `_testinternalcapi.record_eval` interpreter-finalization assertion failure.

---

## 2. Fixes & Cleanroom Fuzzer Additions

### A1 - Iterative QBE Passes (`b8b37dd`)
- `paal/qbe/cfg.py`: Iterative path-compressing `_uffind` and iterative `_reach` (zero-allocation fast loop on straight-line chains, explicit stack only on branching diamonds).
- `paal/qbe/gcm.py`: Iterative `_schedearly`, `_schedlate`, and `_schedins` using explicit parallel stacks, preserving exact postorder/dependency semantics.
- `paal/qbe/copy.py`: Iterative `_uwl` and cycle-aware `_dwl_iter` preserving exact `p.visit`, `active_depth`, `pass_w`, and `fail_w` behavior.
- `paal/qbe/load.py`: Iterative `_def` with inner tail-loop for `b.npred == 1` chains and explicit stack frames for `blit0`, partial-mask remainder, and multi-pred phi merges.
- `paal/qbe/tests/test_units.py`: Added `test_cfg_reaches_and_simpl_jmp_deep_chain_under_default_recursion_limit` and `test_gcm_copy_and_load_deep_chains_under_default_recursion_limit` wrapped in `paal.testing.recursion_limit(1000)` on both `amd64` and `arm64`.
- Verified all 1,751 upstream QBE golden tests pass byte-identically and the live `lafleur` `crash_script.py` compiles cleanly under `recursionlimit=1000` (`READY`, 151,616 B, 0 deopts).

### A2 - Vault Tier-1 & `read_only` Stub Reuse (`27e8457`)
- `paal/hir/runtime/compiling.py`: Added optional `helpers: SymbolTable | None = None` to `generate()` and `compile_code()` and forwarded `helpers` into `entries.stubs(helpers, tgt)`.
- `paal/hir/runtime/engine.py`: Added overridable `HirEngine._make_helpers(self, target: Target) -> SymbolTable` used in `_run_scratch_compile` and `_attach_compiled_code` (zero imports of `paal/hir/vault`).
- `paal/hir/vault/engine.py`: Overrode `CachingHirEngine._make_helpers()` to return `CachingSymbolTable`, warmed vault modules and `self.router.warm_readers()` on the clean thread before `super()._compile()`, and passed `run_clean=runtime.run_clean` to `ensure_cached_entry_stubs()`.
- `paal/hir/vault/stubs_cache.py`: Removed runtime `typing.cast` in `_resolve_pack_store()` and added `.dispose()` cleanup for temporary MIR functions in `build_relocatable_stubs()` and `_build_ll_stub_part()`.
- `paal/hir/vault/tests/test_soundness.py`: Fixed a latent race in `_LEAK_SCRIPT` where `all(<genexpr>)` ran after `is_runtime_idle()` right before `break`, enqueuing `<genexpr>` into the steady-state 500-iteration block-delta window.
- `paal/hir/vault/tests/test_modern.py`: Added `test_tier1_and_read_only_compiles_reuse_cached_llpy_and_entry_stubs` asserting 0 cold `llpy` stub compiles and 0 cold entry stub compiles on an uncached function compiling through Tier-1 and `read_only=True` Tier-2.

### A3 - Bound `StormReviewer` Local-Class Churn (`ee2ebd8`)
- `paal/hir/runtime/storms.py`, `paal/hir/runtime/engine.py`, `paal/hir/vault/engine.py`, `paal/hir/_dataclasses.py`:
  - Added `MAX_OPT_COMPILES = 12` (`LARGE_MAX_OPT_COMPILES = 4`) on `StormPolicy` and `opt_compiles` tracking in metadata / `_ReviewState`.
  - Excluded sites with recorded receiver-type misses or `SEVERAL` from `promote_md_direct` (preventing bogus `managed_dict` detours on unseen receiver types while preserving monomorphic `_SubDict` behavior).
  - Prevented probe-reprofile rounds once `instant_reprofiles` is exhausted or a `Receivers` site is already `SEVERAL`.
  - Added `_same_local_receiver_siblings()` bytecode inspection to cascade despecialization across sibling `Receivers` sites reading the same `LOAD_FAST*` local slot (including augmented `self.x += ...` `COPY 1` / `SWAP 2` patterns) when a receiver site overflows to `SEVERAL` with no shared non-`object` base class or gives up after polymorphic misses, leaving unrelated monomorphic parameters specialized.
- `paal/hir/tests/test_storms.py`: Added `test_local_class_factory_cascades_same_local_receiver_and_bounds_compiles` and `test_max_opt_compiles_caps_total_optimizing_compiles`.
- Results:
  - Cleanroom `LocalIter.__anext__` dropped from **20+ compiles** (10,136 B peak, 13 s) to **8 compiles total** (5,226 B peak -> 3,976 B settled, 0 further deopts, 6.97 s).
  - Black-box `25.py` x35 dropped from **40.3 s / 20x max optimizing compiles** to **26.90 s / 10x max optimizing compiles** (33% faster, 50% lower peak per-code compiles).

### A4 - `paal.autoload` Subinterpreter Guard (`3309128`)
- `paal/autoload/_autoload.py`: Switched `from .. import api` to `lazy from .. import api` and returned early from `do_autoload()` when `_interpreters.get_current() != _interpreters.get_main()`.
- `paal/autoload/tests/test_autoload.py`: Added `test_autoload_skips_subinterpreters_cleanly` verifying clean `concurrent.interpreters.create()` startup with empty stderr and `"paal._rt" not in sys.modules` inside the subinterpreter.

### B5-B8 - Cleanroom `paal/tests/fuzz/` Additions (`d02d926`)
- `paal/tests/fuzz/stressprofiles.py` (registered in `paal/tests/fuzz/sourcegen.py`):
  - `deep_cfg_ssa`: Medium-bytecode functions (~4-6 KB, well below `DEFAULT_MAX_BYTECODE_BYTES = 12288`) expanding to >2,200 QBE basic blocks (`deep_branch_and_container_chain`: 2,211 blocks; `deep_ssa_and_load_chain`: 1,278 blocks) under `sys.getrecursionlimit() == 1000`.
  - `local_class_storm`: Per-call locally-defined sync, generator, and coroutine classes sharing `PyCodeObject`s across unbounded receiver types alongside shared-base subclasses and monomorphic outer configs.
  - `hostile_protocols`: Phase-flipping dunders (`__hash__`, `__eq__`, `__len__`, `__bool__`, `__getitem__`, `__iter__`, `__getattr__`), mid-loop reversible `cls.__bases__`/method swaps, and `T.__new__(T)` uninitialized subclass instances.
- `paal/tests/fuzz/chaos.py`: Added brief `gc.set_threshold(1, 1, 1)` bursts, live `sys.monitoring` tool-4 callbacks (`DISABLE`, frame inspection, local event toggling, guarded `_ChaosMonitoringError` on fuzz-module frames only), and reversible concurrent `__bases__`/class-attribute/`__defaults__` mutations with strict `finally:` restoration.
- `paal/tests/fuzz/tests/test_advanced.py`: Added `test_stress_profiles_differential_parity_and_recursion_limit` and `test_chaos_aggressive_gc_monitoring_callbacks_and_type_mutations`.

---

## 3. Final Verification

All commands executed on `master` at `d02d926` with parallelism capped at `<= 8` vcores:

- `make fgc`: exit 0 (`fixdocstrings`, `gen`, `flake8 -j 4`, `ruff`, `mypy paal`: 0 issues in 1,252 source files).
- `./python -m pytest -q -n 8 paal/qbe/tests`: 1,751 passed, 204 skipped, 0 failed (verified at `b8b37dd`).
- `./python -m pytest -q -n 8 paal/tests/fuzz/tests`: 59/60 on initial run -> fixed `RuntimeError` subclassing `RecursionError` in `chaos.py` -> targeted chaos/stress tests 3 passed, plus 45-second burn-in `./python -m paal.tests.fuzz run --jobs 4 --seconds 45 --threads --forcing --profiles deep_cfg_ssa,local_class_storm,hostile_protocols`: `cases=9 ok=9 fail=0 findings=0u/0t` (`deopts=796`).
- `./python -m pytest -q -n 8 --hir-refs 8 paal/qbe/tests/test_units.py paal/qbe/tests/test_gvn.py paal/hir/tests/test_storms.py paal/hir/tests/test_wave5_deopts_and_pic.py paal/hir/tests/test_tiers.py paal/hir/tests/test_independence.py paal/hir/tests/test_lazy_imports.py paal/autoload/tests paal/tests/test_clean.py paal/tests/test_import.py paal/hir/vault/tests/test_unit.py paal/hir/vault/tests/test_soundness.py`: **134 passed in 71.17s**.
- `./python -m pytest -q -n 4 paal/hir/vault/tests/test_modern.py -k "tier1_and_read_only_compiles_reuse_cached_llpy_and_entry_stubs or codecache_off_by_default"`: **2 passed in 9.96s**.
- `./python -m paal.tools.soak --jobs 8`: **24 modules, 0 differing (2 known), 5.0 min**.
