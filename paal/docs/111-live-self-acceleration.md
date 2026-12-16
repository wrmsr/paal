# 111 - Live Runtime Self-Acceleration (`self_accel=True`)

> **Status:** Implemented as an opt-in mode (`paal.install(..., self_accel=True)` / `python -m paal --self-accel`),
> reconciled from `x/self_accel.patch` onto `HEAD` (`5d6fdd3`, post-Layers 4–6, PEA `escape/`, and ASan/TSan). Remains
> **off by default** (`self_accel=False`).

## 1. Overview

Until now, `paal`'s self-compilation was only exercised with the compiler driven from the main thread
(`x/selfcompile.py`, `x/codecache/bench/bench_hir_selfcompile.py`). Inside a live `paal.install()` session, background
compile workers (`paal-jit-*`, `paal-scratch-*`, and `paal.mir.worker` subprocesses) kept compiler execution
permanently interpreted.

This change wires up **live runtime self-acceleration** inside the real compile workers, addressing all five blockers
cataloged in [docs/106](106-live-self-acceleration-readiness-and-blockers.md), resolving `uninstall()` / `shutdown()` /
re-`install()` lifecycle semantics, and verifying zero CPython 3.15t mimalloc GC-heap leaks and zero ASan errors.

---

## 2. Architecture & Blockers Resolved

1. **In-process free-threaded QBE+ASM workers (Doc 106 Blocker 1):**
   - In `paal/runtime.py` (`JitRuntime.start`), `use_subproc = self._workers > 0 and not self._self_accel`.
   - When `self_accel=True` and `compile_workers > 0`, QBE+ASM runs **in-process** across free-threaded `ScratchRunner`
     threads using direct `build_qbe_fn` / `function_to_code` (no `paal.mir.worker` subprocesses, no IL text
     serialization, one shared compiled code image across all N workers, and automatic `ScratchRunner.retire()`
     mimalloc reclamation).
   - When `self_accel=False`, `WorkerTextStage` subprocess behavior is unchanged.
2. **User-first four-queue scheduler & bounded self-compile policy (Doc 106 Blocker 2):**
   - `paal/_rt/rt.hh`, `codestate.cc`, `eval.cc`, `rt.cc` add dedicated `self_compile_queue` and `self_tier_up_queue`
     alongside `compile_queue` and `tier_up_queue`, plus a thread-local `paal_rt_tls_self` flag (zero overhead on the
     user `READY` fast path and zero new `H(...)` helpers; helper count stays at **29 <= 30**).
   - `self_compile_queue` never inflates user `effective_threshold` backpressure.
   - `paal_rt_take_compile_request_locked` serves user `tier_up_queue` and `compile_queue` strictly ahead of self work
     by default (`self_interleave=0`; optional `self_interleave=K` serves 1 self request after `K` user requests).
   - Non-eligible code (stdlib, runtime/coordinator glue, generators/coroutines, oversized functions) is left untouched
     (`COUNTING`, never marked `DISABLED`) when seen on `paal-scratch`, so user code can still compile stdlib functions
     normally.
   - Already-`READY` native code (e.g. reused from an earlier session or preloaded via `paal.hir.vault`) runs
     immediately on `paal-scratch` without checking prefix/size gates.
3. **Zero `paal-scratch` mimalloc GC segment pinning (Doc 106 Blocker 3):**
   - `paal_rt_origin_of_frame()` skips `PyWeakref_NewRef(func, nullptr)` when `paal_rt_tls_self` is true, passing
     `(globals_addr, builtins_addr)` only (resolved via `codedicts.dicts_by_address`).
   - Verified with `paal/tests/test_clean.py`'s exact CPython 3.15t `ob_tid`/`mi_segment_t.thread_id` leak detector:
     **0 tracked leaks, 0 untracked GC-heap leaks, 0 cross-thread freelist hits, and clean idle retirement** on both
     1-worker and multi-worker `self_accel=True`.
