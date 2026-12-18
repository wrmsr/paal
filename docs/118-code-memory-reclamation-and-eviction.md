# 118 - Executable Code Memory Reclamation, Pool Segregation, MAP_JIT & Opt-In Eviction

> **Status:** Implemented and verified across Stages 1-4 on `master`. Replaces append-only retired code memory with
> lifetime-segregated executable pools (`stubs`, `transient`, `optimized`), an O(log F) coalescing allocator with empty
> 2 MB chunk `munmap`, native macOS `MAP_JIT` + per-thread hardware W^X, Linux `membarrier(SYNC_CORE)` on VA reuse,
> Design A zero-STW safe reclamation for framed, frameless, unboxed, and generator JIT activations, full HIR Vault
> cross-process relocation parity, and opt-in clock/second-chance eviction + hard cap. In the default configuration,
> Stage 1 pools/`MAP_JIT` and the Stage 2 per-thread `ThreadCodeState` tracking remain active, while **both Stage 2
> background reaping (`reclaim_code=False`) and Stage 3 eviction/hard-cap (`max_code_bytes=0`) are OFF by default**
> (opt in via `reclaim_code=True` / `--reclaim-code`, `max_code_bytes=N` / `--max-code-bytes N`, or explicit
> `paal.reclaim_code_memory()`). Zero growth in `RT_HELPER` count (`12 <= 30`); 2,597/2,597 tests passing; 0 differing
> modules across the 24-module CPython stdlib soak; 0 refcount leaks under `--hir-refs 8`.

## 1. Motivation & Design Goals

Previously, `paal` kept retired machine code, metadata (including pinned Python objects and deopt tables), and
`UnboxedTarget` descriptors alive for the lifetime of the process on `CodeState::retired_*` vectors whenever a function
tiered up (`hir_first` -> `hir`), invalidated a guard/dependency and recompiled, or was disabled. While simple, an
append-only code heap cannot sustain long-running services with dynamic code generation, phase changes, or sustained
tier-up/invalidation traffic.

The four-stage design addresses each layer cleanly without introducing stop-the-world pauses or perturbing existing
benchmark policies:

1. **Stage 1 (Allocator & OS Mapping):** Segregate code memory by lifetime (`stubs`, `transient`, `optimized`), replace
   the O(N) `std::vector<bool>` scan with an O(log F) coalescing segregated free-list, return empty 2 MB chunks to the
   OS via `munmap` (keeping 1 warm reserve chunk per mutable pool), add Linux `membarrier(SYNC_CORE)` on virtual
   address reuse, and add macOS `MAP_JIT` + `pthread_jit_write_protect_np` + `sys_icache_invalidate` for Apple Silicon
   (M4) 64-byte packing without `mprotect` TLB shootdowns.
2. **Stage 2 (Design A Zero-STW Safe Reclamation):** Track live JIT activations per thread without stop-the-world
   pauses, combine with CPython 3.15t QSBR grace periods, and asynchronously reap retired `(CodeMemory, metadata,
   UnboxedTarget)` bundles as soon as no thread can still enter or return into them. The per-thread `ThreadCodeState`
   stack and retirement queue remain active by default; background reaping is **opt-in and OFF by default**
   (`reclaim_code=False`, enabled via `reclaim_code=True` / `--reclaim-code` or automatically when `max_code_bytes > 0`,
   and always triggerable manually via `paal.reclaim_code_memory()`).
3. **Stage 3 (Opt-In Budget, Clock/Second-Chance Eviction & Hard Cap):** Support bounded code caches via configurable
   high/low watermarks, idle eviction with a direct-entry second-chance probe, and compile pausing at a hard cap --
   **implemented and thoroughly tested, but OFF by default (`max_code_bytes=0`)** so long-running benchmarks are
   unaffected until a long-term default policy is chosen.
4. **Stage 4 (Observability, Trap Poisoning, Vault & Viz):** Expose rich pool/reclamation/budget telemetry, trap-byte
   poisoning (`0xCC` / `brk #0`) for deterministic use-after-free detection, seamless HIR Vault cross-process
   relocation, and `paal/viz` trace/UI integration.

---

