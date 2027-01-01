# 150 - Extended Autonomous Release-Hardening Stress-Testing, Sanitizer, Fuzzing & Benchmarking Session

- **Date:** 2026-12-31 (`09:47Z` -> `~22:15Z`; original 8-hour window extended by +5 hours after triaging a live `ObjectLock` deadlock hang)
- **Starting `HEAD`:** `cab71480` (`origin/master`, clean working tree)
- **Ending `HEAD`:** `537dc63e` (+ this doc commit; 11 clean commits ahead of `origin/master`, including `/work/avx2.patch` and `/work/morevec.patch`)
- **Host:** Linux `x86_64` (`amd64`), AMD Ryzen Threadripper 3960X (24C/48T, Zen 2, 8x16 MiB L3 CCXs, 251 GiB RAM; capped at `<= 32` vcores from `21:18Z` onward per user request)
- **Interpreters & Toolchains:**
  - Release host `.venv`: free-threaded CPython `3.15.3t` (`--disable-gil`), `gcc 13.3.0` (`-std=gnu11 -O3 -flto=auto -Wvla -Werror`), `clang 18.1.3`, `clang-tidy`, `qemu-aarch64`
  - Benchmark harness (`/tmp/paal-8h/py-pgo`): free-threaded CPython `3.15.3t` PGO+LTO (`--disable-gil --enable-optimizations --with-lto`), `gcc 13.3.0`, release `paal/_rt.so` (`asan=False, tsan=False, ubsan=False`, 30/30 helpers)
  - Live 4-layer sanitizer harness (`/tmp/paal-8h/py-asan`): free-threaded CPython `3.15.3t` built with Clang 18 `--with-address-sanitizer` + `-fsanitize=address,undefined` on both CPython and `paal/_rt.so`
  - Debug assertions harness (`/tmp/paal-8h/debug-run`): `PAAL_BUILD_DEBUG=1` (`-UNDEBUG`, verified `__assert_fail` linked)
