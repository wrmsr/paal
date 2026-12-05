# 106 - Live Self-Acceleration Readiness, Blockers, and Design Plan (Pre-Vault)

> **Status:** Design & readiness analysis (not yet enabled). Live runtime self-acceleration remains **off by default**.

## 1. Context: Where Self-Acceleration Stands Today

Following the self-acceleration & vault stabilization pass over `b90ea7e` (free-threaded `mutex_trylock` fallbacks in `ll_dict_pop_pure*`, `ll_set_binop_pure`, `ll_set_isdisjoint_pure`, and `ll_dict_iter_step` for `VirtualDictIter`; spliced callee `despecialized`/`managed_dict` propagation; `paal_st_head` preservation across `install()` and raw `_thread` parallel `preload_modules`; `RelocWorkerPool.lease()` + binary QBE IL records; and exact `InlineKeysPreseed` + disk-hit `ProfileStore` hydration + `held_back` fallback persistence), **HIR now compiles and executes `paal`'s own compiler pipeline cleanly and accurately**:

- **43-jitcase QBE+ASM (`amd64`, `--passes`, 189,867 IL lines, 8 workers):** `5.749s` min (`6.239s` avg, `0.567x` / `1.76x` faster than CPython 3.15.2t `10.208s`), bit-identical output (`21eeda64834480f4`), `506` measured deopts (down from `319,092`, **-99.84%**), 0 engine errors.
- **Live QBE self-compile (`live-qbe`, 36 jitcases, 49,860 IL lines, 4 workers):** `cached-preload` reaches **`1.00s` steady (`2.00x` vs CPython `2.01s`)** and **`1.97s` cold total including 601ms preload** (faster than CPython `2.04s` cold start), 36/36 bit-identical, 0 cache errors.
- **Full HIR→QBE→ASM self-compile (`bench_hir_selfcompile`, 38 targets, 4 workers):** `cached-preload` reaches **`1.93s` steady (`1.20x` vs CPython `2.31s`)** with 1,213 compiler functions loaded from disk across `hir`, `qbe`, `cpy`, `mir`, `asm`, and `bytecode`, 38/38 target outputs matching, 0 cache errors.

Those benchmarks drive `paal.qbe` / `paal.hir` from the **main thread** (where `paal_rt_tls_disabled == false`). Inside a normal `paal.install()` session, however, compilation runs on background worker threads and subprocesses where JIT execution is explicitly disabled. This document catalogs **every remaining technical and practical blocker** to turning on a toggleable, **no-vault** live self-acceleration mode (`self_accel=True`) in the real compile workers.

---

## 2. Where Self-Acceleration Is Explicitly Disabled Today

The runtime currently keeps compiler execution interpreted via three walls:

1. **Coordinator threads (`paal-jit-*`):** `JitRuntime._run()` (`paal/runtime.py:341`) calls `_rt.set_thread_disabled(True)` for the thread's lifetime, and `paal.api.install()` disables `JitRuntime._run.__code__`.
2. **Ephemeral scratch threads (`paal-scratch-*`):** `ScratchRunner._loop()` (`paal/clean.py:283`) calls `_rt.set_thread_disabled(True)` on startup and leaves it enabled through exit; `disable_scratch_runner_code()` disables `ScratchRunner._loop.__code__`.
3. **QBE+ASM subprocess workers (`paal.mir.worker`):** When `compile_workers > 0`, `JitRuntime._run()` attaches a `WorkerTextStage` (`paal/runtime.py:345`, `paal/mir/worker.py`) that spawns separate Python processes which never call `paal.install()`.

Even if `JitRuntime._run` (queue polling, `warm_compiler()`, `commit()`, `clone_clean()`, `attach_code()`, `shutdown()`) remains permanently interpreted — which is strongly desirable so coordinator bookkeeping never self-compiles — enabling JIT **only** around `res = fn()` inside `ScratchRunner._loop()` (`paal/clean.py:300-320`) hits **five concrete issues**.

---

## 3. Concrete Technical & Practical Blockers

### Blocker 1 — Subprocess Wall When `compile_workers > 0` *(Architectural)*