## 2. Stage 1: Lifetime-Segregated Code Arena & Platform Support

Implemented in `paal/_rt/codememory.hh` and `paal/_rt/codememory.cc`.

### 2.1 Lifetime Pools

Each `CodePool` owns independent 2 MB chunks (`CODE_CHUNK = 2 MiB`, `CODE_UNIT = 64 B`) so short-lived allocations
cannot pin long-lived or immortal chunks against `munmap`:

| Pool | Lifetime | Callers |
|---|---|---|
| `stubs` | Process-immortal | Direct-entry stubs (`paal/hir/lowering/entries.py`), LLPy runtime stubs (`paal/llpy/compiler.py`), Vault stub cache (`paal/hir/vault/stubs_cache.py`), rote stubs (`paal/rote/stubs.py`) |
| `transient` | Short-lived (retired on tier-up) | Tier-1 `hir_first` (`not tier.speculates` in `paal/hir/runtime/compiling.py`), rote compiled functions (`paal/rote/compiler.py`) |
| `optimized` | Long-lived (reclaimed on GC/recompile/eviction) | Tier-2 `hir` (`tier.speculates` in `paal/hir/runtime/compiling.py`), HIR Vault loaded artifacts (`paal/hir/vault/loader.py`) |

### 2.2 O(log F) Coalescing Allocator & Chunk Unmapping

- Each chunk maintains an ordered `std::map<size_t, size_t> free_by_offset` mapping free-run start offset to run length.
  Freeing an allocation coalesces with adjacent left/right free runs in O(log F).
- Each pool maintains 16 power-of-two segregated free bins (`bins[0..15]`) keyed by `(size, chunk*, offset)` for fast
  best-fit lookup without linear scans.
- When a mutable pool (`transient` or `optimized`) accumulates completely empty 2 MB chunks beyond
  `WARM_RESERVE_EMPTY_CHUNKS = 1`, excess empty chunks are immediately returned to the OS via `munmap`. Calling
  `reclaim_code_memory(release_reserve=True)` also unmaps the warm reserve chunk.
- `CodeMemory` exposes `.pool` and `.map_size`, and accepts `CodeMemory(size, pool='stubs' | 'transient' | 'optimized')`.

### 2.3 Platform Code Installation & Cross-Core Synchronization

1. **Linux (`/proc/self/mem` forced writes + `membarrier(SYNC_CORE)`):** Chunks remain permanently `PROT_READ|PROT_EXEC`
   on 2 MB transparent huge pages with 64-byte packing. When a freed virtual address is reused and made executable
   (`CodeMemory.make_executable()`), `code_arena_sync_core()` issues
   `syscall(__NR_membarrier, MEMBARRIER_CMD_PRIVATE_EXPEDITED_SYNC_CORE, 0, 0)` (registered lazily via
   `MEMBARRIER_CMD_REGISTER_PRIVATE_EXPEDITED_SYNC_CORE`, using stable Linux UAPI constants `1<<5` / `1<<6`) so all CPU
   cores serialize their instruction pipelines before executing newly written code at a reused VA.
2. **macOS (`MAP_JIT` + per-thread hardware W^X):** On `__APPLE__` (non-ASan/TSan, e.g. Apple Silicon M4), the arena
   probes `mmap(..., PROT_READ | PROT_WRITE | PROT_EXEC, MAP_PRIVATE | MAP_ANONYMOUS | MAP_JIT, ...)`, wraps code
   writes in `pthread_jit_write_protect_np(0)` / `pthread_jit_write_protect_np(1)`, and flushes via
   `sys_icache_invalidate()`. This enables 64-byte packing on macOS without 16 KB page waste per function or cross-core
   `mprotect` TLB shootdowns. If the binary lacks the JIT entitlement, the probe falls back cleanly to page-granular
   `mprotect(RW -> RX)`.
3. **Trap-Byte Poisoning (`_rt.set_poison_freed_code`):** When enabled (always on under ASan, opt-in at runtime),
   freeing a code range overwrites it with `0xCC` (`int3` on x86_64) or `0xD4200000` (`brk #0` on arm64) and flushes
   icache, turning any premature reclamation bug into an immediate deterministic trap.

---

