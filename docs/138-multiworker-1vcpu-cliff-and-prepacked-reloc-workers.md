# 138 — Multi-Worker 1-vCPU Settling Cliff & Prepacked Subprocess Reloc Workers

> Date: 2026-12-29
> Environment: CPython `3.15.3t` free-threaded **PGO+LTO** (`--disable-gil --enable-optimizations --with-lto`), Linux `6.8.0-138-generic` (`PREEMPT_DYNAMIC`), AMD Ryzen Threadripper 3960X (Zen 2, `x86_64`), pinned CPUs (`<= 20` vcores).

## 1. Problem: 1-vCPU Multi-Worker Settling Cliff

Under 1-vCPU oversubscription against a 100% CPU-bound foreground loop (e.g. `x.bench.apps warmup fastapi restart --cpu-mask 8`), `compile_workers=1` (`shared1`) settled cleanly in **16.70 s** (`195/211` Vault hits, `load_seconds = 0.351 s`), while `compile_workers=3` (`shared3`) stalled past the **45.75 s** timeout having completed only **`60/64`** Vault hits (`144` queued, `load_seconds = 58.972 s` — **983 ms/hit** vs **1.80 ms/hit** for `workers=1`), and 1-vCPU paired readiness stretched past 2 minutes.

### Root Cause

1. **Linux preemption cost on synchronous cross-thread ping-pong under 1-vCPU saturation:**
   A raw 2-thread `_thread.allocate_lock()` request/response ping-pong alongside a 100%-CPU foreground thread on 1 vCPU (`mask=[8]`) has a median latency of **111.01 ms** (`335.98 ms` with 3 callers serialized on one lock), vs **0.17–0.23 ms** on 2 vCPUs (`mask=[8, 9]`) and **0.04–0.66 ms** on 4 vCPUs (`mask=[8, 9, 10, 11]`).
2. **Multiplicative ping-pong explosion on `compile_workers > 1`:**
   When `n == 1`, `JitRuntime._run` has `_clean_runner = None` and runs `try_load_code()` inline on `jit-worker-0` with zero cross-thread handoffs. When `n > 1`, every 1-ms Vault hit previously took **7–8 synchronous cross-thread handoffs** (`jit-worker-k -> jit-scratch-k -> 5x jit-clean -> jit-scratch-k`), turning ~1 ms of CPU work into ~1,570 ms of wall time:
   - Eager `WorkerTextStage.ensure_started()` before checking Vault (spawning unused `paal.mir.worker` subprocesses on Vault hits).
   - Redundant `jit-worker-0 -> jit-clean` `_rt.settle_noted_types()` on every busy loop iteration.
   - `jit-worker-k -> jit-scratch-k` dispatch for read-only Vault hits.
   - `_SlotDispatcher` `run_clean(_settle_and_dicts)`, `try_load_code` `run_clean(read_stores_for_code)`, `ensure_cached_entry_stubs` `run_clean(_resolve_stub_store)` even after `_STUBS` was already populated, `try_load_code` `run_clean(_finish_load)`, and a separate `ScratchRunner.run` `run_clean(_do_commit)` just for `keys.code_digest`'s deferred cache insert.
   - A mandatory second `ScratchRunner.run` wakeup (`_fn = None`) to clear `hold = None` even when `res is None`, `err is None`, and `deferred` was empty.
   - Cold compiles likewise paid up to 10 `CleanRunner` / `ScratchRunner` handoffs per function (`_prepare_compile` ×3, `warm_readers`, `ensure_cached_entry_stubs`, `commit`, `_finish_on_clean`, `_save_profile`, second `ScratchRunner` wakeup).

## 2. Changes

### Runtime, Clean-Heap, and Vault Settling (`paal/`)
- **`paal/runtime.py` (`_SlotDispatcher.try_clean_batch`, `JitRuntime._run`):**
  - Added bounded clean-heap Vault-hit batching on `paal-clean` (`_CLEAN_BATCH_MAX_HITS = 64`, `_CLEAN_BATCH_BUDGET_S = 0.15`): when the engine implements `try_load_clean`, consecutive Vault cache hits drain directly on `paal-clean` (zero `ScratchRunner` bounces, zero `clone_clean_metadata` copies, zero unused `WorkerTextStage` spawns). On the first Vault miss, `try_clean_batch` immediately hands `(taken, req_dicts)` to `ScratchRunner` with `is_vault_checked(code)` set so the miss is not looked up twice.
  - Stopped calling `run_clean(_rt.settle_noted_types)` per busy iteration on `jit-worker-0` (`try_clean_batch` already settles noted types; `jit-worker-0` now settles once when transitioning to idle).
  - Removed eager `stage.ensure_started()` calls from `JitRuntime._run` and `JitRuntime.run_scratch`.
- **`paal/mir/textstage.py` (`WorkerTextStage`):**
  - Added optional `run_clean` callback so `WorkerTextStage.run()` lazily spawns `paal.mir.worker` on `paal-clean` only when a real QBE compile actually reaches `WorkerTextStage`.
- **`paal/clean.py` (`ScratchRunner`):**
  - Tracked `_needs_drop` so `ScratchRunner.run` skips its second drop wakeup when `paal-scratch` returned `None` with no error or remaining deferred callbacks (preserving 100% clean-heap/freelist isolation).
- **`paal/hir/vault/stubs_cache.py`:**
  - Added lockless fast-path check on `_entries._STUBS` at entry to `ensure_cached_entry_stubs` (eliminating per-hit `run_clean`).
  - Added `try_load_cached_entry_stubs()` for clean-heap-only Vault loading without ever compiling stubs via QBE on `paal-clean`.