- **Code:** `paal/runtime.py:345`, `paal/mir/backend.py:228-247`, `paal/mir/textstage.py:1-20`, `paal/mir/worker.py`.
- **Issue:** When `compile_workers > 0`, every compile thread offloads QBE+ASM (**~65–75% of total HIR compile time**) over a pipe to `python -m paal.mir.worker`. Enabling JIT inside the host process's `ScratchRunner` threads therefore accelerates **only HIR/MIR/legalize** (~25–35% of compile time), leaving QBE and ASM running under interpreted CPython in child processes.
- **Why subprocesses exist today:** `textstage.py`'s docstring still references historical module-global QBE state, but QBE has since moved all per-compile mutable state onto `paal.qbe.util.Context()` (`paal/mir/backend.py:133-152`). The sole remaining mutable module global in `paal/qbe/` is the benign one-shot `_LFLAG` tuple in `paal/qbe/amd64/lea.py:39-55` (see Blocker 4).
- **Options:**
  1. **Run QBE+ASM in-process across free-threaded `ScratchRunner` threads** *(strongly preferred for free-threaded CPython 3.15t)*: eliminates pipe serialization, eliminates IL text rendering/reparsing (uses binary `render_records` → `records_to_code` directly), shares one compiled code image across all N compile workers, and lets `ScratchRunner.retire()` reclaim 100% of QBE+ASM scratch mimalloc segments automatically.
  2. **Install `paal` inside `paal.mir.worker`:** Without vault, each worker subprocess would independently compile ~400 QBE+ASM functions from scratch — strictly worse on startup CPU and memory. (Subprocess worker JIT only makes sense *with* a shared read-only vault preload.)

---

### Blocker 2 — Compile-Queue Starvation & Cold-Start Inversion *(Biggest Practical Blocker Without Vault)*

- **Code:** `paal/_rt/codestate.cc:447-476` (`PAAL_PRIORITY_MARGIN = 64`), `paal/_rt/codestate.cc:586-613` (`PAAL_TIER_UP_STREAK = 3`).
- **Issue:**
  1. **Queue flooding & priority inversion:** There is a single shared `(compile_queue, tier_up_queue)`. Compiling even 10–20 user functions invokes **~800–1,200 `paal.*` compiler functions** (`hir`, `mir`, `cpy`, `qbe`, `asm`) thousands of times. Because `paal_rt_queue_hottest_to_head` promotes any entry with `count >= head_count + 64`, hot compiler loops immediately jump ahead of user code and starve user functions from reaching Tier-2.
  2. **Cold-start amortization without vault:** Compiling the compiler itself requires **~1,200–2,500 compiles** (as observed in `bench_hir_selfcompile`: `1,699` compiles in `stock-hir`, `2,570` in `cached-train` — tens of seconds to minutes of background CPU). For short or medium runs compiling <200 user functions, self-acceleration without vault is a **net slowdown** because the cost of compiling `paal` exceeds the time saved compiling user functions.
  3. **`is_runtime_idle()` / `wait_jit_idle()` semantics:** Harnesses, tests, and servers waiting for user code to settle will block while hundreds of `paal.*` functions drain through Tier-1 and Tier-2 (and with `compile_workers == 0`, the single worker thread gets buried behind `paal.*` work).
- **Required mitigations (for a no-vault toggle):**
  1. **Strict user-first scheduling:** Separate queue (or lowest priority class) for `paal.*` code objects so workers **always** serve user first-compiles and tier-ups before any self-compile request.
  2. **Separate threshold & hot-package filter:** Use a much higher `self_threshold` (e.g. `200–500` instead of sharing user `threshold=10`) and restrict self-compilation to an explicit hot allowlist (`paal.qbe`, `paal.asm`, `paal.hir.passes`, `paal.hir.lowering`, `paal.hir.lifting`, `paal.cpy`, `paal.mir`), excluding runtime/coordinator/vault glue (`paal.runtime`, `paal.clean`, `paal.api`, `paal.hir.runtime`, `paal.hir.vault`, `paal.llpy.compiler`).
  3. *(Longer term)* Vault eliminates the cold-start inversion completely: preloading settled `paal.*` artifacts takes ~600–750ms once at boot and brings `paal` immediately to steady-state speed with zero self-compilation CPU cost.