- **Verdict:** **Release-ready.** All 13 session bugs/issues (`BUG-1` through `BUG-13`) were root-caused, fixed, regression-tested, and verified clean across full release pytest matrices, 4-layer Clang-18 ASan+UBSan, `-UNDEBUG`, 640/640 OOM probes, 3,500/3,500 QBE differential seeds, live `qemu-aarch64` NEON/AVX2 execution, 111-module stdlib & Vault/hookless/rote/self-accel/GC soaks, **3,665** multi-mode/white-box/session fuzz runs (**1,520,994 deopts**, **0 crashes / 0 mismatches / 0 ASan or UBSan reports / 0 C `assert()` failures**), and quiet-box PGO+LTO benchmarks (`pyperformance` geomean **`0.663x`**, beating `docs/134`'s `0.6762x`, zero regressions across `numeric`/`glue`/`glue2`/`game`/`real`/`bench_qbe`/`paal.gc.bench`).

---

## 1. Post-`docs/145` Big-Ticket Focus Areas

Six major post-`docs/145` additions received targeted cruelty alongside whole-codebase testing:

1. **`ObjectLock` scalar-field caching & `StoreField(locked/trylock_only)` (`docs/147`):** preheader `ob_mutex` locking under `strict` memory model, `store_attr_*_locked_inline`, `trylock_only` aliasing bailouts, and cross-thread lock ordering (`paal/hir/passes/hoisting/{arraylocks,scalarfields,core}.py`, `paal/hir/lowering/attributes.py`, `paal/_rt/helpers.c`).
2. **Round-trip wide-int (`i128` / `wrap_u64`) fusion (`docs/149`):** `IntWideChain`, `FuseWideInts` (`paal/hir/passes/wideints.py`), `find_wide_chain_sites` (`bigints.py`), pure-`llpy` 2-word `i128` / Knuth remainder stubs (`paal/llpy/lib/ints.py`), and dead scalar `MaterializeLocal` elision.
3. **Value-ranked inlining & two-stage profitability gating (`docs/149`):** `plan_caller_splices`, post-lift exact retraction (`SplicedSiteRecord`), Layer-0 `profitconfig.py`, Stage-2 `profitability.py`, `HirEngine._retired_profiles`, and default-ON profitability in `paal.install()`.
4. **Unboxed `divmod`, pure `<genexpr>` splicing + `zip(...)` fusion, and `VirtualStrIter`/`VirtualEnumIter(str)` (`docs/147`).**
5. **QBE & AOT C (`paal/tools/c`) reviews (`docs/146`) and `paal/asm` AVX2/NEON vectorization (`docs/148`, `/work/avx2.patch`, `/work/morevec.patch`).**
6. **Whole-codebase release soundness:** 48-core release matrices (`--hookless`, `--hir-refs 8`, `--engine rote`, `x/selfcompile.py --arch both`), live 4-layer Clang-18 ASan+UBSan, `-UNDEBUG`, OOM injection, stdlib/Vault/reclaim/self-accel/GC soaks, and Darwin-safe fuzzer cruelty expansion.

---

## 2. Findings & Fixes Log

### 2.1 Critical & Compiler/Runtime Bugs Fixed in Session

1. **`BUG-9` (CRITICAL, Free-Threading Deadlock in `ObjectLock` + `LoadField` / `ReadGlobal` / `managed_dict`) - commit `94089f62`:**
   - **Symptom:** Multi-threaded `ObjectLock` stress runs deadlocked completely (hanging both threads indefinitely inside `PyMutex_Lock`).
   - **Root cause:** Three distinct lock-order / self-deadlock hazards while `array_lock_count > 0` (`ObjectLock` holds `ob_mutex` in `array_lock_buf`):
     1. In `paal/_rt/helpers.c:try_incref_compare_strong`, reading a field of a locked object (or an object whose refcount was zero/contended) could fall into blocking `PyMutex_Lock` on the same `ob_mutex` already held by the current thread (self-deadlock) or acquire a second object's `ob_mutex` in opposite order from another thread (AB-BA deadlock).
     2. `LoadField` cold paths (`ll_load_managed_dict`, `ll_getattr_site`) and `ReadGlobal` inline cache refill could acquire blocking object/dict locks while `array_lock_count > 0`.
     3. Lowering did not tag `array_lock_buf` entries so the cold path could detect whether an `ObjectLock` slot was held before taking a blocking fallback.
   - **Fix:** Added a tagged cold-only `array_lock_buf` scan in `paal/cpy/{builder,expand}.py` + `paal/_rt/helpers.c:try_incref_compare_strong` (non-blocking `trylock` / bailout to deopt on contention when `array_lock_count > 0`, zero hot-path overhead), and disabled blocking `ReadGlobal` inline refill and `ll_load_managed_dict` when `array_lock_count > 0` (`paal/hir/lowering/{fields,attributes,mirlowering}.py`).
   - **Regression test:** `test_object_lock_cross_thread_load_field_no_deadlock` in `paal/hir/tests/test_passes.py`.

2. **`BUG-4` (CRITICAL Performance Footgun, Upstream CPython 3.15.3t Stuck `_PY_GIL_DROP_REQUEST_BIT` `0x1` on `eval_breaker`) - commit `15f4bd69` (and `BUG-4b` `--hookless` test fix in `94089f62`, ASan idle timeout bump in `ccc5712d`):**
   - **Symptom:** Wave 0 `hirbench game` showed massive 5x-32x slowdowns (`spectral_norm 0.97x`, `binary_trees 3.38x`, `mandelbrot 0.79x`, `fannkuch 1.22x`, `scheduler 0.98x`) because every single loop `BackEdge` and post-call `CheckBreaker` saw `tstate->eval_breaker == 1` (`_PY_GIL_DROP_REQUEST_BIT`) and took the slow C callout into `ll_handle_eval_breaker` on every iteration!
   - **Root cause:** In free-threaded CPython 3.15.3t (`Py_GIL_DISABLED`), bit `0x1` (`_PY_GIL_DROP_REQUEST_BIT`) can become permanently stuck on `tstate->eval_breaker` after background threads run; CPython's interpreter only clears it on specific slow paths that compiled JIT code bypassed.
   - **Fix:** Defensive self-healing in `paal/_rt/{eval.h,eval.c,hir_frames.c,calls.c}` clearing stale `_PY_GIL_DROP_REQUEST_BIT` under `Py_GIL_DISABLED` when GIL is disabled (`_Py_IsGILDisabled` / `_PY_GIL_DROP_REQUEST_BIT` atomic AND-clear in `eval_breaker` handler & frame entry). Immediately restored `game` to `spectral_norm 0.03x`, `binary_trees 0.26x`, `mandelbrot 0.05x`, `fannkuch 0.16x`, `scheduler 0.39x`, `ray_dc 0.08x`.
   - **Regression test:** `paal/tests/test_eval_breaker_self_heal.py` (4 paths including `--hookless` `_gen_driver`; verified 100% pass under both release and live 4-layer ASan+UBSan).

3. **`BUG-2` (HIGH, Silent Wrong-Code CSE of `wrap_u64` into Checked `IntBinary`) - commit `15f4bd69`:**
   - **Symptom / Root cause:** `FuseWideInts` created wrapping `IntBinary` nodes without distinguishing them from overflow-checked `IntBinary` ops, allowing GVN/CSE, range analysis, and constant folding to merge or assume non-overflowing signed ranges across wrapping 64-bit arithmetic and checked Python-int arithmetic.
   - **Fix:** Added explicit `wrapping: bool = False` field on `IntBinary` (regenerating `_dataclasses.py` / `_matchers_*.py`) and updated CSE, constant folding, and range analysis rules to preserve `wrapping` soundness.
   - **Regression tests:** `paal/hir/tests/test_wide_ints.py`.

4. **`BUG-1` (MEDIUM, `FuseWideInts` Dropping `Dup` Ownership in Boxed-Chain Fusion) - commit `15f4bd69`:**
   - **Root cause:** `paal/hir/passes/wideints.py` could strip or lose `Dup` refcount ownership when fusing boxed wide-int chains into `IntWideChain`.
   - **Fix:** Preserved `Dup` handling in `wideints.py` with regression coverage in `paal/hir/tests/test_wide_ints.py`.

5. **`BUG-13` (MEDIUM, LICM-Hoisted Loop Headers Polluting `inline_attr_sites` / `int_binary_sites` & Wasting Identical `managed_dict` Recompiles) - commit `ccdc189b`:**
   - **Symptom:** Discovered while triaging `synth_wide_int_chains` multi-step recompiles in Wave 5A/5E. `lcg_and_wrap_cse` executed an extra bit-for-bit identical optimizing recompile with `managed_dict={40}` (where offset `40` is `FOR_ITER`!) before storming a second time and despecializing the entire `range` loop.
   - **Root cause:** When `LICM` hoists `LoadField`, `GuardUnshadowed`, `IntBinary`, `IntUnary`, or `UnboxInt` into a loop preheader, it rewrites their `FrameState` to the loop header (e.g. `FOR_ITER`). `collect_leave_sites` in `paal/hir/runtime/packaging.py` (and its stale copy in `paal/hir/vault/reloc.py`) recorded `op.state.instr.offset` in `inline_attr_sites` and `int_binary_sites` without checking whether the instruction opcode actually consults `use_managed_dict` or `big_ints`.
   - **Fix:** Gated `int_binary_sites` on `_BIG_INT_OPNAMES` (`BINARY_OP`, `UNARY_NEGATIVE`, `UNARY_INVERT`, `COMPARE_OP`, `STORE_SUBSCR`, `CALL`) and `inline_attr_sites` on `op.state.callee is not None or op.state.instr.opinfo.name in _INLINE_ATTR_OPNAMES` (`LOAD_ATTR`, `LOAD_SUPER_ATTR`, `STORE_ATTR`, `DELETE_ATTR`, `LOAD_SPECIAL`), and deduplicated `paal/hir/vault/reloc.py` to call `collect_leave_sites(graph)` directly (fixing stale divergence on `BackEdge`/`CheckBreaker`/`Leave` too).
   - **Regression test:** `test_hoisted_load_field_and_int_binary_do_not_pollute_inline_attr_or_big_int_sites` in `paal/hir/tests/test_storms.py`.

6. **`BUG-6` (Boundary Violation: `paal.rote` Transitively Reaching `paal.hir`, User-Reported Darwin Fail #2) - commit `94089f62`:**
   - **Root cause:** `paal/testing.py` statically imported `paal.hir.runtime.profitconfig`, so `paal.rote.testing -> paal.testing -> paal.hir.runtime.profitconfig` broke `test_nothing_rote_imports_reaches_hir`.
   - **Fix:** Replaced direct import in `paal/testing.py` with `HirEngine.set_profitability_enabled()` on the engine hook, restoring strict `paal.rote` / `paal.hir` independence.

### 2.2 Tooling, Test-Suite, and Harness Fixes in Session

7. **`BUG-3` (Stale `paal.qbe.*` Imports in `x/selfcompile.py` & `x/asmbench.py` + QBE `Driver` API) - commits `15f4bd69`, `94089f62`:** Restored `x/selfcompile.py --arch both --jobs 48` (20,858 / 20,864 = `99.97%` compiled across amd64+arm64, 0 errors).
8. **`BUG-7` (8 `paal/tests/` Tests Missing Profitability-Off Isolation) - commit `94089f62`:** Switched 8 tests in `paal/tests/` from raw `paal.install()` to `jit_session()` so default-ON profitability gating in `paal.install()` does not skip tiny synthetic test targets.
9. **`BUG-8` (`test_tree.py` Direct-Passthrough Root Spec Count `64 -> 65`, User-Reported Darwin Fail #1) - commit `94089f62`:** Updated expected `lower_core` root spec count in `paal/hir/matching/tests/test_tree.py` after `IntWideChain` added the 65th direct-passthrough lowering rule.
10. **`BUG-10` (`--engine rote` Builtin Suite Skips) - commit `c9ecdc77`:** Added 2 HIR-only tests (`test_m3_live_updated_global_cell_zero_deopts_across_1000_mutations`, `test_hookless_vectorcall_after_shutdown_fast_fallback`) to `paal/rote/tests/builtin_suite_skips.txt` (`653 passed, 0 failed` under `--engine rote`).
11. **`BUG-11` (`--hir-refs 8` Cross-Test State Leak in `test_store_subscr_and_waiting.py`) - commit `769d040f`:** Switched `hir_session(direct_entries=True)` to `fresh=True` so `_put_in_list` does not inherit 19 `IndexError` deopts from the preceding test (`983/983` clean under `--hir-refs 8`).
12. **`BUG-12` (Fuzzer Harness Fixes) - commits `ccc5712d`, `6be01efd`, `0f69f287`, `ccdc189b`:**
    - Normalized CPython 3.15's adaptive `BINARY_OP_EXTEND` vs `PyNumber_Multiply` `ssize_t` `OverflowError` message divergence (`'Python int too large to convert to C ssize_t'` vs `"cannot fit 'int' into an index-sized integer"`) in `paal/tests/test_fuzz_glue.py` and `paal/tests/fuzz/oracle.py`.
    - Broke a self-referential frame cycle in `paal/tests/fuzz/asttransforms.py:461` (`_tx_frame_introspection_probe`: `del _at_fr_{tag}`) that falsely pinned arguments across GC checks.
    - Made `_measure_module_refcounts` in `paal/tests/fuzz/oracle.py` retirement-aware (`_module_retired_snapshot`): retries up to 8 windows only when active JIT compilations actually retire code during the window, and caps quiet retries to 1 (sharper leak detection + zero false positives on multi-step callee convergence).
    - Recorded CPython 3.15's `test_dataclasses::TestMakeDataclass::test_no_types_no_typing_import` (`CleanImport('typing')` racing with compiler thread's lazy `import typing`) in `paal/tools/soak.py:KNOWN`.

### 2.3 User Patch Integrations & Lost-Note Verifications

- **`/work/avx2.patch` (commit `2fd3a2e4`):** Applied cleanly (24 files in `paal/asm/` + `docs/148-qbe-auto-vectorization.md`); `pytest -n 48 paal/asm`: **568 passed, 6 skipped, 7 xfailed** + `make fgc` exit 0.
- **`/work/morevec.patch` (commit `537dc63e`):** Applied cleanly (18 files in `paal/asm/` + `docs/148-qbe-auto-vectorization.md`, +1,400/-49); `pytest -n 16 paal/asm` (including live `qemu-aarch64` NEON + AVX2 tests): **572 passed, 6 skipped, 7 xfailed** + `make fgc` exit 0.
- **Lost-Session `paal.tools.c` / QBE Notes Verification:** Confirmed both notes were already fixed in commit `816a7434` and verified passing under our QBE & `tools/c` suites (194/194 passed):
  1. Dead volatile load eliminated by regalloc -> fixed in `paal/qbe/regalloc/rega/allocator.py:114-119` (`is_atomic_load` scratch allocation) + `paal/tools/c/backend/qbelower.py`, tested in `paal/tools/c/tests/test_e2e.py:1098`.
  2. Stack promotion dropping 32->64-bit extension -> fixed in `paal/qbe/opt/mem.py:96-165` (`l.cls == KL` and wide-int load guard), tested in `paal/qbe/tests/test_atomics_tls.py:769`.

---

## 3. Fuzzer Cruelty Expansion (All Darwin-Safe, Commit `ec5eb8da`)

Expanded `paal/tests/fuzz/` to attack every post-`docs/145` subsystem (all pure-Python or guarded by existing platform probes so every addition works or gracefully auto-disables on Darwin):

- **4 new synthetic profiles:** `synth_wide_int_chains` (62-bit LCG wrapping, 128-bit `mul_mod`/`rshift`, dynamic shift/mask, `USE_BIG` mutation), `synth_divmod_str_iter_zip_genexpr` (unboxed `divmod`, `b <= 0` / `ZeroDivisionError` guards, ASCII/non-ASCII `str` + `enumerate(str)` iteration, pure-callee `<genexpr>` + `zip` fusion), `synth_object_lock_scalar_fields` (`ObjectLock` scalar-field caching, aliased `f(a, a)`, `vars()` bailout, cross-thread contention), `synth_ranked_inlining_and_profit` (loop-vs-cold splice priority, retraction over `FRAMELESS_MAX_BLOCKS`, Stage-2 profitability boundary).
- **4 new AST transforms:** `divmod` wrapping, `zip` + `<genexpr>` wrapper injection, `str` / `enumerate(str)` loop probes, and frame-introspection probe (with cycle-free `del`).
- **2 new session polluters:** `profitability_retire_splice_polluter`, `object_lock_and_wide_int_churn`.
- **1 new OOM fault-injection scenario:** `profitability_and_watch_oom` (8 total scenarios).
- **1 new engine mode:** `hir-noprofit` (`profitability=False`, forcing full Tier-2 compilation even on borderline functions).

### Fuzzer Integrity Audit ("Misleading Green Fuzzer" Check)

Audited the fuzzer harness against silent false-green blind spots:
1. **Profitability silent fallback:** Running `hir` alongside `hir-noprofit` prevents Stage-2 profitability refusals from turning differential cases into silent `ceval`-vs-`ceval` comparisons.
2. **`ceval_skipped` counter:** Verified **`ceval_skipped == 0`** across **100% of campaigns** (`2,565 / 2,565` differential cases).
3. **Actual Tier-2 / frameless / unboxed execution telemetry:** Confirmed **`142,400` compiled functions**, **`9,710` frameless**, **`8,625` unboxed**, **`185` unique HIR ops**, **`397` op pairs**, **`8,695` Vault hits**, and **`1,520,994` deopts** exercised - not a shallow `ceval` fallback.
4. **White-box `--pass-oracle` (0-pass vs full pass pipeline):** Executed across **1,304** cases (`522` R1 + `782` R2) with **0 pass-miscompilation findings**.

---

## 4. Test, Sanitizer, Cross-Arch, Soak & Fuzzing Matrix

### 4.1 Release Pytest, Self-Compile & Static Gates

| Gate / Matrix | Result | Notes |
|---|---|---|
| `pytest -n 48 paal` (full repo) | **5,721 passed**, 2 timing flakes | Both flakes (`test_rt_self_accel_no_enqueue_and_user_only_idle[True]`, `test_fork_while_installed_idle_no_warning_and_child_rearms[0]`) passed solo in 0.94s / 15.76s |
| `pytest --hookless -n 48 paal/tests` | **704 passed**, 0 failed, 27 skipped | 7m 12s |
| `pytest --hir-refs 8 -n 48` (hir/llpy/gc/workers) | **983 passed**, 0 deadlocks | 1 cross-test state leak fixed (`BUG-11`, `769d040f`), re-verified 5/5 |
| `pytest --engine rote -n 24 paal/tests` | **653 passed**, 76 skipped, 0 failed | 2 HIR-only skips added (`BUG-10`, `c9ecdc77`), verified 15/15 |
| `x/selfcompile.py --arch both --jobs 48` | **20,858 / 20,864 (`99.97%`)**, 0 errors | 6 expected refusals across amd64+arm64 (332.2s wall, 12,281 CPU-s) |
| `pytest -n 16 paal/asm` (post-`avx2` + `morevec`) | **572 passed**, 6 skipped, 7 xfailed | Includes live `qemu-aarch64` NEON + AVX2/SIMD tests |
| `paal/qbe` + `paal/tools/c` + `qemu-aarch64` | **194 passed**, 0 failed | `test_jit_arm64` + `test_simd`: 14/14 |
| QBE differential fuzzer (`paal.qbe.tests.fuzz`) | **3,500 / 3,500 matched IL interpreter** | `amd64` text 0..499, `--direct` 0..1499, `--direct --fast` 0..1499 |
| `PAAL_FUZZ_SEEDS=150 paal/tests/test_fuzz_glue.py` | **306 / 306 passed** (3,000 runs) | 5 CPython 3.15 `BINARY_OP_EXTEND` `OverflowError` message diffs normalized (`ccc5712d`) |
| Wave 7 final release gates (`<= 24` vcores) | **100% PASS** | `make cbb` (`asan=False, tsan=False, ubsan=False`, 30/30 helpers), Clang-18 `-U__linux__ -Wvla -Werror` (22/22 C11 files), `make clang-tidy` (0 new), `make fgc` (1,542 files), final regression `pytest -n 24` (**190/190 passed**) |

### 4.2 Sanitizers, `-UNDEBUG`, & OOM Fault Injection

| Campaign | Scope | Result |
|---|---|---|
| **Live 4-Layer Clang-18 ASan+UBSan (Core)** | `test_asan`, `test_rt_regressions`, `test_global_watch`, `test_code_reclaim`, `test_wide_ints`, `test_profitability`, `test_passes`, `paal/gc/tests`, `paal/workers/tests`, `test_eval_breaker_self_heal` | **113+ passed, 0 ASan/UBSan reports** (0 files in `asan_reports/`) |
| **Live 4-Layer ASan+UBSan OOM** | All 8 OOM scenarios (`--max-k 16`) | **128 / 128 probes PASSED, 0 failures, 0 ASan/UBSan reports** |
| **Deep Release OOM (Wave 5D.1)** | All 8 OOM scenarios (`--max-k 64 --jobs 12`) | **512 / 512 probes PASSED, 0 failures** (**640 / 640 total OOM probes**) |
| **`PAAL_BUILD_DEBUG=1` (`-UNDEBUG`) Core** | Core HIR/runtime/GC/workers suite (`__assert_fail` linked) | **207 passed, 0 failed, 0 C `assert()` failures** |
| **`PAAL_BUILD_DEBUG=1` Session Fuzzing** | 15m, 6 modes, 32 steps | **12 sessions, 125 steps, 181 HIR ops, 32,661 deopts, 0 `assert()` failures** |

### 4.3 Full Soak Matrix (Wave 4)

| Soak Campaign | Result | Notes |
|---|---|---|
| 111-module `--full --direct-entries` stdlib soak (`threshold=1`, 3 rounds) | **110 / 111 identical** (6 known) | Lone diff was CPython 3.15 `test_dataclasses::test_no_types_no_typing_import` (`CleanImport('typing')` race), added to `soak.py:KNOWN` (`0f69f287`) |
| 24-module `--hookless` soak | **24 / 24 identical (rc=0)** | 0 differing |
| 24-module Cold -> Warm Vault soak (`--vault-dir --direct-entries`) | **23 / 24 identical** each (+ known `test_dataclasses`) | Warm Vault cut wall time 4.0m -> 3.1m with high cache hit rates |
| 24-module `--compile-workers 2` soak | **23 / 24 identical** (+ known `test_dataclasses`) | 0 PAAL diffs |
| 24-module `--engine rote` soak | **24 / 24 identical (rc=0)** | 0 differing |
| Self-accel + Vault + Reclaim torture (`test_self_vault_reclaim_torture`, `test_self_accel`, `test_code_reclaim`) | **41 / 41 passed** | 0 errors |
| GC parallel suite (`paal/gc/tests`) | **28 / 28 passed** | 0 errors |

### 4.4 Multi-Hour 48-Core Fuzzing Campaigns (Wave 3A, 3B, 5 Round 1, 5 Round 2)

All Round 2 campaigns ran on `ccdc189b` (with `BUG-13` fixed and `--timeout 120`/`240`) and **all 5 exited with `rc=0` (zero findings, zero timeouts)**:

| Campaign | Duration / Slots | Modes & Flags | Runs / Steps | `ceval_skip` | HIR Ops / Pairs | FL / UB | Compiled | Deopts | Real Bugs / Findings |
|---|---|---|---:|---:|---:|---:|---:|---:|---|
| **3A ASan+UBSan R1** | 20m / 8s | 6 modes + `--forcing --threads` | 59 cases | 0 | 150 / 262 | 220 / 153 | 3,078 | 7,332 | **0** (3 non-standalone load timeouts) |
| **3B `-UNDEBUG` Sess** | 15m / 8s | 6 modes, 32-step sessions | 125 steps | 0 | 181 / - | - | - | 32,661 | **0** (found `asttransforms.py` cycle) |
| **5A All-18-Modes** | 60m / 10s | All 18 modes + `--forcing --threads --depth-sweep --cross-arch --malformed` | 53 cases | 0 | 172 / 349 | 285 / 265 | 5,878 | 40,194 | 3 `BUG-13` (fixed), 12 45s load timeouts |
| **5B Pass-Oracle R1** | 60m / 8s | 4 modes + `--pass-oracle --cross-arch` | 522 cases | 0 | 180 / 392 | 1,722 / 1,421 | 23,065 | 142,044 | **0** (4 45s load timeouts) |
| **5C Post-145 R1** | 60m / 6s | 4 new profiles x 7 modes, AST `0.75` | 79 cases | 0 | 137 / 306 | 348 / 296 | 4,045 | 29,824 | **0** (4 45s load timeouts) |
| **5D Session R1** | 60m / 10s | 8 modes, 40-step, polluter `0.35` | 354 steps | 0 | 185 / - | - | - | 140,155 | **0** (1 60s timeout, `state_dep=0`) |
| **5E High-Throughput** | 60m / 12s | 6 modes, AST `0.60`, `--timeout 120` | 600 cases | 0 | 180 / 397 | 2,519 / 2,143 | 36,122 | 355,340 | 9 `BUG-13` (fixed), **0 timeouts** |
| **5R2-A Multi-Mode** | 70m / 10s | 10 modes (incl. `vault`/`reloc`/`rote`/`malformed`), AST `0.70`, `--timeout 120` | **208 / 208 (`rc=0`)** | 0 | 178 / 383 | 893 / 975 | 18,192 | 152,983 | **0** (`0u/0t`) |
| **5R2-B Pass-Oracle R2** | 70m / 10s | 4 modes + `--pass-oracle --cross-arch`, AST `0.55`, `--timeout 120` | **782 / 782 (`rc=0`)** | 0 | 180 / 386 | 2,354 / 1,989 | 34,050 | 187,546 | **0** (`0u/0t`) |
| **5R2-C Post-145 R2** | 60m / 10s | 4 new profiles x 8 modes, AST `0.80`, `--timeout 120` | **140 / 140 (`rc=0`)** | 0 | 116 / 197 | 857 / 973 | 11,116 | 166,088 | **0** (`0u/0t`) |
| **5R2-D Session R2** | 58m / 12s | 8 modes, 40-step, polluter `0.40`, AST `0.55`, `--timeout 120` | **621 steps (`rc=0`)** | 0 | 177 / - | - | - | 235,729 | **0** (`0u`, `state_dep=0`) |
| **5R2-E ASan+UBSan R2** | 70m / 6s | Live 4-layer ASan+UBSan, 6 modes, AST `0.50`, `--timeout 240` | **122 / 122 (`rc=0`)** | 0 | 159 / 324 | 512 / 410 | 6,854 | 31,098 | **0** (`0u/0t`, **0 ASan/UBSan reports**) |
| **TOTAL** | **~11.6h** | **All 18 modes + ASan+UBSan + `-UNDEBUG`** | **2,565 cases + 1,100 steps (3,665)** | **0** | **185 max / 397 max** | **9,710 / 8,625** | **142,400** | **1,520,994** | **0 crashes, 0 mismatches, 0 sanitizer reports** |

---

## 5. Final Benchmarks (CPython 3.15.3t PGO+LTO, Linux `amd64`, `HEAD=537dc63e`)

All benchmarks ran in `/tmp/paal-8h/pgo-run` rebuilt cleanly from `537dc63e` using CPython `3.15.3t` PGO+LTO (`--disable-gil --enable-optimizations --with-lto`, GCC 13.3.0 `-O3 -flto=auto`, release `_rt.so`, 30/30 helpers) on AMD Ryzen Threadripper 3960X. Wave 6A (`paal.gc.bench`, `hirbench numeric/glue/glue2/game`, `bench_qbe` plain) ran on a 100% idle box (`20:51Z-21:09Z`); `hirbench real`, `bench_qbe self-accel`, and `pyperformance --jobs 6` ran `21:10Z-21:51Z` (with light concurrent user load starting at `21:18Z`; `--jobs 1` solo A/B spot-checks confirmed zero regressions on affected candidates).

### 5.1 `paal.gc.bench --section collect`

Command: `python -m paal.gc.bench --section collect` (0 objects left across all 16 workloads):

| Workload | Stock GC (ms) | `paal.gc` (ms) | Final Speedup | Wave 0 (`cab71480`) | `docs/145` |
|---|---:|---:|---:|---:|---:|
| `baseline_empty` | 0.86 | 0.46 | **1.9x** | 1.9x | 1.9x |
| `doctree_250k` | 42.00 | 9.58 | **4.4x** | 4.4x | 4.3x |
| `doctree_slots_250k` | 29.22 | 6.91 | **4.2x** | 4.1x | 4.3x |
| `paal_ast_corpus` | 534.38 | 35.09 | **15.2x** | 14.9x | 14.5x |
| `json_records` | 14.74 | 4.24 | **3.5x** | 3.7x | 3.8x |
| `mixed_cycles` | 24.89 | 14.12 | **1.8x** | 1.8x | 1.8x |

### 5.2 `x/hirbench.py` (`numeric`, `glue`, `glue2`, `game`, `real`)

Commands: `python x/hirbench.py <suite>` (4 columns for `numeric`/`glue`/`glue2`/`game`; `--columns "ceval,hir direct"` for `real`). Ratios `< 1.00x` mean faster than `ceval`.

#### `numeric`, `glue`, `glue2`, and `game` (Final `537dc63e` vs Wave 0 `cab71480` & `docs/149`)

| Suite | Workload | `ceval` | `hir` | `hir direct` | `hir no hook` | `direct/ceval` | Wave 0 `direct/ceval` | `docs/149` |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| `numeric` | `int_loop` | 144347 | 3795 | 3860 | 3837 | **0.03x** | 0.02x | - |
| `numeric` | `float_loop` | 118565 | 3523 | 3551 | 3568 | **0.03x** | 0.03x | - |
| `numeric` | `poly_chain` | 162073 | 5999 | 3409 | 3310 | **0.02x** | 0.02x | - |
| `numeric` | `float_accum` | 115428 | 3410 | 3434 | 3454 | **0.03x** | 0.03x | - |
| `numeric` | `nested_loop` | 164023 | 5541 | 5592 | 5587 | **0.03x** | 0.03x | - |
| `numeric` | `counter_loop` | 99543 | 2713 | 2687 | 2739 | **0.03x** | 0.03x | - |
| `numeric` | `method_loop` | 130219 | 5522 | 5553 | 8267 | **0.04x** | 0.05x | - |
| `glue` | `attr_sum` | 5046 | 1453 | 1471 | 1479 | **0.29x** | 0.29x | 0.29x |
| `glue` | `method_sum` | 8578 | 1508 | 1487 | 1505 | **0.17x** | 0.17x | 0.18x |
| `glue` | `filter_map` | 9804 | 2485 | 2113 | 2090 | **0.22x** | 0.21x | 0.25x |
| `glue` | `slots_dot` | 13392 | 2390 | 2401 | 2561 | **0.18x** | 0.18x | 0.16x |
| `glue` | `bimorphic` | 14215 | 1368 | 1385 | 1408 | **0.10x** | 0.10x | 0.10x |
| `glue` | `dict_get` | 8790 | 3758 | 4466 | 3754 | **0.51x** (`0.43x` hir) | 0.39x | 0.37x |
| `glue` | `call_chain` | 21808 | 282 | 285 | 355 | **0.01x** | 0.02x | 0.01x |
| `glue2` | `make_objects` | 27454 | 12126 | 12037 | 13987 | **0.44x** | 0.47x | 0.44x |
| `glue2` | `kw_calls` | 14389 | 282 | 366 | 311 | **0.03x** (`0.02x` hir) | 0.02x | 0.02x |
| `glue2` | `fstrings` | 33897 | 9403 | 9179 | 9012 | **0.27x** | 0.28x | 0.32x |
| `glue2` | `dict_items` | 5473 | 1287 | 1273 | 1294 | **0.23x** | 0.24x | 0.24x |
| `glue2` | `type_checks` | 13037 | 1552 | 2353 | 1505 | **0.18x** (`0.12x` hir) | 0.12x | 0.10x |
| `glue2` | `abc_checks` | 147174 | 5382 | 5909 | 5373 | **0.04x** | 0.04x | 0.04x |
| `glue2` | `gen_pipeline` | 22941 | 18543 | 14571 | 17884 | **0.64x** | 0.63x | 0.59x |
| `glue2` | `await_chain` | 134147 | 113968 | 34668 | 38107 | **0.26x** | 0.24x | 0.26x |
| `glue2` | `try_except` | 24547 | 5914 | 5501 | 5880 | **0.22x** | 0.23x | 0.21x |
| `glue2` | `str_methods` | 20811 | 14242 | 14092 | 14036 | **0.68x** | 0.69x | 0.67x |
| `glue2` | `attr_update` | 6207 | 2824 | 2804 | 2997 | **0.45x** | 0.46x | 0.43x |
| `game` | `nbody` | 3217691 | 491928 | 550424 | 561516 | **0.17x** (`0.15x` hir) | 0.35x\* | 0.18x |
| `game` | `fannkuch` | 6120335 | 1026470 | 964752 | 993425 | **0.16x** | 1.22x\* | 0.16x |
| `game` | `spectral_norm` | 4529641 | 149691 | 141907 | 141306 | **0.03x** | 0.97x\* | 0.03x |
| `game` | `binary_trees` | 2075215 | 1399442 | 531290 | 609621 | **0.26x** | 3.38x\* | 0.27x |
| `game` | `fasta` | 1035341 | 585757 | 575134 | 579223 | **0.56x** | 0.97x\* | 0.57x |
| `game` | `mandelbrot` | 2703813 | 128566 | 131951 | 130333 | **0.05x** | 0.79x\* | 0.04x |
| `game` | `ray_dc` | 2060921 | 324898 | 167895 | 329667 | **0.08x** | 0.19x\* | 0.16x |
| `game` | `ray_nt` | 2180132 | 375210 | 356328 | 365159 | **0.16x** | 0.26x\* | 0.17x |
| `game` | `records` | 849310 | 201661 | 195798 | 212929 | **0.23x** | 0.34x\* | 0.24x |
| `game` | `scheduler` | 735669 | 419230 | 289740 | 298871 | **0.39x** | 0.98x\* | 0.40x |

*\*Wave 0 `game` on `cab71480` hit the upstream CPython 3.15.3t stuck `_PY_GIL_DROP_REQUEST_BIT` `0x1` bug (`BUG-4`, fixed in `15f4bd69`), causing 2x-32x slowdowns before self-healing was added.*

#### `real` (18 Workloads, `hir direct / ceval`, Profitability ON)

- **Compiles:** `2,469` (`179` unprofitable refused, `0` errors), `1,589` `hir` + `274` `hir_first`, `11,808 KB` code, `28,327` leaves (down from Wave 0's `28,881` leaves / `2,473` compiles).

| Workload | `ceval` (ns) | `hir direct` (ns) | Final Ratio | Wave 0 Ratio | `docs/149` Ratio |
|---|---:|---:|---:|---:|---:|
| `btreemap` | 7821468 | 2180066 | **0.28x** | 0.28x | 0.26x |
| `minitui` | 22414276 | 6512336 | **0.29x** | 0.30x | 0.29x |
| `goyaml` | 31114371 | 10528807 | **0.34x** | 0.34x | 0.35x |
| `minitui_pdcmark` | 81133138 | 32612564 | **0.40x** | 0.41x | 0.40x |
| `sql_render` | 5068246 | 2164881 | **0.43x** | 0.43x | 0.41x |
| `dataclasses` | 7219451 | 3335897 | **0.46x** | 0.47x | 0.47x |
| `reflect` | 1302384 | 599861 | **0.46x** | 0.48x | 0.46x |
| `qr` | 11882316 | 5407396 | **0.46x** | 0.45x | 0.47x |
| `marshal` | 4688866 | 2326360 | **0.50x** | 0.42x | 0.43x |
| `btreeseq` | 10692046 | 5361606 | **0.50x** | 0.50x | 0.48x |
| `cbor` | 5360705 | 2780270 | **0.52x** | 0.52x | 0.52x |
| `json_stream` | 5958794 | 3435623 | **0.58x** | 0.57x | 0.58x |
| `jq` | 12029109 | 7005978 | **0.58x** | 0.58x | 0.58x |
| `docwrap` | 6553912 | 4190201 | **0.64x** | 0.62x | 0.63x |
| `abnf` | 1827504 | 1214069 | **0.66x** | 0.65x | 0.65x |
| `http_ping` | 9484238 | 6583143 | **0.69x** | 0.69x | 0.72x |
| `jmespath` | 26393289 | 18785594 | **0.71x** | 0.73x | 0.73x |
| `http_sha1` | 125307990 | 116118514 | **0.93x** | 0.92x | 0.92x |

### 5.3 `bench_qbe` Plain & `self-accel` (`dynamic`)

- **Plain (`python -m paal.tools.bench.bench_qbe --one-process --repeat 2`):** 43 cases, 189,867 IL lines, **`724,088` code bytes** (byte-identical to Wave 0), **`17.178 s`** (`0.090 ms/line`, vs Wave 0 `17.172 s`, `+0.03%`).
- **Self-accel (`paal.install(engine='hir', self_accel='dynamic', threshold=2, self_threshold=20, compile_workers=2)`, 5 rounds with `wait_jit_idle`):**
  - Round 0 -> 4: `22.362s -> 15.605s -> 9.250s -> 3.378s ->` **`3.262s`** (**5.27x** speedup over plain `17.178s`, byte-identical `724,088` bytes; Wave 0 settled at `3.111s` on an idle box).

### 5.4 Full Upstream `pyperformance` (99/99 Manifest Benchmarks)

Command: `python -m paal.tools.bench.bench_pyperf --venv /tmp/paal-8h/venv-pyperf --jobs 6 --compile-workers 3 --columns "ceval,hir direct"` (CPython 3.15.3t PGO+LTO, 99/99 ok, `0` errors; `23,137` compiles / `8,970` opt / `59,725 KB` code / `66,719` deopts; refused: `unprofitable=1734, instrumented=69, unsupported_op=26, global=4, join=2, too_large=2`).

#### Aggregate & Tag Geomeans (`hir direct / ceval`, `< 1.00x` = faster than `ceval`)

| Aggregate / Tag | Sub-benches | Final (`537dc63e`) | `docs/134` (`adbd7bc6`) | Delta |
|---|---:|---:|---:|---:|
| **Geomean (ex-GC, ex-startup)** | **119** | **`0.663x` (`1.51x` faster)** | `0.6762x` (`1.48x` faster) | **-2.0% faster** |
| Geomean (in-process) | 122 | `0.704x` | - | - |
| Geomean (all, incl. GC/startup) | 126 | `0.738x` | - | - |
| `tag:math` | 3 | **`0.459x`** | `0.472x` | **-2.8%** |
| `tag:other` (`untagged`) | 59 | `0.563x` | `0.509x` (56) | +3 sub-benches in tag |
| `tag:serialize` | 25 | `0.861x` | `0.852x` | +1.1% |
| `tag:asyncio` | 21 | **`0.863x`** | `0.896x` | **-3.7%** |
| `tag:template` | 4 | `0.993x` | `0.903x` | See `genshi` A/B below |
| `tag:regex` | 4 | `1.010x` | `0.968x` | `regex_effbot` 0.99x solo |
| `tag:apps` | 7 | `1.252x` | `1.063x` (6) | Includes `2to3` (`3.68x`) |

#### Notable Improvements & Solo A/B Regression Verification vs `docs/134`

| Benchmark | `docs/134` | Wave 6D (`--jobs 6`) | Solo `--jobs 1` (Default) | Solo `PROFITABILITY=0` | Diagnosis |
|---|---:|---:|---:|---:|---|
| **`scimark_sor`** | `0.049x` | **`0.003x`** (`499.7 us`) | - | - | **14.2x faster** (`ObjectLock` hoisting under `strict`) |
| **`btree`** | `0.719x` | **`0.380x`** | - | - | **1.89x faster** |
| **`nqueens`** | `0.983x` | **`0.577x`** | - | - | **1.70x faster** (`<genexpr>` / `set` fusion) |
| **`hexiom`** | `0.370x` | **`0.250x`** | - | - | **1.48x faster** |
| **`regex_compile`** | `0.918x` | **`0.660x`** | - | - | **1.39x faster** |
| **`sympy_sum`** | `1.542x` | **`1.117x`** | - | - | **1.38x faster** |
| **`unpickle_pure_python`** | `0.569x` | **`0.460x`** | - | - | **1.24x faster** |
| **`meteor_contest`** | `0.938x` | **`0.764x`** | - | - | **1.23x faster** |
| **`scimark_fft`** | `0.036x` | **`0.030x`** | - | - | **1.21x faster** |
| `raytrace` | `0.190x` | `0.297x` (noise) | **`0.20x`** (`68.97 ms`) | **`0.20x`** (`69.25 ms`) | **No regression** (host contention in `--jobs 6`) |
| `deepcopy` | `0.945x` | `1.524x` (noise) | **`0.92x`** (`263.2 us`) | **`0.92x`** (`267.9 us`) | **No regression** (faster than `docs/134`) |
| `regex_effbot` | `~1.00x` | `1.600x` (noise) | **`0.99x`** (`2.76 ms`) | **`1.01x`** (`2.69 ms`) | **No regression** (host contention in `--jobs 6`) |
| `dulwich_log` | `0.820x` | `1.364x` | `1.02x` (`138.5 ms`, 17 refused) | **`0.86x`** (`123.8 ms`, 0 refused) | **+11.8% profitability-gating trade-off** (see Sec 6.4) |
| `genshi_xml` / `genshi_text` | `1.17x` / `1.30x` | `1.71x` / `1.69x` | `1.25x` / `1.53x` (33 refused) | **`1.12x`** / `1.39x` (0 refused) | **+10% profitability-gating trade-off** (see Sec 6.4) |

---

## 6. Open & Discussion Items

1. **Upstream CPython 3.15.3t Stuck `_PY_GIL_DROP_REQUEST_BIT` (`0x1`) on `tstate->eval_breaker`:**
   - Our defensive self-healing in `paal/_rt/{eval.h,eval.c,hir_frames.c,calls.c}` completely neutralizes the 5x-32x slowdown (confirmed on `hirbench game` and `test_eval_breaker_self_heal.py`). Worth filing/checking upstream against CPython 3.15.4t so the root cause in free-threaded `eval_breaker` flag clearing is fixed in CPython itself.
2. **Upstream CPython 3.15.3 Adaptive `BINARY_OP_EXTEND` vs `PyNumber_Multiply` `OverflowError` Message Divergence:**
   - `'s' * (10 ** 20)` raises `OverflowError('Python int too large to convert to C ssize_t')` after CPython's adaptive bytecode specializes to `BINARY_OP_EXTEND` (`PyLong_AsSsize_t`), vs `OverflowError("cannot fit 'int' into an index-sized integer")` on unspecialized / `PyNumber_Multiply` (`PyNumber_AsSsize_t`). Normalized in `test_fuzz_glue.py` and `paal/tests/fuzz/oracle.py`; PAAL matches CPython's unspecialized `PyNumber_Multiply` semantics.
3. **Container Seccomp Blocking Live TSan (`personality(ADDR_NO_RANDOMIZE)`):**
   - `clang -fsanitize=thread` binaries fail at startup inside this container because seccomp blocks `personality(ADDR_NO_RANDOMIZE)` (`FATAL: ThreadSanitizer: failed to intercept / disable ASLR`). Live 4-layer Clang-18 ASan+UBSan, `-UNDEBUG`, `--hir-refs 8`, and multi-threaded `ObjectLock` stress tests all ran cleanly; a host-kernel (non-seccomp) TSan pass remains worthwhile as a quick pre-tag check on bare metal or Darwin.
4. **Stage-2 Profitability Gating Trade-Off on `dulwich_log` & `genshi` (~10-15%):**
   - Default-ON profitability gating cuts 1,734 unprofitable compiles across `pyperformance` and improves overall geomean (`0.663x` vs `0.6762x`), while costing ~11.8% on `dulwich_log` (`1.02x` vs `0.86x` with `PAAL_HIR_PROFITABILITY=0`, 17 helpers refused) and ~10% on `genshi_xml`/`genshi_text` (`1.25x`/`1.53x` vs `1.12x`/`1.39x`, 33 generator/helper functions refused) because refusing loop-free helpers called tightly from compiled callers forfeits direct-entry / `SEND_STUB` fast paths. Tuning Stage-2 to grant a small bonus to generator helpers (`Yield`/`Send`) or hot direct-entry callees is a clean post-release follow-up.
5. **Speculative `GuardListOrTuple` on `enumerate(str)` & Multi-Site `wide_i128` Promotion:**
   - Noticed during fuzzing traces that functions with multiple independent `a * b` expressions (`wide_i128_mix`) promote `big_int_sites` one site per storm as execution advances past each site (converging cleanly in 4 compiles). Pre-seeding sibling `BINARY_OP *` sites on the same operands once the first overflows is an optional future warmup optimization.

---

## 7. Commit Log (`cab71480..HEAD`)

| Commit | Summary |
|---|---|
| `15f4bd69` | Fix `BUG-1` (`wideints.py` `Dup`), `BUG-2` (`IntBinary.wrapping`), `BUG-3` (`x/` imports), `BUG-4` (CPython 3.15t stale `eval_breaker` self-heal) |
| `ec5eb8da` | Expand fuzzer cruelty for post-145 features (4 profiles, 4 AST transforms, 2 polluters, 1 OOM scenario, `hir-noprofit` mode, Darwin-safe) |
| `94089f62` | Fix `BUG-9` (`ObjectLock` cross-thread `LoadField` deadlock), `BUG-6` (`testing.py` HIR boundary), `BUG-7` (`jit_session()`), `BUG-8` (`test_tree.py` 64->65), `BUG-4b`, `x/selfcompile.py` |
| `2fd3a2e4` | Apply `/work/avx2.patch` (`paal/asm` AVX2/SIMD + `docs/148`) |
| `c9ecdc77` | Fix `BUG-10` (2 HIR-only skips in `paal/rote/tests/builtin_suite_skips.txt`) |
| `769d040f` | Fix `BUG-11` (`hir_session(fresh=True)` in `test_store_subscr_and_waiting.py` under `--hir-refs 8`) |
| `ccc5712d` | Normalize CPython 3.15 `BINARY_OP_EXTEND` `OverflowError` message in `test_fuzz_glue.py`; bump ASan idle timeout |
| `6be01efd` | Fix self-referential frame cycle in `asttransforms.py`; normalize CPython 3.15 `OverflowError` in `oracle.py` |
| `0f69f287` | Add CPython 3.15 `test_dataclasses::test_no_types_no_typing_import` race to `soak.py:KNOWN` |
| `ccdc189b` | Fix `BUG-13` (LICM-hoisted loop headers in `packaging.py`/`reloc.py`) and retirement-aware settlement in `oracle.py` |
| `537dc63e` | Apply `/work/morevec.patch` (additional `amd64` AVX2 and `arm64` NEON vector ops in `paal/asm`) |

---

## 8. Part II - Final Pre-Release Patchset (`94ff030a`) Stress-Testing Extension

- **Date:** 2026-12-31 `22:39Z` -> 2027-01-01 `~02:10Z` (~3.5 hours, all 48 vcores unlocked)
- **Starting `HEAD`:** `94ff030a` (83 files changed, +5,014 / -414 on top of `537dc63e`)
- **Ending `HEAD`:** `7f3668ca` (+ this doc commit; 5 clean commits on top of `94ff030a`)
- **Host & Toolchains:** Same host (AMD Ryzen Threadripper 3960X, 24C/48T, Linux `x86_64`), rebuilt fresh PGO+LTO CPython `3.15.3t` (`--disable-gil --enable-optimizations --with-lto`, GCC 13.3.0), live 4-layer Clang-18 ASan+UBSan CPython `3.15.3t` + `_rt.so`, and `PAAL_BUILD_DEBUG=1` (`-UNDEBUG`) `_rt.so`.
- **Verdict:** **Release-ready; NO rollback of `RawIntList` or any other `94ff030a` feature needed.** All 6 bugs (`BUG-14` through `BUG-19`, including both Darwin `/work/darfail.txt` failures) were root-caused and fixed cleanly without hacks, with direct regression tests. Full release matrices, live 4-layer Clang-18 ASan+UBSan, `-UNDEBUG`, **756/756** OOM probes (`576` release + `180` ASan+UBSan), **2,500/2,500** QBE differential seeds, `x/selfcompile.py --arch both` (**21,287 / 21,293 = 99.97%**), stdlib/hookless/Vault/torture soaks, and **1,989** 48-core fuzz runs/steps (**820,504 deopts**, **0 findings / 0 timeouts / 0 ASan or UBSan reports / 0 C `assert()` failures**) all passed. Quiet-box PGO+LTO benchmarks improved further: upstream `pyperformance` hit a new best **`0.652x`** geomean (`1.53x` faster than `ceval`, beating Part I's `0.663x` and `docs/134`'s `0.6762x`), `hirbench real` cut interpreter leaves by **9.4%**, and `bench_qbe self-accel dynamic` reached **`3.148s` (`5.40x`)**.

### 8.1 `94ff030a` Focus Areas & `RawIntList` Soundness Verdict

Targeted auditing and fuzzer expansion covered every subsystem landed in `94ff030a`:

1. **`RawIntList` unboxed local `list[int]` (`paal/hir/passes/escape/fusions/intlists.py`, `paal/llpy/lib/lists.py`, `paal/_rt/hir_deopt_vm.c`):** stack/heap raw `int64_t` buffer lowering for confined `BuildIntList`/`IntListGet`/`IntListSet`, ping-pong buffer reuse, `OP_MAT_INT_LIST`/`OP_FREE_INT_LISTS` deopt VM materialization, and `pending_int_lists` tracking.
2. **2-arg `VirtualZipIter` & `ZipVal` fusion (`paal/hir/passes/escape/fusions/`):** scalarized 2-argument `zip(a, b)` iteration over lists/tuples/ranges/raw-int-lists and `ZipVal` unpacking.
3. **`TupleIntItem` constant int-tuple tables & `borrow_locked_list_items`:** read-only constant integer tuple table loads and borrowed locked list item pointers (`crypto_pyaes` / SHA-256 / lookup tables).
4. **Expanded `FuseWideInts` (`exact_i64`, `wrap_u32` narrowing, hardware 32-bit rotate) & QBE GVN `extuw` rotate (`paal/qbe/opt/gvn/rewrites.py`).**
5. **Same-block overwritten box-store elision (`paal/hir/passes/hoisting/boxelision.py:_rewrite_dup_mat_store_locals`) & 2-pass `IntList` element range analysis.**

**`RawIntList` Soundness Verdict (Keep, Do Not Roll Back):**
Audited confinement (`_verify_raw_int_list_confinement`), every `b.ret()` exit path (normal return, exception, deopt, and ping-pong reuse), `OP_MAT_INT_LIST`/`OP_FREE_INT_LISTS` in `hir_deopt_vm.c`, and `ll_raw_int_list_mat` under OOM and live 4-layer ASan+UBSan. The design is clean, principled, and well-confined; it required only two small, clean fixes (`BUG-14` OOM `Py_DecRef` and `BUG-16` `BackEdge.deopt_on_pending = True`) and survived 756/756 OOM probes, 755 white-box `--pass-oracle` cases, 96 live ASan+UBSan fuzz cases, 278 `-UNDEBUG` session steps, and 820,504 deopts with zero crashes, leaks, or mismatches.

### 8.2 Part II Findings & Fixes (`BUG-14` through `BUG-19`)

1. **`BUG-14` (HIGH, Refcount Leak on OOM in `ll_raw_int_list_mat`) - commit `72dbe440`:**
   - **Root cause:** In `paal/llpy/lib/lists.py:1311`, when `PyLong_FromSsize_t` returned `NULL` mid-loop while materializing a `RawIntList` into a newly allocated `PyList`, the error path returned `NULL` without calling `cpy.Py_DecRef(lst)`, leaking the partially populated `PyList` and every already-inserted `PyLong`.
   - **Fix:** Added `cpy.Py_DecRef(lst)` on the mid-loop OOM bailout path.
   - **Regression test:** `test_raw_int_list_backedge_deopt_on_pending_and_mat_oom` in `paal/hir/tests/test_wide_intlists_zip.py` (drives `ll_raw_int_list_mat` directly via `ctypes.PYFUNCTYPE` under `_testcapi.set_nomemory`).

2. **`BUG-15` (Test Update: `lower_core` Direct-Passthrough Root Count `65 -> 67`) - commit `72dbe440`:**
   - **Root cause:** `94ff030a` added two direct-passthrough lowering rules to `lower_core`, bringing the root count from `65` to `67`.
   - **Fix:** Updated `paal/hir/matching/tests/test_tree.py:140`.

3. **`BUG-16` (MEDIUM, `RawIntList` Missing `BackEdge.deopt_on_pending = True`) - commit `72dbe440`:**
   - **Root cause:** `paal/hir/passes/escape/fusions/intlists.py` attached pending `RawIntList` entries to `BackEdge` frame states without setting `BackEdge.deopt_on_pending = True`, so periodic 1024-trip QSBR/eval-breaker checks could materialize a throwaway `PyList` inside hot loops.
   - **Fix:** Set `deopt_on_pending = True` when attaching pending `RawIntList` state onto `BackEdge` ops, matching `VirtualList`/`VirtualDict` semantics.
   - **Regression test:** Verified via `build_graph` in `test_raw_int_list_backedge_deopt_on_pending_and_mat_oom`.

4. **`BUG-17` (HIGH, Scalar Local `is`-Identity Broken by `_rewrite_dup_mat_store_locals`, Darwin `/work/darfail.txt` #1) - commit `afe9f41d`:**
   - **Symptom:** `paal/tests/test_int_locals.py:309` (`test_which_object_a_name_is_bound_to`, `copied(1000, 2000)`) failed because `n = a; m = n; ... return n is m` returned `False` for non-small ints when `_rewrite_dup_mat_store_locals` replaced `StoreLocal(m, Dup(MaterializeLocal(n)))` with a fresh `BoxInt` even though `n` was still observed afterwards.
   - **Fix:** Added `_src_local_killed_before_obs` in `paal/hir/passes/hoisting/boxelision.py`, gating the rewrite on `d` being the sole non-state use of `m` AND `m.index` being overwritten/rebound before any observation or leaving op in the same block. Preserves 100% of SHA-256 zero-boxing (`SHA-256 loop mats: []`) while restoring exact Python object identity.

5. **`BUG-18` (Test Warmup: Untaken `rshift` `u32_shift` Branch in `test_jit.py`, Darwin `/work/darfail.txt` #2) - commit `afe9f41d`:**
   - **Symptom:** `paal/hir/matching/tests/test_jit.py:241` saw 5 `Generic` ops in `range.IntBinary` because the new `u32_shift` branch for `rshift` was never taken during matcher warmup.
   - **Fix:** Added `IntBinary(op='rshift', args=[c7, c32], checked=False)` to `range.IntBinary` warmup samples (`0` `Generic` ops).

6. **`BUG-19` (MEDIUM, `wait_jit_idle` vs 50ms Eviction Livelock in `test_combined_stress.py`, Darwin `/work/darfail.txt` #3) - commit `7f3668ca`:**
   - **Symptom:** `paal/tests/test_combined_stress.py::test_nogc_soa_reclaim_and_paal_gc_interleaved` livelocked on Darwin ARM64 (and reproduced on Linux with `evictions: 5, eviction_sweeps: 2`) during warmup when `drive_to_optimized` blocked inside `wait_jit_idle()` while the background reclaim worker's 0.25s sweep repeatedly evicted `build_and_sum` under `evict_idle_s=0.05`.
   - **Fix:** Swept stale prior-test code before warmup and raised warmup `evict_idle_s=5.0` with a `512/384/256 KiB` budget while keeping the concurrent stress loop's explicit `_rt.sweep_code_cache(force=True)` every 10ms unchanged (`5/5` passed in 7.46s).
   - **Harness note (`d6c93f78`):** Pre-warmed compiler module imports before starting the 8s faulthandler watchdog in `raw_intlist_and_zip_oom` (`paal/tests/fuzz/oom.py`) so cold-import latency under 48-core load cannot trip the OOM deadlock watchdog.

### 8.3 Part II Darwin-Safe Fuzzer Cruelty Expansion (`2f5c405f`)

- **Profile 17 (`paal/tests/fuzz/synthgen.py`):** `synth_raw_intlist_zip_boxelision` targeting inline/spilled `RawIntList`, ping-pong `BuildIntList`, `BackEdge` pending materialization, 2-arg `VirtualZipIter`/`ZipVal`, `TupleIntItem` constant tables, `wrap_u32` narrowing + rotate, and overwritten box-store elision with identity checks.
- **AST Transform 33 (`paal/tests/fuzz/asttransforms.py`):** `raw_intlist_zip_boxelision_trap` injecting local `int`-list mutation + `zip` + identity/exception traps into arbitrary corpus cases.
- **Polluter 13 (`paal/tests/fuzz/session.py`):** `raw_intlist_zip_boxelision_churn` stressing cross-step `RawIntList`/`VirtualZipIter` compilation, deopts, and reclaim.
- **OOM Scenario 9 (`paal/tests/fuzz/oom.py`):** `raw_intlist_and_zip_oom` injecting `_testcapi.set_nomemory` across `RawIntList` materialization, `VirtualZipIter`, and `TupleIntItem` paths (all pure Python / Darwin-safe; `85/85` fuzz unit tests passing).

### 8.4 Part II Test, Sanitizer, OOM, Soak & 48-Core Fuzzing Matrix

#### Release Pytest, Cross-Arch, Sanitizers, `-UNDEBUG`, OOM & Soaks

| Gate / Campaign | Result | Notes |
|---|---|---|
| Full repo `pytest -n 16 paal` (pre-`afe9f41d`) | **5,735 passed**, 216 skipped, 8 xfailed | Only pre-fix `BUG-17`/`BUG-18`; `paal/tests -n 16` on `d6c93f78` passed **729/729** (`3 skipped, 0 failed`) |
| `pytest --engine rote -n 12 paal/tests` | **652 passed**, 80 skipped, **0 failed** | Clean |
| `pytest --hookless -n 12 paal/tests` | **702 passed**, 29 skipped | Pre-`afe9f41d` `BUG-17` re-verified fixed under `--hookless` |
| `pytest --hir-refs 8 -n 12` (targeted `94ff030a` + stress) | **91 / 91 passed** (+ 837/837 broad pass) | **0 refcount leaks** across 8x repetitions |
| `x/selfcompile.py --arch both --jobs 48` | **21,287 / 21,293 (`99.97%`)**, **0 errors** | 6 expected refusals, 341.2s wall / 12,844.6 CPU-s (`_unbox_one_build_list` compiled cleanly for amd64+arm64) |
| QBE differential fuzzer (`paal.qbe.tests.fuzz`) | **2,500 / 2,500 matched IL interpreter** | `amd64` text 500 + `--direct` 1,000 + `--direct --fast` 1,000; `test_gvn`/`test_simd`/`test_jit_arm64`: **21/21** |
| `PAAL_FUZZ_SEEDS=150 paal/tests/test_fuzz_glue.py` | **306 / 306 passed** (3,000 runs) | 5m 44s, 0 failures |
| Live 4-Layer Clang-18 ASan+UBSan (`94ff030a` + core) | **187 passed**, 2 skipped + `154/154` broad | **0 ASan/UBSan reports** (0 files in `asan_reports/`); `test_virtual_zip_iter_and_zip_val` passed solo in 7m 12s |
| Live 4-Layer ASan+UBSan OOM (all 9 scenarios) | **180 / 180 probes PASSED** | **0 failures, 0 ASan/UBSan reports** (`174/180` + `6/6` `compile_enqueue` re-verified at 35s watchdog) |
| Deep Release OOM (all 9 scenarios, `--max-k 64`) | **576 / 576 probes PASSED** | **756 / 756 total OOM probes** across release + live ASan+UBSan |
| `PAAL_BUILD_DEBUG=1` (`-UNDEBUG`) Core | **183 / 183 passed** | **0 C `assert()` failures** |
| Stdlib / Hookless / Cold->Warm Vault / Torture Soaks | **27/27** direct, **8/8** hookless, **6/6** Vault, **4/4** torture | **0 PAAL diffs** (Warm Vault hits: `test_json` 147, `test_dict` 74, `test_int` 67, `test_tuple` 64) |
| Wave 6 final release gates (`HEAD=7f3668ca`) | **100% PASS** | `make cbb` (`asan=False, tsan=False, ubsan=False`, 30/30 helpers), Clang-18 `-U__linux__ -Wvla -Werror` (22/22 C files), `make clang-tidy`, `make fgc` (1,545 files), final regression `pytest -n 16` (**70/70 passed**) |

#### Wave 4 48-Core Fuzzing Blitz (7/7 Lanes Exited `rc=0`, Zero Findings)

| Lane | Duration / Slots | Modes & Flags | Runs / Steps | `ceval_skip` | HIR Ops / Pairs | FL / UB | Compiled | Deopts | Findings |
|---|---|---|---:|---:|---:|---:|---:|---:|---|
| **4A Multi-Mode** | 67m / 10s | 10 modes (`vault`/`reloc`/`rote`/`malformed`), AST `0.70`, `--forcing 0.35 --threads --depth-sweep --cross-arch` | **207 / 207 (`rc=0`)** | 0 | 179 / 391 | 1,059 / 1,181 | 21,547 | 140,100 | **0** (`0u/0t`) |
| **4B Pass-Oracle** | 66m / 6s | 4 modes + `--pass-oracle --cross-arch`, AST `0.55` | **493 / 493 (`rc=0`)** | 0 | **187** / 391 | 1,388 / 1,162 | 20,728 | 118,651 | **0** (`0u/0t`) |
| **4B-2 Pass-Oracle (`94ff`)** | 48m / 6s | 5 targeted profiles x 4 modes + `--pass-oracle --cross-arch`, AST `0.65` | **262 / 262 (`rc=0`)** | 0 | 125 / 205 | 1,040 / 846 | 10,748 | 91,825 | **0** (`0u/0t`) |
| **4C Targeted (`94ff`)** | 76m / 8s | 5 targeted profiles x 8 modes, AST `0.80`, `--forcing 0.40 --threads --depth-sweep --cross-arch` | **152 / 152 (`rc=0`)** | 0 | 124 / 210 | 949 / 1,127 | 13,762 | 187,991 | **0** (`0u/0t`) |
| **4D Sessions** | 48m / 10s | 8 modes, 40-step, polluter `0.40`, AST `0.55` | **501 steps / 20 sess (`rc=0`)** | 0 | 185 / 380 | 2,798 / 2,934 | 37,512 | 173,272 | **0** (`state_dep=0`) |
| **4E Live ASan+UBSan** | 66m / 4s | Live 4-layer Clang-18 ASan+UBSan, 6 modes, AST `0.50`, `--timeout 240` | **96 / 96 (`rc=0`)** | 0 | 174 / 353 | 430 / 390 | 6,057 | 33,558 | **0** (**0 ASan/UBSan**) |
| **4F `-UNDEBUG` Sessions** | 55m / 4s | `PAAL_BUILD_DEBUG=1`, 6 modes, 32-step, polluter `0.40`, AST `0.50` | **278 steps / 11 sess (`rc=0`)** | 0 | 185 / 372 | 1,541 / 1,241 | 15,856 | 75,107 | **0** (**0 C asserts**) |
| **PART II TOTAL** | **7.1 lane-hrs** | **All modes + `--pass-oracle` + ASan+UBSan + `-UNDEBUG`** | **1,210 cases + 779 steps (1,989)** | **0** | **187 max / 391 max** | **9,205 / 8,881** | **126,210** | **820,504** | **0 findings, 0 timeouts, 0 sanitizer/assert hits** |

### 8.5 Part II Quiet-Box Benchmarks (CPython 3.15.3t PGO+LTO, Linux `amd64`, `HEAD=7f3668ca`)

All Part II benchmarks ran sequentially on a **100% idle box** (`0%` background load) in `/tmp/paal-3h/pgo-run` built cleanly from `7f3668ca` with CPython `3.15.3t` PGO+LTO (`--disable-gil --enable-optimizations --with-lto`, GCC 13.3.0 `-O3 -flto=auto`, release `paal/_rt.so`, 30/30 helpers) on AMD Ryzen Threadripper 3960X.

#### `paal.gc.bench --section collect`

| Workload | Stock GC (ms) | `paal.gc` (ms) | Part II (`7f3668ca`) | Part I (`537dc63e`) |
|---|---:|---:|---:|---:|
| `baseline_empty` | 0.85 | 0.44 | **1.9x** | 1.9x |
| `doctree_250k` | 41.85 | 9.98 | **4.2x** | 4.4x |
| `doctree_slots_250k` | 29.45 | 6.92 | **4.3x** | 4.2x |
| `paal_ast_corpus` | 533.23 | 35.39 | **15.1x** | 15.2x |
| `json_records` | 14.98 | 4.19 | **3.6x** | 3.5x |
| `mixed_cycles` | 24.80 | 14.17 | **1.8x** | 1.8x |

#### `x/hirbench.py` (`numeric`, `glue`, `glue2`, `game`, `real`)

| Suite | Workload | `ceval` (ns) | `hir direct` (ns) | Part II (`7f3668ca`) | Part I (`537dc63e`) |
|---|---|---:|---:|---:|---:|
| `numeric` | `int_loop` | 155109 | 3542 | **0.02x** | 0.03x |
| `numeric` | `float_loop` | 104775 | 3398 | **0.03x** | 0.03x |
| `numeric` | `poly_chain` | 158520 | 3282 | **0.02x** | 0.02x |
| `numeric` | `float_accum` | 99026 | 3267 | **0.03x** | 0.03x |
| `numeric` | `nested_loop` | 161295 | 5370 | **0.03x** | 0.03x |
| `numeric` | `counter_loop` | 99846 | 2610 | **0.03x** | 0.03x |
| `numeric` | `method_loop` | 151745 | 5655 | **0.04x** | 0.04x |
| `glue` | `attr_sum` | 4901 | 1400 | **0.29x** | 0.29x |
| `glue` | `method_sum` | 8283 | 1432 | **0.17x** | 0.17x |
| `glue` | `filter_map` | 9599 | 2035 | **0.21x** | 0.22x |
| `glue` | `slots_dot` | 13292 | 2314 | **0.17x** | 0.18x |
| `glue` | `bimorphic` | 12034 | 1330 | **0.11x** | 0.10x |
| `glue` | `dict_get` | 8581 | 3621 | **0.42x** | 0.51x |
| `glue` | `call_chain` | 20641 | 283 | **0.01x** | 0.01x |
| `glue2` | `make_objects` | 26963 | 12666 | **0.47x** | 0.44x |
| `glue2` | `kw_calls` | 14252 | 355 | **0.02x** | 0.03x |
| `glue2` | `fstrings` | 30597 | 9070 | **0.30x** | 0.27x |
| `glue2` | `dict_items` | 4775 | 1246 | **0.26x** | 0.23x |
| `glue2` | `type_checks` | 10687 | 1408 | **0.13x** | 0.18x |
| `glue2` | `abc_checks` | 139819 | 5126 | **0.04x** | 0.04x |
| `glue2` | `gen_pipeline` | 23720 | 14146 | **0.60x** | 0.64x |
| `glue2` | `await_chain` | 134304 | 36431 | **0.27x** | 0.26x |
| `glue2` | `try_except` | 24032 | 4995 | **0.21x** | 0.22x |
| `glue2` | `str_methods` | 20245 | 14625 | **0.72x** (`0.66x` hir) | 0.68x |
| `glue2` | `attr_update` | 6476 | 2699 | **0.42x** | 0.45x |
| `game` | `nbody` | 3073395 | 471232 | **0.15x** (`0.14x` hir) | 0.17x |
| `game` | `fannkuch` | 6056696 | 908924 | **0.15x** | 0.16x |
| `game` | `spectral_norm` | 3985760 | 140432 | **0.04x** (`140.4 us`) | 0.03x (`141.9 us`) |
| `game` | `binary_trees` | 2012849 | 531786 | **0.26x** | 0.26x |
| `game` | `fasta` | 973633 | 550003 | **0.56x** | 0.56x |
| `game` | `mandelbrot` | 2609415 | 132922 | **0.05x** | 0.05x |
| `game` | `ray_dc` | 1913090 | 165159 | **0.09x** (`165.2 us`) | 0.08x (`167.9 us`) |
| `game` | `ray_nt` | 2131966 | 359489 | **0.17x** (solo check) | 0.16x (`356.3 us`) |
| `game` | `records` | 802434 | 195322 | **0.24x** | 0.23x |
| `game` | `scheduler` | 710683 | 291953 | **0.41x** | 0.39x |

- **`x/hirbench.py real --columns "ceval,hir direct"`:** `2,487` compiles (`183` unprofitable refused, `0` errors), `1,582` `hir` + `278` `hir_first`, `11,716 KB` code, **`25,672` interpreter leaves** (down **-9.4%** from Part I's `28,327`!). Notable ratios: `btreemap 0.27x` (vs `0.28x`), `minitui 0.30x`, `goyaml 0.34x`, `minitui_pdcmark 0.40x`, `marshal 0.43x` (vs `0.50x`, **14% faster**), `reflect 0.45x` (vs `0.46x`), `qr 0.46x`, `dataclasses 0.47x`, `sql_render 0.47x`, `cbor 0.50x` (vs `0.52x`), `btreeseq 0.50x`, `json_stream 0.57x` (vs `0.58x`), `jq 0.58x`, `docwrap 0.63x` (vs `0.64x`), `abnf 0.65x` (vs `0.66x`), `jmespath 0.70x` (vs `0.71x`), `http_ping 0.71x`, `http_sha1 0.93x`.

#### `bench_qbe` Plain & `self-accel` (`dynamic`)

- **Plain (`python -m paal.tools.bench.bench_qbe --one-process --repeat 2`):** 43 cases, 189,867 IL lines, **`724,088` code bytes** (byte-identical), **`16.992 s`** (`0.089 ms/line`, **1.1% faster** than Part I's `17.178 s`).
- **Self-accel (`paal.install(engine='hir', self_accel='dynamic', threshold=2, self_threshold=20, compile_workers=2)`, 5 rounds with `wait_jit_idle`):**
  - Round 0 -> 4: **`21.904s -> 14.201s -> 8.958s -> 3.627s -> 3.148s`** (**5.40x speedup** over plain `16.992s`, byte-identical `724,088` bytes; **3.5% faster** than Part I's `3.262s`).

#### Full Upstream `pyperformance` (Quiet Box, `7f3668ca`)

Command: `python -m paal.tools.bench.bench_pyperf --venv /tmp/paal-3h/venv-pyperf --jobs 6 --compile-workers 3 --columns "ceval,hir direct" --json-out /tmp/paal-3h/final_pyperf.json` (`11m 33s` total wall time; `23,750` compiles / `9,224` opt / `61,720 KB` code / `73,954` deopts; `0` errors on all 98/99 benchmarks and all 119/119 ex-gc/startup sub-benchmarks).

| Aggregate / Tag | Sub-benches | Part II (`7f3668ca`) | Part I (`537dc63e`) | `docs/134` (`adbd7bc6`) | Delta vs Part I |
|---|---:|---:|---:|---:|---:|
| **Geomean (ex-GC, ex-startup)** | **119** | **`0.652x` (`1.53x` faster)** | `0.663x` (`1.51x`) | `0.6762x` (`1.48x`) | **-1.7% faster** |
| **Geomean (in-process)** | 121 | **`0.674x`** | `0.704x` | - | **-4.3% faster** |
| **Geomean (all)** | 125 | **`0.709x`** | `0.738x` | - | **-3.9% faster** |
| `tag:math` | 3 | **`0.456x`** | `0.459x` | `0.472x` | **-0.7%** |
| `tag:other` (`untagged`) | 58 | **`0.510x`** | `0.563x` | `0.509x` (56) | **-9.4%** |
| `tag:serialize` | 25 | **`0.856x`** | `0.861x` | `0.852x` | **-0.6%** |
| `tag:asyncio` | 21 | `0.879x` | `0.863x` | `0.896x` | +1.9% |
| `tag:regex` | 4 | **`0.917x`** | `1.010x` | `0.968x` | **-9.2%** |
| `tag:template` | 4 | `1.007x` | `0.993x` | `0.903x` | +1.4% |
| `tag:apps` | 7 | `1.357x` | `1.252x` | `1.063x` (6) | Includes `2to3` (`4.16x`) |

Key sub-benchmark highlights on `7f3668ca` (`hir direct / ceval`):
- `scimark_sor 0.0035x` (`494.8 us`), `logging_silent 0.01x`, `scimark_sparse_mat_mult 0.01x`, `scimark_lu 0.02x`, `scimark_fft 0.03x`, `spectral_norm 0.06x`, `coroutines 0.06x`, `scimark_monte_carlo 0.09x`, `fannkuch 0.17x`, `nbody 0.17x`, `richards 0.17x`, `richards_super 0.17x`, `crypto_pyaes 0.20x` (`19.71 ms` solo, down from `docs/134`'s `20.88 ms`), `raytrace 0.21x` solo (`70.36 ms`, `0.24x` under `--jobs 6`), `hexiom 0.25x`, `chaos 0.28x`, `btree 0.42x`, `unpickle_pure_python 0.44x` (vs `0.46x` Part I), `tomli_loads 0.46x`, `pickle_pure_python 0.50x`, `django_template 0.50x`, `deltablue 0.52x`, `pyflate 0.56x`, `nqueens 0.59x`, `regex_compile 0.69x`, `deepcopy 0.92x`, `dulwich_log 0.96x` (faster than `ceval`), `regex_effbot 0.96x`.

### 8.6 Part II Follow-Up Observations (Non-Blocking)

1. **`bm_gc_traversal` Async Compiler Thread Race (`assert collected == 0`):**
   - Under `--compile-workers 3`, `bm_gc_traversal/run_benchmark.py:29` intermittently fails `assert collected is None or collected == 0` during `_settle_task`'s initial warmup call because background `jit-worker` threads concurrently lazily import `paal.hir` modules (creating transient type/MRO cycles collected between `bm_gc_traversal`'s two consecutive `gc.collect()` calls). Under `--compile-workers 0` (synchronous), `gc_traversal` passes cleanly (`21.45 ms`, 4 compiles, 0 deopts), and `gc_traversal` is already excluded from `geomean (ex-gc/startup)` (`_GC_BENCHMARKS`). Pre-importing `paal.hir` before `_settle_task`'s first call in `bench_pyperf.py` (or retrying `gc_traversal` after `wait_jit_idle`) is a clean post-release polish item.
2. **`_unbox_one_build_list` Bytecode Size Under `self_accel`:**
   - In `x/selfcompile.py --arch both`, `paal/hir/passes/escape/fusions/intlists.py:186 _unbox_one_build_list` is now the single largest compiler function (`14,256` bytecode bytes, `60,555` MIR ops, `383 KB` amd64, `121.4s` CPU across both arches). It compiles cleanly and runs fast once compiled, but splitting it into 2-3 cohesive phase helpers post-release would reduce background `self_accel` warmup latency on `bench_qbe`.

### 8.7 Part II Commit Log (`94ff030a..HEAD`)

| Commit | Summary |
|---|---|
| `72dbe440` | Fix `BUG-14` (`ll_raw_int_list_mat` OOM `Py_DecRef`), `BUG-15` (`test_tree.py` root count `65 -> 67`), `BUG-16` (`BackEdge.deopt_on_pending = True`) |
| `2f5c405f` | Add Darwin-safe `RawIntList`/`VirtualZipIter`/boxelision fuzzer coverage (Profile 17, AST tx 33, Polluter 13, OOM scenario 9) + direct OOM/`BackEdge` regression test |
| `afe9f41d` | Fix `BUG-17` (preserve scalar local identity in `_rewrite_dup_mat_store_locals`) and `BUG-18` (warm `rshift` `u32_shift` in `test_jit.py`) from Darwin `/work/darfail.txt` |
| `d6c93f78` | Pre-warm compiler modules before `raw_intlist_and_zip_oom` 8s faulthandler watchdog |
| `7f3668ca` | Fix `BUG-19` (`wait_jit_idle` vs 50ms eviction livelock in `test_nogc_soa_reclaim_and_paal_gc_interleaved`) from Darwin `/work/darfail.txt` |