- **`paal/hir/vault/store.py` & `paal/hir/vault/routing.py`:**
  - Added `PackStore.is_scanned`, `VaultRouter.read_stores_for_code_fast()`, `VaultRouter.warm_read_stores_for_code()`, and `VaultRouter.needs_warm_readers()` (also ensuring stores scan once on `paal-clean` rather than falling back to `_scratch_scan_read`).
- **`paal/hir/vault/engine.py` & `paal/hir/runtime/engine.py`:**
  - Implemented `CachingHirEngine.try_load_clean()` and folded `take_scratch_deferred()` into `_finish_load()`.
  - Merged `_prepare_compile` clean allocations + `warm_code_attrs` into one `run_clean` call, and merged `_commit_compile_result` / `_commit_reloc_result` + `_finish_on_clean` / `_finish_reloc_on_clean` + profile save into one `run_scratch(..., commit=...)` round-trip.

### Prepacked Subprocess Reloc Workers (`paal/hir/vault/worker.py` & `x/bench/apps/`)
- **`paal/hir/vault/worker.py`:**
  - Added `--use-bundled` and `--bundled-dir` support to `RelocWorkerClient`, `RelocWorkerPool`, `create_worker_pool`, and `worker_main`, plus `run_clean` hook on `RelocWorkerPool` so `Popen` never allocates on `paal-scratch`.
  - Fixed a pre-existing bug in `worker_main`: `root_pkg = __name__.partition('.')[0]` evaluated to `'__main__'` when invoked via `python -m paal.hir.vault.worker`, causing `preload_modules` to load zero `paal.qbe` / `paal.asm` functions. Fixed to `(__package__ or __name__).partition('.')[0]`, called `warm_compiler(direct_entries=False)` before `preload_modules(..., bootstrap_vault=True)`, and installed with `DebugConfig(sync=True)` + `shutdown()` on exit so each worker runs single-threaded with zero idle compile threads.
- **`x/bench/apps/`:**
  - Wired `--reloc-worker`, `--no-worker-preload`, and `--preload-workers` across `cli.py`, `types.py`, `warmup.py`, and `paired.py`, defaulting `preload_workers` to `min(4, max(1, workers))`.
  - Fixed `sampling.sample_workloads` to return `{}` cleanly when `duration_s <= 0`.

## 3. Measured Results (CPython 3.15.3t PGO+LTO, Zen 2)

### FastAPI (`fastapi:asgi`) 1-vCPU and 4-vCPU Settling (`--no-self-accel`, before vs. after)
| Run | Mask / Workers | Before (idle / wall / `load_s` / hits) | After (idle / wall / `load_s` / hits) |
|---|---|---|---|
| `shared1` restart | 1 vCPU (`8`), `w=1` | yes / `16.70 s` / `0.351 s` / `195/211` | yes / `19.72 s` / `0.362 s` / `195/211` |
| `shared3` restart | 1 vCPU (`8`), `w=3` | **NO** / `>45.75 s` / **`58.972 s`** / `60/64` | **yes** / **`17.73 s`** / **`0.425 s`** / **`195/211`** |
| `multi3` restart | 4 vCPUs (`8-11`), `w=3` | — | yes / `4.71 s` / `0.231 s` / `195/211` |
| `cold` populate | 4 vCPUs (`8-11`), `w=3` | yes / `45.54 s` (`134.42 s` CPU) | yes / **`41.68 s`** (`128.19 s` CPU) |
| `paired` ready (1 vCPU) | 1 vCPU (`8`), `w=3` | `~144 s` (per prior study) | **`20.24 s`** (`load_s = 0.453 s`, `195/211`) |

### Modern Config: Portable Baseline Prepack + Dynamic Self-Accel OFF (`--require-preload`, 427 bundled artifacts / 90.8% compiler self-time)
- `RelocWorkerClient` microbenchmark (20× 150-inst MIR compiles): **`157.6 ms -> 75.4 ms`** (`2.09×` faster after fixing `__main__` preload bug; `35.4 ms` in-process prepacked).
- `fastapi:asgi` 1-vCPU `shared3` restart (`mask=8, w=3`): settles in **`12.17 s`** (`12.16 s` CPU, **`100.1%`** 30s work vs CPython!).
- `fastapi:asgi` 4-vCPU `multi3` restart (`mask=8-11, w=3`): settles in **`3.01 s`** (`6.83 s` CPU, **`111.8%`** 30s work).
- `fastapi:asgi` 4-vCPU **100% cold** (`mask=8-11, w=3, 0/211 hits`):
  - Threads: settles in **`16.03 s`** (`55.77 s` parent CPU, `104.7%` 30s work, `268.8 MiB` RSS).
  - Prepacked `--reloc-worker` subprocesses: settles in **`18.05 s`** (`47.31 s` parent CPU, **`105.6%`** 30s work, **`240.6 MiB`** parent RSS — down from `29.05 s` / `97.4%` before the `__main__` fix).

## 4. Verification
- `make fgc` (`flake8`, `ruff`, `mypy` across 1,292 `paal` files): **0 issues**.
- `ruff`, `flake8`, `mypy`, `pytest` on `x/bench`: **0 issues, 6 passed**.
- `paal/tests/test_clean.py` (all 5 scratch-segment/freelist regression modes) + `paal/tests/test_compile_workers.py` + `paal/hir/vault/tests/test_multiworker_1vcpu.py` (new permanent 1-vCPU multi-worker regression test): **18 passed**, plus **4/4** under `--hookless` and **4/4** under `--hir-refs 8`.
- `paal/hir/vault/` + `paal/tests/test_self_accel.py`: **126 passed** (`test_extended.py` + `test_multiworker_1vcpu.py` re-verified after final `worker.py` edit: **10 passed**).
- `paal.tools.soak --jobs 6 --compile-workers 2 --rounds 2` (6 stdlib modules): **0 differing**.