## 3. Stage 2: Design A Zero-STW Safe Reclamation

Implemented in `paal/_rt/reclaim.hh` and `paal/_rt/reclaim.cc`, with entry/call-site integration across
`paal/_rt/eval.hh`, `paal/_rt/eval.cc`, `paal/_rt/calls.cc`, `paal/_rt/layout.cc`,
`paal/hir/lowering/entries.py`, `paal/hir/lowering/calls.py`, `paal/hir/lowering/mirlowering.py`, and
`paal/llpy/lib/`.

### 3.1 Per-Thread State (`ThreadCodeState`)

Each Python thread owns a cache-line-aligned (`alignas(64)`) `ThreadCodeState` accessed lock-free through a fast table
`g_tcs_fast[256]` (with slow fallback `tcs_get_or_init_slow`):

- **Framed activations (`slots`, `depth`, `cap`):** Every framed JIT entry pushes its entry PC onto `tcs->slots[depth++]`
  before jumping into compiled code (and before `_Py_qsbr_quiescent_state()` in C wrappers) and pops immediately upon
  return (or generator yield). Initial capacity is 256 slots; deeper recursion grows `slots` via `tcs_grow_slots`.
  Covered call sites:
  - C runtime: `run_native` (`eval.hh`), `exec_direct_frame`, `exec_direct_frame_var`, `gen_resume` (`calls.cc`).
  - MIR direct entries: `_DirectEntryBuilder._emit_call_and_epilogue` and `_gen_resume_call_and_yield` (`entries.py`).
  - LLPy: all 5 generator-resume `call_ptr` sites in `llpy/lib/calls.py`.