4. **Scoped scratch enable boundary, lazy `llpy` guard & one-shot warming (Doc 106 Blocker 4):**
   - `HirEngine._compile_on_scratch` (`paal/hir/runtime/engine.py`) toggles
     `_rt.set_thread_self_accel(True); _rt.set_thread_disabled(False)` **strictly** around `plan_sites` +
     `compile_code`, restoring `set_thread_disabled(True); set_thread_self_accel(False)` in `finally:` before commit,
     exception formatting, or scratch teardown.
   - `StubRegistry.resolve_addr` (`paal/llpy/compiler.py`) saves/restores `_rt.is_thread_disabled()` around cache-miss
     `compile_stub()` calls so re-entrant stub compilation stays interpreted and clean.
   - `warm_compiler()` (`paal/hir/runtime/compiling.py`) warms `_ensure_abc_setup()` and `_ensure_partial_setup()` on
     the clean thread alongside existing `_asan_addrs()`, `_tsan_addrs()`, and `_amd64_lea.ensure_lflag()`.
5. **Lifecycle & execution-mode boundaries (Doc 106 Blocker 5):**
   - `self_accel=True` requires an HIR-family engine (`hasattr(eng, 'direct_entries')`, so both `engine='hir'` and
     `CachingHirEngine` from `paal.hir.vault` work while `engine='rote'` raises `ValueError`) and refuses
     `hookless=True` (avoids permanent `PyFunctionObject.vectorcall` mutation and stop-the-world `swap_vectorcalls()`
     churn on compiler functions).
   - `paal_feedback_note_type()` (`paal/_rt/noted_types.cc`) returns early if `paal_rt_hot_state == nullptr`,
     preventing post-uninstall strong refs from Tier-1 probes while keeping `_rt.note_type()`
     (`paal_feedback_note_type_raw`) intact for standalone tests.

---

## 3. What Happens with `uninstall()`, `shutdown()`, and Re-`install()`?

Both `paal.shutdown()` and `paal.uninstall()` are **fully supported and safe** under `self_accel=True`:

1. **`paal.shutdown()`:**
   - Calls `shutdown_runtime()` first: sets `_stop_event` (aborting in-flight compiles via `runtime.is_stopping` /
     `check_abort()`), joins all `paal-jit-*` threads (which retire `paal-scratch-*` and reclaim scratch arenas), and
     stops `paal-clean`.
   - Only after zero compiler/scratch threads remain does it call `uninstall()` (`_rt.uninstall()`), clearing
     `paal_rt_live_generation`, `paal_rt_hot_state`, `paal_fast_list_clear_all()`, all four compile queues,
     `self_prefixes`, and settling `paal_noted_types`.
   - Compiled `paal.*` `CodeMemory`/metadata stays pinned on `code->co_extra` with `fast_* = nullptr` and no
     eval-frame hook, so everything reverts cleanly to CPython interpretation.
2. **`paal.uninstall()` (without `shutdown()`):**
   - `paal.uninstall()` stops the runtime (`shutdown_runtime()`) before `_rt.uninstall()` whenever
     `_RUNTIME.self_accel` is active (plus `paal_feedback_note_type` checks `paal_rt_hot_state == nullptr` as
     defense-in-depth).
3. **Re-`install()` & mode switching:**
   - Switching `self_accel` while a session is still installed raises `RuntimeError` (matching `hookless` switching).
   - After bare `uninstall()` from `self_accel=False`, installing with `self_accel=True` cleanly recycles idle workers
     before starting in-process workers.
   - Re-installing with `engine='hir', self_accel=True` adopts the new session generation and **reuses already-compiled
     `paal.*` native code directly without recompiling**.
   - Re-installing with `engine='rote'` sets `fresh=True` (`reuse_from = gen`) and runs cleanly interpreted on workers.
   - `atexit.register(self._shutdown_at_exit)` shuts down compile threads cleanly before `_Py_Finalize` parks daemon
     threads.

---

## 4. Default Policy (`DEFAULT_SELF_*`)

Empirical live testing from the original `x/self_accel.patch` established the default policy
(`DEFAULT_SELF_THRESHOLD = 1000`, `DEFAULT_SELF_INTERLEAVE = 0`, `DEFAULT_SELF_MAX_BYTECODE = 4096`, backend prefixes
`('qbe', 'asm', 'cpy', 'mir')`):

1. **Backend-only default prefixes + no generators/coroutines:** Restricting default prefixes to
   `('qbe', 'asm', 'cpy', 'mir')` and skipping generators/coroutines captures ~92% of Python compile time while
   removing >75% of cold-start self-compile queue volume (avoiding the 1,200+ `hir/` function cascade).