---

### Blocker 3 — `ScratchRunner` Mimalloc GC Segment Pinning via `paal_rt_origin_of_frame` *(Correctness / GC Hygiene)*

- **Code:** `paal/_rt/codestate.cc:365-381`, `paal/clean.py:1-18, 282-431`.
- **Issue:** When a compiler function executing on an ephemeral `paal-scratch` thread hits `threshold`, `tier_up_at`, or a deopt storm and enqueues itself, `paal_rt_origin_of_frame()` allocates a **GC-tracked `PyWeakref_NewRef(func, nullptr)` on the `paal-scratch` thread** and stores it in `PaalCompileRequest.origin.function_ref` inside the global compile queue.
  - If `paal-scratch` retires (`ScratchRunner.retire()`) while any of those weakrefs remain in the compile queue, held by another worker thread currently compiling that code object, or recorded by `codedicts.py`, **a single surviving weakref pins the entire 32 MiB `paal-scratch` mimalloc GC segment forever**, regressing `gc.collect(0)` pauses (`docs/105`, `paal/tests/test_clean.py`).
- **What is already safe on `paal-scratch`:**
  - `PaalCodeState` is allocated via `PyMem_RawCalloc` (raw C heap, not mimalloc GC).
  - `paal_feedback_note_type` (`paal/_rt/noted_types.cc`) only appends raw `PyTypeObject*` + `Py_INCREF` into a C++ `std::vector`; the `PyWeakref_NewRef` objects are created later by `paal_noted_types_settle()` on the **clean `paal-jit` thread** (`paal/runtime.py:369`).
  - `paal_tls_virt_pool` (`paal/_rt/virtpool.cc`) is anchored in `PyThreadState_GetDict()` and destroyed when `paal-scratch` exits.
- **Minimal fix:** When enqueuing from a scratch thread (or for regular module-owned `paal.*` functions), skip `PyWeakref_NewRef` in `paal_rt_origin_of_frame()` (`origin.function_ref = nullptr`) and resolve `(globals_addr, builtins_addr)` via `codedicts.dicts_by_address` (which indexes `sys.modules`), or recreate the weakref on the clean `paal-jit` thread upon dequeue.

---

### Blocker 4 — Re-Entrant Lazy `llpy` Stub Compilation & Unwarmed One-Shot Globals on `paal-scratch` *(Hygiene / Determinism)*

- **Code:** `paal/hir/runtime/compiling.py:595-640` (`warm_compiler`), `paal/llpy/compiler.py` (`resolve_stub`), `paal/qbe/amd64/lea.py:39-55` (`_LFLAG`).
- **Issue:**
  1. `warm_compiler()` warms layouts, backend imports, and the 6 direct-entry stubs on the clean thread before `run_scratch()`, **but individual `llpy` stubs are still compiled lazily on first use** when `Lowerer` requests them via `SymbolTable` inside `paal-scratch`. Under self-accel, `resolve_stub()` would execute `llpy.compiler` + `mir.backend.assemble` with JIT enabled re-entrantly inside an active compile, potentially enqueuing `llpy.compiler` internals or allocating permanent stub pins from `paal-scratch`.
  2. `paal/qbe/amd64/lea.py:50` lazily mutates `global _LFLAG` on the first `amd64` compile; under self-accel this writes a module global from `paal-scratch` (which both allocates the tuple on a scratch segment and invalidates any `DepGlobal` / `GlobalCacheCell` watching `_LFLAG`!).
- **Minimal fix:**
  1. Guard `llpy.stubs.resolve_stub` (specifically the cache-miss compile path in `StubRegistry.compile_stub`) with `_rt.set_thread_disabled(True)` / `finally: restore`.
  2. Eagerly initialize `_LFLAG` inside `_ensure_backend_loaded('amd64')` (`paal/mir/backend.py:126-129`) on the clean thread.

---

### Blocker 5 — Lifecycle & Execution-Mode Edge Cases *(Minor / Well-Bounded)*