- **Frameless / unboxed activations (`fl_depth`, `fl_zero_epoch`):** Frameless calls avoid pushing per-call PCs
  altogether. Instead, a 7-instruction branchless enter/exit sequence increments `fl_depth` on entry to a frameless
  call tree and increments `fl_zero_epoch` whenever `fl_depth` returns to zero.
  - Emitted **only** at framed -> frameless boundaries: `try_call_frameless` (`calls.cc`), direct-entry frameless
    dispatch (`entries.py`), `_emit_frameless_prefix` when `e.frameless is None` (`calls.py`, with `thread_code_state`
    cached once in the framed function's entry block in `mirlowering.py`), and `_ll_call1_fast` (`llpy/lib/builtins.py`).
  - **Frameless -> frameless calls emit zero tracking instructions.**
- **Thread exit & `fork()` safety:** Dead threads' `ThreadCodeState` records are retired behind a QSBR grace period
  before recycling; a `pthread_atfork` child handler reinitializes mutexes and clears inherited foreign thread state.

### 3.2 Retirement & Zero-STW Sweep Correctness

`CodeState` no longer accumulates `retired_*` vectors; it stores a single `owned_unboxed_target` pointer (decoupled
from atomic publication slots `unboxed_target` / `saved_unboxed_target`) and pushes replaced/disabled/evicted code
bundles onto the global retired queue via `reclaim_retire_locked(...)`:

1. **Unpublish:** Under `rt_lock`, atomic entry pointers (`entry`, `direct_entry`, `frameless_entry`, `unboxed_target`,
   `entry_v2`, and watched `PyFunctionObject::vectorcall` slots) are updated or cleared.
2. **Fence & Snapshot Epoch:** `qsbr_goal = _Py_qsbr_advance(...)` advances CPython 3.15t's QSBR write sequence. If the
   retired code had frameless or unboxed entries (`had_frameless || had_unboxed`), the retiring thread records each live
   thread's current `(tcs, fl_zero_epoch)` pair.
3. **Sweep (`reclaim_sweep()`):**
   - Step 1: Poll CPython's QSBR state (`_Py_qsbr_poll`) and load `snap_rd_seq` with `std::memory_order_acquire`
     **strictly before** Step 2.
   - Step 2: Under `g_tcs_mutex`, snapshot all live threads' active `slots[0..depth)` PCs and `(fl_depth, fl_zero_epoch)`.
   - Step 3: For each `RetiredEntry`, verify:
     1. `QSBR_LEQ(entry.qsbr_goal, snap_rd_seq)` (using the pre-snapshot `snap_rd_seq`, proving no thread still holds
        an unpublished pointer acquired prior to Step 2's snapshot),
     2. No snapshotted framed PC lies in `[entry.addr, entry.addr + entry.map_size)`, and
     3. If `entry.had_frameless`, every thread present at retirement either had `fl_depth == 0` in Step 2 or has
        incremented `fl_zero_epoch` since retirement.
   - Entries satisfying all three conditions are popped and destroyed outside locks (freeing `CodeMemory` back to its
     pool, dropping `metadata`/pins/deopt tables, and deleting `UnboxedTarget`).

### 3.3 HIR Vault & Runtime Helper Compatibility

- `paal/_rt/layout.cc` exports all 10 `tcs_*` addresses and struct offsets in both `get_entry_layout()` and
  `get_ll_layout()`. HIR Vault's existing runtime-address relocation pipeline (`reloccommon.py`, `loader.py`,
  `stubs_cache.py`, `epoch.py`) automatically discovers and relocates every `tcs_*` symbol across processes with zero
  additional Vault relocation code.
- `RT_HELPER` count in `paal/_rt/helpers.cc` remains **12** (limit 30).

---

## 4. Stage 3: Opt-In Code Budget, Clock/Second-Chance Eviction & Hard Cap

Implemented in `paal/_rt/reclaim.cc`, `paal/_rt/codestate.cc`, `paal/_rt/eval.cc`, `paal/runtime.py`,
`paal/api.py`, `paal/config.py`, and `paal/cli.py`.

- **Default: OFF (`reclaim_code=False`, `max_code_bytes=0`).** Background reaping, high-watermark eviction, and
  hard-cap compile pausing are all inactive in the default configuration so long-running benchmarks see zero reaping or
  eviction perturbation while the Stage 1 pools/`MAP_JIT` and Stage 2 per-thread `ThreadCodeState` tracking stay live.
  Opt into Stage 2 background reaping alone via `paal.install(reclaim_code=True)` / `paal --reclaim-code`, or into both
  Stage 2 reaping and Stage 3 eviction/cap via `paal.install(max_code_bytes=...)`, `_rt.set_code_budget(...)`, or
  `paal --max-code-bytes N` (passing `reclaim_code=False` with `max_code_bytes > 0` raises `ValueError`).
- **Live code accounting:** Every `CodeState` with active code is linked into an intrusive doubly-linked `live_list`
  tracking `active_code_bytes`, `active_deopt_bytes`, `last_used_ns`, and `cold_probe_state`.
- **Clock / Second-Chance Sweeper (`_rt.sweep_code_cache()`):** When `max_code_bytes > 0` (defaulting
  `high_watermark = 80%`, `low_watermark = 65%`, `evict_idle_s = 30.0s`), the background sweeper in
  `paal/runtime.py` runs when `active_code_bytes > high_watermark_bytes`:
  1. **Probe pass:** Idle entries (`now - last_used_ns >= evict_idle_ns`) transition to `cold_probe_state = 1`.
     `cs_refresh_fast()` treats `cold_probe_state == 1` as ineligible for direct entry, so if the function is still hot
     via direct callers, its next call routes through `enter_ready` / `eval_frame_locked`, invoking
     `reclaim_touch_code_state()` to reset `cold_probe_state = 0`, refresh `last_used_ns`, and immediately restore fast
     direct entry.
  2. **Evict pass:** Entries still untouched on the next sweep (`cold_probe_state == 1` and still idle) are acquired
     safely with `_Py_TryIncref` (skipping code objects undergoing destruction), detached and retired through Stage 2,
     reset to `CODE_COUNTING` (`counter = 0`), and returned to Python so `_compiled_metadata` / `_failures` drop their
     entries and `'evicted'` trace events are emitted. Future calls execute cleanly in the interpreter and recompile
     transparently if they warm up again.
- **Hard Cap:** When `active_code_bytes >= max_code_bytes`, `budget_compile_paused()` suppresses new
  `CODE_COUNTING -> CODE_QUEUED` transitions and automatic `tier_up_at` upgrades until eviction or GC brings active
  bytes below `high_watermark_bytes`.

---

## 5. Stage 4: Public API & Observability

- **Public Python API (`paal`):**
  - `paal.code_arena_stats()` returns top-level arena metrics (`used_bytes`, `chunks`, `forced`, `map_jit`, `unit_bytes`),
    per-pool breakdowns (`pools['stubs' | 'transient' | 'optimized']`: `chunks`, `empty_chunks`, `unmapped_chunks`,
    `used_bytes`, `free_bytes`, `allocs`, `frees`, `reuses`), Stage 2 `reclamation` counters (`retired_pending`,
    `retired_code_bytes`, `retired_deopt_bytes`, `total_retired`, `total_reaped`, `total_reaped_code_bytes`,
    `total_reaped_deopt_bytes`, `sweeps`, `tracked_threads`, `active_frames`, `active_frameless`, `sync_core_barriers`,
    `poison_enabled`, `poisoned_frees`), and Stage 3 `budget` counters (`max_code_bytes`, `high_watermark_bytes`,
    `low_watermark_bytes`, `evict_idle_ns`, `active_code_bytes`, `active_deopt_bytes`, `live_codes`, `compile_paused`,
    `eviction_sweeps`, `evictions`).
  - `paal.reclaim_code_memory(force_poll=True, release_reserve=False)` runs an immediate Stage 2 sweep and optional
    reserve-chunk `munmap`.
  - `paal.get_code_state(fn)` includes `has_code`, `code_bytes`, `deopt_bytes`, and `retired`.
- **Viz (`paal/viz/trace.py`, `paal/viz/viz.mjs`):** `JitTrace.stop()` snapshots `code_arena` stats into `meta`,
  records `'evicted'` events, and renders `arena`, `reaped`, and `evicted` KPI pills in the viewer.

---

## 6. Measured Results

### 6.1 Reclamation, Pool Reuse & Opt-In Eviction Telemetry

Measured on Linux x86_64, CPython 3.15.3t:

1. **Default mode (`max_code_bytes=0`, Stage 1 + Stage 2 active, Stage 3 OFF)** -- 3 waves x 60 dynamic functions (180
   user functions total), each tiered up `hir_first` -> `hir` and dropped between waves:
   - `stubs`: `79 allocs`, `0 frees`, `77.7 KB` in 1 chunk.
   - `transient`: `196 allocs`, **`191 frees`**, **`123 VA reuses`**, steady-state `30.3 KB`.
   - `optimized`: `194 allocs`, **`184 frees`**, **`124 VA reuses`**, dropped from `264.6 KB` (wave 2 live) to
     `30.5 KB` after GC.
   - Design A reclamation: `total_retired = 196`, **`total_reaped = 196`** (`retired_pending = 0`), reclaiming
     **`560,320 B`** of retired code and **`138,328 B`** of retired deopt tables (plus 180 dead `optimized` functions
     reclaimed directly on `PyCodeObject` GC).
   - Stage 3 counters: `max_code_bytes = 0`, `evictions = 0`, `eviction_sweeps = 0`, `compile_paused = False`.
   - Total live executable bytes stayed bounded at **O(working set)** (`372.6 KB` live wave peak -> `138.5 KB` after GC)
     instead of growing linearly across waves.
2. **Opt-in Stage 3 mode (`max_code_bytes=512 KB`, `high=160 KB`, `low=64 KB`, `evict_idle_s=0.10`)** -- 90 functions
   compiled (~258 KB uncompressed):
   - Background Stage 3 sweeper automatically ran `2` sweeps and evicted `58` cold functions, capping `active_code_bytes`
     at **`67.5-73.3 KB`** (right near the `64 KB` low watermark), reusing `38` freed VA slots in `transient`, and
     reaping `174.6 KB` of code + `42.2 KB` of deopt tables, with 100% exact results when calling evicted functions.
3. **Linux `membarrier(SYNC_CORE)`:** Verified firing on every reused VA (`sync_core_barriers` increments on
   `CodeMemory.make_executable()` after slot reuse).

### 6.2 Real-World Benchmarks (`x/hirbench.py real http_ping marshal json_stream sql_render`)

Run sequentially on a quiet machine (`CPython 3.15.3t`, non-PGO/LTO dev build):

| Workload | `ceval` (ns) | `hir direct` (ns) | `hir no hook` (ns) | `hir direct / ceval` | `hir no hook / ceval` |
|---|---:|---:|---:|---:|---:|
| `http_ping` | 14,174,569 | 7,862,748 | 7,765,317 | **0.55x** | **0.55x** |
| `marshal` | 7,786,690 | 2,385,493 | 2,489,122 | **0.31x** | **0.32x** |
| `json_stream` | 9,542,483 | 4,770,313 | 5,384,662 | **0.50x** | **0.56x** |
| `sql_render` | 8,233,012 | 2,708,296 | 2,866,008 | **0.33x** | **0.35x** |

`hir direct` settled across 847 compiles (`497` `hir`, `200` `hir_first`, 0 refused, 0 errors); `hir no hook` settled
across 855 compiles (`495` `hir`, `203` `hir_first`, 1 expected `unsupported_op`, 0 errors).

---

## 7. Verification Matrix

All checks executed with parallelism capped at `<= 8` vcores:

| Check | Command | Result |
|---|---|---|
| C++ build (`-Wall -Wextra -Werror -flto=auto`) | `PAAL_BUILD_JOBS=8 ./python setup.py build_ext --inplace` | **Clean** (0 warnings) |
| Darwin syntax (`-U__linux__`) + mocked Apple `MAP_JIT` | `g++` & `clang++` `-U__linux__ -Werror -fsyntax-only` + mocked `__APPLE__` `MAP_JIT` | **Clean** (0 warnings) |
| Format, codegen, lint, mypy & JS `@ts-check` | `RAYON_NUM_THREADS=8 make check` | **0 issues** across 1,013+ files |
| `RT_HELPER` budget | `paal/_rt/helpers.cc` count | **12** (unchanged, `<= 30`) |
| Arena & reclamation unit/stress suite | `./python -m pytest -n 8 -v paal/tests/test_code_arena.py paal/tests/test_code_reclaim.py` | **18 passed** (pools, coalescing, `munmap`, `SYNC_CORE`, poisoning, active-frame pinning, >256 recursion growth, multithreaded frameless+gen+`yield from`+`sum` stress, thread churn, Stage 3 eviction & hard cap, cross-process Vault reload, CLI) |
| Cross-arch, LLPy & direct entries | `./python -m pytest -n 8 paal/llpy/tests/test_llpy.py paal/hir/tests/test_direct_entries.py paal/hir/tests/test_cross_arch.py` | **50 passed**, 1 skipped (amd64 + arm64) |
| HIR Vault suite | `./python -m pytest -n 8 paal/hir/vault/tests/` | **48 passed** |
| Clean heap, imports, CLI, self-accel, viz, rote | `./python -m pytest -n 8 paal/tests/test_clean.py paal/tests/test_imports.py paal/tests/test_cli.py paal/tests/test_self_accel.py paal/viz/tests/ paal/rote/tests/` | **136 passed** (0 scratch leaks) |
| Full repository test suite | `./python -m pytest --skip-backends -n 8 paal` | **2,597 passed**, 5 skipped, 1 xfailed |
| Refcount leak check (`--hir-refs 8`) | `./python -m pytest --hir-refs 8 -n 8 paal/tests/test_code_{reclaim,arena}.py paal/tests/test_direct_calls.py paal/tests/test_generator*.py` | **54 passed** (0 leaks) |
| Hookless suite (`--hookless`) | `./python -m pytest --hookless -n 8 paal/tests/test_code_{reclaim,arena}.py paal/tests/test_direct_calls.py paal/tests/test_generators.py paal/tests/test_lifecycle.py` | **36 passed**, 13 skipped |
| CPython stdlib differential soak | `./python -m paal.tools.soak --direct-entries --jobs 4 --compile-workers 0` | **24 modules, 0 differing** (2 known) |
| Randomized fuzzer (`hir`, `hir-hookless`, `hir-vault`, `--threads`) | `./python -m paal.tests.fuzz run --jobs 4 --seconds 45 --modes hir,hir-hookless --threads --vault` | **0 findings** (1,656 deopts, 0 errors) |