2. **Bytecode cap (`self_max_bytecode=4096`, `0` = unlimited):** Avoids multi-ten-second live no-vault stalls from
   compiling monster 5–14 KB dispatch methods on-demand.
3. **Strict user-first default (`self_interleave=0`):** Zero user-compile starvation on cold bursts while idle gaps
   drain self-compiles.

---

## 5. Reconciliation Notes (`x/self_accel.patch` -> `HEAD` `5d6fdd3`)

When reconciling `x/self_accel.patch` (originally cut before Layers 4–6, `escape/`, `clang-tidy`, and ASan) onto
`HEAD` (current code winning on every conflict):

- **`paal/_rt.pyi`:** Preserved `5d6fdd3` formatting (8-space continuation indents, 2-blank-line spacing,
  `get_asan_addrs`, `set_unboxed_entry`, `state_unboxed_sig`, `arena_clear_list`).
- **`paal/hir/runtime/compiling.py`:** Preserved `_asan_addrs()` and `_tsan_addrs()` warming in `warm_compiler()` and
  added `_ensure_abc_setup()` / `_ensure_partial_setup()`.
- **`paal/hir/runtime/engine.py`:** Preserved current `_compile_on_scratch` formatting and `[UB]` / PEA plumbing while
  wrapping `plan_sites` + `compile_code` in the scoped `set_thread_self_accel` / `set_thread_disabled` guard.
- **`paal/_rt/codestate.cc` & `rt.cc`:** Preserved all `[UB]` `unboxed_target` / `saved_unboxed_target` /
  `retired_unboxed_targets` handling; initialized `state->self_max_bytecode = 4096` and `state->self_threshold = 200`
  in `paal_rt_exec`; simplified `take_self` in `paal_rt_take_compile_request_locked` to resolve a `clang-tidy`
  `bugprone-branch-clone` warning.
- **`paal/tests/test_self_accel.py`:** Added `4x` sanitizer timeout scaling for ASan/TSan builds (matching
  `paal/testing.py`) so all 9 tests pass cleanly under live ASan.

---

## 6. Verification Summary

Verified on `x86_64 Linux`, CPython `3.15.3t` (`paal/_rt` non-sanitizer build confirmed `asan=False`, `tsan=False`,
`H(...)` helper count = **29**):

- **Build & C++ checks:**
  - `make build` (`-std=c++20 -Wall -Wextra -Werror`) — clean.
  - Darwin `-U__linux__ -std=c++20 -Wall -Wextra -Werror -fsyntax-only` on all modified `_rt/*.cc` (`codestate.cc`,
    `eval.cc`, `noted_types.cc`, `rt.cc`) — passed under both `g++` and `clang++`.
  - `make clang-tidy` — 0 new warnings in any modified file.
- **Static checks (`make fix && make check`):**
  - `fixdocstrings`, `flake8 paal`, `ruff check paal`, and `mypy paal` — **0 issues across 795 source files**.
- **Test suites:**
  - `paal/tests/test_self_accel.py` — **9/9 passed** under default HIR, `--hookless`, and `--engine rote`.
  - Targeted runtime/clean/CLI/autoload/independence/lazy-imports/Optimization Garden suite — **103 passed, 2 skipped,
    0 failed**.
  - Full `--skip-backends -n 32 paal` — **2,262 passed, 5 skipped, 1 xfailed, 214 subtests passed, 0 failed**.
  - `--hookless -n 16 paal/tests` — **538 passed, 27 skipped, 0 failed**.
  - 24-module CPython stdlib differential soak (`./python -m paal.tools.soak --direct-entries --jobs 16`) — **24/24
    modules, 0 differing (2 known)** in 3.0 min.
  - Isolated AddressSanitizer run (`/tmp/paal-asan-run`, `ASAN_OPTIONS="detect_leaks=0:log_path=..."`, `-n 4`,
    `paal/tests/test_self_accel.py`) — **9/9 passed, 0 ASan reports**.
- **Not run in this pass:** TSan (`.venv-tsan` is not installed on this host), real Darwin `arm64` execution, and
  fresh cold-start throughput benchmarks (see original measurements in `x/self_accel.patch`).