1. **`paal.uninstall()` without `paal.shutdown()`:**
   - `paal.shutdown()` stops worker threads *before* calling `_rt.uninstall()`, which is safe.
   - `paal.uninstall()` (`paal/api.py:187-189`) does **not** stop compile workers; `_rt.uninstall()` clears `paal_rt_hot_state` and runs `paal_noted_types_settle()` (`paal/_rt/rt.cc:220`). If `paal-scratch` is mid-native Tier-1 frame at that instant, in-flight machine code remains safe (`CodeMemory` stays pinned by `_compiled_metadata` and `paal_rt_resume_in_interpreter` checks `storm_state != nullptr`), **but** Tier-1 probes executing right after `paal_noted_types_settle()` can append new entries to `paal_noted_types` until the next `install()` or `shutdown()`.
   - Fix: either wait for `_busy == 0` briefly in `uninstall()` when self-accel is active, or guard `paal_feedback_note_type` against `paal_rt_live_generation == 0`.
2. **`hookless=True` (`vectorcall`) stop-the-world churn:**
   - Under `hookless=True`, every `paal.*` frame entry on `paal-scratch` triggers `paal_rt_hookless_start` (`PY_START` callback, `paal/_rt/eval.cc:391`), pushing hundreds of compiler functions into `swap_pending` and causing frequent `_PyEval_StopTheWorld` pauses in `swap_vectorcalls()` (`paal/runtime.py:361-364`) while other compile threads are mid-compile. Safe, but adds STW latency; fixed naturally by the hot-module allowlist + higher `self_threshold` (and/or only enabling `self_accel` in eval-frame hook mode initially).
3. **Locking / deadlock audit (already clean):**
   - `paal_eval_frame` drops `paal_rt_lock` before invoking native code or Python.
   - `JitRuntime._run` does not hold `self._lock` during `_compile_one()`.
   - `HirEngine` does not hold `_waiting_lock` during `run_scratch()`.
   - `llpy`'s `STUBS._lock` is not held while compiling a stub (only around `_in_flight` registration).
   - **No deadlock cycles** exist when enabling JIT inside `ScratchRunner._loop`.
4. **Single-threaded fast-path (`paal_st_head`) audit (already clean for compiler workloads):**
   - While any compile worker is active, `paal_st_head == 0`. With the free-threaded `mutex_trylock` fallbacks now in place for `ll_dict_pop_pure*`, `ll_set_binop_pure`, `ll_set_isdisjoint_pure`, and `ll_dict_iter_step`, compiler code executing concurrently with active workers no longer suffers `st_head == 0` deopt storms.

---

## 4. Minimal Implementation Checklist (When Ready to Enable)

When we decide to wire up an opt-in `paal.install(..., self_accel=True)` toggle (before vault):

1. **In-process free-threaded QBE+ASM worker option:** Allow `compile_workers=N` to run `records_to_code` directly on `ScratchRunner` threads (with `_LFLAG` pre-warmed in `_ensure_backend_loaded`), avoiding the `paal.mir.worker` subprocess wall.
2. **Scratch-safe request origin:** Skip `PyWeakref_NewRef` in `paal_rt_origin_of_frame` when called from a scratch thread (or for module-global functions) so `ScratchRunner.retire()` continues to return 100% of scratch mimalloc segments (`test_clean.py`).
3. **User-first compile scheduling:** Add a lower-priority self-compile queue (or `is_self` flag in `paal_rt_queue_hottest_to_head`), a separate `self_threshold` (e.g. `200`), and a hot-package filter (`paal.qbe`, `paal.asm`, `paal.hir.{passes,lowering,lifting}`, `paal.cpy`, `paal.mir`).
4. **Scoped enable boundary:** Toggle `_rt.set_thread_disabled(False)` **strictly** around `res = fn()` in `ScratchRunner._loop()` when `self_accel=True` (restoring `True` in `finally` before `hold = None` teardown), keep `JitRuntime._run` / `commit()` / `clone_clean()` / `resolve_stub()` disabled, and guard `paal_feedback_note_type` when `paal_rt_live_generation == 0`.
5. **Vault synergy (next phase):** Once `paal/hir/vault` is wired into the same toggle, preloading settled `paal.*` artifacts at boot eliminates Blocker 2's cold-start cost entirely while reusing the exact same in-process `ScratchRunner` execution path.
